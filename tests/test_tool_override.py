"""A program named by ONCEMORE_FFMPEG and the like is that program or none (DECISIONS §425)."""

import os
import tempfile
import unittest
from unittest import mock

from oncemore import tools


def fake(folder, name):
    path = os.path.join(folder, name)
    with open(path, "w") as f:
        f.write("#!/bin/sh\nexit 0\n")
    os.chmod(path, 0o755)
    return path


class ToolOverride(unittest.TestCase):
    def setUp(self):
        tools.reset_cache()
        self.addCleanup(tools.reset_cache)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.bin = os.path.join(self.tmp.name, "bin")
        os.mkdir(self.bin)
        self.on_path = fake(self.bin, "ffmpeg")

    def find(self, env, macos=False, kegs=()):
        with mock.patch.dict(os.environ, dict(env, PATH=self.bin)), \
                mock.patch.object(tools, "is_macos", return_value=macos), \
                mock.patch.object(tools, "_FFMPEG_KEGS", tuple(kegs)):
            tools.reset_cache()
            return tools.find("ffmpeg")

    def test_unset_falls_back_to_path(self):
        self.assertEqual(self.find({"ONCEMORE_FFMPEG": ""}), self.on_path)

    def test_a_named_program_that_is_not_there_is_not_replaced(self):
        missing = os.path.join(self.tmp.name, "nowhere", "ffmpeg")
        self.assertIsNone(self.find({"ONCEMORE_FFMPEG": missing}))

    def test_not_replaced_by_a_homebrew_keg_either(self):
        keg = os.path.join(self.tmp.name, "keg")
        os.mkdir(keg)
        fake(keg, "ffmpeg")
        missing = os.path.join(self.tmp.name, "nowhere", "ffmpeg")
        self.assertIsNone(self.find({"ONCEMORE_FFMPEG": missing}, macos=True, kegs=[keg]))
        self.assertEqual(self.find({"ONCEMORE_FFMPEG": ""}, macos=True, kegs=[keg]), os.path.join(keg, "ffmpeg"))

    def test_a_named_program_that_is_there_is_used(self):
        other = fake(self.tmp.name, "my-ffmpeg")
        self.assertEqual(self.find({"ONCEMORE_FFMPEG": other}), other)
        self.assertEqual(self.find({"ONCEMORE_FFMPEG": "ffmpeg"}), self.on_path)


if __name__ == "__main__":
    unittest.main()
