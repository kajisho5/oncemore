"""Everything of a designed menu can be pressed (DECISIONS §494, §485)."""

import unittest

from . import press_all
from .engine20 import ENGINE


@unittest.skipUnless(ENGINE, "needs the Rust engine (ONCEMORE_TEST_ENGINE or ONCEMORE_RUST_BIN)")
class TestDesignsPressed(press_all.Pressed, unittest.TestCase):
    def test_a_designed_menu_and_one_without(self):
        self.every("designed", "own_design")


if __name__ == "__main__":
    unittest.main()
