"""The keyboard and the Finder (DECISIONS §212): Shift+F10 and the
ContextMenu key open the right-click menu of what is chosen; the Project
panel's rows are one Tab stop whose chosen row takes focus (↑ / ↓, Home /
End, Enter, Delete); a project folder named *.oncemore is a package the Mac
app opens from a double-click in the Finder."""

import os
import plistlib
import shutil
import tempfile
import unittest

from .test_gui import GuiServer, MEDIA_TOOLS, _chromium
from .test_mac_basics import read, swift_func

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

ROW = "#sidebar .nav-item[data-view], #sidebar .media-item[data-media]"


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
@unittest.skipUnless(MEDIA_TOOLS, "needs ffmpeg")
class TestKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception:
            exe = _chromium()
            if not exe:
                cls.pw.stop()
                raise unittest.SkipTest("no Chromium for Playwright")
            cls.browser = cls.pw.chromium.launch(executable_path=exe)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def open(self, width=1280, height=720):
        d = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-k171-"))
        self.addCleanup(shutil.rmtree, d, True)
        s = GuiServer(d)
        self.addCleanup(s.close)
        page = self.browser.new_page(viewport={"width": width, "height": height},
                                     device_scale_factor=1, locale="en-US")
        self.addCleanup(page.close)
        self.errors, self.dialogs = [], []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("dialog", lambda dl: (self.dialogs.append(dl.message), dl.accept()))
        page.goto(f"{s.base}/#token={s.app.token}")
        page.locator("#np-label").wait_for()
        page.click("#np-sample")
        page.locator(".nav-item[data-view=title][data-id=t2]").wait_for(timeout=120000)
        return s, page

    def active(self, page):
        """What has focus: a row's view:id or file, a menu item's label, or an id."""
        return page.evaluate("""() => { const a = document.activeElement;
          if (!a) return null;
          if (a.closest('.popup')) return 'item:' + a.querySelector('.lbl').textContent;
          if (a.dataset.media) return 'media:' + a.dataset.media;
          if (a.dataset.view) return a.dataset.view + ':' + a.dataset.id;
          return a.id || a.textContent.trim(); }""")

    def tab_into_list(self, page):
        page.focus("#left-tabs button:has-text('Project')")
        for _ in range(12):
            page.keyboard.press("Tab")
            if page.evaluate("(sel) => !!document.activeElement.matches(sel)", ROW):
                return
        self.fail(f"Tab never reached a row of the Project panel (at {self.active(page)})")

    def test_rows_are_one_tab_stop(self):
        s, page = self.open()
        page.click(".nav-item[data-view=title][data-id=t1]")
        self.tab_into_list(page)
        # the chosen row takes focus; it alone is in the Tab order
        self.assertEqual(self.active(page), "title:t1")
        self.assertEqual(page.evaluate("(sel) => [...document.querySelectorAll(sel)]"
                                       ".filter((r) => r.tabIndex === 0).length", ROW), 1)
        # ↓ / ↑ move focus with the choice
        page.keyboard.press("ArrowDown")
        page.locator(".nav-item.active[data-view=title][data-id=t2]").wait_for(timeout=5000)
        self.assertEqual(self.active(page), "title:t2")
        page.keyboard.press("ArrowUp")
        self.assertEqual(self.active(page), "title:t1")
        # Home / End: the first and the last row
        page.keyboard.press("End")
        last = page.evaluate("(sel) => { const r = [...document.querySelectorAll(sel)].pop();"
                             " return r.dataset.media ? 'media:' + r.dataset.media : r.dataset.view + ':' + r.dataset.id; }", ROW)
        self.assertEqual(self.active(page), last)
        page.keyboard.press("Home")
        self.assertEqual(self.active(page), "disc:")
        # Tab leaves the list (not the next row)
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Tab")
        self.assertFalse(page.evaluate("(sel) => document.activeElement.matches(sel)", ROW))
        # Shift+Tab comes back to the chosen row
        page.keyboard.press("Shift+Tab")
        self.assertEqual(self.active(page), "title:t1")
        self.assertEqual(self.errors, [])

    def test_enter_and_delete_on_a_row(self):
        s, page = self.open()
        page.click(".nav-item[data-view=title][data-id=t2]")
        self.tab_into_list(page)
        self.assertEqual(self.active(page), "title:t2")
        page.keyboard.press("Enter")
        self.assertEqual(page.evaluate("() => S.sel.view + ':' + S.sel.id"), "title:t2")
        # Delete asks first (the confirmation of the menu's Delete), then deletes
        page.keyboard.press("Delete")
        page.locator(".nav-item[data-view=title][data-id=t2]").wait_for(state="detached", timeout=5000)
        self.assertEqual(len(self.dialogs), 1)
        self.assertIn("Delete", self.dialogs[0])
        # focus stays in the list, on what is chosen now
        self.assertEqual(self.active(page), "disc:")
        self.assertEqual(self.errors, [])

    def check_menu(self, page, row_box, first):
        pop = page.locator(".popup")
        self.assertEqual(pop.count(), 1)
        self.assertEqual(self.active(page), "item:" + first)
        box = pop.bounding_box()
        # by the item: just under it, starting within it
        self.assertLessEqual(abs(box["y"] - (row_box["y"] + row_box["height"])), 4)
        self.assertGreaterEqual(box["x"], row_box["x"] - 1)
        self.assertLess(box["x"], row_box["x"] + row_box["width"])
        items = page.locator(".popup button:not(:disabled) .lbl").all_inner_texts()
        page.keyboard.press("ArrowDown")
        self.assertEqual(self.active(page), "item:" + items[1])
        page.keyboard.press("End")
        self.assertEqual(self.active(page), "item:" + items[-1])
        page.keyboard.press("Home")
        self.assertEqual(self.active(page), "item:" + items[0])

    def test_shift_f10_on_a_row(self):
        s, page = self.open()
        page.click(".nav-item[data-view=title][data-id=t2]")
        self.tab_into_list(page)
        row = page.locator(".nav-item[data-view=title][data-id=t2]").bounding_box()
        page.keyboard.press("Shift+F10")
        self.check_menu(page, row, "Open")
        page.screenshot(path=os.path.join(tempfile.gettempdir(), "oncemore-171-shift-f10.png"))
        # Esc closes it and gives focus back to the row
        page.keyboard.press("Escape")
        self.assertEqual(page.locator(".popup").count(), 0)
        self.assertEqual(self.active(page), "title:t2")
        # Enter on an item runs it: Duplicate
        page.keyboard.press("Shift+F10")
        page.keyboard.press("ArrowDown")
        self.assertEqual(self.active(page), "item:Duplicate")
        n = page.locator(".nav-item[data-view=title]").count()
        page.keyboard.press("Enter")
        self.assertEqual(page.locator(".popup").count(), 0)
        page.wait_for_function(f"() => document.querySelectorAll('.nav-item[data-view=title]').length === {n + 1}")
        self.assertEqual(self.errors, [])

    def test_context_menu_key_on_a_file(self):
        s, page = self.open()
        media = page.locator(".media-item[data-media]").first
        path = media.get_attribute("data-media")
        media.click()
        self.tab_into_list(page)
        self.assertEqual(self.active(page), "media:" + path)
        row = page.locator(f".media-item[data-media='{path}']").bounding_box()
        page.keyboard.press("ContextMenu")
        first = page.locator(".popup button:not(:disabled) .lbl").first.inner_text()
        self.check_menu(page, row, first)
        self.assertIn("Remove from project", page.locator(".popup").inner_text())
        page.keyboard.press("Escape")
        self.assertEqual(self.active(page), "media:" + path)
        self.assertEqual(self.errors, [])

    def test_shift_f10_on_a_menu_object(self):
        s, page = self.open()
        page.click(".nav-item[data-view=menu][data-id=main]")
        btn = page.locator(".stage .el.button").first
        btn.click()
        page.locator("#stage").focus()
        box = btn.bounding_box()
        page.keyboard.press("Shift+F10")
        self.check_menu(page, box, "Choose where it goes…")
        page.screenshot(path=os.path.join(tempfile.gettempdir(), "oncemore-171-stage.png"))
        page.keyboard.press("Escape")
        self.assertEqual(self.active(page), "stage")
        # the browser's own context menu event that follows the key is not a second menu
        page.keyboard.press("Shift+F10")
        page.evaluate("() => document.activeElement.dispatchEvent(new MouseEvent('contextmenu',"
                      " {bubbles: true, cancelable: true, clientX: 5, clientY: 5}))")
        self.assertEqual(page.locator(".popup").count(), 1)
        self.assertEqual(self.active(page), "item:Choose where it goes…")
        self.assertEqual(self.errors, [])


class TestFinderDoubleClick(unittest.TestCase):
    """A folder named *.oncemore is a package of the app's own type: the Finder
    shows it as one document and a double-click opens it in the app."""

    def setUp(self):
        self.swift = read("macos", "Oncemore", "main.swift")
        self.plist = plistlib.loads(read("macos", "Info.plist").replace("@VERSION@", "0")
                                    .replace("@BUILD@", "0").encode())

    def test_the_package_type(self):
        uti = "io.github.kajisho5.oncemore.project"
        exported = self.plist["UTExportedTypeDeclarations"]
        self.assertEqual(len(exported), 1)
        t = exported[0]
        self.assertEqual(t["UTTypeIdentifier"], uti)
        self.assertIn("com.apple.package", t["UTTypeConformsTo"])
        self.assertEqual(t["UTTypeTagSpecification"], {"public.filename-extension": ["oncemore"]})
        docs = {d["LSItemContentTypes"][0]: d for d in self.plist["CFBundleDocumentTypes"]}
        own = docs[uti]
        self.assertEqual(own["LSHandlerRank"], "Owner")       # (the double-click: the app opens it)
        self.assertIs(own["LSTypeIsPackage"], True)
        # folders and JSON files stay only offered (§187)
        self.assertEqual(docs["public.folder"]["LSHandlerRank"], "Alternate")
        self.assertEqual(docs["public.json"]["LSHandlerRank"], "Alternate")
        self.assertIn(uti, read("macos", "build_app.sh"))

    def test_a_package_opens_as_its_folder(self):
        opened = swift_func(self.swift, "func application(_ application: NSApplication, open urls: [URL])")
        # (a package is a folder, whether or not its URL ends in a slash)
        self.assertIn("resourceValues(forKeys: [.isDirectoryKey])", opened)
        self.assertNotIn("if !url.hasDirectoryPath", opened)
        self.assertIn('appendingPathComponent("project.oncemore.json")', opened)
        # File > Open can choose one too (a package is otherwise a file there)
        self.assertIn("panel.treatsFilePackagesAsDirectories = true", swift_func(self.swift, "func chooseProject()"))


if __name__ == "__main__":
    unittest.main()
