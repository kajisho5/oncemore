"""A title with buttons over the video, on a DVD that has subtitles: the subtitles chosen stay chosen (DECISIONS §566)."""
import os
import unittest
from xml.sax.saxutils import unescape

from oncemore._vendor.vtskit import ps

from .engine20 import Case

try:
    from . import dvdnav_sim
    LIBDVDNAV = dvdnav_sim.load_library()
except Exception:  # pragma: no cover
    LIBDVDNAV = None

LINES = "1\n00:00:00,200 --> 00:00:01,800\n{}\n"


def units(vob):
    """{subpicture stream: its bytes, one pack's after another} of a VOB."""
    with open(vob, "rb") as f:
        data = f.read()
    found = {}
    for pack in ps.iter_packs(data):
        for p in pack.pes:
            if p.sub is not None and 0x20 <= p.sub < 0x40:
                found.setdefault(p.sub - 0x20, bytearray()).extend(data[p.start:p.end])
    return found


class TitleButtons(Case):
    def disc(self, languages=("en", "ja"), **over):
        """The folder of a project: a menu, a film with subtitles in these, and a title with two buttons over it."""
        d = self.folder()
        self.video(os.path.join(d, "a.mp4"), rate="30000/1001")
        for n in languages:
            with open(os.path.join(d, n + ".srt"), "w", encoding="utf-8") as f:
                f.write(LINES.format("LINE " + n))
        go = ["title:film", "title:over", *(f"subtitle:{k + 1}" for k in range(len(languages))), *(["subtitle:off"] if languages else [])]
        self.write(d, {"version": 1, "disc": {"label": "KEPT", "format": "dvd", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m"},
                       "menus": [{"id": "m", "buttons": [{"id": f"b{k}", "label": f"B{k}", "x": 100, "y": 60 + 60 * k, "action": a} for k, a in enumerate(go)]}],
                       "titles": [{"id": "film", "source": "a.mp4", "end_action": "menu:m", "subtitles": [{"file": n + ".srt", "lang": n} for n in languages]},
                                  {"id": "over", "source": "a.mp4", "end_action": "menu:m", **over, "buttons": [
                                      {"id": i, "x": 60 + 320 * k, "y": 330, "width": 280, "height": 70, "start": 0, "action": a}
                                      for k, (i, a) in enumerate((("back", "menu:m"), ("on", "title:film")))]}]})
        return d

    def built(self, d):
        out = os.path.join(self.folder(), "OUT")
        self.cli("build", d, "-o", out, "--fast", "--keep-work")
        with open(os.path.join(out, ".work", "navigation.xml"), encoding="utf-8") as f:
            return out, unescape(f.read())

    @unittest.skipUnless(LIBDVDNAV, "needs libdvdnav")
    def test_the_subtitles_chosen_stay_chosen(self):
        """Whatever is chosen, the buttons are there and in the stream the player reads, and the film has it again after them."""
        out, _ = self.built(self.disc())
        there = units(os.path.join(out, "VIDEO_TS", "VTS_02_1.VOB"))
        nav = dvdnav_sim.EV_NAV_PACKET
        for name, button in (("never asked", None), ("the first", 3), ("the second", 4), ("off", 5)):
            with self.subTest(name), dvdnav_sim.DvdSim(out, LIBDVDNAV) as d:
                def film():
                    d.run_until(lambda e: e == nav and d.domain() == "title" and d.title_part()[0] == 1)
                    return d.active_subtitle()
                d.wait_menu()
                if button:
                    d.activate(button)
                    d.step()
                    d.wait_menu()
                d.activate(1)
                before = film()
                self.assertEqual(before[1], button in (3, 4))
                d.menu_key()
                d.wait_menu()
                d.activate(2)
                d.run_until(lambda e: e == nav and d.domain() == "title" and d.title_part()[0] == 2 and d.button_count() == 2)
                self.assertIn(d.active_subtitle()[0], there)
                self.assertEqual(d.highlight(), 1)
                said = [d.subtitle_lang(k) for k in (0, 1)]
                d.activate(2)
                after = film()
                self.assertEqual(after if button else after[1], before if button else False)
                self.assertEqual(said, ["en", "ja"])

    def test_the_shapes_are_in_every_stream(self):
        for languages, streams in (((), [0]), (("en",), [0]), (("en", "ja"), [0, 1])):
            with self.subTest(languages):
                out, said = self.built(self.disc(languages))
                # (without subtitles the two titles are of one kind, and in one file)
                there = units(os.path.join(out, "VIDEO_TS", f"VTS_0{2 if languages else 1}_1.VOB"))
                self.assertEqual(sorted(there), streams)
                self.assertEqual(len({bytes(x) for x in there.values()}), 1)
                # (no subtitles, no command about them; and none that takes the choice away)
                pre = [x.split("</pre>")[0] for x in said.split("<pre>")[1:] if "subtitle" in x.split("</pre>")[0]]
                self.assertEqual(pre, [f"if (subtitle >= {len(languages)}) {{ if (subtitle < 64) {{ subtitle = 0; }} }} "
                                       f"if (subtitle >= {64 + len(languages)}) {{ subtitle = 0; }}"] if languages else [])

    def test_every_key_tried(self):
        d = self.disc()
        out, _ = self.built(d)
        said = self.events("try", out, "--project", d, ok=None)[-1]
        self.assertEqual((said["compared"], said["faults"]), (True, []))

    def test_opened_again_it_has_no_subtitles_of_its_own(self):
        out, _ = self.built(self.disc())
        to = os.path.join(self.folder(), "new")
        self.events("import-disc", out, to)
        self.assertEqual([len(t.get("subtitles", [])) for t in self.read(to)["titles"]], [2, 0])


if __name__ == "__main__":
    unittest.main()
