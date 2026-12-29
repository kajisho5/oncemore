"""Exact button colours and opacity in the three Web menu overlays (§585)."""
import unittest
from pathlib import Path

from oncemore import png4, tools
from .test_2_overlap_576 import Overlap


@unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
class WebPalette(Overlap):
    def test_each_layer_keeps_the_palette_and_scales_only_the_indices(self):
        d = self.disc([dict(id="one", label="PLAY", x=120, y=140, action="title:t1", highlight="frame"),
                       dict(id="two", label="NEXT", x=470, y=240, action="title:t1", highlight="frame")])
        p = self.read(d)
        menu = p["menus"][0]
        menu.update(normal_color="#12345601", highlight_color="#FF6699", select_color="#EE224480",
                    highlight_width=10, duration=1)
        self.write(d, p)
        out = self.folder()
        self.cli("build", d, "--format", "web", "--fast", "--keep-work", "-o", out)
        for state in ("normal", "highlight", "select"):
            with self.subTest(state=state):
                path = Path(out, ".work", "menus", f"top.web-{state}.png")
                src, palette = png4.read_indexed_png(path.read_bytes())
                dst, actual = png4.read_indexed_png(Path(out, "menus", f"top-{state}.png").read_bytes())
                self.assertEqual((src.width, dst.width, src.height, dst.height), (720, 854, 480, 480))
                self.assertEqual(actual, palette)
                visible = {actual[k] for k in dst.used_indices() if actual[k][3]}
                self.assertEqual(visible, {png4.parse_color(menu[state + "_color"])})
                # The midpoint of each square pixel maps back to one menu pixel.
                columns = [int((x + 0.5) * src.width / dst.width) for x in range(dst.width)]
                reference = bytes(src.get(x, y) for y in range(src.height) for x in columns)
                self.assertEqual(bytes(dst.pixels), reference)
