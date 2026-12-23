"""Builds of several projects, one after another (DECISIONS §237).

    oncemore queue <project> <project> ... [--kind iso|folder] [--format F]

Each project is built as the app's Build does it: into its own
`disc.output_folder` (`output/` in its folder unless it says another), named
after its disc, in its own authoring mode unless --format says another. One
build runs at a time; a project that fails does not stop the ones after it,
and the result lists each project with its outcome. The app's queue
(Build > Add to queue) runs the same builds through `build_output`.
"""

import os

from . import build, burn, tools, web
from .errors import Cancelled, OncemoreError, ProjectError, coded
from .project import load_project, output_name, resolve_project_path

KINDS = ("iso", "folder")
FORMATS = ("dvd", "bluray", "web", "mp4")


def output_dir(base_dir, disc):
    """Where a project's builds go: disc.output_folder (relative to the
    project folder, or a full path; DECISIONS §200), else output/."""
    folder = disc.get("output_folder") if isinstance(disc, dict) \
        else getattr(disc, "output_folder", None)
    if not folder:
        return os.path.join(base_dir, "output")
    return os.path.normpath(os.path.join(base_dir, os.path.expanduser(folder)))


def build_output(project, kind, fmt, rep, fast=False, cache=True, device=None, joined=False):
    """Build `project` as the app's Build does: kind "iso", "folder" or
    "disc" (built and burned), fmt "dvd", "bluray", "web" or "mp4" (None:
    the project's disc.format), into its output folder."""
    outdir = output_dir(project.base_dir, project.disc)
    fmt = fmt or project.disc.format
    # (only when there is one: a burn as before 1.6.7 is called as it was)
    speed = {"speed": project.disc.burn_speed} if project.disc.burn_speed else {}
    # (named after the disc as written when its label is Japanese; §193)
    name = output_name(project.disc)
    if fmt == "mp4":
        return web.export_mp4(project, os.path.join(outdir, f"{name}.mp4" if joined
                                                     else f"{name}_mp4"),
                              rep, joined=joined, fast=fast)
    if fmt == "web":
        return web.build_web(project, os.path.join(outdir, f"{name}_web"), rep, fast=fast)
    if fmt == "bluray" and kind == "folder":
        return build.build_bluray(project, os.path.join(outdir, f"{name}_BD"),
                                  rep, fast=fast, cache=cache)
    if fmt == "bluray":
        res = build.build_bluray_iso(project, os.path.join(outdir, f"{name}_BD.iso"), rep,
                                     fast=fast, cache=cache)
        if kind == "disc":
            res.update(burn.burn(res["iso"], rep, device=device,
                                 log=os.path.join(outdir, "burn.log"), layer_break=None,
                                 **speed))
        return res
    if kind in ("iso", "disc"):
        res = build.build_iso(project, os.path.join(outdir, f"{name}.iso"),
                              rep, fast=fast, cache=cache)
        if kind == "disc":
            lb = (res.get("layer_break") or {}).get("sector")
            res.update(burn.burn(res["iso"], rep, device=device,
                                 log=os.path.join(outdir, "burn.log"), layer_break=lb,
                                 **speed))
        return res
    return build.build(project, os.path.join(outdir, name), rep, fast=fast, cache=cache)


def output_of(res):
    """The file or folder a build made (what the app shows and reveals)."""
    if not isinstance(res, dict):
        return None
    for k in ("index", "mp4", "iso", "video_ts", "bdmv", "web"):
        if res.get(k):
            return res[k]
    return None


def run(projects, rep, kind="iso", fmt=None, fast=False, cache=True):
    """Build each project in turn. Returns {"builds": [...], "failed": n};
    each build is {"project", "ok", "output"} or {"project", "ok": false,
    "error", "code"}. Stopping (Ctrl-C) stops the queue, not only one build."""
    if kind not in KINDS:
        raise OncemoreError(f"kind must be one of {', '.join(KINDS)}")
    if fmt is not None and fmt not in FORMATS:
        raise OncemoreError(f"format must be one of {', '.join(FORMATS)}")
    if not projects:
        raise OncemoreError("give at least one project")
    paths = []
    for p in projects:
        path = resolve_project_path(p)
        if not os.path.isfile(path):
            raise ProjectError(f"Project file not found: {path}", code="project_not_found",
                               params={"file": path})
        paths.append(path)
    builds = []
    for n, path in enumerate(paths, 1):
        rep.step("queue", f"Project {n} of {len(paths)}: {os.path.dirname(path)}",
                 item=os.path.dirname(path))
        entry = {"project": os.path.dirname(path)}
        try:
            project = load_project(path, fmt=fmt)
            res = build_output(project, kind, fmt, rep, fast=fast, cache=cache)
            entry.update(ok=True, output=output_of(res), result=res)
        except Cancelled:
            raise
        except ProjectError as e:
            entry.update(ok=False, error=e.message, issues=e.issues, **coded(e))
        except (OncemoreError, OSError) as e:
            # (an error of the disk is that project's own: the next ones are still built; §517)
            e = e if isinstance(e, OncemoreError) else tools.os_failure(e) or OncemoreError(str(e))
            entry.update(ok=False, error=e.message, **coded(e))
        if not entry["ok"]:
            rep.warn(f"{entry['project']}: {entry['error']}")
        builds.append(entry)
    return {"builds": builds, "failed": sum(1 for b in builds if not b["ok"])}
