"""What every browser test has: a box that is asked again."""

import time

try:
    from playwright.sync_api import Locator
except ImportError:
    pass
else:
    def _box(self, *, timeout=None, _once=Locator.bounding_box):
        """The app draws a view anew, and an element found a moment ago is no longer on the page: Playwright then
        answers None for its box. Asked again until there is one, as Playwright does itself before a click (§562)."""
        end = time.monotonic() + 5
        while not (box := _once(self, timeout=timeout)) and time.monotonic() < end:
            time.sleep(.01)
        return box

    Locator.bounding_box = _box
