"""Parity cases of step 7a (DECISIONS §413): tools, settings, captions,
encode, later, contract and silencechapters (tests/rust_parity_cli7a.py
runs them for the Python package, rust/src/parity7a.rs for the Rust port).

A case that touches the computer has a world (rust_parity_cli7a: the
folder, the variables, the platform, the programs there and their answers)
and the files of its folder."""

import json
import math
import os
import random
import sys


def C(fn, *args):
    return {"fn": fn, "args": list(args)}


MINOR = sys.version_info[1]


class _Worlds:
    """The worlds of a module's cases: each its own folder under `folder`."""

    def __init__(self, folder, name):
        import tempfile
        self.folder = os.path.join(folder or os.path.join(tempfile.gettempdir(), "oncemore-parity-7a"), name)
        self.k = 0

    def __call__(self, answers=(), **kw):
        self.k += 1
        root = os.path.join(self.folder, f"case-{self.k}")
        w = {"root": root, "answers": list(answers), "minor": MINOR,
             "which": {"ffmpeg": "/usr/bin/ffmpeg", "ffprobe": "/usr/bin/ffprobe"}}
        w.update(kw)
        return w


# -- tools ----------------------------------------------------------------------------------

FILTERS = (" T.. zscale            V->V       Apply resizing\n ... drawtext          V->V       Draw text\n"
           " ... scale             V->V\n")
ENCODERS = (" V....D h264_videotoolbox    VideoToolbox H.264\n V..... libx264  H.264\n"
            " A....D ac3                  ATSC A/52A\n")
DRAWTEXT_HELP = "drawtext AVOptions:\n  fontfile    <string>\n  text_align  <flags>\n  boxw  <int>\n"
VERSIONS = ["ffmpeg version 7.1 Copyright (c) 2000-2024\n", "ffprobe version n6.0-12-gabc.\n",
            "xorriso 1.5.6 : RockRidge filesystem manipulator\n", "genisoimage 1.1.11 (Linux)\n",
            "mkisofs 3.02a09 (x86_64-pc-linux-gnu)\n", "", "nothing here\n", "\n  \nVersion 2.0-beta,\n",
            "FFMPEG VERSION 6.1.1-static\n", "ffmpeg version N-112345-g1234567 Copyright\n"]


def _tool_world(rng, W):
    platform = rng.choice(["linux", "darwin", "linux", "win32"])
    which = {}
    for n in ("ffmpeg", "ffprobe", "xorriso", "genisoimage", "mkisofs", "hdiutil"):
        if rng.random() < 0.5:
            which[n] = f"/usr/bin/{n}"
    files, execs, env = [], [], {}
    bundled = "/Apps/Oncemore.app/Contents/Resources/ffmpeg"
    for n in ("ffmpeg", "ffprobe"):
        if rng.random() < 0.25:
            files.append(f"{bundled}/{n}")
            if rng.random() < 0.7:
                execs.append(f"{bundled}/{n}")
        if rng.random() < 0.25:
            execs.append(f"/opt/homebrew/opt/ffmpeg-full/bin/{n}")
        if rng.random() < 0.2:
            execs.append(f"/usr/local/opt/ffmpeg-full/bin/{n}")
    for n, var in (("ffmpeg", "ONCEMORE_FFMPEG"), ("ffprobe", "ONCEMORE_FFPROBE"), ("xorriso", "ONCEMORE_XORRISO"),
                   ("mkisofs", "ONCEMORE_MKISOFS"), ("genisoimage", "ONCEMORE_GENISOIMAGE")):
        r = rng.random()
        if r < 0.15:
            env[var] = f"/custom/{n}"
            files.append(f"/custom/{n}")
        elif r < 0.25:
            env[var] = rng.choice([n, "other", ""])
            if rng.random() < 0.5:
                which[env[var]] = f"/bin/{env[var]}"
    answers = []
    for _ in range(rng.randrange(0, 8)):
        answers.append(rng.choice([{"out": FILTERS}, {"out": ENCODERS}, {"out": DRAWTEXT_HELP},
                                   {"out": rng.choice(VERSIONS)}, {"err": rng.choice(VERSIONS)},
                                   {"missing": True}, {"timeout": True}, {"rc": 1, "out": ""}, {}]))
    return W(answers, platform=platform, which=which, files=files, exec=execs, env=env, bundled=bundled,
             uname=rng.choice([["Darwin", "23.4.0", "arm64", "3.12.3"], ["Linux", "6.8.0-45-generic", "x86_64", "3.11.9"]]))


OUTPUTS = ["", "Error opening input file /m/a b.mp4.\nError opening input files: No such file or directory\n",
           "/m/a.mp4: No such file or directory\n", "[in#0 @ 0x1] /x/y.mov: No such file or directory\n",
           "av_interleaved_write_frame(): No space left on device\n", "Disk quota exceeded",
           "/out/x.vob: Permission denied\n", "[out#0] /out/x.vob: Permission denied\n",
           "Error writing: not enough free space on the disk", "frame=1\nframe=2\r\rfail\n" * 12,
           "Error opening output file /out/a.mpg\n/out/a.mpg: no such file or directory\n",
           "Error x: No such file or directory\n", None, "line\n" * 40, "日本語のエラー\n"]


def tools_cases(rng, folder=None):
    W = _Worlds(folder, "tools")
    out = []
    names = ["ffmpeg", "ffprobe", "xorriso", "genisoimage", "mkisofs", "hdiutil", "other"]
    for k in range(260):
        calls = []
        for _ in range(rng.randrange(1, 7)):
            c = rng.choice(["find", "version", "has_filter", "has_encoder", "drawtext_option", "has_drawtext",
                            "iso_tool", "require", "doctor", "is_macos", "install_hint", "reset_cache"])
            if c == "find" or c == "version":
                calls.append([c, rng.choice(names)])
            elif c in ("has_filter", "has_encoder", "drawtext_option"):
                calls.append([c, rng.choice(["zscale", "drawtext", "scale", "h264_videotoolbox", "libx264", "ac3",
                                             "text_align", "boxw", "fontfile", "x.y", "sc+ale"]),
                              rng.choice([None, None, "/usr/bin/ffmpeg", "/other/ffmpeg"])])
            elif c == "has_drawtext":
                calls.append([c, rng.choice([None, "/usr/bin/ffmpeg"])])
            elif c == "iso_tool":
                calls.append([c, rng.choice(["auto", "builtin", "hdiutil", "genisoimage", "mkisofs", "xorriso"])])
            elif c == "require":
                calls.append([c, rng.sample(["ffmpeg", "ffprobe", "xorriso"], rng.randrange(0, 3)),
                              rng.random() < 0.4, rng.random() < 0.4,
                              rng.choice(["auto", "builtin", "hdiutil", "xorriso", "mkisofs"])])
            elif c == "install_hint":
                calls.append([c, rng.choice([None, [], ["ffmpeg", "iso"], ["drawtext", "ffprobe", "mkisofs"],
                                             ["xorriso", "weird"], ["iso"]])])
            else:
                calls.append([c])
        out.append(C("tools.calls", _tool_world(rng, W), {}, calls))
    # the pure ones, in the world of a folder (os_failure reads it)
    for k in range(60):
        calls = []
        for _ in range(4):
            c = rng.choice(["still_input", "tail", "quote", "failed", "os_failure"])
            if c == "still_input":
                calls.append([c, rng.choice(["/a/b.gif", "x.GIF", "a.png", "gif", "/a.gif/b.jpg", ".gif", ""])])
            elif c == "tail":
                calls.append([c, rng.choice(OUTPUTS), rng.choice([25, 1, 3, 0, -2])])
            elif c == "quote":
                calls.append([c, rng.choice(["a", "a b", "it's", "/x/y-z_1.mp4", "", "@%+=:,./-", "日本", "a\nb",
                                             "$HOME", 3, None])])
            elif c == "failed":
                calls.append([c, rng.choice(["ffmpeg", "ffmpeg (title t1)", "xorriso"]),
                              rng.choice(["failed (exit 1)", "did not finish"]), rng.choice(OUTPUTS),
                              rng.choice([None, {}, {"log": "/l/x.log"}])])
            else:
                calls.append([c, rng.choice([28, 122, 2, 13, 1, 5, 0, 20, 30, 17]),
                              rng.choice([None, "", "{root}/ro/new/file.txt", "{root}/rw/x", "{root}/ro",
                                          "/nowhere/a/b", "{root}/ro/sub", "{root}/rw/a", "{root}/rw/a/.x/y"])])
        w = W([])
        w["writable"] = [w["root"] + "/rw"] + ([w["root"] + "/ro/sub"] if rng.random() < 0.3 else [])
        for c in calls:
            if c[0] == "os_failure" and isinstance(c[2], str):
                c[2] = c[2].replace("{root}", w["root"])
        out.append(C("tools.calls", w, {"ro/sub/f": "x", "rw/a": "y"}, calls))
    # tools.run
    for k in range(240):
        w = W([rng.choice([{}, {"rc": 1, "err": rng.choice(OUTPUTS) or ""}, {"out": "a\nb\rc", "err": "e\n"},
                           {"missing": True}, {"timeout": True}, {"rc": 2, "out": rng.choice(OUTPUTS) or ""},
                           {"out": "line1\nline2\nlast", "rc": 0}, {"err": "x\r\ny", "rc": 3},
                           {"write": "made"}])])
        opts = {}
        if rng.random() < 0.5:
            opts["log"] = os.path.join(w["root"], rng.choice(["logs/a.log", "b.log", "deep/er/c.log"]))
        if rng.random() < 0.4:
            opts["on_output"] = True
        if rng.random() < 0.3:
            opts["timeout"] = rng.choice([5, 1.5, 600])
        if rng.random() < 0.3:
            opts["what"] = rng.choice(["ffmpeg (title t1)", "the ISO tool", ""])
        if rng.random() < 0.3:
            opts["cwd"] = rng.choice([w["root"], os.path.join(w["root"], "nope")])
        if rng.random() < 0.3:
            opts["env"] = rng.choice([{"LANG": "C"}, {"PATH": "/usr/bin:/bin"}, {}, {"A": "1", "B": "2"}])
        for s in ("stdin", "stdout"):
            if rng.random() < 0.2:
                opts[s] = "devnull"
        cmd = rng.choice([["/usr/bin/ffmpeg", "-i", "a b.mp4", "out.mpg"], ["xorriso", "-as", "mkisofs", "-o", "x"],
                          ["/bin/tool", "it's"]])
        token = None if "timeout" in opts else rng.choice([None, None, "live", "cancelled"])
        out.append(C("tools.run", w, {}, cmd, opts, token))
    # the CancelToken
    for k in range(120):
        ops, paused, cancelled, held = [], False, False, 0
        for _ in range(rng.randrange(1, 14)):
            op = rng.choice(["at", "clock", "pause", "resume", "cancel", "check", "paused", "pausable", "set_low",
                             "low", "cancelled", "check_cancelled", "outside", "enter", "exit"])
            if op in ("check", "check_cancelled", "enter") and paused and not cancelled:
                op = "resume"
            if op == "exit" and not held:
                op = "paused"
            if op == "at":
                ops.append([op, rng.choice([0.0, 1.5, 10.0, 12.25, 100.0])])
            elif op == "clock":
                ops.append([op] + rng.choice([[], [20.0], [3.5]]))
            elif op == "set_low":
                ops.append([op, rng.choice([True, False, 0, "x"])])
            else:
                ops.append([op])
            if op == "pause" and not cancelled and not held:
                paused = True
            if op in ("resume", "cancel"):
                paused = False
            if op == "cancel":
                cancelled = True
            if op == "enter" and not cancelled:
                held += 1
            if op == "exit":
                held -= 1
        out.append(C("tools.token", ops, rng.choice([False, True, 1])))
    return out


# -- settings -------------------------------------------------------------------------------

SETTINGS_TEXTS = ['{"cache_dir": "/c", "cache_limit_gb": 20, "encoder_threads": 4, "low_priority": true}',
                  '{"update_at_start": false, "update_last_check": 1700000000.5, "update_skipped": "1.7.0"}',
                  '[]', 'not json', '{"cache_limit_gb": "big", "encoder_threads": -1}', '{"cache_limit_gb": 1e400}',
                  '{"encoder_threads": 1e309}', '{"update_last_check": "x", "update_skipped": 3}',
                  '{"cache_limit_gb": 0, "encoder_threads": 3.7, "low_priority": "yes", "update_at_start": 1}',
                  '{"cache_limit_gb": 99999999999999999999999}', '{"update_last_check": 1e400}',
                  '{"encoder_threads": true, "update_last_check": 9999999999999999999999999}', '{}']
PREFS_TEXTS = ['{"menu.theme": "dark", "a": 1}', '[1]', 'oops', '{"x": {"nested": 1}, "ok_key": null}',
               '{"Bad": 1, "good": "' + "x" * 250 + '"}', '{}']


def settings_cases(rng, folder=None):
    W = _Worlds(folder, "settings")
    out = []
    fns = ["config_dir", "load", "save", "cache_folder", "set_cache_folder", "cache_limit_env", "cache_limit_gb",
           "cache_limit_bytes", "set_cache_limit", "encoder_threads", "set_encoder_threads", "low_priority",
           "set_low_priority", "update_at_start_env", "update_at_start", "set_update_at_start",
           "update_last_check", "update_check_due", "note_update_check", "update_skipped", "set_update_skipped",
           "cache_dir", "load_prefs", "update_prefs", "pref_value_ok", "pref_key_ok"]
    values = [None, 0, 1, -1, 2.5, "3", "", "x", True, False, [], {}, 1e400, float("nan"), 10 ** 30, 50, 64, 129,
              "~/cache", "/abs/cache", "rel/cache", 1700000000.0, "1.8.0", "日本"]
    for k in range(320):
        env = {}
        if rng.random() < 0.3:
            env["ONCEMORE_CONFIG"] = rng.choice([None, ""])
        if rng.random() < 0.2:
            env["XDG_CONFIG_HOME"] = rng.choice(["{root}/xdg", ""])
        for var, vals in (("ONCEMORE_CACHE", ["/env/cache", ""]),
                          ("ONCEMORE_CACHE_LIMIT_GB", ["10", "0", "-3", "x", "1.5", " 7 ", "inf", "nan", "1e400"]),
                          ("ONCEMORE_UPDATE_AT_START", ["1", "0", "yes", "no", "true", "off", "", "maybe"])):
            if rng.random() < 0.25:
                env[var] = rng.choice(vals)
        w = W([], platform=rng.choice(["linux", "darwin"]))
        for kk, v in list(env.items()):
            if isinstance(v, str):
                env[kk] = v.replace("{root}", w["root"])
        w["env"] = env
        w["writable"] = [os.path.join(w["root"], "cache-ok")] if rng.random() < 0.7 else []
        files = {}
        if rng.random() < 0.7:
            files["config/settings.json"] = rng.choice(SETTINGS_TEXTS)
        if rng.random() < 0.4:
            files["config/prefs.json"] = rng.choice(PREFS_TEXTS)
        if rng.random() < 0.2:
            files["config"] = None
        if rng.random() < 0.2:
            files["cache-ok"] = None
        calls = []
        for _ in range(rng.randrange(1, 6)):
            fn = rng.choice(fns)
            if fn in ("save",):
                calls.append([fn, rng.choice([{"a": 1, "日本": "語", "f": 1.5}, {}, {"n": None, "l": [1, 2]}])])
            elif fn == "set_cache_folder":
                calls.append([fn, rng.choice([None, "", os.path.join(w["root"], "cache-ok"), "rel/x",
                                              os.path.join(w["root"], "cache-new"), "~/c"])])
            elif fn == "cache_dir":
                calls.append([fn, rng.choice([w["root"], "/p/proj", "/p/日本"])])
            elif fn == "update_check_due":
                calls.append([fn, rng.choice([1700000000.0, 1700086400.6, 0.0, 1e12])])
            elif fn == "update_prefs":
                calls.append([fn, rng.choice([{"menu.theme": "light"}, {"a": None}, {"Bad": 1}, {"x": [1]},
                                              {"k": "x" * 201}, {f"k{i}": i for i in range(70)}, [], {"ok": True},
                                              {"n": 1.5, "m": "s"}])])
            elif fn in ("pref_value_ok",):
                calls.append([fn, rng.choice([None, 1, "x" * 200, "x" * 201, [], {}, True, 1.5, float("inf")])])
            elif fn == "pref_key_ok":
                calls.append([fn, rng.choice(["a", "A", "a.b-c_d", "a" * 40, "a" * 41, "1a", "", "日本",
                                              "a\n"])])
            elif fn.startswith("set_") or fn == "note_update_check":
                calls.append([fn, rng.choice(values)])
            else:
                calls.append([fn])
        out.append(C("settings.calls", w, files, calls))
    return out


# -- captions and later and contract ----------------------------------------------------------

def captions_cases(rng, folder=None):
    out = []
    for k in range(80):
        cc = rng.choice([{}, {}, {"fail": "scc"}, {"fail": "subs", "message": "no cues in x.srt"},
                         {"fail": "shift"}, {"fail": "cues", "message": "too long"}, {"fail": "subs", "plain": True,
                                                                                       "message": "oops"}])
        out.append(C("captions.load", rng.choice(["/c/a.scc", "/c/A.SCC", "/c/b.srt", "/c/c.vtt", "x.Scc",
                                                  "/c/İ.SCC", "/c/ß.srt"]),
                     rng.choice([0.0, 3600, 1.5, -2]), rng.choice(["bottom", "top"]),
                     rng.choice(["NTSC", "PAL"]), cc))
    for k in range(30):
        out.append(C("captions.inject_file", rng.choice(["/w/t1.m2v", "x"]), rng.choice([[], [[1, "a"]], {"a": 1}]),
                     rng.choice([{}, {"fail": "inject"}, {"fail": "inject", "plain": True}])))
    return out


def later_cases(rng, folder=None):
    out = []
    texts = ["9:05", " 09:05 ", "23:59", "0:00", "24:00", "12:60", "7", "", None, "1:5", "１２:００", "12:00:00",
             "aa:bb", 5, "12:34\n", "\t8:30", "-1:00", "123:00", "12:345"]
    nows = [[2024, 2, 28, 23, 30, 0, 0], [2024, 12, 31, 23, 59, 59, 999999], [2023, 2, 28, 9, 5, 0, 0],
            [2024, 6, 15, 12, 0, 0, 1], [2025, 1, 1, 0, 0, 0, 0], [2024, 2, 29, 12, 34, 0, 0]]
    for t in texts:
        for n in nows:
            out.append(C("later.parse_at", t, n))
    for k in range(60):
        when = rng.choice([None, [2024, 1, 1, 0, 0, 1, 0], [2024, 1, 1, 0, 0, 3, 500000], [2023, 12, 31, 23, 0, 0, 0],
                           [2024, 1, 1, 0, 1, 0, 0]])
        start = rng.choice([1704067200.0, 1704067199.0, 1704067201.75, 1704067150.5])
        out.append(C("later.wait_until", when, start, rng.choice([0, 1, 3, 100])))
        out.append(C("later.pause", rng.choice([0, 0.2, 1.3, 2, -1, 0.5]), rng.choice([0.0, 5.0]),
                     rng.choice([0, 1, 2, 100])))
    return out


def contract_cases(rng, folder=None):
    return [C("contract.contract") for _ in range(60)]


# -- encode --------------------------------------------------------------------------------------

FPS = [[30000, 1001], [25, 1], [24000, 1001], [30, 1], [60, 1], [50, 1], [15, 1], [60000, 1001]]


def _frac(n, d):
    g = math.gcd(n, d)
    return {"$frac": [n // g, d // g]}


def _audio(rng):
    codec = rng.choice(["aac", "ac3", "pcm_s24le", "pcm_s16le", "flac", "dts", "mp3", "truehd", "pcm_s16be"])
    return {"codec": codec, "rate": rng.choice([48000, 44100, 96000, 32000]), "channels": rng.choice([1, 2, 6, 8]),
            "bit_rate": rng.choice([0, 192000, 448000, 1536000]), "profile": rng.choice([None, "DTS-HD MA", "LC"]),
            "sample_fmt": rng.choice(["s16", "s32", "fltp", "s32p", None]), "bits": rng.choice([0, 16, 24, 20])}


def _info(rng, video=True):
    aud = [_audio(rng) for _ in range(rng.choice([0, 1, 1, 2]))]
    i = {"path": rng.choice(["/m/a.mp4", "/m/b.mov", "/m/c.m2v"]), "has_video": video, "has_audio": bool(aud),
         "audio_streams": len(aud), "audio": aud, "duration": rng.choice([61.5, 7200.0, 0.4, None, 3.0, 1e5]),
         "bit_rate": rng.choice([0, 5_000_000, 12_000_000]), "format": rng.choice(["mov,mp4,m4a", "mpegvideo", "mpeg",
                                                                                "matroska,webm"]),
         "chapters": []}
    if video:
        w, h = rng.choice([(1920, 1080), (720, 480), (720, 576), (640, 480), (1080, 1920), (3840, 2160), (704, 480),
                           (352, 240), (1440, 1080)])
        i.update({"width": w, "height": h, "sar": rng.choice([_frac(1, 1), _frac(8, 9), _frac(32, 27), _frac(4, 3),
                                                             _frac(10, 11)]),
                  "fps": rng.choice([_frac(*f) for f in FPS] + [None]), "codec": rng.choice(["h264", "mpeg2video",
                                                                                            "hevc", "mjpeg", "png"]),
                  "pix_fmt": rng.choice(["yuv420p", "yuv420p10le", "yuv422p", "rgb24"]),
                  "video_bit_rate": rng.choice([0, 4_000_000, 9_500_000, 20_000_000]),
                  "profile": rng.choice(["Main", "High", None]), "level": rng.choice([8, 4, 41, 0]),
                  "interlaced": rng.random() < 0.3, "field_order": rng.choice(["progressive", "tt", "bb", None]),
                  "hdr": rng.choice([None, None, "pq", "hlg"])})
        if rng.random() < 0.2:
            i["hdr_full"] = True
        if rng.random() < 0.1:
            i["rotation"] = rng.choice([90, 180, 270])
    if aud:
        i.update({"audio_codec": aud[0]["codec"], "audio_rate": aud[0]["rate"], "audio_channels": aud[0]["channels"]})
    return i


def _title(rng, clips=False):
    t = {"id": rng.choice(["t1", "t2", "intro"]), "source": rng.choice(["/m/a.mp4", "/m/b.mov"]),
         "chapters": rng.choice([[], [0, 60, 120.5], [0.0, 30.0]])}
    if rng.random() < 0.5:
        t["audio_codec"] = rng.choice(["ac3", "lpcm", "mp2", "dts", "aac"])
    if rng.random() < 0.3:
        t["audio_bitrate"] = rng.choice([192000, 448000, 0, 128000])
    if rng.random() < 0.3:
        t["audio_channels"] = rng.choice([2, 6, 1])
    if rng.random() < 0.3:
        t["audio_tracks"] = [{"source": rng.choice(["/m/a.mp4", "/m/snd.wav"]), "stream": rng.choice([0, 1])}
                             for _ in range(rng.randrange(1, 3))]
    if rng.random() < 0.2:
        t["audio_passthrough"] = True
    if rng.random() < 0.3:
        t["scan"] = rng.choice(["auto", "progressive", "interlaced", "pulldown", "ivtc"])
    if rng.random() < 0.2:
        t["video_mode"] = rng.choice(["progressive", "interlaced", "pulldown", "ivtc", None])
    if rng.random() < 0.15:
        t["transcode"] = False
    if rng.random() < 0.15:
        t["picture"] = rng.choice(["/m/p.jpg", "/m/p.gif"])
    for k, vals in (("fit", ["fit", "fill"]), ("background_color", ["#102030", "#ffffff", None]),
                    ("audio_delay", [0, 120, -40, 2.5]), ("audio_gain", [0.0, 3.0, -6.5]),
                    ("loudness", [None, -23.0, -16, -70.0]), ("tone_map", [True, False]),
                    ("lpcm_bits", ["auto", 16, 24]), ("dither", [None, "none", "shibata", "triangular"]),
                    ("lpcm_depth", [16, 24]), ("lpcm_dither", [None, "triangular", "none"]),
                    ("captions", [None, "/c/a.scc", "/c/b.srt"]), ("captions_offset", [0.0, 3600.0])):
        if rng.random() < 0.25:
            t[k] = rng.choice(vals)
    if rng.random() < 0.15:
        t["buttons"] = [{"start": rng.choice([0.0, 5.0]), "end": rng.choice([None, 9.0])}]
    if clips:
        t["clips"] = []
        for _ in range(rng.randrange(1, 4)):
            c = {"source": rng.choice(["/m/a.mp4", "/m/b.mov", "/m/p.jpg", "/m/q.gif"]),
                 "duration": rng.choice([5.0, 12.5, 5.0, 12.5, 3.0, 7.25, 30.0, None, 0.04])}
            if rng.random() < 0.3:
                c["start"] = rng.choice([1.0, 0.0, 2.5])
            if c["source"].endswith(("jpg", "gif")) or rng.random() < 0.1:
                c["hold"] = rng.choice([5.0, 2.0])
                c["fit"] = rng.choice([None, "fit", "fill"])
            if rng.random() < 0.4:
                c["transition"] = rng.choice(["cut", "fade"])
                c["transition_duration"] = rng.choice([0.5, 1.0, 3.0])
            t["clips"].append(c)
    return t


def _disc(rng):
    return {"standard": rng.choice(["NTSC", "PAL"]), "aspect": rng.choice(["4:3", "16:9"])}


def _ffprobe_json(rng):
    streams = []
    if rng.random() < 0.85:
        v = {"index": 0, "codec_type": "video", "codec_name": rng.choice(["h264", "mpeg2video", "hevc"]),
             "width": rng.choice([1920, 720, 1280, "720"]), "height": rng.choice([1080, 480, 576]),
             "sample_aspect_ratio": rng.choice(["1:1", "32:27", "0:1", "N/A", None, "8:9", "4/3"]),
             "r_frame_rate": rng.choice(["30000/1001", "25/1", "0/0", "24000/1001", "60/1"]),
             "avg_frame_rate": rng.choice(["30000/1001", "0/0", "25/1", "2997/100", None]),
             "pix_fmt": rng.choice(["yuv420p", "yuv420p10le", None]), "bit_rate": rng.choice(["4000000", None, "x"]),
             "profile": "Main", "level": rng.choice([41, None, "8"]),
             "field_order": rng.choice(["progressive", "tt", "bb", "tb", None]),
             "duration": rng.choice(["61.5", None, "N/A", "0"])}
        r = rng.random()
        if r < 0.15:
            v["color_transfer"] = rng.choice(["smpte2084", "arib-std-b67", "bt709"])
        elif r < 0.3:
            v["color_primaries"] = "bt2020"
            v["color_range"] = rng.choice(["pc", "tv"])
        if rng.random() < 0.15:
            v["side_data_list"] = rng.choice([[{"rotation": -90}], [{"rotation": "x"}],
                                              [{"side_data_type": "Mastering display metadata"}]])
        if rng.random() < 0.1:
            v["tags"] = {"rotate": rng.choice(["90", "180", "bad", "-90"])}
        if rng.random() < 0.05:
            v["disposition"] = {"attached_pic": 1}
        streams.append(v)
    for i in range(rng.choice([0, 1, 1, 2])):
        streams.append({"index": i + 1, "codec_type": "audio", "codec_name": rng.choice(["aac", "ac3", "pcm_s24le"]),
                        "sample_rate": rng.choice(["48000", "44100", None]), "channels": rng.choice([2, 6, None]),
                        "bit_rate": rng.choice(["192000", None]), "bits_per_raw_sample": rng.choice(["24", None, "0"]),
                        "bits_per_sample": rng.choice([16, 0, None]), "sample_fmt": "s16", "profile": None,
                        **rng.choice([{}, {"tags": None}, {"tags": {"language": "jpn"}}, {"tags": {"title": "x"}}])})
    fmt = {"duration": rng.choice(["61.500000", "N/A", None, "7200.0", "0.000"]),
           "bit_rate": rng.choice(["5000000", None]), "format_name": rng.choice(["mov,mp4,m4a", "mpegvideo", "mpeg"])}
    chapters = rng.choice([[], [{"start_time": "0.000000", "tags": {"title": "Intro"}},
                                {"start_time": "60.5", "tags": {}}, {"start_time": "x"}, {"start_time": "-1"},
                                {"start_time": "30.1234567"}]])
    return json.dumps({"streams": streams, "format": fmt, "chapters": chapters})


def _gop_out(rng):
    n = rng.randrange(0, 40)
    return "".join(rng.choice(["K__\n", "___\n", "K_\n", "\n", "__D\n"]) for _ in range(n))


def _rates_out(rng):
    lines = []
    t = 0.0
    for _ in range(rng.randrange(0, 30)):
        t += rng.choice([0.032, 0.5, 0.0])
        lines.append(rng.choice([f"{t:.3f},{rng.randrange(100, 2000)}"] * 12 + [f"{t},x", "N/A,12", f"{t}", ""]
                                + ([f"{t},²"] if rng.random() < 0.05 else [])))
    return "\n".join(lines)


LOUD = ('[Parsed_loudnorm_0 @ 0x1]\n{\n\t"input_i" : "-27.61",\n\t"input_tp" : "-4.47",\n\t"input_lra" : "18.06",\n'
        '\t"input_thresh" : "-39.20",\n\t"output_i" : "-23.0",\n\t"target_offset" : "0.11"\n}\n')


def _loud_err(rng):
    return rng.choice([LOUD, LOUD.replace("-27.61", "-inf"), "no braces", LOUD.replace('"input_lra"', '"x"'),
                       "{ broken", '{"input_i": "a", "input_tp": "1", "input_lra": "1", "input_thresh": "1", '
                                   '"target_offset": "1"}', LOUD + "\n{}\n", ""])


def _progress_out(rng):
    return "".join(rng.choice(["out_time_us=1000000\n", "out_time_ms=30500000\n", "frame=3\n", "out_time_us=x\n",
                               "progress=continue\r\n", "out_time_us=90000000000\n", "  out_time_ms = 5\n"])
                   for _ in range(rng.randrange(0, 6)))


def _encode_world(rng, W, n=6):
    answers = []
    for _ in range(rng.randrange(0, n)):
        answers.append(rng.choice([{}, {"rc": 1, "err": "Error opening input file /m/a.mp4.\n"},
                                   {"out": _progress_out(rng)}, {"out": _progress_out(rng), "err": "warning\n"},
                                   {"err": _loud_err(rng)}, {"out": FILTERS}, {"write": "VIDEO"},
                                   {"missing": True} if rng.random() < 0.2 else {}]))
    w = W(answers)
    if rng.random() < 0.3:
        w["files"] = []
    return w


def _box(kind, n, wide=False):
    """The head of an MP4 box of n bytes in all, as hex."""
    return ((1).to_bytes(4, "big") + kind + n.to_bytes(8, "big") if wide else n.to_bytes(4, "big") + kind).hex()


def _whole_and_cut(rng):
    """Files that say how long they are, and ones that do not: {hex, size}."""
    ftyp, mkv = _box(b"ftyp", 24) + "00" * 16, "1a45dfa3"
    n = rng.choice([1000, 70000])
    body = rng.choice([_box(b"mdat", n), _box(b"mdat", n, True), _box(b"free", 8) + _box(b"moof", n), _box(b"abcd", n)])
    size = len(ftyp + body) // 2 - 8 + n - (8 if "00000001" == body[:8] else 0)
    segment = rng.choice(["84" + "00" * 4, "4004" + "00" * 4, "ff", "00" * 9]) + "18538067"
    segment += rng.choice(["01ffffffffffffff", "0100000000000400", "10000400", "8a", "41"])
    return rng.choice([
        {"hex": ftyp + body, "size": size}, {"hex": ftyp + body, "size": size - 1}, {"hex": ftyp + body, "size": size // 2},
        {"hex": ftyp + body, "size": size + rng.choice([4, 8, 40])}, {"hex": ftyp + _box(b"mdat", 0), "size": n},
        {"hex": ftyp + "0000000100", "size": 28}, {"hex": ftyp + body, "size": 24 + 9},
        {"hex": mkv + segment, "size": n}, {"hex": mkv + segment, "size": rng.choice([900, 1040, 1046, 1050, 1100])},
        {"hex": mkv + segment, "size": 12}, {"hex": "474000", "size": n}, {"hex": ""}, {"hex": "00" * 7}])


def _end_cases(rng, E):
    """What was encoded, against what was asked (§489)."""
    length = lambda: {"out": rng.choice(["4.137467\n", "4.137467\n\n4.137467\n", "59.9\n", "61.2,\n", "N/A\n", ""])}  # noqa: E731
    began = lambda: {"out": rng.choice(["1.400000\n", "0.000000\n", "N/A\n", "", "86400.5\n"])}  # noqa: E731
    packets = lambda: {"out": rng.choice(["", "4.1\n4.2,\n4.17\n", "61.4\nN/A\n60.9\n", "86460.1\n86461.7\n",  # noqa: E731
                                          "0.5\n", "62.9\n", "3.2\n1.4\n"])}
    for k in range(48):
        E("cut_off", [], "m/a.mp4", files={} if k % 12 == 0 else {"m/a.mp4": _whole_and_cut(rng)})
        E("picture_length", [length()], "/w/t.mpg")
        E("last_picture", [began()] + [packets() for _ in range(5)], "/m/a.mp4", rng.choice([0.0, 5.25]),
          rng.choice([61.5, 7200.0, 9.0]))
    for k in range(160):
        title, info = {"id": rng.choice(["t1", "it's"]), "name": rng.choice(["", "Recital"]), "source": "m/a.mp4"}, _info(rng)
        info["duration"] = rng.choice([61.5, 61.5, 7200.0, 4.5])
        if rng.random() < 0.3:
            title["clips"] = [rng.choice([
                {"source": "m/a.mp4", "start": 1.5, "duration": 30.0}, {"source": "m/b.mp4", "duration": 31.5},
                {"source": "m/p.png", "duration": 5.0, "hold": 5.0}]) for _ in range(rng.randrange(1, 4))]
        elif rng.random() < 0.1:
            info["still"] = None
        files = {} if rng.random() < 0.6 else {rng.choice(["m/a.mp4", "m/b.mp4"]): _whole_and_cut(rng)}
        answers = [length()]
        for _ in range(4):
            answers += [began(), packets()]
        E("check_end", answers, title, info, "/w/t.mpg", files=files)


def encode_cases(rng, folder=None):
    W = _Worlds(folder, "encode")
    out = []
    media = {"m/a.mp4": "aaaa", "m/snd.wav": "ssss", "m/p.jpg": "jpg"}

    def E(name, answers, *args, files=None, **kw):
        w = W(answers, **kw)
        out.append(C(f"encode.{name}", w, files if files is not None else {}, *args))
        return w
    for k in range(120):
        answers = [rng.choice([{"out": _ffprobe_json(rng)}, {"out": _ffprobe_json(rng)}, {"out": _ffprobe_json(rng)},
                               {"rc": 1, "err": "moov atom not found\n" * 30}, {"timeout": True}, {"out": ""},
                               {"out": "not json"}, {"out": "[1]"}, {"missing": True}])]
        for _ in range(2):
            answers.append(rng.choice([{"out": '{"frames": [{"color_transfer": "smpte2084"}]}'},
                                       {"out": '{"frames": [{"side_data_list": [{"side_data_type": '
                                               '"Content light level metadata"}]}]}'},
                                       {"out": "0.0,0.0,0.04\n1.0,1.0,0.04\nN/A,2.5,0.5\n"}, {"out": "bad"},
                                       {"timeout": True}, {"out": "[]"}, {}]))
        which = rng.choice([{"ffprobe": "/usr/bin/ffprobe"}, {"ffprobe": "/usr/bin/ffprobe"}, {}])
        E("probe", answers, rng.choice(["/m/a.mp4", "/m/x y.mov", "/m/日本.mkv"]), which=which)
    for k in range(40):
        st = {"index": rng.choice([0, 1, None]), "pix_fmt": rng.choice(["yuv420p10le", "yuv420p", None]),
              "color_primaries": rng.choice(["bt2020", None]),
              "color_transfer": rng.choice([None, "", "unknown", "reserved", "bt709", "smpte2084", "arib-std-b67"]),
              "side_data_list": rng.choice([None, [], [{"side_data_type": "Mastering display metadata"}]])}
        st = {k2: v for k2, v in st.items() if v is not None or rng.random() < 0.5}
        E("hdr", [rng.choice([{"out": '{"frames": [{"color_transfer": "arib-std-b67"}]}'}, {"out": '{"frames": []}'},
                              {"out": "{bad"}, {"timeout": True}, {"out": ""}, {"out": '{"frames": [{"side_data_list":'
                                                                                    ' [{"side_data_type": "x"}]}]}'}])],
          "/m/a.mp4", st)
        E("stream_length", [rng.choice([{"out": "0.0,0.0,0.04\n9.96,9.96,0.04\n"}, {"out": ""}, {"timeout": True},
                                        {"out": "a,b,c\n1,2\n3.5,N/A,0.5\n"}, {"out": "-5,-5,1\n"}])],
          "/m/c.m2v", rng.choice(["v:0", "a:0"]))
    _end_cases(random.Random("the end of a title"), E)     # (chances of their own: the cases around them stay)
    for k in range(40):
        E("rotation", [], rng.choice([{}, {"side_data_list": [{"rotation": -90}]}, {"side_data_list": [{"rotation": 90.4}]},
                                      {"tags": {"rotate": "180"}}, {"tags": {"rotate": "x"}}, {"tags": None},
                                      {"side_data_list": [{"rotation": None}], "tags": {"rotate": "270"}},
                                      {"side_data_list": [{"rotation": "-180"}]}, {"tags": {"rotate": "359.5"}}]))
        E("chapters", [], {"chapters": rng.choice([[], [{"start_time": "1.5", "tags": {"title": "A"}},
                                                       {"start_time": "0"}, {"start_time": None},
                                                       {"start_time": "0.1234567", "tags": None}]])})
        E("float", [], rng.choice(["1.5", "0", "-2", "N/A", None, "inf", "nan", 3, "1e400", [], "  2 "]))
        E("ratio", [], rng.choice(["16:9", "0:1", "N/A", "", None, "30000/1001", "1:0", "a:b", "1:2:3", "4/0",
                                   "-4:3", "１:２", "3", "5/"]))
    for k in range(80):
        E("fit_geometry", [], rng.choice([1920, 720, 640, 1080, 3840, 352]), rng.choice([1080, 480, 576, 1920, 240]),
          rng.choice([1.0, 0.888888, 1.185185, 4 / 3]), 720, rng.choice([480, 576]), rng.choice([4 / 3, 16 / 9]))
        info, title, disc = _info(rng), _title(rng), _disc(rng)
        E("video_mode", [], title, info, disc)
        E("is_ivtc", [], title)
        E("fill_crop", [], info, rng.choice([4 / 3, 16 / 9]))
        E("pad_color", [], rng.choice([None, "", "#102030", "#abcdef99", "#1"]))
        E("title_fit", [], title)
        E("tone_map_filter", [rng.choice([{"out": FILTERS}, {}, {"missing": True}])], info)
        opts = {k2: v for k2, v in (("pad_color", rng.choice(["black", "0x102030"])), ("fps", rng.choice([True, False])),
                                    ("mode", rng.choice(["progressive", "interlaced", "pulldown", "ivtc"])),
                                    ("ivtc", rng.choice([True, False])), ("fill", rng.choice([True, False])),
                                    ("tone_map", rng.choice([True, False]))) if rng.random() < 0.6}
        E("fit_filter", [rng.choice([{"out": FILTERS}, {}])], info, disc, opts)
        E("is_film", [], info, disc)
        E("dvd_compliance", [], info, disc, rng.choice([0, 192000, 448000, 1536000]))
        E("source_video_bps", [], info, rng.choice([True, False]))
        E("still_input", [], info, rng.choice(FPS), rng.choice([5.0, 0.5, 61.25]), rng.choice([[720, 480], [1920, 1080]]))
    for k in range(80):
        items = []
        for _ in range(rng.randrange(1, 5)):
            it = [rng.choice([60.0, 3600.0, 7200.0, 0.0, 10000.0, 30]), rng.choice([192000, 448000, 1536000, 0])]
            if rng.random() < 0.4:
                it.append(rng.choice([None, 4_000_000, 9_000_000, 500_000]))
                if rng.random() < 0.5:
                    it.append(rng.choice([True, False]))
            items.append(it)
        kw = {k2: v for k2, v in (("menu_seconds", rng.choice([0.0, 30.0, 600.0])), ("fixed", rng.choice([None, 5_000_000])),
                                  ("motion_seconds", rng.choice([0.0, 15.0, 900.0])),
                                  ("other_bytes", rng.choice([0, 10 ** 9, 5 * 10 ** 9])),
                                  ("bigger", rng.choice([None, "DVD9"]))) if rng.random() < 0.5}
        E("plan_bitrate", [], items, rng.choice([4_700_000_000, 8_500_000_000, 1_000_000_000, 4_482_000_000]), kw)
        E("peak_bitrate", [], rng.choice([0, 192000, 448000, 1536000, 6144000, -5]))
        E("thread_args", [], rng.choice([["-i", "a", "-c", "x", "out"], ["out"], ["-i", "a", "-i", "b", "o"]]),
          rng.choice([0, None, 2, 4.7, "3", True]))
        E("color_args", [], _disc(rng))
        a = _audio(rng)
        E("stream_bits", [], rng.choice([a, {}, {"bits": 24}, {"sample_fmt": "s32"}, {"codec": "flac", "bits": 0}]))
        title = _title(rng)
        streams = [_audio(rng) for _ in range(rng.randrange(0, 3))]
        bits = rng.choice([16, 24, 20])
        E("lpcm_reduces", [], title, streams, bits)
        E("lpcm_plan", [], title, streams, rng.choice([True, False]))
        E("lpcm_dither", [], title, streams, bits)
        E("lpcm_filter", [], title, rng.choice([True, False]))
        E("copy_args", [], title)
        E("audio_args", [], rng.choice(["ac3", "lpcm", "mp2", "dts", "aac", "pcm_s24be", "x"]),
          rng.choice([192000, 448000, 0, "x"]), rng.choice([True, False]), rng.choice([2, 6, 1]),
          rng.choice([16, 24]))
        E("limiter", [], rng.choice([None, "ac3", "lpcm", "dts", "mp2"]))
        E("shift_filter", [], rng.choice([0, 120, -40, 2.5, -0.4, 10 ** 6, "x"]))
        E("loudnorm", [], rng.choice([-23.0, -16, -70.0, 0]),
          rng.choice([None, {"input_i": "-27.61", "input_tp": "-4.47", "input_lra": "18.06", "input_thresh": "-39.2",
                             "target_offset": "0.11"}, {"input_i": -20, "input_tp": 1, "input_lra": 0,
                                                       "input_thresh": -30, "target_offset": -0.5}]) if rng.random() < 0.9 else {})
        E("limited", [], title)
        E("clip_fades", [], _title(rng, clips=True))
        E("key_frame_list", [], rng.choice([[], [0.0], [1.5, 3.25, 10.0], [0.0004, 12345.6789]]))
        E("sound_filters", [], title, rng.choice(["none", "fail", None, {"input_i": "-27.61", "input_tp": "-4.47",
                                                                          "input_lra": "18.06", "input_thresh": "-39.2",
                                                                          "target_offset": "0.11"}]))
        E("title_streams", [], title, {"/m/a.mp4": _info(rng), "/m/snd.wav": rng.choice([_info(rng, False), "error"])})
    for k in range(60):
        files = dict(media) if rng.random() < 0.8 else {}
        E("measure_loudness", [rng.choice([{"err": _loud_err(rng)}, {"rc": 1, "err": "bad"}, {"missing": True}])],
          rng.choice([["-i", "{root}/m/a.mp4"], ["-i", "/m/none.mp4", "-i", "{root}/m/snd.wav"], []]),
          rng.choice(["", "[0:a:0]anull[a0]"]), rng.choice(["[0:a:0]", "[a0]"]), rng.choice([-23.0, -16]), files=files)
        E("longest_gop", [rng.choice([{"out": _gop_out(rng)}, {"out": _gop_out(rng), "rc": 1}, {"timeout": True}])],
          "/m/a.mp4", rng.choice([60, 5, 0.5]))
        E("audio_rates", [rng.choice([{"out": _rates_out(rng)}, {"out": _rates_out(rng)}, {"timeout": True},
                                      {"rc": 1, "out": _rates_out(rng)}])], "{root}/m/a.mp4",
          rng.choice([0, 1]), files=files)
    for k in range(120):
        title = _title(rng, clips=True)
        probes = {s: _info(rng, video=not s.endswith((".wav",))) for s in ("/m/a.mp4", "/m/b.mov", "/m/p.jpg", "/m/q.gif",
                                                                            "/m/snd.wav")}
        if rng.random() < 0.2:
            probes.pop("/m/b.mov")
        disc = _disc(rng)
        mode = rng.choice(["progressive", "interlaced", "pulldown", "ivtc"])
        loud = [{"err": _loud_err(rng)} for _ in range(3)]
        E("audio_graph", loud, title, probes, rng.choice([True, False]))
        E("clip_graph", loud, title, probes, disc, mode, rng.random() < 0.8, rng.random() < 0.8, rng.random() < 0.3)
        E("measure_clips", loud, dict(title, loudness=rng.choice([-23.0, -16, None])), probes, disc, mode)
        E("sound_only", [rng.choice([{"out": FILTERS}, {}])], _info(rng, video=False), _title(rng), disc)
        E("video_args", [rng.choice([{"out": FILTERS}, {}])], _title(rng), disc,
          rng.choice([4_000_000, 8_000_000, 2.5e6]), rng.choice(["/w/t1.mpg", "/w/x.m2v"]), mode)
    for k in range(90):
        w = _encode_world(rng, W)
        root = w["root"]
        args = [rng.choice([["-i", "/m/a.mp4", "-c:v", "mpeg2video", f"{root}/out/t.mpg"],
                            ["-i", "a b.mp4", "out.m2v"], ["-f", "lavfi", "-i", "anullsrc", f"{root}/x.ac3"]]),
                rng.choice([60.0, 0, None, 30.5]), f"{root}/logs/" + rng.choice(["a.log", "b c.log"]),
                rng.random() < 0.6, rng.choice([None, root, root, f"{root}/nope"]), rng.choice(["ffmpeg", "ffmpeg (title t1)"]),
                rng.choice([None, None, "copy", "upper", "fail"])]
        files = {"out": None} if rng.random() < 0.7 else {}
        if rng.random() < 0.3:
            files["config/settings.json"] = rng.choice(['{"encoder_threads": 2}', '{"encoder_threads": "x"}', "{}"])
        out.append(C("encode.run_ffmpeg", w, files, *args))
    for k in range(120):
        w = _encode_world(rng, W, 10)
        root = w["root"]
        clips = rng.random() < 0.35
        title = _title(rng, clips=clips)
        info = _info(rng, video=rng.random() < 0.9)
        probes = None
        if clips or rng.random() < 0.3:
            probes = {s: _info(rng) for s in ("/m/a.mp4", "/m/b.mov", "/m/p.jpg", "/m/q.gif", "/m/snd.wav")}
        args = [title, info, _disc(rng), rng.choice([4_000_000, 8_000_000, 6_500_000.0]), f"{root}/out/t1.mpg",
                f"{root}/work", rng.random() < 0.5, rng.random() < 0.5, probes, rng.choice([None, 300])]
        files = {"out": None, "work": None} if rng.random() < 0.8 else {"work": None}
        out.append(C("encode.encode_title", w, files, *args))
    # titles whose every run writes its output: they get through to the end
    for k in range(40):
        w = W([{"write": "VIDEO" * rng.choice([1, 400]), "out": rng.choice(["", "", _progress_out(rng)]),
                "err": rng.choice([LOUD, LOUD, _loud_err(rng)])} for _ in range(12)])
        root = w["root"]
        title = _title(rng, clips=rng.random() < 0.3)
        if rng.random() < 0.6:
            title["transcode"] = False      # (text written is not a program stream for the pulldown check)
        probes = {s: _info(rng) for s in ("/m/a.mp4", "/m/b.mov", "/m/p.jpg", "/m/q.gif", "/m/snd.wav")}
        args = [title, _info(rng, video=True), _disc(rng), rng.choice([4_000_000, 8_000_000]), f"{root}/out/t1.mpg",
                f"{root}/work", rng.random() < 0.5, rng.random() < 0.5, probes, rng.choice([None, 300])]
        out.append(C("encode.encode_title", w, {"out": None, "work": None}, *args))
    for k in range(50):
        w = _encode_world(rng, W, 3)
        root = w["root"]
        out.append(C("encode.extract_thumbnail", w, {"t": None}, rng.choice(["/m/a.mp4", "/m/p.jpg"]), _info(rng),
                     _disc(rng), rng.choice([0.0, 5.0, 100.0, -3.0]), rng.choice([[160, 90], [320, 180]]),
                     f"{root}/t/th.png", f"{root}/t/th.log",
                     rng.choice([None, {"fill": True, "pad_color": "0x102030", "tone_map": False}])))
    for c in out:
        _rooted(c)
    return out


def _rooted(case):
    """{root} in a case's arguments as its world's folder."""
    w = case["args"][0]
    if isinstance(w, dict) and "root" in w:
        case["args"] = json.loads(json.dumps(case["args"]).replace("{root}", w["root"]))


# -- silencechapters ---------------------------------------------------------------------------

def _silence_err(rng, n=4, duration=True):
    lines = ["Input #0, wav, from 'rec.wav':"]
    if duration:
        lines.append(f"  Duration: {rng.choice(['00:10:00.50', '01:02:03.25', 'N/A', '00:00:30.00'])}, start: 0")
    t = 0.0
    for _ in range(rng.randrange(0, n)):
        t += rng.choice([20.0, 61.5, 300.25, 1.0])
        lines.append(f"[silencedetect @ 0x1] silence_start: {rng.choice([t, -0.01, t])}")
        if rng.random() < 0.9:
            t += rng.choice([5.0, 6.5, 12.0])
            lines.append(f"[silencedetect @ 0x1] silence_end: {t} | silence_duration: 5")
    if rng.random() < 0.8:
        lines.append(f"size=N/A time={rng.choice(['00:10:00.50', '00:30:00.00', '01:00:00.12'])} bitrate=N/A speed=500x")
    if rng.random() < 0.05:
        lines.append("time=00:00:1.2.3 bitrate")
    return "\r\n".join(lines) if rng.random() < 0.2 else "\n".join(lines)


def _env_vals(rng, frames, peaks=()):
    vals = []
    for i in range(frames):
        for b in range(6):
            base = 0.5 if any(abs(i - p) < 8 for p in peaks) else 1e-4
            vals.append(round(base * (1 + (i * 7 + b * 3) % 5) / 3 + rng.choice([0.0, 1e-7, -1e-5]), 9))
    return vals


FONT = {"advances": {"A": 600, " ": 250, ".": 300, "0": 550, "1": 550}, "default": 600, "upem": 1000,
        "kern": {"AV": -80}}


def _names(rng):
    pool = ["Opening", "Act 1", "Act 2", "Finale", "第一幕", "שלום עולם", "Encore " * 30, "  spaced  ", "x",
            "A very long name that goes on " * 6, "", "😀 emoji", "Tab\tname", "Bows"]
    return [rng.choice(pool) for _ in range(rng.choice([1, 2, 3, 5, 12, 13, 25]))]


def _sc_fonts(rng):
    return rng.choice([{}, {"font": FONT}, {"font": FONT}, {"none": True}, {"missing": True}, {"bad": "😀"},
                       {"bad": "😀", "font": FONT}, {"font": None}])


THEMES = [None, {}, {"background_color": "#000000", "text_color": "#ffffff"},
          {"highlight_color": "#ff0000", "select_color": "#00ff00", "other": 1}]
OPTIONS = [None, {}, {"columns": 1}, {"per_page": 6, "label_format": "{n:02d}. {name}"}, {"label_format": "{x}"},
           {"columns": 3, "font_size": 20}, {"label_format": "{n:{n}{n}}"}, {"per_page": 0}, {"bogus": 1},
           {"label_format": "{name!r}"}, {"title_size": 30, "play_all": "Play"}, [], {"per_page": "6"}]


def _project(rng, title_id="t1", pages=0):
    data = {"disc": {"label": rng.choice(["MY_SHOW", "Show", None]), "font": rng.choice([None, "/f/x.ttf"]),
                     "standard": rng.choice(["NTSC", "PAL"]), "aspect": rng.choice(["16:9", "4:3"])},
            "titles": [{"id": title_id, "source": "rec.mp4", "chapters": ["0:00", "1:00"],
                        "chapter_names": ["a", "b"]}, {"id": "t2", "source": "b.mp4"}],
            "menus": [{"id": "main", "buttons": [{"id": "b1", "label": "Go", "action": f"play {title_id}"}]}]}
    if data["disc"]["label"] is None:
        del data["disc"]["label"]
    for p in range(pages):
        mid = "chapters" if p == 0 else f"chapters-{p + 1}"
        data["menus"].append({"id": mid, "background_color": "#101010", "text_color": "#eeeeee",
                              "buttons": [{"id": f"c{i}", "label": f"{i}. a", "action": f"play {title_id} chapter {i}"}
                                          for i in range(1, 4)]})
    if rng.random() < 0.2:
        data["theme"] = rng.choice(THEMES[2:])
    return data


def silencechapters_cases(rng, folder=None):
    W = _Worlds(folder, "silencechapters")
    out = []

    def S(name, answers, *args, files=None, fonts=None, **kw):
        w = W(answers, **kw)
        out.append(C(f"silencechapters.{name}", w, files or {}, fonts if fonts is not None else {}, *args))
        return w
    for k in range(80):
        S("silences", [rng.choice([{"err": _silence_err(rng)}, {"err": _silence_err(rng, 6, False)},
                                   {"rc": 1, "err": "bad"}, {"timeout": True}, {"err": ""}]),
                       rng.choice([{"out": "1\n"}, {"out": ""}, {"rc": 1}])],
          "/m/rec.wav", rng.choice([5.0, 0.5, 0, -1, 2]), rng.choice([-40.0, -35.5, -60]), rng.choice([0, 1]))
    for k in range(60):
        S("check_edge", [], rng.choice([1.0, 0, -1, "x", None, 2.5, float("nan"), True, 61]),
          rng.choice(["edge", "edge_start"]))
        S("edges", [], rng.choice([1.0, 0, 2]), rng.choice([None, 0.5, -1]), rng.choice([None, 3, "x"]))
        S("ends_said", [], rng.choice([1.0, 0.5, 2]), rng.choice([1.0, 3.0]))
        found = sorted(rng.sample([0.5, 10.0, 60.0, 120.5, 300.0, 599.5, 30.0], rng.randrange(0, 5)))
        S("act_starts", [], [[a, a + 5.0] for a in found], rng.choice([600.0, None, 121.0]),
          rng.choice([1.0, 0.0, 3.5]), rng.choice([1.0, 0.0, 2.0]), rng.choice([None, 0.5, 5.0]))
        S("clock", [], rng.choice([0, 59.5, 3600, 7199.6, 86400.4, -1.0, 0.5, 1.5]))
        S("clean", [], rng.choice([_names(rng), ["a", 3], ["x"] * 100, [], [" ", "b"], ["a\nb", "c"]]))
        S("sound_of", [], rng.choice([{}, {"source": "a.mp4"}, {"audio": {"tracks": [{"source": "s.wav"}]}},
                                      {"audio_tracks": [{"source": "s.wav", "stream": 2}]}, {"audio": None},
                                      {"audio": {"tracks": []}, "source": "v.mp4"}, {"source": 3}]))
        S("stream_of", [], rng.choice([{}, {"audio": {"tracks": [{"source": "s.wav", "stream": 1}]}},
                                       {"audio_tracks": [{"stream": "2"}]}, {"audio": {"tracks": [{"stream": -1}]}},
                                       {"audio": {"tracks": [{"stream": True}]}}]))
        names = clean = [n for n in _names(rng) if n.strip()] or ["a"]
        S("check_no_attack", [], rng.choice([[], [1], [2, 3], [0], [99], ["2"], [1, 1], None, "x", [True]]),
          clean, rng.choice([True, False]))
        S("page_ids", [], rng.choice(["chapters", "c", "x" * 99]), rng.choice([1, 2, 9, 0]))
        S("is_page", [], rng.choice(["chapters", "chapters-2", "chapters-10", "chapters-x", "chapters-1", "other",
                                     "chapters-02"]), "chapters", rng.choice([9, 1, 12]))
        S("menu_options", [], rng.choice(OPTIONS))
        S("grid", [], rng.choice([12, 6, 1, 24, 3]), rng.choice([2, 1, 3, 4]), rng.choice([1.0, 0.75, 1.2]))
        S("heading_of", [], rng.choice([{}, {"label": "MY_SHOW"}, {"label": "a_b_c"}, {"label": None}]))
        S("names_of", [], rng.choice([{"buttons": [{"action": "play t1 chapter 2"}]}, {"buttons": []},
                                      {"id": "chapters", "buttons": [{"action": "play t2"}]}, {}]),
          rng.choice(["t1", "t2"]))
        S("label_font", [], names, rng.choice(["SHOW", "日本"]), rng.choice([None, "/f/x.ttf"]), fonts=_sc_fonts(rng))
        S("check_names", [], _project(rng), _names(rng), rng.choice([None, "HEAD"]), fonts=_sc_fonts(rng))
        S("heading_kept", [], [{"texts": [{"text": "SHOW", "x": 10, "size": 30}]}, {"texts": []}],
          rng.choice(["SHOW", None, "Other"]), rng.choice([1.0, 0.5]), rng.choice(["text", "label"]))
    # envelopes, markers and the plan, with ffmpeg's answers
    for k in range(70):
        frames = rng.choice([0, 3, 40, 120])
        rec = {"out_f32": _env_vals(rng, frames, peaks=[10, 70])}
        S("envelope", [rng.choice([rec, {"rc": 1, "err": "x"}, {"timeout": True}]), {"out": "1\n"}],
          "/m/rec.wav", False, rng.choice([0, 1]), None)
        trim = rng.random() < 0.5
        S("envelope", [{"err": rng.choice(["max_volume: -12.5 dB", "max_volume: -70 dB", "", "max_volume: 1.2.3 dB"])}
                       if trim else {}, rng.choice([{"write": {"size": 44 + 32000 * 2}}, {"write": {"size": 30}}, {},
                                                    {"rc": 1, "err": "no"}]),
                       {"out_f32": _env_vals(rng, 30, peaks=[5])}, {"out": "1\n"}][0 if trim else 1:],
          "/m/jingle.wav", trim, 0, rng.choice([None, True]))
        S("correlate", [], [[rng.choice([-40.0, -10.0, -60.0]) for _ in range(6)] for _ in range(rng.choice([0, 10, 30]))],
          [[rng.choice([-40.0, -10.0]) for _ in range(6)] for _ in range(rng.choice([1, 5, 12]))], rng.choice([1, 3]))
        S("average", [], [[rng.choice([-40.0, -10.0, -60.0]) for _ in range(6)] for _ in range(rng.choice([0, 1, 7]))])
        S("marker_plays", [{"out_f32": _env_vals(rng, 200, peaks=[20, 120])}, {"err": "max_volume: -10.0 dB"},
                           {"write": {"size": 44 + 32000}}, {"out_f32": _env_vals(rng, 30, peaks=[3])}],
          "/m/rec.wav", "/m/jingle.wav", rng.choice([0.6, 0.2, 0.95]), 0, rng.choice([True, False]),
          rng.choice([None, "jingle.wav"]))
        S("cut_marker", [rng.choice([{"write": "RIFF"}, {"rc": 1, "err": "x"}, {}, {"timeout": True},
                                     {"write": {"size": 44 + 32000 * 8}}, {"write": {"size": 44 + 32000}}]),
                         rng.choice([{"out": "1\n"}, {"out": "1\n2\n"}, {"out": ""}, {"rc": 1}])],
          "/m/rec.wav", rng.choice([10.0, 0.0, 61.25]), rng.choice([8.0, 0.5, 0, 2.0, 1.0]), "{root}/marks", rng.choice([0, 2]),
          files={"marks": None} if rng.random() < 0.8 else {})
        S("check_sound", [rng.choice([{"out": "audio\n"}, {"out": ""}, {"rc": 1}, {"timeout": True}])],
          "/m/rec.wav", rng.choice([0, 1]))
    for k in range(120):
        names = _names(rng)
        if rng.random() < 0.6:
            names = [n for n in names if n.strip()] or ["One", "Two"]
        kw = {}
        for key, vals in (("seconds", [5.0, 2.0, 0]), ("noise", [-40.0, -50]), ("preroll", [1.0, 0.0, 2.5]),
                          ("edge", [1.0, 0.0, -1]), ("edge_start", [None, 0.5]), ("edge_end", [None, 4.0]),
                          ("no_attack", [(), [1], [2], ["x"]]), ("first_at_play", [False, True]),
                          ("stream", [0, 1])):
            if rng.random() < 0.3:
                kw[key] = rng.choice(vals)
                if isinstance(kw[key], tuple):
                    kw[key] = list(kw[key])
        answers = []
        if rng.random() < 0.4:
            kw["marker"] = "/m/jingle.wav"
            kw["marker_at"] = rng.choice(["start", "end", "middle"])
            kw["match"] = rng.choice([0.6, 0.3])
            answers += [{"out_f32": _env_vals(rng, 200, peaks=[20, 90, 160])},
                        {"err": "max_volume: -10.0 dB"}, {"write": {"size": 44 + 32000}},
                        {"out_f32": _env_vals(rng, 30, peaks=[3])}, {"out": "1\n"}]
        elif rng.random() < 0.3:
            kw["marker_from"] = rng.choice([10.0, 0.0, "x", -1])
            kw["marker_length"] = rng.choice([8.0, 2.0, 0])
            answers += [{"write": {"size": 44 + 32000 * 8}},
                        {"out_f32": _env_vals(rng, 300, peaks=[100, 200])}, {"err": "max_volume: -10.0 dB"},
                        {"write": {"size": 44 + 32000 * 8}}, {"out_f32": _env_vals(rng, 80, peaks=[3])},
                        {"out": "1\n"}]
        else:
            answers += [{"err": _silence_err(rng, rng.choice([len(names) + 1] * 2 + [2, 4, 13]))}, {"out": "1\n"}]
        S("plan", answers, "/m/rec.wav", names, kw, files={"m": None})
    # plans that fit: as many names as parts (silences said, or plays of the jingle)
    for k in range(40):
        n = rng.choice([1, 2, 3, 5])
        names = [f"Act {j + 1}" for j in range(n + 1)]
        if k % 2:
            err = ["  Duration: 00:20:00.00, start: 0"]
            for j in range(n):
                err += [f"[silencedetect @ 0x1] silence_start: {100.0 * (j + 1)}",
                        f"[silencedetect @ 0x1] silence_end: {100.0 * (j + 1) + 6.5} | silence_duration: 6.5"]
            S("plan", [{"err": "\n".join(err) + "\n"}, {"out": "1\n"}], "/m/rec.wav", names,
              {"preroll": rng.choice([1.0, 0.0])}, files={"m": None})
        else:
            names = names[:rng.choice([3, 4, 5])]
            S("plan", [{"out_f32": _env_vals(rng, 200, peaks=[20, 90, 160])}, {"err": "max_volume: -10.0 dB"},
                       {"write": {"size": 44 + 32000}}, {"out_f32": _env_vals(rng, 30, peaks=[3])}, {"out": "1\n"}],
              "/m/rec.wav", names, {"marker": "/m/jingle.wav", "match": rng.choice([0.6, 0.3]),
                                    "marker_at": rng.choice(["start", "end"])}, files={"m": None})
    # the menu of names, and writing a plan into the project
    for k in range(160):
        names = [n for n in _names(rng) if n.strip()] or ["One"]
        S("menu", [], rng.choice(["chapters", "names", "c" * 98]), rng.choice(["t1", "t 2"]), names,
          rng.choice(["SHOW", "SHOW", "SHOW", None, "日本語の見出し"]), rng.choice([480, 576]), rng.choice(["16:9", "4:3"]),
          rng.choice([None, FONT]), rng.choice(OPTIONS), rng.choice(THEMES), rng.choice([1, 2, 0]))
        data = _project(rng, pages=rng.choice([0, 1, 2]))
        S("retheme_all", [], data, rng.choice(THEMES))
        S("retheme", [], {"background_color": "#111111", "text_color": "#eeeeee", "buttons": []},
          rng.choice(THEMES[1:]), rng.choice(THEMES), rng.choice([[], ["text_color"], ["background_color", "x"]]))
        S("relabel", [], data, "t1", rng.choice([1, 2, 3, 0, 9, "2"]), rng.choice(["a", "b", "Opening"]),
          rng.choice(["New name", "", "😀", "x" * 300]), fonts=_sc_fonts(rng))
        old = {"id": "chapters", "background": "/m/bg.png",
               "buttons": [{"id": "act1", "label": "1. a"}, {"id": "playall"},
                           {"id": "mine", "nav": rng.choice([{"up": "act1", "down": "gone"}, None, {"left": "act9"}])},
                           {"label": "no id"}][:rng.choice([1, 2, 3, 4])],
               "texts": rng.choice([[{"text": "SHOW", "x": 84, "y": 48, "size": 36}, {"text": "mine", "x": 300, "y": 400,
                                                                                    "size": 20},
                                     {"text": "2/3", "x": 600, "y": 56, "size": 20}, {"text": "c", "x": 60, "y": 40},
                                     {"text": "d", "x": 1, "y": 1, "size": 20, "color": "#fff"}], [], None])}
        if rng.random() < 0.2:
            old.pop("texts")
        new = {"buttons": [{"id": "act1", "label": "1. b"}, {"id": "act2", "label": "2"}],
               "texts": rng.choice([[{"text": "SHOW", "x": 84, "y": 48, "size": 36}],
                                    [{"text": "SHOW", "x": 84, "y": 58, "size": 36}], []])}
        S("added", [], old, new)
        buttons = [{"id": f"act{i}", "label": str(i)} for i in range(1, rng.choice([1, 3, 7, 12, 14]))]
        buttons += [{"id": b} for b in ("playall", "prev", "next") if rng.random() < 0.9]
        S("route", [], buttons, rng.choice([True, False]), rng.choice([2, 1, 3]), rng.choice([6, 3]))
        S("menu_id_for", [], data, rng.choice(["t1", "t2", "zz"]), rng.choice([1, 2, 9]))
        after = json.loads(json.dumps(data))
        after["titles"][0]["chapters"] = rng.choice([["0:00"], ["0:00", "2:00", "5:00"], []])
        if rng.random() < 0.5:
            after["menus"] = after["menus"][:1]
        S("effects", [], data, after, "t1", rng.choice([None, "chapters"]))
        result = {"chapters": rng.choice([[0.0, 61.5, 300.25], [0.0], [5.0, 10.0]]),
                  "names": rng.choice([["A", "B", "C"], ["Only"], ["x", "y"], []]), "duration": 600.0}
        if rng.random() < 0.3:
            result["head"] = True
        if rng.random() < 0.1:
            del result["names"]
        title = {"id": "t1", "source": "rec.mp4", "chapters": ["0:00"], "chapter_names": ["z"]}
        S("set_chapters", [], title, result)
        S("apply", [], data, rng.choice(["t1", "t2", "none"]), result, rng.choice([None, "chapters", "names"]),
          rng.choice([None, "HEAD"]), rng.choice(OPTIONS), rng.choice([True, False]), fonts=_sc_fonts(rng))
    for c in out:
        _rooted(c)
    return out
