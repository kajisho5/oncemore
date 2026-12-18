"""The user's own encode presets (a title's Properties > Encode presets…):
a title's encode settings saved under a name, given to any title of any
project, and exported to a file or imported from one (DECISIONS §255).

A preset is one file in the user's preset library:

    <library>/<id>.json   {"oncemore_encode_preset": 1, "name": ..., "settings": {...}}

The same file is what Export writes and Import reads. `settings` holds only
the keys of a title that say how it is encoded (KEYS and AUDIO_KEYS below),
each as the project format has it; a key left out is the default.

The library is $ONCEMORE_ENCODE_PRESETS, or "encode-presets" next to the
template library (see usertemplates.library).
"""

import json
import os

from . import schemalite, usertemplates
from .project import load_schema, parse_bitrate

FORMAT = 1
# a title's encode settings (DECISIONS §255): its picture, and its sound but
# for what belongs to one recording (its language, delay and gain)
KEYS = ("video_bitrate", "scan", "fit", "tone_map")
AUDIO_KEYS = ("codec", "bitrate", "channels", "passthrough", "lpcm_bits", "dither", "loudness")


def library():
    return os.environ.get("ONCEMORE_ENCODE_PRESETS") or \
        os.path.join(os.path.dirname(usertemplates.library()), "encode-presets")


def _path(pid):
    if not usertemplates._ID_RE.match(pid or ""):
        raise ValueError(f"bad preset id {pid!r}")
    return os.path.join(library(), pid + ".json")


def settings_of(title):
    """The encode settings of a title (project JSON), as a preset keeps them."""
    if not isinstance(title, dict):
        raise ValueError("title must be an object")
    out = {k: title[k] for k in KEYS if title.get(k) is not None}
    audio = title.get("audio")
    if isinstance(audio, dict):
        a = {k: audio[k] for k in AUDIO_KEYS if audio.get(k) is not None}
        if a:
            out["audio"] = a
    return out


def check(settings):
    """`settings` checked against the project format (the keys a preset may
    hold, each value as a title takes it); returns them, or raises
    ValueError naming what is wrong."""
    if not isinstance(settings, dict):
        raise ValueError("settings must be an object")
    root = load_schema()
    props = root["$defs"]["title"]["properties"]
    wrong = [k for k in settings if k not in KEYS + ("audio",)]
    audio = settings.get("audio", {})
    if not isinstance(audio, dict):
        raise ValueError("settings.audio must be an object")
    wrong += [f"audio.{k}" for k in audio if k not in AUDIO_KEYS]
    if wrong:
        raise ValueError("not an encode setting: " + ", ".join(sorted(wrong)))
    issues = []
    for k in KEYS:
        if k in settings:
            issues += schemalite.validate(settings[k], props[k], root, (k,))
    for k, v in audio.items():
        issues += schemalite.validate(v, props["audio"]["properties"][k], root, ("audio", k))
    if "video_bitrate" in settings and not issues:
        if not 1_000_000 <= parse_bitrate(settings["video_bitrate"]) <= 8_000_000:
            issues.append(("video_bitrate", "must be between 1M and 8M"))
    if issues:
        raise ValueError("; ".join(f"{p}: {m}" for p, m in issues))
    return settings


def list_presets():
    root, out = library(), []
    if os.path.isdir(root):
        for fn in sorted(os.listdir(root)):
            pid, ext = os.path.splitext(fn)
            if ext != ".json" or not usertemplates._ID_RE.match(pid):
                continue
            try:
                with open(os.path.join(root, fn), encoding="utf-8") as f:
                    data = json.load(f)
                settings = check(data.get("settings") or {})
            except (OSError, ValueError, AttributeError):
                continue                 # (a damaged file is not offered)
            out.append({"id": pid, "name": data.get("name") or pid, "settings": settings})
    return out


def save(settings, name):
    """Keep `settings` (checked) as a new preset named `name`; returns its id."""
    settings = check(settings)
    name = (str(name or "").strip()[:80]) or "preset"
    root = library()
    os.makedirs(root, exist_ok=True)
    base = usertemplates._slug(name)
    pid, n = base, 1
    while os.path.exists(os.path.join(root, pid + ".json")):
        n += 1
        pid = f"{base}_{n}"
    with open(os.path.join(root, pid + ".json"), "w", encoding="utf-8") as f:
        json.dump(document(name, settings), f, indent=2, ensure_ascii=False)
    return pid


def document(name, settings):
    """A preset as its file has it (the library's, and the exported one)."""
    return {"oncemore_encode_preset": FORMAT, "name": name, "settings": settings}


def get(pid):
    try:
        with open(_path(pid), encoding="utf-8") as f:
            data = json.load(f)
    except OSError:
        raise FileNotFoundError(_path(pid))
    except ValueError:
        # (not JSON, or not UTF-8: said, not json's own message; §405)
        raise ValueError(f"the encode preset {pid} is damaged (it is not JSON)") from None
    if not isinstance(data, dict):
        raise ValueError(f"the encode preset {pid} is damaged (it holds no preset)")
    try:
        settings = check(data.get("settings") or {})
    except ValueError as e:
        raise ValueError(f"the encode preset {pid} is damaged ({e})") from None
    return {"id": pid, "name": data.get("name") or pid, "settings": settings}


def import_text(text):
    """A preset file's text (Import…) saved into the library; returns its id.
    A file that is not a preset is refused with ValueError."""
    try:
        data = json.loads(text)
    except ValueError:
        raise ValueError("not an encode preset file (it is not JSON)")
    if not isinstance(data, dict) or data.get("oncemore_encode_preset") != FORMAT:
        raise ValueError("not an encode preset file")
    return save(data.get("settings") or {}, data.get("name"))


def delete(pid):
    path = _path(pid)
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    os.remove(path)
