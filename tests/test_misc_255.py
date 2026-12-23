"""Audit issue #253, items 23, 24 and 26: named encode presets (DECISIONS
§255), choosing and ordering the pictures of a new slideshow (§256), and a
burn's speed and buffers as the writer prints them (§257)."""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from oncemore import burn, encodepresets
from oncemore.report import Reporter

from .helpers import small_image
from .test_gui import GuiServer

try:
    from playwright.sync_api import sync_playwright
    PLAYWRIGHT = True
except ImportError:  # pragma: no cover
    PLAYWRIGHT = False

GROWISOFS = "  1234/5678 ( 26.3%) @2.4x, remaining 5:12 RBU 100.0% UBU  99.8%\n"


class PresetLibrary(unittest.TestCase):
    def setUp(self):
        self.lib = tempfile.mkdtemp(prefix="oncemore-ep-")
        self.addCleanup(shutil.rmtree, self.lib, True)
        p = mock.patch.dict(os.environ, {"ONCEMORE_ENCODE_PRESETS": self.lib})
        p.start()
        self.addCleanup(p.stop)


class TestEncodePresets(PresetLibrary):
    TITLE = {"id": "t1", "source": "media/a.mp4", "name": "A", "video_bitrate": "6M",
             "scan": "progressive", "chapters": ["00:00:00"],
             "audio": {"codec": "ac3", "bitrate": "448k", "channels": 6, "lang": "ja",
                       "delay_ms": 40, "loudness": -23}}

    def test_settings_of_a_title(self):
        # (its encode settings only: not its source, name, chapters, language or delay)
        self.assertEqual(encodepresets.settings_of(self.TITLE),
                         {"video_bitrate": "6M", "scan": "progressive",
                          "audio": {"codec": "ac3", "bitrate": "448k", "channels": 6,
                                    "loudness": -23}})
        self.assertEqual(encodepresets.settings_of({"id": "x", "source": "y"}), {})

    def test_save_list_export_import_delete(self):
        pid = encodepresets.save(encodepresets.settings_of(self.TITLE), "Concert 5.1")
        self.assertEqual(pid, "concert_5_1")
        self.assertEqual(encodepresets.save({}, "Concert 5.1"), "concert_5_1_2")
        names = [(p["id"], p["name"]) for p in encodepresets.list_presets()]
        self.assertEqual(names, [("concert_5_1", "Concert 5.1"), ("concert_5_1_2", "Concert 5.1")])
        # the file is the export, and Import reads it back as a new preset
        with open(os.path.join(self.lib, "concert_5_1.json"), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(json.loads(text)["oncemore_encode_preset"], 1)
        again = encodepresets.import_text(text)
        self.assertEqual(encodepresets.get(again)["settings"],
                         encodepresets.get("concert_5_1")["settings"])
        encodepresets.delete("concert_5_1_2")
        self.assertNotIn("concert_5_1_2", [p["id"] for p in encodepresets.list_presets()])
        with self.assertRaises(FileNotFoundError):
            encodepresets.delete("concert_5_1_2")
        with self.assertRaises(ValueError):
            encodepresets.delete("../x")

    def test_refused(self):
        for settings in ({"source": "x.mp4"}, {"audio": {"lang": "en"}}, {"scan": "sideways"},
                         {"video_bitrate": "20M"}, {"audio": {"channels": 5}},
                         {"audio": {"loudness": -80}}, {"tone_map": "no"}, []):
            with self.assertRaises(ValueError, msg=settings):
                encodepresets.save(settings, "x")
        for text in ("not json", "[]", '{"name": "x", "settings": {}}',
                     '{"oncemore_encode_preset": 1, "settings": {"scan": "x"}}'):
            with self.assertRaises(ValueError, msg=text):
                encodepresets.import_text(text)
        self.assertEqual(os.listdir(self.lib), [])


class TestEncodePresetApi(PresetLibrary):
    def setUp(self):
        super().setUp()
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-ep-gui-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})

    def test_routes(self):
        code, r = self.s.call("/api/save_encode_preset", "POST",
                              {"name": "Talk", "title": TestEncodePresets.TITLE})
        self.assertEqual(code, 200, r)
        self.assertEqual(r["presets"][0]["settings"]["video_bitrate"], "6M")
        code, r = self.s.call("/api/export", "POST", {"kind": "encode_preset", "preset": "talk"})
        self.assertEqual(code, 200, r)
        self.assertEqual(r["path"], "exports/talk.oncemore-preset.json")
        with open(os.path.join(self.dir, r["path"]), encoding="utf-8") as f:
            text = f.read()
        code, r = self.s.call("/api/import_encode_preset", "POST", {"text": text})
        self.assertEqual((code, r["id"]), (200, "talk_2"), r)
        code, r = self.s.call("/api/import_encode_preset", "POST", {"text": "{}"})
        self.assertEqual(code, 400, r)
        code, r = self.s.call("/api/delete_encode_preset", "POST", {"preset": "talk"})
        self.assertEqual([p["id"] for p in r["presets"]], ["talk_2"])
        code, r = self.s.call("/api/encode_presets")
        self.assertEqual([p["id"] for p in r["presets"]], ["talk_2"])


class TestBurnDetail(unittest.TestCase):
    def test_growisofs_line(self):
        self.assertEqual(burn.detail_of(GROWISOFS),
                         {"written": 1234, "total": 5678, "speed": 2.4,
                          "ring_buffer": 100.0, "unit_buffer": 99.8})

    def test_nothing_else_is_assumed(self):
        # (hdiutil's PERCENT and a bare percentage say nothing more)
        for text in ("PERCENT:12.5\n", "Writing: 45%\r", "100%\n", "", None,
                     "version 1/2 (beta)\n"):
            self.assertEqual(burn.detail_of(text), {}, text)

    def test_the_json_event_carries_it(self):
        out = io.StringIO()
        rep = Reporter(json_mode=True, out=out)
        rep.progress("burn", 0.263, detail={"speed": 2.4})
        rep.progress("encode", 0.5)
        events = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual(events[0]["detail"], {"speed": 2.4})
        self.assertNotIn("detail", events[1])

    def test_burn_reports_speed_buffers_and_rate(self):
        d = tempfile.mkdtemp(prefix="oncemore-burn-detail-")
        self.addCleanup(shutil.rmtree, d, True)
        iso = os.path.join(d, "x.iso")
        small_image(iso)
        script = ("import sys, time\n"
                  "time.sleep(1.1)\n"
                  f"sys.stdout.write({GROWISOFS!r}); sys.stdout.flush(); time.sleep(0.3)\n"
                  "sys.stdout.write('PERCENT:50\\n'); sys.stdout.flush()\n")
        rep = mock.Mock()
        with mock.patch.object(burn, "command", return_value=[sys.executable, "-c", script]):
            burn.burn(iso, rep, layer_break=None)
        calls = rep.progress.call_args_list
        self.assertEqual([c.args for c in calls], [("burn", 0.263), ("burn", 0.5)])
        first, second = (c.kwargs["detail"] for c in calls)
        self.assertEqual({k: first[k] for k in ("written", "total", "speed", "ring_buffer",
                                                "unit_buffer")},
                         {"written": 1234, "total": 5678, "speed": 2.4, "ring_buffer": 100.0,
                          "unit_buffer": 99.8})
        self.assertLessEqual(first["rate"], 1234)        # (1234 bytes in more than 1 s)
        self.assertEqual(set(second), {"rate"})           # (half of the image's bytes, over time)
        self.assertLessEqual(second["rate"], os.path.getsize(iso) / 2)


@unittest.skipUnless(PLAYWRIGHT, "playwright not installed")
class TestMiscApp(PresetLibrary):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.mkdtemp(prefix="oncemore-misc255-gui-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.s = GuiServer(self.dir)
        self.addCleanup(self.s.close)
        self.s.call("/api/new", "POST", {"sample": True})
        self.path = os.path.join(self.dir, "project.oncemore.json")

    def project(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def open(self, p, locale="en-US"):
        from .test_gui import TestGuiBrowser
        browser = TestGuiBrowser.launch(self, p)
        page = browser.new_page(viewport={"width": 1400, "height": 900}, locale=locale)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"{self.s.base}/#token={self.s.app.token}")
        page.click(".nav-item[data-view=title][data-id=t1]", timeout=120000)
        return browser, page, errors

    def wait(self, page, test, what):
        for _ in range(100):
            if test():
                return
            page.wait_for_timeout(100)
        raise AssertionError(what)

    def test_slideshow_pictures_chosen_in_order(self):
        media = os.path.join(self.dir, "media")
        for name in ("b.png", "a.png", "c.png"):
            shutil.copy(os.path.join(media, "menu_bg.png"), os.path.join(media, name))
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.click("#add-slideshow")
            page.locator("#ss-pick-grid").wait_for()
            pick = lambda name: page.click(f"#ss-pick-grid [title='{name}']")  # noqa: E731
            # none, then c, a: two pictures in that order
            page.click("#ss-pick-none")
            self.assertTrue(page.locator("#ss-pick-ok").is_disabled())
            pick("c.png")
            pick("a.png")
            pick("b.png")
            pick("b.png")                     # (clicked again: left out)
            self.assertEqual(page.locator("#ss-pick-grid [title='a.png'] .ss-pick-n").inner_text(),
                             "2")
            self.assertEqual(page.locator("#ss-pick-ok").inner_text(), "Make slideshow (2)")
            page.click("#ss-pick-ok")
            self.wait(page, lambda: any("slideshow" in t for t in self.project()["titles"]),
                      "the slideshow saved")
            ti = [t for t in self.project()["titles"] if "slideshow" in t][-1]
            self.assertEqual(ti["slideshow"]["slides"], [{"image": "media/c.png"},
                                                         {"image": "media/a.png"}])
            # All, by name
            page.click("#add-slideshow")
            page.click("#ss-pick-all")
            self.assertEqual(page.locator("#ss-pick-grid [title='menu_bg.png'] .ss-pick-n")
                             .inner_text(), "4")
            page.click("#ss-pick-cancel")
            self.assertEqual(errors, [])
            browser.close()

    def test_encode_preset_saved_and_applied(self):
        data = self.project()
        data["titles"][0]["video_bitrate"] = "6M"
        data["titles"][0]["audio"] = {"codec": "ac3", "bitrate": "384k", "lang": "ja"}
        data["titles"].append({"id": "t2", "name": "Two", "source": data["titles"][0]["source"],
                               "audio": {"lang": "en", "bitrate": "128k"}})
        code, r = self.s.call("/api/project", "PUT", {"project": data})
        self.assertEqual(code, 200, r)
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            page.click("#ti-presets")
            page.locator("#ep-none").wait_for()
            page.fill("#ep-name", "Six megabits")
            page.click("#ep-save")
            page.locator("[data-ep='0']", has_text="Six megabits").wait_for()
            self.assertIn("6 Mbit/s", page.locator("[data-ep='0']").inner_text())
            self.assertTrue(os.path.isfile(os.path.join(self.lib, "six_megabits.json")))
            page.click("[data-ep='0'] [data-ep-all]")
            n = len(data["titles"])
            page.locator("#ep-note", has_text=f"Applied to {n} titles.").wait_for()
            page.click("#ep-close")
            self.wait(page, lambda: self.project()["titles"][-1].get("video_bitrate") == "6M",
                      "the preset given to the title added")
            two = self.project()["titles"][-1]
            # (its own language stays; the bitrate is the preset's)
            self.assertEqual(two["audio"], {"lang": "en", "codec": "ac3", "bitrate": "384k"})
            self.assertEqual(errors, [])
            browser.close()

    def test_burn_detail_shown(self):
        with sync_playwright() as p:
            browser, page, errors = self.open(p)
            text = page.evaluate("""() => burnDetailText({ event: "progress", step: "burn", fraction: 0.263,
                detail: { written: 1234000000, total: 4700000000, speed: 2.4, ring_buffer: 100, unit_buffer: 99.8, rate: 3300000 } })""")
            self.assertEqual(text, "Writing at 2.4× · on average 3.1 MiB/s · buffer 100 % · "
                                   "drive buffer 100 % · 1.15 GiB of 4.38 GiB")
            self.assertEqual(page.evaluate("() => burnDetailText({ fraction: 0.5 })"), "")
            # the build panel's burn step says it under its bar
            shown = page.evaluate("""() => {
                S.job = { id: "x", done: false, elapsed: 3 };
                S.jobEvents = [{ event: "step", step: "burn", message: "Burning the disc" },
                               { event: "progress", step: "burn", fraction: 0.5, detail: { speed: 4 } }];
                const div = document.createElement("div"); document.body.append(div);
                try { renderBuild(div); } catch (e) { }
                const d = div.querySelector(".burn-detail"); const out = d ? d.textContent : null;
                div.remove(); S.job = null; S.jobEvents = []; return out; }""")
            self.assertEqual(shown, "Writing at 4×")
            self.assertEqual(errors, [])
            browser.close()


if __name__ == "__main__":
    unittest.main()
