"""A disc's menus read back (2.0, DECISIONS §497; rust/src/reopen/menus.rs)."""

import os
import shutil
import unittest

from .reopen20 import Discs, project


class Menus(Discs):
    def imported(self, disc, *more):
        to = os.path.join(self.folder(), "new")
        said = self.events("import-disc", disc, to, "--menus", *more)[-1]
        return to, self.read(to), said

    def go_round(self, kind, near):
        disc = self.built(kind)
        to, d, said = self.imported(disc)
        self.assertEqual(said["notes"], [])
        self.assertEqual([m["buttons"] for m in said["menus"]], [4])
        ids = [t["id"] for t in d["titles"]]
        m = d["menus"][0]
        self.assertEqual([b["action"] for b in m["buttons"]], [f"title:{ids[0]}", f"title:{ids[1]}", f"chapter:{ids[0]}:2", "playall"])
        self.assertEqual((d["disc"]["first_play"], [t["end_action"] for t in d["titles"]]), ("menu:m1", ["menu:m1", "menu:m1"]))
        # (the words of a button begin where they did: 120, 160 of the sample's menu)
        for b, y in zip(m["buttons"], (160, 220, 280, 340)):
            self.assertAlmostEqual(b["x"], 120, delta=12)
            self.assertAlmostEqual(b["y"], y, delta=16)
        self.assertTrue(os.path.isfile(os.path.join(to, m["background"])))
        # a disc is made of it, and read back again: its buttons are where they were and do the same
        out = os.path.join(self.folder(), "AGAIN")
        end = self.events("build", to, "-o", out, "--fast", "--no-cache", "--try")[-1]
        self.assertEqual(end["tried"]["faults"], 0, end["tried"])
        _, e, again = self.imported(out)
        self.assertEqual(again["notes"], [])
        self.assertEqual([b["action"] for b in e["menus"][0]["buttons"]], [b["action"] for b in m["buttons"]])
        self.assertEqual([list(b["nav"].values()) for b in e["menus"][0]["buttons"]], [list(b["nav"].values()) for b in m["buttons"]])
        for a, b in zip(m["buttons"], e["menus"][0]["buttons"]):
            for k in ("x", "y", "width"):
                self.assertAlmostEqual(a[k], b[k], delta=near, msg=f"{a['id']} {k}")
        return d

    def test_a_blurays_menu(self):
        self.go_round("bluray", 2)

    def test_a_dvds_menu(self):
        self.go_round("dvd", 2)

    def test_a_title_left_on_the_disc(self):
        _, d, said = self.imported(self.built("bluray"), "--title", "1")
        self.assertEqual([x["code"] for x in said["notes"]], ["button_title_not_taken"])
        self.assertEqual(said["menus"][0]["stopped"], [d["menus"][0]["buttons"][1]["id"]])
        self.assertEqual(d["menus"][0]["buttons"][1]["action"], "stop")

    def test_without_the_option_no_menu_comes(self):
        to = os.path.join(self.folder(), "new")
        said = self.events("import-disc", self.built("dvd"), to)[-1]
        self.assertNotIn("menus", said)
        self.assertEqual(self.read(to).get("menus", []), [])

    def test_on_the_page(self):
        """The tick in the dialog brings the menu; one Undo takes titles and menu away again."""
        to = os.path.join(self.folder(), "empty")
        os.makedirs(to)
        self.write(to, {"version": 1, "disc": {"format": "bluray", "label": "X", "standard": "NTSC", "aspect": "16:9"}, "titles": [], "menus": []})
        server = self.serve(to)
        with self.page(server) as page:
            status, r = server.call("/api/reopen_import", "POST", {"path": self.built("bluray"), "titles": [1, 2], "menus": True, "project": self.read(to)})
            self.assertEqual(status, 200, r)
            self.finish(server, r["job"])
            done = server.call(f"/api/jobs/{r['job']}?since=0")[1]
            self.assertIsNone(done.get("error"))
            page.evaluate("job => reopenJobBox(job, 'import_disc', { asked: askedNow() })", r["job"])
            page.wait_for_selector("#ro-ok")
            self.assertEqual(page.evaluate("[P().titles.length, P().menus.map((m) => m.buttons.length)]"), [2, [4]])
            page.click('.ro-title [data-view="menu"]')
            page.wait_for_function("() => S.sel.view === 'menu' && S.sel.id === 'm1'")
            page.evaluate("undo()")
            self.assertEqual(page.evaluate("[P().titles.length, P().menus.length]"), [0, 0])
            page.evaluate("importTitlesBox()")
            page.wait_for_selector("#ro-menus")
            self.assertFalse(page.is_checked("#ro-menus"))
            page.check("#ro-menus")

    def moving(self, kind):
        """A disc with a moving menu that sounds, a second one, and buttons that set tracks."""
        d = project(format=kind, **({"bluray": {"video": "720"}} if kind == "bluray" else {}))
        one, two = d["menus"][0], dict(d["menus"][0], id="more")
        one.pop("background_color", None)
        one.update(background_video="a.mp4", duration=4)
        text = lambda k, y, action: {"id": k, "label": k.upper(), "x": 120, "y": y, "action": action}
        one["buttons"] = [text("play", 120, "title:t1"), text("sound", 180, "audio:2"), text("off", 240, "subtitle:off"),
                          text("on", 300, "subtitle:1"), text("more", 360, "menu:more")]
        two["buttons"] = [text("back", 160, "menu:main"), dict(text("other", 220, "title:t1"), audio=2)]
        d["menus"] = [one, two]
        src = os.path.join(self.folder(), "src")
        shutil.copytree(self.source(), src)
        self.write(src, d)
        out = os.path.join(self.folder(), "MOVING")
        self.cli("build", src, "-o", out, "--fast", "--no-cache")
        return out

    def go_round_moving(self, kind):
        to, d, said = self.imported(self.moving(kind))
        self.assertEqual(said["notes"], [])
        self.assertEqual([(m["moves"], m["sounds"]) for m in said["menus"]], [(True, True), (False, False)])
        one, two = d["menus"]
        self.assertEqual([b["action"] for b in one["buttons"]], ["title:t1", "audio:2", "subtitle:off", "subtitle:1", "menu:m2"])
        self.assertEqual([(b["action"], b.get("audio")) for b in two["buttons"]], [("menu:m1", None), ("title:t1", 2)])
        self.assertAlmostEqual(one["duration"], 4, delta=0.2)
        self.assertTrue(os.path.isfile(os.path.join(to, one["background_video"])))
        self.assertNotIn("background_video", two)
        # it can be built
        self.cli("validate", to)

    def test_a_moving_menu_of_a_bluray(self):
        self.go_round_moving("bluray")

    def test_a_moving_menu_of_a_dvd(self):
        self.go_round_moving("dvd")


if __name__ == "__main__":
    unittest.main()
