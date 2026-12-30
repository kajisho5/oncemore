"""Press everything that is seen in the app, with a real mouse, and say what did nothing (DECISIONS §485).

A person sees a thing and presses it. What does nothing then is a fault, unless it is plain words or
an empty part of a panel. The earlier checks asked the page which elements take a press; one that lets
the press through (`pointer-events: none`) was never in the answer, and their sample had no thumbnail.
Here everything that is drawn is found first, whatever it says of itself, and then it is pressed.
"""
import json
import os
import shutil
import subprocess
import tempfile

from tests import test_gui

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

READY = bool(sync_playwright and shutil.which("ffmpeg"))

# what may do nothing when pressed: words that explain or name, and the empty parts of the panels.
# Never one whose pointer says it can be pressed (see dead())
QUIET = {
    "the strip a dialog's buttons stand on": [".dlg-buttons"],
    "words that explain, name or count": [
        ".hint", "h2", "h3", "legend", ".seg-label", ".sub-head", ".layer-group", ".muted", ".fl", "label", "label > span", "div.field > span", ".empty",
        ".as-name", ".as-text", ".as-text > b", ".next-text", ".job-ask-text", "p", "#pv-title", "#cm-page", ".tl-empty span", ".monitor.empty .tc-amber",
        ".align-tools", ".look-ends span", "#sim-status", "#sim-status > b", ".unused-label", ".design-bar > span:first-child",
        ".as-how", ".as-problems b.warn", ".cset .pct", ".cs-head > span:first-child"],
    # (§581: the menu's own buttons, small, beside the colours they have then)
    "the picture that shows a state's colours": [".cs-sample", ".cs-sample *"],
    # (a pixel wide: whether a point of the grid lies on one is the window's size and the fonts' doing)
    "the edge of a window, and the line between two groups of buttons": [".float-window", ".sep"],
    # (what is pressed there is the menu's buttons, the video and the remote's keys; two presses on the
    # picture open what is on the screen)
    "the television of the Simulator: its picture, the line over it, the body of the remote": ["#sim-screen > .base", "#sim-screen > .pop", "#sim-screen > .hl", "#sim-osd", "#remote"],
    "the start screen and a dialog: the ground, the head, the words that explain": [
        ".welcome", ".np-dialog", ".np-brand", ".np-brand > img", ".dlg-title", ".dlg-page", "#np-tx", ".np-info > span", ".modal-card", "#qd-unit"],
    # (.monitor-screen: the ground round the Monitor's picture, as .stage-wrap is round a menu's; it has a grey of its own since §495)
    "the empty part of a panel, a bar or a list": [
        "#topbar", "#menurow", "#toolbar", "#layout", ".cs-set", ".cs-head", ".panel", ".frame", ".panel-head", ".panel-body", ".tabbar", ".monitor", ".monitor-screen", ".monitor-bar",
        ".monitor-extra", ".viewer-bar", ".tl-head", ".tl-body", "#tl", ".tl-row", ".tl-row.lane-over > .tl-label", ".tl-tcs", ".card", ".proj-table", ".phead", ".as-line", "#assistant", "#as-panel", ".next-step", ".panel-foot",
        ".job-ask", ".fw-title", ".fw-body", ".chapter-list li", "#flow", "svg.flow-svg", ".stage-wrap", ".insp-foot", "#statusbar", "#stage", "#stage > .bg", ".tl-empty .tl-ruler", ".group", ".row", "hr", ".sim-screen",
        ".as-panel", ".as-problems li"],
}


def make(folder, fmt="dvd", two=None):
    """A project with everything a project can show (test_the_sample_shows_everything keeps it so)."""
    m = os.path.join(folder, "media")
    os.makedirs(m)

    def ff(*a):
        subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
    for n, f in (("one.mp4", 440), ("two.mp4", 660)):
        ff("-f", "lavfi", "-i", "testsrc=s=160x90:r=25:d=24", "-f", "lavfi", "-i", f"sine={f}:duration=24", "-c:v", "mpeg4", "-g", "25", "-c:a", "aac", f"{m}/{n}")
    for n, c, s in (("photo.png", "teal", "320x180"), ("photo2.png", "orange", "320x180"), ("back.png", "navy", "720x480"), ("logo.png", "red@0.8", "120x60,format=rgba")):
        ff("-f", "lavfi", "-i", f"color=c={c}:s={s}", "-frames:v", "1", f"{m}/{n}")
    ff("-f", "lavfi", "-i", "sine=330:duration=24", f"{m}/talk.wav")
    with open(f"{m}/words.srt", "w", encoding="utf-8") as f:
        f.write("1\n00:00:01,000 --> 00:00:04,000\nHello there\n\n2\n00:00:06,000 --> 00:00:09,000\nSecond line\n")
    d = {"version": 1, "disc": {"label": "EVERYTHING", "standard": "NTSC", "aspect": "16:9", "first_play": "title:t1", "title_key": "menu:main", "theme": {"highlight_color": "#FFD400"}},
         "titles": [
             {"id": "t1", "name": "Concert", "source": "media/one.mp4", "angles": ["media/two.mp4"], "end_action": "menu:main", "remote_menu": "pop" if fmt == "bluray" else "main",
              "auto_chapter_menu": {"title": "Scenes", "back": "menu:main", "chapters_per_page": 4},
              "chapters": [{"time": 0, "name": "Opening"}, {"time": 5, "name": "Second act"}, {"time": 10, "name": "Third"}, {"time": 14, "name": "Fourth"}, {"time": 18, "name": "Finale"}],
              "audio_tracks": [{"lang": "ja"}, {"source": "media/talk.wav", "lang": "en"}], "subtitles": [{"file": "media/words.srt", "lang": "en"}]},
             {"id": "t2", "name": "Joined", "clips": [{"source": "media/one.mp4", "out": 8}, {"source": "media/two.mp4", "in": 2, "out": 12, "transition": "fade", "transition_duration": 1}],
              "chapters": [{"time": 0, "name": "A"}, {"time": 6, "name": "B"}], "end_action": "menu:main"},
             {"id": "t3", "name": "Pictures", "end_action": "menu:main", "slideshow": {"transition": "dissolve", "transition_duration": 0.5, "audio": "media/talk.wav",
              "slides": [{"image": "media/photo.png", "duration": 4}, {"image": "media/photo2.png", "duration": 4}]}},
             {"id": "t4", "name": "Quiz", "source": "media/two.mp4", "in": 1, "out": 23, "end_action": "title:t2",
              "buttons": [{"id": "yes", "start": 2, "end": 8, "x": 100, "y": 300, "width": 160, "height": 60, "action": "title:t1"},
                          {"id": "no", "start": 2, "end": 8, "x": 420, "y": 300, "width": 160, "height": 60, "action": "title:t2"}]}],
         "playlists": [{"id": "best", "name": "Highlights reel", "items": ["t1:2", "t2"], "end_action": "menu:main"}],
         "menus": [
             {"id": "main", "background": "media/back.png", "audio": "media/talk.wav", "guides": {"horizontal": [440], "vertical": [360]},
              "texts": [{"text": "Welcome", "x": 60, "y": 30, "underline": True}, {"text": "縦書き", "x": 660, "y": 40, "size": 24, "vertical": True},
                        {"text": "Boxed words that wrap in it", "x": 40, "y": 390, "size": 18, "width": 150}, {"text": "Turned", "x": 520, "y": 40, "size": 20, "rotate": 20}],
              "shapes": [{"x": 300, "y": 30, "w": 120, "h": 50, "color": "#224466"}],
              "images": [{"file": "media/logo.png", "x": 440, "y": 90, "w": 120, "h": 60, "opacity": 0.9}],
              "buttons": [{"id": "play", "label": "PLAY", "x": 60, "y": 100, "action": "title:t1", "underline": True},
                          {"id": "chap", "label": "CHAPTERS", "x": 60, "y": 150, "action": "menu:chapters_t1", "highlight": "frame"},
                          {"id": "thumb", "label": "JOINED", "x": 60, "y": 340, "size": 20, "action": "title:t2", "thumbnail": {"x": 60, "y": 230, "w": 160, "h": 90}},
                          {"id": "pic", "image": "media/logo.png", "width": 100, "x": 300, "y": 160, "action": "title:t3", "label": "Pictures"},
                          {"id": "drawn", "label": "BEST", "x": 480, "y": 200, "action": "playlist:best", "highlight": "drawn", "highlight_area": {"x": 440, "y": 195, "w": 30, "h": 30, "form": "ellipse"}},
                          {"id": "bare", "x": 300, "y": 260, "action": "chapter:t1:5", "thumbnail": {"x": 300, "y": 260, "w": 128, "h": 85, "mask": "rounded"}},
                          {"id": "over", "highlight_image": "media/logo.png", "width": 90, "x": 580, "y": 300, "action": "title:t4"},
                          {"id": "lang", "label": "ENGLISH", "x": 480, "y": 390, "size": 22, "action": "audio:2"}]},
             {"id": "second", "background_video": "media/two.mp4", "duration": 10, "pages": 2, "end_action": "menu:main",
              "buttons": [{"id": "back", "label": "BACK", "x": 60, "y": 400, "action": "menu:main"}, {"id": "p2", "label": "PAGE TWO", "x": 60, "y": 300, "page": 2, "action": "title:t4"}]}]}
    if fmt == "bluray":
        d["disc"]["format"] = "bluray"
        d["titles"][3].pop("buttons")
        d["titles"][0].pop("angles")
        d["menus"].append({"id": "pop", "popup_shows": "buttons", "buttons": [{"id": "x", "label": "RESUME", "x": 60, "y": 380, "action": "title:t1"}]})
    if test_gui.ENGINE if two is None else two:       # (what 2.0 has besides)
        more(d, fmt, m, ff)
    with open(os.path.join(folder, "project.oncemore.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    return d


def more(d, fmt, media, ff):
    """What 2.0 can show besides, put into the sample where the Rust engine runs (DECISIONS §491)."""
    # 2.0 picture
    d["titles"][0].update({"rotate": 180, "flip": "horizontal", "angle_looks": [{"flip": "none"}], "adjust": {"brightness": 0.1, "crop": {"x": 0.1, "y": 0.1, "w": 0.8, "h": 0.8}},
                           "overlays": [{"text": "Opening", "x": 90, "y": 360, "size": 30, "outline": "#000000", "start": 1, "end": 6, "fade_in": 0.5, "fade_out": 0.5},
                                        {"file": "media/logo.png", "x": 560, "y": 40, "w": 80, "start": 0, "end": 4}]})
    # 2.0 sound
    d["titles"][1].update(fade={"in": 1, "out": 2}, audio={"own_db": -3, "denoise_db": 6, "speech": [[4, 7]], "music": [{"file": "media/talk.wav", "end": 15, "volume_db": -12, "duck_db": 12, "fade_in": 1}],
                                                           "voice": [{"file": "media/talk.wav", "start": 9, "to": 3, "duck_db": 9}]})
    # 2.0 menus
    d["menus"].append({"id": "designed", "design": {"id": "programme", "view": "left", "set": "designed", "part": "top", "pictures": [{"title": "t1", "time": 1}],
                                                    "colors": {"deep": "#0A0A20", "ink": "#FFF6E6", "accent": "#F0CF94"}},
                       "background_color": "#0A0A20", "normal_color": "#FFFFFF", "highlight_text_color": "#FFD400", "normal_width": 1, "shapes": [{"x": 0, "y": 0, "w": 460, "h": 480, "color": "#0A0A20E0", "role": "veil", "fade": {"to": "right", "hold": 0.3}},
                                                                {"x": 500, "y": 60, "w": 160, "h": 90, "filled": False, "border": {"color": "#FFFFFF", "width": 3}}],
                       "texts": [{"text": "Heading", "x": 84, "y": 120, "size": 50, "role": "heading"}],
                       "buttons": [{"id": "play", "label": "Play", "x": 84, "y": 394, "size": 22, "action": "title:t1", "role": "item"},
                                   {"id": "lined", "label": "Scene", "x": 500, "y": 300, "size": 18, "action": "title:t2", "highlight": "text",
                                    "thumbnail": {"x": 500, "y": 200, "w": 128, "h": 85, "border": {"color": "#FFFFFF", "gap_x": 4, "gap_y": 4}}}]})
    d["menus"][-1].update(highlight_glow=8, audio="media/talk.wav", audio_start=0.1, audio_gain_db=-1)
    for item in (d["menus"][-1]["texts"][0], d["menus"][-1]["buttons"][0]):
        item.update(glow={"color": "#3FA9FF"}, gradient=["#FFFFFF", "#99CCFF"], shadow_blur=3)
    d["menus"][-1]["buttons"][0].update(hide_normal=True, state_colors={"highlight_text": "#EEFF00"})
    d["menus"][-1]["shapes"][1].update(above_images=True, locked=False)
    d["menus"][0]["images"][0]["locked"] = False
    # 2.0 look
    # 2.0 check
    # 2.0 reopen
    # 2.0 encode
    d["titles"][0]["transcode"] = "auto"
    if fmt == "bluray":
        d["disc"].setdefault("bluray", {})["fit"] = "disc"
    # 2.0 avchd
    d["titles"][1]["avchd_video"] = "progressive"
    # 2.0 uhd
    d["disc"]["uhd"] = {"target": "BD50"}
    d["titles"][2]["dynamic_range"] = "hdr10"
    # 2.0 speed


# a report of a disc that was tried, as the engine gives it (rust/src/tried/report.rs)
TRIED = (lambda w: {"id": "x", "path": "/x/EVERYTHING.iso", "kind": "dvd", "line": w("2 faults were found on the disc."), "end": w("See the faults."), "first": w("t1, chapter 1"),
                    "first_picture": None, "counts": {"faults": 1, "notes": 0}, "every_picture": False,
                    "faults": [{"code": "try_wrong_place", "say": w("Menu \"main\", button \"PLAY\": pressed Enter."), "at": {"menu": "main", "button": "play"}}], "notes": [],
                    "unseen": [{"code": "try_not_looked", "say": w("Not looked at: how it sounds."), "at": {}}],
                    "menus": [{"id": "main", "name": w("Menu \"main\""), "picture": None, "buttons": [
                        {"id": "play", "label": "PLAY", "x": 10, "y": 20, "w": 20, "h": 10, "came": w("t2, chapter 1"), "state": "wrong"},
                        {"id": "chap", "label": "CHAPTERS", "x": 10, "y": 40, "w": 20, "h": 10, "came": w("menu \"chapters_t1\""), "state": "right"}]}],
                    "titles": [{"id": "t1", "name": w("Concert"), "number": 1, "length_text": "0:24.0", "wanted_text": "0:24.0", "chapters": [{"at": 0, "text": "0:00.0", "picture": None}],
                                "sounds": [w("sound 1")], "subtitles": [], "angles": 1, "busiest": None, "last_picture": None}],
                    "disc": [{"name": w("Size"), "value": w("0.1 GB")}]})(lambda x: {"en": x, "ja": x})


def on(kind, i):
    return f"select('menu','main');S.element={{kind:'{kind}',i:{i}}};S.sels=[S.element];renderAll()"


VIEWS = {
    "disc": "select('disc')", "t1": "select('title','t1')", "t2": "select('title','t2')", "t3": "select('title','t3')", "t4": "select('title','t4')", "best": "select('playlist','best')",
    "main": "select('menu','main')", "routing": "S.showRouting=true;select('menu','main')", "text": on("text", 0), "shape": on("shape", 0), "image": on("image", 0),
    "button": on("button", 0), "thumb": on("button", 2), "drawn": on("button", 4), "bare": on("button", 5),
    "many": "select('menu','main');S.element={kind:'button',i:0};S.sels=[S.element,{kind:'button',i:1},{kind:'text',i:0}];renderAll()",
    "chmenu": "select('menu','chapters_t1')", "second": "select('menu','second')", "flow": "select('flow')", "build": "select('build')", "sim": "select('sim')",
    "library": "select('menu','main');document.querySelector('[data-tab=library],[data-ptab=library]')?.click()", "pop": "select('menu','pop')",
    "simpop": "S.sim=S.simFrom=null;select('sim');setTimeout(()=>simCall('menu'))",      # (a Blu-ray's pop-up menu over the film, asked for when the disc is in; §513)
    "menus": "select('menu','main');S.leftTab='menus';renderSidebar()", "timelines": "select('menu','main');S.lastTitle='t1';S.leftTab='timelines';renderSidebar()",
    "assistant": "select('menu','main');S.assistOpen=true;renderAssist()",
    "untitled": "S.lastTitle=null;select('playlist','best')",        # (no title opened yet: the empty timeline)
    # (a disc begins: the start screen with a project left for it, and Quick disc with a recording; §510)
    "start": "S.cameFrom='/x/Last year';S.recent=[{path:'/x/Wedding',exists:true}];S.sel={view:'disc'};S.project=null",
    "quick": "S.sel={view:'disc'};S.project=null;renderAll();quickDiscBox([new File(['x'],'a.mp4')])",
    # (what only 2.0 has: for tests that run with the Rust engine; DECISIONS §491)
    # 2.0 picture
    "over": "select('title','t1');choosePiece('t1','overlays',0)", "overpic": "select('title','t1');choosePiece('t1','overlays',1)", "crop": "select('title','t2');cropPicture()",
    # 2.0 sound
    "music": "select('title','t2');S.piece={title:'t2',lane:'music',i:0};renderAll()",
    "voice": "select('title','t2');S.piece={title:'t2',lane:'voice',i:0};renderAll()",
    # 2.0 menus
    "designed": "select('menu','designed')", "own_design": "select('menu','second')",
    # 2.0 look
    # 2.0 check
    "tried": f"triedView({json.dumps(TRIED)}, false)", "try_a_disc": "tryDiscBox()",
    # 2.0 reopen
    "burn_finished": "burnFinishedBox()",
    "import_titles": "importDiscBox()",
    # 2.0 encode
    # 2.0 avchd
    "avchd": "S.buildFormat='avchd';select('build')",
    # 2.0 uhd
    "uhd": "S.buildFormat='uhd';select('build')", "uhdtitle": "S.buildFormat='uhd';select('title','t1')", "uhdmenu": "S.buildFormat='uhd';select('menu','main')",
    # 2.0 speed
}

# what a view has only when an answer of the app is in: waited for, or it would be looked at without it
THERE = {"assistant": "#as-panel .as-problems li", "simpop": "#sim-screen > .pop"}

# the same in every view: pressed in these three, and left alone in the rest
EVERYWHERE = "#topbar, #toolbar, #tools, #statusbar, #sidebar"
WHOLE = ("disc", "t1", "main", "start")          # (the menu bar lies over the start screen; §510)

# how many things a view shows at least, where they are fewer than in the others
FEW = {"untitled": 8, "start": 10, "quick": 8}
# (the flowchart draws itself a second time when its panel has its size: an answer to nothing)
REST = {"flow": 350, "build": 350}

# everything drawn, one of each kind: the point to press, how it looks, and what its pointer says.
# (for the asking alone every element takes the pointer, or what lets it through would not be found)
# what a view has only when an answer of the app is in: waited for, or it would be looked at without it
THERE = {"assistant": "#as-panel .as-problems li"}

# an element as it is called in the list, whatever is chosen or lit just now; and the one that is called so
NAMED = r"""  const name = (k) => !k ? "" : k.tagName.toLowerCase() + (k.id && !/\d/.test(k.id) ? "#" + k.id : "") + [...k.classList].filter((c) => !/^(on|active|selected|sel|active-frame|highlight|lit|framed|open)$/.test(c)).map((c) => "." + c).join("");
  const own = (e) => [...e.childNodes].filter((k) => k.nodeType === 3).map((k) => k.textContent).join(" ").trim();
  const called = (e) => [name(e.parentElement?.parentElement), name(e.parentElement), name(e)].filter(Boolean).join(" > ");
  const says = (e) => own(e).replace(/\s+/g, " ").slice(0, 40);
  // (by its place in the page; and when another stands there, for something came before it or went, by what it is called:
  // the words of another element were pressed 68 points beside it, and "nothing happened")
  const found = (i) => { const is = (e) => called(e) === i.key && says(e) === i.words, e = document.querySelector(i.path); return e && is(e) ? e : [...document.querySelectorAll("*")].find(is) || e; };
"""
SEEN = r"""([quiet, skip]) => {
""" + NAMED + r"""
  const st = document.createElement("style"); st.textContent = "*{pointer-events:auto !important}"; document.head.appendChild(st);
  const seen = new Map();
  for (let y = 2; y < innerHeight; y += 5) for (let x = 2; x < innerWidth; x += 5) { const e = document.elementFromPoint(x, y); if (e) { if (!seen.has(e)) seen.set(e, []); seen.get(e).push([x, y]); } }
  // (a line a pixel wide lies on a point of the grid or between two, as the fonts and the size of the
  // window have it: what the grid did not meet is asked at its own edges, or another machine finds it)
  for (const e of document.body.querySelectorAll("*")) {
    const r = e.getBoundingClientRect(), mx = r.x + r.width / 2, my = r.y + r.height / 2;
    if (seen.has(e) || !r.width || !r.height) continue;
    const edge = [[mx, r.y + 0.5], [r.right - 0.5, my], [mx, r.bottom - 0.5], [r.x + 0.5, my]].filter(([x, y]) => document.elementFromPoint(x, y) === e);
    if (edge.length) seen.set(e, edge);
  }
  st.remove();
  const clear = (c) => !c || c === "transparent" || /rgba\(.*, 0\)$/.test(c);
  const back = (e) => { for (let x = e; x; x = x.parentElement) { const c = getComputedStyle(x).backgroundColor; if (!clear(c)) return c; } return ""; };
  const out = new Map();
  for (const [e, pts] of seen) {
    if (skip && e.closest(skip)) continue;
    const cs = getComputedStyle(e), text = own(e);
    const line = ["Top", "Right", "Bottom", "Left"].some((s) => parseFloat(cs["border" + s + "Width"]) > 0 && !clear(cs["border" + s + "Color"])) || (parseFloat(cs.outlineWidth) > 0 && cs.outlineStyle !== "none" && !clear(cs.outlineColor));
    const pic = /^(IMG|CANVAS|VIDEO|svg|path|line|rect|circle|polygon|polyline|use|text|INPUT|SELECT|TEXTAREA|BUTTON)$/.test(e.tagName) || cs.backgroundImage !== "none" || !!cs.maskImage && cs.maskImage !== "none";
    const fill = !clear(cs.backgroundColor) && e.parentElement && cs.backgroundColor !== back(e.parentElement);
    if (!text && !line && !pic && !fill) continue;
    const r = e.getBoundingClientRect(), cx = r.x + r.width / 2, cy = r.y + r.height / 2;
    pts.sort((a, b) => Math.hypot(a[0] - cx, a[1] - cy) - Math.hypot(b[0] - cx, b[1] - cy));
    // (where it is in the page: things move when the view is opened anew)
    const path = []; for (let k = e; k && k !== document.documentElement; k = k.parentElement) { if (k.id && !/\d/.test(k.id)) { path.unshift("#" + CSS.escape(k.id)); break; } path.unshift(`${k.localName}:nth-child(${[...k.parentElement.children].indexOf(k) + 1})`); }
    const [x, y] = pts[0], hit = document.elementFromPoint(x, y), cursor = getComputedStyle(hit).cursor;
    const key = called(e);
    // (one of each kind, and never one that is chosen already or greyed while another is not: of the tabs only the
    // chosen one would be looked at, of the rows' arrows only the first row's, which is greyed; §507)
    const had = out.get(key);
    if (had && !had.already && !had.grey) continue;
    // (what is chosen already, the field the cursor is in, and what is greyed, changes nothing when it is pressed again; the words of a
    // box that cannot be ticked are greyed too, or they look as if they could be pressed)
    const already = !!hit.closest(".active, .on, .selected, .sel, [aria-pressed=true], [aria-selected=true], [aria-checked=true], input[type=radio]:checked") && !hit.closest(".stage .el, .stage .thumb-pv") || hit === document.activeElement && hit.localName === "input", of = hit.closest("label"), grey = !!hit.closest(":disabled, [aria-disabled=true]") || !!of?.control?.disabled && parseFloat(getComputedStyle(of).opacity) < 1;
    if (had && (already || grey)) continue;
    out.set(key, { x, y, path: path.join(" > "), dx: x - r.x, dy: y - r.y, key, says: cursor, already, grey, slider: hit.matches("input[type=range]"), words: says(e), quiet: !/^(auto|default|text)$/.test(cursor) ? "" : e.localName === "td" && !text ? "the rule under a row of a table" : Object.keys(quiet).find((why) => e.matches(quiet[why].join(","))) || "" });
  }
  return [...out.values()];
}"""

WATCH = r"""() => {
  const w = window.__press ||= { n: 0, obs: null };
  w.n = 0; w.obs?.disconnect();
  // (a panel pressed is the one in use, and says so with its edge: that is not an answer to the press)
  w.obs = new MutationObserver((l) => { w.n += l.filter((m) => !(m.type === "attributes" && (m.attributeName === "title" || m.target.classList?.contains("frame"))) && !m.target.closest?.("#save-state")).length; });
  w.obs.observe(document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true });
  w.scrolled = 0; w.colours = 0;
  if (!w.listens) {
    w.listens = 1; addEventListener("scroll", () => { w.scrolled += 1; }, true);
    // (the browser opens its colours over the page, which is not told: the field was pressed, and nothing kept the press from it)
    addEventListener("click", (e) => { if (!e.defaultPrevented && e.target.matches?.("input[type=color]:enabled")) w.colours += 1; });
  }
  // (a tick, a slider's knob: they change what a field holds and nothing in the page's tree)
  w.holds = () => JSON.stringify([...document.querySelectorAll("input, select, textarea")].map((e) => /^(checkbox|radio)$/.test(e.type) ? e.checked : e.value)); w.held = w.holds();
  w.focus = document.activeElement; w.at = JSON.stringify([S.sel, S.element, S.sels, S.time, S.playhead, S.tool]);
}"""
# what stood there when a press did nothing: for the report, since on another day it is answered (§540)
STOOD = "(i) => {" + NAMED + r""" const e = found(i), r = e?.getBoundingClientRect(); if (!r) return "gone";
  const x = r.x + i.dx, y = r.y + i.dy, n = (k) => k ? k.localName + (k.id ? "#" + k.id : "") + [...k.classList].map((c) => "." + c).join("") : "nothing";
  const above = []; for (let k = e; k && k !== document.body; k = k.parentElement) for (let b = k.previousElementSibling; b; b = b.previousElementSibling) { const q = b.getBoundingClientRect(); if (q.height && q.width && q.bottom <= r.y && !b.closest("#stage")) above.push(`${n(b)} ${Math.round(q.y)}+${Math.round(q.height)}`); }
  return JSON.stringify({ box: [r.x, r.y, r.width, r.height].map(Math.round), pressed: [Math.round(x), Math.round(y)], hit: n(document.elementFromPoint(x, y)), chosen: S.element, tool: S.tool, focus: n(document.activeElement), above }); }"""
ANSWER = r"""() => { const w = window.__press, a = document.activeElement;
  // (the focus answers where something is typed or a list opens. On a button it does not: WebKit, and so the Mac app, gives a
  // button or a tick box that is pressed no focus at all, and in Chromium the line around it was all that came of a dead one; §507)
  const typed = a !== w.focus && !!a?.matches("input:not([type=checkbox], [type=radio], [type=range], [type=color], [type=button]), textarea, select, [contenteditable=true]");
  return w.n > 0 || w.scrolled > 0 || w.colours > 0 || typed || w.held !== w.holds() || w.at !== JSON.stringify([S.sel, S.element, S.sels, S.time, S.playhead, S.tool]); }"""
FRESH = r"""(js) => {
  try { closeChapterEdit?.(); } catch (e) {}
  try { closeModal(); closePopups(); } catch (e) {}
  document.querySelectorAll(".ch-edit").forEach((x) => x.remove());
  S.leftTab = "project"; S.rightTab = "layers"; S.assistOpen = false; S.tlZoom = 1; S.menuZoom = 0; S.showRouting = false; S.flowPages = false; S.flowOpen = null; S.tool = "select"; S.preview = null; S.element = null; S.sels = []; S.playhead = {}; S.playing = false; S.lastTitle = "t1";
  // (what a press before this one took away: the app opened anew has them, and everything after them in the stage would be another by its place)
  S.showSafe = true; S.showGuides = true; S.snap = true; S.spView = null;
  if (JSON.stringify(S.project) !== window.__orig) { S.project = JSON.parse(window.__orig); }
  // (what the app remembers of a press goes back too, the assistant put away, a panel's width: or every press after it meets another view)
  const kept = PREF_KEYS.filter((k) => k !== "lang" && store.get(k, null) !== null);
  kept.forEach((k) => { localStorage.removeItem("oncemore." + k); prefSave(k, null); });
  if (kept.length) { prefFlush(); applyTheme(); applyBrightness(); initSplitters(); }
  document.activeElement?.blur?.(); window.scrollTo(0, 0);
  (0, eval)(js); renderAll();
}"""


class Presser:
    """One browser page on the sample, put back as it was after each press."""

    def __init__(self, page, server, folder):
        self.page, self.server, self.asked, self.there = page, server, 0, None
        self.file = os.path.join(folder, "project.oncemore.json")
        with open(self.file, encoding="utf-8") as f:
            self.first = f.read()
        # (what is not saved yet is left behind; any other question is answered No, and is an answer to the press)
        page.on("dialog", lambda d: d.accept() if d.type == "beforeunload" else (self._heard(), d.dismiss()))
        # (a file asked for, a folder opened in the Finder: an answer the page itself does not show)
        page.on("filechooser", lambda c: self._heard())
        page.on("request", lambda r: self._heard() if r.method == "POST" and "/api/project" not in r.url else None)
        page.add_init_script("""(() => { const ask = window.fetch; window.__waits = 0;
          window.fetch = (...a) => { window.__waits += 1; return ask(...a).finally(() => { window.__waits -= 1; }); }; })();""")
        self.open()

    def open(self):
        """The app opened anew on the sample as it was: nothing is left of what was pressed."""
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(self.first)
        self.page.goto("about:blank")
        self.page.goto(f"{self.server.base}/#token={self.server.app.token}")
        self.page.wait_for_function("() => typeof S !== 'undefined' && !!S.project")
        self.page.evaluate("() => { localStorage.clear(); LANG = 'ja'; window.__orig = JSON.stringify(S.project); window.open = () => null; renderAll(); }")

    def _heard(self):
        self.asked += 1

    def fresh(self, js, quiet=250, answered=False):
        """The view as it opens, with the page come to rest; `answered`: and every question it asked
        the app answered, every picture there (an answer still on its way draws a list or a chart anew:
        under the mouse, or after the view was looked at; a picture on its way has no height)."""
        self.page.evaluate(FRESH, js)
        if self.there:
            self.page.locator(self.there).first.wait_for(timeout=30000)
        self.page.wait_for_function("""([ms, answered]) => { const w = window.__rest ||= {}; if (!w.obs) { w.t = Date.now(); w.obs = new MutationObserver(() => { w.t = Date.now(); }); w.obs.observe(document.body, { subtree: true, childList: true, characterData: true }); }
          if (answered && (window.__waits || [...document.images].some((i) => !i.complete && i.loading !== "lazy"))) w.t = Date.now();
          if (Date.now() - w.t < ms) return false; w.obs.disconnect(); w.obs = null; return true; }""", arg=[quiet, answered], timeout=30000)

    def press(self, i, drag=False, wait=80):
        """Whether anything came of a press (or a drag) on it; None when it is not there now."""
        pg = self.page
        at = pg.evaluate("(i) => {" + NAMED + """ const e = found(i); if (!e) return null; e.scrollIntoView({ block: "nearest", inline: "nearest" });
          const r = e.getBoundingClientRect(), x = r.x + i.dx, y = r.y + i.dy; if (!r.width && !r.height) return null;
          // (something else lies over that point now, a panel that has grown: it is not seen there. Asked as SEEN asks)
          const st = document.createElement("style"); st.textContent = "*{pointer-events:auto !important}"; document.head.appendChild(st);
          const hit = document.elementFromPoint(x, y); st.remove();
          return hit && (hit === e || e.contains(hit) || hit.contains(e)) ? [x, y] : null; }""", i)
        if not at:
            return None
        x, y = at
        pg.mouse.move(x, y)
        pg.wait_for_timeout(20)            # (its look under the pointer is not an answer)
        if pg.evaluate("([x, y]) => !!document.elementFromPoint(x, y)?.closest(':disabled, [aria-disabled=true]')", [x, y]):
            return None                    # (a greyed button that shows under the pointer: a row's ▲ on the first)
        pg.evaluate(WATCH)
        self.asked = 0
        pg.mouse.down()
        if drag:
            pg.mouse.move(x + 24, y + 14, steps=4)
        pg.mouse.up()
        for left in range(wait // 40, -1, -1):
            if pg.evaluate(ANSWER) or self.asked:
                return True
            if left:
                pg.wait_for_timeout(40)
        return False

    def dead(self, view):
        """What is pressed in the view, and which of it does nothing: [{key, words, says}] twice."""
        js, self.there = VIEWS[view], THERE.get(view)
        self.fresh(js, 500, True)
        # (what is marked hidden and stands there all the same: a class that says how it is laid out wins over the mark)
        self.ghosts = self.page.evaluate("() => [...document.querySelectorAll('[hidden]')].filter((e) => getComputedStyle(e).display !== 'none').map((e) => e.outerHTML.slice(0, 120))")
        found = [i for i in self.page.evaluate(SEEN, [QUIET, "" if view in WHOLE else EVERYWHERE]) if not i["quiet"] and not i["already"] and not i["grey"]]
        out, clean = [], True
        for i in found:
            # (what says it is dragged is dragged; the rest is pressed)
            drag = "resize" in i["says"] or i["says"] in ("grab", "move", "crosshair")
            if not clean:
                # (what the app still answers is drawn too, and would be taken for an answer to the press)
                self.fresh(js, REST.get(view, 60), not os.environ.get("ONCEMORE_TEST_SLOW"))
            clean = self.press(i, drag) is False
            # (and a slider's knob pressed where it stands moves nothing: it is dragged)
            if clean and (drag or i["slider"]):
                clean = self.press(i, not drag) is False
            if clean:
                # (once more in the app opened anew, and waited for: a zoom left by another press, or a
                # slow machine, is not a dead button)
                self.open()
                self.fresh(js, 500, True)
                clean = self.press(i, drag or i["slider"], 800) is False
                if clean:
                    i["stood"] = self.page.evaluate(STOOD, i)
                    out.append(i)
        return found, out


class Pressed:
    """The views pressed, for the tests/test_press_*_485.py: four files, which run
    at the same time."""
    FMT = "dvd"

    @classmethod
    def setUpClass(cls):
        cls.folder = os.path.realpath(tempfile.mkdtemp(prefix="oncemore-press-"))
        make(cls.folder, cls.FMT)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def presser(self, p):
        server = test_gui.GuiServer(self.folder)
        self.addCleanup(server.close)
        browser = test_gui.TestGuiBrowser.launch(self, p)
        # (a window this high has the whole of every list and panel in it: what would have to be
        # scrolled to is looked at too)
        page = browser.new_page(viewport={"width": 1500, "height": 2600}, locale="ja-JP")
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        return browser, Presser(page, server, self.folder)

    def every(self, *views):
        # (with the app's answers late, tools/test_part.py --slow: the first view of each lot; the run without presses all)
        if os.environ.get("ONCEMORE_TEST_SLOW"):
            views = views[:1]
        with sync_playwright() as p:
            browser, q = self.presser(p)
            dead = []
            for view in views:
                found, nothing = q.dead(view)
                self.assertEqual(q.ghosts, [], f"{view}: marked hidden, and shown")
                self.assertGreater(len(found), FEW.get(view, 12), view)      # (the view opened, and was looked at)
                dead += [f"{view}: {i['key']} “{i['words']}” ({i['says']}) at {i['x']},{i['y']}; {i['stood']}" for i in nothing]
            self.assertEqual(dead, [], "\nseen, and nothing happens when pressed:\n" + "\n".join(dead))
            self.assertEqual(self.errors, [])
            browser.close()
