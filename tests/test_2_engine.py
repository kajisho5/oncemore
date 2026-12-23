"""The parts the tests of 2.0 share (tests/engine20.py; DECISIONS §491): the engine answers a command, serves the app
and is known to the page."""

import os
import unittest

from .engine20 import Case


class Engine(Case):
    def test_a_command(self):
        d = os.path.join(self.folder(), "show")
        self.cli("init", d)
        self.assertEqual(self.read(d)["version"], 1)
        self.assertTrue(self.events("validate", d)[-1]["ok"])
        self.cli("validate", os.path.join(d, "nothing"), ok=False)

    def test_the_state(self):
        d = self.folder()
        server = self.serve(d)
        self.assertEqual(server.call("/api/new", "POST", {"sample": True})[0], 200)
        self.assertEqual(server.call("/api/state")[1]["engine"], "rust")


class Page(Case):
    def test_a_page(self):
        server = self.serve(self.folder())
        server.call("/api/new", "POST", {"sample": True})
        with self.page(server) as pg:
            self.assertTrue(pg.evaluate("is2()"))
            pg.locator(".nav-item[data-view=title][data-id=t2]").wait_for()
            self.saved(pg)


if __name__ == "__main__":
    unittest.main()
