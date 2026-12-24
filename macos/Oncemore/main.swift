// Oncemore.app — a native macOS window around `oncemore gui`.
//
// The app starts the bundled engine running `gui <project> --no-browser`,
// reads the URL (with its per-launch token) the server prints, and shows it
// in a WKWebView. Everything else — editing, building ISOs — is the same web
// UI as in the browser. The engine is the Rust binary when the bundle
// carries one (Contents/MacOS/oncemore-core, ONCEMORE_ENGINE=rust in
// build_app.sh; DECISIONS §418), else the bundled Python's `-m oncemore`.
//
// Build: see macos/build_app.sh (swiftc, no Xcode project needed).

import Cocoa
import UserNotifications
import WebKit

// The wrapper's own words follow the Mac's language (Japanese when the first
// preferred language is Japanese, else English); the page has its own.
let japanese = Locale.preferredLanguages.first?.lowercased().hasPrefix("ja") ?? false
func L(_ en: String, _ ja: String) -> String { japanese ? ja : en }

// MARK: - Server process

final class ServerProcess {
    let process = Process()
    private let errPipe = Pipe()
    // The Rust engine's input: held here and never written to. When the app
    // is gone, however it went (a crash, Force Quit), the engine reads its
    // end and ends with everything it runs (--lifeline; DECISIONS §498).
    private let lifeline = Pipe()
    private var buffer = ""
    private(set) var log = ""
    var onURL: ((URL) -> Void)?
    var onExit: ((Int32, String) -> Void)?
    // "rust" or "python": the engine started (the smoke test reports it)
    private(set) var engine = "python"

    // the Rust engine, beside the app's own executable, when the bundle has it
    static var rustEngine: URL? {
        guard let dir = Bundle.main.executableURL?.deletingLastPathComponent() else { return nil }
        let url = dir.appendingPathComponent("oncemore-core")
        return FileManager.default.isExecutableFile(atPath: url.path) ? url : nil
    }

    init(projectDir: URL) {
        let res = Bundle.main.resourceURL!
        let bundledPython = res.appendingPathComponent("python/bin/python3")
        let appDir = res.appendingPathComponent("app")
        var env = ProcessInfo.processInfo.environment
        // Apps started from Finder get a minimal PATH; Homebrew's tools
        // (xorriso, mkisofs; ffmpeg-full when the app's own is left out) live here.
        let extra = ["/opt/homebrew/bin", "/opt/homebrew/sbin", "/usr/local/bin", "/usr/local/sbin"]
        let current = (env["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin").split(separator: ":").map(String.init)
        env["PATH"] = (extra.filter { !current.contains($0) } + current).joined(separator: ":")
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["PYTHONUNBUFFERED"] = "1"
        if FileManager.default.fileExists(atPath: appDir.path) {
            env["PYTHONPATH"] = appDir.path
        }
        if let rust = ServerProcess.rustEngine {
            // The Rust engine: the page it serves (else it looks where it
            // was built) and the app's own ffmpeg and ffprobe (else it looks
            // in Contents/ffmpeg) are named to it, where the Python finds
            // them beside its package. A program the person chose
            // (ONCEMORE_FFMPEG…) still wins.
            engine = "rust"
            env.removeValue(forKey: "PYTHONPATH")
            env["ONCEMORE_GUI_STATIC"] = appDir.appendingPathComponent("oncemore/gui/static").path
            for name in ["ffmpeg", "ffprobe"] {
                let key = "ONCEMORE_" + name.uppercased()
                let own = res.appendingPathComponent("ffmpeg/" + name)
                if env[key] == nil, FileManager.default.isExecutableFile(atPath: own.path) {
                    env[key] = own.path
                }
            }
            process.executableURL = rust
            process.arguments = ["gui", projectDir.path, "--no-browser", "--lifeline"]
            process.standardInput = lifeline
        } else if FileManager.default.isExecutableFile(atPath: bundledPython.path) {
            process.executableURL = bundledPython
            process.arguments = ["-s", "-m", "oncemore", "gui", projectDir.path, "--no-browser"]
        } else {
            // development build without a bundled interpreter
            process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
            process.arguments = ["python3", "-m", "oncemore", "gui", projectDir.path, "--no-browser"]
        }
        process.environment = env
        process.standardError = errPipe
        process.standardOutput = errPipe
    }

    func start() throws {
        errPipe.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            // (nothing more comes when the engine has ended it: asked on and on
            // for it, this handler took a whole processor; DECISIONS §554)
            if data.isEmpty { handle.readabilityHandler = nil; return }
            guard let self = self else { return }
            // (lossy: a character split between two reads must not drop the
            // whole read, and with it the URL the engine prints)
            let text = String(decoding: data, as: UTF8.self)
            DispatchQueue.main.async { self.consume(text) }
        }
        let grouped = engine == "rust"
        process.terminationHandler = { [weak self] p in
            // (an engine that crashed leaves its encoder: it is in the
            // engine's group of processes)
            if grouped { ServerProcess.endGroup(p.processIdentifier) }
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.onExit?(p.terminationStatus, self.log)
            }
        }
        try process.run()
    }

    private func consume(_ text: String) {
        log += text
        if log.count > 65536 { log = String(log.suffix(32768)) }   // (only the end is ever shown)
        guard onURL != nil else { return }
        buffer += text
        let pattern = "http://127\\.0\\.0\\.1:[0-9]+/#token=[A-Za-z0-9_-]+"
        if let range = buffer.range(of: pattern, options: .regularExpression),
           let url = URL(string: String(buffer[range])) {
            let callback = onURL
            onURL = nil
            buffer = ""
            callback?(url)
        }
    }

    // The programs of an engine that is gone: SIGTERM, SIGCONT for one that
    // is paused, and SIGKILL for what is still there two seconds later.
    // (With --lifeline the engine leads a group of its own, never the app's.)
    static func endGroup(_ group: pid_t) {
        guard group > 1, kill(-group, SIGTERM) == 0 else { return }   // (nobody left in it)
        kill(-group, SIGCONT)
        DispatchQueue.global().asyncAfter(deadline: .now() + 2) { kill(-group, SIGKILL) }
    }

    // How long the engine may take to end what it runs and to remove what is
    // half written (at most 3 s: children.rs), before it is ended by force.
    static let stopSeconds = 4.0

    // `wait`: the app is quitting, so it stays until the engine is gone.
    func stop(wait: Bool = false) {
        errPipe.fileHandleForReading.readabilityHandler = nil
        onExit = nil   // (it ends because it was asked to: nothing to show)
        guard process.isRunning else { return }
        process.terminate()
        guard engine == "rust" else { return }
        let engineProcess = process
        let byForce: () -> Void = {
            guard engineProcess.isRunning else { return }
            kill(-engineProcess.processIdentifier, SIGKILL)
            kill(engineProcess.processIdentifier, SIGKILL)
        }
        guard wait else {
            DispatchQueue.global().asyncAfter(deadline: .now() + ServerProcess.stopSeconds, execute: byForce)
            return
        }
        let limit = Date().addingTimeInterval(ServerProcess.stopSeconds)
        while engineProcess.isRunning && Date() < limit {
            RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.02))
        }
        byForce()
    }
}

// MARK: - App

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKUIDelegate, WKNavigationDelegate, WKScriptMessageHandler {
    var window: NSWindow!
    var webView: WKWebView!
    var server: ServerProcess?
    var projectDir: URL?
    // what the page says runs (window.oncemoreBusy(), posted to oncemoreBusy)
    var busyText: String?
    var busyLang = ""
    var stopConfirmed = false
    var leaving = false          // (the person said yes: the window may go)
    var awake: NSObjectProtocol?
    var pendingProject: URL?     // (a project opened from the Finder before launch ended)
    let smokeResult = ProcessInfo.processInfo.environment["ONCEMORE_SMOKE_RESULT"]
    let lastProjectKey = "lastProjectFolder"

    func applicationDidFinishLaunching(_ notification: Notification) {
        buildMenu(from: AppDelegate.startMenus)
        let config = WKWebViewConfiguration()
        // (Try the disc plays a title by itself, with its sound; DECISIONS §456)
        config.mediaTypesRequiringUserActionForPlayback = []
        // kept between launches (the page's preferences are also kept by the
        // engine, as the page's address changes each launch: §187)
        config.websiteDataStore = .default()
        // the page posts its menu bar (and the project it switched to) here,
        // whether a long job runs, and when one ends
        config.userContentController.add(self, name: "oncemoreMenu")
        config.userContentController.add(self, name: "oncemoreProject")
        config.userContentController.add(self, name: "oncemoreBusy")
        config.userContentController.add(self, name: "oncemoreNotify")
        config.userContentController.add(self, name: "oncemoreSettings")
        // and whether it is dark or light, for the title bar (§495)
        config.userContentController.add(self, name: "oncemoreLook")
        // the page hides its own menu bar inside the app (this one has a real one)
        config.applicationNameForUserAgent = "OncemoreApp"
        webView = WKWebView(frame: NSRect(x: 0, y: 0, width: 1400, height: 880), configuration: config)
        webView.uiDelegate = self
        webView.navigationDelegate = self
        webView.allowsMagnification = true
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1400, height: 880),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "oncemore"
        window.minSize = NSSize(width: 960, height: 600)
        window.delegate = self
        window.contentView = webView
        setLook("dark")
        window.center()
        window.setFrameAutosaveName("OncemoreMain")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        showMessage("oncemore", L("Starting…", "起動しています…"))

        let env = ProcessInfo.processInfo.environment
        if let url = pendingProject {
            pendingProject = nil
            open(project: url)
        } else if let p = env["ONCEMORE_PROJECT"] {
            open(project: URL(fileURLWithPath: p))
        } else if let last = UserDefaults.standard.string(forKey: lastProjectKey),
                  FileManager.default.fileExists(atPath: last) {
            open(project: URL(fileURLWithPath: last))
        } else {
            DispatchQueue.main.async { self.newProject(nil) }
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ notification: Notification) {
        server?.stop(wait: true)
        setBusy(nil)
    }

    // MARK: a job running (§187)

    // ⌘Q: asked first while a build, transcode or burn runs (Cancel is the
    // default), then the page saves what is not saved (§199)
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        if leaving || smokeResult != nil || window == nil { return .terminateNow }
        confirmLeave(quit: true) { ok in
            if ok { self.leaving = true }
            NSApp.reply(toApplicationShouldTerminate: ok)
        }
        return .terminateLater
    }

    // the window's close button and ⌘W (closing it quits the app)
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        if leaving || smokeResult != nil { return true }
        confirmLeave(quit: true) { ok in
            guard ok else { return }
            self.leaving = true
            sender.close()
        }
        return false
    }

    // Before the page goes (quit, close, another project): a job running is
    // asked about, then the page saves (flushPage); `then(true)` lets it go.
    func confirmLeave(quit: Bool, _ then: @escaping (Bool) -> Void) {
        let save = { self.flushPage(quit: quit, then) }
        if stopConfirmed || busyText == nil { return save() }
        confirmStop(quit: quit) { ok in if ok { save() } else { then(false) } }
    }

    // The page's window.oncemoreFlush() (§192) saves what is not saved and
    // answers true (all saved) or false. callAsyncJavaScript (macOS 11+)
    // waits for its promise; no answer within a few seconds counts as false.
    // On false the person chooses: keep the window (the default) or go
    // anyway (DECISIONS §199).
    static let flushSeconds = 4.0
    func flushPage(quit: Bool, _ then: @escaping (Bool) -> Void) {
        guard let web = webView, web.url?.host == "127.0.0.1" else { return then(true) }
        var answered = false
        let finish: (Bool) -> Void = { saved in
            guard !answered else { return }
            answered = true
            if saved { return then(true) }
            self.askUnsaved(quit: quit, then)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + AppDelegate.flushSeconds) { finish(false) }
        web.callAsyncJavaScript("return window.oncemoreFlush ? await window.oncemoreFlush() : true",
                                arguments: [:], in: nil, in: .page) { result in
            DispatchQueue.main.async {
                if case .success(let value) = result { finish((value as? Bool) ?? false) } else { finish(false) }
            }
        }
    }

    // "Some changes are not saved." in the page's language (else the Mac's)
    func askUnsaved(quit: Bool, _ then: @escaping (Bool) -> Void) {
        let ja = busyLang.isEmpty ? japanese : busyLang.hasPrefix("ja")
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = ja ? "変更の一部を保存できていません。" : "Some changes are not saved."
        alert.informativeText = ja
            ? "ウインドウに残して、保存できない理由（ウインドウ上部の表示）を確かめてください。"
            : "Keep the window open and see why it could not save (the bar at the top of the window)."
        alert.addButton(withTitle: ja ? "ウインドウに残る" : "Keep Window Open")     // the first: Return
        let go = alert.addButton(withTitle: quit ? (ja ? "保存せずに終了" : "Quit Anyway")
                                                 : (ja ? "保存せずに開く" : "Open Anyway"))
        go.keyEquivalent = ""
        go.hasDestructiveAction = true
        window.makeKeyAndOrderFront(nil)
        alert.beginSheetModal(for: window) { resp in then(resp == .alertSecondButtonReturn) }
    }

    // "A build is running. Quit and stop it?" in the page's language (else the Mac's)
    func confirmStop(quit: Bool, _ then: @escaping (Bool) -> Void) {
        guard let what = busyText else { return then(true) }
        let ja = busyLang.isEmpty ? japanese : busyLang.hasPrefix("ja")
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = quit
            ? (ja ? "ビルド中です。終了して中止しますか？" : "A build is running. Quit and stop it?")
            : (ja ? "ビルド中です。中止して別のプロジェクトを開きますか？" : "A build is running. Stop it and open another project?")
        alert.informativeText = what
        alert.addButton(withTitle: ja ? "キャンセル" : "Cancel")     // the first: Return
        let stop = alert.addButton(withTitle: quit ? (ja ? "終了" : "Quit") : (ja ? "中止して開く" : "Stop and Open"))
        stop.keyEquivalent = ""
        stop.hasDestructiveAction = true
        window.makeKeyAndOrderFront(nil)
        alert.beginSheetModal(for: window) { resp in then(resp == .alertSecondButtonReturn) }
    }

    // While a job runs the Mac does not sleep when idle (the display may).
    func setBusy(_ text: String?) {
        busyText = text
        if text != nil, awake == nil {
            awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled],
                                                          reason: "oncemore is building a disc")
        } else if text == nil, let a = awake {
            ProcessInfo.processInfo.endActivity(a)
            awake = nil
        }
    }

    // A long job ended: when oncemore is not the app in front, a notification
    // (permission asked the first time), a badge on the Dock icon and a bounce.
    func notifyJobEnded(title: String, body: String) {
        if NSApp.isActive { return }
        NSApp.dockTile.badgeLabel = "1"
        NSApp.requestUserAttention(.informationalRequest)
        guard Bundle.main.bundleIdentifier != nil else { return }   // (a bare development build)
        let center = UNUserNotificationCenter.current()
        center.requestAuthorization(options: [.alert, .sound]) { granted, _ in
            guard granted else { return }
            let content = UNMutableNotificationContent()
            content.title = title
            content.body = body
            content.sound = .default
            center.add(UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: nil))
        }
    }

    func applicationDidBecomeActive(_ notification: Notification) {
        NSApp.dockTile.badgeLabel = nil
    }

    // A project folder, or its project.oncemore.json, dropped on the Dock icon
    // or opened with "Open With" (the app is only an alternative handler for
    // folders and JSON files: it never takes them over; §187), and a project
    // folder named *.oncemore, a package of the app's own type, double-clicked
    // in the Finder (§212). (A package's URL need not end in a slash.)
    func application(_ application: NSApplication, open urls: [URL]) {
        guard let url = urls.first else { return }
        var dir = url
        let isDir = (try? url.resourceValues(forKeys: [.isDirectoryKey]))?.isDirectory ?? url.hasDirectoryPath
        if !isDir {
            guard url.lastPathComponent == "project.oncemore.json" else { return refuseOpen(url) }
            dir = url.deletingLastPathComponent()
        }
        guard FileManager.default.fileExists(atPath: dir.appendingPathComponent("project.oncemore.json").path) else {
            return refuseOpen(url)
        }
        if window == nil { pendingProject = dir; return }
        confirmLeave(quit: false) { ok in if ok { self.open(project: dir) } }
    }

    func refuseOpen(_ url: URL) {
        let alert = NSAlert()
        alert.messageText = L("“\(url.lastPathComponent)” is not an oncemore project.",
                              "「\(url.lastPathComponent)」は oncemore のプロジェクトではありません。")
        alert.informativeText = L("Open a folder with project.oncemore.json, or that file.",
                                  "project.oncemore.json のあるフォルダか、そのファイルを開いてください。")
        if let w = window { alert.beginSheetModal(for: w) { _ in } } else { alert.runModal() }
    }

    // MARK: projects

    func open(project url: URL) {
        server?.onExit = nil
        server?.stop()
        setBusy(nil)
        try? FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        noteProject(url)
        showMessage(url.lastPathComponent, L("Starting the oncemore engine…", "oncemore のエンジンを起動しています…"))
        let s = ServerProcess(projectDir: url)
        s.onURL = { [weak self] link in
            self?.webView.load(URLRequest(url: link))
        }
        s.onExit = { [weak self] status, log in
            self?.setBusy(nil)
            self?.showError(L("The oncemore engine stopped (exit code \(status)).",
                              "oncemore のエンジンが止まりました（終了コード \(status)）。"), log)
        }
        server = s
        do {
            try s.start()
        } catch {
            showError(L("Could not start the oncemore engine.", "oncemore のエンジンを起動できませんでした。"), "\(error)")
        }
    }

    // the project being worked on (also after the page's Open recent / Save as)
    func noteProject(_ url: URL) {
        projectDir = url
        UserDefaults.standard.set(url.path, forKey: lastProjectKey)
        NSDocumentController.shared.noteNewRecentDocumentURL(url)
        window.title = url.lastPathComponent
        window.representedURL = url
    }

    @objc func openProject(_ sender: Any?) {
        confirmLeave(quit: false) { ok in if ok { self.chooseProject() } }
    }

    func chooseProject() {
        let panel = NSOpenPanel()
        panel.message = L("Choose a project folder (a folder with project.oncemore.json, or an empty one)",
                          "プロジェクトのフォルダを選んでください（project.oncemore.json のあるフォルダか、空のフォルダ）")
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        // (a project folder named *.oncemore is a package, which the panel
        // would otherwise show as a file that cannot be chosen; §212)
        panel.treatsFilePackagesAsDirectories = true
        panel.canCreateDirectories = true
        panel.allowsMultipleSelection = false
        panel.beginSheetModal(for: window) { [weak self] resp in
            if resp == .OK, let url = panel.url { self?.open(project: url) }
        }
    }

    @objc func newProject(_ sender: Any?) {
        confirmLeave(quit: false) { ok in if ok { self.nameNewProject() } }
    }

    func nameNewProject() {
        let panel = NSSavePanel()
        panel.message = L("Name the new DVD project folder", "新しい DVD プロジェクトのフォルダ名を付けてください")
        panel.nameFieldStringValue = L("My DVD", "マイ DVD")
        panel.canCreateDirectories = true
        panel.beginSheetModal(for: window) { [weak self] resp in
            guard resp == .OK, let url = panel.url else { return }
            // (macOS has asked whether to replace that folder. A project in it never is, and opened now
            // it would look like the new one: said, with both ways on, as in the page; §510)
            if FileManager.default.fileExists(atPath: url.appendingPathComponent("project.oncemore.json").path) {
                self?.sayNameTaken(url)
            } else {
                self?.open(project: url)
            }
        }
    }

    func sayNameTaken(_ url: URL) {
        let alert = NSAlert()
        alert.messageText = L("A project named “\(url.lastPathComponent)” is there already.",
                              "「\(url.lastPathComponent)」という名前のプロジェクトがもうあります。")
        alert.informativeText = L("Nothing was replaced. Give the new project another name, or open that one.",
                                  "何も置き換えていません。別の名前を付けるか、そのプロジェクトを開いてください。")
        alert.addButton(withTitle: L("Another Name…", "別の名前を付ける…"))     // the first: Return
        alert.addButton(withTitle: L("Open That Project", "そのプロジェクトを開く"))
        alert.beginSheetModal(for: window) { [weak self] resp in
            if resp == .alertSecondButtonReturn { self?.open(project: url) } else { self?.nameNewProject() }
        }
    }

    @objc func revealProject(_ sender: Any?) {
        if let dir = projectDir { NSWorkspace.shared.activateFileViewerSelecting([dir]) }
    }

    @objc func reloadPage(_ sender: Any?) { webView.reload() }

    // Menu items that act on the project run the page's own commands (the
    // same ones as its menu bar, right-click menus and shortcuts).
    @objc func runWebCommand(_ sender: NSMenuItem) {
        guard let id = sender.representedObject as? String, id.allSatisfy({ $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "_") }) else { return }
        webView?.evaluateJavaScript("window.oncemoreCommand && window.oncemoreCommand('\(id)')", completionHandler: nil)
    }

    // Undo / Redo: text editing inside a field something was typed in, otherwise the project's history
    @objc func webUndo(_ sender: Any?) { webEdit("undo", "undo") }
    @objc func webRedo(_ sender: Any?) { webEdit("redo", "redo") }
    // Select All: the text in a field, otherwise every object of the menu being edited
    @objc func webSelectAll(_ sender: Any?) { webEdit("selectAll", "select_all") }
    func webEdit(_ what: String, _ command: String) {
        let js = """
        (function () { var a = document.activeElement;
          if (a && (a.tagName === 'INPUT' || a.tagName === 'TEXTAREA' || a.isContentEditable) && !(window.oncemoreIdle && window.oncemoreIdle('\(command)'))) document.execCommand('\(what)');
          else if (window.oncemoreCommand) window.oncemoreCommand('\(command)'); })()
        """
        webView?.evaluateJavaScript(js, completionHandler: nil)
    }

    // MARK: WKScriptMessageHandler

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "oncemoreMenu", let text = message.body as? String,
           let data = text.data(using: .utf8),
           let spec = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] {
            buildMenu(from: spec)
        } else if message.name == "oncemoreSettings", message.body as? String == "microphone" {
            openMicrophoneSettings()
        } else if message.name == "oncemoreProject", let path = message.body as? String, path.hasPrefix("/") {
            noteProject(URL(fileURLWithPath: path))
        } else if message.name == "oncemoreLook", let look = message.body as? String {
            setLook(look)
        } else if message.name == "oncemoreBusy" || message.name == "oncemoreNotify",
                  let text = message.body as? String, let data = text.data(using: .utf8),
                  let info = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] {
            if message.name == "oncemoreBusy" {
                // {busy, text, lang}: a job started or ended
                busyLang = info["lang"] as? String ?? ""
                let what = info["text"] as? String ?? ""
                setBusy((info["busy"] as? Bool ?? false) ? (what.isEmpty ? "oncemore" : what) : nil)
            } else {
                // {title, body}: a build, transcode or burn ended
                notifyJobEnded(title: info["title"] as? String ?? "oncemore", body: info["body"] as? String ?? "")
            }
        }
    }

    /// The window in the page's look: its title bar and its dialogs would follow the system, and a dark
    /// page on a light Mac had a white bar over it. "auto": the window has none of its own, so the page inside
    /// is told the system's. The ground is the page's (tokens.css, --c-bg-0).
    func setLook(_ look: String) {
        window.appearance = look == "auto" ? nil : NSAppearance(named: look == "light" ? .aqua : .darkAqua)
        window.backgroundColor = NSColor(name: nil) { appearance in
            appearance.bestMatch(from: [.aqua, .darkAqua]) == .aqua
                ? NSColor(srgbRed: 0xd3 / 255.0, green: 0xd3 / 255.0, blue: 0xd7 / 255.0, alpha: 1)
                : NSColor(srgbRed: 0x08 / 255.0, green: 0x08 / 255.0, blue: 0x09 / 255.0, alpha: 1)
        }
    }

    // MARK: messages

    func showMessage(_ title: String, _ body: String) {
        let html = """
        <html><body style="background:#0b0b0d;color:#ededf0;font-family:-apple-system,sans-serif;
        display:flex;align-items:center;justify-content:center;height:100vh;margin:0">
        <div style="text-align:center"><div style="font-size:22px;font-weight:600">
        \(escape(title))</div>
        <p style="color:#a6a6ad">\(escape(body))</p></div></body></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
    }

    // the last lines the engine wrote: its own reason for stopping
    static func reason(_ log: String) -> String {
        let lines = log.split(whereSeparator: \.isNewline).map(String.init)
            .filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }
        return lines.suffix(12).joined(separator: "\n")
    }

    // the ffmpeg advice only when the engine's words are about ffmpeg
    static func aboutFfmpeg(_ log: String) -> Bool {
        let l = log.lowercased()
        return l.contains("ffmpeg") || l.contains("ffprobe") || l.contains("drawtext")
    }

    func showError(_ message: String, _ detail: String) {
        let reason = AppDelegate.reason(detail)
        let ffmpeg = AppDelegate.aboutFfmpeg(detail) ? L("""
        <p>oncemore needs ffmpeg (with drawtext). The app carries its own; if it is
        missing or damaged, download the app again, or install ffmpeg with Homebrew:</p>
        <pre style="background:#000;padding:12px;border-radius:6px">brew install ffmpeg-full</pre>
        """, """
        <p>oncemore には ffmpeg（drawtext 付き）が必要です。アプリに同梱していますが、見つからないか
        壊れているときは、アプリをダウンロードし直すか、Homebrew で ffmpeg を入れてください：</p>
        <pre style="background:#000;padding:12px;border-radius:6px">brew install ffmpeg-full</pre>
        """) : ""
        let html = """
        <html><body style="background:#0b0b0d;color:#ededf0;font-family:-apple-system,sans-serif;padding:40px">
        <h2 style="color:#ff6b76">\(escape(message))</h2>
        <h3>\(L("What the engine said", "エンジンからのメッセージ"))</h3>
        <pre style="white-space:pre-wrap;background:#000;padding:12px;border-radius:6px" id="reason">\(escape(reason.isEmpty ? L("(nothing)", "（なし）") : reason))</pre>
        \(ffmpeg)
        <p>\(L("Then choose File › Open Project… again.", "そのあと、ファイル › プロジェクトを開く… をもう一度選んでください。"))</p>
        <details><summary>\(L("Full log", "ログ全体"))</summary>
        <pre style="white-space:pre-wrap;color:#a6a6ad;font-size:11px">\(escape(String(detail.suffix(4000))))</pre></details>
        </body></html>
        """
        webView.loadHTMLString(html, baseURL: nil)
        if let path = smokeResult {
            try? "{\"error\": true}".write(toFile: path, atomically: true, encoding: .utf8)
            NSApp.terminate(nil)
        }
    }

    func escape(_ s: String) -> String {
        s.replacingOccurrences(of: "&", with: "&amp;").replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;")
    }

    // MARK: WKNavigationDelegate

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if url.scheme == "about" || (url.host == "127.0.0.1" && url.scheme == "http") {
            return decisionHandler(.allow)
        }
        if url.scheme == "https" || url.scheme == "http" {
            NSWorkspace.shared.open(url)   // links to the outside world open in the browser
        }
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard let path = smokeResult, webView.url?.host == "127.0.0.1" else { return }
        // smoke test: wait for the app to render, do what the script says when there is one
        // (macos/app_tour.js: a disc made, stopped and made again on the app's own buttons),
        // report what it shows, quit
        DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
            guard let file = ProcessInfo.processInfo.environment["ONCEMORE_SMOKE_SCRIPT"] else { return self.smokeReport(path, [:]) }
            guard let script = try? String(contentsOfFile: file, encoding: .utf8) else {
                return self.smokeReport(path, ["script": ["failed": "cannot read \(file)"]])
            }
            webView.callAsyncJavaScript(script, arguments: [:], in: nil, in: .page) { result in
                DispatchQueue.main.async {
                    switch result {
                    case .success(let value):
                        let said = (value as? String).flatMap { $0.data(using: .utf8) }.flatMap { try? JSONSerialization.jsonObject(with: $0) }
                        self.smokeReport(path, ["script": said ?? ["failed": "the script gave no JSON"]])
                    case .failure(let error):
                        self.smokeReport(path, ["script": ["failed": "\(error)"]])
                    }
                }
            }
        }
    }

    func smokeReport(_ path: String, _ more: [String: Any]) {
        let js = """
        JSON.stringify({disc: document.querySelector('#disc-name') ? document.querySelector('#disc-name').textContent : null,
          navItems: document.querySelectorAll('.nav-item').length,
          stage: !!document.querySelector('.stage'),
          recorder: [window.isSecureContext, !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia),
            typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported('audio/mp4')],
          status: document.querySelector('#statusbar') ? document.querySelector('#statusbar').textContent : null})
        """
        webView.evaluateJavaScript(js) { result, error in
            var said = (result as? String).flatMap { $0.data(using: .utf8) }
                .flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] } ?? ["jsError": error.map { "\($0)" } ?? "none"]
            // the engine the app started, and where its page came from (§418)
            said["engine"] = self.server?.engine ?? "none"
            said["page"] = self.webView.url.map { "\($0.scheme ?? "")://\($0.host ?? ""):\($0.port ?? 0)" } ?? ""
            // and the menu bar the page made
            said["menus"] = (NSApp.mainMenu?.items ?? []).compactMap { $0.submenu?.title }
            for (key, value) in more { said[key] = value }
            let data = (try? JSONSerialization.data(withJSONObject: said, options: [.sortedKeys])) ?? Data("{\"error\": true}".utf8)
            try? data.write(to: URL(fileURLWithPath: path), options: .atomic)
            NSApp.terminate(nil)
        }
    }

    // MARK: WKUIDelegate (file picker, alert, confirm)

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        panel.beginSheetModal(for: window) { resp in
            completionHandler(resp == .OK ? panel.urls : nil)
        }
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.beginSheetModal(for: window) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: L("OK", "OK"))
        alert.addButton(withTitle: L("Cancel", "キャンセル"))
        alert.beginSheetModal(for: window) { resp in completionHandler(resp == .alertFirstButtonReturn) }
    }

    // MARK: the microphone (a voice recorded over a title; DECISIONS §493)

    // WebKit asks this when the page calls getUserMedia. The app's own page gets the microphone without a second
    // question: macOS asks the person itself, once, with NSMicrophoneUsageDescription. Never the camera.
    @available(macOS 12.0, *)
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        decisionHandler(type == .microphone && origin.host == "127.0.0.1" ? .grant : .deny)
    }

    // System Settings, Privacy & Security, Microphone: a no is changed there
    func openMicrophoneSettings() {
        if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone") {
            NSWorkspace.shared.open(url)
        }
    }

    // MARK: menu

    // The menu bar is the page's own (window.oncemoreMenuSpec): it posts the
    // menus, in the language it shows, whenever what they can do changes, and
    // they are made again here. Until the page is there: the few items that
    // need no page.
    static let startMenus: [[String: Any]] = [
        ["title": L("File", "ファイル"), "role": "file", "items": [
            ["id": "new_project", "label": L("New Project…", "新規プロジェクト…"), "key": "mod+n"],
            ["id": "open_project", "label": L("Open Project…", "プロジェクトを開く…"), "key": "mod+o"], "-",
            ["id": "close_window", "label": L("Close Window", "ウインドウを閉じる"), "key": "mod+w"]] as [Any]],
        ["title": L("Edit", "編集"), "role": "edit", "items": [
            ["id": "undo", "label": L("Undo", "取り消す"), "key": "mod+z"], ["id": "redo", "label": L("Redo", "やり直す"), "key": "mod+shift+z"], "-",
            ["id": "cut", "label": L("Cut", "カット"), "key": "mod+x"], ["id": "copy", "label": L("Copy", "コピー"), "key": "mod+c"],
            ["id": "paste", "label": L("Paste", "ペースト"), "key": "mod+v"], ["id": "select_all", "label": L("Select All", "すべてを選択"), "key": "mod+a"]] as [Any]],
        ["title": L("Window", "ウインドウ"), "role": "window", "items": [
            ["id": "reload", "label": L("Reload", "再読み込み"), "key": "mod+r"], ["id": "full_screen", "label": L("Enter Full Screen", "フルスクリーンにする"), "key": "mod+ctrl+f"], "-",
            ["id": "minimize", "label": L("Minimize", "しまう"), "key": "mod+m"], ["id": "zoom_window", "label": L("Zoom", "拡大／縮小")]] as [Any]],
    ]

    // items the app does itself (the rest run the page's commands); the
    // text-editing ones also work in the page's text fields, so stay enabled
    struct Native { let action: Selector; let own: Bool; let text: Bool }
    lazy var natives: [String: Native] = [
        "new_project": Native(action: #selector(AppDelegate.newProject(_:)), own: true, text: false),
        "open_project": Native(action: #selector(AppDelegate.openProject(_:)), own: true, text: false),
        "reveal": Native(action: #selector(AppDelegate.revealProject(_:)), own: true, text: false),
        "close_window": Native(action: #selector(NSWindow.performClose(_:)), own: false, text: true),
        "undo": Native(action: #selector(AppDelegate.webUndo(_:)), own: true, text: true),
        "redo": Native(action: #selector(AppDelegate.webRedo(_:)), own: true, text: true),
        "cut": Native(action: #selector(NSText.cut(_:)), own: false, text: true),
        "copy": Native(action: #selector(NSText.copy(_:)), own: false, text: true),
        "paste": Native(action: #selector(NSText.paste(_:)), own: false, text: true),
        "select_all": Native(action: #selector(AppDelegate.webSelectAll(_:)), own: true, text: true),
        "reload": Native(action: #selector(AppDelegate.reloadPage(_:)), own: true, text: true),
        "full_screen": Native(action: #selector(NSWindow.toggleFullScreen(_:)), own: false, text: true),
        "minimize": Native(action: #selector(NSWindow.performMiniaturize(_:)), own: false, text: true),
        "zoom_window": Native(action: #selector(NSWindow.performZoom(_:)), own: false, text: true),
    ]

    // "mod+shift+z" -> ("z", ⌘⇧); keys without ⌘ or ⌥ (Space, Delete, V…) stay
    // the page's, so typing in its fields is never taken by a menu
    func keyEquivalent(_ spec: String) -> (String, NSEvent.ModifierFlags) {
        let parts = spec == "+" ? ["+"] : spec.components(separatedBy: "+")
        guard parts.count > 1, let key = parts.last, key.count == 1 else { return ("", []) }
        var mods: NSEvent.ModifierFlags = []
        if parts.contains("mod") { mods.insert(.command) }
        if parts.contains("shift") { mods.insert(.shift) }
        if parts.contains("alt") { mods.insert(.option) }
        if parts.contains("ctrl") { mods.insert(.control) }
        guard mods.contains(.command) || mods.contains(.option) else { return ("", []) }
        return (key, mods)
    }

    func menuItem(_ entry: Any) -> NSMenuItem {
        guard let d = entry as? [String: Any] else { return .separator() }
        let label = d["label"] as? String ?? ""
        let id = d["id"] as? String ?? ""
        let disabled = d["disabled"] as? Bool ?? false
        if let sub = d["sub"] as? [Any] {
            let item = NSMenuItem(title: label, action: nil, keyEquivalent: "")
            let menu = NSMenu(title: label)
            menu.autoenablesItems = false
            sub.forEach { menu.addItem(menuItem($0)) }
            item.submenu = menu
            item.isEnabled = !disabled
            if disabled, let why = d["why"] as? String, !why.isEmpty { item.toolTip = why }
            return item
        }
        let (key, mods) = keyEquivalent(d["key"] as? String ?? "")
        let item: NSMenuItem
        if let n = natives[id] {
            item = NSMenuItem(title: label, action: n.action, keyEquivalent: key)
            item.target = n.own ? self : nil
            item.isEnabled = n.text || !disabled
        } else {
            item = NSMenuItem(title: label, action: #selector(runWebCommand(_:)), keyEquivalent: key)
            item.target = self
            item.representedObject = id
            item.isEnabled = !disabled
        }
        item.keyEquivalentModifierMask = mods
        item.state = (d["checked"] as? Bool ?? false) ? .on : .off
        // (a greyed command says why, when the page knows)
        if disabled, let why = d["why"] as? String, !why.isEmpty { item.toolTip = why }
        return item
    }

    func buildMenu(from spec: [[String: Any]]) {
        let main = NSMenu()
        func mi(_ title: String, _ action: Selector?, _ key: String, _ mods: NSEvent.ModifierFlags = .command) -> NSMenuItem {
            let item = NSMenuItem(title: title, action: action, keyEquivalent: key)
            item.keyEquivalentModifierMask = mods
            return item
        }
        let appMenu = NSMenu(title: "oncemore")
        let appItems: [NSMenuItem] = [mi(L("About oncemore", "oncemore について"), #selector(NSApplication.orderFrontStandardAboutPanel(_:)), ""),
         .separator(),
         mi(L("Hide oncemore", "oncemore を隠す"), #selector(NSApplication.hide(_:)), "h"),
         mi(L("Hide Others", "ほかを隠す"), #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
         mi(L("Show All", "すべてを表示"), #selector(NSApplication.unhideAllApplications(_:)), ""),
         .separator(),
         mi(L("Quit oncemore", "oncemore を終了"), #selector(NSApplication.terminate(_:)), "q")]
        appItems.forEach { appMenu.addItem($0) }
        let appItem = NSMenuItem()
        appItem.submenu = appMenu
        main.addItem(appItem)
        for entry in spec {
            guard let title = entry["title"] as? String, let items = entry["items"] as? [Any] else { continue }
            let menu = NSMenu(title: title)
            menu.autoenablesItems = false
            items.forEach { menu.addItem(menuItem($0)) }
            let top = NSMenuItem()
            top.submenu = menu
            main.addItem(top)
            switch entry["role"] as? String ?? "" {
            case "window": NSApp.windowsMenu = menu
            case "help": NSApp.helpMenu = menu
            default: break
            }
        }
        NSApp.mainMenu = main
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
