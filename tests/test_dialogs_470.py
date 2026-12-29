"""The dialogs, walked (DECISIONS §470): what is seen in one can be pressed, a
greyed button says what it waits for, and nothing sticks out of it. A dialog
added to the app has to be added to DIALOGS too: a test compares them."""
import json
import os
import re
import shutil
import tempfile
import unittest

from tests import press_all, test_gui, test_seen_469
from tests.test_assistant import until

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

APP_JS = os.path.join(os.path.dirname(test_gui.__file__), "..", "oncemore", "gui", "static", "app.js")

# (the texts of a dialog, hints too: only sentences longer than a value are left out)
DEAD = (test_seen_469.DEAD.replace('"body *"', '"#modal-body *"')
        .replace(".hint:not([data-seen]):not(#sim-log), .as-line, .next-step, .popup, h2, .tl-empty, .monitor.empty", "h2, .rt-axis"))
GREY = r"""(root) => [...document.querySelectorAll(root + " button, " + root + " input, " + root + " select, " + root + " textarea")]
  .filter((e) => e.disabled && e.offsetParent && !e.closest("[title]:not([title=''])") && !e.closest(".off"))
  .map((e) => `${(e.id || e.className)}: ${(e.textContent || e.type).trim().slice(0, 60)}`)"""
WIDE = r"""() => [document.querySelector("#modal .modal-card"), ...document.querySelectorAll("#modal .dlg-scroll")]
  .filter((e) => e.scrollWidth > e.clientWidth + 1).map((e) => `${e.className} ${e.scrollWidth} > ${e.clientWidth}`)"""

# words that lie on a picture, a field, a button or other words, where they were not put on purpose (given a place of their
# own on it: position absolute). What is scrolled away does not count, nor the air above and below the letters. Null
# while a picture in sight is on its way: `over` waits for it.
OVER = r"""(root) => {
  const seen = (e, b) => {
    let { left, top, right, bottom } = b;
    for (let p = e; p && p !== document.body; p = p.parentElement) {
      if (getComputedStyle(p).overflow === "visible") continue;
      const c = p.getBoundingClientRect();
      left = Math.max(left, c.left); top = Math.max(top, c.top); right = Math.min(right, c.right); bottom = Math.min(bottom, c.bottom);
    }
    return { left, top, right, bottom };
  };
  const placed = (e, up) => { for (let p = e; p && p !== up; p = p.parentElement) if (/absolute|fixed|sticky/.test(getComputedStyle(p).position)) return true; return false; };
  const both = (a, b) => { let p = a; while (p && !p.contains(b)) p = p.parentElement; return p; };
  const box = document.querySelector(root), words = [], things = [], out = new Set();
  // (the dialog itself is still clear as it opens: only what is clear within it is not seen)
  const shown = (e) => { for (let p = e; p !== box; p = p.parentElement) if (getComputedStyle(p).opacity === "0") return false; return e.checkVisibility({ visibilityProperty: true }); };
  const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
  for (let n; (n = walk.nextNode());) {
    const e = n.parentElement;
    if (!n.data.trim() || !shown(e)) continue;
    const at = document.createRange(); at.selectNodeContents(n);
    for (const b of at.getClientRects()) {
      const air = b.height / 5;
      words.push({ n, e, s: n.data.trim().slice(0, 40), b: seen(e, { left: b.left + 1, right: b.right - 1, top: b.top + air, bottom: b.bottom - air }) });
    }
  }
  for (const e of box.querySelectorAll("img, video, canvas, svg, input, select, textarea, button")) {
    if (!shown(e)) continue;
    const b = seen(e.parentElement, e.getBoundingClientRect());
    if (e.tagName === "IMG" && b.right > b.left && b.bottom >= b.top && b.top < innerHeight && !(e.getAttribute("src") && e.complete)) return null;
    things.push({ e, s: e.id || e.className?.baseVal || e.className || e.tagName, b });
  }
  const on = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 2;
  words.forEach((w, i) => {
    for (const t of things) if (!t.e.contains(w.e) && on(w.b, t.b)) { const up = both(w.e, t.e); if (!placed(w.e, up) && !placed(t.e, up)) out.add(`${w.s} | ${t.s}`); }
    for (const x of words.slice(i + 1)) if (x.n !== w.n && on(w.b, x.b)) { const up = both(w.e, x.e); if (!placed(w.e, up) && !placed(x.e, up)) out.add(`${w.s} | ${x.s}`); }
  });
  return words.some((w) => w.b.right > w.b.left && w.b.bottom > w.b.top) ? [...out] : ["no words seen"];
}"""


def over(page, root):
    return page.wait_for_function(OVER, arg=root).json_value()


T1, MAIN = "select('title', 't1'); ", "select('menu', 'main'); "
UP = "{ latest: '99.0.0', current: S.version, notes: 'x', asset: null }"
# the function that opens it: (what is run, what is there when it is all drawn)
DIALOGS = {
    "askJoin": [("askJoin({source:'media/one.mp4', transition_duration:1.2}, 'media/two.mp4')", "#join-keep")],
    "playlistSample": [(T1 + "playlistSample(curTitle(), {start:0,end:2}, false)", "#pl-movie")],
    "copyButtonStyle": [(MAIN + "copyButtonStyle(curMenu(), curMenu().buttons[0])", "#copy-btn-ok")],
    "buttonInkBox": [(MAIN + "buttonInkBox(curMenu(), {...curMenu().buttons[0],highlight:'frame'})", "#ink-states")],
    "thumbnailGridBox": [(MAIN + "thumbnailGridBox({...curMenu(), buttons:[0,1].map(i=>({label:'Test',id:'b'+i,x:60+250*i,y:200,thumbnail:{x:60+250*i,y:60,w:150,h:120}}))})", "#grid-apply")],
    "renderSlideshow": [("select('title','t3'); $('[data-sl-check]').click(); document.querySelectorAll('[data-sl-apply]')[1].click()", "#ss-apply-ok")],
    "renderStatus": [("S.check = { ...(S.check || {}), warnings: ['A warning'] }; renderStatus(); $('#st-warnings').click()", ".issues li")],
    "showIssues": [("""showIssues([{ path: 'titles[0].source', message: 'x' }, { path: 'menus[0].buttons[1]', message: 'y' }, { path: 'disc.label', message: 'z' },
                      { path: 'titles[0].chapters[1]', code: 'chapter_past_end', params: { end: '5' }, message: 'past' }])""", "[data-past-open]")],
    "quickDiscBox": [("{ const p = S.project; S.project = null; quickDiscBox(); S.project = p; }", "#qd-go"),
                     ("{ const p = S.project; S.project = null; quickDiscBox([new File(['x'], 'one.mp4')]); S.project = p; }", "#qd-go:not([disabled])")],
    "encodePresetsBox": [("encodePresetsBox('t1')", ".ep-row [data-seen]")],
    "slideshowPickBox": [("slideshowPickBox(['media/photo.png']); $('#ss-pick-none').click()", "#ss-pick-ok[disabled]")],
    "addMenu": [("addMenu()", "#modal h2")],
    "newGuideBox": [(MAIN + "newGuideBox()", "#modal input")],
    "pickMenuPicture": [(MAIN + "pickMenuPicture()", "#modal img")],
    "joinFilesBox": [("joinFilesBox(['media/one.mp4', 'media/two.mp4'])", "[data-join]")],
    "runCheck": [("runCheck()", ".budget-table")],
    "splitDisc": [("splitDisc()", "#split-go")],
    "preferencesBox": [("preferencesBox()", "#pref-cache")],
    "aboutBox": [("aboutBox()", "#about-sponsor")],
    "shortcutsSheet": [("shortcutsSheet()", ".shortcuts tr")],
    "folderBox": [(f"folderBox('{m}')", ".fb-item, #fb-list .hint") for m in ("new", "open", "save_as", "queue")],
    "burnImageBox": [("burnImageBox()", ".fb-item, #fb-list .hint")],
    "soundLevelsBox": [("soundLevelsBox()", "#lv-table tr:nth-child(2) td.mono:nth-child(3)")],
    "linkFilesBox": [("linkFilesBox()", ".fb-item, #fb-list .hint")],
    "droppedImage": [("droppedImage(new File(['x'], 'keep.iso'))", "#di-burn")],
    "burnImageRun": [("S.burnTest = true; burnImageRun({ path: '/tmp/x.iso', kind: 'dvd', bytes: 1e9 })", "#bi-test-hint")],
    "titleFieldsBox": [(T1 + f"titleFieldsBox('{k}')", "#tf-ok") for k in ("interpret_footage", "transcode_settings")],
    "romFilesBox": [("romFilesBox()", "#modal textarea")],
    "renameBox": [(T1 + "renameBox()", "#modal input")],
    "dropShadowBox": [(MAIN + "S.element = { kind: 'text', i: 0 }; S.sels = [S.element]; dropShadowBox()", "#modal input")],
    "colourSetBox": [(MAIN + "colourSetBox()", "#modal [data-cs=normal_color]")],
    "importDiscBox": [("importDiscBox()", ".fb-item, #fb-list .hint")],
    "exportFile": [("exportFile({ kind: 'label', project: S.project, paper: 'a4' })", "#ex-reveal")],
    "chapterPlaylistBox": [("chapterPlaylistBox()", "#modal select")],
    "addAudioTrackBox": [(T1 + "addAudioTrackBox()", "#at-pick")],
    "textScriptBox": [("textScriptBox('t1', 'media/words.srt')", "#ts-ok")],
    "addSubtitleTrackBox": [(T1 + "addSubtitleTrackBox()", "#modal select")],
    "exportSubtitlesBox": [(T1 + "exportSubtitlesBox('srt')", "#modal h2")],
    "checkUpdates": [("checkUpdates()", "#up-check")],
    "askUpdatesAtStart": [("askUpdatesAtStart()", "#up-ask-yes")],
    "updateAvailableBox": [(f"updateAvailableBox({UP})", "#up-later")],
    "openHelp": [("openHelp()", "#help h2, #help h1")],
    "guideBox": [("guideBox()", "#guide button")],
    "backupsBox": [("backupsBox()", "[data-backup]")],
    "saveTemplateBox": [(MAIN + "saveTemplateBox()", "#tpl-name")],
    "saveProjectTemplateBox": [("saveProjectTemplateBox()", "#modal input")],
    "askText": [("askText(t('ustyle_name'), 'House')", "#ask-text"), ("askText(t('ptpl_new_name', { x: 'House' }), 'House')", "#ask-text")],
    "importTemplateBox": [("importTemplateBox()", "#imp-what p")],
    "chapterIndexBox": [("chapterIndexBox()", "#modal select")],
    "exportChaptersBox": [(T1 + "exportChaptersBox()", "#modal button")],
    "chaptersAtIntervals": [(T1 + "until_drawn = chaptersAtIntervals", "#ci-ok")],
    "chaptersAtScenes": [(T1 + "until_drawn = chaptersAtScenes", "#sc-ok")],
    "chaptersFromList": [(T1 + "S.nlNames = { t1: 'Ann\\nBea' }; until_drawn = chaptersFromList", "#nl-ok")],
    "replaceAssetBox": [("replaceAssetBox('media/one.mp4')", "#ra-ok[disabled]")],
    # 2.0 picture
    "changePicture": [("changePicture({ id: 't1', transcode: false }, () => {})", "#pic-encode")],
    "titlesPicker": [(T1 + "lookToOthers(curTitle(), null)", "#others-use[disabled]")],
    "addTitlePicture": [(T1 + "addTitlePicture()", "[data-pick]")],
    # 2.0 encode
    "encOthers": [(T1 + "encOthers(curTitle())", "#enc-use")],
    "newTitleFromMedia": [("newTitleFromMedia()", "#modal button.wide, #modal button")],
    # (2.0: the disc that is tried; §496)
    "triedView": [(press_all.VIEWS["tried"], ".tried-hot")],
    "tryDiscBox": [("tryDiscBox()", "#td-list")],
    "tryBurnedBox": [("tryBurnedBox({ path: '/x/a.iso' })", "#td-look")],
    "tryShow": [("S.trying = { id: 'x', path: '/x/a.iso', events: [], done: true }; tryShow()", "#try-running")],
}
# what 2.0 has besides (DECISIONS §492, §493)
DIALOGS.update({
    "sndAddBox": [(T1 + "sndAddBox('music')", "#snd-ok"), (T1 + "sndAddBox('voice')", "#snd-ok")],
    "titlesPicker": [(T1 + "titlesPicker(curTitle(), 'Fades', [['fades', true], ['noise', false]], () => {}, { encode: false, can: () => true })", "#others-use")],
    "changePicture": [(T1 + "changePicture({ ...curTitle(), transcode: false }, () => {})", "#pic-encode")],
})
# what only 2.0 has (DECISIONS §491): opened where the Rust engine runs
DESIGNED = "{ const m = curMenu(); m.design = { id: 'programme', view: 'left', set: 'main', part: 'top', pictures: [{ title: 't1', time: 1 }], colors: {} }; "
LINKED = "Object.assign(LINKS, { of: JSON.stringify([S.dir, LANG, S.project]), answer: Promise.resolve({ home: 'main', steps: %s, left: %s }) }); autoLinkBox()"
MISSING = ("[{ id: 'a', what: 'link', menu: 'main', button: 'play', label: 'Part one', was: 'BUTTON', to: 'title:t1', on: true }, { id: 'b', what: 'button', menu: 'main', label: 'Two', to: 'chapter:t1:1', on: false, why: 'play_all' }, "
           "{ id: 'c', what: 'turn', menu: 'main', page: 2, label: 'NEXT', to: 'page:next', on: true }, { id: 'd', what: 'first', to: 'menu:main', on: true }, { id: 'e', what: 'end', from: 'title:t1', to: 'menu:main', on: false, why: 'stops' }]")
DIALOGS_2_0 = {
    "slideZoomBox": [("select('title','t3'); $('[data-zoom-box]').click()", "#ss-zoom-ok")],
    "previewSlidePair": [("select('title','t3'); $('[data-ss-pair]').click()", "#ss-pair-video")],
    "overReplacement": [(T1 + "overReplacement(curTitle(), {file:'media/photo.png', x:36, y:48, w:144, h:64}, "
                         "'media/photo.png', () => {})", "#ov-swap-apply:enabled")],
    "moveTrackBox": [(T1 + "const b = P().menus[0].buttons[0], was = b.action; b.action = 'subtitle:1'; moveTrackBox({id:'t1', subtitles:[{lang:'ja'},{lang:'en'}]}, 'subtitles', 0, 1); b.action = was", "#track-apply")],
    "shiftTrackBox": [(T1 + "shiftTrackBox(curTitle(), 0)", "#shift-rows td")],
    # 2.0 menus
    "designBox": [("designBox()", "#dz-cards [data-design]")],
    "changeBox": [(MAIN + "changeBox(curMenu())", "#dz-cards [data-design]")],
    "picturesBox": [(MAIN + DESIGNED + "picturesBox(m); delete m.design; }", "#dz-strip [data-still]")],
    # 2.2 the flowchart's missing links: with some, with none left to make, and without a menu (its answers are as the engine's)
    "autoLinkBox": [(LINKED % (MISSING, "[{ what: 'button', node: 'menu:main', button: 'play', label: '?' }, { what: 'closed', node: 'title:t1' }]"), ".al-row"), (LINKED % ("[]", "[]"), "#al-no")],
    # 2.3 an editing program's markers, and DaVinci Resolve's menu
    "edlBox": [(T1 + "edlBox(P().titles[0], new File(['x'], 'm.edl'), { format: 'edl', start: '01:00:00;00', from: '%s', chapters: [{ time: 0, name: 'A waltz', color: 'Blue' }, { time: 1, name: 'W'.repeat(90), color: 'Fuchsia' }, { time: 1.2, name: '', color: '' }, { time: 9e4, name: 'x', color: 'Red' }] })" % at, "#edl-list div") for at in ("video", "hour", "first")],
    "resolveMenuBox": [("resolveMenuBox()", "#rm-put")],
    # 2.0 reopen
    "burnFinishedBox": [("burnFinishedBox()", "#fb-list .fb-item")],
    "importTitlesBox": [("importTitlesBox()", "#fb-list .fb-item")],
    # 2.1 the final check: each of its lists
    "finalCheckBox": [(f"finalCheckBox('{at}')", there) for at, there in (
        ("words:disc", ".fc-words td"), ("words:main", ".fc-page li"), ("words:list", "#fc-names"), ("head:t1:6000", ".fc-screen"), ("start:t1", ".fc-screen"),
        ("end:t1", ".fc-screen"), ("links:disc", ".fc-goal"), ("links:main", ".fc-goal"), ("scan", "#fc-scan"))] + [
        ("finalCheckBox('words:list').then(() => { const f = $('#fc-names'); f.value = 'Concerto\\nNobody'; f.oninput({ target: f }); })", ".fc-missing")],
}
# (these say one thing, or that they are at work, and hold no value of the project)
SAY_ONLY = {"quickDiscRun": "the steps of making a disc", "addSlideshow": "there are no pictures", "importPsd": "reading, a refusal, or how many buttons came",
            "requestPreview": "why a preview could not be made", "uhdWho": "who can play a 4K disc",
            "reopenJobBox": "how far a disc is read or copied, and what came of it"}


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestDialogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # (Split makes its projects beside this one)
        cls.base = tempfile.mkdtemp(prefix="oncemore-dialogs-")
        cls.addClassCleanup(shutil.rmtree, cls.base, ignore_errors=True)
        cls.dir = os.path.join(cls.base, "oncemore-seen-disc")
        os.makedirs(cls.dir)
        test_seen_469.make_project(cls.dir)
        cls.server = test_gui.GuiServer(cls.dir)
        cls.addClassCleanup(cls.server.close)

    open = test_seen_469.TestSeen.open
    WORDS = test_seen_469.TestSeen.WORDS

    def ready(self, page):
        """An encode preset, a project template and an earlier version of the project, for the
        dialogs that list them."""
        yes = lambda d: d.accept()          # (the second test here saves over what the first one saved: asked; §510)
        page.on("dialog", yes)
        page.evaluate("saveProjectTemplateBox()")
        page.fill("#ptpl-name", "House")
        page.click("#ptpl-ok")
        page.locator("#modal p", has_text="House").wait_for()
        page.evaluate("encodePresetsBox('t1')")
        page.fill("#ep-name", "Mine")
        page.click("#ep-save")
        page.locator(".ep-row").first.wait_for()
        page.remove_listener("dialog", yes)
        page.evaluate("closeModal()")
        backups = os.path.join(self.dir, ".oncemore-backup")
        page.evaluate("commit((p) => { p.disc.label = 'MYDISC2'; }); saveNow()")
        until(page, "S.saveState === 'saved'")
        self.assertTrue(os.path.isdir(backups), os.listdir(self.dir))
        page.evaluate("commit((p) => { p.disc.label = 'MYDISC'; }); saveNow()")
        until(page, "S.saveState === 'saved'")

    def show(self, page, js, there):
        # (emptied: a dialog that asks the server first opens later, and the one before would be taken for it)
        page.evaluate("() => { S.modalFrom = null; closeModal(); $('#modal-body').replaceChildren(); }")
        if "until_drawn = " in js:              # (a timeline's command: its length is known when it is drawn)
            before, fn = js.split("until_drawn = ")
            page.evaluate("() => { " + before + " }")
            until(page, "S.sel.view === 'title' && titleLength(curTitle()) > 0")
            page.evaluate("() => { " + fn + "(); }")
        else:
            page.evaluate("() => { " + js + " }")
        page.locator("#modal " + there if not there.startswith("#modal") else there).first.wait_for(timeout=60000, state="attached")

    def test_what_the_tests_save_is_not_in_the_person_s_library(self):
        from oncemore import encodepresets, userstyles, usertemplates
        for lib in (usertemplates.library(), userstyles.library(), encodepresets.library()):
            self.assertTrue(lib.startswith(self.server.config + os.sep), lib)

    def test_no_dialog_is_left_out(self):
        with open(APP_JS, encoding="utf-8") as f:
            lines = f.read().split("\n")
        fn, found = None, set()
        for line in lines:
            m = re.match(r"(?:async )?function (\w+)", line)
            fn = m.group(1) if m else fn
            if "openModal(" in line and fn != "openModal":
                found.add(fn)
        self.assertEqual(found, set(DIALOGS) | set(DIALOGS_2_0) | set(SAY_ONLY))

    def test_every_dialog(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            self.ready(page)
            wrong = {}
            for lang in ("en", "ja"):
                page.evaluate("(l) => { LANG = l; renderAll(); }", lang)
                for name, ways in {**DIALOGS, **(DIALOGS_2_0 if test_gui.ENGINE else {})}.items():
                    for js, there in ways:
                        self.show(page, js, there)
                        got = {"dead": page.evaluate(DEAD, self.WORDS), "grey": page.evaluate(GREY, "#modal-body"), "wide": page.evaluate(WIDE),
                               "heading": [h for h in page.locator("#modal-body h2").all_inner_texts()[:1] if h.endswith("…")], "over": over(page, "#modal-body")}
                        # (and in the app's smallest window)
                        usual = page.viewport_size
                        page.set_viewport_size({"width": 960, "height": 600})
                        got |= {"wide, small": page.evaluate(WIDE), "over, small": over(page, "#modal-body")}
                        page.set_viewport_size(usual)
                        got = {k: v for k, v in got.items() if v}
                        if got:
                            wrong[f"{lang} {name} {js[-40:]}"] = got
            self.assertEqual(wrong, {}, json.dumps(wrong, indent=1, ensure_ascii=False))
            self.assertEqual(errors, [])
            browser.close()

    def test_every_greyed_button_of_the_views_says_why(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            silent = {}
            for js, there in test_seen_469.TestSeen.VIEWS:
                page.evaluate("() => { " + js + " }")
                page.locator(there).first.wait_for(timeout=60000)
                got = page.evaluate(GREY, "body")
                if got:
                    silent[js] = got
            self.assertEqual(silent, {}, json.dumps(silent, indent=1, ensure_ascii=False))
            self.assertEqual(errors, [])
            browser.close()

    def test_a_press_in_a_dialog_leads_there(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            closed = lambda: page.locator("#modal").wait_for(state="hidden")
            focus = lambda sel: page.wait_for_function("(s) => document.activeElement?.matches(s)", arg=sel)
            # a problem: the field, the button or the chapter it is about
            js, there = DIALOGS["showIssues"][0]
            for path, there_now in (("titles[0].source", "#inspector [data-k=source]"), ("disc.label", "#inspector [data-k=label]"), ("menus[0].buttons[1]", None)):
                self.show(page, js, there)
                page.click(f"#modal [data-path='{path}']")
                closed()
                if there_now:
                    focus(there_now)
                else:
                    until(page, "S.sel.id === 'main' && S.element?.kind === 'button' && S.element.i === 1")
            self.show(page, js, there)
            page.locator("#modal .issues [data-seen=press]").click()
            until(page, "S.sel.view === 'title' && S.sel.id === 't1'")
            # a shortcut is done; one that cannot be now says why, and the list stays
            page.evaluate("select('disc')")
            self.show(page, "shortcutsSheet()", ".shortcuts tr")
            page.click("#modal [data-cmd=select_all]")
            page.locator("#modal tr:has([data-cmd=select_all]) .hint", has_text="menu").wait_for()
            page.click("#modal [data-cmd=preferences]")
            page.locator("#pref-cache").wait_for()
            # the check: a title's name, in the table and in the picture of the rates
            for row in (".budget-table [data-id=t2]", ".rt-title[data-id=t2] rect >> nth=0"):
                page.evaluate("select('disc')")
                self.show(page, "runCheck()", ".budget-table")
                page.locator("#modal " + row).first.click()  # (its name; the length beside it leads there too)
                until(page, "S.sel.view === 'title' && S.sel.id === 't2'")
                closed()
            # how loud the titles are: the loudness of the one pressed (its name, or one of its files)
            for row, tid in (("[data-lv=t1] [data-seen]", "t1"), ("[data-lv=t2] .hint[data-seen]", "t2")):
                page.evaluate("select('disc')")
                self.show(page, *DIALOGS["soundLevelsBox"][0])
                page.locator("#lv-table " + row).first.click()
                closed()
                until(page, f"S.sel.view === 'title' && S.sel.id === '{tid}'")
                focus("#inspector [data-k='audio.loudness']")
            # the times found: their picture
            self.show(page, *DIALOGS["chaptersAtScenes"][0])
            page.locator("#modal .dlg-why", has_text="Find").wait_for()
            page.route("**/api/scenes*", lambda route: route.fulfill(json={"times": [4, 8]}))
            page.click("#sc-find")
            page.locator("#sc-times [data-seen]").nth(1).click()
            until(page, "$('#modal .found-pic img')?.naturalWidth > 0")
            until(page, "!$('#modal .dlg-why')")
            page.route("**/api/chapters_plan", lambda route: route.fulfill(json={"chapters": [{"time": 0, "name": "Ann"}, {"time": 6, "name": "Bea"}], "project": {}}))
            self.show(page, *DIALOGS["chaptersFromList"][0])
            page.click("#nl-find")
            page.locator("#nl-preview [data-seen]", has_text="Bea").click()
            until(page, "$('#nl-preview .found-pic img')?.naturalWidth > 0")
            # a file's place in the list, by dragging
            self.show(page, *DIALOGS["joinFilesBox"][0])
            page.locator("[data-join='1']").drag_to(page.locator("[data-join='0']"))
            page.locator("[data-join='0']", has_text="two.mp4").wait_for()
            # a colour chosen turns the normal colour on
            self.show(page, *DIALOGS["colourSetBox"][0])
            page.locator("#modal [data-cs=normal_color]").evaluate("(x) => { x.value = '#112233'; x.dispatchEvent(new Event('change')); }")
            until(page, "$('#modal [data-cs-on=normal_color]').checked")
            page.click("#modal .dlg-buttons .primary")
            until(page, "/^#112233/i.test(P().menus[0].normal_color || '')")
            # what was written is shown in its folder
            shown = []
            page.route("**/api/reveal", lambda route: (shown.append(route.request.post_data_json["path"]), route.fulfill(json={"revealed": True})))
            self.show(page, *DIALOGS["exportFile"][0])
            with page.expect_response("**/api/reveal"):         # (asked, and the answer given: the path is noted)
                page.click("#modal p.mono [data-seen]")
            self.assertRegex(shown[0], r"^exports/MYDISC")
            # the name of a version is its Revert
            self.ready(page)
            self.show(page, *DIALOGS["backupsBox"][0])
            asked = []
            page.once("dialog", lambda d: (asked.append(d.message), d.dismiss()))
            page.locator("#modal .backups [data-seen]").first.click()
            self.assertEqual(len(asked), 1)
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
