"""What the bug hunt on 1.6.5 found (DECISIONS §191)."""

import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from oncemore import burn, projecttemplates, tools
from oncemore import menu as menu_mod
from oncemore import project as P
from oncemore.errors import ProjectError, ToolFailedError
from oncemore.scaffold import sample_project

from .helpers import have


def chaptered(n=6, width=None, own=None):
    d = sample_project()
    d["titles"][0]["chapters"] = [float(60 * i) for i in range(n)]
    if width is not None:
        d["disc"]["theme"] = {"highlight_width": width}
    if own is not None:
        d["titles"][0]["auto_chapter_menu"] = dict(d["titles"][0].get("auto_chapter_menu") or {})
    return d


@unittest.skipUnless(have("ffmpeg"), "ffmpeg")
class TestThemeWidthFits(unittest.TestCase):
    """A theme's highlight width never makes a generated menu unbuildable."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="oncemore-bh-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def layout(self, data, menu_id="chapters"):
        p = P.build_project(data, os.path.join(self.dir, "project.oncemore.json"), check_files=False)
        m = p.menu(menu_id)
        return m, menu_mod.MenuBuilder(p, self.dir).layout(m)

    def test_every_width(self):
        for width in (4, 6, 9, 12):
            with self.subTest(width=width):
                m, geoms = self.layout(chaptered(width=width))
                self.assertTrue(m.themed_width)
                self.assertEqual(len(geoms), len(m.buttons))
                self.assertLessEqual({g.stroke for g in geoms}.pop(), width)

    def test_thin_widths_are_kept(self):
        for width in (2, 3, 5):
            _, geoms = self.layout(chaptered(width=width))
            self.assertEqual({g.stroke for g in geoms}, {width})

    def test_a_menus_own_width_is_still_an_error(self):
        """Buttons somebody placed: said, so they can move them."""
        d = sample_project()
        main = d["menus"][0]
        main.pop("background", None)
        main["highlight_width"] = 12
        bs = main["buttons"]
        for b in bs:
            b["highlight"] = "frame"
        bs[1]["x"], bs[1]["y"] = bs[0]["x"], bs[0]["y"] + 50
        with self.assertRaises(ProjectError):
            self.layout(d, "main")
        main.pop("highlight_width")
        d["disc"]["theme"] = {"highlight_width": 12}
        m, geoms = self.layout(d, "main")              # (the theme's: as far as it fits)
        self.assertTrue(m.themed_width)
        self.assertLess(geoms[0].stroke, 12)


class TestSlotPreview(unittest.TestCase):
    def test_slots_do_not_stop_a_menu(self):
        d = sample_project()
        for t in d["titles"]:
            t.pop("source", None)
        with self.assertRaises(ProjectError):
            P.build_project(d, "/virtual/project.oncemore.json", check_files=False) \
                if False else P.build_project(d, os.path.join(tempfile.gettempdir(), "nowhere", "p.json"),
                                              check_files=True)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        for m in d["menus"]:
            for k in ("background", "audio", "background_video"):
                m.pop(k, None)
        d["disc"].pop("font", None)
        p = P.build_project(d, os.path.join(tmp, "project.oncemore.json"), check_files=True, slots=True)
        self.assertTrue(any("no recording yet" in w for w in p.warnings))

    def test_the_app_previews_with_slots(self):
        import inspect
        from oncemore.gui import server
        # the preview goes through _render_preview (shared with the names
        # menu's preview since §204), which builds with slots
        self.assertIn("self._render_preview(", inspect.getsource(server.Handler.api_post_preview))
        self.assertIn("slots=True", inspect.getsource(server.Handler._render_preview))


class TestTemplateFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        p = mock.patch.dict(os.environ, {"ONCEMORE_TEMPLATES": os.path.join(self.tmp, "lib")})
        p.start()
        self.addCleanup(p.stop)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, "media"))

    def test_a_menu_picture_that_is_also_a_still_clip(self):
        with open(os.path.join(self.proj, "media", "bg.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
        with open(os.path.join(self.proj, "media", "show.mp4"), "wb") as f:
            f.write(b"x")
        d = sample_project()
        d["menus"][0]["background"] = "media/bg.png"
        d["titles"][0].pop("source", None)
        d["titles"][0]["clips"] = [{"source": "media/bg.png", "duration": 0.5}, {"source": "media/show.mp4"}]
        tid = projecttemplates.save(d, "pic", self.proj)
        folder = os.path.join(self.tmp, "lib", "projects", tid)
        self.assertTrue(os.path.isfile(os.path.join(folder, "assets", "media", "bg.png")))
        self.assertFalse(os.path.exists(os.path.join(folder, "assets", "media", "show.mp4")))

    def test_import_beside_a_generated_page(self):
        d = sample_project()
        d["titles"][0]["chapters"] = [float(10 * i) for i in range(20)]
        d["titles"][0]["auto_chapter_menu"] = {"id": "chapters"}
        tpl = sample_project()
        tpl["menus"][0]["id"] = "chapters_2"
        for b in tpl["menus"][0]["buttons"]:
            b["action"] = "stop"
        tpl["disc"].pop("first_play", None)
        for t in tpl["titles"]:
            t.pop("auto_chapter_menu", None)
            t["end_action"] = "stop"
        tid = projecttemplates.save(tpl, "pages", self.proj)
        out, report = projecttemplates.import_parts(tid, d, self.proj, menus=True, disc=False, titles=False,
                                                    write=False)[:2]
        ids = [m["id"] for m in out["menus"]]
        self.assertNotIn("chapters_2", ids)
        p = P.build_project(out, os.path.join(self.proj, "project.oncemore.json"), check_files=False)
        self.assertEqual(len({m.id for m in p.menus}), len(p.menus))


class TestBurnHint(unittest.TestCase):
    def test_not_from_the_images_name(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        folder = os.path.join(tmp, "Busy Bees 2026")
        os.makedirs(folder)
        iso = os.path.join(folder, "show.iso")
        with open(iso, "wb") as f:
            f.write(b"\0" * 2048 * 20)
        log = os.path.join(tmp, "burn.log")

        def run(cmd, log=None, **kw):
            with open(log, "w", encoding="utf-8") as f:
                f.write("$ " + " ".join(cmd) + "\nwrite failed: input/output error\n")
            raise ToolFailedError("burning the disc failed", details={"log": log, "output": ""})
        with mock.patch.object(tools, "run", run), mock.patch.object(burn, "find_layer_break", lambda *a: None), \
                mock.patch.object(burn, "check_size", lambda *a, **k: None), \
                mock.patch.object(burn, "command", lambda iso, dev, lb, speed=None: ["growisofs", "-Z", f"/dev/sr0={iso}"]), \
                mock.patch.object(tools, "require", lambda *a, **k: None):
            with self.assertRaises(ToolFailedError) as c:
                burn.burn(iso, mock.Mock(), log=log, layer_break=None)
        self.assertEqual(c.exception.details["problem"], "other")


if __name__ == "__main__":
    unittest.main()
