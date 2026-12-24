"""Everything in a project that leads to something is known in one list, so no edit leaves a link to what is gone, and
what was taken away and put back is led to as before (DECISIONS §516)."""

import json
import unittest

from tests import test_links_513 as links
from tests.both import Engines, both
from tests.test_assistant import until

LAYER = '#layers .layer-row[data-lk="button"][data-li="%d"]'


class TestLinksKept(links.Page):
    ALL = "Object.fromEntries(everyLink(P()).map((l) => [l.at, l.to]))"

    def asked(self, page):
        """the questions the page asks from now on (each is answered with OK)"""
        said = []
        page.on("dialog", lambda q: said.append(q.message))
        return said

    def order(self, page, command, *said):
        """a command of the Edit menu, and what the page says of it"""
        page.evaluate("(c) => runCommand(c)", command)
        for words in said:                  # (first: they stay ten seconds, and the page may take longer to rest)
            self.says(page, words)
        self.rest(page)

    def test_cut_and_pasted_is_led_to_as_before(self):
        """A menu, a title and a button, each cut to be put elsewhere in the list: all that led to them did
        "stop" from then on."""
        with self.app() as page:
            asked, was = self.asked(page), page.evaluate(self.ALL)
            for kind, id in (("menu", "main"), ("title", "t2")):
                self.open(page, kind, id)
                self.order(page, "cut")
                self.assertNotEqual(page.evaluate(self.ALL), was)
                self.assertIn(page.evaluate("t('cut_back')"), asked[-1])
                self.valid(page)
                self.order(page, "paste", "t('cut_pasted')")
                self.assertEqual(page.evaluate(self.ALL), was, id)
                self.valid(page)
            self.assertEqual(page.evaluate("[S.project.menus.map((m) => m.id), S.project.titles.map((x) => x.id)]"),
                             [["second", "main"], ["t1", "t3", "t4", "t2"]])
            self.open(page, "menu", "main")
            page.click(LAYER % 5)
            self.order(page, "cut")
            self.assertEqual(page.evaluate(f"{self.MAIN}.length"), 5)
            self.order(page, "paste")
            self.assertEqual(page.evaluate(f"[{self.MAIN}.length, {self.MAIN}.find((b) => b.id === 'thumb')?.action]"), [6, "title:t2"])
            self.valid(page)

    def test_the_same_words_again_stay_as_long(self):
        """Said a second time within ten seconds, they went when the first time's ten seconds were over (§538)."""
        with self.app() as page:
            page.clock.install()
            note = "document.querySelector('#st-paste')?.textContent ?? null"
            page.evaluate("sayNote('again')")
            page.clock.run_for(6000)
            page.evaluate("sayNote('again')")
            page.clock.run_for(6000)
            self.assertEqual(page.evaluate(note), "again")
            page.clock.run_for(5000)
            self.assertIsNone(page.evaluate(note))

    def test_what_a_question_names(self):
        """The question before a title goes names the playlist that loses it as well."""
        with self.app() as page:
            asked = self.asked(page)
            self.open(page, "title", "t2")
            self.order(page, "delete")
            self.assertEqual(page.evaluate("S.project.playlists[0].items"), ["t1:2"])
            for words in ("t('fx_playlists_less', { where: t('nl_fx_playlist', { id: 'Best of' }) })", "'JOINED'", "'Quiz'"):
                self.assertIn(page.evaluate(words), asked[-1])
            self.valid(page)

    def test_a_button_that_others_led_to(self):
        """Its menu's first choice, and the arrow keys of its neighbours: the disc could not be made any more."""
        def edit(d):
            m = d["menus"][0]
            m["default_button"] = "best"
            m["buttons"][0]["nav"] = {"down": "best", "right": "pics"}
            m["buttons"][3]["nav"] = {"up": "best"}
        left = f"[S.project.menus[0].default_button ?? null, {self.MAIN}.map((b) => b.nav ?? null)]"
        with self.app(edit=edit) as page:
            self.open(page, "menu", "main")
            was = page.evaluate(left)
            for way in ("the key", "its row in Layers"):
                with self.subTest(way):
                    page.click(LAYER % 2)
                    if way == "the key":
                        page.evaluate("document.activeElement.blur()")
                        page.keyboard.press("Delete")
                    else:
                        page.locator(LAYER % 2 + " [data-ldel]").click()
                    until(page, f"{self.MAIN}.length === 5")
                    self.assertEqual(page.evaluate(left), [None, [{"right": "pics"}, None, None, None, None]])
                    self.says(page, "linkNames(everyLink(JSON.parse(S.undo[S.undo.length - 1])).filter((l) => l.to === 'menu:main:best'))")
                    self.valid(page)
                    page.evaluate("() => runCommand('undo')")
                    until(page, f"{self.MAIN}.length === 6")
                    self.assertEqual(page.evaluate(left), was)

    def test_a_button_moved_to_another_page(self):
        """The arrow key of a button stays on its page."""
        def edit(d):
            d["menus"][1]["buttons"] += [{"id": "p3", "label": "THREE", "x": 60, "y": 200, "page": 2, "action": "title:t4"}]
            d["menus"][1]["buttons"][1]["nav"] = {"down": "p3"}
        with self.app(edit=edit) as page:
            self.valid(page)
            self.open(page, "menu", "second")
            page.evaluate("() => showPage(curMenu(), 2)")
            self.rest(page)
            page.click(LAYER % 2)
            page.locator("#obj-page").select_option("1")
            until(page, "(S.project.menus[1].buttons[2].page ?? 1) === 1")
            self.assertIsNone(page.evaluate("S.project.menus[1].buttons[1].nav ?? null"))
            self.valid(page)

    def test_the_chapter_menu_unticked_and_ticked_again(self):
        """What it was set to, and what led to it, came back as nothing and "stop"."""
        def edit(d):
            d["titles"][0]["auto_chapter_menu"].update(background="media/teal.png", text_color="#FFD75E")
        with self.app(edit=edit) as page:
            asked = self.asked(page)
            self.open(page, "title", "t1")
            was = page.evaluate("[S.project.titles[0].auto_chapter_menu, S.project.menus[0].buttons[1].action]")
            tick = page.locator("#cm-on")
            tick.scroll_into_view_if_needed()
            tick.uncheck()
            until(page, "!S.project.titles[0].auto_chapter_menu")
            self.assertIn("CHAPTERS", asked[-1])
            self.assertEqual(page.evaluate("S.project.menus[0].buttons[1].action"), "stop")
            self.valid(page)
            self.rest(page)
            tick.check()
            until(page, "!!S.project.titles[0].auto_chapter_menu")
            self.assertEqual(page.evaluate("[S.project.titles[0].auto_chapter_menu, S.project.menus[0].buttons[1].action]"), was)
            self.valid(page)

    def test_a_copy_of_a_title_has_its_chapter_menu(self):
        with self.app() as page:
            self.open(page, "title", "t1")
            self.order(page, "duplicate")
            self.assertEqual(page.evaluate("S.project.titles.length"), 5)
            self.assertEqual(page.evaluate("[S.project.titles[1].auto_chapter_menu.title, generatedMenus().map((g) => g.id).filter((x) => !/_\\d+$/.test(x)).length]"),
                             ["Scenes", 2])
            self.valid(page)

    def test_a_button_that_is_hidden(self):
        """What led to it opens its menu, and that is said: the disc could not be made."""
        with self.app(edit=lambda d: d["titles"][1].update(end_action="menu:main:quiz")) as page:
            self.open(page, "menu", "main")
            page.locator(LAYER % 4 + " [data-leye]").click()
            until(page, f"{self.MAIN}[4].hidden === true")
            self.says(page, "t('hidden_led', { where: t('fx_end_of', { x: '“Joined”' }) })")
            self.valid(page)
            self.assertEqual(page.evaluate("S.project.titles[1].end_action"), "menu:main:quiz")        # (shown again, it leads to it)


class TestHiddenButton(Engines):
    @both
    def test_the_disc_opens_its_menu(self):
        p = self.read()
        p["scripts"] = {"start": "$a += 1; if ($a >= 2) play menu:main:two; else play menu:main:one;"}
        p["titles"][0]["end_action"] = "menu:main:two"
        p["menus"] = [{"id": "main", "end_action": "title:t1", "buttons": [
            {"id": "one", "label": "ONE", "x": 60, "y": 60, "action": "commands:start"},
            {"id": "two", "label": "TWO", "x": 60, "y": 160, "action": "title:t1", "hidden": True}]}]
        self.put(p)
        r = self.run_("validate", self.dir, "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        said = [w for w in json.loads(r.stdout.strip().splitlines()[-1])["warnings"] if "is hidden" in w]
        self.assertEqual(len(said), 2, said)
        for where in ("titles[0].end_action", "scripts.start"):
            self.assertIn(f"{where}: button 'two' of menu 'main' is hidden, so this opens the menu", said)


if __name__ == "__main__":
    unittest.main()
