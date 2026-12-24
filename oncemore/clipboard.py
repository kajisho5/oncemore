"""Copy and paste between projects (Edit > Copy / Paste; DECISIONS §205).

The app puts what is copied on the system clipboard as text, a JSON object
of its own type:

    {"type": "oncemore/clipboard", "version": 1, "from": "<project folder>",
     "kind": "menu" | "title" | "playlist" | "elements", "items": [...]}

`items` are menus, titles or playlists as the project file has them, or the
objects of a menu ({"kind": "button" | "text" | "shape" | "image", "it":
{...}}). A playlist comes with the titles it plays, in "titles" (DECISIONS
§210): they are pasted as titles are, and its items follow their new ids. The
app of the same project pastes them itself; another project's app sends the
payload here, and paste() brings it in the way Import from template does
(projecttemplates): the files they use are copied into this project's
media/ (a recording a title is made of is linked, never copied: Import >
Link, §200), ids this project has are renamed and the links inside follow,
and a link to something this project does not have becomes "stop".
"""

import copy
import os
import re

from . import projecttemplates, usertemplates, writes
from .errors import OncemoreError
from .project import PROJECT_FILENAME, is_image

TYPE = "oncemore/clipboard"
VERSION = 1
KINDS = ("menu", "title", "playlist", "elements")
# files a pasted object names: the menus' (usertemplates) and subtitle files
_FILE_RE = re.compile(usertemplates._FILE_RE.pattern[:-2] + r"|srt|vtt|ass|ssa|scc|sup|txt|m2v)$",
                      re.I)
_ID_RE = re.compile(r"[^A-Za-z0-9_-]+")


def read(payload):
    """The payload, checked (an OncemoreError says what is wrong with it)."""
    if not isinstance(payload, dict) or payload.get("type") != TYPE:
        raise OncemoreError("the clipboard has nothing oncemore can paste",
                            code="paste_nothing")
    if payload.get("version") != VERSION or payload.get("kind") not in KINDS or \
            not isinstance(payload.get("items"), list) or not payload["items"] or \
            not all(isinstance(x, dict) for x in payload["items"]) or \
            not isinstance(payload.get("from"), str) or \
            not isinstance(payload.get("titles", []), list) or \
            not all(isinstance(x, dict) for x in payload.get("titles", [])) or \
            (payload["kind"] == "playlist" and (
                not isinstance(payload.get("titles"), list) or
                not all(isinstance(x.get("items"), list) for x in payload["items"]))):
        raise OncemoreError("what the clipboard holds is from another version of oncemore",
                            code="paste_version")
    return payload


def _source_dir(payload):
    src = os.path.realpath(os.path.expanduser(payload["from"]))
    if not os.path.isfile(os.path.join(src, PROJECT_FILENAME)):
        raise OncemoreError(f"the project it was copied from is gone: {payload['from']}",
                            hint="Open that project and copy again.", code="paste_source_gone")
    return src


def _recordings(titles):
    """What the titles are made of that is linked, not copied: their
    recordings (video and sound; pictures and subtitle files are copied)."""
    rec = projecttemplates._recordings({"titles": titles})
    subs = set()
    for t in titles:
        subs.update(os.path.normpath(s.get("file")) for s in t.get("subtitles") or []
                    if isinstance(s.get("file"), str))
        cap = t.get("captions")
        cap = cap.get("file") if isinstance(cap, dict) else cap
        if isinstance(cap, str):
            subs.add(os.path.normpath(cap))
    return {r for r in rec if not is_image(r)} - subs


def _linker(src, project_dir, write, linked):
    """A function giving, for a recording's project path in the source, a
    link to its file in this project's media/ (the same link again where
    there is one)."""
    media = os.path.join(project_dir, "media")

    def link(s):
        if s in linked:
            return linked[s]
        full = os.path.realpath(os.path.join(src, s))
        stem, ext = os.path.splitext(os.path.basename(s))
        dest, n = writes.numbered(media, stem, ext), 2
        # (a link whose file has gone is replaced, as Import > Link does; §208)
        dead = lambda p: os.path.islink(p) and not os.path.exists(p)   # noqa: E731
        while os.path.lexists(dest) and os.path.realpath(dest) != full and not dead(dest):
            dest, n = writes.numbered(media, stem, ext, n), n + 1
        if write and dead(dest):
            os.remove(dest)
        if write and not os.path.lexists(dest):
            os.makedirs(media, exist_ok=True)
            try:
                os.symlink(full, dest)
            except OSError:
                linked[s] = full             # (no links here: the file where it is)
                return full
        linked[s] = "media/" + os.path.basename(dest)
        return linked[s]
    return link


def _free(want, taken, stem="item"):
    want = _ID_RE.sub("_", str(want or stem))[:projecttemplates.MAX_ID] or stem
    return projecttemplates._free_id(want, taken)


def paste(payload, data, project_dir, menu_id=None, page=None, write=True):
    """`payload` (read()) pasted into the project JSON `data` of the project
    in `project_dir`; `menu_id` (and `page`): the menu objects go to. Returns
    (the new project JSON, report). With write=False nothing is copied or
    linked (what Paste would do)."""
    payload = read(payload)
    if not isinstance(data, dict) or not isinstance(data.get("disc"), dict):
        raise ValueError("project must be a project object")
    src = _source_dir(payload)
    project_dir = os.path.realpath(project_dir)
    kind, items = payload["kind"], copy.deepcopy(payload["items"])
    playlists = None
    if kind == "playlist":
        # (the titles it plays are pasted as titles; the playlists after them)
        playlists, items = items, copy.deepcopy(payload.get("titles") or [])
    out = copy.deepcopy(data)
    report = {"kind": kind, "added": [], "renamed": {}, "files": [], "linked": [],
              "unlinked": []}
    same = src == project_dir
    never = _recordings(items if kind in ("title", "playlist") else [])
    placed, linked = {}, {}
    link = _linker(src, project_dir, write, linked)

    def source_of(s):
        if same or os.path.isabs(s) or not _FILE_RE.search(s):
            return None
        full = os.path.normpath(os.path.join(src, s))
        if not full.startswith(src + os.sep):
            return None                       # (only the source project's own files)
        return full

    copy_file = projecttemplates.placer(source_of, project_dir, write, placed)

    def place(s):
        full = source_of(s)
        if full and os.path.normpath(s) in never and os.path.isfile(full):
            return link(s)
        return copy_file(s)

    if kind == "menu":
        taken = projecttemplates.taken_menu_ids(out)
        renamed = {}
        for m in items:
            nid = _free(m.get("id"), taken, "menu")
            taken.add(nid)
            if nid != m.get("id"):
                renamed[m.get("id")] = nid
        added = []
        for m in items:
            m = usertemplates._walk(projecttemplates._relink(m, renamed), place)
            m["id"] = renamed.get(m.get("id"), m.get("id"))
            added.append(m)
        out["menus"] = list(out.get("menus") or []) + added
        ok = _checker(out, project_dir)
        for m in added:
            projecttemplates.fix_links(m.get("buttons") or [], ok)
            if not ok(m.get("end_action")):
                m.pop("end_action", None)
            report["added"].append(m["id"])
        report["renamed"] = renamed
    elif kind in ("title", "playlist"):
        tids = {t.get("id") for t in out.get("titles") or []}
        taken = projecttemplates.taken_menu_ids(out)
        added = []
        for t in items:
            old = t.get("id")
            nid = _free(old, tids, "t")
            tids.add(nid)
            if nid != old:
                report["renamed"][old] = nid
            t = usertemplates._walk(t, place)
            t["id"] = nid
            cm = t.get("auto_chapter_menu")
            if cm:
                cmd = cm if isinstance(cm, dict) else {}
                first = cmd.get("id") or f"chapters_{nid}"
                if first in taken:
                    # (its chapter menu's id is this project's already)
                    first = cmd["id"] = _free(first, taken, "chapters")
                    t["auto_chapter_menu"] = cmd
                taken.add(first)
                taken.update(projecttemplates.chapter_pages(first))
            added.append(t)
        out["titles"] = list(out.get("titles") or []) + added
        ok = _checker(out, project_dir)
        menus = {f"menu:{m}" for m in projecttemplates.taken_menu_ids(out)}
        for t in added:
            # (an end at a title pasted with it follows its new id; §210)
            if "end_action" in t:
                t["end_action"] = _follow(t["end_action"], report["renamed"])
            if not ok(t.get("end_action")):
                report["unlinked"].append({"title": t["id"], "key": "end_action",
                                           "value": t.pop("end_action")})
            if t.get("remote_menu") and f"menu:{t['remote_menu']}" not in menus:
                report["unlinked"].append({"title": t["id"], "key": "remote_menu",
                                           "value": t.pop("remote_menu")})
            cm = t.get("auto_chapter_menu")
            if isinstance(cm, dict) and not ok(cm.get("back")):
                report["unlinked"].append({"title": t["id"], "key": "auto_chapter_menu.back",
                                           "value": cm.pop("back")})
            projecttemplates.fix_links(t.get("buttons") or [], ok)
            report["added"].append(t["id"])
        if playlists is not None:
            report["titles"], report["added"] = report["added"], []
            _paste_playlists(out, playlists, report, project_dir)
    else:
        mm = next((m for m in out.get("menus") or [] if m.get("id") == menu_id), None)
        if mm is None:
            raise OncemoreError("open the menu to paste into first", code="paste_no_menu")
        ids = {b.get("id") for b in mm.get("buttons") or []}
        lists = {"button": "buttons", "text": "texts", "shape": "shapes", "image": "images"}
        for el in items:
            k, it = el.get("kind"), el.get("it")
            if k not in lists or not isinstance(it, dict):
                continue
            it = usertemplates._walk(it, place)
            if k == "button":
                old = it.get("id")
                it["id"] = _free(re.sub(r"\d+$", "", str(old or "")) or "button", ids, "button") \
                    if old in ids or not old else old
                ids.add(it["id"])
                if it["id"] != old:
                    report["renamed"][old] = it["id"]
                it.pop("nav", None)            # (the other menu's buttons are not here)
            if int(mm.get("pages") or 1) > 1 and page:
                it["page"] = int(page)
            else:
                it.pop("page", None)
            mm.setdefault(lists[k], []).append(it)
            report["added"].append({"kind": k, "i": len(mm[lists[k]]) - 1})
        ok = _checker(out, project_dir)
        projecttemplates.fix_links([mm["buttons"][a["i"]] for a in report["added"]
                                    if a["kind"] == "button"], ok)
    report["files"] = sorted(set(placed.values()))
    report["linked"] = sorted(set(linked.values()))
    return out, report


def _follow(action, renamed):
    """A title:/chapter: action naming a title pasted under a new id: the new id."""
    if not isinstance(action, str):
        return action
    parts = action.split(":")
    if parts[0] in ("title", "chapter") and len(parts) > 1 and parts[1] in renamed:
        parts[1] = renamed[parts[1]]
    return ":".join(parts)


def _paste_playlists(out, playlists, report, project_dir):
    """The playlists of a "playlist" paste, after the titles they play: new
    ids where this project has them, items following the titles' new ids
    (an item whose title did not come along is left out), an end that
    points at what this project lacks taken away."""
    renamed = report["renamed"]
    pids = {p.get("id") for p in out.get("playlists") or []}
    came = set(report["titles"])
    own = {}
    added = []
    for pl in playlists:
        old = pl.get("id")
        nid = _free(old, pids, "playlist")
        pids.add(nid)
        own[old] = nid
        items = []
        for it in pl.get("items") or []:
            tid, sep, rest = str(it).partition(":")
            tid = renamed.get(tid, tid)
            if tid in came:
                items.append(tid + sep + rest)
        if items:
            added.append(dict(pl, id=nid, items=items))
    report["playlists_renamed"] = {k: v for k, v in own.items() if k != v}
    out["playlists"] = list(out.get("playlists") or []) + added
    ok = _checker(out, project_dir)
    for pl in added:
        end = _follow(pl.get("end_action"), renamed)
        if isinstance(end, str) and end.startswith("playlist:") and end[9:] in own:
            end = "playlist:" + own[end[9:]]
        if end is not None:
            pl["end_action"] = end
        if not ok(pl.get("end_action")):
            report["unlinked"].append({"playlist": pl["id"], "key": "end_action",
                                       "value": pl.pop("end_action")})
        report["added"].append(pl["id"])


def _checker(out, project_dir):
    targets = usertemplates._targets(out) | projecttemplates._made_menus(out, project_dir)
    return lambda a: usertemplates._link_ok(a, targets)
