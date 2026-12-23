"""A burn says what it is doing, and no time left that is not its own (DECISIONS §534)."""
import unittest

from .engine20 import Case

BURN = {"event": "step", "step": "burn", "message": "Burning the disc"}
BACK = {"event": "step", "step": "burn_check", "message": "Reading the disc back"}
SHOW = """(events) => { S.leftTab = "build"; S.job = { id: "x", done: false, elapsed: 6320, remaining: null };
  S.jobEvents = [{ event: "step", step: "iso", message: "Making the disc image" }, ...events]; renderSidebar(); }"""


class TestBuildPanel(Case):
    def test_a_burn_that_says_nothing_of_how_far_it_is(self):
        d = self.folder({"version": 1, "disc": {"label": "SAYS", "format": "dvd", "standard": "NTSC", "aspect": "16:9"}, "menus": [], "titles": []})
        with self.page(self.serve(d)) as page:
            page.evaluate(SHOW, [BURN])
            row = page.locator(".steps li").first
            self.assertIn("in progress", row.inner_text())
            self.assertIn("25 minutes at 4×", row.inner_text())
            self.assertEqual(row.locator(".progress.unknown").count(), 1)
            self.assertEqual(page.inner_text("#job-times"), "1:45:20 elapsed")
            page.evaluate(SHOW, [BURN, {"event": "progress", "step": "burn", "fraction": 1.0}, BACK,
                                 {"event": "progress", "step": "burn_check", "fraction": 0.4}])
            rows = page.locator(".steps li").all_inner_texts()
            self.assertIn("Reading the disc back", rows[0])
            self.assertIn("40%", rows[0])
            self.assertIn("✓", rows[1])
            self.assertEqual(page.locator(".progress.unknown").count(), 0)


if __name__ == "__main__":
    unittest.main()
