"""UHD, HDR and Dolby TrueHD (DECISIONS §238): ROADMAP's *Not planned* and
both READMEs' *Known limitations* say what oncemore does, and the code
behind it is checked so that the text has to change with it (as
tests/test_promises.py does for README's promises)."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

from oncemore import scaffold, tools
from oncemore.project import Title

from .helpers import ROOT, run_cli


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def section(text, head):
    return text.split(head, 1)[1].split("\n## ", 1)[0]


class TestPolicyText(unittest.TestCase):
    def test_roadmap_not_planned(self):
        text = section(read("docs", "ROADMAP.md"), "**Not planned**")
        for word in ("UHD Blu-ray", "§504", "HDR10", "HLG", "Dolby\n  Vision", "tone-mapped",
                     "Dolby TrueHD", "§238"):
            self.assertIn(word, text)

    def test_readmes_known_limitations(self):
        en = section(read("README.md"), "## Known limitations")
        self.assertIn("Every output is SDR but the 4K Blu-ray", en)
        self.assertIn("HLG, HDR10+ and Dolby Vision are written nowhere", en)
        self.assertIn("Dolby TrueHD is not written", en)
        ja = section(read("README.ja.md"), "## 既知の制限")
        self.assertIn("4K Blu-ray（2.0、実験的）を HDR10 にできるほかは、出力はすべて SDR", ja)
        self.assertIn("Dolby TrueHD は書き込みません", ja)


class TestPolicyFacts(unittest.TestCase):
    def test_schema_codecs_and_sizes(self):
        schema = json.loads(read("schema", "project.schema.json"))
        d = schema["$defs"]
        self.assertEqual(d["title"]["properties"]["audio"]["properties"]["codec"]["enum"],
                         ["ac3", "lpcm", "dts"])
        self.assertEqual(d["disc"]["properties"]["bluray"]["properties"]["video"]["enum"],
                         ["1080", "720"])
        self.assertEqual(d["title"]["properties"]["dynamic_range"]["enum"], ["hdr10", "sdr"])
        self.assertTrue(Title.__dataclass_fields__["tone_map"].default)

    @unittest.skipUnless(tools.find("ffmpeg"), "needs ffmpeg")
    def test_truehd_cannot_be_copied(self):
        d = tempfile.mkdtemp(prefix="oncemore-thd-")
        self.addCleanup(shutil.rmtree, d, True)
        scaffold.init(d)
        src = os.path.join(d, "media", "sample_b.mp4")
        out = os.path.join(d, "media", "thd.mkv")
        subprocess.run([tools.find("ffmpeg"), "-v", "error", "-y", "-i", src, "-c:v", "copy",
                        "-c:a", "truehd", "-strict", "-2", "-ar", "48000", out], check=True)
        path = os.path.join(d, "project.oncemore.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["titles"][1]["source"] = "media/thd.mkv"
        data["titles"][1].setdefault("audio", {})["passthrough"] = True
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        rc, out, err = run_cli("validate", d)
        self.assertNotEqual(rc, 0)
        self.assertIn("is truehd 48000 Hz; only 48 kHz AC-3 can be copied", out + err)


if __name__ == "__main__":
    unittest.main()
