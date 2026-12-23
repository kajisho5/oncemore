"""A try on a Mac is set up as CI's Mac job is (DECISIONS §539)."""

import unittest

from tools import mac_probe


class TestMacProbe(unittest.TestCase):
    def test_set_up_as_ci_is(self):
        with open(mac_probe.CI, encoding="utf-8") as f:
            text = f.read()
        out = mac_probe.workflow(text, "echo one\necho two", 2)
        steps = mac_probe.setup(text)
        self.assertIn(steps, text)                     # (word for word)
        self.assertIn(steps + "      - name: The try\n        run: |\n          echo one\n          echo two\n", out)
        for tool in ("macos/ci_tools.sh install", "playwright install chromium webkit", "cargo build --release", "tools/ci_needs.py"):
            self.assertIn(tool, steps)
        self.assertNotIn(mac_probe.TESTS, out)


if __name__ == "__main__":
    unittest.main()
