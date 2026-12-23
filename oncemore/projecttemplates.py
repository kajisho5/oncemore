"""Projects saved as templates (File > Save project as template, DECISIONS §184).

A project template is a project's structure without its recordings: the
disc settings, the menus with copies of the files they use, and the titles
as slots (their settings, no source, clips, slides, chapters or subtitles).
A new project made from it gets the slots empty; validation names each one
until its recording is added. It lives next to the menu templates:

    <library>/projects/<id>/manifest.json         name, created, version, slots, files
    <library>/projects/<id>/project.oncemore.json  the structure (project paths)
    <library>/projects/<id>/assets/<project path>  the files it uses

The menus of names a list of names made (silencechapters.names_of) are
left out, and the links to them go to their default. Parts of a template
can also be brought into an open project (import_parts).
"""

import copy
import datetime
import json
import os
import re
import shutil

from . import __version__, silencechapters, usertemplates
from .errors import OncemoreError
from .project import BD_CHAPTERS, PROJECT_FILENAME, is_image

FOLDER = "projects"
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}\Z")        # (\Z, not $: §405)
# what a title keeps: everything but what comes from its recording
_TITLE_DROP = ("source", "clips", "slideshow", "chapters", "subtitles", "captions", "angles")
# what the disc loses: the files and the chapter that belong to one year's recording
_DISC_DROP = ("rom_files", "layer_break")
# Import from template: the disc settings and the title settings it brings
# (with the sound and the chapter menus' look of every title, and a title's
# web quality, as the project keeps them since §338; §381)
DISC_KEYS = ("first_play", "title_key", "theme", "font", "thumbnail_offset", "subtitle_style",
             "subtitles_off", "audio", "chapter_menu")
TITLE_KEYS = ("end_action", "remote_menu", "auto_chapter_menu", "prohibit", "web_quality")


def library():
    return os.path.join(usertemplates.library(), FOLDER)


def _folder(tid):
    if not isinstance(tid, str) or not _ID_RE.match(tid):
        raise ValueError(f"bad template id {tid!r}")
    return os.path.join(library(), tid)


def _read(path, what):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except OSError:
        raise FileNotFoundError(path)
    except ValueError:
        raise OncemoreError(f"project template {what!r} is damaged")


def _manifest(tid):
    return _read(os.path.join(_folder(tid), "manifest.json"), tid)


def _project(tid):
    return _read(os.path.join(_folder(tid), PROJECT_FILENAME), tid)


def _made_for(tid):
    """What the template's disc is: the start screen shows it when the template is chosen (§510)."""
    try:
        disc = _project(tid)["disc"]
    except (OSError, OncemoreError, KeyError, TypeError):
        disc = None
    said = lambda k, other, usual: other if isinstance(disc, dict) and disc.get(k) == other else usual  # noqa: E731
    return {"format": said("format", "bluray", "dvd"), "standard": said("standard", "PAL", "NTSC"),
            "aspect": said("aspect", "4:3", "16:9")}


def list_templates():
    root = library()
    out = []
    if os.path.isdir(root):
        for tid in sorted(os.listdir(root)):
            if not _ID_RE.match(tid):
                continue
            try:
                m = _manifest(tid)
            except (OSError, OncemoreError):
                continue
            out.append({"id": tid, "name": m.get("name") or tid, "created": m.get("created"),
                        "oncemore": m.get("oncemore"), "titles": m.get("titles") or [],
                        "menus": m.get("menus") or [], **_made_for(tid)})
    return out


# -- the structure ---------------------------------------------------------------
def _names_menus(data):
    from .silencechapters import names_of
    ids = [t.get("id") for t in data.get("titles") or []]
    return {m.get("id") for m in data.get("menus") or [] if any(names_of(m, i) for i in ids)}


def _menu_of(action):
    """The menu a link goes to (menu:<id> or menu:<id>:<button>), else None."""
    if isinstance(action, str) and action.startswith("menu:"):
        return action.split(":")[1]
    return None


def structure(data):
    """The project JSON `data` as a template keeps it (a new dict): titles as
    slots, menus of names left out and the links to them set to their
    default (a button: stop, as a menu template's missing links; an end
    action, a first play, a title's Menu key: unset, so the project's own
    default applies)."""
    d = copy.deepcopy(data)
    gone = _names_menus(d)
    dead = lambda a: _menu_of(a) in gone           # noqa: E731
    d["menus"] = [m for m in d.get("menus") or [] if m.get("id") not in gone]
    disc = d.setdefault("disc", {})
    for k in _DISC_DROP:
        disc.pop(k, None)
    for k in ("first_play", "title_key"):
        if dead(disc.get(k)):
            disc.pop(k)

    def buttons(items):
        for b in items or []:
            if dead(b.get("action")):
                b["action"] = "stop"
                b.pop("override", None)
                b.pop("transition", None)
            if dead(b.get("override")):
                b.pop("override")
    for t in d.get("titles") or []:
        for k in _TITLE_DROP:
            t.pop(k, None)
        tracks = [a for a in t.get("audio_tracks") or [] if not a.get("source")]
        if tracks:
            t["audio_tracks"] = tracks
        else:
            t.pop("audio_tracks", None)
        if dead(t.get("end_action")):
            t.pop("end_action")
        if t.get("remote_menu") in gone:
            t.pop("remote_menu")
        buttons(t.get("buttons"))
    for m in d["menus"]:
        buttons(m.get("buttons"))
        if dead(m.get("end_action")):
            m.pop("end_action")
    for pl in d.get("playlists") or []:
        if dead(pl.get("end_action")):
            pl.pop("end_action")
    if gone and d.get("scripts"):
        # (a script that goes to a menu of names goes to the first menu instead)
        alt = "|".join(re.escape(g) for g in sorted(gone, key=len, reverse=True))
        to = f"menu:{d['menus'][0]['id']}" if d["menus"] else "stop"
        pat = re.compile(rf"menu:(?:{alt})(?![A-Za-z0-9_-])(?::[A-Za-z0-9_-]+)?")
        d["scripts"] = {k: pat.sub(to, v) if isinstance(v, str) else v
                        for k, v in d["scripts"].items()}
    return d


def _recordings(data):
    """The project paths of what a title is made of (never copied)."""
    out = set()
    for t in data.get("titles") or []:
        for k in ("source", "captions"):
            v = t.get(k)
            out.add(v.get("file") if isinstance(v, dict) else v)
        out.update(c.get("source") for c in t.get("clips") or [])
        out.update(s.get("image") for s in (t.get("slideshow") or {}).get("slides") or [])
        out.update(a.get("source") for a in t.get("audio_tracks") or [])
        out.update(s.get("file") for s in t.get("subtitles") or [])
        out.update(t.get("angles") or [])
    return {os.path.normpath(x) for x in out if isinstance(x, str)}


def _slug(name):
    s = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40]
    return s or "project"


def save(data, name, project_dir):
    """Save the project JSON `data` (of the project in `project_dir`) as a
    project template named `name`; returns its id."""
    if not isinstance(data, dict) or not isinstance(data.get("disc"), dict):
        raise ValueError("project must be a project object")
    name = (name if isinstance(name, str) else "").strip()[:80] or \
        str(data["disc"].get("label") or "project")
    keep = structure(data)
    never = _recordings(data)
    root = library()
    os.makedirs(root, exist_ok=True)
    base, n = _slug(name), 1
    tid = base
    while os.path.exists(os.path.join(root, tid)):
        n += 1
        tid = f"{base}_{n}"
    folder = os.path.join(root, tid)
    os.makedirs(os.path.join(folder, "assets"))
    project_dir = os.path.realpath(project_dir)
    files = {}

    def place(s):
        if not usertemplates._FILE_RE.search(s):
            return s
        if s in files:
            return files[s]
        full = os.path.realpath(os.path.join(project_dir, os.path.expanduser(s)))
        if not os.path.isfile(full):
            return s                        # not a file: left as written
        if full.startswith(project_dir + os.sep):
            rel = os.path.relpath(full, project_dir).replace(os.sep, "/")
        else:
            # a file outside the project (a system font, say): carried as
            # media/<name>, so the template builds where it is gone
            stem, ext = os.path.splitext(os.path.basename(full))
            rel, k = f"media/{stem}{ext}", 1
            while rel in files.values() or os.path.exists(os.path.join(project_dir, *rel.split("/"))):
                k += 1
                rel = f"media/{stem}_{k}{ext}"
        if (os.path.normpath(rel) in never or os.path.normpath(s) in never) and not is_image(rel):
            # a recording: never in a template (a picture a title also shows,
            # as a slide or a still clip, is small and the menu's own: kept, §191)
            return s
        dst = os.path.join(folder, "assets", *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.exists(dst):
            shutil.copy2(full, dst)
        files[s] = rel
        return rel

    keep = usertemplates._walk(keep, place)
    manifest = {"name": name,
                "created": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                "oncemore": __version__,
                "titles": [{"id": t["id"], "name": t.get("name") or t["id"]}
                           for t in keep.get("titles") or []],
                "menus": [m["id"] for m in keep.get("menus") or []],
                "files": sorted(set(files.values()))}
    with open(os.path.join(folder, PROJECT_FILENAME), "w", encoding="utf-8") as f:
        json.dump(keep, f, indent=2, ensure_ascii=False)
        f.write("\n")
    with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return tid


def rename(tid, name):
    name = (name if isinstance(name, str) else "").strip()[:80]
    if not name:
        raise ValueError("give the template a name")
    m = _manifest(tid)
    m["name"] = name
    path = os.path.join(_folder(tid), "manifest.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(path + ".tmp", path)


def delete(tid):
    folder = _folder(tid)
    if not os.path.isdir(folder):
        raise FileNotFoundError(folder)
    shutil.rmtree(folder)


def _asset(tid, rel):
    """The stored copy of project path `rel` (a path the manifest lists)."""
    parts = rel.split("/")
    if not rel or os.path.isabs(rel) or ".." in parts or "\\" in rel:
        raise OncemoreError(f"project template {tid!r} names a file outside it: {rel}")
    return os.path.join(_folder(tid), "assets", *parts)


def slots(data):
    """The ids of the titles with nothing to build from yet."""
    return [t["id"] for t in data.get("titles") or []
            if not any(k in t for k in ("source", "slideshow", "clips"))]


def new(tid, folder, force=False):
    """A new project in `folder` from template `tid`: its files copied in,
    its titles empty slots. Returns {project, slots, files}."""
    data, man = _project(tid), _manifest(tid)
    path = os.path.join(folder, PROJECT_FILENAME)
    if os.path.exists(path) and not force:
        raise OncemoreError(f"{folder} already has a project",
                            hint="Choose an empty folder for the new project.")
    os.makedirs(os.path.join(folder, "media"), exist_ok=True)
    root = os.path.realpath(folder)
    copied = []
    for rel in man.get("files") or []:
        src = _asset(tid, rel)
        dst = os.path.join(root, *rel.split("/"))
        if not os.path.isfile(src):
            continue
        if os.path.exists(dst):
            if not usertemplates._same(src, dst):
                raise OncemoreError(f"{rel} is already in {folder} and is another file",
                                    hint="Choose an empty folder for the new project.")
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        copied.append(rel)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(path + ".tmp", path)
    return {"project": path, "slots": slots(data), "files": copied}


# -- Import from template: parts of it into an open project ------------------------
def _free_id(want, taken):
    """`want`, or <want>-2, -3 ... where the project has it: cut to keep
    within an id's 100 characters (DECISIONS §310, §381)."""
    if want not in taken:
        return want
    n = 2
    while True:
        cand = f"{want[:MAX_ID - len(str(n)) - 1]}-{n}"
        if cand not in taken:
            return cand
        n += 1


def _relink(value, renamed):
    """menu:<old>(:<button>) to menu:<new> in every string of a JSON value."""
    if not renamed:
        return value
    alt = "|".join(re.escape(g) for g in sorted(renamed, key=len, reverse=True))
    pat = re.compile(rf"(?<![A-Za-z0-9_-])menu:({alt})(?![A-Za-z0-9_-])")
    return usertemplates._walk(value, lambda s: pat.sub(lambda m: "menu:" + renamed[m.group(1)], s))


def _made_menus(data, project_dir):
    """menu:<id> of every menu the project JSON `data` has once it is read,
    the ones it makes itself (chapter menus and their pages, the pages of a
    menu with pages) as well: an empty set when it cannot be read."""
    from .project import _Builder
    try:
        b = _Builder(copy.deepcopy(data), os.path.join(project_dir, PROJECT_FILENAME),
                     project_dir, False, True)
        return {f"menu:{m.id}" for m in b.build().menus}
    except Exception:
        return set()


MAX_ID = 100              # characters of an id (the schema's; DECISIONS §310)
MAX_PAGES = BD_CHAPTERS   # pages of a chapter menu: a Blu-ray's 999 chapters, one a page


def chapter_pages(first):
    """The ids of the later pages a chapter menu `first` could ever have."""
    return {f"{first}_{n}" for n in range(2, MAX_PAGES + 1)}


def taken_menu_ids(data):
    """The menu ids the project JSON `data` has or makes: its menus and every
    page a chapter menu of its titles could have."""
    taken = {m.get("id") for m in data.get("menus") or []}
    for t in data.get("titles") or []:
        cm = t.get("auto_chapter_menu")
        if cm:
            first = (cm.get("id") if isinstance(cm, dict) else None) or f"chapters_{t['id']}"
            taken.add(first)
            # (its later pages are <id>_2, <id>_3 ...: as many as it could ever have,
            # a Blu-ray's 999 chapters one a page; §191, §381)
            taken.update(chapter_pages(first))
    return taken


def placer(source_of, project_dir, write, placed):
    """A function giving, for a string of the JSON brought in, the project
    path of its file in the project's media/: `source_of(s)` is the file to
    copy (None: not a file, the string is kept). Another file of that name
    there already: <name>_2 ..., as a menu template's; the same file: used
    as it is. `placed` collects {string: project path}."""
    def place(s):
        if s in placed:
            return placed[s]
        src = source_of(s)
        if not src or not os.path.isfile(src):
            return s
        media = os.path.join(project_dir, "media")
        stem, ext = os.path.splitext(os.path.basename(s))
        dst, k = os.path.join(media, stem + ext), 1
        while os.path.exists(dst) and not usertemplates._same(src, dst) or \
                "media/" + os.path.basename(dst) in placed.values():
            k += 1
            dst = os.path.join(media, f"{stem}_{k}{ext}")
        if write and not os.path.exists(dst):
            os.makedirs(media, exist_ok=True)
            shutil.copy2(src, dst)
        placed[s] = "media/" + os.path.basename(dst)
        return placed[s]
    return place


def fix_links(buttons, ok):
    """Buttons whose link the project does not have stop instead (and lose
    what only a link has: its override, transition and thumbnail)."""
    for b in buttons:
        if not ok(b.get("action")):
            b["action"] = "stop"
            b.pop("override", None)
            b.pop("transition", None)
            b.pop("thumbnail", None)
        if not ok(b.get("override")):
            b.pop("override", None)


def import_parts(tid, data, project_dir, menus=True, disc=False, titles=False, write=True):
    """Parts of template `tid` brought into the project JSON `data` (a new
    dict is returned with what was done): its menus (with their files; an
    id the project has is renamed <id>-2 ..., and the links inside them
    follow), its disc settings (DISC_KEYS), and its titles' settings
    (TITLE_KEYS) on the project's titles of the same id. The project's
    media, chapters, menus of names and subtitles are never changed; a
    link the result does not have is not taken (a button's becomes stop).
    With write=False nothing is copied (what OK would do, to show first)."""
    if not isinstance(data, dict) or not isinstance(data.get("disc"), dict):
        raise ValueError("project must be a project object")
    tpl, man = _project(tid), _manifest(tid)
    out = copy.deepcopy(data)
    report = {"menus": [], "renamed": {}, "disc": [], "titles": [], "skipped": [], "files": []}
    project_dir = os.path.realpath(project_dir)
    stored = set(man.get("files") or [])
    placed = {}

    place = placer(lambda s: _asset(tid, s) if s in stored else None, project_dir, write, placed)
    # menu ids: the template's renamed where the project has them
    taken = taken_menu_ids(out)
    renamed = {}
    new_menus = []
    if menus:
        for m in tpl.get("menus") or []:
            nid = _free_id(m["id"], taken)
            taken.add(nid)
            if nid != m["id"]:
                renamed[m["id"]] = nid
            new_menus.append(m)
    # titles: settings onto the project's titles of the same id
    mine = {t.get("id"): t for t in out.get("titles") or []}
    pending_titles = []
    if titles:
        for tt in tpl.get("titles") or []:
            t = mine.get(tt.get("id"))
            if t is None:
                report["skipped"].append({"title": tt.get("id"), "why": "not in this project"})
                continue
            for k in TITLE_KEYS:
                if k == "remote_menu" and k in tt:          # (a menu's id, not a link)
                    pending_titles.append((t, k, renamed.get(tt[k], tt[k])))
                elif k in tt:
                    pending_titles.append((t, k, _relink(copy.deepcopy(tt[k]), renamed)))
    for t, k, v in pending_titles:
        if k == "auto_chapter_menu":
            t[k] = usertemplates._walk(v, place)
            if t["id"] not in report["titles"]:
                report["titles"].append(t["id"])
    # the menus, their links fixed to what the project (with them) has
    added = []
    for m in new_menus:
        m = usertemplates._walk(_relink(copy.deepcopy(m), renamed), place)
        m["id"] = renamed.get(m["id"], m["id"])
        added.append(m)
    out["menus"] = list(out.get("menus") or []) + added
    # (with the menus the result makes itself: the later pages of a chapter
    # menu, <id>_2 ..., as many as its chapters fill; DECISIONS §198)
    targets = usertemplates._targets(out) | _made_menus(out, project_dir)
    ok = lambda a: usertemplates._link_ok(a, targets)      # noqa: E731
    for m in added:
        fix_links(m.get("buttons") or [], ok)
        if not ok(m.get("end_action")):
            m.pop("end_action", None)
        report["menus"].append(m["id"])
    report["renamed"] = renamed
    for t, k, v in pending_titles:
        if k == "auto_chapter_menu":
            continue
        good = (f"menu:{v}" in targets if k == "remote_menu" else
                ok(v) if k == "end_action" else True)
        if good:
            t[k] = v
            if t["id"] not in report["titles"]:
                report["titles"].append(t["id"])
        else:
            report["skipped"].append({"title": t["id"], "key": k, "value": v,
                                      "why": "the project has no such link"})
    if disc:
        d = out["disc"]
        old_theme = copy.deepcopy(d.get("theme") or {})
        for k in DISC_KEYS:
            if k not in tpl.get("disc", {}):
                continue
            v = _relink(copy.deepcopy(tpl["disc"][k]), renamed)
            if k in ("first_play", "title_key") and not ok(v):
                report["skipped"].append({"disc": k, "value": v,
                                          "why": "the project has no such link"})
                continue
            d[k] = usertemplates._walk(v, place)
            report["disc"].append(k)
        if (d.get("theme") or {}) != old_theme:
            # (the pages of names made with the earlier theme's colours; §204)
            silencechapters.retheme_all(out, old_theme)
    report["files"] = sorted(set(placed.values()))
    return out, report
