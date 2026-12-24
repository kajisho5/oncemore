---
name: verify
description: Checks a change to oncemore on real discs before it is called done. Makes a disc with the changed engine, looks at its menus and pictures, compares it file by file with the disc the last release makes, takes pictures of a changed screen, and tries to break it. Use when a change to the engine, the app's page or the disc formats is ready, before its pull request, and whenever only tests say that a disc is right.
---

# Make the disc, look at it, compare it

The worst fault is a disc that was said to be right and is wrong in somebody's
player. Tests that pass are not enough to say "done": make the disc, look at it,
compare it with the one from before the change, and then finish.

Run the commands from the root of the repository. `/tmp/v` stands for a new,
empty folder: take another one for every round (the sample is not written over
an old one).

## 1. Make the disc and look at it

```sh
cargo build --release --manifest-path rust/Cargo.toml
E=$PWD/rust/target/release/oncemore-core
export ONCEMORE_THREADS=1
python3 -c "from tests import press_all; press_all.make('/tmp/v/sample', 'dvd', two=True)"
$E cli build /tmp/v/sample -o /tmp/v/now --try
$E cli try /tmp/v/now --project /tmp/v/sample --save /tmp/v/report.html
```

* The sample has nearly everything a project can have. For a Blu-ray, write
  `'bluray'` instead of `'dvd'`.
* `report.html` has every menu, with a frame around each button, and the first
  picture of every chapter. Open it in a browser, take a picture of the whole
  page and look at it.
* What was changed is not in the sample? Make a project that has it, and do the
  same with that.

## 2. Compare it with the disc from before

```sh
gh release download -R kajisho5/oncemore -p oncemore-linux-x86_64.tar.gz -D /tmp/v
tar -xzf /tmp/v/oncemore-linux-x86_64.tar.gz -C /tmp/v
/tmp/v/oncemore/bin/oncemore build /tmp/v/sample -o /tmp/v/before --no-cache --no-try
diff -rq /tmp/v/before /tmp/v/now
```

* The same engine makes the same disc, to the last byte. Look into every file
  that differs until you can say that this is what the change was meant to do.
* Keep `ONCEMORE_THREADS=1` for both. With more threads, a title that takes the
  encoder to the limit of its rate (the sample's picture show, on a Blu-ray)
  comes out in other bytes each time.
* Has `rust/` changed on main since the last release? Then compare with an
  engine built from main in another folder, not with the released one.

## 3. When a screen was changed

Take pictures of the changed screen, and of the dialogs opened from it, and put
them beside the same screens from before: in Japanese and dark, and in English
and light in a small window (1024×700). `press_all.VIEWS` names the screens and
what opens them; this takes the title `t1`:

```sh
python3 - "$E" /tmp/v/oncemore/bin/oncemore /tmp/v/sample t1 <<'E'
import os, re, subprocess, sys, unittest
from playwright.sync_api import sync_playwright
from tests import press_all, test_gui
now, before, sample, view = sys.argv[1:]
out = os.path.dirname(sample)
env = dict(os.environ, ONCEMORE_CONFIG=f"{out}/config", ONCEMORE_UPDATE_AT_START="0")
with sync_playwright() as p:
    browser = test_gui.TestGuiBrowser.launch(unittest.TestCase(), p)
    for name, engine in (("before", before), ("now", now)):
        app = subprocess.Popen([engine, "gui", sample, "--no-browser"], env=env, stderr=subprocess.PIPE, text=True)
        address = next(m[0] for m in (re.search(r"http://\S+", line) for line in app.stderr) if m)
        for lang, theme, width, height in (("ja-JP", "dark", 1400, 900), ("en-US", "light", 1024, 700)):
            page = browser.new_page(viewport={"width": width, "height": height}, locale=lang)
            page.goto(address)
            page.wait_for_function("() => typeof S !== 'undefined' && !!S.project")
            page.evaluate(f"store.set('theme', '{theme}'); applyTheme(); {press_all.VIEWS[view]}")
            page.wait_for_load_state("networkidle")
            page.screenshot(path=f"{out}/{view}-{theme}-{name}.png")
            page.close()
        app.kill()
    browser.close()
E
```

Start the released engine itself, as here. `test_gui.GuiServer` gives every
engine the repository's page, so its "before" would be the page after.

## 4. Break it on purpose

* a project with nothing in it, and one whose media are gone
* very long names, vertical writing, emoji
* a video of 0 seconds, one of a single frame, one too long for the disc
* the making of the disc stopped in the middle, then made again

It passes when it works, or refuses and says what to do.

## 5. Say what was done and what was seen

Write into the report the commands that were run, what the try answered, and
what was seen in the pictures. Whatever was not done is reported as not done.
The Mac app itself and real players at home cannot be checked this way: say so.
