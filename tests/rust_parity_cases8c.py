"""Parity cases of step 8c (DECISIONS §421): web, scaffold, testdisc,
projecttemplates, clipboard and buildqueue (tests/rust_parity_cli8c.py
runs them for the Python package, rust/src/parity8c.rs for the Rust port).

A case is (root, world, files, *args): its own folder ({impl}: py or rs),
step 7a's world (the programs there and their answers in order) and the
folder's files. The programs' answers are the same for every run of a
case; an ffprobe answer also says the ffmpeg there has drawtext (a line
of it the filter list matches)."""

import json
import os
import sys

MINOR = sys.version_info[1]


def C(fn, *args):
    return {"fn": fn, "args": list(args)}


def _root(folder, name, k):
    import tempfile
    base = folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-8c")
    return os.path.join(base, f"{name}{k}", "{impl}")


def _world(answers=(), **kw):
    w = {"answers": list(answers), "minor": MINOR,
         "which": {"ffmpeg": "/usr/bin/ffmpeg", "ffprobe": "/usr/bin/ffprobe"},
         "env": {"ONCEMORE_TEMPLATES": "{root}/lib"}}
    w.update(kw)
    return w


def _probe_out(rng, width=None, height=None, duration=None, audio=True, fps=None):
    """ffprobe's JSON for a file (with a line the filter list reads as drawtext)."""
    width = width or rng.choice([1920, 1280, 720, 640, 3840])
    height = height or rng.choice([1080, 720, 480, 576, 360, 2160])
    duration = duration if duration is not None else rng.choice(["12.5", "60.000", "3.2", "125.04"])
    fps = fps or rng.choice(["30000/1001", "25/1", "24000/1001", "30/1", "50/1"])
    streams = [{"codec_type": "video", "width": width, "height": height, "r_frame_rate": fps, "avg_frame_rate": fps,
                "codec_name": "h264", "pix_fmt": "yuv420p", "sample_aspect_ratio": rng.choice(["1:1", "0:1", "4:3"]),
                "field_order": rng.choice(["progressive", "tt", None])}]
    if audio:
        streams.append({"codec_type": "audio", "codec_name": "aac", "sample_rate": rng.choice(["48000", "44100"]),
                        "channels": rng.choice([2, 6, 1])})
    text = json.dumps({"streams": streams, "format": {"duration": duration, "format_name": "mov,mp4"}}, indent=1)
    return text[:-1] + ' ,". drawtext x": 0\n}'


def _answers(rng, n=40, fail=0.06, probe=None):
    probe = probe or _probe_out(rng)
    out = []
    for _ in range(n):
        r = rng.random()
        if r < fail:
            out.append(rng.choice([{"rc": 1, "err": "Error opening input\nbad\n"}, {"missing": True},
                                   {"rc": 1, "err": ""}]))
        else:
            out.append({"out": probe, "write": "made"})
    return out


# -- projects ------------------------------------------------------------------------------

LABELS = ["MY_DISC", "Show", "SUMMER_2024", "夏の思い出", "a/b:c", " .dots. ", "ガ", "ガ"]


def _web_project(rng, titles=None, menus=None):
    std = rng.choice(["NTSC", "PAL"])
    disc = {"label": rng.choice(LABELS), "standard": std, "aspect": rng.choice(["16:9", "4:3"])}
    if rng.random() < 0.6:
        disc["web"] = {k: v for k, v in (("height", rng.choice([480, 720, 1080])),
                                         ("quality", rng.choice([18, 21, 26, 40])),
                                         ("audio_bitrate", rng.choice(["128k", "160k", "192k", 96500, 256000])))
                       if rng.random() < 0.7}
    if rng.random() < 0.3:
        disc["output_folder"] = rng.choice(["out", "~/builds", "/abs/out", "../x"])
    if rng.random() < 0.3:
        disc["burn_speed"] = rng.choice(["max", 4, 8])
    if rng.random() < 0.3:
        disc["format"] = rng.choice(["dvd", "bluray"])
    nt = titles if titles is not None else rng.randint(1, 3)
    ts = []
    for k in range(nt):
        t = {"id": f"t{k + 1}", "source": rng.choice(["media/a.mp4", "/m/b.mov", "media/c.mkv"])}
        if rng.random() < 0.7:
            t["chapters"] = sorted(rng.sample([0, 5, 10.5, 30, 61.25, 200], rng.randint(1, 4)))
            if 0 not in t["chapters"]:
                t["chapters"].insert(0, 0)
        if rng.random() < 0.4:
            t["name"] = rng.choice(["Main", "Bonus; #1 = good", "Clip\\2"])
        if rng.random() < 0.3:
            t["web_quality"] = rng.choice([10, 23, 30])
        if rng.random() < 0.3:
            t["aspect"] = rng.choice(["4:3", "16:9"])
        if rng.random() < 0.3:
            t["audio_tracks"] = [{"stream": 0}, {"stream": 1}][:rng.randint(1, 2)]
        if rng.random() < 0.3:
            t["subtitles"] = [{"file": f"media/s{j}.srt", "lang": ["en", "ja"][j],
                               "position": rng.choice(["top", "bottom"])} for j in range(rng.randint(1, 2))]
        if rng.random() < 0.2:
            t["angles"] = ["media/angle2.mp4"]
        if rng.random() < 0.2:
            t["end_action"] = rng.choice(["menu:m1", "title:t1", "playall"])
        if rng.random() < 0.2:
            t["prohibit"] = ["menu"]
        if rng.random() < 0.15 and "subtitles" not in t:
            t["buttons"] = [{"id": "tb", "start": 1, "end": 4, "x": 10, "y": 10, "width": 50, "height": 30,
                             "action": "title:t1"}]
        if rng.random() < 0.15:
            for key in ("source", "audio_tracks", "angles", "buttons"):
                t.pop(key, None)
            t["clips"] = [{"source": "media/c1.mp4"}, {"source": "media/c2.mp4", "in": 1, "out": 3}]
        ts.append(t)
    data = {"version": 1, "disc": disc, "titles": ts}
    nm = menus if menus is not None else rng.choice([0, 0, 1, 2])
    ms = []
    for k in range(nm):
        m = {"id": f"m{k + 1}", "buttons": [{"id": "b1", "label": "Play", "x": 60, "y": 60, "action": "title:t1"}]}
        if rng.random() < 0.4:
            m["buttons"][0]["transition"] = rng.choice(["media/fx1.mp4", "media/fx2.mp4"])
        if rng.random() < 0.3:
            m["buttons"].append({"id": "b2", "label": "Fx", "x": 60, "y": 120, "action": "playall",
                                 "transition": "media/fx1.mp4"})
        if rng.random() < 0.4:
            m["still"] = True
        if rng.random() < 0.4:
            m["loop"] = rng.choice([1, 3, "forever"])
        if rng.random() < 0.2 and not m.get("still"):
            m["loop_point"] = rng.choice([0, 1.5])
        if rng.random() < 0.2:
            m["fade_in"] = 0.5
        if rng.random() < 0.2:
            m["end_action"] = "title:t1"
        if rng.random() < 0.2:
            m["prohibit"] = ["title"]
        ms.append(m)
    if not ms:
        for t in ts:
            if t.get("end_action") == "menu:m1":
                t["end_action"] = "playall"
    if ms:
        data["menus"] = ms
        if rng.random() < 0.3:
            disc["title_key"] = "menu:m1"
        if rng.random() < 0.3:
            disc["first_play"] = rng.choice(["menu:m1", "title:t1", "playall"])
    if rng.random() < 0.3:
        data["playlists"] = [{"id": "p1", "items": ["t1", "t1:1"], "end_action": "menu:m1" if ms else "playall"}]
    return data


def _info(rng, d=None):
    info = {"duration": d if d is not None else rng.choice([12.5, 60.0, 3.2, 125.04, 30, 0.4]),
            "width": rng.choice([1920, 1280, 720, 640]), "height": 0 if rng.random() < 0.02 else rng.choice([1080, 720, 480, 360]),
            "sar": rng.choice([1, {"$frac": [32, 27]}]), "fps": {"$frac": [30000, 1001]},
            "has_audio": rng.choice([True, False]), "audio_streams": rng.choice([1, 2, 0])}
    if rng.random() < 0.15:
        info["still"] = "/m/still.png"
    if rng.random() < 0.1:
        info["interlaced"] = True
    return info


def _cues(rng):
    out = []
    for k in range(rng.randint(0, 4)):
        s = rng.choice([0.0, 1.2345, 61.0005, 3600.5, 7322.9996])
        out.append({"start": s, "end": s + rng.choice([1.5, 2.0004]),
                    "lines": rng.choice([[], ["Hello"], ["a --> b", "two"], ["日本語"]]),
                    "position": rng.choice([None, "top", "bottom"]),
                    "image": rng.choice([None, None, "/sub/1.png"])})
    return out


def _plan(rng, data):
    cues = []
    for t in data["titles"]:
        for j, _ in enumerate(t.get("subtitles") or []):
            if rng.random() < 0.95:
                cues.append([t["id"], j, _cues(rng)])
    probes = {}
    for t in data["titles"]:
        for src in [t.get("source")] + [c["source"] for c in t.get("clips") or []]:
            if src and rng.random() < 0.95:
                probes[src if src.startswith("/") else "{root}/p/" + src] = _info(rng)
    for p in ("media/fx1.mp4", "media/fx2.mp4", "media/angle2.mp4"):
        if rng.random() < 0.5:
            probes["{root}/p/" + p] = _info(rng)
    return {"warnings": rng.choice([[], ["a warning"]]), "_probes": probes, "_cues": cues,
            "font": rng.choice([None, "/fonts/menu.ttf"])}


def _inspect(rng, data):
    if rng.random() < 0.05:
        return {"fail": {"class": "ToolFailedError", "message": "ffprobe failed", "code": "cannot_read",
                         "params": {"file": "a.mp4"}}}
    infos = {t["id"]: _info(rng) for t in data["titles"]}
    if rng.random() < 0.04:
        infos.pop("t1")
    return {"infos": infos, "plan": _plan(rng, data), "durations": _clip_durations(rng, data)}


def _clip_durations(rng, data):
    return {t["id"]: [rng.choice([2.0, 3.5, 1, None if rng.random() < 0.1 else 4.25]) for _ in t["clips"]]
            for t in data["titles"] if t.get("clips")}


def _menus(rng, data):
    entries = {}
    for m in data.get("menus") or []:
        if rng.random() < 0.8:
            entries[m["id"]] = {"size": [854, 480], "duration": 12.0, "image": f"menus/{m['id']}.png",
                                "buttons": [{"id": "b1", "number": 1}]}
            if rng.random() < 0.3:
                entries[m["id"]]["loop"] = "kept in place"
    fail = ["m2"] if rng.random() < 0.1 else []
    return {"entries": entries, "fail": fail}


def web_cases(rng, folder=None):
    out = []
    k = 0

    def R():
        nonlocal k
        k += 1
        return _root(folder, "web", k)
    for _ in range(140):
        data = _web_project(rng, menus=rng.choice([0, 1, 2]))
        op = rng.choice(["audio_args", "height_for", "frame_for", "video_args", "vtt_time", "to_vtt", "chapters_vtt",
                         "still_keys", "transition_file", "disc_title", "disc_data", "meta_text", "ffmetadata",
                         "title_chapters", "source_height"])
        ti = rng.randrange(len(data["titles"]))
        mi = rng.randrange(len(data.get("menus") or [None]))
        args = {
            "audio_args": [],
            "height_for": [rng.choice([None, 0, 480, 720, 1080, 1440, 2160, 719.5])],
            "frame_for": [rng.choice([None, "4:3", "16:9", "", "2:1"]), rng.choice([480, 720, 1080, 576])],
            "video_args": [rng.choice([True, False]), rng.choice([21, 0, "18", None])],
            "vtt_time": [rng.choice([0, 0.0005, 0.0015, 59.9999, 3600.4996, 86399.9995, 1.2345, -0.5])],
            "to_vtt": [_cues(rng), rng.choice(["bottom", "top", None])],
            "chapters_vtt": [ti, rng.choice([300.0, 61.0, 0.5])],
            "still_keys": [mi, rng.choice([0.2, 12.0, 254.6, 600.0, 2.5, 3.5]), rng.choice([True, False])],
            "transition_file": [mi, 0],
            "disc_title": [],
            "disc_data": [{t["id"]: {"src": f"titles/{t['id']}.mp4", "duration": 3.0} for t in data["titles"]},
                          {m["id"]: {"image": "x.png", "loop": "here first"} for m in data.get("menus") or []},
                          {t["id"]: [0.0, 1.00049, 2.5] for t in data["titles"]}],
            "meta_text": [rng.choice(["a=b;c#d\\e\nf", 5, None, 1.5, "plain", True])],
            "ffmetadata": [[[rng.choice([0, 0.0005, 12.3456]), rng.choice([10.0, 99.9995]),
                             rng.choice(["One", "x=y", 3, None])] for _ in range(rng.randint(0, 3))],
                           rng.choice([None, "", "Title; #1", 0, "Disc"])],
            "title_chapters": [ti, rng.choice([300.0, 61.0, 0.5, 10.5]), rng.choice([0.0, 12.5, 100]),
                               rng.choice([True, False])],
            "source_height": [ti, _info(rng), {"{root}/p/media/c1.mp4": _info(rng), "{root}/p/media/c2.mp4": _info(rng)}],
        }[op]
        if op == "disc_data" and rng.random() < 0.05:
            args[2].pop("t1", None)
        if op in ("still_keys", "transition_file") and not data.get("menus"):
            data["menus"] = [{"id": "m1", "buttons": [{"id": "b1", "label": "P", "x": 1, "y": 1, "action": "playall",
                                                       "transition": "media/fx1.mp4"}], "still": True, "loop": 2}]
        out.append(C("web.pure", R(), _world(), {}, op, data, *args))
    for _ in range(60):
        data = _web_project(rng, titles=1, menus=0)
        info = _info(rng)
        probes = rng.choice([{}, {"{root}/p/media/c1.mp4": _info(rng)}])
        out.append(C("web.encode_title", R(), _world(_answers(rng)), {}, data, info, rng.choice(["t.mp4", "out/t.mp4"]),
                     rng.choice([True, False]), probes, rng.choice([True, False]), _clip_durations(rng, data)))
    for _ in range(30):
        data = _web_project(rng, titles=1, menus=0)
        out.append(C("web.encode_clip", R(), _world(_answers(rng)), {}, data, "/m/fx.mp4", _info(rng),
                     "fx.mp4", rng.choice([True, False])))
    for _ in range(80):
        data = _web_project(rng)
        files = {}
        if rng.random() < 0.1:                 # (refused: a folder with files that are nobody's web version; §517)
            files["out/web"] = None
            files["out/web/old.txt"] = "old"
        if rng.random() < 0.2:
            files["out/.web.part/stale"] = "x"
        out.append(C("web.build_web", R(), _world(_answers(rng, 60, fail=0.02)), files, data, "out/web",
                     _inspect(rng, data), _menus(rng, data), rng.choice([True, False]), rng.random() < 0.2))
    for _ in range(60):
        data = _web_project(rng)
        ids = rng.choice([None, [], ["t1"], [t["id"] for t in data["titles"]][::-1], ["t9"] if rng.random() < 0.3 else None])
        probe = rng.choice([None, _probe_out(rng, 1280, 720, "10.0", fps="25/1")])
        out.append(C("web.export_mp4", R(), _world(_answers(rng, 60, fail=0.02, probe=probe)), {}, data,
                     rng.choice(["out/mp4", "out/joined", "out/all.mp4"]), _inspect(rng, data),
                     rng.choice([True, False]), ids, rng.choice([True, False]), rng.random() < 0.15))
    return out


# -- scaffold and testdisc -------------------------------------------------------------------------------

def _fonts(rng):
    return rng.choice([{}, {}, {}, {"font": "fonts/real.ttf"}, {"font": "fonts/real.ttf"}, {"none": True},
                       {"bad": "の"}, {"bad": "\u00c4"}])


def scaffold_cases(rng, folder=None):
    out = []
    for std in ("NTSC", "PAL", "SECAM", None, 5):
        for asp in ("16:9", "4:3", "2:1", None):
            out.append(C("scaffold.sample_project", std, asp))
    for k in range(50):
        files = {}
        if rng.random() < 0.3:
            files["proj/project.oncemore.json"] = "{}"
        if rng.random() < 0.3:
            files["fonts/real.ttf"] = "font bytes"
        if rng.random() < 0.1 and not files:
            files["proj"] = "a file"
        out.append(C("scaffold.init", _root(folder, "scaffold", k), _world(_answers(rng, 12, fail=0.1)), files,
                     _fonts(rng), rng.choice(["proj", "proj/sub"]), rng.choice(["NTSC", "PAL"]),
                     rng.choice(["16:9", "4:3"]), rng.choice([True, False]), rng.choice([True, False])))
    return out


def testdisc_cases(rng, folder=None):
    out = []
    for std in ("NTSC", "PAL"):
        out.append(C("testdisc.title_buttons", std))
        for fmt in ("dvd", "bluray", "web"):
            out.append(C("testdisc.checklist", fmt, std))
            for asp in ("16:9", "4:3"):
                for second in ("ja", "fr"):
                    out.append(C("testdisc.test_project", fmt, std, asp, second))
    for k in range(70):
        files = {}
        if rng.random() < 0.15:
            files["proj/project.oncemore.json"] = "{}"
        if rng.random() < 0.3:
            files["fonts/real.ttf"] = "font bytes"
        out.append(C("testdisc.init", _root(folder, "testdisc", k), _world(_answers(rng, 30, fail=0.04)), files,
                     _fonts(rng), "proj", rng.choice(["dvd", "bluray", "dvd", "bluray", "dvd", "vcd"]), rng.choice(["NTSC", "PAL"]),
                     rng.choice(["16:9", "4:3"]), rng.choice([True, False]), rng.choice([True, False])))
    return out


# -- projecttemplates --------------------------------------------------------------------------------------

def _tpl_project(rng):
    data = {"version": 1, "disc": {"label": rng.choice(["TPL", "Mine"]), "standard": "NTSC", "aspect": "16:9",
                                   "font": rng.choice([None, "media/f.ttf"]), "rom_files": ["media/x.txt"],
                                   "web": {"quality": 20}},
            "titles": [{"id": "t1", "source": "media/rec.mp4", "chapters": [0, 10], "end_action": "menu:main",
                        "auto_chapter_menu": rng.choice([True, {"id": "cm"}, None]), "web_quality": 22},
                       {"id": "t2", "source": "media/b.mp4", "prohibit": ["menu"]}],
            "menus": [{"id": "main", "background": rng.choice(["media/bg.png", "media/none.png", "~/pic.png"]),
                       "buttons": [{"id": "b1", "label": "Play", "x": 1, "y": 1, "action": "title:t1"},
                                   {"id": "b2", "label": "More", "x": 1, "y": 40, "action": "menu:sub:b1",
                                    "override": "menu:gone"}]},
                      {"id": "sub", "buttons": [{"id": "b1", "label": "Back", "x": 1, "y": 1, "action": "menu:main"}]}]}
    if rng.random() < 0.3:
        data["menus"].append({"id": "names", "buttons": []})
    if not data["titles"][0]["auto_chapter_menu"]:
        data["titles"][0].pop("auto_chapter_menu")
    if rng.random() < 0.1:
        data["menus"][0].pop("id")
    if rng.random() < 0.05:
        data = rng.choice([[], {"disc": 5}, {}])
    return data


def _tpl_files(rng):
    files = {"proj/media/bg.png": "png", "proj/media/rec.mp4": {"size": 100}, "proj/media/f.ttf": "ttf",
             "proj/media/x.txt": "rom", "home/pic.png": "home pic"}
    if rng.random() < 0.9:
        files["lib/projects/old/manifest.json"] = json.dumps(
            {"name": "Old", "files": rng.choice([["media/bg.png"], ["media/bg.png"], ["media/bg.png", "../x"]])})
        files["lib/projects/old/project.oncemore.json"] = json.dumps(_tpl_project(rng))
        files["lib/projects/old/assets/media/bg.png"] = "stored png"
    if rng.random() < 0.3:
        files["lib/projects/bad/manifest.json"] = "{nope"
    if rng.random() < 0.3:
        files["lib/projects/bad id/manifest.json"] = "{}"
    if rng.random() < 0.3:
        files["dest/media/bg.png"] = rng.choice(["stored png", "other"])
    return files


def projecttemplates_cases(rng, folder=None):
    out = []
    for k in range(120):
        ops = [["save", _tpl_project(rng), "Mine", "proj"]] if rng.random() < 0.4 else []
        for _ in range(rng.randint(1, 6)):
            op = rng.choice(["list", "save", "save", "rename", "delete", "asset", "slots", "new", "import", "import",
                             "structure", "recordings", "slug", "free_id", "relink", "taken", "made", "manifest",
                             "project"])
            tid = rng.choice(["old"] * 6 + ["mine"] * 2 + ["tpl", "bad", "bad id", "x/y", None, 5, "mine_2"])
            ops.append({
                "list": ["list"],
                "save": ["save", _tpl_project(rng), rng.choice(["Mine", "", None, "x" * 90, "  spaced  ", 7]),
                         rng.choice(["proj", "nowhere"])],
                "rename": ["rename", tid, rng.choice(["New", "New", "New", "", None, 3])],
                "delete": ["delete", tid],
                "asset": ["asset", tid, rng.choice(["media/bg.png", "", "/abs", "../up", "a\\b", "a/../b"])],
                "slots": ["slots", rng.choice([_tpl_project(rng), {"titles": [{"id": "x", "clips": []}, {"id": "y"}]}])],
                "new": ["new", tid, rng.choice(["dest", "proj"]), rng.choice([True, False])],
                "import": ["import", tid, _tpl_project(rng), rng.choice(["proj", "dest"]), rng.choice([True, False]),
                           rng.choice([True, False]), rng.choice([True, False]), rng.choice([True, False])],
                "structure": ["structure", _tpl_project(rng)],
                "recordings": ["recordings", _tpl_project(rng)],
                "slug": ["slug", rng.choice(["My Disc!", "", "日本", "a" * 80, "--x--"])],
                "free_id": ["free_id", rng.choice(["main", "x" * 100, "m"]),
                            rng.choice([[], ["main"], ["main", "main-2"], ["x" * 100, "x" * 98 + "-2"]])],
                "relink": ["relink", rng.choice([{"a": "menu:main", "b": ["menu:main:b1", "xmenu:main"]},
                                                 "menu:sub menu:main-x menu:main"]),
                           rng.choice([[], [["main", "main-2"]], [["main", "m"], ["sub", "s"]], [[None, "n"]]])],
                "taken": ["taken", _tpl_project(rng)],
                "made": ["made", _tpl_project(rng), "proj"],
                "manifest": ["manifest", tid],
                "project": ["project", tid],
            }[op])
        out.append(C("projecttemplates.run", _root(folder, "projecttemplates", k), _world(), _tpl_files(rng), ops,
                     MINOR))
    # (a template saved, then made a project, renamed, read and deleted)
    for k in range(120, 150):
        tid = rng.choice(["mine", "old"])
        ops = [["save", _tpl_project(rng), "Mine", "proj"],
               ["new", tid, rng.choice(["dest", "fresh", "fresh"]), rng.choice([True, False])],
               ["rename", tid, rng.choice(["New", "Mine", "日本"])], ["project", tid], ["manifest", tid], ["list"],
               ["delete", tid], ["list"]]
        out.append(C("projecttemplates.run", _root(folder, "projecttemplates", k), _world(), _tpl_files(rng), ops,
                     MINOR))
    return out


# -- clipboard ----------------------------------------------------------------------------------------------

def _payload(rng):
    kind = rng.choice(["menu", "menu", "title", "title", "playlist", "elements", "elements", "other"])
    items = {
        "menu": [{"id": rng.choice(["main", "new", "sub", None, "a b"]), "background": "media/bg.png",
                  "end_action": rng.choice(["menu:sub", "title:t9", None]),
                  "buttons": [{"id": "b1", "action": rng.choice(["menu:sub", "title:t1", "menu:main:b2", "menu:new"]),
                               "override": rng.choice([None, "title:t9", "menu:main"]),
                               "transition": "media/fx.mp4"}]}
                 for _ in range(rng.randint(1, 2))],
        "title": [{"id": rng.choice(["t1", "t3", "t1"]), "source": rng.choice(["media/rec.mp4", "/abs/rec.mp4"]),
                   "end_action": rng.choice(["menu:main", "title:t1", "menu:gone", "chapter:t1:2"]),
                   "remote_menu": rng.choice([None, "main", "gone"]),
                   "auto_chapter_menu": rng.choice([None, True, {"id": "chapters_t1", "back": "menu:gone"},
                                                    {"back": "menu:main"}]),
                   "subtitles": [{"file": "media/s.srt"}],
                   "buttons": [{"id": "tb", "action": "menu:nowhere"}]}
                  for _ in range(rng.randint(1, 2))],
        "playlist": [{"id": rng.choice(["p1", "p2"]), "items": ["t1", "t9:2", "t1:1-2"],
                      "end_action": rng.choice(["menu:gone", "playlist:p1", "title:t1", None])}],
        "elements": [rng.choice([{"kind": "button", "it": {"id": rng.choice(["b1", "b7", None, "zz"]),
                                                           "action": rng.choice(["menu:sub", "title:t5"]),
                                                           "nav": {"up": "b2"}, "page": 2}},
                                 {"kind": "text", "it": {"text": "Hi", "page": 1}},
                                 {"kind": "image", "it": {"file": "media/pic.png"}},
                                 {"kind": "nothing", "it": {}}, {"kind": "shape", "it": 5}])
                     for _ in range(rng.randint(1, 4))],
        "other": [{}],
    }[kind]
    for m in items:
        for k in [k for k, v in m.items() if v is None]:
            m.pop(k)
    if rng.random() < 0.06:
        items = rng.choice([[], "x", [5]])
    p = {"type": rng.choice(["oncemore/clipboard"] * 15 + ["other"]), "version": rng.choice([1] * 15 + [2]),
         "kind": kind, "items": items,
         "from": rng.choice(["{root}/src", "~/src", "/gone/away", "{root}/src/", "{root}/dst"])}
    if kind == "playlist" or rng.random() < 0.2:
        p["titles"] = [{"id": "t1", "source": "media/rec.mp4"}, {"id": "t9", "source": "media/b.mp4"}]
    if rng.random() < 0.04:
        p.pop(rng.choice(["from", "items", "kind"]))
    return p


def _clip_project(rng):
    return {"version": 1, "disc": {"label": "DST", "standard": "NTSC", "aspect": "16:9"},
            "titles": [{"id": "t1", "source": "media/a.mp4"}],
            "menus": [{"id": "main", "pages": rng.choice([1, 2]), "buttons": [{"id": "b1", "label": "P", "x": 1, "y": 1, "action": "title:t1"},
                                                 {"id": "b2", "label": "Q", "x": 1, "y": 9, "action": "playall"}]},
                      {"id": "sub", "buttons": []}],
            "playlists": rng.choice([[], [{"id": "p1", "items": ["t1"]}]])}


def clipboard_cases(rng, folder=None):
    out = []
    for _ in range(40):
        out.append(C("clipboard.read", _payload(rng)))
        out.append(C("clipboard.free", rng.choice(["main", "", None, "a b/c", "x" * 120, 5, "-"]),
                     rng.choice([[], ["main"], ["item", "item-2"], ["a_b_c"]]), rng.choice(["item", "menu"])))
    for k in range(90):
        files = {"src/media/bg.png": "png", "src/media/rec.mp4": {"size": 10}, "src/media/s.srt": "1\n",
                 "src/media/pic.png": "pic", "src/media/fx.mp4": "fx", "dst/media/a.mp4": "a",
                 "src/project.oncemore.json": "{}", "dst/project.oncemore.json": "{}",
                 "home/src/project.oncemore.json": "{}", "home/src/media/rec.mp4": "r"}
        if rng.random() < 0.3:
            files["dst/media/bg.png"] = rng.choice(["png", "another"])
        if rng.random() < 0.2:
            files["dst/media/bg_2.png"] = {"link": "/somewhere/else.png"}
        if rng.random() < 0.1:
            files["dst/media"] = "not a folder"
            files.pop("dst/media/a.mp4")
            files.pop("dst/media/bg.png", None)
            files.pop("dst/media/bg_2.png", None)
        data = _clip_project(rng)
        if rng.random() < 0.05:
            data = rng.choice([[], {"disc": None}])
        out.append(C("clipboard.paste", _root(folder, "clipboard", k), _world(), files, _payload(rng), data, "dst",
                     rng.choice(["main", "main", "sub", "gone", None]), rng.choice([None, 1, 2, "2"]),
                     rng.choice([True, False])))
    return out


# -- buildqueue -----------------------------------------------------------------------------------------------

def _build_answers(rng):
    out = []
    for _ in range(4):
        r = rng.random()
        if r < 0.2:
            out.append({"error": rng.choice([
                {"class": "OncemoreError", "message": "disc full", "code": "too_big", "params": {"gb": 5}},
                {"class": "ToolFailedError", "message": "ffmpeg failed"},
                {"class": "ProjectError", "message": "bad", "issues": [{"path": "x"}]},
                {"class": "Cancelled", "message": "stopped"},
                {"class": "ValueError", "message": "oops"}])})
        else:
            out.append({"ok": rng.choice([{"iso": "/o/d.iso", "layer_break": {"sector": 1234}},
                                          {"iso": "/o/d.iso"}, {"video_ts": "/o/V"}, {"index": "", "web": "/w"},
                                          {"mp4": "/o/a.mp4"}, {"iso": "/o/x.iso", "layer_break": None}])})
    return {"answers": out}


def buildqueue_cases(rng, folder=None):
    out = []
    for _ in range(30):
        out.append(C("buildqueue.output_of", rng.choice([None, [], {}, {"iso": "/a.iso"}, {"index": "", "mp4": "m"},
                                                         {"web": "w", "bdmv": "b"}, {"video_ts": 0, "web": "w"}])))
    for k in range(40):
        out.append(C("buildqueue.output_dir", _root(folder, "bqdir", k), _world(), {}, rng.choice(["p", "a/b"]),
                     rng.choice([{}, {"output_folder": "out"}, {"output_folder": "~/x"}, {"output_folder": "/abs/./y"},
                                 {"output_folder": ""}, {"output_folder": "../up"}, None, "str"])))
        out.append(C("buildqueue.output_name", _root(folder, "bqname", k), _world(), {}, _web_project(rng)))
    for k in range(70):
        out.append(C("buildqueue.build_output", _root(folder, "bqout", k), _world(), {}, _web_project(rng),
                     rng.choice(["iso", "folder", "disc"]), rng.choice([None, "dvd", "bluray", "web", "mp4"]),
                     rng.choice([True, False]), rng.choice([True, False]), rng.choice([None, "/dev/sr0"]),
                     rng.choice([True, False]), _build_answers(rng)))
    for k in range(90):
        files = {}
        projects = []
        for j in range(rng.choice([0, 1, 1, 2, 2, 3])):
            d = f"p{j}"
            if rng.random() < 0.95:
                data = _web_project(rng)
                for t in data["titles"]:
                    t.pop("subtitles", None)
                    t.pop("angles", None)
                    if "source" in t:
                        t["source"] = "a.mp4"
                    t.pop("clips", None)
                    t["source"] = "a.mp4"
                files[f"{d}/a.mp4"] = "a"
                files[f"{d}/media/fx1.mp4"] = "fx"
                files[f"{d}/media/fx2.mp4"] = "fx"
                files[f"{d}/project.oncemore.json"] = rng.choice([json.dumps(data)] * 8 + ["{bad", "[]"])
            projects.append(rng.choice([d, d, f"{d}/project.oncemore.json"]))
        out.append(C("buildqueue.run", _root(folder, "bq", k), _world(), files, projects,
                     rng.choice(["iso", "folder"] * 6 + ["disc"]),
                     rng.choice([None, "dvd", "bluray", "web", "mp4"] * 4 + ["x"]),
                     rng.choice([True, False]), rng.choice([True, False]), _build_answers(rng)))
    return out
