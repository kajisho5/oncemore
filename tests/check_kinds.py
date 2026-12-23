"""Projects of many kinds, small enough to build each: the disc that comes out must be tried without a fault
(tests/test_2_check_try.py). A false alarm is worse than no check, so what a project can ask for is added here.
"""

import copy
import os

SRT = {"a.srt": "1\n00:00:01,000 --> 00:00:03,000\nHello\n\n2\n00:00:03,500 --> 00:00:05,000\nAgain\n",
       "j.srt": "1\n00:00:02,000 --> 00:00:04,000\nKonnichiwa\n"}
#: file: (seconds, pictures a second, ffmpeg's picture, sound in Hz, size, seconds of sound)
FILMS = {"a.mp4": (6, "30000/1001", "testsrc2", 440, "640x360", 6), "b.mp4": (4, "30000/1001", "smptebars", 880, "640x360", 4),
         "c.mp4": (3, "30000/1001", "testsrc", 440, "640x360", 3), "a2.mp4": (6, "30000/1001", "mandelbrot", 440, "640x360", 6),
         "p.mp4": (5, "25", "testsrc", 300, "640x360", 5), "p2.mp4": (7, "25", "testsrc2", 440, "640x360", 7),
         "p24.mp4": (5, "24000/1001", "testsrc", 440, "640x360", 5), "short.mp4": (6, "30000/1001", "testsrc", 440, "640x360", 3),
         "v.mp4": (4, "30000/1001", "testsrc", 440, "360x640", 4), "h.mp4": (4, "30000/1001", "testsrc2", 440, "1920x1080", 4),
         "s60.mp4": (4, "60000/1001", "testsrc", 440, "640x360", 4)}
#: only what a DVD has, or only what a Blu-ray has
DVD_ONLY, BLURAY_ONLY = {"scripts", "overs", "copied"}, {"popup"}


def media(folder, ffmpeg):
    """The recordings, pictures, sounds and subtitles the projects name. `ffmpeg(*args)` runs it."""
    p = lambda n: os.path.join(folder, n)
    for n, (seconds, rate, picture, hz, size, sound) in FILMS.items():
        ffmpeg("-f", "lavfi", "-i", f"{picture}=size={size}:rate={rate}", "-f", "lavfi", "-i", f"sine=frequency={hz}:duration={sound}",
               "-t", seconds, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", p(n))
    for i in range(4):
        ffmpeg("-f", "lavfi", "-i", "testsrc2=size=640x480:rate=1", "-ss", i, "-frames:v", 1, p(f"s{i}.png"))
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=330:duration=6", p("b.wav"))
    ffmpeg("-i", p("a.mp4"), "-target", "ntsc-dvd", "-aspect", "16:9", p("dvd.mpg"))
    for n, text in SRT.items():
        with open(p(n), "w", encoding="utf-8") as f:
            f.write(text)


def btn(i, action, x=60, y=60, **k):
    return dict(id=i, label=k.pop("label", i.title()), x=x, y=y, action=action, **k)


def col(items):
    return [btn(i, a, 60 + 300 * (n // 6), 50 + 50 * (n % 6)) for n, (i, a) in enumerate(items)]


def disc(std="NTSC", **k):
    return dict({"label": "KIND", "standard": std, "aspect": "16:9"}, **k)


PROJECTS = {
    "plain": {"disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9"}, "titles": [{"id": "t1", "source": "a.mp4"}], "menus": []},
    "pal": {
        "disc": {"label": "KIND", "standard": "PAL", "aspect": "16:9", "first_play": "menu:m"},
        "titles": [
            {"id": "t1", "source": "p.mp4", "chapters": [0, 2, 4], "end_action": "menu:m"},
            {"id": "t2", "source": "p2.mp4", "end_action": "stop"}],
        "menus": [
            {
                "id": "m",
                "background_color": "#203040",
                "buttons": [
                    {"id": "p", "label": "P", "x": 60, "y": 50, "action": "title:t1"},
                    {"id": "c", "label": "C", "x": 60, "y": 100, "action": "chapter:t1:2"},
                    {"id": "q", "label": "Q", "x": 60, "y": 150, "action": "title:t2"},
                    {"id": "all", "label": "All", "x": 60, "y": 200, "action": "playall"}]}]},
    "pages": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m1"},
        "titles": [
            {"id": "t1", "source": "a.mp4", "chapters": [0, 1, 2, 3, 4, 5], "remote_menu": "m2", "end_action": "lastmenu"},
            {"id": "t2", "source": "b.mp4", "prohibit": ["next", "prev"], "end_action": "title:t1"}],
        "menus": [
            {
                "id": "m1",
                "background_color": "#203040",
                "remember_button": True,
                "loop": 2,
                "duration": 2,
                "end_action": "title:t2",
                "buttons": [
                    {"id": "a", "label": "A", "x": 60, "y": 50, "action": "title:t1"},
                    {"id": "b", "label": "B", "x": 60, "y": 100, "action": "menu:m2"},
                    {"id": "r", "label": "R", "x": 60, "y": 150, "action": "resume"},
                    {"id": "s", "label": "S", "x": 60, "y": 200, "action": "stop"}]},
            {
                "id": "m2",
                "background_color": "#302040",
                "return_to": "m1",
                "default_button": "y",
                "buttons": [
                    {"id": "x", "label": "X", "x": 60, "y": 50, "action": "chapter:t1:1"},
                    {"id": "y", "label": "Y", "x": 60, "y": 100, "action": "chapter:t1:2"},
                    {"id": "z", "label": "Z", "x": 60, "y": 150, "action": "chapter:t1:3"},
                    {"id": "w", "label": "W", "x": 60, "y": 200, "action": "menu:m1"},
                    {"id": "v", "label": "V", "x": 60, "y": 250, "action": "menu:m3"}]},
            {
                "id": "m3",
                "background": "s0.png",
                "background_video": "c.mp4",
                "buttons_at_loop": True,
                "loop_point": 1.0,
                "buttons": [
                    {"id": "u", "label": "U", "x": 60, "y": 50, "action": "menu:m1:b"},
                    {"id": "n", "label": "N", "x": 60, "y": 100, "action": "title:t2"}]}]},
    "lists": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
        "titles": [
            {"id": "t1", "source": "c.mp4", "end_action": "menu:m"},
            {"id": "t2", "source": "b.mp4"},
            {"id": "t3", "source": "a.mp4", "chapters": [0, 3]}],
        "playlists": [
            {"id": "pl", "items": ["t1", "t3"], "end_action": "menu:m"},
            {"id": "rnd", "items": ["t1", "t2", "t3"], "order": "random", "end_action": "menu:m"},
            {"id": "shu", "items": ["t1", "t2", "t3"], "order": "shuffle", "end_action": "title:t2"},
            {"id": "rep", "items": ["t2", "t3:2"], "end_action": "playlist:rep"}],
        "menus": [
            {
                "id": "m",
                "background_color": "#203040",
                "buttons": [
                    {"id": "p", "label": "P", "x": 60, "y": 50, "action": "playlist:pl"},
                    {"id": "r", "label": "R", "x": 60, "y": 100, "action": "playlist:rnd"},
                    {"id": "h", "label": "H", "x": 60, "y": 150, "action": "playlist:shu"},
                    {"id": "e", "label": "E", "x": 60, "y": 200, "action": "playlist:rep"},
                    {"id": "all", "label": "All", "x": 60, "y": 250, "action": "playall"}]}]},
    "angles": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m", "subtitles_off": True},
        "titles": [
            {
                "id": "t1",
                "source": "a.mp4",
                "angles": ["a2.mp4"],
                "chapters": [0, 3],
                "end_action": "menu:m",
                "audio_tracks": [{"lang": "ja"}, {"source": "b.wav", "lang": "en"}],
                "subtitles": [{"file": "a.srt", "lang": "en"}, {"file": "j.srt", "lang": "ja"}]},
            {"id": "t2", "source": "b.mp4", "end_action": "title:t2"}],
        "menus": [
            {
                "id": "m",
                "background_color": "#203040",
                "buttons": [
                    {"id": "p", "label": "P", "x": 60, "y": 60, "action": "title:t1"},
                    {"id": "g", "label": "G", "x": 60, "y": 110, "action": "angle:2"},
                    {"id": "e", "label": "E", "x": 60, "y": 160, "action": "title:t1", "audio": 2, "subtitle": 1},
                    {"id": "o", "label": "O", "x": 60, "y": 210, "action": "subtitle:off"},
                    {"id": "s", "label": "S", "x": 60, "y": 260, "action": "audio:2"},
                    {"id": "t", "label": "T", "x": 60, "y": 310, "action": "title:t2"},
                    {"id": "v", "label": "V", "x": 60, "y": 360, "action": "title:t2", "override": "title:t1"}]}]},
    "scripts": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m"},
        "titles": [
            {"id": "t1", "source": "c.mp4", "end_action": "menu:m"},
            {"id": "t2", "source": "b.mp4", "end_action": "commands:after"}],
        "scripts": {
            "seen": "if ($a == 0) { $a = 1; play title:t1; } else { $a = 0; play title:t2; }",
            "after": "$b += 1; if ($b >= 2) { $b = 0; play title:t1; } else play menu:m;",
            "draw": "$r = random(3); if ($r == 1) play title:t1; else if ($r == 2) play title:t2; else play stop;"},
        "menus": [
            {
                "id": "m",
                "background_color": "#203040",
                "buttons": [
                    {"id": "a", "label": "A", "x": 60, "y": 50, "action": "commands:seen"},
                    {"id": "b", "label": "B", "x": 60, "y": 100, "action": "commands:draw"},
                    {"id": "c", "label": "C", "x": 60, "y": 150, "action": "title:t2"}]}]},
    "slides": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m"},
        "titles": [
            {
                "id": "t1",
                "slideshow": {
                    "slides": [
                        {"image": "s0.png", "duration": 2},
                        {"image": "s1.png", "duration": 2},
                        {"image": "s2.png", "duration": 2},
                        {"image": "s3.png", "duration": 2}],
                    "transition": "crossfade"},
                "end_action": "menu:m"},
            {
                "id": "t2",
                "slideshow": {
                    "slides": [{"image": "s0.png", "duration": 3}, {"image": "s1.png", "duration": 3}, {"image": "s2.png", "duration": 3}],
                    "advance": "manual",
                    "manual_seconds": 5},
                "end_action": "title:t1"}],
        "menus": [
            {
                "id": "m",
                "background": "s1.png",
                "still": True,
                "buttons": [
                    {"id": "a", "label": "A", "x": 60, "y": 50, "action": "title:t1"},
                    {"id": "b", "label": "B", "x": 60, "y": 100, "action": "title:t2"}]}]},
    "clips": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
        "titles": [
            {
                "id": "t1",
                "clips": [
                    {"source": "a.mp4", "in": 1, "out": 4},
                    {"source": "b.mp4", "transition": "fade"},
                    {"source": "p.mp4", "out": 3}],
                "end_action": "title:t2"},
            {"id": "t2", "source": "short.mp4", "end_action": "stop"},
            {"id": "t3", "source": "v.mp4"},
            {"id": "t4", "source": "p24.mp4"},
            {"id": "t5", "source": "s60.mp4"},
            {"id": "t6", "source": "h.mp4", "in": 1, "out": 3.2, "audio": {"codec": "lpcm"}}],
        "menus": []},
    "overs": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
        "titles": [
            {
                "id": "t1",
                "source": "a.mp4",
                "chapters": [0, 4],
                "end_action": "menu:m",
                "buttons": [
                    {
                        "id": "k",
                        "start": 1,
                        "end": 2.9,
                        "x": 100,
                        "y": 300,
                        "width": 120,
                        "height": 60,
                        "action": "chapter:t1:2"},
                    {"id": "k2", "start": 1, "end": 2.9, "x": 300, "y": 300, "width": 120, "height": 60, "action": "audio:1"},
                    {"id": "l", "start": 5.1, "x": 100, "y": 300, "width": 120, "height": 60, "action": "title:t2"}]},
            {"id": "t2", "source": "b.mp4", "end_action": "lastmenu"}],
        "menus": [
            {
                "id": "m",
                "background_color": "#203040",
                "buttons": [
                    {"id": "a", "label": "A", "x": 60, "y": 50, "action": "title:t1"},
                    {"id": "b", "label": "B", "x": 60, "y": 100, "action": "title:t2"},
                    {"id": "r", "label": "R", "x": 60, "y": 150, "action": "resume"}]}]},
    "trans": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "4:3", "first_play": "menu:m", "title_key": "title:t1"},
        "titles": [{"id": "t1", "source": "a.mp4", "end_action": "menu:n", "prohibit": ["next"]}],
        "menus": [
            {
                "id": "m",
                "background_color": "#203040",
                "buttons": [
                    {"id": "a", "label": "A", "x": 60, "y": 60, "action": "menu:n", "transition": "c.mp4"},
                    {"id": "b", "label": "B", "x": 60, "y": 120, "action": "title:t1"}]},
            {
                "id": "n",
                "background_color": "#502040",
                "button_offset": 3,
                "loop": 3,
                "duration": 2,
                "end_action": "menu:m",
                "buttons": [
                    {"id": "c", "label": "C", "x": 60, "y": 60, "action": "menu:m"},
                    {"id": "e", "label": "E", "x": 260, "y": 60, "action": "menu:m:b", "auto_activate": True},
                    {"id": "d", "label": "D", "x": 60, "y": 120, "action": "title:t1"}]}]},
    "themed": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m"},
        "titles": [{"id": "t1", "source": "a.mp4", "chapters": [0, 1, 2, 3, 4, 5], "auto_chapter_menu": True}],
        "menus": [
            {
                "id": "m",
                "pages": 2,
                "background_color": "#203040",
                "buttons": [
                    {"id": "a", "label": "A", "x": 60, "y": 60, "action": "title:t1"},
                    {"id": "n", "label": "N", "x": 60, "y": 120, "action": "page:next"},
                    {"id": "q", "label": "Q", "x": 60, "y": 240, "action": "page:prev", "page": 2},
                    {"id": "z", "label": "Z", "x": 60, "y": 180, "action": "menu:chapters_t1", "page": 2}]}]},
    "copied": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1"},
        "titles": [{"id": "t1", "source": "dvd.mpg", "transcode": False, "chapters": [0, 2]}],
        "menus": []},
    "popup": {
        "disc": {"label": "KIND", "standard": "NTSC", "aspect": "16:9", "first_play": "menu:m", "title_key": "menu:n"},
        "titles": [
            {
                "id": "t1",
                "source": "a.mp4",
                "chapters": [0, 2, 4],
                "remote_menu": "pop",
                "end_action": "lastmenu",
                "audio_tracks": [{"lang": "ja"}, {"source": "b.wav", "lang": "en", "default": True}],
                "subtitles": [{"file": "a.srt", "lang": "en"}, {"file": "j.srt", "lang": "ja", "default": True}]},
            {"id": "t2", "source": "b.mp4", "chapters": [0, 2], "end_action": "menu:n:e", "prohibit": ["menu", "next"]}],
        "menus": [
            {
                "id": "pop",
                "background_color": "#203040",
                "buttons": [
                    {"id": "a", "label": "A", "x": 60, "y": 50, "action": "chapter:t1:3"},
                    {"id": "b", "label": "B", "x": 60, "y": 100, "action": "audio:1"},
                    {"id": "c", "label": "C", "x": 60, "y": 150, "action": "subtitle:off"},
                    {"id": "d", "label": "D", "x": 60, "y": 200, "action": "subtitle:1"},
                    {"id": "f", "label": "F", "x": 60, "y": 250, "action": "menu:m"},
                    {"id": "g", "label": "G", "x": 60, "y": 300, "action": "title:t2"}]},
            {
                "id": "m",
                "background_color": "#203040",
                "buttons": [
                    {"id": "x", "label": "X", "x": 60, "y": 60, "action": "title:t1"},
                    {"id": "y", "label": "Y", "x": 60, "y": 120, "action": "title:t1", "audio": 1, "subtitle": 0},
                    {"id": "z", "label": "Z", "x": 60, "y": 180, "action": "title:t2", "override": "chapter:t1:2"},
                    {"id": "w", "label": "W", "x": 60, "y": 240, "action": "menu:n"}]},
            {
                "id": "n",
                "background_color": "#502040",
                "default_button": "r",
                "buttons": [
                    {"id": "e", "label": "E", "x": 60, "y": 50, "action": "menu:m:z"},
                    {"id": "r", "label": "R", "x": 60, "y": 100, "action": "resume"},
                    {"id": "q", "label": "Q", "x": 60, "y": 150, "action": "stop"}]}]},
}
NUMBERS = [btn(f"b{i}", f"title:t{i}", 30 + 110 * ((i - 1) % 6), 30 + 70 * ((i - 1) // 6), label=str(i)) for i in range(1, 31)]
PROJECTS["thirty"] = {
    "disc": disc(first_play="menu:m", bluray={"end_black": 1}),
    "titles": [{"id": f"t{i}", "source": "c.mp4", "chapters": [0, 1], "end_action": "menu:m" if i % 2 else f"title:t{i % 30 + 1}"}
               for i in range(1, 31)],
    "menus": [{"id": "m", "background_color": "#203040", "buttons": NUMBERS}]}


def project(name, bluray=False):
    p = copy.deepcopy(PROJECTS[name])
    p["version"] = 1
    p["disc"]["format"] = "bluray" if bluray else "dvd"
    return p
