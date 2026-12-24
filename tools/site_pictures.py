"""The pictures of the site and the README, made again from the app as it is (DECISIONS §560).

    python tools/site_pictures.py app <oncemore-core> [ja|en]      docs/images/app-<view>-<lang>.webp
                                                                   and what the steps show of them, and the printed sheets
    python tools/site_pictures.py fonts                            site/fonts/title-<lang>.woff2: the headings' letters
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
            for name in views or VIEWS:
                wide, high = LARGER.get(name, SIZE)
                context = browser.new_context(viewport={"width": wide, "height": high}, device_scale_factor=2 * SIZE[0] / wide, color_scheme="dark",
                                              bypass_csp=True, locale={"ja": "ja-JP", "en": "en-US"}[lang])
                page = context.new_page()
                page.goto(f"{server.base}/#token={server.app.token}")
                page.locator(".nav-item[data-id=t1]").wait_for()
                # (the path of a trial folder says nothing: it is left out of the picture)
                page.add_style_tag(content="#statusbar > .mono:last-child { visibility: hidden }")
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
                context.close()
                print(lang, name, flush=True)
            browser.close()
        server.close()
        if views is None:
            steps(lang)
            printed(engine, lang, folder)
    finally:
        shutil.rmtree(above, True)


#: the views that need a window larger than SIZE to be seen whole
LARGER = {"menu": (1600, 1000), "flow": (1600, 1120)}


def split(page, side, to):
    """A splitter dragged: "left" to that width of the panel, "timeline" to that height"""
    box = page.locator(f".splitter[data-split={side}]").bounding_box()
    x, y = box["x"] + min(box["width"] / 2, 500), box["y"] + min(box["height"] / 2, 300)
    now = page.evaluate("(s) => s === 'left' ? $('#p-left').offsetWidth : $('#p-timeline').offsetHeight", side)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(*((x + to - now, y) if side == "left" else (x, y + now - to)), steps=5)
    page.mouse.up()
    page.mouse.move(700, page.viewport_size["height"] - 4)


def menu(page):
    page.evaluate("select('menu', 'top')")
    page.locator("#stage .words").first.wait_for()
    # a menu has no timeline: that panel is made small, and the menu is large
    split(page, "timeline", 90)
    split(page, "left", 330)


def title(page):
    page.evaluate("select('title', 't1')")
    page.locator(".tl-wave").first.wait_for()


def flow(page):
    page.evaluate("select('flow')")
    split(page, "timeline", 90)
    split(page, "left", 250)


def check(page):
    page.evaluate("finalCheckBox()")
    page.locator(".fc-tabs button").nth(1).click()
    # (played once to its end: a picture of it stands there then)
    page.wait_for_function("() => { const v = document.querySelector('.fc-now video'); return v && v.currentTime > 0 && v.paused; }", timeout=60000)


def play(page):
    page.evaluate("select('sim')")
    page.locator("#sim-screen img, #sim-screen video").first.wait_for()


def designs(page):
    page.evaluate("designBox()")
    page.locator("#dz-view .dz-exact").wait_for(timeout=60000)
    # the dancer, who is on the screen until the second chapter, is the main picture
    first, until = page.evaluate("[P().titles[0].name, P().titles[0].chapters[1].time]")
    pictures = page.locator("#dz-strip button[data-still]")
    for i in range(pictures.count()):
        name, time = pictures.nth(i).get_attribute("title").rsplit(" ", 1)
        if name == first and time[:12] < until[:12]:
            pictures.nth(i).click()
            break
    # (each design is asked for again with it; the large view as the disc has it comes last)
    page.wait_for_function("() => !document.querySelector('#dz-view .dz-exact')")
    page.locator("#dz-view .dz-exact").wait_for(timeout=60000)
    page.evaluate("document.activeElement.blur()")


VIEWS = {"menu": menu, "title": title, "flow": flow, "play": play, "designs": designs, "check": check}


#: the part of a window that a step of the site speaks about: (the window, the part on a computer, the part on a phone)
STEPS = {"title": ((0, 215, 1935, 1600), (0, 1080, 1010, 1500)), "designs": ((102, 48, 2456, 1550), (140, 196, 1440, 1400)),
         "check": ((640, 240, 2470, 1290), (1078, 300, 2296, 1190)), "menu": (None, (545, 180, 2060, 1150))}


def steps(lang):
    """docs/images/step-<window>[-phone]-<lang>.webp, cut out of app-<window>-<lang>.webp"""
    from PIL import Image
    for name, (wide, phone) in STEPS.items():
        window = Image.open(os.path.join(IMAGES, f"app-{name}-{lang}.webp"))
        if wide:
            window.crop(wide).save(os.path.join(IMAGES, f"step-{name}-{lang}.webp"), quality=84, method=6)
        window.crop(phone).save(os.path.join(IMAGES, f"step-{name}-phone-{lang}.webp"), quality=84, method=6)


def printed(engine, lang, folder):
    """docs/images/print-{jacket,label}-<lang>.webp: what `oncemore print-files` made of the recital, as it is printed"""
    from PIL import Image
    run(engine, "cli", "print-files", folder)
    for kind in ("jacket", "label"):
        pdf = next(x for x in sorted(os.listdir(os.path.join(folder, "exports"))) if f"-{kind}" in x)
        run("pdftoppm", "-r", "220", "-singlefile", "-png", os.path.join(folder, "exports", pdf), os.path.join(folder, kind))
        sheet = Image.open(os.path.join(folder, kind + ".png")).convert("RGB")
        # what is not the white of the paper
        x0, y0, x1, y1 = Image.eval(sheet.convert("L"), lambda v: 255 if v < 235 else 0).getbbox()
        piece = sheet.crop((x0, y0, x1, y1))
        piece = piece.resize((1660, round(1660 * piece.height / piece.width)) if kind == "jacket" else (760, 760), Image.LANCZOS)
        piece.save(os.path.join(IMAGES, f"print-{kind}-{lang}.webp"), quality=86, method=6)
        print(lang, kind, piece.size, flush=True)


#: the fonts the headings are set in, of those the app brings for menus
TITLES = {"ja": ("ZenOldMincho-SemiBold.ttf", "OFL-zenoldmincho.txt"), "en": ("OncemoreSerifDisplay-Medium.ttf", "OFL-playfairdisplay.txt")}


def headings(lang):
    """Every letter of the headings (h1, h2) of a language's pages, those made at publication as well"""
    import re
    from html import unescape
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import site_help
    out = tempfile.mkdtemp(prefix="oncemore-site-")
    try:
        site_help.build(out)
        text = ""
        for folder, _, files in os.walk(out):
            if (os.path.relpath(folder, out).split(os.sep)[0] == "ja") == (lang == "ja"):
                for name in files:
                    if name.endswith(".html"):
                        with open(os.path.join(folder, name), encoding="utf-8") as f:
                            text += "".join(re.findall(r"<h[12][^>]*>(.*?)</h[12]>", f.read(), re.S))
    finally:
        shutil.rmtree(out, True)
    return set(unescape(re.sub(r"<[^>]*>|\s", "", text)))


def closer(path):
    """The kana and the signs of a Japanese font each as wide as they look, as a headline is set by hand: the font gives
    every letter the same square and has no table of its own for it (`palt`)."""
    from fontTools.ttLib import TTFont
    font = TTFont(path)
    glyf, hmtx = font["glyf"], font["hmtx"]
    for code, name in font.getBestCmap().items():
        kana, sign = 0x3041 <= code <= 0x30ff, code in (0x3001, 0x3002)
        glyph = glyf[name]
        if not (kana or sign) or not glyph.numberOfContours:
            continue
        before, after = (52, 300) if sign else (52, 52)
        move = before - glyph.xMin
        if glyph.isComposite():
            for part in glyph.components:
                part.x += move
        else:
            glyph.coordinates.translate((move, 0))
        glyph.recalcBounds(glyf)
        hmtx[name] = (glyph.xMax + after, glyph.xMin)
    font.save(path)


def fonts():
    """site/fonts/title-<lang>.woff2: only the letters the headings need (fontTools and brotli); what is in it is in title-<lang>.txt"""
    from fontTools import subset
    out = os.path.join(ROOT, "site", "fonts")
    os.makedirs(out, exist_ok=True)
    for lang, (font, licence) in TITLES.items():
        # (with the figures and Latin letters of the version numbers, and the step numbers the style sheet counts)
        text = "".join(sorted(headings(lang) | set(map(chr, range(0x20, 0x7f)))))
        subset.main([os.path.join(ROOT, "oncemore", "fonts", font), "--text=" + text, "--flavor=woff2", "--layout-features=palt,kern,liga,lnum",
                     "--output-file=" + os.path.join(out, f"title-{lang}.woff2")])
        if lang == "ja":
            closer(os.path.join(out, f"title-{lang}.woff2"))
        with open(os.path.join(out, f"title-{lang}.txt"), "w", encoding="utf-8") as f:
            f.write(text + "\n")
        shutil.copy(os.path.join(ROOT, "oncemore", "fonts", licence), out)
        print(lang, len(text), "letters,", os.path.getsize(os.path.join(out, f"title-{lang}.woff2")), "bytes")


#: what the sharing pictures say: the headline of the home page, and what oncemore is
SOCIAL = {"ja": (["もう一度見たい一日を、", "一枚のディスクに。"], "メニュー付きのDVDとBlu-rayを作る、無料のMacアプリ", "ZenKakuGothicNew-Medium.ttf"),
          "en": (["The day you want to see", "once more, on a disc."], "DVDs and Blu-ray discs with menus. A free Mac app.", "OncemoreArchivo-Medium.ttf")}


def social():
    """docs/images/social-preview[-ja].png: the opening picture of the home page with its headline, 1280 x 640 (GitHub, X, and the head
    of the README); less than 1 MB, the most GitHub takes"""
    import base64
    import io
    from PIL import Image

    def data(kind, *path):
        with open(os.path.join(ROOT, *path), "rb") as f:
            return f"data:{kind};base64," + base64.b64encode(f.read()).decode()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/opt/pw-browsers/chromium"))
        for lang, (words, below, font) in SOCIAL.items():
            page = browser.new_page(viewport={"width": 1280, "height": 640})
            page.set_content(f"""<html lang="{lang}"><style>
@font-face {{ font-family: Title; src: url({data("font/woff2", "site", "fonts", f"title-{lang}.woff2")}); }}
@font-face {{ font-family: Text; src: url({data("font/ttf", "oncemore", "fonts", font)}); }}
body {{ margin: 0; width: 1280px; height: 640px; overflow: hidden; position: relative; background: #000; color: #f4f2ee; }}
.sky {{ position: absolute; left: 0; top: -196px; width: 1600px; }}
.logo {{ position: absolute; left: 72px; top: 56px; height: 44px; }}
h1 {{ position: absolute; left: 72px; top: 132px; margin: 0; font: 400 {64 if lang == "ja" else 70}px/{1.38 if lang == "ja" else 1.16} Title; letter-spacing: {".03em" if lang == "ja" else "-.01em"};
     white-space: nowrap; }}
p {{ position: absolute; left: 74px; top: {326 if lang == "ja" else 316}px; margin: 0; font: 400 {27 if lang == "ja" else 29}px/1.4 Text; white-space: nowrap; font-feature-settings: "palt"; }}
</style><img class="sky" src="{data("image/webp", "site", "art", "hero.webp")}"><img class="logo" src="{data("image/svg+xml", "docs", "images", "logo", "lockup-clear.svg")}">
<h1>{"<br>".join(words)}</h1><p>{below}</p>""")
            page.evaluate("Promise.all([document.fonts.ready, ...[...document.images].map((i) => i.decode())])")
            out = os.path.join(ROOT, "docs", "images", "social-preview-ja.png" if lang == "ja" else "social-preview.png")
            Image.open(io.BytesIO(page.screenshot())).convert("RGB").save(out, optimize=True)
            print(os.path.basename(out), os.path.getsize(out), "bytes")
        browser.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["app"] and len(sys.argv) in (3, 4):
        for language in sys.argv[3:] or ["ja", "en"]:
            app(os.path.abspath(sys.argv[2]), language)
    elif sys.argv[1:] == ["fonts"]:
        fonts()
    elif sys.argv[1:] == ["social"]:
        social()
    else:
        sys.exit(__doc__)
