"""Parity cases of step 8a (DECISIONS §419): the menu renderer
(tests/rust_parity_cli8a.py runs them for the Python package,
rust/src/parity8a.rs for the Rust port).

A case is a project made up here (a disc, titles, one or two menus with
texts, shapes, pictures and buttons of every kind), built, and a
MenuBuilder run on it in a world: the folder, the fonts (real font files
made here: families with and without their bold and italic faces, some
without kana, a damaged one), and the answers of ffmpeg and ffprobe by
rule (what a label or a picture draws, in gray rectangles; what ffprobe
reads; files written; refusals)."""

import json
import os
import random
import sys


def C(fn, *args):
    return {"fn": fn, "args": list(args)}


MINOR = sys.version_info[1]

PLAIN = ["Play", "Chapters", "Extras", "Play all", "Scene 1", "Setup", "Two\nlines", "Long label that runs on and on",
         "Wave AV", "  spaced  ", "Back", "Next", "A\nB\nC", "To.", "x"]
TEXTS = PLAIN + ["あいう", "Café", "かな と ABC", "é", "Ünïcode", "漢字", "🎂 cake", "⭐"]


def _words(rng):
    return rng.choice(TEXTS) if rng.random() < 0.15 else rng.choice(PLAIN)
COLORS = ["#FFFFFF", "#00FF00", "#FF000080", "#00000000", "#ffffff", "#FFFF00", "#0000FFCC", "#12345678"]
DRAWTEXT_HELP = "drawtext AVOptions:\n  fontfile    <string>\n  text_align  <flags>\n  boxw  <int>\n"
DRAWTEXT_OLD = "drawtext AVOptions:\n  fontfile    <string>\n"


# -- the fonts -------------------------------------------------------------------------------

def _fonts(rng, folder):
    """Font files in families (each its own folder): {name: path}."""
    from tests import rust_parity_cases as base
    out = {}

    def add(sub, name, family, style, weight, italic, bold, damage=False):
        os.makedirs(os.path.join(folder, sub), exist_ok=True)
        data = base._face_bytes(rng, family, style, weight, italic, bold)
        if damage:
            data = data[:40]
        path = os.path.join(folder, sub, name)
        with open(path, "wb") as f:
            f.write(data)
        out[f"{sub}/{name}"] = path

    for k in range(3):
        add(f"sans{k}", "Sans-Regular.ttf", "Parity Sans", "Regular", 400, False, False)
        add(f"sans{k}", "Sans-Bold.ttf", "Parity Sans", "Bold", 700, False, True)
        add(f"sans{k}", "Sans-Italic.otf", "Parity Sans", "Italic", 400, True, False)
        if k != 1:
            add(f"sans{k}", "Sans-BoldItalic.ttf", "Parity Sans", "Bold Italic", 700, True, True)
    add("serif", "Serif.ttf", "Parity Serif", "Regular", 400, False, False)
    add("serif", "Serif Light.TTF", "Parity Serif", "Light", 300, False, False)
    add("mincho", "パリティ明朝.ttc", "パリティ明朝", "Regular", 400, False, False)
    add("broken", "Broken.ttf", "Broken", "Regular", 400, False, False, damage=True)
    with open(os.path.join(folder, "broken", "notes.txt"), "w") as f:
        f.write("not a font")
    out["broken/notes.txt"] = os.path.join(folder, "broken", "notes.txt")
    return out


# -- the project ------------------------------------------------------------------------------

def _style(rng, fonts, d):
    if rng.random() < 0.1:
        d["font"] = rng.choice(list(fonts.values()) + ["/nowhere/font.ttf"])
    if rng.random() < 0.25:
        d["outline"] = rng.choice(COLORS)
        if rng.random() < 0.5:
            d["outline_width"] = rng.choice([1, 2, 4])
    if rng.random() < 0.2:
        d["shadow"] = rng.choice(COLORS)
        if rng.random() < 0.5:
            d["shadow_offset"] = rng.choice([1, 3, 5])
    if rng.random() < 0.08:
        d["bold"] = True
    if rng.random() < 0.06:
        d["italic"] = True
    if rng.random() < 0.15:
        d["letter_spacing"] = rng.choice([1, 2, -1, 5])
    if rng.random() < 0.1:
        d["kerning"] = False
    if rng.random() < 0.12:
        d["rotate"] = rng.choice([15, -30, 90, 180, 7.5])
    if rng.random() < 0.08:
        d["flip"] = rng.choice(["horizontal", "vertical", "both"])
    return d


def _animate(rng, scales):
    r = rng.random()
    if r < 0.4:
        a = {"start": rng.choice([0, 0.5, 1.25]), "duration": rng.choice([1, 2, 0.75])}
        a.update(rng.choice([{"dx": -40}, {"dy": 25}, {"fade": True}, {"dx": 10, "dy": -10, "fade": True}]))
        if scales and rng.random() < 0.5:
            a["scale"] = rng.choice([0.5, 0.25, 1.5])
        return a
    keys = [{"t": 0, "dx": rng.choice([-40, 0, 30]), "opacity": rng.choice([0, 0.5, 1])}]
    t = 0
    for _ in range(rng.randint(1, 3)):
        t += rng.choice([0.5, 1, 1.5])
        keys.append({"t": t, "dx": rng.choice([0, 10, -5]), "dy": rng.choice([0, 8]),
                     "opacity": rng.choice([1, 0.25, 0.8])})
    return {"keys": keys}


def _text(rng, fonts, y):
    t = {"text": _words(rng), "x": rng.choice([20, 60, 300]), "y": y}
    if rng.random() < 0.5:
        t["size"] = rng.choice([18, 24, 36, 48])
    if rng.random() < 0.4:
        t["color"] = rng.choice(COLORS)
    if rng.random() < 0.2:
        t["align"] = rng.choice(["center", "right", "left"])
    if rng.random() < 0.2:
        t["line_spacing"] = rng.choice([4, 10, -2])
    if rng.random() < 0.25:
        t["width"] = rng.choice([80, 150, 300])
    if rng.random() < 0.12:
        t["vertical"] = True
        if rng.random() < 0.5:
            t["height"] = rng.choice([60, 120])
    if rng.random() < 0.12:
        t["underline"] = True
    if rng.random() < 0.1:
        t["strikethrough"] = True
    if rng.random() < 0.25:
        t["animate"] = _animate(rng, False)
    return _style(rng, fonts, t)


def _button(rng, fonts, j, x, y, titles):
    b = {"id": rng.choice([f"b{j}", f"btn_{j}", f"ch{j + 1}"]), "x": x, "y": y,
         "action": rng.choice([f"title:{t}" for t in titles] + [f"chapter:{titles[0]}:2", "playall", "stop"])}
    kind = rng.random()
    if kind < 0.6:
        b["label"] = _words(rng)
    elif kind < 0.75:
        b["image"] = rng.choice(["/m/icon.png", "/m/star.png", "/m/icon.png", "/m/star.png", "/m/clear.png"])
        b["highlight"] = rng.choice(["frame", "shape", "frame"])
        if rng.random() < 0.4:
            b["width"] = rng.choice([60, 100])
    elif kind < 0.85:
        b["label"] = rng.choice(PLAIN + [""])
        b["highlight_image"] = rng.choice(["/m/glow.png", "/m/glow.png", "/m/glow.png", "/m/clear.png"])
    else:
        b["label"] = _words(rng)
        b["highlight_area"] = {"x": x - 4, "y": y - 4, "w": rng.choice([60, 120]), "h": rng.choice([30, 44]),
                               "form": rng.choice(["rectangle", "ellipse"]), "filled": rng.random() < 0.5}
    if "label" in b and "highlight_area" not in b and "highlight_image" not in b and rng.random() < 0.5:
        b["highlight"] = rng.choice(["underline", "shape", "frame"])
    if rng.random() < 0.2 and b["action"].startswith(("title:", "chapter:")):
        b["thumbnail"] = {"x": x, "y": max(0, y - 60), "w": 96, "h": 54}
        if rng.random() < 0.4:
            b["thumbnail"]["mask"] = rng.choice(["rounded", "ellipse", "rectangle"])
        if rng.random() < 0.2:
            b["thumbnail"]["animated"] = True
        elif rng.random() < 0.15:
            b["thumbnail"]["mask_image"] = "/m/maskpic.png"
        if rng.random() < 0.3:
            b["thumbnail"]["time"] = rng.choice([3, 12.5])
        if rng.random() < 0.3:
            b.pop("label", None)
            b.pop("highlight", None)
    if rng.random() < 0.08:
        b["auto_activate"] = True
    if "label" in b:
        _style(rng, fonts, b)
        # (lines of its own, §484: drawn by themselves, the other cases stay as they were)
        lines = random.Random(f"lines {b['id']} {b['label']} {x} {y}")
        if lines.random() < 0.2:
            b["underline"] = True
        if lines.random() < 0.1:
            b["strikethrough"] = True
    elif rng.random() < 0.1:
        b["rotate"] = rng.choice([10, 90])
    return b


def _menu(rng, fonts, mid, titles, height):
    m = {"id": mid}
    r = rng.random()
    if r < 0.4:
        m["background"] = rng.choice(["/m/bg.png", "/m/bg.jpg"])
    elif r < 0.6:
        m["background_video"] = "/m/loop.mp4"
    elif r < 0.8:
        m["background_color"] = rng.choice(COLORS)
    if rng.random() < 0.15:
        m["background_adjust"] = rng.choice([{"brightness": 0.1}, {"contrast": 1.2, "saturation": 0.5},
                                             {"crop": {"x": 0.1, "y": 0, "w": 0.8, "h": 1}}])
    if rng.random() < 0.25:
        m["audio"] = "/m/music.mp3"
    if rng.random() < 0.25:
        m["duration"] = rng.choice([4, 10, 12.5])
    if rng.random() < 0.15:
        m["fade_in"] = rng.choice([0.5, 1])
    if rng.random() < 0.15:
        m["fade_out"] = rng.choice([0.5, 2])
    if rng.random() < 0.15:
        m["loop_point"] = rng.choice([1, 2.5])
        if rng.random() < 0.5:
            m["buttons_at_loop"] = True
    if rng.random() < 0.12 and not m.get("buttons_at_loop"):
        m["still"] = True
    for k in ("highlight_color", "select_color", "normal_color"):
        if rng.random() < 0.3:
            m[k] = rng.choice(COLORS)
    if rng.random() < 0.15:
        m["highlight_width"] = rng.choice([1, 2, 5])
    m["texts"] = [_text(rng, fonts, rng.choice([20, 40, 380])) for _ in range(rng.choice([0, 1, 1, 2, 3]))]
    if rng.random() < 0.3:
        m["shapes"] = [{"x": rng.choice([0, 40]), "y": rng.choice([300, 400]), "w": rng.choice([200, 720]),
                        "h": rng.choice([40, 80]), "color": rng.choice(COLORS),
                        **({"rotate": 30} if rng.random() < 0.3 else {}),
                        **({"flip": "vertical"} if rng.random() < 0.2 else {})} for _ in range(rng.randint(1, 2))]
    if rng.random() < 0.3:
        imgs = []
        for _ in range(rng.randint(1, 2)):
            p = {"file": rng.choice(["/m/logo.png", "/m/photo.jpg"]), "x": rng.choice([400, 500]),
                 "y": rng.choice([20, 100]), "w": rng.choice([100, 160]), "h": rng.choice([60, 100])}
            if rng.random() < 0.3:
                p["opacity"] = rng.choice([0.5, 0.8])
            if rng.random() < 0.3:
                p["adjust"] = rng.choice([{"brightness": -0.2}, {"crop": {"x": 0, "y": 0.1, "w": 1, "h": 0.5}},
                                          {"saturation": 0}])
            if rng.random() < 0.3:
                p["animate"] = _animate(rng, True)
            if rng.random() < 0.2:
                p["rotate"] = rng.choice([45, 270])
            if rng.random() < 0.1:
                p["flip"] = "horizontal"
            imgs.append(p)
        m["images"] = imgs
    buttons = []
    for j in range(rng.choice([1, 1, 2, 3, 4])):
        x, y = 60 + 320 * (j % 2), 120 + 100 * (j // 2)
        if rng.random() < 0.05:
            x, y = 70, 130      # (over the first)
        buttons.append(_button(rng, fonts, j, x, y, titles))
    seen = set()
    for b in buttons:
        while b["id"] in seen:
            b["id"] += "x"
        seen.add(b["id"])
    if len(buttons) > 1 and rng.random() < 0.3:
        buttons[0]["nav"] = {"down": buttons[-1]["id"]}
    m["buttons"] = buttons
    return m


def _data(rng, fonts):
    disc = {"standard": rng.choice(["NTSC", "PAL"]), "aspect": rng.choice(["16:9", "4:3", "16:9"]),
            "label": "MENU"}
    if rng.random() < 0.08:
        disc["format"] = "bluray"
    if rng.random() < 0.5:
        good = [p for k, p in fonts.items() if k.startswith("sans")]
        disc["font"] = rng.choice(good * 3 + list(fonts.values()) + ["/nowhere/font.ttf", ""])
    titles = [{"id": "t1", "source": "/m/a.mp4", "chapters": [0, 30, 60]},
              {"id": "t2", "source": rng.choice(["/m/b.mov", "/m/song.mp3"]),
               **({"picture": "/m/cover.jpg"} if rng.random() < 0.3 else {})}]
    if rng.random() < 0.2:
        titles.append({"id": "t3", "clips": [{"source": "/m/c1.mp4", "in": 2, "out": 10},
                                             {"source": "/m/c2.mp4"}]})
    ids = [t["id"] for t in titles]
    height = 480 if disc["standard"] == "NTSC" else 576
    menus = [_menu(rng, fonts, "main", ids, height)]
    if rng.random() < 0.3:
        menus.append(_menu(rng, fonts, rng.choice(["extras", "menu_2"]), ids, height))
    return {"version": 1, "disc": disc, "titles": titles, "menus": menus}


# -- the programs' answers ---------------------------------------------------------------------

def _probe(kind, rng):
    if kind in ("picture", "small"):
        w, h = rng.choice([(200, 100), (64, 64), (720, 480), (1920, 1080)] if kind == "picture" else
                          [(64, 64), (120, 90), (48, 80), (200, 100), (1920, 1080)])
        return {"streams": [{"index": 0, "codec_type": "video", "codec_name": "png", "width": w, "height": h,
                             "r_frame_rate": "25/1", "avg_frame_rate": "0/0", "pix_fmt": "rgba"}],
                "format": {"format_name": "png_pipe"}}
    if kind == "audio":
        return {"streams": [{"index": 0, "codec_type": "audio", "codec_name": "mp3", "sample_rate": "44100",
                             "channels": 2}], "format": {"duration": rng.choice(["95.5", "3.0", "4000"])}}
    return {"streams": [{"index": 0, "codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                         "sample_aspect_ratio": "1:1", "r_frame_rate": "30000/1001",
                         "avg_frame_rate": "30000/1001", "pix_fmt": "yuv420p", "field_order": "progressive"},
                        {"index": 1, "codec_type": "audio", "codec_name": "aac", "sample_rate": "48000",
                         "channels": 2}][:rng.choice([1, 2, 2])],
            "format": {"duration": rng.choice(["20.0", "75.25", "0.5", "3000"])}}


def _rects(rng, x, y):
    """Light where a label drawn at (x, y) would be: storage pixels."""
    w, h = rng.choice([(40, 20), (90, 28), (150, 36), (8, 30)])
    out = [[x + 2, y + 4, x + 2 + w, y + 4 + h, rng.choice([255, 200, 120])]]
    if rng.random() < 0.3:
        out.append([x + 4, y + 10, x + 10, y + 12, 90])        # (too dim to count)
    if rng.random() < 0.2:
        out.append([x + w + 6, y + 6, x + w + 14, y + h, 255])
    return out


def _rules(rng, data):
    rules = []
    first = rng.random()
    if first < 0.06:
        rules.append([["rawvideo"], {"rc": 1, "err": "Error initializing filter 'drawtext'\nNo such file\n"}])
    elif first < 0.1:
        rules.append([["-progress"], {"rc": 1, "err": "Conversion failed!\n"}])
    elif first < 0.13:
        rules.append([["ffprobe"], {"rc": 1, "err": "/m/x: Invalid data found\n"}])
    elif first < 0.16:
        rules.append([["rawvideo"], {"gray": {"rects": [[0, 0, 5, 5, 255]], "cut": 100}}])
    elif first < 0.18:
        rules.append([["ffmpeg"], {"missing": True}])
    rules.append([["-h", "filter=drawtext"], {"out": rng.choice([DRAWTEXT_HELP, DRAWTEXT_HELP, DRAWTEXT_OLD])}])
    for path, kind in (("/m/loop.mp4", "video"), ("/m/a.mp4", "video"), ("/m/b.mov", "video"),
                       ("/m/c1.mp4", "video"), ("/m/c2.mp4", "video"), ("/m/music.mp3", "audio"),
                       ("/m/song.mp3", "audio")):
        rules.append([["ffprobe", path], {"out": json.dumps(_probe(kind, rng))}])
    for pic in ("/m/clear.png", "/m/icon.png", "/m/star.png", "/m/glow.png", "/m/maskpic.png"):
        rules.append([["ffprobe", pic], {"out": json.dumps(_probe("small", rng))}])
    if rng.random() < 0.1:
        rules.append([["ffprobe", "/m/star.png"], {"out": json.dumps({"streams": [], "format": {}})}])
    rules.append([["ffprobe"], {"out": json.dumps(_probe("picture", rng))}])
    for m in data["menus"]:
        for b in m["buttons"]:
            name = f"{m['id']}.{b['id']}.label"
            r = rng.random()
            if r < 0.04:
                rules.append([[f"textfile={name}", "rawvideo"], {"gray": {"rects": []}}])
            else:
                rules.append([[name, "rawvideo"], {"gray": {"rects": _rects(rng, b["x"], b["y"])}}])
            if b.get("image") or b.get("highlight_image"):
                for pic in {b.get("image"), b.get("highlight_image")} - {None}:
                    rects = [] if pic == "/m/clear.png" else _rects(rng, b["x"], b["y"])
                    rules.append([["alphaextract", pic, "rawvideo"], {"gray": {"rects": rects}}])
        for k, t in enumerate(m.get("texts", [])):
            rules.append([[f"{m['id']}.text{k}", "rawvideo"],
                          {"gray": {"rects": _rects(rng, t["x"], t["y"])}}])
    rules.append([["metrics", "rawvideo"], {"gray": {"rects": [[0, rng.choice([2, 6]), 30, 30, 255],
                                                               [0, 40, 30, 62, 255]]}}])
    rules.append([[".turn.png", "rawvideo"], {"gray": {"rects": [[100, 100, 180, 140, 255]]}}])
    rules.append([["rawvideo"], {"gray": {"rects": [[50, 60, 120, 90, 255]]}}])
    return rules


def _writes(rng, rules, ps):
    """ffmpeg's files: the pictures it writes, the menus' streams."""
    if rng.random() < 0.08:
        rules.append([["-progress"], {"out": "out_time_us=1000000\nprogress=continue\n"}])     # (writes nothing)
    rules.append([["-progress"], {"out": "out_time_us=2500000\nprogress=continue\nout_time_us=N/A\n"
                                         "out_time_us=99000000\nprogress=end\n", "write_hex": ps}])
    rules.append([["-frames:v", "1"], {"write_hex": "89504e470d0a1a0a" + "00" * rng.randint(0, 8)}])
    rules.append([["-update", "1"], {"write": "picture"}])


# -- the cases ---------------------------------------------------------------------------------

def _ops(rng, data):
    ops = []
    n = len(data["menus"])
    i = rng.randrange(n)
    m = data["menus"][i]
    r = rng.random()
    if r < 0.12:
        ops += [["menu_text"], ["model", i], ["fade_out", i, rng.choice([5.0, 0.25])], ["menu_duration", i]]
        ops.append(["places", rng.choice(["あ", "é", "🎂", "Pa", "漢"]), rng.choice(["", "あ字幕"])])
    elif r < 0.22:
        ops += [["font"], ["layout", i, rng.random() < 0.5]]
        for kind, items in (("text", m.get("texts", [])), ("button", m["buttons"])):
            for j in range(len(items)):
                if rng.random() < 0.5:
                    ops.append([rng.choice(["face_path", "font_for"]), i, kind, j])
    elif r < 0.32:
        ops += [["compose", i, rng.random() < 0.2, rng.random() < 0.5], ["render_base", i]]
    elif r < 0.62:
        ops += [["prepare", i], ["buttons_json", i], ["encode", i]]
    elif r < 0.72:
        ops.append(["preview", i, rng.choice(["out/p.png", "p.png"]), rng.choice([None, None, "nope"]),
                    rng.choice(["highlight", "select", "normal", "none"]), rng.random() < 0.3,
                    rng.random() < 0.3])
    elif r < 0.8:
        ops += [["encode_transition", rng.choice(["/m/loop.mp4"] * 4 + ["/m/a.mp4", "/m/music.mp3", "/m/bg.png"]),
                 rng.choice(["tr.mpg", "tr.mpg", "tr.mpg", "out/tr.mpg"])]]
    elif r < 0.88:
        ops += [["state_canvas", i, rng.choice(["highlight", "select", "normal", "none"]),
                 m["buttons"][0]["id"], rng.random() < 0.5, rng.random() < 0.5],
                ["highlight_canvas", i, rng.choice([None, m["buttons"][-1]["id"]]), rng.random() < 0.5]]
    else:
        for j, b in enumerate(m["buttons"]):
            if b.get("image"):
                ops.append([rng.choice(["image_box", "image_mask"]), i, j, rng.choice([None, None, "/m/glow.png"])])
            else:
                ops.append([rng.choice(["measure", "image_box", "image_mask"]), i, j,
                            rng.choice(["/m/glow.png", "/m/glow.png", "/m/icon.png", None])])
        if m.get("texts"):
            ops.append(["glyphs", i, "text", 0, f"{m['id']}.text0", m["texts"][0]["text"]])
    if rng.random() < 0.15:
        ops.append(["key_fade", rng.choice(["img@main.0", "txt@a b/c"]),
                    rng.choice([[[0, 0, 0, 0.0], [1.5, 0, 0, 1.0]], [[0.5, 3, 4, 1], [2, 0, 0, 1]],
                                [[0, 0, 0, 1.0], [1, 0, 0, 0.25], [2.25, 5, 5, 1.0]]])])
    return ops


def _font_ops(rng, fonts, data):
    paths = list(fonts.values())
    ops = []
    for _ in range(rng.randint(1, 4)):
        r = rng.random()
        if r < 0.3:
            ops.append(["find_font", rng.choice([None, None, ""] + paths + ["/nowhere/x.ttf"]),
                        rng.choice(TEXTS + ["", "ABC", "あいう漢", "🎂⭐", "\u200d"])])
        elif r < 0.55:
            ops.append(["disc_font", rng.choice([None, None, "Play", "漢字 ⭐", "🎂"]), rng.choice(["", "字幕", "⭐"])])
        elif r < 0.75:
            ops.append(["check_element_fonts", rng.choice([None] + paths)])
        else:
            ops.append(["face_of", rng.choice(paths + ["/nowhere/y.ttf"]), rng.random() < 0.6, rng.random() < 0.5])
    return ops


def menu_cases(rng, folder=None):
    """Pure parts, then projects built and a MenuBuilder run on each."""
    import tempfile
    from tests import rust_parity_cases as base
    folder = os.path.join(folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-8a"), "menu")
    fonts_dir = os.path.join(folder, "fonts")
    fonts = _fonts(rng, fonts_dir)
    paths = list(fonts.values())
    out = []
    # -- pure parts
    for _ in range(40):
        s = "".join(rng.choice(["a", "あ", "🎂", "⭐", "\u200d", "\ufe0f", "\u20e3", "^", "©", "1", " ", "\u0300",
                                "\U0001F3FB", "$", "\u2665"]) for _ in range(rng.randint(0, 20)))
        out.append(C("menu.pure", "quote_chars", s, *rng.choice([[], [3], [0], [30]])))
        out.append(C("menu.pure", "emoji", s))
        out.append(C("menu.pure", "short", rng.choice(TEXTS + [s, "a  b\n\tc" * 9]), *rng.choice([[], [5], [1]])))
    for c in COLORS + ["#GGGGGG", "", "red", "white", "#123", "#12345", "rgba(1,2,3)", "#ffffff80", None, 5]:
        out.append(C("menu.pure", "hex", c))
    for _ in range(30):
        width = rng.choice([1, 4, 16])
        gray = bytes(rng.choice([0, 0, 0, 110, 111, 255]) for _ in range(width * rng.randint(0, 8)))
        out.append(C("menu.pure", "ink_rows", gray.hex(), width))
    for _ in range(40):
        keys, t = [], rng.choice([0.0, 0.5])
        for _ in range(rng.randint(2, 4)):
            keys.append([t, rng.randint(-50, 50), rng.randint(-20, 20), rng.choice([0.0, 0.25, 1.0, 0.6])])
            t += rng.choice([0.5, 1.0, 1.3333])
        out.append(C("menu.pure", "keyed", keys, rng.choice([1, 2]), rng.choice([1.0, 1.185, 0.5])))
        out.append(C("menu.pure", "key_opacity", keys, rng.choice([-1.0, 0.25, 0.75, 1.9, 9.0])))
    for mask in ("rounded", "ellipse", "rectangle", None, "x"):
        for w, h in ((96, 54), (3, 3), (1, 40)):
            out.append(C("menu.pure", "mask_filter", mask, w, h))
    # -- projects built, a builder run on each
    for k in range(320):
        data = _data(rng, fonts)
        root = os.path.join(folder, f"case-{k}")
        ps = base._ps(rng, base._es(rng)) if rng.random() < 0.8 else bytes(rng.randrange(256) for _ in range(64))
        rules = _rules(rng, data)
        _writes(rng, rules, ps.hex())
        world = {"root": root, "minor": MINOR, "rules": rules,
                 "which": {"ffmpeg": "/usr/bin/ffmpeg", "ffprobe": "/usr/bin/ffprobe"}}
        if rng.random() < 0.2:
            world["env"] = {"ONCEMORE_FONT": rng.choice(paths + ["/nowhere/env.ttf", ""])}
        if rng.random() < 0.05:
            world["which"] = {"ffprobe": "/usr/bin/ffprobe"}
        opts = {"fonts": fonts_dir, "candidates": rng.sample(paths, rng.randint(0, len(paths))) + paths[:1],
                "reporter": rng.random() < 0.7}
        if rng.random() < 0.3:
            opts["font"] = rng.choice(paths)
        if rng.random() < 0.15:
            opts["longest"] = rng.choice([None, 2.0])
        if rng.random() < 0.1:
            opts["nav_scale"] = [1.5, 2.25]
        if rng.random() < 0.2:
            opts["fc"] = rng.choice([{"out": ""}, {"error": True},
                                     {"out": f"{fonts['sans1/Sans-Bold.ttf']}: Parity Sans:style=Bold\n"}])
        ops = _font_ops(rng, fonts, data) + _ops(rng, data) if rng.random() < 0.3 else _ops(rng, data)
        facts = base._facts(check_files=False)
        out.append(C("menu.build", world, {}, data, facts, opts, ops))
    # a thumbnail with no ffmpeg found: its log is begun, then the error (§484)
    side, k = random.Random("a thumbnail with no ffmpeg"), 0
    while k < 4:
        data = _data(side, fonts)
        if any("thumbnail" in b for b in data["menus"][0]["buttons"]):
            world = {"root": os.path.join(folder, f"no-ffmpeg-{k}"), "minor": MINOR, "rules": _rules(side, data),
                     "which": {"ffprobe": "/usr/bin/ffprobe"}}
            out.append(C("menu.build", world, {}, data, base._facts(check_files=False),
                         {"fonts": fonts_dir, "candidates": paths}, [["compose", 0, False, k % 2 == 1]]))
            k += 1
    return out
