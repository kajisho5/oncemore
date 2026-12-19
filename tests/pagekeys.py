"""The keys a browser test presses, as the page under test reads them.

The app takes ⌘ for its shortcuts and for adding to a selection on a Mac,
and Ctrl elsewhere (app.js: `IS_MAC`, `modKey`, `addsToSelection`). A test
that pressed Control ran only off a Mac until the macOS CI job installed
Playwright (DECISIONS §424); there Control-click is a right click and
Control+Z is not undo. So a test asks the page which it is (DECISIONS §433).
"""


# The Control key itself, where a test means it on any platform (a Ctrl + right click).
CONTROL = ["Control"]


def is_mac(page):
    """True when the page runs as on a Mac (app.js's IS_MAC)."""
    return bool(page.evaluate("IS_MAC"))


def mod(page):
    """The key the app's shortcuts take on this page: "Meta" (⌘) on a Mac, else "Control"."""
    return "Meta" if is_mac(page) else "Control"


def as_other_platform(page, mac):
    """Before the page loads: make it run as on a Mac (`mac` true) or as off one,
    whatever the machine running the test is."""
    platform = "MacIntel" if mac else "Linux x86_64"
    page.add_init_script(
        "Object.defineProperty(Navigator.prototype, 'platform', "
        f"{{get: () => {platform!r}, configurable: true}});")
