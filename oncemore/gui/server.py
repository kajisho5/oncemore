"""`oncemore gui`: a local web app on top of the CLI core.

Python standard library only. The server listens on 127.0.0.1, serves the
single-page app from ./static and a small JSON API. Every API call must carry
the per-launch token (X-Oncemore-Token) and a Host header naming this server,
so other web pages cannot drive it (CSRF / DNS rebinding). Files are only
read or written inside the project directory.

API (all JSON unless noted):
  GET  /api/state                    project JSON, paths, media list, tools
  PUT  /api/project                  save the project; returns validation issues
                                     (dir + rev as /api/state gave them: 409 when the
                                     file is another project's or was changed since)
  POST /api/new                      create a project (empty, sample or player test)
  POST /api/validate                 full check incl. media probe and size plan
  POST /api/menu_check               the menus laid out as built: texts and buttons off the
                                     picture or outside the title-safe area (warnings),
                                     buttons that overlap (issues), with the rev checked
  POST /api/upload?name=FILE         raw body -> media/FILE
  POST /api/link_media               {path}: a file kept where it is, linked into media/
  POST /api/join                     {paths}: the clips of one title joined from them, and notes
  POST /api/paste                    {payload, project, menu?}: what another project copied, pasted
  GET  /api/probe?path=REL           duration, size, streams of a media file
  GET  /api/frame?path=REL&t=S&w=W   JPEG frame (any codec ffmpeg reads)
  GET  /api/file?path=REL            raw file (backgrounds in the menu editor)
  POST /api/preview                  exact menu render (PNG, data URL) + hit areas
  POST /api/build                    start iso/folder build -> job id
  GET  /api/jobs/ID?since=N          job events (same objects as --json), the time
                                     gone by and the estimate of the time left
  POST /api/job/cancel               stop the job running (its programs too)
                                     (/api/state names the job running, if any)
  GET  /api/queue                    the queue of builds (Build > Add to queue)
  POST /api/queue                    {path?, kind, format?, fast, no_cache, joined}: add one
                                     (queue_move {id, step}, queue_remove, queue_cancel
                                     {id}, queue_clear: the finished ones off the list)
  POST /api/reveal                   show a file in Finder / the file manager
  POST /api/media_remove             move an unused media file to removed/ in the project
  POST /api/media_restore            move it back from there (Undo)
  POST /api/clips                    a title made of clips: lengths + joined preview
  POST /api/routing                  a menu's computed remote-control routing
  POST /api/transcode                encode titles now (job), ahead of the build
  POST /api/slideshows               render slideshows now (job): {titles?}
  POST /api/encode_status            which titles are already transcoded
  POST /api/copy_check               {title}: whether its picture can go on a Blu-ray as it is
  GET  /api/waveform?path=REL&w&h&s  the sound of a file (stream s) as a PNG
  POST /api/scenes                   the scene changes of a file (chapter suggestions)
  POST /api/sound_levels             how loud a file's sound is: LUFS, LU and dBTP (§480)
  POST /api/stop                     {stop_id}: stop a scene detection, a measuring, an exact
                                     preview or a check asked with that `stop_id` (its programs too; §289);
                                     one not asked yet starts stopped if asked within 60 s (§385)
  POST /api/update_check             the latest release on GitHub (only when asked: Help menu)
  POST /api/update_download          download its zip for this Mac to Downloads (checked)
  GET  /api/update_status            that download's progress; POST /api/update_reveal shows it
  GET  /api/update_prefs             the check at start: answered?, on?, the version skipped
  POST /api/update_prefs             {at_start?: bool, skip?: version or null}
  POST /api/update_start_check       the check at start: only when it is on, once a launch,
                                     once a day (§372); a failure is said as failed, quietly
  POST /api/names?name=F.xlsx        raw body: the names of an Excel or CSV list
  POST /api/chapters_plan            chapters at the pauses (or a jingle's plays) of a
                                     title, named from a list, with a menu of the names
                                     (`plan`: an id; /api/chapters_plan_cancel stops it)
  POST /api/names_menu_remake        the menu of names made again from the title's chapters
  POST /api/names_menu_preview       the first page of that menu of names, rendered
  GET  /api/recent                   recently opened project folders
  GET  /api/dirs?path=ABS            the folders in a folder (folder chooser), with &files=any its files;
                                     &files=iso: and the disc images in it
                                     (a file's path: its folder, and `named`)
  GET  /api/disc_image?path=P        a disc image's size and kind (DVD or Blu-ray)
  GET  /api/drives                   the disc writers the system reports
  POST /api/burn_image               burn a disc image already made (job; File >
                                     Burn disc image), again for each copy; `test`,
                                     `wait_blank`, `at`; one job per writer, several
                                     writers at once (DECISIONS §231-§233);
                                     `copies`, `target` kept for a page opened
                                     again while it runs (§279)
  POST /api/switch                   open another project folder (or make one)
  GET  /api/font_faces?path=REL      the faces of a font's family (bold, italic)
  GET  /api/settings                 this computer's settings (the media cache folder)
  PUT  /api/settings                 choose the media cache folder (null: in the project)
  GET  /api/prefs                    the app's preferences (language, theme, panel sizes)
  POST /api/prefs                    change some of them ({name: value}; null removes)
  POST /api/save_as                  copy the project folder elsewhere and open it
  POST /api/export                   a frame, a menu, subtitles, a title's chapters (§249), a
                                     jacket or a label as a file in exports/
  POST /api/chapter_file?title=ID    raw body: a chapter file's chapters on the title's frames
  GET  /api/disc_titles?path=        a DVD's titles (VIDEO_TS folder or .iso; File > Import from disc)
  POST /api/import_disc              its chosen titles copied into media/ and added to the project
  GET  /api/project_templates        the project templates (File > Save project as template)
  POST /api/save_project_template    save the project as one; rename_ / delete_project_template
  POST /api/import_template          parts of one into the project (write: false shows what)
"""

import base64
import contextlib
import copy
import dataclasses
import hashlib
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources

from .. import (__version__, build, buildqueue, burn, clipboard, clips, encode, encodepresets, graph, later, namelist,
               navscript, png4, presets, projecttemplates, scaffold, silencechapters, simulate, slideshow, scenes,
               schemalite, settings, soundlevels, space, subtitles, templates, testdisc, tools, userstyles, usertemplates,
               web, writes)
from ..errors import Cancelled, OncemoreError, ProjectError, coded
from ..project import (PROJECT_FILENAME, Adjust, build_project, clip_starts, input_limits,
                       output_name, parse_time, read_json, slide_at, source_at, whole)
from ..report import Eta, Reporter
from ..writes import BACKUP_RE, backup_order, beside, numbered

MEDIA_EXT = {
    "video": {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".mpg", ".mpeg", ".mts", ".m2ts",
              ".ts", ".webm", ".wmv", ".dv", ".vob", ".mxf", ".m2v"},
    "audio": {".wav", ".aif", ".aiff", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".ac3", ".dts", ".opus",
              ".mp2", ".mpa", ".wma"},
    "image": {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".gif", ".tga"},
    "subtitle": {".srt", ".vtt", ".ass", ".ssa", ".txt", ".scc"},
    "font": {".ttf", ".otf", ".ttc"},
    "design": {".psd", ".psb"},
}
# pictures a browser does not draw: sent to the editor as PNG
UNDRAWN_IMAGES = {".tif", ".tiff", ".tga"}
SKIP_DIRS = {"output", "exports", ".work", "__pycache__", "node_modules"}
REMOVED_DIR = "removed"      # media taken out of the project (only at its top: §174)


def media_kind(name):
    ext = os.path.splitext(name)[1].lower()
    for kind, exts in MEDIA_EXT.items():
        if ext in exts:
            return kind
    return None


def safe_name(name):
    base = whole(os.path.basename(name.replace("\\", "/")))
    base = re.sub(r"[^\w.\- ()぀-ヿ一-鿿]", "_", base).strip(" .")
    return base or "file"


def busy(kind):
    """Refuse a job while another runs, naming the one that runs (§198)."""
    if kind == "transcode":
        raise OncemoreError("a transcode is already running", code="busy_transcode")
    if kind == "slideshows":
        raise OncemoreError("slideshows are being rendered", code="busy_slideshows")
    if kind == "burn_image":
        raise OncemoreError("a burn is already running", code="busy_burn")
    if kind == "disc":
        raise OncemoreError("a build and burn is already running", code="busy_build_burn")
    raise OncemoreError("a build is already running", code="busy")


def render_slideshows(project, rep, ids=None):
    """Render the project's slideshows (all, or those `ids` names) that are
    not rendered yet, one after another, each reported as a step of
    "slideshow" with its progress (DECISIONS §281)."""
    shows = [t for t in project.titles if t.slideshow and (ids is None or t.id in ids)]
    unknown = set(ids or []) - {t.id for t in shows}
    if unknown:
        raise OncemoreError(f"no slideshow title {sorted(unknown)[0]!r}")
    for t in shows:
        slideshow.apply(t, project.disc_for(t), encode.probe)      # (fitted to its music)
    rep.work("slideshow", {t.id: t.slideshow.duration for t in shows})
    done = {}
    for t in shows:
        if slideshow.ensure(t, project.disc_for(t),
                            os.path.join(os.path.dirname(t.source), f"{t.id}.log"), rep):
            done[t.id] = "rendered"
        else:
            rep.step("slideshow", f"Slideshow '{t.id}' already rendered", item=t.id)
            rep.progress("slideshow", 1.0, t.id)
            done[t.id] = "cached"
    return {"slideshows": done}


class JobReporter(Reporter):
    """Collects the same event objects `--json` prints, and estimates the
    time the job has left (DECISIONS §188): the encoding's progress, each
    item weighted by its length (the "work" event says what is encoded), or
    a burn's own progress when nothing is encoded."""

    def __init__(self, clock=time.monotonic):
        super().__init__(json_mode=True, verbose=True)
        self.events = []
        self.lock = threading.Lock()
        self.clock = clock             # (the job's clock: its pauses not counted, §236)
        self.eta = Eta()
        self.weights = None            # (step, {item: seconds})
        self.fractions = {}

    def _emit(self, obj):
        obj = dict(obj, time=round(time.time(), 3))
        with self.lock:
            self.events.append(obj)
            self._estimate(obj, self.clock())

    def _estimate(self, obj, now):
        if obj["event"] == "work":
            self.weights = (obj["step"], dict(obj["items"]))
            return
        if obj["event"] != "progress":
            return
        if self.weights:
            step, w = self.weights
            total = sum(w.values())
            if obj["step"] != step or obj.get("item") not in w or total <= 0:
                return
            self.fractions[obj["item"]] = obj["fraction"]
            done = sum(n * self.fractions.get(k, 0.0) for k, n in w.items()) / total
        elif obj["step"] == "burn":
            done = obj["fraction"]
        else:
            return
        self.eta.update(now, done)

    def remaining(self):
        with self.lock:
            return self.eta.remaining(self.clock())


class Job:
    def __init__(self, job_id, kind):
        self.queue = None          # (the queue's entry it builds, if any: §237)
        self.run = {}              # (a burn's copies before it and the copies wanted: §279)
        self.id = job_id
        self.kind = kind
        # (Cancel: DECISIONS §188; Pause, Lower priority: §236. A burn's
        # writer keeps its priority.)
        self.token = tools.CancelToken(low=kind != "burn_image" and settings.low_priority())
        self.reporter = JobReporter(self.token.clock)
        self.done = False
        self.ok = None
        self.thread = None
        self.path = None           # (File > Burn disc image: the image)
        self.device = None         # (and the writer it names: §232)
        self.cancelled = False
        self.started = time.monotonic()
        self.ended = None


config_dir = settings.config_dir

MAC = sys.platform == "darwin"


def keep_awake():
    """macOS: keep the Mac from sleeping when idle while a job runs
    (`caffeinate -i -w <this process>`, which also ends if the server does);
    the Popen to stop at the job's end, or None (DECISIONS §187)."""
    if not MAC:
        return None
    exe = shutil.which("caffeinate") or "/usr/bin/caffeinate"
    try:
        return subprocess.Popen([exe, "-i", "-w", str(os.getpid())], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None             # (no caffeinate: the job runs all the same)


def awake_while(fn):
    """fn, run with keep_awake() held around it."""
    def run():
        awake = keep_awake()
        try:
            fn()
        finally:
            if awake is not None:
                awake.terminate()
    return run


RECENT_KEEP = 10


def recent_projects():
    """File > Open recent: project folders, newest first."""
    try:
        with open(os.path.join(config_dir(), "recent.json"), encoding="utf-8") as f:
            items = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for p in items if isinstance(items, list) else []:
        if isinstance(p, str) and os.path.isabs(p) and p not in (x["path"] for x in out):
            out.append({"path": p, "name": os.path.basename(p) or p,
                        "exists": os.path.isfile(os.path.join(p, PROJECT_FILENAME))})
    return out[:RECENT_KEEP]


def note_recent(path):
    items = [path] + [x["path"] for x in recent_projects() if x["path"] != path]
    try:
        os.makedirs(config_dir(), exist_ok=True)
        tmp = os.path.join(config_dir(), "recent.json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items[:RECENT_KEEP], f, indent=1, ensure_ascii=False)
        os.replace(tmp, os.path.join(config_dir(), "recent.json"))
    except OSError:
        pass                    # a list that cannot be written never stops opening


# Save as copies the project folder without what can be made again
SAVE_AS_SKIP = {"output", ".work", ".oncemore-cache", ".oncemore-backup", "__pycache__"}
EXPORT_DIR = "exports"
# what a title made of clips or pictures is not drawn from: what leads from it
# and from the disc to other things, its words and its further sounds (§512)
NOT_ITS_PICTURE = {"menus", "playlists", "scripts", "flowchart",
                   "first_play", "title_key", "layer_break", "rom_files", "font", "subtitle_style",
                   "theme", "chapter_menu", "output_folder",
                   "end_action", "remote_menu", "prohibit", "buttons", "button_colors", "chapters",
                   "auto_chapter_menu", "audio_tracks", "angles", "subtitles", "captions", "in", "out"}


class SaveConflict(OncemoreError):
    """A save that would replace a project file the writer did not read
    (another project, or a newer revision): answered 409, nothing written."""


class Refused(ValueError):
    """What a person gave that cannot be taken, in one sentence that says what to do: answered
    400 with a code, by which the page says it in its language (§510)."""

    def __init__(self, message, code, **params):
        super().__init__(message)
        self.code, self.params = code, params


class TooLarge(Exception):
    """A request larger than the server reads: answered 413."""

    def __init__(self, limit):
        super().__init__(f"the request is larger than {limit} bytes")
        self.limit = limit


class App:
    """State shared by request handlers."""

    FRAME_CACHE_BYTES = 64 * 2**20     # frames and waveforms kept in memory
    PROXIES_AT_ONCE = 2                # previews made at the same time (ffmpeg each)
    JOBS_KEPT = 20                     # finished jobs whose events can still be read

    def __init__(self, project_dir):
        self.token = secrets.token_urlsafe(18)
        self.port = None
        self.jobs = {}
        # (re-entrant: the queue starts its next build while it holds it)
        self.jobs_lock = threading.RLock()
        # Build > Add to queue: builds of this project or others, run one
        # after another, each as a job (DECISIONS §237); kept by the server,
        # so a page opened again shows it, while the app runs
        self.queue = []
        # (the recordings read for the names dialog, by the page's id for
        # each: closed, the dialog stops its reading; DECISIONS §204), and the
        # scene detections, exact previews and checks by their `stop_id` (§289)
        self.plans = {}
        # (a stop that came before what it stops: its stop_id and when, kept
        # for a short time, so the request that comes after it starts
        # stopped; §385)
        self.early_stops = {}
        self.levels = {}         # what was measured of each file's sound (§480)
        self.proxy_slots = threading.BoundedSemaphore(self.PROXIES_AT_ONCE)
        # Help > Check for Updates (DECISIONS §145): the release last seen, and
        # the download of its zip
        self.update_asset = None
        self.update_state = {"state": "idle"}
        self.update_lock = threading.Lock()
        # the check at start, made at most once a launch (DECISIONS §372)
        self.update_start_done = False
        # one save at a time: its revision is checked and the file replaced
        # as one step (DECISIONS §192)
        self.save_lock = threading.Lock()
        self.last_save = None      # (tag, revision) of the save written last
        # subtitle files the editor has already written in this session: the
        # first rewrite of each keeps a copy beside it
        self.subtitles_kept = set()
        self.open(project_dir)

    def candidate(self, project_dir):
        """This folder as a project, without working on it yet: what a switch
        reads and checks first, so that a folder that cannot be opened leaves
        the app on the project it has (DECISIONS §192)."""
        other = App.__new__(App)
        other.save_lock = threading.Lock()
        other.last_save = None
        other._drawtext = None
        other.open(project_dir)
        return other

    def open(self, project_dir):
        """Work on the project in this folder (File > Open project, Save as):
        everything kept about the last one is dropped."""
        self.last_save = None
        self.dir = os.path.realpath(project_dir)
        self.path = os.path.join(self.dir, PROJECT_FILENAME)
        self.probe_cache = {}
        self.frame_cache = {}
        self.frame_bytes = 0
        self.frame_lock = threading.Lock()
        self.proxies = {}          # proxy file -> {"state", "fraction", "error"}
        self.proxy_lock = threading.Lock()
        self._encoders = None
        self._drawtext = None
        self.sim_cache = {}        # menu signature -> layout / images for the simulator
        self.sim_lock = threading.Lock()
        self.menu_checked = {}     # menus' signature -> what menu_check found (§364)
        self.menu_check_lock = threading.Lock()
        self.menu_check_latest = None   # the newest check's CancelToken (§374)
        self.menu_check_newest = threading.Lock()
        self.clip_lock = threading.Lock()

    def busy(self):
        return self.running_job() is not None

    def running_job(self):
        with self.jobs_lock:
            return next((j for j in self.jobs.values() if not j.done), None)

    def running_jobs(self):
        """Every job running: one, or burns on several writers (§232)."""
        with self.jobs_lock:
            return [j for j in self.jobs.values() if not j.done]

    # -- paths -----------------------------------------------------------------
    def resolve(self, rel):
        """Absolute path for a project-relative path; refuses anything outside
        the project folder and its media cache (which may be elsewhere:
        Preferences > Media cache)."""
        if not rel:
            raise ValueError("missing path")
        full = os.path.realpath(os.path.join(self.dir, rel))
        for root in (self.dir, os.path.realpath(settings.cache_dir(self.dir))):
            if full == root or full.startswith(root + os.sep):
                return full
        # a link in the project to a recording kept elsewhere (Import >
        # Link; DECISIONS §200): the link is in the project, its file is not
        link = os.path.normpath(os.path.join(self.dir, rel))
        if link.startswith(self.dir + os.sep) and os.path.islink(link) \
                and os.path.realpath(os.path.dirname(link)).startswith(self.dir):
            return full
        raise PermissionError("path outside the project folder")

    def output_dir(self, disc=None):
        """Where the app's builds go: disc.output_folder (relative to the
        project folder, or a full path; DECISIONS §200), else output/."""
        if disc is None:
            try:
                disc = (self.load() or {}).get("disc") or {}
            except (OSError, ValueError):
                disc = {}
        return buildqueue.output_dir(self.dir, disc)

    def link_media(self, path):
        """Import > Link: a recording kept where it is, with a link to it in
        media/ (the project then needs that file there: a copy of the
        project folder carries the link, not the recording)."""
        if not os.path.isabs(path):
            raise ValueError("give the file's full path")
        full = os.path.realpath(path)
        if not os.path.isfile(full):
            raise FileNotFoundError(path)
        if not media_kind(full):
            raise Refused(f"This kind of file cannot be used: {os.path.basename(full)}",
                          "file_type", file=os.path.basename(full))
        target_dir = os.path.join(self.dir, "media")
        os.makedirs(target_dir, exist_ok=True)
        stem, ext = os.path.splitext(safe_name(os.path.basename(full)))
        dest, n = numbered(target_dir, stem, ext), 2
        # a link of that name to this file is used again, and a link whose
        # file has gone (moved or deleted) is replaced; a file is never
        # replaced (DECISIONS §208)
        while os.path.lexists(dest) and not (os.path.islink(dest) and (
                not os.path.exists(dest) or os.path.realpath(dest) == full)):
            dest, n = numbered(target_dir, stem, ext, n), n + 1
        if os.path.islink(dest) and os.path.realpath(dest) == full:
            return dest
        try:
            if os.path.islink(dest):
                tmp = beside(dest, f".{secrets.token_hex(6)}.tmp")
                os.symlink(full, tmp)
                try:
                    os.replace(tmp, dest)
                except OSError:
                    os.remove(tmp)
                    raise
                return dest
            os.symlink(full, dest)
        except OSError as e:
            raise OncemoreError(f"cannot link {os.path.basename(full)}: {e.strerror or e}",
                                hint="Import the file instead (it is copied).",
                                code="cannot_link") from e
        return dest

    def rel(self, full):
        return os.path.relpath(full, self.dir).replace(os.sep, "/")

    def media(self):
        out = []
        # (disc.output_folder in the project holds builds, not media; §206)
        built = os.path.realpath(self.output_dir())
        for root, dirs, files in os.walk(self.dir):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")
                             and not (root == self.dir and d == REMOVED_DIR)
                             and os.path.realpath(os.path.join(root, d)) != built)
            if root[len(self.dir):].count(os.sep) > 3:
                dirs[:] = []
            for f in sorted(files):
                kind = media_kind(f)
                if kind:
                    full = os.path.join(root, f)
                    try:
                        size = os.path.getsize(full)
                    except OSError:
                        # a link to a file that is gone (a drive not
                        # connected): not there, so a use of it is listed as
                        # missing; the project opens all the same (§192)
                        continue
                    item = {"path": self.rel(full), "kind": kind, "bytes": size}
                    if os.path.islink(full):
                        item["linked"] = os.path.realpath(full)     # (§200)
                    out.append(item)
        return out

    # -- project -----------------------------------------------------------------
    def load(self):
        if not os.path.isfile(self.path):
            return None
        return read_json(self.path)

    def rev(self):
        """The project file's revision: a hash of its bytes ("" without a
        file), so a change by anything (another window, the command line, an
        agent, a text editor) is a new revision."""
        return writes.rev(self.path)

    def load_rev(self):
        """The project and the revision of the bytes it was read from."""
        for _ in range(3):
            before = self.rev()
            data = self.load()
            if self.rev() == before:
                break
        return data, before

    BACKUP_DIR = ".oncemore-backup"
    BACKUP_EVERY = 300          # seconds between kept versions
    BACKUP_KEEP = 30

    def backup_dir(self):
        return os.path.join(self.dir, self.BACKUP_DIR)

    def backup(self, force=False):
        """Keep the project file as it is now (the version a save is about to
        replace), at most every BACKUP_EVERY seconds; the newest BACKUP_KEEP
        are kept."""
        return writes.backup(self.path, 0 if force else self.BACKUP_EVERY, self.BACKUP_KEEP)

    def backups(self):
        d = self.backup_dir()
        out = []
        for n in sorted((n for n in os.listdir(d) if BACKUP_RE.match(n)), key=backup_order, reverse=True) if os.path.isdir(d) else []:
            full = os.path.join(d, n)
            try:
                with open(full, encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError):
                continue
            out.append({"name": n, "time": os.path.getmtime(full), "bytes": os.path.getsize(full),
                        "label": (data.get("disc") or {}).get("label"),
                        "titles": len(data.get("titles") or []), "menus": len(data.get("menus") or [])})
        return out

    def save(self, data, rev=None, tag=None, follows=None, force=False):
        """Write the project file and return its new revision.

        `rev` is the revision the writer read (None: not said, as the
        engine's own writes); a file that is at another revision is not
        replaced (SaveConflict), unless this save `follows` the save written
        last (the page's last save on closing, sent before the answer to the
        one before it). `force` replaces whatever is there, a backup of it
        kept first. Written to a temporary file of its own and moved into
        place, so two saves never share a half-written file, and alone among
        the programs that change it (writes.py, §517)."""
        with self.save_lock, writes.alone(self.path):
            now = self.rev()
            if not now and not os.path.isdir(self.dir):
                # (moved, renamed, or its disk gone: not a change made elsewhere; §459)
                raise SaveConflict(f"the project's folder is not there any more: {self.dir}",
                                   code="project_gone", params={"dir": self.dir})
            if force:
                rev = None
            if rev is not None and rev != now and not (
                    follows and self.last_save == (follows, now)):
                raise SaveConflict(
                    "the project was changed elsewhere since this window read it",
                    code="save_conflict")
            try:
                self.backup(force=bool(force and now))
            except OSError:
                pass                # a backup that cannot be written never stops a save
            new = writes.put(self.path, data)
            self.last_save = (tag, new) if tag else None
            return new

    def check(self, data):
        """Schema + reference + file checks, never raises."""
        try:
            p = build_project(data, self.path, check_files=True)
            nav = graph.check(p, codes=True)
            return {"valid": True, "issues": [], "navigation": nav,
                    "warnings": p.warnings + [f"{n['path']}: {n['message']}" for n in nav
                                              if n["level"] == "warning"]}
        except ProjectError as e:
            return {"valid": False,
                    "issues": e.issues or [dict({"path": "", "message": e.message}, **coded(e))],
                    "warnings": []}

    def menu_check(self, data, rev=None):
        """What `validate` and `build` say of the menus as they lay them out
        (build.menu_checks): texts and buttons drawn off the picture or
        outside the title-safe area (warnings), buttons that overlap (issues).
        It draws each text with ffmpeg, so it is not part of check(): the page
        asks for it after a save, and the answer is kept for the same menus,
        disc picture, font and pictures (DECISIONS §364). One runs at a time,
        and only the newest is wanted: a newer check stops the one running,
        and a check whose project was saved again since it was read (`rev`)
        is not started; both answer {"stale": true} at once (§374). Never
        raises: what stops it is said by check() or by Check / Build."""
        none = {"issues": [], "warnings": []}
        token = tools.CancelToken()
        with self.menu_check_newest:
            if self.menu_check_latest is not None:
                self.menu_check_latest.cancel()
            self.menu_check_latest = token
        if data is None or not tools.find("ffmpeg"):
            return none
        from ..menu import find_font, menu_text
        try:
            p = build_project(data, self.path, check_files=True)
            if not p.menus:
                return none
            font = find_font(p.disc.font, menu_text(p))
            pictures = sorted({x for m in p.menus for b in m.buttons
                               for x in (b.image, b.highlight_image) if x})
            # (only what the menus are laid out from: an edit of the label,
            # the bitrate or a title's sound does not draw them again)
            key = json.dumps([[dataclasses.asdict(m) for m in p.menus],
                              [p.disc.standard, p.disc.aspect, p.disc.font],
                              font, [(x, os.path.getmtime(x) if os.path.exists(x) else None)
                                     for x in (os.path.join(self.dir, y) for y in pictures)]],
                             sort_keys=True, default=str)
            kept = self.menu_checked.get(key)
            if kept is not None:
                return kept
            with self.menu_check_lock:      # (one at a time: each runs ffmpeg per text)
                if key in self.menu_checked:
                    return self.menu_checked[key]
                if token.cancelled or (rev is not None and self.rev() != rev):
                    return dict(none, stale=True)
                try:
                    with tools.cancellable(token):
                        issues, warnings = build.menu_checks(p, font)
                except Cancelled:
                    return dict(none, stale=True)
                if len(self.menu_checked) > 16:
                    self.menu_checked.clear()
                self.menu_checked[key] = {"issues": issues, "warnings": warnings}
                return self.menu_checked[key]
        except (OncemoreError, OSError, ValueError, TypeError):
            return none

    def probe(self, full):
        key = (full, os.path.getmtime(full))
        if key not in self.probe_cache:
            info = encode.probe(full)
            info = {k: (str(v) if k in ("sar", "fps") else v) for k, v in info.items()}
            self.probe_cache[key] = info
        return self.probe_cache[key]

    def _cached(self, key):
        with self.frame_lock:
            return self.frame_cache.get(key)

    def _remember(self, key, data):
        """Keep a frame or waveform, dropping the oldest past FRAME_CACHE_BYTES."""
        with self.frame_lock:
            old = self.frame_cache.pop(key, None)
            self.frame_bytes -= len(old) if old else 0
            while self.frame_cache and self.frame_bytes + len(data) > self.FRAME_CACHE_BYTES:
                self.frame_bytes -= len(self.frame_cache.pop(next(iter(self.frame_cache))))
            self.frame_cache[key] = data
            self.frame_bytes += len(data)

    def frame(self, full, t, width):
        key = (full, os.path.getmtime(full), round(t, 2), width)
        if (hit := self._cached(key)) is not None:
            return hit
        vf = (f"scale=trunc(iw*sar/2)*2:ih,setsar=1,scale={width}:-2")
        data, err = self._grab(full, t, vf, ["-c:v", "mjpeg", "-q:v", "4"])
        if not data:
            raise OncemoreError("cannot read a frame", details={"output": tools.tail(err)})
        self._remember(key, data)
        return data

    def _grab(self, full, t, vf, codec):
        """(one picture of `full` at `t` through the filters `vf`, ffmpeg's
        last words). A time at or after the last picture (the end of the
        timeline's strip of pictures: the sound often runs a little longer
        than the picture, and the file's length is the longer) gives the
        last picture there is, not nothing (DECISIONS §193)."""
        head = [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error"]
        t = max(0.0, t)
        p = subprocess.run(head + ["-ss", f"{t:.3f}", "-i", full, "-frames:v", "1", "-vf", vf,
                                   "-f", "image2"] + codec + ["pipe:1"],
                           capture_output=True, timeout=60)
        err = p.stderr.decode("utf-8", "replace")
        if (p.returncode == 0 and p.stdout) or t <= 0:
            return (p.stdout if p.returncode == 0 else b""), err
        # nothing there: the pictures of the three seconds before the end,
        # each written over the one before, so the last is kept
        try:
            end = self.probe(full).get("duration") or t
        except OncemoreError:
            end = t
        with tempfile.TemporaryDirectory(prefix="oncemore-frame-") as d:
            out = os.path.join(d, "last.img")
            p = subprocess.run(head + ["-ss", f"{max(0.0, min(t, end) - 3):.3f}", "-i", full,
                                       "-an", "-vf", vf, "-f", "image2", "-update", "1"]
                               + codec + [out], capture_output=True, timeout=60)
            err = p.stderr.decode("utf-8", "replace") or err
            if p.returncode == 0 and os.path.isfile(out):
                with open(out, "rb") as f:
                    return f.read(), err
        return b"", err

    def adjusted(self, full, t, a, width):
        """A picture (or a video's frame at `t`) with its menu adjustments
        (project.Adjust) made as the disc makes them, as PNG."""
        key = ("adj", full, os.path.getmtime(full), round(t, 2), dataclasses.astuple(a), width)
        if (hit := self._cached(key)) is not None:
            return hit
        from ..menu import adjust_filter
        vf = f"{adjust_filter(a, ',')}scale={width}:-2,format=rgba"
        data, err = self._grab(full, t, vf, ["-c:v", "png"])
        if not data:
            raise OncemoreError("cannot adjust the picture", details={"output": tools.tail(err)})
        self._remember(key, data)
        return data

    def picture(self, full):
        """A still the browser cannot draw (TIFF, TGA), as PNG."""
        key = ("png", full, os.path.getmtime(full))
        if (hit := self._cached(key)) is not None:
            return hit
        cmd = [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-i", full,
               "-frames:v", "1", "-f", "image2", "-c:v", "png", "pipe:1"]
        p = subprocess.run(cmd, capture_output=True, timeout=60)
        if p.returncode != 0 or not p.stdout:
            raise OncemoreError("cannot read the picture",
                                details={"output": tools.tail(p.stderr.decode("utf-8", "replace"))})
        self._remember(key, p.stdout)
        return p.stdout

    def waveform(self, full, w, h, stream=0):
        key = ("wave", full, os.path.getmtime(full), w, h, stream)
        if (hit := self._cached(key)) is not None:
            return hit
        cmd = [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-i", full,
               "-filter_complex",
               f"[0:a:{stream}]aformat=channel_layouts=mono,showwavespic=s={w}x{h}:colors=white:"
               "scale=sqrt,format=rgba", "-frames:v", "1", "-f", "image2", "-c:v", "png", "pipe:1"]
        p = subprocess.run(cmd, capture_output=True, timeout=300)
        if p.returncode != 0 or not p.stdout:
            raise OncemoreError("no sound to draw",
                                details={"output": tools.tail(p.stderr.decode("utf-8", "replace"))})
        self._remember(key, p.stdout)
        return p.stdout

    # -- playback proxies ----------------------------------------------------------
    # Titles can be any format ffmpeg reads; the page plays a small copy cached
    # in .oncemore-cache/proxy: H.264/AAC MP4 (Safari/WKWebView, Chrome), or
    # VP8/Opus WebM for browsers without H.264 (Firefox, Chromium builds).
    PROXY_HEIGHT = 360
    PROXY_FORMATS = {"mp4": "video/mp4", "webm": "video/webm"}

    def encoders(self):
        if self._encoders is None:
            p = subprocess.run([tools.find("ffmpeg"), "-hide_banner", "-encoders"],
                               capture_output=True, text=True)
            self._encoders = {line.split()[1] for line in p.stdout.splitlines()
                              if len(line.split()) > 1 and line[:2] in (" V", " A")}
        return self._encoders

    def proxy_codecs(self, fmt):
        have = self.encoders()
        if fmt == "mp4":
            if "libx264" in have:
                v = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26"]
            elif "h264_videotoolbox" in have:
                v = ["-c:v", "h264_videotoolbox", "-b:v", "1500k"]
            else:
                raise OncemoreError("this ffmpeg has no H.264 encoder (libx264) for previews")
            return v + ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
                        "-movflags", "+faststart"]
        if "libvpx" not in have:
            raise OncemoreError("this ffmpeg has no VP8 encoder (libvpx) for previews")
        a = ["-c:a", "libopus", "-b:a", "96k"] if "libopus" in have else \
            ["-c:a", "libvorbis", "-q:a", "3"]
        return ["-c:v", "libvpx", "-deadline", "realtime", "-cpu-used", "8",
                "-b:v", "1200k", "-pix_fmt", "yuv420p"] + a

    def proxy_path(self, full, fmt):
        key = f"{full}\0{os.path.getmtime(full)}\0{os.path.getsize(full)}\0{self.PROXY_HEIGHT}"
        name = hashlib.sha256(key.encode("utf-8", "surrogateescape")).hexdigest()[:24]
        return os.path.join(settings.cache_dir(self.dir), "proxy", f"{name}.{fmt}")

    # A recording the browser plays as it is is played from the file itself,
    # with no copy to wait for (DECISIONS §285): what every browser and
    # WebKit decode, in a square-pixel, upright, 8-bit SDR picture, so it
    # looks as the frames the app draws from it.
    DIRECT_PLAY = {"mp4": ({".mp4", ".m4v", ".mov"}, {"h264"}, {"aac", "mp3"}),
                   "webm": ({".webm"}, {"vp8", "vp9"}, {"opus", "vorbis"})}

    def plays_as_it_is(self, full, fmt):
        exts, vcodecs, acodecs = self.DIRECT_PLAY[fmt]
        if os.path.splitext(full)[1].lower() not in exts:
            return False
        try:
            info = self.probe(full)
        except (OncemoreError, OSError):
            return False
        audio = info.get("audio") or []
        return bool(info.get("has_video") and info.get("codec") in vcodecs
                    and info.get("pix_fmt") in ("yuv420p", "yuvj420p")
                    and str(info.get("sar") or "1") == "1" and not info.get("rotation")
                    and not info.get("hdr") and not info.get("interlaced")
                    and (not audio or audio[0].get("codec") in acodecs))

    def proxy_status(self, full, fmt="mp4", start=False):
        if fmt not in self.PROXY_FORMATS:
            raise ValueError(f"unknown preview format {fmt!r}")
        if self.plays_as_it_is(full, fmt):
            return {"state": "ready", "fraction": 1.0, "direct": True}, full
        out = self.proxy_path(full, fmt)
        with self.proxy_lock:
            st = self.proxies.get(out)
            if st is None and os.path.isfile(out):
                st = self.proxies[out] = {"state": "ready", "fraction": 1.0}
            if start and (st is None or st["state"] == "error"):
                st = self.proxies[out] = {"state": "running", "fraction": 0.0}
                threading.Thread(target=self._make_proxy, args=(full, fmt, out, st),
                                 daemon=True).start()
        return dict(st or {"state": "none", "fraction": 0.0}), out

    def _make_proxy(self, full, fmt, out, st):
        # a few at a time (each is an ffmpeg); the rest wait their turn
        tmp = f"{out}.{os.getpid()}-{threading.get_ident()}.part"   # (one per writer)
        try:
            with self.proxy_slots:
                codecs = self.proxy_codecs(fmt)
                info = self.probe(full)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                args = ["-i", full, "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn",
                        "-vf", f"scale=trunc(iw*sar/2)*2:ih,setsar=1,"
                               f"scale=-2:'min({self.PROXY_HEIGHT},ih)':flags=bicubic",
                        "-ac", "2"] + codecs + ["-f", fmt, tmp]
                encode.run_ffmpeg(args, info.get("duration"), f"{out}.log",
                                  lambda f: st.update(fraction=round(f, 3)),
                                  what="ffmpeg (preview)")
                os.replace(tmp, out)
            st.update(state="ready", fraction=1.0)
        except OncemoreError as e:
            st.update(state="error", error=e.message)
        except Exception as e:  # keep the server alive
            st.update(state="error", error=f"internal error: {e}")
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    # -- jobs --------------------------------------------------------------------
    def start_build(self, kind, fast, cache=True, device=None, fmt=None, joined=False, at=None):
        """fmt: "dvd", "bluray", "web" or "mp4" (`joined`: one file of all
        the titles); None: the project's disc.format. The builds go to
        disc.output_folder, and a disc is burned at disc.burn_speed (§200).
        `at`: a time of day ("HH:MM") to start at, waited for inside the
        job (§233)."""
        when = later.parse_at(at)

        def work(project, rep):
            later.wait_until(when, rep)
            return buildqueue.build_output(project, kind, fmt, rep, fast=fast, cache=cache,
                                           device=device, joined=joined)
        return self.start_job(kind, work, fmt=fmt)

    def start_transcode(self, titles, fast):
        return self.start_job("transcode",
                              lambda project, rep: build.transcode(project, rep, titles, fast))

    def start_slideshows(self, titles=None):
        """File > Render > Slideshows and a slideshow's Render & play: the
        slideshows (all, or the `titles` named) rendered as a job, with its
        progress, Cancel and Pause (DECISIONS §281)."""
        return self.start_job("slideshows",
                              lambda project, rep: render_slideshows(project, rep, titles))

    def start_burn(self, iso, device=None, speed=None, test=False, wait_blank=False, at=None):
        """File > Burn disc image: an image already made, written to a blank
        disc (once per copy) at `speed` (§200). It needs no project that builds.
        `test`: a test write (§231); `wait_blank`: wait for a blank disc
        (the copies burned by themselves) and `at`: a time to start at (§233).
        Burns on different writers, each named, run at the same time (§232)."""
        kind = burn.image_kind(iso)
        burn.check_whole(iso)               # (refused now, before a job: cut off, too big)
        burn.check_size(iso, kind)
        speed = burn.check_speed(speed)
        when = later.parse_at(at)
        # (only what is asked is passed: a burn as before is called as it was)
        extra = dict(**({"speed": speed} if speed is not None else {}),
                     **({"test": True} if test else {}),
                     **({"wait_blank": burn.WAIT_BLANK} if wait_blank else {}))
        # (each writer its own log when several burn at once)
        name = "burn.log" if not device else \
            "burn-" + re.sub(r"[^\w.-]+", "_", device).strip("_.") + ".log"

        def work(project, rep):
            later.wait_until(when, rep)
            return burn.burn(iso, rep, device=device,
                             log=os.path.join(self.output_dir(), name),
                             layer_break=None if kind == "bluray" else "auto", **extra)
        return self.start_job("burn_image", work, project=False, path=iso, device=device)

    def cancel_job(self, job_id=None):
        """Stop the job running (DECISIONS §188), or the one `job_id` names
        (a burn among several: §232): its programs are stopped now, and the
        job ends at its next step or progress report."""
        job = self.jobs.get(job_id) if job_id else self.running_job()
        if job is None or job.done:
            raise OncemoreError("nothing is running")
        job.token.cancel()
        return job

    def pause_job(self, pause=True):
        """Pause or resume the job running (DECISIONS §236): its programs are
        stopped and continued. A burn is never paused: a writer stopped
        half way spoils the disc."""
        job = self.running_job()
        if job is None:
            raise OncemoreError("nothing is running")
        if not pause:
            job.token.resume()
            return job
        if job.kind == "burn_image" or not job.token.pause():
            if job.token.cancelled:
                raise OncemoreError("the job is stopping")
            raise OncemoreError("a burn cannot be paused: a disc whose writing is stopped "
                                "half way is spoiled", code="pause_burn")
        return job

    def start_job(self, kind, work, project=True, path=None, device=None,
                  project_path=None, entry=None, fmt=None):
        """Run work(project, reporter) in the background; one job at a time,
        except burns of an image on writers each named and different from
        the others' (§232). project=False: work(None, reporter), whatever
        state the project is in.
        project_path: the project file to build (default: the one open now);
        entry: the queue's entry the job builds (§237); fmt: the format it is
        built as, whose limits the project is checked against (§358)."""
        project_path = project_path or self.path
        with self.jobs_lock:
            for running in (j for j in self.jobs.values() if not j.done):
                if not (kind == running.kind == "burn_image" and device and running.device
                        and device != running.device):
                    busy(running.kind)
            done = [k for k, j in self.jobs.items() if j.done]
            for old in done[:max(0, len(self.jobs) + 1 - self.JOBS_KEPT)]:
                del self.jobs[old]                  # (done ones only: the oldest first)
            job = Job(secrets.token_hex(4), kind)
            job.path = path
            job.device = device
            job.queue = entry["id"] if entry else None
            self.jobs[job.id] = job
            if entry:
                entry.update(state="running", job=job.id)

        def run():
            rep = job.reporter
            res = None
            try:
                with tools.cancellable(job.token):
                    res = work(build_project(read_json(project_path), project_path,
                                             check_files=True, fmt=fmt)
                               if project else None, rep)
                rep.result(res)
                job.ok = True
            except Cancelled as e:
                job.cancelled = True
                rep.error("Stopped" if e.message == "stopped" else e.message, e.hint,
                          cancelled=True, **e.details)
                job.ok = False
            except ProjectError as e:
                rep.error(e.message, e.hint, issues=e.issues, **coded(e))
                job.ok = False
            except OncemoreError as e:
                rep.error(e.message, e.hint, **e.details, **coded(e))
                job.ok = False
            except Exception as e:  # keep the server alive, report the bug
                # (a full disk, a file gone: said as such, not as a bug; §198)
                cause = tools.os_failure(e) if isinstance(e, OSError) else None
                if cause is not None:
                    rep.error(cause.message, cause.hint, output=traceback.format_exc(),
                              **coded(cause))
                else:
                    rep.error(f"internal error: {e}", output=traceback.format_exc(),
                              code="internal", params={"detail": str(e)})
                job.ok = False
            finally:
                with self.jobs_lock:
                    job.ended = time.monotonic()
                    job.done = True
                    if entry:
                        self._queue_finished(entry, job, res)
                # (the queue's next build, after any job: §237)
                self.queue_next()

        job.thread = threading.Thread(target=awake_while(run), daemon=True)
        job.thread.start()
        return job

    # -- the queue (DECISIONS §237) ----------------------------------------------
    QUEUE_MAX = 100

    def queue_add(self, folder, kind="iso", fmt=None, fast=False, no_cache=False, joined=False):
        """A build of the project in `folder` (this one or another), put at
        the end of the queue; started at once when nothing runs. The project
        is read when its turn comes, as it is saved then."""
        folder = os.path.realpath(folder)
        path = os.path.join(folder, PROJECT_FILENAME)
        if not os.path.isfile(path):
            raise OncemoreError(f"no project in {folder}", code="queue_no_project",
                                params={"folder": folder})
        if kind == "disc":
            # (a burn needs someone at the writer with a blank disc; a queue
            # runs on its own)
            raise OncemoreError("a burn cannot wait in the queue: build an image, then burn it",
                                code="queue_burn")
        if kind not in buildqueue.KINDS:
            raise ValueError("kind must be iso or folder")
        if fmt not in (None,) + buildqueue.FORMATS:
            raise ValueError("format must be dvd, bluray, web or mp4")
        if fmt in ("web", "mp4"):
            kind = "folder"
        data = read_json(path)
        disc = (data.get("disc") or {}) if isinstance(data, dict) else {}
        label = disc.get("label") if isinstance(disc, dict) else None
        titles = data.get("titles") if isinstance(data, dict) else None
        with self.jobs_lock:
            if sum(1 for e in self.queue if e["state"] == "waiting") >= self.QUEUE_MAX:
                raise OncemoreError(f"the queue holds at most {self.QUEUE_MAX} builds",
                                    code="queue_full", params={"n": self.QUEUE_MAX})
            entry = {"id": secrets.token_hex(4), "dir": folder,
                     "name": label if isinstance(label, str) and label else os.path.basename(folder),
                     # (its titles' names, for what is said while it is built: §514)
                     "titles": {t["id"]: t["name"] for t in (titles if isinstance(titles, list) else [])
                                if isinstance(t, dict) and isinstance(t.get("id"), str)
                                and isinstance(t.get("name"), str) and t["name"]},
                     "kind": kind, "format": fmt or (disc.get("format") if isinstance(disc, dict)
                                                     else None) or "dvd",
                     "fast": bool(fast), "no_cache": bool(no_cache),
                     "joined": bool(joined) and fmt == "mp4", "state": "waiting", "job": None}
            self.queue.append(entry)
        self.queue_next()
        return entry

    def queue_next(self):
        """Start the first waiting build, unless a job runs."""
        with self.jobs_lock:
            if any(not j.done for j in self.jobs.values()):
                return None
            entry = next((e for e in self.queue if e["state"] == "waiting"), None)
            if entry is None:
                return None
            fmt, kind = entry["format"], entry["kind"]
            fast, cache, joined = entry["fast"], not entry["no_cache"], entry["joined"]
            try:
                return self.start_job(kind, lambda project, rep: buildqueue.build_output(
                    project, kind, fmt, rep, fast=fast, cache=cache, joined=joined),
                    project_path=os.path.join(entry["dir"], PROJECT_FILENAME), entry=entry)
            except OncemoreError as e:           # (cannot happen: nothing runs)
                entry.update(state="failed", error=e.message, **coded(e))
                return None

    def _queue_finished(self, entry, job, res):
        with job.reporter.lock:
            err = next((e for e in job.reporter.events if e.get("event") == "error"), None)
        if job.ok:
            entry.update(state="done", output=buildqueue.output_of(res))
        else:
            entry.update(state="cancelled" if job.cancelled else "failed",
                         error=(err or {}).get("message"),
                         **{k: err[k] for k in ("code", "params", "hint", "issues", "problem",
                                                "needed", "free", "folder") if err and k in err})
        entry["elapsed"] = round(job.ended - job.started, 1)

    def _queue_entry(self, entry_id):
        e = next((e for e in self.queue if e["id"] == entry_id), None)
        if e is None:
            raise OncemoreError("that build is no longer in the queue", code="queue_gone")
        return e

    def queue_move(self, entry_id, step):
        """A waiting build one place earlier (step -1) or later (+1) among
        the waiting ones."""
        with self.jobs_lock:
            e = self._queue_entry(entry_id)
            if e["state"] != "waiting":
                raise OncemoreError("only a waiting build can be moved", code="queue_not_waiting")
            waiting = [i for i, x in enumerate(self.queue) if x["state"] == "waiting"]
            at = waiting.index(self.queue.index(e))
            to = at + (1 if step > 0 else -1)
            if 0 <= to < len(waiting):
                a, b = waiting[at], waiting[to]
                self.queue[a], self.queue[b] = self.queue[b], self.queue[a]

    def queue_remove(self, entry_id):
        """A waiting build taken out of the queue (or a finished one off the
        list); the one running is cancelled instead."""
        with self.jobs_lock:
            e = self._queue_entry(entry_id)
            if e["state"] == "running":
                raise OncemoreError("the build running is cancelled, not removed",
                                    code="queue_running")
            self.queue.remove(e)

    def queue_cancel(self, entry_id):
        with self.jobs_lock:
            e = self._queue_entry(entry_id)
            job = self.jobs.get(e["job"]) if e["state"] == "running" else None
            if job is None or job.done:
                raise OncemoreError("that build is not running", code="queue_not_running")
            job.token.cancel()

    def queue_clear(self):
        """The finished builds off the list."""
        with self.jobs_lock:
            self.queue = [e for e in self.queue if e["state"] in ("waiting", "running")]

    def queue_state(self):
        """The queue as the page shows it: each build, and for the one
        running its step, progress and times."""
        out = []
        with self.jobs_lock:
            entries = [dict(e) for e in self.queue]
        for e in entries:
            job = self.jobs.get(e["job"]) if e["state"] == "running" else None
            if job is not None:
                with job.reporter.lock:
                    evs = list(job.reporter.events)
                step = next((x for x in reversed(evs) if x.get("event") == "step"), None)
                prog = next((x for x in reversed(evs) if x.get("event") == "progress"), None)
                left = job.reporter.remaining()
                e.update(step=step and {k: step.get(k) for k in ("step", "item", "message")},
                         fraction=prog["fraction"] if prog and step and prog.get("step") == step.get("step")
                         else None,
                         elapsed=round(time.monotonic() - job.started, 1),
                         remaining=None if left is None else round(left),
                         cancelling=job.token.cancelled)
            out.append(e)
        return out


def static_dir():
    return str(resources.files("oncemore.gui").joinpath("static"))


class Handler(BaseHTTPRequestHandler):
    server_version = f"oncemore/{__version__}"
    app = None  # set by make_server

    def log_message(self, fmt, *args):  # keep the terminal quiet
        if os.environ.get("ONCEMORE_GUI_LOG"):
            super().log_message(fmt, *args)

    # -- plumbing ------------------------------------------------------------------
    def _send(self, status, body, ctype, extra=None):
        try:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass                     # the page no longer wanted it (e.g. a timeline redrawn)

    def json(self, obj, status=HTTPStatus.OK):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def fail(self, status, message, **extra):
        self.json(dict({"error": message}, **extra), status)

    BODY_MAX = 64 << 20       # (a project is far smaller; the Rust server's too, §537)

    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0:
            raise ValueError("negative Content-Length")
        if n > self.BODY_MAX:
            raise TooLarge(self.BODY_MAX)
        try:
            body, long = schemalite.loads(self.rfile.read(n) or b"{}")
        except RecursionError:
            # (how deep Python reads hangs on how deep it is itself: a text nested 900 times is read or not)
            raise ValueError("the request is nested too deep") from None
        if long:
            # (an integer of more digits than Python reads: named, as the
            # project's checks name a number too large; §397)
            raise ProjectError("the request has a number too large",
                               [{"path": p, "message": m} for p, m in long], code="schema_invalid")
        if not isinstance(body, dict):
            raise ValueError("the request body must be a JSON object")
        return body

    def host_ok(self):
        host = (self.headers.get("Host") or "").lower()
        port = self.app.port
        return host in (f"127.0.0.1:{port}", f"localhost:{port}")

    def authorised(self, query=None):
        token = self.headers.get("X-Oncemore-Token", "")
        # <img> cannot send headers: frames and images may carry ?token=
        if not token and query and self.command in ("GET", "HEAD") and \
                self.path.startswith(("/api/frame?", "/api/file?", "/api/proxy?",
                                      "/api/waveform?")):
            token = query.get("token", "")
        return secrets.compare_digest(token, self.app.token)

    def route(self, method):
        if not self.host_ok():
            return self.fail(HTTPStatus.FORBIDDEN, "bad host")
        url = urllib.parse.urlsplit(self.path)
        query = dict(urllib.parse.parse_qsl(url.query))
        if not url.path.startswith("/api/"):
            if method in ("GET", "HEAD"):
                return self.static(url.path)
            return self.fail(HTTPStatus.METHOD_NOT_ALLOWED, "method not allowed")
        if not self.authorised(query):
            return self.fail(HTTPStatus.UNAUTHORIZED, "missing or wrong token")
        name = url.path[len("/api/"):]
        if name.startswith("jobs/"):
            fn = lambda q: self.api_job(name[5:], q)       # noqa: E731
        elif name == "job/cancel" and method == "POST":
            fn = self.api_post_job_cancel
        elif name == "job/pause" and method == "POST":
            fn = self.api_post_job_pause
        else:
            fn = getattr(self, f"api_{method.lower()}_{name}", None)
        if fn is None:
            return self.fail(HTTPStatus.NOT_FOUND, "no such endpoint", code="no_endpoint")
        try:
            fn(query)
        except PermissionError as e:
            self.fail(HTTPStatus.FORBIDDEN, str(e), code="forbidden", params={"detail": str(e)})
        except TooLarge as e:
            # (its body is not read, so nothing more can be asked on this connection)
            self.close_connection = True
            self.fail(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, str(e), code="too_large",
                      params={"limit": e.limit})
        except Refused as e:
            self.fail(HTTPStatus.BAD_REQUEST, str(e), **coded(e))
        except (ValueError, KeyError, json.JSONDecodeError) as e:
            self.fail(HTTPStatus.BAD_REQUEST, f"bad request: {e}", code="bad_request",
                      params={"detail": str(e)})
        except FileNotFoundError as e:
            self.fail(HTTPStatus.NOT_FOUND, f"not found: {e.filename or e}", code="not_found",
                      params={"file": str(e.filename or e)})
        except SaveConflict as e:
            self.fail(HTTPStatus.CONFLICT, e.message, **coded(e))
        except ProjectError as e:
            self.fail(HTTPStatus.UNPROCESSABLE_ENTITY, e.message, issues=e.issues, **coded(e))
        except OncemoreError as e:
            self.fail(HTTPStatus.UNPROCESSABLE_ENTITY, e.message, hint=e.hint,
                      **dict(e.details, **coded(e)))
        except OSError as e:
            # the disk said no (full, read-only, gone): an answer the page can
            # say, never a dropped connection (§192)
            detail = e.strerror or str(e)
            self.fail(HTTPStatus.INTERNAL_SERVER_ERROR, f"cannot read or write: {detail}",
                      code="io_error", params={"detail": detail})
        except (TypeError, AttributeError, IndexError) as e:
            # a field of the wrong kind in the request (or a slip here): an
            # answer all the same, never a dropped connection
            traceback.print_exc()
            self.fail(HTTPStatus.BAD_REQUEST, f"bad request: {e}", code="bad_request",
                      params={"detail": str(e)})

    def do_GET(self):
        self.route("GET")

    def do_HEAD(self):
        self.route("HEAD")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        root = os.path.realpath(static_dir())
        full = os.path.realpath(os.path.join(root, path.lstrip("/")))
        if not full.startswith(root + os.sep) or not os.path.isfile(full):
            return self.fail(HTTPStatus.NOT_FOUND, "not found")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self._send(HTTPStatus.OK, f.read(), ctype,
                       {"Content-Security-Policy": "default-src 'self'; img-src 'self' data: blob:;"
                                                   " style-src 'self' 'unsafe-inline'"})

    # -- endpoints -----------------------------------------------------------------
    def api_get_state(self, q):
        self.json(self._state_of(self.app))

    def _state_of(self, at):
        """What the page reads of a project: the one open, or a folder not
        opened yet (see App.candidate), as it would be answered once it is."""
        data, rev = at.load_rev()
        if self.app._drawtext is None and tools.find("ffmpeg"):
            from ..menu import drawtext_probe
            self.app._drawtext = drawtext_probe()["ok"]
        dr = self.app._drawtext
        return {
            "version": __version__, "dir": at.dir, "path": at.path,
            # (the revision the page hands back with each save)
            "project": data, "rev": rev, "media": at.media(),
            "check": at.check(data) if data is not None else None,
            "tools": {"ffmpeg": bool(tools.find("ffmpeg")), "drawtext": dr,
                      "iso": tools.iso_tool()[0], "install": tools.install_hint()},
            "platform": sys.platform,
            # (how many of each the Add buttons stop at: the schema's; §254)
            "limits": input_limits(),
            # (a page opened again while a build runs picks it up)
            "job": (lambda j: dict({"id": j.id, "kind": j.kind}, **({"path": j.path} if j.path else {}),
                                   **({"queue": j.queue} if j.queue else {}))
                    if j else None)(self.app.running_job()),
            # (every one running: burns on several writers at once; §232)
            "jobs": [dict({"id": j.id, "kind": j.kind}, **({"path": j.path} if j.path else {}),
                          **({"device": j.device} if j.device else {}), **j.run)
                     for j in self.app.running_jobs()],
        }

    def api_get_font_faces(self, q):
        """Which faces the family of a font has (none given: the disc's
        font), for those in the project folder where they are, and how far
        apart its lines are, in sizes (§511)."""
        from .. import fontfaces
        from ..menu import find_font
        rel = q.get("path")
        if rel:
            full = self.app.resolve(rel)
        else:
            disc = (self.app.load().get("disc") or {})
            font = disc.get("font")
            try:
                full = self.app.resolve(font) if font else find_font(None, "Ag")
            except OncemoreError:
                self.json({"family": None, "faces": {}})
                return
        try:
            found = fontfaces.faces(full)
            font = fontfaces.font(full)
            family, line = font.family, font.line_height()
        except (OSError, fontfaces.FontError) as e:
            raise ValueError(f"cannot read the font: {e}")
        inside = self.app.dir + os.sep
        names = {(False, False): "regular", (True, False): "bold", (False, True): "italic",
                 (True, True): "bold_italic"}
        faces = {}
        for key, name in names.items():
            path = found.get(key)
            if path:
                real = os.path.realpath(path)
                faces[name] = {"path": self.app.rel(real) if real.startswith(inside) else None}
        self.json({"family": family, "faces": faces, "line": line})

    def api_get_settings(self, q):
        store = os.path.join(settings.cache_dir(self.app.dir), "encode")
        self.json({"cache_dir": settings.load().get("cache_dir"),
                   "env": bool(os.environ.get("ONCEMORE_CACHE")),
                   "project_cache": settings.cache_dir(self.app.dir),
                   # the encode cache's limit, and what this project's holds (§198)
                   "cache_limit_gb": settings.cache_limit_gb(),
                   "cache_limit_default_gb": settings.CACHE_LIMIT_DEFAULT_GB,
                   "cache_limit_env": settings.cache_limit_env()[0] is not None,
                   "encode_cache_bytes": sum(e[1] for e in build.cache_entries(store)),
                   # how the jobs share the computer (§236)
                   "encoder_threads": settings.encoder_threads(),
                   "threads_env": bool(os.environ.get("ONCEMORE_THREADS")),
                   "cpus": os.cpu_count() or 1,
                   "low_priority": settings.low_priority()})

    def api_put_settings(self, q):
        body = self.body_json()
        if "cache_limit_gb" in body:
            settings.set_cache_limit(body["cache_limit_gb"])
        if "encoder_threads" in body:
            settings.set_encoder_threads(body["encoder_threads"])
        if "low_priority" in body:
            settings.set_low_priority(body["low_priority"])
            job = self.app.running_job()
            if job is not None and job.kind != "burn_image":
                job.token.set_low(body["low_priority"])     # (the job running too)
        if "cache_dir" in body:
            path = body["cache_dir"]
            if path is not None and not isinstance(path, str):
                raise ValueError("cache_dir must be a string or null")
            settings.set_cache_folder(path)
        self.api_get_settings(q)

    def api_get_prefs(self, q):
        self.json(settings.load_prefs())

    def api_post_prefs(self, q):
        self.json(settings.update_prefs(self.body_json()))

    def api_put_project(self, q):
        """Save the project. The page says which project it is saving
        (`dir`) and the revision it read (`rev`): a save meant for another
        project, or made from an older revision, is refused with 409 and
        nothing is written (§192). Without them the save is unconditional,
        as before."""
        body = self.body_json()
        data = body.get("project")
        if not isinstance(data, dict):
            raise ValueError("project must be an object")
        for key in ("dir", "rev", "tag", "follows"):
            if body.get(key) is not None and not isinstance(body[key], str):
                raise ValueError(f"{key} must be a string")
        if body.get("dir") is not None and \
                os.path.realpath(body["dir"]) != self.app.dir:
            raise SaveConflict("this window shows another project than the one open now",
                               code="save_other_project", params={"dir": self.app.dir})
        rev = self.app.save(data, rev=body.get("rev"), tag=body.get("tag"),
                            follows=body.get("follows"), force=bool(body.get("force")))
        self.json({"saved": True, "rev": rev, "check": self.app.check(data)})

    def api_post_new(self, q):
        body = self.body_json()
        if os.path.exists(self.app.path) and not body.get("force"):
            raise OncemoreError("a project already exists in this folder", code="project_exists")
        standard = body.get("standard", "NTSC")
        aspect = body.get("aspect", "16:9")
        fmt = body.get("format", "dvd")                 # (the authoring mode)
        if standard not in ("NTSC", "PAL") or aspect not in ("4:3", "16:9") or \
                fmt not in ("dvd", "bluray"):
            raise ValueError("bad standard/aspect/format")
        if body.get("preset"):
            # File > New project, from a built-in preset (§218): the standard
            # and aspect chosen in the dialog, its name when one was typed
            presets.new(body["preset"], self.app.dir, label=body.get("label"),
                        standard=standard, aspect=aspect, force=True)
        elif body.get("template"):
            # File > New project, from a project template (§184): its titles
            # are empty slots until their recordings are added
            projecttemplates.new(body["template"], self.app.dir, force=True)
            data = self.app.load()
            disc = data.get("disc") or {}
            was = dict(disc)
            if str(body.get("label") or "").strip():
                # the name typed in the dialog is this disc's, not the
                # template's (the name of last year's show)
                disc["label"] = str(body["label"]).strip()
            # (and what is chosen above it: the template's own, unless changed there; §510)
            if "standard" in body and standard != disc.get("standard", "NTSC"):
                disc["standard"] = standard
            if "aspect" in body and aspect != disc.get("aspect", "16:9"):
                disc["aspect"] = aspect
            if "format" in body and fmt != disc.get("format", "dvd"):
                disc["format"] = fmt
                if fmt == "dvd":
                    del disc["format"]
            if disc != was:
                self.app.save(data)
        elif body.get("sample") == "testdisc":
            # the player test disc (its checklist beside the project)
            testdisc.init(self.app.dir, fmt=fmt, standard=standard, aspect=aspect, force=True)
        elif body.get("sample"):
            scaffold.init(self.app.dir, standard=standard, aspect=aspect, force=True)
            if fmt == "bluray":
                data = self.app.load()
                data["disc"]["format"] = "bluray"
                self.app.save(data)
        else:
            os.makedirs(os.path.join(self.app.dir, "media"), exist_ok=True)
            disc = {"label": body.get("label") or "MY_DISC", "standard": standard,
                    "aspect": aspect, "target": "DVD5"}
            if fmt == "bluray":
                disc["format"] = "bluray"
            self.app.save({"version": 1, "disc": disc, "titles": [], "menus": []})
        self.api_get_state(q)

    # (how long a stop that came first is kept for its request; §385)
    EARLY_STOP_KEEP = 60.0
    EARLY_STOPS_MAX = 1000

    @contextlib.contextmanager
    def _stoppable(self, body):
        """Run the block with a CancelToken kept under the page's `stop_id`
        (if it sent one), so /api/stop stops it, its programs too: the scene
        dialog, the exact preview and the check (DECISIONS §289; the names
        dialog's reading is stopped the same way, §204). A stop that came
        before it (Cancel pressed at once; the requests are answered each on
        its own thread) stops it before it starts (§385)."""
        stop_id = str(body.get("stop_id") or "") or None
        token = tools.CancelToken()
        if stop_id:
            with self.app.jobs_lock:
                self.app.plans[stop_id] = token
                at = self.app.early_stops.pop(stop_id, None)
            if at is not None and time.monotonic() - at < self.EARLY_STOP_KEEP:
                token.cancel()
        try:
            token.check()
            with tools.cancellable(token):
                yield token
        finally:
            if stop_id:
                with self.app.jobs_lock:
                    if self.app.plans.get(stop_id) is token:
                        self.app.plans.pop(stop_id, None)

    def api_post_stop(self, q):
        """The page no longer wants what it asked with `stop_id` (the scene
        dialog's Stop, the exact preview's, the check's Cancel): stop it.
        Nothing to stop is no error (DECISIONS §289)."""
        stop_id = str(self.body_json().get("stop_id") or "")
        with self.app.jobs_lock:
            token = self.app.plans.get(stop_id) if stop_id else None
            if token is None and stop_id:
                # (not asked yet, or over: kept a while for a request still
                # on its way, the oldest let go past the most kept; §385)
                now, early = time.monotonic(), self.app.early_stops
                for k in [k for k, at in early.items() if now - at >= self.EARLY_STOP_KEEP]:
                    del early[k]
                early[stop_id] = now
                while len(early) > self.EARLY_STOPS_MAX:
                    del early[next(iter(early))]
        if token is not None:
            token.cancel()
        self.json({"cancelled": token is not None})

    def api_post_menu_check(self, q):
        """build.menu_checks of the project saved, which validate and build
        also run; the page shows them in the status bar (DECISIONS §364)."""
        data, rev = self.app.load_rev()
        self.json(dict(self.app.menu_check(data, rev), rev=rev))

    def api_post_validate(self, q):
        body = self.body_json()
        fmt = body.get("format") or None
        if fmt == "mp4":
            fmt = "web"                     # (made as the web version's titles are; §200)
        if fmt not in (None, "dvd", "bluray", "web"):
            raise ValueError("format must be dvd, bluray or web")
        # (its stop_id kept from the start: a Cancel pressed while the project
        # is read stops it too; §385)
        with self._stoppable(body):
            # (the limits of the format it is built as, the Build panel's, as
            # `validate --format` checks them: §358, §375)
            project = build_project(self.app.load(), self.app.path, check_files=True, fmt=fmt)
            fmt = fmt or project.disc.format
            infos, plan = build.inspect(project, bd=fmt != "dvd", web=fmt == "web")
        self.json({"valid": True, "summary": build.summary(project, infos, plan)})

    def api_post_split_disc(self, q):
        """Check > Split into two discs: the saved project as two projects
        beside its folder (splitdisc.split; DECISIONS §305). {texts: {next,
        prev, back}} in the app's language -> the result."""
        from .. import splitdisc
        body = self.body_json()
        texts = {k: str(v) for k, v in (body.get("texts") or {}).items()
                 if k in splitdisc.TEXTS and str(v or "").strip()}
        self.json(splitdisc.split(self.app.path, texts=texts, force=bool(body.get("force"))))

    def api_post_script_check(self, q):
        """A navigation script's text read as the project would: {text} ->
        {ok, variables, actions} or {ok: false, error}."""
        try:
            stmts = navscript.parse(str(self.body_json().get("text", "")))
        except navscript.ScriptError as e:
            return self.json({"ok": False, "error": str(e)})
        self.json({"ok": True, "variables": navscript.variables(stmts),
                   "actions": list(dict.fromkeys(navscript.actions(stmts)))})

    def api_post_upload(self, q):
        name = safe_name(q.get("name", "upload"))
        if not media_kind(name):
            raise Refused(f"This kind of file cannot be used: {name}", "file_type", file=name)
        target_dir = self.app.resolve("media")
        os.makedirs(target_dir, exist_ok=True)
        stem, ext = os.path.splitext(name)
        dest, n = numbered(target_dir, stem, ext), 2
        while os.path.exists(dest):
            dest, n = numbered(target_dir, stem, ext, n), n + 1
        part = beside(dest, ".part")
        remaining = int(self.headers.get("Content-Length") or 0)
        try:
            space.check([(target_dir, remaining, "the imported file")])      # (§188)
        except OncemoreError:
            while remaining > 0:        # (read, not kept: the page then gets the answer)
                chunk = self.rfile.read(min(remaining, 1 << 20))
                if not chunk:
                    break
                remaining -= len(chunk)
            raise
        with open(part, "wb") as f:
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                remaining -= len(chunk)
        if remaining:
            os.remove(part)
            raise ValueError("upload interrupted")
        os.replace(part, dest)
        self.json({"path": self.app.rel(dest), "kind": media_kind(dest),
                   "media": self.app.media()})

    def api_post_link_media(self, q):
        """Import > Link: {path} a recording on this computer, linked into
        media/ instead of copied (DECISIONS §200)."""
        path = self.body_json().get("path")
        if not isinstance(path, str) or not path.strip():
            raise ValueError("missing path")
        dest = self.app.link_media(os.path.expanduser(path.strip()))
        self.json({"path": self.app.rel(dest), "kind": media_kind(dest), "linked": True,
                   "media": self.app.media()})

    def api_post_scenes(self, q):
        body = self.body_json()
        full = self.app.resolve(body.get("path"))
        if not os.path.isfile(full):
            raise FileNotFoundError(body.get("path"))
        level = body.get("sensitivity", "medium")
        if level not in scenes.SENSITIVITY:
            raise ValueError("sensitivity is low, medium or high")
        threshold, gap = scenes.settings(level, body.get("threshold"), body.get("min_gap", 10))
        start, end = float(body.get("start") or 0), body.get("end")
        with self._stoppable(body):
            times = scenes.detect(full, threshold, gap, start,
                                  float(end) if end is not None else None)
        self.json({"times": times})

    def api_post_sound_levels(self, q):
        """How loud the sound (stream) of a file is, kept while the file is
        the same; one asked with a stop_id can be stopped (§480)."""
        body = self.body_json()
        full = self.app.resolve(body.get("path"))
        if not os.path.isfile(full):
            raise FileNotFoundError(body.get("path"))
        stream = body.get("stream", 0)
        if type(stream) is not int or not 0 <= stream < 100:
            raise ValueError("stream is a number from 0")
        st = os.stat(full)
        key = (full, st.st_size, st.st_mtime_ns, stream)
        got = self.app.levels.get(key)
        if got is None:
            with self._stoppable(body):
                got = soundlevels.measure(full, stream)
            self.app.levels[key] = got
        self.json(got)

    NAMES_MAX = 10 << 20
    TOO_LARGE = "This file is larger than 10 MB. Choose the list of names or chapters."

    def api_post_names(self, q):
        """The names of an Excel workbook or CSV file sent as the body (it is
        read from a temporary copy, never kept)."""
        ext = os.path.splitext(q.get("name", ""))[1].lower()
        if ext not in (".xlsx", ".xlsm", ".csv", ".txt"):
            raise ValueError("a name list is an .xlsx or .csv file")
        n = int(self.headers.get("Content-Length") or 0)
        if n > self.NAMES_MAX:
            raise Refused(self.TOO_LARGE, "file_large")
        fd, tmp = tempfile.mkstemp(suffix=ext, prefix="oncemore-names-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(self.rfile.read(n))
            self.json({"names": namelist.read(tmp, shown=os.path.basename(q.get("name", ""))),
                       "sheet": namelist.sheet_name(tmp) if ext in (".xlsx", ".xlsm") else None})
        finally:
            os.remove(tmp)

    def _chapter_fps(self, data, tid):
        """The frame rate a title's chapters fall on frames at (chapterfile.fps_of),
        from the project as the page has it (or saved)."""
        from .. import chapterfile
        project = build_project(copy.deepcopy(data or self.app.load() or {}), self.app.path,
                                check_files=False)
        title = next((x for x in project.titles if x.id == tid), None)
        if title is None:
            raise ValueError(f"no title {tid!r}")
        return chapterfile.fps_of(project, title)

    def api_post_chapter_file(self, q):
        """A chapter file sent as the body (text, OGM-style or Matroska XML;
        DECISIONS §249): its chapters on the title `title`'s frames, as
        [{time (seconds, to the millisecond), name}], and its form."""
        from .. import chapterfile
        n = int(self.headers.get("Content-Length") or 0)
        if n > self.NAMES_MAX:
            raise Refused(self.TOO_LARGE, "file_large")
        text = chapterfile.decode(self.rfile.read(n))
        found, fmt = chapterfile.parse(text)
        fps = self._chapter_fps(None, q.get("title", ""))
        self.json({"format": fmt, "chapters": [{"time": chapterfile.keep_frame(t, fps), "name": nm or ""}
                                               for t, nm in found]})

    def api_post_chapter_rename(self, q):
        """A chapter's name changed by hand: the labels of the name buttons
        playing it, made again from the new name (silencechapters.relabel,
        DECISIONS §167), as [{menu, button, label}] for the app to set."""
        body = self.body_json()
        data = copy.deepcopy(body.get("project") or self.app.load() or {})
        at = (str(body.get("title", "")), int(body.get("chapter", 0)), str(body.get("old") or ""))
        changed = silencechapters.relabel(data, *at, str(body.get("name") or ""))
        # (and those with the chapter's picture; `broken`: the name on the
        # lines a person gave it; §458)
        changed += silencechapters.relabel_pictures(
            data, *at, str(body.get("broken") or body.get("name") or ""))
        self.json({"labels": [{"menu": m, "button": b, "label": label}
                              for m, b, label in changed]})

    def api_post_names_menu_remake(self, q):
        """A title's menu of names made again from its chapters as they are
        now (silencechapters.remake, DECISIONS §455): the whole project as
        it would be, for the app to put in place."""
        body = self.body_json()
        data = copy.deepcopy(body.get("project") or self.app.load() or {})
        menu_id = silencechapters.remake(data, str(body.get("title", "")), body.get("menu_options"))
        self.json({"project": data, "menu_id": menu_id})

    def api_post_chapters_plan(self, q):
        """Chapters for a title made of one recording: at its pauses or at the
        plays of a marker sound, named from `names`; returns the title's
        chapters, the menu of the names and the disc's first play and the
        title's end action as `oncemore chapters --write` would set them,
        for the app to put in the project (DECISIONS §144)."""
        body = self.body_json()
        data = copy.deepcopy(body.get("project") or self.app.load() or {})
        title = next((t for t in data.get("titles") or [] if t.get("id") == body.get("title")),
                     None)
        if title is None:
            raise ValueError(f"no title {body.get('title')!r}")
        if not title.get("source") or title.get("clips") or title.get("slideshow"):
            raise OncemoreError("this title is not one video file",
                                hint="Chapters from pauses need a title made of one recording.")
        names = [str(n).strip() for n in body.get("names") or [] if str(n).strip()]
        if not names:
            raise ValueError("no names")
        menu_options = silencechapters.menu_options(body.get("menu_options"))
        silencechapters.check_names(data, names, menu_options.get("heading"))
        # (`edge` both ends, or `edge_start` / `edge_end` apart: §180)
        edge_start, edge_end = silencechapters.edges(body.get("edge", silencechapters.EDGE),
                                                     body.get("edge_start"), body.get("edge_end"))
        preroll = body.get("preroll", 1)
        # (no longest: a chapter starts at most half the silence early; §316)
        if isinstance(preroll, bool) or not isinstance(preroll, (int, float)) \
                or not 0 <= preroll < float("inf"):
            raise OncemoreError("the preroll is a number of seconds from 0",
                                hint="How long before the act's sound its chapter starts "
                                     "(default 1).")
        video = self.app.resolve(silencechapters.sound_of(title))
        if not os.path.isfile(video):
            raise FileNotFoundError(silencechapters.sound_of(title))
        marker = body.get("marker")
        if marker:
            marker = self.app.resolve(marker)
            if not os.path.isfile(marker):
                raise FileNotFoundError(body.get("marker"))
        at = body.get("marker_at", "start")
        if at not in ("start", "end"):
            raise ValueError("marker_at is start or end")
        marker_from = body.get("marker_from")
        if marker_from is not None and not str(marker_from).strip():
            raise OncemoreError("give the time the jingle starts in the recording",
                                hint="Play the recording to the jingle, then press Playhead.")
        # ("no attack": names the jingle does not play before, by 0-based
        # index; plan() checks the rest, and that the way is a jingle's)
        no_attack = body.get("no_attack") or []
        if not isinstance(no_attack, list) \
                or any(isinstance(i, bool) or not isinstance(i, int) for i in no_attack):
            raise ValueError("no_attack is a list of name indexes")
        # (the first name at the first play, the part before it no name's: §225)
        first_at_play = body.get("first_at_play", False)
        if not isinstance(first_at_play, bool):
            raise ValueError("first_at_play is true or false")
        # (stopped by /api/chapters_plan_cancel with the same `plan` id when
        # the dialog closes: its programs too; DECISIONS §204)
        plan_id = str(body.get("plan") or "") or None
        token = tools.CancelToken()
        if plan_id:
            with self.app.jobs_lock:
                self.app.plans[plan_id] = token
        try:
            with tools.cancellable(token):
                result = silencechapters.plan(
                    video, names, float(body.get("silence", 5)), float(body.get("noise", -40)),
                    float(preroll), marker=marker, match=float(body.get("match", 0.6)),
                    marker_at=at,
                    marker_from=parse_time(marker_from) if marker_from is not None else None,
                    marker_length=float(body.get("marker_length", 8)),
                    stream=silencechapters.stream_of(title),
                    edge_start=edge_start, edge_end=edge_end, no_attack=no_attack,
                    first_at_play=first_at_play)
        finally:
            if plan_id:
                with self.app.jobs_lock:
                    self.app.plans.pop(plan_id, None)
        before = copy.deepcopy(data)
        # (`no_menu`: the chapters and their names only; §180)
        silencechapters.apply(data, title["id"], result, body.get("menu_id"),
                              options=menu_options, names_menu=not body.get("no_menu"))
        menu_id = result["menu_id"]
        # (what OK changes besides the menu of names, shown before it: §176)
        effects = silencechapters.effects(before, data, title["id"], menu_id)
        # (the whole project as it would be: the menus in their places, links
        # to a page a longer list had moved to the first)
        self.json({"project": data, "menu_id": menu_id,"chapters": title["chapters"], "end_action": title.get("end_action"),
                   "menu": next((m for m in data.get("menus") or [] if m["id"] == menu_id),
                                 None),
                   "menus": [m for m in data.get("menus") or [] if menu_id
                             and silencechapters.is_page(m.get("id", ""), menu_id,
                                                         silencechapters.MAX_PAGES)
                             and silencechapters.names_of(m, title["id"])],
                   "first_play": (data.get("disc") or {}).get("first_play"),
                   "found": result.get("silences") or result.get("markers") or [],
                   "unplaced": result.get("unplaced") or [],
                   "head": bool(result.get("head")),
                   "edge": result["edge"], "edge_start": result["edge_start"],
                   "edge_end": result["edge_end"], "effects": effects})

    def api_post_chapters_plan_cancel(self, q):
        """The names dialog closed: stop reading its recording (`plan`, the
        id it was asked with; DECISIONS §204). Nothing to stop is no error."""
        plan_id = str(self.body_json().get("plan") or "")
        with self.app.jobs_lock:
            token = self.app.plans.get(plan_id)
        if token is not None:
            token.cancel()
        self.json({"cancelled": token is not None})

    def api_post_names_menu_preview(self, q):
        """The first page of the menu of names that `names` would make with
        `menu_options`, rendered as the menu preview renders a menu, without
        reading the recording (the names dialog's look; DECISIONS §204)."""
        body = self.body_json()
        data = copy.deepcopy(body.get("project") or self.app.load() or {})
        title = next((t for t in data.get("titles") or [] if t.get("id") == body.get("title")),
                     None)
        if title is None:
            raise ValueError(f"no title {body.get('title')!r}")
        names = [str(n).strip() for n in body.get("names") or [] if str(n).strip()]
        if not names:
            raise ValueError("no names")
        menu_options = silencechapters.menu_options(body.get("menu_options"))
        silencechapters.check_names(data, names, menu_options.get("heading"))
        # (a chapter a name, a second apart: the pages' buttons need them)
        result = {"chapters": [float(i) for i in range(len(names))], "names": names}
        silencechapters.apply(data, title["id"], result, options=menu_options)
        self._render_preview(data, result["menu_id"], body)

    def api_get_probe(self, q):
        self.json(self.app.probe(self.app.resolve(q.get("path"))))

    def api_get_adjusted(self, q):
        """A menu picture or background with its adjustments: path, t (a
        video's time), w (width), crop "x,y,w,h" (fractions), b, c, s."""
        full = self.app.resolve(q.get("path"))
        width = max(16, min(int(q.get("w", 480)), 1920))
        crop = None
        if q.get("crop"):
            x, y, w, h = (min(1.0, max(0.0, float(v))) for v in q["crop"].split(","))
            crop = (x, y, max(0.01, min(w, 1 - x)), max(0.01, min(h, 1 - y)))
        a = Adjust(crop, min(1.0, max(-1.0, float(q.get("b", 0)))),
                   min(1000.0, max(-1000.0, float(q.get("c", 1)))),     # (eq's range; §317)
                   min(3.0, max(0.0, float(q.get("s", 1)))))
        data = self.app.adjusted(full, float(q.get("t", 0)), a, width)
        self._send(HTTPStatus.OK, data, "image/png", {"Cache-Control": "private, max-age=600"})

    def api_get_frame(self, q):
        full = self.app.resolve(q.get("path"))
        width = max(64, min(int(q.get("w", 480)), 1920))
        data = self.app.frame(full, float(q.get("t", 0)), width)
        self._send(HTTPStatus.OK, data, "image/jpeg", {"Cache-Control": "private, max-age=600"})

    # -- subtitle editor -----------------------------------------------------------
    def _subtitle_path(self, q, must_exist=True):
        full = self.app.resolve(q.get("path"))
        if media_kind(full) != "subtitle":
            raise PermissionError("not a subtitle file")
        if must_exist and not os.path.isfile(full):
            raise FileNotFoundError(full)
        return full

    def _standard(self):
        data = self.app.load() or {}
        return (data.get("disc") or {}).get("standard", "NTSC")

    def _subtitle_cues(self, full, offset=""):
        """A file's cues as the disc shows them: a text script's timecodes
        read in the disc's standard, the track's offset taken off."""
        standard = self._standard()
        cues = subtitles.load_subtitles(full, standard)
        off = str(offset or "").strip()
        if off:
            off = (subtitles.timecode_seconds(off, standard) if subtitles.TIMECODE.match(off)
                   else parse_time(off))
        return subtitles.shifted(cues, off or 0), bool(off)

    def api_get_subtitles(self, q):
        full = self._subtitle_path(q)
        cues, shifted = self._subtitle_cues(full, q.get("offset"))
        # (only SubRip files are written, and only as they are timed)
        self.json({"editable": full.lower().endswith(".srt") and not shifted,
                   "cues": [{"start": c.start, "end": c.end, "text": "\n".join(c.lines),
                             "position": c.position, "color": c.color,
                             # (an image script's picture: shown by its file name)
                             **({"image": self.app.rel(c.image)} if c.image else {})}
                            for c in cues]})

    def api_put_subtitles(self, q):
        """Save cues as SubRip (the editor only writes .srt files)."""
        full = self._subtitle_path(q, must_exist=False)
        if not full.lower().endswith(".srt"):
            raise ValueError("only .srt files are written; save as a new .srt")
        cues = []
        for i, c in enumerate(self.body_json().get("cues", []), 1):
            if not isinstance(c, dict):
                raise ValueError(f"cue {i}: not a cue")
            lines = [l for l in str(c.get("text", "")).split("\n") if l.strip()]
            try:
                start, end = float(c["start"]), float(c["end"])
            except (KeyError, TypeError, ValueError):
                raise ValueError(f"cue {i}: its start and end must be times")
            if lines and end > start >= 0:               # (an empty or zero-length cue is dropped)
                cues.append(subtitles.Cue(start, end, lines, c.get("position") or None,
                                          c.get("color") or None))
        cues.sort(key=lambda c: c.start)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        # The editor writes the cues its own way (comments, formatting it
        # does not know and cue numbers are not kept), so the first time it
        # rewrites a file in a session the file as it was is kept beside it
        # (name.srt.bak); a .bak already there is never replaced (§192).
        kept = None
        if full not in self.app.subtitles_kept:
            bak = beside(full, ".bak")
            if os.path.isfile(full) and not os.path.lexists(bak):
                shutil.copy2(full, bak)
                kept = self.app.rel(bak)
            self.app.subtitles_kept.add(full)
        tmp = beside(full, f".{os.getpid()}-{secrets.token_hex(6)}.tmp")
        try:
            with open(tmp, "x", encoding="utf-8") as f:
                f.write(subtitles.to_srt(cues))
            os.replace(tmp, full)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        self.json({"saved": True, "cues": len(cues), "media": self.app.media(),
                   **({"backup": kept} if kept else {})})

    # -- slideshows --------------------------------------------------------------
    def api_post_slideshow(self, q):
        """Render (or reuse) a slideshow title so the page can play it."""
        body = self.body_json()
        project = self._title_alone(body)
        t = project.title(body["title"])
        if t is None or not t.slideshow:
            raise ValueError("not a slideshow title")
        slideshow.apply(t, project.disc_for(t), encode.probe)      # (fitted to its music)
        slideshow.ensure(t, project.disc_for(t),
                         os.path.join(os.path.dirname(t.source), f"{t.id}.log"))
        self.json({"path": self.app.rel(t.source), "duration": t.slideshow.duration,
                   "starts": t.slideshow.starts(),
                   "durations": [s.duration for s in t.slideshow.slides]})

    def api_post_clips(self, q):
        """A title made of clips: their lengths and where each starts, and the
        joined preview (rendered once, then cached) the page shows and plays."""
        body = self.body_json()
        project = self._title_alone(body)
        t = project.title(body["title"])
        if t is None or not t.clips:
            raise ValueError("not a title made of clips")
        disc = project.disc_for(t)
        total = clips.resolve(t, disc, encode.probe)
        if total <= 0:
            raise ValueError("the clips are empty")
        out = clips.preview_path(self.app.dir, t, disc)
        with self.app.clip_lock:
            if not os.path.isfile(out):
                clips.render_preview(t, disc, out, out + ".log")
        starts = clip_starts(t)
        self.json({"path": self.app.rel(out), "duration": round(total, 6), "starts": starts,
                   "clips": [{"source": self.app.rel(c.source), "in": c.start,
                              "duration": round(c.duration, 6), "start": s}
                             for c, s in zip(t.clips, starts)]})

    def api_post_paste(self, q):
        """Edit > Paste of what another project copied (DECISIONS §205):
        {payload, project, menu, page}; its files are copied into media/
        (recordings linked), clashing ids renamed. Without `write`, only
        what it would do."""
        body = self.body_json()
        data = body.get("project") or self.app.load()
        out, report = clipboard.paste(body.get("payload"), data, self.app.dir,
                                      menu_id=body.get("menu"), page=body.get("page"),
                                      write=body.get("write", True) is not False)
        self.json({"project": out, "report": report, "media": self.app.media()})

    def api_post_convert_chapter_menu(self, q):
        """A title's generated chapter menu as ordinary menus (DECISIONS
        §368): {project, title} -> {project, menus}; the page commits it,
        so one Undo takes it back."""
        from .. import convertmenu
        body = self.body_json()
        data = body.get("project") or self.app.load()
        out, report = convertmenu.convert(data, str(body.get("title", "")), self.app.path)
        self.json({"project": out, "menus": report["menus"], "kept": report["kept"]})

    def api_post_join(self, q):
        """Join files into one title (DECISIONS §205): {paths} in the order
        chosen; the clips of the new title and the notes (a recording of
        another size or frame rate is converted, one without sound is
        silent, a file with no picture cannot be joined)."""
        paths = self.body_json().get("paths")
        if not isinstance(paths, list) or not all(isinstance(x, str) for x in paths):
            raise ValueError("paths must be a list of project paths")
        full = {p: self.app.resolve(p) for p in paths}
        for p, f in full.items():
            if not os.path.isfile(f):
                raise FileNotFoundError(p)
        self.json(clips.join_check(paths, lambda p: self.app.probe(full[p])))

    # -- flowchart, project check and the disc simulator --------------------------
    def _project_from(self, body, check_files=False):
        return build_project(body.get("project") or self.app.load(), self.app.path,
                             check_files=check_files)

    def _title_alone(self, body):
        """The project with one title of it, `title`, for that title's
        picture (its clips joined, its slideshow): a fault elsewhere, in
        another title or in what this one leads to, does not take the
        picture away (§512)."""
        data = body.get("project") or self.app.load()
        less = lambda d: {k: v for k, v in d.items() if k not in NOT_ITS_PICTURE}   # noqa: E731
        if isinstance(data, dict) and isinstance(data.get("disc"), dict) \
                and isinstance(data.get("titles"), list) and isinstance(body.get("title"), str):
            mine = [less(t) for t in data["titles"] if isinstance(t, dict) and t.get("id") == body["title"]]
            if mine:
                data = dict(less(data), disc=less(data["disc"]), titles=mine[:1])
        return build_project(data, self.app.path, check_files=True)

    def api_post_graph(self, q):
        project = self._project_from(self.body_json())
        try:
            clips.apply_all(project, encode.probe)       # chapters of titles made of clips
        except OncemoreError:
            pass
        g = graph.build(project)
        seen = graph.reachable(g)
        # (unused elements go to the bottom of the flowchart)
        unused = [n["id"] for n in g["nodes"] if n["kind"] in ("menu", "title", "playlist")
                  and n["id"] not in seen]
        self.json({"graph": g, "notes": graph.check(project, codes=True), "unused": unused})

    def _sim_menu(self, project, menu, images=False):
        """Layout (and with `images`, the picture without highlights plus one
        highlight overlay per button) of a menu, cached by its definition."""
        from ..menu import MenuBuilder
        # (a title's pop-up menu on a Blu-ray: drawn over nothing too, for the title's picture; §513)
        popup = (project.disc.format != "dvd" and
                 any(t.remote_menu == menu.id for t in project.titles))
        key = json.dumps([dataclasses.asdict(menu), project.disc.standard, project.disc.aspect, popup,
                          {t.id: [t.source, t.chapters, t.aspect,
                                 [[c.source, c.start, c.end] for c in t.clips]]
                          for t in project.titles}],
                         sort_keys=True, default=str)
        with self.app.sim_lock:
            hit = self.app.sim_cache.get(key)
        if hit and (hit.get("image") or not images):
            return hit
        tools.require(["ffmpeg", "ffprobe"], need_drawtext=True)
        work = tempfile.mkdtemp(prefix="oncemore-sim-")
        try:
            mb = MenuBuilder(project, work)
            overlaps = []
            geoms = mb.layout(menu, overlaps)
            out = {"buttons": [{"id": g.id, "rect": list(g.rect), "nav": g.nav, "auto": g.auto,
                                "action": g.action} for g in geoms],
                   "overlaps": overlaps,
                   "size": [mb.dw, project.disc.height],
                   "storage": [project.disc.width, project.disc.height]}
            if images:
                png = os.path.join(work, "normal.png")
                if geoms:
                    mb.preview(menu, png, state="none")     # the buttons are in the overlays
                else:
                    tools.run([tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-y",
                               "-i", mb.render_base(menu), "-vf",
                               f"scale={mb.dw}:{project.disc.height},setsar=1",
                               "-frames:v", "1", png], what="ffmpeg (preview)")
                with open(png, "rb") as f:
                    out["image"] = "data:image/png;base64," + base64.b64encode(f.read()).decode()
                if popup and geoms:
                    inputs, drawn = mb.compose(menu, transparent=True)
                    over = os.path.join(work, "popup.png")
                    tools.run([mb.ffmpeg, "-hide_banner", "-nostdin", "-y"] + inputs +
                              ["-filter_complex", f"{drawn};[out]unpremultiply=inplace=1,"
                               f"scale={mb.dw}:{project.disc.height},setsar=1,format=rgba[over]",
                               "-map", "[over]", "-frames:v", "1", over],
                              cwd=mb.work, what="ffmpeg (preview)", timeout=600)
                    with open(over, "rb") as f:
                        out["popup"] = ("data:image/png;base64," +
                                        base64.b64encode(f.read()).decode())
                # one picture per selected button: that button highlighted, the
                # others in the menu's normal colour (if it has one)
                palette = mb.state_palette(menu, menu.highlight_color)
                out["overlays"] = {}
                for g in geoms:
                    data = png4.encode_indexed_png(mb.state_canvas(menu, geoms, "highlight", g.id),
                                                   palette)
                    out["overlays"][g.id] = ("data:image/png;base64," +
                                             base64.b64encode(data).decode())
        finally:
            shutil.rmtree(work, ignore_errors=True)
        with self.app.sim_lock:
            if len(self.app.sim_cache) > 64:
                self.app.sim_cache.clear()
            self.app.sim_cache[key] = out
        return out

    def api_post_sim(self, q):
        """One remote-control key: {project?, state?, key?} -> the new state
        and what the screen shows (no state: insert the disc)."""
        body = self.body_json()
        project = self._project_from(body)
        layouts = {m.id: self._sim_menu(project, m)["buttons"] for m in project.menus}
        clips.apply_all(project, encode.probe)
        for t in project.titles:        # (one fitted to its music: its chapters and its render; §513)
            if t.slideshow:
                try:
                    slideshow.apply(t, project.disc_for(t), encode.probe)
                except OncemoreError:   # (music that is gone: said when that title plays)
                    pass
        sim = simulate.Simulator(project, layouts)
        state = body.get("state")
        if state and (not isinstance(state, dict) or
                      (state.get("domain") == "title" and not project.title(state.get("title"))) or
                      (state.get("domain") == "menu" and not project.menu(state.get("menu")))):
            raise Refused("The title or menu shown is no longer in the project. "
                          "Start the preview again.", "player_gone")
        if not state:
            state = sim.start()
            if body.get("from_menu"):            # preview from the menu being edited
                state["log"] = []
                sim.enter_menu(state, body["from_menu"])
        elif body.get("key"):
            try:
                sim.press(state, body["key"])
            except (simulate.SimError, KeyError, IndexError) as e:
                raise ValueError(str(e))
        out = {"state": state, "view": list(sim.view(state))}
        if state["domain"] == "title":
            t = project.title(state["title"])
            # a picture from the chapter: the file playing then, and where in it
            k = state["chapter"]
            start = t.chapters[k - 1] if 0 < k <= len(t.chapters) else 0.0
            # (where seek: put it; else half a second into the chapter)
            now = state.get("time", start)
            when = now + 0.5 if abs(now - start) < 1e-6 else now
            slide = slide_at(t, when)
            path, at = (slide.image, 0.0) if slide else source_at(t, when)
            # (the angle playing: its own video, at the same time; §403)
            angle = sim.angle(state, t)
            if angle > 1:
                path = t.angles[angle - 2]
            out["title"] = {"id": t.id, "name": t.name, "source": self.app.rel(t.source),
                            "chapters": t.chapters, "chapter": k, "names": t.chapter_names,
                            "frame": {"path": self.app.rel(path), "t": round(at, 3)},
                            "time": now, "angle": angle, "angles": 1 + len(t.angles)}
            if t.buttons:
                # the buttons over the title shown then, on the disc's pixels
                duration = None
                if not t.clips and os.path.isfile(t.source):
                    duration = self.app.probe(t.source).get("duration")
                out["title"].update(
                    buttons=sim.title_buttons(t, now), duration=duration,
                    size=[project.disc.width, project.disc.height],
                    colors=[t.button_highlight, t.button_select],
                    times=sorted({0.0, *(b.start for b in t.buttons),
                                  *(b.end for b in t.buttons if b.end is not None)}))
        self.json(out)

    def api_post_routing(self, q):
        """Where the remote's arrow keys go from each button of a menu (the
        computed routing, as the disc will have it), for the stage overlay."""
        body = self.body_json()
        project = self._project_from(body)
        menu = project.menu(body.get("menu"))
        if menu is None:
            raise ValueError(f"no menu {body.get('menu')!r}")
        lay = self._sim_menu(project, menu)
        self.json({"buttons": lay["buttons"], "storage": lay["storage"],
                   "manual": {b.id: sorted((b.nav or {}).keys()) for b in menu.buttons}})

    def api_post_sim_menu(self, q):
        body = self.body_json()
        project = self._project_from(body)
        menu = project.menu(body.get("menu"))
        if menu is None:
            raise ValueError(f"no menu {body.get('menu')!r}")
        self.json(self._sim_menu(project, menu, images=True))

    def api_post_import_psd(self, q):
        """A menu from a layered Photoshop file in the project (not saved:
        the page adds it to the project, so it can be undone)."""
        from .. import psdmenu
        body = self.body_json()
        full = self.app.resolve(body.get("path"))
        if media_kind(full) != "design":
            raise PermissionError("not a Photoshop file")
        if not os.path.isfile(full):
            raise FileNotFoundError(full)
        mid = body.get("menu") or ""
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", mid):
            raise ValueError("bad menu id")
        data = body.get("project") or self.app.load()
        menu, notes = psdmenu.import_psd(full, data, mid,
                                         os.path.join(self.app.dir, "media", "psd"), self.app.dir)
        self.json({"menu": menu, "notes": notes, "media": self.app.media()})

    def api_get_templates(self, q):
        self.json({"templates": [{"id": k, **v} for k, v in templates.TEMPLATES.items()]})

    def api_post_template(self, q):
        """A new menu from a template, for the project the page is editing."""
        body = self.body_json()
        project = body.get("project") or self.app.load()
        menu = templates.make_menu(body["template"], project, body["id"], back=body.get("back"))
        self.json({"menu": menu})

    # -- menus saved as templates (Menu > Save menu as template) -----------------
    def api_get_user_templates(self, q):
        self.json({"templates": usertemplates.list_templates(), "folder": usertemplates.library()})

    def api_post_save_template(self, q):
        body = self.body_json()
        tid = usertemplates.save(body.get("menu"), body.get("name"), self.app.dir)
        self.json({"id": tid, "templates": usertemplates.list_templates()})

    def api_post_apply_template(self, q):
        body = self.body_json()
        project = body.get("project") or self.app.load() or {}
        menu = usertemplates.apply(body.get("template"), project, self.app.dir, body["id"])
        self.json({"menu": menu, "media": self.app.media()})

    def api_post_delete_template(self, q):
        usertemplates.delete(self.body_json().get("template"))
        self.json({"templates": usertemplates.list_templates()})

    # -- projects saved as templates (File > Save project as template, §184) -------
    def api_get_project_templates(self, q):
        self.json({"templates": projecttemplates.list_templates(),
                   "folder": projecttemplates.library(),
                   "presets": presets.list_presets()})

    def api_post_save_project_template(self, q):
        body = self.body_json()
        data = body.get("project") or self.app.load()
        tid = projecttemplates.save(data, body.get("name"), self.app.dir)
        self.json({"id": tid, "templates": projecttemplates.list_templates()})

    def api_post_rename_project_template(self, q):
        body = self.body_json()
        projecttemplates.rename(body.get("template"), body.get("name"))
        self.json({"templates": projecttemplates.list_templates()})

    def api_post_delete_project_template(self, q):
        projecttemplates.delete(self.body_json().get("template"))
        self.json({"templates": projecttemplates.list_templates()})

    def api_post_import_template(self, q):
        """File > Import from template: parts of a project template into the
        project the page is editing; without `write`, only what it would do
        (nothing copied), for the person to read before OK."""
        body = self.body_json()
        data = body.get("project") or self.app.load()
        out, report = projecttemplates.import_parts(
            body.get("template"), data, self.app.dir, menus=bool(body.get("menus", True)),
            disc=bool(body.get("disc")), titles=bool(body.get("titles")),
            write=bool(body.get("write")))
        self.json({"project": out, "report": report, "media": self.app.media()})

    # -- the user's own styles (Library > My styles) ------------------------------
    def api_get_user_styles(self, q):
        self.json({"styles": userstyles.list_styles(), "folder": userstyles.library()})

    def api_post_save_style(self, q):
        body = self.body_json()
        sid = userstyles.save(body.get("props"), body.get("name"), self.app.dir)
        self.json({"id": sid, "styles": userstyles.list_styles()})

    def api_post_apply_style(self, q):
        props = userstyles.apply(self.body_json().get("style"), self.app.dir)
        self.json({"props": props, "media": self.app.media()})

    def api_post_delete_style(self, q):
        userstyles.delete(self.body_json().get("style"))
        self.json({"styles": userstyles.list_styles()})

    # -- the user's own encode presets (a title's Encode presets…; §255) ---------
    def api_get_encode_presets(self, q):
        self.json({"presets": encodepresets.list_presets(), "folder": encodepresets.library()})

    def api_post_save_encode_preset(self, q):
        body = self.body_json()
        # (a title's own settings, or settings as given)
        settings = body["settings"] if "settings" in body else \
            encodepresets.settings_of(body.get("title"))
        pid = encodepresets.save(settings, body.get("name"))
        self.json({"id": pid, "presets": encodepresets.list_presets()})

    def api_post_import_encode_preset(self, q):
        pid = encodepresets.import_text(self.body_json().get("text") or "")
        self.json({"id": pid, "presets": encodepresets.list_presets()})

    def api_post_delete_encode_preset(self, q):
        encodepresets.delete(self.body_json().get("preset"))
        self.json({"presets": encodepresets.list_presets()})

    def api_post_proxy(self, q):
        full = self.app.resolve(q.get("path"))
        if media_kind(full) != "video":
            raise PermissionError("only videos have previews")
        self.json(self.app.proxy_status(full, q.get("format", "mp4"), start=True)[0])

    def api_get_proxy(self, q):
        """The finished preview, with byte ranges (WebKit requires them)."""
        fmt = q.get("format", "mp4")
        st, out = self.app.proxy_status(self.app.resolve(q.get("path")), fmt)
        ctype = self.app.PROXY_FORMATS[fmt]
        if st["state"] != "ready":
            raise FileNotFoundError(out)
        size = os.path.getsize(out)
        start, end = 0, size - 1
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", (self.headers.get("Range") or "").strip())
        partial = bool(m and (m.group(1) or m.group(2)))
        if partial:
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:                                  # bytes=-N: the last N bytes
                start = max(0, size - int(m.group(2)))
            if start > end or start >= size:
                return self._send(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, b"",
                                  ctype, {"Content-Range": f"bytes */{size}"})
        length = end - start + 1
        self.send_response(HTTPStatus.PARTIAL_CONTENT if partial else HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(out, "rb") as f:
            f.seek(start)
            left = length
            try:
                while left > 0:
                    chunk = f.read(min(left, 1 << 16))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass                               # the player dropped this range

    def api_get_file(self, q):
        full = self.app.resolve(q.get("path"))
        if media_kind(full) not in ("image", "subtitle", "font"):
            raise PermissionError("only images, subtitles and fonts are served")
        if os.path.splitext(full)[1].lower() in UNDRAWN_IMAGES:
            self._send(HTTPStatus.OK, self.app.picture(full), "image/png")
            return
        with open(full, "rb") as f:
            self._send(HTTPStatus.OK, f.read(),
                       mimetypes.guess_type(full)[0] or "application/octet-stream")

    def api_post_preview(self, q):
        body = self.body_json()
        with self._stoppable(body):
            self._render_preview(body.get("project") or self.app.load(), body.get("menu"), body)

    def _render_preview(self, data, menu_id, body):
        from ..menu import MenuBuilder
        # (a title with no recording yet does not stop a menu's preview: §191)
        project = build_project(data, self.app.path, check_files=True, slots=True)
        clips.thumbnail_times(project, self.app.probe)    # (as the disc's: §171)
        menu = project.menu(menu_id)
        if menu is None:
            raise ValueError(f"no menu {menu_id!r}")
        tools.require(["ffmpeg", "ffprobe"], need_drawtext=True)
        work = tempfile.mkdtemp(prefix="oncemore-gui-")
        try:
            out = os.path.join(work, "preview.png")
            res = MenuBuilder(project, work).preview(
                menu, out, button=body.get("button"), state=body.get("state", "highlight"),
                outline=bool(body.get("outline")), every=bool(body.get("every")))
            with open(out, "rb") as f:
                res["image"] = "data:image/png;base64," + base64.b64encode(f.read()).decode()
        finally:
            shutil.rmtree(work, ignore_errors=True)
        res.pop("path", None)
        self.json(res)

    def api_post_build(self, q):
        body = self.body_json()
        kind = body.get("kind", "iso")
        if kind not in ("iso", "folder", "disc"):
            raise ValueError("kind must be iso, folder or disc")
        fmt = body.get("format")                      # (None: the project's disc.format)
        if fmt not in (None, "dvd", "bluray", "web", "mp4"):
            raise ValueError("format must be dvd, bluray, web or mp4")
        if fmt in ("web", "mp4"):
            kind = "folder"
        device = body.get("device") or None
        if device is not None and not isinstance(device, str):
            raise ValueError("device must be a string")
        at = body.get("at") or None
        if at is not None and not isinstance(at, str):
            raise ValueError("at must be a time, HH:MM")
        job = self.app.start_build(kind, bool(body.get("fast")), cache=not body.get("no_cache"),
                                   device=device, fmt=fmt, joined=bool(body.get("joined")),
                                   **({"at": at} if at else {}))
        self.json({"job": job.id})

    def api_post_transcode(self, q):
        """Encode titles now (all, or `titles`), ahead of the build."""
        body = self.body_json()
        titles = body.get("titles")
        if titles is not None and not (isinstance(titles, list) and
                                       all(isinstance(x, str) for x in titles)):
            raise ValueError("titles must be a list of title ids")
        job = self.app.start_transcode(titles, bool(body.get("fast")))
        self.json({"job": job.id})

    def api_post_slideshows(self, q):
        """Render slideshows now (all, or `titles`) as a job (DECISIONS §281)."""
        titles = self.body_json().get("titles")
        if titles is not None and not (isinstance(titles, list) and
                                       all(isinstance(x, str) for x in titles)):
            raise ValueError("titles must be a list of title ids")
        self.json({"job": self.app.start_slideshows(titles).id})

    def api_post_encode_status(self, q):
        """Which titles are already transcoded (in the encode cache)."""
        body = self.body_json()
        # (no project: the one saved; none for a page of another project; §297)
        if not body.get("project") and body.get("dir") is not None and \
                os.path.realpath(body["dir"]) != self.app.dir:
            return self.json({"titles": None})
        project = self._project_from(body, check_files=True)
        self.json({"titles": build.encode_status(project, bool(body.get("fast")))})

    def api_post_copy_check(self, q):
        """Whether a title's own picture can go on the Blu-ray as it is, and
        why not (§478)."""
        body = self.body_json()
        project = self._project_from(body, check_files=True)
        self.json({"check": build.copy_check(project, body.get("title"))})

    def api_get_waveform(self, q):
        """The sound of a file drawn as a picture (PNG), for the timeline."""
        full = self.app.resolve(q.get("path"))
        if media_kind(full) not in ("video", "audio"):
            raise PermissionError("only videos and sound files have a waveform")
        w = max(64, min(int(q.get("w", 800)), 4000))
        h = max(16, min(int(q.get("h", 40)), 200))
        stream = max(0, min(int(q.get("s", 0)), 31))
        self._send(HTTPStatus.OK, self.app.waveform(full, w, h, stream), "image/png",
                   {"Cache-Control": "private, max-age=600"})

    def api_job(self, job_id, q):
        job = self.app.jobs.get(job_id)
        if job is None:
            return self.fail(HTTPStatus.NOT_FOUND, "no such job")
        since = int(q.get("since", 0))
        with job.reporter.lock:
            events = job.reporter.events[since:]
            total = len(job.reporter.events)
        left = None if job.done else job.reporter.remaining()
        self.json({"job": job.id, "kind": job.kind, "done": job.done, "ok": job.ok,
                   "events": events, "next": total,
                   # (the time gone by and the estimate of the time left, in
                   # seconds; left is null until it can be trusted: §188)
                   # (the time paused is not counted: §236)
                   "elapsed": round(job.token.clock(job.ended or time.monotonic())
                                    - job.started, 1),
                   "remaining": None if left is None else round(left),
                   "paused": job.token.paused and not job.done,
                   "pausable": job.kind != "burn_image" and job.token.pausable,
                   "cancelling": job.token.cancelled and not job.done,
                   "cancelled": job.cancelled})

    def api_post_job_cancel(self, q):
        """The app's Cancel: stop the build, transcode or burn running (or
        the burn `job` names, when several writers burn at once: §232)."""
        job_id = self.body_json().get("job")
        if job_id is not None and not isinstance(job_id, str):
            raise ValueError("job must be a job id")
        job = self.app.cancel_job(job_id)
        self.json({"job": job.id, "cancelling": True})

    def api_post_job_pause(self, q):
        """Pause (pause: true, the default) or resume the job running."""
        body = self.body_json()
        job = self.app.pause_job(body.get("pause", True) is not False)
        self.json({"job": job.id, "paused": job.token.paused})

    # -- Build > Add to queue (DECISIONS §237) -------------------------------------
    def api_get_queue(self, q):
        self.json({"queue": self.app.queue_state()})

    def api_post_queue(self, q):
        """{path?, kind, format?, fast, no_cache, joined}: a build of the
        project in `path` (a full path; none: the one open) added to the queue."""
        body = self.body_json()
        folder = self._folder_arg(body["path"]) if body.get("path") else self.app.dir
        fmt = body.get("format")
        if fmt is not None and not isinstance(fmt, str):
            raise ValueError("format must be a string")
        entry = self.app.queue_add(folder, kind=body.get("kind", "iso"), fmt=fmt,
                                   fast=bool(body.get("fast")),
                                   no_cache=bool(body.get("no_cache")),
                                   joined=bool(body.get("joined")))
        self.json({"entry": entry["id"], "queue": self.app.queue_state()})

    def _queue_id(self, body):
        v = body.get("id")
        if not isinstance(v, str) or not v:
            raise ValueError("missing id")
        return v

    def api_post_queue_move(self, q):
        body = self.body_json()
        self.app.queue_move(self._queue_id(body), int(body.get("step", 0)))
        self.json({"queue": self.app.queue_state()})

    def api_post_queue_remove(self, q):
        self.app.queue_remove(self._queue_id(self.body_json()))
        self.json({"queue": self.app.queue_state()})

    def api_post_queue_cancel(self, q):
        self.app.queue_cancel(self._queue_id(self.body_json()))
        self.json({"queue": self.app.queue_state()})

    def api_post_queue_clear(self, q):
        self.app.queue_clear()
        self.json({"queue": self.app.queue_state()})

    def api_post_reveal(self, q):
        rel = self.body_json().get("path")
        out = os.path.realpath(self.app.output_dir())
        full = os.path.realpath(rel) if isinstance(rel, str) and os.path.isabs(rel) else None
        # (a build in disc.output_folder outside the project: that folder only; §200.
        # And what the queue built of any project; §514)
        if not (full and (full == out or full.startswith(out + os.sep)
                          or rel in [e.get("output") for e in self.app.queue_state()])):
            full = self.app.resolve(rel)
        if not os.path.exists(full):
            raise FileNotFoundError(full)
        if sys.platform == "darwin":
            cmd = ["open", "-R", full]
        elif shutil.which("xdg-open"):
            cmd = ["xdg-open", os.path.dirname(full)]
        else:
            return self.json({"revealed": False, "path": full})
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.json({"revealed": True, "path": full})

    def api_post_media_remove(self, q):
        """Take a media file out of the project: moved to removed/ in the
        project folder (its name kept, " 2", " 3" ... when taken), where the
        person can put it back from. Only a file of the media list, and only
        one the saved project does not use (DECISIONS §174)."""
        rel = self.body_json().get("path")
        if not isinstance(rel, str):
            raise ValueError("path must be a string")
        full = self.app.resolve(rel)
        link = os.path.normpath(os.path.join(self.app.dir, rel))
        if os.path.islink(link):        # (a recording linked: the link goes, the file stays; §510)
            full = link
        rel = self.app.rel(full)
        if not full.startswith(self.app.dir + os.sep) or \
                rel not in {m["path"] for m in self.app.media()}:
            raise PermissionError("not a media file of the project")
        if not os.path.isfile(full):
            raise FileNotFoundError(full)
        uses = 0

        def walk(v):
            nonlocal uses
            if isinstance(v, str):
                uses += os.path.normpath(v).replace(os.sep, "/") == rel
            elif isinstance(v, list):
                for x in v:
                    walk(x)
            elif isinstance(v, dict):
                for x in v.values():
                    walk(x)
        walk(self.app.load())
        if uses:
            raise ValueError(f"{rel} is used {uses} time(s) in the project; "
                             "replace it first (File > Replace asset)")
        if self.app.busy():
            raise Refused("wait for the build or transcode to finish first", "wait_job")
        target_dir = os.path.join(self.app.dir, REMOVED_DIR)
        os.makedirs(target_dir, exist_ok=True)
        name = os.path.basename(full)
        stem, ext = os.path.splitext(name)
        dest, n = os.path.join(target_dir, name), 2
        while os.path.exists(dest):
            dest, n = os.path.join(target_dir, f"{stem} {n}{ext}"), n + 1
        shutil.move(full, dest)
        self.json({"removed": rel, "to": self.app.rel(dest), "media": self.app.media()})

    def api_post_media_restore(self, q):
        """Undo of that (§510): `path`, the file in removed/, moved back to `to`, where it was
        (its name kept, "-2", "-3" ... when another file has taken it meanwhile)."""
        body = self.body_json()
        rel, to = body.get("path"), body.get("to")
        if not isinstance(rel, str) or not isinstance(to, str):
            raise ValueError("path and to must be strings")
        name, back = os.path.basename(rel), os.path.basename(to)
        full = os.path.join(self.app.dir, REMOVED_DIR, name)
        if rel != f"{REMOVED_DIR}/{name}" or not media_kind(name) or not media_kind(back):
            raise PermissionError("not a file taken out of the project")
        if not os.path.lexists(full):
            raise FileNotFoundError(full)
        target_dir = self.app.resolve(os.path.dirname(to) or ".")
        os.makedirs(target_dir, exist_ok=True)
        stem, ext = os.path.splitext(back)
        dest, n = numbered(target_dir, stem, ext), 2
        while os.path.lexists(dest):
            dest, n = numbered(target_dir, stem, ext, n), n + 1
        shutil.move(full, dest)
        self.json({"restored": rel, "to": self.app.rel(dest), "media": self.app.media()})

    # -- Help > Check for Updates: the network only when asked (DECISIONS §145)
    def api_post_update_check(self, q):
        from .. import update
        info = update.check()
        with self.app.update_lock:
            self.app.update_asset = info["asset"] if info["newer"] else None
        self.json(dict(info, platform=sys.platform))

    def api_post_update_download(self, q):
        from .. import update
        app = self.app
        with app.update_lock:
            asset = app.update_asset
            if asset is None:
                raise ValueError("check for updates first: there is nothing newer to download")
            if app.update_state.get("state") == "running":
                raise OncemoreError("the download is already running")
            app.update_state = {"state": "running", "received": 0, "total": asset.get("size") or 0,
                                "name": asset["name"]}

        def progress(got, total):
            with app.update_lock:
                app.update_state.update(received=got, total=total)

        def run():
            try:
                path = update.download(asset, progress=progress)
                state = {"state": "done", "path": path, "name": asset["name"]}
                if sys.platform == "darwin":
                    subprocess.Popen(["open", "-R", path], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
            except OncemoreError as e:
                state = {"state": "error", "error": e.message, "hint": e.hint}
            except Exception as e:            # (a disk full, a dropped connection)
                state = {"state": "error", "error": str(e)}
            with app.update_lock:
                app.update_state = state
        threading.Thread(target=run, daemon=True).start()
        self.json({"started": True})

    # -- the check at start (DECISIONS §372): never unless the person turned it
    # on (the app asks once); then once a launch and once a day, and a failure
    # is not an error the page shows
    def _update_prefs(self):
        return {"at_start": settings.update_at_start(),
                "env": settings.update_at_start_env() is not None,
                "skipped": settings.update_skipped(),
                "last_check": settings.update_last_check()}

    def api_get_update_prefs(self, q):
        self.json(self._update_prefs())

    def api_post_update_prefs(self, q):
        body = self.body_json()
        if "at_start" in body:
            settings.set_update_at_start(body["at_start"])
        if "skip" in body:
            settings.set_update_skipped(body["skip"])
        self.json(self._update_prefs())

    def api_post_update_start_check(self, q):
        app = self.app
        with app.update_lock:
            if settings.update_at_start() is not True:
                why = "off"
            elif app.update_start_done:
                why = "launch"
            elif not settings.update_check_due(time.time()):
                why = "day"
            else:
                why = None
                app.update_start_done = True
                settings.note_update_check(time.time())
        if why:
            self.json({"checked": False, "why": why})
            return
        from .. import update
        try:
            info = update.check()
        except Exception:                 # (offline, GitHub down: nothing to say at start)
            self.json({"checked": True, "failed": True})
            return
        with app.update_lock:
            app.update_asset = info["asset"] if info["newer"] else None
        self.json(dict(info, checked=True, platform=sys.platform,
                       skipped=info["latest"] == settings.update_skipped()))

    def api_get_update_status(self, q):
        with self.app.update_lock:
            self.json(dict(self.app.update_state))

    def api_post_update_reveal(self, q):
        with self.app.update_lock:
            path = self.app.update_state.get("path")
        if not path or not os.path.exists(path):
            raise FileNotFoundError("no downloaded update")
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        self.json({"path": path})

    def api_get_backups(self, q):
        """Earlier versions of the project file (newest first)."""
        self.json({"backups": self.app.backups(), "every": self.app.BACKUP_EVERY})

    def api_get_backup(self, q):
        name = q.get("name", "")
        if not BACKUP_RE.match(name):
            raise ValueError("bad backup name")
        self.json({"project": read_json(os.path.join(self.app.backup_dir(), name))})

    def api_post_open(self, q):
        """Open a project file in the program the system uses for it (Edit
        Menu in Photoshop opens the menu's .psd)."""
        full = self.app.resolve(self.body_json().get("path"))
        if not os.path.isfile(full):
            raise FileNotFoundError(full)
        if sys.platform == "darwin":
            cmd = ["open", full]
        elif sys.platform.startswith("win"):
            os.startfile(full)          # (Windows only)
            return self.json({"opened": True, "path": full})
        elif shutil.which("xdg-open"):
            cmd = ["xdg-open", full]
        else:
            return self.json({"opened": False, "path": full})
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.json({"opened": True, "path": full})

    def api_get_stat(self, q):
        """When a project file last changed (null if it is not there)."""
        full = self.app.resolve(q.get("path"))
        try:
            st = os.stat(full)
        except OSError:
            return self.json({"exists": False, "mtime": None, "bytes": None})
        self.json({"exists": True, "mtime": st.st_mtime, "bytes": st.st_size})

    # -- projects: open, recent, save as ------------------------------------------
    def api_get_recent(self, q):
        self.json({"recent": recent_projects(), "current": self.app.dir})

    def _folder_arg(self, value):
        path = os.path.expanduser(value.strip()) if isinstance(value, str) else ""
        if not os.path.isabs(path):
            raise Refused("Choose a folder in the list, or type its whole path (it begins with /).",
                          "folder_path")
        return os.path.realpath(path)

    def api_get_dirs(self, q):
        """The folders in a folder (the page's folder chooser); with
        files=iso, also the disc images in it (File > Burn disc image),
        files=any every file in it (File > DVD-ROM content; §515)."""
        path = self._folder_arg(q.get("path") or os.path.dirname(self.app.dir))
        # (a file's own path, typed or pasted: its folder, and which file it is; §514)
        named = None
        if os.path.isfile(path):
            path, named = os.path.split(path)
        if not os.path.isdir(path):
            raise FileNotFoundError(path)
        if q.get("files") not in (None, "", "iso", "media", "any"):
            raise ValueError("files is iso, media or any")
        dirs, files = [], []
        try:
            names = sorted(os.listdir(path), key=str.lower)
        except PermissionError:
            names = []
        for n in names:
            full = os.path.join(path, n)
            want = {"iso": lambda x: x.lower().endswith(".iso"), "any": bool}.get(q.get("files"), media_kind)
            if q.get("files") and not n.startswith(".") and want(n) \
                    and os.path.isfile(full) and len(files) < 500:
                files.append({"name": n, "bytes": os.path.getsize(full)})
            if n.startswith(".") or not os.path.isdir(full):
                continue
            dirs.append({"name": n, "project": os.path.isfile(os.path.join(full, PROJECT_FILENAME))})
            if len(dirs) >= 500:
                break
        parent = os.path.dirname(path)
        out = {"path": path, "parent": parent if parent != path else None, "dirs": dirs,
               "project": os.path.isfile(os.path.join(path, PROJECT_FILENAME)),
               "home": os.path.expanduser("~")}
        if q.get("files"):
            out["files"] = files
        if named:
            out["named"] = named
        self.json(out)

    # -- File > Burn disc image ---------------------------------------------------
    WHICH_IMAGE = "Choose a disc image (a file that ends in .iso)."

    def _image_arg(self, value):
        """A disc image to burn: a path in the project (output/NAME.iso), or a
        full path chosen in the page's chooser, as File > Open project takes
        a folder (_folder_arg). Only an .iso file that is there."""
        value = value.strip() if isinstance(value, str) else ""
        if not value:
            raise Refused(self.WHICH_IMAGE, "image_path")
        full = self._folder_arg(value) if os.path.isabs(os.path.expanduser(value)) \
            else self.app.resolve(value)
        if os.path.splitext(full)[1].lower() != ".iso":
            raise Refused(self.WHICH_IMAGE, "image_path")
        if not os.path.isfile(full):
            raise FileNotFoundError(full)
        return full

    def api_get_drives(self, q):
        """The disc writers the system reports (the burn dialog's and the
        Build panel's drive list; free text stays for one not listed)."""
        self.json({"drives": burn.drives()})

    # -- File > Import from disc (DECISIONS §240) ---------------------------------
    def _disc_arg(self, value):
        """A disc to read: a full path to a folder (VIDEO_TS, or one holding
        it) or a .iso, as the page's chooser gives it."""
        full = self._folder_arg(value)
        if os.path.isfile(full) and os.path.splitext(full)[1].lower() != ".iso":
            raise Refused("Choose a VIDEO_TS folder or a disc image (.iso).", "import_path")
        if not os.path.exists(full):
            raise FileNotFoundError(full)
        return full

    def api_get_disc_titles(self, q):
        """The titles of a DVD (VIDEO_TS folder or .iso), for the person to choose."""
        from .. import discread
        path = self._disc_arg(q.get("path"))
        titles = discread.read_disc(path)
        self.json({"path": path, "label": discread.disc_label(path),
                   "titles": [{k: t[k] for k in ("number", "duration", "chapters", "standard",
                                                 "aspect", "audio", "bytes", "angles")}
                              for t in titles]})

    def api_post_import_disc(self, q):
        """The chosen titles copied into media/<disc>/ and added to the project
        the page is editing (it takes the project back as one undo step)."""
        from .. import discread
        body = self.body_json()
        path = self._disc_arg(body.get("path"))
        numbers = body.get("titles") or None
        if numbers is not None and not (isinstance(numbers, list)
                                        and all(isinstance(n, int) for n in numbers)):
            raise ValueError("titles is a list of numbers")
        data = body.get("project") or self.app.load() or {}
        out, report = discread.import_titles(path, data, self.app.dir, numbers)
        self.json({"project": out, "report": report, "media": self.app.media()})

    def api_get_disc_image(self, q):
        self.json(burn.image_info(self._image_arg(q.get("path"))))

    def api_post_burn_image(self, q):
        body = self.body_json()
        iso = self._image_arg(body.get("path"))
        device = body.get("device") or None
        if device is not None and not isinstance(device, str):
            raise ValueError("device must be a string")
        at = body.get("at") or None
        if at is not None and not isinstance(at, str):
            raise ValueError("at must be a time, HH:MM")
        # (the copies this writer burned before this one, and how many are
        # wanted when the next starts by itself: kept with the job for a page
        # opened again while it runs, which counts on from them; §279)
        run = {}
        for key in ("copies", "target"):
            v = body.get(key)
            if v is None:
                continue
            if type(v) is not int or not 0 <= v < 10 ** 6:
                raise ValueError(f"{key} must be a whole number from 0")
            run[key] = v
        job = self.app.start_burn(iso, device, body.get("speed"), test=bool(body.get("test")),
                                  wait_blank=bool(body.get("wait_blank")), at=at)
        job.run = dict(run, **({"test": True} if body.get("test") else {}))
        self.json(dict(burn.image_info(iso), job=job.id))

    def api_post_switch(self, q):
        """File > Open project / New project / Open recent: work on another
        project folder (made when `create` is set)."""
        body = self.body_json()
        path = self._folder_arg(body.get("path"))
        if self.app.busy():
            raise OncemoreError("wait for the build or transcode to finish first",
                                code="wait_job")
        if not os.path.isdir(path):
            if not body.get("create"):
                raise FileNotFoundError(path)
            os.makedirs(path)
        # all or nothing: the folder is read and checked before the app
        # works on it, so one that cannot be opened (a project file that is
        # not JSON, a folder that cannot be read) leaves the app, like the
        # page, on the project it has (§192)
        state = self._state_of(self.app.candidate(path))
        if self.app.busy():
            raise OncemoreError("wait for the build or transcode to finish first",
                                code="wait_job")
        self.app.open(path)
        note_recent(self.app.dir)
        self.json(state)

    def api_post_save_as(self, q):
        """File > Save as: the project folder (the project and its media, not
        what the build makes again) copied to a new folder, which is then the
        one being worked on."""
        body = self.body_json()
        dest = self._folder_arg(body.get("path"))
        if self.app.busy():
            raise OncemoreError("wait for the build or transcode to finish first",
                                code="wait_job")
        if dest == self.app.dir or dest.startswith(self.app.dir + os.sep):
            raise Refused("This is the project's own folder, or one in it. Type another name, or "
                          "choose a folder outside the project.", "save_as_inside")
        if os.path.exists(dest) and (not os.path.isdir(dest) or os.listdir(dest)):
            raise OncemoreError(f"There is something in {dest} already. Type another name, or "
                                "choose an empty folder.", code="save_as_exists", params={"path": dest})
        src = self.app.dir
        built = os.path.realpath(self.app.output_dir())     # (disc.output_folder; §206)
        skip = lambda d, names: [n for n in names if d == src and n in SAVE_AS_SKIP  # noqa: E731
                                 or os.path.realpath(os.path.join(d, n)) == built]
        size = 0
        for d, folders, names in os.walk(src):
            left = skip(d, folders + names)
            folders[:] = [n for n in folders if n not in left]
            size += sum(os.lstat(os.path.join(d, n)).st_size for n in names if n not in left)
        space.check([(dest, size, "the copy of the project")])
        there = os.path.isdir(dest)
        try:
            shutil.copytree(src, dest, ignore=skip, symlinks=True, dirs_exist_ok=True)
            # (as a switch: the copy is written and read before the app moves to it)
            copy_ = self.app.candidate(dest)
            if isinstance(body.get("project"), dict):      # the project as it is in the page
                copy_.save(body["project"])
            state = self._state_of(copy_)
        except BaseException:
            # (half a copy would be "something in it already" at the next try; the folder
            # was empty or not there: all that is in it was made here; DECISIONS §552)
            shutil.rmtree(dest, ignore_errors=True)
            if there:
                os.makedirs(dest, exist_ok=True)
            raise
        self.app.open(dest)
        note_recent(self.app.dir)
        self.json(state)

    # -- exports: frames, menus and subtitles as files -----------------------------
    def _export_path(self, name):
        d = os.path.join(self.app.dir, EXPORT_DIR)
        os.makedirs(d, exist_ok=True)
        stem, ext = os.path.splitext(safe_name(name))
        full, n = numbered(d, stem, ext), 2
        while os.path.exists(full):
            full, n = numbered(d, stem, ext, n), n + 1
        return full

    def api_post_export(self, q):
        """Timeline > Save frame as file, Menu > Save menu as file, Timeline >
        Export subtitles: written to exports/ in the project folder."""
        body = self.body_json()
        kind = body.get("kind")
        if kind == "frame":
            src = self.app.resolve(body.get("path"))
            t = max(0.0, float(body.get("t", 0)))
            tools.require(["ffmpeg"])
            stamp = f"{int(t // 3600):02d}-{int(t % 3600 // 60):02d}-{t % 60:06.3f}".replace(".", "_")
            out = self._export_path(f"{os.path.splitext(os.path.basename(src))[0]}-{stamp}.png")
            tools.run([tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-ss", f"{t:.3f}",
                       "-i", src, "-frames:v", "1", "-vf", "scale=trunc(iw*sar/2)*2:ih,setsar=1",
                       "-update", "1", out], what="ffmpeg (frame)")
        elif kind == "menu":
            from ..menu import MenuBuilder
            project = build_project(body.get("project") or self.app.load(), self.app.path,
                                    check_files=True)
            menu = project.menu(body.get("menu"))
            if menu is None:
                raise ValueError(f"no menu {body.get('menu')!r}")
            state = body.get("state", "highlight")
            if state not in ("normal", "highlight", "select"):
                raise ValueError("bad state")
            tools.require(["ffmpeg", "ffprobe"], need_drawtext=True)
            clips.thumbnail_times(project, self.app.probe)    # (as the disc's: §171)
            out = self._export_path(f"{menu.id}.png")
            work = tempfile.mkdtemp(prefix="oncemore-gui-")
            try:
                MenuBuilder(project, work).preview(menu, out, button=menu.default_button,
                                                   state=state)
            finally:
                shutil.rmtree(work, ignore_errors=True)
        elif kind == "subtitles":
            # SubRip, or a text script (number, timecodes in the disc's standard, text)
            src = self._subtitle_path({"path": body.get("path")})
            cues, _ = self._subtitle_cues(src, body.get("offset"))
            script = body.get("format") == "script"
            stem = os.path.splitext(os.path.basename(src))[0]
            out = self._export_path(stem + (".txt" if script else ".srt"))
            with open(out, "w", encoding="utf-8") as f:
                f.write(subtitles.to_text_script(cues, self._standard()) if script
                        else subtitles.to_srt(cues))
        elif kind == "chapters":
            # Timeline > Export chapters: the title's chapters as the page has
            # them, as a chapter file (§249)
            from .. import chapterfile
            fmt = body.get("format") or "text"
            tid = str(body.get("title", ""))
            fps = self._chapter_fps(body.get("project"), tid)
            items = [(chapterfile.keep_frame(parse_time(c.get("time", 0)), fps), c.get("name") or None)
                     for c in body.get("chapters") or []]
            text = chapterfile.write(items, fmt)
            out = self._export_path(f"{tid}-chapters{'-ogm' if fmt == 'ogm' else ''}"
                                    f"{chapterfile.EXT.get(fmt, '.txt')}")
            with open(out, "w", encoding="utf-8") as f:
                f.write(text)
        elif kind == "names_template":
            out = namelist.write_template(self._export_path("チーム名テンプレート.xlsx"))
        elif kind in ("jacket", "label"):
            # File > Print files: the case insert or the disc label, a PDF (§239)
            from .. import printables
            project = build_project(body.get("project") or self.app.load(), self.app.path,
                                    check_files=True, slots=True)
            case = body.get("case")
            if case not in (None, "dvd", "bluray"):
                raise ValueError("case is dvd or bluray")
            paper = body.get("paper") or "a4"
            if paper not in printables.PAPERS:
                raise ValueError("paper is a4 or letter")
            out = printables.make(project, os.path.join(self.app.dir, EXPORT_DIR), (kind,),
                                  case=case, paper=paper)[kind]
        elif kind == "encode_preset":
            # (the preset's own file, which Import reads back: §255)
            pr = encodepresets.get(body.get("preset"))
            out = self._export_path(f"{usertemplates._slug(pr['name'])}.oncemore-preset.json")
            with open(out, "w", encoding="utf-8") as f:
                json.dump(encodepresets.document(pr["name"], pr["settings"]), f, indent=2,
                          ensure_ascii=False)
        else:
            raise ValueError("kind must be frame, menu, subtitles, chapters, names_template, "
                             "jacket, label or encode_preset")
        self.json({"path": self.app.rel(out), "media": self.app.media()})


def make_server(project_dir, port=0):
    app = App(project_dir)
    handler = type("BoundHandler", (Handler,), {"app": app})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    app.port = server.server_address[1]
    return server, app


def serve(project_dir, port=0, open_browser=True, reporter=None):
    os.makedirs(project_dir, exist_ok=True)
    server, app = make_server(project_dir, port)
    note_recent(app.dir)
    url = f"http://127.0.0.1:{app.port}/#token={app.token}"
    msg = f"oncemore GUI for {app.dir}\n  {url}\n  (Ctrl+C to quit)"
    if reporter:
        reporter.info(msg)
    else:
        print(msg, flush=True)
    if open_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
