"""A DVD that is too full made into two discs (DECISIONS §305).

`split(path)` writes two new projects beside the project's folder,
`<folder>-disc1` and `<folder>-disc2`, and never changes the project itself.
The titles are cut where the halves are most even and each fits: at a title,
or, when no cut between titles fits, at a chapter of a title that can be
trimmed (`in` / `out`, §205). Each half keeps every menu of the project
(the chapter menus go with their titles); a link to what went to the other
disc (a button, an end action, the Menu key) opens a short notice menu of
its own instead: "Continued on Disc 2" on the first disc, "Continued from
Disc 1" on the second. What cannot be split safely is refused, saying why:
a Blu-ray project, navigation scripts, a playlist whose items would be on
both discs, a half the project check does not accept, or no cut that fits.

`plan(data, seconds, generated, fits)` is the part without files: the
candidate cuts in the order they are tried and the two halves of each.
"""

import copy
import os
import re

from . import writes
from .errors import OncemoreError, ProjectError
from .project import PROJECT_FILENAME, normalize_label, parse_action, parse_time

# what a check raises for a project that does not fit (encode.plan_bitrate)
FULL_CODES = ("not_fit", "not_fit_full", "estimate_too_big")
TEXTS = {"next": "Continued on Disc 2", "prev": "Continued from Disc 1", "back": "Back"}
EPS = 1e-6
# keys whose strings are never paths (the rest are rewritten only when they
# are a path the project reads: _paths)
NOT_PATHS = ("id", "name", "label", "text", "action", "override", "end_action", "first_play",
             "title_key", "remote_menu", "return_to", "back", "default_button", "items")


def refuse(reason, message, **params):
    raise OncemoreError(f"cannot split the project into two discs: {message}",
                        code=f"split_{reason}", params=params,
                        hint="Nothing was written; the project is as it was.")


# --------------------------------------------------------------------------
# the cut
# --------------------------------------------------------------------------

def _items_titles(pl):
    return [str(it).split(":", 1)[0] for it in pl.get("items") or []]


def _trimmable(t):
    """A title that can be cut at a chapter: one recording, nothing the
    trimming refuses (project._Builder.trimmed) and no buttons over its
    picture (their times would have to be split as well)."""
    audio = t.get("audio") or {}
    return ("source" in t and not any(k in t for k in ("clips", "slideshow", "audio_tracks",
                                                       "angles", "picture", "buttons"))
            and t.get("transcode") is not False and not audio.get("passthrough")
            and audio.get("codec") != "dts")


def _chapter_times(t):
    """The title's chapters as recording times, sorted."""
    out = []
    for c in t.get("chapters") or [0]:
        try:
            out.append(parse_time(c["time"] if isinstance(c, dict) else c))
        except (ValueError, KeyError, TypeError):
            return None
    return sorted(out)


def cuts(data, seconds):
    """The cuts to try, best first: between titles (most even halves first),
    then at a chapter of one title (the same way). A cut is ("title", k):
    titles[:k] on the first disc; or ("chapter", i, at): titles[i] cut at
    the recording time `at`, a chapter start. `seconds`: each title's length
    by id."""
    titles = data["titles"]
    total = sum(seconds[t["id"]] for t in titles)
    in_lists = [set(_items_titles(pl)) for pl in data.get("playlists") or []]
    ids = [t["id"] for t in titles]
    out, start = [], 0.0
    for k in range(1, len(titles)):
        first = set(ids[:k])
        if any(s & first and s - first for s in in_lists):
            continue                         # (a playlist would be on both discs)
        start = sum(seconds[i] for i in ids[:k])
        out.append((max(start, total - start), ("title", k)))
    by_title = sorted(out)
    out, before = [], 0.0
    listed = set().union(*in_lists) if in_lists else set()
    for i, t in enumerate(titles):
        before_ids, after_ids = set(ids[:i]), set(ids[i + 1:])
        apart = any(s & before_ids and s & after_ids for s in in_lists)
        times = _chapter_times(t) if _trimmable(t) and t["id"] not in listed and not apart \
            else None
        a = parse_time(t.get("in", 0)) if times is not None else 0.0
        b = parse_time(t["out"]) if times is not None and t.get("out") is not None else None
        for at in times or []:
            if at <= a + EPS or (b is not None and at >= b - EPS) or at - a >= seconds[t["id"]]:
                continue
            left = before + (at - a)
            out.append((max(left, total - left), ("chapter", i, at)))
        before += seconds[t["id"]]
    return [c for _, c in by_title] + [c for _, c in sorted(out)]


# --------------------------------------------------------------------------
# a half
# --------------------------------------------------------------------------

def _chapter_menu_base(t):
    spec = t.get("auto_chapter_menu")
    if not spec:
        return None
    return (spec.get("id") if isinstance(spec, dict) else None) or f"chapters_{t['id']}"


class _Half:
    """One disc of the two: `side` 1 or 2."""

    def __init__(self, data, side, cut, seconds, generated, texts, defaults):
        self.side = side
        self.notes = []
        self.notice_used = False
        self.whole = data["titles"]
        d = copy.deepcopy(data)
        self.d = d
        titles = d["titles"]
        self.cut_title = None              # (id, chapter number on the first disc that ends it)
        if cut[0] == "title":
            k = cut[1]
            keep = titles[:k] if side == 1 else titles[k:]
        else:
            _, i, at = cut
            t = titles[i]
            a = parse_time(t.get("in", 0))
            times = _chapter_times(t)
            # (the chapter number `at` has on the title as it plays: the
            # ones from `in` on, and the one added at `in` when none starts there)
            k = sum(1 for x in times if a - EPS <= x < at - EPS) + 1
            if not any(abs(x - a) <= EPS for x in times):
                k += 1
            part = dict(t)
            chapters = [c for c in t.get("chapters") or [0]
                        if (parse_time(c["time"] if isinstance(c, dict) else c) < at - EPS)
                        == (side == 1)]
            if side == 1:
                part["out"] = at
                if not chapters:
                    chapters = [a]
            else:
                part["in"] = at
            part["chapters"] = chapters
            self.cut_title = (t["id"], k)
            keep = titles[:i] + [part] if side == 1 else [part] + titles[i + 1:]
        d["titles"] = keep
        self.title_ids = {t["id"] for t in keep}
        lists = d.get("playlists") or []
        d["playlists"] = [pl for pl in lists if set(_items_titles(pl)) <= self.title_ids]
        if not d["playlists"]:
            d.pop("playlists", None)
        self.list_ids = {pl["id"] for pl in d.get("playlists") or []}
        self.user_menus = [m["id"] for m in d.get("menus") or []]
        self.menu_ids = set(self.user_menus)
        for t in keep:
            if t["id"] in generated and not (self.cut_title and t["id"] == self.cut_title[0]):
                self.menu_ids.update(generated[t["id"]])
            elif _chapter_menu_base(t):
                self.menu_ids.add(_chapter_menu_base(t))
        self.cut_bases = {}                # chapter menus of the cut title: any page -> page 1
        if self.cut_title:
            t = next(x for x in keep if x["id"] == self.cut_title[0])
            base = _chapter_menu_base(t)
            if base:
                for m in generated.get(t["id"], []) + [base]:
                    self.cut_bases[m] = base
        ids = set(self.user_menus) | {m for g in generated.values() for m in g}
        nid, n = "continued", 2
        while nid in ids:
            nid, n = f"continued_{n}", n + 1
        self.notice_id = nid
        self.texts = texts
        self.defaults = defaults
        self._links()

    # the links ----------------------------------------------------------
    def notice(self):
        self.notice_used = True
        return f"menu:{self.notice_id}"

    def is_notice(self, action):
        """Whether a fixed action opens the notice menu: its id exactly, not
        a menu of one's own whose id starts with it (DECISIONS §408)."""
        kind, target, _ = parse_action(action)
        return kind == "menu" and target == self.notice_id

    def named(self, action):
        """The name of the chapter or the title a button opened."""
        kind, target, n = parse_action(action)
        t = next((t for t in self.whole if t.get("id") == target), {}) if kind in ("title", "chapter") else {}
        c = (t.get("chapters") or [])[max(n - 1, 0):n] if kind == "chapter" else []
        name = c[0].get("name") if c and isinstance(c[0], dict) else None
        return name or t.get("name") or target or action

    def menu_id(self, mid):
        if mid is None:
            return None
        base = mid.split("~", 1)[0]
        if mid in self.cut_bases:
            return self.cut_bases[mid]
        if base in self.menu_ids or mid in self.menu_ids:
            return mid
        self.notice_used = True
        return self.notice_id

    def fix(self, action):
        """The action on this disc: as it is, or the notice when it goes to
        what is on the other disc."""
        if not action:
            return action
        kind, target, num = parse_action(action)
        if kind == "title":
            return action if target in self.title_ids else self.notice()
        if kind == "chapter":
            if target not in self.title_ids:
                return self.notice()
            if self.cut_title and target == self.cut_title[0]:
                k = self.cut_title[1]          # (chapters 1..k-1 on the first disc)
                if self.side == 1:
                    return action if num < k else self.notice()
                return f"chapter:{target}:{num - k + 1}" if num >= k else self.notice()
            return action
        if kind == "playlist":
            return action if target in self.list_ids else self.notice()
        if kind == "menu":
            mid = self.menu_id(target)
            if mid == self.notice_id:
                return self.notice()
            if mid != target:                  # (a page of the cut title's chapter menu)
                return f"menu:{mid}"
            return action
        return action

    def _links(self):
        d, dd = self.d, self.d["disc"]
        first = dd.get("first_play")
        fixed = self.fix(first) if first else None
        if fixed and self.is_notice(fixed):
            fixed = (f"menu:{self.user_menus[0]}" if self.user_menus
                     else f"title:{d['titles'][0]['id']}")
            self.notes.append(f"disc.first_play: {first} is on the other disc; this disc starts "
                              f"with {fixed}")
        if fixed:
            dd["first_play"] = fixed
        if dd.get("title_key"):
            key = self.fix(dd["title_key"])
            if self.is_notice(key):
                dd.pop("title_key")
            else:
                dd["title_key"] = key
        if dd.get("layer_break") and dd["layer_break"] != "auto":
            if dd["layer_break"].rpartition(":")[0] not in self.title_ids or self.cut_title:
                dd.pop("layer_break")
        for t in d["titles"]:
            # (an end action left out is the project's own default, written
            # out: the notice menu added to a disc must not become it)
            if self.cut_title and t["id"] == self.cut_title[0] and self.side == 1:
                t["end_action"] = self.notice()
            elif t.get("end_action"):
                t["end_action"] = self.fix(t["end_action"])
            if t.get("remote_menu"):
                t["remote_menu"] = self.menu_id(t["remote_menu"])
            for b in t.get("buttons") or []:
                b["action"] = self.fix(b["action"])
            spec = t.get("auto_chapter_menu")
            if spec:
                given = isinstance(spec, dict) and "back" in spec
                back = spec["back"] if given else self.defaults.get("back")
                if back and (given or self.fix(back) != back):
                    spec = {} if spec is True else spec
                    spec["back"] = self.fix(back)
                    t["auto_chapter_menu"] = spec
        for pl in d.get("playlists") or []:
            if pl.get("end_action"):
                pl["end_action"] = self.fix(pl["end_action"])
        for m in d.get("menus") or []:
            if m.get("end_action"):
                m["end_action"] = self.fix(m["end_action"])
            if m.get("return_to"):
                m["return_to"] = self.menu_id(m["return_to"])
            for b in m.get("buttons") or []:
                old = b["action"]
                b["action"] = self.fix(old)
                if b["action"] != old and self.is_notice(b["action"]):
                    gone = [k for k in ("thumbnail", "override", "audio", "subtitle") if k in b]
                    for k in gone:
                        b.pop(k)
                    if "thumbnail" in gone:
                        self.notes.append(f"menu {m['id']!r}, button {b['id']!r}: its picture of "
                                          f"{old} is left out (that is on the other disc)")
                        if not (b.get("label") or b.get("image") or b.get("highlight_image")):
                            b["label"] = self.named(old)      # (else nothing would show it; §517)
                elif b.get("override"):
                    b["override"] = self.fix(b["override"])
                if (b.get("thumbnail") or {}).get("time") is not None and self.cut_title and \
                        parse_action(b["action"])[1] == self.cut_title[0]:
                    b["thumbnail"].pop("time")     # (its time was into the whole recording)

    # the disc -----------------------------------------------------------
    def data(self):
        d, dd = self.d, self.d["disc"]
        label = str(dd.get("label") or "DISC").strip()
        dd["label"] = (label[:30] if label.isascii() else label[:29]).rstrip() + f"_{self.side}"
        if self.notice_used:
            if not self.user_menus:
                # (a disc without menus: the notice is not its first menu,
                # its first play and its titles' ends stay as they were)
                dd.setdefault("first_play", f"title:{d['titles'][0]['id']}")
            back = (dd["first_play"] if dd.get("first_play", "").startswith("menu:")
                    else f"menu:{self.user_menus[0]}" if self.user_menus else "stop")
            h = 576 if dd.get("standard") == "PAL" else 480
            theme = dd.get("theme") or {}
            notice = {"id": self.notice_id,
                      "background_color": theme.get("background_color", "#000000"),
                      "texts": [{"text": self.texts["next" if self.side == 1 else "prev"],
                                 "x": 72, "y": round(h * 0.38), "width": 576, "align": "center",
                                 "size": 40}],
                      "buttons": [{"id": "back", "label": self.texts["back"], "x": 320,
                                   "y": round(h * 0.62), "action": back}]}
            if back.startswith("menu:"):
                notice["return_to"] = parse_action(back)[1]
            d.setdefault("menus", []).append(notice)
        return d


def plan(data, seconds, generated, fits, texts=None, defaults=None):
    """The two halves of the first cut that fits: (cut, [data1, data2],
    notes). `generated`: {title id: its chapter menus' ids}; `fits(half
    data, side)`: True when that half fits on a disc (it may raise to
    refuse); `defaults`: {"back": a chapter menu's back when it gives
    none}. Raises OncemoreError (split_*) when no cut fits or there is
    nothing to cut."""
    texts = dict(TEXTS, **(texts or {}))
    defaults = defaults or {}
    fmt = (data.get("disc") or {}).get("format", "dvd")
    if fmt != "dvd":
        refuse("not_dvd", "splitting is for a DVD project; a Blu-ray holds five times as much")
    if data.get("scripts"):
        refuse("scripts", "the project has navigation scripts, which could jump to either disc")
    titles = data.get("titles") or []
    empty = [t["id"] for t in titles if not any(k in t for k in ("source", "clips", "slideshow"))]
    if empty:
        refuse("empty", f"title {empty[0]!r} has no recording yet", title=empty[0])
    options = cuts(data, seconds)
    if not options:
        refuse("no_cut", "there is no place to cut: one title that cannot be cut at a chapter, "
                         "or playlists that hold titles from both ends of the disc")
    for cut in options:
        halves = [_Half(data, side, cut, seconds, generated, texts, defaults) for side in (1, 2)]
        out = [h.data() for h in halves]
        if fits(out[0], 1) and fits(out[1], 2):
            return cut, out, [n for h in halves for n in h.notes]
    refuse("no_fit", "no cut leaves two halves that each fit on the disc")


# --------------------------------------------------------------------------
# files
# --------------------------------------------------------------------------

def _paths(data, path):
    """The relative paths the project reads (every file the project check
    looks at), as written."""
    from . import project as projectmod
    seen = set()

    class Recorder(projectmod._Builder):
        def file(self, where, rel, kind="file"):
            if isinstance(rel, str):
                seen.add(rel)
            return super().file(where, rel, kind)

    try:
        Recorder(data, path, os.path.dirname(os.path.abspath(path)), False).build()
    except Exception:                         # (the check proper says what is wrong)
        pass
    return {p for p in seen if p and not os.path.isabs(os.path.expanduser(p))}


def rebase(data, paths, old_base, new_base):
    """`data` with every path of `paths` made relative to `new_base`."""
    def walk(x, key=None):
        if isinstance(x, dict):
            return {k: walk(v, k) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v, key) for v in x]
        if isinstance(x, str) and key not in NOT_PATHS and x in paths:
            return os.path.relpath(os.path.normpath(os.path.join(old_base, x)), new_base)
        return x
    return walk(data)


def split(path, into=None, texts=None, force=False, reporter=None):
    """Split the project at `path` into two projects in `into` (default:
    beside its folder). Returns {"discs": [...], "cut": ..., "notes": [...]}.
    `force`: split a project that fits on one disc too."""
    from . import build
    from .project import build_project, read_json, resolve_project_path
    path = resolve_project_path(path)
    base = os.path.dirname(os.path.abspath(path))
    data = read_json(path)
    project = build_project(copy.deepcopy(data), path, check_files=True)
    if project.disc.format != "dvd":
        refuse("not_dvd", "splitting is for a DVD project; a Blu-ray holds five times as much")
    too_full = False
    try:
        _, whole = build.inspect(project, reporter, prepare=False)
        low = any(c.get("code") in ("low_rate", "low_rate_bigger")
                  for c in (whole.get("warning_codes") or {}).values())
    except ProjectError as e:
        if e.code not in FULL_CODES:
            raise
        too_full, low = True, False
    if not (too_full or low or force):
        refuse("fits", "it fits on one disc with a good picture as it is "
                       "(--even-if-fits splits it all the same)")
    project = build_project(copy.deepcopy(data), path, check_files=True)
    infos, _ = build.inspect(project, prepare=False, capacity=float("inf"))
    seconds = {t.id: infos[t.id]["duration"] for t in project.titles}
    generated = {}
    for t in data["titles"]:
        b = _chapter_menu_base(t)
        if b:
            generated[t["id"]] = [m.id for m in project.menus if m.generated and
                                  (m.id == b or re.fullmatch(re.escape(b) + r"_\d+", m.id))]
    first = project.disc.first_play
    defaults = {"back": first if first.startswith("menu:") else
                f"menu:{project.menus[0].id}" if project.menus else None}
    ends = {t.id: t.end_action for t in project.titles}
    into = os.path.abspath(into or os.path.dirname(base))
    name = os.path.basename(base)
    folders = [os.path.join(into, f"{name}-disc{n}") for n in (1, 2)]
    for f in folders:
        if os.path.exists(f):
            refuse("exists", f"{f} already exists (move or rename it first)", folder=f)
    paths = _paths(copy.deepcopy(data), path)
    # (an end action left out is written as it plays now: the notice menu
    # added to a disc must not become a title's default end)
    for t in data["titles"]:
        t.setdefault("end_action", ends[t["id"]])
    checked = {}

    def fits(half, side):
        target = os.path.join(folders[side - 1], PROJECT_FILENAME)
        half = rebase(half, paths, base, folders[side - 1])
        try:
            p = build_project(copy.deepcopy(half), target, check_files=True)
            _, plan_ = build.inspect(p, prepare=False)
        except ProjectError as e:
            if e.code in FULL_CODES:
                return False
            issue = (e.issues or [{}])[0]
            where = f"{issue.get('path')}: {issue.get('message')}" if issue else e.message
            refuse("invalid", f"disc {side} would not pass the project check ({where})",
                   side=side, detail=where)
        checked[side] = (half, plan_)
        return True

    cut, _, notes = plan(data, seconds, generated, fits, texts=texts, defaults=defaults)
    discs = []
    for side, folder in ((1, folders[0]), (2, folders[1])):
        half, plan_ = checked[side]
        os.makedirs(folder)
        target = os.path.join(folder, PROJECT_FILENAME)
        writes.put(target, half)
        discs.append({"project": target, "folder": folder, "label": half["disc"]["label"],
                      "titles": [t["id"] for t in half["titles"]],
                      "seconds": round(sum(seconds.get(t["id"], 0) for t in half["titles"])
                                       if cut[0] == "title" else plan_["total_seconds"], 3),
                      "estimated_bytes": plan_["estimated_bytes"],
                      "capacity_bytes": plan_["capacity"], "video_bps": plan_["video_bps"]})
    where = ({"kind": "title", "after": data["titles"][cut[1] - 1]["id"]} if cut[0] == "title"
             else {"kind": "chapter", "title": data["titles"][cut[1]]["id"], "at": cut[2]})
    return {"discs": discs, "cut": where, "notes": notes, "was_too_full": too_full,
            "label": normalize_label(str(data["disc"].get("label") or ""))}
