"""disc.theme: what menus, generated ones too, and a title's buttons take
when they say nothing (DECISIONS §163)."""

import copy
import unittest

from oncemore import project as P
from oncemore import silencechapters as sc
from oncemore.errors import ProjectError
from oncemore.scaffold import sample_project

THEME = {"highlight_color": "#00FF00", "select_color": "#0000FF", "text_color": "#EEEEEE",
         "background_color": "#202020", "font_size": 40, "menu_duration": 12}


def project(theme=None):
    d = sample_project()
    if theme is not None:
        d["disc"]["theme"] = theme
    for k in ("highlight_color", "select_color"):       # (the sample sets them)
        d["menus"][0].pop(k, None)
    d["titles"][0]["chapters"] = ["0", "10", "20"]
    d["titles"][0]["auto_chapter_menu"] = {"id": "chapters", "back": "menu:main"}
    return d


def build(d):
    return P.build_project(d, "/virtual/p.json", check_files=False)


def look(m):
    return (m.highlight_color, m.select_color, m.background_color, m.duration,
            sorted({b.color for b in m.buttons}), sorted({b.size for b in m.buttons}))


class TestTheme(unittest.TestCase):

    def test_none_is_as_before(self):
        p = build(project())
        main, chapters = p.menu("main"), p.menu("chapters")
        self.assertEqual((main.highlight_color, main.select_color, main.background_color,
                          main.duration), ("#FFD400", "#FF5A00", "#000000", None))
        self.assertEqual(main.buttons[0].size, 32)
        self.assertEqual((chapters.background_color, chapters.duration), ("#101820", None))
        self.assertEqual(build(project({})).menus, p.menus)

    def test_everywhere(self):
        d = project(THEME)
        for b in d["menus"][0]["buttons"]:
            b.pop("size", None)
            b.pop("color", None)
        p = build(d)
        main, chapters = p.menu("main"), p.menu("chapters")
        self.assertEqual(look(main)[:5], ("#00FF00", "#0000FF", "#202020", 12.0, ["#EEEEEE"]))
        self.assertEqual(look(main)[5], [40])
        # (a generated menu takes the colours and the length; its sizes are its own)
        self.assertEqual(look(chapters)[:5], ("#00FF00", "#0000FF", "#202020", 12.0, ["#EEEEEE"]))
        self.assertEqual(chapters.texts[0].color, "#EEEEEE")
        self.assertEqual(sorted({b.size for b in chapters.buttons}), [22, 26])

    def test_menu_and_element_win(self):
        d = project(THEME)
        m = d["menus"][0]
        m.update(highlight_color="#111111", font_size=20, duration=3)
        m["buttons"][0].update(color="#123456", size=50)
        d["titles"][0]["auto_chapter_menu"].update(background_color="#333333", text_color="#444444")
        p = build(d)
        main, chapters = p.menu("main"), p.menu("chapters")
        self.assertEqual((main.highlight_color, main.select_color, main.duration),
                         ("#111111", "#0000FF", 3.0))
        b0, b1 = main.buttons[0], main.buttons[1]
        self.assertEqual((b0.color, b0.size), ("#123456", 50))
        self.assertEqual(b1.size, m["buttons"][1].get("size", 20))
        self.assertEqual((chapters.background_color, chapters.buttons[0].color),
                         ("#333333", "#444444"))

    def test_moving_menu_keeps_its_length(self):
        d = project({"menu_duration": 12})
        d["menus"][0]["audio"] = "media/music.mp3"
        self.assertIsNone(build(d).menu("main").duration)

    def test_title_buttons(self):
        d = project({"highlight_color": "#00FF00"})
        d["titles"][0]["buttons"] = [{"id": "b", "x": 50, "y": 50, "width": 100, "height": 40,
                                      "start": 1, "end": 4, "action": "menu:main"}]
        t = build(d).titles[0]
        self.assertEqual((t.button_highlight, t.button_select), ("#00FF00", "#FF5A00"))

    def test_names_menu(self):
        d = project({"background_color": "#202020", "text_color": "#EEEEEE"})
        sc.apply(d, "t1", {"chapters": [0.0, 10.0], "names": ["A", "B"]})
        m = next(x for x in d["menus"] if x["id"] == "program")
        self.assertEqual((m["background_color"], m["text_color"], m["highlight_color"]),
                         ("#202020", "#EEEEEE", "#FFD400"))
        d = project({"background_color": "#202020"})
        sc.apply(d, "t1", {"chapters": [0.0, 10.0], "names": ["A", "B"]},
                 options={"background_color": "#000000"})
        m = next(x for x in d["menus"] if x["id"] == "program")
        self.assertEqual(m["background_color"], "#000000")

    def test_refused(self):
        for bad in ({"highlight_color": "green"}, {"font_size": 7}, {"font_size": 201},
                    {"menu_duration": 0.5}, {"shadow": True}):     # (1801: a DVD build's check, §317)
            with self.subTest(bad=bad), self.assertRaises(ProjectError):
                build(project(bad))


if __name__ == "__main__":
    unittest.main()
