"""Use the exported remote without losing the selected button."""
import functools
import http.server
import shutil
import threading
import unittest
from pathlib import Path

from .test_2_overlap_576 import Overlap


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class PlayerLanguage(Overlap):
    def test_exported_names_and_keys(self):
        d = self.disc([dict(id="b1", label="PLAY", x=80, y=150, size=24, action="title:t1"),
                       dict(id="b2", image="media/pic.png", width=120, x=450, y=150, action="chapter:t1:1")])
        self.ffmpeg("-f", "lavfi", "-i", "color=c=blue:s=120x60", "-frames:v", "1",
                    str(Path(d, "media", "pic.png")))
        project = self.read(d)
        project["menus"][0]["duration"] = 1
        self.write(d, project)
        out = self.folder()
        self.cli("build", d, "--format", "web", "--fast", "-o", out)
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=out)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        with self.page(self.serve(d), lang="ja-JP") as pg:
            pg.goto(f"http://127.0.0.1:{server.server_port}/index.html")
            pg.wait_for_selector("#hotspots button")
            self.assertEqual(pg.get_attribute("html", "lang"), "ja")
            self.assertEqual(pg.get_attribute("#hotspots button[data-id=b1]", "aria-label"), "PLAY")
            picture = pg.locator("#hotspots button[data-id=b2]")
            self.assertEqual(picture.get_attribute("aria-label"), "Film チャプター 1")
            pg.press("#screen", "ArrowRight")
            self.assertEqual(pg.evaluate("oncemorePlayer.state.button"), 1)
            pg.press("#language", "Enter")
            self.assertEqual(pg.get_attribute("html", "lang"), "en")
            self.assertEqual(pg.get_attribute("#remote", "aria-label"), "Remote")
            self.assertEqual(picture.get_attribute("aria-label"), "Film Chapter 1")
            self.assertEqual(pg.evaluate("oncemorePlayer.state.button"), 1)
            pg.press("#screen", "Enter")
            pg.wait_for_function("() => oncemorePlayer.state.domain === 'title'")
            pg.press("#screen", "m")
            pg.wait_for_selector("#hotspots button")
            pg.click("#language")
            self.assertEqual(pg.get_attribute("#remote [data-key=next]", "aria-label"), "次のチャプター")
