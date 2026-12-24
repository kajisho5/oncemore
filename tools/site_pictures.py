"""The pictures of the site and the README, made again from the app as it is (DECISIONS §560).

    python tools/site_pictures.py app <oncemore-core> [ja|en]      docs/images/app-<view>-<lang>.webp
    python tools/site_pictures.py social                           docs/images/social-preview[-ja].png

The disc in them is made up: a recital, from six pictures drawn for oncemore (docs/images/demo/), with a sound made
here. Needs ffmpeg, Pillow and Playwright with Chromium. Nobody's recording, name or picture is in it.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGES = os.path.join(ROOT, "docs", "images")
SIZE = (1280, 800)
#: (picture, seconds) of each title's chapters
PARTS = [[("ballet", 100), ("candles", 130), ("hills", 120), ("city", 110), ("sea", 140), ("concert", 120)],
         [("sea", 90), ("city", 120), ("ballet", 150)], [("concert", 60), ("candles", 40)]]
WORDS = {
    "ja": {"folder": "冬の発表会 2026", "heading": "くるみ割り人形", "sub": "冬の発表会 2026", "titles": ["第1部", "第2部", "カーテンコール"],
           "chapters": [["序曲", "クリスマスの夜", "雪の国", "夜の街", "海辺", "フィナーレ"], ["開幕", "夜の部", "花のワルツ"], ["ごあいさつ", "見送り"]],
           "lines": ["ようこそお越しくださいました。", "雪の国の場面です。", "最後の曲になりました。", "ありがとうございました。"]},
    "en": {"folder": "Winter gala 2026", "heading": "The Nutcracker", "sub": "Winter gala 2026", "titles": ["Act one", "Act two", "Curtain call"],
           "chapters": [["Overture", "Christmas eve", "The snow", "By night", "The sea", "Finale"], ["Opening", "The night", "Waltz"], ["Thanks", "Goodbye"]],
           "lines": ["Good evening, and welcome.", "The land of snow.", "And now the last dance.", "Thank you for coming."]}}


def run(*args, **more):
    return subprocess.run([str(a) for a in args], check=True, stdin=subprocess.DEVNULL, capture_output=True, **more)


def clock(s):
    return f"{int(s) // 3600:02d}:{int(s) // 60 % 60:02d}:{int(s) % 60:02d}"


def recital(engine, lang, folder):
    """The project: its videos, its subtitles, and the menus one of the app's designs makes of them."""
    w, media = WORDS[lang], os.path.join(folder, "media")
    os.makedirs(media)

    def ten_seconds(name):
        """The picture, slowly moving; as often as it is wanted, one after another."""
        out = os.path.join(folder, name + ".ts")
        move = "scale=1408:792,crop=1280:720:x='64+60*sin(2*PI*t/10)':y='36+30*cos(2*PI*t/10)',setsar=1,format=yuv420p"
        run("ffmpeg", "-v", "error", "-y", "-loop", 1, "-framerate", "30000/1001", "-t", "10.01", "-i",
            os.path.join(IMAGES, "demo", name + ".jpg"), "-vf", move, "-c:v", "libx264", "-preset", "veryfast", "-crf", 21, "-g", 30,
            "-bf", 0, out)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(ten_seconds, sorted({n for part in PARTS for n, _ in part})))
    # (a sound that rises and falls as music does)
    song = os.path.join(folder, "song.ts")
    run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
        "aevalsrc=exprs='0.5*(0.35+0.3*sin(2*PI*t/23)+0.35*abs(sin(2*PI*t/3.1)*sin(2*PI*t/7.7)))*(0.5*sin(2*PI*220*t)+0.3*sin(2*PI*277.2*t)"
        "+0.2*sin(2*PI*329.6*t))*(0.6+0.4*abs(sin(PI*t*2.2)))':s=48000:d=71", "-ac", 2, "-c:a", "aac", "-b:a", "128k", song)
    titles = []
    for k, part in enumerate(PARTS):
        seconds, chapters, listing = 0, [], os.path.join(folder, f"{k}.txt")
        with open(listing, "w", encoding="utf-8") as f:
            for (name, long), chapter in zip(part, w["chapters"][k]):
                chapters.append({"time": clock(seconds), "name": chapter})
                f.write(f"file '{os.path.join(folder, name + '.ts')}'\n" * (long // 10))
                seconds += long
        source = os.path.join("media", w["titles"][k] + ".mp4")
        run("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", 0, "-i", listing, "-stream_loop", -1, "-i", song, "-map", "0:v",
            "-map", "1:a", "-c", "copy", "-t", seconds, "-movflags", "+faststart", os.path.join(folder, source))
        titles.append({"id": f"t{k + 1}", "name": w["titles"][k], "source": source, "chapters": chapters})
    with open(os.path.join(media, "subtitles.srt"), "w", encoding="utf-8") as f:
        for k in range(28):
            f.write(f"{k + 1}\n{clock(6 + 25 * k)},000 --> {clock(6 + 25 * k + 9)},000\n{w['lines'][k % 4]}\n\n")
    titles[0]["subtitles"] = [{"file": "media/subtitles.srt", "lang": lang}]
    path = os.path.join(folder, "project.oncemore.json")
    # (the design looks for its picture in the videos; it is to be the stage: that is all they show until it is made)
    run("ffmpeg", "-v", "error", "-y", "-i", os.path.join(folder, "ballet.ts"), "-c", "copy", os.path.join(media, "stage.mp4"))
    lent = [{**x, "source": "media/stage.mp4", "chapters": [{**c, "time": n} for n, c in enumerate(x["chapters"][:None if x is titles[0] else 1])]}
            for x in titles]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "disc": {"label": w["heading"], "standard": "NTSC", "aspect": "16:9",
                                           "format": "bluray"}, "titles": lent, "menus": []}, f, ensure_ascii=False)
    run(engine, "cli", "design", "make", folder, "--design", "curtain", "--heading", w["heading"], "--sub", w["sub"], "--lang", lang)
    with open(path, encoding="utf-8") as f:
        project = json.load(f)
    os.remove(os.path.join(media, "stage.mp4"))
    for made, own in zip(project["titles"], titles):
        made.update(source=own["source"], chapters=own["chapters"])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(project, f, ensure_ascii=False)
    for name in os.listdir(folder):
        if name.endswith((".ts", ".txt")):
            os.remove(os.path.join(folder, name))


def app(engine, lang, views=None, folder=None):
    from PIL import Image
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, ROOT)
    from tests import test_gui
    above = tempfile.mkdtemp(prefix="oncemore-pictures-")
    try:
        if folder is None:
            folder = os.path.join(above, WORDS[lang]["folder"])
            recital(engine, lang, folder)
        server = test_gui.GuiServer(folder, engine)
        with sync_playwright() as p:
            browser = test_gui.TestGuiBrowser.launch(None, p)
            context = browser.new_context(viewport={"width": SIZE[0], "height": SIZE[1]}, device_scale_factor=2, color_scheme="dark",
                                          bypass_csp=True, locale={"ja": "ja-JP", "en": "en-US"}[lang])
            page = context.new_page()
            page.goto(f"{server.base}/#token={server.app.token}")
            page.locator(".nav-item[data-id=t1]").wait_for()
            # (the path of a trial folder says nothing: it is left out of the picture)
            page.add_style_tag(content="#statusbar > .mono:last-child { visibility: hidden }")
            for name in views or VIEWS:
                VIEWS[name](page)
                page.wait_for_load_state("networkidle")
                page.wait_for_function("""() => [...document.images].every((i) => {
                    const r = i.getBoundingClientRect();
                    return !r.width || r.bottom < 0 || r.top > innerHeight || i.complete && i.naturalWidth;
                })""")
                page.evaluate("() => document.fonts.ready.then(() => new Promise((ok) => setTimeout(ok, 700)))")
                path = os.path.join(above, name + ".png")
                page.screenshot(path=path)
                Image.open(path).convert("RGB").save(os.path.join(IMAGES, f"app-{name}-{lang}.webp"), quality=86, method=6)
                print(lang, name, flush=True)
            browser.close()
        server.close()
    finally:
        shutil.rmtree(above, True)


def menu(page):
    page.evaluate("select('menu', 'top')")
    page.locator("#stage .words").first.wait_for()


def title(page):
    page.evaluate("select('title', 't1')")
    page.locator(".tl-wave").first.wait_for()


def flow(page):
    page.evaluate("select('flow')")


def check(page):
    page.evaluate("finalCheckBox()")
    page.locator(".fc-tabs button").nth(1).click()


def play(page):
    page.evaluate("select('sim')")
    page.locator("#sim-screen img, #sim-screen video").first.wait_for()


def designs(page):
    page.evaluate("designBox()")
    page.locator("#modal img").first.wait_for()


VIEWS = {"menu": menu, "title": title, "flow": flow, "play": play, "designs": designs, "check": check}


if __name__ == "__main__":
    if sys.argv[1:2] == ["app"] and len(sys.argv) in (3, 4):
        for language in sys.argv[3:] or ["ja", "en"]:
            app(os.path.abspath(sys.argv[2]), language)
    else:
        sys.exit(__doc__)
