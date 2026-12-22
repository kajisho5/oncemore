"""Answers that come late: after the dialog they were for has gone, after the
project they were about was changed, or in another project (DECISIONS §462)."""
import shutil
import unittest

from tests import test_assistant
from tests.test_assistant import sync_playwright, until

# every answer of the server's comes this much later
LATE = """(ms) => { const f = window.fetch; window.fetch = async (...a) => { const r = await f(...a);
  if (String(a[0]).startsWith('/api/')) await new Promise((k) => setTimeout(k, ms)); return r; }; }"""
# a command run, and another dialog in its place at once: 1 when it had opened one
REPLACED = """(id) => { const c = COMMANDS[id], body = document.querySelector('#modal-body'), modal = document.querySelector('#modal');
  if (c.when && !c.when()) return 0;
  body.innerHTML = '';
  runCommand(id);
  return new Promise((done) => setTimeout(() => {
    const opened = !modal.hidden && body.innerHTML !== '';
    openModal('<p id="other">other</p>');
    setTimeout(() => done(body.innerHTML !== '<p id="other">other</p>' ? 2 : opened ? 1 : 0), 130);
  }, 20)); }"""


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs playwright and ffmpeg")
class TestLate(unittest.TestCase):
    setUp = test_assistant.TestAssistant.setUp
    open = test_assistant.TestAssistant.open

    def replaced(self, view, least):
        """Every command's dialog, replaced before its first answer has come:
        no error, and nothing written into the dialog that took its place."""
        with sync_playwright() as p:
            browser, page, _ = self.open(p)
            errors, now, dialogs = [], [""], []
            page.on("pageerror", lambda e: errors.append((now[0], str(e))))
            page.on("dialog", lambda d: d.dismiss())
            page.evaluate(LATE, 60)
            for now[0] in page.evaluate("Object.keys(COMMANDS)"):
                if now[0] in ("quit", "undo", "redo"):
                    continue
                page.evaluate("closeModal(); " + view)
                got = page.evaluate(REPLACED, now[0])
                if got == 2:
                    errors.append((now[0], "took the place of another dialog"))
                elif got:
                    dialogs.append(now[0])
            self.assertEqual(errors, [])
            self.assertGreaterEqual(len(dialogs), least, dialogs)
            browser.close()

    def test_dialogs_of_a_title(self):
        self.replaced("select('title', S.project.titles[1].id)", 25)

    def test_dialogs_of_a_menu(self):
        self.replaced("select('menu', S.project.menus[0].id); S.element = { kind: 'button', i: 0 }; S.sels = [S.element]", 20)

    def test_a_list_of_folders_is_for_its_own_dialog(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate(LATE, 500)
            page.evaluate("runCommand('open_project')")
            page.wait_for_timeout(50)
            page.evaluate("runCommand('link_files')")
            page.locator("#fb-list .hint, #fb-list .fb-item").first.wait_for()
            page.wait_for_timeout(700)
            self.assertEqual(page.locator("#lk-warn").count(), 1)
            self.assertEqual(page.locator("#fb-list .is-project").count(), 0)
            self.assertEqual(errors, [])
            browser.close()

    def test_what_was_changed_meanwhile_stays(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            said = []
            page.on("dialog", lambda d: (said.append(d.message), d.accept()))
            tid = page.evaluate("S.project.titles[1].id")
            page.evaluate(LATE, 700)
            start = "window.done = convertChapterMenu(%r).then(() => { window.over = true; }); 0" % tid
            # another title, and another menu, changed while the menu is made
            page.evaluate("window.over = false; " + start)
            page.evaluate("commit((p) => { p.titles[0].name = 'Renamed meanwhile'; p.disc.label = 'MEANWHILE'; })")
            until(page, "window.over")
            self.assertEqual(page.evaluate("[S.project.titles[0].name, S.project.disc.label]"), ["Renamed meanwhile", "MEANWHILE"])
            self.assertGreater(page.evaluate("S.project.menus.length"), 2)
            self.assertFalse(page.evaluate("generatedMenus().length"))
            # one step: undone, the change made meanwhile is still there
            page.evaluate("undo()")
            self.assertEqual(page.evaluate("[S.project.titles[0].name, generatedMenus().length > 0]"), ["Renamed meanwhile", True])
            # the same part changed: said, and nothing put in
            page.evaluate("window.over = false; " + start)
            page.evaluate("(id) => commit((p) => { p.titles.find((x) => x.id === id).auto_chapter_menu = { chapters_per_page: 4 }; })", tid)
            before = page.evaluate("JSON.stringify(S.project)")
            until(page, "window.over")
            self.assertEqual(said[-1], page.evaluate("t('answer_changed')"))
            self.assertEqual(page.evaluate("JSON.stringify(S.project)"), before)
            # another project opened: nothing goes into it
            page.evaluate("window.over = false; " + start)
            page.evaluate("S.dir = S.dir + '-other'")
            until(page, "window.over")
            self.assertEqual(page.evaluate("JSON.stringify(S.project)"), before)
            self.assertEqual(page.evaluate("S.pasteNote"), page.evaluate("t('answer_other')"))
            self.assertEqual(errors, [])
            browser.close()

    def test_a_recent_project_opened_is_the_one_shown(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate("""() => {
              S.recent = ["one", "two"].map((n) => ({ name: n, path: "/x/" + n, exists: true }));
              window.asked = []; leaveProjectOk = async () => true;
              const was = api; api = async (u, o) => { if (u !== "/api/switch") return was(u, o); asked.push(o.body.path); throw new Error("x"); };
              alert = () => {};
            }""")
            page.locator("#menubar > button").first.click()
            page.hover(".popup.from-bar button:has-text('%s')" % page.evaluate("t('m_open_recent')"))
            page.locator(".popup.sub button:has-text('two')").wait_for()
            # the list comes anew while the menu is open
            page.evaluate("S.recent = [{ name: 'new', path: '/x/new', exists: true }, ...S.recent]; 0")
            page.click(".popup.sub button:has-text('two')")
            until(page, "asked.length")
            self.assertEqual(page.evaluate("asked"), ["/x/two"])
            self.assertEqual(errors, [])
            browser.close()

    def test_a_dialog_that_comes_late_does_not_take_another_s_place(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.evaluate(LATE, 400)
            page.evaluate("runCommand('new_menu')")
            page.wait_for_timeout(50)
            page.evaluate("runCommand('rename')" if page.evaluate("!!COMMANDS.rename.when()") else "openModal('<input id=\"rn\">')")
            box = page.locator("#modal input").first
            box.fill("Typed")
            page.wait_for_timeout(800)
            self.assertEqual(box.input_value(), "Typed")
            self.assertEqual(page.locator("#modal .template-list").count(), 0)
            # what a print made is still said
            page.evaluate("closeModal(); exportFile({ kind: 'label', project: S.project, paper: paperSize() }); openModal('<p id=\"other\">other</p>')")
            until(page, "(S.pasteNote || '').startsWith(t('exported_to')) && S.pasteNote.includes('.pdf')")
            self.assertEqual(page.locator("#other").count(), 1)
            self.assertEqual(errors, [])
            browser.close()

    def test_both_changes(self):
        """Part by part: what one side changed is taken from it; both, refused."""
        with sync_playwright() as p:
            browser, page, _ = self.open(p)
            both = lambda *a: page.evaluate("([a, b, c]) => { try { return bothChanges(a, b, c) ?? null; } catch (e) { return 'refused'; } }", list(a))
            x, y, z = {"id": "x"}, {"id": "y"}, {"id": "z"}
            self.assertEqual(both({"t": [x]}, {"t": [x, y]}, {"t": [x, z]}), {"t": [x, y, z]})
            self.assertEqual(both({"t": [x, y]}, {"t": [y]}, {"t": [x, y, z]}), {"t": [y, z]})
            self.assertEqual(both({"t": [x, y]}, {"t": [x, y], "n": 1}, {"t": [y]}), {"t": [y], "n": 1})
            self.assertEqual(both({"t": [x]}, {"t": [dict(x, a=1)]}, {"t": [dict(x, b=2)]}), {"t": [dict(x, a=1, b=2)]})
            self.assertEqual(both({"n": 1, "m": 1}, {"n": 2, "m": 1}, {"n": 1}), {"n": 2})
            self.assertEqual(both({"n": 1}, {"n": 2}, {"n": 3}), "refused")
            self.assertEqual(both({"t": [x]}, {"t": []}, {"t": [dict(x, b=2)]}), "refused")
            self.assertEqual(both({"c": [1]}, {"c": [1, 2]}, {"c": [1, 3]}), "refused")
            browser.close()


if __name__ == "__main__":
    unittest.main()
