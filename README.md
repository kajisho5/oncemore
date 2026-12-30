<p align="center"><a href="https://kajisho5.github.io/oncemore/"><img src="docs/images/social-preview.png" alt="oncemore. The day you want to see once more, on a disc." width="100%"></a></p>

# oncemore

*The DVD authoring app Mac forgot. Menus, chapters, ISO — once more.*

**Website: [kajisho5.github.io/oncemore](https://kajisho5.github.io/oncemore/)** · [日本語版 README](README.ja.md)

On the site you can work the menus of four discs with a remote, read the manual, and copy a text that lets an AI
answer from it: the same manual in short pages, one for each topic (§560). It has buttons to share it on X or
Bluesky, or to copy its address (DECISIONS §434).

oncemore turns your video files into a **DVD-Video or Blu-ray disc image with
real menus**: a still menu with buttons, an auto-generated chapter menu with
thumbnails, chapter jumps, and "return to the menu when the movie ends". You
describe the disc in one JSON file and get a `.iso` you can play in VLC, burn,
or mount (or a web version that plays the disc in a browser).

It comes as an **authoring app that runs in your browser on your own Mac**
(`oncemore gui`), on top of a scriptable command-line core. Nothing is uploaded
anywhere: the app is served from your machine and works on your files.

![The menu editor](docs/images/app-menu-en.webp)

## What oncemore promises

These are the reasons it exists; the tests and CI guard each of them
(`tests/test_promises.py`), so they cannot quietly go away:

* **A real authoring app on the Mac** — Oncemore.app for Apple silicon and
  Intel, built and smoke-tested on every change.
* **A disc image first** — it writes a standard ISO (UDF + ISO 9660) or a
  VIDEO_TS folder with nothing else installed; burning it to a DVD is an
  optional last step (Build > Output: DVD disc, or `oncemore burn`).
* **Runs in a browser** — the app is a web page served from your own machine,
  so it also works on Linux: one archive, unpacked.
* **Open and yours** — GPL-3.0, no account, no telemetry, no network access
  but *Help › Check for Updates…* and, if you turn it on, one check at start
  (both to GitHub; the command line and the AI tools never connect),
  and no copy protection, ever. Projects are plain JSON.

## Why

Adobe Encore was discontinued in 2012; Apple's DVD Studio Pro and iDVD are gone,
and Final Cut Pro 10.8 removed disc output altogether. DVDStyler's macOS build is
still Intel-only. Meanwhile the codecs DVD-Video requires are patent-free
(MPEG-2 since 2018, AC-3 since 2017), so an open-source authoring tool can do
the whole job. oncemore is that tool — with no copy protection, ever.

## Install

[What changed in 2.6.0](docs/release-notes/v2.6.0.md)

oncemore is one program, in Rust with nothing but its standard library; the DVD-Video
structure (IFO files, navigation packs, button and subtitle subpictures) is
written by its own copy of [vtskit](https://github.com/kajisho5/vtskit), and
the disc images by its copy of [udfkit](https://github.com/kajisho5/udfkit) and
the closed captions by its copy of [dvdcc](https://github.com/kajisho5/dvdcc);
the Blu-ray navigation files and subtitles by its copy of
[bdmvkit](https://github.com/kajisho5/bdmvkit). It drives these programs (the
[Mac app](#the-mac-app) carries its own ffmpeg and ffprobe, so it needs none of
them installed):

| Program | Used for |
|---|---|
| `ffmpeg`, `ffprobe` (with the `drawtext` filter) | MPEG-2/AC-3 encoding, menu rendering, probing |
| *(nothing)* — oncemore writes the UDF + ISO 9660 disc image itself; `hdiutil`, `genisoimage`, `mkisofs` or `xorriso` (ISO 9660 only) can be chosen instead | the disc image |
| *(optional)* `growisofs` (dvd+rw-tools; macOS uses its own `hdiutil`) | burning the disc to a DVD |

### macOS

The [Mac app](#the-mac-app) has everything in it, the `oncemore` command too. With
the app in Applications, give the command a name in the Terminal:

```sh
sudo mkdir -p /usr/local/bin
sudo ln -sf /Applications/Oncemore.app/Contents/MacOS/oncemore-core /usr/local/bin/oncemore
oncemore doctor
```

An update of the app updates the command. The ISO is written by oncemore itself
(UDF 1.02 + ISO 9660); `--iso-tool hdiutil` uses macOS's own tool instead.

### Linux

For Ubuntu 22.04, Debian 12 and later (x86-64 and ARM):

```sh
sudo apt-get install ffmpeg
curl -L https://github.com/kajisho5/oncemore/releases/latest/download/oncemore-linux-$(uname -m).tar.gz | sudo tar -xz -C /opt
sudo ln -sf /opt/oncemore/bin/oncemore /usr/local/bin/oncemore
oncemore doctor
```

`oncemore gui` opens the app in the browser. (`genisoimage` and `dvd+rw-tools`
are optional: another ISO writer, and burning.)

### From the source

```sh
cargo build --release --manifest-path rust/Cargo.toml
sudo ln -sf "$PWD/rust/target/release/oncemore-core" /usr/local/bin/oncemore
```

It uses the ffmpeg that is installed. On a Mac that is Homebrew's **`ffmpeg-full`**,
not `ffmpeg`, which is built without libfreetype and so has no `drawtext` filter for
menu text; oncemore finds it in `$(brew --prefix)/opt/ffmpeg-full/bin`.

Until 2.0 the command was a Python package. It makes what 1.6 made, knows nothing of
2.0, and is not developed further: `pip install git+https://github.com/kajisho5/oncemore@v1.6.35`
(DECISIONS §557). `pip uninstall oncemore` takes an old one away.

Tool locations can be overridden with `ONCEMORE_FFMPEG`, `ONCEMORE_FFPROBE`,
`ONCEMORE_GENISOIMAGE`, `ONCEMORE_MKISOFS`, `ONCEMORE_XORRISO`, and the menu
font with `ONCEMORE_FONT`. A variable that is set names that program or
none: when it names no program, oncemore says the tool is missing rather than
use another one (DECISIONS §425). Folders: `ONCEMORE_CACHE` (the media cache),
`ONCEMORE_TEMPLATES` (My Templates), `ONCEMORE_STYLES` (My Styles),
`ONCEMORE_ENCODE_PRESETS` (encode presets) and `ONCEMORE_CONFIG` (recent
projects and settings).
If something is missing, oncemore says what and prints the install command.

## The Mac app

**Oncemore.app** wraps the same authoring UI in a normal Mac window: double-click
to start, *File › New Project… / Open Project…*, and it reopens your last
project. Nothing else needs installing: its engine and its own ffmpeg and ffprobe
are inside the app (FFmpeg 9 with x264, x265, zimg, FreeType, HarfBuzz and the
Mac's own encoders, built by `macos/build_ffmpeg.sh` from pinned sources; GPL,
with the sources attached to each release). The `oncemore` command of a Mac is this app's engine
([Install](#install)) and uses the same ffmpeg.

While a build, a transcode or a burn runs, the app keeps the Mac from
sleeping when idle, and ⌘Q, closing the window or opening another project
first asks *A build is running. Quit and stop it?* (Cancel is the default).
Nothing keeps running afterwards: the encoder ends with the app, also one
that was paused, and also when the app crashed or was forced to quit; what
was half written is removed (2.0, DECISIONS §498). A command ends in the same
way on Ctrl-C, `kill` and a closed terminal, and the MCP server when the
program that asks it is gone.
Before the window goes (⌘Q, closing it, opening another project) the app
waits a few seconds for the page to save what is not saved yet; if it
cannot, it asks: **Keep Window Open** (the default) or **Quit Anyway**.
When such a job ends while oncemore is not the app in front, it says so in a
notification (macOS asks for permission the first time) and on its Dock icon.
The app follows the Mac's language (English or Japanese) and keeps its
preferences between launches. A project folder, or its
`project.oncemore.json`, dropped on the Dock icon or opened with *Open With*
opens in it (oncemore is only offered for folders and JSON files: it never
becomes what opens them). A project folder whose name ends in `.oncemore`
(`Wedding.oncemore`) is shown by the Finder as one document, and a
double-click opens it in oncemore; *Show Package Contents* opens it as a
folder. A plain folder cannot be opened by a double-click: the Finder opens
folders itself. When the engine stops, the window shows what it
said and its exit code; the ffmpeg advice only when that is about ffmpeg.

Download `Oncemore-<version>-AppleSilicon.zip` (a Mac with an M1, M2, M3, M4 or
later chip) or `Oncemore-<version>-Intel.zip` (a Mac with an Intel processor)
from the [Releases](https://github.com/kajisho5/oncemore/releases) page (or the
latest CI run's artifacts); *Apple menu › About This Mac* shows which one you have, under
*Chip* or *Processor*. Releases up to 1.4.0 name them `-arm64` and `-x86_64`.
Unzip, and move *Oncemore.app* to Applications. From 1.0
on the release is signed with a Developer ID and notarised by Apple, so it
opens like any downloaded app (a CI artifact or a 0.x release is not:
open *System Settings › Privacy & Security* and click **Open Anyway**). oncemore
looks for new versions by itself only if you let it: the first time the app
starts it asks once whether to *Check for updates when the app starts* (off
until you answer; *Preferences › Updates* and the Check for Updates dialog
change it later, and `ONCEMORE_UPDATE_AT_START=0` or `1` answers for you).
When it is on, the app asks GitHub (api.github.com) once when it starts, at
most once a day, and says nothing unless a newer version is out: then it shows
what is new in it, with **Download**, **Later** and **Skip this version** (a
version skipped is not offered again). Nothing about you is sent but what any
download sends. *Help › Check for Updates…* → **Check** asks GitHub for the
latest release at any time (besides the check at start, the only time oncemore
connects to the internet, and only when you press it); when there is a newer one, **Download** saves the
zip for your Mac to the Downloads folder, checks it against the SHA-256 the
release lists (a file that does not match is not kept) and shows it in Finder.
Quit oncemore, unzip it and replace Oncemore.app in Applications: nothing is
installed for you. (Or click **Watch › Custom › Releases** on GitHub to be
told of each release.) Its icon follows Apple's
[Human Interface Guidelines](https://developer.apple.com/design/human-interface-guidelines/app-icons):
on macOS 26 and later a layered icon (`macos/AppIcon.icon`, square and
unmasked: the system rounds it and adds its light, and makes the dark,
clear and tinted looks), on earlier macOS the flat one. Build it yourself
with `macos/build_app.sh` (needs `gh`, and Xcode 26 or later for the layered
icon, or an older Xcode with `NO_LAYERED_ICON=1`); with a Developer ID
set `CODESIGN_IDENTITY` and `NOTARIZE=1` to produce a signed, notarised app
(stapling the ticket is tried up to five times, as Apple's servers sometimes
drop the connection).
Pushing a tag `v<version>` runs `.github/workflows/release.yml`, which builds
both architectures, launches each on a sample project and attaches the zips to a
release (signed and notarised when the signing secrets listed in that file are
set; from 1.0 on it refuses to release without them): 0.x versions are published as pre-releases right away, 1.0 and later as
drafts; the notes come from `docs/release-notes/<tag>.md`. Running the
workflow by hand (Actions > Release > Run workflow) with `tag` set does the
same and makes the tag on the commit it ran on; with `publish` ticked as well,
a 1.0-or-later release is published at once as the latest instead of a draft.
The app runs on the Rust engine (`rust/`): `cargo build --release` for the
Mac's architecture puts `oncemore-core` beside the app's executable, and the
app carries no Python (DECISIONS §418, §491, §564).

## Quick start: the app in a browser

```sh
oncemore gui my-disc          # opens http://127.0.0.1:…/ in your browser
```

* **New project** → *Create sample project* gives you a working disc to explore,
  or start empty and **drop your video files** onto the window. *Player test
  disc* makes the disc for trying a set-top player (below). The same screen
  opens a project you have (*Open project…*, the last ones worked on) or goes
  back to the one just left (*Back*, Esc). A name that is taken in that place
  is said, with a button that opens the project there (§510).
* **Titles**: select a video in the Project panel → *Add as title* in
  Properties (an empty project says where, with the menu bar's own names), or
  double-click it.
  A light line under the list then says what comes next (chapters, Check,
  Build) with a button for it; × hides it. A long title name is cut there
  with "…" after 40 characters (the tooltip says it whole), and the name
  above the chapters under the Monitor keeps to one line the same way.
  A title's Properties start with *Chapter menu*: a button to its settings
  further down, and *Open the menu* when it has one. A chapter menu the app
  makes is listed and linked by its title's name ("Chapters (Recital)"),
  the id on hover.
  On the title, scrub through it and
  press **◆ Add chapter here** wherever a chapter should start (to move one,
  drag its mark over the slider or in the timeline, or type its time in the
  list under the picture); **▶ Play** plays
  it: a recording the browser plays as it is (H.264 / AAC in MP4 or MOV,
  VP8 / VP9 in WebM, square pixels, upright, not HDR or interlaced) plays at
  once from its own file; any other gets a small preview copy the first
  time, while you go on working. Tick *Generate a
  chapter menu* for a thumbnail menu (a chapter's name under its picture
  shortened to its column); its settings (chapters a page, label size,
  how the selected chapter is shown ...) are listed under the box even before it
  is ticked, greyed until it is, *Chapters a page* first. Set *When it ends*, audio
  tracks (*+ Track* takes the next sound of the file, with its language)
  and subtitles (`.srt`, `.vtt`, `.ass` / `.ssa`, text scripts) in the right-hand panel. Below the
  timeline, **Subtitles** edits the cues (start / end, text, top or bottom):
  *+ Cue at the playhead* times a new one from where you are, and the
  subtitle at the playhead is shown over the picture (a double-click on one
  in the timeline goes to its words); files in other
  formats can be saved as a new `.srt` to edit, and so can a track with an
  `offset` (its times then hold the offset). That `.srt` is a file of its
  own (`name-2.srt` when the name is taken): the file the track read is
  never rewritten, so another track reading it, or Undo, keeps its times
  as they were. A file that cannot be written is said, and the track stays
  as it was. A time that is not a time (or an end before the start) is said
  under the field, which keeps what was typed, and nothing is saved. So is a
  second cue at the time where one starts: a disc shows one at a time (two in
  a file you import that start together are shown together). The file is
  written at once, and each change, ✕ on a cue too, is one step of Undo
  (§512). The editor writes the cues
  its own way (cue numbers, comments and anything else it does not show are
  not kept), so the first time it rewrites a file it keeps the file as it
  was beside it (`name.srt.bak`; one already there is never replaced).
* **+ Slideshow** turns the pictures in the project into a title. With more
  than one picture it first shows them all, chosen and numbered: click a
  picture to leave it out, click it again to put it at the end (after
  *None*, click them in the order wanted; *All, by name* chooses them all in
  name order). Then set each picture's
  duration (0.5 s or more) and order, cross-fade or cut, slow zoom (pan & zoom) and music;
  **Render the slideshow & play** shows it as it will be on the disc. Every picture starts a
  chapter. More pictures, and music, can be dropped on it.
* **Files dropped on a title** are used by it, from the desktop or the
  Project panel: pictures go into a slideshow where they are dropped, and
  music with them; a title without a recording takes the recording; on the
  timeline of any other title, subtitles become tracks, a list of
  chapters becomes its chapters, and videos and pictures are joined to it. A
  sound is music from there on; on the row of the title's own sound it is
  another audio track, on the row of the voices a voice (§510).
  The place is outlined while the files are held, and one Undo takes them out
  again. What a title cannot use stays in the project, and that is said.
* **Clips**: under a title's picture, *Add a clip…* joins more videos and still
  pictures into the same title — parts of files (in / out), in any order, of
  different sizes, frame rates and sound (or none); a picture is shown for the
  seconds you set, whole (fit) or filling the frame (fill), and a clip goes to
  the next with a cut or a fade through black. The title then
  shows and plays the joined result (joined again only when its picture
  changes, not for the sound's settings), the timeline shows each clip, and every
  clip starts a chapter unless you set chapters yourself. Joined clips have
  one sound track, encoded again: a title with more sound tracks, angles,
  its picture used as it is, its AC-3 copied or DTS sound is asked about first,
  naming what goes. A title made from a sound takes no clips. An
  in or out that is not a time is refused, as a title's start and end are.
  Music, voices, texts and pictures over the title keep their times when a clip
  (or a slideshow's picture) is moved, shortened or taken out, and the page
  asks you to check them; a trimmed title's all move with its start.
* **The picture**: under a title's picture, *Adjust picture* (Timeline > Adjust picture) turns
  and mirrors it and changes its brightness, contrast, colour strength, warmth and tint, for the
  whole title, one clip of it or one angle. *Crop* takes its edges off; *Find black bars* finds the bars that
  were recorded with it. The Monitor shows the picture the disc gets, and *Use for other titles…*
  gives it to the others.
* **Text and pictures over a title**: *＋ Text* and *＋ Picture* under a title's picture put a
  caption or a logo over the video. Move it, take a corner to make it larger, double-click a text
  to type; the *Text and pictures* track of the timeline sets when it comes, goes and fades. A
  title used as it was recorded asks once whether it may be encoded for this.
* **Start and end**: under a title's picture, *Set start here* and *Set end
  here* (or Timeline > Set start / end at playhead, or typed times) keep only
  the part of the recording between them — the empty stage before and after
  the show is left out. *Start and end* in the title's Properties, and
  Timeline > Start and End…, go to them. The preview still shows the whole recording, the part
  left out shaded on both timelines; chapters outside the kept part are said
  to be dropped. On a title made of clips the same buttons set the in or out
  of the clip at the playhead; a still picture has none (its seconds are its
  length), and saying so is all they do there. A title with more sound
  tracks, angles, or its sound or video copied as it is cannot have a start or an
  end: each is greyed beside the other, with the reason.
* **Join files into one title**: ⌘-click (Ctrl-click) several videos in the
  Project panel, in the order they play (a camera that splits at 4 GB, a
  show recorded in two parts), then *Join files into one title*: a title of
  those clips, after a note on any file of another size or frame rate
  (converted to the title's) or without sound; ▲ there moves a file
  earlier. With fewer than two videos chosen, the greyed command says how
  to choose them. *Add each as a title* next to it makes one title of each
  chosen video instead.
* **Several at once**: with several menu objects selected, the Inspector sets
  the size, colour and font of the texts and text buttons among them; the
  Layers panel has *Show all* and *Hide others* (all but the selected, on the
  page shown); a clip's join and a picture clip's or slide's seconds have
  *To all*; *Apply to all titles* (or menus) under Remote keys turned off;
  Export subtitles has *Export all*; Add audio track lists the source's
  sound streams (codec, channels) and has *Add all*; View > Show chapter
  names is one switch for every title's timeline.
* **Copy and paste between projects**: Edit > Copy of a menu, a title or the
  objects of a menu goes to the system clipboard too, and Edit > Paste in
  another project's window brings it in: the files they use (pictures,
  fonts, music, subtitles) are copied into its `media/`, a title's recording
  is linked there (never copied), an id the project has is renamed (`main`
  becomes `main-2`, the links inside follow) and a link to something the
  project does not have becomes *stop*. A playlist comes with the titles it
  plays, its items following their new ids. One Undo takes it back (the
  copied files stay in `media/`).
* **Menus**: *+ Add* starts blank or from a template (classic, banner, minimal,
  setup; their texts and buttons sit inside title-safe, and a Japanese name is
  cut at its real width), then drag buttons, text and rectangles where you want them —
  Shift-click (or ⌘-click) or a box dragged around them selects several (on
  the menu or in the Layers panel; clicked again, one is taken out), with
  align / distribute buttons (under the picture, §464), snapping guides, arrow-key nudging and ⌘D to
  duplicate. Properties sets for all of them what one has: size, colour, font, outline, shadow,
  glow, gradient, bold and the like, and how the buttons are shown when chosen (§513). Shift-drag moves in a straight line, Alt (⌥)-drag leaves a copy,
  and holding ⌘ / Ctrl while dragging turns snapping off. A selected
  rectangle or picture has handles to resize it (Shift: keep the
  proportions, Alt: from the centre); a text or button has corner handles
  that scale its type. Slides, clips, playlist items and layers can be
  dragged to a new place in their lists. Choose
  each button's target (a menu, a title, a chapter, an audio or subtitle
  stream). A button can be a picture instead of text (*Image*, highlighted by a
  frame or by its shape). Use an image or a video as the background. **Show as on the disc**
  (View > *Show the menu as on the disc*) renders the menu exactly as the disc will show it, with button hit areas.
* Drag a title, menu or playlist to another place in the Project panel to
  change the order; ▲/▼ in the right-hand panel do it too.
* **A folder moved while it is open**: the edits stay in the window, and go
  into the project when it is opened where it is now. A video replaced outside
  the app is read again; one imported under a name already used can take the old
  one's place.
* **Backups**: before a save replaces the project file, the version it
  replaces is kept in `.oncemore-backup/` next to it (at most every five
  minutes, the last 30). **File > Revert to a saved version** goes back to one
  of them; Undo returns to where you were.
* **Saving**: every edit is saved by itself, also when the window is closed
  straight after it, and Build starts with the edit made just before it (a
  chapter's new name too). A save that fails (a full disk, a drive that is gone)
  is said in a red bar that stays until a save succeeds, and Build, Check
  and Transcode do not start meanwhile. When the project was changed
  elsewhere since the window read it (a second window, the command line, an
  agent), the window saves nothing over it: the bar offers **Reload** (what
  this window had is one Undo away) or **Save this window's version** (the
  other is kept as a backup). Every command that changes a project (`chapters
  --write`, `import-chapters`, `convert-chapter-menu` and the others) reads and
  writes it while the others wait, keeps the version before, and puts what took
  it minutes into the project as it is by then; a project file that is a link
  stays one (2.0, §517). A project that cannot be opened leaves the
  one you have open, and a link in `media/` to a file that is not there (a
  drive not connected) is listed as a missing file, not an error.
* **Layers**: the eye switches an element off — it stays in the project but is
  not on the disc (a button's routes to it go too, and a link to a button that is off opens its menu meanwhile: hiding it says which,
  §516). On a menu with pages, ▲/▼
  move a layer past the next one of its kind on the page shown. ✕ deletes
  a layer (Undo brings it back, as the status bar says), but never a menu's
  last button (§331).
* **What a change takes with it is said first** (§330, §331): deleting a
  title, menu or playlist names the buttons (a menu's, or over a title), end
  actions and scripts whose links to it will stop, the playlists that lose an item, and those left
  empty (renaming one makes every link follow, a title's chapter menus
  named after it too, §380). No edit leaves a link to what is gone: a button deleted or moved to another page, a chapter taken
  out: what led there goes to what is left of it (the button's menu, the chapter's title), or stops, and the status bar names it
  beside *Undo*. A menu, title or button that is cut and pasted in the same project is led to as before, and a chapter menu
  switched off and on again has its settings and its links (§516). *Clear chapter points* names the links that
  will play the title from its start; ticking *Advance by hand* names the
  music, transitions, seconds and pan & zoom (the slideshow's, or a slide's
  own) it drops (§384). A key or button that does
  nothing says why in the status bar (a menu's last button, a chapter within
  half a second of another, the Delete key on a title, menu or playlist),
  and an ID, the page-number format or the disc's label that a field
  refuses is said under it: empty, a character an ID cannot have (letters,
  digits, `-` and `_`, up to 100), or already used (§332). *Delete page* says
  what went and that Undo brings it back. The new-project dialog's button
  reads *Create empty project*; *Create from template* uses the template.
* **Save menu as template** (Menu menu): the menu and copies of its pictures,
  fonts and music go to your template library (`ONCEMORE_TEMPLATES`, or
  `~/Library/Application Support/oncemore/templates` on a Mac); **My templates**
  in the Library starts a menu from one in any project (links the project does
  not have become *stop*). **Create chapter index** makes a title's chapter menu.
* **Save project as template** (File menu; `oncemore template save <project>
  <name>`): for the disc you make again every year. The project's shape goes
  to `projects/` in the same template library: the disc settings (label,
  first play, theme, font, thumbnail offset …), the menus with copies of
  every file they use (pictures, fonts, music, the chapter menus' too, a
  font from outside the project as well), and the titles as *slots* with
  their settings (sound, end action, Menu key, chapter menu) but no
  recording, clips, slides, chapters or subtitles. The menus a list of names
  made are left out, and links to them go to their default (a button: stop).
  **File > New project > Create from template** (`oncemore template new
  <name> <folder>`) makes a project from one: each slot says *No recording
  yet* until you choose or drop its video, and Check and Build say which
  title still needs one. Choosing a template in the dialog shows the mode,
  standard and aspect it was made with; what you change there is what is made
  (§510). **Project templates** in the Library renames and
  deletes them (`oncemore template list | rename | delete`). Saved under a
  name there is, a template asks whether it takes that one's place; so do a
  menu template, a style and an encode preset.
* **Built-in presets** (File > New project, above your own templates;
  `oncemore new <folder> --preset <name>`, `oncemore new --list-presets`;
  MCP `create_project` with `preset`): project templates that come with
  oncemore, settings only (no files), their titles empty slots in the same
  way. `recital-dvd` (one show, Play and Scenes, 8 thumbnails a page, AC-3
  256 kbit/s), `wedding-bluray` (ceremony and reception, Play all, rounded
  thumbnails, quality 18), `concert-hifi-bluray` and `concert-hifi-dvd`
  (the sound as uncompressed 24-bit LPCM stereo at 48 kHz, a chapter
  menu of songs), `home-movies` (pictures fitted into the frame, the sound brought
  to -23 LUFS, 6 thumbnails a page). The dialog lists those of the authoring
  mode chosen. The name, standard and aspect chosen in
  the dialog (or `--label`, `--standard`, `--aspect`) replace the preset's.
  A preset cannot be renamed or deleted, and it is not listed among your
  templates.
* **Quick disc** (File > Quick disc, or *Quick disc…* in the New project
  dialog; dropping video files on that dialog opens it with them): a
  recording, one or more video files, made into a disc in one go. Choose or
  drop the files, pick DVD or Blu-ray, and *Make the disc*; the disc's name,
  the standard,
  the aspect, the preset (*Basic*), the chapters (one every 5 minutes, or at
  scene changes) and *Burn a disc when it is built* have their defaults, or
  what was chosen in the New project dialog. Files dropped later are added
  (× takes one out), a file that is no video is named, and a video that cannot
  be read is said before anything is made of the others (§510). The
  app then takes the steps you would: the project (from the preset, or as
  the dialog's OK makes it), the files brought in, a title of each (a
  preset's titles filled in order; *Basic*: one per file, its *Chapter
  menu* box ticked), the chapters (as Timeline > Add chapter points at
  intervals / at scene changes, replacing; no more than a title of the
  format holds, 99 on a DVD and 999 on a Blu-ray: past it, those kept are
  spread over the title, and the app says how many it left out before it
  builds, §382), a top menu from the *Classic*
  template (*Basic*; a preset has its own), and Build of a disc image, or
  of a disc burned. A built-in preset is offered when it has as many titles
  as there are files, of the format chosen. With a project open, a new
  folder is asked for first. The project is an ordinary one afterwards:
  change anything and build again. If a step fails, what was made so far is
  kept and the dialog says so.
  **File > Import from template** (`oncemore template import <project>
  <template> [--menus] [--disc] [--titles]`, MCP `import_from_template`)
  brings parts of one into the project that is open: its menus (the
  default; an id the project has becomes `<id>-2`, and the links inside
  follow), its disc settings, or its titles' settings on the titles of the
  same id. The disc settings include the sound (`disc.audio`) and the look of
  the chapter menus (`disc.chapter_menu`), and the titles' settings their web
  quality. What it adds and renames is shown before OK, and Undo takes it
  back; the project's media, chapters, menus of names and subtitles are
  never changed. A link to a later page of a chapter menu (`menu:scenes_2`)
  is kept when the project's chapter menu has that page. On the command
  line the result is checked before any file is copied: an import that is
  refused leaves `media/` as it was.
* **Colour set** (menu Properties): the colour of the frames, the colour of
  the text and the width of the frames, each for the selected button and for
  the others, and the colour of an activated one, with opacities; previews
  and the simulator show them as the player will, on a DVD as on a Blu-ray
  (§581). Every colour in the app has its number beside it, to copy or to
  paste: `#FFD400`, RGB or CMYK.
* **Chapter markers from the file**: a video that carries chapter markers
  (MP4, MOV, MKV …) brings them along, names included, when it becomes a
  title; Timeline > Import chapter markers from the source reads them again
  (for titles made of clips, the markers inside each clip).
* **From DaVinci Resolve** (tried in Studio on Windows, not yet in the free
  version): File > Use from
  DaVinci Resolve… puts `oncemore` into Resolve's own menu, which renders the
  open timeline and opens it here as a project with a chapter at each marker
  (`oncemore/resolve/oncemore.lua`). The markers alone come as an EDL, through
  Import chapters from a file… or `oncemore import-chapters <project>
  markers.edl [--start HH:MM:SS:FF] [--color Blue,Red]`.
* **Chapter files**: Timeline > Import chapters from a file… (or
  **Import…** beside a title's Chapters) reads a chapter list as other video
  tools write it: `HH:MM:SS.mmm name` lines, OGM-style text
  (`CHAPTER01=00:00:00.000` / `CHAPTER01NAME=Opening`) or Matroska chapter
  XML (the default edition's chapters; hidden ones left out). It replaces the
  title's chapters and names (links to a chapter go to the new one holding its
  start; a link to a chapter the title did not have stays as it is, for the
  check to name); chapters after the title's end are left out, and UTF-8, UTF-16 and
  Shift_JIS files are read. Each time goes on the frame it falls on, as a
  chapter typed by hand; a time finer than the millisecond the project keeps
  is rounded to a millisecond that starts the same frame. **Export…** (Timeline
  > Export chapters to a file…) writes the title's chapters in any of the three
  forms to `exports/`. `oncemore import-chapters` and `export-chapters` do
  the same on the command line.
* **Encode presets** (a title's Properties, under its sound: *Encode
  presets…*): save the title's encode settings under a name (video bitrate,
  scan, fit, HDR conversion, and the sound's codec, bitrate, channels,
  passthrough, LPCM bits and dither, loudness) and apply them to another
  title or to all the titles of any project; the sources, the sound's
  language, delay and gain stay the title's own, and a title that is cut or
  joined does not take copied sound. *Export* writes a preset
  to `exports/NAME.oncemore-preset.json`, *Import…* reads such a file back.
  The presets are kept for every project, in `encode-presets` beside My
  templates.
* **My styles** (Library): save the look of a text, button or shape (font,
  size, colour, outline, shadow, bold, italic, spacing) under a name, and give it to other objects
  in any project; the font is kept with the style.
* **Paragraphs** (a text's Properties): text of several lines, lined up
  left, centred or right, with the space between the lines.
* **Bold, italic, letter spacing and kerning** (a text's or button's
  Properties): bold and italic use those faces of the font's family (offered
  when the family has them); letter spacing spreads the characters out or
  closes them up, and kerning can be switched off.
* **Button highlights** (a button's Properties > Highlight): a frame, only the
  text with no frame (a picture button: its opaque pixels), a line under it, or
  a rectangle or ellipse drawn on the menu (drag it, and its corner to resize;
  filled or just its outline). The highlight picture can still replace it. A
  menu made from the blank one has a white frame round every button, and the
  frame of the selected one changes its colour (§577). *Highlight glow* in the menu's
  Properties puts a light around the selected one on a Blu-ray and in the web version.
* **Looks for words** (a text's or button's Properties): *Neon*, *Shadow*, *Gold* and
  *Silver* with one press, or a glow, a soft shadow and a gradient set one by one (§600).
* **Multi-angle titles** (a title's Properties > Angles, DVD and Blu-ray):
  other videos of the same scene, switched with the remote's Angle key; on
  a DVD without a break (the new angle from the next interleaved unit,
  about a second), on a Blu-ray with a short break (the player goes on in
  the other angle's clip from its key frame at that time); add, pick,
  order and remove them there (the title's own video is angle 1).
  The timeline shows each angle's video under the title's picture, the
  flowchart says how many angles a title has, a button's link can be
  *Angle n* (`angle:<n>`: the angle titles play in, as a camera choice on
  a menu; it stays on the menu, or over a title switches and plays on), and
  Preview has the Angle key (A, or ANGLE on the remote: the next angle, its
  picture shown; `angle` for `oncemore simulate`). The web version plays
  each angle as an MP4 of its own, its Angle key (A) going to the next one
  at the same moment. On a Blu-ray an angle button does nothing, with a
  warning: bdmvkit 0.12.0 has no navigation command that changes angle, so
  there the remote's Angle key changes it (§403, §404, §410).
* **Buttons over a title** (a title's Properties > Buttons over the title,
  DVD): areas of the picture the viewer selects and presses while the title
  plays, each from a start to an end (a "skip intro" over the opening, links
  to the next episode over the credits). The video shows them; the disc
  lights the area, and the subtitles chosen stay on in the titles after it
  (§566). Add them at the playhead, set their link and times there,
  and drag their boxes on the picture to place and size them. The arrow
  keys go between the buttons shown at the time; a link plays a title or
  chapter, opens a menu (Resume comes back, as from the Menu key) or
  switches the sound, subtitles or angle. Preview plays them (*Time in the title*;
  `seek:<seconds>` for `oncemore simulate`); the web version leaves them out
  (a Blu-ray build stops on them). A time that is not one, or an end not
  after the start, is refused as the trim's are (§266).
* **Navigation scripts** (the disc's Properties > Navigation scripts, DVD):
  a few lines of navigation for what a link cannot do (count presses,
  remember a choice, pick at random); **+ Script** adds one, the app says
  under the text which variables it uses and where it can go (or what is
  wrong; each text is read once, not again at every redraw), and a button, a menu's time-out or a title's or playlist's end
  takes *Script: <name>* as its link. Renaming a script keeps its links, and
  renaming a menu or title updates the links inside the scripts; a button
  deleted (or made a text) that a script plays opens its menu instead, as
  the other links to it do (a button the script names before it is made is
  left as written). Preview
  runs them and shows the variables. See [Navigation scripts](#navigation-scripts).
* **The format's limits at input time**: the Add buttons stop where the
  project check would (8 audio tracks, 32 subtitle tracks and 8 angles a
  title, 99 chapters, 99 buttons over a title, 36 buttons a menu, 99
  titles, menus and playlists; on a Blu-ray 32 audio tracks, 254 angles,
  999 chapters and 999 titles, §358, §404). There the button is greyed out and says the
  limit, and a menu command or key that would add one says it instead. The
  numbers come from the project schema, so the app and the check agree (§254).
* **Menus with pages** (Menu > Add new page): a menu's buttons spread over
  pages, turned with buttons to the next, previous or a given page; a
  heading or background shape can be on every page. Each page is a menu of
  its own on the disc, and can have a background, a colour, music and a
  motion background of its own (`page_looks`, §471).
* **Layer break** (Disc panel, DVD-9): the chapter where a dual-layer disc
  goes on to its second layer, or the first one past the middle of the disc.
  The built-in ISO writer puts it on an ECC block, `oncemore iso` reports its
  sector, and burning passes it to growisofs. It follows its title when the
  title is renamed, and goes (back to automatic) when the title is deleted
  or the disc is made a DVD-5 or a Blu-ray (§266).
* **Chapters at intervals** (Timeline menu): a chapter every *n* minutes or
  seconds, replacing the chapters there are or adding to them. Here and at
  scene changes a title gets no more chapters than its format holds (99 on
  a DVD, 999 on a Blu-ray): past it, the points added that are kept are
  spread over the title, and the dialog says how many are left out (§382).
* **Chapters at scene changes** (Timeline menu): finds the cuts in the
  picture (sensitivity low, medium or high, or a threshold of 0.05 to 0.95:
  lower finds smaller changes) and puts a chapter at each, at least so many
  seconds apart (1 or more; an empty field is 10); `oncemore scenes video.mp4`
  lists them. A setting changed after Find (or while it looks) drops what was
  found and says *The settings changed: press Find again.* While it looks,
  Find is **Stop**; Stop, or closing the dialog, stops the reading (§289).
  The names dialog says the same when a change drops what its Find showed.
* **Replace asset** (File menu, or right-click a file): every use of one file
  in the project points to another — also how a missing file is found again
  (missing files are listed first, and the issue list offers it).
* **Remove from project** (right-click a file in the project panel, or choose
  it and press the trash button or Delete): a file nothing in the project
  uses is moved to the `removed` folder in the project folder (named
  `name 2.ext`, `name 3.ext` … when the name is taken there); Edit > Undo
  puts it back, Redo takes it out again (§510). That folder is not listed. Of a
  linked recording only the link goes. A file still in use is not
  removed: the app says how many times it is used and to point those uses at
  another file with *Replace asset* first. Several files chosen
  (⌘ / Ctrl-click one by one, Shift-click for all between, ⌘A for all listed) go
  with one question, those in use left and named in it;
  **File > Remove unused files…** takes every file nothing uses (§335).
* **Edit menu in Photoshop** (Edit menu, Tools panel or Properties): opens a
  menu's `.psd`; when it is saved there, the Menu Viewer offers to import it
  again. **File > Project settings** shows the disc's settings; the **Window**
  menu brings any panel to the front.
* **Transcode now**: titles are encoded when the disc is built, or ahead of
  time with *Transcode this title now* / *Transcode all titles now* (right-click
  a title, or the Disc menu); the build then reuses them. A filled dot next to
  a title in the project panel means it is transcoded (worked out after each
  save from the project as saved, which the page does not send again). A Blu-ray project's
  titles are transcoded as its build makes them (subtitles and the pop-up
  menu drawn the same way), so the build takes them from the cache too. The
  timeline draws each sound track's waveform; its strip of pictures is
  asked for as it comes into view, and a zoom changed drops those still
  coming.
* **Linking and routing**: drag a title, menu, playlist or chapter (from the
  Timelines panel) onto a button to link it, or onto an empty part of the
  menu to add a button for it. Assets drop onto a menu too: a video makes a
  title and a button that plays it (on a button: that button plays it; with
  Alt / ⌥: the motion background), a picture is placed where it lands (with
  Alt: the background), a sound is the menu's music. Of several dropped
  together every picture is placed and every video gets a button (§511). A layered Photoshop file
  dropped into the window becomes a menu (with Alt: just a picture), each of
  several dropped one after another while the first still uploads. With no menu
  open, a file of the list goes on the Monitor: a video becomes a title (or
  opens the one it is), a sound is the open title's music from the playhead on,
  subtitles are its track, a picture is laid over it, or is a slide of an open
  slideshow (§510). What cannot be used is said once for all of them, with what
  to do.
  *Routing* draws where the remote's arrow keys go from each
  button (solid: set by you in Properties, dashed: automatic), exactly as the
  disc will have it; drag an arrow onto another button to send that key there.
  A button put beside a chapter menu's BACK and NEXT is joined to them by the left
  and right keys, and one those keys pass over is said, with a way to join it (§578).
  Double-click a text or a button's words to type them in place (Esc ends it;
  a browser too old for plain-text editing still types there). Of a
  button's thumbnail and its words the one dragged moves (or both, when told
  so; §577), the thumbnail is resized by its corners, and a double-click on it
  chooses the scene and the words; the buttons are shown
  in the colours, lines and frames the disc gives them. The text tool (T) says
  on the menu what a click does: a new text on an empty place, the words
  themselves where there are some.
  Ctrl + right click (⌘-Control-click on a Mac) lists the objects under the
  pointer, to pick one that is covered.
* **Menus and shortcuts**: the menu bar is laid out the way disc authoring
  people know it — File, Edit, Object, Menu, Timeline, View, Window, Help,
  with submenus (Import as, Transcode, Build, Align, Arrange, Show
  highlights, Workspace…); in Oncemore.app it is the Mac's own menu bar,
  made from the same list. File opens, makes and saves projects (Open
  recent, Save as copies the project folder), imports a file as a menu, a
  timeline, a slideshow or a pop-up menu (an imported file is copied into
  `media/`; **Import as > Link a recording…** instead keeps a large
  recording where it is, with a link to it in `media/`: the project then
  needs that file there, and a copy of the project folder does not carry
  it; linking a moved file again replaces its broken link, never a file),
  and builds DVD / Blu-ray images,
  folders or discs; Edit cuts, copies and pastes objects or whole titles and
  menus, renames, edits originals; Object aligns (one object: to the safe
  area), distributes, arranges and adds a drop shadow or stroke; Menu adds
  objects, sets the default button and the colour set and saves the menu as
  a picture; Timeline adds audio and subtitle tracks, imports text scripts
  (absolute or relative timecode), exports subtitles as SubRip or a text
  script, sets thumbnails and saves frames (exports go to `exports/`).
  From the keyboard: Tab reaches the menu bar and the panels; Enter or ↓
  opens a menu, ↑ / ↓ go through it, → / ← open and close a submenu or go to
  the menu beside it, Esc closes it; the Project panel's list is one Tab
  stop, its chosen row taking focus: ↑ / ↓ / Home / End choose (also from
  the panel's tabs), Enter opens, Delete or Backspace deletes (asking
  first); when the durations come in, the rows are updated where they are,
  so the row with focus or under the pointer stays the same (§393); a dialog's Esc gives focus back to where it was. The rows of
  **Layers** are one Tab stop in the same way. A dialog begins in its first field, and Enter there does what its main button does
  (a disc is burned by its button alone); in a list of folders a click steps into one or chooses a project, a double-click opens
  the project; Pause and Cancel of what is being built or burned keep the focus while its progress is drawn (§515). Shift+F10 or the
  ContextMenu key opens the right-click menu of the row with focus, the
  Project panel's chosen row or the menu's chosen object, under it, with
  ↑ / ↓, Home / End, Enter and Esc. Right-click a title, menu or
  playlist (open, duplicate, rename, move, play first, transcode, delete), a file in
  the project or an element on the menu or its row in Layers. Shortcuts: ⌘N / ⌘O / ⌘S / ⇧⌘S new,
  open, save, save as, ⌘I import, ⌘B build, ⌘X / ⌘C / ⌘V / ⌘D cut, copy,
  paste, duplicate, ⌘A select all, ⌘Z / ⇧⌘Z undo / redo, ⌘[ / ⌘] / ⇧⌘[ /
  ⇧⌘] stacking order, ⌘0 fit, ⌘L link of the selected button, V / R / T / Z
  selection, rotate, text and zoom tools, ⌘; / ⌥⌘; / ⇧⌘; show / lock / snap to
  guides, + / − zoom, `*` (Shift+8) chapter at the
  playhead, PgUp / PgDn previous / next chapter
  (said when there is none; §507), Space play / pause (while a playable copy of the
  title is being prepared the play button is grey, and its tooltip says how
  far it is), Home /
  End and ← / → (a frame; ⌘ + wheel too) to move the playhead (or drag it in
  the ruler), ⇧* on the keypad or ⇧⌘8 thumbnail (⌘⌥-drag from a chapter
  mark: that chapter's), ⌘. / keypad + − timeline zoom (around the playhead, which stays in view; §472), ⇧Space
  preview, ⌥⇧1–4 workspaces, ? the list (Ctrl instead of ⌘ on other systems).
* **The menu editor**: a tools strip (selection, rotate — drag an object
  around its centre, text — click where it goes, zoom, new button /
  rectangle, preview) and a viewer bar under the menu: zoom, safe area,
  routing, snapping, guides and *New guide*, and *Highlights: Normal /
  Selected / Activated* showing every button as the disc will in that state.
  Buttons whose areas overlap are outlined in red, and *Check project*
  lists them (a disc cannot be built with them). A button's area takes in its
  thumbnail and its text; when that overlaps others, Properties says so and
  *Only around its text* or *Only the text (no frame)* sets them apart (§576, §577). Bold or italic that a text's
  font does not have is said among the issues, too. *Check project* (and
  `validate`) also warns about a text or button drawn partly off the
  picture, and, on a menu of your own, one outside the title-safe area
  (10 % in from each edge), which a TV may cut off. The status bar says
  these too, a moment after each change: *⚠ n warning(s)* next to the
  issues lists them, with the project's other warnings. Only the newest of
  these checks runs: a later change stops the one still drawing, and a
  change the menus do not draw from (the label, a title's sound) does not
  start one (§374). Object > Rotate and Flip
  turn and mirror texts, buttons, rectangles and pictures (on the disc too,
  highlights included). What is in front, and how far apart the lines of a
  text are, is shown as the disc draws it: from the back, rectangles,
  pictures, thumbnails, words; *Arrange* changes the order within one kind,
  and says when it can do no more. A place or size outside the menu is
  brought onto it and said, and a text or button emptied gets its words
  back. A press, or Tab, right after typing in a field counts (§511).
* **Pick whip**: drag the ◎ next to a button's link (or a title's *When it ends*,
  or the disc's first play) to a title, menu or playlist in the project panel
  or the flowchart: what you let go on is what it links to (§474). In the **flowchart**, drag from one item to another to link
  them (first play, *When it ends*, or — from one of the buttons listed under a
  menu, or after picking it — a menu's button); a title, menu or playlist
  dragged in from the project panel links by where it lands (the disc: first
  play; a title or playlist: its *When it ends*; a menu's button: that button; a
  menu: a new button). The chart scrolls by itself while a drag is held at its edge, a page of a menu takes
  a link like a menu does, and what cannot be linked is not lit and says why (§513). Items nothing leads to sit in a "Not used" row at the
  bottom. In the project panel, ↑ / ↓ go through the items. A tool key held
  down chooses the tool only while it is held.
* **Try the disc (Project Preview)** (⇧Space) plays a title's video, picture and sound, by itself; ▶ or Space pauses it. It starts as the disc does when it goes in; *Start at* the menu you were
  editing is one press away. A title made of clips plays them all, chapters run on without a stop, and a menu with a number
  of plays goes on by itself. In it, 1–9 press that button, Home is the Title key, Insert the
  Menu key, End plays to the end, Space plays, ⌘← / ⌘→ previous / next
  chapter. Keys pressed quickly one after another are taken in order, wherever in its window was pressed last.
  A slideshow not made yet is made the first time it plays, a title with a start and an end of its own
  plays from the one to the other, and a Blu-ray's pop-up menu lies over the title's picture (§513).
  While it prepares (the disc read, a menu drawn, a picture fetched) the
  screen says what it does and the seconds gone by; its line under the
  picture names the menus, titles and buttons, in the app's language.
* **Flowchart** shows the whole disc: first play, menus, titles, playlists and
  every link between them (buttons, end actions, time-outs, the remote's Menu
  and Title keys). Boxes a viewer can never reach, or menus they cannot leave,
  are outlined in red; click a box to edit it. Alt-drag (⌥ on a Mac) a box
  to move it; the project keeps where it goes (one step of Undo), and
  **Reset layout** places every box automatically again (see
  [Flowchart layout](#flowchart-layout)). A menu's box lists its buttons (*5 more* shows the rest), and a
  right-click opens the menu of what it meets: a box, a button, or a line, whose link can be taken away there (§513).
  **Connect automatically…** lists what is not connected yet and where it would go: a button by its words, a title
  or menu nothing opens by a new button that goes on where the menu's buttons end. What you keep of the list is
  linked at once, in one step of Undo, and what you linked yourself stays as it is (§569).
* **Simulator** plays the disc with an on-screen remote (arrows, OK, Menu,
  Title, ⏮ ⏭, play to the end, let a menu time out) before anything is
  encoded: menus are the exact previews with the real highlight, titles show
  the chapter's first frame. It follows the same navigation rules as the
  built disc (checked against libdvdnav in the tests). Its window is moved by its title, sized at its lower right corner
  and closed with ✕ or Esc (§515).
* The **Build** panel (next to Project): **Check Project…** estimates the size
  and finds problems, with the bit budget: a bar of the whole disc and, for
  each title, its length, video and audio rates and the space it takes (and
  the menus' and what is left), before anything is encoded (`oncemore
  validate` prints it too), and under the bar the planned rate over the show:
  the titles one after another in the project's order, each as wide as it
  lasts and as high as its video rate with its sound on top, its chapters
  ticked, and a dashed line at the disc's video rate (the plan's average
  rates, not the encoder's moment-to-moment rate; `validate --json` gives
  each title's `start` in `budget.titles`); **Build** writes the `.iso` (or a VIDEO_TS folder) into
  `my-disc/output/` (or the folder its Output folder, `disc.output_folder`,
  names; *Show in Finder* finds it there, also in a folder beside the project
  whose name starts with the project folder's, such as `my-disc-out`), with progress. The image is named after the disc's
  label; a label in Japanese or other letters gives the name as written
  (`さくら幼稚園 2026.iso`, with `/` and `:` made `_`), not only its A–Z and 0–9.
  A greyed chapter command in the Timeline menu says why in its tooltip.
* **Help > oncemore help** (F1) opens the app's manual in a window of its
  own, without a connection: its contents, a search field, and a reference
  of every menu command made from the menu bar itself. F1 opens it at the
  part about what you are working on (a menu, a title, the flowchart, the
  preview, the build). The text is `oncemore/gui/static/manual-en.md` and
  `manual-ja.md`.
* **Colour set** (selected, pressed, normal) in a button's Properties, and for
  the app's own chapter menu in the title's. A chapter label on two lines
  breaks before a bracket, not inside it, when the rest fits; click a chapter
  in the chapter menu's picture, or its number in the timeline, to change its thumbnail, its name and where it breaks
  (names cut with "..." are said over the picture, and a chapter's right-click menu
  there, in the timeline and in the title's list edits or deletes it, §461;
  converted to ordinary menus: *Edit the thumbnail and the name* in the button's Properties or right-click menu);
  a button's own text takes line breaks, can rename its chapter, and a page's look can go to all pages of its menu, §466;
  when a chapter menu needs fewer pages, what linked to a page that is gone goes to the last one, §468;
  its background, colour, music, motion background, heading and colours are set where they are seen, for all its pages or for one, with *Import…* beside every list of files, §471;
  the thumbnail can be chosen by playing the video, its time typed, or the next bright picture taken
  (chapters whose pictures are black, and a converted menu that fell behind its chapters, are said by the assistant and put right in one press, §465); the heading, BACK, PREV and NEXT are edited there too.
  A name with a new number at its start, or a chapter deleted, can move the numbers of the names after it;
  *Make it again from the chapters* puts the menu of names in step when chapters were added or deleted.
* **Assistant**: a line under the tools, always there, with the next step or
  what is wrong with the links and buttons that repair it (a menu nothing
  opens, two chapter menus for one title). More shows what a viewer meets in
  order and searches the questions of the help. No network, no AI; **×** puts
  it away and Help > Assistant brings it back. The help is also
  [on the site](https://kajisho5.github.io/oncemore/help/), published again
  with every change of the manual.
* **Help > What do you want to do?** (Shift+F1) lists tasks by what you
  want to do (chapters from a list of names or where a jingle plays, where
  thumbnails are taken, a title's chapter menu and its chapters a page, the
  look of the menu of names, linking a button, sound tracks, subtitles,
  preview, check…), each with where it is done in the app's own words;
  pressing one opens its dialog or shows its setting in Properties, lit for
  a moment. Its *Writing out the disc* tab is a chart from DVD, Blu-ray, 4K Blu-ray (2.0), the
  web version, MP4, AVCHD or an image you already have, through a disc
  image, a folder, a disc burned now or several copies, to the Build panel
  with the format and output chosen, or File > Burn a finished disc… (§318).
* Everything is saved automatically to `my-disc/project.oncemore.json`;
  ⌘Z / Ctrl+Z undoes. The UI follows your browser language, with what a check and a
  build's log say (§476) (English/日本語;
  Edit > Preferences switches it, sets the brightness and the theme: Dark,
  the default, Light, or Auto, which follows the system's appearance; the Mac app's title bar goes with it). Preferences
  are kept in `prefs.json` in the config folder (`ONCEMORE_CONFIG`), so they
  stay whatever address the page has; one changed just before the page goes
  is sent as it goes, and one the config folder did not take is kept by the
  browser and sent at the next start, not lost to the older one. On macOS the Mac does not sleep when
  idle while a job runs (`caffeinate`); leaving the page while one runs asks
  first, and the end of a build, transcode or burn is a browser notification
  when you allow them and are in another tab or app. A video that cannot be
  read says so in the Monitor and the Timeline, with the error, and **Read
  it again** tries once more (§264). Preview draws again on ⟲ Restart a menu
  that failed to draw, and the disc picture (*Show as on the disc*) comes only to the menu it was
  asked for (§265). Long waits can be stopped (§289): while the disc
  picture renders, its button reads *Stop rendering (n s)* and stops it;
  the check's dialog has **Cancel** (✕ and Esc too); the Simulator's
  ⟲ Restart drops the keys still waiting instead of waiting behind them, and
  a key that takes a moment shows *Pressing the key…*. What the server was
  doing for them stops too, even when the stop reaches it before what it
  stops (pressed at once; §385). In Japanese, errors, the check's issues and the build's failures are said
  in Japanese too, with the place named (the video of title "show"); the
  command line keeps its English messages.
* **One word for one thing** (§322–§327): what follows a title, playlist or
  menu is *When it ends* everywhere (the button's *When it ends (override)*,
  the check's field name too); button states are *Selected* and *Activated*
  (*Frame colour, selected*, *Activated colour*), and *Highlight* is only the
  shape; the three menu lengths (Disc theme, a menu, a title's chapter
  menu) are each *Menu length (s)* and say what an empty one takes. The
  Project panel's encoding column says *Encoded* / *At build* / *As it
  is*, by what the build will do and not by what is set (§502); the quality fields say *lower is better* in their labels, and the
  scene threshold *lower finds more*.
* **The dialogs too** (§470): an OK that is grey says beside it what it waits for.
  A problem in the check's list leads to the field, button or chapter it is about,
  a shortcut in the list of shortcuts is done when pressed, the times and names
  found for chapters show the picture at that time, and files to be joined are put
  in order by dragging.
* **What is seen can be pressed** (§469): a name, a time, a file or a folder
  shown anywhere leads to where it is changed: the disc's name at the top and
  in Build, a title's name and video under the Monitor, the timeline's time,
  length, tracks and sounds, the chapter's number, Build's output folder, the
  project's folder, and what *Try the disc* went through. The empty part of a
  chapter menu's picture opens its background's settings.
* **Ways to a setting, and reasons** (§322–§327, §467): every greyed menu
  item says why when the pointer is over it, and DVD-5 or DVD-9 is chosen in
  Build too, which also names what the disc starts with (§482). A title's chapter-menu
  *Thumbnail offset* has *Disc setting…*, and the names dialog says where
  the offset is set; + Angle and + Track say why they are greyed; the Build
  panel says what *Fast encoding* and *Encode everything again* are for and
  that they last for the session; the drive's device field shows only for
  *Other…* (or with no drive listed); the theme colours have a picker, and
  a colour typed wrong is said and not saved; the status bar's issues are a
  button, and the issues dialog has a *Replace* button for each missing
  file; the ◉ in the Menus panel says *Played when the disc starts*.

![A title with its timeline: picture, chapters, audio and subtitle tracks](docs/images/app-title-en.webp)

The workspace is the classic disc authoring layout: the menu bar, a **Tools**
panel (selection, text, zoom, new button / rectangle, Photoshop, Preview) with
the **Workspace** menu and a search field; **Project · Menus · Timelines ·
Build** on the left, **Monitor · Menu Viewer · Flowchart** in the middle, the
**Timeline** across the bottom of both, **Properties** and **Library ·
Layers** on the right. Yellow says two things (§495): a solid yellow button
is the one next step, a yellow line or wash is what is chosen; the keyboard's place is a white ring.
Two skins (Edit > Preferences): **Modern**, the
default, near-black, and **Classic** — mid-grey panels, light text fields, an amber outline
on the panel you are working in, amber timecode, lower rows; both use the Mac's own
typeface (§463). Brightness moves the greys of both, in Dark and in Light (§515). What you change while a disc or a template is imported stays
(§462). Panels are resized by dragging their edges. The design rules are in [docs/DESIGN.md](docs/DESIGN.md) and the
app shows them at `/styleguide.html`.

![The flowchart](docs/images/app-flow-en.webp)
![The disc simulator](docs/images/app-play-en.webp)

The app listens on 127.0.0.1 only, with a random per-launch key in the URL;
it reads and writes files only inside the project folder.

### Editing and sharing a project

* In Quick Disc check the file count and label before writing. Files with the
  same name are imported in order. An interrupted import lists the missing files.
  In **Replace asset**, choose the uses to change. Undo restores them together.
* Use the shortcuts above Properties for sound, subtitles and chapter menus.
  Double-click a subtitle on the timeline to edit it beside the picture.
  A track offset of `-0.5` delays its cues by half a second without rewriting the file.
  If you try audio copy, you can switch back during the same editing session
  to recover the processing settings. Undo is available for saved edits.
* Copy a button's appearance or transition without changing its link. Escape
  cancels a live colour-set edit. A chapter playlist counts chapters after trimming.
  Select pictures in a slideshow to copy their timing, motion or transitions as a group.
* In Build choose the titles for MP4, and one sound track per title for MP4
  or Web. These choices follow the queued job. The Web player uses button
  labels for screen readers and starts the first forced subtitle if no track
  is marked as the default. Browsers handle subtitle appearance.
* Splitting a DVD in the app copies the media each new project uses. Check
  free space first. To test a disc on its own, clear both comparison boxes.

* Select a menu button to hide its normal highlight separately. On DVD, selected
  and activated colours follow the menu. Blu-ray and Web support overrides. In Layers, lock pictures and bands
  in place. A rectangle can go above pictures. Menu music has a start time
  and gain. For a slideshow, set the zoom centre and transition length on a photo.
* When joining MP4s, you can prefix named chapters with the title. For Web,
  host the video files on a server that honours HTTP byte range requests.
  The player reports a missed jump and shows the chapter actually playing.

### Consistent menu frames

In Properties for a disc, menu or chapter menu, turn on **Match frame widths across all menus** or enter a width in pixels. This one setting covers the normal, selected and pressed frames, including automatic chapter pages, thumbnail borders and rectangle borders. It keeps the colours and which frames appear. Turn it off to recover each width, even after reopening the project.

For a caption just below a thumbnail, enable **Align adjacent thumbnail and caption frames with one divider**. Check the menu preview and check the project after increasing the width. Move crowded buttons apart or choose a smaller width. Lines drawn into image files and custom masks are unchanged. The width is in menu design pixels. HD output scales with the picture and DVD rounds to whole columns.

Select a framed button on a menu and open **This button · 3 states…** in Properties. Click a state sample to jump to its frame setting. Each column shows the inherited colours for the frame and the text. Enter colour numbers for the parts to change or hide a frame. Individual colours apply to Blu-ray and Web exports. DVD overlays have four pixel types including transparency, so a DVD uses the common menu colours. You can still hide the normal frame on one button or draw a permanent line on the background.

**Can I hear where menu music starts and where it loops?**

Choose music in the menu properties and set its start and level. Hear start plays up to three seconds. Hear loop plays up to two seconds on each side of the return, with the fades. A menu that plays once offers only the start. Automatic length follows the background movie first, then the remaining recording from the selected start. When the music runs out, the menu continues in silence. A repeat starts no earlier than the end of the fade in.

**Can a menu button play from a particular chapter?**

Open the title, then the menu. Drag a chapter from the Timelines panel onto the button. If media details arrive during the drag, the list waits until you finish before it refreshes.

**Can I move just one key frame without moving the picture itself?**

Select a picture or text in the menu and focus a value in the key frame row. Drag the object in the menu, check X and Y and press Apply. The original position and other points stay in place. Starting scale belongs to simple motion. Switching back restores the previous values during editing. Only the active version is saved. While the field has focus, resizing the window keeps the position and opacity preview and lets you continue dragging the same point.

**Can I repair just one occurrence of a missing script destination?**

Press the problem location to reach the script in the disc settings. Go to caller opens the setting that uses it. Press a line number to select that occurrence of the missing destination. Choose a replacement below it to change that occurrence alone.

**Can I start a blank menu while the layouts load?**

Choose Blank immediately. If loading fails, press Reload layouts to try again. Close the dialog with Escape to cancel. A late response leaves it closed.

**How do I edit copied sound or apply just one audio setting to several titles?**

Check the source notice at the audio format. DTS is copy only. To edit sound or keep a trim, choose AC-3 and turn copying off. To keep copying, use the whole recording and fade only the picture. A DVD with LPCM uses stereo. During the edit, changing back restores the previous format settings. In the list of other titles, select the items and check each change. A title may accept only part of the selection. Enable encoding for that title if needed. Original level affects the recording before mixing. Gain adjusts the finished mix.

**Can I match loudness on just some titles?**

In the comparison, select titles and enter a target in LUFS. The estimate includes manual gain unless you choose to clear it. Matching all titles to −23 LUFS clears manual gain for the titles being encoded. Copied sound stays as recorded.

**How do I reach a chapter label that does not fit or an audio level I cannot change?**

Press the problem count at the bottom of the window. In the chapter menu entry, choose the number per page, a type size or the margin. This takes you to the field and leaves its value alone. A suggestion beneath the number per page changes just the setting it names. When copying audio prevents a level or timing change, press the problem’s location to reach the copy switch. For DTS, change the codec.

**How do I keep the disc settings when making another version?**

In Build, choose the format. For Blu-ray, UHD and AVCHD you can leave out buttons over the picture for this output. For AVCHD choose AC-3 or stereo LPCM for the listed DTS titles. The card uses the PRIVATE folder. Check and the queue use the same choices.
For MP4 choose the titles and one picture per title. The sound follows the title. To keep separate angles, use a different output folder each time. Use Web to switch during playback. The size, quality and sound rate controls apply to Web and MP4 together. A title’s own quality takes precedence.
The queue shows the titles in order. Use View queue to return to the added build or remove the last addition while it waits.

**Can I set the size and frame rate of a single MP4 without changing the order?**

In Build choose MP4 and join the titles in one file. Set the joined picture and frame rate separately. An automatic setting follows the first title after conversion. This can differ from the recording. Check the expected output and the list of titles that need conversion. The preview warns you when fixed settings will re-encode the joined picture. A fixed size uses a 16 by 9 frame with padding for other proportions. Enlarging a small picture cannot recover detail. The choices apply to this export and its queue entry. They leave the project and separate MP4 files unchanged.

**Can the frame change colour when I activate a button on the web?**

Set the normal, selected and activated colours and their opacity in the menu colour set. A click, tap or Enter briefly shows the activated colour. Web button PNGs keep the original colour and opacity values when resized for display.

**How will subtitles look on the web?**

See the example in the disc subtitle settings or choose Web in Build. Each track can override the disc settings. WebVTT carries the words, timing and top or bottom position. Colour, size, alignment, bottom margin and outline (approximated with a shadow) depend on the browser and the viewer’s settings. Font files, line spacing and picture subtitles are left out. Before publishing, switch languages in the browser your viewers will use.

**Why does my menu repeat from a later point?**

The fade in plays only once. Move the loop point to the end of the fade or shorten the fade. If the loop point is zero, you can remove the fade.

**What will I lose if I copy fades to other titles?**

Select the start, end and target to see the changes for each title, including settings that will be removed. Check the notices for titles that copy the video or sound unchanged.

**Can I adjust a few slideshow pictures together?**

Use the arrows to order numbered pictures before creating the show. In the show, click one number and Shift-click another to select a range. Copy the settings you choose from a card, skip pictures with their own values, or reset the selection. Replace a single picture and compare it with the previous one. The margin colour shows through where a fitted picture leaves space. Type a HEX value or restore black.

**What happens to the timing if I change the music?**

Replacing a track keeps fitting and the fade. Remove the last track and add one again during this edit to restore them. With fitting on, the seconds entered for pictures set their proportions. Check the fitted times for the result, including any extra time needed for transitions. Hand advance uses cuts and no music. Clear the checkbox to return to timed playback.

**Can I estimate space before rendering a slideshow?**

Check the project to see an estimate first. Start a full check to render any missing videos. The dialog shows which title is rendering and its progress. Cancel to stop. Completed videos can be reused and unfinished ones start over.

**How can I reach another setting without scrolling to the top?**

Use the shortcuts at the top of Properties. For a menu button, choose its own states or the colours shared by the menu. An image or shape with a padlock stays visible and in the output. Unlock it in Layers to move it. The task guide can also search the manual with the same words. An audio stream already in use needs a different source or stream to add another track. The angle settings show how much shorter each recording is. If none can be added, choose Import files there.

**Can I change the chapter highlight on the page I am viewing?**

Choose the frame, letters or line beside the colours. The selection style applies to all pages of that chapter menu. If you open the detailed settings here, use the page number beside the selection field to return. The background tells you when moving thumbnails are paused. In the disc settings you can return individual titles to the disc thumbnail time. An explicit zero uses the start of the chapter.

**How do I reach the controls for a picture button or a chapter menu problem?**

For an underline on a picture button, follow the problem to the highlight control or use Image to change the picture. Chapter menu suggestions use the selected font’s height when available. Change the count or text size, then open the menu beside the count to check how long names wrap.

**Will my text disappear when I trim the video?**

If a layer would have less than one frame left, compare its times with the proposed adjustment. Cancel keeps the video and its layers unchanged. After applying, one Undo restores both.

**How do I copy just one setting to other titles?**

Select the destination titles and review the changes beside their names. Picture adjustments can copy a single colour control, leaving clip and camera overrides in place. Chapter menu settings can copy just the background or include text, selection and layout. Page overrides still apply. Remote restrictions can be added, lifted or replaced. When switching to PAL, review the listed NTSC scan settings before resetting them.

**Which buttons will change when I rename a title?**

The list shows the menus and button IDs with matching labels. An estimate warns if the text may run past the right edge. Custom labels stay as they are. Open the menu afterwards to check the layout.

**Where can I put computer files to share with AVCHD?**

Choose AVCHD in Build to see how many items stay outside the card or ISO and their names. Tick the option to copy them to a separate .files folder. After the build, look beside the card folder or ISO. If the folder already exists, the app makes a new numbered one. Share that folder along with the AVCHD output.

**Can I check the picture subtitles from an imported disc?**

Open a title in Project Preview and choose the language and file under Subtitles. Check the position and any changes to the timing. Choose None to hide the subtitles. Scaling and colours can change on the finished disc.

**How can I tell two tracks in the same language apart?**

In Try the disc, play a title and check the track number, language and file name in the audio list. The status shows the new sound and subtitle choices immediately. If you switch while the sound is loading, the last track you picked plays with the same picture.

**Will menu buttons still select the same sound or subtitles after I reorder the tracks?**

Use the arrows in a row to move the file and its settings together. Check each affected button that should keep selecting the same track. Shared switches start unchecked because they can affect other titles. Check any numbers in scripts yourself.

**How do I put a translucent band over a picture and behind the words?**

Select the rectangle in Layers, choose Bring to front and reduce the fill opacity. The band sits above pictures and thumbnails and below text. Send to back takes it behind the pictures. Layers groups rectangles by which side of the pictures they are on. Use the arrows or drag within a group to reorder it.

**Can I match outline widths without changing the shadows?**

Select the buttons or text and open Drop Shadow. If values differ, the first item supplies the sample. Only the fields you edit are applied. New shadows start at 100% opacity. Each effect has its own opacity slider and percentage. Enter six hex digits and click OK to keep each item’s opacity. Eight digits set the opacity too.

**How do I compare two subtitle tracks?**

Each track shows the effective outline width and line pitch. Reset either value to follow the disc. You can jump to the disc settings and return to that track. Double-click a subtitle in the timeline to type beside the picture and use Previous subtitle or Next subtitle to move between lines.

**Can I change the colour and keep the exact opacity?**

Paste six hex digits into the menu colour set to keep the opacity, or eight to specify it. This also works when you right-click a button and choose This button · 3 states. Switch a normal menu colour or a subtitle track colour off and back on during editing to recover it. Use Reset to white at 40% or Reset to yellow for a fresh start. Colours left off do not survive reopening the project.

**How can I see the frame without editing handles?**

Choose a state just below the menu to render all buttons without editing handles. At Fit, the menu and the state controls fit in the viewer together. Press the same state again to return to editing.

**Why is the normal button text different from the base colour?**

Select the button to see which normal colour takes priority. You can clear a button’s own normal text colour there or jump to the shared setting with Show normal colour for all buttons. For the base text colour, choose Follow menu or Custom under Colour source. A mixed selection has different colours or sources. The colour set dialog previews changes immediately. Cancel restores the previous colours. After OK, one Undo restores the whole set.

**How can I reuse a button’s style without changing its link?**

Right-click the original button and choose Copy style. Select the destination, right-click it and choose Paste style. Shift-click to select several destinations at once. Positions, links and labels stay in place. Image buttons skip text settings.

**Can I try a menu setting and get the previous one back?**

In Properties, the background names the file used for output. Switch between the image and video there. A fixed repeat count restores the ending after repeating forever. If its destination is gone, playback stops. Holding the last picture offers to clear the loop point, delayed buttons and fade-out. Turn holding off to restore them. Without a loop point or fade-in, buttons appear immediately. Set either time again to restore the delay.

**How do I switch a button effect or image without losing its settings?**

For a button, choose no transition, an automatic effect or a video. Returning to automatic restores the effect and duration. A link that cannot use the ending or transition lists what would be removed. Changing to an image explains how to replace a text highlight. Replacing an image keeps its position and asks before shrinking its width. Switching back to horizontal text restores the wrapping width. Vertical text remembers its own height. Temporary choices last during this edit and are cleared by Undo or reopening the project.

**Can I line up a repeated logo without changing when it appears?**

Select the picture or text over the video and open **Use for other titles…**. If it appears more than once, choose the copy by time and coordinates. Select only position to keep its size and timing. Adding a new copy takes all settings.

**How do I start a DVD title on camera 2?**

Add the second video in the title’s Angles section. Give one menu button the Angle 2 link and another the link to the title. Choose the camera first, then play the title. Switching during playback takes effect at the next switch point, usually about a second later. The Angles section links to existing angle buttons. Blu-ray uses the player’s Angle key and may pause briefly.

**Can I replace just one copy of a logo over the video?**

Select it on the timeline and choose another imported picture in Properties. Compare both versions before applying. Keep the new proportions or, if you entered a height, stretch the replacement to the same box. The position, timing, fades, rotation and other copies stay put. Turn on Keep aspect ratio to resize both dimensions together. With automatic height the picture follows its cropped proportions.

**Can I reset the brightness without losing my crop?**

Type a percentage beside the slider for an exact value. In Adjust, use the arrow beside a value to restore its default. You can also reset a group, such as colours or crop. Only Reset all adjustments clears every group. If a menu picture or background fails to load, use the retry button by the picture to see the saved adjustments again.

**How do I fade a shadow without fading the lettering?**

Select the text over the video, enable Shadow and lower the percentage beside its colour. The outline and the letters each have their own percentage. Change the distance and line spacing while watching the same frame. On menu buttons, font, size, bold and italic are shared across states. Use the state colours to make selection stand out.

**Where did my fade go when I moved a clip to the end?**

The fade belongs to the clip leading into the join. At the end it waits. You can remove it there, move the clip back or choose between keeping the fade and cutting when you add a clip. Use Preview join to watch the end of one clip and the start of the next.

**Can I change the transitions of several buttons without changing their links?**

Shift-click the buttons and choose a made transition in Properties. Changing the effect keeps individual durations. Editing seconds changes only buttons with an automatic effect. The list explains which destinations and transition videos are left alone. Removing an effect clears its duration too.

**How do I change the Web player language?**

Use the language button beside the remote to switch between Japanese and English. The remote starts in the browser language when supported. The disc keeps its own labels. A button without text uses its action, such as the title name and chapter number. Switching languages keeps the current selection.

**Why does my DVD start in a different place on my player?**

In the report, expand **Playback starts in the wrong place?** Turn off resume. In VLC use Open Disc with DVD menus enabled. Compare the first screen with the report, then choose a title in the report to see its chapters. mpv bypasses menus and may pick the longest title. To check title 1 use `mpv --no-resume-playback --dvd-device=demo.iso dvd://0`. For title 2 use `dvd://1`. Omit `--start` because even `--start=0` or `--start=#1` can skip the opening frames.

**Why is the first sound on my Blu-ray cut short?**

Some players skip the first packet of AC-3 audio when it starts just before the picture. Build the disc again from the project. oncemore aligns the first packet of the AC-3 it encodes with the first picture, including when it reuses an older encode. This leaves your source files and copied audio tracks unchanged.

**Can I set the number of copies while the disc check loads?**

Yes. Turn on automatic copies and enter the number to burn. You can also set a start time. The dialog keeps both values when the disc report or drive list arrives. The start time applies to the first disc. For the following copies the drive waits for a blank disc.

**Can the disc check confirm camera changes on my player?**

The report lists angle counts. On a DVD or Blu-ray player, change cameras during playback and just after a chapter jump. Check that the scene continues. A DVD switches at the next switch point. For a different first frame, choose a camera in the DVD menu before playback if available. A Blu-ray may pause briefly.

**Which project did the disc check use?**

The report gives the time of the check and its source. A previous check may have used a different version from the one used to build the disc. Clear both comparison boxes to check the disc alone. If only content differs, check the project version first.

**Will splitting a DVD improve picture quality?**

When Check warns about a low average rate you can split the show even if it fits. A fixed bitrate stays fixed, so choose automatic or increase it on the copies. A single recording needs a chapter inside the kept part. Each new project includes its own local media. Allow room for both copies.

**Can I compare files before replacing one?**

Right-click a file and choose Replace asset. An unused file has no uses to replace. Choose a source in the project and pick a replacement explicitly, even for identical filenames. Compare the paths, types and pictures side by side. Click either picture to return to its file selector. The checked uses determine which picture or sound is required. OK waits for that check.

**Why can’t I apply the list of chapter names?**

Read the status beside OK. If the counts differ, jump to the names or the detection settings, correct them and select Find again. The status shows when the new list is ready.

**Can I see how two photos move and change over?**

In an automatic slideshow, choose Set zoom on the photo, click to place the inner frame and set the amount and direction. Use slideshow zoom clears that photo’s override. Preview this pair plays the photo and the next one without sound. It keeps the timing fitted to the music and the zoom direction each photo has in the full show.

**Will a shorter replacement cut off my music?**

Right-click the music or a clip on the timeline and choose Replace asset. Check the selected uses and the new file length before applying. The dialog lists affected ranges or repeat intervals. You can also select all uses and undo the replacement in one step.

**Which audio and subtitles will viewers get on the Web?**

In the title’s audio tracks or in Build, choose a track for Web and MP4 or follow the disc’s initial audio. This leaves the disc order intact. Web starts with the default subtitle track or, if none is set, the first forced track. The editor and Build name any forced tracks that will be missed. Viewers can turn subtitles off. Include essential translations in every language or place them as text over the video.

**Will the last subtitle still fit if I delay the track by half a second?**

For an external file open **Compare subtitle times…**, choose Later and enter 0.5. Check the original and adjusted times and any lines outside the title. Applying replaces the previous offset and leaves the file unchanged. You can enter the delay while the title length loads. The comparison and Apply button become available when loading finishes.

Press the total above the monitor to go to the first picture’s duration, the option to fit to music, or the manual advance time, depending on what sets the length. For a disabled copy or loudness setting, hover over the control to see what it needs.

Look for the time range and both IDs in the title’s button list. Press either ID to seek to the overlap and edit the position. Start and end have separate rows with milliseconds. The four fields below show X, Y, width and height. Buttons that appear at different times can share a place. Select the joined MP4 in Build to see estimated chapter times and names for the selected titles in order. The estimate takes trims into account. When a duration is unknown the later times are marked pending. Including title names leaves the disc’s chapter names intact.

In a menu with several thumbnails, use **Check thumbnail layout**. Choose a reference and inspect the counts for picture size, top edges, horizontal gaps, caption spacing and text size. Compare both diagrams before applying. Undo restores the group. Check the rendered captions too.

Compare caption gaps, text sizes and individual frame widths before changing a menu. Preview either end of a playlist range, compare saved projects and retry interrupted Quick Disc imports.

## Quick start: the command line

```sh
oncemore init demo                                   # sample project + generated test media
oncemore preview-menu demo --menu main -o main.png   # look at the menu
oncemore iso demo/project.oncemore.json -o demo.iso  # encode, author, write the ISO
```

The sample disc has a main menu (PLAY ALL / CHAPTERS / SAMPLE TITLE B), a
generated chapter menu with thumbnails, a 16:9 title with three chapters and a
4:3 title (pillarboxed). All sample media are synthesised with ffmpeg test
sources — nothing large lives in this repository.

## Commands

```
oncemore init <dir> [--standard NTSC|PAL] [--aspect 16:9|4:3] [--force]
oncemore testdisc <dir> [--format dvd|bluray|uhd] [--standard NTSC|PAL] [--aspect 16:9|4:3] [--force]   # a disc for trying a set-top player, with a checklist
oncemore validate <project> [--no-media] [--format dvd|bluray|web|avchd|uhd]   # schema + references + media + size estimate
oncemore split-disc <project> [--into DIR] [--even-if-fits] [--next-text T] [--prev-text T] [--back-text T]   # a DVD too full for one disc as two projects beside it (<folder>-disc1, -disc2)
oncemore build <project> -o out/               # out/VIDEO_TS (and out/AUDIO_TS), or out/BDMV for a Blu-ray project
oncemore build <project> -o out/ --format bluray  # writes out/BDMV (Blu-ray, HD)
oncemore iso <project> -o bd.iso --format bluray   # a Blu-ray image (UDF 2.50, built-in writer)
oncemore build <project> -o web/ --format web     # the disc for browsers: web/index.html
oncemore build <project> -o card/ --format avchd  # the Blu-ray for an SD card or USB stick: card/PRIVATE/AVCHD/BDMV
oncemore iso <project> -o out.iso [--iso-tool auto|builtin|hdiutil|genisoimage|mkisofs|xorriso]
oncemore preview-menu <project> --menu main -o main.png [--button id] [--state highlight|select|normal] [--outline]
oncemore simulate <project> --keys down,enter,menu   # press remote keys, no encoding
oncemore import-psd <project> design.psd --menu main [--first-play]   # a menu from Photoshop
oncemore convert-chapter-menu <project> --title ID   # a title's chapter menu as ordinary menus to edit
oncemore gui [<dir>] [--port N] [--no-browser] # the authoring app
oncemore transcode <project> [--title ID] [--fast] [--status]  # encode the titles ahead of the build (DVD or Blu-ray, the project's format)
oncemore batch <template> sessions.csv -o out/ [--fast] [--no-cache]   # one verified DVD image per CSV row, with a manifest
oncemore queue <project> <project> ... [--kind iso|folder] [--format dvd|bluray|avchd|uhd|web|mp4] [--fast] [--no-cache]   # several projects built one after another
oncemore request request.json                  # check a build request (titles, chapters, menu texts, subtitles) and give its token
oncemore iso --request request.json --confirm TOKEN -o disc.iso   # build it (also build --request)
oncemore try <disc.iso | folder> [--project P] [--every-picture] [--save FILE]   # try a finished disc: every button, chapter and title, as a player would; 5 when a fault was found (2.0)
oncemore burn out.iso [--device DEV ...] [--layer-break auto|none|SECTOR] [--copies N [--auto]] [--speed max|1-16] [--test] [--at HH:MM]   # write the image to a blank DVD or BD (macOS: hdiutil, else growisofs); N discs, waiting for a blank one between; several writers at once; a test write
oncemore export-mp4 <project> -o mp4/ [--joined] [--title ID] [--fast]   # the titles as MP4 to share, with chapters; --joined: the whole show in one file
oncemore print-files <project> [--only jacket|label] [--case dvd|bluray] [--paper a4|letter] [-o DIR]   # a case insert and a disc label as PDF, in exports/
oncemore import-disc <disc folder | disc.iso> [<project>] [--title N] [--list] [--menus]   # a DVD's or (2.0) a Blu-ray's titles, with their chapters, as titles of a project; --menus (2.0): its menus too
oncemore disc-image <disc folder> [-o disc.iso] [--label NAME] [--check]   # a finished VIDEO_TS or BDMV folder as a disc image, unchanged (2.0); `oncemore burn <disc folder>` burns one
oncemore import-chapters <project> chapters.txt|chapters.xml [--title ID] [--format auto|text|ogm|xml]   # a title's chapters and names from a chapter file
oncemore export-chapters <project> [--title ID] [--format text|ogm|xml] [-o FILE]   # ... and out to one (printed without -o)
oncemore clean <project>                       # delete the encode cache (made again by the next build)
oncemore cache [<project>] [--clear] [--limit GB|default]   # what the encode cache holds, and its limit
oncemore scenes video.mp4 [--sensitivity low|medium|high | --threshold 0.05-0.95] [--min-gap 1-]   # scene changes: chapter suggestions
oncemore chapters <project> --names teams.xlsx [--silence 5] [--noise -40] [--write]   # chapters at the pauses, named from a list
oncemore chapters <project> --names teams.xlsx --marker attack.wav [--match 0.6] [--marker-at start|end] [--write]   # ... at each play of a jingle
oncemore chapters <project> --names teams.xlsx --marker-from 12:30 [--marker-length 8] [--write]   # ... the jingle taken from the recording itself
oncemore chapters --template teams.xlsx           # the Excel list to fill in
oncemore new <folder> [--preset recital-dvd] [--label NAME] [--standard PAL] [--aspect 4:3]   # a new project, empty or from a built-in preset
oncemore new --list-presets                     # the built-in presets: a recital, a wedding, a hi-fi concert (Blu-ray, DVD), home movies
oncemore template save <project> "Recital"      # the project's shape as a project template (no recordings)
oncemore template new recital next-year/        # a new project from it: its titles wait for their recordings
oncemore template list | rename <id> <name> | delete <id>
oncemore template import <project> recital [--menus] [--disc] [--titles]   # parts of it into a project
oncemore doctor                                # external tools, versions, ISO backend
oncemore mcp [--root DIR]                      # tools for AI assistants (MCP, below)
oncemore contract [--json]                     # machine-readable contract (AI Video Production OS)
```

`contract/contract.json` is the contract committed as a file (the `oncemore contract --json` output, unchanged), so
any release's contract is `git show vX.Y.Z:contract/contract.json`, with nothing installed or run. Regenerate it
with `python contract/generate.py` after a contract change or a version bump; a unit test fails when it is stale.

* `<project>` is a `project.oncemore.json` file or the directory containing it.
* `validate` also checks the navigation: titles, menus and playlists nothing
  leads to, and menus without a way out, are reported as warnings
  (`navigation` in `--json` output).
* `build`, `iso` and `validate` make the project's `disc.format` (DVD unless
  it says `bluray`) when `--format` does not say; `validate --format web`
  checks for the web version, and says its picture and sound settings
  instead of a bitrate and disc space, which it does not have (§360).
* `--format` also sets the limits the project is checked against: a DVD
  project built with `--format bluray` may have a Blu-ray's 32 sound tracks
  a title, 999 titles and 999 chapters a title; a Blu-ray project built as
  a DVD is held to 8, 99 and 99, and the message says which format's limit
  it is (§358). The app's *Check project* checks against the format chosen
  in the Build panel, as `--format` does (§375).
* A number too large for the machine is a validation error that names the
  field (exit code 2, as any invalid project): a number past about
  1.8e308, what a 64-bit floating-point number holds, whether written as
  digits (`1` and 400 zeros) or as a time or bitrate string, and one of more
  than 4300 digits, which Python does not read. A number in a navigation
  script is 0 to 65535, a DVD register's 16 bits, however many digits it
  has (§397).
* `validate` and `build` warn, and go on, where a source makes a title the
  person may not mean: one shorter than a second (a source of a frame or
  two), sound with no picture and no `picture` (the title is black), and
  surround sound mixed to stereo because `audio.channels` is not written
  (§363).
* An output folder that may not be written in stops the build before
  anything is encoded, with exit code 1 and the folder named (not oncemore's
  hidden work folder inside it; §362).
* No output takes the place of a file the project uses (2.0, §517): before
  anything is made, `-o` is refused when it names a source, a picture or the
  project itself, a folder that has one of them in it (or a folder where one
  file is written), a card with a camera's recordings, and for a web version a
  folder with other files in it. `disc-image` and `try --save` write over no
  part of the disc either.
* A disc image that ends before the disc does (copied by half) is refused by
  `import-disc`, `disc-image`, `try` and `burn`, with how much of it is there,
  and `burn` takes no file that is no disc image. A DVD's damaged IFO is read
  from its copy (`.BUP`). An import that fails leaves nothing behind (2.0,
  §517).
* An error of the disk is said by what it means: the folder that does not
  exist, a folder given for a file, a name that is too long, a link that leads
  back to itself, a disk that gives errors; `queue` goes on with the next
  project. Lists nested more than 200 deep are a bad file. A project file may
  begin with a byte order mark, and a folder may have `%d` in its name. A
  subtitle that ends before it starts is named by `validate` (2.0, §517).
* Input that is not what it should be stops with oncemore's own message,
  never a Python error (§401): `simulate`'s `seek` with no seconds (it is
  `seek:<seconds>`) and `select:` with a character that is a digit but not a
  number (`select:²`); a build request or a project file that is not
  UTF-8, or a folder given for it; a video stream found broken halfway through its flags, which is
  left as it was (all or nothing); and a DVD's IFO files whose program
  chain, program or cell numbers are 0 or past their tables, or whose
  tables go past the end of the file, when the layer break is read.
  `simulate`'s `end` on a title whose end plays it again (its end action, or
  a script) stops when the title starts again as it did before, as a player
  would play it on and on, and says so.
* A damaged or odd input file is said, not a Python error (§405): a name
  list that is a CSV of byte order marks only or a broken workbook, broken
  UTF-16 in a chapter file, a damaged encode preset, a DVD image whose title
  table names title 0, a titleset with no IFO or no VIDEO_TS.IFO, and a
  colour such as `#-1-2-3`; a template or preset id may not end in a newline.
* A damaged font is skipped or said, not a Python error (§408): a font
  collection (`.ttc`) cut short in its header beside the menu font, a font
  whose `hhea` gives no horizontal metrics, and a table that ends early when
  a character, its advance or its kerning is looked up. A font file
  changed on disk is read again by the running app. A menu whose id starts
  with split-disc's notice (`continuedX` beside `continued`) is no longer
  taken for it: the first play and the Title key stay as they were.
* More odd input is said, not a Python error (§411): a scene-detection
  sensitivity that is not a name or a threshold too large for a number, an
  image button whose picture's size cannot be read when a menu is scaled
  for Blu-ray, a title that is not an object when a chapter menu is
  converted, and a disc standard other than NTSC or PAL when a Photoshop
  file is imported.
* A DVD is encoded in **2 passes** by default (`--fast`: 1 pass); a Blu-ray
  and the web version at a constant quality (`--fast`: a quicker, slightly
  worse encode).
* Intermediate files go to `out/.work/` (for `iso`: a hidden build directory
  next to the ISO) and are deleted on success unless `--keep-work` is given.
  Every external command's log is in `.work/logs/`.
* `batch` makes one disc per session (a congress handing each speaker the
  recording of their talk): the template is an ordinary DVD project, and
  `{{column}}` in any of its texts (the disc label, a title's source or name,
  a menu text) takes the value of that column in each row of the CSV (a
  header row, UTF-8). The `name` column is required: each image is
  `out/<name>.iso`. Every row is checked and its media probed before anything
  is encoded. Each image is read back and verified (its volume name is the
  label; every VIDEO_TS file in it, found through the image's ISO 9660
  directory, has the size and SHA-256 of the authored file), and
  `out/manifest.json` lists the images with their size and SHA-256 (written
  empty when the builds start, then after each image). A session that fails
  stops the batch; its build folder is removed, and the log of the program
  that failed is kept in the temporary folder, where the error points.
  `examples/batch` is a three-session template.
* `queue` builds several projects one after another (a series of discs,
  each its own project), each as the app's Build does: in its own authoring
  mode (or `--format` for all), into its own output folder
  (`disc.output_folder`, else `output/` in its folder), named after its
  disc; `--kind folder` writes VIDEO_TS or BDMV instead of an image. A
  project that fails does not stop the ones after it; the result lists each
  with its output or its error, and the exit code is 1 when one failed.
  Ctrl-C stops the whole queue.
* `request` takes a **build request** instead of a project: what another
  program (an editing agent, from its plan) asks the disc to hold, in the
  shape of [schema/build-request.schema.json](schema/build-request.schema.json)
  (`oncemore/build-request@1`): up to five titles in play order, each with
  its source, named chapters (a session per chapter; up to 999 on a
  Blu-ray, 99 on a DVD, §377) and subtitle tracks, a
  menu heading and up to three lines, the label (taken as a project takes
  it: normalised, and a longer one cut to 32 with a warning, §316) and the
  format. oncemore
  makes the project from it (a menu with the heading and lines, PLAY or PLAY
  ALL and a button per title, which opens the title's chapter menu when it has
  chapters, a chapter menu of the chapter names), checks it
  as `validate` does and prints a `confirm` token. `build` and `iso` with
  `--request` build only with that token, which is the request's SHA-256 with
  the size and modification time of every file it names: a changed request or
  file needs a new one. A DVD image is read back after it is written: each
  title's chapters in its IFO files must be the request's (`verified`).
  `examples/request` is a day with three sessions.
* `chapters` is for a stage show filmed in one take (a dance recital, a
  concert), where each act starts after a pause. It finds the stretches
  quieter than `--noise` dB (default -40) for at least `--silence` seconds
  (default 5) in the title's recording (the first title, or `--title`), puts
  a chapter at the start and one a second (`--preroll`; in the app *Start
  before the sound*, 0 or more; at most half the pause is taken) before the sound comes back after each pause, and names them from `--names`: an Excel
  workbook (.xlsx or .xlsm, the sheet it opens on; the app says which) or a CSV or tab-separated text
  file (UTF-8, Shift_JIS or UTF-16), the column headed `チーム名` (or
  チーム, 団体名, 出演者, 演目, 曲名, Name, ...; else the first column), one
  name a row in the order of the show. A Japanese Excel's readings of the
  names (furigana) are left out, a line break in a cell is a space, and a
  row hidden in Excel is passed over; a name Excel turned into a date (a
  class "3-1"), or with a character the menu font lacks (an emoji) is
  refused with where it is. A name of any length is kept; a menu cuts it
  with ... where it does not fit (§310). The sound is the title's, or its first audio
  track's file and stream when that is a separate recorder's or a second
  stream. Put a name
  first for the part before the first act (an MC) if it should be a
  chapter. A recording with no sound is said as that. When the number of parts and of names differ, nothing is guessed:
  it stops and lists the pauses it found, to try another `--silence` or
  `--noise` or to put the list right. It only shows the chapters until run
  again with `--write`, which writes them with their names into the project
  (the version before is kept in `.oncemore-backup`), with a menu `program`
  of text buttons, one a name (two columns of six a page, more pages turned
  with PREV / NEXT, a long name shortened to fit as the menu font draws it,
  the remote's arrows going row by row) and PLAY ALL; the disc
  starts on it and the title returns to it unless set otherwise (the menus
  go after the project's own, so its first menu stays the root menu; a
  second recording's list makes `program_<title>`; the list written again
  makes the same menu again, renamed or not, with the buttons, texts and
  background a person added to it, and never takes a menu of the
  project's own; what the write leaves out of reach from the start of the
  disc is said as a warning). Before `--write` as well as with it, a
  `note:` says what else the list changes: the chapters the title has now
  are replaced (those set by hand and their names go; a chosen thumbnail
  chosen for a chapter stays with the new chapter it falls in), the disc starts on
  the menu of names and the title ends on it where nothing else was set,
  buttons and playlists that play a chapter of the title by its number now
  play another act, and pages of an earlier, longer list go. The app's
  dialog says the same before OK, and says the chapters go when it opens on
  a title that has some. Each page
  is a menu of its own (`program`, `program-2`, ...), so a list of up to 99
  names fits (99 is the most chapters a title holds; a longer list is
  refused, to be split across two titles). In the app the chapters can then
  be dragged; a chapter added or deleted by hand renumbers the others, and
  the buttons, end actions, playlists, scripts and the layer break linking
  to them follow, so each name still plays its act (a deleted chapter's
  links go to the one before; chapters added at intervals or at scene
  changes, to the one holding the chapter's start). A chapter's name
  changed in the app's chapter list is changed on its name button too
  (shortened to its column; a label written by hand is left); a chapter
  with a name button keeps a name (emptying it is refused). Opened again
  after a reload, the dialog shows the look of the list already written
  (labels, colours, format, names a page, columns), so writing it again
  keeps it.
  `oncemore chapters --template teams.xlsx` writes the workbook to fill in
  (a sheet for the names and one saying what to do); it can also be
  [downloaded](https://github.com/kajisho5/oncemore/raw/main/examples/recital/teams-template.xlsx)
  without oncemore, and [examples/recital](examples/recital) says how to
  fill it in and bring it in.
  When the pauses are not quiet (applause, an MC) but the same music plays
  before every act (the attack video), `--marker attack.wav` (a sound or
  video file of that music, a few seconds or more; silence before or after
  it in the file is left out) starts an act at each play of it instead, or
  after it with `--marker-at end`. The match is on
  the loudness of six octave bands over time, so a play louder or quieter
  than the file still matches; `--match` (0 to 1, default 0.6) is how close
  it must be. An hour of recording takes about half a minute to read.
  No file of the jingle at hand? `--marker-from 12:30 --marker-length 8`
  takes it from the recording itself: the 8 seconds from where it plays
  once (in the app, play to it and press **Playhead**); a jingle file or
  cut starts at its first sound (what is 30 dB under its loudest, a hall's
  noise, is left out), and a chime of a second or two is enough.
  A pause or a play of the jingle within `--edge` seconds (0 or more, default
  1) of the start or the end of the recording starts no act;
  `--edge-start` and `--edge-end` set the two ends apart (a recording that
  starts ten minutes before the curtain, announcements and all:
  `--edge-start 600`; in the app *Skip at the start* and *Skip at the
  end*). The values are in the result and, when not 1, in what a mismatch
  says.
  In the app, when the jingle finds the acts, an act it does not play before
  can be marked *No attack* (a checkbox under each name; not the first,
  the recording start). With the silence way, or before names are typed,
  the marks are shown greyed with when they can be set. A marked name is left out of the count and the rest
  pair with the found parts in order; the act gets no chapter and no menu
  button (nothing is guessed): after OK, an alert says to play to each, add
  a chapter at the playhead, and add buttons in the menu editor. A mismatch
  hints at the mark; neither the silence way nor the CLI has it.
  When the jingle plays before the first act too, `--first-at-play` (in the
  app *The first name is at the first play of the jingle*, under *Acts
  start*; MCP `first_at_play`) puts the first name at the first play
  instead of the recording's start: the part before it (the opening) gets
  no name and stays the title's first chapter, at 0 as every title's first
  chapter is, with no button in the menu of names, and the names start at
  chapter 2. The count is then the names (less any marks), and the first
  name can be marked *No attack* too. The silence way does not take it.
  In the app the jingle's file can be any file on the disk: *Choose a
  file…* next to the list copies it into the project's media, as File >
  Import does, and chooses it.
  `--menu-option KEY=VALUE` (again for each) sets the menu of names' look:
  `playall_label`, `prev_label`, `next_label` (default PLAY ALL, PREV, NEXT;
  cut short with "..." when too wide), `label_format` (each name's label:
  `{n}` the number, `{n:02d}` two digits, `{name}` the name; default
  `"{n:02d}  {name}"`; no `{n.x}` or `{name[0]}`, and no width over 1920), `background_color`, `highlight_color`,
  `select_color` and `text_color` (`#RRGGBB`), `per_page` (names a page,
  2 to 24, default 12; nine in three columns is three rows) and `columns`
  (1 to 3, default 2; the list is kept in the title-safe area; the rows and the label size follow, smaller from 10
  rows on so names with "l" and "y" stay apart, and a column holds at most
  11 names; a list is up to 50 pages, `program-2` to `program-50`, so 99
  names fit even at 2 a page), `heading` (the pages' heading, 1 to 60
  characters, Japanese too; default the disc's label) and `heading_size`
  (2 to 48, default 36); in the app, **The menu's look** in the dialog,
  which shows page 1 of the menu with the names as they are typed. A
  colour given again wins over the one the page had; a colour a page took
  from the disc's `theme` is recorded on it (`theme_colors`), so a theme
  changed later (in the app's disc settings, by a project template, or
  when the list is written again) reaches it, and a page written before
  1.6.8 takes the theme where it still has the built-in colours; a colour
  set by hand stays; a heading changed on
  the first page (in the menu editor, or by `heading` before) stays when
  the list is written again without `heading`.
  `--no-menu` (MCP `no_menu`; in the app *No menu of names*, ticked at
  first on a title with a chapter menu, `auto_chapter_menu`, and no list's
  menu yet) writes the chapters and their names only: no menu of names is
  made or changed, and the disc's first play and the title's end action
  stay as they are, for a top menu of one's own and the chapter menu made
  from the chapters' names. A menu of names written before is left as it
  is, and a `note:` says its buttons now play the new acts by number.
* `--json` (before or after the command) switches to **JSON Lines** on stdout
  for GUIs and scripts: `step`, `progress` (`fraction` 0–1; a burn's also
  `detail`: `speed`, `written`, `total`, `ring_buffer`, `unit_buffer`,
  `rate` in bytes/s, what is known), `log`, and a final
  `result` or `error` object. Exit codes: 0 ok, 1 error, 2 invalid project,
  3 missing tools, 4 an external tool failed.

## From an AI assistant (MCP)

`oncemore mcp` lets an AI assistant author discs for you: it serves
oncemore's operations as [Model Context Protocol](https://modelcontextprotocol.io)
tools over stdio, so you can ask in plain words ("make a DVD of these three
videos with a chapter menu, white text on black") and the assistant creates
the project, brings the videos in, writes the menus, checks the disc, shows
you the menu as a picture, presses the remote on it and builds the image.

Claude Code:

```
claude mcp add --scope user oncemore -- oncemore mcp
```

Claude Desktop (`claude_desktop_config.json`), or any MCP client:

```json
{"mcpServers": {"oncemore": {"command": "oncemore", "args": ["mcp"]}}}
```

Tools: `project_format` (the JSON Schema), `create_project` (`preset` too), `read_project`,
`write_project`, `edit_project` (a JSON Merge Patch), `import_media`,
`validate`, `preview_menu` (a PNG), `simulate`, `chapters_from_names` (as
`oncemore chapters`), `import_psd`, `convert_chapter_menu` (as `oncemore
convert-chapter-menu`), `project_templates` and
`import_from_template` (as `oncemore template list` / `import`), `build` with
`build_status` (in the background: a DVD or Blu-ray image or folder, in 2.0 also
`avchd` and `uhd`, in
`<project>/output`), `try_disc` (a finished disc tried, with its report; 2.0),
`doctor`. A project that would be invalid is never
written; the issues go back to the assistant to correct. Only folders inside
your home folder are touched (`--root DIR`, repeatable, to allow others or
narrow it). Nothing leaves your computer except through the assistant you
connected. Both protocol eras are spoken: revision 2026-07-28 and the earlier
ones that open with `initialize`.

**Where is the ISO my AI assistant built?**

Look in the output folder inside the project. When MCP build_status reports completion, the same reply includes the ISO path under result.iso on success or the reason under error on failure.

The repository's root [`SKILL.md`](SKILL.md) is the same as a skill: when to
use oncemore, every command and MCP tool with its options, the exit codes,
what needs macOS (the app, `hdiutil`, burning) and what to be careful with.
An assistant that loads skills (or the AI Video Production OS marketplace)
reads it; `tests/test_skill.py` keeps it to commands, options and tools that
exist.

### With ffmpeg-skill: getting the videos ready first

oncemore makes the disc from the videos it is given; it does not edit them.
For an assistant that should also prepare the footage, add
[ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) (local FFmpeg, no
cloud, no API keys) next to it:

```
npx ffmpeg-skill        # Claude Code; --cursor, --codex or --all for the others
```

Then one request can cover both, e.g. "trim the start of these phone videos,
even out their loudness and make a DVD with a chapter menu": ffmpeg-skill
cuts (`cut.py`, `silence.py`), turns HDR phone video into SDR
(`color.py --to-sdr`), evens out loudness (`loudness.py`, EBU R128) and makes
subtitle files (`caption.py`); oncemore takes the results, adds the menus and
builds the disc. Leave the final encode to oncemore: it encodes to what the
DVD and Blu-ray rules allow. The two never call each other: the assistant
uses both, and oncemore stays standard-library only and offline (but for
*Check for Updates*: when asked, or at start if turned on).

## Project file

`project.oncemore.json` is the only input. JSON Schema:
[schema/project.schema.json](schema/project.schema.json). Paths are relative to
the project file. Example: [examples/basic/project.oncemore.json](examples/basic/project.oncemore.json).

```jsonc
{
  "version": 1,
  "disc": {
    "label": "SAMPLE_DISC",      // volume label; normalised to A-Z 0-9 _ (max 32); in other letters
                                 // ("さくら幼稚園 発表会") it is also the name a computer shows
    "standard": "NTSC",          // NTSC (720x480, 29.97) | PAL (720x576, 25)
    "aspect": "16:9",            // 4:3 | 16:9
    "target": "DVD5",            // DVD5 (4.37 GiB) | DVD9 (7.95 GiB)
    "first_play": "menu:main",   // menu:<id> | title:<id> | playall | playlist:<id>; default: first menu
    "font": null,                // font file for menu text; null = auto
    "video_bitrate": "auto"      // "auto" = fit the disc, or e.g. "6M"
  },
  "titles": [
    {
      "id": "t1",
      "name": "Sample Title A",                     // used as chapter-menu heading
      "source": "media/sample_a.mp4",
      "chapters": ["00:00:00", "00:00:08", 16],     // "HH:MM:SS[.ms]", "MM:SS" or seconds
      "audio": { "codec": "ac3", "bitrate": "192k" },// ac3 | lpcm (48 kHz, 16 or 24-bit) | dts (copied); "channels": 6 = 5.1
      "end_action": "menu:main",                    // menu:<id> | title:<id> | stop
      "auto_chapter_menu": { "id": "chapters", "back": "menu:main" }  // or true
    }
  ],
  "menus": [
    {
      "id": "main",
      "background": "media/menu_bg.png",   // still image; null = background_color
      "audio": null,                       // optional looping music
      "texts": [{ "text": "SAMPLE DISC", "x": 120, "y": 90, "size": 56 }],
      "buttons": [
        { "id": "play", "label": "PLAY ALL", "x": 120, "y": 220, "action": "playall" },
        { "id": "ch",   "label": "CHAPTERS", "x": 120, "y": 280, "action": "menu:chapters" }
      ],
      "highlight_color": "#FFD400",
      "select_color": "#FF5A00"
    }
  ]
}
```

### Reference

**disc**

| Key | Type / values | Default |
|---|---|---|
| `label` | string → A–Z 0–9 `_`, ≤ 32 chars (an accented letter becomes its plain letter: `Café` → `CAFE`); a computer shows Japanese and other letters as written (≤ 32 chars; a full-width space becomes a space; an emoji is left out and the rest kept, with a warning: `発表会 🎂` → `発表会`; §361). The web version's page title is the label as written | required |
| `standard` | `NTSC` \| `PAL` | required |
| `aspect` | `4:3` \| `16:9` | required |
| `format` | `dvd` \| `bluray`: the authoring mode, what a build, an image and a check make when `--format` (or the app's Build panel) does not say | `dvd` |
| `target` | `DVD5` \| `DVD9` | `DVD5` |
| `layer_break` | DVD9: where the second layer starts: `auto` \| `<title id>:<chapter>` | `auto` (the first chapter past the middle) |
| `first_play` | `menu:<id>` \| `title:<id>` \| `playall` \| `playlist:<id>`. A title or playlist played first (an opening video) whose `end_action` is `stop` leaves the disc stopped after it; on a disc with menus give it `"end_action": "menu:<id>"` to show the menu next (the check warns, and the app says so when *Play first when the disc starts* is chosen) | first menu, else first title |
| `title_key` | what the remote's Title / Top Menu key opens: `menu:<id>` \| `title:<id>` \| `playall` \| `playlist:<id>` | the menu the disc starts with |
| `theme` | `{highlight_color, highlight_text_color, select_color, text_color, background_color, font_size, menu_duration, highlight_width, highlight_glow, normal_width, highlight_style}`: what every menu (the generated chapter menus and a new menu of names too) and a title's buttons take when they say nothing; a menu's own setting, then an element's, wins. `font_size` is for the menus you make (generated menus keep their sizes); `menu_duration` (1 s or more; at most 1800 s on a DVD) is the loop of a still menu with no music or video; the app's menu editor shows it too; `font_size` is 2 to 576 (under 12 is hard to read on a TV); `highlight_width` (1 to 576 px) is how thick the highlight's frames and underlines are; `highlight_style` (`underline`, `shape` or `frame`) is the highlight of a button that chooses none (a picture button never gets an underline: it gets a frame) | none (the built-in colours, 32, 5 s, 3 px, underline for text and frame for a picture) |
| `output_folder` | where the app's Build writes the disc image, the disc folder, the web version and MP4 files: a folder in the project or a full path (the command line writes where `-o` says). A folder in the project is not listed as its media and *Save as* does not copy it | `output` |
| `burn_speed` | how fast the app burns a disc: `"max"` or a whole number from 1 (times the disc's base speed; `hdiutil burn -speed`, `growisofs -speed=N`; a writer goes no faster than it can, so there is no highest: §315). A lower speed is often more reliable on cheap blanks | the writer chooses |
| `thumbnail_offset` | seconds after a chapter's start that its thumbnail is grabbed, 0 or more (never later than half way through the chapter): chapter menus and thumbnails that follow a chapter; `auto_chapter_menu.thumbnail_offset` sets it for one title | `1` |
| `audio` | `{codec, loudness}`: the titles' sound where a title's own `audio` leaves it out: `codec` `ac3` or `lpcm`, `loudness` -70 to -5 LUFS (as a title's). Sound copied as it is (passthrough, DTS) takes neither; a 5.1 title, or one with an AC-3 bitrate of its own, stays AC-3; a title's `audio.loudness: null` keeps its sound as recorded. A title without sound is not warned about the loudness it takes from here (§377). In the app: Disc settings, *Titles' sound* and *Titles' loudness*; a title's codec and loudness then offer *The disc's* | none (AC-3, as recorded) |
| `chapter_menu` | the look of every chapter menu the titles make (`auto_chapter_menu`'s keys) where a title's own says nothing; `id`, `title`, `back`, `return_to` and `thumbnail_offset` are a title's own and refused here. A problem with a value given here (a picture not found, a layout that does not fit) is said once, as `disc.chapter_menu.<key>`, not under every title (§376). In the app: *Use for every title* in a title's chapter-menu settings moves its look here, over the disc's own (the disc's other settings stay), and the empty fields show the disc's values; with no look of its own the button is greyed (§383) | none |
| `subtitles_off` | `true`: the disc starts with subtitles off instead of leaving it to the player's language setting (a subtitle track marked `default` still wins); set once at first play | `false` |
| `font` | path or `null` | auto: Hiragino (macOS) → Noto Sans CJK → DejaVu Sans |
| `video_bitrate` | `"auto"` or bitrate (`"6M"`, `5500000`), 1–8 Mbit/s; the app's menu offers 1 to 8 Mbit/s (a long show, such as 3 hours on a DVD-5, needs about 3M or less) | `auto` |
| `rom_files` | files / folders put next to VIDEO_TS (DVD-ROM content for computers; *File > DVD-ROM content…* ticks them in a list, from any folder, and names one that is not there: §515) | none |
| `bluray.target` | `BD25` \| `BD50`: the disc size when the project is built as a Blu-ray | `BD25` |
| `bluray.video` | `1080` \| `720`: the Blu-ray's picture. `1080`: 1920×1080 (1080i at 25 / 29.97, the fields of an interlaced, 50p or 59.94p source kept; film at 1080p 23.976). `720`: 1280×720 progressive at 50 / 59.94 (twice the disc's rate, so 50p / 60p motion is kept; film at 720p 23.976) | `1080` |
| `bluray.quality` | 1–51: the Blu-ray titles' quality (x264 CRF; lower is better and bigger; 0 is lossless, which the High profile of Blu-ray video does not take; under about 16 the titles grow a lot for little to see, over about 28 the picture shows blocks, and the app says so under the field: §315). The disc's size still caps the rate, so a long show may get less than it asks for; a fast build uses 24; menus keep 19 | `19` |
| `bluray.end_black` | whole seconds from 0: black after each title that goes on to a menu or stops. A set-top player was seen to leave a show of 8 Mbit/s 17 s before its end, probably because it goes on when it has read the title to its end and drops what it has not shown yet; with the black there, it is the black that is dropped. It is nearly as much data as a Blu-ray lets pass, about 5 MB a second, once for all the titles alike. `0`: none (§488) | `8` |
| `bluray.fit` | `disc`: a long disc is used whole. The busiest scenes get up to 40 Mbit/s, and when the titles do not all fit they are encoded a second time, each to the same part of what it took (up to about twice the time). A disc that all fits on is made in one pass. `peak`: one pass, with one ceiling for every scene so that the disc cannot run over. The app writes `disc` in new Blu-ray projects. Not for AVCHD, 4K or a fast build (2.0, DECISIONS §501) | `peak` |
| `bluray.hardware_encoder` | `true`: the titles' picture is encoded by the Mac's hardware encoder (ffmpeg's `h264_videotoolbox`, when the ffmpeg in use has it: `ffmpeg -encoders`; the Mac app's has it from 2.0 on), which is faster. It has none of x264's Blu-ray settings, so oncemore asks it for High profile level 4.1, a key frame at least every second and at each chapter, no B-frames, an average of 3/4 of the peak rate with the peak as its limit (not `quality`), and reads each title back: one that is not Blu-ray video (profile, level, frame, key frames, rate) stops the build, and fewer than x264's 4 slices a picture is a warning. Only progressive pictures use it (1080p 23.976 film, 720p); a 1080i title, a copied picture and an ffmpeg without it use x264, with a warning. Menus always use x264 | `false` |
| `web.height` | `480` \| `720` \| `1080`: the web version's titles, in lines (the width follows the aspect). `1080` only from a source of 1080 lines or more; a smaller one gets 720 | `720` |
| `web.quality` | 1–51: the web version's quality (x264 CRF; lower is better and bigger; as `bluray.quality`, §315); a fast build uses 26 | `21` |
| `web.audio_bitrate` | 64k–320k: the web version's AAC sound | `160k` |
| `subtitle_style` | `{size, color, outline, outline_width, margin, font, line_spacing, align}` for all subtitles. `font`: a font file of their own (it must have every character of the cues). `size` 2 to 576 px (at 1 no pixel is drawn; under about 20 is hard to read on a TV), `outline_width` 0 to 576, `margin` 0 to less than the frame's height (479 NTSC, 575 PAL; more would put the lines off the picture and is refused). `line_spacing`: from one line to the next, in font sizes (0.01 or more; under 1 the lines overlap; §314); the last line stays at the same place whatever the spacing, and the lines above it move up. A cue that does not fit on the picture at its size is drawn smaller, and `validate` says which. `align`: `center`, `left` or `right` (left and right `margin` pixels from the edge) | 30 px (PAL 36), white, black outline 3 px, 36 px (PAL 43) from the bottom, the disc font, 1.25, `center` |

**titles[]** (1–99; on a Blu-ray 1–999, §358)

| Key | Type / values | Default |
|---|---|---|
| `id` | `[A-Za-z0-9_-]{1,100}` (100 at most: two ids and a suffix name a working file, which a file system keeps under 255 bytes; §310) | required |
| `name` | string | the id |
| `source` | any video ffmpeg reads, an MPEG-2 elementary stream (`.m2v`) too (its sound from `audio_tracks`) | required to build (or `slideshow` / `clips`); a title with none is an empty slot of a project template, which validation names |
| `slideshow` | a title made from pictures (below) | none |
| `clips` | a title made of parts of several videos (below) | none |
| `in` / `out` | the part of `source` the title keeps (seconds or `HH:MM:SS(.mmm)`), below | the whole file |
| `angles` | more views of the same scene: video files the viewer switches between with the remote's Angle key, the `source` being angle 1; each at least as long as the source, encoded with the title's settings, chapters and sound (its subtitles too). A DVD title takes up to 8 (9 angles with the source, the DVD format's limit) and changes angle without a break; a Blu-ray title takes up to 254 (255 with the source) and changes angle with a short break, and cannot also have a pop-up menu (`remote_menu`). An AVCHD card leaves them out; the web version plays each as an MP4 of its own | `[]` |
| `buttons` | buttons over the title's picture (DVD only; not with `subtitles`): `[{id, start, end, x, y, width, height, action}]`, each an area of the picture (the disc's pixels) the viewer selects with the arrow keys and presses with Enter from `start` to `end` (seconds; no `end`: to the title's end). The video shows what they look like; the disc lights the area when selected and pressed, and the subtitles chosen stay chosen for the next title (§566). `action` as a menu button's, but `resume` and `page:` (a link leaves the title as its end action would; `audio:` / `subtitle:` switch and the title plays on). The times they change are at least 1 s apart, and from chapters | `[]` |
| `button_colors` | `{highlight, select}` of the buttons over the title | `#FFD400`, `#FF5A00` |
| `chapters` | list of times, or `{time, name, poster}` objects (`name` labels the chapter-menu button, `poster` is the time of its thumbnail); `0` is added if missing. Up to 99 on a DVD (and an AVCHD card), 999 on a Blu-ray (§358). An object with a wrong key is told which key it misses (`time`) | `[0]` |
| `audio.codec` | `ac3` \| `lpcm` \| `dts` (DTS copied from the sources, never encoded; 5.1 or more unless `channels` says 2. A Blu-ray keeps DTS-HD (Master Audio or High Resolution, 48, 96 or 192 kHz, 7.1 too) whole, the picture leaving room for its peaks; a DVD takes the 48 kHz DTS core, up to 1536k) | `ac3` |
| `audio.bitrate` | AC-3 only, 64k–448k | `192k` (`448k` for 5.1) |
| `audio.lpcm_bits` | LPCM only: `auto` \| `16` \| `24`, the bits a sample is written with (48 kHz stereo). `auto` keeps a 20- or 24-bit source (PCM, FLAC) at 24 bits on a Blu-ray or a DVD, and gives 16 bits, with a warning, when 24-bit sound would keep the titles from fitting, or on a DVD would leave the picture less than 1 of the 9.8 Mbit/s (four or more tracks; `24` is then an error); other sources get 16. A stereo track is 2.304 Mbit/s at 24 bits, 1.536 at 16, and a DVD's picture gets what the sound leaves. ffmpeg writes LPCM at 16 or 24 bits, so a 20-bit source is kept whole at 24 | `auto` |
| `audio.dither` | LPCM only: how sound is brought to fewer bits when it is (a deeper source, or sound oncemore changes: another rate or channels, a level, a fade between clips): `triangular` (TPDF), `triangular_hp` (triangular, high-passed), `shibata` (noise shaped away from where hearing is keenest) or `none` (rounded to the nearest step). It is never cut off: 1.6.11 dropped a 24-bit source's low 8 bits. A 16-bit stereo 48 kHz source left as it is has nothing to reduce and is written exactly, with the commands it had before | `triangular` |
| `audio.passthrough` | copy 48 kHz AC-3 from the sources unchanged (channels must match); turning it on in the app clears `delay_ms`, `gain_db` and `loudness`, which copied sound cannot have | `false` |
| `audio.delay_ms` | the sound moved against the picture, any whole number of ms (by the title's length or more the title has no sound, and the check says so: §316), for a recording whose sound is out of sync: positive plays it later, negative earlier. The picture, chapters and subtitles keep their times; DVD, Blu-ray, the web version and MP4. Not with copied sound (`passthrough`, DTS) | `0` |
| `audio.loudness` | bring the sound to this loudness, -70 to -5 LUFS (what `loudnorm` takes; EBU R128; in the app the list, or any value in the field beside it: §316): ffmpeg's `loudnorm` measures the title first, then corrects it with what it measured (linearly when it can, true peak at most -1.5 dBTP), and a limiter keeps the peaks under -1 dBFS (see `gain_db`). -23 for a disc, -16 for the web. Not with copied sound | as recorded In the app, *Measure how loud it is* says how loud the title is now, and *Timeline > Compare how loud the titles are…* lists them all and evens them out. |
| `audio.gain_db` | raise (or lower) the sound, -144 to 144 dB (the range of 24-bit sound; past ±20 is rarely wanted: §316), after `loudness` when both are set. When oncemore raises the level (`loudness`, or a positive `gain_db`), a limiter at the end (ffmpeg's `alimiter`, its delay taken back, so the sound stays in step) holds the peaks at -2 dBFS (-2.5 for the AAC of the web version and MP4), so what is decoded stays under -1 dBFS; a lower level alone is encoded as before. A gain over 1.5 dB after `loudness` would take the peaks past full scale: the check says the limiter will hold them (raise `loudness` instead for a louder title without that). A sound setting on a title with no sound is warned about. Not with copied sound | `0` |
| `video_bitrate` | this title's own video bitrate (1–8 Mbit/s; the app offers 1 to 8); the other titles share the rest | shared |
| `web_quality` | 1–51: this title's own quality in the web version and an MP4 (x264 CRF); the app's *Transcode settings* has it | `disc.web.quality` |
| `scan` | `auto` \| `progressive` \| `interlaced` \| `pulldown` (NTSC film) \| `ivtc` (NTSC: film already telecined to 29.97i — its film frames are recovered and stored with soft pulldown): how the picture is stored, see Known limitations | `auto` |
| `picture` | a still shown for the whole title when its `source` is a sound file (music); without it the screen is black | none |
| `fit` | `fit` \| `fill`: a picture of another shape than the title (a 4:3 recording on a 16:9 disc, a phone's video). `fit` shows all of it with bars around; `fill` scales it up to fill the frame and crops the edges. DVD, Blu-ray, the web version and the menu thumbnails of the title; still pictures among its `clips` follow it unless they have their own `fit`. Not for a slideshow (it has its own) | `fit` |
| `background_color` | `#RRGGBB`: the colour of the bars of `fit` | black |
| `adjust`, `rotate`, `flip` | the title's own picture (2.0): `adjust` `{crop: {x, y, w, h}, brightness, contrast, saturation, warmth, tint}` (`crop` in fractions of the recording's picture; `warmth` and `tint` -1 to 1), `rotate` 90 \| 180 \| 270, `flip` `horizontal` \| `vertical` \| `both` \| `none`. A clip of `clips` can have its own over the title's | none |
| `angle_looks[]` | an angle's own picture (2.0): `{adjust, rotate, flip}` for each of `angles`, the first being angle 2's; what one leaves out is the title's | none |
| `overlays[]` | text and pictures over the title (2.0), the last in front: `{text or file, x, y, start, end, fade_in, fade_out, opacity, rotate, flip, hidden}` with the keys of a menu's text (`size`, `color`, `font`, `outline`, …) or, for a picture, `w`, `h`, `adjust`. Places are on the menus' grid (720 × 480 or 576), times the title's. The title is encoded for it | none |
| `tone_map` | a phone's HDR recording (HLG or PQ, BT.2020) is tone-mapped to SDR BT.709 for the DVD, the Blu-ray, the web version and the thumbnails, so it does not look washed out (ffmpeg's `zscale`, from zimg, which the Mac app's ffmpeg has from 2.0 on; an ffmpeg without it only converts the colours, with a warning). `false`: converted as any other picture. Other video is not touched | `true` |
| `transcode` | `false`: the source already is DVD video (MPEG-2 at the disc's frame size and rate or NTSC 23.976 film, the disc's aspect, at most 9.8 Mbit/s) and its picture goes on the disc as it is; the sound is still made to the title's settings, chapters start at key frames of the source (GOP starts), not exactly at their times. On a Blu-ray the same setting copies an H.264 picture that already is Blu-ray video (High or Main profile up to level 4.1, 4:2:0, 1920x1080 square pixels or 1440x1080 with 4:3 pixels as AVCHD cameras record, 23.976 progressive or 25 / 29.97 as 1080i: coded for fields, or whole frames, whose headers then say 1080i while the picture's data stays as it is; on a `720` disc 1280x720 at 50 / 59.94, a key frame at least every second, at most 40 Mbit/s); any other picture is encoded with a warning saying why. `"auto"` (2.0, DECISIONS §502): the picture goes on as it is when that loses nothing (the file is right for the disc, no setting of the title changes the picture, and there is room), and is encoded otherwise; the app writes it for new titles and says which it is | `true` |
| `audio.channels` | `2` (stereo, sources are down-mixed) \| `6` (5.1; with DTS, 5.1 or more). Left out, a surround source is warned about as it is mixed to stereo (§363) | `2` |
| `end_action` | `menu:<id>` \| `title:<id>` \| `chapter:<title id>:<n>` \| `playlist:<id>` \| `playall` \| `lastmenu` (back to the menu shown last) \| `stop` | first-play menu, else `stop` |
| `remote_menu` | menu the remote's Menu key opens during this title | first menu |
| `prohibit` | remote keys that do nothing during this title (user operations), e.g. a notice that cannot be skipped: `["next", "fast_forward", "menu"]`; any of `next` `prev` (chapter skip), `fast_forward` `rewind`, `pause`, `stop`, `search` (number keys: title, chapter and time search), `menu` (Menu / Pop-up key), `title` (Title / Top Menu key), `audio`, `subtitle` | none |
| `aspect` | `4:3` \| `16:9` for this title | `disc.aspect` |
| `audio.lang` | ISO 639-1 code of the (single) audio track | none |
| `audio_tracks` | 1–8 `{source?, stream?, lang?, default?}` on a DVD (and an AVCHD card), 1–32 on a Blu-ray (§252): several audio streams (below); `default: true` (one per title): the disc starts with that track, set once at first play so a viewer's later choice stays | one track from `source` |
| `subtitles` | up to 32 `{file, lang?, default?, forced?, style?}` subtitle files: SubRip, WebVTT, ASS/SSA or a text script (below). `style`: this track's own `{size, margin, outline_width, line_spacing, align}` over `disc.subtitle_style`, in the same ranges (its colours stay the track's `color` and the disc's outline); the app's *Look* row under each track | none |
| `captions` | closed captions (line 21, CEA-608) on an NTSC DVD: an `.scc` caption file used as it is, or a subtitle file sent as pop-on captions; or `{file, offset}` (below) | none |
| `auto_chapter_menu` | `true` or object (below) | off |

`auto_chapter_menu` object: `id` (default `chapters_<title id>`; extra pages get
`_2`, `_3`…; such an id can be longer than an id's 100 characters, up to 113,
and a link names it as it is), `title` (heading), `back` (action of the BACK button, default:
the first-play menu), `label_format` (default `"Chapter {n}"`; `{n}` the
number, as it is or with a format spec such as `{n:02d}`; `{n.x}`, `{n[0]}`, a spec
that does not suit a number and a width over 1920 are problems, §399), `back_label`,
`prev_label`, `next_label`, `background`, `background_color`, `text_color`,
`highlight_color`, `select_color`, `normal_color`, `audio`, `duration`, `thumbnail_offset`, `background_video` (a
motion chapter menu), `animated_thumbnails` (with a motion background, the
thumbnails play their chapter), `still` and `return_to` (as a menu's, below;
off unless given). `chapters_per_page` (1 to 12, default 6; the grid
follows: 1 to 3 in a row, 4 as 2 x 2, up to 4 x 3 for 10 to 12), `label_size`
(2 or more, default 22; under 12 is hard to read on a TV at 720 x 480, the
app says so; at 1 the letters draw no pixel and the build stops), `nav_size` (BACK/PREV/NEXT, 2 or more, default 26),
`heading_size` (2 or more, default 32) and `margin` (left and right, 0 or more,
default 84); a combination that leaves the pictures too small is an error,
and that is their only ceiling (§310). `page_format` and the chapters' names
take any length; what does not fit is cut with ....
The generated menu keeps its heading, pictures, labels and buttons in the
title-safe area (10 % in from each edge), where every TV shows them; a
smaller `margin` you set is kept, with a warning. From 7 chapters a page the
labels are 20 (unless `label_size` says), and when a name is too wide for
one line it takes two lines, as long as the pictures keep three quarters of
their height; when two lines still cut a name, the labels are a size smaller
(unless `label_size` says). The gaps hold with any menu font: the rows are
spaced by the font's own line height. `label_frame` sets the frame round
each label that shows the selected chapter (and every chapter, in
`normal_color`): `even` makes every label frame on a page as high as the
tallest, at the same place under each picture; `fit` fits each frame to
its own letters, as before 1.6.14; `none` draws no frame round the label
or the picture, and the selected label's letters change colour instead.
Left out, it is `even` when the labels take two lines and `fit` when not
(in the app *How the selected chapter is shown*, *Frames (automatic)*).
`labels: false` leaves the labels out (in the app, untick *Labels under the
pictures*): the pictures grow into the room the labels took, and the frame
round the selected picture shows the selection. `label_size`,
`label_format`, `label_align` and `label_frame` are then not used; with
`label_frame: "none"` the picture's frame is drawn all the same, with a
warning, as nothing else would show which chapter is selected (§389).
`selection: "line"` shows the selected chapter with a line under its
picture instead of any frame: as wide as the picture, 2 lines under it and
4 high (on the 480-line grid; 9 on a Blu-ray's 1080), in the highlight
colour, with labels or without; `label_frame` is then not used. It is drawn
as a button's drawn highlight, so it is the same on the DVD, the Blu-ray
and the web version, and a converted menu keeps it as `highlight_area`.
`selection` left out (or `"frame"`) is the frames as before, and such menus
are built as before. In the app all of this is one setting, *How the
selected chapter is shown*: *Frames (automatic)*, two kinds of frames,
*The label changes colour, no frame* and *A line under the picture, no
frame*; with labels off, *A frame round the picture* or the line, and the
choices for labels say "(needs labels)" (§393).
Like the other look keys it can be given in `disc.chapter_menu`.
PREV/NEXT buttons appear when there are more chapters than a page holds.
A chapter's name too wide for its picture is cut short with "..."; names on
one page that would be cut to the same label are cut in the middle instead,
so their ends tell them apart ("第12回 さ...ひよこ組"). A name that starts
right to left (Hebrew, Arabic) has the "..." before it, which shows on its
left, where it is cut. Names are one line: a line break or tab in a title's
or chapter's name, a button's label or the heading is a space, and spaces at
their ends are left out (a menu's texts keep their lines: they are
paragraphs). A chapter named with spaces only has no name ("Chapter 1",
and the MP4's chapter title is the default too).
`heading_align` and `label_align` (`left`, the default, or `center`: the
heading between the margins, each label under the middle of its picture),
`page_format` (put after the heading on a title with more than one page:
`{p}` is the page, `{pages}` how many, no other `{...}`; default
`"  ({p}/{pages})"`) and `thumbnail_mask` (`rectangle`, `rounded` or
`ellipse`, as a button's `thumbnail.mask`). In the app, the title's
Properties > Chapter menu has every one of these, the thumbnail offset and
the menu's length too; the colour of the words (`text_color`) is under the background colour (§513).

`pages` gives one page something of its own, over the settings above: a list
in the pages' order, `null` for a page with nothing of its own, else an object
with any of `title`, `background`, `background_color`, `background_video`,
`audio`, `duration`, `highlight_color`, `select_color`, `normal_color` and
`text_color` (`null` for no background, video or music). A page with a picture
of its own does not take the menu's video. An ordinary menu with `pages` has
the same as `page_looks` (`background`, `background_color`,
`background_video`, `audio`). DECISIONS §471.

**Converting a chapter menu to ordinary menus.** The settings above apply
to every page and every chapter at once. To move one button, change one
label or give one page its own background, *Convert to ordinary menus…* at
the end of the title's Chapter menu settings (or `oncemore
convert-chapter-menu <project> --title ID`) writes the generated menu into
`menus[]`, one menu a page, laid out by the same code, so it looks as it
did: the heading and page number as a text, each chapter a button with its
`thumbnail` (still taken from the chapter when the disc is built) and its
label, BACK, PREV and NEXT with their links, the colours, length,
background and music. The pages keep their ids (`chapters`, `chapters_2`
…), so every link to them still goes there; the title's
`auto_chapter_menu` is taken away. They are menus of their own from then
on: renaming the title later leaves their ids and the links to them as
they are. A page whose id would have more than 100 characters (a menu
named after a long title id) cannot be a menu of its own:
shorten the title's ID first (§386). The app asks first, since the menus
then no longer follow the chapters: a chapter added or removed later is
not on them. One Undo takes it back (§368). A chapter menu with `labels:
false` becomes picture buttons with no `label`: such a button lights up
with the frame round its picture (§389).

**menus[]** (≤ 99)

| Key | Type / values | Default |
|---|---|---|
| `id` | identifier: 1 to 100 letters, digits, `_` and `-` (every id in a project; two ids and a suffix name a working file, which a file system keeps under 255 bytes) | required |
| `background` | still image or `null` | `null` |
| `background_color` | `#RRGGBB` | `#000000` |
| `background_video` | video file for a **motion menu** (overrides `background`) | `null` |
| `background_adjust` | `{crop: {x, y, w, h}, brightness, contrast, saturation}` made to the background picture or video before it is fitted to the menu: `crop` a part of it (fractions of its width and height from its top-left corner), `brightness` -1 to 1 (0: as it is), `contrast` -1000 to 1000 (ffmpeg's `eq`; 1: as it is; under 0 a negative picture, over about 3 harsh: §317) and `saturation` 0 to 3 (1: as it is; 0 is grey). In the app: the menu's Properties > Adjust | none |
| `audio` | music file or `null` | the background video's sound, else silence |
| `duration` | loop length, seconds (1 or more, fractions too; on a DVD at most 1800, refused by the check above it; a Blu-ray's menus have no longest, nor the length taken from their music or video: §317). On a DVD every menu and link transition goes in one file under 1 GiB: a still menu of 30 minutes is about 200 MB, but motion menus fill it in about 22 minutes all together, which `validate` and *Check project* say before the build (the build checks it again once the menus are encoded). On a Blu-ray a still menu is a clip of one second whose picture is held, and the size estimate counts it so (§377) | video / music length (≤ 1800 on a DVD), else 5 |
| `loop` | `"forever"` or how many times it plays before `end_action` | `forever` |
| `loop_point` | repeats start here (time); the part before plays once as an intro (the app keeps it at 0 or more) | `0` |
| `fade_in` | seconds the menu fades in from black (picture and sound), ending at least 0.5 s before the end of the menu (the check says when not: §317); played once, repeats start after it | `0` |
| `fade_out` | seconds the menu fades out to black and silence at the end of its length (as long as the menu lets it: §317); it starts at the loop point or later, and plays at the end of every repeat | `0` |
| `buttons_at_loop` | the buttons appear (and work) only from the loop point (or the end of the fade-in) on, so the intro plays out | `false` |
| `end_action` | after the last loop: `menu:` \| `title:` \| `chapter:` \| `playall` \| `stop` | `stop` |
| `default_button` | button id highlighted when the menu opens | the first |
| `remember_button` | coming back highlights the button used last (menus 1–7) | `true` |
| `button_offset` | added to the buttons' numbers (their order, 1, 2, …) for the remote's number keys: with 10 the first button is 11 (Properties > Number renumbers a button). The last button's number is 99 at most (a remote's number keys), so the offset is at most 99 less the buttons on the fullest page; the check says so | `0` |
| `still` | The menu plays once and then holds its last picture, its buttons working, until the viewer acts, instead of looping; with a `loop` count it holds for the menu's length each play (on a DVD at most 254 s), then `end_action`. A menu with `background_video`, `audio`, `fade_in` or `animate` plays through first and stops on its last frame (§219); one with nothing that moves or sounds gets a one-second clip, held at once (§213). Not with `loop_point`, `buttons_at_loop` or `fade_out` (it would hold a black picture; the app greys those fields while it is ticked, §333). DVD, Blu-ray and the web version (§221); a Blu-ray holds a menu with nothing that moves whether it says so or not | `false` |
| `return_to` | DVD: the menu (id) the remote's Return key goes to from this menu, such as the top menu from a chapter menu; on a menu with pages, from every page; `oncemore simulate` presses it with the key `return`. A Blu-ray build leaves it out with a warning saying to give the menu a back button instead: a Blu-ray's Return key cannot be given a menu | none: Return does nothing |
| `prohibit` | remote keys that do nothing while the menu shows (as for titles) | none |
| `even_frames` | the label frames of the buttons with a `thumbnail` as high as the page's tallest label, at the same place under each picture, as a chapter menu draws them (a converted chapter menu keeps them; such a button's label may then have two lines; §368) | `false` |
| `popup_shows` | Blu-ray: what the menu shows as a title's pop-up menu (`remote_menu`) over the picture: `buttons`, or `all`, its texts, pictures and shapes outside the buttons too (never its background); they come as parts of the pop-up the arrow keys pass over (§248). In the app: the menu's Properties > As a pop-up menu | `buttons` |
| `font_size`, `text_color` | defaults for texts/buttons | `32`, `#FFFFFF` |
| `highlight_color`, `select_color` | button colours when selected / activated; `#RRGGBBAA` for translucent (a DVD has 16 levels of opacity) | `#FFD400`, `#FF5A00` |
| `highlight_glow` | how far a light in the highlight's colour reaches round the selected button's frame, line or letters: 0 (none) to 720 px of the DVD menu, 2.25 times that on a Blu-ray. It stops half way to the next button. A Blu-ray and the web version show it; a DVD, whose highlight has one colour, does not (§600) | the theme's, else `0` |
| `highlight_width` | how thick the highlight's frames and underlines are, 1 to 576 px of the DVD menu (on a Blu-ray they grow with the frame, as the letters do; 1.6.35, §532); a width that makes buttons overlap is an error (a frame round a picture grows over the picture's edge; round a label, outwards) | the theme's, else `3` |
| `highlight_text_color` | the colour of a selected button's text, apart from its frame's `highlight_color` (§581); `null`: none, whatever the theme says | the theme's, else the text lights with the shape of its highlight, in `highlight_color` |
| `normal_width` | how thick the frames and lines of the buttons that are not selected are (with `normal_color`; §581) | the theme's, else `highlight_width` |
| `highlight_style` | the highlight of this menu's buttons that choose none: `underline`, `shape` or `frame` (a picture button gets a frame for `underline`); a button then shows *The menu's* in the app | the theme's, else underline / frame |
| `theme_colors` | on a page of names: the colours (`background_color`, `highlight_color`, `select_color`, `text_color`) it took from the disc's `theme`, written by oncemore; a theme changed later replaces those that are still the same, never one set by hand | none |
| `hidden` (buttons, texts, shapes, images) | switched off in the Layers panel: kept in the project, not on the disc | `false` |
| `rotate`, `flip` (buttons, texts, shapes, images) | degrees turned clockwise about the object's centre, and `horizontal` / `vertical` / `both` to mirror it first (Object > Rotate / Flip, the Rotate tool). A button's label or picture turns with its highlight; its thumbnail stays as it is | `0`, none |
| `guides` | `{horizontal: [y…], vertical: [x…]}` guides for placing objects (View > New Guide; dragged in the editor; read from a Photoshop file's guides). Kept with the menu, never on the disc | none |
| `normal_color` | colour of the buttons' highlight shapes while not selected (the colour set's *Frame colour, not selected*); none when absent | — |
| `texts[]` | `{text, x, y, size?, color?, animate?}` decorative text, plus the text style keys below | `[]` |
| `shapes[]` | `{x, y, w, h, color, filled, border}` rectangles (bars, panels; `#RRGGBBAA` for translucent) drawn under texts and buttons. `border` `{color, width}` is a line along the inside of the edge, `width` pixels thick (2); with `filled: false` it is the line alone (§579) | `[]` |
| `images[]` | `{file, x, y, w, h, opacity, adjust}` pictures that are not buttons (logos, photos; PNG keeps its transparency), drawn over the rectangles and under texts and buttons; `adjust` as `background_adjust`, the cropped part filling `w` × `h`. In the app: Tools > Picture, or right-click an image > Place on the menu | `[]` |
| `animate` (texts, images) | `{start, duration, dx, dy, scale, fade}`: the object **comes in** once, `start` seconds into the menu over `duration` (default 0 and 1): from `dx`, `dy` pixels away, growing from `scale` (pictures, 0.0001–1; `start` and `duration` up to 1800 s, the longest menu; one that starts after the menu ends never comes in) and fading in (`fade`), to where and as it is. The menu becomes a motion menu (DVD, Blu-ray and the web version); set its `loop_point` after the animation to play it once (the project check reminds you). Previews show the objects at rest. Or **key frames**, `{keys: [{t, dx, dy, opacity}, ...]}` (2 to 98: ffmpeg's expressions nest a level a key and stop at 99; times rising, nothing else beside them): at each time `t` (seconds into the menu) the object is `dx`, `dy` pixels from where it is placed, at that `opacity` (0–1, default 1); between two it moves and fades in a straight line, before the first and after the last it stays, so it can come in, wait and go out again (§247). In the app: the text's or picture's Properties > Comes in (and Key frames instead: one a line, time, x away, y away, opacity) | none |
| `buttons[]` | 1–36 buttons | required |

Text style (texts and text buttons): `font` (a font file for this element; it
must contain all its characters), `outline` + `outline_width`, `shadow` +
`shadow_offset`, `bold` and `italic` (the bold or italic face of the font's
family: its file next to the font, or installed), `letter_spacing` (pixels
added between the characters) and `kerning` (`false`: no kerning pairs).
A text's or button's `size` is 2 to 576 (at 1 no pixel is drawn; under 12
is hard to read on a TV), `outline_width` 1 to 150 (drawn 2.25 times as
wide on a Blu-ray; ffmpeg's drawtext crashed at about 430 pixels),
`shadow_offset` 0 (right under the letters) to 720, `shadow_blur` 0 (a hard
edge) to 720 (how soft the shadow is), `glow` `{color, size?, strength?}` (a
light round the letters: `size` 1 to 720, else 16, how far it reaches;
`strength` 0.01 to 1), `gradient` (2 to 5 colours from the top of the letters
to their foot, in place of `color`; §600), `letter_spacing` and a
paragraph's `line_spacing` up to the frame either way (±720, ±576), a box
`width` / `height`, an image button's `width` and a thumbnail's `w` / `h`
from 1 (§310). A menu's `shapes` and `images`, the disc's `rom_files` and
the length of a navigation script have no count of their own.
A button's `highlight_image` is a picture whose opaque pixels
light up when it is selected, instead of the automatic highlight.
A button's `highlight` says how it lights up: `shape` (its own pixels: an image
button's opaque pixels, a text button's letters), `text` (text buttons: the
letters alone, and the button's area goes around them and leaves its thumbnail
out, so that small words can stand side by side under a large picture; §577),
`frame` (a frame around it), `text_frame` (text buttons: a frame around the
letters as large as `frame` draws it, the thumbnail left out as with `text`),
`underline` (text buttons: the letters and a line under them; the default for
them, `frame` for image buttons) or `drawn`: the rectangle or ellipse in
`highlight_area` (`{x, y, w, h, form: "rectangle" | "ellipse", filled}`, on the
720-wide grid), which is then the whole highlight and the button's area.
A text can be a paragraph: its `text` holds several lines (newlines), `align`
lines them up (`left`, `center`, `right`; `x` is the paragraph's left edge)
and `line_spacing` adds pixels between them. With `width` (pixels, on the
720-wide grid) its lines are broken to fit that box: at spaces between words
and between Japanese or Chinese characters, keeping stops, closing brackets,
small kana and the long vowel mark off the start of a line and opening
brackets off its end. `vertical: true` sets it in columns, the first on the
right, its characters one under the other (`x`, `y` is the block's top left);
punctuation and brackets take their vertical forms where the font has them,
and `height` breaks the columns the same way. `underline` and
`strikethrough` draw a line under (beside, when vertical) or through each
line, of a text and of a button's label (whose own underline then lights up in
place of the line `highlight: underline` adds). The line is 8 % of the size
below the letters and a fifteenth of it thick, in the app as on the disc
(1.6.35, DECISIONS §532).
A menu with `pages` (2 or more) shows its buttons, texts, rectangles and
pictures with a `page` on that page only and the rest on every page; the
actions `page:next`, `page:prev` and `page:<n>` turn the pages (next from the
last page goes to the first). Page *n* is a menu of its own, `<id>~<n>`, and
`menu:<id>:<button>` opens the page that holds the button.

**buttons[]**: `id`, `label`, `x`, `y` (top-left of the label), `action`
(`menu:<id>` \| `title:<id>` \| `chapter:<title id>:<n>` \| `playall` \| `audio:<n>` \|
`subtitle:<n>` \| `subtitle:off` \| `angle:<n>` \| `page:next` \| `page:prev` \| `page:<n>` \| `resume` \| `stop`),
`auto_activate` (run as soon as the button is selected), optional `size`, `color`, and `nav`
(`{"up": id, "down": id, "left": id, "right": id}`) to override the automatic
navigation. `audio:<n>` / `subtitle:<n>` (1-based) select a stream and stay on
the menu, so a "setup" menu is just a few of these buttons plus a BACK button.
`angle:<n>` (1–9; DVD and the web version: on a Blu-ray it does nothing, with a
warning, as bdmvkit 0.12.0 has no command that changes angle) picks the angle
the titles play in and stays on the menu: a title with that many angles plays it, one with fewer its first; a
number no title has is said by the check, not refused (§403).
`playall` plays every title in project order and then follows the last title's
`end_action`; a title started on its own (by a title or chapter button) still
ends with its own `end_action`. `resume` continues the title the remote's Menu
or Title key interrupted, where it was left; when there is nothing to resume
(at the start of the disc, or after the title ended) it plays the first title.
Wherever an action can open a menu (buttons, end actions, overrides, first
play, the Title key), `menu:<id>:<button id>` opens it with that button
highlighted instead of its default or remembered one, e.g. a BACK button
that returns to the main menu on the button that led away from it, or a
title that ends on the main menu's next episode.
`override` on a `title:` / `chapter:` button (any end action)
replaces the end action of the title it plays, for that play only: titles
can chain into each other for "play all" while each song button still
returns to the menu. `audio` (1-based) and `subtitle` (1-based, `0` = off)
on a button switch streams along with its action, e.g. a "play with
commentary" button: `{"action": "title:film", "audio": 2, "subtitle": 0}`.
`transition` (a video file) on a button that leads somewhere (a menu, title,
chapter, playlist or play all) is a **link transition**: the video plays
when the button is pressed, then the button does what it says, e.g. the
main menu dissolving into the scene menu (render the dissolve as a short
clip in a video editor). On a DVD it plays as a menu program of its own,
on a Blu-ray as a title of its own; buttons with the same video and link
share one copy.
Without a video, `transition_effect` makes one: this menu's picture goes
into the picture of the menu the button links to (into black before a
title, chapter, playlist or play all) with one of the slideshow's
transitions (`crossfade`, `dissolve`, `fadeblack`, `wipeleft`,
`slideup`, `circleopen` ...), over `transition_duration` seconds (0.2 or more,
default 1; on a DVD at most 1800, as a menu, since it goes in the menus'
file: §317). It is made before the build, from the menus as they are at
rest (a motion menu's first picture), kept in the project's cache, and
then played like a video (§246). In the app: the button's Properties >
Made transition.
`thumbnail` `{x, y, w, h, time, offset, animated, mask, mask_image, border}` on a `title:` /
`chapter:` button draws a frame of what it plays into that rectangle (`time`
seconds into it; without it, `offset` seconds after the chapter's start,
default the disc's `thumbnail_offset`, following the chapter; `animated` plays it in a motion menu). `mask`
cuts it to a shape: `rounded` (corners of 15 % of the shorter side) or
`ellipse`; `mask_image` is a picture whose opaque pixels show it (a frame
shape, a heart), stretched to the rectangle, for a still thumbnail. The rest
shows the menu; the button's highlight is still drawn as the button says
(a drawn ellipse area matches an ellipse). The frame drawn is the disc's whole
picture, so a rectangle whose `h` is `w` × 480 / 720 (576 / 720 on a PAL disc)
is filled by it, and another shape has black beside it; a button may be a
thumbnail alone, with no `label`. `border` `{color, width, gap_x, gap_y}` is a
line round it that is always there, `width` pixels thick (2) on every side,
along its shape; `gap_x` and `gap_y` are how far it stands off the picture (0;
below 0 it is over the picture). It is no highlight and no part of the
button's area (§579).
**Image buttons**: `image` (a picture, transparent PNG works best) replaces the
label (then optional), drawn with its top-left at `x`/`y`; `width` on the
720-wide grid (default: the picture's own width; the height follows its
aspect), and `highlight`: `frame` (default, a frame around it), `shape` (its
opaque pixels in the highlight colour) or `drawn` (a drawn shape, above).

### Menus from your footage

(2.0, the Rust engine.) `oncemore design make` makes the disc's menus from one
of twelve designs, with pictures taken from its videos and the names of its
titles; `--design ID` names one, `--occasion recital` takes the best of those
made for it, `--heading` and `--sub` are the words. In the app: **Menu > Make
menus from a design…**, which shows all twelve filled in.
`oncemore design change --design ID` gives menus another design and keeps
their words, buttons and links; `oncemore design list` names them. What is
made are ordinary menus: every element can be moved, changed or deleted.
The pictures become files in `media/stills/`, the fonts in `media/fonts/`.
Black, blurred and one-coloured scenes are passed over; whose face it is, or
that somebody has just blinked, the search cannot know, so look at the
pictures and choose the scene yourself where it matters. The large view in
the app is the picture the disc will have. The bar over a menu puts pictures
from your videos into one that came from a template, and gives a Blu-ray menu
that opens over the film its background where its words are dark.

In a menu, a shape can fade out to one side (`"fade": {"to": "right", "hold":
0.3}`), a picture can have its edges faded and be blurred (`"adjust":
{"fade": {"left": 0.3}, "blur": 6}`, also in `background_adjust`), and a
generated chapter menu has `font` and `heading_font`.

The fonts of the designs are under the SIL Open Font License 1.1; sources,
licences and checksums are in `oncemore/fonts/`.

### Menus from Photoshop

Design a menu as a layered `.psd` / `.psb` (RGB, 8 or 16 bits) and bring it in
with **Menus → + Add → Import from Photoshop** (or `oncemore import-psd`). The
layer names use the prefixes long common for DVD menus:

| Layer name | Meaning |
|---|---|
| `(+) Play Movie` | a **group** that is a button; the name becomes its id and suggests its target |
| `(=1) …` inside a button | its highlight (also `(=2)`, `(=3)`; merged, a DVD highlight here has one colour) |
| `(%) …` inside a button | where the title / chapter thumbnail goes |
| `(page) Scenes 1–6` | a top-level **group** that is a **page** of the menu: its artwork and buttons are on that page only |
| anything else visible | artwork, flattened into the background |

* The background is the file's own flattened image when the `(=n)` and `(%)`
  layers are hidden (exact, layer effects included; save with *Maximize
  Compatibility*). Otherwise it is rebuilt from the layers with normal blending.
* Buttons without a `(=1)` layer light up in the shape of their artwork.
* Names such as *Play*, *Play all*, *Scene 3*, a title's name, a menu id,
  *Audio 2* or *Subtitles off* are linked automatically; check the rest.
* A 720 × 480 (576) design is read as DVD pixels, an 854 × 480 or 1024 × 576
  one as square pixels: both land where they were drawn.
* **Import again** after editing the file updates the pictures and keeps every
  button's target and the menu's settings.
* **Pages**: each top-level `(page) …` group is a page, in the order of the
  Layers panel from the top, shown or hidden in the file alike. Its artwork
  becomes a picture on that page and its `(+)` buttons are on it; what is
  outside the pages is the background of every page (rebuilt from those
  layers). Buttons named *Next* or *Prev* turn the page.

Imported buttons are ordinary buttons with only a `highlight_image` (and a
`thumbnail` rectangle, which any title / chapter button can have).

### Playlists

```jsonc
"playlists": [{
  "id": "best", "name": "Best scenes",
  "items": ["t1:2", "t2:2-3", "t1"],   // a chapter, a chapter range, a whole title
  "end_action": "menu:main",           // any title end action; stop (default)
  "order": "shuffle"                   // sequential (default) | random | shuffle
}]
```

A button with `"action": "playlist:best"` (or `first_play` / `title_key`) plays the
items in order, also across titles with different formats; an item stops at the
end of its last chapter. Title, chapter and play-all buttons leave playlist mode.
`order` plays them shuffled (each once, in a random order) or at random (as many
items as the playlist has, each picked at random, so one can come again) on a
Blu-ray and in the web version; a DVD plays them as listed. In a project with
no title (a file written by hand), the app's *+ Item* is greyed out. In the app a title or a chapter is
also dragged onto the playlist: onto an item (it goes before it), onto the empty place below, or onto the
playlist's row in the Project panel (§513).

### Navigation scripts

For what a link alone cannot do (count, remember, choose at random, ask a
pass code), a DVD's navigation can be written by hand as a few lines of
dvdauthor's command language:

```jsonc
"scripts": {
  "twice": "# the second press plays the film\n$n += 1;\nif ($n >= 2) { $n = 0; play title:film; }\nelse play menu:main;",
  "dice":  "$r = random(3); if ($r == 1) play title:a; else if ($r == 2) play title:b; else play title:c;"
}
```

An action `commands:<id>` runs a script: on a menu's button (`chapter`
menus' BACK too), a menu's time-out, a title's end, a playlist's end and a
button over a title. Not at first play, the Title key or in an override.

* **Variables** are `$name`. oncemore gives each a player register its own
  navigation leaves free, so a script cannot break play all, playlists or
  remembered buttons; the same name is the same variable in every script.
  They are 0 when the disc starts and keep their value (0 to 65535) until
  a script changes them. A disc that uses every register for its own
  navigation has none left (fewer menus that remember their last button
  free some).
* **Links** are `play <action>;` with any action a button takes
  (`menu:<id>`, `menu:<id>:<button>`, `title:<id>`, `chapter:<id>:<n>`,
  `playlist:<id>`, `playall`, `lastmenu` at a title's end or on its
  buttons, `stop`, `audio:<n>`, `subtitle:<n>` / `subtitle:off`). It does
  what the action does there. `jump`, `call` and `gN` are not taken.
* **Statements**: `$x = <expression>;`, `$x += <value>;` (and `-= *= /= %=
  &= |= ^=`), `audio =`, `subtitle =`, `angle =`, `button =` (the
  player's own registers, as dvdauthor reads them: audio stream from 0,
  subtitle stream from 0 plus 64 when shown, button number × 1024; set to
  a number or a `$name`), `if (<condition>) { … } else { … }` and `play`.
  `#` starts a comment.
* **Expressions** are values (numbers, `$x`, `audio`, `subtitle`, `angle`,
  `button`) joined by `+ - * / % & | ^`, worked out from left to right;
  the first may be `random(n)` (1 to n). `$x` may only come first in its
  own expression (`$x = $x * 2 + 1`), since the disc computes it in place.
  A condition compares two values (`== != < <= > >=`), one of them a
  `$name` or a player register, and joins comparisons with `and` or with
  `or` (one kind in a condition; put an `if` inside an `if` for both).
* **The player's settings** are read, never set: `menu_language`,
  `audio_language`, `subtitle_language` (the person's preferred languages,
  compared with a language written `'ja'`, two letters of ISO 639),
  `region` (a bit a region, 1 for region 1, 2 for region 2 …) and any
  system parameter by number, `s0` to `s23` (as dvdinfo's sprm.html lists
  them, e.g. `s13` the parental level). Example: `if (audio_language ==
  'ja') play audio:2; play menu:main;`. A script cannot set them (the
  player keeps them) nor the disc's own `gN`.
* A script ends with a `play` that leaves (not a sound or subtitle switch)
  on every path, so the player always knows where to go; nothing may follow
  it in its block.

The project check reports a script it cannot read or the disc cannot hold,
and a script nothing runs. The simulator runs scripts (its state shows the
variables); a value outside 0 to 65535 or a division by 0 stops it there,
since what a player does then is not described. The player's languages are
"none" in the simulator (dvdinfo's default) and its other settings unknown,
so a script reading one stops there unless the simulator's state gives it
(`"player": {"20": 1}`). The flowchart draws an edge
to each place a script can go. Blu-ray and the web version have no scripts.

### Flowchart layout

The app's Flowchart places every box itself. A box Alt-dragged (⌥ on a Mac)
somewhere else stays there, kept in the project:

```jsonc
"flowchart": { "positions": { "title:t1": [624, 180], "menu:chapters": [24, 360] } }
```

`[x, y]` in pixels from the chart's top left, by box: `fp` (the disc),
`title_key`, `playall`, `stop`, `lastmenu`, `menu:<id>`, `title:<id>`,
`playlist:<id>`. A box not named is placed as before, and a project without
the key looks exactly as before. With *Show each page of a menu*, a page after the
first is `menu:<id>~<n>` (`menu:second~2`; §513). Renaming an item keeps its place (a
title's chapter menus named after it too); **Reset layout** takes the key
away. Nothing on the disc depends on it.

### Slideshows

```jsonc
"titles": [{
  "id": "holiday", "name": "Holiday",
  "slideshow": {
    "slides": [{ "image": "media/beach.jpg", "duration": 6 },   // seconds (0.5 or more), default 5
               { "image": "media/hills.png" }],
    "transition": "crossfade",        // dissolve, fadeblack, fadewhite, wipeleft/right/up/down,
                                      // slideleft/right/up/down, circleopen/close, radial,
                                      // pixelize, random, or "none" (cuts); a slide's own
                                      // "transition" sets the change to the next one
    "transition_duration": 1,         // seconds (0.1 or more), shorter than every slide
    "pan_zoom": true,                 // a slow zoom in / out on every picture, or
                                      // {"amount": 0.15, "direction": "in"}: how far
                                      // (0.001-9, default 0.10 = to 110 %) and which
                                      // way (alternate, the default; in; out); a
                                      // slide's own "pan_zoom" (false, true or an
                                      // object, what it leaves out the slideshow's)
                                      // overrides it for that picture
    "fit": "fill",                    // fill the frame (edges cropped); default "fit"
    "audio": "media/music.m4a",       // trimmed to the show and faded out; or a list
                                      // (any number), played one after another
    "audio_fade": 2,                  // seconds the music fades out (0 or more, 0: none;
                                      // at most a quarter of the show); removed
                                      // with the last music in the app
    "fit_to_audio": false,            // true: durations become proportions of the music's length
    "advance": "auto",                // "manual": each picture held until Next / Play (cuts, no music)
                                      // "manual_seconds": 1 with "manual": seconds each
                                      // plays before it is held (0.5 or more)
    "background_color": "#000000"     // around pictures of another shape
  },
  "end_action": "menu:main"
}]
```

The pictures are fitted on the disc's square-pixel canvas (854 × 480 for NTSC
16:9) and rendered once into a lossless video in `.oncemore-cache/slideshow`;
that video is then encoded like any other title (and re-rendered only when a
picture, a duration or a setting changes). **File > Render > Slideshows** in
the app makes them all now, from the project as saved: when it cannot be
saved, it says so and renders nothing, as Build does. It runs as a job,
as Transcode does: the status bar names the slideshow being rendered and
how far it is, with Pause and Cancel, and the app can be used meanwhile.
**Render & play** renders its slideshow the same way (unless another job
runs); leaving the title stops its waiting. Slide *k* starts at the sum of the
earlier durations. Each has a chapter, where the transition into it is over,
unless `chapters` is given. A slideshow
can have up to 999 pictures; a DVD title has at most 99 chapters, so on a DVD
the pictures after the 98th are part of chapter 99 (one advanced by hand has
at most 99 pictures there), while a Blu-ray keeps a chapter for each. `fit` decides
what happens to pictures of another shape: `fit` shows all of each with the
background colour around, `fill` fills the frame and crops what is outside;
a slide can have its own `fit`. With `fit_to_audio` the pictures' durations
are scaled (in proportion) so the slideshow lasts exactly as long as its
music; the chapters move with them.

### Titles made of clips

```jsonc
"titles": [{
  "id": "evening", "name": "The evening",
  "clips": [
    { "source": "media/arrival.mov", "in": "00:01:10", "out": "00:03:00" },
    { "source": "media/speech.mp4" },                  // the whole file
    { "source": "media/phone.mp4", "out": 42.5 },      // seconds or HH:MM:SS(.mmm)
    { "source": "media/group.jpg", "duration": 6, "fit": "fill",   // a still picture
      "transition": "fade" }                                        // fades to the next
  ],
  "end_action": "menu:main"
}]
```

The clips play one after another as one title, joined while the title is
encoded (nothing is rendered beforehand). Each clip is converted to the
disc's format on its own, so sizes, frame rates and sound formats can differ;
a clip without sound gets silence. Clip lengths are rounded up to whole
frames so picture and sound meet at every join. Clip *k* starts a chapter
unless `chapters` is given. All clips 23.976p film keep soft pulldown, all
interlaced stay interlaced; a mix is made progressive. A clip title has one
sound track (`audio_tracks` and `audio.passthrough` are not available).
Menu and chapter thumbnails pick the clip that plays at that time.

A still picture (`.png`, `.jpg`, `.jpeg`, `.bmp`, `.tif`, `.tiff`, `.webp`,
`.gif` (its first picture), `.tga`) is shown for its `duration` (default 5 s, 0.5 s or more; no `in` / `out`) and
is silent. `fit` shows all of it with bars (the title's `background_color`,
black by default) where its shape differs from the frame; `fill` fills the
frame and crops the edges. Without a `fit` of its own it takes the title's
(`fit` by default).

A clip goes to the next with a cut, or with `"transition": "fade"` through
black: its picture and sound fade out over half of `transition_duration`
(0.1 s or more, default 0.5; a clip too short for its fades shares its length between them) at its end and the next clip's fade in over the
other half at its start, which also takes away the click a cut can make in
the sound. No clip gets longer or shorter, so the chapters at the clips'
starts stay where they are. The last clip's `transition` does nothing; a
clip shorter than its fades fades all the way. In the app: the clip list's
*To the next clip*.

### A title's start and end

```jsonc
"titles": [{
  "id": "show", "source": "media/recital.mp4",
  "in": "00:04:12", "out": "01:52:30",       // the empty stage before and after left out
  "chapters": [0, "00:04:30", "00:21:05"]    // the recording's times
}]
```

Only the part from `in` to `out` is read, encoded and put on the disc (DVD,
Blu-ray, the web version, MP4): the title is built as a title of one clip
(above), so nothing is rendered beforehand and nothing outside the part is
encoded. The title's own times are the recording's, as the app shows them:
its `chapters` and their posters, its `buttons`, `subtitles` and `captions`
are moved to the kept part. The chapter playing at `in` starts it (with its
name); the ones before it and the ones at or after `out` are dropped, and
`validate` says which. A button outside the part is dropped too. A menu
button's own `thumbnail.time` is a time of the kept part. A trimmed title
has the recording's one sound track: `in` / `out` cannot go with
`audio_tracks`, `angles`, `audio.passthrough` (or DTS), `picture` or
`transcode: false` (`trim_not_with`). A title without them is as before.

### Music, a voice and fades over a title

(2.0; the Mac app's engine)

```jsonc
"titles": [{
  "id": "show", "source": "media/recital.mp4",
  "audio": {
    "music": [{ "file": "media/song.mp3", "start": 0, "volume_db": -12, "duck_db": 12, "repeat": true, "fade_out": 3 }],
    "voice": [{ "file": "media/voice-1.flac", "start": "00:00:12", "duck_db": 9 }],
    "speech": [[14.2, 31], [40, 52.5, 20]],  // where the music steps back; absent: found by itself
    "own_db": -3,                             // the title's own sound; null: not heard
    "denoise_db": 12                          // less hiss and hum
  },
  "fade": { "in": 1.5, "out": 3 }             // to black and to silence
}]
```

| Field | Meaning | Default |
|---|---|---|
| `audio.music[]` | songs under the title: `{file, stream, start, end, from, to, volume_db, duck_db, repeat, fade_in, fade_out}`. `start` and `end` are times of the title, `from` and `to` times of the song. `duck_db`: how far it steps back where somebody speaks and under every voice (0: not at all) | none |
| `audio.voice[]` | voices over the title: `{file, stream, start, from, to, volume_db, duck_db, denoise_db}`. `duck_db`: how far the title's own sound goes down under it; `denoise_db`: less noise in the voice | none |
| `audio.speech` | pairs of times where somebody speaks; a third number is how far the music goes down in that one place. Left out, the places are found in the title's own sound; `[]` is nobody | found |
| `audio.own_db` | volume of the title's own sound; `null` for none of it | `0` |
| `audio.denoise_db` | less steady noise, by at most so many dB (0 to 97; 6 a little, 12 normal, 20 strong) | off |
| `audio.mix_tracks` | the sound tracks that get the music and the voices, from 1 | all |
| `fade` | `{in, out, what}`: seconds at the title's start and end; `what` `both`, `picture` or `sound` | none |
| `clips[].own_db`, `clips[].denoise_db` | the same for one joined clip | the title's |

`start` and `end`, like a title's chapters, are times of the recording when the title has `in` and `out`.
The volume moves down in a quarter of a second before the first word and comes back in 0.8 seconds after the
last. `loudness` and `gain_db` work on the whole mix. A title whose sound is copied (`passthrough`, DTS) can have
none of it; on a DVD a picture used as it is (`"transcode": false`) cannot fade, on a Blu-ray it is encoded for it.
A title without these fields is made as before, to the byte. When only the sound of a title changed since the last
build, its picture is used again and not encoded anew (not on a Blu-ray with `bluray.fit` `disc`).

### Audio tracks and subtitles

```jsonc
"titles": [{
  "id": "t1", "source": "media/movie.mp4",
  "audio": { "codec": "ac3", "bitrate": "192k" },          // applies to every track
  "audio_tracks": [
    { "lang": "ja" },                                       // stream 0 of `source`
    { "source": "media/commentary.wav", "lang": "en" },     // another file
    { "stream": 1, "lang": "fr" }                           // 2nd audio stream of `source`
  ],
  "subtitles": [
    { "file": "media/ja.srt", "lang": "ja", "default": true },
    { "file": "media/en.srt", "lang": "en" }
  ]
}]
```

* Tracks are padded with silence / cut to the video length; a missing stream
  is reported by `validate`.
* Stream *n* has one language for the whole disc (DVD stores stream attributes
  per titleset), so `lang` must agree between titles.
* Subtitles are SubRip (`.srt`), WebVTT (`.vtt`), ASS / SSA (`.ass`, `.ssa`) or
  a text script (`.txt`: on each subtitle's first line its number, start and
  end timecode and text, more lines of text after it; `hh;mm;ss;ff` is NTSC
  drop frame, `hh:mm:ss:ff` counts the disc standard's frames), UTF-8,
  UTF-16 or Shift_JIS. A track's `"offset"` (seconds, `"HH:MM:SS"` or a timecode such as
  `"01;00;00;00"`) is taken off every subtitle's time, for a file timed
  against a source's own timecode. Each cue is drawn with the menu font, or
  `disc.subtitle_style.font` (white with an outline, see `disc.subtitle_style`), reduced to a 4-colour DVD subpicture and
  muxed into the title by vtskit; overlapping cues are shortened, and cues
  that start together (within 0.04 s) are one image with the lines of both. A cue too
  large for vtskit to put on the disc stops the build with the cue's time
  (`subtitle_too_big`) instead of failing inside it. The cues are drawn many
  to an ffmpeg run with the same pixels as one run a cue (DECISIONS §388).
  A cue whose subpicture would leave its last pack 1 to 5 bytes short is
  made one line taller (DECISIONS §197). vtskit 0.7.2 fills such a gap
  with stuffing bytes, so a DVD menu's highlight picture of that size no
  longer stops the build; subtitles keep the extra line, so their discs
  stay the same (DECISIONS §392).
* Closed captions (`captions`): line-21 captions (CEA-608, CC1) for TVs and
  players with a caption decoder, written into the DVD's MPEG-2 video (user
  data after each GOP header, as DVDs carry them) and flagged in the IFO. An
  `.scc` caption file's byte pairs go in as they are; a subtitle file (any
  of the formats above) becomes pop-on captions: up to four centred rows of
  32 characters, Latin letters (other characters become spaces), loaded
  before their time, shown at their start and erased at their end. What a
  caption cannot carry as written is warned about cue by cue, with the
  cue's number and time (`cue 3 at 00:00:06.500: ...`): characters that
  become spaces, lines wrapped, rows past the fourth left out, vertical
  text, a caption shown late; a picture of an image script is left out
  with a note too (captions are text). NTSC
  only, on 29.97 fps pictures (a film title with 3:2 pulldown is refused:
  set its scan to interlaced); Blu-ray and web builds leave them out.
* Image scripts: a text script whose subtitle text is a picture file next to
  the script (`.png`, `.bmp`, `.tif`, `.jpg`, `.webp`, `.gif`, `.tga`) shows that picture in
  its own colours. A picture without transparency has its top-left colour
  keyed out; a frame-sized one (480, 576, 720 or 1080 lines) fills the
  frame, a smaller one is centred at the bottom (or top) margin. A DVD keeps
  each picture's three commonest colours (a title's subpictures share 16),
  a Blu-ray up to 255 with their opacity. Import the script and its pictures
  together (Timeline > Import subtitles). An image script may open with
  `Display_Area (left top right bottom)`, where every picture is drawn, and
  `Directory <folder>`, where the pictures are (tried first; the script's own
  folder after it). A FAB image script gives each picture its own place, one
  line each: `picture start end left top right bottom`, the pictures next to
  the script. The places are pixels of the DVD frame (720 × 480 or 576, or
  1920 × 1080 when a number goes past those), scaled with the frame on a
  Blu-ray.
* Placement and colour: a track's `"position": "top"` and `"color": "#FFFF00"`,
  overridden per cue by `{\an8}` (SRT / ASS), `line:0` (WebVTT), an ASS style's
  alignment, `{\c&HBBGGRR&}` or `<font color="#RRGGBB">`. A title can use 16
  subpicture colours in all, about 7 different text colours.
* `"default": true` turns that subtitle stream on when the disc starts
  (players keep the viewer's later choice). Without one, a Blu-ray starts with
  subtitles off and a DVD leaves it to the player's language setting
  (`disc.subtitles_off: true` starts it with them off).
* `"forced": true` makes a track of forced subtitles, the lines a viewer must
  read whatever the subtitle setting (a sign, a line in another language):
  each of its subtitles is shown even with subtitles off, as long as the
  track is the one selected. On a DVD each subpicture is forced (its forced
  start command) and the stream's attributes say "forced"; on a Blu-ray each
  PGS composition object carries the forced flag. When no track is
  `default`, the disc starts with the forced track selected and subtitles
  off, so its subtitles appear and the others do not (a `default` track
  still wins). The web version and MP4 export treat it as an ordinary
  track.

**Coordinates** are DVD pixels: 720 × 480 (NTSC) or 720 × 576 (PAL), whatever
the aspect ratio. oncemore draws text on a square-pixel canvas and squeezes it,
so lettering is never stretched on 16:9 discs. A button's hit area is computed
from where its label is actually drawn; up/down/left/right moves are computed
from the button positions (with wrap-around within a row/column).

### Blu-ray

The same project builds as a Blu-ray: `oncemore build <project> -o out/
--format bluray` for the BDMV folder, `oncemore iso <project> -o bd.iso
--format bluray` for a disc image, or Format: Blu-ray in the app's Build
panel (image, folder, or the image burned to a blank BD). A project made for
a Blu-ray says so (`disc.format: "bluray"`: the app's New Project and the
disc's Properties choose it as the Authoring mode); then building, Check
project and `oncemore validate` make a Blu-ray without being told, and
`--format dvd` still makes the DVD. oncemore writes the
whole BDMV folder itself, and the image with its own UDF 2.50 writer (the
file system of Blu-ray discs: the directory tree is stored twice, in a
metadata file and its mirror):

* every title in HD (1920×1080, H.264 with x264's Blu-ray settings; film at
  23.976p, NTSC video as 29.97 and PAL as 25 frames per second in a 1080i
  stream: an interlaced source (1080i, 480i, 576i, either field first) and a
  59.94p or 50p one keep every field, top field first, so their motion is
  not halved; a 29.97p or 25p source stays whole frames), with its audio tracks (AC-3, LPCM, or DTS copied from the source:
  DTS-HD Master Audio or High Resolution kept whole, 7.1 too) and their
  languages. With
  `disc.bluray.video: "720"` (Build > Picture) the whole disc is 1280×720
  progressive at 59.94 (NTSC) or 50 (PAL) frames a second instead, so 60p
  and 50p sources and the fields of 1080i ones keep their motion (film stays
  23.976p); menus and subtitles are drawn for the same frame;
* chapters on frames made key frames, so they start exactly there;
* every packet of a stream carries its arrival time at the stream's own
  clock (never faster than the 48 Mbit/s the clip information gives), which
  a player paces its reading by;
* first play, each title's end action when it starts another title, the
  project's playlists (chapter ranges included) and Play All as Blu-ray
  playlists, and the Top Menu key starting `disc.title_key`;
* subtitles as Blu-ray PGS streams: the same tracks, cues, colours and
  positions as on the DVD, drawn for the HD frame with smooth edges (64
  shades instead of a DVD's 4); the track marked `default` is shown from
  the start. A cue ends 0.2 s before the next one begins, which players
  need to decode it;
* menus: every menu, drawn exactly as for the DVD at HD size (texts,
  pictures, thumbnails, chapter menus, PSD artwork), with its buttons as a
  Blu-ray interactive menu: the same highlights in full colour, the same
  routing, links to titles, chapters, playlists, Play All and other menus,
  stream changes, Resume (in a pop-up menu only), end-action overrides and the remote's Top Menu
  key. A title's Menu-key menu (`remote_menu`, *Over the picture (pop-up menu)* in the app) is its pop-up menu: the
  remote's Pop-up key shows its buttons over the playing picture. Still
  menus hold their picture; menus with motion or music repeat
  (from the loop point); with a loop count a menu plays that many times
  (a still one for its length each time) and then follows its end action;
* angles: a title's `angles` as a Blu-ray multi-angle title, each angle a
  clip of its own encoded as the title is (the same frame rate, chapter key
  frames, sound tracks and subtitles, cut to the title's pictures). The
  remote's Angle key changes angle with a short break: the player goes on
  in the other clip from its key frame at that time (a DVD's angles change
  without one). A title with angles cannot have a pop-up menu, as its
  buttons would be in the first angle's clip alone; the check says so. An
  `angle:<n>` button does nothing on a Blu-ray (the build says so): bdmvkit
  0.12.0 has no navigation command that changes angle, so the remote's
  Angle key does it;
* `disc.bluray.target` (`BD25` or `BD50`) caps the video rate so the
  titles always fit; within it the titles are encoded at the quality of
  `disc.bluray.quality` (x264 CRF 19 unless set; the disc's settings,
  *Quality*).

The tests read every Blu-ray back with libbluray, the library VLC, mpv and
Kodi play Blu-ray with: titles, lengths, chapters, streams, first play
through the title end actions, and menus driven with the remote's keys
(which button lights up in which colour, where each key goes); images are
also read file by file with libudfread.

### 4K Blu-ray (experimental)

2.0, in the app: Build, Format: 4K Blu-ray (experimental); on the command line
`oncemore iso <project> --format uhd -o film.iso` (or `build --format uhd -o out/`
for the `BDMV` folder). `"format": "uhd"` in `disc` makes it the project's own.
It is HEVC Main 10 at 3840x2160 with the index, playlists and clip files of
version 0300, and menus, pop-up menus, subtitles and sound as on a Blu-ray.

**Not every 4K player reads a home-made 4K disc.** Some do, some refuse it, no
maker promises it, and nobody here has seen one play under a TV: libbluray, VLC
and mpv open it. It needs an Ultra HD Blu-ray player. Try one disc first:
`oncemore testdisc <folder> --format uhd` makes the player test disc for it.
People report 25 and 50 GB discs to do better than 100 GB ones.

`disc.uhd` holds its settings; the DVD and the Blu-ray of the same project do
not change by them:

| Key | |
|---|---|
| `target` | `BD25` (default), `BD50` or `BD100` (BD-R XL) |
| `dynamic_range` | `auto` (default): a title with HDR video is HDR10, any other ordinary (SDR), and so are the menus; `hdr10` or `sdr`: everything. `titles[].dynamic_range` and `menus[].dynamic_range` (`hdr10`, `sdr`) are one's own answer |
| `quality` | x265's CRF, 1 to 51, 18 by default; at most 50 Mbit/s, and less where the disc's size asks for it |
| `hardware_encoder` | `true`: the Mac's own HEVC encoder for ordinary titles, much faster; what it makes is read back and refused if it does not keep to the disc's rules. Not tried on a Mac yet |
| `end_black` | seconds of black after a title that goes on to a menu or stops (8) |
| `aacs_folder` | `true`: an empty `AACS` folder beside `BDMV`, which one player was reported to want. It protects nothing |

* The rates are 23.976, 25, 50 and 59.94. 30p goes on at 59.94 with each picture
  shown twice, and each field of interlaced video becomes a picture of its own.
* Ten bits are kept from a ten-bit source, with a look, text and pictures over
  it. HLG becomes HDR10; Dolby Vision's and HDR10+'s own data are left out.
  Ordinary video in an HDR10 title keeps its look (white at 203 nits).
* `transcode: false` puts HEVC on the disc as it is when it fits (Main 10,
  3840x2160, level 5.1 at most, a key frame every second); the check says why not.
  `"auto"` never does on a 4K disc: a player may refuse a video that was not made
  for one, so putting it on unchanged is your own choice.
* x265 at this size takes many hours for a long film. Build in the app says how
  long the titles still to be encoded will take, by the speed of the last 4K
  title made on this computer (so not before the first).
* The case insert is a Blu-ray's: 4K cases are as big, only black.

### AVCHD: an SD card or a USB stick

`oncemore build <project> -o card/ --format avchd` writes the Blu-ray for a
memory card, in the layout camcorders use (AVCHD): `card/PRIVATE/AVCHD/BDMV`
with 8.3 names (`INDEX.BDM`, `MOVIEOBJ.BDM`, `PLAYLIST/00001.MPL`,
`CLIPINF/00001.CPI`, `STREAM/00001.MTS`, and `BACKUP`). Copy the folder
`PRIVATE` to the root of an SD card or a USB stick; many televisions and
Blu-ray players play it. `validate --format avchd` checks the project for it.
For a player that reads a Blu-ray folder from a USB stick instead, copy the
`BDMV` folder of `--format bluray`. In 2.0 the app makes it too: Build,
Format: AVCHD.

* 2.0: `"avchd": {"video": "progressive"}` in `disc` gives 1080 at 59.94 (PAL:
  50) full pictures a second, as AVCHD 2.0 ("AVCHD Progressive") has it:
  H.264 at level 4.2, at most 28 Mbit/s with its sound. **Experimental**: only a
  player made for AVCHD 2.0 shows it, and nobody here has tried one. It is given
  to titles of 50p, 60p or fields (each field its own picture); film and
  25/29.97p titles and the menus stay as they are. `titles[].avchd_video`
  (`usual` or `progressive`) is one title's own answer.
* 2.0: `oncemore iso <project> --format avchd -o card.iso` puts the same titles
  in an image for a Blu-ray disc, with a Blu-ray's own file names and
  `BDMV` at the top (`bluray.target` is its size).
* The picture is capped so that picture and sound stay under AVCHD's
  24 Mbit/s on memory media (21.6 Mbit/s less the loudest title's sound);
  there is no disc size, so nothing has to fit.
* Sound is AC-3 or LPCM: a DTS title stops with a message, and so does a
  picture used as it is (`transcode: false`) above the cap.
* A clip of 4 GiB or more is named in a warning: an SDHC card (FAT32) does
  not hold it; use an SDXC card (exFAT) or shorter titles. `disc.rom_files`
  are not written.
* The folders AVCHD leaves out (`JAR`, `AUXDATA`, and `BDJO`, `META`,
  `CERTIFICATE`) are not written. The files are the Blu-ray's; they name
  each other by number, so only the names change.
* Checked here: the names and the layout, the rate, and that libbluray
  opens `PRIVATE/AVCHD`, lists the titles and chapters and plays them
  from first play. Not checked, for want of a real player: which menus a
  given television or player shows (pop-up menus especially), and the
  SDHC/SDXC card formats themselves (§243).

### The web version

The same project also builds as a folder a browser plays as the disc:
`oncemore build <project> -o web/ --format web`, or Format: Web (HTML5) in
the app's Build panel (File > Build > Web (HTML5)…). Open `index.html` from
the folder, or put the folder on any web server; nothing else is needed.

* the menus as on the disc: their pictures (a video for a motion menu or a
  menu with sound), the buttons where they are, with their highlights;
  arrow keys and Enter, the mouse, and the number keys;
* every title as an MP4 (H.264, 720 lines, square pixels; its first sound
  track in AAC at 160k), with its chapters and its subtitles as WebVTT.
  `disc.web` changes them (Build, Format: Web): `height` 480, 720 or 1080
  lines (1080 only from a source that has them), `quality` (x264 CRF, 21)
  and `audio_bitrate`;
* the disc's links: buttons, end actions, Play All, playlists, the Menu
  (M) and Title (T) keys, resume, last menu, menu time-outs, link
  transitions; PageUp / PageDown change chapters. The player follows the
  same rules as the disc simulator, and the tests press the same keys in
  both and compare where they land;
* a menu with `still` as on a DVD (§221): one with a video plays once and
  stays on its last picture, buttons working; with a `loop` count it holds
  for the menu's length each play, then follows `end_action`; a still
  picture stays (or, timing out, waits the disc's one-second clip and the
  hold each play). Without `still` a menu loops, as before.

A browser plays one sound track (the first) and draws subtitles as text:
picture subtitles are left out.

**One MP4 to share.** `oncemore export-mp4 <project> -o mp4/` (or Build,
Format: MP4 to share) writes each title as `<title id>.mp4`, made as the web
version's titles are, with its chapters as MP4 chapter atoms (players and
video sites list them). With `--joined` (the app: The whole show in one
MP4) `-o show.mp4` (`-o show` gets `.mp4`, §363) is one file of the titles one after another, a chapter
at every title (its name) and at each of its chapters; titles of different
sizes are fitted to the first one's. `--title ID` (again for more) chooses
titles and their order.

**A case insert and a disc label to print.** `oncemore print-files
<project>` (the app: File > Print files) writes two PDF files into the
project's `exports/`, at their real sizes, for printing with the system at
actual size (100 %, not fit to page): `<name>-jacket-dvd.pdf`, the insert of
a DVD case (273 x 183 mm: back 129.5, spine 14, front 129.5; a Blu-ray
case's 269 x 148 mm, spine 12, with `--case bluray` or a Blu-ray or 4K project),
and `<name>-label.pdf`, the disc (120 mm, printed to the edge and from the
22 mm hub, with the edge and the 15 mm hole drawn to cut along). The front
and the disc show the first menu's picture (or a frame of its video, or its
colour) with the disc's name; the back lists the titles and their named
chapters with their times (in two columns, or cut short, when long); the
spine carries the name. The paper is A4 (`--paper letter`; the app uses
Letter where the browser's language is that of the United States or
Canada). The text is drawn with the menus' font, so Japanese prints as it
shows; each part is a 300 dpi picture in the PDF (DECISIONS §239).

**Reading a disc back.** When the recordings of a disc are lost, `oncemore
import-disc <disc> [<project>]` (the app: File > Import from disc) takes
its titles back: `<disc>` is a VIDEO_TS folder, a folder holding one (a
disc as the Finder shows it) or a DVD image (.iso, read as it is, nothing
mounted). Each title (`--title N`, as players number them; default all) is
copied into `media/<disc>/title-NN.vob` and added as a title with its
chapters; in a folder with no project, a project is made (the disc's
standard, aspect and name, the titles played one after another). A picture
the project's DVD takes as it is (the check a build makes for `transcode:
false`) is used without encoding again and its AC-3 sound copied
(`audio.passthrough`), so the disc made again has the same picture and
sound; another (another standard, say) is encoded, and the command says
why. Not taken: the disc's menus, its subtitles (subpictures) and other
angles than the first (DECISIONS §240).

2.0 takes more (DECISIONS §497). A **Blu-ray** (its folder or an .iso) is
read too, and in a Blu-ray project its titles are used without encoding:
picture, sound and subtitles go on as they are, and a title that cannot is
encoded with the reason said. **Picture subtitles** come with the titles of
both; each picture can be moved in time or taken out, and on a disc of
another size they are drawn again. With `--menus` (the tick **Bring the
menus too**) the **menus** come as well: their picture or film, and buttons
that do what they did. The words stay part of the picture, and of a menu
with pages the first is taken; pop-up menus and BD-J menus are not. A
finished folder can be made into an image (`oncemore disc-image`) or
burned (`oncemore burn`, **File > Burn a finished disc**) as it is, after
its image was tried. A copy-protected disc is refused.

## How it works

```
sources ─ffprobe─▶ plan bitrate ─ffmpeg (2-pass MPEG-2 + AC-3/LPCM)─▶ titles/*.mpg
menu JSON ─ffmpeg drawtext─▶ base.png ─▶ menu.mpg
navigation (dvdauthor's command language) + menus + titles ─vtskit─▶ VIDEO_TS ─built-in UDF + ISO 9660 writer─▶ disc.iso
```

* **Bitrate**: from the total title length, the audio bitrates, a menu
  allowance and 2 % safety margin, capped at 8 Mbit/s video and 9.8 Mbit/s total.
  When the titles share less than about 4.5 Mbit/s (a show of more than about
  2 hours on a DVD-5), Check warns that fast movement can look blocky on a TV
  and suggests a DVD-9 or two discs; below 3 Mbit/s it warns as before.
* **Two discs**: when Check project says a DVD does not fit (or warns that
  its picture gets too little), it offers *Split into two discs…*
  (`oncemore split-disc`). It writes two new projects beside the project's
  folder, `<folder>-disc1` and `<folder>-disc2`, and leaves the project as it
  is; their recordings stay where they are. The titles are cut where the two
  halves are most even and each fits (each is checked as Check project
  would): between two titles, or, when no such cut fits, at a chapter of a
  title from one recording that can be trimmed (`in` / `out`; not one with
  clips, a slideshow, angles, buttons over the picture, its own audio
  tracks, copied sound or picture). Each disc keeps every menu (a title's
  chapter menu goes with it) and is named `<label>_1` / `_2`. A button, end
  action or Menu key that leads to what went to the other disc opens a short
  notice menu instead, with a Back button to the first menu: *Continued on
  Disc 2* on the first disc, *Continued from Disc 1* on the second (in the
  app's language; `--next-text`, `--prev-text`, `--back-text` on the command
  line), and a title cut at a chapter ends on the first disc's notice. Such a
  button loses its thumbnail (said as a warning). It refuses, saying why and
  writing nothing, a Blu-ray project, a project with navigation scripts, a
  title with no recording yet, playlists that would hold titles of both
  discs, a disc that would not pass the project check, folders that are
  already there, and a project that fits with a good picture
  (`--even-if-fits` splits it all the same).
* **Picture**: scaled and letter-/pillarboxed into 720×480/576, converted to
  29.97 or 25 fps, DAR flagged as 4:3 or 16:9, BT.601 colour. A progressive
  picture (25p, 29.97p, every menu) is flagged as progressive frames in an
  interlaced sequence, as DVD video is (`progressive_sequence` 0). A recording
  with rotation metadata (a phone held upright) is turned as it is shown and
  pillarboxed (or fills the frame with the title's `fit`: `fill`), on a DVD
  and a Blu-ray; it is not stretched.
* **Chapters** are frame-accurate: key frames are forced at chapter points (on
  the very frame the chapter's cell starts on, also at 29.97) and
  the GOPs before them are planned so each chapter starts its own VOBU (DVD
  requires VOBUs of at least 0.4 s; a short GOP would otherwise be merged with
  the one before and move the chapter up to half a second early).
* **Menus** all live in one titleset; buttons jump straight to menus, titles and
  chapters. A title can only *call* its titleset's root menu, so returning to
  another menu goes through the root menu with the target number in GPRM `g1`.
* **Titlesets**: DVD stores one video/audio format per titleset, so titles are
  grouped by (aspect, audio codec) automatically; a 4:3 LPCM title next to 16:9
  AC-3 ones simply lands in titleset 2. Menus stay in titleset 1, jumps across
  titlesets go through pad program chains (what dvdauthor calls jumppads), and
  a title in another titleset returns to a menu through the VMGM top menu.
* **Highlights** are the buttons' shapes as a 2-bit subpicture, written into
  the menu VOB by vtskit; **navigation commands** are written in dvdauthor's
  command language (`oncemore/author.py`) and compiled by vtskit, so the
  disc's logic reads the same as before the switch.

## Checking the result

Automated: `python -m unittest` runs unit tests and, when the tools are
present, end-to-end tests that build the sample ISO, inspect it with ffprobe /
xorriso, and **press the menu buttons through libdvdnav** (the navigation
library VLC uses) to check chapter jumps and returns to the menu.

By hand:

* **VLC** — `vlc dvd:///path/to/demo.iso`. Menus, button navigation, chapter
  jumps and the return to the menu work (checked with VLC 3.0.20 on Linux by
  driving the remote-control keys). Opening the `.iso` from VLC's GUI should
  behave the same but has not been checked on macOS yet.
* **mpv** — `mpv dvd://0 --dvd-device=demo.iso` plays title 1 (`dvd://1` is
  title 2). mpv **does not support DVD menus** (stated in its manual), so use it
  only to check the titles. When a title ends, mpv follows the disc program into
  the menu and keeps looping it without buttons — press `q`.
* **macOS DVD Player** — double-click the ISO to mount it, then in DVD Player
  choose *File → Open DVD Media…* and select the mounted `VIDEO_TS` folder
  (Apple documents opening VIDEO_TS folders for DVD Player 6.0 on macOS 26).
  Not yet verified by the authors with oncemore output — reports welcome.
* **A set-top player** — `oncemore testdisc player-test` (add `--format
  bluray` for a Blu-ray), or *Player test disc* in the app's New Project,
  makes a disc that uses every feature a player has to get right: the menus
  and the remote's Menu and Title keys, chapters and a chapter menu, two
  sound tracks and two subtitle tracks, a 4:3 title, 5.1 sound that names
  each speaker as it sounds, a motion menu with a loop point, buttons
  over a title (DVD) or a pop-up menu (Blu-ray), and a title with its black
  frame cut off, small letters and a logo that fades over it. Every title says on screen
  what you should see and hear. `TEST-CHECKLIST.md` beside the project lists
  what to press and what should happen (English and Japanese); build the
  image (`oncemore iso player-test -o player-test.iso`), burn it, follow the
  list and [report the player and the
  results](https://github.com/kajisho5/oncemore/issues/new?template=player-test.md).
* **Burning** — `oncemore burn demo.iso` (or Build > Output: DVD disc) runs
  `hdiutil burn` on macOS and `growisofs -dvd-compat` on Linux; any other
  burning tool works on the ISO as well. A dual-layer image gets its layer
  break (`-use-the-force-luke=break:N`); `hdiutil burn` has no such option
  and chooses the place itself. `--speed max` or `--speed 4` (Build's Burn
  speed, `disc.burn_speed`, in the app) sets how fast; a lower speed is often
  more reliable on cheap blanks. Without it the writer chooses, as before.
* **The drive** — the Build panel (Output: DVD disc) and **File > Burn disc
  image…** list the writers the computer reports (macOS: `hdiutil burn
  -list`; Linux: the optical drives, `/dev/sr0` …; ↻ looks again), the
  first one when none is chosen, and *Other* for a device typed by hand.
  hdiutil is given the writer's path in the I/O Registry, never its name,
  and nothing when it is the only one (§477). A burn that fails after a
  build has **Burn this image again…** beside its error: nothing is built
  again.
* **Many copies** — build the image once, then **File > Burn a finished disc…**
  in the app burns it again and again: choose the `.iso` (the chooser opens
  on `output/`, and shows its size and whether it is a DVD or a Blu-ray),
  burn, then **Burn another copy** after each disc. Nothing is built again.
  While a burn runs, the command shows that burn again (its progress and
  Cancel) instead of choosing another image. When the app does not answer
  once about a burn's progress, the page asks again, as it does for a build;
  after 30 times in a row it says the burn may still be running and keeps
  asking every 5 seconds, never calling it failed (§334).
  An image bigger than the largest disc of its kind (DVD9, BD50) is refused
  before anything is written; a failed burn keeps its log (`output/burn.log`)
  and adds a plain hint (no writer, no blank disc, disc too small,
  verification failed, writer busy). In the Terminal:
  `oncemore burn x.iso --copies 10`, or `hdiutil burn x.iso` once per disc.
* **Read back** — on a Mac every disc is checked: `hdiutil burn` reads it
  back after writing and compares it with the image unless told
  `-noverifyburn`, which oncemore never passes. A burn that passed says so
  (*the writer read the whole disc back and it matches the image*; JSON
  `"verified": true`); one that did not fails with the *did not read back
  correctly* hint. hdiutil does not say which part differed. growisofs
  (Linux) does not check, and nothing is said there.
* **Test write** — `--test` (the burn dialog's *Test write*) runs the whole
  burn with the laser off (`hdiutil burn -testburn -noverifyburn`): nothing
  is written, the disc stays blank and is not counted as a copy (JSON
  `"test": true`). DVD-R blanks allow it; DVD+R and BD-R usually do not, and
  the writer says so. Mac only: growisofs has no documented test mode. Not
  tried on a Mac here.
* **Several writers at once** — `--device A --device B` (the burn dialog's
  *Also burn on*, when the Mac reports more than one writer) burns the same
  image on all of them at the same time, each with its own progress, result,
  Cancel and log (`output/burn-<writer>.log` in the app). This is the one
  exception to "one job at a time": burns of an image may run together when
  each names a writer of its own; a build, a transcode, or a burn on a
  writer already burning is still refused. A failure on one writer does
  not stop the others; the result names each one. Two writers burning at
  once with `hdiutil` has not been tried on a Mac.
* **Copies by themselves** — `--copies N --auto` (the burn dialog's *Burn the
  next copy by itself*, with *Copies*) starts each copy after the first
  without Return or OK: the burn is tried every 5 seconds while the writer
  says there is no blank disc, for up to 30 minutes. Without it, as before:
  Return (or OK) between copies. The app's page opened again (reloaded)
  while a burn runs shows the dialog with the writers burning, each one's
  count of copies and the copies still to come by themselves; an image it cannot read then is
  shown without a size, not as 0 B.
* **Final Check** — what only a person can judge, one thing after another: the letters of the names, where each chapter
  begins, how each video starts and ends, where every button leads. Enter says that it is right, X that there is something
  to fix (with a note), and how many are left is always shown. The menus' words are compared with a pasted programme or
  cast list (Excel too), and letters that differ are marked. A chapter plays from two seconds before it to three after it,
  beside the first picture the disc shows and the ones round it, and is moved by a picture on the spot. Black, silent and
  still places are found by reading the videos to the end. What was looked at is kept beside the project in
  `oncemore.check.json`, and only what is changed afterwards is asked again. *Save a checklist* writes a sheet to print,
  with a box to tick for every button and chapter. *File > Final Check…*, or the *Build* panel. (2.0, the Rust engine.)
* **The disc is tried before it is burned** — after a build, and before an image is burned, oncemore plays the
  finished disc on paper: it reads the image itself (not what it meant to write), presses every button of every menu,
  every chapter and the remote's keys, reads each title to its end, opens the first, the last and each chapter's
  picture, and holds what came against the project. **A fault stops the burn**: nothing is burned, the image is kept,
  and **Burn it anyway…** goes on. The result says how much was pressed, and **See what was tried** opens the report: the
  menus as they are on the disc with what each button leads to, the titles, and what was *not* looked at. How it
  sounds and how your own player behaves is always in that last list. `oncemore try disc.iso [--project DIR] [--every-picture]
  [--save report.html]` does the same (exit code 5 when a fault was found), `burn` tries first (`--no-try`,
  `--burn-anyway`), `build` and `iso` with `--try`. **File > Try a disc…** takes an image, a folder or a disc in the
  drive, and **Try the burned disc…** compares a burned disc with its image. The tick *Try the disc before it is
  burned* (Build) switches it off. Web and MP4 are not tried. (2.0)
* **Start at** — `--at 22:30` on `burn`, `iso` and `build` (Build's and the
  burn dialog's *Start at*) waits until that time of day (tomorrow when it
  has gone by) before it starts. In the app the waiting job is the one job
  running: the Mac is kept awake, Cancel stops it, and the app must stay
  open; a build uses the project as saved when it was started. On the
  command line, keep the Mac awake yourself (`caffeinate -i oncemore …`).
* **Long jobs** — a build, a transcode or a burn can be stopped: **Cancel**
  in the app (after asking), Ctrl-C on the command line. Its programs
  (ffmpeg, hdiutil, …) are stopped, the titles already encoded stay in the
  cache, and the image or folder being written is removed: the one made
  before stays (an image is written as a hidden `.NAME.part.iso` and renamed
  when it is complete; the web version is made beside its folder and takes
  its place). A burn stopped half way says the disc may be unusable. The app
  shows the time gone by and, once the encoding has got 5 % or 20 seconds
  in, *about N min left*, from the encoding's progress (each title weighted
  by its length), smoothed so it does not jump. It ends with the encoding: the image and the
  burn after it are not in it, and a burn says how long one takes (§534). A burn's progress is read
  from the writer's output when it gives a percentage (hdiutil is asked for one); otherwise the app
  shows *Burning…* with the time gone by. Under the bar the app shows what
  else the writer says (growisofs: the speed, the bytes written, and how
  full its buffer and the drive's buffer are) and the average rate since
  the burn started, which oncemore works out; hdiutil says none of these. Before a build or a transcode
  encodes anything, the free space is checked against the bit budget (the
  titles not in the cache yet, the folder and the image): too little stops
  it with both numbers, less than 10 % to spare is a warning. A title is
  counted once, though it is in the cache and in the disc's folder (a hard
  link; twice when those are on two disks), a title that is in the cache
  already not again, one used as it is at the size of its picture, and what is left is asked again after each title (§499). Importing a
  file into `media/` checks its size the same way. A build that fails
  removes its work folder (an image's `.NAME.oncemore-build/` and
  `.NAME.part.iso`) unless `--keep-work`; the log the error names is moved
  to the temporary folder first. What a crash left is removed when the same
  image is built next. Only one build of an image runs at a time: a second
  one (another window, another command line) stops at once and says so, and
  never removes the first one's work. The app runs one job at a time (burns on several writers
  are the exception, above) and says which one
  runs (a build, a transcode or a burn). While a build runs, the Build panel
  shows it under its buttons, the step under way first (§459), and
  redraws only its buttons and the build's progress, so a field being typed
  in or a list left open there stays as it is. Build and Burn clicked twice
  before the server answers start one job (§263), and the step a job failed
  in, or was stopped in, shows ✕ at the progress it had, not ✓ (§266).
  A build or transcode the page cannot reach the server about 30 times
  in a row is said to be out of reach, not failed, and asked about every
  5 seconds until the server answers or the page is opened again (§334).
  Cancel's question (*Stop this job?*, *Stop burning?*) is asked in the
  page, over the burn dialog when it is open, with **Keep going** (also
  Esc) and **Stop**: while it waits, the progress goes on being shown and
  the next copy of a burn still starts by itself (§293). **Stop** applies only to the job
  that was running when you opened the question (§601). While a job runs
  you can go on editing the project, and it is saved as usual; only opening or
  making another project, Save As and removing a file from `media/` wait until the job ends. A build or a
  transcode reads the project once, as it was saved when it was started
  (with *Start at*, too: not when it begins): edits made after that are
  not in it and go into the next build. A build in the queue reads the
  project when its turn comes. The videos, pictures and sound the project
  uses are read while the job runs, so leave those files as they are until
  it ends. Closing the burn dialog does not stop the burn: **File > Burn
  disc image…** shows it again, with its progress and Cancel. **Pause** holds a build or a
  transcode (its programs are stopped, SIGSTOP, and go on from where they
  were on **Resume**); the time gone by and the estimate leave the pause
  out, and so do the programs' time limits. A burn cannot be paused, and the
  app says so: a disc whose writing stops half way is ruined (a build and
  burn can be paused until its burn starts). Preferences > *Building and
  transcoding*: **Encoder threads** gives each ffmpeg that encodes at most
  that many threads (`-threads` for its decoding and encoding, and its
  filters' limits; any whole number, empty or 0: as many as it likes; `ONCEMORE_THREADS` too,
  the command line included), and **Lower priority** runs a build's or a
  transcode's programs at niceness 10, the running job's at once (turned
  off, from its next program); a burn keeps its priority. More builds wait in its **queue**:
  *Add to queue* in Build puts this project's build there with the settings
  chosen (format, image or folder, fast encoding, encode everything again),
  and *Add another project…* another project's, in its own authoring mode
  into its own output folder. They run one after another, each from its
  project as saved when its turn comes; the queue shows each one's state
  and the running one's step and times. A waiting build can be moved earlier
  or later or removed, the running one cancelled (the next then starts); a
  build that fails does not stop the others, and each build that ends is
  told once (a notification, as for Build). A burn cannot wait in the queue,
  as it needs a blank disc put in: build the image, then burn it. The app
  keeps the queue while it runs, so a page opened again (or reloaded) shows
  it; quitting the app ends it. A failure says its cause: a full
  disk, a file that is not there, no permission, the disc writing library,
  the burn; a program is named only when nothing else is known.

## Rebuilding is fast

Encoded titles and menus are kept in `<project>/.oncemore-cache/encode`, keyed
by their sources (path, size, modification time), settings, bitrate, the ffmpeg
version and a number that goes up only when oncemore encodes in another way: an
update of oncemore alone encodes nothing again, and what 1.6.33 to 1.6.35
encoded is used too. A rebuild after a menu tweak only renders that menu. Use `--no-cache` (or *Encode everything again* in the app)
to encode everything again (the cache is refreshed with the new encodes), and
`oncemore clean <project>` to delete the cache and reclaim the space (it is
all made again by the next build).

The encode cache holds at most **50 GB per project** (10^9 bytes; set it
in Preferences > Media cache, with `oncemore cache --limit GB`, or
`ONCEMORE_CACHE_LIMIT=GB`; 1 GB or more, with no highest (§316); 0 keeps everything; a value that is not a limit,
such as `abc` or `0.5`, is not used, and `oncemore cache` says so, as Preferences does under the field). When a build or a transcode
ends and no other job is using the cache, the encoded titles and menus used
longest ago are removed until it is under the limit. What that job used
always stays, so one disc bigger than the limit is not encoded again from
scratch. `oncemore cache <project>` says how much it holds; Preferences
shows it too. A job's mark (and an image build's lock, `.NAME.oncemore-lock`)
left by a process that is gone is not counted, nor one that names this
process's own id without being held by it (an earlier process given the same
id, as a container's process 1 is after a crash).

The cache (encodes, rendered slideshows, joined clips, playback copies) can
live elsewhere, say on a larger or faster drive: Preferences > Media cache,
or `ONCEMORE_CACHE=/path` on the command line. Each project then gets its
own folder in it, named after the project folder.

## Known limitations

* Motion menus loop one video (with an optional intro). Thumbnails play, and
  texts and pictures can come in once or follow key frames of place and
  opacity (`animate`, §247), but buttons do not move, pictures do not grow or
  get cropped along key frames, and a shape does not move. A button's link
  transition is the way from one menu to another; one oncemore makes
  (`transition_effect`, §246) goes between the two menus' still pictures,
  not their moving ones.
* A 16:9 DVD menu's highlights are written twice, for the wide picture and
  for the letterboxed one a 4:3 TV shows, and the two share the 36 buttons a
  menu can have. A page with more than 18 buttons keeps one set, as 1.6.10
  wrote it: on a 4:3 TV its highlights are off the buttons, which `validate`
  and *Check project* warn about; 18 or fewer buttons a page fixes it (§213).
* LPCM is 16 or 24 bits (ffmpeg writes no 20-bit LPCM) and 48 kHz on both
  discs (§216, §222).
* Encoded audio is stereo or 5.1 (AC-3 or LPCM), unless `audio.passthrough`
  copies 48 kHz AC-3 sources; DTS is copied only (`audio.codec: "dts"`, 5.1 or
  more: a Blu-ray keeps DTS-HD whole, a DVD its core), and a title's tracks
  share one format (no DTS track beside an AC-3 one).
  Dolby TrueHD is not written: a TrueHD source is encoded as `audio.codec`
  says (LPCM keeps its samples, at 48 kHz), and `audio.passthrough` refuses
  it (§238).
  Text subtitles: one font and size per disc, lines centred at the top or
  bottom (image subtitles can be placed anywhere); at most 16 subpicture
  colours per DVD title.
* Audio/subtitle stream *n* has one language for the whole disc. Menus have
  one aspect ratio (`disc.aspect`); titles may differ.
* Frame rates: 23.976p film on NTSC gets soft 3:2 pulldown; interlaced
  sources at the disc's rate and 59.94p / 50p sources are stored as fields
  (`scan`). Other rates (e.g. 25 fps on NTSC, 24 / 23.976 on PAL) are
  converted by dropping or repeating frames. Film that was already telecined
  to 29.97i is not detected by itself: choose `scan: ivtc` (Picture:
  Telecined film) to recover its film frames.
* `xorriso` cannot write UDF; images made with it are ISO 9660 only and are
  **not** opened by libdvdread-based players (VLC, mpv) or most DVD players.
  It is only used when chosen with `--iso-tool xorriso`, with a warning.
* The built-in ISO writer lays the disc out like genisoimage `-dvd-video
  -udf` (same sector for every file on the test discs, files placed where
  the IFOs say, UDF 1.02 + ISO 9660 bridge). It keeps one timestamp for the
  whole disc, not each file's. The image ends on a whole 16-sector ECC
  block (0 to 15 more anchor sectors at the end than genisoimage writes).
* Highlights on a DVD are hard-edged (2-bit subpictures). Each text and button
  uses one font (the disc's or its own); every character must exist in it
  (drawtext has no fallback): oncemore checks the font's character map and
  stops instead of drawing empty boxes, naming where each such text is (a
  title's name, a chapter's name, a menu's text or button).
  Emoji are not supported: the error says to take them out (§359).
* With `hdiutil` images, libdvdnav-based players (e.g. VLC) show no disc
  *title metadata*: libdvdnav reads the title raw from sector 32, where real
  DVDs and genisoimage keep the UDF volume descriptor, and hdiutil puts it
  elsewhere. The UDF and ISO 9660 volume names themselves are correct
  (checked by the tests); playback is unaffected.
* A Blu-ray pop-up menu shows the menu's buttons (whatever lies inside each
  button's area) over the picture; texts and pictures elsewhere on the menu
  come too with `popup_shows: "all"` (§248), its background never (it would
  hide the picture). Each part is kept by the player in each of a button's
  three states, so large pictures on a pop-up take three times their size
  of the player's graphics memory. 4:3 titles and menus are
  pillarboxed in the 16:9 HD frame. Burning a BD uses the same tools as a DVD; growisofs
  documents BD media, `hdiutil burn` with a BD writer has not been tried.
* An HD recording that does not say which colours it has (many screen recordings
  and exports) is taken for BT.709, as players do: on every disc, in menus, in the
  web version and in the app. There is nothing to set. Up to 1.6 it was taken for
  SD's BT.601, so reds and greens were a little off; such a disc built again
  has other, right, colours (§500).
* Every output is SDR but the 4K Blu-ray (2.0, experimental), which can be
  HDR10; HLG, HDR10+ and Dolby Vision are written nowhere. On a DVD, a Blu-ray,
  AVCHD and in the web version an HDR recording is tone-mapped to SDR
  (`tone_map`). The policy is in
  [docs/ROADMAP.md](docs/ROADMAP.md) under *Not planned* (§238, §504).
* On a Blu-ray, changing angle has a short break; on a DVD it has none.
  A seamless Blu-ray angle change needs the angles cut into interleaved
  units laid on the disc in turn, and the public descriptions of the
  format do not give their sizes or how they must line up, so oncemore
  writes each angle as a clip of its own (§251, §404). A Blu-ray title
  with angles cannot have a pop-up menu, and a Blu-ray's buttons cannot
  change angle (bdmvkit 0.12.0 has no navigation command for it): an
  `angle:<n>` button does nothing there, with a warning. An AVCHD card
  leaves angles out; the web version plays each angle as an MP4 of its own.
* Navigation scripts (`commands:<id>`) are for DVD; a Blu-ray or web build
  with one stops with a message.
* Buttons over a title are for DVD, and not yet beside subtitles in the same
  title (the player lights a button in the subtitle stream it shows); the
  web version plays the title without them, and a Blu-ray build stops with a
  message.
* No parental lock. A DVD's parental management table (VMG_PTL_MAIT) is
  laid out in the public descriptions of the format, but not what its
  16-bit masks mean or how a player matches them against a title's and a
  program chain's masks, so oncemore does not write one rather than guess;
  nothing public describes one for a Blu-ray either (§242).
* No copy protection (by design, permanently).

## Libraries

Parts of oncemore are published on their own, on PyPI, for other tools to
use. They are pure Python with no dependencies, like oncemore:

| Library | What it does | License |
|---|---|---|
| [udfkit](https://github.com/kajisho5/udfkit) | DVD-Video (UDF 1.02 + ISO 9660) and Blu-ray (UDF 2.50) disc images | Apache-2.0 |
| [bdmvkit](https://github.com/kajisho5/bdmvkit) | Blu-ray (BDMV) authoring: titles, playlists and menus and the navigation between them, clip information, PGS subtitles | LGPL-3.0-or-later |
| [dvdcc](https://github.com/kajisho5/dvdcc) | Line-21 closed captions (CEA-608) into a DVD's MPEG-2 video | Apache-2.0 |
| [vtskit](https://github.com/kajisho5/vtskit) | DVD-Video authoring: IFO files, navigation packs, menus, subtitles, angle blocks, dvdauthor's command language | LGPL-3.0-or-later |

Changes to them are made and released in their own repositories, and
oncemore carries a copy of each release (`oncemore/_vendor`, updated with
`tools/vendor.py`), so it still installs with no dependencies. All four are
carried so. Each copy carries its library's licence texts; the two LGPL
libraries carry both `COPYING` (the GPL) and `COPYING.LESSER` (DECISIONS §431).
A Mac app built on the Rust engine has the libraries linked into it, so its
release carries `oncemore-<version>-source.tar.gz`, the complete source of the
engine and the libraries. [docs/REBUILDING.md](docs/REBUILDING.md) says how to
build it with a changed library and put it into the app; "About oncemore"
links to both, and the licence texts are inside the app (DECISIONS §438).

On Blu-ray, bdmvkit writes the navigation (titles, playlists,
menus' commands, movie objects) and its files, the menus' button streams
and the PGS subtitles; oncemore still encodes the clips and draws the menus
and pop-up menus (each button's pictures) itself, until bdmvkit releases
those.

Since 1.6.23 (vtskit 0.7.3, bdmvkit 0.11.2) input a library cannot write
stops with that library's error naming the value, where it used to fail
inside the library or, in a few cases, be written wrong without a word (a
DVD jump into another title set to a chapter over 255 arrived at another
chapter); input that was accepted before is written byte for byte as
before (DECISIONS §394). 1.6.24 takes bdmvkit 0.11.3, udfkit 0.3.3 and
dvdcc 0.2.2: a picture in an image script that is sent as captions is
named once, in dvdcc's own note, and two settings changed in Preferences
at the same moment are both kept (DECISIONS §395). 1.6.25 gathers the fixes the
Rust port of the core found (§397, §399, §401, §405): input that stopped
oncemore with a Python error now stops with its own message, and discs are
written byte for byte as before (DECISIONS §407). 1.6.26 takes bdmvkit 0.12.0
and brings angles everywhere: a Blu-ray title can have angles (changed with
a short break, §404), and the app shows and uses them (the timeline, an
`angle:<n>` button, the Angle key in Preview and the web version, the
flowchart; §403). A Blu-ray's buttons cannot change angle, as bdmvkit has
no command for it, so there an angle button does nothing, with a warning.
It also fixes what the step-5 and step-6 ports found in fonts, split discs,
PSD pictures, scene detection, Blu-ray menu scaling and menu conversion
(§408, §411). A disc without angles is written byte for byte as before
(DECISIONS §410).

Every day `.github/workflows/library-updates.yml` looks on PyPI for a newer
release of each library oncemore carries and opens a draft pull request that
takes it, with CI run on it; merging it is still a person's call
(`python tools/vendor.py --outdated` shows the same list).

### Before a change is called done (for contributors)

Tests that pass do not show that a disc is right. [`.claude/skills/verify/SKILL.md`](.claude/skills/verify/SKILL.md)
is the way to look for oneself, written for Claude Code and as good for a
person: make a disc with the changed engine and look at its menus and pictures,
compare every file with the disc the last release makes, take pictures of a
changed screen beside the one before, try to break it, and report what was
seen and what was not looked at (§563). `tests/test_skill.py` keeps it to
commands, options and files that exist.

The Mac shutdown test keeps a stand-in app alive while it checks that the engine’s workers are gone. Only that app’s process ID is excluded from the worker check.

### What the app starts and reads (for contributors)

`tools/count_work.py` makes a disc of 10 menus and 30 titles, opens it in the
app with stand-ins for ffmpeg, ffprobe and the other programs that count and
pass on, and prints for each action (opening it, the check after an edit, a
menu's preview, each view, the Monitor, a build made twice) the programs
started, how many of them asked again about something that had not changed, the
bytes read, the processor time, the most memory and the page's requests (§505):

```sh
python tools/count_work.py --engine rust/target/debug/oncemore-core            # the table
python tools/count_work.py --engine ENGINE --detail --no-build --menus 3 --titles 5   # what was done again, by name
```

The Rust engine keeps what a program answered about a file, and the pictures
drawn from it, until the file changes; `tests/test_2_speed.py` fails when a
program is started again for something that did not.

### Reference outputs and timings (for contributors)

`tools/golden.py` builds a fixed set of discs and compares what they are
made of with `tests/golden/manifest.json` (§387), so a change that should
not change any disc can be shown not to:

```sh
python tools/golden.py check          # build, compare; exit 0 when all match
python tools/golden.py record         # write the manifest again after a change meant to change a disc
python tools/golden.py twice          # build twice and compare the two builds
python tools/golden.py list           # the fixtures
python tools/golden.py record --builds-only --out FILE   # this computer's build answers, to FILE
python tools/golden.py merge FILE     # add such a file to the manifest
```

* The `lib-*` fixtures run udfkit, vtskit, bdmvkit, dvdcc and png4 on fixed
  input, with no ffmpeg: they are the same on every computer.
* The builds (the `oncemore init` sample as a DVD, a PAL DVD and a
  Blu-ray, and `oncemore testdisc` as a DVD) record the SHA-256 of every file of the disc and of the ISO, the
  work files that go into them (the encoded streams, the menus' `.sup`), the
  PNGs by their pixels, and every ffmpeg and ffprobe command with the
  build's folders as placeholders. ffmpeg's output changes with its version
  and the computer, so these are kept per ffmpeg (version, system, machine);
  with another ffmpeg they are built and reported, not compared. The ISO's
  date and the version the test disc's menu shows are fixed, so a release
  does not change them by its number alone (§391).
* A new computer's answer is added through a file: `record --builds-only
  --out FILE` there writes its build answers without touching the manifest,
  and `merge FILE` puts them in. CI's macOS job does the first after its
  tests and uploads the file as the artifact `golden-builds-macos`; to add
  it, download it, run `python tools/golden.py merge golden-builds-macos.json`
  and commit the manifest. A file made with another date or number of
  threads is refused.
* For a build to come out the same each time, the harness gives the ISO a
  fixed date and ffmpeg one thread (`ONCEMORE_THREADS=1`), with a new cache
  and settings folder. It reads ffmpeg's commands through `ONCEMORE_FFMPEG`
  and `ONCEMORE_FFPROBE`; oncemore itself is not changed.

`tools/measure.py <project> -o disc.iso [--format bluray]` builds a project
and says how long each layer took (vtskit, udfkit, dvdcc, bdmvkit's stream
scanning, lpcmfix, png4, the rest of oncemore) and how long ffmpeg ran.
Measurements are in `docs/measurements/`.

### The Rust port (for contributors)

oncemore is the Rust engine under `rust/`: the Mac app since 2.0, the `oncemore`
command since 2.1. The Python package under `oncemore/`, which 1.x was, is not
shipped any more; the tests compare the engine with it (DECISIONS §557). The engine has:
the project schema check (`schemalite`), navigation scripts (`navscript`),
button navigation, the remote keys a title forbids, menu text wrapping,
the error records, the time, frame, action and chapter-menu layout
functions of `project`, and `build_project` itself (the project model, the
generated chapter menus with their labels fitted, and every problem the
check reports); `lpcmfix`, which repairs the LPCM headers of an encoded
title, and `pulldown` (soft 3:2 pulldown and progressive pictures flagged
in a program stream); `author`'s command text and the dvdauthor XML it
writes; the disc simulator (`simulate`) and the navigation graph
(`graph`); build requests (`request`: the file read with Python's own JSON
error messages, the project made from it, its confirmation token);
the menu templates, the encode and project presets, chapter files
(text and OGM forms read, all three written), the layer break of a
dual-layer disc read from its IFO files, and the free-space check.
Step 4 added the name lists (`namelist`: CSV in UTF-8, UTF-16 or
Shift_JIS, workbooks read and the template written), which needed zlib's
deflate and inflate, a zip reader and writer, an XML parser with expat's
error messages, and Unicode NFKC, all in the standard library; `png4`,
`fontcheck`, the project file read (`load_project`), Matroska chapter XML
and Shift_JIS chapter files, the IFO files of a DVD image or a VIDEO_TS
folder (`layerbreak`, `request.dvd_chapters`), and the encode presets'
library files. Step 5 added `splitdisc` (a too-full DVD made into two
projects), the rest of `fontfaces` (a font file's names, weight, widths
and kerning, and a family's faces, the font list's output given to both
as data) and `psd` (layered documents read, damaged ones included).
Step 6 added the modules around the build that mostly compute: the
progress reporter (`report`), scene-change settings and
their reading of ffmpeg's output (`scenes`), the AVCHD layout, the ISO
image's command and entries (`iso`), clips (their times, keys and the
join check), slideshows (times, transitions, the ffmpeg graph, the cache
name, the render and the fit to the music), what a DVD's menus and titles
become (`videots`), buttons on titles, link transitions (`linkfx`),
Blu-ray menus (`bdmenu`), menu conversion between DVD and Blu-ray
(`convertmenu`), the printables (the jacket and the label: their text
filters and PDF files) and the PSD menu import (`psdmenu`); ffmpeg,
ffprobe and the ISO tool are not run, their answers are the case's.
The port follows 1.6.26's Python (angles, and the fixes of §408 and §411),
and the six steps land on main together (DECISIONS §412).
Step 7a (DECISIONS §413) added the core that runs the programs: `tools`
(finding ffmpeg, ffprobe and the other programs, and running them),
`settings`, `captions`, `encode`, `later`, `contract` and
`silencechapters`; no program is run, each run is recorded and its answer
is the case's.
Step 7b added the menu templates and styles of the user's library, `discimage`, reading a DVD back (`discread`), `batch`, and Check for Updates (`update`: it fetches with macOS's `/usr/bin/curl`, HTTPS to GitHub only, and in the tests the replies are the case's; DECISIONS §414).
Step 7c gives `rust/` the four libraries' Rust crates, copied whole into
`rust/vendor/` from each release's commit by `tools/vendor.py <library>
--rust <version>` at the versions `oncemore/_vendor/` carries, and checks
them against the Python copies on the calls oncemore makes while building
the test discs and the sample project (VIDEO_TS and BDMV files, ISO images,
subtitle and IG streams, byte for byte; DECISIONS §415).
Step 8f runs `captions` and `discimage` on the dvdcc and udfkit crates, and ports the DVD build around `build_project`: the media check (`inspect`), the encode cache, the VIDEO_TS build, the image, `transcode` and `encode_status`, with the menus, subtitles, Blu-ray and programs it calls answered by the cases (DECISIONS §423). The port hashes with udfkit's SHA-256 (the processor's SHA instructions on x86_64) and reads files in 1 MB pieces, never whole (DECISIONS §427).
Step 9b ports the Blu-ray build, the AVCHD folder, the Blu-ray image, the Blu-ray `transcode` and `encode_status`, the HD copy of the menus (`bdmenu.hd_project`) and split-disc through the real media check, with the encoder, menus and subtitles they call still answered by the cases (DECISIONS §429).
Step 7e added the command line: `oncemore-core cli ARGS` reads every
command's arguments as `python -m oncemore` does (the same help at any
width, usage, errors and values, copied from the argparse of Python 3.11,
3.12 and 3.13) and runs `validate --no-media`, `simulate --simple-layout`,
`convert-chapter-menu`, `import-chapters`, `export-chapters`, `new`,
`chapters --template` and `contract` with the same output, exit status
and files; the other commands stop with status 69 and say they are not
ported yet (DECISIONS §417).
Step 8a added the menu renderer (`menu`: the menu font, layouts, text,
the highlight and select masks, the ffmpeg commands and the menus'
pictures and streams; ffmpeg's and ffprobe's answers are the case's, the
fonts real files; DECISIONS §419).
Step 8b added `bluray` (the Blu-ray encode commands, the bitrate plan, the hardware encoder's checks, the project as a bdmvkit Program and the BDMV folder written through the bdmvkit crate) and `burn` (the hdiutil and growisofs commands, the writers found, the image's kind and size, the progress and failures read from the writer's output, the wait for a blank disc and the queue of writers); no program is run (DECISIONS §420).
Step 8c added the web site and MP4 export (`web`), `scaffold`, `testdisc`, project templates (`projecttemplates`), copy and paste between projects (`clipboard`) and the build queue (`buildqueue`), with ffmpeg and the builds recorded and answered by the case (DECISIONS §421).
Steps 8a to 8f reach main together, with the Rust build of the Mac app (step 7f, DECISIONS §418), in one change (DECISIONS §423).
Step 9a ports oncemore's VIDEO_TS writer (`videots.write`, through the vtskit crate's titleset and vmg writers) and the buttons over a title (`titlebuttons.compile_buttons` and `mux`), checked byte for byte on the calls the test disc and the sample project make when they are built, and on changed copies of them (DECISIONS §428).
Step 9c connects the ported work to the Rust app server, command line and MCP server: settings, preferences, menu templates and styles, project templates, encode presets, pasting, chapter files, `clean`, `cache`, `template`, and `simulate` with the menus laid out as they will be drawn (DECISIONS §430).
`tests/test_rust_parity.py` runs the Python package and the Rust driver on
the same cases, about fifty-seven thousand of them with the refused inputs and
the projects the tests build, and fails on any byte that differs (for
`lpcmfix` and `pulldown`, on any byte of the files they leave); it needs
`cargo` and is skipped without it (CI installs it). Before each CI step that allows no skip, as this one, `python tools/ci_needs.py` lists any test that would be skipped on that runner and stops the job in seconds; `tests/test_ci_needs.py` checks before anything is pushed that every such job installs the tool each skip reason names (DECISIONS §424). Linux runs every test at every change; a Mac runs what the change is about, and everything at night (DECISIONS §565). A full disk is refused with the same hint and details in both (DECISIONS §432). The browser tests press the keys the page under test takes, ⌘ on a Mac and Ctrl elsewhere, so they run on the macOS job too (DECISIONS §433). `oncemore-core cli build` now builds a DVD itself (step 10a): the build's calls go to the Rust modules, which run ffmpeg, with the subtitles ported too; the test disc and the sample project come out byte for byte as Python builds them, and take about as long, as ffmpeg's encodes are most of the time (DECISIONS §435). Step 10b adds Blu-ray and AVCHD builds, slideshows and link transitions made by oncemore, and `oncemore-core cli iso`; the test disc on Blu-ray and AVCHD, a slideshow with link transitions on DVD, and DVD and Blu-ray images (written under the same clock) come out byte for byte as Python makes them (DECISIONS §436). Step 10c connects the rest: every command of the command line, every endpoint of the Rust app server (builds, the queue, progress and Stop, previews, playback copies, exports, burning) and every tool of the Rust MCP server run in Rust, so nothing answers "not ported" any more; both sides are asked the same with real recordings and their answers and files compared (DECISIONS §437). Where the code would
ask the computer (whether a file is there, the menu font, the slideshow
cache, a disk's free space), both are given the same recorded answers or
the same real files. The crate uses the standard library only and is not
published.

`oncemore-core gui <folder> [--no-browser] [--port N] [--lifeline]` is the GUI server's
frame in Rust (DECISIONS §416): the same address line, token, Host check,
headers, static files, error answers and job registry as `oncemore gui`,
with every one of its handlers (DECISIONS §437). `tests/rust_gui_parity.py`
starts both servers on the same project and compares every answer byte for
byte. With `--lifeline`, which the Mac app gives it, the server ends when its
standard input does (DECISIONS §498).

`oncemore-core cli mcp [--root DIR]` is the MCP server in Rust (DECISIONS
§422): the same JSON-RPC on stdio, the same tool list and schemas, and the
same answers from every tool, builds included (DECISIONS §437).
`tests/rust_mcp_parity.py` feeds both servers the same sessions and compares
every line they write.

The core asks the disk for its free space before it writes, as Python does (DECISIONS §439).
The tests that drive the app's page run on the Rust engine too: `python tools/test_part.py --engine
rust/target/release/oncemore-core`, and in CI the job `ubuntu-app-rust` (§440). A request that fails
inside the server is answered with an error (code `internal`), and the app goes on.
With `--webkit` they run in WebKit, which the Mac app shows its page in, instead of Chromium
(§506); CI's job `macos-app` does so on a Mac, with the engine the app has.

```sh
cargo test --manifest-path rust/Cargo.toml     # the Rust unit tests
python -m unittest tests.test_rust_parity       # Python and Rust on the same cases
python rust/tools/bench.py                      # the time each takes
python rust/tools/bench.py --repeat 10 psd      # one module's cases ten times over
python rust/tools/bench.py --lpcm 60            # lpcmfix on 60-minute streams
python rust/tools/bench.py --pulldown 20        # pulldown on 20-minute streams
python rust/tools/record_projects.py --each     # record the projects the tests build
```

## Contributors

* [**Nick Tsutomu**](https://mgen.asia/rhythmic/) ([Instagram](https://www.instagram.com/rhythmic_2025/)): burns real discs with oncemore, plays them on a television, and reports what is wrong or hard to
  find. Much of what was repaired and made easier from 1.6.27 to 2.0 comes from these reports.

## Support oncemore

oncemore is free and stays free. If it saves you time, you can support its
development through [GitHub Sponsors](https://github.com/sponsors/kajisho5) (the **Sponsor** button at the top
of this repository); every sponsorship goes to keeping it going. Bug reports
and discs that do or do not play on your player help just as much:
[Issues](https://github.com/kajisho5/oncemore/issues).

## License

GPL-3.0-or-later (see [LICENSE](LICENSE)).
"Encore" and "Adobe" are trademarks of their owners; oncemore is not affiliated
with Adobe.
