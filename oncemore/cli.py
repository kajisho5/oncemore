"""Command-line interface."""

import argparse
import json
import os
import shlex
import shutil
import sys
import tempfile

from . import __version__, build, burn, graph, later, presets, scaffold, scenes, settings, testdisc, tools, web, writes
from .errors import OncemoreError, ProjectError
from .project import PROJECT_FILENAME, load_project
from .report import Reporter
from .splitdisc import TEXTS as TEXTS_HELP


def _gib(n):
    return f"{n / 2**30:.2f} GiB"


def _size(n):
    return _gib(n) if n >= 2**30 else f"{n / 2**20:.1f} MiB"


def cmd_doctor(args, rep):
    from .menu import drawtext_probe

    info = tools.doctor()
    info["drawtext_render"] = drawtext_probe()
    ok = all(r["path"] for r in info["tools"] if r["required"]) and info["iso_tool"] is not None
    drawtext = next((r.get("drawtext") for r in info["tools"] if r["name"] == "ffmpeg"), None)
    ok = ok and bool(drawtext) and info["drawtext_render"]["ok"]
    if info["iso_tool"] and not info["iso_udf"]:
        ok = False
    lines = [f"oncemore {__version__}  python {info['python']}  {info['platform']}", ""]
    for r in info["tools"]:
        mark = "ok " if r["path"] else ("-- " if not r["required"] else "!! ")
        extra = ""
        if r["name"] == "ffmpeg" and r["path"]:
            extra = "  drawtext: " + ("yes" if r.get("drawtext") else "NO (menu text needs it)")
        where = r["path"] or ("not found" + ("" if r["required"] else " (optional)"))
        lines.append(f"  {mark}{r['name']:<12} {r['version'] or '':<14} {where}{extra}")
    lines.append("  (the ISO tools are optional: oncemore writes UDF + ISO 9660 images itself)")
    dr = info["drawtext_render"]
    lines.append("")
    lines.append("  drawtext test render: " + ("ok" if dr["ok"] else "FAILED - " + dr["detail"]))
    if dr.get("font"):
        lines.append(f"  default menu font: {dr['font']}")
    udf = "UDF + ISO 9660" if info["iso_udf"] else "ISO 9660 only - not playable as an image"
    lines.append(f"  ISO backend: {info['iso_tool'] or 'none'}" + (f" ({udf})" if info["iso_tool"] else ""))
    if not ok:
        lines.append("")
        lines.append(f"  Install missing tools with:  {tools.install_hint()}")
    rep.result({"ready": ok, **info}, "\n".join(lines))
    return 0 if ok else 3


def cmd_init(args, rep):
    res = scaffold.init(args.dir, standard=args.standard, aspect=args.aspect, force=args.force,
                        reporter=rep)
    rel = os.path.relpath(res["project"])
    if rel.startswith(".."):
        rel = res["project"]
    name = os.path.basename(os.path.abspath(args.dir)) or "disc"
    rep.result(res, f"Created {rel}\n\nNext:\n  oncemore iso {shlex.quote(rel)} -o {shlex.quote(name + '.iso')}")
    return 0


def cmd_new(args, rep):
    """A new project: empty, or from a built-in preset (DECISIONS §218)."""
    from . import presets
    if args.list_presets:
        items = presets.list_presets()
        rep.result({"presets": items},
                   "\n".join(f"{x['id']:<22} {x['name']['en']}\n{'':<22} {x['description']['en']}"
                             for x in items))
        return 0
    if not args.folder:
        raise OncemoreError("give the new project's folder",
                            hint="oncemore new <folder> [--preset NAME]; "
                                 "oncemore new --list-presets lists the presets.")
    if args.preset:
        res = presets.new(args.preset, args.folder, label=args.label, standard=args.standard,
                          aspect=args.aspect, force=args.force)
    else:
        path = os.path.join(args.folder, PROJECT_FILENAME)
        if os.path.exists(path) and not args.force:
            raise OncemoreError(f"{args.folder} already has a project",
                                hint="Choose an empty folder for the new project, or --force.")
        writes.folder(os.path.join(args.folder, "media"))
        os.makedirs(os.path.join(args.folder, "media"), exist_ok=True)
        disc = {"label": (args.label or "").strip() or "MY_DISC",
                "standard": args.standard or "NTSC", "aspect": args.aspect or "16:9",
                "target": "DVD5"}
        writes.replace(path, {"version": 1, "disc": disc, "titles": [], "menus": []})
        res = {"project": path, "slots": [], "files": []}
    empty = ", ".join(repr(x) for x in res["slots"])
    rep.result(res, f"Created {res['project']}"
               + (f"\n\nAdd the recording of title(s) {empty} (their source) before building."
                  if res["slots"] else ""))
    return 0


def cmd_testdisc(args, rep):
    later_format(args, "uhd")
    res = testdisc.init(args.dir, fmt=args.format, standard=args.standard, aspect=args.aspect,
                        force=args.force, reporter=rep)
    rel = os.path.relpath(res["project"])
    if rel.startswith(".."):
        rel = res["project"]
    name = os.path.basename(os.path.abspath(args.dir)) or "player-test"
    rep.result(res, f"Created {rel} and {os.path.relpath(res['checklist'])}\n\nNext:\n"
                    f"  oncemore iso {shlex.quote(rel)} -o {shlex.quote(name + '.iso')}\n"
                    "then burn it, play it on a set-top player and follow the checklist.")
    return 0


def _navigation(project, rep):
    """Flowchart checks: warnings are reported, notes go to the result."""
    notes = graph.check(project)
    for n in notes:
        if n["level"] == "warning":
            rep.warn(f"{n['path']}: {n['message']}")
    return notes


def cmd_validate(args, rep):
    later_format(args, "uhd")
    # (checked against the limits of the format asked for: §358)
    project = load_project(args.project, check_files=not args.no_media,
                           fmt=getattr(args, "format", None))
    if args.no_media:
        data = {"valid": True, "media_checked": False, "warnings": project.warnings,
                "titles": [t.id for t in project.titles], "menus": [m.id for m in project.menus]}
        for w in project.warnings:
            rep.warn(w)
        data["navigation"] = _navigation(project, rep)
        rep.result(data, "Project is valid (media not checked).")
        return 0
    fmt = getattr(args, "format", None) or project.disc.format
    bd = fmt != "dvd"                       # (the web version is checked as it is built)
    infos, plan = build.inspect(project, rep, bd=bd, web=fmt == "web", avchd=fmt == "avchd")
    s = build.summary(project, infos, plan)
    s.update({"valid": True, "media_checked": True})
    for w in s["warnings"]:
        rep.warn(w)
    s["navigation"] = _navigation(project, rep)
    size = fmt if fmt in ("web", "avchd") else project.disc.bluray_target if bd \
        else project.disc.target
    lines = [f"Project OK: {project.disc.label} ({project.disc.standard} {project.disc.aspect}, "
             f"{size})", ""]
    sizes = {x["id"]: x for x in s["budget"]["titles"]}
    d = project.disc
    for t in s["titles"]:
        b = sizes[t["id"]]
        # (the web version: H.264 at a constant quality and AAC, no disc to
        # fill, so no bitrate, size or space; §360)
        line = f"  title {t['number']} {t['id']:<10} {t['duration']:8.1f}s  " \
               f"{len(t['chapters'])} chapter(s)  "
        if fmt == "web":
            lines.append(line + f"-> {t['end_action']}")
        else:
            lines.append(line + f"{t['audio']}  -> {t['end_action']}  "
                         f"[{b['video_bps'] / 1e6:.2f} + {b['audio_bps'] / 1e3:.0f}k, "
                         f"{_size(b['bytes'])}]")
    for m in s["menus"]:
        gen = " (generated)" if m["generated"] else ""
        lines.append(f"  menu  {m['number']} {m['id']:<10} {len(m['buttons'])} button(s){gen}")
    if fmt == "web":
        lines += ["", f"  web version: {d.web_height}p H.264 at quality {d.web_quality}, "
                      f"AAC {d.web_audio_bitrate // 1000}k; its size follows the pictures "
                      "(no disc to fill)"]
    else:
        lines += ["", f"  video bitrate: {s['video_bps'] / 1e6:.2f} Mbit/s average",
                  f"  estimated size: {_gib(s['estimated_bytes'])} of {_gib(s['capacity_bytes'])}",
                  f"  menus {_size(s['budget']['menus'])}, free {_size(s['budget']['free'])}"]
    rep.result(s, "\n".join(lines))
    return 0


def cmd_split_disc(args, rep):
    """A DVD too full for one disc as two projects beside it (DECISIONS §305)."""
    from . import splitdisc
    texts = {k: v for k, v in (("next", args.next_text), ("prev", args.prev_text),
                               ("back", args.back_text)) if v}
    res = splitdisc.split(args.project, into=args.into, texts=texts, force=args.even_if_fits,
                          reporter=rep)
    for n in res["notes"]:
        rep.warn(n)
    cut = res["cut"]
    where = (f"after title {cut['after']!r}" if cut["kind"] == "title"
             else f"in title {cut['title']!r} at the chapter at {cut['at']:g} s")
    lines = [f"Split {where}; the project itself is unchanged.", ""]
    for n, d in enumerate(res["discs"], 1):
        lines.append(f"  disc {n}: {d['project']}  ({', '.join(d['titles'])}; "
                     f"{_gib(d['estimated_bytes'])} of {_gib(d['capacity_bytes'])}, "
                     f"{d['video_bps'] / 1e6:.2f} Mbit/s)")
    rep.result(res, "\n".join(lines))
    return 0


def cmd_simulate(args, rep):
    """Press remote keys on the project without building it."""
    from .simulate import Simulator, SimError
    project = load_project(args.project, check_files=False)
    layouts = None
    if not args.simple_layout:
        from .menu import MenuBuilder
        work = tempfile.mkdtemp(prefix="oncemore-sim-")
        try:
            mb = MenuBuilder(project, work)
            layouts = {m.id: [{"id": g.id, "rect": g.rect, "nav": g.nav, "auto": g.auto,
                               "action": g.action} for g in mb.layout(m)]
                       for m in project.menus}
        finally:
            shutil.rmtree(work, ignore_errors=True)
    if any(t.clips for t in project.titles):
        from . import clips, encode
        clips.apply_all(project, encode.probe)     # a chapter at every clip
    sim = Simulator(project, layouts)
    state = sim.start()

    def step(key):
        out = {"key": key, "view": list(sim.view(state)), "log": state["log"]}
        t = project.title(state["title"]) if state["domain"] == "title" else None
        if t is not None and t.angles:
            # (the angle it plays, of how many; DECISIONS §403)
            out["angle"] = [sim.angle(state, t), 1 + len(t.angles)]
        return out
    steps = [step(None)]
    for key in [k for k in (args.keys or "").split(",") if k.strip()]:
        try:
            sim.press(state, key.strip())
        except SimError as e:
            raise OncemoreError(str(e))
        steps.append(step(key.strip()))

    def show(s):
        v = s["view"]
        if v[0] == "menu":
            m = project.menu(v[1])
            return f"menu {v[1]}, button {m.buttons[v[2] - 1].id if m.buttons else '-'}"
        if v[0] == "title":
            angle = f", angle {s['angle'][0]} of {s['angle'][1]}" if "angle" in s else ""
            return f"title {v[1]}, chapter {v[2]}{angle}"
        return "stopped"
    # (with what the player says of the key, "no button 99 here", as --json has it; §517)
    lines = [f"{'start' if s['key'] is None else s['key']:>8}  {show(s)}"
             + (f"  ({'; '.join(s['log'])})" if s["log"] else "") for s in steps]
    rep.result({"steps": steps, "state": state}, "\n".join(lines))
    return 0


def cmd_import_psd(args, rep):
    """Add (or update) a menu from a layered Photoshop file."""
    from . import psdmenu
    from .project import build_project
    path = args.project
    if os.path.isdir(path):
        path = os.path.join(path, PROJECT_FILENAME)
    if not os.path.isfile(path):
        raise OncemoreError(f"{args.project}: project file not found")
    base = os.path.dirname(os.path.abspath(path))
    psd_path = args.psd if os.path.isfile(args.psd) else os.path.join(base, args.psd)
    if not os.path.isfile(psd_path):
        raise OncemoreError(f"{args.psd}: file not found")

    def do(data):
        menu, notes = psdmenu.import_psd(psd_path, data, args.menu,
                                         os.path.join(base, "media", "psd"), base)
        menus = data.setdefault("menus", [])
        i = next((k for k, m in enumerate(menus) if m.get("id") == args.menu), None)
        if i is None:
            menus.append(menu)
        else:
            menus[i] = menu
        if args.first_play:
            data["disc"]["first_play"] = f"menu:{args.menu}"
        build_project(data, path)                  # refuse to save a broken project
        return data, (menu, notes, i)
    menu, notes, i = writes.change(path, do)[0]
    for n in notes:
        (rep.warn if n["level"] == "warning" else rep.info)(n["message"])
    rep.result({"menu": args.menu, "buttons": [b["id"] for b in menu["buttons"]],
                "notes": notes},
               f"Menu '{args.menu}' {'updated' if i is not None else 'added'} with "
               f"{len(menu['buttons'])} button(s): "
               + ", ".join(f"{b['id']} -> {b['action']}" for b in menu["buttons"]))
    return 0


def cmd_convert_chapter_menu(args, rep):
    """A title's generated chapter menu as ordinary menus (DECISIONS §368)."""
    from . import convertmenu
    res = convertmenu.convert_file(args.project, args.title)
    pages = res["menus"]
    rep.result(res, f"The chapter menu of title '{args.title}' is now {len(pages)} ordinary "
                    f"menu{'s' if len(pages) > 1 else ''}: {', '.join(pages)}. It no longer "
                    "follows the title's chapters.")
    return 0


def cmd_clean(args, rep):
    """Delete what oncemore keeps to rebuild fast (encoded titles and menus,
    rendered slideshows and clips, playback previews)."""
    path = os.path.abspath(args.project)
    base = path if os.path.isdir(path) else os.path.dirname(path)
    if not os.path.exists(path) or not os.path.isfile(os.path.join(base, PROJECT_FILENAME)):
        raise OncemoreError(f"{args.project}: project file not found")
    cache = settings.cache_dir(base)
    if not os.path.isdir(cache):
        rep.result({"removed": None, "bytes": 0}, f"There is no cache at {cache}: nothing to remove")
        return 0
    size = 0
    for root, _, files in os.walk(cache):
        for f in files:
            try:
                size += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
    shutil.rmtree(cache, ignore_errors=True)
    rep.result({"removed": cache, "bytes": size},
               f"Removed {cache} ({size / 2**20:.1f} MiB); the next build encodes everything again")
    return 0


def cmd_cache(args, rep):
    """What the encode cache holds and its limit; --limit sets the limit (on
    this computer, for every project), --clear deletes it as `clean` does
    (DECISIONS §198)."""
    if args.limit is not None:
        try:
            settings.set_cache_limit(None if args.limit == "default" else _gb_arg(args.limit))
        except ValueError as e:
            raise OncemoreError(f"--limit {args.limit}: {e}")
    if args.clear:
        if not args.project:
            raise OncemoreError("--clear needs the project")
        return cmd_clean(args, rep)
    gb = settings.cache_limit_gb()
    env, bad = settings.cache_limit_env()
    res = {"limit_gb": gb, "env": env is not None}
    line = f"Limit: {f'{gb:g} GB per project' if gb else 'none'}"
    if bad is not None:
        rep.warn(f"ONCEMORE_CACHE_LIMIT={bad!r} is not a limit (a number of GB from 1, "
                 "or 0 for none): not used")
    if args.project:
        path = os.path.abspath(args.project)
        base = path if os.path.isdir(path) else os.path.dirname(path)
        if not os.path.isfile(os.path.join(base, PROJECT_FILENAME)):
            raise OncemoreError(f"{args.project}: project file not found")
        store = os.path.join(settings.cache_dir(base), "encode")
        entries = build.cache_entries(store)
        res.update({"cache": store, "entries": len(entries),
                    "bytes": sum(e[1] for e in entries)})
        line = (f"{store}: {len(entries)} encoded title(s) and menu(s), "
                f"{res['bytes'] / 1e9:.2f} GB\n" + line +
                " (the entries used longest ago are removed past it when a build ends)")
    rep.result(res, line)
    return 0


def _gb_arg(v):
    try:
        return float(v)
    except ValueError:
        raise OncemoreError(f"--limit {v}: a number of GB, 0 for none, or default")


def cmd_scenes(args, rep):
    """Print the scene changes of a video (times in seconds)."""
    if not os.path.isfile(args.video):
        raise OncemoreError(f"{args.video}: file not found")
    threshold, gap = scenes.settings(args.sensitivity, getattr(args, "threshold", None),
                                     args.min_gap)
    times = scenes.detect(args.video, threshold, gap)
    rep.result({"video": args.video, "times": times},
               f"{len(times)} scene change(s): " + ", ".join(f"{t:.3f}" for t in times)
               if times else "No scene changes found")
    return 0


def cmd_chapters(args, rep):
    """Chapters where the recording falls silent, named from a list, with a
    menu of the names (DECISIONS §144); --template writes the list to fill in."""
    from . import namelist, silencechapters
    from .project import read_json, resolve_project_path
    if args.template:
        writes.output(args.template, "file", name="names.xlsx")
        path = namelist.write_template(args.template)
        rep.result({"template": path}, f"Wrote {path}: write the team names in column B, "
                   "one a row, then run oncemore chapters <project> --names " + shlex.quote(path))
        return 0
    if not args.project or not args.names:
        raise OncemoreError("give a project and --names (or --template FILE.xlsx)")
    path = resolve_project_path(args.project)
    data = read_json(path)
    titles = data.get("titles") or []
    title = next((t for t in titles if t.get("id") == args.title), None) if args.title \
        else (titles[0] if titles else None)
    if title is None:
        raise OncemoreError(f"no title {args.title!r} in the project" if args.title
                            else "the project has no title", hint="Add the recording as a title first.")
    if not title.get("source") or title.get("clips") or title.get("slideshow"):
        raise OncemoreError(f"title {title['id']!r} is not one video file",
                            hint="Chapters from silences need a title made of one recording.")
    # (the sound read: a separate recorder's file when the title has one; a
    # path as the project resolves it, ~ included)
    video = os.path.normpath(os.path.join(os.path.dirname(path),
                                          os.path.expanduser(silencechapters.sound_of(title))))
    names = namelist.read(args.names)
    options = {}
    for kv in getattr(args, "menu_option", None) or []:
        key, eq, value = kv.partition("=")
        if not eq:
            raise OncemoreError(f"--menu-option {kv!r}: give KEY=VALUE",
                                hint="Such as --menu-option playall_label=ALL.")
        options[key.strip()] = value
    options = silencechapters.menu_options(options)
    silencechapters.check_names(data, names, options.get("heading"))
    # (one --edge for both ends, or --edge-start / --edge-end apart: §180)
    edge_start, edge_end = silencechapters.edges(
        getattr(args, "edge", silencechapters.EDGE), getattr(args, "edge_start", None),
        getattr(args, "edge_end", None))
    if args.silence <= 0 or args.preroll < 0 or args.marker_length < 1:
        raise OncemoreError("--silence is more than 0 s, --preroll 0 s or more, "
                            "--marker-length 1 s or more")
    marker_from = None
    if args.marker_from is not None:
        from .project import parse_time
        try:
            marker_from = parse_time(args.marker_from)
        except ValueError as e:
            raise OncemoreError(f"--marker-from: {e}", hint="A time such as 12:30 or 0:12:30.")
        rep.step("marker", f"Finding the plays of the sound at {args.marker_from} "
                           f"({args.marker_length:g} s) in {title['source']}")
    elif args.marker:
        if not os.path.isfile(args.marker):
            raise OncemoreError(f"{args.marker}: file not found")
        rep.step("marker", f"Finding the plays of {os.path.basename(args.marker)} in "
                           f"{title['source']}")
    else:
        rep.step("silences", f"Finding silences of {args.silence:g} s or more in {title['source']}")
    result = silencechapters.plan(video, names, args.silence, args.noise, args.preroll,
                                  marker=args.marker, match=args.match,
                                  marker_at=args.marker_at, marker_from=marker_from,
                                  marker_length=args.marker_length,
                                  stream=silencechapters.stream_of(title),
                                  edge_start=edge_start, edge_end=edge_end,
                                  first_at_play=getattr(args, "first_at_play", False))
    lines = [f"  {i + 1:02d}  {silencechapters._clock(t)}  {n}"
             for i, (t, n) in enumerate(zip(result["chapters"], result["names"]))]
    if result.get("head"):
        # (the part before the first play: a chapter with no name; §225)
        lines.insert(0, f"  --  {silencechapters._clock(0)}  (before the first play: no name, "
                        "no button)")
    import copy
    names_menu = not getattr(args, "no_menu", False)

    def effects(data):
        # (what the write changes besides the menu of names, said before it is
        # written as well as after: DECISIONS §176)
        trial = dict(result)
        after = silencechapters.apply(copy.deepcopy(data), title["id"], trial, args.menu_id,
                                      options=options, names_menu=names_menu)
        return silencechapters.effects(data, after, title["id"], trial["menu_id"])
    result["effects"] = effects(data)
    if args.write:
        from .gui.server import App
        app = App(os.path.dirname(path))
        app.path = path                 # (the project file named, whatever its name)

        def do(data):
            # (reading the recording takes minutes: into the project as it is now; §517)
            now = next((t for t in data.get("titles") or [] if t.get("id") == title["id"]), None)
            if now is None or any(now.get(k) != title.get(k)
                                  for k in ("source", "clips", "slideshow", "audio_tracks")):
                raise OncemoreError(f"title {title['id']!r} was changed while its recording was read, so "
                                    "nothing was written", hint="Run the command again.", code="save_conflict")
            result["effects"] = effects(data)
            was = {w if isinstance(w, str) else json.dumps(w, sort_keys=True)
                   for w in app.check(copy.deepcopy(data)).get("warnings", [])}
            silencechapters.apply(data, title["id"], result, args.menu_id, options=options,
                                  names_menu=names_menu)
            check = app.check(data)
            if not check["valid"]:
                raise ProjectError("not written: the project would not be valid", check["issues"])
            # (what the write left unreachable: a second list's menu when the
            # disc already starts elsewhere; said, not left to validate)
            return data, [w for w in check.get("warnings", [])
                          if (w if isinstance(w, str) else json.dumps(w, sort_keys=True)) not in was]
        new, kept = writes.change(path, do)         # (every write keeps the version before it)
        how = (f"Written to {path}" + (f" (the version before is {app.BACKUP_DIR}/{kept})" if kept else "")
               + (f"; menu {result['menu_id']!r}." if result["menu_id"]
                  else "; chapters only, no menu of names."))
        if new:
            result["warnings"] = [w if isinstance(w, str) else w.get("message", str(w))
                                  for w in new]
            how += "".join(f"\nwarning: {w}" for w in result["warnings"])
    else:
        how = "Not written: run again with --write to put these chapters and the menu in the project."
    said = "".join(f"\nnote: {e['message']}" for e in result["effects"])
    how = said.lstrip("\n") + "\n" + how if said else how
    rep.result(dict(result, title=title["id"], written=bool(args.write)),
               f"{len(names)} chapter(s) in {title['id']!r}"
               + ((f" (none within {edge_start:g} s of either end)" if edge_start == edge_end
                   else f" (none within {edge_start:g} s of the start or {edge_end:g} s of "
                        "the end)")
                  if (edge_start, edge_end) != (silencechapters.EDGE,) * 2 else "") + ":\n" + "\n".join(lines) + "\n" + how)
    return 0


def _project_of(args):
    """The project to build: the project file, or a confirmed build request
    (DECISIONS §142). Returns (project, request or None)."""
    if bool(args.project) == bool(args.request):
        raise ProjectError("give either a project or --request", [{"path": "project",
                           "message": "a project file or folder, or --request <request.json>"}])
    if args.request:
        from . import request as requestmod
        return requestmod.confirmed(args.request, args.confirm)[::-1]
    if args.confirm:
        raise ProjectError("--confirm goes with --request", [{"path": "--confirm",
                           "message": "a project is built as it is; only a build request is confirmed"}])
    return load_project(args.project, fmt=getattr(args, "format", None)), None


def cmd_request(args, rep):
    """Check a build request as validate would and give its token."""
    from . import request as requestmod
    request, project, data, tok = requestmod.load(args.request)
    fmt = project.disc.format
    infos, plan = build.inspect(project, rep, bd=fmt != "dvd")
    s = build.summary(project, infos, plan)
    for w in s["warnings"]:
        rep.warn(w)
    s.update({"request": os.path.abspath(args.request), "format": fmt, "project": data, "confirm": tok,
              "chapters": requestmod.expected_chapters(request),
              "next": ["oncemore", "iso", "--request", os.path.abspath(args.request), "--confirm", tok,
                       "-o", "<disc.iso>", "--json"]})
    lines = [f"Build request OK: {project.disc.label} ({fmt}), {len(project.titles)} title(s)"]
    for t, n in zip(request["titles"], s["chapters"]):
        lines.append(f"  {t['name']}: {n} chapter(s), {len(t.get('subtitles') or [])} subtitle track(s)")
    lines += [f"  estimated size: {_gib(s['estimated_bytes'])} of {_gib(s['capacity_bytes'])}", "",
              f"To build it: oncemore iso --request {shlex.quote(args.request)} --confirm {tok} -o disc.iso"]
    rep.result(s, "\n".join(lines))
    return 0


def _check_chapters(res, request, image, rep):
    """A DVD image built from a request, read back: each title's chapters."""
    from . import request as requestmod
    got = requestmod.dvd_chapters(image)
    want = requestmod.expected_chapters(request)
    if got != want:
        raise OncemoreError(f"{image}: the titles have {got} chapters, the request asked for {want}")
    res["chapters"] = got
    res["verified"] = {"chapters": got}


def cmd_build(args, rep):
    no_try(args)
    when = later.parse_at(args.at)
    project, _ = _project_of(args)
    later.wait_until(when, rep)          # (checked first, built at that time: §233)
    args.format = args.format or project.disc.format     # (the project's authoring mode)
    if args.format == "web":
        res = web.build_web(project, args.output, rep, fast=args.fast, keep_work=args.keep_work)
        rep.result(res, f"Web version written to {res['web']} (open {res['index']}, "
                        f"{_gib(res['bytes'])})")
        return 0
    later_format(args, "uhd")
    if args.format == "avchd":
        res = build.build_avchd(project, args.output, rep, fast=args.fast,
                                keep_work=args.keep_work, cache=not args.no_cache)
        rep.result(res, f"AVCHD written to {res['avchd']} ({_gib(res['bytes'])}); copy the "
                        f"folder PRIVATE to the root of an SD card or USB stick")
        return 0
    if args.format == "bluray":
        res = build.build_bluray(project, args.output, rep, fast=args.fast,
                                 keep_work=args.keep_work, cache=not args.no_cache)
        rep.result(res, f"BDMV written to {res['bdmv']} ({_gib(res['bytes'])})")
        return 0
    res = build.build(project, args.output, rep, fast=args.fast, keep_work=args.keep_work,
                      cache=not args.no_cache)
    rep.result(res, f"VIDEO_TS written to {res['video_ts']} ({_gib(res['bytes'])})")
    return 0


def cmd_export_mp4(args, rep):
    project, _ = _project_of(args)
    res = web.export_mp4(project, args.output, rep, joined=args.joined, title_ids=args.title,
                         fast=args.fast, keep_work=args.keep_work)
    where = res["mp4"] if args.joined else f"{len(res['files'])} file(s) in {res['mp4']}"
    rep.result(res, f"MP4 written: {where} ({_gib(res['bytes'])}, chapters included)")
    return 0


def _build_dir(args):
    """A folder of its own in the one --build-dir names: a build clears and
    removes its folder, never the one a person keeps things in (§517)."""
    if not args.build_dir:
        return None
    writes.output(args.build_dir, "folder")
    stem = os.path.splitext(os.path.basename(args.output))[0]
    return os.path.join(args.build_dir, f".{stem}.oncemore-build")


def cmd_iso(args, rep):
    later_format(args, "avchd", "uhd")
    no_try(args)
    when = later.parse_at(args.at)
    project, request = _project_of(args)
    later.wait_until(when, rep)
    args.format = args.format or project.disc.format
    if args.format == "bluray":
        if args.iso_tool not in ("auto", "builtin"):
            raise OncemoreError("Blu-ray images are written by the built-in UDF 2.50 writer",
                                hint="Leave out --iso-tool.")
        res = build.build_bluray_iso(project, args.output, rep, fast=args.fast,
                                     keep_work=args.keep_work, build_dir=_build_dir(args),
                                     cache=not args.no_cache)
        rep.result(res, f"Blu-ray image written to {res['iso']} ({_gib(res['iso_bytes'])}, "
                        "UDF 2.50)")
        return 0
    res = build.build_iso(project, args.output, rep, fast=args.fast, keep_work=args.keep_work,
                          iso_tool=args.iso_tool, build_dir=_build_dir(args),
                          cache=not args.no_cache)
    if request is not None:
        _check_chapters(res, request, res["iso"], rep)
    msg = f"ISO written to {res['iso']} ({_gib(res['iso_bytes'])}, {res['iso_tool']})"
    lb = res.get("layer_break")
    if lb:
        msg += (f"\nLayer break: sector {lb['sector']} (title {lb['title']}, chapter "
                f"{lb['chapter']}); give it to the burning tool, as `oncemore burn` does")
    rep.result(res, msg)
    return 0


def cmd_batch(args, rep):
    from . import batch
    res = batch.run(args.template, args.sessions, args.output, rep, fast=args.fast,
                    cache=not args.no_cache)
    lines = [f"  {i['image']}  {_size(i['bytes'])}  sha256 {i['sha256']}  verified"
             for i in res["images"]]
    rep.result(res, f"{len(res['images'])} image(s) written and verified; manifest "
                    f"{res['manifest']}\n" + "\n".join(lines))
    return 0


def cmd_queue(args, rep):
    from . import buildqueue
    later_format(args, "avchd", "uhd")
    res = buildqueue.run(args.projects, rep, kind=args.kind, fmt=args.format, fast=args.fast,
                         cache=not args.no_cache)
    lines = [f"  {'ok    ' if b['ok'] else 'FAILED'}  {b['project']}  "
             f"{b['output'] if b['ok'] else b['error']}" for b in res["builds"]]
    ok = len(res["builds"]) - res["failed"]
    rep.result(res, f"{ok} of {len(res['builds'])} project(s) built\n" + "\n".join(lines))
    return 1 if res["failed"] else 0


def _layer_break_arg(v):
    if v in ("auto", "none") or (v.isdigit() and int(v) > 0):
        return v
    raise argparse.ArgumentTypeError("a sector number, auto or none")


def _copies_arg(v):
    # (no most: as many as are asked for; §316)
    if v.isdigit() and int(v) >= 1:
        return int(v)
    raise argparse.ArgumentTypeError("a number of discs, 1 or more")


def cmd_burn(args, rep):
    no_try(args)
    if os.path.isdir(args.iso):
        needs_2_0("burning a folder")
    lb = args.layer_break
    lb = None if lb == "none" else lb if lb == "auto" else int(lb)
    copies = args.copies
    devices = args.device or [None]
    if args.test and copies > 1:
        raise OncemoreError("a test write is one disc: leave out --copies")
    if args.auto and copies < 2:
        raise OncemoreError("--auto burns the copies after the first: give --copies N too")
    if copies > 1 and not args.auto and not sys.stdin.isatty():
        raise OncemoreError("--copies needs a terminal, to wait while you change the disc",
                            hint="Or add --auto: each copy then starts by itself once a "
                                 "blank disc is in.")
    when = later.parse_at(args.at)
    kw = dict(layer_break=lb, **({"speed": args.speed} if args.speed else {}),
              **({"test": True} if args.test else {}))
    later.wait_until(when, rep)
    for n in range(1, copies + 1):
        if n > 1 and args.auto:
            # (each copy after the first waits for a blank disc by itself: §233)
            sys.stderr.write(f"Copy {n - 1} of {copies} done. Insert a blank disc: the next "
                             f"copy starts by itself (Ctrl-C to stop).\n")
            sys.stderr.flush()
            kw["wait_blank"] = burn.WAIT_BLANK
        elif n > 1:
            sys.stderr.write(f"Copy {n - 1} of {copies} done. Insert a blank disc and press "
                             f"Return (q and Return to stop): ")
            sys.stderr.flush()
            try:
                if input().strip().lower() in ("q", "quit"):
                    break
            except EOFError:
                break
        if len(devices) > 1:
            res = burn.burn_many(args.iso, rep, devices, **kw)
        else:
            res = burn.burn(args.iso, rep, device=devices[0], **kw)
        res["copies"] = n
    where = (f"the discs in {len(devices)} writers" if len(devices) > 1 else "the disc")
    if res.get("test"):
        msg = (f"Test write of {res['burned']} finished on {where} (the laser off): nothing "
               "was written, the disc is still blank")
    else:
        msg = f"{res['burned']} written to {where}" + \
            (f" ({res['copies']} copies)" if res["copies"] > 1 else "")
        if res.get("verified"):
            msg += "; the writer read the whole disc back and it matches the image"
    rep.result(res, msg)
    return 0


def cmd_transcode(args, rep):
    project = load_project(args.project)
    if args.status:
        st = build.encode_status(project, fast=args.fast)
        lines = [f"  {'transcoded' if ok else 'not yet   '}  {tid}" for tid, ok in st.items()]
        rep.result({"titles": st}, "\n".join(lines))
        return 0
    res = build.transcode(project, rep, args.title or None, fast=args.fast)
    n = sum(1 for v in res["titles"].values() if v == "transcoded")
    rep.result(res, f"{n} title(s) transcoded, {len(res['titles']) - n} already up to date")
    return 0


def cmd_preview(args, rep):
    from .menu import MenuBuilder

    project = load_project(args.project, slots=True)   # (a menu needs no title's recording: §191)
    writes.output(args.output, "file", project, name=f"{args.menu or 'menu'}.png")
    tools.require(["ffmpeg", "ffprobe"], need_drawtext=True)
    menu_id = args.menu or (project.root_menu.id if project.root_menu else None)
    menu = project.menu(menu_id) if menu_id else None
    if menu is None:
        ids = ", ".join(m.id for m in project.menus) or "none"
        raise OncemoreError(f"no menu {menu_id!r} (menus: {ids})")
    from . import clips, encode
    clips.thumbnail_times(project, encode.probe)
    work = tempfile.mkdtemp(prefix="oncemore-preview-")
    try:
        res = MenuBuilder(project, work, rep).preview(menu, args.output, button=args.button,
                                                      state=args.state, outline=args.outline)
    finally:
        if args.keep_work:
            rep.info(f"work files kept in {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)
    rep.result(res, f"Preview of menu '{menu.id}' written to {res['path']}")
    return 0


def cmd_print_files(args, rep):
    """A case insert and a disc label to print, as PDF files in the
    project's exports/ (DECISIONS §239)."""
    from . import printables
    project = load_project(args.project, slots=True)
    parts = (args.only,) if args.only else ("jacket", "label")
    out_dir = args.output or os.path.join(project.base_dir, "exports")
    res = printables.make(project, out_dir, parts, case=args.case, paper=args.paper)
    rep.result({"files": res}, "\n".join(f"{k}: {v}" for k, v in res.items())
               + "\n\nPrint at actual size (100 %), not fit to page.")
    return 0


def cmd_import_disc(args, rep):
    """A disc's titles (a VIDEO_TS folder or a DVD .iso) as title sources of
    a project, with their chapters (DECISIONS §240)."""
    from . import discread
    from .project import build_project, read_json
    if os.path.isdir(os.path.join(args.disc, "BDMV")):
        needs_2_0("reading a Blu-ray's titles")
    if getattr(args, "menus", False):
        needs_2_0("--menus")
    if args.list:
        found = discread.read_disc(args.disc)
        lines = [f"{t['number']:>3}  {t['duration'] / 60:6.1f} min  {len(t['chapters']):>3} "
                 f"chapter(s)  {t['standard']} {t['aspect']}  "
                 + ", ".join(a["codec"] or "?" for a in t["audio"]) for t in found]
        rep.result({"titles": found}, "\n".join(lines))
        return 0
    folder = os.path.abspath(args.project)
    if folder.endswith(".json"):
        folder = os.path.dirname(folder)
    path = os.path.join(folder, PROJECT_FILENAME)
    old = read_json(path) if os.path.exists(path) else {}
    writes.folder(folder)
    made = []
    data, report = discread.import_titles(args.disc, old, folder, args.title or None, made=made)

    def do(now):        # (copying takes minutes: what the project got meanwhile stays)
        new = data if now == old else discread.added_to(now, data, report)
        build_project(new, path, check_files=False)       # (never written invalid)
        return new, None
    try:
        writes.change(path, do, new=dict)
    except BaseException:
        discread.take_back(made)
        raise
    lines = []
    for t in report["titles"]:
        how = ("encoded: " + "; ".join(t["encoded"])) if t.get("encoded") else "used as it is"
        lines.append(f"title {t['number']} -> {t['id']} ({t['source']}, {t['chapters']} "
                     f"chapter(s)): {how}")
    rep.result({"project": path, **report}, "\n".join(lines) + f"\n\nWritten to {path}")
    return 0


def _chapter_title(project, wanted):
    """The title a chapter file is for: --title, or the project's only one."""
    if wanted:
        t = next((x for x in project.titles if x.id == wanted), None)
        if t is None:
            raise OncemoreError(f"no title {wanted!r}", hint="titles: "
                                + ", ".join(x.id for x in project.titles))
        return t
    if len(project.titles) != 1:
        raise OncemoreError("the project has several titles: say which with --title ID",
                            hint="titles: " + ", ".join(x.id for x in project.titles))
    return project.titles[0]


def cmd_import_chapters(args, rep):
    """A title's chapters (and their names) from a chapter file: text,
    OGM-style or Matroska XML (DECISIONS §249)."""
    import copy
    from . import chapterfile
    from .project import build_project, resolve_project_path
    path = resolve_project_path(args.project)

    def do(data):
        project = build_project(copy.deepcopy(data), path, check_files=False)
        title = _chapter_title(project, args.title)
        with open(args.file, "rb") as f:
            text = chapterfile.decode(f.read())
        found, fmt = chapterfile.parse(text, None if args.format == "auto" else args.format)
        raw = next(x for x in data["titles"] if x.get("id") == title.id)
        raw["chapters"] = chapterfile.entries(found, chapterfile.fps_of(project, title))
        build_project(copy.deepcopy(data), path, check_files=False)   # (never written invalid)
        return data, (title, raw, fmt)
    title, raw, fmt = writes.change(path, do)[0]
    lines = [f"  {k:02d}  {c['time'] if isinstance(c, dict) else c}"
             + (f"  {c['name']}" if isinstance(c, dict) else "")
             for k, c in enumerate(raw["chapters"], 1)]
    rep.result({"project": path, "title": title.id, "format": fmt, "chapters": raw["chapters"]},
               f"{len(raw['chapters'])} chapter(s) from {args.file} ({fmt}) in "
               f"{title.id!r}:\n" + "\n".join(lines) + f"\n\nWritten to {path}")
    return 0


def cmd_export_chapters(args, rep):
    """A title's chapters as a chapter file (DECISIONS §249)."""
    from . import chapterfile
    project = load_project(args.project, check_files=False)
    title = _chapter_title(project, args.title)
    if args.output:
        writes.output(args.output, "file", project, name=f"{title.id}-chapters.txt")
    if title.clip_chapters:
        from . import clips, encode
        clips.apply_all(project, encode.probe)     # (a chapter at every clip)
    fmt = args.format or ("xml" if (args.output or "").lower().endswith(".xml") else "text")
    fps = chapterfile.fps_of(project, title)
    names = title.chapter_names
    chapters = [(chapterfile.keep_frame(t, fps), names[k] if k < len(names) else None)
                for k, t in enumerate(title.chapters)]
    text = chapterfile.write(chapters, fmt)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        rep.result({"path": os.path.abspath(args.output), "format": fmt, "title": title.id,
                    "chapters": len(chapters)},
                   f"{len(chapters)} chapter(s) of {title.id!r} written to {args.output} ({fmt})")
    else:
        rep.result({"format": fmt, "title": title.id, "chapters": len(chapters), "text": text},
                   text.rstrip("\n"))
    return 0


def cmd_gui(args, rep):
    from .gui.server import serve

    path = os.path.abspath(args.project)
    if os.path.isfile(path):
        path = os.path.dirname(path)
    return serve(path, port=args.port, open_browser=not args.no_browser, reporter=rep)


def cmd_contract(args, rep):
    from .contract import contract

    doc = contract()
    rep.result(doc, json.dumps(doc, indent=2, ensure_ascii=False))
    return 0


def cmd_template(args, rep):
    """Project templates (DECISIONS §184): save a project's structure, make a
    new project from one, list, rename, delete, or bring parts of one into a
    project."""
    from . import projecttemplates as PT
    from .project import read_json, resolve_project_path
    act = args.template_command
    if act == "list":
        items = PT.list_templates()
        lines = [f"{x['id']:<24} {x['name']}  ({len(x['titles'])} title(s): "
                 + ", ".join(t["id"] for t in x["titles"]) + ")" for x in items]
        rep.result({"templates": items, "folder": PT.library()},
                   "\n".join(lines) or f"No project templates in {PT.library()}.")
        return 0
    try:
        if act == "save":
            path = resolve_project_path(args.project)
            tid = PT.save(read_json(path), args.name, os.path.dirname(path))
            rep.result({"id": tid, "folder": os.path.join(PT.library(), tid)},
                       f"Saved project template {tid!r} in {PT.library()}")
            return 0
        if act == "new":
            res = PT.new(args.name, args.folder, force=args.force)
            empty = ", ".join(repr(x) for x in res["slots"])
            rep.result(res, f"Created {res['project']}"
                       + (f"\n\nAdd the recording of title(s) {empty} (their source) before "
                          "building." if res["slots"] else ""))
            return 0
        if act == "rename":
            PT.rename(args.name, args.new_name)
            rep.result({"id": args.name, "name": args.new_name},
                       f"Renamed {args.name!r} to {args.new_name!r}")
            return 0
        if act == "delete":
            PT.delete(args.name)
            rep.result({"deleted": args.name}, f"Deleted project template {args.name!r}")
            return 0
        if act == "import":
            path = resolve_project_path(args.project)
            menus, disc, titles = args.menus, args.disc, args.titles
            if not (menus or disc or titles):
                menus = True                    # (the default: its menus only)
            # what it would do first, checked; the files are copied only then, so a
            # refused import leaves the project's media/ as it was (DECISIONS §198)
            parts = dict(menus=menus, disc=disc, titles=titles)
            from .project import build_project

            def do(now):
                data, _ = PT.import_parts(args.name, now, os.path.dirname(path), write=False, **parts)
                build_project(data, path, check_files=False)     # (never written invalid)
                return PT.import_parts(args.name, now, os.path.dirname(path), **parts)
            report = writes.change(path, do)[0]
            lines = [f"Added menu(s): {', '.join(report['menus']) or 'none'}"]
            lines += [f"  {a} is now {b} (the project has a menu {a})"
                      for a, b in report["renamed"].items()]
            if report["disc"]:
                lines.append("Disc settings: " + ", ".join(report["disc"]))
            if report["titles"]:
                lines.append("Title settings on: " + ", ".join(report["titles"]))
            for x in report["skipped"]:
                lines.append("Not taken: " + json.dumps(x, ensure_ascii=False))
            rep.result({"project": path, **report}, "\n".join(lines))
            return 0
    except FileNotFoundError as e:
        raise OncemoreError(f"no project template {args.name!r}" if act != "save"
                            else f"not found: {e.filename or e}",
                            hint="oncemore template list shows them.")
    except ValueError as e:
        raise OncemoreError(str(e))
    raise OncemoreError("give save, new, list, rename, delete or import")


def cmd_mcp(args, rep):
    from .mcp import serve
    return serve(args.root)


def no_try(args):
    """The options of 2.0 that try a disc; --no-try is what 1.6 does anyway."""
    if getattr(args, "try"):
        needs_2_0("--try")
    if getattr(args, "burn_anyway", False):
        needs_2_0("--burn-anyway")


def in_2_0(name):
    """The handler of a command 2.0 added. The Rust engine alone has it (DECISIONS §491); it is
    declared here too, so that both print the same help and the same contract, and this
    one says what it needs."""
    def run(args, rep):
        needs_2_0(name)
    run.__name__ = "cmd_" + name.replace("-", "_")      # (as every command's is called)
    return run


def needs_2_0(name):
    """Refuse a command or an option that 2.0 added."""
    raise ProjectError(f"{name}: this needs oncemore 2.0; this is the 1.6 engine", code="needs_2_0")


def later_format(args, *formats):
    """A --format that 2.0 added to this command."""
    if getattr(args, "format", None) in formats:
        needs_2_0(f"--format {args.format}")


def make_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="machine-readable JSON Lines output on stdout")
    common.add_argument("-v", "--verbose", action="store_true", default=argparse.SUPPRESS)

    p = argparse.ArgumentParser(
        prog="oncemore", parents=[common],
        description="DVD and Blu-ray authoring: menus, chapters, ISO - once more.")
    p.add_argument("--version", action="version", version=f"oncemore {__version__}")
    sub = p.add_subparsers(dest="command", metavar="<command>")
    sub.required = True

    s = sub.add_parser("init", parents=[common], help="create a sample project")
    s.add_argument("dir")
    s.add_argument("--standard", choices=["NTSC", "PAL"], default="NTSC")
    s.add_argument("--aspect", choices=["16:9", "4:3"], default="16:9")
    s.add_argument("--force", action="store_true", help="overwrite an existing project file")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("new", parents=[common],
                       help="create a project: empty, or from a built-in preset (its titles "
                            "wait for their recordings)")
    s.add_argument("folder", nargs="?", help="the new project's folder (created if missing)")
    s.add_argument("--preset", metavar="NAME",
                   help="a built-in preset: " + ", ".join(x["id"] for x in presets.PRESETS)
                        + " (--list-presets says what each holds)")
    s.add_argument("--list-presets", action="store_true", help="list the built-in presets")
    s.add_argument("--label", help="the disc's name (default: the preset's, or MY_DISC)")
    s.add_argument("--standard", choices=["NTSC", "PAL"],
                   help="TV standard (default: NTSC)")
    s.add_argument("--aspect", choices=["16:9", "4:3"], help="picture shape (default: 16:9)")
    s.add_argument("--force", action="store_true", help="overwrite a project in the folder")
    s.set_defaults(func=cmd_new)

    s = sub.add_parser("testdisc", parents=[common],
                       help="create a disc project for testing a set-top player, with a checklist")
    s.add_argument("dir")
    s.add_argument("--format", choices=["dvd", "bluray", "uhd"], default="dvd")
    s.add_argument("--standard", choices=["NTSC", "PAL"], default="NTSC")
    s.add_argument("--aspect", choices=["16:9", "4:3"], default="16:9")
    s.add_argument("--force", action="store_true", help="overwrite an existing project file")
    s.set_defaults(func=cmd_testdisc)

    proj_help = f"project file or directory containing {PROJECT_FILENAME}"
    s = sub.add_parser("validate", parents=[common], help="check project, media and size")
    s.add_argument("project", help=proj_help)
    s.add_argument("--no-media", action="store_true", help="only check the JSON (no file checks, no ffprobe)")
    s.add_argument("--format", choices=["dvd", "bluray", "web", "avchd", "uhd"],
                   help="check for a DVD, a Blu-ray, the web version, an AVCHD card or a "
                        "4K Blu-ray (uhd) (default: the project's disc.format)")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("split-disc", parents=[common],
                       help="a DVD too full for one disc as two projects beside it "
                            "(<folder>-disc1, -disc2); the project is not changed")
    s.add_argument("project", help=proj_help)
    s.add_argument("--into", metavar="DIR",
                   help="where the two project folders go (default: beside the project's folder)")
    s.add_argument("--even-if-fits", action="store_true",
                   help="split a project that fits on one disc too")
    s.add_argument("--next-text", metavar="TEXT",
                   help=f"the first disc's notice (default: {TEXTS_HELP['next']!r})")
    s.add_argument("--prev-text", metavar="TEXT",
                   help=f"the second disc's notice (default: {TEXTS_HELP['prev']!r})")
    s.add_argument("--back-text", metavar="TEXT",
                   help=f"the notice's button (default: {TEXTS_HELP['back']!r})")
    s.set_defaults(func=cmd_split_disc)

    s = sub.add_parser("import-psd", parents=[common],
                       help="make a menu from a layered Photoshop file")
    s.add_argument("project", help=proj_help)
    s.add_argument("psd", help="the .psd / .psb file")
    s.add_argument("--menu", required=True, help="id of the menu to add or update")
    s.add_argument("--first-play", action="store_true",
                   help="also make it the menu the disc starts with")
    s.set_defaults(func=cmd_import_psd)

    s = sub.add_parser("convert-chapter-menu", parents=[common],
                       help="make a title's generated chapter menu ordinary menus, one a page, "
                            "to edit element by element (they no longer follow the chapters)")
    s.add_argument("project", help=proj_help)
    s.add_argument("--title", required=True, help="id of the title whose chapter menu it is")
    s.set_defaults(func=cmd_convert_chapter_menu)

    s = sub.add_parser("design", parents=[common],
                       help="make the disc's menus from a design, with pictures taken from its videos")
    s.add_argument("what", choices=["list", "make", "change"],
                   help="list the designs; make the menus of one; change menus that are there to one, "
                        "with their words and buttons")
    s.add_argument("project", nargs="?", help=proj_help)
    s.add_argument("--design", metavar="ID",
                   help="the design (make: default the one that suits the pictures best; change: default "
                        "the one it has, set again)")
    s.add_argument("--occasion", choices=["recital", "wedding", "travel", "birthday", "graduation", "film",
                                          "sport", "seasons", "company"],
                   help="what the disc is for: the best of the designs made for it")
    s.add_argument("--heading", metavar="TEXT",
                   help="the large words (default: the only title's name, else the disc's)")
    s.add_argument("--sub", metavar="TEXT", help="the small line under them (default: none)")
    s.add_argument("--lang", choices=["en", "ja"],
                   help="the language of the buttons (default: that of the names)")
    s.add_argument("--menu", metavar="ID",
                   help="change: the menu; those made with it change too (default: the first with a design)")
    s.add_argument("--only", action="store_true", help="change: this menu alone")
    s.add_argument("--no-chapters", action="store_true", help="make: no chapter pages")
    s.set_defaults(func=in_2_0("design"))

    s = sub.add_parser("simulate", parents=[common],
                       help="press remote-control keys on the project (no encoding)")
    s.add_argument("project", help=proj_help)
    s.add_argument("--keys", default="",
                   help="comma-separated keys: up, down, left, right, enter, menu, title, "
                        "next, prev, play, end, timeout, return, angle, select:<button>, "
                        "a number, "
                        "seek:<seconds> (into the title: its buttons answer then)")
    s.add_argument("--simple-layout", action="store_true",
                   help="lay buttons out in a column instead of measuring the labels "
                        "(no ffmpeg needed; arrow keys may differ from the disc)")
    s.set_defaults(func=cmd_simulate)

    def build_opts(sp):
        sp.add_argument("--fast", action="store_true",
                        help="quicker encoding: 1 pass on a DVD (default 2), a faster preset on "
                             "a Blu-ray or the web version")
        sp.add_argument("--keep-work", action="store_true",
                        help="keep intermediate files (.work/) after success")
        sp.add_argument("--no-cache", action="store_true",
                        help="encode everything again (default: reuse unchanged titles and "
                             "menus from <project>/.oncemore-cache)")
        sp.add_argument("--at", metavar="HH:MM",
                        help="start at this time of day (24-hour; tomorrow when it has gone "
                             "by), after checking the project now")
        sp.add_argument("--try", action="store_true",
                        help="try the disc when it is made (`oncemore try`); ends with 5 when faults are found")
        sp.add_argument("--no-try", action="store_true",
                        help="do not try it (as when --try is not given)")

    def request_opts(sp):
        sp.add_argument("--request", help="build a confirmed build request (request.json) instead "
                                          "of a project")
        sp.add_argument("--confirm", help="the token `oncemore request` gave for that request")

    s = sub.add_parser("request", parents=[common],
                       help="check a build request (titles, chapters, menu texts, subtitles) and "
                            "give the token that confirms it")
    s.add_argument("request", help="the request file (oncemore/build-request@1)")
    s.set_defaults(func=cmd_request)

    s = sub.add_parser("build", parents=[common],
                       help="author VIDEO_TS (or a Blu-ray BDMV) into a directory")
    s.add_argument("project", nargs="?", help=proj_help)
    request_opts(s)
    s.add_argument("-o", "--output", required=True, help="output directory")
    s.add_argument("--format", choices=["dvd", "bluray", "web", "avchd", "uhd"],
                   help="dvd = VIDEO_TS; bluray = BDMV in HD; web = a folder a browser plays "
                        "as the disc (index.html, MP4 titles, the menus); avchd = the Blu-ray "
                        "as PRIVATE/AVCHD/BDMV for an SD card or USB stick; uhd = a 4K "
                        "Blu-ray's BDMV (experimental: not every player reads it). Default: "
                        "the project's disc.format (dvd unless it says bluray)")
    build_opts(s)
    s.set_defaults(func=cmd_build)

    s = sub.add_parser("export-mp4", parents=[common],
                       help="the titles as MP4 to share, with their chapters: one file per "
                            "title, or the whole show joined in one")
    s.add_argument("project", nargs="?", help=proj_help)
    request_opts(s)
    s.add_argument("-o", "--output", required=True,
                   help="a folder (one <title id>.mp4 per title), or with --joined the .mp4 file")
    s.add_argument("--joined", action="store_true",
                   help="one MP4 of the titles one after another, a chapter at each of their "
                        "chapters (the first named after the title)")
    s.add_argument("--title", action="append", metavar="ID",
                   help="only this title (again for more, in that order; default: all)")
    s.add_argument("--fast", action="store_true", help="a faster x264 preset")
    s.add_argument("--keep-work", action="store_true",
                   help="keep intermediate files after success")
    s.set_defaults(func=cmd_export_mp4)

    s = sub.add_parser("iso", parents=[common], help="build and write an ISO image")
    s.add_argument("project", nargs="?", help=proj_help)
    request_opts(s)
    s.add_argument("-o", "--output", required=True, help="output .iso file")
    s.add_argument("--iso-tool", default="auto",
                   choices=["auto", "builtin", "hdiutil", "genisoimage", "mkisofs", "xorriso"],
                   help="auto = the built-in writer (UDF 1.02 + ISO 9660, nothing to install)")
    s.add_argument("--build-dir", help="where to author VIDEO_TS or BDMV (default: next to the ISO)")
    s.add_argument("--format", choices=["dvd", "bluray", "avchd", "uhd"],
                   help="dvd, bluray: a Blu-ray image (UDF 2.50, built-in writer), avchd: AVCHD "
                        "on a Blu-ray disc, in an image to burn, or uhd: a 4K Blu-ray image "
                        "(experimental). Default: the project's disc.format")
    build_opts(s)
    s.set_defaults(func=cmd_iso)

    s = sub.add_parser("batch", parents=[common],
                       help="one verified DVD image per row of a CSV, from a template "
                            "project, with a manifest")
    s.add_argument("template", help="the template project (file or directory); {{column}} "
                                    "in its texts takes each row's value")
    s.add_argument("sessions", help="CSV with a header row and a `name` column (each "
                                    "image is <name>.iso)")
    s.add_argument("-o", "--output", required=True,
                   help="folder for the images and manifest.json")
    s.add_argument("--fast", action="store_true", help="1-pass encoding (default 2)")
    s.add_argument("--no-cache", action="store_true",
                   help="encode everything again (default: reuse the template's cache)")
    s.set_defaults(func=cmd_batch)

    s = sub.add_parser("queue", parents=[common],
                       help="build several projects one after another, each into its own "
                            "output folder as the app's Build does")
    s.add_argument("projects", nargs="+", metavar="project", help=proj_help)
    s.add_argument("--kind", choices=["iso", "folder"], default="iso",
                   help="iso = a disc image (default); folder = VIDEO_TS or BDMV")
    s.add_argument("--format", choices=["dvd", "bluray", "avchd", "uhd", "web", "mp4"],
                   help="the same for every project (default: each project's disc.format)")
    s.add_argument("--fast", action="store_true", help="quicker encoding, as build --fast")
    s.add_argument("--no-cache", action="store_true", help="encode everything again")
    s.set_defaults(func=cmd_queue)

    # (2.0: the disc is tried)
    s = sub.add_parser("try", parents=[common],
                       help="try a disc: press its keys and read it to its end, and say what is wrong "
                            "(nothing on it changes)")
    s.add_argument("path", help="a disc image, a folder with VIDEO_TS or BDMV, or a disc in the drive")
    s.add_argument("--project", metavar="PROJECT",
                   help="the project it was made from: what comes is compared with what the project asks for")
    s.add_argument("--every-picture", action="store_true",
                   help="open every picture too, not only the first, the last and each chapter's (slow)")
    s.add_argument("--save", metavar="FILE", help="write the report as one HTML file with its pictures inside")
    s.set_defaults(func=in_2_0("try"))

    s = sub.add_parser("burn", parents=[common], help="write a disc image to a blank DVD or BD")
    s.add_argument("iso", help="the .iso made by `oncemore iso`, or a finished disc's folder "
                                "(VIDEO_TS or BDMV): its image is made first, beside it")
    s.add_argument("--device", action="append",
                   help="disc writer (macOS: as `hdiutil burn -list` names it; "
                        "elsewhere e.g. /dev/sr0; default: the first one). Again for more "
                        "writers: the image is burned on all of them at the same time")
    s.add_argument("--layer-break", default="auto", type=_layer_break_arg,
                   help="dual-layer disc: the sector where the second layer starts "
                        "(as `oncemore iso` reports it), auto (the first chapter that can be "
                        "one) or none")
    s.add_argument("--speed", metavar="SPEED",
                   help="max, or a speed from 1 (times the disc's base speed, passed to the "
                        "burner's own speed option). Default: the "
                        "writer chooses. A lower speed is often more reliable on cheap blanks")
    s.add_argument("--copies", type=_copies_arg, default=1, metavar="N",
                   help="burn N discs of the image, one after another; between them it waits "
                        "for you to put in a blank disc and press Return (needs a terminal)")
    s.add_argument("--auto", action="store_true",
                   help="with --copies: start each copy by itself once a blank disc is in (it "
                        "tries every few seconds, for up to 30 minutes), without Return")
    s.add_argument("--test", action="store_true",
                   help="a test write: the whole burn with the laser off, nothing written "
                        "(macOS, hdiutil -testburn; DVD-R blanks, most others refuse it)")
    s.add_argument("--at", metavar="HH:MM",
                   help="start at this time of day (24-hour; tomorrow when it has gone by). "
                        "Keep the Mac awake until then, e.g. caffeinate -i oncemore burn ...")
    s.add_argument("--try", action="store_true",
                   help="try the image first (it is, unless --no-try is given; an image already tried is "
                        "not tried again)")
    s.add_argument("--no-try", action="store_true", help="burn without trying the image first")
    s.add_argument("--burn-anyway", action="store_true",
                   help="burn even when faults are found (without it nothing is burned then, and it "
                        "ends with 5)")
    s.set_defaults(func=cmd_burn)

    s = sub.add_parser("disc-image", parents=[common],
                       help="an image (.iso) of a finished disc's folder (VIDEO_TS or BDMV), every file as it is")
    s.add_argument("disc", help="the folder with VIDEO_TS or BDMV in it, or one of these")
    s.add_argument("-o", "--output", metavar="FILE", help="the image (default: beside the folder, under its name)")
    s.add_argument("--label", metavar="NAME", help="the disc's name (default: the folder's)")
    s.add_argument("--check", action="store_true",
                   help="only say whether all of the disc is there and which blank disc it fits")
    s.set_defaults(func=in_2_0("disc-image"))

    s = sub.add_parser("clean", parents=[common],
                       help="delete the encode cache (<project>/.oncemore-cache)")
    s.add_argument("project", help=proj_help)
    s.set_defaults(func=cmd_clean)

    s = sub.add_parser("cache", parents=[common],
                       help="what the encode cache holds and its limit (50 GB per project "
                            "unless set); --clear deletes it, --limit sets the limit")
    s.add_argument("project", nargs="?", help=proj_help)
    s.add_argument("--clear", action="store_true", help="delete the project's cache (as `clean`)")
    s.add_argument("--limit", metavar="GB",
                   help="keep at most this many GB per project (0: no limit; default: 50)")
    s.set_defaults(func=cmd_cache)

    s = sub.add_parser("scenes", parents=[common],
                       help="find the scene changes (cuts) in a video: chapter suggestions")
    s.add_argument("video")
    s.add_argument("--sensitivity", choices=sorted(scenes.SENSITIVITY), default="medium",
                   help="how small a change counts as a cut (default medium)")
    s.add_argument("--threshold", type=float, metavar="0.05-0.95",
                   help="instead of --sensitivity: the scene score a cut is over (lower finds "
                        "smaller changes; high is 0.2, medium 0.35, low 0.5)")
    s.add_argument("--min-gap", type=float, default=10.0, metavar="SECONDS",
                   help="the least time between two cuts, 1 or more (default 10)")
    s.set_defaults(func=cmd_scenes)

    s = sub.add_parser("chapters", parents=[common],
                       help="chapters where a recording falls silent, named from a list "
                            "(.xlsx or .csv), with a menu of the names")
    s.add_argument("project", nargs="?", help=proj_help)
    s.add_argument("--names", metavar="FILE", help="the names in order: .xlsx or .csv, "
                   "the column headed チーム名 (or Name), else the first column")
    s.add_argument("--title", help="the title holding the recording (default the first)")
    s.add_argument("--silence", type=float, default=5.0, metavar="SECONDS",
                   help="how long a pause between two acts lasts at least (default 5)")
    s.add_argument("--noise", type=float, default=-40.0, metavar="DB",
                   help="quieter than this counts as silence (default -40 dB)")
    s.add_argument("--preroll", type=float, default=1.0, metavar="SECONDS",
                   help="start each chapter this long before the sound comes back (default 1)")
    s.add_argument("--marker", metavar="SOUND",
                   help="instead of silences: a sound played before every act (the music of an "
                        "attack video), as a file; each play starts an act")
    s.add_argument("--marker-from", metavar="TIME",
                   help="instead of a file: the jingle as it plays in the recording, from this "
                        "time (e.g. 12:30)")
    s.add_argument("--marker-length", type=float, default=8.0, metavar="SECONDS",
                   help="how much of the recording from --marker-from is the jingle (default 8)")
    s.add_argument("--match", type=float, default=0.6, metavar="0-1",
                   help="how closely a play must match the marker (default 0.6)")
    s.add_argument("--marker-at", choices=["start", "end"], default="start",
                   help="the act starts where the marker starts (default) or after it")
    s.add_argument("--first-at-play", action="store_true",
                   help="with --marker or --marker-from: the first name is at the first play "
                        "of the jingle, not at the recording's start; the part before it is "
                        "a chapter with no name and no button")
    s.add_argument("--menu-id", help="the menu of names (default program; program_<title> "
                                    "when program is another title's)")
    s.add_argument("--edge", type=float, default=1.0, metavar="SECONDS",
                   help="a pause or a jingle this close to the start or the end of the "
                        "recording starts no act, 0 or more (default 1)")
    s.add_argument("--edge-start", type=float, metavar="SECONDS",
                   help="as --edge, for the start only (the announcements before the "
                        "curtain), 0 or more (default --edge)")
    s.add_argument("--edge-end", type=float, metavar="SECONDS",
                   help="as --edge, for the end only, 0 or more (default --edge)")
    s.add_argument("--menu-option", action="append", metavar="KEY=VALUE",
                   help="the menu of names: playall_label, prev_label, next_label, "
                        "label_format ({n} the number, {name} the name; default "
                        "\"{n:02d}  {name}\"), background_color, highlight_color, "
                        "select_color, text_color (#RRGGBB), per_page (2 to 24, default "
                        "12), columns (1 to 3, default 2), heading (default the disc's "
                        "label), heading_size (2 to 48, default 36); again for each")
    s.add_argument("--no-menu", action="store_true",
                   help="the chapters and their names only: no menu of names, the disc's "
                        "first play and the title's end action left (a chapter menu made "
                        "from the names, auto_chapter_menu, and a top menu of one's own)")
    s.add_argument("--write", action="store_true",
                   help="write the chapters and the menu into the project (else only show them)")
    s.add_argument("--template", metavar="FILE.xlsx",
                   help="write an Excel template for the names and stop")
    s.set_defaults(func=cmd_chapters)

    s = sub.add_parser("transcode", parents=[common],
                       help="encode titles now; the next build or iso reuses them")
    s.add_argument("project", help=proj_help)
    s.add_argument("--title", action="append", metavar="ID",
                   help="only this title (repeat for several; default: all)")
    s.add_argument("--fast", action="store_true",
                   help="1-pass encoding (use the same choice as the build)")
    s.add_argument("--status", action="store_true",
                   help="only show which titles are transcoded")
    s.set_defaults(func=cmd_transcode)

    s = sub.add_parser("preview-menu", parents=[common], help="render a menu to PNG")
    s.add_argument("project", help=proj_help)
    s.add_argument("--menu", help="menu id (default: the first-play/root menu)")
    s.add_argument("-o", "--output", required=True, help="output .png")
    s.add_argument("--button", help="button to show highlighted (default: first)")
    s.add_argument("--state", choices=["highlight", "select", "normal"], default="highlight")
    s.add_argument("--outline", action="store_true", help="draw every button's hit area")
    s.add_argument("--keep-work", action="store_true")
    s.set_defaults(func=cmd_preview)

    s = sub.add_parser("print-files", parents=[common],
                       help="a case insert (jacket) and a disc label as PDF files to print, "
                            "in the project's exports/")
    s.add_argument("project", help=proj_help)
    s.add_argument("--only", choices=["jacket", "label"], help="only this one (default: both)")
    s.add_argument("--case", choices=["dvd", "bluray"],
                   help="the case's size (default: the project's format)")
    s.add_argument("--paper", choices=["a4", "letter"], default="a4",
                   help="the paper printed on (default a4)")
    s.add_argument("-o", "--output", metavar="DIR", help="the folder (default <project>/exports)")
    s.set_defaults(func=cmd_print_files)

    s = sub.add_parser("import-disc", parents=[common],
                       help="a DVD's or a Blu-ray's titles (its folder or an .iso) as titles of a "
                            "project, with their chapters")
    s.add_argument("disc", help="a VIDEO_TS or BDMV folder, a folder holding one, or an .iso")
    s.add_argument("project", nargs="?", default=".",
                   help="the project (made when the folder has none; default: current folder)")
    s.add_argument("--title", type=int, action="append", metavar="N",
                   help="only this title, as players number them (repeat for several)")
    s.add_argument("--list", action="store_true", help="only list the disc's titles")
    s.add_argument("--menus", action="store_true",
                   help="bring the disc's menus too, their buttons doing what they did (2.0)")
    s.set_defaults(func=cmd_import_disc)

    s = sub.add_parser("import-chapters", parents=[common],
                       help="a title's chapters and their names from a chapter file: "
                            "HH:MM:SS.mmm lines, CHAPTER01= text or Matroska XML")
    s.add_argument("project", help=proj_help)
    s.add_argument("file", help="the chapter file (.txt or .xml)")
    s.add_argument("--title", metavar="ID", help="the title (default: the project's only one)")
    s.add_argument("--format", choices=["auto", "text", "ogm", "xml"], default="auto",
                   help="the file's form (default: told from its text)")
    s.set_defaults(func=cmd_import_chapters)

    s = sub.add_parser("export-chapters", parents=[common],
                       help="a title's chapters and their names as a chapter file")
    s.add_argument("project", help=proj_help)
    s.add_argument("--title", metavar="ID", help="the title (default: the project's only one)")
    s.add_argument("--format", choices=["text", "ogm", "xml"],
                   help="text (HH:MM:SS.mmm name), ogm (CHAPTER01=) or xml (Matroska); "
                        "default: xml for -o *.xml, else text")
    s.add_argument("-o", "--output", metavar="FILE", help="the file (default: print it)")
    s.set_defaults(func=cmd_export_chapters)

    s = sub.add_parser("gui", parents=[common], help="open the authoring GUI in your browser")
    s.add_argument("project", nargs="?", default=".",
                   help="project folder (created if missing; default: current folder)")
    s.add_argument("--port", type=int, default=0, help="port (default: any free port)")
    s.add_argument("--no-browser", action="store_true", help="only print the URL")
    s.set_defaults(func=cmd_gui)

    s = sub.add_parser("doctor", parents=[common], help="check external tools")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("contract", parents=[common],
                       help="print the machine-readable contract (JSON)")
    s.set_defaults(func=cmd_contract)

    s = sub.add_parser("template", parents=[common],
                       help="project templates: a project's menus, settings and title slots "
                            "without its recordings")
    tsub = s.add_subparsers(dest="template_command", metavar="<action>")
    tsub.required = True
    t = tsub.add_parser("save", parents=[common], help="save a project as a template")
    t.add_argument("project", help=proj_help)
    t.add_argument("name", help="the template's name")
    t = tsub.add_parser("new", parents=[common], help="a new project from a template")
    t.add_argument("name", help="the template (its id, as `template list` shows)")
    t.add_argument("folder", help="the new project's folder (created if missing)")
    t.add_argument("--force", action="store_true", help="overwrite a project in the folder")
    tsub.add_parser("list", parents=[common], help="the project templates")
    t = tsub.add_parser("rename", parents=[common], help="rename a template")
    t.add_argument("name", help="the template's id")
    t.add_argument("new_name")
    t = tsub.add_parser("delete", parents=[common], help="delete a template")
    t.add_argument("name", help="the template's id")
    t = tsub.add_parser("import", parents=[common],
                        help="bring parts of a template into a project (default: its menus)")
    t.add_argument("project", help=proj_help)
    t.add_argument("name", help="the template's id")
    t.add_argument("--menus", action="store_true",
                   help="its menus, with their files (an id the project has is renamed <id>-2)")
    t.add_argument("--disc", action="store_true",
                   help="its disc settings: first play, theme, font, thumbnail offset, "
                        "subtitle style, sound, the look of the chapter menus")
    t.add_argument("--titles", action="store_true",
                   help="its titles' end action, Menu key, chapter menu and web quality, on "
                        "the project's titles of the same id")
    s.set_defaults(func=cmd_template)

    s = sub.add_parser("mcp", parents=[common],
                       help="serve oncemore's tools to AI assistants (MCP over stdio)")
    s.add_argument("--root", action="append", metavar="DIR",
                   help="a folder the assistant may use, with everything in it (repeat for "
                        "several; default: your home folder)")
    s.set_defaults(func=cmd_mcp)
    return p


def main(argv=None):
    args = make_parser().parse_args(argv)
    rep = Reporter(json_mode=getattr(args, "json", False), verbose=getattr(args, "verbose", False))
    # (Ctrl-C: the programs started are stopped, the build's partial output
    # removed on the way out, and any program left is stopped here: §188)
    token = tools.CancelToken()
    try:
        with tools.cancellable(token):
            return args.func(args, rep)
    except ProjectError as e:
        rep.error(e.message, e.hint, issues=e.issues)
        return e.exit_code
    except OncemoreError as e:
        rep.error(e.message, e.hint, **e.details)
        return e.exit_code
    except KeyboardInterrupt:
        token.cancel()
        rep.error("interrupted")
        return 130
    except OSError as e:
        cause = tools.os_failure(e)          # (a full disk, a file gone: §198)
        if cause is None:
            raise
        rep.error(cause.message, cause.hint)
        return cause.exit_code


if __name__ == "__main__":
    sys.exit(main())
