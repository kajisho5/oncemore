"""A title's generated chapter menu made ordinary menus (DECISIONS §368).

`auto_chapter_menu` lays its pages out when the project is read
(project._Builder.chapter_menus). Converting reads the project the same way
and writes each page it made as an ordinary entry of `menus[]`: its heading,
its picture buttons with their labels and the chapter each plays, BACK, PREV
and NEXT with their links and their left/right order, its colours, length,
background and music. Nothing is laid out a second time, so the menus look as
the generated ones did, and from then on each element can be moved or changed
like any other menu's. They no longer follow the chapters: a chapter added
later is not on them.

The pages keep the generated menus' ids (`chapters_<title>`, `<id>_2` ...),
so every link to them (a button's `menu:chapters`, a title's end action or
Menu key, a menu's `return_to`, a script, `menu:<id>:<button>`) still goes to
the same page; the title's `auto_chapter_menu` is taken away. Where a menu of
one's own changes a default (the disc's first play, a title's end action,
when the project had no menu before), the old value is written down, so the
disc plays as it did.

The thumbnails stay thumbnails of the chapter (`thumbnail` on a button), taken
when the disc is built, as the generated menu's were: no picture is made now.
"""

import copy
import json
import os

from .errors import OncemoreError
from .project import DEFAULT_BG, build_project, page_spec, read_json, resolve_project_path

MAX_MENU_ID = 100      # characters of a menu's own id (the schema's; DECISIONS §310)


def page_ids(base, project):
    """The ids of a chapter menu's pages as the project has them: <base>,
    <base>_2, ..."""
    ids, n = [], 1
    while True:
        mid = base if n == 1 else f"{base}_{n}"
        m = project.menu(mid)
        if m is None or not m.generated:
            return ids
        ids.append(mid)
        n += 1


def _menu_entry(m, spec, theme, disc_offset):
    """An ordinary menu (project JSON) drawing what the generated Menu `m`
    draws. `spec` is the title's chapter-menu settings with the disc's
    (paths and colours as written: a theme keeps applying where they say
    nothing)."""
    out = {"id": m.id}
    for k in ("background", "background_video", "audio"):
        if spec.get(k):
            out[k] = spec[k]
    # (a chapter menu's own default background, not an ordinary menu's black)
    if "background_color" in spec:
        out["background_color"] = spec["background_color"]
    elif "background_color" not in theme:
        out["background_color"] = DEFAULT_BG
    for k in ("duration", "highlight_color", "select_color", "normal_color", "text_color",
              "return_to"):
        if spec.get(k) is not None:
            out[k] = spec[k]
    if m.still:
        out["still"] = True
    if m.even_frames:
        out["even_frames"] = True
    texts = [{"text": t.text, "x": t.x, "y": t.y, "size": t.size}
             for t in m.texts if t.text.strip()]
    if texts:
        out["texts"] = texts
    buttons = []
    for b in m.buttons:
        e = {"id": b.id}
        if b.label:
            e["label"] = b.label
        e.update({"x": b.x, "y": b.y, "action": b.action, "size": b.size,
                  "highlight": b.highlight})
        if b.area is not None:
            # (the line under a chapter's picture, `selection: "line"`; §393)
            a = b.area
            e["highlight_area"] = {"x": a.x, "y": a.y, "w": a.w, "h": a.h}
            if a.form != "rectangle":
                e["highlight_area"]["form"] = a.form
            if not a.filled:
                e["highlight_area"]["filled"] = False
        if b.nav:
            e["nav"] = dict(b.nav)
        th = b.thumb
        if th is not None:
            pic = {"x": th.x, "y": th.y, "w": th.w, "h": th.h}
            if th.chapter is None:
                pic["time"] = round(th.time, 6)        # (a chapter's own poster frame)
            if th.offset != disc_offset:
                pic["offset"] = th.offset
            if th.animated:
                pic["animated"] = True
            if th.mask:
                pic["mask"] = th.mask
            e["thumbnail"] = pic
        buttons.append(e)
    out["buttons"] = buttons
    return out


def convert(data, title_id, path):
    """The project `data` (not changed) with title `title_id`'s chapter
    menu as ordinary menus. `path` is the project file (relative paths are
    read from its folder). Returns (new data, report): report has `menus`,
    the new menus' ids (the first page first), and `kept`, the defaults
    written down."""
    # (a project whose titles are not a list of objects, such as a title
    # given as a list, is refused by the project check, not AttributeError;
    # §411)
    titles = data.get("titles", []) if isinstance(data, dict) else None
    if not (isinstance(titles, list) and all(isinstance(t, dict) for t in titles)):
        build_project(copy.deepcopy(data), path, check_files=False)
        raise OncemoreError(f"{path}: its titles are not a list of titles")
    data = copy.deepcopy(data)
    ti = next((t for t in data.get("titles", []) if t.get("id") == title_id), None)
    if ti is None:
        raise OncemoreError(f"no title {title_id!r}",
                            hint="the titles: " + ", ".join(str(t.get("id", "?"))
                                                             for t in data.get("titles", [])),
                            code="no_title", params={"id": title_id})
    spec = ti.get("auto_chapter_menu")
    if not spec:
        raise OncemoreError(f"title {title_id!r} has no chapter menu (auto_chapter_menu)",
                            code="no_chapter_menu", params={"id": title_id})
    before = build_project(copy.deepcopy(data), path, check_files=False)
    disc = data.get("disc") or {}
    own = {} if spec is True else spec
    full = {**{k: v for k, v in (disc.get("chapter_menu") or {}).items()}, **own}
    base = own.get("id") or f"chapters_{title_id}"
    ids = page_ids(base, before)
    if not ids:
        raise OncemoreError(f"title {title_id!r}: its chapter menu made no page")
    # (a page named after a long title, chapters_<title id>_<page>, can be
    # linked to (§379), but an ordinary menu's id has at most 100 characters
    # (§310): said here, before the project is changed)
    long_ids = [mid for mid in ids if len(mid) > MAX_MENU_ID]
    if long_ids:
        raise OncemoreError(
            f"title {title_id!r}: its chapter menu's page {long_ids[0]!r} would be a menu "
            f"with an id of more than {MAX_MENU_ID} characters",
            hint="give the title a shorter id first (the links to its chapter menu follow it)",
            code="convert_id_long", params={"id": title_id, "menu": long_ids[0],
                                            "max": MAX_MENU_ID})
    theme = disc.get("theme") or {}
    entries = [_menu_entry(before.menu(mid), page_spec(full, p), theme, before.disc.thumbnail_offset)
               for p, mid in enumerate(ids)]
    had_menus = bool(data.get("menus"))
    del ti["auto_chapter_menu"]
    data.setdefault("menus", []).extend(entries)
    kept = []
    # (a menu of one's own where there was none: the disc would start with it,
    # and titles without an end action would go to it; §368)
    if not had_menus:
        if "first_play" not in disc or disc.get("first_play") is None:
            data["disc"]["first_play"] = before.disc.first_play
            kept.append("disc.first_play")
        for t, old in zip(data["titles"], before.titles):
            if "end_action" not in t:
                t["end_action"] = old.end_action
                kept.append(f"titles.{t['id']}.end_action")
    # (read back: what it made is a valid project; a ProjectError says why not)
    build_project(copy.deepcopy(data), path, check_files=False)
    return data, {"title": title_id, "menus": ids, "kept": kept}


def convert_file(project, title_id):
    """convert() on a project file or folder, written back once it is
    checked with its files (as `oncemore import-psd` writes). Returns the
    report."""
    path = resolve_project_path(project)
    data = read_json(path)
    new, report = convert(data, title_id, path)
    build_project(copy.deepcopy(new), path)        # (refuse to save a broken project)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(new, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)
    return dict(report, project=path)
