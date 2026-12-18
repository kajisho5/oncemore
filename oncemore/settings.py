"""Settings of oncemore on this computer, not of a project: where the
media cache goes.

The media cache holds what oncemore makes to build fast and to show
things in the editor: encoded titles and menus, rendered slideshows,
joined clips, playback copies. It is in the project folder
(<project>/.oncemore-cache) unless a folder is chosen (Preferences, or
ONCEMORE_CACHE): then each project has its own folder in it, named after
the project folder (and a hash of its path, so two projects of the same
name do not share one). The encoded titles and menus in it are kept up to a
limit (cache_limit_gb, ONCEMORE_CACHE_LIMIT; 50 GB per project).
"""

import hashlib
import json
import math
import os
import functools
import re
import sys
import threading

CACHE_NAME = ".oncemore-cache"

# A change reads the file, changes its key and writes the file back; the app
# answers requests on threads, so two changes at once are made one after the
# other, or one of them would be lost (DECISIONS §395).
_LOCK = threading.RLock()


def _one_at_a_time(fn):
    @functools.wraps(fn)
    def change(*a, **k):
        with _LOCK:
            return fn(*a, **k)
    return change


def config_dir():
    """Where oncemore keeps what is not part of a project (the recent
    projects list, these settings): ONCEMORE_CONFIG, else the platform's
    place for it."""
    env = os.environ.get("ONCEMORE_CONFIG")
    if env:
        return env
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/oncemore")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "oncemore")


def _path():
    return os.path.join(config_dir(), "settings.json")


def load():
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


@_one_at_a_time
def save(data):
    os.makedirs(config_dir(), exist_ok=True)
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, _path())


def cache_folder():
    """The chosen media cache folder, or None (each project's own)."""
    return os.environ.get("ONCEMORE_CACHE") or load().get("cache_dir") or None


@_one_at_a_time
def set_cache_folder(path):
    """Choose the media cache folder (None: back in each project). It must
    be an absolute path; it is made if it is not there."""
    data = load()
    if not path:
        data.pop("cache_dir", None)
    else:
        path = os.path.expanduser(path)
        if not os.path.isabs(path):
            raise ValueError("the media cache folder must be an absolute path")
        os.makedirs(path, exist_ok=True)
        if not os.access(path, os.W_OK):
            raise ValueError(f"cannot write to {path}")
        data["cache_dir"] = path
    save(data)


# How much of a project's encode cache is kept (DECISIONS §198): past it, the
# entries used longest ago are removed when a job ends. In GB (10^9 bytes),
# 1 or more (no highest: §316).
CACHE_LIMIT_DEFAULT_GB = 50


def _limit_gb(v):
    """A limit in GB from a setting: a number from 1, or 0 for none.
    Anything else is None (not set)."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(v) or v < 0 or 0 < v < 1:
        return None
    return int(v) if v == int(v) else v


def cache_limit_env():
    """(the limit ONCEMORE_CACHE_LIMIT gives, in GB, or None; its text when
    that text is not a limit, else None). A value that is not one (a word,
    a negative number, under 1) is not used, and is said so: the app's
    field is then not held by it (DECISIONS §206)."""
    raw = os.environ.get("ONCEMORE_CACHE_LIMIT")
    if raw is None or not raw.strip():
        return None, None
    got = _limit_gb(raw)
    return (got, None) if got is not None else (None, raw)


def cache_limit_gb():
    """The encode cache's limit per project, in GB (0: no limit):
    ONCEMORE_CACHE_LIMIT, else Preferences, else 50."""
    for v in (cache_limit_env()[0], load().get("cache_limit_gb")):
        if v not in (None, ""):
            got = _limit_gb(v)
            if got is not None:
                return got
    return CACHE_LIMIT_DEFAULT_GB


def cache_limit_bytes():
    """The limit in bytes, or None for no limit."""
    gb = cache_limit_gb()
    return int(gb * 1e9) if gb else None


@_one_at_a_time
def set_cache_limit(gb):
    """Set the encode cache's limit per project in GB (0: no limit; None:
    back to the default)."""
    data = load()
    if gb is None:
        data.pop("cache_limit_gb", None)
    else:
        if isinstance(gb, bool) or _limit_gb(gb) is None:
            raise ValueError("the cache limit is a number of GB from 1, or 0 for none")
        data["cache_limit_gb"] = _limit_gb(gb)
    save(data)


# How a job's programs share the computer (DECISIONS §236): at most so many
# threads for ffmpeg's encoding (0: as many as it likes), and lower priority
# (niceness 10) for the programs a build or a transcode runs. A whole number
# from 0, with no highest: it is a limit, ffmpeg takes any (§316).


def encoder_threads():
    """ffmpeg's thread limit: ONCEMORE_THREADS, else Preferences, else 0 (none)."""
    for v in (os.environ.get("ONCEMORE_THREADS"), load().get("encoder_threads")):
        if v in (None, ""):
            continue
        try:
            n = int(v)
        except (TypeError, ValueError):
            continue
        if n >= 0:
            return n
    return 0


@_one_at_a_time
def set_encoder_threads(n):
    data = load()
    if n in (None, 0):
        data.pop("encoder_threads", None)
    else:
        if isinstance(n, bool) or not isinstance(n, int) or n < 1:
            raise ValueError("encoder threads is a whole number from 1, or 0 for no limit")
        data["encoder_threads"] = n
    save(data)


def low_priority():
    """Whether builds and transcodes run their programs at a lower priority."""
    return load().get("low_priority") is True


@_one_at_a_time
def set_low_priority(on):
    if not isinstance(on, bool):
        raise ValueError("low_priority must be true or false")
    data = load()
    if on:
        data["low_priority"] = True
    else:
        data.pop("low_priority", None)
    save(data)



# The check for updates when the app starts (DECISIONS §372): off until the
# person answers the app's one question (None: not answered yet), then their
# answer. ONCEMORE_UPDATE_AT_START=0 or 1 answers for them (the question is
# then not asked). When on, the app asks GitHub at most once a launch and
# once a day (update_last_check, the time of the last check at start); a
# version the person chose to skip is not offered again (update_skip).
UPDATE_EVERY = 24 * 3600


def update_at_start_env():
    """True or False when ONCEMORE_UPDATE_AT_START says so (1 or 0), else None."""
    raw = (os.environ.get("ONCEMORE_UPDATE_AT_START") or "").strip()
    return {"1": True, "0": False}.get(raw)


def update_at_start():
    """Whether the app checks for updates when it starts: True or False once
    answered, None before (and then it does not)."""
    env = update_at_start_env()
    if env is not None:
        return env
    v = load().get("update_at_start")
    return v if isinstance(v, bool) else None


@_one_at_a_time
def set_update_at_start(on):
    if not isinstance(on, bool):
        raise ValueError("update_at_start must be true or false")
    data = load()
    data["update_at_start"] = on
    save(data)


def update_last_check():
    v = load().get("update_last_check")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def update_check_due(now):
    """Whether a check at start may be made at `now` (seconds since the
    epoch): on, and none in the last 24 hours (a last check said to be
    later than now, a clock set back, does not hold it off for ever)."""
    if update_at_start() is not True:
        return False
    last = update_last_check()
    return last is None or not (0 <= now - last < UPDATE_EVERY)


@_one_at_a_time
def note_update_check(now):
    data = load()
    data["update_last_check"] = float(now)
    save(data)


def update_skipped():
    """The version the person chose to skip, or None."""
    v = load().get("update_skip")
    return v if isinstance(v, str) and re.fullmatch(r"\d+(\.\d+){0,2}", v) else None


@_one_at_a_time
def set_update_skipped(version):
    data = load()
    if version is None:
        data.pop("update_skip", None)
    else:
        if not isinstance(version, str) or not re.fullmatch(r"\d+(\.\d+){0,2}", version):
            raise ValueError("skip takes a version such as 1.7.0")
        data["update_skip"] = version
    save(data)

def cache_dir(base_dir):
    """The media cache of the project in `base_dir`."""
    root = cache_folder()
    if not root:
        return os.path.join(base_dir, CACHE_NAME)
    full = os.path.abspath(base_dir)
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(full)).strip("._") or "project"
    return os.path.join(root, f"{name[:40]}-{hashlib.sha256(full.encode('utf-8')).hexdigest()[:10]}")


# The app's own preferences (language, theme, brightness, skin, panel sizes):
# kept here as well as in the browser's storage, because the Mac app's page
# has a new address (port) each launch and a browser forgets per address
# (DECISIONS §187). Small and flat: a name and a plain value each.
PREFS_FILE = "prefs.json"
PREF_KEY_RE = re.compile(r"^[a-z][a-z0-9_.-]{0,39}$")
PREFS_MAX = 64
PREF_TEXT_MAX = 200


def _prefs_path():
    return os.path.join(config_dir(), PREFS_FILE)


def load_prefs():
    try:
        with open(_prefs_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and PREF_KEY_RE.match(k)
            and _pref_value_ok(v)}


def _pref_value_ok(v):
    if isinstance(v, bool) or v is None:
        return True
    if isinstance(v, (int, float)):
        return v == v and abs(v) < 1e9               # (not NaN, not huge)
    return isinstance(v, str) and len(v) <= PREF_TEXT_MAX


@_one_at_a_time
def update_prefs(changes):
    """Merge `changes` ({name: value}; a null value removes the name) into the
    preferences and return them all. Names are short lower-case words, values
    a string of at most 200 characters, a number or true/false."""
    if not isinstance(changes, dict):
        raise ValueError("preferences must be an object")
    prefs = load_prefs()
    for k, v in changes.items():
        if not isinstance(k, str) or not PREF_KEY_RE.match(k):
            raise ValueError(f"bad preference name: {str(k)[:40]!r}")
        if not _pref_value_ok(v):
            raise ValueError(f"bad value for preference {k!r}")
        if v is None:
            prefs.pop(k, None)
        else:
            prefs[k] = v
    if len(prefs) > PREFS_MAX:
        raise ValueError(f"at most {PREFS_MAX} preferences")
    os.makedirs(config_dir(), exist_ok=True)
    tmp = _prefs_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(prefs, f, indent=1, ensure_ascii=False, sort_keys=True)
    os.replace(tmp, _prefs_path())
    return prefs
