# Decisions

Judgement calls made while building phase 1, with the reasoning. Newest last.

## 1. One titleset for everything; GPRM dispatch for "return to menu X"

DVD-Video only lets a title *call* the root menu of its own titleset
(`CallSS`). Buttons in the titleset menu domain can jump to any menu
(`LinkPGCN`), title (`JumpVTS_TT`) or chapter (`JumpVTS_PTT`). So all menus and
titles go into titleset 1; the first-play menu becomes menu PGC 1 with
`entry="root"`, and a title's `end_action: menu:<id>` stores the target menu
number in `g1` before `call menu entry root;`. The root menu's `<pre>`
dispatches on `g1` and clears it. First play and the VMGM title menu use the
same mechanism. Verified with libdvdnav and VLC.

Consequence (phase 1): all titles shared one audio format and aspect ratio.
Lifted in §20.

## 2. ISO backend order: hdiutil → genisoimage → mkisofs → xorriso

The brief asked for `xorriso -as mkisofs -dvd-video`. Checking the actual tool
showed that **xorriso has no `-dvd-video` option** (`xorriso 1.5.6:
-as mkisofs: Unsupported option '-dvd-video'`) and its man page has no UDF
support. An ISO 9660-only image built with xorriso cannot be opened by
libdvdread (`DVDOpenFileUDF:UDFFindFile /VIDEO_TS/VIDEO_TS.IFO failed`), which
is what VLC and mpv use, and standalone players need UDF as well. The same
content written with `genisoimage -dvd-video -udf` opened and navigated
correctly.

So oncemore prefers tools that write a UDF + ISO 9660 bridge: `hdiutil
makehybrid -udf -udf-version 1.02 -iso` (built into macOS, so Mac users need no
extra package), then `genisoimage` / `mkisofs` (`-dvd-video -udf`). xorriso is
kept as a last resort with a prominent warning, and `doctor` reports it as not
ready. The README install commands reflect this (`genisoimage` instead of
`xorriso` on Linux). CI still installs xorriso because the tests use it to list
and extract files from the image.

## 3. Homebrew: `ffmpeg-full`, not `ffmpeg`

Homebrew's `ffmpeg` formula (9.0.2 at the time of writing) depends on neither
freetype nor fontconfig and is configured without `--enable-libfreetype`, so it
has no `drawtext` filter. `ffmpeg-full` has it but is keg-only. oncemore looks
in `/opt/homebrew/opt/ffmpeg-full/bin` and `/usr/local/opt/ffmpeg-full/bin`
before PATH (on macOS) and `doctor` checks for `drawtext` explicitly.

## 4. Frame-accurate chapters by planning the GOPs

Forcing a key frame at a chapter is not enough: dvdauthor merges a GOP shorter
than the 0.4 s minimum VOBU length into the next one, so with an 18-frame GOP
grid a chapter at 8.0 s landed on 7.807 s. oncemore encodes with a fixed GOP
grid (scene-cut I-frames disabled) and, for each chapter, splits the last
GOPs before it evenly so every GOP is 12–18 frames (NTSC) or 10–15 (PAL). The
chapter time handed to dvdauthor is the key frame plus half a frame. Chapters
less than about one second apart cannot always be satisfied and may still
shift by a GOP.

Closed GOPs (`-flags +cgop`) were tried, but mpeg2video refuses them together
with scene-change detection, and they are not needed for correct cell
boundaries.

## 5. Text rendered on a square-pixel canvas

DVD pixels are non-square (16:9 NTSC pixels are ~1.19× wide). Menus are drawn
at the display resolution (854×480, 640×480, 1024×576, 768×576) and scaled to
720 wide, so text and thumbnails keep their proportions. Project coordinates
stay in DVD pixels (720×480/576) as the brief specifies.

## 6. Button geometry from the rendered label

Each label is rendered alone with exactly the same filter chain as the menu,
read back as raw 8-bit gray, and scanned for its bounding box and glyph mask.
The highlight is the glyph mask plus an underline (text buttons) or a frame
around the thumbnail (chapter buttons). Rectangles get even y coordinates
(spumux warns otherwise) and overlapping buttons are an error.

## 7. Navigation algorithm

A neighbour in a direction must lie entirely on that side (e.g. its top edge at
or below our bottom edge); among those, distance along the direction plus twice
the sideways distance wins. Without a neighbour we wrap within the same column
(up/down) or row (left/right), else stay. This keeps a vertical list from
having "right" jump to a wider button below.

## 8. Menus loop; still frames are not used

Menus are a few seconds long (5 s, or the music length) and loop with
`jump cell 1;`, as the brief describes. This also gives background music a
natural loop.

## 9. Stereo audio, silent track when missing

Titles are down-mixed to 2 channels at 48 kHz (AC-3 or 16-bit LPCM) unless
they ask for 5.1 (see 23).
Sources without audio get a silent track so every title has the same stream
layout. Menus always carry AC-3 (silence if no music).

## 10. Schema validation without dependencies

`oncemore/schemalite.py` implements the subset of JSON Schema used by the
project schema, so validation stays stdlib-only and the schema file is the
single source of truth. The schema lives inside the package
(`oncemore/project.schema.json`) so `pip install` ships it; `schema/` holds an
identical copy, enforced by a unit test.

## 11. Chapter menu shape

`auto_chapter_menu` sits on the title (`true` or an options object). Six
thumbnails per page (3×2), BACK/PREV/NEXT on a bottom row, default id
`chapters_<title id>`, pages `_2`, `_3`… Thumbnails are taken 1 s into each
chapter (or half-way for short chapters) to avoid black frames at cuts.

## 12. Automated "remote control" tests via libdvdnav

mpv does not support DVD menus (its manual says so), so it cannot verify
navigation. The E2E tests load libdvdnav with ctypes and select/activate
buttons, then check the title/chapter that starts and where playback returns.
The same scenario was repeated manually in VLC 3.0.20 through its `oldrc`
interface (`key key-nav-down`, `key key-nav-activate`, `title`, `chapter`).

## 13. Sample media

`oncemore init` synthesises everything with ffmpeg (`testsrc2`, `sine`, `geq`
gradient) and encodes it with the built-in `mpeg4` and `aac` encoders, which
exist in every ffmpeg build. Sample A is 1280×720 16:9 with on-screen chapter
labels; sample B is 640×480 4:3 at 25 fps with 44.1 kHz audio, to exercise
pillarboxing and rate conversion.

## 14. Lessons taken from ffmpeg-skill's field notes

The author's ffmpeg-skill repository documents real-world ffmpeg pitfalls.
Three apply here and were acted on:

* **drawtext draws missing glyphs as empty boxes and exits 0.** oncemore reads
  the font's `cmap` (formats 4/12, TTF/OTF/TTC face 0, `fontcheck.py`) and
  auto-detection picks the first candidate that covers every menu character;
  an explicit font that does not cover them is an error naming the characters.
  `validate` runs the same check.
* **`-filters` can list drawtext on builds that cannot draw.** `doctor` now
  renders one frame with drawtext and checks that pixels were drawn.
* **ffmpeg 7.1+ turns output `-colorspace` into a conversion constraint.** For
  SD BT.601 output this should be a no-op, but rather than rely on reasoning
  the E2E suite decodes a solid menu background and checks the colour, so the
  macOS job (Homebrew ffmpeg 9.x) measures it.

## 15. Repairing ffmpeg's DVD LPCM headers

ffmpeg's MPEG-PS muxer writes every LPCM packet's private header with a fixed
"7 frames start here, first one at offset 4" (its source even says
`XXX: check nb_frames`). dvdauthor derives each audio packet's duration from
that count (150 ticks per 1/600 s frame), so every LPCM title produced
thousands of "Audio pts ... moves backwards / Discontinuity ... please
remultiplex" warnings and wrong audio timing tables; ffprobe and the earlier
tests did not notice. AC-3 is not affected.

Fix: encode LPCM in 80-sample frames (exactly one DVD LPCM frame; resampling
and remixing are done in the same filter chain *before* the split, otherwise
an auto-inserted converter re-chunks the frames), so the PTS ffmpeg writes is
the PTS of the first frame starting in each packet; then `lpcmfix.py` rewrites
the frame count and first-frame pointer of every LPCM packet in place from the
packet's byte position in its stream. The decoded audio is bit-identical
before and after, and dvdauthor reports no warnings; the PAL/LPCM E2E test
now asserts an empty warning list.

## 16. The empty disc title with hdiutil images is libdvdnav's, not the ISO's

macOS CI showed libdvdnav logging an empty "DVD Title" for hdiutil images.
Reading the image back (`udfinfo.py`) shows the UDF Primary Volume Descriptor
and the ISO 9660 descriptor both carry the label. libdvdnav's `dvd_read_name`
(src/vm/vm.c) reads the title raw from sector 32, where physical DVDs and
genisoimage place the UDF Main Volume Descriptor Sequence; hdiutil places it
elsewhere. Only the title *metadata* in libdvdnav players is affected, so
oncemore leaves hdiutil as the macOS default and documents it. `iso` still
warns if the UDF volume name ever differs from the label.

## 17. Subtitles are rendered by oncemore, not by spumux's text mode

spumux can render text subtitles itself, but with its own font handling and
no outline control. Drawing each cue with the same drawtext pipeline as the
menus gives the same font (with the cmap coverage check, so Japanese never
turns into boxes), a proper outline, and correct proportions on 16:9 discs.
The RGBA result is reduced to transparent / fill / outline / anti-alias,
cropped, and placed with spumux `xoffset`/`yoffset`. Cues are rendered in
parallel (about 80 ms each).

## 18. Stream defaults are disc-wide and set once at first play

DVD subtitle/audio selection lives in SPRM 1/2, shared by every title. Setting
it in each title's `<pre>` would override what the viewer picked in a setup
menu, so a `"default": true` subtitle is switched on once in the first-play
program instead. Stream languages are per titleset, hence per disc here, and
`validate` rejects titles that disagree.

## 19. Motion menus reuse the still-menu graph

The menu drawing graph (background → thumbnails → drawtext → squeeze) is
shared: for a still menu it renders one PNG which is then looped, for a motion
menu the same graph runs over every frame of the video (converted to the disc
frame rate, last frame held if `duration` is longer). Highlights are the same
spumux subpicture, so navigation is unchanged.

## 20. Several titlesets, grouped automatically

Titles are grouped by (aspect, audio codec) in project order; the first
title's group is titleset 1 and keeps all menus, so single-format projects
produce exactly the phase-1 structure (no jumppad). With more groups:

* buttons use `jump titleset N title K [chapter C]` and dvdauthor's
  `jumppad="yes"` builds the VMGM routing (verified with libdvdnav, including
  a chapter of a title in titleset 2);
* a title outside titleset 1 cannot CallSS titleset 1's menus, so it stores
  the target menu in g1 and calls the VMGM title menu, which jumps to
  titleset 1's root menu where the existing g1 dispatcher takes over. For
  that the VMGM title menu no longer clears g1 in multi-titleset discs (the
  dispatcher clears it after use, so the remote's Top Menu still lands on
  the root menu);
* each titleset gets its own `<video>`/`<audio>`/`<subpicture>` attributes;
  chapter-menu thumbnails are fitted from the title's own aspect into the
  menu's thumbnail box (a 4:3 title is pillarboxed in a 16:9 menu).

dvdauthor warns "The use of jumppad requires a menu; creating a dummy ENGLISH
menu" for titlesets without menus; that is expected and harmless.

## 21. The GUI is a local web app

The goal is an authoring app ordinary Mac users can run. A local web app was
chosen over a native Swift app for phase 2:

* it is built and tested here end to end (Playwright drives the real page:
  upload, chapters, menu drag and undo, preview, build), which a native UI
  could not be without a Mac;
* the same UI becomes the phase 4 in-browser version once the core runs as
  WebAssembly;
* it needs nothing beyond what the CLI needs (Python stdlib server, plain
  HTML/CSS/JS, no npm or build step).

Security: the server binds 127.0.0.1, requires a random per-launch token
(passed in the URL fragment, so it is never sent in requests or logged)
on every API call, rejects requests whose Host header is not this server
(DNS rebinding), serves files only from inside the project folder (images and
subtitles only), and sets a strict Content-Security-Policy (no inline or
eval'd script). `<img>` requests carry the token as a query parameter, which
only the frame/file endpoints accept.

The editor draws menus with HTML for instant dragging; text metrics differ
slightly from drawtext, so "Exact preview" renders the real menu on the
server (same code as the build) and shows the true button hit areas.
Oncemore.app wraps the same page in a WKWebView with a bundled Python.

## 22. "Play all" is a register flag, not a title chain

Before, the sample's PLAY ALL button started title 1 whose `end_action` was
`title:t2`, so title 1 could never be played on its own and return to the
menu. `playall` sets GPRM g2 = 1 and starts the first title; every title's
`<post>` begins with `if (g2 == 1) jump <next title>` (next in project order,
across titlesets through the jumppad), the last title clears g2 and then runs
its own `end_action`. Title and chapter buttons clear g2, so a single play
after a play-all ends normally. The commands are only emitted when some button
or `first_play` uses `playall`, so other discs' IFOs are unchanged. Pressing
Menu during play-all and resuming keeps the flag, as players expect.

## 23. 5.1 is opt-in and always re-encoded

`audio.channels: 6` encodes 5.1 AC-3 (default 448k). It is opt-in because a
stereo source would only be up-mixed to the front speakers (oncemore warns),
and LPCM 5.1 is refused (DVD allows it, but 4.6 Mbit/s of audio leaves little
for video). DVD fixes the audio format per stream per titleset, so the
channel count joins aspect and codec in the titleset grouping (20). Source
AC-3 is re-encoded rather than passed through: pass-through would need the
audio to start exactly with the video and match the title length, which the
pad-and-cut audio graph guarantees for re-encoded audio only; at 448k the
generation loss is small.
server (same code as the build) and shows the true button hit areas. A native
.app wrapper (WKWebView) is the next step.

## 24. Image buttons: a frame by default

A DVD highlight is a 2-bit subpicture laid over the video, so it can only
recolour pixels, not swap in another picture. For a picture button oncemore
offers two highlights: a 3-pixel frame around the picture (default, the same
as chapter thumbnails, readable on any picture) or the picture's own shape
(pixels with alpha ≥ 50 % painted in the highlight colour, for icon-like
pictures; a semi-transparent highlight colour tints instead of covering).
The picture is drawn by the same ffmpeg overlay chain as thumbnails, so motion
menus work too, and it is checked to stay inside the frame. The editor picks
a starting width that keeps the picture on screen.

## 25. Playback preview through a cached proxy

Browsers cannot play most camera or editing formats, and WebKit (the Mac app)
only plays a video from a server that answers byte-range requests. The GUI
server therefore encodes a 360-line H.264/AAC MP4 (or VP8/Opus WebM when the
page reports no H.264, e.g. Chromium test builds or Firefox) once per source,
caches it in `.oncemore-cache/proxy/` (keyed by path, size and mtime) and
serves it with `Range` support. Playback is for watching only: when it stops
the editor shows the exact frame from the source again, so chapter marks stay
frame-accurate.

## 26. Menu timing and remote keys, in a fixed register map

Registers: g1 target menu (the root menu consumes it and resets it to 0),
g2 play-all flag, g3 the Menu-key target of the playing title, g4 the loop
counter of the current menu, g5-g11 the last button used in menus 1-7
(g5-g12 for menus 1-8 until playlists took g12, see 27).
g13-g15 are left alone: dvdauthor uses them as scratch registers, notably for
buttons with several statements, which it compiles into a dispatcher in the
PGC's post commands. That dispatcher falls through from one button's code into
the next when a block does not jump, so only buttons that leave the menu get
the extra "remember this button" statement; stream-switch buttons stay single
statements.

* `g1` now always holds the explicit menu number (1 for the root menu). That
  makes 0 mean "nothing pending", which the VMGM title menu uses to tell the
  remote's Title key (g1 == 0) from a route out of another titleset (g1 set),
  so `disc.title_key` can target any menu, title or play-all.
* Menu key: a title with `remote_menu` sets g3 in its pre commands; the root
  menu takes g3 when g1 is 0. Titlesets after the first get a root menu
  without video that sends the Menu key back through the VMGM (before, the
  Menu key did nothing there).
* Loop count / loop point / end action: the menu post counts plays in g4.
  A loop point splits the menu VOB into two cells (with a forced keyframe at
  the point, so the cell starts a VOBU) and repeats jump to cell 2.
* Default and remembered buttons set SPRM8 (`button = …`) in the menu's pre.
* Auto-activate buttons are spumux `<action>` elements, which dvdauthor writes
  with the button's auto-action flag.

All of it is checked by driving a disc through libdvdnav (Menu / Title keys,
highlight after returning, an intro that plays cells 1, 2, 2 and times out).

## 27. Playlists as a state machine over the existing titles

A playlist does not copy video: every item of every playlist is a state
number kept in g0, and g12 holds the chapter at which the current item stops
(0 = the end of the title). Starting an item sets both and jumps to its first
chapter.

dvdauthor allows exactly one VM instruction per cell command, so a title in
which some item stops early is written as explicit chapter cells, each with
`if (g12 == k) jump pgc tail;`. That runs the title's post commands, which
dispatch on g0: the next item (directly in the same titleset, or through the
VMGM with g1 = 1000 when it is in another one) or the playlist's end action.
Titles nobody stops early keep the plain `chapters=` form. Single plays
(title, chapter, play all) clear g0 and g12 — a stale g12 would otherwise cut
the next title short at that chapter.

Verified with libdvdnav: a playlist "t1:2, t2:2-3, t1:1" plays exactly
(1,2) → (2,2) (2,3) → (1,1) → menu, across two titlesets.

## 28. Menu design stays within what a DVD can show

* Rectangles, outlines and shadows are drawn into the menu picture (drawbox,
  drawtext's border and shadow), so they cost nothing at playback. The
  highlight mask is still measured from the plain letters: the highlight
  recolours the letters, and the outline / shadow stay as they are.
* A font per element is linked into the work folder under an ASCII name, like
  the disc font, and checked for every character of that element (drawtext
  has no fallback). The editor loads the same font file to draw the stage.
* A button's `highlight_image` replaces the automatic highlight with the
  opaque pixels of a picture — the equivalent of a hand-drawn highlight layer.
  Its hit area covers both the label (or image) and the picture.
* Animated thumbnails are the title itself, fitted the same way as still
  thumbnails and overlaid on the motion background, so they cost no extra
  encode step; they need a motion background (a still menu is one frame).
* Templates are plain menu JSON generated for the project (its titles, chapter
  menus, playlists and streams), sized for NTSC or PAL; labels are shortened
  to fit their slot so the layout never produces overlapping buttons (tested
  for every template with 2 and 8 titles on both standards).

## 29. Encode cache, per-title bitrate, AC-3 copy, DVD-ROM files

* Cache: encoded titles (after the LPCM header fix, before subtitles) and
  menus are stored under `<project>/.oncemore-cache/encode` and hard-linked
  into the build. The key covers everything that changes the bytes —
  sources' path, size and mtime, the title or menu definition, disc format,
  bitrate, 1-/2-pass, the ffmpeg and spumux versions, and a hash of
  oncemore's encoding modules, so a new oncemore never reuses stale output.
  Adding a title changes the shared bitrate and therefore re-encodes; that is
  the price of a correct key.
* Per-title bitrate: titles with `video_bitrate` take their share first; the
  others share what is left, still capped by the DVD rate limits.
* AC-3 copy: only 48 kHz AC-3 with the title's channel count is accepted
  (checked per stream); the streams are mapped directly with `-c:a copy`,
  so there is no padding — DVD allows audio shorter than the video.
* DVD-ROM content is copied next to VIDEO_TS and included when the ISO is
  staged; VIDEO_TS / AUDIO_TS cannot be overwritten that way.

## 30. Subtitle formats, placement and colour

* WebVTT and ASS / SSA are read into the same cues as SRT (WebVTT timing
  without hours, `line:` settings; ASS styles' alignment and primary colour,
  `\N` line breaks, override tags). Cue text loses its tags; placement and
  colour survive as cue attributes.
* Precedence: the cue's own tag, then the track's `color` / `position` in the
  project, then the subtitle file's style, then `disc.subtitle_style`.
* Cues are always rendered white on black, so the brightness-based 4-level
  quantiser keeps working for dark colours too; the real colour goes into
  each cue's PNG palette (fill, outline, and their mix for anti-aliasing).
  spumux merges the palettes, and a title's 16-entry subpicture palette
  limits it to about 7 text colours, which validation checks.
* Free positioning is left out on purpose: lines stay centred at the top or
  the bottom, which covers signs and speaker separation without a layout
  editor for every cue.

## 31. Slideshows and the subtitle editor

* A slideshow is rendered to a lossless intermediate (FFV1 + PCM in Matroska)
  instead of being fed to the MPEG-2 encoder directly: the encode, cache,
  bitrate plan, chapters and subtitles then treat it exactly like a video
  title, and the expensive filter graph runs only when the show changes (its
  file name is a hash of the pictures' path, size and mtime, the settings,
  the disc format and the slideshow code).
* One ffmpeg graph: each picture is fitted on the square-pixel canvas with the
  background colour, held for its duration plus the fade, and joined by
  `xfade` (offset = sum of the earlier durations) or `concat`. So the total
  length is the sum of the durations and slide *k* begins at a frame the
  chapter list can name exactly. Pan & zoom uses `zoompan` on a canvas twice
  the size, alternating zoom in and out, to avoid whole-pixel wobble.
* Inputs are always bounded (`-t` per still picture, `d=` for zoompan,
  `atrim` + `apad` on music, `-t` on the output): with endless inputs
  (`tpad=stop=-1`, an unbounded loop) Homebrew's ffmpeg 9 on macOS could
  stall forever. Every ffmpeg run also has a watchdog that stops it after
  five minutes without progress.
* The subtitle editor writes SubRip only. WebVTT and ASS files are read and
  shown but never overwritten (their styling would be lost); *Save as .srt*
  converts, keeping placement and colour as `{\an8}` and `<font color>`.
  Writes are limited to subtitle extensions inside the project and are atomic
  (temp file + rename).

## 32. Interlaced output and soft 3:2 pulldown

* `scan: auto` picks per title from the probed source: interlaced at the
  disc's frame rate (or reporting its field rate) and progressive 59.94 / 50
  fps sources are stored interlaced, 23.976 fps progressive sources on NTSC
  get soft pulldown, everything else stays progressive as before. Exactly
  24.000 fps is not treated as film: playing it at 23.976 would drift from
  its audio by 0.1 %.
* Interlaced: the picture is processed one field at a time (bwdif
  `send_field` for interlaced sources, the 59.94 / 50 fps frames as they
  are), scaled, and woven back with `interlace=scan=tff`, so resizing never
  mixes the two moments in one field. The low-pass against line twitter is
  used only when the picture was resized; same-size sources keep their
  original lines. Encoded top field first with interlaced motion estimation
  and DCT, and alternate scan.
* Pulldown: ffmpeg's MPEG-2 encoder cannot write repeat_first_field, so the
  film frames are encoded at 23.976 into an elementary stream and
  `oncemore/pulldown.py` edits fixed-position header bits afterwards
  (frame_rate_code 4, progressive_sequence 0, and per picture
  progressive_frame 1 with top_field_first / repeat_first_field cycling
  (1,1) (0,0) (0,1) (1,0) by display order from temporal_reference). No
  byte is added, the file is memory-mapped, and the stream is then muxed
  with `-c:v copy` and generated timestamps. Players show 3, 2, 3, 2 fields
  per frame and the field parity never breaks, as on film DVDs.
* Film GOPs are at most 14 pictures (35 fields, under the 36-field NTSC
  limit) and at least 10 (25 fields, over 0.4 s); chapter marks and forced
  key frames use the 23.976 frame grid of the encoded pictures.

## 33. Flowchart, navigation check and the disc simulator

* One navigation graph (`oncemore/graph.py`) feeds the flowchart and the
  checks: nodes are first play, the Title key, menus, titles, playlists, play
  all and stop; edges are buttons, menu time-outs, end actions, play-all
  succession, playlist items and the Menu key of each title. Columns are the
  breadth-first distance from first play; unreachable nodes get the last
  column, so they stand out.
* Checks are warnings only where a viewer is really affected: a menu, title
  or playlist that nothing leads to, and a menu with neither a button that
  leaves it nor a time-out. A title that stops playback, or a menu end action
  that can never run because the menu loops forever, is an "info" note.
* The simulator (`oncemore/simulate.py`) is not a second design of the
  navigation but a transcription of what `author.py` compiles: the root-menu
  dispatcher, g0 / g2 / g3 / g12, remembered buttons in g5–g11, playlist
  cell commands that only fire at the end of their chapter (so skipping past
  them continues the title), Next on the last chapter running the post
  commands, and the player keeping the highlighted button number (SPRM 8)
  when a menu does not set one. Button geometry and arrow-key neighbours come
  from the same layout code as the disc.
* It is checked against libdvdnav: a disc using two titlesets, a playlist
  across them, play all, remembered and default buttons, an auto-activate
  button, stream buttons, Menu / Title key targets and an intro that times
  out is driven by seeded random key sequences, and after every key both must
  show the same menu and button or the same title and chapter (600 keys over
  20 sessions agreed while developing it; the test runs 12 sessions).
* In the app the menu pictures are the exact previews without highlights
  plus one highlight overlay per button, rendered once per menu definition
  and cached, so moving around is instant.

## 34. Layered Photoshop menus

* The reader (`oncemore/psd.py`) is our own, stdlib only, like the rest of
  the core: PSD and PSB, RGB and grayscale, 8 and 16 bits (16 reduced to 8),
  raw / PackBits / ZIP / ZIP-with-prediction channels, layer masks, groups
  from section dividers, Unicode names. It was cross-checked against
  psd-tools in both directions (files from our test writer read by psd-tools,
  files written by psd-tools read by us; pixels exact) and fuzzed with
  truncated and corrupted files, which only ever raise `PsdError`. CMYK, Lab,
  indexed and 32-bit files are refused with a message to save as RGB.
* The import follows the long-standing DVD layer-name prefixes — `(+)` button
  groups, `(=1)`–`(=3)` highlight layers, `(%)` thumbnail placeholders — so
  existing designs and templates work unchanged. It produces plain project
  JSON (a background picture, buttons with a `highlight_image` and an
  optional `thumbnail`), so imported menus are edited, simulated and built
  like any other; nothing depends on keeping the .psd.
* Background: the file's flattened image is used whenever it shows exactly
  the artwork (highlight and placeholder layers hidden), because only it has
  Photoshop's layer effects, adjustment layers and blend modes applied. When
  those layers are visible the background is rebuilt with ffmpeg overlays
  (normal blending, opacity including parent groups), and the note says what
  is lost.
* Geometry: the document is stretched to the menu frame, so a design made at
  720 × 480 / 576 (non-square DVD pixels, the usual DVD template size) and one
  made at the square-pixel size both land where they were drawn. The
  highlight pictures are written at square-pixel size so the existing image
  placement (width on the 720 grid, height from the aspect) reproduces them.
* Re-import keeps each button's action, navigation and auto-activate by
  button id (the slug of the group name) and the menu's own settings, so a
  designer can iterate in Photoshop without re-linking the buttons.
* Text layers are imported as their rendered pixels (the text itself is not
  editable here); vector shapes and smart objects likewise.

## 35. The workspace and the design system

* The app keeps the panel layout that disc authoring and video editing
  people already know (project on the left, editor with a timeline in the
  middle, properties and layers on the right, workspaces in the top bar), but
  its look is our own: colours, icons, wording and artwork are not taken from
  any product. docs/DESIGN.md is the reference.
* Tokens are CSS custom properties in one file; components only use them.
  Tests fail on an undefined variable, a raw hex colour in the component
  stylesheet, a colour token missing from the light theme or the style guide,
  and on English / Japanese key lists that differ.
* Still no build step and no front-end dependencies: plain HTML, CSS and one
  script, so the Mac app, the browser app and a future in-browser version
  share the same files.
* Panel sizes and the theme are stored in localStorage (wrapped so private
  windows keep working); everything that belongs to the disc stays in the
  project file.
* The timeline is a view of the title, not a second editor: dragging a
  chapter mark writes the same chapter list as the chapter table, snapped to
  frames, and subtitle clips come from the same cue API as the cue editor.

## 36. Titles made of clips

* A title can list clips (file, in, out) instead of one source. They are
  joined inside the title's own ffmpeg run (one filter graph: cut with
  -ss / -t on each input, convert each clip to the disc format, concat), so
  no intermediate file is written for the disc and nothing is re-encoded
  twice.
* Each clip is converted on its own before the join, which is what lets
  clips of different sizes, frame rates and sample rates be joined; a clip
  without sound gets generated silence of its length.
* Clip lengths are rounded up to whole frames of the title (picture is held
  on its last frame if the file is shorter) and the sound is cut to exactly
  that length, so picture and sound meet at every join instead of drifting
  by up to a frame per clip. The chapter at clip *k* is the same rounded
  sum, so it lands on the first frame of the clip.
* Scan mode: all clips 23.976p film -> soft pulldown, all interlaced ->
  interlaced, otherwise progressive (joining field-based and frame-based
  pictures in one stream would need per-clip flags DVD players handle
  badly).
* One sound track per clip title: extra tracks would need their own
  timeline per clip, and AC-3 pass-through cannot be cut at arbitrary
  points. Both are rejected in validation rather than silently ignored.
* The app needs one file to show frames from and to play, so it asks the
  server for a joined preview (MPEG-4 + PCM at the disc size, cached by the
  clips and the disc format). The disc never uses that preview.
* Anything that needs a picture at a time of the title (menu thumbnails,
  poster frames, the simulator) maps the time to the clip playing then.

## 37. A built-in UDF + ISO 9660 writer

* Writing the image needed an external tool (hdiutil on macOS, genisoimage
  or mkisofs elsewhere), and xorriso — the one most often installed — cannot
  write UDF, which libdvdread players need. The image format is small and
  fixed, so oncemore writes it itself (udfwriter.py, standard library only)
  and the external tools remain as `--iso-tool` choices.
* Layout follows genisoimage `-dvd-video -udf`: ISO 9660 + UDF 1.02 bridge,
  VIDEO_TS first and in DVD order, every VIDEO_TS file at the sector the
  IFOs give (gaps zero-filled; genisoimage leaves uninitialised memory
  there), AVDP at 256 and at the end. The tests compare the sector of every
  file with genisoimage's image of the same folder and play the result with
  libdvdnav.
* Every input problem stops with an error and removes the partial image
  (labels, 8.3 names in VIDEO_TS, files over 1 GiB, missing IFOs, IFOs that
  contradict the file sizes). Hidden entries (the build's .work folder) are
  never written.
* One timestamp for every structure, so the same folder and date give a
  byte-identical image.

## 38. Menus, right-click menus and shortcuts

* Desktop authoring apps are driven from a menu bar, right-click menus and
  shortcuts as much as from panels, so the app has all three, built on one
  command list (app.js `COMMANDS`: what runs, when it is available, its
  shortcut). A command added there is available everywhere at once.
* Oncemore.app shows the Mac's own menu bar; its items call
  `window.oncemoreCommand(id)` in the page, and the page hides its own menu
  bar when the user agent says it runs inside the app. A test checks that
  every native item names an existing command.
* Shortcuts avoid keys browsers keep for themselves: workspaces are ⌥1–⌥4
  (⌘1–⌘4 switch browser tabs), chapter marks and playback use single keys (M,
  Space) only when no field has the focus. Undo in the native menu edits the
  focused field when there is one, otherwise the project.
* Delete from the keyboard only removes menu elements; titles, menus and
  playlists are deleted from a menu, with a confirmation.

## 39. Routing view and drag-to-link

* The routing drawn on the stage is not re-computed in the page: the server
  lays the menu out with the same code as the build (MenuBuilder.layout +
  navigation.compute) and returns each button's rectangle and up / down /
  left / right targets (`POST /api/routing`, cached with the simulator's
  layouts). What is drawn is what the disc will do.
* Linking by dragging uses a private drag type, so it never mixes with
  dropping files into the project; a drop on a button only changes its
  action, a drop elsewhere adds a button labelled with the item's name.

## 40. Transcode now

* Authoring apps let you encode ("transcode") assets while you are still
  designing menus, so the final build is quick. oncemore already had an
  encode cache keyed by everything a title's encode depends on; transcoding
  now just fills that cache ahead of time (`build.transcode`), and the build
  finds the results the same way it finds titles it encoded before.
* The key includes the title's share of the disc's bitrate, so adding a title
  or changing the disc size can make transcoded titles out of date (the mark
  in the project panel goes hollow again). A title with its own
  video_bitrate keeps its encode.
* The status (`build.encode_status`) never encodes or renders anything:
  slideshows that were not rendered yet count as not transcoded.
* The transcode uses the same 1- / 2-pass choice as the build; a 2-pass
  build does not reuse a 1-pass transcode.

## 41. Working the way disc authoring people work

* The name says it: oncemore brings back the tool many Mac users authored
  DVDs with. Its operating model was checked against that product's own
  published help (panel layout, tools, viewer controls, linking, shortcuts),
  and the app follows it where the model is a convention people know:
  menu bar order, a tools strip with selection / text / zoom, a viewer bar
  under the menu with safe area, routing and the normal / selected /
  activated highlight views, red outlines for overlapping buttons, a pick
  whip next to links, linking by dragging in the flowchart with unused items
  in their own row, and the same keys (V T Z, `*` for a chapter, PgUp / PgDn,
  ⇧Space preview, number keys and Home in preview, ⌘L, ⌥⇧ + number for
  workspaces).
* What is not taken: names, icons, artwork, screenshots, wording or files.
  The look stays ours (docs/DESIGN.md); a test keeps product names out of the
  app and the design docs.
* Shortcuts that browsers keep (⌘1–9, ⌘T, ⌘W …) are avoided; single-key
  shortcuts only act when no text field has the focus; ⇧Space is not a
  native menu key equivalent so it never takes the key from text fields.
* Overlapping buttons are still an error at build time; the editor asks the
  layout to collect them instead, so they can be shown while you fix them.

## 42. The classic look

* The first pass kept the operating model but drew its own look; that was
  not what people coming back to the tool expect. The look now follows the
  classic app as its published help shows it: the frame layout (Project /
  Menus / Timelines / Build, Monitor / Menu Viewer / Flowchart, Properties
  and Library / Layers on the right, the Timeline across the bottom), the
  Tools panel with the Workspace menu, tab strips with grips and close boxes,
  mid-grey panels, light text fields with dark text, right-aligned labels,
  amber timecode and the amber outline on the panel in use. The greys were
  measured from the help's screenshots.
* Still not taken: names, logos, icons, artwork or screenshots. The icons are
  drawn in app.js; the help's pictures were only looked at, never copied into
  the repository. A test keeps product names out of the app and design docs.
* Disc settings moved into Properties (select the disc: the Project preview
  or the Flowchart's disc), Build into the Project frame, the Project Preview
  into a window of its own. Undo / Redo, Check and Build left the top bar for
  the Edit and File menus and the Build panel; the theme and language moved to
  Edit > Preferences.
* The classic look is a skin, *Classic*; the default skin, *Modern*, keeps
  the same layout and controls with a current look (dark flat panels, dark
  fields, underlined tabs, blue for the panel in use and timecode). The
  choice is in Edit > Preferences and remembered per browser. Skins differ
  only in tokens plus a short block of Classic-only rules, so every feature
  works the same in both.

## 43. Replacing assets and editing designs elsewhere

* A file's uses are found by walking the whole project for strings that are
  paths of media files (by extension), not by a list of known fields: new
  fields that hold files are covered without touching this code. A label
  that happens to equal a path exactly would be replaced too; that is
  accepted.
* Edit menu in Photoshop opens the `.psd` with the program the system uses
  for it (`open` / `xdg-open`), only for existing files inside the project
  folder. The app then checks the file's modification time every two
  seconds and, when it changes, offers Import again instead of importing on
  its own: importing replaces the menu's pictures, and the person may still
  be saving in between.

## 44. Colour sets

* A DVD button subpicture has three pictures: the display image (always
  shown), the highlight and the select picture (swapped in inside the
  selected / activated button). The menu's colour set maps onto them
  directly: `normal_color` paints the buttons' shapes into the display
  image, `highlight_color` and `select_color` stay as before. All three take
  `#RRGGBBAA`; spumux turns the alpha into the DVD contrast (alpha >> 4, 16
  levels), checked on a built disc with spuunmux.
* One colour per state (not the classic app's two groups of three): the
  shapes oncemore draws are one colour each, and that is what keeps a
  button's pixels to the four colours a subpicture allows.
* Previews draw the selected button in its state colour and the others in
  the normal colour; the simulator gets the plain menu plus one picture per
  selected button, so it shows exactly that too.

## 45. Hidden layers and the template library

* `hidden` elements are removed when the project is read, before anything
  else sees the menu: layout, routing, graph, simulator and build all work on
  what is on the disc without each knowing about visibility. Routes to a
  hidden button are dropped and a hidden default button falls back to the
  first; hiding every button is an error.
* A saved template must outlive its project, so it is a folder with copies
  of the files it uses, in the user's data folder (not the project). Applying
  it copies them into the project's media/ folder (reusing an identical file
  of the same name, renaming otherwise) and turns links to things the
  project lacks into "stop", so the new menu is valid at once.

## 46. Project backups

* The app saves half a second after every edit, so a mistake is saved at
  once; Undo covers the session, backups cover the rest. The server keeps
  the file a save is about to replace, at most every five minutes, the last
  30 (`.oncemore-backup/`, hidden from the media list), and never fails a
  save because a backup could not be written.
* Reverting happens in the page, as one more edit (Undo brings the current
  project back), not on the server.

## 47. Inverse telecine

* Telecined film is 29.97i in which every fifth frame is made of fields of
  two film frames. Deinterlacing it keeps that frame (blended or combed)
  and stores 20 % more frames; matching the fields back together
  (`fieldmatch`), deinterlacing only what does not match (`yadif
  deint=interlaced`) and dropping the duplicate (`decimate`) recovers the
  film frames, which are then stored like 23.976p film (soft pulldown).
  On the test source this measured 39.6 dB against the original film after
  encoding, deinterlacing 35.6 dB.
* It is chosen, not detected: telling telecined film from video needs to
  look at many frames, and getting it wrong on real video would drop
  frames. `scan: ivtc` is NTSC only.

## 48. Resume buttons

* A player keeps resume information when the Menu or Title key leaves a
  title (and when a title's own `call` returns to a menu); the RSM command
  goes back to it. With none, players differ (libdvdnav stops), and after
  a title ended RSM would replay its last cell, so a `resume` button checks
  a flag first: 1 from a title's `<pre>`, 0 in its `<post>`. Every way from
  a title into a menu either stores fresh resume information (the keys) or
  runs the `<post>` (the flag is 0), so flag 1 always means "the title the
  keys left".
* With nothing to resume the button plays the first title, like a Play
  button; that is what the viewer wants at the start of the disc.
* The flag takes the first register the disc does not already use (g12,
  then down), so discs without a resume button are unchanged. Only a disc
  using every one (playlists, play all, Menu-key targets, a loop count and
  seven remembering menus) has none left; that is reported.
* A resumed title does not run its `<pre>`, so its Menu key opens the
  first menu rather than its own `remote_menu`. The simulator does the same.

## 49. Menu fade-in

* A transition into a menu is drawn into the menu's own video: the first
  `fade_in` seconds fade from black (and the sound from silence), and the
  loop point moves to the end of the fade, so it plays once and the
  repeats are the menu itself. No extra cells, PGCs or registers.
* The button subpicture starts with the menu, not after the fade: a
  subpicture that starts later lands near the cell boundary, and a repeat
  jumping to the second cell could miss it, leaving the menu without
  highlights. Buttons work during the fade.
* Fades between two particular menus (a dissolve from the menu you came
  from) would need a video per link; not done.

## 50. End-action overrides

* An override is per play, not per title, so it lives in a register: the
  button stores the override's number (1 = the first distinct override in
  the project), and each title's `<post>` checks it before anything else
  and clears it, so a title it then jumps to ends normally.
* Every other way of starting a title (title / chapter buttons without an
  override, play all, playlists, menu time-outs, the Title key) clears it;
  a resume keeps it, since it is the same play going on.
* It takes the next free register after the resume flag. Discs without
  overrides are unchanged.

## 51. Return to the last menu

* `lastmenu` is for the places where something ends: a title's or a
  playlist's end action and a button's override. A menu button or time-out
  would only find the menu it is on.
* Each menu's `<pre>` writes its number to a register; the end action
  routes there through the root menu like any menu end action. Before any
  menu was shown the register is 0, which the root menu reads as the Menu-key
  target (or itself), a sensible place to land.
* The register is handed out after the resume flag and the override, so
  discs not using it are unchanged.
* dvdauthor highlights button 1 in a menu that has no pre commands. A menu
  whose only pre command is this bookkeeping says `button = 1024` itself, so
  adding the register changes no highlight; the simulator follows the same
  rule (libdvdnav showed the difference).

## 52. Burning discs

* The burn uses what each system documents for writing an image: macOS
  `hdiutil burn` (with `-forceclose`, and its default verify after
  writing), elsewhere growisofs `-dvd-compat -Z device=image.iso`, which
  closes the disc too. A closed disc is what DVD players expect.
* It always burns the image the build just wrote, so the disc and the
  .iso are the same thing and the .iso stays for more copies.
* Windows burns images itself (Explorer: Burn disc image), so oncemore
  only points there.
* Tests use fake burners that record their arguments; no test burns.

## 53. Blu-ray

* oncemore writes the BDMV navigation files itself (index.bdmv,
  MovieObject.bdmv, playlists, clip information with the EP map); there is
  no free authoring tool to lean on the way dvdauthor serves DVD, and the
  files are small. The layouts follow what libbluray reads (and what
  tsMuxeR writes); the tests read every disc back with libbluray, including
  first play through the HDMV commands.
* ffmpeg encodes straight into BDAV transport streams (192-byte packets,
  the Blu-ray PIDs). Pictures are coded at a constant quality (x264 CRF,
  `bluray-compat`, level 4.1, 4 slices, one-second GOPs) capped at the rate
  that fills BD25 / BD50, so the disc never overflows and short projects
  are not padded with bits.
* The HD frame is 1920×1080. Film stays 23.976p; NTSC and PAL video become
  progressive frames in a 1080i stream at 29.97 / 25 fps, because Blu-ray
  has no 1080p at those rates.
* The EP map is built from the stream itself: every picture is one PES
  packet and key frames carry the random-access flag. Chapters are made key
  frames when encoding, and the marks sit on those frames.
* One playlist per title, per project playlist and for Play All; a movie
  object per playlist plays it and jumps to the next title when the end
  action names one. Without menus, any other end action stops; first play
  and the Top Menu key fall back to the first title when they name a menu.

## 54. Blu-ray images

* Blu-ray discs carry UDF 2.50 only (no ISO 9660), with the file system's
  own structures in a metadata partition. None of the image tools oncemore
  uses for DVD writes that portably (genisoimage and mkisofs stop at UDF
  1.02, xorriso has no UDF), so oncemore writes it, as it does UDF 1.02.
* Layout: the metadata file at partition block 32 and its mirror at the end
  of the partition, both in 32-block units with their Extended File
  Entries at partition blocks 0 and 1; the file set, directories and file
  entries inside it, the file data in between, one file after another. File
  entries reach the data with long_ad descriptors naming the physical
  partition.
* Tests check the structures and read every file back with libudfread, the
  reader libbluray opens images with, and play the image with libbluray.

## 55. Blu-ray subtitles

* ffmpeg cannot encode PGS, so oncemore writes the .sup stream itself and
  ffmpeg only muxes it (stream copy). Cues are drawn exactly as for DVD
  (white text, black outline on a transparent frame) at HD size; each
  pixel's lightness and opacity, 8 steps each, pick one of 64 palette
  entries that run from the outline to the fill colour. The arithmetic runs
  on whole rows as big integers, so it costs nothing next to drawing.
* Every cue is an epoch-start display set (composition, window, palette,
  object), cleared at its end; a cue ends 0.2 s before the next, the
  decoding gap players need (other authoring tools warn about too-close
  cues for the same reason). The stream begins with an empty composition
  at time 0 because ffmpeg starts every input at 0.
* The default track is switched on by a Set Stream command in front of
  Play PlayList; titles with subtitles but no default switch them off.

## 56. Blu-ray menus

* A menu is drawn by the same builder as for DVD, given a copy of the
  project whose disc is the 1920 x 1080 frame and whose menus are scaled
  to it (4:3 menus pillarboxed). One drawing code means the two discs'
  menus look alike, and everything a DVD menu can hold works on Blu-ray.
* The buttons are an Interactive Graphics stream in the menu's clip: one
  always-on composition, a button per menu button (in its own overlap
  group: buttons never overlap), whose selected and activated objects are
  the DVD highlight shapes in the highlight and select colours (and a
  normal object in the normal colour, when the menu has one). Keeping the
  DVD shapes keeps the look; Blu-ray just shows them in full colour.
* ffmpeg has no IG muxer, but it copies segment streams as PGS: the menu's
  .sup goes in at PID 0x1400 as such, and oncemore then marks it 0x91 in
  every PMT of the clip (fixing the section CRC); playlists and clip
  information list it as IG anyway.
* Menus are titles after the content titles. A menu object writes its
  title number to GPR 1 and plays its playlist; a still menu's clip is one
  second, held by the play item's still mode; a menu with motion or music
  plays again from its loop point (a mark) for ever. "lastmenu" is Jump
  Title to GPR 1. Buttons that start a chapter jump to a movie object made
  for that chapter (playlists cannot change from button commands).
* libbluray runs menus only when a player draws them: the tests register
  an overlay callback, read which button graphics are drawn in which
  colour, and press keys with bd_user_input / bd_menu_call.

## 57. Buttons after the intro

* dvdauthor writes a menu's highlight information into every VOBU of the
  program chain that has buttons, from its first VOBU on (dvdvob.c), so a
  later spumux start does not hold them back. A menu whose buttons wait for
  the loop point is therefore two PGCs: the intro (encoded on its own, no
  subpicture), whose post jumps to the next PGC, and the part with the
  buttons, which repeats. The menu's number is the intro's PGC, so every
  jump to the menu shows the intro again; the PGCs after it are numbered on.
  The buttons' PGC sets the starting button again (dvdauthor would give a
  PGC without commands button 1).
* On Blu-ray the buttons' composition is muxed at the loop point
  (ffmpeg's -itsoffset on the IG stream), so there are none before it.

## 58. Still pictures in timelines

* A picture in a title's clips is read by ffmpeg as a video of its length
  (`-loop 1 -framerate <title rate> -t <duration>`), so it goes through the
  same per-clip fit, frame trim and concat as a video clip, with silence for
  its sound. Its length is given (`duration`), not probed: a picture file has
  none of its own. It does not count when the title's scan mode is chosen;
  it takes the mode of the videos around it.
* `fill` crops the picture to the frame's display aspect before the usual
  fit (so nothing is padded); `fit` pads. The crop keeps even sizes, as the
  chroma needs.
* In the GUI a title whose only clip is a picture stays a clip title (a
  title's `source` must be a video).

## 59. Links to a menu button

* DVD: a jump cannot name a button, so the link puts the button (k * 1024,
  the SPRM 8 form) in a free GPRM (`entry_reg`, after the resume flag,
  override and last menu) and jumps as usual. Only the menus such links
  reach check it: their <pre> first sets the default or remembered button
  (always one: a <pre> without one would keep whatever SPRM 8 held), then
  takes the register's button if it is not 0 and clears it. With the
  buttons in a PGC after the intro, the intro checks without clearing and
  the buttons' PGC checks again and clears.
* Blu-ray: an IG page's default button always wins over the selected button
  (PSR 10) when a menu starts (libbluray graphics_controller.c, 5.9.8.3),
  so a linked menu's composition has no default (0xFFFF) and its movie
  object selects the button itself (Set Button Page): the one in GPR 2 if a
  link put one there, otherwise its default; then GPR 2 is cleared. The
  link sets GPR 2 (the button id: its index) and jumps to the menu's title.
* In the app, a link whose button is deleted or made into text falls back
  to opening its menu as usual.

## 60. End actions to chapters, playlists and play all

* A title's <post> can jump to a chapter of a title in its own titleset
  (`jump title K chapter N`), but not of another titleset: there the target
  gets a route number in g1 (2000 + its place in `end_chapters`) and the
  VMGM title menu, which can jump anywhere, takes it, like the playlist
  route (1000). That needs the VMGM menu, so a disc with several titlesets
  and no menu cannot have such end actions (reported).
* A playlist from an end action starts like one from a button (state and
  end-chapter registers, play all off) and jumps to its first item, through
  the playlist route when that item is in another titleset. Play all sets
  its flag and jumps to the first title.
* On Blu-ray every chapter any action names (not only buttons') gets its
  own movie object; that also covers a menu's end action to a chapter.

## 61. Blu-ray menu loops and end-action overrides

* A menu with a loop count counts its plays in GPR 3 inside its movie
  object: play, then while the count is below the loop count add one and
  play again from the loop point mark; then its end action (or nothing:
  the object ends, playback stops). A still menu then cannot hold its
  picture forever: its PlayItem uses still mode 1 with the menu's length
  as still time, after which the object goes on.
* Overrides work as on DVD with GPR 4: a button with an override sets it
  to k before it jumps, other buttons that start a title clear it, and a
  title's (and a chapter's) object checks it after playing: for k it jumps
  to override object k, which clears it and goes where the override says.

## 62. Slideshows fitted to their music

* The music's length is only known once it is probed, so a slideshow with
  `fit_to_audio` is fitted where the build probes its sources (and when the
  app renders it): the durations are scaled, then the title points at the
  render for those durations and its chapters move to the new starts. In
  the project file the durations stay what the author typed: proportions.
* The project's check that every picture outlasts the cross-fade is left
  to the fitting for such shows: it keeps each picture 0.1 s longer than
  the fade.
* Several pieces of music are each resampled to one format and joined with
  concat before the usual trim and fade-out.

## 63. Sources used as they are (`transcode: false`)

* The picture is copied (`-c:v copy`) into the DVD program stream; the
  sound still goes through the title's audio settings, so tracks, LPCM
  framing and 5.1 work as for any title. The check before building lists
  every reason a file does not qualify (codec, frame size including 704,
  frame rate or NTSC film, aspect, bitrate) instead of encoding anyway.
* The title keeps its own video rate in the disc plan (the stream's rate,
  else the file's), so the other titles share what is left.
* Chapter cells can only start on the copied GOPs, so a chapter starts at
  a key frame of the source rather than exactly at its time. Blu-ray needs H.264 and
  encodes such titles anyway (with a warning); an H.264 source that already
  is Blu-ray video is copied there (§77).

## 64. Slideshow transitions

* Every change between two pictures is either an ffmpeg xfade transition
  (cross-fade, dissolve, through black / white, wipes, slides, circles,
  radial, pixelate: all in ffmpeg 4.4 and later) or a cut (concat). A
  picture runs on for the transition's length only when a transition
  follows it, so the starts (chapters) stay the sums of the durations.
* `random` draws a kind for each change from a generator seeded with the
  number of pictures and the change's place, so a build (and its cache
  key) is the same every time.

## 65. Blu-ray pop-up menus

* The remote's Menu key has no per-title target on Blu-ray, but its
  Pop-up key opens the pop-up menu carried in the playing clip. So a
  title's `remote_menu` becomes its pop-up: an Interactive Graphics stream
  with a pop-up composition (user interface model 1) muxed into the
  title's clip, as libbluray reads it (ig_decode.c, graphics_controller.c).
* The video under a pop-up is the title, so the buttons must carry their
  own look: the menu is drawn on a transparent picture (no background;
  shapes overlaid, as drawbox leaves the alpha alone), each button's area
  of it is the normal state, and the same with the highlight shapes
  painted over in the highlight / select colours are the selected and
  activated states. drawtext and overlay blend onto transparent black, so
  the colours are divided by alpha again first.
* All objects share one palette of at most 255 colours: the channels are
  cut to fewer bits until the colours fit (the rarest then go to their
  nearest kept colour).
* Only what lies inside the buttons' areas appears: IG objects belong to
  buttons, and a non-button object covering the rest would overlap them.
* Buttons that only change streams also close the pop-up (Pop-up Off).

## 66. Slideshows advanced by hand

* Every picture is rendered as a moment of video (1 s, a chapter of its
  own) and then held: on DVD its cell has an infinite still (`pause="inf"`,
  which the player's Next / Play ends); on Blu-ray each picture is its own
  play item with still mode "infinite". Pictures change with cuts (a
  transition cannot be held half way) and there is no music (it would
  stop at every picture).

## 67. Titles from sound files

* A source with sound and no picture is a title like any other: the
  picture is the title's `picture` (or black) given to ffmpeg as one more
  input after the sound ones (so the audio graph's input numbers stay as
  they are) and fitted like a video frame; its signature is part of the
  encode cache key. Menu thumbnails of such a title show the picture (or a
  black box).

## 68. Link transitions

* A button's `transition` video plays between the press and the link. On
  a DVD it is a menu PGC of its own after the menus' (titleset 1): the
  button only remembers itself and jumps there; the PGC has no buttons and
  its <post> is exactly what the button would have run (streams, override,
  entry button, link). Staying in the menu domain keeps a menu-to-menu
  dissolve seamless, leaves "last menu" on the menu whose button was
  pressed, and needs no register.
* On a Blu-ray it is a title of its own after the menus' titles, whose
  movie object plays it and then runs the button's commands; the button
  jumps to that title.
* One transition per (video, link, override, streams): buttons that do
  the same share it. Each such program carries its own copy of the video
  (dvdauthor writes a PGC's VOB each time), so the bitrate plan counts it
  once per program. The video is fitted to the disc's picture like a
  title and encoded with its sound (or silence) like a menu.
* Not allowed on stream buttons, Resume or Stop: there is nothing to lead
  into, and a Blu-ray title in between would lose what Resume resumes.

## 69. One menu bar, the page's

* The menus are a list in the page (`MENUBAR`, items are `COMMANDS`, with
  submenus). The browser draws it; Oncemore.app makes its native menu bar
  from the same list, which the page posts to it (WKScriptMessageHandler)
  whenever it changes: its language, what can be done now (greyed items),
  what is on (ticks). Before, the app's menus were written out again in
  Swift and drifted from the page's (no View menu, English only, items
  enabled that did nothing).
* Only keys with ⌘ or ⌥ become native key equivalents: a plain V, T, Space
  or Delete in a menu would take the key from the page's text fields. The
  app keeps a few items of its own: New / Open project (the system's
  panels), Undo / Redo / Cut / Copy / Paste / Select All (they also work on
  text in fields; on objects the page gets the copy / cut / paste events),
  and the window items.
* Opening another project switches the folder the running server works on
  (`App.open`) rather than starting another server: one process, one
  token, and it works the same in a browser and in the app. Nothing
  switches while a build or transcode runs. The recent list lives with the
  user's settings (`ONCEMORE_CONFIG`, else Application Support / XDG config),
  never in a project.
* Save as copies the project folder (the project and its media) without
  what can be made again (output, caches, backups), then works there; the
  original stays as it was last saved. A project is a folder, so a copy of
  the project file alone would point at media it does not have.
* Exports (a menu or a frame as a picture, subtitles as SubRip) are written
  into `exports/` in the project folder, never over an earlier one: a page
  cannot save to an arbitrary place on disk, and the folder is where the
  person looks for the project's files anyway (Reveal shows it).

## 70. Remote keys turned off

* A title or a menu lists the remote keys it turns off by name
  (`prohibit`), the same names for both formats; each name stands for the
  user operations a player checks for that key (the Menu key is the root
  menu call and the other menu calls on a DVD, menu call and pop-up on a
  Blu-ray; the number keys are title, chapter and time play / search).
* dvdauthor writes no prohibited user operations, so the IFO files (and
  their .BUP copies) are patched after it: the 4 bytes at offset 8 of the
  title's program chain (one per title, in titleset order) and of the
  menu's (by menu number, with its loop program when the intro is apart).
  A title without number keys also says so in the title search table
  (UOP 0 and 1), which some players check before the program chain.
  Patching what dvdauthor wrote, at known offsets of the IFO tables, keeps
  dvdauthor as the author of everything else.
* On a Blu-ray the masks are written with the playlists: a title's or a
  menu's for its whole playlist; in a playlist or play all, each play item
  carries its own title's.
* The project names keys, not operation numbers: the person thinks "this
  notice cannot be skipped", and the same project builds both formats.

## 71. An MCP server for AI assistants

* `oncemore mcp` speaks the Model Context Protocol over stdio, written with
  the standard library (JSON-RPC, one message per line), like everything
  else at runtime: no SDK to install or keep up with.
* Both protocol eras: revision 2026-07-28 (every request carries its
  version and capabilities in `_meta`; `server/discover`; results say
  `resultType`) and the earlier revisions that open with `initialize`
  (2024-11-05 to 2025-11-25), which most clients still use.
* The tools are thin: they run the CLI's own commands (validate, simulate,
  preview-menu, import-psd, doctor) with a reporter that collects their JSON
  events, and the GUI server's App for saving (backups) and builds (one at a
  time, in the background, followed with build_status). An assistant gets
  exactly what the CLI and the app do, and nothing is implemented twice.
* Every tool names its project folder: no call depends on an earlier one
  (the protocol is stateless; a build job id is an explicit handle).
* A project is checked before it is written; an invalid one is refused with
  its issues as a tool error, which an assistant reads and corrects.
* Only folders inside the allowed roots (`--root`, default the home folder)
  are read or written; media are copied in, never linked from elsewhere.
  stdout carries protocol messages only: anything else that would print is
  sent to stderr.

## 72. Hardening from a code review

An outside review pointed at the parts most likely to break: Blu-ray
navigation, the encode cache, clip and slideshow timelines, and the app
server's resources. Each point was checked against the code, a test was
written that fails before the fix, and then the fix:

* **Blu-ray stream links.** A button that picks an audio or subtitle stream
  and plays a title set the stream, and then the title's start set its
  default subtitles over it. A register (5) now says "streams were just
  chosen"; the title start sets its defaults only when it is clear, and
  clears it. The registers in use (5 of 4096 general purpose) leave room.
* **`scan_m2ts`.** A packet whose PES header does not fit, or without a PTS,
  is not a key frame; a stream with no key frame is refused (an EP map
  pointing at nothing makes players seek wrong) rather than indexed.
* **Cache keys.** A menu's key covers what each thumbnail shows, not just
  the title's first file. The code hash covers every module that shapes an
  encode. Entries are written to a file of the writer's own and moved into
  place, so two builds storing one entry cannot mix. `--no-cache` means
  "encode again", so its results replace the old entries. Sources are still
  known by path, size and modification time (a hash of every source would
  read gigabytes before each build); a file replaced by one of the same
  size and time (`cp -p`) needs `--no-cache` or `oncemore clean`.
* **Frames.** Every place that turns a time into a frame uses one rule
  (the first frame at or after it, with a thousandth of a frame of slack):
  times are kept to the microsecond, and at 29.97 fps that rounding alone
  pushed a clip's chapter one frame late.
* **Chapters before lengths.** A title made of clips has a chapter at every
  clip, but the clips' lengths are known only when their files are read,
  after the project is checked. The number of chapters is known before
  (one per clip), so links and chapter menus are checked against it; the
  times are filled in later, and thumbnails that follow a chapter's start
  (rather than a time given in the project) move with them. Slideshows
  fitted to their music do the same.
* **Slideshow frames.** Each picture was rendered for a whole number of
  frames on its own, which adds up: a hundred five-second pictures at
  29.97 fps ended half a second late, with chapters a picture early. Each
  change is now on the frame nearest its time, counted from the start.
* **A picture used as it is** (`transcode: false`). The check now also
  refuses 4:2:2 MPEG-2, groups of pictures longer than DVD allows (read
  from the first minute's packet flags, nothing decoded), a VBR stream
  whose file rate shows it is over 9.8 Mbit/s (such a stream does not say
  its own rate), and a picture and sound that together pass the
  10.08 Mbit/s a player reads; it accepts half D1 (352 wide), which is
  DVD video. 23.976 film was accepted but went on the disc without
  pulldown flags, which dvdauthor marks as no DVD frame rate; it now gets
  them, as an encoded film does.
* **"The last menu" from another titleset.** The route back goes through
  the VMGM, where "no menu" (0) means the Title key, so a title in the
  second titleset that ended on "the last menu" before any menu was shown
  played what the Title key plays. It now asks for the Menu-key menu (or
  the first) there, as the simulator always did.
* **Subtitle colours.** A title's palette was counted with the subtitle
  style's colour even when every cue has its own, which refused subtitles
  that fit; it now counts the colours cues are drawn in.
* **Checked and fine.** The disc image writer splits files into extents
  under 1 GiB and was read back by libudfread across 1, 2 and 3 GiB and
  past 4 GiB, with non-Latin, long and punctuated names and deep folders;
  a name outside Unicode's first plane (an emoji) stays written as a
  surrogate pair, as decided for the writer (readers show it as two
  unknown characters, and libudfread cannot open it by that name).
* **App resources.** Previews are made two at a time (each is an ffmpeg);
  frames and waveforms are kept up to 64 MB, the oldest dropped first;
  finished jobs past the last 20 are forgotten; the state names the running
  job, so a page opened again follows it, and a page stops following a job
  the server no longer knows. Builds still cannot be cancelled from the
  page: stopping dvdauthor or a burn halfway leaves files a person must not
  mistake for a disc, so it waits for a design of its own.

## 73. Guides, rotate and flip

* Guides belong to a menu (`menus[].guides`), at pixel positions of its
  720-wide grid, as a Photoshop document keeps them, so a menu made from a
  file brings the file's guides (image resource 1032, in 1/32 pixel; a file
  without any keeps the menu's own). They are for the editor only.
* A guide is drawn twice: its line over every object (it takes no clicks)
  and a band to grab it under the objects. An object placed on a guide,
  the usual reason for having one, stays clickable where it covers it; the
  guide is grabbed anywhere it shows.
* An object's turn is stored as degrees clockwise about its centre and a
  flip made before the turn, the order a CSS transform and the renderer
  both apply. Object > Flip works on the screen's axes, so flipping a
  turned object also turns it the other way (a mirror image of a turn is
  the opposite turn of the mirror image).
* The renderer draws a turned object alone on a clear layer, cuts a square
  around its centre big enough for any angle, mirrors and turns it there,
  and lays it back: one way for texts, rectangles, pictures and buttons, on
  DVD and Blu-ray (whose menus are scaled copies of the same objects).
  Turning happens in square display pixels, as the person sees the menu,
  not in the DVD's narrow storage pixels.
* A turned button's highlight is its usual highlight (glyphs and underline,
  frame or picture shape) drawn on a layer and turned the same way by
  ffmpeg, so the lit area is exactly the turned button; its area on the
  disc is the box around it. A thumbnail does not turn with its button:
  the frame of a video still is not a design element, and its highlight
  frame stays with it.

## 74. Subtitle text scripts

* A text script (number, start and end timecode, text, more lines of text
  after it) is used as a subtitle track as it is, like the other formats,
  not converted on import: the file stays the one the subtitler delivered,
  and a corrected script replaces it. The app's subtitle editor shows it
  and converts it to SubRip when it is to be edited.
* Its timecode is the disc's: `hh;mm;ss;ff` is always NTSC drop frame (the
  semicolons say so); `hh:mm:ss:ff` counts frames of 30 on an NTSC disc and
  25 on a PAL one. A time with milliseconds (`hh:mm:ss,mmm`) is read too,
  since subtitle tools write that as well and it cannot be mistaken.
* "Relative" timecode, a script timed against a source that starts at
  01;00;00;00 and the like, is a track's `offset`, taken off every
  subtitle when the disc is made, for every subtitle format. The file is
  not rewritten, so its times still match the source's timecode sheet.
  Converting such a track to SubRip writes the times as the title shows
  them and drops the offset.
* Exporting a text script writes NTSC drop-frame timecode on NTSC discs
  (the semicolon form) and frames of 25 on PAL ones. A script has no
  position or colour, so those are not written.
* Show chapter names is a view setting of each open timeline, not part of
  the project.

## 75. Button numbers

* A button's number is its place in the menu's list: renumbering a button
  moves it there and the others close up, so numbers always run 1, 2, …
  without gaps, as a disc needs them. The ids (what links and the default
  button name) do not change.
* The offset is the menu's (`button_offset`), as on a disc: a DVD keeps one
  "button offset number" per highlight, in every navigation pack of the
  menu. dvdauthor writes 0 there, so the menu VOB is patched after it: each
  navigation pack names its VOB and cell (in its DSI), and the IFO's menu
  program chains name theirs, so only that menu's packs change.
* A Blu-ray button carries its own number for the number keys (its numeric
  select value); oncemore wrote none before, so number keys did nothing on
  a Blu-ray menu. It is now the button's place plus the offset.
* What a number key does differs: a DVD player selects and runs the button
  (libdvdnav has a call for just that); libbluray only selects it (and runs
  it if it runs on selection), one digit at a time. The simulator does as a
  DVD does; the app's preview takes two digits typed together, as players
  do.

## 76. DTS sound

* DTS is copied, never encoded: ffmpeg's DTS encoder is experimental, and
  the authoring apps this follows passed DTS through too. So `codec: "dts"`
  means the copy (`passthrough` is implied; `false` is refused), clips are
  refused (their sound is joined, so encoded), and the build checks that
  each track's stream is 48 kHz DTS with the channels the title declares
  (5.1 unless told; titles are grouped into DVD titlesets by them).
* The copy goes through ffmpeg's `dca_core` filter: plain DTS passes
  unchanged (the tests compare the stream's bytes), and a DTS-HD source
  gives its DTS core, which is what a DVD takes and what a Blu-ray's
  "DTS" stream type (0x82) means. DTS-HD as such would need its own stream
  types and is not offered.
* Its bitrate is the source's (1536k budgeted until measured); a DVD takes
  DTS up to 1536 kbit/s, so a higher rate is an error there.
* A DVD player need not decode DTS (the DVD format asks for an AC-3 or LPCM
  track alongside it), and oncemore keeps one format for all of a title's
  tracks, so a DVD title with DTS gets a warning. Blu-ray players decode the
  DTS core, so there is none there.

## 77. H.264 used as it is on a Blu-ray

* `transcode: false` already meant "this picture is ready for the disc" for
  a DVD; on a Blu-ray it now means the same for H.264 (it used to be
  ignored there, with a warning). A picture that does not qualify is still
  encoded, with a warning naming every reason: a project made for a DVD
  with MPEG-2 sources keeps building as a Blu-ray.
* What is checked is what ffprobe and the stream say: High or Main profile
  up to level 4.1, 4:2:0, 1920x1080 with square pixels, a rate oncemore
  writes (23.976 progressive; 25 and 29.97 as 1080i), a key frame at least
  every second (the entry points and chapters need them), at most
  40 Mbit/s. 1080i needs a stream coded for fields, which ffprobe does not
  tell (a progressive picture coded as 1080i reads "progressive"), so the
  sequence parameter set's frame_mbs_only_flag is read. What is not checked
  (slices per picture, the buffer model, B-pyramid) is left to the encoder
  that made the file.
* An MP4 or MKV keeps the parameter sets aside and the SEI in the pictures;
  ffmpeg's conversion to a stream put them after the SEI, one even before
  the access unit delimiter. ffmpeg's own decoder then complains about a
  buffering period naming an unknown SPS, and a Blu-ray stream wants
  AUD, SPS, PPS, SEI, slices. So the delimiters are dropped, the parameter
  sets put at the start of every key picture, and the muxer starts each
  picture with a new delimiter (`COPY_BSF`); the tests decode the copy to
  the source's very frames and read that order back.
* Chapters land on the copied key frames (at most a second off, as on a
  DVD), and the plan keeps the copied picture's rate so the encoded titles
  share what is left.

## 78. Image scripts

* Authoring tools take subtitles as pictures too: the same numbered script
  with a picture file in place of the text. oncemore reads it as a text
  script whose text is just a picture's name (relative to the script); a
  name with more text, or a second line, stays text, so a script can mix
  both.
* Pictures for subtitles are usually made with a flat background colour
  instead of transparency; one without any transparency has its top-left
  colour keyed out (ffmpeg's colorkey), one with transparency is used as
  it is.
* A frame-sized picture (480, 576, 720 or 1080 lines) is the whole frame,
  scaled to the disc's; a smaller one keeps its size in square pixels (on
  a DVD squeezed to its pixels, as the text is) and sits where text
  would, centred at the margin.
* Colours are the picture's own, reduced by keeping the commonest and
  giving every other pixel the nearest of them: three per picture on a DVD
  (the fourth is transparent), 255 with eight opacity steps on a Blu-ray.
  A DVD title's subpictures share 16 colours; text colours are checked
  before the build, pictures' only once they are drawn, so a title over
  the limit stops the build with the count.
* The app imports a script and its pictures together (several files): they
  land side by side in media/, which is what the script's names need.

## 79. The web version

* Authoring apps used to export the disc for the web as well. oncemore's is
  a static folder: `index.html`, a small player (`oncemore/webplayer/`,
  copied as it is) and `disc.js` with what the player needs to know. A
  script file rather than JSON so that `index.html` works opened from the
  folder (browsers do not fetch files from a file:// page).
* The menus are drawn by the same code as the disc's (MenuBuilder): the
  first frame scaled to square pixels, and the buttons' highlight shapes
  for all buttons on one transparent picture that the player clips to the
  selected button. A motion menu, or a still menu with sound, is an MP4 of
  one loop; the player loops it from the loop point and counts the loops.
* The titles are encoded with the Blu-ray path's inputs (clips, slideshows,
  music titles) into H.264 / AAC MP4 at 720 lines: what every current
  browser plays. Browsers switch sound tracks inconsistently, so only the
  first goes in, and DVD subpicture colours have no web counterpart, so
  subtitles are WebVTT text (picture subtitles are left out, with a
  warning).
* The player follows the rules of simulate.py (itself checked against
  libdvdnav on built discs), in JavaScript. The test builds a disc with a
  playlist, a transition and subtitles and presses the same seventeen keys
  in the simulator and in the player in a browser, comparing the domain,
  menu, button, title and chapter after each.

## 80. Closed captions

* A DVD carries line-21 captions inside its video: user data after every
  GOP header ("CC", then a word pair per field for each of the GOP's
  frames), which the player sends to line 21 of its analogue output or
  decodes itself. ffmpeg's encoder writes captions only in the ATSC form,
  from captions it decodes; so the title's picture goes to an elementary
  stream (the path soft pulldown already took), the user data is inserted
  after each GOP header, and the stream is muxed with the sound. The
  titleset's video attributes say "line 21, field 1" (dvdauthor's
  caption="field1").
* An .scc file is the format caption tools write: CEA-608 byte pairs
  with a timecode, used as they are. Anything else is read as subtitles
  and made into pop-on captions, the usual way for prerecorded video: each
  is loaded into the hidden memory after the previous one went up (its
  "end of caption" swaps the memories), shown at its start and erased at
  its end; one with too much text to load in time is shown late, with a
  warning. The basic character set is ASCII with a few accented letters;
  anything else becomes a space (with a count in the warnings).
* Captions follow frames at 29.97 per second. A film title with soft
  pulldown has 23.976 coded pictures, two or three fields each, which the
  DVD form counts differently, so it is refused rather than mistimed.
* The tests read the captions back with ffmpeg's own decoder (lavfi's
  subcc on the built VOB): the text, and the times to within a GOP, since
  the decoder takes a GOP's captions at its start.

## 81. My styles

* The Library already had built-in text looks (outline, shadow). Authoring
  apps also keep the user's own: save the look of an object, give it to
  others, in any project. oncemore's styles live next to the user's menu
  templates ($ONCEMORE_STYLES, or "styles" beside the template library),
  one folder each with its properties and a copy of its font, so a style
  keeps working when the project it came from is gone.
* A style is the look only: font, size, colour, outline and its width,
  shadow and its offset. Applying it replaces those on texts and buttons
  (properties the style does not have are cleared, so the result is the
  style, not a mix); a shape has only a colour and takes that. The font is
  copied into the project's media/ the first time, reused after, and a
  different file of the same name is kept with the style's beside it.

## 82. The layer break

* A dual-layer DVD-Video is written opposite track path, and the player
  jumps between the layers once; the picture may hold still for a moment
  there, so authoring apps let the author place it, at a chapter. oncemore
  takes `disc.layer_break` (a chapter, or auto: the first one past the
  middle of the disc) and only for DVD9.
* The rules: the break is on an ECC block (16 sectors), the first layer is
  at least as large as the second, and no larger than a layer of a DVD-R DL
  (2,085,856 sectors, half its 4,171,712; a DVD+R DL layer is a little
  larger, so this fits both). The chapters and their sectors come from the
  IFO files (the titles' chapter table, their program chains' cells, the
  title VOBs' place in the titleset), read from the image itself, so images
  from any ISO tool are checked the same way.
* A chapter's sector depends on everything before it, which dvdauthor
  decides. Rather than pad the video, the built-in writer moves the whole
  of VIDEO_TS by up to 15 sectors: the IFO addresses are relative to
  VIDEO_TS.IFO, so nothing inside changes, and the chapter lands on an ECC
  block. Images from other tools are taken as they are; a chosen chapter
  that does not fit is an error that says to use the built-in writer or
  another chapter. With auto and nothing that fits, a warning: the burner
  then folds the disc in the middle, as it did before.
* The sector goes to growisofs (`-use-the-force-luke=break:N`). hdiutil has
  no such option, so on macOS the burn warns and leaves it to hdiutil.
  `oncemore burn` finds the break in the image when it is not given one.
* A real DVD-9 image is over 4.38 GiB; the tests build the small sample
  disc as if a layer held one sector, check that every chapter sector is a
  navigation pack, that the break is on an ECC block, and that libdvdnav
  still plays the moved image.

## 83. Paragraphs

* Menu text was one line per text. A description, credits or a list of
  extras on a menu is several lines, lined up the same way, so a text can
  hold newlines, with `align` (left, centre, right) and `line_spacing`
  (pixels added between the lines). x is still the left edge of the whole
  paragraph, so changing the alignment moves the lines, not the paragraph.
* The menus are drawn with ffmpeg's drawtext, which takes the lines as they
  are (`line_spacing`) and lines them up within the paragraph with
  `text_align` (ffmpeg 6.1 on). With an older ffmpeg the paragraph is drawn
  left-aligned, with a warning, rather than measured and drawn line by line.
* Only texts: a button label stays one line, since the button's highlight
  is cut from the label's own pixels and the remote moves between labels.
* The tests draw a long line over a short one and check where the short
  one's pixels are for each alignment, and that the spacing moves the
  second line down by as much.

## 84. Menus with pages

* A menu of many buttons (a long list of extras, a scene index) is spread
  over pages that the viewer turns with a button. A menu gets `pages`, and
  each of its buttons, texts, rectangles and pictures a `page`, or none:
  then it is on every page (a heading, a background shape, the buttons that
  turn the pages). Buttons go to another page with `page:next`,
  `page:prev` or `page:<n>`; next from the last page goes to the first,
  and prev from the first to the last, so one NEXT / PREV pair on every
  page is enough.
* On the disc each page is a menu of its own, `<id>~<n>` after the first
  (the menu's id is page 1, so every link to the menu still opens it
  there). The pages are expanded when the project is read, so the DVD,
  the Blu-ray, the web version, the simulator, the flowchart and the
  checks all see ordinary menus and need nothing of their own. `~` cannot
  be in an id a project gives, so a page never clashes with a menu.
  `menu:<id>:<button>` opens the page that holds the button.
* Blu-ray menus could hold the pages in one interactive composition
  (pages of one IG stream). The menus are separate titles here, as on the
  DVD: turning a page restarts the menu's background, which a menu whose
  pages share a still picture does not show. One page per title keeps the
  Blu-ray writer as it is; pages within one composition can come later
  if a menu needs them (a moving background that should not restart).
* A page's buttons are numbered on their own (the remote's number keys,
  `button_offset`), the default button is used on the page that has it,
  and a button may only route to buttons of its page or of every page.
* In the editor the viewer shows one page at a time, with a page strip in
  its bar; Menu > Add new page makes the next page with a BACK button (and
  a NEXT where the page before has none; the first time, the menu's
  buttons become page 1's); Delete page removes the page shown and what
  is on it alone. New objects go on the page shown; Properties > Page
  moves one to another page or to every page.
* Menus from a Photoshop file with a layer group per page are not done
  yet: each page there has its own artwork, which needs a background per
  page.

## 85. Random and shuffled playlists

* A playlist can play its items shuffled (each once, in a random order) or
  at random (as many items as it has, each picked at random, so one can
  come twice and another not at all), as the classic apps' chapter
  playlists did on Blu-ray and the web; a DVD plays them as listed, as
  they did there too (with a warning when one is set).
* The Blu-ray format has its own playlist playback types for this, but
  libbluray (and so VLC, mpv and Kodi) reads them and plays the items in
  order anyway, so the disc does it with commands, which every HDMV player
  runs: each item becomes a playlist file of its own (after the titles'),
  and the playlist's movie object counts the items played, picks one with
  the random-number command (Set RND), plays it, and goes again until it
  has played as many as there are; for shuffle it keeps a register per
  item and picks again when the item was played already. Then the
  playlist's end action, as before.
* The web version shuffles or picks in the player the same way.
* The tests read the object's commands, and play discs built both ways in
  libbluray from first play: shuffle plays the three items once each,
  random three items from them. libbluray seeds its random numbers from
  the clock, and the orders seen differ from run to run.

## 86. Slideshows of more than 99 pictures

* A slideshow takes up to 999 pictures, as many chapters as a Blu-ray
  playlist can mark. A DVD title has at most 99 chapters, so there the
  pictures after the 98th are part of chapter 99, with a warning, as the
  classic apps did; a slideshow advanced by hand has a chapter (and a
  still) per picture, so on a DVD it is refused past 99.
* The slideshow is drawn by one ffmpeg graph with every picture an input
  of its own, which does not scale to hundreds (open files, memory). A
  show of more than 60 pictures is drawn in pieces of 60: each piece
  begins where the transition into its first picture ends (the piece
  before draws that, with the start of the picture), and the pieces are
  joined frame by frame into the same lossless video. Joining them by
  stream copy (the concat demuxer) put frames out of place, so they are
  decoded and joined by the concat filter, FFV1 again.
* The tests draw a show of 13 pictures at once and in pieces of 4, with
  cross-fades, cuts across the joins, random transitions and pan & zoom,
  and compare every frame (framemd5): they are the same. A 120-picture
  show built as a DVD has 99 chapters (libdvdnav) and as a Blu-ray 120
  (libbluray).
* That test found pan & zoom pictures one frame short each: zoompan makes
  its frames at the disc's rate already, and the fps filter after it
  dropped the last one. It is left out after zoompan now.

## 87. The bit budget

* The size estimate was one number. The classic apps showed where the
  space goes, so the plan now keeps its parts: each title (its length,
  video rate as planned, audio rate, and bytes with the packet overhead),
  the menus, the disc's own files (the IFO reserve) and what is left.
  The parts add up to the estimate the plan already made, so the bar and
  the number agree.
* On a Blu-ray the pictures are encoded at a constant quality up to a peak
  rate, so a title's part is the most it takes, not what it will take.
* Check Project shows a bar of the whole disc (titles in turn, menus, disc
  files) and a table; `oncemore validate` prints each title's rates and
  size, and the free space. Changing a title's bitrate (Properties) and
  checking again shows the effect before anything is encoded.

## 88. The media cache folder

* The media cache was always `<project>/.oncemore-cache`. Encodes of long
  titles fill a project's drive, so the classic apps let the cache live
  anywhere; now Preferences > Media cache (or ONCEMORE_CACHE) chooses a
  folder, kept in this computer's settings (settings.json next to the
  recent projects list), not in the project.
* Each project gets its own folder in it, named after the project folder
  with a hash of its full path: two projects of the same name do not
  share one, and `oncemore clean` still removes one project's cache only.
  (The cache keys are content keys, so sharing would be safe; keeping
  them apart keeps clean and the sizes simple.)
* Everything that writes to the cache asks settings.cache_dir: encodes,
  slideshows, joined clips and the editor's playback copies. A slideshow
  fitted to its music used to find the project from its render's path
  (three folders up); it now keeps the render's folder, wherever that is.

## 89. Chapters at scene changes

* Chapters usually go where the scene changes. ffmpeg scores how much each
  picture differs from the one before (the select filter's scene score,
  0 to 1); the pictures over a threshold are cuts. It runs on a 320-wide
  copy of the picture, which is enough to see a cut and much quicker.
* Sensitivity low, medium and high are thresholds 0.5, 0.35 and 0.2. Cuts
  closer than a gap (10 s by default) to the one kept before, or to the
  start, are dropped, so a flash or a quick montage does not become a run
  of chapters.
* A title made of clips is looked at clip by clip (only the part of each
  file it uses), and the cuts are placed on the title's time line. The
  dialog finds them first and says how many chapters that makes; OK puts
  them in, replacing the chapters there are or adding to them, as Add
  chapter points at intervals does.
* `oncemore scenes` lists them for a file; the editor's server has
  POST /api/scenes.

## 90. Bold, italic, letter spacing and kerning

* drawtext draws one font file. Bold and italic text is drawn with the bold
  or italic face of the font's family, another file: oncemore reads the
  family name and the weight and italic bits (the `name` and `OS/2` tables)
  of the fonts next to the chosen one and of the family's installed fonts
  (fontconfig), and picks the face. A family without that face is an error
  at the media check that says which face is missing; the editor greys out
  Bold or Italic for such a family. Making a face up (drawing over itself,
  slanting) is left out: it never looks like the real one.
* drawtext has no letter spacing, and kerns by itself. With letter spacing,
  or kerning off, the characters are drawn one by one: each where the
  font's advances put it (`hmtx`), plus its kerning pairs when kerning is on
  (the `kern` feature of `GPOS`, PairPos formats 1 and 2, or a `kern`
  table), plus the spacing. Every character sits on the baseline drawtext
  gives the whole text: the first line's top at y, its baseline that line's
  ascent below, and the lines a pitch apart, both read off two small
  renders. So a text drawn one by one with no spacing lands where drawtext
  draws it (the same box, tested). Characters drawn alone are not shaped
  together: scripts that join their letters should keep spacing 0 and
  kerning on.
* Letter spacing is in pixels, like line spacing; Blu-ray menus scale both
  with the text. A saved style carries the four, and the bold or italic
  face file with its font.
* The editor's stage loads the face file when it is in the project
  (otherwise the browser makes one up) and uses CSS letter-spacing and
  font-kerning. Font names in the stage's style attributes are now in single
  quotes: in double quotes they cut the attribute short, and a text with its
  own font lost its font, alignment and outline on the stage.

## 91. Button highlights: own pixels, frame, line or a drawn shape

* A button's highlight is one of four styles, for text and image buttons
  alike: `shape` (its own pixels: the letters, or a picture's opaque
  pixels), `frame`, `underline` (text buttons) or `drawn`. Text buttons kept
  their look (letters and a line under them) as the default, image buttons
  theirs (a frame), so no project changes.
* `drawn` is a rectangle or an ellipse on the 720-wide grid
  (`highlight_area`), filled or a 3-pixel outline like the frames. It is the
  whole highlight and the button's area (what the remote's arrows and a
  pointer go by), the way a highlight layer drawn in an image editor is. An
  ellipse is made as rows of runs, not by ffmpeg, so DVD, Blu-ray (scaled
  with the menu) and the web version get the same shape. A turned button's
  drawn highlight stays as drawn: the person drew it where it is.
* A highlight picture (`highlight_image`) and a drawn highlight are one or
  the other; the editor clears one when the other is chosen. Moving the
  button (drag, arrows, align, duplicate, X/Y) moves its drawn highlight
  with it; dragging the dashed shape itself, or its corner, moves or sizes
  only the highlight.

## 92. VIDEO_TS is written by vtskit, not dvdauthor

* The IFO files, the navigation packs, the menus' button subpictures and
  highlight information and the titles' subtitle streams are written by
  oncemore's copy of [vtskit](https://github.com/kajisho5/vtskit)
  (`oncemore/_vendor/vtskit`, LGPL-3.0-or-later, by the same author), so
  dvdauthor and spumux are no longer needed. vtskit writes what dvdauthor
  wrote, byte for byte where it can be compared (its tests do), and plays
  back the same under libdvdnav; it also writes what dvdauthor cannot
  (angle blocks).
* The navigation keeps dvdauthor's command language: `author.py` writes
  the same texts as before (`g1 = 1; call menu entry root;`) and
  `vtskit.lang` compiles them for the domain they run in, to the commands
  dvdauthor compiled. The whole description is still put together as
  dvdauthor's XML, kept in the work folder as `navigation.xml`: a readable
  record nobody runs. Buttons of several commands, the pads for jumps into
  another titleset's chapters (what dvdauthor called jumppads, built here
  from `vtskit.lang.Disc.vmgm_pads` / `vts_pad`) and the default `exit`
  of a menu without post commands all come out as dvdauthor's did.
* `videots.py` turns the project into vtskit's titles and menus: the
  menus' buttons from `menu.py`'s layout (areas, arrow keys, the shapes
  that light up as the overlay), the colours converted to Y/Cr/Cb as
  spumux converted them (alpha >> 4 is the contrast), the remote keys a
  title or menu turns off and the menus' button offsets written straight
  into the IFOs and navigation packs (no patching afterwards), a title's
  stills and cell commands as before.
* Subtitles: `subtitles.stream_xml` still renders each cue to a 4-colour
  PNG and writes the stream's XML (the same record as before);
  `mux_streams` reads them back and muxes them with `vtskit.subtitles`,
  which places each unit where spumux did and writes the same bytes. The
  title's 16-colour palette is gathered from the cues' PNGs in the order
  the colours are first used and given to the title's program chain.
* A menu's cached stream no longer carries its subpicture (vtskit adds it
  when the disc is written), so the encode cache's version went to 2.
* Still from the tools: ffmpeg/ffprobe, and an ISO tool if the built-in
  writer is not wanted. libdvdnav stays a test-only dependency.

## 93. Multi-angle titles

* A title's `angles` are more video files of the same scene; the source is
  angle 1. dvdauthor could not write angle blocks; vtskit interleaves them
  (units of about a second, each angle's VOBUs in turn) and points every
  unit at the next unit of every angle, so a player switches without a
  break and a jump lands in the right angle.
* The angles must line up VOBU for VOBU, so each is encoded exactly as the
  title is: the same bitrate, frame rate, GOP grid and chapter key frames,
  the title's own sound tracks (so the sound does not jump when the picture
  does), and cut to the title's length and to exactly as many pictures as
  the title's stream has (vtskit refuses angles whose GOPs or lengths
  differ); a shorter angle is refused at validation. (ffmpeg 8 stamps a
  PTS on the first picture of a packet only; vtskit times the others from
  their display order, else the last picture went uncounted and the two
  streams seemed a frame apart.) Subtitles are muxed into every angle's stream, so they stay
  on when the angle changes.
* Angles are DVD only (a Blu-ray build warns and leaves them out), and a
  title made of clips, a slideshow, or one whose picture is copied as it is
  (`transcode: false`) cannot have them. Each angle is encoded and cached
  as a title of its own (`<id>-angle2.mpg`, ...).

## 94. Sources with a variable frame rate

* Phones and screen recorders write video whose frames come at uneven
  intervals. A tool that lays such frames end to end at the disc's fixed
  rate puts the picture out of step with the sound, more and more as the
  title goes on; it is a long-standing complaint about the classic apps
  (forum threads on Blu-ray builds that lose sync, with workarounds and no
  fix).
* oncemore needs nothing special for it: ffmpeg encodes to the disc's rate
  (`-r`) from each frame's own time, repeating or dropping frames where the
  intervals are uneven, and the sound is taken from the same source in the
  same run. `tests/test_vfr.py` holds it to that: a source whose frames come
  every 1/60, 1/30 and 1/20 s, with flashes and beeps together, built for
  DVD (NTSC and PAL) and Blu-ray; each beep must be within 40 ms (just over
  an NTSC frame) of its flash, with no drift from the first to the last. A
  copy made the naive way (every frame at a fixed 1/29.97 s) is already
  110 ms off 6 s in, so the test would see it.

## 95. Right click and modifier keys on a Mac

* A right click is the second button, or Control-click on a Mac (a
  one-button mouse; a trackpad's two-finger click already comes as the
  second button). It opens the shortcut menu of what is under it and
  selects that unless it is already in the selection. It never adds to a
  selection, takes from it, starts a drag, seeks the timeline or moves a
  guide, a splitter or a chapter mark. Before, Control-click on a Mac was
  read as a click to add to the selection, and the menu that followed
  acted on that changed selection.
* Adding to a selection is Shift-click, and ⌘-click on a Mac or Ctrl-click
  elsewhere, as in the classic apps and the Finder. The "mod" of shortcuts
  is ⌘ on a Mac and Ctrl elsewhere. On a Mac, Control is a key of its own,
  so Control+D does not duplicate.
* In the Mac app, a right click where oncemore has no menu shows nothing,
  not the web view's Reload / Back menu. Text fields keep their own menu
  (Copy, Paste). A browser keeps its menu everywhere oncemore has none.
* `tests/test_rightclick.py` plays a Mac by giving the page a Mac platform
  and the events a Mac sends for Control-click (pointerdown with Control
  and the first button, then contextmenu).

## 96. Dragging and dropping as the classic apps' help describes it (1)

The help of the classic authoring apps lists what a drag does with each key
held. oncemore follows it where it has the same objects:

* **Assets onto a menu** (from the Project panel):
  * A video makes a title, and a button for it where it lands. On a button,
    that button plays the new title. With Alt (⌥), it is the menu's motion
    background and no title is made.
  * A picture is placed where it lands. With Alt, it is the background (on
    an image button: that button's picture).
  * A sound is the menu's music.
  * A layered Photoshop file makes a menu from its layers.
  * A video made into a title this way takes its source's chapter marks,
    as "Title from file" does.
* **Chapters**: a chapter in the Timelines panel (or on the timeline) is a
  link source like a title. Drag it onto a button, or reach it with the pick
  whip. The Timelines panel keeps the last title opened while a menu is
  open, so its chapters are there to drag.
* **On the menu**:
  * A box dragged on empty space selects what it touches. With Shift, ⌘ or
    Ctrl held, it adds to the selection. A click on empty space clears the
    selection.
  * Alt-drag leaves the objects where they are and drops copies. Copied
    buttons get new ids and automatic routing.
  * Shift-drag moves only across, down or at 45°. Snapping then works only
    along that line, so the line stays straight.
  * Shift / ⌘ / Ctrl-click still adds to the selection or takes from it.
    Pressing on an object adds it at once, so a Shift-drag moves it with the
    rest; a click without moving takes a selected object out.
  * Before, Alt held while dragging turned snapping off. Alt is now the
    copy, so turning snapping off moved to ⌘ (Ctrl elsewhere). The help says
    nothing about a key for that; snapping is otherwise View > Snap.
* **Files from the Finder**: a layered Photoshop file dropped into the
  window becomes a menu, as it does in the classic apps. With Alt, it is
  only imported, as a picture.
* `tests/test_classic_drag.py` checks each of these in a browser. Playwright
  cannot hold Alt during its own drag, so those drops are sent as the
  browser would send them, with the key held.
* The rest is listed in the ROADMAP; the Timeline viewer and resize
  handles are §97.

## 97. The Timeline viewer's keys, and resize handles (2)

From the same tables of the classic apps' help ("Keys for working in the
Timeline Viewer", "Keys for working in the Menu Viewer"):

* **The current-time indicator** follows a click or a drag in the ruler or
  the picture track. Home goes to the start and End to the last frame. ← / →
  move one frame, and so does the wheel with ⌘ (Ctrl elsewhere). The wheel
  alone scrolls the timeline sideways.
* **Chapters and poster frames**:
  * Shift+8 adds a chapter. It is matched by the key, not the character,
    so it works on keyboards where Shift+8 is not `*`; the keypad's `*`
    still works.
  * ⇧* on the keypad or ⌘⇧8 / Ctrl+Shift+8 sets the poster frame of the
    chapter the indicator is in, as Timeline > Set poster frame does.
  * ⌘⌥-drag (Ctrl+Alt) from a chapter mark puts that chapter's poster
    frame where it is let go, inside the chapter. The mark itself stays.
* **Zoom**: ⌘. (Ctrl+.) and the keypad's + / − zoom the timeline. The help
  also gives ⌘, for zooming out. oncemore keeps ⌘, for Preferences, as every
  Mac app does, so the keypad − and the zoom buttons are how to zoom out.
* These keys are not in the menus (the help says the same of its tables).
  They are handled by the page, so the Mac app's menu bar does not see
  them.
* **Resize handles**: a single selected rectangle or picture shows eight
  handles. Dragging one resizes the object from the opposite side. With
  Shift it keeps its proportions; with Alt (⌥) it grows or shrinks around
  its centre. A turned object has no handles; its size is set in
  Properties. Text and buttons are sized by their type, which is not done
  by handles yet.
* Ripple delete (Shift+Backspace) and slipping a clip's sound (Alt-drag)
  have no counterpart. A timeline of clips is a list of parts of files
  (each with its own in and out) played one after another. There are no
  gaps to close, because removing a clip already closes up the rest, and
  each clip's sound belongs to its picture, so there is nothing to slip.
* `tests/test_classic_timeline.py` and `test_classic_drag.test_resize_handles`
  check each of these in a browser.

## 98. Flowchart drops, routing arrows, text in place and small keys (3)

From the classic apps' help ("Add elements to the Flowchart", "Set button
routing", and the keyboard tables):

* **Flowchart**:
  * A title, menu or playlist dragged in from the Project panel links by
    where it lands. On the disc, it is first play. On a title or playlist,
    it is that item's end action. On one of the buttons listed under a menu,
    that button plays it. On the menu itself, a new button for it goes under
    the last one. On empty space, nothing happens.
  * The pick whip drawn from one of those button rows links that button
    directly, without asking which.
* **Routing**: with routing shown, an arrow dragged onto another button
  sends that remote key there. It is stored in the button's `nav`, and so it
  is drawn solid, as one set by hand. The help also turns automatic routing
  off for the menu first. oncemore has no such switch: what is set by hand
  wins, and the rest stays automatic.
* **Text in place**: double-click a text, or a button's words, to type in
  it. Esc or a click elsewhere ends it and keeps what was typed; on a
  button, Enter ends it too. While typing, keys go to the text, so Backspace
  does not delete the object.
* **Show menu layers**: Ctrl + right click (⌘-Control-click on a Mac) lists
  the objects under the pointer, top first, to pick one that is covered.
* **Small keys**:
  * In the Project panel, when it is the panel in use, ↑ / ↓ go to the item
    above or below. A title, menu or playlist opens as it is reached, which
    is how a click works in oncemore; an asset shows its properties. Home /
    End scroll to the top or bottom.
  * A tool key (V, R, T, Z) held down for a moment chooses the tool only
    while it is held, then the one before comes back. A quick press keeps
    the new tool.
  * In the preview, Space plays and ⌘← / ⌘→ (Ctrl elsewhere) go to the
    previous or next chapter. The arrows alone still move between buttons.
* **Not taken over**:
  * The Direct Select (A) and Move (M) tools: they pick a single layer
    inside a button's layer set. oncemore's buttons are single objects.
  * Resizing the preview with ⌘= / ⌘−: the preview follows the window.
* `tests/test_classic_flow.py`, `tests/test_classic_keys.py` and
  `test_classic_drag` (routing arrow, text in place) check these in a
  browser.

## 99. Reordering by drag, and handles on text and buttons (4)

* **Reordering by drag**: a slideshow's slides, a timeline's clips, a
  playlist's items and a menu's layers can be dragged to a new place in
  their list, as in the classic apps' panels. ▲ / ▼ stay.
  * A row is grabbed by a part that is not a field or a button.
  * It lands at the place of the row nearest the pointer. Slides are a grid,
    so this works across as well as down.
  * The click that ends a drag does not also choose the row.
  * Layers move only among their own kind. Their order is the stacking
    order, and for buttons the order of the button numbers.
* **Handles on text and buttons**: a single selected text or button has
  four corner handles. Dragging one scales the object with its
  proportions: a text's or a word button's type size follows, and a picture
  button's width follows. The opposite corner stays put, or with Alt the
  centre does. Rectangles and pictures keep their eight handles (§97).
* **Selecting in a text**: while typing in place (§98), double-click
  selects a word and triple-click a paragraph, as the page does natively.
  The help's four and five clicks (paragraph, all) are not added: ⌘A / Ctrl+A
  selects all the text.
* `tests/test_classic_reorder.py` and `test_classic_drag.test_type_handles`
  check these in a browser.

## 100. Blu-ray at 720p, and AVCHD's 1440×1080 as it is

* A Blu-ray had one picture: 1920×1080, with 25 and 29.97 frames a second
  coded as 1080i. A 50p or 60p source (sports, games, phones) lost every
  other frame. `disc.bluray.video: "720"` (Build > Picture) makes the
  whole disc 1280×720 progressive at twice the disc's rate: 59.94 for
  NTSC, 50 for PAL. Film stays 23.976p. Every picture of a 60p source
  stays, and so does every field of a 1080i one: bwdif already gives a
  picture per field, and the rate filter keeps them all at 59.94.
* It is a setting of the disc, not of a title. Titles, menus, pop-up menus,
  subtitles and link transitions all use the same frame, so no playlist
  (Play All, chapter playlists) mixes 720p and 1080 pieces. Mixing
  resolutions inside one playlist is left alone: oncemore has not checked
  what players do with it.
* The codes in the clip and playlist files come from libbluray's
  `bd_video_format_e` / `bd_video_rate_e`, read in its `bluray.h`
  (code.videolan.org/videolan/libbluray): 720P = 5; 23.976 = 1, 50 = 6,
  59.94 = 7 (1080I = 4, 1080P = 6, 25 = 3, 29.97 = 4, as before).
* A 720p stream has no fields, so x264's fake-interlaced flag is only set
  for 1080i. A key frame still comes at least every second (60 pictures
  at 59.94).
* A picture copied as it is (`transcode: false`) may now also be AVCHD's
  1440×1080 H.264 with 4:3 pixels (at 1080i or 1080p, the same codes as
  1920×1080). On a 720 disc only 1280×720 at 50 / 59.94 (or 23.976) is
  copied; anything else is encoded, with the reason as a warning, as
  before.
* Still missing (ROADMAP): SD on Blu-ray (720×480 / 576), 24.000p, and
  MPEG-2 Blu-ray video.
* `tests/test_bd720.py` builds a 720 disc from a 59.94p and a 1080i
  source, with a menu, a pop-up menu and subtitles. It checks:
  * every stream is 1280×720 at 60000/1001;
  * each picture moves on from the one before (a 29.97 source shown twice
    alternates about 2 and 0.02 there; the test asks for more than 0.3);
  * the subtitles' composition is 1280×720;
  * libbluray reads the codes as 720p 59.94.

## 101. The disc's starting audio track, and subtitles off from the start

* A disc with several audio tracks played whichever the player picked (its
  language setting). An audio track marked `default` now starts the disc,
  as `subtitles[].default` already did for subtitles (§18). It is set once
  at first play (DVD: `audio = n` in the first-play program; Blu-ray: a Set
  Stream for the primary audio in the first-play object). A viewer who
  changes the track later, by remote or with a menu button, keeps it.
* Track numbers are the same on every title (§18), so the first title with
  a default track decides it, as for subtitles. One default per title.
* `disc.subtitles_off` starts a DVD with subtitles off (`subtitle = 0`)
  instead of the player's language choice. A subtitle track marked
  `default` wins over it. A Blu-ray title that has subtitles already sets
  its own default, or none, as it starts (§55), so a Blu-ray starts with
  them off either way.
* The simulator starts with the same streams.
* Still to come (ROADMAP): a menu's default button following the audio or
  subtitle track playing, streams per playlist item, and playlists inside
  playlists. The first needs the player's stream registers in a menu's
  commands; that is left until it can be checked against libdvdnav and
  libbluray.
* `tests/test_default_streams.py` checks the commands. It also builds a
  DVD read with libdvdnav (English audio, the second track, and subtitles
  off) and a Blu-ray read with libbluray (audio stream 2 before the title
  plays, no subtitles shown). The DVD check fails without the change.

## 102. More source formats: .m2v, .mp2, .mpa, .wma, .gif, .tga

The classic app's manual lists sources oncemore turned away or could not
read. ffmpeg decodes all of these; what was missing was in oncemore.

* **`.m2v`** (an MPEG-2 video elementary stream, often delivered apart from
  its AC-3) is a title's `source`, its sound in `audio_tracks`. Such a
  stream has no container, so two things read from the container are
  wrong or missing:
  * its length: ffprobe gives none. `encode.probe` then takes the end of
    the last packet (the larger of its pts and dts, plus its duration).
  * its rate: ffprobe's `avg_frame_rate` is the raw demuxer's default
    (25), whatever the stream says. For the raw formats (`mpegvideo`,
    `mpeg1video`, `h264`, `hevc`, `m4v`) `r_frame_rate`, the rate in the
    stream's own headers, is used.
* **`.mp2`, `.mpa`** (MPEG Layer II) and **`.wma`** are sound sources like
  any other and are made AC-3 (or the disc's codec).
* **`.gif`** and **`.tga`** are stills: menu backgrounds, slides, clips,
  the picture of a sound-only title and image-script subtitles. ffmpeg's
  gif demuxer has no `-loop`, so a looped still goes through the image2
  demuxer with the gif decoder (`tools.still_input`), which reads the first
  picture. An animated GIF therefore shows its first picture, as a still
  should. Browsers draw GIF but not Targa (nor TIFF in most), so the editor
  gets those as PNG from `/api/file`.
* **PICT** is left out: ffmpeg has no decoder for it.
* `tests/test_source_formats.py` builds a DVD from all of them (the `.m2v`
  with three separate tracks and a GIF image-script subtitle, a GIF menu
  background, a Targa and a GIF slide) and checks the streams, the length
  and the rate.

## 103. Typesetting menu texts: boxes, vertical text, underline

The classic app's manual describes paragraph text in a box, vertical text
and underline / strikethrough for Japanese menus. drawtext lays out one
line of characters left to right and nothing more, so oncemore lays the
text out itself (`oncemore/typeset.py`, `MenuBuilder._wrapped`,
`_vertical`, `_lines`) and hands drawtext lines or single characters.

* **Line breaks** (`width`, or `height` when vertical): a line may break at
  a space between words, between two Japanese or Chinese characters, or
  inside a word only when the word alone is wider than the box. A character
  that may not start a line (stops, closing brackets, small kana, the long
  vowel mark, iteration marks; JIS X 4051's line-start prohibited classes
  without the optional ones) takes the character before it to the next line
  (oidashi); an opening bracket at the end of a line goes down with what
  follows. There is no hanging punctuation (burasage) and no justification:
  the lines are left, centred or right as `align` says. Widths come from the
  font's advances and kerning pairs (`fontfaces.Font.offsets`), the same
  numbers letter spacing already uses.
* **Vertical text**: each line is a column, the first on the right. Each
  character is drawn alone in a square of the font size, centred across
  the column, letter spacing added down the column; columns are as far
  apart as the same text's lines would be across (line spacing added), so
  a vertical paragraph is as open as a horizontal one. drawtext cannot use
  a font's `vert` substitutions, so punctuation and brackets are drawn as
  the characters of Unicode's Vertical Forms and CJK Compatibility Forms
  blocks (︒ for 。, ﹁ for 「, ︱ for ー ...) when the font has them, and
  as they are otherwise. Small kana are moved by a tenth of the size to the
  upper right of their square, near where `vert` puts them in the CJK
  fonts tried (Noto Sans CJK); this is an approximation, not the font's own
  vertical glyph. Latin letters and digits stay upright, one per square.
  The square's baseline is 0.88 of the size below its top, the ideographic
  em box of CJK fonts (typo ascender 880 of 1000).
* **Underline / strikethrough**: a bar of the text's colour, a fifteenth of
  the size thick: under each line just below the baseline, or through it
  at 0.3 of the size above the baseline; in vertical text on the right of
  each column (the side Japanese puts a sideline on) or through its middle.
  The bar has no outline or shadow.
* **Formatting part of a text** (one word bold or coloured) is not done:
  a text has one style. It stays in the roadmap.
* The editor shows the same layout with CSS (`writing-mode: vertical-rl`,
  `line-break: strict` in a box of the text's width, `text-decoration`).
  The browser uses the font's own vertical glyphs and line-break rules, so
  small details can differ from the disc; the build is what counts.
* Blu-ray menus scale the box with the rest of the menu.
* `tests/test_typeset.py`: the line-break rules, the vertical forms, the HD
  box, ink measured on drawn menus (lines inside the box, a full-width bar
  under or through the letters, two columns of the right lengths, right to
  left), and the Properties fields and the stage in a browser.

## 104. Subtitle scripts as subtitling houses deliver them

The classic app's manual (pp. 136–138) names three script forms besides the
plain text script: the image script with a `Display_Area` and a `Directory`
line, the FAB image script, and scripts saved as UTF-16. oncemore read the
plain forms only.

* **Image script headers**: `Display_Area (left top right bottom)` before
  the first subtitle sets where every picture of the script is drawn;
  `Directory <path>` names the pictures' folder. The manual's path is
  absolute and written on the computer that made the script (a Windows
  `C:\...` path in its example), so it is tried first and the script's own
  folder after it; the GUI imports the pictures next to the script.
* **FAB image scripts**: one line a picture, `name start end left top right
  bottom`. Encore asks for the pictures' folder on import; oncemore takes
  them from the script's folder (the project keeps them together). A file
  name may hold spaces: the line is read from its end. A `.txt` script is
  a FAB script when its first line is in that form.
* **The place**: the numbers are frame pixels, 720 × 480 for NTSC and 720 ×
  576 for PAL in the manual; the picture is scaled into that rectangle (a
  delivered picture is usually that size already). On a Blu-ray the frame
  is the HD frame and the rectangle is scaled with it, as a frame-sized
  picture already was. A script whose numbers go past the DVD frame is read
  as 1920 × 1080. A picture without a place is drawn as before (frame-sized:
  the whole frame; smaller: centred at the margin).
* **UTF-16**: a byte order mark, or a NUL in nearly every other byte (UTF-16
  without one), selects UTF-16; other files are tried as UTF-8, Shift_JIS
  and Latin-1 as before.
* Written back (the subtitle editor's Export as text script), pictures that
  each have a place are written as a FAB script, so the places survive.
* **Map Colors** (eyedroppers choosing a picture's background, fill and
  outline for the colour set) is not taken over: oncemore keeps a picture's
  own colours (§78), keying out the corner colour of a picture without
  transparency.
* `tests/test_subtitle_deliveries.py` reads the manual's examples (headers
  with a Windows folder that is not there, FAB lines with a space in a
  name, UTF-16 with and without a byte order mark) and builds a DVD with a
  UTF-16 FAB track and a Display_Area track, checking the picture's colour
  inside its rectangle and nothing at the bottom centre.

## 105. The libraries are made in their own repositories, released, and copied in

The disc formats live in four libraries, each in its own repository and on
PyPI: vtskit (DVD-Video IFO/VOB), udfkit (UDF / ISO 9660 images), bdmvkit
(Blu-ray BDMV) and dvdcc (line-21 captions). oncemore itself is not put on
PyPI; it ships as the Mac app and GitHub releases.

* **Where work happens**: a change to a disc format is made, tested and
  released in the library's repository (a version bump on its `main`
  publishes it: `.github/workflows/release.yml`, trusted publishing).
  oncemore then takes the release. A fix is not made in oncemore's copy.
* **How oncemore takes it**: `tools/vendor.py <library> --pypi <version>`
  (or `--pypi` alone for the latest) copies the release's wheel into
  `oncemore/_vendor/<library>`. The wheel's SHA-256 must be the one PyPI
  publishes and `__version__` inside it the version asked for; only the
  package's `*.py` and its licence files are taken (vtskit: COPYING.LESSER;
  udfkit and dvdcc: LICENSE and NOTICE; bdmvkit: COPYING and
  COPYING.LESSER). `UPSTREAM` names the version, the wheel and its digest.
  `tools/vendor.py <library> <checkout>` copies a clean, pushed checkout
  instead, for work not released yet; `UPSTREAM` then names the commit.
  `tools/vendor_vtskit.py` stays as the name vtskit's README gives.
* **Why a copy, not a dependency**: oncemore installs with no dependencies,
  the Mac app carries one Python tree, and a disc built today is built by
  the same library code tomorrow.
* vtskit's copy was refreshed from PyPI 0.1.0; its modules and licence are
  byte-for-byte those of commit f2098cd, which it replaced, so only
  `UPSTREAM` changed. udfkit, bdmvkit and dvdcc are still oncemore's own
  modules (`udfwriter.py`, `udf250.py`, the Blu-ray writer, `captions.py`);
  each is replaced by its library's copy in a change of its own, with the
  output checked to be the same.
* `tests/test_vendor.py` reads either form of `UPSTREAM` and runs the PyPI
  path on wheels made in the test (no network), each library with its
  licence files.

## 106. Disc images written by udfkit

oncemore's UDF writers (`udfwriter.py` for DVD-Video, `udf250.py` for
Blu-ray, `udfinfo.py` to read the names back) were the code udfkit was made
from. udfkit 0.1.0 is now on PyPI, so oncemore carries it
(`oncemore/_vendor/udfkit`, §105) and the three modules are gone.

* `oncemore/discimage.py` is where oncemore calls it: `write_dvd`,
  `plan_dvd` (the layer break), `write_bluray` and `volume_names`, with
  udfkit's `UdfError` raised as `OncemoreError`, as the old modules raised.
* The images are the same but for udfkit's name: the UDF implementation
  identifier is `*udfkit` (was `*oncemore`) and the ISO 9660 application
  identifier `UDFKIT` (was `ONCEMORE`). Checked by writing a DVD and a
  Blu-ray folder through the old writers and through udfkit with the same
  date: every other differing byte is the tag checksum or CRC of a
  descriptor that holds one of those identifiers.
* The tests of the writers (`test_udfwriter`, `test_udf250`,
  `test_udfinfo`) stay and now test the copy oncemore carries; library
  calls raise `UdfError`. `test_promises` checks for udfkit's writer inside
  the package, as it checked for oncemore's.

## 107. Closed captions written by dvdcc

oncemore's `captions.py` was the code dvdcc was made from. dvdcc 0.1.1 is on
PyPI (0.1.1 added UTF-16 subtitle files, which oncemore already read: the
change was made there first, §105), so oncemore carries it
(`oncemore/_vendor/dvdcc`) and `captions.py` is now a wrapper over it:
`load` and `inject_file`, with dvdcc's `CaptionError` raised as
`ProjectError`, as the old module raised.

* dvdcc reads subtitle files with its own copy of the subtitle parsers.
  oncemore's `subtitles.py` keeps its own (it also draws the subpictures
  and reads image scripts' `Display_Area`, `Directory` and FAB scripts,
  which dvdcc has not). Captions are text, so an image script carries none:
  one of plain lines gave no captions before and gives none now; one that
  opens with `Display_Area` or `Directory` gave no captions without a word
  and is now refused at that line. A FAB script is refused the same way.
* Checked by loading SubRip, WebVTT, ASS, drop-frame and non-drop text
  scripts, an .scc file, a UTF-16 and a Shift_JIS file, each with and
  without an offset and at the top and the bottom, through the old module
  and through dvdcc: the same frames and the same notes. The same schedules
  written into one MPEG-2 stream give byte-identical files.
* `test_captions` now tests the copy oncemore carries, and checks that a
  file dvdcc refuses reaches the project check as a `ProjectError`.

## 108. Blu-ray navigation, its files and the subtitles written by bdmvkit

bdmvkit 0.2.0 was cut from oncemore's Blu-ray code: the writers of the
navigation files were the same source, but not the navigation itself. For
0.3.0 oncemore's navigation (`Nav`, `Piece`, `write_bdmv`: the Blu-ray
titles and their order, the movie objects, the general registers, random
and shuffled playlists, loop counts, overrides, entry buttons, stream
choices, link transitions, user operations, 720p codes) moved into
bdmvkit as it was (`program.py`, `nav.py`, `uops.py`), in bdmvkit's
repository and released there (§105). oncemore carries 0.3.0
(`oncemore/_vendor/bdmvkit`) and takes from it:

* the navigation: `bluray.program` turns the project into a bdmvkit
  `Program` (titles with their clips, sound and subtitle streams, end
  actions, prohibited keys; playlists; menus with their clips; transitions)
  and `bluray.write_bdmv` hands it to `nav.write_program`. `bluray.Nav`,
  `navigation`, `disc_titles` and `playlist_items` are bdmvkit's
  `Navigation` on that program; a project's buttons are given to it as
  they are (they have the fields its buttons have);
* everything under it: `index.bdmv`, `MovieObject.bdmv` and the HDMV
  commands, the playlists, the clip information, the clip scan (its
  `BdmvError` raised as `OncemoreError`), the chapter marks, the
  Interactive Graphics segments and stream-type patch (`igs`), and all of
  PGS (`pgs`; `oncemore/pgs.py` is gone).

Kept in oncemore: the encoding (`bluray.encode_title`, the bitrate plan,
720p and copied H.264, DTS), the sound streams a title declares
(`audio_streams`), and the menu and pop-up compositions (`bdmenu`: its
`ig_stream` draws oncemore's highlight shapes and colours; bdmvkit's takes
pictures). They move to bdmvkit release by release, each checked the same
way.

* Checked by building four Blu-ray projects with oncemore before and after
  (two audio tracks, two subtitle tracks, a playlist, play all as the Title
  key and prohibited keys; four menus with chapter links, entry buttons, a
  fade-in and a last-menu end; a 720p disc with a pop-up menu and
  subtitles; sequential, random and shuffled playlists of chapter ranges,
  end-action overrides, stream buttons, resume, a link transition, menus
  opened on a button, a menu with a loop count and prohibited keys on a
  menu): every file of the four BDMV folders, 113 in all with the clips,
  is byte for byte the same.
* The tests of the navigation (`test_bluray`, `test_shuffle`,
  `test_default_streams`, `test_uops` ...) stay and now test bdmvkit's
  through oncemore's names.

## 109. New library releases are taken by a pull request opened every day

The libraries are released on their own (§105), so oncemore can fall behind
them without anyone noticing. `.github/workflows/library-updates.yml` runs
every day (00:17 UTC) and by hand:

* `python tools/vendor.py --outdated` lists each carried library whose
  latest PyPI release is newer than the copy's `__version__` (versions
  compared number by number: 0.10 is newer than 0.9; a library oncemore does
  not carry yet is left out).
* For each, unless the branch `library/<name>-<version>` is there already,
  it copies the release in with `tools/vendor.py <name> --pypi <version>`
  (the wheel checked against PyPI's SHA-256), pushes that branch and opens
  a draft pull request. Nothing is merged by it.
* A pull request opened with `GITHUB_TOKEN` does not start CI on its own
  (GitHub makes such runs wait for approval); `workflow_dispatch` is the
  exception, so the workflow starts `ci.yml` on the branch and its checks
  show on the pull request.
* Opening pull requests needs the repository setting "Allow GitHub Actions
  to create and approve pull requests" (Settings > Actions > General >
  Workflow permissions); without it the step fails and says so.
* A release that changes an API or the bytes oncemore writes needs a change
  in oncemore too: it is made on the same branch before merging, with its
  DECISIONS entry.

## 110. Menus' button streams made by bdmvkit

bdmvkit 0.6.0 makes an IG stream on a 720p frame as well
(`igs.ig_stream(size=)`), so oncemore no longer composes the stream
itself. `bdmenu.ig_stream` draws each button's states as pictures and hands
them, with the button's commands, arrow-key moves, number, auto-activation
and the menu's default button, to bdmvkit:

* a menu: the button's highlight shape (the canvas) in the highlight
  colour (selected), the select colour (activated) and, when the menu has
  one, the normal colour (normal);
* a pop-up menu: the button's area of the transparent menu picture as it
  is (normal) and with the shapes painted over (`popup_states`, as before).

What stays in oncemore is the drawing (`popup_states`, `straight`, the
canvas); `quantize`, the palette and the segments are bdmvkit's, and its
checks (buttons inside the frame, unique ids, 12-byte commands) now apply,
raised as `OncemoreError`.

* Checked by building five Blu-ray projects before and after (the four of
  §108 and a 4:3 PAL menu with normal, highlight and select colours, a
  default button, a button offset and an auto-activated button): the
  playlists, clip information and every PID but the IG stream's are byte
  for byte the same. The IG streams show the same: the compositions are the
  same bytes and every object decodes to the same colours. Only the order
  of the objects (normal, selected, activated, where oncemore wrote the
  normal ones last) and of the palette entries (in the order the colours
  first appear) differ; a fully transparent colour is now index 0 instead
  of a palette entry of its own.
* `test_button_stream` checks a 720p button stream's frame, its palette
  (a transparent normal colour gets no entry) and its objects.

## 111. Every command run once; what it found

Each command of the app's menu bar was run in the contexts where it is
enabled (a menu, a selected button, a selected text, a title) on the sample
project, recording what it did: the page's changes, its API requests, its
dialogs and file choosers, page errors, and text on screen that is a
translation key rather than words. Every command did something; two
things were wrong:

* The New project and Open project dialogs were titled `cmd_new` and
  `cmd_open`: `folderBox` named its dialog `t("cmd_" + mode)` and those
  keys do not exist. The dialogs now take their command's name (without the
  menu's ellipsis).
* Buttons whose areas overlap: the menu editor outlines them and making the
  menu refuses them ("move them apart"), but *Check project* said "Ready to
  build" and a build found them only when it reached the menus, after
  encoding the titles. `build.inspect` now lays every menu out as the build
  does (`button_overlaps`) and reports each pair as an issue, so Check lists
  them and a build stops before encoding. (Not for the encode status, which
  inspects without preparing: it stays quick.)

* `test_projects_from_the_file_menu` checks the three dialogs' titles;
  `test_check_finds_overlapping_buttons` checks Check and `build.inspect`
  with two buttons moved over each other. Both fail without the change.

## 112. The manual inside the app

*Help > oncemore help* opened the README on GitHub: it needed a connection,
the Mac app left for the browser to show it, and the README is written for
installing and building rather than for working in the app. The app now has
its own manual.

* The text is Markdown, `oncemore/gui/static/manual-en.md` and
  `manual-ja.md`, served with the app (the static files are package data,
  so it reads offline, in the Mac app too). The two have the same sections
  with the same ids (`## Menus {#menus}`), in the same order.
* The Help window shows the contents, a search field (it keeps the sections
  that mention the words) and the text, drawn by a small renderer (headings,
  paragraphs, lists, bold, italic, code, links between sections), everything
  else escaped.
* **F1** (and the Help menu) opens it at what is being worked on:
  `helpTopic` maps the view to a section (a menu: Menus, or Objects on a menu
  with one selected; a title: Titles or Slideshows; a playlist, the
  flowchart, the preview, the Build panel, the disc). The Mac app's menu
  leaves F1 to the page (it binds only ⌘ and ⌥ keys).
* The menu reference is not written by hand: the manual marks its place and
  the window fills it from the menu bar's own list (`oncemoreMenuSpec`),
  labels and shortcuts in the current language, so it never drifts from the
  menus.
* What it says is what the app does: it was written from the README's
  account of the app and checked against the code (labels as the app shows
  them, settings where the app has them).

* `TestManual` checks that both languages have the same sections, that every
  topic F1 opens is one of them, and that the reference marker is there
  once; `test_help_window` opens it with F1 on a menu and a title, searches,
  reads the reference, in Japanese too, and sees no request leave the
  computer.

## 113. Angle switches go on without a break (vtskit 0.1.1)

The pictures libdvdnav hands a player through an angle switch, decoded,
showed vtskit 0.1.0's seamless angle blocks replaying the moment of the
switch (half a second, a VOBU): every PCI carried NSML_AGLI (each angle's
VOBU of the same moment) beside the DSI's SML_AGLI (each angle's next
interleaved unit), and libdvdnav follows NSML_AGLI whenever it is filled.
The first stretch of a block was not marked "seamless angle" either. Every
angle title oncemore writes is one seamless block, so every switch did
this.

vtskit 0.1.1 fills only SML_AGLI in a seamless block (only NSML_AGLI in
one switched with a break), marks every cell of a seamless block, and
refuses angle streams whose interleaved units start with open groups of
pictures (oncemore's have no B-pictures). oncemore takes it unchanged:
its angle titles now switch at the next interleaved unit (about a second)
and go on from there.

* `test_e2e.TestAngles.test_a_switch_goes_on` switches early in the title
  and checks that libdvdnav never comes back to a moment it played (it
  does with 0.1.0); vtskit's own tests decode what libdvdnav hands a
  player through a switch.

## 114. Buttons over a title (DVD)

A title may carry buttons over its picture (`buttons`: an area, a start
and an end, an action), as a disc offers "skip intro" over an opening or
"next episode" over the credits. The video shows what they look like; the
disc lights the area when a button is selected or pressed. vtskit 0.2/0.3
writes them (`TitleButtons`); oncemore:

* cuts the title into stretches over which the same buttons show; each
  stretch's highlight information is in the VOBUs that play during it,
  from its start to its end (dvdinfo's hli_s_ptm, hli_e_ptm,
  btn_sl_e_ptm), and its overlay (the areas, transparent) is a forced
  subpicture in stream 0 for the stretch;
* forces a key frame where the buttons change, as at chapters, so a VOBU
  starts there (a VOBU carries one set of buttons; vtskit gives a VOBU the
  stretch covering more of it where a frame's time and the VOBU's start
  differ, as in film with pulldown). The times are at least 1 s apart, and
  from chapters: closer, a VOBU would be shorter than the 0.4 s a DVD
  allows;
* compiles an action for the title's domain: a link leaves the title as
  its end action would (a title, chapter or play all first ends play-all,
  playlist and override modes, as a menu button does; a menu is called,
  so Resume comes back as from the Menu key); `audio:` and `subtitle:`
  switch and the title plays on; `resume` and `page:` are not for a title.
  A button of several commands runs them from the title's post commands,
  as dvdauthor does (vtskit.lang); the title starts with button 1
  highlighted, as dvdauthor writes it;
* the arrow keys go between the buttons shown at the time as between a
  menu's (oncemore.navigation).

Not yet: subtitles in the same title (the player lights a button in the
subpicture stream it shows, and a stream shows one picture at a time: the
overlay and a subtitle would have to be one picture); Blu-ray (an IG
stream over a title); the web version (it plays the title without them).
A disc with subtitles in other titles selects stream 0 (display off) in a
title with buttons, so the player is on the buttons' stream.

The disc simulator has a time in the title (`seek:<seconds>`; chapters set
it to their start) and answers the arrow keys, Enter and the number keys
with the buttons shown then; the flowchart shows their links.

* `tests/test_titlebuttons.py`: the project's buttons and their checks,
  the commands, the key frames, the stretches and arrow keys, the
  simulator and the flowchart; a disc built with two buttons from 2 s to
  6 s, which libdvdnav offers in those seconds alone, the first selected,
  and whose links play title A and open the main menu.

## 115. Buttons over a title in the app

A title's Properties have a *Buttons over the title* section (§114): each
button's id, link, start and end (⏱ sets either to the playhead; an empty
end is the title's end) and its area as numbers; **+ Button** adds one at
the playhead (5 s long, 200 × 60 near the bottom), and the selected and
pressed colours are set there. The links offered are a menu button's but
Resume and pages. With subtitles in the title the section says why there
are none and adds none.

On the picture, the buttons shown at the playhead are boxes over the
frame (the disc's pixels mapped to the frame), redrawn as the playhead
moves or the title plays; a box drags to move and its corner to resize,
kept inside the picture. A bar under the picture marks when each button
shows, and clicking it goes to its start.

Preview has a *Time in the title* slider under the picture in a title
with buttons (the simulator's `seek:`): the buttons shown then are drawn
over the frame, the selected one in its colour, and answer the arrows, OK,
the number keys and clicks. The server's simulator call returns the frame
at that time and the buttons shown.

The manual has a *Buttons over a title* section (en/ja), and Preview's
and the limits' sections say how they behave.

* `tests/test_titlebuttons_gui.py`: adding one at the playhead, its link,
  end, colour and removal; its box dragged and resized; no box past its
  end; none with subtitles; in Preview, moving into its time brings the
  two buttons up and the arrow and OK keys run the second's link.

## 116. The Mac app's icon after Apple's guidelines (layered, unmasked)

The app's icon was one flat picture (`AppIcon.png`: a rounded tile drawn
into a 1024 px square with a transparent margin, the Big Sur layout) made
into `AppIcon.icns`. Apple's Human Interface Guidelines for app icons now
ask, for macOS too, for square, unmasked layers: the system rounds the
corners, adds the light of Liquid Glass and makes the dark, clear and
tinted looks; "providing layers with pre-defined masking negatively
impacts specular highlight effects and makes edges look jagged". macOS 26 is reported to shrink icons
that do not fit and set them on a grey tile (not checked here: there is no
Mac at hand).

* `macos/AppIcon.icon` (Icon Composer's format: `icon.json` and
  `Assets/mark.svg`) is drawn by `make_logo.py --icon`: the background a
  solid `--brand-ink` fill (in Display P3, as Icon Composer writes
  colours), the mark the one foreground layer, centred at the share of the
  icon it had on the old tile, opaque (the brand yellow, not tinted by the
  ink through glass). The look of each appearance is left to the system
  (none provided). The layer's mark is the same shapes in filled cubic
  outlines (`mark_outlined`): Icon Composer's renderer drew the stroked
  arc of the other files as straight pieces, with a stray line at the
  arrow, in the first previews.
* `build_app.sh` compiles it with `actool` (Xcode 26 or later) into
  `Assets.car`, and `Info.plist` names it (`CFBundleIconName`); macOS 15
  and earlier still take `AppIcon.icns` (`CFBundleIconFile`), made from
  `AppIcon.png` as before (actool's own `.icns` is smaller). The CI and
  release jobs pick the newest Xcode 26 or later on the runner;
  `NO_LAYERED_ICON=1` builds without it on an older Xcode.
* CI renders the icon with Icon Composer's own renderer (`ictool`, light
  and dark) and keeps the pictures as an artifact, for a look without a
  Mac.

* `tests/test_appicon.py`: the logo script writes exactly the committed
  icon; its layers are square (no tile, no rounded rectangle, no text) in
  the brand colours; the app's Info.plist and build name it.

## 117. Preview takes keys in order

Each key in Preview is a request carrying the state the last answer left
(`/api/sim`). Keys pressed before that answer was back went out with the
older state, so ▼ then OK in quick succession pressed the button ▼ had
left, and the later of two answers could overwrite the other (the title
buttons' Preview test failed on CI this way). `simCall` now chains the
requests: a key waits for the one before it and is sent with its state.

* `tests/test_gui.py` `test_simulator_keys_in_order`: ▼ and OK pressed at
  once on the main menu, with ▼'s answer held back 2 s by the server,
  open the chapter menu (and stay there).

## 118. Navigation scripts (DVD)

A project's `scripts` are navigation written by hand, for what a link
alone cannot do (count, remember, choose at random, ask a pass code). An
action `commands:<id>` runs one where a menu's or a title's button, a
menu's time-out, or a title's or playlist's end would run an action
(oncemore/navscript.py).

The language is dvdauthor's command language with two changes that keep
it from breaking oncemore's own navigation. Variables are `$name`, each
given a register oncemore leaves free after its own (resume flag,
override, last menu, menu button: `author.script_registers`); the same
name is the same register everywhere, and a project with more variables
than free registers is refused. Links are `play <action>` with the
actions buttons take, written as that action is where the script runs
(`_menu_domain_command`, `_end_command`, `title_button_command`); `jump`,
`call` and `gN` are refused, since the disc's menu numbers and registers
are oncemore's. `resume` and `page:` are not taken (both are resolved per
button).

What is accepted is what vtskit.lang compiles without scratch registers
(it keeps GPRM 13 to 15 for its own): an expression is values joined
left to right and becomes one Set a value, `$x = random(n)` is the first
of them, `$x` itself only first in its own expression; a player register
is set to a number or a variable; a condition compares a register with a
value and joins comparisons with `and` or with `or`. A script ends with a
play that leaves on every path, and nothing follows it: vtskit's
dispatcher for buttons of several commands runs into the next button's
code when one does not leave. `random(n)` is 1 to n, as dvdauthor's manual
describes it (https://dvdauthor.sourceforge.net/doc/dvdauthor.html); the
disc test checks `random(1)` gives 1. The public descriptions (dvdinfo
vmi.html) list the Set operations without saying what a player does
outside 0 to 65535 or with a division by 0, so a literal `/ 0` is refused
and the simulator stops at either with that message rather than guess.

`build.inspect` compiles each script where it runs, so validate reports
one vtskit cannot take before anything is encoded; a Blu-ray or web build
with one stops (neither has scripts yet). `Project.actions()` counts a
script's plays as the disc's actions (play all, entry buttons, last menu,
chapter routes); the flowchart draws an edge to each, labelled with the
script. The simulator runs scripts with the player's registers as the disc
keeps them, and keeps the variables in its state. A script nothing runs is
a warning. The JSON Schema's subset gained `propertyNames` and
`maxProperties` for the scripts' ids.

* `tests/test_navscript.py`: the language (what it takes and refuses, its
  commands, its run), the project's checks and warnings, the registers
  left free, the commands of a menu button, a title's end and a button
  over a title, compiled by vtskit; the simulator and the flowchart; a
  disc built with a button that returns to its menu on the first press
  and plays title B on the second, and one whose `random(1)` plays title
  A, both through libdvdnav.

## 119. Navigation scripts in the app

The disc's Properties have a *Navigation scripts* section (§118): each
script's name and text, **+ Script** (`script<n>`, starting as a play of the
first menu) and ✕. While the text is typed, the server reads it as the
project would (`/api/script_check`: the variables and the places it goes,
or the error) and the app shows that under it; the text is kept when the
field is left. The link choices of menu and title buttons, menu time-outs
and title and playlist ends list *Script: <name>*; first play, the Title
key and overrides do not, as the project refuses them there.

Renaming a script renames its `commands:` links. Renaming a menu, title or
playlist also renames the links inside the scripts' text (`play menu:<id>`
and the others), with the same rule as the other links. Deleting a script
leaves its links, which the project check then reports. Preview's status
shows the variables (`$n = 1`).

The manual has a *Navigation scripts* section (en/ja) under Links.

* `tests/test_navscript_gui.py`: the check endpoint; adding a script, its
  check while typing (an error, then the variables and places), saving,
  renaming with a button's link following, and Preview running it from the
  number key (back to the menu with `$n = 1`, then title B); a menu
  renamed in the scripts' links (`menu:main` and `menu:main:b`, not
  `menu:mainly`); a title's end offers it, first play does not, and ✕
  removes it.

## 120. Menu pictures adjusted: crop, brightness, contrast, saturation

A menu's background (picture or video) and its pictures take an `adjust`
(`background_adjust` on the menu, `adjust` on a picture): `crop` a part of
the source as fractions of its width and height (so it does not depend on
the file's pixel size, and a replaced file keeps the same framing), and
`brightness` (-1 to 1), `contrast` and `saturation` (0 to 3). They are
ffmpeg's `crop` and `eq` (brightness added, contrast and saturation
multiplied, as eq documents them) before the picture is scaled: the
background is cropped first and then fitted to the menu as before
(pillar- or letterboxed in `background_color` when the crop has another
shape), a picture's crop fills its `w` × `h`. eq works in YUV and ffmpeg
keeps the alpha plane through it, so a transparent PNG stays transparent
(the test checks it). An adjustment that leaves the picture as it is
(no crop, 0, 1, 1) is no adjustment. The menu's cache key holds the menu
as a whole, so a change re-renders it.

In the app the menu's Properties (when it has a background) and a
picture's Properties have an Adjust section: crop in percent, three
sliders and Reset. The stage shows the picture through
`/api/adjusted`, which runs the same filters with ffmpeg, rather than an
approximation in CSS (CSS brightness and contrast are not eq's).

* `tests/test_imageadjust.py`: the model, its refusal (a crop past the
  edge, a contrast past 3), the filters; menus rendered with the left half
  of a red and blue background, brighter and grey backgrounds, and a
  picture's opaque half cropped to fill its box while its transparent part
  stays clear.
* `tests/test_imageadjust_gui.py`: the endpoint (a crop and grey), and the
  Properties writing the background's crop and brightness, the stage
  showing the adjusted picture, Reset, and a picture made grey.

## 121. Button thumbnails cut to a shape

A button's `thumbnail` takes `mask` (`rectangle`, the default; `rounded`;
`ellipse`) or `mask_image` (a picture whose opaque pixels show it). The
shapes are an alpha made with ffmpeg's `geq` as the thumbnail is placed
(the ellipse in its rectangle; rounded corners of 15 % of the shorter
side, one fixed radius rather than another setting), so a moving
thumbnail is cut on every frame. A picture mask is the picture's alpha
(`alphaextract`, stretched to the rectangle) merged into the still
thumbnail before it is placed, written as a PNG of its own; a moving
thumbnail with a picture mask is refused, since the overlay places one
input per picture and that mask would be a second one. The mask picture
is in the menu's cache key.

The highlight is not changed: a thumbnail button is still lit as its
highlight says (a frame around the button, or a drawn area, which can be
an ellipse to match). The subpicture has no soft edges either way.

In the app the button's Thumbnail section has a Shape choice (and the
picture for a picture shape, offered when the project has pictures); the
stage rounds or masks the thumbnail with CSS (`border-radius`,
`mask-image`, which also reads the picture's alpha).

* `tests/test_thumbmask.py`: the model, the refusal of a picture mask on
  a moving thumbnail and of an unknown shape, the filters; a menu drawn
  with a white thumbnail: a rectangle reaches its corner, an ellipse and
  rounded corners leave it to the background, a picture mask shows only
  where the picture is opaque; in the app, the Shape choice writes
  `mask` and `mask_image` and the stage rounds the thumbnail.

## 122. Pages of a menu from Photoshop

A menu with pages (§84: one menu a page on the disc, objects with a
`page` on it alone) can now come from one layered file: each top-level
layer group named `(page) …` is a page, numbered in the order of the
Layers panel from the top. A designer shows one page at a time, so a page
group counts as shown whether it is visible in the file or not (the
layers inside it still follow their own visibility).

* The background is what is outside the pages, rebuilt from those layers
  (the file's flattened image holds whichever page was showing, so it
  cannot be used); a note says so.
* Each page's artwork (its visible layers, the buttons' artwork with them,
  highlight and thumbnail layers left out) becomes a full-menu picture
  with transparency, an `images` entry with that `page`.
* Its `(+)` buttons get that `page`; buttons outside the pages are on
  every page.
* With pages, buttons named Next / Prev (and "next page", "previous",
  `>` / `<`) are linked to `page:next` / `page:prev`; without pages those
  names guess nothing, as before.
* Imported again without page groups, the menu has no pages.

* `tests/test_psdmenu.py`: a design with a shared background and two
  pages, the second hidden: two pages, the buttons on theirs with their
  links, the background without the pages' artwork, each page's picture
  with its own heading (the hidden one too) and clear elsewhere, the
  project paginating it with NEXT and PREV between the pages, and a
  re-import without pages; the Next / Prev names only with pages.

## 123. Objects coming in on a menu

A menu's texts and pictures take `animate` {start, duration, dx, dy,
scale, fade}: the object comes in once, from `start` seconds into the menu
over `duration`, from (dx, dy) away (and, a picture, from `scale` of its
size, growing about its centre), fading in from clear, to where and as it
is. That is the common case of animated menu objects (a title sliding
in, a logo growing) as one setting rather than key frames; the end state
is the object as placed, so the editor and every preview show it there.

* A menu with one is a motion menu: `compose(menu, animate=True)` draws
  it over the menu's length, the still background (or colour) looped to
  that length, a moving picture looped too. Without `animate` (the first
  frame for previews, the menu's base picture) every object is at rest.
  DVD, Blu-ray (`bdmenu`, distances scaled to the HD frame) and the web
  version use the same composition.
* Position: overlay x / y expressions of t (`clip((t-start)/duration,0,1)`,
  linear). Fade: `fade=t=in:alpha=1` on the object's own stream.
* A text is drawn on a clear layer of the menu's size, which moves and
  fades (a text is a drawtext chain on the menu, so it has no stream of
  its own to move); a turned text is turned on that layer first. A text
  does not grow (`scale` is refused).
* Growing: ffmpeg's `scale` cannot change a frame's size as it goes
  (with `eval=frame` the size stayed the first one here, ffmpeg 6.1), so
  the picture keeps its box and `geq` draws it smaller in it, clear
  around. It grows from smaller only (`scale` up to 1), so it always
  fits its box, turned pictures included.
* A menu loops from its loop point (or its start), so an animation after
  the loop point plays again each loop: the project check says so and
  names the loop point that plays it once.

* `tests/test_menuanimate.py`: the model, the refusals and the loop-point
  warning; a picture's frames over two seconds (not there and clear
  before, half way and half clear in the middle, at rest at the end, and
  at rest in the base picture); a picture growing about its centre; a
  text coming down and fading in; a DVD menu encoded with one (dark
  before, white after); the app's Comes in for a text and a picture.

## 124. 1.0: the Mac app signed and notarised

The project has a Developer ID, so the release workflow's signing secrets
are set and the Mac app is signed with it (hardened runtime) and notarised;
it opens without Privacy & Security's Open Anyway. With that the version
goes to 1.0.0. The release notes keep saying that discs have not yet been
played on set-top players.

* A release from 1.0 on is refused without the signing and notarisation
  secrets (`MACOS_CERT_P12`, `APPLE_ID`): an unsigned 1.x zip would quietly
  bring back Open Anyway. 0.x tags and build-only runs still build ad hoc,
  so a fork without a Developer ID builds as before.
* From 1.0 a release is a draft (the workflow's rule), published by hand.
* README (en/ja) no longer tells everyone to use Open Anyway; it says
  which builds still need it (CI artifacts, 0.x releases).

* `tests/test_promises.py` `test_signed_and_notarised_from_1_0`: the
  workflow's refusal, a 1.x version, READMEs without the old advice, and
  release notes for this version without it.

## 125. DTS-HD kept whole on a Blu-ray

A Blu-ray carries DTS-HD as it is: a DTS core with the extensions that make
it DTS-HD High Resolution Audio or DTS-HD Master Audio (lossless). Until now
`audio.codec: "dts"` gave every disc the core (`dca_core`), since bdmvkit
could not mark the rest; bdmvkit 0.7.0 (taken from PyPI) declares the two
(stream types 0x85 and 0x86, as libbluray's `bluray.h` names them), with
their sampling rate, and marks the clip's PMT so (ffmpeg marks DTS by its
channels: 0x85 above 6, else 0x82).

* What a track is comes from ffprobe's profile of its source: "DTS-HD MA"
  (with DTS:X too) is Master Audio, "DTS-HD HRA" High Resolution; it is
  copied whole (no `dca_core`), at 48, 96 or 192 kHz (a DTS-HD stream above
  48 kHz is declared over its 48 kHz core). Plain DTS, DTS-ES and DTS 96/24
  give their core as before. "DTS Express" has no core to give and is
  refused. A DVD still takes the core, and only at 48 kHz.
* `audio.channels` 6 means "5.1 or more" with DTS, so a 7.1 source is
  usable (a Blu-ray keeps its 7.1, a DVD gets its 5.1 core); before, a 7.1
  source could not be copied at all.
* A player reads 48 Mbit/s. Master Audio's rate varies, so the source's
  packets are read once (`encode.audio_rates`: the average and the highest
  over a second, kept per file) and the title's picture is capped at what
  is left (`bluray.title_max_bps`: 48 Mbit/s less the transport stream's
  packet overhead and about 1 % for headers, less the sound's peak). A
  picture used as it is cannot be capped: the check warns when it and the
  sound's peak may be more than that.
* The encode cache keys a title by what its sound became, so a cached core
  is not reused for DTS-HD.

* `tests/test_dts.py`: ffmpeg encodes no DTS-HD, so ffprobe and the packet
  reading are made to tell of DTS-HD for a DTS core: kept on a Blu-ray (the
  coding, the 96 kHz core-combination rate, copied without `dca_core`, the
  video cap), the core on a DVD (7.1 accepted, 96 kHz refused), DTS Express
  and the channel and rate refusals, the cache key; and a Blu-ray built
  with it: the stream copied, its PMT 0x86, libbluray reading 0x86 at rate
  code 14. Checked by hand with a real 7.1 Master Audio stream (FFmpeg's
  test sample, not in the repository): kept and decoded on the Blu-ray,
  its 5.1 core on the DVD.

## 126. The authoring mode: a project made for a DVD or a Blu-ray

New Project showed "Authoring mode: DVD" with nothing else to choose, and
a Blu-ray was only a choice in the Build panel, forgotten when the app
closed: a project meant for a Blu-ray still checked, and built, as a DVD
by default. The classic apps choose the mode when the project is made.

* `disc.format` (`dvd`, the default, or `bluray`) records it. New Project
  offers DVD and Blu-ray (and says what each is encoded to); the disc's
  Properties change it, and show the Blu-ray's size and picture instead of
  the DVD's size and bitrate in Blu-ray mode.
* It is the default, not a lock: the Build panel starts on it (a choice
  made there wins for the session), Check project checks for it, and the
  command line's `build`, `iso` and `validate` take it when `--format` is
  not given (`validate --format` is new). The web version stays a Build
  choice, not a mode.
* The Build panel's Blu-ray note said menus and subtitles were DVD-only;
  both have been on Blu-ray for a while. It now names what is DVD-only:
  buttons over a title, angles, closed captions and navigation scripts.

* `tests/test_authoring_mode.py`: the field and its refusal, the command
  line's default left to the project, `validate` refusing a navigation
  script once the project is for a Blu-ray (and not with `--format dvd`),
  `/api/new` with a format, and the app: New Project for a Blu-ray (the
  encoding said changes), the disc's Properties with the BD size, the Build
  panel on Blu-ray, and back to DVD.

## 127. The app and the documents as the authoring mode makes the disc

With the authoring mode (§126) a project says what it is made for, but much
of the app still assumed a DVD, some controls did nothing, and several texts
had gone stale. Three read-throughs (the app's strings against the code,
its controls against the mode, the documents against the code and this
file) found them; each finding was checked in the code before it was
changed.

* In a project made for a Blu-ray the DVD-only parts of a title say so and
  cannot be added: buttons over a title (a Blu-ray build stops on them),
  angles and closed captions (left out), navigation scripts (links no
  longer offer them). The per-title video bitrate (ignored there) and the
  "interlaced" scan (a Blu-ray keeps no fields) are not offered; Transcode
  now, which makes the DVD's MPEG-2, is off and the transcode status is not
  shown, since a Blu-ray's titles are encoded when it is built. The Build
  panel's disc info shows the Blu-ray's size and picture; Check project
  checks the format Build makes (the web version too, `validate --format
  web`), labels the Blu-ray's rate a peak, and the format chosen in Build is
  forgotten when another project opens. DVD-mode playlists say Random and
  Shuffle are for Blu-ray and the web version.
* The web version plays a title without its buttons over the picture, as
  §114 meant; `inspect(web=True)` no longer stops on them.
* Controls that did nothing are gone or work: the panel menus (☰), the tabs'
  close boxes, the Monitor's lone "Fit", the Build panel's one-choice
  Source, the New Project dialog's single tab; the timeline tab's ▾ now
  lists the titles to open. The disc's font (`disc.font`, which "Disc font"
  meant) can be chosen in the disc's Properties. Page previews (Show
  highlights, Exact preview) follow the page shown.
* Wrong texts corrected (en and ja): DTS (DTS-HD kept on a Blu-ray), scan,
  fast encoding (two passes only on a DVD), the layer break (only growisofs
  is told it), files for computers (next to BDMV too), read-only subtitles,
  the web version's note, the About text, "Authoring VIDEO_TS" and "Burned
  to the DVD" after a Blu-ray. README, manual, ROADMAP, DESIGN, CLI and MCP
  help and the schema descriptions: `--format` follows the project, subtitles
  with no default track start off on a Blu-ray but follow the player's
  language on a DVD, Blu-ray sound includes DTS-HD, the known limitations,
  finished ROADMAP items ticked.

Left as they are, for a later look: the preview simulator plays DVD
navigation in a Blu-ray project; schema fields with no control yet
(a slideshow's background colour, the chapter menu's colours).

* `tests/test_mode_ui.py`: validate for DVD, Blu-ray and the web version
  with buttons over a title; the app in a Blu-ray project (the notes,
  disabled additions, scan choices, the hidden bitrate, no script links, no
  Transcode now, the Build panel); in a DVD project (playlist order labels,
  no inert panel menus or close boxes, the timeline's title list, Build back
  on the project's mode); the New Project dialog; and the documents' facts.

## 128. A release run by hand can be published at once

From 1.0 a release is a draft (§124), to be looked over and published by
hand on GitHub. When the maintainer hands the whole release over, that last
step has no one to do it, so the workflow run by hand takes a `publish`
input (off by default): ticked, a 1.0-or-later release is created published
and marked as the latest, with the same signed, notarised zips, checksums
and notes. A pushed tag still makes a draft; 0.x is still a pre-release.

1.1.0 is the first release made this way: DTS-HD on a Blu-ray (§125), the
authoring mode (§126) and the app and documents that follow it (§127).

* `tests/test_promises.py`: the release workflow has the `publish` input,
  publishes with `--latest` only when it is set and otherwise drafts; the
  release notes for the current version exist and name its zips.

## 129. Stapling is tried again when Apple's servers drop the connection

The first run of the 1.1.0 release failed on the Intel app after Apple had
accepted it: `stapler staple` lost its connection to Apple's ticket server
(NSURLErrorDomain -1005, "The network connection was lost") and stopped
with error 68. Re-running the job worked. `macos/build_app.sh` now tries
stapling up to five times, waiting 20, 40, 60 and 80 seconds between tries,
fails the build if all five fail, and checks the result with
`stapler validate`. Notarisation itself is not retried: `notarytool --wait`
already waits for Apple's answer, and a rejection is a real error.

* `tests/test_promises.py`: the build script retries stapling with a
  bounded loop, fails after the last try and validates the staple.

## 130. The Mac app carries its own ffmpeg

Until now the app bundled Python and the oncemore package but asked for
Homebrew's `ffmpeg-full` (§3): someone who downloads the app could not use it
without a terminal. Fetching ffmpeg from inside the app is ruled out (no
outbound network in the package), and copying Homebrew's build in would pull
in its dozens of libraries. So the app now carries ffmpeg and ffprobe built
for it by `macos/build_ffmpeg.sh`:

* FFmpeg 9.0.2 with x264 (H.264 for a Blu-ray and the web version), FreeType
  and HarfBuzz (drawtext needs both since FFmpeg 7), from source archives
  pinned by SHA-256 (FFmpeg's also checked against its release signature
  when pinned). Everything else oncemore uses (MPEG-2, AC-3, LPCM, the DVD
  and MPEG-TS muxers, the deinterlacing and pulldown filters) is FFmpeg's
  own; zlib, bzip2 and iconv come from macOS.
* Static programs, `--disable-autodetect` and `--disable-network`; the
  build checks that they link only macOS's libraries (`otool -L`), that
  drawtext and libx264 are there, and the signing loop signs them with the
  rest of the app.
* `tools.find` looks in `Contents/Resources/ffmpeg` before Homebrew and
  PATH; `ONCEMORE_FFMPEG` / `ONCEMORE_FFPROBE` still win. The command line
  and the browser app use the ffmpeg the user installs, as before.
* With x264 the programs are GPL (version 2 or later), which oncemore's
  GPL-3.0 allows. Their licences are inside the app
  (`Resources/ffmpeg/licenses`) and the four source archives, exactly as
  built, are attached to every release.
* Built once per architecture and cached in CI, keyed on the script; the
  smoke test runs with only macOS's own programs on PATH, checks that
  `doctor` is ready with the app's ffmpeg, and makes a DVD and a Blu-ray
  image with it.

The app grows by the two programs (about 2 × 30 MB before compression).
Released as 1.2.0 (notes in `docs/release-notes/v1.2.0.md`).

While building it, `stapler validate` (§129) failed on an Intel runner with
the same lost connection to Apple's ticket server; validating asks the same
servers, so it is now inside the retry loop with stapling.

* `tests/test_bundled_ffmpeg.py`: the lookup order, the pinned sources and
  configure flags, the app build, the smoke test without Homebrew, the
  sources on the release, and the documents.

## 131. A review of everything, and what it found

Six reviewers read the code, the app and the documents, each its own part:
the build, the project model and its interfaces (command line, MCP), the
page and its server, the page's English and Japanese, the documents, and
the Mac app with the automation. Each finding was checked against the code
before it was fixed; those that did not hold were dropped.

The build:

* A sound-only title with closed captions (or pulldown) muxed the still
  instead of the patched picture: the disc had no picture and no captions.
  The patched stream is now the input after all the others.
* The DVD plan held a copied picture to the encoder's 8 Mbit/s cap, so a
  copied 9 Mbit/s title was under-counted; it now keeps its own rate.
* `disc.rom_files` were not counted against the disc in either plan, and
  the DVD size check left them out; motion menus and link transitions were
  budgeted at a still menu's rate; a Blu-ray budgeted its menus at nothing.
  All are counted now, so a project that cannot fit says so before encoding.
* The web version was planned against a BD25: a folder has no capacity.
* Messages: copied titles that fill the disc no longer say "0.0 min would
  need 0.00 Mbit/s"; a DVD9 or BD50 project is not told to use DVD9 or BD50;
  passthrough on a source with no sound says there is none.
* A Blu-ray's copied title is shown at its own rate, not the encoder's
  peak, and a bare stream's rate is its size over its length.
* 720p at 50 / 59.94 from an interlaced source now makes a picture of each
  field (bwdif send_field), as it is for; before, it doubled frames.

The project and its interfaces: the simulator's `select:` and `number:`
keys, a chapter menu's `label_format` with other braces, and MCP tool
arguments (now checked against each tool's schema) gave tracebacks instead
of messages; schema patterns accepted a final newline and `true` passed for
1; a template's `menu:<id>:<button>` link was dropped and a missing script
kept; a Photoshop layer named "Audio 0" or "Chapter 0" made an action the
schema refuses; MCP's `create_project` keeps the label it reports.

The page and its server: with a media cache folder chosen, previews of
titles made of clips and of slideshows were refused as "outside the
project"; malformed requests (a body that is not an object, a cue with no
time, a player state for a title since deleted) dropped the connection
instead of answering; the page kept another title's seek, another
project's previews and pages after Save As, and the old id after a rename;
failed templates, a failed New Project and a subtitle cue that could not
be saved said nothing. Seven strings were defined twice in each language
(the later one won, so a menu button read "+ Add a picture…" and the
playlist's "the end" read "Play to the end"); the Japanese now uses one
word for each thing (フォルダー, ウィンドウ, 長方形, 音声, ビルド for
building and 書き出し for exporting, ディスク挿入時 for first play); the
frame's titles and labels are translated; a caption hint named a classic
app's caption format by its program.

The documents: title buttons stop a Blu-ray build (they are not left out);
the menus table had lost its `buttons[]` row; the install notes list the
folder variables, xorriso, and genisoimage as optional; subtitle formats,
the Mac app's ffmpeg, the menu bar's View menu, the Rotate tool and DTS on
a Blu-ray are described as they are; the five test files named after a
classic app are `test_classic_*`.

The Mac app and the automation: the app read the engine's output a chunk at
a time and dropped a chunk that split a character, which could lose the
URL it waits for (it now decodes leniently) and kept every line of output
for the whole session (now the last 32 KB); the bundled Python is always
checked against its release's checksums; `grep -q` at the end of a pipe
under pipefail could fail on long output (three places); a library
version pushed without its pull request was never offered again; a hand-run
release now refuses a tag that points at another commit, and a version
that differs between pyproject.toml and the package; vendor.py refuses a
library it would copy incompletely; the smoke test stops the engine it
started.

Left as they are: the review's other suggestions were judged not worth
their code (the Swift app's handling of a crashed engine already shows the
log); cross-building the app for the other architecture was never
possible (the build runs the app's Python and ffmpeg), and
`macos/build_app.sh` now says so instead of offering it.

* `tests/test_review_fixes.py`: one test per finding, each failing without
  its fix.

## 132. 1.2.1: the review's fixes released

The fixes of §131 go out as 1.2.1, published by the release workflow run by
hand (§128); notes in `docs/release-notes/v1.2.1.md`. A patch release: no
new feature, no change to the project format.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its zips.

## 133. Chapter menu rows apart on NTSC

A chapter menu made by `auto_chapter_menu` puts its thumbnails in two rows
of three, each with its label below. On a 480-line disc (NTSC) the first
row's labels reached four pixels into the second row's button areas, so with
four or more chapters the menu was refused as overlapping and the build
stopped, from the first version on. The tests only made chapter menus with
three chapters or fewer, or on PAL. Found while making a test disc with four
chapters.

The rows now start at 72 and 248 (in 480-line units, scaled for PAL) and
the labels sit 8 pixels below their pictures; on NTSC that leaves 8 pixels
between the rows and 4 between the second row and BACK / NEXT (which
used to touch). Part of 1.2.1.

* `tests/test_e2e.py` (`test_chapter_menu_rows_apart`): chapter menus with
  4, 6 and 8 chapters on NTSC and PAL lay out without overlapping buttons.

## 134. A player test disc

Every feature is tested on each change and the discs are played through
libdvdnav and libbluray, but not on set-top players, which is where a disc
is finally judged. The people who own players are the users, so oncemore
makes the disc for them to test with: `oncemore testdisc <dir> [--format
dvd|bluray] [--standard] [--aspect]`, *Player test disc* in the app's New
Project dialog, and `create_project` with `test_disc` for AI assistants.

The disc uses what a player has to get right:

* a main menu that opens by itself, with the Menu and Title keys set;
* a 40-second movie with four chapters, a chapter menu, two sound tracks
  (a steady tone and short beeps, told apart by ear) and two subtitle
  tracks (English and Japanese, or French when no Japanese font is found);
* a 4:3 title on a 16:9 disc;
* 5.1 sound that names each speaker on screen while only that speaker
  sounds;
* a motion menu with a fade-in and a loop point, its buttons appearing at
  the loop point;
* Play All;
* on a DVD, buttons over a title; on a Blu-ray, the movie's Menu-key menu as
  a pop-up over the picture.

Every title says on screen what the viewer should see and hear, with the
time, so a report can say where something went wrong. `TEST-CHECKLIST.md`
beside the project lists what to press and what should happen, in English
and Japanese, and links to an issue template (`player-test`) for the report.
As with `oncemore init`, the media are made with ffmpeg's test sources
(`testsrc2`, `sine`, `aevalsrc`, `drawtext` reading its text from files),
so nothing large is stored.

Making it found three faults, each fixed with its own entry: chapter
menus on NTSC (§133, part of 1.2.1), titlesets with buttons over a title
(§135), and discs of three titlesets or more (§136, in vtskit).

* `tests/test_testdisc.py`:
  * the project is valid as a DVD and as a Blu-ray, NTSC and PAL, 16:9 and
    4:3;
  * the checklist has the same rows in both languages and the report link;
  * the issue template exists;
  * the command, the app and the MCP tool make the project;
  * the DVD, through libdvdnav: eight menu buttons, the movie's streams and
    chapters, the chapter menu, 5.1 sound, and the buttons over a title
    jumping to chapter 3;
  * the Blu-ray, through libbluray: the movie's chapters and streams, and
    its pop-up (seven buttons over the movie) switching the sound to track 2.

## 135. A title with buttons over it has a titleset of its own

Buttons over a title (§114) are drawn by the title's first subpicture
stream. A titleset describes its subpicture streams once for all its
titles, so a subtitled title and a title with buttons in the same titleset
(the same aspect and sound) could not both be described. vtskit refused
the disc ("title 2 differs in its streams from title 1"), and the build
stopped after encoding everything.

Titles are still grouped into titlesets by aspect and sound, but a title
with buttons does not join a group with a subtitled title, nor a subtitled
title a group with a title with buttons: it starts a titleset of its own.
Titles with neither join the first group of their format, as before, and a
title with buttons shares its titleset with titles without subtitles (their
jumps between them stay within the titleset). A disc may have 99
titlesets; nothing a viewer sees changes.

* `tests/test_testdisc.py` (`TestTitleButtonsTitleset`): the sample's two
  titles, one subtitled and one with buttons, at the same aspect and sound,
  get two titlesets, and one titleset when the first has no subtitles; the
  test disc's movie and its buttons title get two. The test disc's DVD
  build (`TestDvd`) failed without this.

## 136. Three titlesets and more again (vtskit 0.3.1)

Titles of different aspects or sound go into titlesets of their own
(§135 adds titles with buttons over them). Since oncemore wrote its DVDs
with vtskit (0.4.0), a disc of three titlesets or more stopped at the end
of the build: vtskit gave the VMG's titleset attributes one sector, and
each titleset takes 780 bytes of it. The sample has two titlesets and the
tests built no disc with more; the player test disc (§134) has four.

vtskit 0.3.1 gives each VMG table the sectors its content needs, the same
bytes dvdauthor writes for three titlesets (vtskit#31). This change was
made in the vtskit repository from this project's session, at the
maintainer's request, as an exception to vtskit having its own session.
oncemore takes the release with `tools/vendor.py vtskit --pypi 0.3.1`.

* `tests/test_testdisc.py` (`TestDvd`): the test disc's DVD, four titlesets,
  builds and plays through libdvdnav; it failed with vtskit 0.3.0.

## 137. 1.3.0: the player test disc released

The player test disc (§134) and the fixes it led to (§135, §136: discs of
three titlesets or more, which every DVD build since 0.4.0 refused) go out
as 1.3.0, published by the release workflow run by hand (§128); notes in
`docs/release-notes/v1.3.0.md`. A minor release: a new command and a New
Project option; projects of 1.2 open unchanged.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its zips.

## 138. A root SKILL.md over the CLI and the MCP server

The AI Video Production OS lists oncemore as an optional component
(納品, disc authoring) and its marketplace loads a repository with a
`SKILL.md` at its root as a single skill; oncemore had the commands, the MCP
server and `oncemore contract --json`, but nothing an assistant reads to
know when to use them (ECOSYSTEM_ROADMAP.md step 2).

`SKILL.md` adds no command and changes none. It says when to use oncemore
and when not (editing the videos, copy protection), lists every CLI command
with its options and every MCP tool, the JSON Lines output and the exit
codes, what needs macOS (Oncemore.app; `--iso-tool hdiutil`; `burn` through
`hdiutil` on macOS, `growisofs` on Linux, refused on Windows) and what to
be careful with (burning writes and closes a physical disc, so only on
request; `build` replaces the disc folders in its output). The frontmatter
is `name` (the contract's `skill_id`, `oncemore`) and `description`, kept
to plain YAML scalars without `: ` so a strict parser reads it; no
`.claude-plugin/plugin.json`, which the marketplace does not need for a
single skill and which would add a version to keep in step.

A skill file that names a command or option that does not exist sends the
assistant into an error, so the test reads the names from the code rather
than from a list kept by hand. The repository has no PyYAML (standard
library only), so the frontmatter is checked with a small strict reader, as
ffmpeg-skill does.

* `tests/test_skill.py`:
  * the frontmatter has only `name` and `description`, `name` is the
    contract's `skill_id`, the description is 20 to 1024 characters with no
    `<` or `>`, and no unquoted value would break a strict YAML parser;
  * every `` `oncemore <command> ...` `` names a subcommand of the CLI's
    parser and every option on it is one of that subcommand's options;
  * every subcommand and every command in the contract is named;
  * the MCP tools table lists exactly the server's tools;
  * the exit codes of the error classes are given.

## 139. Caption notes cue by cue (dvdcc 0.2.0)

dvdcc 0.2.0 reports what a pop-on caption cannot carry as written cue by
cue: each note names the cue's number and start time
(`cue 3 at 00:00:06.500: ...`) instead of one total line for the whole file
("N character(s) have no closed-caption character and became spaces"), and
it says more: lines longer than 32 characters (wrapped), words longer than
a row, rows past the fourth (left out), WebVTT vertical text, and a caption
shown late. `captions.check(cues)` returns the same findings as data. It
also drops WebVTT ruby readings (`<rt>`, `<rp>`) and decodes WebVTT
entities.

oncemore takes the release with `tools/vendor.py dvdcc --pypi 0.2.0`. The
notes reach `validate` and `build` as warnings on `titles[N].captions`, one
per finding, as before; nothing in oncemore parsed the old text.

* `tests/test_captions.py` (`test_notes_cue_by_cue`, `test_pop_on`): the
  notes of a subtitle file through oncemore name their cue and time, and
  `check` finds the cue that has characters with no caption character;
  both fail with dvdcc 0.1.1.

## 140. One disc per session, in batch

A congress that hands each speaker the recording of their talk needs one
disc per session, each with the same menu; with `iso` that was one project
per session, kept in step by hand (ECOSYSTEM_ROADMAP.md step 5).

`oncemore batch <template> sessions.csv -o <folder>` builds them all from one
template project and a CSV with a row per session.

* The template is an ordinary DVD project. `{{column}}` in any of its texts
  takes the row's value of that column, so the disc label, a title's source
  and name and the menu texts can change per session while everything else
  stays the same. Placeholders are plain text replacement in strings only
  (numbers, chapter lists and the like are the template's); a placeholder
  with no column is an error, a column no placeholder uses is ignored.
  `{{` `}}` are used, not `{ }`, because chapter-menu `label_format` already
  uses `{n}`.
* The `name` column is required and names each image (`<name>.iso`): file
  name characters only, and unique without regard to case (images of two
  rows may otherwise land on the same file on macOS).
* Every row is built into a project and its media probed as a build would
  (on a copy of the project) before anything is encoded, and every problem
  is reported with its row, so a missing or unreadable video in the last
  row does not stop a batch an hour in.
* Paths stay relative to the template's folder, so every row shares its
  `.oncemore-cache`: a menu that is the same on every disc is encoded once.
* Only DVD: the verification reads the image's ISO 9660 directory, which a
  Blu-ray image (UDF 2.50 only) has not; a Blu-ray template is refused.
* Each image is written by the built-in writer and verified before its
  build folder is deleted: its UDF volume name is the label, and every
  VIDEO_TS file in the image (found through its ISO 9660 directory, read
  independently of the writer) has the size and SHA-256 of the authored
  file. A difference stops the batch.
* `manifest.json` lists each image (row, name, label, bytes, SHA-256, what was
  verified). It is written empty when the builds start (an earlier run's
  list does not stay) and again after each image, so a batch that stops
  still says what it finished.
* The contract gains `disc.batch_images` (`oncemore/batch`); nothing else in
  it changes.
* `examples/batch` is a three-session template; `tests/test_batch.py` builds
  it into three verified images and one manifest, checks that a changed byte
  in an image or another session's label fails verification, and that the
  CSV's problems are named by row before anything is built.

## 141. 1.4.0: one disc per session, in batch

`oncemore batch` (§140), the per-cue caption warnings of dvdcc 0.2.0 (§139),
the root `SKILL.md` (§138) and `oncemore contract --json` go out as 1.4.0,
published by the release workflow run by hand (§128); notes in
`docs/release-notes/v1.4.0.md`. A minor release: a new command, and the
contract gains `disc.batch_images`; projects of 1.3 open unchanged.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its zips.

## 142. A disc from a typed build request

An editing agent that has finished a recording could only name oncemore in a
handoff; the disc was then made by hand from the same titles, chapters and
menu texts the agent already had (ECOSYSTEM_ROADMAP.md step 4).

`oncemore request request.json` reads a **build request** and `oncemore iso
--request request.json --confirm TOKEN` (or `build --request`) builds it.

* The request is `schema/build-request.schema.json`
  (`oncemore/build-request@1`, a copy in the package, checked equal by a
  test): the label, `dvd` or `bluray`, the standard and aspect, a menu
  heading with up to three lines and the button labels, and up to five
  titles in play order, each with its source, chapters with names and
  subtitle tracks. It holds what the asker decides (what is on the disc and
  what it is called), not how oncemore lays it out; a project can say more,
  and anyone who needs more writes a project.
* oncemore makes the project: one menu (heading, lines, PLAY or PLAY ALL and
  a button per title, CHAPTERS for a single title with chapters; with several
  titles, the button of a title with chapters opens its chapter menu, whose
  first chapter plays it from the start), a chapter
  menu labelled with the chapter names for every title with more than one
  chapter, every title back to the menu at its end. Five titles is what fits
  the menu's grid on NTSC with the heading and three lines.
* The project is built as if its file were the request: paths are relative
  to the request, and the encode cache is the request folder's. No project
  file is written.
* **Confirmation.** The agent's plan asks the user to confirm a disc before
  it is made (approval CONFIRM); the token carries that confirmation to the
  build. `request` checks the request as `validate` does (media probed, size
  plan) and prints the project it makes and a token: the SHA-256 of the
  request's canonical JSON with the size and modification time of every file
  it names (16 hex). `--request` builds only with that token, and checks it
  before the media are looked at; a different token, or none, exits 2 and
  says to run `request` again. Hashing the media themselves was left out:
  a day's recording is many gigabytes, and size with modification time tells
  a replaced file.
* **Read back.** A DVD image built from a request is read back: the title
  table in VIDEO_TS.IFO and the part-of-title table of each VTS_nn_0.IFO
  (found through the image's ISO 9660 directory) give each title's chapters,
  which must agree with each other and with the request (`verified`). A
  Blu-ray image (UDF 2.50 only) is not read back.
* The contract gains `disc.build_request` (`oncemore/request`) and a
  `build_request` section naming the schema, the commands and the token;
  nothing else in it changes.
* The agent's side (writing the request from its plan and running it after
  the user confirms) is the agent's step; the request is the interface.
* `examples/request` is a day with three sessions; `tests/test_request.py`
  builds it into an image whose title has three chapters, read back, and
  checks that a missing, wrong or stale token is refused.

## 143. The Mac app's zips named for the kind of Mac

The release's two zips were named for the CPU architecture,
`Oncemore-<version>-arm64.zip` and `-x86_64.zip`. Those are developers'
words: someone with an M1 Mac does not know that "arm64" is theirs. From the
release after 1.4.0 they are named for the kind of Mac people know:
`Oncemore-<version>-AppleSilicon.zip` (an M1, M2, M3, M4 or later chip) and
`Oncemore-<version>-Intel.zip`, and the README says where to look (*Apple menu ›
About This Mac*, under *Chip* or *Processor*). Releases up to 1.4.0 keep their
names.

One universal zip for both was weighed and left: the app carries its own
Python and ffmpeg, which would have to be built for both architectures and
joined, about doubling the download (some 100 MB) to spare a choice the
names now make plain.

Only the file name changes: `macos/build_app.sh` maps the architecture it
builds for to the kind (`arm64` → `AppleSilicon`, `x86_64` → `Intel`); the
release workflow already takes `dist/Oncemore-*.zip` whatever follows.

* `tests/test_promises.py` (`test_zips_named_for_the_kind_of_mac`): the
  build script names the zips so and both READMEs give the new names, not
  the old; `test_signed_and_notarised_from_1_0` checks that the current
  version's release notes name both zips, with the names of its time.

## 144. Chapters where a stage recording falls silent

A videographer who films dance recitals delivers each one on Blu-ray, and
the most costly step is the authoring: a recording of one take, a list of
the teams in the order they danced (kept in Excel), a chapter where each
team starts, and a menu with a button a team. The acts are told apart by a
pause of a few seconds between them. This was work by hand, or for an AI
assistant using ffmpeg-skill and oncemore; it is the same every time, so it
is now a command that needs neither the network nor an assistant.

`oncemore chapters <project> --names teams.xlsx [--silence 5] [--noise -40]
[--preroll 1] [--title ID] [--menu-id program] [--write]`:

* The pauses are ffmpeg's `silencedetect` on the title's recording: quieter
  than `--noise` dB for at least `--silence` seconds. A chapter is always at
  the start (the project adds one there anyway, so the first act starts at
  0 and button n is chapter n), and the next acts start `--preroll` seconds
  before the sound comes back, at most half the pause. A pause at the very
  start or running to the end starts no act.
* The names are the column headed `チーム名` (or 演目, 名前, Name, Team,
  Title) of the first sheet of an .xlsx, or of a CSV (UTF-8, or Shift_JIS as
  Excel on a Japanese Windows saves it), down from the heading, empty cells
  skipped; without a heading, the first column. An .xlsx is read with the
  standard library (a zip of XML parts: the sheet named by the workbook's
  relationships, the strings it shares, rich text joined).
* Nothing is guessed: when the parts and the names are not as many, it
  stops, listing the pauses found and saying which way to move the
  threshold (applause or an MC between acts can fill a pause, which is why
  the level is a setting).
* Without `--write` it only shows the chapters. With it, they go into the
  title as `{time, name}` (a name cut to the schema's 60 characters), with a
  menu of text buttons, `01  name` in two columns of six a page (pages
  turned with PREV / NEXT, a page number on each), PLAY ALL, and, unless
  already set, the disc starting on the menu and the title returning to it.
  The project is checked first and the version before kept in
  `.oncemore-backup`, as the app saves.
* A long name is shortened with "..." to its column. The width is
  estimated from the menu font as measured (a full em for a wide character,
  a quarter for a space, about 0.6 for the rest) on the picture as shown,
  squeezed into the 720-wide grid by the disc's aspect (16:9 makes letters
  narrower in the grid, 4:3 wider).
* `--template FILE.xlsx` writes the workbook to fill in: a sheet
  `チーム名` (No. and team name, the heading row frozen and bold) and a sheet
  `使い方` saying what to do, in Japanese and English.
* `--marker SOUND [--match 0.6] [--marker-at start|end]`: where the pause is
  not quiet (applause, an MC) but the same music opens every act (the
  "attack" video), an act starts at each play of that music. The recording
  and the marker become envelopes, ffmpeg's work: six octave bands (125 Hz
  to 4 kHz) band-passed, squared, smoothed and resampled to ten values a
  second, in dB. The normalised cross-correlation of the marker's envelope
  along the recording's (the mean taken out, so a louder or quieter play
  matches the same; the window's sums from running totals, the products
  summed in C) peaks where it plays; peaks over `--match`, a marker's
  length apart, are the plays. A peak can be a single frame wide, so the
  first look is at envelopes averaged over three frames (every frame of
  them), and only near what comes within 0.25 of the match is every frame
  of the full envelope scored. An hour of recording: about 35 s, nearly all
  of it ffmpeg's. No audio fingerprinting library: none is in the standard
  library, and this is enough for a known piece played whole.

In the app: **Timeline > Add chapters from a list of names…**. The names
are written or pasted one a line, or opened from Excel or CSV
(`POST /api/names`, read from a temporary copy); the pause or the jingle
(one of the project's sound or video files) is chosen; **Find** asks the
server (`POST /api/chapters_plan`, with the project as the app has it) for
the chapters and the menu, and **OK** puts them in, undoable as any edit.
**Save an Excel template** writes it to the project's exports folder (a
download would not reach the Mac app's window). For AI assistants: the MCP
tool `chapters_from_names` (names, or a names file), which shows unless
asked to write. A recording made of clips is refused.

* `tests/test_silencechapters.py`: the marker's three plays found at three
  loudnesses over a hiss, the acts at their starts and ends, the wrong
  number of names refused, other music not matching it; the template's sheets and heading; an
  .xlsx as Excel saves it (shared strings in rich-text runs, numbers as
  floats, a heading under a title row), CSV in UTF-8 and Shift_JIS, the
  files refused; the act starts (pauses at either end, preroll); the menu of
  25 names on NTSC and PAL, 16:9 and 4:3, three pages without overlapping
  buttons; on a recording of three acts, the pauses found, the chapters
  shown and then written (with the menu, the first play and a backup), the
  project valid, a list of the wrong length refused with the pauses listed,
  and `--template`; in the app, a list read from Excel, the plan, the
  refusal and the template saved, and the dialog driven in a browser to a
  saved project; the MCP tool showing the chapters and refusing a list of
  the wrong length.

## 145. Check for Updates can download the update

Help > Check for Updates only showed the version and opened the releases
page: oncemore never touched the network (a promise in the README,
guarded by `tests/test_promises.py`). The maintainer wants the update downloaded from there. The promise
becomes: no network access but the one the person asks for.

* `oncemore/update.py` is the only module that reaches the network, and
  only from the app's two update endpoints, when the person presses
  **Check** or **Download**: nothing at start, nothing in the background,
  nothing from the CLI. HTTPS only, to GitHub's hosts only (the API, and
  the hosts its release files redirect to; a redirect elsewhere is
  refused). The request carries a `User-Agent` with oncemore's version and
  nothing else about the person or the machine.
* **Check** reads the latest release (`/repos/kajisho5/oncemore/releases/
  latest`): newer than this version or not, what is new in it, and the zip
  for this Mac (Apple silicon or Intel, §143's names; up to 1.4.0 the CPU
  names). Off a Mac there is no zip: the dialog gives the pip command.
* **Download** fetches SHA256SUMS first, then the zip into the Downloads
  folder (another name if one is there) with its progress; a zip whose
  SHA-256 is not the release's is deleted, never kept. Only the zip of the
  release the last check found can be downloaded (the page cannot name
  another). On a Mac it is shown in Finder.
* Nothing is installed: the person quits oncemore, unzips the new app and
  replaces the old one. Replacing a running, signed app by itself (as
  updater frameworks do) was left out: more to go wrong, and only testable
  on a real Mac; the zip is signed and notarised, so it opens as the first
  one did. A check at start was left out too: it would connect every time.
* The Python inside the Mac app has no certificates of its own; on macOS
  the system's `/etc/ssl/cert.pem` is used.

* `tests/test_update.py`, against a local stand-in for GitHub: newer or
  not, the zip for each kind of Mac and by the old names, a download kept
  only when its SHA-256 matches (and not over a file there), a redirect
  away from GitHub and a non-GitHub address refused, the real allowlist
  HTTPS-only; the app's endpoints from check to download to reveal, with
  nothing to download before a check. `tests/test_promises.py`
  (`test_no_outbound_network`): no network module anywhere but
  `update.py`, whose hosts are GitHub's and scheme HTTPS, imported only
  inside the server's two update endpoints.

## 146. The jingle taken from the recording itself

Chapters at a jingle's plays (§144) needed a file of the jingle. A
videographer has the recording, not the show's sound files. `--marker-from
TIME [--marker-length 8]` (in the app: *a jingle as it plays in this
recording*, its start at the playhead; for AI assistants: `marker_from`)
takes the marker from the recording: ffmpeg cuts that stretch to a mono
16 kHz WAV in a temporary folder, deleted afterwards, and it is matched as
a marker file would be. The play it was cut from is found with the others
(it matches itself). Less than a second, or a time past the recording's
end, is refused.

* `tests/test_silencechapters.py` (`test_from_the_recording`,
  `test_from_the_recording_cli`): the jingle cut from its first or its
  second play finds all three plays; a time past the end and a marker under
  a second refused; the same through `oncemore chapters --marker-from`.

## 147. 1.5.0: chapters from a list of names, and updates downloaded

Chapters for a stage show from a list of names, at its pauses or at a
jingle's plays, the jingle taken from the recording itself (§144, §146),
Check for Updates downloading the update (§145) and
the zips named for the kind of Mac (§143) go out as 1.5.0, published by the
release workflow run by hand (§128); notes in `docs/release-notes/v1.5.0.md`.
A minor release: a new command, a new MCP tool and the contract's
`disc.chapters_from_silence`; projects of 1.4 open unchanged.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its two zips, by the kind of Mac.

## 148. The Excel template downloadable

The list to fill in for chapters from names (§144) could only be written by
oncemore (`--template`, or the app's dialog), so it could not be handed to
someone before they had installed it. `examples/recital/teams-template.xlsx`
is now committed, linked from the README (a download link to the file on
main) with `examples/recital/README.md` saying how to fill it in and bring
it in. So that the copy cannot drift from what oncemore writes, the
template is written byte for byte the same every time (each zip entry with
a fixed date and mode), and a test compares the two.

* `tests/test_silencechapters.py` (`test_committed_template`): the
  committed file is the bytes `write_template` writes, twice the same; the
  READMEs link to it.

## 149. A menu a page for a long list of names

The menu of names made by `oncemore chapters` (§144) held all its pages in
one menu, a button a name plus PLAY ALL, PREV and NEXT; a menu holds at most
36 buttons, so a list of 34 names or more was refused by the project check
when written (the template has 40 rows). Each page is now a menu of its own,
`program` then `program-2`, `program-3` and so on, with PREV and NEXT
linking the menus (from the first page PREV goes to the last, from the last
NEXT to the first, as the pages of one menu do). A page holds 15 buttons at
most, so the 99 names a title can have chapters for fit in 9 pages.
Writing a list again replaces `program` and every `program-n`, so pages of a
longer list do not stay behind. More than 99 names are refused before the
recording is read, with a hint to split it into two titles; nothing is
guessed. The app's dialog takes every page the server returns (`menus`).

* `tests/test_silencechapters.py` (`test_up_to_99_names`): 34, 40 and 99
  names make valid projects on NTSC 16:9 and PAL 4:3, at most 15 buttons a
  menu, PREV / NEXT linking the pages, no overlaps, and on a Blu-ray each
  page a menu title, NEXT from the last back to the first and the last name
  playing from its own chapter mark; a shorter list removes
  the longer list's pages. (`test_more_than_99_names`): 100 names refused by
  `plan` and `apply`.

## 150. 1.5.1: a menu a page released

The fix of §149 goes out as 1.5.1, published by the release workflow run by
hand (§128); notes in `docs/release-notes/v1.5.1.md`. A patch release: no
new feature, no change to the project format; a project written by 1.5.0
with a menu `program` of up to 33 names opens unchanged, and writing its
list again makes the pages as menus.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its two zips, by the kind of Mac.

## 151. Chapters from names: a bug check of 1.5.1

Checked against how the feature is used at a recital: a list filled in on
Japanese Excel, a real DVD and Blu-ray of 40 names played through libdvdnav
and libbluray (pages turned both ways, a name playing its chapter, the
title back to the menu), 100 names refused in the app with its hint, and
the chapters edited by hand afterwards. Three faults, fixed:

* Japanese Excel keeps the reading of text typed through an input method
  with the string (`<rPh>`, holding a `<t>` of its own). The reader took
  every `<t>` in the item, so "桜組" read as "桜組サクラグミ" and the heading
  "チーム名" was not found. Only the item's own `<t>` and those of its runs
  are read now. A cell without a reference (some writers leave it out)
  stopped the reader; it is the next column.
* A list headed other than "チーム名" (団体名, 出演者, 曲名 ...) was read
  from its first column, heading and numbers included. More headings are
  known; without one the first column is still read, and the dialog shows
  every name before anything is written.
* Moving a chapter keeps the numbers, but adding or deleting one by hand
  renumbered the chapters after it while the links to them stayed, so a
  name's button played the act before or after it. The app now relinks
  `chapter:<title>:<n>` everywhere (menu buttons and overrides, end
  actions, first play, the title key, playlists) when a chapter is added
  or deleted; a deleted chapter's links go to the chapter before it, whose
  part now holds it. This holds for every menu, not only the one of names.

A second round looked at it from three sides at once: the code read for
faults with each one reproduced, the app's dialog driven in a browser like
a person would, and the detection measured on long made-up recordings.
Fixed as well:

* Reading the list: a heading earlier in the row (曲名) no longer wins over
  チーム名 (the headings are looked for in their order); a line break in a
  cell is a space (it made a label of two lines whose buttons overlapped);
  a CSV with a classic Mac's line ends (CR) is read, not a traceback; a .txt
  is read as tab-separated when it is, and in UTF-16 (Excel's "Unicode
  text"); a hidden first sheet is passed over; a file sent by the app is
  named as the person's, not as its temporary copy.
* The sound: ffmpeg writes a time near 0 in e-notation (`4.16667e-05`),
  which was read as 4.167 s and made an act; the end of the sound is where
  ffmpeg's reading of it ended, not the container's duration, which a
  longer picture or a file streamed without one gets wrong, so a pause to
  the end made an act; with the chapter after the jingle, a jingle ending
  the recording made a chapter at its very end; the sound of a title with a
  separate recorder's track (its first audio track's own file) is read,
  and a `~` path resolved, as the project does.
* `oncemore chapters --write` wrote `project.oncemore.json` of the folder
  even when another project file was named; it now writes the one named,
  and keeps the version before each write (the app's backups, made at most
  every five minutes, skipped one; two asked for in the same second are
  `project-<time>.json` and `project-<time>-2.json`, kept in that order). Bad values (`--marker-from abc`, a
  negative `--preroll`, `--silence 0`) are messages, not tracebacks; a
  jingle taken too near the end says so without naming a temporary file.
* The menus: they go after the project's own menus, and an earlier list's
  where they were, so the disc's root menu (its first menu) is not taken
  over; a second recording's list makes its own `program_<title>` rather
  than replacing the first's; a link to a page a longer list had and a
  shorter one has not goes to the first page; a page is `-2` to `-9`, so a
  person's menu `program-2025` is not taken for one; the heading stops short
  of the page number.
* The app's dialog: a result that comes after its dialog was closed is
  dropped (it filled the next dialog, and its OK threw); the names are
  each title's and kept as typed (saving the template closed the dialog
  and lost them); the same file chosen twice is read twice; the jingle's
  start is asked for instead of falling back to pauses; the parts and the
  names not as many is said in the dialog's own words, Japanese included,
  not with the command line's options; the AI tool refuses an empty name
  rather than dropping it.
* The jingle: the measurement on made-up recitals with known plays (10 to
  60 acts, up to three hours, codecs and containers, a hall, a crowd)
  found plays missed. The envelope's step down to 10 values a second rings
  below zero where the sound fades, and those values were read as -100 dB
  in sound that plays (a third of the frames); they are the floor, -60 dB,
  now. Of ten plays, a hall's echo lost two before and none after, a crowd
  22 dB under the jingle five and none, a crowd 18 dB under all ten and
  none; two and three hours of clean recording were one play short each
  before and none after. A jingle file exported with silence before or
  after it lost plays (seven of ten with a second before and three after)
  and put every chapter early by the silence before it; the silence at its
  ends is cut off (quieter than -60 dB) before it is matched, so every play
  is found and the chapter falls on the jingle's first sound. With
  `--marker-at end` the chapter falls where its sound ends, a fade below
  -60 dB left out (0.4 s before the file's end for the jingle measured). The hint no longer suggests a shorter clip of the jingle: one of
  2 to 3 seconds matched other music.

Not changed: a pause between acts must be silent; applause or an MC
between acts is not, and the jingle (§146) is the way then. ffmpeg judges
silence by each sample's peak, which in room noise sits about 13 dB above
its average, so at the default `--noise -40` a room noise from about
-50 dB (average) finds no silences; the hint's higher `--noise` is the
answer, and the dialog shows how many parts it found before anything is
written.

* `tests/test_silencechapters.py` (`test_japanese_excel_readings`,
  `test_other_headings`, `test_chapter_added_or_deleted_by_hand`): the
  readings left out and a cell without a reference read; a heading 団体名;
  in the app, a chapter added between two acts and deleted again, and an
  act's chapter deleted, with the buttons and a playlist range following.
* `tests/test_chapters_bugcheck.py`: one test a fault of the second round
  (each fails without its fix); `tests/test_silencechapters.py`
  (`test_dialog_says_it_plainly`): the dialog's messages, the names kept, a
  late result dropped.

## 152. 1.5.2: chapters from names, checked

The fixes of §151 go out as 1.5.2, published by the release workflow run by
hand (§128); notes in `docs/release-notes/v1.5.2.md`. A patch release: no
change to the project format. A project written by 1.5.1 opens unchanged;
its menu of names stays where it is until the list is written again.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its two zips, by the kind of Mac.

## 153. Chapters from names: a third look

Three more sides at once: how the feature meets the rest of the project
(read in the code, each fault reproduced), the lists and recordings people
have (Japanese Excel's CSV, broken workbooks, a second audio stream, short
chimes, quiet and noisy halls), and the whole flow in the app in Japanese,
down to DVDs and Blu-rays played through libdvdnav and libbluray. Fixed:

* Labels: a name was measured as 0.62 em a letter, which capitals overrun,
  so `MOMOIRO DANCE WORKSHOP` ran into the second column and the build
  refused the menu after `--write` had written it. Labels are measured with
  the menu font's own advances (`fontfaces`), and a chapter's name under
  its picture in a chapter menu, which overlapped the next column's the
  same way, is shortened to its column too. A name with a character no
  menu font draws (an emoji) is refused when the list is written, by its
  number, not when the disc is built.
* The remote: the down key went by each label's middle, so under a wide
  name it skipped the narrow one below (08 to 10, past 09, on DVD and
  Blu-ray alike). The buttons of a list now say up, down, left and right
  themselves: row by row in a column, across to the same row, and to PLAY
  ALL or PREV / NEXT below.
* Which menu: the list written again found its menu only by the id
  `program`, so a renamed one was left on the disc, still linked, and a
  second made; a person's own `program` (or `program-2`) was replaced; two
  titles whose ids share 30 characters shared one. The menu is now the one
  whose name buttons play this title's chapters, whatever its id, else a
  free `program`, `program_<title>`, `program_<title>_2` ...; a menu of
  the project's own is never replaced (asked for by `--menu-id`, it is
  refused). A shorter list after a longer one set the end action and first
  play on copies of the title and disc it then threw away; links are now
  changed in place, inside scripts' text as well.
* Chapters set again by other commands (at intervals, at scene changes,
  from the source's markers) left the name buttons on what came at their
  numbers; each link now goes to the new chapter holding its old chapter's
  start. Adding or deleting one by hand now also moves the chapters named
  in scripts, on buttons over a title's picture and in the layer break.
* The sound: the title's own audio stream is read (`audio_tracks[0].stream`,
  a mixer's feed on the second stream), not ffmpeg's choice. A jingle of a
  second or two had no envelope at all (the filters hold back their last
  second): the marker is now padded and cut back to its length. A jingle
  taken from the recording a second early kept that second in a hall
  with some noise (plays missed, or every chapter a second early) and lost
  it in a quiet one; a marker's ends are now trimmed by its own loudness
  (30 dB under its loudest, never above -60 dB), so the chapter is on the
  jingle's first sound in any hall. The marker's messages name the
  recording and the time, not a temporary file.
* The list: a name Excel made a date or a time (a class "3-1") was read as
  its serial number (46082); it is refused with the cell. A damaged
  workbook, or another zip named .xlsx, gave a traceback; it is a message.
  A heading in half-width or full-width letters or with a note after it
  (`ﾁｰﾑ名（出演順）`), Excel's `_x000D_` escape, a row hidden in Excel (a
  team that withdrew) and a workbook with macros (.xlsm) are read.
* The app's dialog: names pasted as two columns from Excel (No. and チーム名)
  lose the numbers and the heading, as a file does; the server's messages
  for the usual slips (an empty template, an emoji, a date, a start past
  the end, a file that is no list) are said in the dialog's language; it
  says when a list written again will make its menu again (headings or
  colours changed by hand go back; Undo brings them back); the jingle's
  start is the playhead where the person put it, not the one last used;
  the way chosen is kept; the hints no longer ask for a shorter clip
  (§152) and point to the jingle when pauses are not quiet.

Not changed: a Japanese disc label becomes its letters and digits for the
disc's volume name (the UDF and ISO 9660 names), said as a warning; a
chapter's name changed by hand is not copied to its button (writing the
list again does); a chapter mark is dragged by its line.

* `tests/test_chapters_bugcheck.py` (`TestRound3`, `TestRound3Lists`,
  `TestRound3Jingle`, `TestSecondStream`, `TestRemoteDown`): each fault
  above (each fails without its fix); `tests/test_silencechapters.py`
  (`test_chapters_replaced_or_in_a_script`,
  `test_dialog_as_a_first_time_user`): in the app.

## 154. 1.5.3: chapters from names, a third look

The fixes of §153 go out as 1.5.3, published by the release workflow run by
hand (§128); notes in `docs/release-notes/v1.5.3.md`. A patch release: no
change to the project format. A menu of names written by 1.5.2 is found
again by its buttons when the list is written again.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its two zips, by the kind of Mac.

## 155. Chapters from names: a fourth look

Four more sides at once: the code of §153 read again (each fault
reproduced), the command line and the MCP tool as a person runs them, the
app's dialog in Japanese, and the discs through libdvdnav and libbluray.
Fixed:

* Which menu: a page id is at most 40 characters, but a list's second
  choice of id (`program_<title>` when `program` was taken) was cut to 40,
  and its page 2 (`-2`) made the project invalid for a title id of 32
  characters or more; ids are cut to 38. The app renames one menu: with the
  first page renamed, the list written again made new pages beside the old
  `program-2`, which kept the old names. Every page of an earlier list of
  the title is now replaced, whatever its id, and links to a page that goes
  move to the first. A button a person added to a page (BACK to the main
  menu) made it "the project's own", and a second menu was made that
  nothing linked to; a page is now known by its name buttons alone, and
  the buttons, texts and background a person added are kept when it is
  made again (a remote key to a name that is gone is dropped).
* The fonts: a disc font file that was not there was said as every name
  having a character no menu font draws; it is said as itself. A list with
  such a name is refused before the recording is read, in the preview as
  in the write.
* The list: a name like a heading with a note (`チーム（赤）`, `Team: Red`)
  second or later in a list with no heading took the names above it away;
  under a name in its column, only a heading as such is one. One column
  pasted from Excel with its heading kept the heading as a name. A date
  cell Excel wrote without its reference was said as ": a date"; it is
  said with its cell. The app took no .xlsm, which the reader reads.
* The sound: a recording with no sound gave ffmpeg's "matches no streams";
  it is said as that (and a title's track asking for a stream the file
  does not have).
* The write: a second recording's list when the disc already starts
  elsewhere left its menu and title out of reach, and only `validate` said
  so; the write now says what it left out of reach. The template's next
  command quotes the path.
* DVD: menus past the seventh have no register to remember their button,
  and their pre set none, so page 8 of a list of 99 opened on the button
  number pressed on page 9 (PREV, button 5, is name 89 on page 8), and a
  second Enter played it. A menu that would remember its button but has no
  register left now starts on its default button (the first unless set).
* Blu-ray: the arrow keys were worked out again on the menu scaled to HD,
  where x grows more than y, so down from CHAPTERS on a main menu with two
  more links skipped the button right under it. They are worked out at the
  DVD menu's scale, so they are the same on both discs.

* The app's dialog: names or the way changed while the recording was read
  got the result for the old ones, and OK put the old names in; a result
  is now dropped when anything changes after Find. Pressing OK just after
  such a change shrank the dialog under the pointer, and a selection
  dragged out of the dialog closed it (and lost minutes of reading): a
  dialog's backdrop closes it only when pressed and let go on it. Tab left
  the dialog for the app behind it, and OK then put back the project as it
  was at Find, undoing what was changed meanwhile: a dialog takes the
  focus and keeps Tab in it, and OK refuses a result made from a project
  that has changed since. A workbook was read from its first sheet, though
  Excel opens on another (notes first, the list second): the sheet it
  opens on is read, and the dialog says which. Cells pasted from Excel
  with a line break or a quote in them came quoted; they are read as
  Excel means them. Names numbered on every line ("1. キッズ", "２．ジャズ")
  lose the numbers (the menu numbers them), and a zero-width space copied
  from a web page is taken out. 0 typed for a pause or a match was the
  default; a time typed in full-width digits is read; the last English
  messages (the pause's length, the jingle's, a file over 10 MB) are said
  in the dialog's language; the jingle hint says to put the playhead
  before opening the dialog, which blocks the player.

Not changed: closing the dialog does not stop the reading of the
recording it started (it ends on its own, and its result is dropped);
saving the Excel template from the dialog shows where it was saved in
place of the dialog.

* `tests/test_chapters_bugcheck.py` (`TestRound4`, `TestRound4Lists`,
  `TestRound4Discs`, `TestRound4Cli`): each fault above (each fails
  without its fix); `tests/test_silencechapters.py`
  (`test_dialog_as_a_first_time_user`, `test_dialog_while_the_recording_is_read`):
  in the app.

## 156. 1.5.4: chapters from names, a fourth look

The fixes of §155 go out as 1.5.4, published by the release workflow run by
hand (§128); notes in `docs/release-notes/v1.5.4.md`. A patch release: no
change to the project format. A menu of names written by 1.5.3 is found
again by its name buttons when the list is written again, and keeps what a
person added to it.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its two zips, by the kind of Mac.

## 157. A chapter menu's grid, sizes and margin

Six chapters a page in a 3 x 2 grid suited a short recording; a recital of
40 pieces made seven pages. `auto_chapter_menu` takes `chapters_per_page`
(1 to 12, default 6), `label_size` (10 to 40, default 22), `nav_size`
(BACK / PREV / NEXT, 10 to 40, default 26), `heading_size` (10 to 60,
default 32) and `margin` (left and right, 0 to 100, default 54).

* The grid is fixed by the count: 1 to 3 in one row, 4 as 2 x 2, 5 and 6 as
  3 x 2, 7 and 8 as 4 x 2, 9 as 3 x 3, 10 to 12 as 4 x 3
  (`project.CHAPTER_GRIDS`). The pictures keep the screen's shape and are as
  large as a column and a row allow; a row holds a picture, 8 lines, its
  label and a gap, so a label stays clear of the next row and of the BACK row.
  A taller label or heading takes its room from the pictures. Two pictures
  are at least 24 pixels apart: a picture's button reaches 10 past its frame,
  and buttons that touch are refused.
* A picture under a twelfth of the screen's height (40 of 480 lines) is too
  small to tell apart: such a combination is an error naming the count, the
  sizes and the margin, not a menu nobody can read.
* `chapter_grid()` with none of these set gives 1.5.4's coordinates to the
  pixel (thumbnails a quarter of the screen, rows at 72 and 248 of 480), so a
  project that sets none of them makes the same menus.
* The app's title inspector has a field for each, empty for the default.
* PREV and NEXT stay at x 400 and 560; the heading and BACK follow `margin`.

* `tests/test_chapter_grid.py`: the default grid and menus to the pixel on
  NTSC, PAL and Blu-ray; every count from 1 to 12 on NTSC and PAL, 16:9 and
  4:3, DVD and Blu-ray, with no picture or label on another, and laid out as a
  build lays them out with no two buttons touching; out-of-range
  values refused; a combination too tight is an error.

## 158. Where a chapter's thumbnail is grabbed

A thumbnail was always grabbed one second after its chapter's start (never
later than half way through it), to miss the black frame at a cut. A concert
that fades in from black needs more; a chapter that opens on a title card
needs none. `disc.thumbnail_offset` (0 to 10 seconds, default 1) sets it for
the chapter menus and for every thumbnail that follows a chapter;
`auto_chapter_menu.thumbnail_offset` sets it for one title's menu.

* The clamp stays: a thumbnail is never later than half way through its
  chapter. The last chapter is taken as at least twice the offset long, so
  the default gives the times of 1.5.4.
* A thumbnail keeps its offset (`Thumb.offset`), so `retime_thumbs` moves it
  by the same offset once clips are measured or a slideshow is fitted.
* A thumbnail with its own `time` keeps it.
* The app's disc settings have a field for it, empty for the default.

* `tests/test_thumbnail_offset.py`: the default gives the times of 1.5.4; the
  disc's offset, a menu's own, the half-way clamp, retiming, and values out
  of range refused.

## 159. A menu of names: its labels and colours

The menu of names (§144) was always PLAY ALL / PREV / NEXT, "01  name",
white on #101820 with a yellow highlight. A recital in Japanese wants
すべて再生; a school's colours want theirs. The CLI's `--menu-option
KEY=VALUE`, the app's "The menu's look" in the names dialog and the MCP
tool's `menu` object take `playall_label`, `prev_label`, `next_label`,
`label_format`, `background_color`, `highlight_color`, `select_color` and
`text_color` (`silencechapters.menu_options` checks them).

* Left out, each is what 1.5.4 made (`MENU_DEFAULTS`), and no `text_color`
  is written, so a list written with none makes the same menus.
* The button ids stay act<n>, playall, prev, next: the list is found again
  by them (§155), whatever they say.
* `label_format` is `str.format` with `n` and `name` (so `{n:02d}` works);
  one that cannot be filled in is refused with what went wrong.
* A label too wide for its place is cut with "...": PLAY ALL short of PREV
  (x 440), PREV short of NEXT (560), NEXT short of the edge.
* Writing the list again keeps a person's colours on a page (§155), but a
  colour given now wins: it was asked for.
* Colours are written upper case, as the project's are.

* `tests/test_names_menu_look.py`: the default as 1.5.4; every option on
  both pages, the ids unchanged and the list found again; a long label cut;
  an asked colour over a kept one; bad keys and values refused.
* `tests/test_silencechapters.py` (`test_menu_options`): the CLI's
  `--menu-option`, a malformed one and a bad colour refused before writing.

## 160. A slideshow's music fade and zoom

The music always faded out over the last 2 seconds (a quarter of the show
at most), and `pan_zoom` always zoomed to 110 %, in on one picture and out
on the next. A song that ends on its own wants no fade; a slow show wants a
gentler zoom.

* `slideshow.audio_fade`: 0 to 10 seconds, default 2; 0 leaves the music as
  it ends (no `afade` at all). Still at most a quarter of the show.
* `slideshow.pan_zoom` takes `true` as before, or `{amount, direction}`:
  `amount` 0.02 to 0.30 (default 0.10), `direction` `alternate` (default),
  `in` or `out`. `Slideshow.zoom()` writes the expression; with the
  defaults it is the one 1.5.4 wrote, character for character.
* Both are in the rendered video's cache key (`output_path`): `pan_zoom` as
  given, `audio_fade` when it is not 2, so a show with neither set keeps its
  key.
* The app's slideshow inspector: a fade-out field under the music, and,
  with pan & zoom on, its amount (in %) and direction.

* `tests/test_slideshow.py` (`TestFadeAndZoom`): the default graph and key
  unchanged; a shorter fade, none, the quarter cap; each direction and an
  amount of three decimals; the key follows both; out-of-range values and
  unknown keys refused.

## 161. Scene changes: a threshold of one's own, the gap checked

Three sensitivities (0.5, 0.35, 0.2) missed the slow dissolves of a wedding
video and found every flash of a concert. `oncemore scenes --threshold`
and the app's Threshold field take the scene score as a number, 0.05 to
0.95; given, it wins over the sensitivity. The least gap is 1 to 300
seconds (it was not checked: 0 made a chapter of every flash).

* `scenes.settings()` turns a sensitivity or a threshold and the gap into
  what `detect()` takes, and refuses what is out of range; the CLI and the
  app's server both go through it. `detect()` itself is unchanged.
* With neither given, it is medium and 10 s, as before.

* `tests/test_scenes.py`: `TestSettings` (each way in and each refusal);
  the CLI's `--threshold` and bad values; the server's `threshold`, and a
  threshold and gap out of range refused.

## 162. Chapters from names: the edge

A pause or a play of the jingle within a second of either end of the
recording starts no act (`EDGE`, §144): a recording that starts on the
hall's silence, or ends on the curtain call's jingle, is not an extra act.
A camera started a few seconds early wants more. `oncemore chapters
--edge`, the dialog's "Ends (s)" and the MCP tool's `edge` take 0 to 30
seconds (default 1).

* `plan()` takes `edge` and passes it to `act_starts()` and to the plays of
  a marker (cut from the recording too); `check_edge()` refuses what is out
  of range before the recording is read.
* It is in the result (`edge`) and in a mismatch's details; when it is not 1,
  a mismatch says it ("within 5 s of either end none counts"), the app says
  it in Japanese too, and the CLI's summary names it. With 1 the messages
  are as before.
* `apply()` does not use it: what it writes is the chapters `plan()` found.

* `tests/test_names_edge.py`: the default as before; a wider and a zero
  edge, for pauses and for a jingle; the value in a mismatch, and not said
  at 1; values out of range refused.

## 163. A disc theme

A disc in a school's colours set the same highlight, select and text
colour on every menu, and the chapter menus, generated at build, could not
take them except one title at a time. `disc.theme` holds
`highlight_color`, `select_color`, `text_color`, `background_color`,
`font_size` and `menu_duration`: what is taken when nothing more particular
is said. The order is an element's own (a button's `color`, `size`), then
its menu's (`text_color`, `font_size`, ...), then the theme, then the
built-in default.

* The menus one makes take all six. A chapter menu takes the colours and
  `menu_duration`; its sizes are its own (§157), as its layout is made for
  them. Its built-in background stays #101820 when the theme has none.
* A title's buttons take the highlight and select colours unless
  `button_colors` says.
* A menu of names (§144, §159) is written into the project with its colours,
  so the theme is taken when it is written: the theme's colours, then the
  `--menu-option` ones over them. A page written before keeps what it has.
* `menu_duration` is a still menu's loop: a menu with music or a video of
  its own still lasts as long as they do.
* No theme, or an empty one, gives exactly the menus of before.
* The app's disc settings have a Theme section; a value that is not one
  (a colour not #RRGGBB, a size out of 8 to 200) is left out.

* `tests/test_theme.py`: none and empty as before; every kind of menu and a
  title's buttons taking it; a menu's and an element's own winning; a menu
  with music keeping its length; the names menu; values refused.

## 164. A menu of names: names a page and columns

Twelve names a page in two columns (§149) made a list of 40 four pages of
small type on a big screen, and a list of six a page half empty. The menu
of names takes `per_page` (an even number from 2 to 24, default 12) and
`columns` (1 to 3, default 2), from `--menu-option`, the dialog and MCP.

* The names fill a column, then the next (as before); a page has
  ceil(per_page / columns) rows. The row pitch is 276 / rows lines of 480,
  at most 46 (six rows, as before), and the label size is 0.52 of it, at
  most 24; a column is 640 / columns wide less 20 for the gap. Twelve in two
  is 1.5.4's page to the pixel, its remote keys too.
* A column holds at most 11 names (labels of 13 and more); more is refused
  ("more columns, or fewer names a page").
* A list is at most 9 pages: the pages are <id>-2 to <id>-9, and a menu
  named program-2025 must not be taken for one (§155). A list of 99 names
  needs at least 12 a page; fewer is refused with how many it needs.
  MAX_NAMES stays 99.
* The remote: down and up go round a column through the buttons under it,
  left and right to the next column's name in the same row (or its last).
  Under the first column is PLAY ALL, under the last NEXT, under the middle
  of three PREV; with one column all three are under it. A button under a
  column that a short last page leaves empty is left to the player, as it
  was with two columns.
* Writing the list again with another grid replaces the pages; a page the
  new list has not is gone and links to it go to the first (§153).

* `tests/test_names_grid.py`: twelve in two as 1.5.4; every grid on NTSC
  and PAL, 4:3 and 16:9, with a short last page: each name once, in its
  column and row, the keys on the page and round the columns, every label
  within its column; the tightest and widest grids laid out as a build lays
  them out with no buttons touching; written again with another grid; bad
  values, too many rows and too many pages refused.

## 165. A slideshow advanced by hand: how long a picture plays first

A picture of a slideshow advanced by hand plays for a second, then is held
until Next or Play (`MANUAL_SECONDS`). A player that is slow to stop showed
the next picture's first frames as a flicker; one wanted a longer moment.
`slideshow.manual_seconds` takes 0.5 to 5 seconds (default 1), with
`advance: manual` only (without it, it is an error: it would do nothing).

* The pictures' durations, and so the chapters, follow it; the hold itself
  is the cell's still time, as before.
* The app's slideshow inspector shows the field when "Advance by hand" is
  on, and clears it when that is turned off.

* `tests/test_slideshow.py` (`TestManualSeconds`): the default as before;
  2.5 s moving the durations and chapters; out of range and without
  `advance: manual` refused.

## 166. 1.6.0: settings that were fixed, chosen

The settings of §157 to §165 and a chapter's name reaching its button
(§167) go out as 1.6.0, published by the release workflow run by hand (§128); notes in
`docs/release-notes/v1.6.0.md`. A
minor release: new keys in the project format (`auto_chapter_menu`,
`disc.thumbnail_offset`, `disc.theme`, a slideshow's `audio_fade`,
`pan_zoom` and `manual_seconds`) and new options on `oncemore chapters` and
`oncemore scenes`; a project that sets none of them builds the same disc as
1.5.4, and projects of 1.5 open unchanged.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its two zips, by the kind of Mac.

## 167. A chapter's name changed by hand reaches its name button

A chapter's name typed in the app's chapter list labelled the chapter menu
but not its button on a menu of names (§153, not changed then): the disc
showed the old name until the list was written again. Now the app asks
`/api/chapter_rename` and sets, in the same step (one Undo), the label of
each name button that plays that chapter on the title's pages of names
(`silencechapters.relabel`): the label holding the old name, whole or cut
short with "...", is made again from the new one, after its number in the
list's format, and cut to its column as a list's labels are (the pitch of
the list's columns; names all in one column are cut as two columns' are).
A label without the old name, one a person wrote, is left; a button is
found by the chapter it plays, so one moved by a chapter added by hand is
still found. A name the menu font cannot draw (an emoji) is refused and the
field goes back.

* `tests/test_chapter_rename.py` (`TestRelabel`): the new name, a long one
  cut and made whole again, a later page and a format of one's own, the
  number not taken for the name, the labels left; `tests/test_silencechapters.py`
  (`test_chapter_rename_api`, `test_chapter_renamed_by_hand`): the endpoint
  and the app, Undo taking both back.

## 168. A disc label in Japanese: the name a computer shows

A label in Japanese ("さくら幼稚園 発表会") was cut to its letters and digits
("DVD_VIDEO" when it had none), so the disc came up on a computer under a
name nobody chose (§153, not changed then). udfkit 0.3.0 (its own
repository, taken with `tools/vendor.py udfkit --pypi 0.3.0`) writes a
`udf_label` in any letters as the UDF logical volume and file set names,
which macOS, Windows and Linux show (blkid gives it as LABEL). The ISO 9660
name and the UDF primary volume name keep the normalised label: libdvdread
(VLC, mpv) takes a DVD's title from the primary volume and reads only the
low byte of a 16-bit character, so a Japanese name there came out as
garbage (seen with libdvdread 6.1 before the choice was made).

`disc.label` is unchanged in the project. When it is 1-32 printable
characters without emoji and differs from its normalised form
(`project.disc_name`), the project's `disc.name` holds it, the warning says
both names, and the built-in writer (DVD and Blu-ray) writes it; an outside
ISO tool (hdiutil, genisoimage) writes the label only and says so. A batch's
read-back checks the logical volume name too.

* `tests/test_disc_name.py`: which labels give a name, the project's
  warning, the DVD and Blu-ray images' three volume names.

## 169. 1.6.1: a disc label in Japanese

The name a computer shows for a disc labelled in Japanese (§168), with
udfkit 0.3.0, goes out as 1.6.1, published by the release workflow run by
hand (§128); notes in `docs/release-notes/v1.6.1.md`. A patch release: no
change to the project format; a label in A-Z, 0-9 and _ makes the same image.

* `tests/test_promises.py` (`test_signed_and_notarised_from_1_0`): the notes
  of the current version exist and name its two zips, by the kind of Mac.

## 170. The release's build tools: after the ffmpeg cache, meson from PyPI

The 1.6.1 release failed on the Intel Mac: `brew install meson` pulled a new
Python from Homebrew (built from source there, half an hour), and its links
clashed with the runner's own Python, so `brew link` failed before anything
was built. The tools were installed even when the app's ffmpeg came from the
cache, where none of them is used. In `release.yml` and `ci.yml` the cache
step now comes first, the tools are installed only on a miss, and meson
comes from PyPI in a venv on the PATH (ninja, pkgconf and nasm stay
Homebrew's: they need no Python).

* `tests/test_bundled_ffmpeg.py` (`test_build_tools_only_without_the_cache`).

## 171. Bug check 5: the settings of 1.6 and the Japanese label

A fifth check, of what 1.6.0 and 1.6.1 added, found these; each has a test
that fails without its fix.

* **A full-width space in the label.** A Japanese input method types U+3000
  between words; `str.isprintable` is false for it (and for a no-break
  space), so "さくら幼稚園　発表会" got no disc name. `disc_name` makes
  every space separator a plain space first. A label that still cannot be
  the name (over 32 characters, a character outside the Basic Multilingual
  Plane such as an emoji or 𠮷, a tab) is now said, with the reason, rather
  than dropped without a word.
* **The MCP `create_project` label** was normalised before it was written,
  so a Japanese label never reached the build; it is written as given.
* **NaN and infinity** passed the schema's minimum and maximum (every
  comparison with NaN is false) and stopped `validate` and `build` with a
  traceback; schemalite refuses a number that is not finite.
* **The last chapter's thumbnail** was taken as `2 × offset` long whatever
  the title's length, so with an offset of up to 10 s it could be grabbed
  past the end of a clip (a frame not on the disc). `thumb_time` takes the
  title's end: the clips' total (`clips.apply`, now retiming every title
  made of clips) or the recording's length (`build.inspect`). A menu's
  preview in the CLI and the app (and the app's menu export) now measures
  the clips and the recordings first (`clips.thumbnail_times`), as
  `simulate` already did, so it shows the frames the disc has.
* **Chapter menu labels** start at their picture and were as wide as a
  column, so the last column's (and a single picture's) ran past the
  screen's right edge at 1, 2, 4 and 9–12 a page, and on a Blu-ray at
  every count. They now stop short of the edge by the margin, up to 36
  pixels. Six a page on a DVD is unchanged; on a Blu-ray the label width
  is 498 rather than 642.
* **BACK, PREV and NEXT** were routed by geometry, which on a page without
  PREV (the first) or NEXT (the last) sent Right on BACK up into a
  picture; they now go left and right among themselves, round (as the
  menu of names' row does, §164).
* **A menu of names in 10 or 11 rows** (10 in one column, 20 or 22 in two)
  made labels whose highlight areas, with a name holding both "l" and "y",
  reached the next row, and the build refused the menu. From 10 rows the
  label is 0.40 of the row pitch rather than 0.52 (11 and 10 pixels in
  480 lines); up to 9 rows nothing changes.
* **Too many pages for a menu of names** hinted an odd number a page; the
  least number is rounded up to even, as `per_page` must be.
* **Renaming a chapter** (§167): a label a person wrote that merely
  contained the old name ("Bravo!" for "B") was cut into; the old name must
  now stand apart from the letters or digits around it ("1さくら" still
  holds "さくら"). Emptying the name of a chapter with a name button left
  the button with the old name and nothing to find it by again, so the
  next rename missed it; that is refused now.
* **README**: the slideshow example set `manual_seconds` with
  `"advance": "auto"`, which is refused; it is a comment now.

* `tests/test_disc_name.py`, `tests/test_mcp.py`
  (`test_create_with_a_japanese_label`), `tests/test_thumbnail_offset.py`
  (the title's end, clips, NaN, `TestPreviewTimes`),
  `tests/test_chapter_grid.py` (`test_labels_stay_on_the_screen`,
  `test_back_prev_next_go_among_themselves`), `tests/test_names_grid.py`
  (tall names at 10 and 11 rows, the even hint),
  `tests/test_chapter_rename.py`.

## 172. Bug check 5: the app

The same check, in the app; each fix has a test in `tests/test_app_round5.py`
that fails without it.

* A chapter's new name refused by the server (a character no menu font
  draws, or an empty name on a chapter with a name button, §171) is said in
  the app's language, and the old name comes back.
* The names dialog, with no settings from this session (after a reload),
  read nothing back, so writing the list again lost its look. It now reads
  the look from the list's pages (§159, §164): PLAY ALL, PREV and NEXT
  where not cut short, the colours that differ from the theme or the
  defaults, a label format that rebuilds every label, and the names a page
  and columns from where the first page's names are.
* An emptied disc label deleted the key and made the project invalid; it
  goes back to the previous label.
* The scene dialog showed the server's refusals in English and turned a
  least gap of 0 into 10. Its messages are in the app's language; only an
  empty field is 10, and 0 goes to the server, which refuses it.
* The menu editor ignored the disc's theme (§163) and thumbnail offset
  (§158), so it showed white text and frames a second in where the disc has
  the theme's colours and the offset. It takes the menu's value, then the
  theme's, then the built-in one, and the offset no later than half way to
  the next chapter, as the build does.
* Long Japanese labels in Properties were cut short with no way to read
  them; each carries its whole text as a tooltip.
* Enter or Esc pressed while an input method composes ended a label's edit
  (or closed a dialog); they belong to the input method now.
* The disc's thumbnail offset, theme size and theme duration typed out of
  range were emptied; they are brought into range, as the chapter menu's
  numbers are (§157).

## 173. 1.6.2: bug check 5

1.6.2 carries §171 and §172; `docs/release-notes/v1.6.2.md` says them for
the person using it.

## 174. A tester's report: removing a file, the greyed play button, an opening video that stops

Three things a tester of the Japanese app ran into; the tests are in
`tests/test_app_round6.py`.

* **Remove from project.** The media list had no way to take out a file
  (the trash button did nothing for it); the tester deleted it in the
  Finder. A file's shortcut menu now has *Remove from project*, and the
  trash button and Delete do the same for a chosen file (a title, menu or
  playlist and a menu's objects are deleted as before; clicking an object
  on the menu clears the chosen file, so Delete is for the object). A file
  the project still uses is not removed: the app says how many times it is
  used and points to *Replace asset…*, rather than leaving links to a file
  that is gone. An unused one, after a confirmation, goes through
  `POST /api/media_remove`, which moves it to `removed/` at the top of the
  project folder (its name kept, `name 2.ext`, `name 3.ext` … when taken)
  so it can be put back by hand; nothing is deleted. The server takes only
  a path of the media list (inside the project folder, not the cache,
  `removed/` or a skipped folder) and checks the saved project again (the
  app saves first), so a stale page cannot remove a file in use. The
  media list leaves out `removed/` at the project's top only (a `removed`
  folder inside `media/` is still listed). One file at a time: the media
  list chooses one.
* **The greyed play button.** While a playable copy of the title (or a
  slideshow) is prepared, the play button is disabled and Space does
  nothing; the progress was only in a small message under the picture. The
  button's tooltip now says the same (*Preparing preview… 42%*), and goes
  back to *Play (Space)* when it is done.
* **An opening video that stops.** Playing a title first and then the menu
  is `first_play: title:x` with the title's `end_action` a menu. A title
  without `end_action` already goes to the first menu; one set to `stop`
  (or a playlist, whose default is `stop`) leaves the disc stopped after
  it. The check now warns when the first play is such a title or playlist
  and the disc has a menu, naming the end action to set. Warnings are shown
  as the core writes them (English), as the others are. In the app,
  *Play first when the disc starts* on such a title or playlist says that
  its *When it ends* is Stop and should be a menu; the value is not changed
  for the person.

## 175. 1.6.3: removing a media file

1.6.3 carries §174; `docs/release-notes/v1.6.3.md` says it for the person
using it.

## 176. A list of names says what else it changes

A user asked whether to set the first act's chapter by hand before adding
chapters from a list of names. Writing the list replaces all of the title's
chapters, so that chapter (and any name typed for it) would go, and nothing
said so; the list also sets the disc's first play and the title's end
action to the menu of names where they were not set, which a person with a
main menu of their own does not expect.

`silencechapters.effects(before, after, title, menu)` compares the project
without and with the list and returns what else changes, each with a code,
its facts and an English message:

* `chapters_replaced`: the title had chapters (more than one at the start
  without a name) and they differ from the list's.
* `first_play` / `end_action`: unset before, the menu of names after, on a
  project with a menu of its own (named as `was`).
* `chapter_links`: when the chapters change, the buttons of the project's
  own menus with `chapter:<title>:<n>` and the playlists with an item
  `<title>:<n>` (or `<n>-<m>`): the number now plays another act. They are
  not moved; the person checks them.
* `pages_removed`: pages of an earlier, longer list that go (their links go
  to the first page, as before).

`oncemore chapters` prints them as `note:` lines before *Not written* and
with *Written*, and puts them in the result (`effects`, so the MCP tool has
them too). `/api/chapters_plan` returns them; the dialog lists them under
the chapters found, in the app's language, before OK, and when it opens on
a title with chapters says first that OK replaces them (Undo brings them
back). Nothing is refused: these are what the person asked for, said before
it is done. The app's `t()` now replaces every `{key}` in a text, not only
the first.

## 177. Thumbnails up to 120 s into a chapter

A user's stage is often still dark 10 s into an act, and asked for the
thumbnail at 30 or 45 s. `thumbnail_offset` (disc and
`auto_chapter_menu`, §158) went up to 10 s; it now goes up to 120 s, in
the schema and in the app's field (a number typed above it is brought to
120). The rule that a thumbnail is never later than half way through its
chapter stays, so a short chapter still gets a frame inside it; a chapter's
own poster frame (the timeline's *Poster*) still wins over the offset.

## 178. 1.6.4: what a list of names changes, thumbnails further in

1.6.4 carries §176, §177 and §179; `docs/release-notes/v1.6.4.md` says it for
the person using it.

## 179. A poster frame stays when the list is written again

The same user asked whether a thumbnail that does not work can be chosen
again by hand. It can: a chapter's poster frame (🖼 *Poster* in the
chapter list, `{time, poster}`) wins over `thumbnail_offset`. But writing a
list of names again made the chapters anew, and the poster frames went
with them, so choosing them had to wait until the list was final.

`apply()` now keeps each poster frame of the title's chapters on the new
chapter whose span holds its time (start up to the next start; the last
to the end); where two fall in one chapter, the first. The app's OK keeps
the poster the server returns (it set every poster to none). What it says
before OK (§176) says the poster frames stay.

## 180. A list of names: the limits that were fixed

Users of chapters from a list of names ran into six fixed settings.

* **The ends of the recording.** A recording often starts five to ten
  minutes before the curtain (announcements, pauses) and runs on after the
  last act, and `edge` (§162) took 0 to 30 s for both ends. `edge_start`
  and `edge_end` (CLI `--edge-start`, `--edge-end`; the server's body; MCP)
  set the two apart, each 0 to 900 s (a quarter hour); either left out is
  `edge`, which stays (default 1, now also up to 900). The result has
  `edge_start` and `edge_end`, and `edge` when they are the same (else
  null); a mismatch says "within A s of the start and B s of the end none
  counts" when they differ, as before when they are the same. The dialog has
  two fields, *Skip at the start* and *Skip at the end*, in place of *Ends*.
* **Pages and names a page.** A list was at most 9 pages (`<id>-2` to
  `<id>-9`), so 99 names needed 12 a page. It is now up to 50 pages, as
  many as 99 names take at 2 a page, so no `per_page` is refused for the
  number of pages any more. `is_page(mid, id, pages)` takes `<id>-n` for n
  from 2 to `pages` (and to 9 whatever `pages` is, as 1.6.4 did), with no
  leading zero, so "program-2025" and "program-05" are never pages. Where a
  page is looked for, the bound is the pages the list makes: a person's own
  menu "program-12" stops a list only when that list has 12 pages or more,
  and the server's `menus` are the pages that are also pages of names of
  the title. The menu id chosen leaves room for `-50` (37 characters, 38 as
  before with nine pages or fewer), and a page id over 40 characters is
  refused. `per_page` takes any number from 2 to 24 (odd ones too: nine in
  three columns is three rows); a column still holds at most 11 names. The
  dialog's select lists 2 to 24.
* **Chapter names.** A list's name was cut at 60 characters without a word,
  and the schema's `name` was at most 60, so a longer name typed in the app
  failed validation. Both schemas (and the build request's chapter names)
  take 120; `check_names` and `apply()` refuse a longer name by its number
  ("name 3 (...) is longer than 120 characters"; the app says it in its
  language), and the app's chapter name field has `maxlength="120"`.
* **The heading.** The pages' heading was the disc's label. The menu
  options `heading` (1 to 60 characters) and `heading_size` (16 to 48,
  default 36; 48 still ends above the first row) set it, from the CLI's
  `--menu-option`, the dialog's *The menu's look* and MCP's `menu`. Written
  again with no `heading`, the list keeps the heading the first page has
  when it is not the label (changed by hand, or by `heading` before), and
  its size when it is not 36; a list written with the label as its heading
  is made as before. The made heading is now told from a person's text by
  where it is (x 60, the heading's y), whatever its size, so a heading of
  another size is not kept twice. Label measuring (`label_font`) already
  takes the heading, so a Japanese heading picks a font that draws it. One
  case it cannot tell: a disc label changed after the list was written
  leaves the old label as the heading; `heading` (or editing the text)
  sets it again.
* **Preroll.** The app and MCP always started a chapter 1 s before the
  act's sound. The dialog has *Start before the sound* (0 to 10 s, step
  0.5, default 1) with the silence settings, sent as `preroll` and kept in
  `S.nlLast`; the server refuses a value outside 0 to 10; MCP takes
  `preroll` (0 to 10).
* **Chapters only.** A user with a top menu of their own and the chapter
  menu made from the chapters' names (`auto_chapter_menu`, which pages
  itself) wanted the list to set the chapters and their names and nothing
  else. `apply(..., names_menu=False)` (CLI `--no-menu`, the server's
  `no_menu`, MCP `no_menu`, the dialog's *No menu of names*) writes the
  chapters with their names and kept poster frames only: no page is made
  or changed, `first_play` and `end_action` are left, and `menu_id` is
  null. `effects(..., menu_id=None)` says what still applies (chapters
  replaced, buttons of one's own menus by number) and, when the title has a
  menu of names from before, `names_menu_kept`: it is left as it is and its
  buttons now play the new acts by number. The checkbox is ticked when the
  dialog opens on a title with `auto_chapter_menu` and no list's menu, else
  not.

A project that sets none of these gets what 1.6.4 made. `tests/test_names_fixed.py`:
the ends apart (silences and markers, the mismatch, the limits), 99 names
at 2 a page in 50 valid pages, `is_page`, a person's menu named like a
page, long title ids, a longer list written shorter, odd names a page, names
of 120 and 121 characters (schema and refusal), the heading as an option,
in Japanese and kept, chapters only (with and without an earlier menu of
names), and the CLI, the server, MCP and the dialog on an
ffmpeg-made recording. `tests/test_names_grid.py` and
`tests/test_names_edge.py` pinned the old limits (per_page 3 refused, 9
pages, edge 30.5 refused); they now pin the new ones.

## 181. Menu settings that were fixed

Users ran into values the menus kept to without a word. Each is now a
setting; a project that sets none of them gets the menus and encode
commands of 1.6.4.

* **The chapter menu's offset and length in the app.** A title's
  `auto_chapter_menu.thumbnail_offset` (0 to 120 s) and `duration` were in
  the format but not in the title's Properties > Chapter menu. They are
  there now, with fractions, empty for the disc's offset and the theme's
  length (or the music's or the video's).
* **Menus up to 30 minutes.** A 12-minute medley used as a menu's music was
  cut at 600 s. `menus[].duration`, `disc.theme.menu_duration` and
  `auto_chapter_menu.duration` go to 1800 s, and so does the length taken
  from the music or the video (`menu.MAX_MENU_SECONDS`); the menu's length
  field in the app takes fractions and brings a number above 1800 down to
  it. Nothing in the DVD's program chains limits this (a cell's time is
  hours, minutes, seconds and frames), but every menu and link transition
  goes in one file, VTS_01_0.VOB, which vtskit keeps under 1 GiB. A still
  menu of 1800 s is about 200 MB (13.6 MB for 120 s of a still picture
  measured here); a motion menu at its rate (6 Mbit/s, about 6.3 measured)
  fills the file in about 22 minutes, a limit three 600 s motion menus
  already reached. So 1800 s stays the limit, and the build now says when
  the menus are too large for the file as soon as they are encoded, before
  the titles are (it was said by vtskit after them). The Blu-ray menus
  have no such file and no cap of their own.
* **A fade-out.** `menus[].fade_out` (seconds, at most 10, default none)
  fades the menu to black and silence at the end of its length, as
  `fade_in` fades both in: `fade=t=out` on the picture and `afade=t=out` on
  the sound, before the silence after the music, on DVD and Blu-ray (where
  a menu that fades is a clip of its length, not a still). A menu that
  repeats fades at the end of each repeat; the fade-out starts at the loop
  point or later, or the build says so. The app's field is next to *Fade
  in*.
* **The generated chapter menu's layout.** `heading_align` and
  `label_align` (`left`, the default, or `center`), `page_format` (default
  `"  ({p}/{pages})"`, which is what 1.6.4 wrote; `{p}` and `{pages}`, with
  a format such as `{p:02d}`, and no other field, or the project is
  refused) and `thumbnail_mask` (`rectangle`, `rounded`, `ellipse`, given
  to the thumbnails as a hand-made button's `thumbnail.mask`). Centring is
  done when the project is read, with the menu font's widths that already
  fit the labels (§171): the heading between the margins (one wider than
  them stays at the margin), each label under the middle of its picture,
  kept on the menu. All four are in the title's Chapter menu panel.
* **The highlight's width.** `highlight_width` (1 to 12 px, default 3) on
  the theme and on each menu (the menu's wins; the generated menus take the
  theme's) sets the thickness of a frame, of the line under a label and of
  a drawn highlight's outline. A frame round letters stays a pixel clear of
  them, so a thicker one reaches further out (and a button's area with it).
  A frame round a picture (a thumbnail, an image button) keeps its outer
  edge where it was, at most 4 px out, and a thicker one goes over the
  picture's edge: its button's area does not grow, so a chapter menu's
  grid, whose pictures are 24 px apart, never comes to overlap. Blu-ray
  menus are laid out by the same code and get it too. The app's field is
  next to the highlight colour in the theme and in the menu's Properties.

## 182. Settings that were fixed: a title's fit, the Blu-ray's and the web version's quality, a fade between clips

People making recital and dance-show discs ran into values they could not
change. Each is now a setting; a project that sets none of them gets the
encode commands 1.6.4 wrote, word for word (`tests/test_video_fixed.py`
compares every command of a DVD, Blu-ray and web scenario, the thumbnail and
the clips' preview file with what 1.6.4 gave).

* **A picture of another shape.** A 4:3 camcorder recording on a 16:9 disc,
  or a phone's video, always got black bars; only a still clip could be
  cropped to fill (§36). A title has `fit` (`fit`, the default, or `fill`)
  and `background_color` (`#RRGGBB`, black when unset), the names a
  slideshow and a still clip already use. `fill` is `fill_crop` inside
  `fit_filter`, after the deinterlacing (an interlaced source is cropped as
  whole pictures, so no field is swapped) and before the scale. It applies
  to the DVD, the Blu-ray, the web version and the title's menu thumbnails.
  A still clip's `fit` now defaults to none, which takes the title's (unset
  on both: `fit`, as before); a video clip still has no `fit` of its own (the
  title's is for all of them). A slideshow title refuses both: it has its
  own. A picture used as it is (`transcode: false`) already has the disc's
  shape, so nothing changes there. Unset, `fit_filter` is called as before
  (`color=black`); a colour is given to ffmpeg as `0xRRGGBB`.
* **The Blu-ray's quality.** Titles were x264 CRF 19, capped by the rate
  the disc's size allows. `disc.bluray.quality` (14 to 28, default 19)
  sets the CRF of the titles; the cap stays, so a long show may get less
  than asked. A fast build stays 24, and menus and link transitions keep 19.
* **The web version.** Titles were 720 lines, CRF 21 and AAC 160k.
  `disc.web` (next to `disc.bluray`) has `height` (480, 720 or 1080),
  `quality` (CRF 14 to 28) and `audio_bitrate` (64k to 320k), for every
  title, menu video and link transition of the web version. "Never bigger
  than the source" is kept with the default unchanged: 1080 is made only
  from a source of 1080 lines or more (a clip title: its tallest clip), a
  smaller one gets 720 as before; 720 from a DVD-size source is still made
  as in 1.6.4. In the app they are in the Build panel when its format is Web.
* **Clips joined with a hard cut.** A clip has `transition` (`cut`, the
  default, or `fade`) and `transition_duration` (0.1 to 2 s, default 0.5),
  the slideshow's names; as a slide's, it is the way to the next one, so
  the last clip's does nothing. A fade is through black: the clip's picture
  (`fade`) and sound (`afade`) fade out over half of the duration at its
  end, after its frames are trimmed, and the next clip's fade in over the
  other half at its start. No clip changes length and the concat is the same, so
  the chapters at the clips' starts (§36) land on the same times; the sound
  going to silence at the join takes away the click a cut often makes. A
  clip shorter than its two fades shares its length between them. It is in
  `clip_graph`, so the DVD (its three graphs), the Blu-ray, the web version
  and the app's joined preview all have it. The cross-fades of slideshows
  (overlapping pictures, `xfade`) were not used: they shorten the join and
  would move every later chapter.

Cache keys take the new settings only when they are set (`picture_key`; a
clip's transition only when it is a fade; the Blu-ray quality only when it
is not 19), so the caches of existing projects stay valid. The app has
*Another shape* and *Bar colour* in the title's properties (not for a
slideshow or a picture used as it is), *Title's scaling* among a still
clip's choices, *To the next clip* (and the fade's seconds) in the clip
list, *Quality* in the disc's Blu-ray settings, and *Picture*, *Quality*
and *Sound* under Build, Format: Web; a default leaves no key, and numbers
are brought into their ranges as the other fields' are.

## 183. Settings that were fixed: the subtitles' font, pitch and alignment, 99 songs, 2 Mbit/s

Users hit four values that could not be changed.

* **The subtitles' font.** Subtitles were always drawn with the disc's
  (menu) font. `disc.subtitle_style.font` is a font file of their own, a
  path in the project as `disc.font` is; a file that is not there is the
  same error at its key (`file not found`). It must have every character
  of the cues (checked as the disc font is, the error naming
  `disc.subtitle_style.font`); the disc font then only has to cover the
  menus. DVD subpictures and Blu-ray PGS both use it. Not set: the disc
  font, as before.
* **Line pitch and alignment.** Lines were `int(size * 1.25)` apart and
  always centred. `subtitle_style.line_spacing` (0.8 to 3.0 font sizes,
  default 1.25) sets the pitch, `subtitle_style.align` (`center`, `left`,
  `right`) where the lines stand. The renderer has no side margin of its
  own, so left and right lines are `margin` pixels from the edge, measured
  on the square-pixel canvas the text is drawn on (as the size is) before
  it is scaled to the disc's width.
* **A slideshow's music.** `slideshow.audio` took at most 20 files; it now
  takes 99 (nothing else capped it: the music is joined with one `concat`
  of all the files, and the app's list has no limit).
* **DVD video bitrate in the app.** The project allows 1 to 8 Mbit/s, but
  the disc's menu offered auto or 4 to 8 and a title's 3 to 8, so a
  three-hour show could not be set by hand. Both now offer 2 to 8. The
  8 Mbit/s maximum (9 Mbit/s peak) stays: it is kept for burned discs.

A project that sets none of these renders the same: the style holds
`font`, `line_spacing` and `align` only when they are set, and the filter
for a default style is the one 1.6.4 wrote (a test pins its text and its
bitmap byte for byte). The encode commands are not touched. In the app the
subtitle look has *Line pitch* (brought into 0.8 to 3), *Lines* (centre is
left out of the project) and *Subtitle font* (Auto, or a font in the
project, as the disc font is chosen).

## 184. Project templates: the disc made again every year

A user makes the same recital disc every year: a making-of video plays
first, then their own top menu; the show returns to the top menu; a
thumbnail chapter menu, 8 a page, 30 s in; theme colours and a font. Each
year only the recordings, the chapters and the list of names change, and
the menu templates (Menu > Save menu as template) carry one menu, not the
disc.

**Save project as template** (File menu, `oncemore template save`) writes
`<library>/projects/<id>/` next to the menu templates: `project.oncemore.json`
(the structure), `manifest.json` (name, created, oncemore version, the title
slots, the files) and `assets/` (the files, at their project paths).
`projecttemplates.structure()` keeps the disc settings but `rom_files` and
`layer_break` (one year's files and chapter), the menus, the playlists as
they are, and each title's id, name and settings, without `source`,
`clips`, `slideshow`, `chapters`, `subtitles`, `captions`, `angles` or an
audio track's own file. The menus a list of names made (`names_of`) are
left out; a link to them goes to its default, as a menu template's missing
links: a button's to stop (its override and transition go), an end action,
a first play, a title key and a title's Menu key are unset (the project's
own default applies), a script's goes to the first menu. Chapter links
(`chapter:<title>:<n>`, playlist items) stay as written: next year's
recording has its acts again, and validation names any that it lacks.
Every file a kept setting names is copied (menus, chapter menus, the disc
font, a theme's, `subtitle_style.font` where present), a file outside the
project (a system font) too, as `media/<name>`, so a template made on one
Mac builds on another; a recording is never copied, even when a menu names
it. The menu templates' `projects` id is refused, so deleting a menu
template can never remove the project templates.

**New project from a template** (File > New project, *Create from
template*; `oncemore template new`) copies the files in and writes the
project; a folder with a project, or a different file at a path the
template uses, is refused. Its titles are *slots*: the schema no longer
needs one of `source`, `slideshow` or `clips` (more than one is still an
error), and the builder says, at `titles[i].source`, "title 'show' has no
recording yet: add its video". It is an error when files are checked
(Check, Build, `validate`, the app's issues), so a build with a slot is
refused with that message, and a warning when they are not (the flowchart,
the simulator, `validate --no-media`), so the previews still work. The app
shows a slot in the monitor (a dashed box: choose a file, or drop one on
it; it then gets a chapter at the start and the file's chapter markers), in
the inspector (*— No recording yet —*), and in the Project and Timelines
panels (*No recording*). **Project templates** in the Library lists them
with rename and delete (asked first); `oncemore template list | rename |
delete` the same.

**Import from template** (File menu; `oncemore template import`, MCP
`import_from_template` with `project_templates` to list them) brings parts
of one into the open project: its menus (the default), its disc settings
(`first_play`, `title_key`, `theme`, `font`, `thumbnail_offset`,
`subtitle_style`, `subtitles_off`), and its titles' `end_action`,
`remote_menu`, `auto_chapter_menu` and `prohibit` on the project's titles of
the same id. A menu id the project has (its own, a page or a chapter menu)
is added as `<id>-2` (`-3` ...), never overwritten, and the links inside the
imported menus and settings follow it; their files go to `media/`, beside
a different file of the same name as `<name>_2`. A link the result does not
have is not taken: a button's becomes stop, a first play or end action is
left as the project had it and listed as not taken. The project's media,
chapters, menus of names and subtitles are never changed. The app asks the
server first without `write` (nothing copied) and shows what is added,
renamed and not taken before OK; OK is one commit, so one Undo.

`oncemore template` is not a contract capability (like `clean`): the
contract stays as it is.

## 185. 1.6.5: the fixed settings opened, project templates, copies of a disc

1.6.5 carries §180 to §184, §186, §190 and §191; `docs/release-notes/v1.6.5.md` says it
for the person using it. The manual (both languages) gains the list of
names' new choices, project templates and burning many copies.

## 186. Burn a disc image again: many copies without building

People who hand out many copies of one disc built the image once and then
burned each copy with `hdiutil burn x.iso` in the Terminal: the app could
only burn as the last step of a build.

* **File > Burn disc image…** (the Mac menu bar too, made from the same
  list) chooses an `.iso` in the folder chooser of File > Open project,
  opened on `output/`, which now also lists disc images (`/api/dirs?files=iso`).
  `POST /api/burn_image` takes a path in the project (confined as every
  other path) or a full path from that chooser, as `/api/switch` takes a
  folder; only an existing `.iso` file. It runs `burn.burn` as a job that
  needs no valid project; one job at a time, as builds. After each disc the
  dialog offers *Burn another copy* (after a blank disc is in) and counts
  the copies; a failure shows the error and *Try again*.
* The kind is told cheaply (`burn.image_kind`): VIDEO_TS or BDMV in the
  ISO 9660 root, else the UDF revision of the Logical Volume Descriptor's
  domain identifier (2.50 or later: Blu-ray, as oncemore's UDF-only BD
  images). A Blu-ray image is burned without a layer break, as the build does.
* Before burning (`burn.check_size`, every burn, the CLI's and the build's
  too): an image bigger than the largest disc of its kind (DVD9, BD50: the
  project's own capacities; an image of no known kind, BD50) is refused with
  its size; one over a single layer is burned with a warning that it needs a
  dual-layer blank.
* After a failed burn the log and its tail stay, and a hint is chosen from
  the log's words (`burn.PROBLEMS`): no writer, no blank or writable disc,
  disc too small, verification failed, writer busy; anything else: try
  another blank disc at a lower speed, and where the log is. hdiutil's and
  growisofs's exact messages are not documented anywhere relied on, so the
  patterns are plain words any burner uses, not copied messages, and no exit
  codes are read. The app shows the hint in its language (`problem`).
  hdiutil's own verification stays on (no `-noverifyburn`).
* `oncemore burn --copies N` burns N discs, asking for Return between them
  on a terminal (q stops); without a terminal more than one is refused.
* The manual's *Checking and building* says how, with `hdiutil burn` as the
  Terminal way.

## 187. What a Mac user expects: a running build kept, a Mac awake, told when done

An audit of the Mac app (1.6.4) found it behaved unlike a Mac app.

* **Quitting during a job.** ⌘Q, the window's close button (closing it quits
  the app) and File > New / Open Project killed a running build. The page now
  has `window.oncemoreBusy()`: a few words for the job running (a build, a
  transcode, a burn of a disc image), or null. It posts the change to the
  wrapper's `oncemoreBusy` message handler as `{busy, text, lang}` (at once
  when a job ends, else within a second). The wrapper keeps the last one, and
  `applicationShouldTerminate` (`.terminateLater` and a sheet),
  `windowShouldClose` and the open / new panels ask *A build is running. Quit
  and stop it?* (or *Stop it and open another project?*), in the page's
  language, Cancel first and the default. It decides from the posted state,
  not by calling into the page then: a reply to `evaluateJavaScript` inside
  `.terminateLater` is not something to rely on. The browser version asks
  through `beforeunload` (not in the app, which asks in its own words).
* **Sleep.** While the page says a job runs, the wrapper holds
  `ProcessInfo.beginActivity([.userInitiated, .idleSystemSleepDisabled])`;
  it ends when the job does, the engine stops or another project opens. The
  engine itself, on macOS, runs `caffeinate -i -w <its pid>` around every
  job's thread (`awake_while`), so `oncemore gui` in a browser keeps the Mac
  awake too, and a caffeinate left behind ends with the engine. In the app
  both hold; that is harmless.
* **Told when done.** When a build, transcode or burn ends the page posts
  `{title, body}` to `oncemoreNotify` (success: the disc's label or the
  folder's name; failure: the error). When oncemore is not the active app the
  wrapper badges its Dock icon (cleared when it is activated), bounces it once
  (`.informationalRequest`) and posts a `UNUserNotification` (permission
  asked the first time; a bare development build without a bundle id skips
  it). The browser shows a web `Notification` when it is allowed (asked when
  a build, transcode or burn is started, a click) and the page is not in
  front. No sound otherwise.
* **Preferences.** The web view's data store was `.nonPersistent()`, and the
  page's address has a new port each launch, so its storage was lost twice
  over. The store is `.default()` now, and the preferences the page kept in
  `localStorage` (`lang`, `theme`, `brightness`, `skin`, `left-w`,
  `right-w`, `timeline-h`) are kept by the engine: `GET /api/prefs`, `POST
  /api/prefs` (`{name: value}`, null removes), in `prefs.json` in the config
  folder (`settings.config_dir()`: `ONCEMORE_CONFIG`, on macOS
  `~/Library/Application Support/oncemore`, else the XDG config folder).
  Names are short lower-case words, values a string of at most 200
  characters, a number or true/false, at most 64 of them. The page reads them
  before it renders (the engine's win; what only the browser had is handed
  over) and writes both. The test server now has a config folder of its own,
  so a test's theme never reaches the next.
* **Japanese in the wrapper.** Its own words (the app menu, the menus shown
  before the page is there, *Starting…*, the engine's error page, the panels'
  prompts, *My DVD*, OK / Cancel) are Japanese when the Mac's first preferred
  language is; `CFBundleLocalizations` (en, ja) and
  `CFBundleDevelopmentRegion` let the system's panels follow the Mac.
* **The engine's error page** said to install ffmpeg whatever went wrong. It
  shows the exit code and the last twelve lines the engine wrote, the full log
  folded away, and the ffmpeg advice only when the log names ffmpeg, ffprobe
  or drawtext.
* **Opening from the Finder.** A `.json` cannot be claimed safely (every
  JSON file would look like a project), so there is no exported type: the app
  is an `Alternate` handler of `public.folder` and `public.json`, offered in
  *Open With* and for a drop on its Dock icon, never the default.
  `application(_:open:)` takes a folder with `project.oncemore.json` or that
  file; anything else is refused with a sheet. Opened before launch ends, it
  is the project opened first.
* **The smallest window.** At 960 px the columns (34 vw, 360 px or more, 280
  px) did not fit, and the Properties panel lost 16 px on the right. The side
  columns are `minmax(170px, left)` and `minmax(240px, right)`: they give way
  before anything is cut, and are as wide as before wherever they fitted.
* **Theme.** Unset is now *Auto*: light or dark as `prefers-color-scheme`
  says, following it when the Mac's appearance changes. Dark and Light stay
  as chosen; the theme toggle chooses the opposite of what is shown.

The other branches of 1.6.6 (the jobs' server side, the Japanese messages)
use the same `oncemoreBusy()` and the `jobEnded` calls in app.js; a new kind
of long job adds its case to `busyKind()`.

## 188. Long jobs: Cancel, the time left, a burn's progress, free space

A build of an hour could not be stopped but by quitting the app (ffmpeg
went on), showed a percentage per step and nothing for the whole job, a
burn showed nothing at all, and a disk that filled up stopped the build
after the encoding with ffmpeg's error.

* **Cancel.** `tools.CancelToken`: a job runs with one as the current token
  (a context variable, `tools.cancellable`; `tools.carry` takes it into a
  thread pool's workers). Every program started through `tools.popen`
  (`tools.run`, whose arguments are as they were plus `on_output`, and
  `encode.run_ffmpeg`) is registered with it; `cancel()` sends them SIGTERM
  and kills what is left after 2 s. `Reporter.step` and `progress` check
  the token, so the job ends at its next report (`Cancelled`, an
  `OncemoreError`, exit code 130), also during the built-in image writer,
  which reports progress. `POST /api/job/cancel` cancels the running job;
  its error event carries `cancelled: true`. The app asks first (a burn: the
  disc will probably be unusable) and then says *Stopped*. On the command
  line Ctrl-C does the same: a program is killed when its wait is left by
  an exception, and the token stops any left over.
* **No half-written output.** An image is written as `.NAME.part.iso` beside
  it (hidden; still `.iso` for the tools that add the extension) and renamed
  when it is complete, after the layer break is found; the part is removed
  whatever happens, so a stopped or failed build leaves the image made
  before. (A failed build used to leave the image it had written; the
  image too big for its disc still replaces the old one, as before.) A
  stopped build removes its work folder. The web version is made in
  `.NAME.part` beside its folder and takes its place when complete. A
  VIDEO_TS or BDMV folder is replaced only at the authoring step, which runs
  to the end once started. Encoded titles are put in the cache by rename as
  each finishes, so they are kept.
* **The time left.** `report.Eta`: from the fraction done and the time it
  took since work began, shown only once 5 % is done or 20 s have gone by
  (with some progress), then each reading moves the estimate a quarter of
  the way and never more than 20 % of it, and between readings it counts
  down. The fraction is the encoding's: a new `work` event (JSON Lines)
  says which titles will be encoded and their lengths (the weights; cached
  titles are not in it), and the progress of each is added up. With nothing
  encoded (a burn of an image), the burn's own progress. `/api/jobs/ID`
  gives `elapsed` and `remaining` (null until it can be trusted); the app
  shows "12:34 elapsed · about 6 min left". Menus, the image and the burn
  after the encoding are not in the estimate: it is about the long part.
* **A burn's progress.** The burner's output (stdout and stderr together)
  goes to the log as it comes and each line is read: "PERCENT:<n>" (the
  form hdiutil's manual gives for `-puppetstrings`, which oncemore does not
  pass) or the first "<n>%" in a line (growisofs's "(26.3%)"); 0..100 only.
  Nothing else is assumed of hdiutil's output; without a percentage the app
  shows *Burning…* with the time gone by.
* **Free space** (`space.check`). Before a build encodes anything: the
  titles not in the cache (the bit budget's bytes, with their angles) on
  the cache's disk, the folder (the estimated size) in `output/`, and for an
  image the image as well (the folder is there until the image is done).
  Folders on the same disk are added up. Less free space than needed is
  refused with both numbers (`problem: "no_space"`, `needed`, `free`), less
  than 10 % more is a warning. A transcode checks the cache's disk, and the
  temporary folder for the largest title. A Blu-ray's titles all count
  (its cache key includes the subtitles' pictures, made later); the web
  version is not checked (it has no bit budget). An upload into `media/`
  (and MCP's import_media) checks the file's size first; the upload's body
  is read and dropped so the page gets the answer.

## 189. Errors in the app's language: a code and params beside the message

In Japanese the app still showed the server's English: a build's error and
hint, the check's issues ("file not found: media/gone.mp4" at
`titles[0].source`), the flowchart's notes and the API's "bad request: …" in
alerts. Matching the English with patterns, as the names dialog does
(`nlError`), does not scale to some 180 messages.

* An `OncemoreError` (and `ProjectError`) takes an optional `code` and
  `params`; an issue is made with `errors.issue(path, message, code,
  **params)` (`_Builder.err` passes them on). The English `message` is
  exactly as before: the command line prints it unchanged, and its `--json`
  issues only gain the two keys.
* The server carries them through: API errors (`fail`), a job's error event,
  the check's issues and the flowchart's notes (`graph.check(codes=True)`;
  the command line's notes keep their keys). The plumbing's own errors have
  codes too: `bad_request`, `not_found`, `forbidden`, `internal`,
  `busy`, `wait_job`, `project_exists`, `no_endpoint`.
* Codes go to the messages people meet: missing media and empty slots,
  links to nothing, ranges, fonts lacking characters, overlapping buttons,
  a disc too full or content that does not fit, missing or failing tools,
  media without a picture or sound, and the flowchart's notes (76 in all).
* app.js: `errText(e)` says an error, issue, event or note: in English the
  server's message as it is; otherwise its `err_<code>` string with the
  params filled in, else the common shapes of the schema's messages (wrong
  type, one of, minimum/maximum, length, required, unknown property, pattern)
  said generically, else the English. `hintText(e)` uses `err_<code>_hint`
  where there is one. `pathText(path)` names the place
  (`titles[0].source` → タイトル「show」の映像, a button by its label, a menu by
  its id); the path itself stays in the tooltip. Every place that shows an
  error, hint, issue, job error or alert goes through them; `api()` keeps the
  English in `e.message`, so the names and scene dialogs' own patterns still
  work.
* A test reads every `code="…"` in the package (and the notes' codes in
  graph.py) and requires an `err_<code>` string in both languages.

## 190. NTSC chapters at the recording's time, not 0.1 % late

Found by measuring a built disc: on an NTSC DVD every chapter started 0.1 %
of its time late (540 s: one GOP; 1200 s: 1.1 s; two hours: 7 s), on PAL
exactly. (§187 to §189, written earlier, went out later: 1.6.6.)

* vtskit places a chapter at the VOBU nearest `t × 30 × 3003` ticks: it
  counts a second as 30 frames, as its `titleset.py` says ("times are
  counted in frames at the nominal rate"). oncemore gave it the recording's
  seconds, where 30 frames are 1.001 s.
* `videots.clock(seconds, disc fps)` converts (× 1000/1001 on NTSC, nothing
  on PAL) every time handed to vtskit that it reads this way: a title's
  chapters and a menu's loop point. Buttons over a title are given in
  90 kHz seconds by vtskit's own contract and stay.
* vtskit is not changed (its repository is another session's): this is its
  stated unit, so the conversion belongs here. If vtskit ever takes real
  seconds, `clock` goes and `tests/test_chapter_clock.py` says so: it puts a
  chapter every five minutes for two hours through vtskit's own
  `cell_starts` and wants each on its own GOP.
* Checked on built discs: chapters at 60 s steps to 540 s land within a
  frame (were up to a GOP late); a 20-minute title's last chapter at
  1199.93 s (was 1201.13 s; its stream has no key frame at the chapter).
* The dvdauthor path (`author.py`) gives dvdauthor the same times as before;
  dvdauthor placed them correctly in the same measurement.
* No README change: nothing a person sets or reads there changes.

## 191. What the bug hunt on 1.6.5 found, before it was released

A hunt over the six branches together (§180 to §186), each finding
reproduced. Fixed before the release:

* **A theme's highlight width of 6 or more made chapter menus and names
  menus unbuildable** ("buttons overlap"): a frame round a label grows with
  the width (§181), and nobody placed those buttons, so nobody could move
  them. `Menu.themed_width` says the width is the theme's (a generated menu,
  or a menu that sets none); `MenuBuilder.layout` then takes the widest
  width from the theme's down to 3 whose buttons stay apart. A menu's own
  `highlight_width` is still an error when it makes buttons overlap: its
  buttons were placed by a person, who is told.
* **A project fresh from a template could preview no menu**: the preview
  checks files, and an empty title slot is then an error (§184).
  `build_project(..., slots=True)` keeps the slot a warning; the app's
  preview and `oncemore preview-menu` use it. Check and Build still refuse.
* **A template dropped a menu's picture that a title also shows** (a still
  clip, a slide): only recordings are left out now, never a picture.
* **Import from template beside a generated chapter menu's later page**
  (`chapters_2`): every page id such a menu could have is taken, so the
  template's menu is renamed as §184 says.
* **A burn's hint was chosen from the image's own path** ("Busy Bees" gave
  "the writer is busy"): the command's words are taken out of the log before
  the hint is chosen.

Left for later, each reproduced: `subtitle_style.line_spacing` above about
2 can put a three-line cue's first line off the picture; `validate` does not
say a 30-minute motion menu will not fit (the build does, before the titles);
a refused import from the CLI leaves the files it copied; "a build is
already running" is said of a burn; and, as in 1.6.4, a recording with
rotation metadata is stretched, `build --format web --keep-work` fails on
its font link, and the chapter-menu fields of a title with subtitles raise
a script error.

## 192. A save that cannot lose or overwrite the person's work

A robustness audit of 1.6.5 reproduced five ways to lose work without a
word. Each has a test in `tests/test_save_safety.py` that fails without the
change.

* **Opening a project is all or nothing.** `/api/switch` moved the app to
  the new folder and then read it; a project file that was not JSON failed
  after the move, the page stayed on the first project and its next
  autosave wrote that project into the second one's file. The folder is now
  read and checked as a candidate (`App.candidate`, `_state_of`) and the app
  moves only when that answer is ready. Save as does the same: the copy is
  written and read first.
* **A save says what it is for.** `/api/state` gives the project file's
  revision (`rev`, a hash of its bytes, so a change by another window, the
  command line, an agent or a text editor is a new revision). `PUT
  /api/project` takes `dir` and `rev`: a save for a folder that is not the
  one open is answered 409 `save_other_project`, one made from another
  revision 409 `save_conflict`, and nothing is written. The check and the
  write are one step under a lock, through a temporary file of the save's
  own (`project.oncemore.json.<pid>-<random>.tmp`, fsync, `os.replace`),
  removed if the write fails. A save without `dir` and `rev` is
  unconditional as before, so scripts against the API, the command line and
  the MCP server (which write the file themselves) work unchanged; the page
  always sends both. `force: true` is the person's choice to replace what
  is there: the version on disk is kept as a backup first, whatever its age.
* **The page.** One save is under way at a time and each carries the
  revision the last returned. An edit made while a save is under way leaves
  the state "unsaved" when that save is answered (it said "saved", and Open
  recent then skipped the save). A failed save shows `#save-banner`, in the
  page's language, until a save succeeds: a disk error offers Try again
  (and is tried again every five seconds); a conflict offers Reload (the
  project from disk; what the window had is one Undo away) and Save this
  window's version; another project open offers Reload only. While a
  conflict stands nothing is saved by timer. Build (and so a burn from it),
  Check, Transcode and Remove from project first wait for everything to be
  saved (`flushSave`) and stop with the reason if it cannot be; opening
  another project asks first.
* **Leaving.** On `pagehide` and `beforeunload` what is not saved is sent
  with `fetch(..., {keepalive: true})`: it carries the token header (a
  beacon cannot) and same-origin requests are within the page's CSP. If an
  older save is still under way, the last one names it (`tag` / `follows`)
  and the server accepts it after that one, in either order of arrival; the
  older one arriving last is refused. A browser keeps such a request only
  up to 64 KiB: a larger project, or a save that has failed, makes the
  browser ask before the page goes. `window.oncemoreFlush()` returns a
  promise of true (all saved) or false: the hook for the Mac app to call
  (`callAsyncJavaScript`) before it quits or closes its window. The Swift
  side is not changed here; until it calls the hook the Mac app relies on
  the `pagehide` save.
* **An error from the disk is an answer.** An `OSError` in a request was a
  dropped connection; it is 500 with code `io_error`, which the page says.
* **A link in `media/` to a file that is gone** made `/api/state` fail on
  its size, so the project could not be opened. It is left out of the media
  list: a use of it is then a missing file, as any other, with Locate asset.
* **The subtitle editor** writes cues its own way (numbers, comments and
  what it does not show are not kept). Before it first rewrites a file in a
  session it copies the file to `name.srt.bak`; a `.bak` already there is
  never replaced, and a file the editor made itself gets none. It also
  writes through a temporary file of its own.

Not done: the page does not watch for a change on disk between saves (it
learns of one at its next save), and two windows are not merged.

## 193. What a first-time user ran into

A walk through the app in Japanese on a 13-inch window, as a person making
a recital disc for the first time; each item reproduced, then fixed.

* **The names dialog's Detect and OK were below the fold** at 1280 x 720:
  the whole card scrolled. The dialog's fields scroll (`.dlg-scroll`) and
  its button row stays (`openModal(html, "fixed-buttons")`); other dialogs
  are as they were.
* **A Japanese disc name gave `2026.iso`**: the app named the image after
  the volume label, which holds only A-Z, 0-9 and _. `project.output_name`
  gives the disc's name as written (`Disc.name`, §168) when it has letters
  outside ASCII, with `/`, `:` and `\` made `_` and no dot or space at
  either end; else the label, as before ("Sakura 2026" is still
  `SAKURA_2026.iso`; a name too long or with an emoji still falls back).
  The app's five outputs use it (`start_build`). The volume label and the
  command line (`-o` names the file) are unchanged.
* **Chapter-menu labels cut to the same text**
  ("第12回 さくら幼稚園 発表会 ひよ..." for every class).
  `project._fit_apart` cuts a page's labels as before; different names that
  come out the same are cut in the middle, from where they part (back to
  the start of that word when near), the end kept: "第12回 さ...ひよこ組".
  An end too long for the label loses its own start. Only those labels
  change: a label that fits, or is cut to a text no other on the page has,
  is the same, and so are the menus of a project without such names (the
  test compares the menu objects with the cut as it was). The menu of names
  (§144) is not changed: its labels start with their number.
* **A recording with rotation metadata was stretched.** ffmpeg turns such a
  picture when it decodes (its default, which every command here uses), and
  the probe gave the size as stored, so 1920 x 1080 turned to 1080 x 1920
  was scaled to the whole frame. `encode.probe` now reads the rotation
  (the display matrix's `rotation`, or the older `rotate` tag), and for a
  quarter turn gives the width, height and pixel shape as shown, with
  `rotation` (90, 180 or 270); everything that fits a picture (the DVD and
  Blu-ray encodes, `fit: fill`, thumbnails, the web version) then works on
  the picture ffmpeg hands it. A turned picture is never copied as it is
  (`dvd_compliance`, `copy_compliance`): a copy would lose the turn. A
  recording without the metadata has no `rotation` and the same commands.
* **Greyed chapter commands gave no reason.** A command may have `why`, the
  key of what to say when it cannot be used (`whyChapter`: no timeline
  open, a slideshow, no recording yet, clips, the length not read, no
  chapters to clear); the menu shows it as the item's tooltip, and the Mac
  app's menu bar is sent it (`why` in the menu spec, `NSMenuItem.toolTip`).
* **The last picture of the timeline's strip was broken**: the strip asks
  for a frame just before the file's end, and the sound is often longer
  than the picture, so there was none (422). `/api/frame` (and a menu's
  adjusted video frame) then gives the last picture there is: the three
  seconds before the end are read, each picture written over the one
  before. A file with no picture at all is still refused.

## 194. 1.6.6: long jobs, the Mac's manners, errors in Japanese, safe saves

1.6.6 carries §187 to §189, §192 and §193; `docs/release-notes/v1.6.6.md`
says it for the person using it. The manual (both languages) gains the
failed-save bar, the Mac staying awake and telling when a job is done, the
subtitle file's copy and upright phone videos. The Mac wrapper does not yet
call `window.oncemoreFlush()` before quitting (§192): the page's own save on
leaving covers a quit, and the call waits for a build of the wrapper that
can be tried on a Mac.

The save on leaving the page is the browser's to deliver (a keepalive
request). Its test failed on CI and passed here: CI's Playwright runs
Chromium 141's headless shell, which drops a request sent as its page is
closed with its unload handlers run. Measured with a bare page there: a
keepalive fetch or a beacon sent from `beforeunload` or `pagehide` arrived
4 to 7 times in 8; in the full Chromium of the same version, 10 in 10. The
page was not at fault, and waiting longer could not help. That one test now
runs in the full browser (`channel="chromium"`), where it passed 12 in 12
with CI's version (1 in 10 in the shell). What is promised is the bar and
Build waiting for a save (§192); in the Mac app the save on leaving is the
web view's to deliver until the wrapper waits for `oncemoreFlush()`.

## 195. A Blu-ray stream's arrival times, and 1080i that keeps its fields

What an audit of the Blu-ray discs 1.6.6 writes found, measured on main
before the change.

* **The arrival time stamps counted at 1 bit/s.** Every packet of a .m2ts
  starts with a 4-byte header whose low 30 bits are its arrival time (ATS,
  27 MHz). ffmpeg's `-mpegts_m2ts_mode 1` derives it from the position in
  the file at the mux rate, and without `-muxrate` that rate is 1 bit/s:
  each packet's stamp was 879,552,549 ticks (188 × 8 × 27e6 mod 2^30)
  after the one before, going backwards about every other packet, nowhere
  near the PCR. libbluray reads such a disc (it reads the files, not the
  stamps), but a player that paces its reading by the stamps cannot.
  Now the titles, menus and link transitions are muxed at `-muxrate
  48000000` (`bluray.MUX_RATE`: the 48 Mbit/s `TS_recording_rate` the clip
  information already gave), so the stamps rise with the clock the PCR
  carries (the PCR comes from the same position, every 20 ms). The null
  packets ffmpeg pads that rate with are left out as the file is written
  (`bluray.drop_nulls`): the time they stood for stays in the stamps of the
  packets after them, and the file is as small as before. ffmpeg writes to
  a named pipe that a thread reads into the file (`encode.run_ffmpeg`'s
  `through`), so a two-hour title is never on disk at 48 Mbit/s; where a
  pipe cannot be made, the output is written whole and passed through
  after. Measured: the stamps rise on every packet, follow the PCR (0.00 ms
  apart at the end of a title), and never go faster than 48 Mbit/s; the EP map is read
  from the stream as written, so its packet numbers count without the
  nulls.
* **Left as they are.** The PCR is on the video PID 0x1011 (ffmpeg puts it
  on the video stream; libbluray and bdmvkit's clip information read it
  from there). ffmpeg writes an SDT on PID 0x11 and no SIT on 0x1F; it has
  no option to leave the SDT out or to write a SIT, and libbluray plays the
  streams as they are, so these stay.
* **A 1080 Blu-ray halved the motion of fields.** A 1080i, 480i or 576i
  source, and a 59.94p or 50p one (what `encode.video_mode` calls
  "interlaced" and keeps as fields on a DVD), went on the disc as 29.97 /
  25 progressive frames in the 1080i stream: both fields of each frame
  showed the same moment. `bluray.picture_mode` now makes such a title
  1080i with its fields: `fit_filter`'s "interlaced" chain (one picture per
  field, bwdif following the source's field order, top field first after
  `interlace`), and x264 `interlaced=1:tff=1` instead of
  `fake-interlaced=1`; level 4.1, the VBV and the NAL HRD are as before.
  Measured on a bar moving 8 pixels a field: a tff, a bff and a 59.94p
  source now move 8 pixels every field (before: 0, 16, 0, 16), a 50p
  source 9.6 (8 or 10) every field. The README's `bluray.video` row, which
  already said 1080i, now matches what is written.
* **What changes.** Every Blu-ray stream: the mux rate and no null packets
  (the same pictures and sound). The encode of a title whose scan is
  "interlaced" on a 1080 disc (from such a source, or `scan: interlaced`).
  Nothing else: a 29.97p or 25p source is still progressive frames coded as
  fields with the same x264 options, film still 23.976p, a 720 disc still
  a picture per field, a picture copied as it is still copied, menus and
  transitions still progressive frames. The golden commands of 1.6.4
  (`tests/test_video_fixed.py`) gain `-muxrate 48000000` and nothing else.
* `tests/test_bd_timing.py` builds an NTSC disc (tff, bff, 59.94p, 29.97p
  and film titles, a menu) and a PAL one (50p), and checks every stream's
  stamps against its PCR and the 48 Mbit/s, the fields of each title, and
  that libbluray plays them through.

## 196. What the DVD audit of 1.6.6 found in the streams

An audit of oncemore's DVDs, each finding checked on 1.6.6 with the audit's
stream readers before anything changed. Tests: `tests/test_dvd_flags.py`
(each fails on 1.6.6; its disc test builds an NTSC disc with a 29.97p title,
chapters on four frames whose times rounded up, and a still menu).

* **Progressive pictures said `progressive_sequence` 1.** ffmpeg writes it
  for a picture encoded without the interlace flags: every 25p and 29.97p
  title, every menu and link transition. DVD video is an interlaced
  sequence (0), a progressive picture saying so with `progressive_frame`,
  as film does after `pulldown.py`. The interlace flags are no answer:
  measured, `-flags +ildct+ilme` writes `progressive_frame` 0 and
  `frame_pred_frame_dct` 0, so the frames would be coded and shown as
  fields. `pulldown.progressive_program_stream` edits the finished program
  stream in place instead, as `pulldown.py` edits film: in each sequence
  extension `progressive_sequence` 1 -> 0, in each picture coding extension
  `top_field_first` 0 -> 1 (0 is required with `progressive_sequence` 1 for
  a picture shown once; with 0 it orders the two fields).
  `progressive_frame` stays 1, `repeat_first_field` 0; no byte is added,
  and the decoded pictures are the same bit for bit (the test compares
  ffmpeg's frame hashes). A stream whose first sequence extension says 0
  (interlaced, film) is left at once. `encode_title` (every DVD title and
  angle it encodes), `MenuBuilder.encode` (the loop and its intro) and
  `encode_transition` call it. The encode commands are unchanged.
  A picture copied as it is (`transcode: false`) is not patched: the
  promise there is the person's stream bit for bit (`TestNoTranscode`
  compares the copied stream's bytes, `-c copy -f md5`), and a source that
  passes the copy check plays as it did in 1.6.6. Patching it would change
  only those flag bits (measured on that test's stream: the stream's MD5
  changes, the decoded pictures' MD5 does not), so the choice is the
  promise, not the picture. Such a progressive source keeps
  `progressive_sequence` 1; encoding the title instead fixes it.
* **A chapter's key frame was a frame late on NTSC.** `-force_key_frames`
  was written with `%.6f`; a third of the frame times at 29.97 round up
  (frame 5395 is 180.0131666..., written 180.013167) and ffmpeg keys the
  first picture at or after the time, the next one. The cell (vtskit takes
  the nearest VOBU, §190) then started on that later picture. Measured on
  1.6.6: chapters on frames 151, 211, 301, 391 started one frame late.
  `encode.key_frame_list` writes each time to the microsecond and one that
  would round up a microsecond lower; times that were right are written as
  before (so 1.6.4's pinned commands are unchanged). The Blu-ray encoder's
  key frames go through the same function (not measured there).
* **A long show was not warned until under 3 Mbit/s.** On a DVD-5 with
  192k AC-3, 2.5 hours gets 3.78 Mbit/s and 3 hours 3.12, and nothing was
  said. When the titles share the disc's rate (`video_bitrate` not set)
  and it is under 4.5 Mbit/s (`WATCHABLE_BPS`), the check now says that
  fast movement can look blocky on a TV and suggests a DVD9 disc (when
  there is a larger one) or two discs. 2 hours (4.77) is not warned. The
  warning under 3 Mbit/s is as it was and the two never both show. The
  plan gives `warning_codes` ({message: code and values}); `summary` passes
  it on, and the app's Check says the warning in its language
  (`warnText`, `warn_low_rate` / `warn_low_rate_bigger`). `oncemore
  validate` says the English, as every warning.

Found, not fixable from what oncemore gives vtskit 0.3.1 (nothing changed):

* **Still menus loop a 5-second video** (`jump cell 1`), so a player seeks
  back every loop. A still needs the menu's last cell to carry a still time
  of 0xFF (until the viewer acts) and a short stream. vtskit has it for
  titles (`Title.stills`, written by `titleset._pgc`) but `vtskit.menu.Menu`
  has no such field and `titleset.py` builds a menu's program chain with
  `_pgc((m.pre, m.post or (EXIT,), {}), ...)` and no `stills`. Needed: a
  `Menu.still` (seconds or None) passed as `stills={last program: ...}`
  there (and for the VMG's menus). oncemore would then encode one GOP of a
  menu with no motion and no music and drop its loop command.
* **Return does nothing in a menu** (GoUp 0): a menu's program chain gets
  no `links`; `Title` has `up_pgc`, `Menu` does not.
* **Audio language**: set when the project gives a track's `lang`; there is
  no project-wide language to fall back on, so it stays unset otherwise.
* **The default highlight `#FFD400`** is bright on a composite signal; a
  legal default would change existing projects' menus, so it is left.

## 197. Menus inside title-safe, subtitles inside the picture

An audit of menus and subtitles on 1.6.6 found six things; each was checked
on main before it was changed.

* **The generated chapter menu reached past title-safe.** On NTSC its
  heading began at y 30, its labels at x 54 and BACK/NEXT ran down to y 438,
  with highlights from x 44 to y 448; title-safe is 10 % in from each edge
  (`build.title_safe`: x 72 to 648, y 48 to 432). The margin's default is now
  84 (`project.safe_margin`: 10 % and `BUTTON_PAD`, the 10 px a highlight
  reaches past its letters and 2 px to spare); the heading sits at 10 % down,
  BACK/PREV/NEXT on the row that keeps their highlights above 90 %, and the
  grid between them. Columns are cells of equal width; each picture is
  centred in its cell and its label may use the whole cell. This changes
  how a generated menu looks, which a project that sets none of the new keys
  would otherwise keep from 1.6.6: the audit asked for it, since a TV that
  cuts the edges cut the menu. Menus a person made are not moved. A
  `margin` set by hand keeps its meaning and is warned about when it puts
  anything outside title-safe. The menu of names (`silencechapters`) had the
  same fault (headings at x 60, y 40, its list to y 446) and is laid out in
  the same area; a list written by 1.6.6 is still recognised when it is
  written again (`_added`, `_heading_kept`, `relabel`).
* **Labels at eight a page were cut to about nine characters.** From seven a
  page the default label size is 20, and when a name does not fit one line
  it is wrapped to two (`typeset.wrap`), only while the pictures keep three
  quarters of the height they have with one line; past that, cutting is
  kinder than tiny pictures. "01 Team A dancers" and "02 さくら組 ダンス部"
  now show whole at eight a page; at nine to twelve a page names are still
  cut.
* **Nothing warned about a menu drawn off the picture.** `build.menu_checks`
  measures every text's and button's ink (the glyphs the menu builder lays
  out, thumbnails, pictures and the highlight area) and warns, in `validate`
  and the app's *Check project*, when any of it is past the frame's edge;
  for menus a person made it also warns, more softly, outside title-safe.
  Generated menus are not warned about title-safe (they are made inside it,
  or the margin warning has said why not). The check needs the fonts, so
  `validate --no-media` does not make it.
* **`subtitle_style.line_spacing` moved the cue.** Lines were laid out down
  from a top worked out with the pitch, so at size 60 and pitch 3.0 a
  three-line cue's first line was drawn at y -70, at size 80, pitch 0.8 and
  margin 0 the last line's descenders were cut, and one line sat higher or
  lower with the pitch. `subtitles.cue_layout` now puts the last line's box
  (the font's ascender and descender) at the bottom margin and each line
  above it one pitch up; a cue that would leave the picture (or, with a font,
  is wider than it) is drawn 2 px smaller at a time until it fits, and
  `validate` says which cues were made smaller.
* **A large cue failed inside vtskit.** At size 80, margin 0, a three-line
  cue ended in `struct.error` in vtskit 0.3.1 (`subtitles.py`, `_packets`):
  when a subpicture unit's last pack would have 1 to 5 bytes left, the
  padding packet it writes there gets a negative length. vtskit should fill
  such a gap with stuffing bytes (in the PES or pack header) instead of a
  padding packet; that change belongs in vtskit and is reported to it.
  Until then oncemore checks each unit's size before the call
  (`subtitles._short_pad`) and adds a transparent row to the bitmap, which
  moves the size off the gap without moving the text; if vtskit still
  refuses a cue, the build stops with `subtitle_too_big` and the cue's time.
* **The layout held only with the Linux font.** On a Mac the menu font is
  Hiragino, whose hhea table has a line gap of half a size: drawtext sets its
  lines 1.5 sizes apart (measured: 33 px at 22, as a copy of Noto Sans CJK
  given the same three numbers draws them) though its letters reach only
  1.0. Two-line labels were spaced by ascender and descender alone, so the
  second line ran into BACK. `Font.line_height` now counts the line gap;
  the grid takes the font's real reach for the labels and the BACK row
  (`tall`) and the real line height for a label's second line, with 1.45
  sizes at least, so the gaps hold by construction and Noto lays out as
  before. Wider letters (Hiragino's Latin; DejaVu Sans Bold as the wide
  case here) cut "05 Jazz Funk Seniors" at eight a page: when two lines
  still cut a name, the labels take a size smaller (18), unless the size
  is one's own. A cut centred heading starts at the left, as a heading that
  fills the line. The test disc's own menus reached past title-safe with a
  wide font (and on 4:3 with any): the second column starts at 360 and a
  4:3 disc draws its menus smaller, as its letters are not squeezed.
* **`validate` passed a 30-minute motion menu that could not be built.** The
  build checks the menus' file against 1 GiB only after encoding them.
  `build.menus_estimate` works the size out before, the same way (motion
  menus and transitions at the menu video and audio rates, still menus at
  the audio rate, with the mux overhead), and `validate` and *Check project*
  report `menus_too_big` for a DVD that would not fit.
* **The app threw from `renderSubEditor`** when a chapter's name was edited
  on a title with subtitles: the editor is drawn after waiting for the
  server, and the edit had drawn the panel again meanwhile, so its buttons
  were gone (`null.onclick`). It now stops when its box is no longer on the
  page, and finds its buttons inside its own box.

## 198. The cache kept to a limit, failures tidied and named

What an audit of 1.6.6 still found open.

* **The encode cache grew without end.** It now holds at most 50 GB per
  project (`settings.cache_limit_gb`: Preferences > Media cache,
  `oncemore cache --limit GB`, `ONCEMORE_CACHE_LIMIT`; 0 is no limit). A
  job that reads or writes it (a build, a transcode) marks it in use with a
  file in `encode/.running/` (process id, thread, number), so the app and
  the command line see each other; a mark whose process is gone is removed.
  An entry's modification time is set each time it is read or written (its
  last use). When a job ends and no other job's mark is there, the entries
  used longest ago are removed until the cache is under the limit, never one
  the ending job used: a disc bigger than the limit keeps all of its own.
  Nothing is removed while a job runs, so no job loses an entry it planned
  to read. `oncemore cache [<project>]` says what it holds and the limit
  (`--clear` is `clean`); Preferences shows this project's.
* **A failed build left its work.** An image build that fails removes its
  build folder and partial image, as a stopped one does, unless
  `--keep-work`; a folder build removes the `.work` it made; a failed web
  version removes its `.NAME.part` stage. The log an error points to is
  copied to a folder of its own in the temporary folder first and the error
  points there. A build of an image with the default build folder first
  removes what a crash left there (`.NAME.oncemore-build/`,
  `.NAME.part.iso`), so nothing of an earlier disc can reach the new one. An
  image larger than the disc no longer leaves its build folder either.
* **`template import` copied before it checked.** The command line works out
  the result without copying (`write=False`), validates it, and only then
  copies the template's files: a refused import leaves `media/` as it was.
* **Links to a chapter menu's later pages were dropped on import.** The
  targets an import keeps links to now include the menus the result makes
  itself (its chapter menus' pages, `<id>_2` ...; the pages of a menu with
  pages), read by the project builder on the result; a page the project's
  chapters do not fill is still not taken.
* **"A build is already running"** was said whatever ran. The refusal names
  the job (`busy`, `busy_transcode`, `busy_burn`, `busy_build_burn`), in
  English and Japanese. Without a log file the command line prints the
  writer's output before the burn's hint, which now says it is above.
* **The web version with `--keep-work` crashed**: the menus were given the
  name of the font linked into the work folder, which the menu builder
  linked again beside itself, as a link to itself. They now get the font's
  own path, as a disc build gives it. The web version's menus were drawn in
  the fallback font because of it; they now have the disc's font, as the
  disc does, so the web version's menu pictures change.
* **A failure blamed ffmpeg** (or the program that happened to stop). A
  program's output that says the disk is full, a file is not there or may
  not be read is now said as that (`disk_full`, `file_missing`,
  `file_denied`, with the path); an `OSError` of oncemore's own is said the
  same way in the app and on the command line, not as an internal error.
  The libraries' errors have `library_failed` (vtskit, udfkit, bdmvkit),
  and a burn's failure `burn_failed` with its problem: the build page then
  says *Burning failed* with the burn's hint. `ffmpeg failed` remains when
  its output says nothing more.

## 199. What a first-time user still missed: the preview at work, the drives, the next step

The rest of the walk through the app in Japanese (§193) and of the "missing
basics" audit, each checked on 1.6.6 first.

* **The Project Preview looked frozen.** While the player read the project
  and drew a menu (`/api/sim_menu` renders it with ffmpeg, seconds for a
  menu with pictures) the screen was black with "…". It now says what it
  does ("Drawing the menu “main”…", or "Inserting the disc", or "Fetching
  the picture" while a title's frame loads), with a turning mark and the
  seconds gone by (`simBusy`, `aria-busy` on the screen, `role="status"`).
  The card's own heading "Simulator" is gone: the window is called Project
  Preview, and the same thing had two names.
* **The drive was free text.** `burn.drives()` lists the writers the
  computer reports: on macOS `hdiutil burn -list`, the program the burn
  uses, so a listed path is what its `-device` takes; on Linux the optical
  drives under `/sys/block` (`sr0`, `sr1` …, with vendor and model), else
  the usual names that exist. `GET /api/drives` gives them; the Build panel
  and File > Burn disc image show a list (the first drive when none is
  chosen, as before), ↻ looks again, and the device field stays beside it:
  the list fills it, or a writer not listed is typed there (the list then
  says *Other*). The shape of `hdiutil burn -list`
  is read from its man page's words (a device path for each, details
  indented under it); it could not be observed here (no Mac): a line that
  does not fit is left out, and the free text stays.
* **The empty project named a panel 「素材」 that does not exist.** The
  hint is made from the menu bar's own words (File › Import as › Import
  files…, Properties, Add as title), so it cannot name what is not there;
  with a video imported and no title it says to select it. The English
  "Media" as a place went too (fonts, slideshow pictures, Photoshop files:
  "the project").
* **One word for one thing (Japanese).** Changed: 「デュレーション」→「長さ」
  (the Project panel's column; the budget table said 長さ), 「ビデオ」→「動画」
  (link transitions, Don't transcode), 「焼き」→「書き込み」, 「最初の再生」→
  「ディスク挿入時の再生」 (the flowchart, the error path, the default audio
  track; the rest of the app says ディスク挿入時), 「再生後の動作」→
  「終了時の動作」, 「決定の色」→「決定時の色」 (the names dialog; the menu says
  決定時の色), 「シミュレータ」 (gone, above), 「素材に追加」→
  「プロジェクトに読み込む」, and the menu path 「ファイル > 読み込み」→
  「ファイル › 読み込み › ファイルを読み込む…」 as the menu bar has it.
  Kept on purpose: タイムライン (the thing edited, as in the classic apps)
  and タイトル (what the disc plays), as in English; 消去 (clear) and 削除
  (delete), which are different commands. A test keeps the replaced words
  out of the Japanese strings.
* **The chapter menu was buried** at the bottom of a title's Properties.
  The top now has *Chapter menu: On / Off — its settings…*, which scrolls
  there and focuses the switch, and *Open the menu* when there is one.
* **Ids shown where a name exists.** A chapter menu the app makes is
  called after its title ("Chapters (Recital)", "チャプター（発表会）", with
  its page) in the project and menus panels, link lists, the build steps,
  the preview and the flowchart; the id is the row's tooltip, and in the
  preview's line it follows the name, small. Build steps
  say the title's name ("Encoding title “Recital”"; the engine's words,
  with the id, on hover). The preview's line, its buttons' tooltips and the
  flowchart's arrows say names and the link in words. A menu's id is its
  name and stays.
* **No "what next".** Under the Project panel's list one quiet line says
  the next step with a button: a video and no title → *New title from a
  video…*; a title with no chapters → *Add chapters from a list of names…*
  / *Add chapter points at intervals…* / *No chapters*; then *Check*; a
  check that passed, with nothing changed since → *Build* (the check's
  window offers *Build* too). × hides the line until the step changes.
  The buttons are the menu commands themselves.
* **English in Japanese.** A sweep of the app in Japanese (every panel,
  the preview, the flowchart, the build panel, the burn dialog) found:
  the preview's log (simulate.py's notes) and its button tooltips, the
  flowchart's arrow tooltips ("menu:main → title:t1 (Menu key)"), "BACK →"
  in the chapter menu settings, "ISO: builtin". The log and the arrows are
  said by the page from their known shapes (`simLogText`, the flowchart's
  `edgeText`); a shape it does not know is shown as it is. Disc content
  (BACK, PREV, NEXT, "Chapter {n}" placeholders) stays as written.
* **The Mac app now waits for the page's save** (§192, §194). Before ⌘Q,
  closing the window or opening another project, after the question about
  a running job, it calls `window.oncemoreFlush()` with
  `callAsyncJavaScript` (macOS 11+; the app needs 12) and waits up to four
  seconds. True: the window goes. False, an error or no answer: *Some
  changes are not saved* with **Keep Window Open** (the default) or **Quit
  Anyway** / **Open Anyway**. A page that is not the app's own (the
  starting or error page) is not asked. It cannot be built or tried here
  (no Swift toolchain); the macos-app CI job compiles it and tests read its
  text.

Not done: **double-clicking a project in Finder** (C15). A folder opens in
Finder and `project.oncemore.json` in the app that opens JSON; the app is
offered for both by *Open With* and takes them dropped on its Dock icon
(§187). Making a double-click open oncemore needs a type of its own: a
`.json` cannot be claimed safely (Launch Services types a file by its last
extension, so `project.oncemore.json` is any JSON), and a project folder
would have to become a package (a `.oncemore` folder Finder no longer opens
as a folder), a change of the project's format. Left for a decision.

## 200. The missing basics: sound in step and level, HDR, one MP4, links, output folder, burn speed

An audit of what a person making a recital or dance-show disc expects
listed six things. Each was checked on main (1.6.6) first.

* **The sound out of step** (`audio.delay_ms`, -2000 to 2000, per title).
  Missing. The title's sound chains (`encode.audio_graph`, and the joined
  sound of clips in `clip_graph`) get `adelay` (later) or `atrim` (earlier)
  after the resampling and before the padding, so the DVD, the Blu-ray, the
  web version and the MP4 all have it; the picture, its key frames, the
  chapters and the subtitles are not touched. Measured: a flash and a beep
  2 s in, moved ±500 ms, are 500 ms apart in all three encodes.
* **The level** (`audio.loudness`, -31 to -10 LUFS; `audio.gain_db`, -20 to
  20). Missing (the ROADMAP had it). Two passes of `loudnorm`: the first
  measures the title's sound as the build reads it (a track, or the clips
  joined), kept per command and its sources' sizes and times; the second
  corrects with the measured values (`linear=true`; true peak -1.5 dBTP;
  LRA 20, the most every ffmpeg takes) and resamples back to 48 kHz. The gain
  is `volume`, after the loudness. Silence (measured -inf) is left as it
  is. Copied sound (passthrough, DTS) cannot be changed: refused
  (`sound_copied`). The clips' preview in the app plays the sound as
  recorded (no measuring for a preview). Measured: pink noise at -49 LUFS
  comes out at -23 (DVD, Blu-ray) and -16 (web) within 1 LU; +6 dB is +6.
* **HDR from a phone** (`tone_map`, default true). Missing: a PQ or HLG
  recording was converted as SDR and looked washed out. `encode.probe`
  gives `hdr` ("pq" or "hlg", from `color_transfer`; None for SDR, so the
  key is always there). When the stream gives no transfer but the picture
  could be HDR (10 or 12 bits, or BT.2020), the first frame's tag is read,
  then HDR10's mastering display data (PQ only); an 8-bit picture with no
  tags, or a known SDR transfer, costs no second ffprobe. The test's HDR
  sources are tagged on the frames, on the encoder and in the H.264 VUI
  (`h264_metadata`), and setUpClass checks the tag, because macOS CI's
  ffmpeg 9.1 kept none of the encoder tags; checked here with ffmpeg 6.1
  and a current master build. `fit_filter`
  starts with the tone mapping when the picture has it: the frames tagged
  as probed (zscale fails on a frame whose tags say nothing), `zscale` to
  linear light (100 nits nominal), the Hable curve (`tonemap`, no
  desaturation), back to BT.709. Every picture fitted for a title (DVD,
  Blu-ray, web, thumbnails, clips) has it. An ffmpeg without `zscale` (no
  zimg) cannot tone-map; it then reads the BT.2020 matrix rightly (`scale
  in_color_matrix`) and the check warns that the picture will look flat. A
  Blu-ray never copies an HDR picture (`copy_compliance`). This changes what
  an HDR source gives by default, which is the point; nothing else changes.
  Measured: a PQ grey at 100 nits is Y 151 tone-mapped against 127 shown as
  it was; HLG's grey is about right either way, but its BT.2020 red is
  redder converted. A phone held upright was fixed in 1.6.6 (§193): still so.
* **One MP4 of the show.** The web version has a title's MP4, but inside a
  player folder and without chapters in the file. `oncemore export-mp4`
  (and Build, Format: MP4 to share) writes one MP4 per title, made as the
  web version's titles are, with its chapters as MP4 chapter atoms (an
  ffmetadata file, `-map_chapters`); `--joined` one file of the titles in
  turn, a chapter at every title (its name) and at each of its chapters.
  Titles of one size and rate are joined as they are (the concat demuxer);
  others are fitted to the first one's size and encoded again.
* **Import copies, output fixed.** Both so. **Link a recording…** (File >
  Import as) puts a link in `media/` to a file kept where it is; the media
  list marks it (`linked`) and the dialog says the project then needs the
  file there (a copy of the folder carries the link, not the file; Locate
  asset finds it again). The server reads a link placed in the project even
  when its file is outside it; a link anywhere else is refused as before.
  `disc.output_folder` (relative to the project, or a full path) is where
  the app's builds, the burn log and Reveal go; the command line still
  writes where `-o` says.
* **Burn speed** (`disc.burn_speed`: "max" or 1 to 16; `oncemore burn
  --speed`; the Build panel and Burn disc image). Missing. macOS: `hdiutil
  burn -speed`; growisofs: `-speed=N` (and nothing for max, its own way).
  None given: the commands are as before. The help's advice to burn slowly
  (1.6.5) now names the setting.

A project that sets none of the new keys gets the commands it got before:
every new filter is added only when its key is set, and the encode cache
keys gain an entry only then. The tests are in `tests/test_media_basics.py`.

## 201. One build of an image at a time

§198 removes what a crashed build of an image left (its hidden build folder
and partial image) before the next build of that image starts. Two builds of
the same image at once (two command lines, or one beside the app, which runs
one job at a time of its own) would then let the second remove the first
one's folder mid-build. An image build now takes a mark beside the image
first, `.NAME.oncemore-lock` holding its process id, and gives it up when it
ends. A second build that finds the mark of a running process stops at once
(`image_busy`, said in English and Japanese) and removes nothing; a mark left
by a process that is gone is taken over. A folder that cannot take the mark
builds as before. `tests/test_jobs.py` `TestOneBuildOfAnImage`.

## 202. 1.6.7: the rest of the audits

1.6.7 carries §195 to §201; `docs/release-notes/v1.6.7.md` says it for the
person using it. The manual (both languages) gains the cache's limit and the
drive list; the sound, HDR, MP4, link and burn-speed parts came with §200.
Left for the libraries and noted in their sections: still menus and the
Return key (vtskit), the 16:9 letterbox highlight streams, and udfkit's
16-sector multiple. A Finder double-click on a project is not done: it needs
a document type of its own for the project folder, and a project opens from
the Dock and *File > Open* already.

The macOS CI found what Linux could not: ffmpeg 9.1 refuses `-top` (a test
fixture only; oncemore's code does not use it) and kept no HDR tag on the
test files made with output options (they are now tagged on the frames and
in the bitstream, and `probe` reads the first frame when the stream says
nothing); and the Mac's menu font (Hiragino) spaces its lines 1.5 sizes
apart, which the menu layout did not count (§197). A copied picture
(`transcode: false`) is left bit for bit as it is (§196).

## 203. vtskit 0.4.2, bdmvkit 0.8.0 and dvdcc 0.2.1; what the menus still wait for

oncemore takes the releases the update pull requests (#154, #161, #163,
#166, #164) offered, with `tools/vendor.py --pypi`. Their CI was green and
none changed oncemore. What they bring is new and nothing that oncemore
calls changed:

* vtskit 0.4.0 to 0.4.2: `vtskit.plan` (a programme's bitrate on DVD-5 or
  DVD-9 against a quality floor, chapters one a session), a `contract`
  module and `python -m vtskit`. `menu.py`, `titleset.py`, `vmg.py` and
  `subtitles.py` are byte for byte those of 0.3.1.
* bdmvkit 0.7.1 and 0.8.0: `plan_disc` (the same for BD-25 and BD-50) and
  an optional `bitrate` for `encode_clip` / `video_args`; without it the
  command is as before.
* dvdcc 0.2.1: the version only.

oncemore does not use the planners: it plans its own rates (`encode.py`),
and a project that sets nothing new must encode as 1.6.7 did.

The open menu items of §196 and §202 needed vtskit, and 0.4.2 (and its
`main`) still lacks them, so nothing changed there:

* **Still menus**: `vtskit.menu.Menu` has no still time; a menu's program
  chain is built by `titleset.menu_domain` with `_pgc(..., title=False)`
  and no `stills`, so the last cell cannot say 0xFF (hold until the viewer
  acts). Needed: `Menu.still` (seconds, 255 for ever, None) passed on as
  `stills` there and in `vmg.py`.
* **Return**: a menu's program chain gets `links` (0, 0, 0); `Menu` has no
  `up_pgc` as `Title` has. Needed: `Menu.up` (a menu's number), written
  into the GoUp link.
* **16:9 highlights**: a 16:9 menu has one subpicture stream given for the
  wide, letterbox and pan-scan displays alike (`titleset._pgc`: `80 nn nn
  nn`) and its buttons one group. A player set to 4:3 letterbox squeezes
  the picture but not the highlight. Needed: a letterbox stream (the
  overlay squeezed to three quarters, centred) and a second button group
  for it, or a way for oncemore to give both.
* The cue whose last pack would be 1 to 5 bytes short (§197) is still
  worked around in oncemore (`subtitles._short_pad`): `subtitles.py` is
  unchanged.

The README's known limitations now say the first three, and a test
(`tests/test_vendor.py`) fails when vtskit's `Menu` gains a still time or
an up link, so that oncemore then uses them; another holds the releases
taken here as the least oncemore carries.

**udfkit's 16-sector multiple.** The DVD audit of 1.6.6 found an image of
257,553 sectors, not a whole number of 16-sector ECC blocks. udfkit makes
its images as large as genisoimage's on purpose (data and 151 anchor
sectors), so the fix is a choice there: udfkit 0.3.1 (branch
`fix/16-sector`, not released yet) adds `ecc=True` to `dvd.write_image`
and `dvd.plan_image` (`udfkit dvd --ecc`), which lengthens the tail of
anchors by 0 to 15 sectors. udfkit 0.3.1 is released, and oncemore takes
it and passes `ecc=True` for every DVD image it writes and plans
(`discimage.write_dvd`, `plan_dvd`), so the layer break is worked out on
the image as written.

## 204. The names dialog and the timeline: what was left in §153 and §155

Five things noted as not changed in §153, §155 and the notes of 1.6.0:

* A chapter mark on the timeline was taken only by its line, 2 pixels wide;
  its label let the pointer through. The whole mark is taken now: the line
  and 5 pixels either side of it, and the label, with the mouse or a finger
  (`touch-action: none`; a touch the system takes back puts the mark back).
  It moves by as much as the pointer moved from where it was taken, so a
  mark taken by its label does not jump. A click still moves the playhead
  to it; the timeline's keys are as before.
* Closing the names dialog left the recording being read to the end (its
  result dropped). The dialog asks with an id (`plan`), and the server
  reads under a cancel token of its own (§188's `CancelToken`): the
  dialog closed, replaced by another, or its names or way changed during a
  Find, it posts `/api/chapters_plan_cancel` and ffmpeg is stopped (the
  reading's programs run through `tools.popen`, as a job's do; with no
  token they run as before). A result that still comes is dropped: closing
  counts as a change.
* *Save an Excel template* opened the export's own dialog in place of the
  names dialog. Where it was saved is said under the button, with *Show in
  Finder*, and stays while the names are typed or a Find runs.
* *The menu's look* had no preview. `/api/names_menu_preview` makes the
  pages from the names as `--write` would (a chapter a name, a second
  apart, on a copy) and renders the first as the menu preview does; the
  dialog asks for it 0.4 s after a change while the look is open, and only
  the last answer is shown.
* A disc theme reached a page of names only when it was first written
  (§163); a page written before kept its colours. A page now records the
  colours it took from the theme (`theme_colors`, a new menu key, written
  only when a theme gave one, so a project with no theme is as before).
  When the theme's colours change in the app's disc settings, when a
  project template brings a theme, and when the list is written again,
  each colour still as recorded (or, on a page with no record, still the
  built-in colour or the earlier theme's) becomes the new theme's, or the
  built-in one when the theme has none; a colour set by hand stays and is
  no longer the theme's. Read back for the dialog (§159), a colour from the
  theme is not taken for the person's own.

* `tests/test_app_168.py`: `TestThemeReachesNames` (recorded; written again
  after the theme changed; a page with no record; a template's theme),
  `TestReadingStopped` (the run and the API), and in the app the mark
  dragged by its label and by a finger, the dialog closed during a Find
  (the reading stopped; a late result dropped), the template's place said,
  the look's preview and the theme changed in the disc settings. Each fails
  without its change.

## 205. A title's start and end, files joined, copy and paste between projects

An audit asked for three things a recital disc needs in the app. Each was
checked on main (1.6.7) first.

* **Start and end.** Titles made of clips had `in` / `out` per clip, typed
  in the clip list; a title of one recording had nothing, so the empty
  stage before and after a show went on the disc unless the title was
  turned into clips by hand (which also moves its chapters to another
  timeline). A title now takes `in` and `out` beside `source`. The project
  reader (`_Builder.trimmed`) turns such a title into a title of one clip
  before the rest reads it, so the clip machinery does the work and nothing
  is duplicated: the encode cuts with `-ss` / `-t` before `-i` (only the
  kept part is read and encoded), thumbnails, the simulator, the web
  version and the MP4 map times through `source_at`. The title's own times
  stay the recording's, which is what the app's preview shows (the whole
  recording, the part left out shaded): its chapters and their posters, its
  buttons, subtitles and captions (through their `offset`) are moved to the
  kept part. The chapter playing at `in` starts the kept part with its
  name, since a chapter "Song 1" that began a few seconds before the cut is
  still Song 1; the others before it (but an unnamed one at 0, which is
  only the default start) and those at or after `out` are dropped with one
  warning naming their times. A clip title has one sound track and encodes
  its picture, so `in` / `out` with `audio_tracks`, `angles`,
  `audio.passthrough` (or DTS), `picture` or `transcode: false` is refused
  (`trim_not_with`) rather than half done. In the app: *Set start here* /
  *Set end here* under the picture and in the Timeline menu, typed times,
  *Keep all*, the shade on the monitor's timeline and in the Timeline
  panel, and the number of chapters that will be dropped. On a clip title
  the same buttons set the in or out of the clip at the playhead (its time
  in the file, from the joined preview). *Add a clip…* on a trimmed title
  carries `in` / `out` to the first clip and its chapters to the clips'
  timeline.
* **Join files into one title.** Missing as one step: a clip title had to be
  built clip by clip. The Project panel now keeps several files chosen with
  ⌘/Ctrl-click, in the order clicked; Properties (and Timeline > Join files
  into one title) makes a title of those clips. `POST /api/join`
  (`clips.join_check`) says first which files have another picture size or
  frame rate than the first (converted to the title's, as any clip) or no
  sound, and refuses a file with no picture.
* **Copy and paste between projects.** Copy and paste worked inside one
  window only (`S.clip`, `S.clipItem`). A copy of a menu, a title or a
  menu's objects now also goes to the system clipboard as text: JSON of its
  own type (`{"type": "oncemore/clipboard", "version": 1, "from": <project
  folder>, "kind", "items"}`). Text, not a custom MIME type, because two
  app windows are two origins (two ports) and WebKit keeps custom clipboard
  types to one origin. Cmd/Ctrl+C, X and V are no longer taken by the
  page's key handler; the browser's copy / cut / paste events run the
  commands, with the clipboard at hand (the Mac app's Edit menu sent these
  already). A paste whose payload comes from another folder goes to `POST
  /api/paste` (`oncemore/clipboard.py`), which reuses Import from
  template's code (`projecttemplates`, factored into `placer`,
  `taken_menu_ids` and `fix_links`): files copied into `media/` (an equal
  file reused, another of that name as `_2`), clashing ids renamed with the
  links inside following, links the project lacks made `stop`. A title's
  recording (video and sound it is made of) is linked into `media/`, as
  Import > Link does, never copied; its pictures and subtitle files are
  copied. Only files inside the project the payload names, which must still
  have a project file, are read. The new project comes back whole and is
  committed as one edit, so one Undo takes it back (the copied files stay).
  `fix_links` also takes away a thumbnail from a button whose link became
  stop, which a template import left behind as an invalid button.

A project that sets neither `in` nor `out` reads as before (no clip is made,
the same commands), and copy and paste inside one project behave as before.
Tests: `tests/test_edit_168.py`.

## 206. What the bug hunt on 1.6.7 found

Real builds of what 1.6.7 added (the sound's delay, level and loudness with
chapters, subtitles, clips, copied sound and no sound, on DVD, Blu-ray, the
web version and MP4; HDR, 10-bit SDR and HLG; MP4 per title and joined; 1080i
from 25i, 29.97i and 59.94p; the menus' title-safe check with Noto CJK and
DejaVu; the cache's limit; the image lock), each checked on 1.6.7 first.
Sound, HDR, MP4 chapters across joins and 1080i fields were as §195 and §200
say. Fixed (`tests/test_bughunt_168.py`, each failing on 1.6.7):

* **An `ONCEMORE_CACHE_LIMIT` that is not a limit** (`abc`, `-1`, `0.5`,
  `50GB`) was ignored without a word, while `oncemore cache` said `env: true`
  and Preferences disabled the limit's field as if the variable set it.
  `settings.cache_limit_env` tells a limit from a value that is not one; the
  field is held only by a limit, and `oncemore cache` warns that the value is
  not used.
* **A mark naming this process's own id was always alive.** `_pid_alive`
  counts this process as running, so an image lock (§201) or a cache mark
  (§198) left by a crashed process whose id this one has now (a container's
  process 1, or an id the system gave out again) refused every build of that
  image with `image_busy`, or kept the cache from being pruned, until the file
  was removed by hand. The process now keeps the marks and locks it holds
  (`_OWN_MARKS`, `_OWN_LOCKS`); one with its id that it does not hold is
  stale and taken over. `test_robust_167`'s mark "of a job of this process"
  is now registered as such a job registers it; its assertions are as they
  were.
* **Builds in an output folder inside the project were its media.**
  With `disc.output_folder: "renders"` the MP4s and web version a build wrote
  there were listed in the Project panel, and *Save as* copied every build.
  The output folder is now skipped as `output/` is.
* **The built-in menu templates** (classic, banner, minimal) put their heading
  and first button at x 60, so §197's check warned that every menu made from
  one was outside title-safe; the minimal one's sixth button reached below y
  432 on NTSC, and the classic one's eighth on PAL. They start at x 84
  (`SAFE_X`, as the generated menus do), the classic rows fit 280 lines and
  the minimal ones start at y 190; a heading too wide for the line is drawn
  smaller (`_heading`, 2 at a time, not under 20), and the minimal one's
  labels are cut at title-safe's right edge. A Japanese title gave a button id
  such as `フラッシュ`, which the schema refuses (the project could no longer be
  saved valid): ids are ASCII, from the action when the name has none
  (`titlet1`). Labels were cut by 0.62 em a character, so a Japanese name was
  1.6 times as wide as counted, and on 4:3 (letters not squeezed) every word
  a third wider: the banner's buttons overlapped (an error that stops the
  build) and headings ran off the picture. A full-width character now counts
  1 em and a 4:3 menu's widths a third less; ASCII labels on 16:9 are cut as
  before. Checked: every template with Japanese, long English and mixed
  names, one to seven titles, NTSC and PAL, 16:9 and 4:3, has no overlap and
  no warning. Menus already in a project are not moved.
* **Copied sound kept what it cannot have.** A delay, gain or loudness set
  before *Passthrough* was ticked (or DTS chosen) stayed in the project, which
  was then refused (`sound_copied`) while those fields were disabled. Ticking
  it, or choosing DTS, now removes them.

Found, not changed:

* **`gain_db` after `loudness` can pass full scale.** The loudness leaves the
  true peak at -1.5 dBTP; a gain over 1.5 dB then raises peaks past 0 dBFS,
  and a large gain on a loud recording does the same alone (measured: -10
  LUFS with +20 dB gives peaks at +19.8 dBFS in the AC-3 and +4.6 LUFS). A
  limiter after the gain (`alimiter`, with its latency compensated so the
  sync holds) or a warning is a decision about the sound, left for one.
* **`loudness` or `delay_ms` on a title with no sound** is accepted and does
  nothing (silence stays silence); harmless, so not warned.
* **A link whose file has gone** is left out of the media list; linking the
  file again makes `NAME-2.ext` beside the broken link, and *Locate asset*
  then points the project at it. It works; the broken link stays in `media/`.

## 207. 1.6.8: trim and join, copy and paste, the libraries, what was left

1.6.8 carries §203 to §206; `docs/release-notes/v1.6.8.md` says it for the
person using it. The update bot's pull requests #154, #161, #163, #164 and
#166 are closed: this release carries the versions they offered or newer.
Still waiting on vtskit (§203): still menus, the Return key and the 16:9
letterbox highlights. Left as they are (§206): `gain_db` after `loudness`
can take peaks past full scale (a limiter, with its delay counted, or a
warning is a decision about the sound still to make), and a sound setting
on a title without sound is accepted silently.

## 208. A limiter on a raised level, sound settings without sound, a link made again

Three things §206 left, decided by the owner; each was checked on 1.6.8
first (`tests/test_sound_169.py`, each test failing there).

* **A limiter when oncemore raises the level.** `gain_db` after `loudness`
  took peaks past full scale (on 1.6.8, -10 LUFS and +20 dB: +18.9 dBFS in
  the AC-3). Whenever a title's sound is raised (`audio.loudness`, or a
  positive `audio.gain_db`) its chain now ends with ffmpeg's `alimiter`
  (`encode.limited`, `encode.limiter`): `latency=1` takes its look-ahead
  back, so the sound keeps its place (measured: the onset of a beep driven
  into the limiter is on the same sample as without it, on DVD, Blu-ray, the
  web version and the joined MP4; without `latency=1` it is 5 ms late), and
  `level=0`, since its auto level would raise the sound to full scale again.
  It works at 192 kHz (where loudnorm already is), so the peaks between the
  48 kHz samples are held too. The ceiling leaves room for the encoder:
  measured on pink noise pushed about 10 dB into it, AC-3 adds up to 0.9 dB
  to the decoded peak and ffmpeg's AAC 1.3 dB, so it is -2 dBFS, and -2.5
  for AAC (the web version's and MP4's title is given `audio_codec` "aac"
  for this; the commands are otherwise the same). Measured afterwards with
  astats and ebur128's true peak: at most -1.1 dBFS in every case of the
  test (LPCM, AC-3, AAC; the repro of §206 at -3.5). The ceiling is below
  loudnorm's -1.5 dBTP, so a loudness alone has its highest peaks lowered
  by at most 0.5 dB. A title that sets none of the keys, or only a lower
  level or a delay, gets the commands of 1.6.8. `test_media_basics`'s
  two-pass test now expects the limiter after loudnorm.
* **The check says so.** With `loudness`, a `gain_db` over 1.5 dB would
  take loudnorm's -1.5 dBTP peaks past full scale; the check (validate, the
  app's Check, the build's log) says the limiter will hold them and that
  raising `loudness` instead makes the title louder without that (code
  `sound_limited`). A positive gain alone is not warned about: whether it
  clips depends on the recording's peaks, which the check does not measure.
* **Sound settings on a title without sound.** `delay_ms`, `loudness` or
  `gain_db` on a title whose recording (or every clip) has no sound did
  nothing, without a word. The check now warns (`sound_none`, naming the
  keys). Both warnings carry their code and values in `warning_codes`
  (`build._sound_notes`), so the app says them in Japanese.
* **A link made again.** Linking a recording again after the linked file was
  moved or deleted made `NAME-2.ext` beside the dead link, which stayed in
  `media/`. `link_media` now replaces a dead link of that name (through a
  new link renamed over it) and uses a link to the same file as it is; a
  file in `media/` is never replaced, and a live link to another file still
  gives `-2`. Paste's linker (§205) replaces a dead link the same way.
  `test_media_basics`'s link test, which expected a second link to the same
  file, now expects the same link.

## 209. 1.6.9: the sound limiter, and the vtskit request

1.6.9 carries §208; `docs/release-notes/v1.6.9.md` says it for the person
using it. The two items §207 left open about the sound are settled there:
a limiter, with its delay compensated, when oncemore raises the level, and a
warning for sound settings on a title without sound. The three menu items
still waiting on vtskit (§203) were asked for on oncemore#75, where vtskit's
plan is kept; the vtskit repository is not changed from here.

## 210. The seventh bug check: the keyboard, a narrow window, a playlist pasted

A check of 1.6.9 from the person's side: the app driven from the keyboard
only, in a window 900 px wide and at 1280 × 720 (Playwright, screenshots at
device scale 1); Blu-ray 1080i fields; copy and paste of playlists; the
features of 1.6.7 to 1.6.9. Each finding was reproduced on 1.6.9 first;
`tests/test_hunt_170.py` fails there (ten of its eleven tests).

* **The menu bar could not be used from the keyboard.** Enter on a menu bar
  item opened its menu but focus stayed on the bar; ↓ did nothing and Tab
  went on into the app behind the menu, whose items come last in the page.
  A menu now takes focus when opened from the keyboard (Enter, Space or ↓ on
  the bar, `ev.detail` 0 telling Enter from a click); ↑ / ↓, Home / End go
  through its enabled items, → opens a submenu and ← closes it, → / ← on a
  plain item go to the menu beside it on the bar, Esc closes and gives focus
  back to the bar's item, Tab closes. A command chosen this way gets focus
  back to the bar before it runs, so the dialog it opens returns there.
* **A dialog closed with Esc left focus nowhere** (on the page's body), so
  the next Tab started again at the menu bar. `openModal` keeps what had
  focus (not a dialog that replaces another), and `closeModal` gives it back
  when it is still on the page and nothing else took focus meanwhile.
* **↑ / ↓ in the Project panel needed a click first.** The panel in use was
  set only by the pointer; focus moved into a panel by Tab now makes it the
  panel in use (`focusin`), so Tab to the Project panel's tabs, then ↑ / ↓,
  chooses titles, menus and files.
* **The New project dialog took no focus**: Tab went through the menu bar
  first. Its name field takes focus when it opens.
* **Preferences' "Keep at most" cut off its unit and Default button**
  (at every width: the number field was not allowed to shrink, the card
  scrolled sideways). The field now takes the room left.
* **A narrow Project panel showed three letters of a name** (900 px
  window: "Sam" for "Sample Title A", without an ellipsis). Under 300 px the
  panel hides the Type column and narrows the length one (a container query
  on `#sidebar`; a wider panel is as before), and a title's or menu's name
  ends in an ellipsis as a file's did.
* **A playlist could not be pasted into another project.** Copy of a
  playlist kept it in the window only, so Paste in another project brought
  in whatever the clipboard held before. A copied playlist now goes to the
  clipboard as kind `playlist` with the titles it plays (`titles`); pasting
  it pastes those titles as a title paste does (recordings linked, ids
  renamed) and then the playlist, under a new id where the project has it,
  its items following the titles' new ids and its end the titles' or its
  own; an end at something the project lacks is taken away and reported. A
  pasted title's end at a title pasted with it (or at itself) now follows
  its new id too. A title copied alone brings no playlist: a playlist is
  the disc's and plays other titles; copying the playlist is the way to
  bring it.

Checked, nothing wrong: on Blu-ray NTSC a 29.97i source (top field first),
a bottom-field-first one and a 59.94p one are written as 1080i top field
first with a new position in each field (a bar moving 8 px a field moves 8
px from field to field; idet: every frame TFF), and a 29.97p source is
progressive (idet: every frame progressive). A trimmed title and a title of
clips exported as MP4, alone and joined, start at the `in` point and carry
the kept chapters with their names. Every dialog reached from the menus fits
900 × 700 and 1280 × 720, takes focus and closes with Esc.

## 211. 1.6.10: the seventh bug check

1.6.10 carries §210; `docs/release-notes/v1.6.10.md` says it for the person
using it. The check found Blu-ray 1080i and the MP4 export of trimmed and
joined titles right as they are. Left for later: the Project panel's rows
are reached with ↑/↓ once the panel has focus, not one by one with Tab, and
there is no key that opens a right-click menu.

## 212. The right-click menu from the keyboard, the Project panel's rows, a double-click in the Finder

What §211 left, and the Finder's double-click that §199 left for a
decision. `tests/test_keys_171.py` fails on 1.6.10 (all seven tests).

* **The right-click menu from the keyboard.** Shift+F10 and the ContextMenu
  key (`contextKeys`) open the menu a right click opens (`contextItems`,
  now shared with the `contextmenu` handler) for the row with focus, else
  the chosen row of the Project panel when it is the panel in use, else the
  chosen object of the menu being edited. It opens under the item (2 px
  below it, 16 px in), its first enabled entry takes focus, and the menus'
  keys of §210 work in it (↑ / ↓, Home / End, Enter, Esc giving focus back
  to the row or the stage). Nothing to show: the key does nothing (the
  browser's own context menu is kept away, as a right click on nothing is
  in the app). The browser may follow the key with a `contextmenu` event of
  its own; within a second of the key and with no pointer pressed since, it
  is dropped, so it does not open a second menu where the focus is. On a Mac
  the app's web view may not see a ContextMenu key (Mac keyboards have
  none); Shift+F10 works there. Text fields keep the browser's own menu.
* **The Project panel's rows, from the keyboard.** The list is one Tab stop
  (a roving tabindex): the chosen row has tabindex 0, the others -1, so Tab
  enters the list on what is chosen and the next Tab leaves it. ↑ / ↓ move
  the choice (as they did, §210) and focus with it; Home / End go to the
  first and last row when a row has focus (from the tabs they scroll, as
  before); Enter opens the row; Delete or Backspace deletes it with the
  confirmation of Edit > Delete (a file: *Remove from project*, as before).
  Every row a Tab stop of its own was the other way; it is worse here: the
  list holds every title, menu, playlist and file of the project, and the
  panel's buttons, the Properties and the timeline would be dozens of Tabs
  away, while ↑ / ↓ already chose rows. The list is a `listbox` of
  `option`s with `aria-selected`; when it is drawn again (a choice, a
  length probed) the row that had focus gives it to the row chosen now.
  The Delete key outside a row keeps its meaning (§174: files and objects,
  never a title or menu by surprise).
* **A double-click in the Finder.** A plain folder cannot be opened by an
  app from a double-click: the Finder opens folders itself, whatever the
  app declares, and `project.oncemore.json` cannot be claimed (§187, §199).
  What is possible without changing the project format: the app exports a
  type of its own, `io.github.kajisho5.oncemore.project`, for the extension
  `oncemore`, conforming to `com.apple.package`, and is its Owner
  (`LSTypeIsPackage`). A project folder whose name ends in `.oncemore` is
  then a package: the Finder shows it as one document with the app's name,
  a double-click opens it in the app, *Show Package Contents* opens it as a
  folder. It is the person's choice (renaming the folder); a project folder
  without the extension stays a folder and is opened as before (Dock,
  *Open With*, File > Open). `application(_:open:)` takes it as the folder
  it is: whether a URL is a folder is now read from the file system
  (`isDirectoryKey`), not from a trailing slash, which a package's URL need
  not have. File > Open shows packages as folders
  (`treatsFilePackagesAsDirectories`), so one can be chosen there too.
  `build_app.sh` stops when the built Info.plist lacks the type. The engine
  needs nothing: a folder's name is not the disc's. Not built or tried here
  (no Swift toolchain); the macos-app CI job compiles it.
  `test_mac_basics`'s Finder test, which expected no exported type, now
  expects this one and still no claim on `.json`.

## 213. Still menus, the Return key and 16:9 highlights, from vtskit 0.5.0

vtskit 0.5.0 (taken on this branch with `tools/vendor.py --pypi`) has what
§196 and §203 waited for: `Menu.still` (the last cell's still time, 1 to
254 s or 255 until the viewer acts), `Menu.up` (the program chain's GoUp
link, the remote's Return key) and, for a 16:9 menu with buttons, a button
group for each way a player shows the picture and a second subpicture
stream squeezed for the letterboxed one. Tests:
`tests/test_menu_still_return.py` (each fails on the branch before this
entry) and `tests/test_vendor.py`.

* **16:9 highlights: on for a 16:9 DVD menu with up to 18 buttons.**
  vtskit writes them by itself; oncemore's menus say "nopanscan", so a 16:9
  menu gets two groups, wide and letterbox. This is the one change to a
  project that sets nothing new, on purpose: a player set to letterbox on a
  4:3 TV drew the highlights off the buttons. The groups share the 36
  button slots, so they hold 18 buttons (`videots.menu_buttons_most`, from
  vtskit's `menu.groups`). A page with more (a menu of names with
  `per_page` 16 to 24 builds today) is not refused: oncemore passes
  vtskit 0.5.1's `letterbox_buttons=False` for it, and it is written as
  1.6.10 wrote it, one normal group of all its buttons, no letterbox
  stream, the same program chain entry; a domain where no menu has
  letterbox buttons is vtskit 0.4.2's byte for byte (vtskit checks that
  against 0.4.2). `build.inspect` (validate, *Check project*, every DVD
  build) warns that on a 4:3 TV that menu's highlights will be off and
  that 18 or fewer buttons a page fixes it (`wide_menu_buttons`, en and ja
  in the app). A 4:3 disc and a Blu-ray keep one group of up to 36.
* **`still`: opt-in.** A still menu held until the viewer acts is what
  people expect, but making it the default changes every DVD with a still
  menu (its VOB and its cell), and a project that sets nothing new must
  build as 1.6.10 did. A menu (or `auto_chapter_menu`) with `still: true`
  and nothing that moves or sounds (no `background_video`, `audio`, fade,
  `loop_point` or `animate`; otherwise `still_moving`) is encoded as a
  one-second clip (`menu.STILL_SECONDS`, as the Blu-ray's still menus) and
  given `still="infinite"`: the player holds its last picture with its
  buttons working. With a `loop` count it holds for its `duration`, rounded,
  each play, and its post command counts the play as the loop did, so the
  time-out and `end_action` work as before; vtskit's still time goes to
  254 s, so a longer one is refused (`still_too_long`). The menus' size
  estimate counts the clip. A Blu-ray already holds such a menu
  (`bdmenu.STILL_SECONDS`); `still` changes nothing there.
* **`return_to`: opt-in.** A menu id, written as `Menu.up` (that menu's
  program chain number, in titleset 1's menu domain where all of
  oncemore's menus are). A default for generated menus (a chapter menu
  going back to where its BACK button goes) would write a GoUp link into
  every disc with a chapter menu, so it is not one: `auto_chapter_menu`
  takes `return_to` too. Every page of a menu with pages goes up to it. An
  unknown id is `no_menu`, as `remote_menu`. The simulator has a `return`
  key (CLI help, MCP `simulate`). A Blu-ray build warns that it leaves the
  key out: its menus are an interactive stream with no Return target.
* The menu's cache key leaves out `return_to` (not in the video) and a
  `still` that is false, so a project that sets nothing new reuses its
  encoded menus.
* The app: Properties of a DVD menu has *Hold the picture* and *Return key
  goes to*; renaming a menu renames `return_to`, deleting it removes it.
  Both manuals and the READMEs say it; the three menu items are gone from
  Known limitations, which now says what a page of more than 18 buttons keeps.
* `tests/dvdnav_sim.py` takes vtskit's copy (`go_up`, `skip_stills`,
  `highlight_area`). The disc test plays the sample: the main menu holds
  (still 255, not going on, three buttons answering), the chapter menu
  loops with no still, Return goes from it to the main menu and does
  nothing in the main menu. `test_menu_gaps_said_while_vtskit_has_them`
  is replaced by a test that oncemore passes `still` and `up` on, and the
  least vtskit carried is 0.5.1. A second disc test builds a 16:9 menu of
  24 buttons: it warns, its navigation packs have one group of 24 buttons
  (as 1.6.10's), the menu has no letterbox subpicture stream, and libdvdnav
  plays it with its 24 buttons.

## 214. 1.6.11: the keyboard, the Finder, and vtskit 0.5.1

1.6.11 carries §212 and §213; `docs/release-notes/v1.6.11.md` says it for
the person using it. The three menu items that §196 and §203 left waiting on
vtskit are done: vtskit 0.5.0 and 0.5.1 were made and released from this
session at the owner's request (vtskit#47, #48), with vtskit's own rules
kept: the description and dvdauthor's observed output only. A project that
sets none of the new keys builds as 1.6.10 did, except that a 16:9 DVD menu
of 18 or fewer buttons gains its letterbox highlights.

## 216. LPCM keeps 24 bits where the disc takes it, and is dithered, never cut off

Issue #168: an LPCM title made a 24-bit 48 kHz source 16-bit without saying
so, and without dither. What 1.6.11 did, measured: the DVD asked ffmpeg for
`pcm_s16be` behind `aformat=sample_fmts=s16`, the Blu-ray for `pcm_bluray`
with `-sample_fmt s16`, and no `dither_method` anywhere (aresample's default
is none). From a 24-bit PCM source the conversion is from 32-bit integers
and drops the low 8 bits (a -100 dBFS sine came out as 0 and -1, rounded
towards minus infinity); from a lossy source, decoded to float, it rounds.
Either way a quiet passage became distortion or silence.

What the formats and the tools take:

* DVD-Video LPCM is 16, 20 or 24 bits at 48 or 96 kHz (the IFO's audio
  attributes, dvdinfo ifo.html: quantization in the top two bits of the
  second byte, the rate in the next two). ffmpeg 6.1's `pcm_dvd` encodes
  16 (s16) and 24 (s32) and `-f dvd` muxes 24-bit LPCM; `bits_per_raw_sample
  20` still gives 24, so ffmpeg writes no 20-bit LPCM. But vtskit 0.5.1
  writes the second attribute byte as `0x00 | channels - 1` for every LPCM
  stream (`vtskit/titleset.py`, `_CODING["lpcm"] = (4, 0x00)` and
  `_audio_attributes`): 16-bit, 48 kHz, whatever the stream holds. A 24-bit
  DVD would have an IFO that contradicts its stream, so a DVD's LPCM stays
  16-bit until vtskit takes the bit depth (and the rate) of an LPCM stream
  from its packets or from `Audio`. `pcm_dvd`'s packets are also 168 samples
  at 24 bits, not the 80-sample frames `lpcmfix` relies on (§15), so 24-bit
  DVD LPCM needs that looked at too; neither is done here. (Both are done
  in §222, with vtskit 0.6.0: a DVD keeps 24 bits since.)
* Blu-ray LPCM is 16, 20 or 24 bits at 48, 96 or 192 kHz. `pcm_bluray` writes
  16 (s16) or 24 (s32), and the depth is in its own header; a playlist's and
  a clip's stream attributes hold the coding, the channels and the rate, no
  depth (bdmvkit `playlist.py`), so bdmvkit needs nothing. Measured: a
  24-bit source comes out of `build_bluray` with every sample equal.

So:

* `audio.lpcm_bits`: `auto` (default), `16` or `24`. `auto` is 24 on a
  Blu-ray when a source of the title is deeper than 16 bits (ffprobe's
  `bits_per_raw_sample`, else `bits_per_sample`: 24-bit PCM, FLAC, 32-bit
  float WAV), else 16; on a DVD always 16, with a warning
  (`lpcm_dvd_16`) when the source is deeper and 16 was not asked for. 20 is
  refused (the schema's enum): ffmpeg cannot write it, and a 20-bit source
  is kept whole at 24. A lossy source stays 16: it has no depth to keep.
* Room: a stereo 48 kHz stream at 24 bits is 2.304 Mbit/s, under the DVD's
  6.144 and far under a Blu-ray's limits, so no single stream is too fast.
  What can fail is the space: when the Blu-ray plan does not fit and some
  title has 24 bits from `auto`, those titles go to 16 bits (dithered) and the
  plan is made again, with a warning (`lpcm_fit_16`); a title that asked for
  24 keeps it, and the plan's error stands. A 24-bit title's sound is taken
  off the picture's peak (`bluray.title_max_bps`), as DTS-HD's is.
* `audio.dither`: `triangular` (default), `triangular_hp`, `shibata` or
  `none`, ffmpeg's aresample `dither_method`. It applies when the sound is
  reduced (`encode.lpcm_reduces`): a source deeper than the bits written,
  or sound oncemore changes (another rate, more channels, a level from
  `gain_db` or `loudness`, a fade between clips). The conversion is done in
  float (`aformat=sample_fmts=fltp,aresample=48000:dither_method=…`), so it
  is that one and not an earlier one ffmpeg's format negotiation chooses;
  `none` rounds there to the nearest step. Nothing is cut off any more.
  `none` goes through interleaved float (`aformat=sample_fmts=flt`): on an
  arm64 Mac (macos-latest, ffmpeg 9.1) the conversion from planar float to
  16 bits rounds towards minus infinity (a third of a step came out as 0
  and -1; measured on a CI run), the one from interleaved float to the
  nearest step, as on x86 with either. The macOS CI found it
  (`test_dvd_dithered`); `test_filters` pins the chain.
* **Is this a change for existing projects?** Yes, on purpose. A project
  that sets none of the new keys and has a 24-bit source gets 24-bit LPCM on
  a Blu-ray, and a dithered 16-bit DVD with a warning; a lossy, resampled
  or level-changed source gets dithered LPCM. The reporter calls the old
  truncation a bug and it is one: a quiet 24-bit passage came out as
  distortion. What does not change: a 16-bit stereo 48 kHz source left as it
  is has nothing to reduce, gets no dither and exactly 1.6.11's commands
  (`LPCM_FRAME_FILTER` on a DVD, no tail on a Blu-ray), and comes out with
  every sample equal; AC-3 and DTS titles are untouched. The title's cache
  key gains `lpcm` only for 24 bits or dither, so other encodes are reused.
* Not changed: a slideshow's music is mixed into a 16-bit PCM file when the
  slideshow is rendered (`slideshow.py`), so its LPCM is 16-bit from that
  file; LPCM stays 48 kHz on both discs (a rate key would be its own change).
* The app: with LPCM, the title's audio settings have *LPCM bits* (Auto, 16,
  24) and *Dither*; Auto and Triangular leave no key, another codec removes
  both. Both warnings and both errors are in English and Japanese.
* Tests (`tests/test_lpcm_216.py`) encode 24-bit tones: a -100 dBFS 1 kHz sine
  (a third of a 16-bit step) is still there on the DVD, 20 times over the
  noise floor, and silent with `dither: none`; a -84 dBFS sine has no
  harmonics over the floor with each dither and strong ones rounded (1.6.11
  failed this); the Blu-ray's stream is 24-bit and equal to the source;
  a 16-bit source is equal on both discs with 1.6.11's graph; whole discs:
  the DVD's VOB and IFO say 16 bits, the Blu-ray's m2ts 24 (2304 kbit/s).

## 217. CodeRabbit findings of 2026-11-05..19 (#159)

The four findings issue #159 left open, checked against 1.6.11.

* **A failed batch session's log was removed with its folder.** `batch.run`
  builds each image with `keep_work=True` into `.NAME.oncemore-build/` and
  removed that folder in a `finally`, so the `full log:` an encoder failure
  named (`.work/logs/...` inside it) was gone when the person read it. On a
  failure the folder now goes through `build._remove_on_failure`, which
  copies that log to a folder of its own in the temporary folder first and
  points the error there, as a single image build does (§198); a session
  that succeeds is removed as before.
* **A picture in an image script gave no caption and no word.** dvdcc 0.2.1's
  `check` skips a cue with an image, and `from_cues` sends nothing for it, so
  a title whose `captions` is an image script (or a text script with some
  pictures) built with those cues missing and no warning. oncemore's
  `captions.load` now does what dvdcc's `load` does for a subtitle file
  (`load_subtitles`, `shifted`, `from_cues`) and adds a note per picture cue
  in dvdcc's own form (`cue 1 at 00:00:01.000: is a picture (a.png);
  captions are text: left out`), numbered as dvdcc numbers its notes; the
  project check shows them as `titles[i].captions` warnings. The schedule is
  the one dvdcc made, so the captions written are unchanged. dvdcc itself is
  not changed here; the note belongs in its `check` when it is next worked
  on, and oncemore's can go then.
* **Not changed: `from_cues` exhausting a one-shot iterable.** `check(cues)`
  iterates before the scheduling loop, so a generator would give no
  captions. oncemore only passes a list (`load_subtitles` and `shifted`
  return lists), so no caller here reaches it; it is dvdcc's to fix.
* **Not changed: a ruby reading split across cue lines.** dvdcc removes
  `<rt>`/`<rp>` per line, so `<rt>かん` / `じ</rt>` on two lines leaks the
  reading into the caption. Measured: it does. A line break inside a ruby
  reading is not something subtitle tools write, and the fix (removing ruby
  from the joined body before splitting) is dvdcc's.
* Tests: `test_batch.TestSessions.test_failed_command_log_outlives_the_build_folder`
  and `test_captions.TestBytes.test_picture_cue_named`; both fail on 1.6.11.

## 218. Built-in presets for kinds of discs, a high-fidelity concert among them

Issue #169 asked for presets for kinds of users, loadable for a new project,
and one for music: Blu-ray and DVD video carry uncompressed LPCM, and more
players read them than read DVD-Audio. §184's project templates already are
"a project's settings, its titles waiting for recordings"; a preset is one
that comes with oncemore instead of a parallel system.

* `oncemore/presets.py` holds five, settings only (no file, so nothing to
  copy and nothing that can go missing; the menus are text on the theme's
  colour): `recital-dvd` (one show, Play and Scenes, chapter menu of 8 a
  page, AC-3 256k), `wedding-bluray` (ceremony then reception, Play all,
  rounded thumbnails centred, `bluray.quality` 18), `concert-hifi-bluray`
  and `concert-hifi-dvd` (`audio: {codec: lpcm, channels: 2}`, a chapter menu
  of songs; the Blu-ray at quality 18), `home-movies` (`fit`, `loudness`
  -23 so phone clips play at one level, 6 thumbnails a page). Each has a
  name and a one-line description in English and Japanese. Only keys main
  has are used, and a project made from one is an ordinary project: nothing
  new is read when it is built.
* The Blu-ray high-fidelity preset sets §216's `lpcm_bits: 24` and its name
  says so ("LPCM 24-bit 48 kHz", "LPCM 24 ビット 48 kHz"), set when the two
  branches were merged for 1.6.12. The DVD one keeps 16-bit LPCM, since a
  DVD's LPCM is 16-bit until vtskit writes other depths (§216). (§222: the
  DVD one sets `lpcm_bits: 24` too, and its name says "LPCM 24-bit 48 kHz".)
* `presets.new(id, folder, label, standard, aspect)` writes the project as
  `projecttemplates.new` does (refusing a folder with a project unless
  forced), the slots validation names (§184). The label, standard and aspect
  given replace the preset's; the format is the preset's own, since that is
  what it is for.
* `oncemore new <folder> [--preset NAME] [--label] [--standard] [--aspect]
  [--force]`, and `oncemore new --list-presets`. Without a preset it makes the
  empty project the app's New project OK makes. Like `template` it is not a
  contract capability (`init` stays `disc.create_project`); the contract is
  unchanged.
* MCP: `create_project` takes `preset`; `project_templates` also returns
  `presets`. The server's `/api/project_templates` returns `presets` beside
  `templates`, and `/api/new` takes `preset` with the dialog's label (MY_DISC
  left out, as for a template), standard and aspect.
* The app: File > New project's template list shows the presets first, in a
  group *Built-in presets* (*組み込みのプリセット*), then *Your templates*;
  the line under it says the chosen preset's description. The group is shown
  whenever there are presets, so always now. A preset is never in the
  template library, so the Library's Project templates, `template list`,
  rename and delete never see it; its option value is `preset:<id>`, which
  no template id can be.
* `tests/test_presets.py`: the five presets and their names in both
  languages; each is a valid project whose only issues are its slots, with
  no file named; the hi-fi ones are LPCM with no §216 key; the CLI, the
  server, MCP and the dialog (English and Japanese) make one with the name
  and standard chosen; and each preset, with a generated 3-second clip in
  its slots, validates and builds to a folder (the concert discs' sound is
  `pcm_dvd` / `pcm_bluray` at 48 kHz). README, README.ja.md, SKILL.md and
  both manuals say it.

## 219. A still menu with motion: played once, its last picture held

`still: true` (§213) was refused (`still_moving`) on a menu with a video,
music, a fade or an animation. bdmvkit 0.9.0 (vendored in b7710fc) holds
such a menu on a Blu-ray, and a DVD can hold one with the setting vtskit
already has, so `still` now means for every menu: play once, then hold the
last picture with the buttons live until the viewer acts, instead of
looping. Tests: `tests/test_still_motion.py` (each fails without this
entry's change).

* **What is accepted.** `still` with `background_video`, `audio`,
  `fade_in` or `animate` (on a menu and on `auto_chapter_menu`). The menu is
  encoded whole (its video's or music's length, or `duration`), not as the
  one-second clip a menu with nothing that moves gets (`menu.held_picture`
  tells them apart; the size estimate of §197 counts it the same way). Its
  loop point is 0: a fade-in plays once anyway, and nothing plays a second
  time. The warning that an animation comes in again each loop is not given
  for it.
* **What is refused, `still_moving`.** `loop_point` and `buttons_at_loop`
  (nothing plays again, so there is no loop point to wait for; bdmvkit
  refuses a still menu with one too), and `fade_out` (the held picture
  would be black). The message and the app's `err_still_moving` say so.
* **Blu-ray.** bdmvkit's `program.Menu(still=True)` gives the play item
  still mode 2 (or mode 1 for `still_time`) and leaves the movie object's
  "play again" out whatever the clip holds (`nav.py`: `still` comes from
  the Menu, not from the clip). So oncemore passes it on as it is:
  `bdmenu.encode_menu` keeps encoding a moving menu as before and returns
  `still` true when the project says `still`, with loop point 0, and with a
  loop count `still_time` = the menu's length rounded, as bdmvkit's own
  `Disc.add_menu(still=True)` does. Through libbluray: the menu's playlist
  has still mode 2 (mode 1 and 3 s with `loop: 2` for a 3 s video), plays
  once, waits, and its button plays the title.
* **DVD: it works.** vtskit's `Menu.still` is the menu's last cell's still
  time, and the cell is played before it holds, whatever is in it. Through
  libdvdnav (`tests/dvdnav_sim.py`) a menu of a 3 s video with sound and a
  fade-in, `still: true`, goes through every VOBU of the menus' VOB (5 for
  3 s), then gives still events of 255 on program chain 1 cell 1 that do
  not end, enters the cell once, and its PLAY button starts the title. With
  a loop count the hold is the menu's length (`videots.still_time` takes
  the video's or music's length when there is no `duration`); a hold of
  more than 254 s is refused (`still_too_long`) when the project says the
  length, and by `build.inspect` (`build.still_holds`, DVD builds and
  *Check project*) when it comes from the file.
* **Unchanged.** A menu without `still`, and a `still` menu with nothing
  that moves, are encoded and written as in 1.6.11: the same encode
  (`held_picture` is the old `still` for them), the same `still_time`, the
  same Blu-ray `still` / `loop_point` / `still_time`. A DVD and a Blu-ray of
  the sample project, with and without `still` on its main menu, give the
  same VIDEO_TS IFO files and BDMV navigation files (index, MovieObject,
  playlists, clip information) as 1.6.11.
* **Return on a Blu-ray.** A Blu-ray has no Return key a disc can bind
  (bdmvkit README), so `bdmenu.unsupported` still warns about `return_to`,
  and now says to give the menu a back button instead.
* **The app.** *Hold the picture* (*絵を止めて見せる*) is in Properties for
  every menu, DVD and Blu-ray (it was hidden on a Blu-ray, where a menu
  with nothing that moves holds anyway), without "(DVD)"; its hint says the
  menu plays once and then holds. The schema (both copies), the READMEs and
  both manuals say the same.
* **Not done.** The web version still plays a motion menu in a loop: its
  player does not know `still` (`web.py`, `webplayer/player.js`). Done in
  §221.

## 220. 1.6.12: 24-bit LPCM, presets, still menus with motion

1.6.12 carries §216 to §219; `docs/release-notes/v1.6.12.md` says it for
the person using it. Issues #168 (§216), #169 (§218) and #159 (§217) are
answered by it. Issue #167 (a DVD opening at a random chapter) did not
reproduce on 1.6.11 or on 1.4.0, the release the report was made on; the
chapter drift it also describes was §190 (1.6.5) and §196 (1.6.7), so no
entry changes code for it. bdmvkit 0.9.0 (bdmvkit#25) was made and released
from this session for §219. A project that sets none of the new keys
builds as 1.6.11 did, except that LPCM from a 24-bit source is 24-bit on a
Blu-ray and LPCM that loses bits or is changed is dithered (§216).

## 221. The web version holds a still menu

§219 left the web version looping a menu with `still`. Its player now
holds it as a DVD does. Tests: `tests/test_web_still.py` (each fails
without this entry's change: the data tests on `web.py` of 1.6.12, the
player tests on its `player.js`).

* **The disc data.** `web.still_keys` adds to a `still` menu's entry in
  `disc.js`: `still: true`; with a `loop` count, `hold`, the still time of
  each play, the menu's length rounded to 1 to 254 s (what
  `videots.still_time` gives the DVD); and for a menu with no video on the
  web (a held picture, or one with only a fade-in, which the web version
  shows as its picture), `clip`, what the disc plays before it holds
  (`menu.STILL_SECONDS` for a held picture, else the menu's length). A
  menu without `still` gets none of them.
* **The player.** A menu with a video: when it ends the player does not
  start it again; its last picture stays and the buttons work. With `hold`
  it waits that long, counts the play, and plays again or, at the `loop`
  count, follows `end_action` (the time-out). A menu with no video: with a
  loop count it times out after `clip + hold` seconds each play instead of
  its length each play; without one it stays, as before.
* **Unchanged.** A project that does not set `still` builds the same web
  version as 1.6.12: the sample project with music and `loop: 2` on its
  main menu, built with 1.6.12 and with this change, gives the same
  `disc.js`, menus, titles and transitions byte for byte; only
  `player.js` differs. The player's other paths are untouched.
* **The tests.** A unit test of the keys and of `disc_data`; a web build
  of the sample with music, `still` and `loop: 2` on its main menu, whose
  `disc.js` is read; and the player in Chromium (Playwright, as
  `tests/test_web.py`; CI installs it) with Playwright's clock and the menu
  video's `play` counted: it holds until the viewer acts, holds 3 s each of
  two plays then plays `end_action`'s title, and a held picture times out
  after 8 s (two plays of 1 s and 3 s), not 6.
* The READMEs (the `still` row and *The web version*), both manuals and
  the schema's `still` descriptions (both copies) say the web version.

## 222. A DVD keeps 24-bit LPCM at 24 bits

§216 kept a DVD's LPCM at 16 bits for two reasons: vtskit 0.5.1 wrote every
LPCM stream's IFO attribute as 16-bit 48 kHz, and at 24 bits ffmpeg's
`pcm_dvd` does not make the 80-sample frames `lpcmfix` (§15) relies on.
vtskit 0.6.0 (vendored in the commit before this one) takes the depth and the
rate from the packets' format byte; its bytes match dvdauthor's for 24-bit at
48 and 96 kHz. This entry does the second part, in oncemore.

Measured on ffmpeg 6.1 (a 20 s 24-bit stereo tone, `-f dvd`, 2048-byte packs):

* `pcm_dvd` with `s32` input makes packets of 168 samples (1011 bytes: its
  3-byte header and 1008) whatever comes before it: with `asetnsamples` 80,
  480 or none the packets are the same. The muxer takes only `pcm_dvd` or
  `pcm_s16be` for LPCM (`pcm_s24be` is refused), so there is no other 24-bit
  encoder. The PES payloads are 2004 bytes, then 2010 (335 stereo samples);
  each PES has the PTS of the first 168-sample packet that starts in it.
* `lpcmfix` names, with its first-access pointer, the first 1/600 s frame
  (80 samples, 480 bytes at 24-bit stereo) that starts in the PES; it
  already read the depth from the format byte. dvdinfo's lpcm.html says the
  pointer is to "the first frame that the PES PTS applies to", so the two
  must agree. They did not: in 2722 of the 2866 PES the PTS was off the
  pointer's frame, by up to 300 ticks (160 samples; the frame and packet
  grids are 80 and 168 samples, so up to 167, not 79 as first thought).
  dvdauthor, which takes each packet's length from its frame count, gave
  2865 "Audio pts moves backwards" / "Discontinuity" warnings for that stream
  with 1.6.12's `lpcmfix`.

The choices:

* Making PES of whole frames, each PTS at its first one, would mean
  muxing the program stream again (a PES's size is the pack's, not
  ours), or another muxer. `lpcmfix` edits in place and knows each PES's
  byte offset in its stream, and a frame is 1/600 s, 150 ticks of the
  90 kHz clock, at 48 and at 96 kHz. So for a 20- or 24-bit stream it now
  also writes each PES's PTS: the stream's first PTS (byte 0, where ffmpeg's
  first packet starts) plus 150 ticks for every frame before the one the
  pointer names. The frames are 480 or 960 bytes, whole groups of 24-bit
  samples, so the pointer and PTS always fall at the start of a sample
  group; a PES may still end inside one (2010 is not a multiple of 12), as
  ffmpeg writes it. After it: no PES disagrees, and dvdauthor reads the
  stream with no audio warning ("pcm/2ch, 48khz 24bps"). A PTS moves by
  less than a 168-sample packet, earlier or later; the least time between a
  pack's SCR and its audio PTS went from 506 to 326 ticks (3.6 ms; ffmpeg's
  16-bit stream has 465), still ahead of the clock.
* A 16-bit stream's PTS already are its frames' (80-sample packets) and are
  not touched, so 16-bit output is the same bytes as 1.6.12.
* The encoder: 24 bits is `-c:a pcm_dvd -sample_fmt s32` after §216's chain
  ending in `aformat=sample_fmts=s32`, without `asetnsamples` (it does
  nothing there). No new float conversion: a 24-bit source that is not
  reduced has no dither and goes from s32 to s32; one that is goes through
  §216's float chain, the same as the Blu-ray's.

So:

* `audio.lpcm_bits` `auto` keeps a 20- or 24-bit source at 24 bits on a DVD
  as on a Blu-ray; `24` gives 24 from any source; `16` gives 16, dithered
  from a deeper source. §216's `lpcm_dvd_16` warning is gone: with 16 asked
  for there is nothing to say, as on a Blu-ray.
* Room: a 24-bit stereo track is 2.304 Mbit/s (`Title.track_bps`). The DVD
  plan already used `audio_bps` for each title's share of the disc
  (`encode.plan_bitrate`), the encoder's cap (9.8 Mbit/s less the sound:
  7.5 for one 24-bit track, against 8 at 16 bits) and the picture's peak
  (`peak_bitrate`), so those follow. Like the Blu-ray (`build._lpcm_fit`,
  shared now), 24 bits from `auto` go to 16 with `lpcm_fit_16` when the
  titles would not fit (`not_fit`, `not_fit_full`: the picture under the
  1 Mbit/s oncemore accepts). A DVD has one more limit: the 9.8 Mbit/s are
  shared by the picture and the sound, and project validation's rule (the
  sound at most 8.8, so that the picture has 1) was made at 16 bits. Four
  24-bit tracks are 9.2 Mbit/s: `auto` goes to 16 with a new warning,
  `lpcm_rate_16`, and `24` is an issue, `lpcm_rate`. A picture used as it is
  (`transcode: false`) is checked with the sound at its bits (it was taken
  as 1.536 Mbit/s); when it would pass at 16 and not at 24, `auto` goes to
  16 with `lpcm_rate_16`.
* **Is this a change for existing projects?** Yes, on purpose, as §216 was
  for the Blu-ray: a DVD title with LPCM, no `lpcm_bits` and a 20- or 24-bit
  source is now 24-bit (2.304 Mbit/s instead of 1.536, so its picture gets a
  little less) instead of dithered 16-bit with a warning. What does not
  change: a 16-bit source, or `lpcm_bits: 16`, builds the same bytes as
  1.6.12 (checked by building a 16-bit source, one with a level change, and
  a 24-bit source with `lpcm_bits: 16` with both and comparing VIDEO_TS), and
  AC-3 and DTS titles are untouched. The title's cache key already had the
  bits (§216).
* The `concert-hifi-dvd` preset sets `lpcm_bits: 24` and says "LPCM 24-bit
  48 kHz" ("LPCM 24 ビット 48 kHz") and 2.3 Mbit/s, as the Blu-ray one does.
* The app: the LPCM hint says both discs keep 24 bits; `warn_lpcm_dvd_16` is
  replaced by `warn_lpcm_rate_16`, and `err_lpcm_rate` is new, in English
  and Japanese.
* Tests (`tests/test_lpcm_dvd_24.py`): the plan and the commands; `lpcmfix`
  moves a 24-bit PES's PTS to its pointer's frame and leaves 16-bit PTS; a
  title from a 24-bit tone (with a -100 dBFS tone in the low bits) is
  `pcm_dvd` 24-bit, its PTS disagree before `lpcmfix` and agree after, and
  every sample equals the source; a whole disc's IFO says LPCM 24-bit 48 kHz
  stereo (0x81) and its VOB the same, PTS and samples as the title's;
  libdvdnav plays the title through and reports LPCM; dvdauthor reads the
  stream with no audio warning (and with them before `lpcmfix`) and writes
  the audio attributes vtskit writes; the fallbacks (`lpcm_fit_16`,
  `lpcm_rate_16`, `lpcm_rate`). `tests/test_lpcm_216.py`'s DVD tests now ask
  for 16 bits where they test dither, and its whole-disc DVD expects 24.

## 223. 1.6.13: 24-bit LPCM on a DVD, still menus on the web

1.6.13 carries §221 and §222; `docs/release-notes/v1.6.13.md` says it for
the person using it. vtskit 0.6.0 (vtskit#49), made and released from this
session, writes an LPCM stream's quantization and sample rate into the IFO
(from the packets' format byte; dvdinfo ifo.html and lpcm.html, 96 kHz as
dvdauthor writes it). A project that sets none of the new keys builds as
1.6.12 did, except that a DVD's LPCM from a 24-bit source is now 24-bit
(§222), and the web version's `player.js` holds a `still` menu (§221).

## 224. "No attack": a name whose act the jingle does not announce

At a real recital of 40 acts, 3 began without the attack jingle. The
detection correctly found 37 parts, the names said 40, and OK stayed grey:
both sides were right, and the dialog had no way to say so.

In the "chapters from a list of names" dialog, when the acts are found by
a jingle (either way, `--marker` or `--marker-from`), each name now has a
"No attack" (「アタックなし」) checkbox under it. The first name's is
disabled with a note: the first act is the recording start, which no
jingle announces. A marked name is left out of the count (expected parts =
names − marks), and the unmarked names pair with the found parts in order.
A marked act gets no chapter and no menu button; no position is guessed.
After OK writes the chapters, an alert lists the unplaced acts and says to
play to each, add a chapter at the playhead, and add buttons in the menu
editor.

What does not change: a count mismatch still refuses (its message now
hints that an act without the jingle can be marked); the silence way is
untouched (the checkbox list is hidden there, and the server's plan()
refuses marks with silence); nothing is ever placed by guessing. The marks
are per title in the dialog session, like the pasted names, and are not
saved in the project file. The CLI and MCP are unchanged (no flag).

* Tests: `tests/test_names_no_attack.py`, nine tests.

## 225. The first name at the first play of the jingle

A videographer's recital had the jingle before every act, the first too.
The names dialog always put the first name at 0 s, the part before the first
play, so the parts were one more than the names; taking a name out to match
put every name one act early.

`--first-at-play` (the app: *The first name is at the first play of the
jingle* under *Acts start*, shown for the jingle ways only; the server's
`first_at_play`; MCP `first_at_play`) puts the first name at the first play.
What becomes of the part before it: a disc title's first chapter is at its
start (project.py already adds an unnamed chapter at 0 to a title whose
first chapter is later, and the disc formats need a part of title from the
first cell), so the head stays the title's first chapter, written as
`{"time": 0}` with no name. The menu of names makes no button for it, and its
name buttons play chapters 2, 3 ... (`menu(first=2)`); `{n}` in the labels
still counts the names (01 is the first name). PLAY ALL plays the title from
its start, the head included. The other choice, starting the named chapters
at 0 with the head inside the first, would make the first name's button play
the opening, which is the mistake reported.

With "no attack" marks (§224): the first name is at a play like the others,
so it may be marked too (index 0 is allowed with the option, refused without
it, as before); marking every name is refused. The count that must agree is
names less marks; the mismatch says "the first at the first play" and its
hint says the part before the first play has no name (`*_head` hints in the
app). The silence way refuses the option. The app's dialog lists the head
as "(before the first play: no name, no button)"; reading back a list's
label format skips an unnamed first chapter. Nothing changes without the
option.

* Tests: `tests/test_menus_1614.py` (TestFirstAtPlay, TestApp.test_names_dialog).

## 226. The jingle file from anywhere on the disk

The "by a sound file" field listed only the project's media, so a jingle
file in a folder could not be chosen. A *Choose a file…* button next to it
uses the app's own import path (`pickUpload`, the same as File > Import,
the Mac app's open panel through WKWebView's file input): the file is copied
into the project's media and chosen in the list. With no sound in the
project yet the list is hidden and the hint says to choose one; Detect
without one says the same instead of doing nothing.

* Tests: `tests/test_menus_1614.py` (TestApp.test_names_dialog, a real upload).

## 227. The chapter menu's settings before its box is ticked

The chapter menu's settings appeared only once "Generate a chapter menu with
thumbnails" was ticked, so a person looking for "chapters a page" did not
find them. They are now always under the box, in a fieldset that is
disabled (greyed) until it is ticked, with a line saying so. Chosen over
ticking the box when a setting is changed: ticking adds menus to the disc, a
change that should be made on purpose, not as a side effect of typing a
label size. A project is unchanged.

* Tests: `tests/test_menus_1614.py` (TestApp.test_chapter_menu_settings).

## 228. Chapter menu labels down to size 6

`auto_chapter_menu.label_size` was 10 to 40 (both schemas, the app's field
min). It is 6 to 40 now, for long names on a full page. Six is tiny on a
TV (a 720 x 480 menu): the app says under the field that under 12 is hard to
read and to check the preview; it is a hint, not a refusal or a warning.
`tests/test_chapter_grid.py`'s out-of-range case for the label size is 5
now (it was 9, the old limit's neighbour).

* Tests: `tests/test_menus_1614.py` (TestLabelSize).

## 229. Label frames of one height on a page, or none

The frame round a chapter menu label (the highlight, and every button's in
`normal_color`) was fitted to each label's letters, so a label of two lines
beside one of one line gave frames of different heights. `label_frame`:
`even` makes every label frame on a page as high as the tallest and at the
same place under its picture (`Menu.even_frames`: the letters' top and
bottom of every label, from each button's y, are measured and the widest
reach used); `fit` is 1.6.13's; `none` makes the chapter buttons'
highlight `shape`, no frame round the label or the thumbnail, the selected
label's letters in the highlight colour showing which is chosen (the
thumbnail frame was already left out for `shape`).

**Is this a change for existing projects?** Yes, on purpose, where it was
the bug: left out, `label_frame` is `even` when the page's labels take two
lines; with one-line labels it is `fit`, and those menus are the same as
1.6.13's (their cache key leaves `even_frames` out when false). The grid
already reserves two lines when labels wrap, so the taller frames fit. In
the app: *Frame round the labels* (Automatic, The same height on a page,
Fitted to each label, None).

* Tests: `tests/test_menus_1614.py` (TestLabelFrames, the app test).

## 230. A burned disc's read-back, said to the person

Audit #253 (1-1) asked for a read-back check after burning, having seen
the `bp_verify` hint but no read-back in the code. There is one, and it was
already on: `hdiutil burn` reads the disc back and compares it with the
image unless told `-noverifyburn` (its man page: "verify defaults to on"),
and oncemore has never passed that (`test_verification_stays_on`). A disc
that does not match fails, and §186's `verify` problem gives the hint.
What was missing is saying so when it passed, and saying it at all in the
README and the manual.

* `burn.verifies(cmd)`: an `hdiutil burn` command without `-noverifyburn`
  or `-testburn`. `burn.burn`'s result has `"verified": true` then; growisofs
  (Linux) does not check, and the result says nothing.
* The burn dialog says *The writer read the whole disc back after writing
  it, and it matches the image* (`bi_verified`), and `oncemore burn` adds
  it to its line. hdiutil does not say which part differed, so neither do
  we; oncemore's own read-back of the device was not added: hdiutil ejects
  the disc and has already compared it, and the person's platform is the
  Mac.
* A project or a burn without any of this: the same command as 1.6.13.

## 231. A test write

ROADMAP "Burning options" planned a test write (audit 1-11). `hdiutil burn
-testburn` ("don't turn on laser", its man page) runs the whole burn with
nothing written; `-noverifyburn` goes with it, as there is nothing to read
back. growisofs has no documented test mode (its man page leaves the
`-use-the-force-luke` options undocumented), so a test write elsewhere is
refused (`burn_test_mac`). `oncemore burn --test`, the burn dialog's *Test
write*, `"test": true` in the result; a test write is no copy (not counted,
and not with `--copies`). DVD-R blanks allow a test write; DVD+R and BD-R
usually do not, and the writer says so (its own words in the log). Not tried
on a Mac here.

## 232. Several writers at once

Audit 1-9. The app ran one job at a time (§188, §198). The exception:
burns of an image (`burn_image`) may run together when each names a
writer and no two name the same one. A burn with no writer named ("the
first one") could be any of them, so it still waits; a build, a transcode,
or a second burn on a busy writer are refused as before. Each burn is its
own job: its own progress, result, Cancel (`POST /api/job/cancel` takes
`{"job": id}`; without it, the first running, as before) and log
(`output/burn-<writer>.log` when a writer is named; `burn.log` otherwise,
as before). `/api/state` gains `jobs`, every job running, so a reloaded
page shows them all. Finished jobs are the only ones dropped when more than
`JOBS_KEPT` are kept (before, the oldest was dropped, which could have been
a running one once two run).

The dialog lists the other writers the Mac reports under *Also burn on*;
each ticked writer is a lane with its own state and Cancel. With one writer
it looks as before. `oncemore burn --device A --device B` burns on both in
threads (`burn.burn_many`), each step and progress named by its device,
one Ctrl-C stopping both; a failure on one does not stop the other, and the
error names each writer that failed. Two `hdiutil burn` at once on two
writers has not been tried on a Mac.

## 233. A start at a time of day; the next copy by itself

Audit 1-8. What there was: `oncemore burn --copies N` waits for Return
between copies, and the app asks OK before each copy after the first.

* **Start at** (`later.py`): `--at HH:MM` on `burn`, `iso` and `build`, and
  *Start at* in Build and in the burn dialog (`at` in `/api/build` and
  `/api/burn_image`). The time is today, or tomorrow when it has gone by.
  The job waits inside itself, as the step `wait` ("Waiting until 22:30"):
  it is the one job running, so the app keeps the Mac awake (§187) and
  Cancel stops the wait; nothing is kept if the app is closed. A build is
  checked and its project read when it is started, then built at the time.
  On the command line `caffeinate -i` is the person's.
* **The next copy by itself** ("insert the next disc" in burning tools): `burn.burn`
  takes `wait_blank` (seconds). When the writer says there is no blank disc
  (§186's `no_blank`: no disc, or the one just burned still in), it tries
  again every 5 seconds for up to 30 minutes, said once as `wait_disc`, and
  `burn` again once a try has run 8 seconds (a blank disc found). Whether
  `hdiutil` waits for a disc by itself was not observed; either way this
  works. `--copies N --auto` (no terminal needed), and in the dialog *Burn
  the next copy by itself once a blank disc is in* with *Copies* (per
  writer): the copies after the first start without OK.
* Without `--at`, `--auto` or the new fields, the commands and the requests
  are those of 1.6.13.

## 234. Transcode now for a Blu-ray

Audit #253 (1-2): the app's Transcode commands were disabled for a Blu-ray
project, `refreshEncodeStatus` skipped it, and `oncemore transcode` on one
encoded the titles as a DVD's, which its build never used. So the longest
encodes all waited for the build. Checked on 1.6.13 before changing it: a
Blu-ray project's `transcode` wrote MPEG-2 program streams under DVD keys.

How a Blu-ray title's cache key works (unchanged): the DVD title's key
(`title_cache_key`: sources, settings, the rate) at the title's peak rate,
the HD frame and quality, and the SHA-256 of its subtitle streams (.sup) and
of its pop-up menu's IG stream, which the build draws first. So a title can
be made ahead only if those streams are drawn the same way, byte for byte.
They are: the subtitles are drawn by ffmpeg from the cues, and
the pop-up from the menu, with nothing that changes from run to run; the
test makes a title with both ahead and the build then reports it cached.

* `build.transcode` on a project whose `disc.format` is `bluray` makes its
  titles as the build does, from the same code (`_bd_title`, which the
  build's loop now calls, with `_bd_popups` and `bd_title_key`), and keeps
  them in the encode cache under the build's key. The build's keys and
  commands are the same as 1.6.13's.
* The status (`encode_status`, the dots in the project panel) cannot draw
  the subtitles each time the project changes (one ffmpeg per cue). For a
  title with subtitles or a pop-up menu, a second key is made from what
  those streams are drawn from (the tracks, their files and cues, the style
  and its font; for a pop-up, its menu's key and the whole project, since
  its buttons' commands come from the whole navigation), and
  `<that key>.ref` in the cache names the title's entry; it is written
  whenever the title is encoded or found (build or transcode). A title
  without either needs no `.ref`. A `.ref` whose entry was pruned is removed
  when a job ends. A changed project the `.ref` does not cover reads as not
  transcoded; Transcode now then finds the entry and writes the `.ref`
  again without encoding.
* The app: the commands and the status are a Blu-ray project's too;
  `transcode_bd` says so. The command line's `transcode` follows the
  project's format.
* Tests (`tests/test_bd_transcode.py`): a Blu-ray with subtitles and a
  pop-up: not transcoded, then both transcoded into BDAV streams, the status
  said without drawing anything, a second transcode finds them, and the
  build takes both from the cache; a changed subtitle position reads as not
  transcoded and back as it was as transcoded; the app no longer leaves a
  Blu-ray out.

## 235. The Mac's hardware encoder for a Blu-ray (opt-in)

Audit #253 (1-6). MPEG-2 has no hardware encoder in ffmpeg, so a DVD stays
as it is. For a Blu-ray's H.264, ffmpeg on a Mac has `h264_videotoolbox`.
`disc.bluray.hardware_encoder: true` (Disc properties, Blu-ray) uses it for
the titles when `ffmpeg -encoders` lists it (`tools.has_encoder`).

What x264 is told for a Blu-ray (`stream_video_args`): `bluray-compat`,
4 slices, AUD, VBR HRD, a key frame at most every second and at each
chapter (`forced-idr`), High profile level 4.1, the peak rate and the
Blu-ray VBV buffer, `fake-interlaced` or `interlaced` for 1080i, and a CRF.
What VideoToolbox can be told through ffmpeg: profile, level, a key frame
interval, forced key frames, whether B-frames may be used, an average rate,
and a peak with a buffer (its data rate limit). It has no slices, no HRD,
no CRF on every Mac, no count of B-frames in a row, and does not code
fields. So:

* Only progressive pictures use it: 1080p 23.976 film and 720p. A title
  that goes on the disc as 1080i (25 / 29.97 at 1080), and a copied picture,
  use x264, with the warning `bd_hw_interlaced`; an ffmpeg without it
  gives `bd_hw_missing` and everything uses x264. Menus and link
  transitions always use x264 (short, and their key frames are placed).
* It is asked for High level 4.1 (`-level 41`: its own option takes the
  number as well as the name), `-g` one second, the chapters as forced key
  frames, `-bf 0` (B-frames off, since how many may follow each other
  cannot be bounded), `-b:v` 3/4 of the title's peak and `-maxrate` the
  peak with the Blu-ray buffer. The level bounds the reference frames. The
  transport stream muxer adds the access unit delimiters.
* What it made is read back before it is kept (`check_hardware_output`):
  H.264 High (or Main), level at most 4.1, 4:2:0, the disc's frame, no group
  of pictures over one second (`longest_gop`), and the average rate within
  the peak. Anything else stops the build with `bd_hw_bad`, saying to turn
  the setting off. Fewer slices a picture than x264's 4 is a warning (most
  players play one slice; we cannot say every one does).
* A project without the key builds exactly as before (same command, same
  key). The key holds `encoder: videotoolbox` only for a title it made.
* Not checked here: this Linux ffmpeg has no `h264_videotoolbox`, so its
  output was not seen. The tests check the commands built (with
  `has_encoder` stood in for), where x264 is used instead, the warnings,
  the key, and the read-back with given probes.

## 236. Pause, lower priority and encoder threads for a job

Audit #253 (1-7): the app could only cancel a job.

* **Pause / Resume** (the Build panel and the status bar's transcode,
  `POST /api/job/pause {pause}`): the job's `CancelToken` sends SIGSTOP to
  its programs and SIGCONT on Resume; a program started meanwhile waits
  (`popen` checks the token), and oncemore's own steps wait at their next
  check. Cancel while paused continues the programs first, so they can end.
* The job's clock leaves the pause out (`CancelToken.clock`): the time
  gone by, the estimate of the time left (the reporter's `Eta`), ffmpeg's
  stall watchdog (5 min without progress) and the programs' time limits
  (`tools.run`'s `timeout`) all count in it, so a long pause stops nothing.
* A burn is never paused: a writer stopped half way spoils the disc.
  `burn.burn` runs the writer inside `CancelToken.unpausable()`, which waits
  for a pause to end first and refuses one while it runs (`pause_burn`); a
  File > Burn disc image job is refused outright. The app shows no Pause
  during a burn and says why under the Build panel's disc output and in the
  burn dialog.
* **Lower priority** (Preferences, `low_priority`): the programs of a build
  or a transcode run at niceness 10 (`os.setpriority` on each, after it
  starts). Turned on during a job it applies to the running programs too;
  turned off, to the programs started next (lowering a niceness again needs
  privileges). The burner keeps its priority.
* **Encoder threads** (Preferences, `encoder_threads`, or
  `ONCEMORE_THREADS`; 0: none): `-threads N` before each input and before
  the output of every ffmpeg `run_ffmpeg` runs, and `-filter_threads` /
  `-filter_complex_threads`. Without a limit the command is as before.
* Tests (`tests/test_job_control.py`): a paused program is stopped (`T` in
  /proc) and continues; the clock stands still while paused; a time limit
  shorter than the pause stops nothing; cancel while paused ends the job; a
  burn cannot be paused and waits for a pause to end; niceness 10 for a
  low-priority job's programs, at once when turned on, never for a burn;
  the thread arguments and the setting; the API (pause, elapsed frozen,
  burn refused, settings reaching the running job); the app's Pause /
  Resume and Preferences, and the burn's note.

## 237. A queue of builds, of this project or others (#253 item 3)

The audit (#253, §1-3) found that the app had one job slot: a second build
was refused (`busy`), Start was only disabled, and `oncemore batch` builds
one template for each row of a CSV, not several projects. Checked on main:
so it was (`App.start_job` refuses while a job runs; no queue strings in
app.js; ROADMAP's "Batch builds" not done). So:

* **One job at a time stays.** The queue is a list kept by the server
  (`App.queue`); each of its builds runs as an ordinary job, and the next one
  starts when any job ends (`start_job`'s end calls `queue_next`), so a build
  started with Start while builds wait is not overtaken, and the queue goes
  on after it. `jobs_lock` became re-entrant for that.
* **An entry** is a project folder (this one or another, as a full path)
  and the build's settings: format (none: the project's `disc.format`),
  image or folder, fast, encode everything again, one MP4. The project is
  read when its turn comes, as it is saved then, like Start; another project
  is built in its own authoring mode into its own output folder. The work is
  the app's Build, moved to `buildqueue.build_output` (the server's Start
  calls it too, unchanged) so that the queue and `oncemore queue` build
  exactly what Start builds. It now takes the folder from the project it
  builds (`project.base_dir`), not from the project open in the app.
* **A burn cannot wait in the queue** (`queue_burn`): it needs someone at
  the writer with a blank disc, and a queue runs on its own. Build the
  image, then burn it (File > Burn disc image). The page greys *Add to
  queue* when *DVD disc* / *Blu-ray disc* is chosen.
* **What can be done to it**: a waiting build moved one place earlier or
  later among the waiting ones (`/api/queue_move`), or removed
  (`queue_remove`; a finished one is taken off the list the same way, and
  *Clear finished* takes them all); the running one cancelled
  (`queue_cancel`; the next then starts). A build that fails (an invalid
  project, a full disk) is marked failed with its error and code, and the
  next one starts. At most 100 builds wait (`queue_full`).
* **A page opened again** reads `/api/queue` at start and follows it (once a
  second while builds wait or run). `/api/state`'s `job` names the queue's
  entry (`queue`), and `resumeJob` leaves such a job to the queue: it is not
  shown as this project's Start. Each build that ends is told once (the Mac
  app's notification, or the browser's when the page is not in front), with
  its disc's name; the first read only takes note of the ones that ended
  before, so a reload does not tell them again. A cancelled build is not
  told (the person did it). While the queue has builds the page is busy
  (`busy_queue`): the Mac app asks before it quits, and the browser before
  the page is left.
* **Not kept across a restart of the app**: the queue lives in the app's
  process, as the jobs do. Opening another project is still refused while a
  build runs (`wait_job`), queue or not, as before.
* **The command line**: `oncemore queue <project> ... [--kind iso|folder]
  [--format F] [--fast] [--no-cache]` builds each project in turn the same
  way, goes on past a project that fails, returns `builds` and `failed`, and
  exits 1 when one failed. It is in the contract as `disc.queue_builds`.
  The MCP server has no queue tool yet (ROADMAP).
* Tests (`tests/test_queue_237.py`): with the build replaced by one that
  waits to be let go, the API runs builds in order, one at a time, refuses
  Start meanwhile, moves and removes waiting ones, cancels the running one,
  goes on past a cancelled and a failed one, refuses a burn and a folder
  without a project, and starts the queue when a job started by Start ends;
  the command line builds a real image of one project after a broken one;
  in the browser, Add to queue, Add another project, a reload that shows the
  queue again without taking its build as Start's, one notification per
  build, and Clear finished.

## 238. UHD, HDR and Dolby TrueHD: not planned, and said so (#253 item 14)

The audit (#253) noted that ROADMAP's *Not planned* names DDP, BD-J and 3D
but says nothing of UHD Blu-ray, HDR output or Dolby TrueHD. What oncemore
does today, checked on main:

* Every output is SDR, 8-bit: a DVD is MPEG-2, a Blu-ray H.264 at
  1920×1080 or 1280×720 (`disc.bluray.video`: `1080` or `720` in the
  schema), the web version and the MP4s H.264 `yuv420p`. An HDR recording
  (PQ or HLG, BT.2020; `encode._hdr`) is tone-mapped to SDR BT.709 unless a
  title sets `tone_map: false` (§200, 1.6.7).
* Sound: `audio.codec` is `ac3`, `lpcm` or `dts` (schema). A TrueHD source
  is decoded and encoded like any other: tried with a 48 kHz TrueHD track in
  an MKV as a DVD title, which built (its sound encoded as AC-3, the
  default codec). `audio.passthrough`
  refuses it ("only 48 kHz AC-3 can be copied", `build.inspect`).

So ROADMAP's *Not planned* now says, with the reasons: UHD Blu-ray and HDR
output (HEVC 10-bit, HDR10, HLG, Dolby Vision) are not planned for now: it
is another format that bdmvkit does not write, for other discs and players,
and the discs oncemore is for play on DVD and Blu-ray players and in
browsers; it would start in bdmvkit (§105). Writing TrueHD is not planned:
a Blu-ray's lossless sound is LPCM or DTS-HD copied whole; ffmpeg's TrueHD
encoder is experimental, and a Blu-ray with a TrueHD track must also carry
an AC-3 version of the same sound for players without TrueHD (whether that
AC-3 sits inside the TrueHD stream or beside it, the public descriptions
differ), which bdmvkit does not write. Both READMEs'
*Known limitations* say the same in a few lines. Nothing in the code
changes.

The test (`tests/test_policy_238.py`) follows `tests/test_promises.py`,
which reads README and checks the code behind what it says: ROADMAP's *Not
planned* names UHD, HDR and TrueHD; both READMEs say it in *Known
limitations*; and the facts they rest on hold (the schema's codecs and
Blu-ray sizes, `tone_map` on by default, a TrueHD source refused by
passthrough), so that the text has to change when the code does.

## 239. A case insert and a disc label to print

The audit of 1.6.13 (#253, section 1-4): nothing made a case insert or a
disc label, though the project holds what they show. Checked on main first:
no command, menu item or file did; `exports/` held frames, menus and
subtitles only.

* **What.** `oncemore/printables.py` writes two PDF files: the insert of a
  case, `<name>-jacket-<case>.pdf`, and the disc's label, `<name>-label.pdf`,
  at their real sizes on A4 (or Letter), with cut lines. The person prints
  them with the system at actual size; nothing goes over the network.
* **Sizes.** The common inserts: a DVD case 273 x 183 mm (back and front
  129.5, spine 14); a Blu-ray case 269 x 148 mm (128.5, spine 12; sources
  disagree by a millimetre or two, so the cut line is drawn); the disc
  120 mm, its picture clipped to the edge and to a 22 mm hub (a printable
  disc's), with the edge and the 15 mm hole drawn for a label sheet. The
  case follows `disc.format` unless `--case` says.
* **What it shows.** The front and the disc: the first menu's picture (or a
  frame, at 1 s, of its video, or its colour), cropped to fill, with the
  disc's name (`disc.name`, the label in any letters, else the label)
  outlined for legibility. The back, white for the printer's ink: the name,
  then each title and its named chapters with their times, smaller to fit,
  in two columns when long, cut with "… (+n)" when even that is too long,
  and a line too wide cut with "…". The spine: the name, read top to bottom.
* **Japanese text.** Drawn as the menus are: ffmpeg's drawtext with
  `menu.find_font` (a font that has every character, or a clear error), the
  lines measured with `fontfaces` to fit. Each part is a 300 dpi JPEG; the
  PDF (written by hand, PDF 1.4) places them (the spine's turned a quarter)
  and draws the lines with path operators, the label's clip with the
  even-odd rule. No font is embedded, so no PDF text encoding is needed.
* **Found on the way.** ffmpeg gives an odd size an even one (1417 became
  1416), and the PDF then said one width and the JPEG had another (a
  slanted picture): every size is now even, and the test compares each
  image's declared size with its JPEG's.
* **The command and the app.** `oncemore print-files <project> [--only
  jacket|label] [--case dvd|bluray] [--paper a4|letter] [-o DIR]`; File >
  Print files > Case insert (PDF) / Disc label (PDF), through
  `/api/export` (`kind` `jacket` or `label`), shown as the other exports
  are. The app takes Letter where the browser's language is that of the
  United States or Canada.
* **Unchanged.** A project builds as before; nothing is written until asked.
* **Tests** (`tests/test_print_files.py`, all failing without this entry's
  change: there is no module, command or export kind): the programme of a
  project named in Japanese; the DVD jacket's page, cut line (273 x 183 mm,
  centred), its three pictures' sizes as declared and as their JPEGs are,
  dark text on the back and the spine; the label's picture, its clip and
  its three circles; `pdfinfo` reads both; the Blu-ray case on Letter, and
  a second file next to the first; the command (`--json`, `--only`, `-o`);
  the app's export and a bad paper refused; the File menu in English and
  Japanese, and its Disc label item writing the file (Playwright).

## 240. A DVD read back as sources

The audit of 1.6.13 (#253, section 1-5): a disc whose recordings are lost
could not be authored again; sources were only what ffmpeg reads, and no
part of oncemore read an IFO (vtskit writes them; nothing in the vendored
libraries reads one). Checked here: ffmpeg reads a title's VOBs as one
program stream (the navigation packs are a stream it passes over), and
`transcode: false` with `audio.passthrough` takes oncemore's own titles
back without encoding.

* **The reader.** `oncemore/discread.py`, written from dvdinfo's ifo.html,
  ifo_vmg.html, ifo_vts.html and pgc.html only: VIDEO_TS.IFO's table of
  titles (title set, title number in it, angles), and each VTS IFO's video
  and audio attributes, chapter table (program chain and program of each
  chapter) and program chains (each program's entry cell; each cell's
  time, BCD with the rate in the frame byte, and first and last sectors).
  A chapter is where its program's entry cell starts. An NTSC disc counts
  30 frames a second where the picture has 29.97 (`videots.clock`), so a
  time is turned back by 1001/1000. Angle blocks: the first angle's cells.
  The times were compared with dvdauthor's IFOs for the same titles and
  chapters (its output, not its source): the same.
* **An image.** An .iso is read through its ISO 9660 directory (ECMA-119:
  the primary volume descriptor, the root's and VIDEO_TS's records), so
  nothing is mounted (no `hdiutil attach`); an image with no ISO 9660
  directory is refused with the way out (open it in the Finder and choose
  its VIDEO_TS). A folder can be VIDEO_TS itself or hold it.
* **The copy.** A title's cells' sectors, VTS_nn_1.VOB, _2, ... read as
  one, go to `media/<disc>/title-NN.vob` (a file of that name is kept: the
  new one is `-2`). The two titles of the test disc copied back to back are
  VTS_01_1.VOB byte for byte.
* **Into a project.** Each title becomes a title (`t<N>`, or `disc_t<N>`
  when the project has that id) with its chapters, the aspect when it is
  not the disc's, the sound: AC-3 copied (`audio.passthrough`), DTS copied
  as always, LPCM encoded as LPCM (from the same samples), MPEG audio
  encoded as AC-3; several sound tracks as `audio_tracks`, matched to
  ffmpeg's streams by their MPEG ids, with their languages. The picture is
  used as it is (`transcode: false`) when `encode.dvd_compliance`, the
  check a build makes, says the project's DVD takes it; else it is encoded
  and the reasons are said. A folder with no project gets one: the disc's
  standard, aspect and name (its volume name, else the folder's), DVD-5
  unless the titles need DVD-9, the first title played first and each
  title going on to the next.
* **Not taken:** the disc's menus and navigation, its subtitles
  (subpictures: ffmpeg would need them as images, a larger change), other
  angles, a Blu-ray. These are said in the READMEs.
* **The command and the app.** `oncemore import-disc <disc> [<project>]
  [--title N] [--list]`; File > Import from disc… (after Import Photoshop
  design): a chooser of folders and .iso files that lists the disc's titles
  (length, chapters, sound) as soon as a disc is chosen, ticked; Import
  copies them (`/api/disc_titles`, `/api/import_disc`) and the project
  takes them as one undo step, then says which are used as they are.
* **Unchanged.** Nothing else reads or writes differently.
* **Tests** (`tests/test_import_disc.py`, all failing without this entry's
  change): a two-title disc built by oncemore, read as a disc folder, its
  VIDEO_TS and an image (chapters 0, 4.004, 9.509 and 0, 3.003, lengths,
  standard, sound, the image's name); the copies are the VOB; dvdauthor's
  IFOs for the same titles read the same; the command makes a project that
  builds without encoding a disc whose video and sound packets have the
  same MD5 as the first and whose chapters read the same; into a PAL
  project a title is encoded, with the reason, and its id made unique;
  errors (not a disc, no such title, a missing path); `--list`; the app's
  two calls; the dialog in Japanese (Playwright): the titles listed, one
  unticked, the other added, said as used as it is, and taken out by one
  undo.

## 241. Forced subtitles

Audit #253 item 1-12: a subtitle track had file, lang, default, position,
colour and offset, and no way to say "show these whatever the subtitle
setting" (a sign, a line in another language). `subtitles[].forced: true`
makes such a track. Tests: `tests/test_forced_subs.py`.

* **DVD.** Each cue of the track is a forced subpicture: the spumux XML
  oncemore writes gets `force="yes"` and `mux_streams` gives vtskit
  `Cue(forced=True)`, whose unit starts with the forced start command (0x00,
  dvdinfo spu.html) instead of the start command (0x01). The stream's
  attributes carry code extension 9, "forced" (dvdinfo ifo.html's sixth
  byte, "see SPRM #19"; Wikibooks *Inside DVD-Video* lists SPRM 19's
  values) through vtskit 0.7.0's `Subpicture(lang, content="forced")`. A
  titleset's titles share one set of attributes, so stream *n* is marked
  forced only when every title that has a stream *n* marks it
  (`Project.forced_streams`); the cues are forced per track regardless.
* **Blu-ray.** `pgs.write_sup(..., forced=True)` (bdmvkit 0.10.0) sets the
  composition objects' forced flag, 0x40 (0x80 is "cropped"), the bits
  ffmpeg's PGS decoder reads; `program.Subtitle(forced=True)` makes bdmvkit
  start the title with that stream selected and not shown when no track is
  the default.
* **The start.** A player shows a forced subpicture of the selected stream
  with subtitles off, so the selected stream has to be the forced one. With
  no `default` track, the DVD's first play sets `subtitle = n` (the forced
  stream, without the display bit 64), also over `subtitles_off` (still
  off); a `default` track wins, as before. On a Blu-ray each title starts so.
* **Unchanged.** A project without `forced` builds as before: oncemore
  passes the new arguments only for a forced track (`Subpicture(lang)`,
  `write_sup` and `Subtitle` without them), and no first-play command
  changes. The web version and MP4 export treat a forced track as an
  ordinary one.
* **The libraries.** vtskit 0.7.0 (branch `claude/oncemore-253`):
  `Subpicture.content`, byte for byte what dvdauthor writes for
  `<subpicture content="forced">` and the other values, played under
  libdvdnav. bdmvkit 0.10.0 (branch `claude/oncemore-253`): the forced
  flag, checked with ffmpeg's `forced_subs_only` (it draws the forced
  stream's subtitle and not a plain one), and the title's start, checked
  with libbluray (the forced stream selected, subtitles off). oncemore's
  DVD and Blu-ray tests of a forced track need these releases vendored.
* The app: a *forced* checkbox beside *on at start* on each subtitle track
  (`sub_forced`, `sub_forced_hint`, English and Japanese). The READMEs and
  the schema (both copies) describe the key.

## 242. No parental lock

Audit #253 item 1-13 asked for DVD parental management (levels 1 to 8 per
country) and the same on a Blu-ray. What the public descriptions say:
dvdinfo's ifo.html points at VMG_PTL_MAIT from VMGI offset 0xCC, and
ifo_vmg.html lays the table out (the number of countries and of
titlesets, an entry per country with its offset, then per country the
16-bit masks of the VMG and every titleset for level 8 down to 1); the
title table and the PGC category each hold a "parental management mask";
SPRM 12 and 13 are the player's country and level (15: none); and
SetTmpPML asks the player for a higher temporary level. Nowhere is it said
what a mask's bits mean, whether a set bit allows or forbids, or how a
player matches the table's masks against a title's and a program chain's.
dvdauthor writes no such table to observe, and libdvdnav's public API
cannot set a parental level to test one with. Writing the table would mean
guessing those fields, and a disc that locks the wrong titles is worse
than none, so vtskit is not changed and oncemore has no key for it. No
public description of a Blu-ray parental table was found either, and
bdmvkit has none.

* A disc key such as `disc.parental_level` is refused by the schema as an
  unknown property (`schema_invalid`, the path named), not ignored.
* Known limitations (both READMEs) say so. Tests: `tests/test_parental.py`.
* Left open: a lock made of commands alone (a title's pre commands
  comparing SPRM 13 with the title's level, with SetTmpPML to ask for the
  password) uses only described commands, but whether players set SPRM 13
  without a disc table, and what they do on SetTmpPML, cannot be checked
  without set-top players.

## 243. AVCHD for an SD card or a USB stick

Audit #253 item 1-10. `oncemore build <project> -o card/ --format avchd`
(and `validate --format avchd`) writes the Blu-ray in the AVCHD layout. The
sources are Wikipedia's *AVCHD* article and its file-structure figure:
on solid-state media BDMV sits in PRIVATE/AVCHD, files take 8.3 names
(INDEX.BDM, MOVIEOBJ.BDM, .MPL, .CPI, .MTS), JAR and AUXDATA are left out,
sound is AC-3 or LPCM, and the system data rate is at most 24 Mbit/s on
memory media (18 on DVD, 28 for 1080p50/60, which oncemore does not
write). Tests: `tests/test_avchd.py`.

* **How.** `build.build_avchd` builds the Blu-ray into a staging folder
  with `build_bluray(avchd=True)` and `avchd.lay_out` moves its files to
  `PRIVATE/AVCHD/BDMV` under their 8.3 names (BACKUP too); BDJO, META,
  JAR, AUXDATA and CERTIFICATE are not written. The files are bdmvkit's
  as they are: they name each other by number.
* **The plan.** `inspect(bd=True, avchd=True)` plans like the web version
  (no disc size) with the picture capped by `bluray.plan(max_bps=)` at
  `avchd.video_cap`: 24 Mbit/s × 0.9 (the transport stream's headers)
  less the loudest title's sound. DTS, and a picture used as it is above
  the cap, stop the build (`media_check`). A clip of 4 GiB or more is a
  warning (FAT32 on SDHC cards). `disc.rom_files` are not written (a
  warning).
* **Checked.** The tree and names; the rate (the plan and the clip's own);
  libbluray opens `PRIVATE/AVCHD` (not the card's root), lists the title
  and its chapters and plays it from first play. Not checked, for want of
  a player: which menus a television shows (pop-ups especially).
* **Unchanged.** `bluray.plan` without `max_bps`, and `inspect` and
  `build_bluray` without `avchd`, do what they did; `--format bluray`
  builds the same BDMV.
* Not in the app yet: the Build panel offers DVD, Blu-ray and the web
  version; AVCHD is the command line's (and the READMEs say how to copy
  the folder).

## 244. 1.6.14: the names dialog and chapter menus, for a stage videographer

1.6.14 is a quick release for a person filming shows, ahead of their next
one. It carries §224 (the "no attack" marks, PR #199) and §225–§229;
`docs/release-notes/v1.6.14.md` says it for the person using it, and the
in-app manual names each new control. A project that sets none of the new
keys builds as 1.6.13 did, but for one deliberate change (§229): a
generated chapter menu whose labels wrap to two lines now gives the frames
of a page one height, since the ragged frames were the reported fault.
§230–§243 are taken by work under way for 1.6.15 (audit issue #253).

## 245. 1.6.15: the first part of audit issue #253

1.6.15 carries §230–§243, items 1–14 of the audit in issue #253 (the
features the audit found missing): the burn options (§230–§233), the
Blu-ray transcode, the opt-in hardware encoder and job control
(§234–§236), the queue of builds (§237), the print files and a DVD read
back (§239, §240), forced subtitles and AVCHD (§241, §243), and the
policies said in the READMEs (§238 UHD, HDR and TrueHD; §242 no parental
lock). It takes vtskit 0.7.0 and bdmvkit 0.10.0, which add the forced
flag (§241). `docs/release-notes/v1.6.15.md` says it for the person using
it, and names what has not been tried on real writers and players: the test
write, several writers at once, the hardware encoder and AVCHD.

## 246. Link transitions oncemore makes

Audit #253 item 15: a link transition (P45) was a video the person made in
a video editor; the classic apps make the common ones themselves. A
button's `transition_effect` (one of the slideshow's transitions, P41) and
`transition_duration` (0.2–10 s, default 1) make one: the button's menu at
rest going into the menu it links to at rest, or into black for a title,
chapter, playlist or play all (the title's own picture would need its
first frame decoded and fitted as a thumbnail is; black is what the
classic apps' "fade" does too).

* `linkfx.render`: each menu's base picture (`render_base`, so a motion
  menu's first picture), scaled to square pixels at the disc's size, two
  looped stills into ffmpeg's `xfade` from time 0 for the whole length;
  FFV1 in Matroska, no sound (every encoder of a link transition adds
  silence to a video without).
* Made in `build.inspect`, once the font is known and only when it
  prepares (validate and every build do; a quick status does not), into
  `<cache>/linkfx/<key>.mkv`, the key holding both menus' cache keys and the
  geometry (DVD or the HD frame, which the Blu-ray and the web version
  draw on). The button's `transition` is then that file, in the project
  the build goes on with, so the DVD's menu programs, the Blu-ray's titles,
  the web version and their caches take it as they take a video. Before it
  is made, `Project.link_effects` adds its length to the menus' budget.
* A menu's cache key leaves out a made transition's path (it is made from
  the menus themselves), so a menu stays cached across builds.
* Not both `transition` and `transition_effect`; the effect needs a link
  that leads somewhere (as `transition`). The flowchart and the simulator
  name the effect.
* What is left: transitions between the menus' moving pictures (the end of
  one motion menu into the start of the next), and into a title's first
  picture.
* A project without `transition_effect` builds as 1.6.15 did.

Tests: `tests/test_link_effects.py` (the model and its refusals; a DVD
built with a wipe between two menus and a fade to black before a title,
the clip's colours half way, played through by libdvdnav, cached on a
second build; the same on a Blu-ray with libbluray), and the app's field
in `tests/test_app_menus_246.py`.

## 247. Key frames on a menu's texts and pictures

Audit #253 item 16, ROADMAP "Animated menu objects with keyframes". §123
gave the common case (comes in once) as one setting. `animate` now also
takes `keys`, at least two `{t, dx, dy, opacity}` with rising times and
nothing else beside them: at each time the object is (dx, dy) from where it
is placed, at that opacity; linear between, held before the first and
after the last. Coming in, waiting and going out is one list. The object
as placed is still what the editor and the previews show, and moving it
moves its whole path. `start` and `duration` are the first key's time and
the span, so the loop-point reminder works as before.

* Position: the overlay's x / y expressions of t, nested `if(lt(t,…))`
  pieces of `clip()` (`menu._keyed`), as §123's are.
* Opacity: ffmpeg has no expression of time for an alpha gain, and `fade`
  goes one way once. `colorchannelmixer`'s `aa` takes commands (ffmpeg
  4.4 and later; 6.1 here), so a `sendcmd` file sets it at every frame of
  each change (`MenuBuilder.key_fade`); only when some key is less than
  opaque.
* The HD frame scales each key's distance (`bdmenu.scale_menu`), as for
  `animate`.
* Not done: buttons that move (a DVD's highlights are fixed for a menu
  cell; buttons flying in would need their highlights to wait for the end,
  as `buttons_at_loop` does), key frames for a picture's size or crop, and
  shapes. The app edits keys as lines of four numbers (Properties > Comes
  in > Key frames instead), not on a time line.

Tests: `tests/test_menu_keyframes.py` (the model, the refusals, the
expressions, HD scaling; a picture coming in from the left fading in, then
going down fading out, read frame by frame; a text coming down and turning
half clear), and the app's field in `tests/test_app_menus_246.py`.

## 248. A pop-up menu with all of its menu

Audit #253 item 17. A Blu-ray pop-up menu (P42) showed each button's area
of the menu drawn on a transparent picture; texts, pictures and shapes
outside the buttons were left out, since an interactive composition shows
only its buttons' objects. A menu's `popup_shows: "all"` brings them:
the rest of that same picture becomes buttons that cannot be chosen
(`bdmenu.decoration_buttons`), each the same picture in its three states,
with no commands, after the menu's own buttons (which keep their numbers),
and nobody's arrow key leading to them (theirs lead back to the menu's
default button).

* `bdmenu.decorations`: the frame is cut into bands at the buttons' top and
  bottom edges, each band's stretches between buttons cut at empty rows,
  and each piece cut down to what is drawn; so no piece overlaps a button
  (one button per overlap group, as bdmvkit writes them) or another piece.
* The background stays out: a pop-up shows over the playing picture.
* bdmvkit's `igs.ig_stream` gives every button three objects, so a piece
  takes three times its size in the player's object memory; the README
  says so. A number key could select a piece (every button has a number);
  Enter on it does nothing and an arrow key goes back.
* `buttons` (the default) writes the pop-up as 1.6.15 did. In the app:
  the menu's Properties > As a pop-up menu, shown when a title uses the
  menu as its pop-up.

Tests: `tests/test_popup_all.py` (the pieces outside the buttons; one more
button in the composition only with `all`; a Blu-ray read back by libbluray
drawing the heading and the line with the pop-up, not without `all`, and
the button still playing), and the app's field in
`tests/test_app_menus_246.py`.

## 249. Chapter files: read and written as text, OGM text or Matroska XML

Audit #253 item 18. oncemore read chapter markers carried by a video
(§240's import and Timeline > Import chapter markers from the source) and
made chapters from a list of names (§144), but read and wrote no chapter
list file. `oncemore/chapterfile.py` reads and writes the three forms other
video tools use: `HH:MM:SS.mmm name` lines (`MM:SS`, `SS` and a comma before
the fraction read too; blank lines and `#` lines skipped), OGM-style text
(`CHAPTERnn=` / `CHAPTERnnNAME=`, in number order) and Matroska chapter XML
(the edition with `EditionFlagDefault` 1, else the first; its top-level
`ChapterAtom`s, hidden or disabled ones left out; the first
`ChapterDisplay/ChapterString` is the name; a DOCTYPE is refused so no
entity is expanded). The form is told from the text. Bytes are UTF-8 (BOM
or not), UTF-16 with a BOM, else Shift_JIS. The same time twice is one
chapter; a list not starting at 0 gets a chapter there with no name.

* **Frames.** A time read is a time of the title, as a chapter typed by
  hand: the build puts it on `project.frame_at`'s frame, as before. The
  project keeps milliseconds, and a file can hold nanoseconds;
  `keep_frame` rounds to the nearest millisecond unless that one starts
  another frame (10.01004 s is frame 301 at 29.97, 10.010 frame 300), then
  to the one on the other side. The frame rate is the title's in the
  authoring mode (`title_fps`; on a 720p Blu-ray `bd_fps`'s doubled rate).
  A file written and read again gives the same frames. A picture used as it
  is (`transcode: false`) still starts chapters at its own key frames.
* **Command line.** `oncemore import-chapters <project> FILE [--title ID]
  [--format auto|text|ogm|xml]` replaces the title's chapters and names
  (`--title` needed when the project has several titles) and writes the
  project, never invalid: a link to a chapter the file no longer has stops
  it with the project unchanged. `oncemore export-chapters <project>
  [--title ID] [--format text|ogm|xml] [-o FILE]` prints the file or writes
  it (xml for `-o *.xml`, else text); clip titles' chapters are their clip
  starts, measured with ffprobe.
* **App.** Timeline > Import chapters from a file… and Export chapters to a
  file…, and **Import…** / **Export…** beside a title's Chapters heading
  (not on a slideshow). Import posts the file to `/api/chapter_file?title=`,
  which answers the chapters on the title's frames, and replaces them as the
  other whole-list commands do (`replaceChapters`: links move to the new
  chapter holding their start); chapters after the title's end are left out
  and counted in the message. Export offers the three forms and writes
  `<title>-chapters.txt` / `-ogm.txt` / `.xml` to `exports/` through
  `/api/export` (`kind: chapters`), from the chapters as the page has them.
  Errors carry codes (`chapter_file_*`) said in both languages.
* Tests: `tests/test_chapter_files.py`.

## 250. The planned rate over the show, in the Check dialog

Audit #253 item 19 asked for a view of the bitrate over time. The app had
the bit budget (§87's bar of the disc and a table of each title's rates
and bytes) but nothing over time. oncemore plans one average video rate a
title (`encode.plan_bitrate`, `bluray.plan`) and does not measure the
encoder's moment-to-moment rate before encoding, so the smallest honest
view is the plan laid out in time: under the budget bar, an SVG
(`#rate-timeline`) with the titles one after another in the project's
order, each as wide as it lasts and as high as its video rate, its sound
on top, its chapters ticked below, and a dashed line at the disc's video
rate (the shared average on a DVD, the peak on a Blu-ray); the top of the
scale is written under it. A title with its own rate, or a picture used as
it is, stands out from the shared rate. `build.budget` gives each title a
`start` (seconds, the titles in the project's order) for it, so `validate
--json` has it too. No new encode or probe; nothing changes in what is
built. Tests: `tests/test_chapter_files.py` (`TestBudgetStart`,
`TestApp.test_rate_timeline`).

## 251. Angles: 9 on a DVD already, none on a Blu-ray for now

Audit #253 item 20 read the app's limit of 8 angles as one short of the
DVD format's 9. It is not: `angles` lists the views *besides* the title's
own video (angle 1), so 8 of them make 9 angles, the format's limit
(dvdinfo: an angle block of 2 to 9 cells; vtskit's titleset takes "2 to 9
angles"). The READMEs now say "9 angles with the source"; nothing else
changes. The classic apps' mixed angle blocks (an angle block inside a
title that also plays one-angle parts, with a different number of angles
in each) stay out: oncemore's angles cover the whole title.

Blu-ray multi-angle is not written. The public descriptions give the
playlist's side (a play item marked multi-angle, its number of angles and
the clip of each, a flag for seamless switching), and libbluray can select
an angle, so a disc could be written that libbluray reads. What they do not
give is how the angles' clips must lie on the disc for a player to switch
between them: seamless angles are interleaved in units whose size and
alignment the descriptions leave out, and a disc that libbluray accepts
but a player cannot switch on is worse than none. Writing it would need
bdmvkit (the play item's angle fields, interleaved clips), udfkit (the
file extents laid out interleaved) and oncemore (angles encoded for a
Blu-ray) together, checked on a real player. Until then a Blu-ray build
leaves angles out, as the app and the Known limitations say. Test:
`tests/test_project.py` `TestAngles.test_nine_in_all`.

## 252. Up to 32 sound tracks on a Blu-ray

Audit #253 item 21: a Blu-ray title took 8 sound tracks, a DVD's limit.
The 8 was oncemore's (the schema's `maxItems`, shared with the DVD), not
the format's: a player's PSR 1 numbers the playing primary audio stream
1 to 32 (US 8,655,145 B2, "may be set to a value ranging from 1 to 32").

* **bdmvkit 0.11.0.** Trying 32 tracks found a bdmvkit fault: it read a
  clip's program map table from its first packet only. ffmpeg writes the
  table over several packets when its streams do not fit in one (more than
  about 13 sound tracks, or 8 sound and 16 subtitle tracks, or 1 sound and
  32 subtitle tracks), and bdmvkit 0.10.0 then missed tracks or failed with
  an IndexError, so a Blu-ray with many subtitle tracks fails today. 0.11.0
  reads and retypes the whole section, refuses a title with more than 32
  sound tracks (`formats.MAX_AUDIO_TRACKS`), and libbluray reads 32 tracks
  back and starts on track 32 when it is the default.
* **oncemore.** The schema takes 1–32 `audio_tracks`, `audio:1`–`audio:32`
  actions and a button's `audio` up to 32. The limit itself is
  `project.audio_track_limit(format)`: 8 on a DVD and an AVCHD card (whose
  own limit the public descriptions do not give), and on a Blu-ray the
  vendored bdmvkit's `MAX_AUDIO_TRACKS`, or 8 while the vendored bdmvkit is
  older than 0.11.0. The project refuses more for its own format
  (`too_many_audio_tracks`); `inspect` refuses a Blu-ray project's extra
  tracks when it is built as a DVD or for an AVCHD card. An `audio:9`
  action on a DVD is refused as before (no such track).
* **Unchanged.** A project with 8 tracks or fewer builds as it did.
* Tests: `tests/test_audio_track_limit.py` (with the Blu-ray limit set to
  32, so it runs before and after bdmvkit 0.11.0 is vendored).

## 253. Navigation scripts read the player's settings

Audit #253 item 22 asked for the whole DVD command set in scripts (general
and system registers directly). What the language had: variables (`$name`,
each a general register oncemore's own navigation leaves free), every Set
operation but swap, random, comparisons joined by and / or, the stream,
angle and button registers read and set, and links as `play <action>`.
What vtskit.lang compiles beyond that: `gN` read and set, `sN` read, and
raw `jump` / `call`. `gN` and raw links stay refused, since they would
clobber the registers and program chains oncemore's navigation uses (play
all, playlists, remembered buttons, the pads); a `$name` is the safe
general register.

* **Added: the system parameters, read only.** `s0` to `s23` as values in
  expressions and conditions, and by name `menu_language` (s0),
  `audio_language` (s16), `subtitle_language` (s18) and `region` (s20).
  Names and meanings from dvdinfo's sprm.html (`navscript.SPRM_NAMES`). A
  language is written `'ja'` (two lowercase letters); it is the first
  letter in the high byte, which sprm.html does not say: the on-disc test
  sets libdvdnav's preferred audio language (`dvdnav_audio_language_select`,
  its public API) to `ja`, `de` and `aj` and only `ja` takes the branch.
  Setting one (`s16 = …;`, `region += 1;`) is refused with a message: the
  player keeps them, and vtskit.lang sets only the stream, angle and
  button registers among them (the timer and karaoke mix are not wanted
  here).
* **The simulator** reads s1, s2, s3 and s8 from its state, the language
  preferences as sprm.html's defaults (0xFFFF, extensions 0) and anything
  else from an optional `"player": {"<n>": value}` in the state; without
  one a script reading a player-specific setting (the region, the parental
  level, the menu language) stops with a message naming it, rather than
  guess a player.
* **Not done.** Swap, the bitwise comparison and the counter mode of a
  general register: vtskit.lang has no form for them (a vtskit change,
  not made here). Blu-ray: the project has no scripts on a Blu-ray (a build
  with one stops, as before); HDMV's own registers and commands would need
  bdmvkit's movie objects to take command lists from oncemore, a feature
  of its own. Unchanged: a project without these words builds the same.
* Tests: `tests/test_navscript.py` (`TestPlayerParameters`, and
  `TestOnDisc.test_player_language` under libdvdnav).

## 254. The format's limits at input time

Audit #253 item 25. Verified on 1.6.15: only the angles' Add button had a
limit (a literal 8 in app.js); audio tracks, subtitles, buttons over a
title, a menu's buttons, chapters, titles, menus and playlists were added
without one, and the schema's maxItems refused the extra one at the check
(`schema_invalid`, "This can have at most N items"), not at the build.

* `project.input_limits()` reads those maxItems from the schema (one
  source), per format (`dvd`, `bluray`; equal today, a limit of one format
  only goes in its dict), and `/api/state` carries it as `limits`.
* app.js: `limitOf`, `full`, `limitAttrs`, `limitNote`, `refuseAtLimit`.
  The Add buttons for audio tracks, subtitles, angles, buttons over a
  title, a menu's buttons (toolbar) and chapters (monitor, the `*` key) are
  disabled at the limit with `data-limit` and a tooltip saying it, the
  title panel's show a note under them; Insert > Button, New menu, New
  playlist and a file made into a title say it in a message and add
  nothing. Below the limit nothing changes. New strings: `limit_reached`
  (English and Japanese).
* Not guarded at input: chapters made in one go (every N minutes, scene
  changes, a list) and pasted buttons; the check still reports them.
* Tests: `tests/test_limits_254.py`.

## 255. Named encode presets, exported and imported

Audit #253 item 23 (section 2, item 9): the ROADMAP's "Named transcode
presets (CBR, minimum / maximum bitrate, GOP length), exported and
imported" was not started. oncemore has no CBR, minimum / maximum bitrate
or GOP settings to keep (the encoder's rate control is its own, §188), so a
preset keeps the encode settings a title does have: `video_bitrate`, `scan`,
`fit`, `tone_map`, and of `audio` the `codec`, `bitrate`, `channels`,
`passthrough`, `lpcm_bits`, `dither` and `loudness`. What belongs to one
recording stays with the title: its sources, the sound's language, delay
and gain. Tests: `tests/test_misc_255.py`.

* **The library** (`oncemore/encodepresets.py`): one file per preset,
  `<library>/<id>.json` = `{"oncemore_encode_preset": 1, "name", "settings"}`,
  in `$ONCEMORE_ENCODE_PRESETS` or `encode-presets` beside the template
  library (as My styles are). Every value is checked against the
  project format's own title schema (and 1M–8M for the bitrate), so a
  preset can never give a title what validation would refuse; a key that is
  not an encode setting is refused by name. A damaged file is not listed.
* **Export and import.** Export writes the same file to the project's
  `exports/` (`<name>.oncemore-preset.json`, through `/api/export` like the
  other exports, since the Mac app's web view has no downloads); Import
  reads one picked in the dialog and saves it as a new preset (a name taken
  gets `_2`, as styles do). Routes: `GET /api/encode_presets`, `POST
  /api/save_encode_preset` (`{name, title}` or `{name, settings}`),
  `/api/import_encode_preset` (`{text}`), `/api/delete_encode_preset`.
* **Applying** (the app): the preset's keys replace the title's (a key the
  preset leaves out goes back to the default); a picture copied as it is
  gets no bitrate or scan, a slideshow no fit, and copied sound
  (passthrough, DTS) loses its delay, gain and loudness as the fields do
  (§206). *Apply* is for the title open, *Apply to all titles* for every
  title of the project, one undo step each.
* The app: *Encode presets…* under a title's sound settings opens the
  dialog (`ep_*` strings, English and Japanese). A project is not changed
  until a preset is applied; the library is outside every project.

## 256. Choosing the pictures of a new slideshow

Audit #253 item 24 (section 2, item 10), verified: *+ Slideshow* and
Timeline > New slideshow put every picture in Media into the new title, in
Media's order (File > Import slideshow made one of the files picked, as it
still does). With two pictures or more, a dialog now shows them as
thumbnails, all chosen and numbered in Media's order; a click leaves a
picture out, a second click puts it back at the end, so clicking them in
turn after *None* gives the order wanted. *All, by name* chooses them all in
name order (numbers in names counted as numbers). OK (*Make slideshow (n)*)
makes the title as before; with one picture there is nothing to choose and
the title is made at once, as before. OK alone makes what 1.6.15 made. The
slideshow editor's reordering and adding stay as they were. Strings
`ss_pick_*`. Test: `tests/test_misc_255.py`.

## 257. A burn's speed and buffers, as the writer says them

Audit #253 item 26 (section 2, item 12): a burn showed its percentage and
the time, or *Burning…* when the writer said none. The line growisofs
prints, as oncemore's tests have pinned it since §188, "  1234/5678 (
26.3%) @2.4x, remaining 5:12 RBU 100.0% UBU  99.8%", says more: the bytes
written of all, the speed, and how full its ring buffer (RBU) and the
drive's buffer (UBU) are. `burn.detail_of` reads each of those parts when
the line has it, and nothing else; hdiutil's output is still relied on
for nothing but `PERCENT:` (no form of its other lines is documented in
the repository, and none is guessed). The writer's own "remaining" is not
shown: the job's estimate (§188) is already beside it.

* **The average rate** is worked out by oncemore, for any writer that gives
  a percentage: the bytes the writer says it wrote, else the image's size
  times the fraction, over the time since the writer was started (lead-in
  included, so it is an average, and said so).
* **The event.** `Reporter.progress` takes `detail`, carried in the JSON
  `progress` event as `detail` (`written`, `total`, `speed`, `ring_buffer`,
  `unit_buffer`, `rate`; only what is known) and only when there is one, so
  every other event is as before.
* **The app** shows it under the burn's bar, in the Build panel and in the
  Burn disc image dialog: "Writing at 2.4× · on average 3.1 MiB/s · buffer
  100 % · drive buffer 100 % · 1.15 GiB of 4.38 GiB" (`wd_*` strings). A Mac
  burn shows the average rate only when hdiutil gives a percentage; one
  that gives none still shows *Burning…* and the time. Test:
  `tests/test_misc_255.py`.

## 258. 1.6.16: audit issue #253, items 15–26

1.6.16 carries §246–§257, items 15–26 of the audit in issue #253: the
menus' made link transitions, key frames and pop-ups with all of the menu
(§246–§248), chapter files in and out and the planned rate over the show
(§249, §250), angles and up to 32 sound tracks on a Blu-ray (§251, §252),
scripts that read the player's settings and Add buttons that stop at the
format's limits (§253, §254), and encode presets, choosing a slideshow's
pictures and the burn's details (§255–§257). It takes bdmvkit 0.11.0, which
allows 32 sound tracks and reads a clip's stream table across packets: with
0.10.0 a Blu-ray title with 16 or more subtitle tracks failed. Since the
schema now allows a Blu-ray's 32 sound tracks, the app's limits take a
DVD's 8 from `audio_track_limit` (`input_limits`), so a DVD's Add button
still stops at 8. `docs/release-notes/v1.6.16.md` says it for the person
using it.

## 259. A shifted track made SubRip, and a burn that does not answer once

Audit #253 items 27 and 28, checked against the code before anything was
changed.

* **Item 27, an offset taken off twice.** The audit read the subtitle
  editor as sending times with the offset taken off back to the file while
  the track kept its `offset`. It does not: `GET /api/subtitles` says
  `editable: false` for a track with an offset (and for anything but
  SubRip), and the editor then saves nothing; its only write is *Convert to
  .srt to edit*, which writes the times as the title shows them and takes
  the `offset` key off the track. What did take an offset off twice was
  that write's name: the file name with `.srt`, so a SubRip track with an
  offset was rewritten in place. Another track (another title) reading the
  same file was then shifted by an offset it never had, and Undo gave the
  track its `offset` back over a file that already held it. The converted
  cues now go to a file of their own when the name is taken (`name-2.srt`,
  then `-3` …), so the file a track reads is never rewritten by it; a
  `.vtt` or `.ass` whose `.srt` name is free is written as before.
* **Item 28, a poll that fails once.** File > Burn disc image ended a lane
  as failed (✕, and *Burn again* asking for a new blank disc) at the first
  request about its job that failed, while the writer went on burning. It
  now does what the build and the transcode already do (`JOB_MISSES`):
  asked again each second, given up after 30 misses in a
  row or at once when the server says the job is gone (404: running jobs
  are never dropped from `jobs`, so the app was started again). The
  transcode's own 404 and misses are that same rule, not a bug, and are
  left as they are.

Tests: `tests/test_audit_259.py` (the convert, the burn's misses).

## 260. Joining clips says what goes; the Build panel keeps what is typed

Audit #253 items 29 to 34.

* **Item 29.** *Add a clip…* on a title from one video took its
  `audio_tracks`, `angles` and `audio.passthrough` away without a word, and
  left `audio.codec: "dts"`, which the check refuses on clips ("clips are
  joined, so their sound is encoded again"). It now asks first, naming what
  goes (the sound tracks and angles with their number, the AC-3 copy, the
  DTS sound); No leaves the title as it was, Yes joins and also takes the
  DTS codec off (the default, AC-3). A title with none of these is joined
  without a question, as before.
* **Item 30.** While a build ran, each poll (every half second) drew the
  whole Build panel again, and so did the encode status after a save: a
  destination being typed lost its focus, an open list closed.
  `renderBuild(m, true)` now draws only the buttons at the top and the
  job's cards (`#build-job`, `display: contents` so the layout is the
  same); `pollJob` uses it, and the encode status, which the Build panel
  does not show, no longer redraws that panel.
* **Item 31.** A clip's In or Out that is not a time was stored as
  `"NaN:NaN:0NaN"`. It is now said (`trim_bad_time`, as the title's start
  and end) and not kept. An Out before the In is left to the check
  (`out_before_in`), as it was.
* **Item 32, not a bug.** The page asks before it is left with changes too
  large to send as it goes (over `KEEPALIVE_BYTES`): `beforeunload` calls
  `saveOnLeave()` and asks when it returns false (§192). Checked in the
  browser: a 70 KB unsaved edit asks, a small one does not. `pagehide`
  ignoring the result is right, since the question was asked before it.
* **Item 33, not a bug.** The page cannot switch projects while a job runs:
  `/api/switch` and `/api/save_as` refuse with `wait_job` while any job
  (a burn too) runs, so `projectSwitched` (which clears `S.job`) is never
  reached then, and there is no running job in the other project to pick
  up. Checked against the server: both answer 422 `wait_job`.
* **Item 34.** File > Burn disc image while a burn ran opened the image
  chooser, and choosing an image replaced the dialog's burn: its progress,
  Cancel and end were lost, and `busyKind()` no longer saw it (so the page
  could be left, and the Mac kept awake no more). The command now shows the
  running burn's dialog again (`S.burnImage.show()`), and `burnImageRun`
  for another image while a burn runs does the same.

Tests: `tests/test_audit_259.py`, each failing without its change (the
test that joins a title with nothing to lose pins that no question is
asked).

## 263. Build and Burn clicked twice start one job

Audit #253 item 35, verified. The server already refuses a second job while
one runs (`start_job`, under its lock), so two builds never ran; but the
app's Start (`startBuild`) and the Burn disc image dialog's Burn (`#bi-go`)
stayed live until the server answered. A second click on Start then said
"a build is already running" over the build it had just started. A second
click on Burn was worse: the refusal came back to the same writer's lane,
which set its job to none, so the burn that was running was no longer
followed and the dialog said *✕ Burn failed* while the disc was being
written. Both now start nothing while a start is on its way (`S.buildStarting`,
the dialog's `B.starting`) and grey their button at once. A copy started by
itself after a blank disc goes in (§233) is not a click and is as it was.
Test: `tests/test_audit_263.py`.

## 264. A video that cannot be read says so, and is read again

Audit #253 items 36 and 37. A title's video is probed once and the answer
kept (`S.probes`), an error too, so that the Monitor does not ask again and
again. But the Monitor did not look at the error: it drew the title as one
of 0 seconds and said nothing, and nothing but reloading the page asked
again. It now says *<file> could not be read.* with the error, and **Read it
again** forgets the answer kept and asks once more (the Monitor and the
Timeline); a title made of clips keeps its clip editor under it. The
Timeline panel says the same, and says why when the clips cannot be joined,
instead of leaving the timeline of the title shown before. The audit's
`info.fps` TypeError does not happen: `probe` returns an object for any
title with a timeline (its source, or its joined clips), so `info` is never
null there. Strings `probe_failed`, `probe_retry`. Test:
`tests/test_audit_263.py`.

## 265. Preview: a menu that failed is drawn again; an exact preview where it was asked

Audit #253 items 38 and 39, verified. The player's menus (`simMenu`) were
kept as the request made, a failed one too, and ⟲ Restart did not forget
them, so a menu that failed once (a font briefly missing, a file being
written) failed until the project changed. A failed request is now not
kept, and Restart forgets every menu drawn. An exact preview
(`requestPreview`) put its picture on whatever stage was there when the
server answered: another menu's, or the same menu's after a later request
(the special states' buttons). It is now shown only while the same menu,
or page, is open and no later preview was asked for; an error for one no
longer wanted is not shown either. Test: `tests/test_audit_263.py`.

## 266. A failed job's last step, a title button's times, the layer break

Audit #253 items 40–42.

* **Item 40**, verified: the Build panel marked every step of a job that
  had ended ✓ 100 %, the one it failed in too. That step now shows ✕ (in
  the error colour) at the progress it had reached; a job that ends well
  is as before.
* **Item 41**: `parseTime` never throws (a word gives NaN), so nothing was
  uncaught; but a start that was not a time became 0 without a word, and
  an end became NaN, saved as `null`, which the schema refuses
  (`titles[0].buttons[0].end`: expected number). An end not after the start was left to the project check
  (`end_before_start`). The fields now refuse both as the trim's do
  (`trim_bad_time`, `trim_order`) and show the times kept.
* **Item 42**, verified: `disc.layer_break` is `<title>:<n>`, not a
  `chapter:` link, so renaming a title (`renameRefs`) left it naming the old
  id and deleting the title (`dropRefs`) left it naming none: the check
  then stopped a DVD-9 build with *no title with id*. It now follows the
  rename and goes with the title. Chapters added or deleted already moved
  it (`relinkChapters`). Choosing DVD-5, or Blu-ray, removes it too: the
  field is a DVD-9's and is hidden then, so the check's warning that it is
  ignored was one the app gave no way to clear. A project without a layer
  break is as before.

Test: `tests/test_audit_263.py`.

## 267. Chapter names, times and links the app kept wrong

Audit #253 items 43–50, each tried before anything changed.

* **A chapter's new name** (item 44). The app asks the server which name
  buttons follow (§167) and then names the chapter by its number as it was
  when the field changed. A chapter added or deleted while the server
  answered (typing a name, then *Add chapter* at once) moved the numbers, so
  another chapter took the name. The chapter is now found by its time; one
  gone since keeps nothing. `nlError`, which the audit thought undefined,
  is defined (it says the server's message in the app's language).
* **Times carry** (item 45). `fmtTime` rounded the seconds alone, so
  59.9996 s read "00:00:60.000" (in the chapter list, and in the project:
  the reader took it as 60 s, so only the text was wrong). It rounds to the
  millisecond first: "00:01:00.000". Every other time is written as before.
* **Chapters replaced as a whole** (item 46: at intervals, at scene changes,
  from the source, from a file). A link to a chapter the title did not have
  (chapter 7 of three, from a project edited by hand) went silently to
  chapter 1. It now stays as it is, and the check names it, as before the
  replacement; a link to a chapter the title had follows its start as
  before.
* **A script's link to a lost button** (item 48). A button deleted or made
  a text sends the links to it to its menu (the menus', the titles', the
  disc's), but a script's `play menu:main:b;` stayed, and the check then
  refused the project ("menu 'main' has no button 'b'"). Such a link inside
  a script goes to the menu too, but only for a button the edit took away:
  every edit runs this, and a script naming a button the person has not
  made yet keeps it.
* **A chapter menu the app makes stays selected** (item 49) when the
  project is read again (changed elsewhere): the selection was kept only
  for a menu in `menus`, so a generated chapter menu fell back to the disc.
  It is looked up among every menu id (`allMenuIds`).

Not changed, with what was found:

* **Angles and buttons over a title** (item 43). The audit read dvdauthor's
  manual; oncemore writes VIDEO_TS with vtskit, not dvdauthor (§105,
  `oncemore/videots.py`). A disc built with the CLI and played through
  libdvdnav (`tests/dvdnav_sim.py`) shows both as the app says:
  `tests/test_e2e.py` `TestAngles` (two angles, switched, chapters kept)
  and `tests/test_titlebuttons.py` `TestOnDisc` (the buttons offered from
  2 s to 6 s only, their links run) pass, and a title with both an angle
  and buttons, tried once, offers the same buttons at the same times in
  either angle and runs their links. On a Blu-ray the app's words match the
  build: angles are left out with a warning (§251), buttons over a title
  stop it (`build.inspect`).
* **`relinkChapters`' pattern** (item 47) escapes only `-`: an id is
  `[A-Za-z0-9_-]{1,40}` (the schema; the app's rename and id fields replace
  anything else with `_`), so no other character can need it.
* **`thumbSrc`** (item 50) reads `b.thumbnail.time` only for buttons the
  caller has already kept for having a `thumbnail`.

Test: `tests/test_audit_267.py`.

## 271. A still clip's start or end is said, not ignored

Audit issue #253, item 52. On a title made of clips, *Set start here* /
*Set end here* (and Timeline > Set start / end at playhead) set the in or
out of the clip at the playhead. When that clip is a still picture there is
nothing to set (its seconds in the clip list are its length), and `setTrim`
returned without a word, so the button seemed broken. It now says so
(`trim_still`) and changes nothing. A refused order (an end before the
start) was already said. Test: `tests/test_app_audit_271.py`.

Checked and left as they are (items 51 and 53 of the audit): the first
*+ Track* adds two rows on purpose: no `audio_tracks` means the video's own
sound, so the list starts with that sound (`{}`) and the new track after
it, as Timeline > Add audio track does. A theme colour's change takes "the
earlier theme" from the last Undo step, and that step is always the
project as it was just before this change: `commit` pushes it before it
calls the field's handler (seen in the app: two changes in a row each saw
the theme before them).

## 272. A subtitle file that cannot be written is said

Audit issue #253, item 55. *Convert to .srt to edit* (and *+ New subtitle
file*) wrote the file without catching a refusal, so a full disk or a
read-only folder left an unhandled rejection and nothing on the screen.
Both now say the server's error and leave the title's subtitle tracks as
they were. Test: `tests/test_app_audit_271.py`.

## 273. Typing in place where "plaintext-only" is refused

Audit issue #253, item 56. Double-clicking a text or a button's words sets
`contentEditable = "plaintext-only"`. A browser engine that does not know
that value throws a SyntaxError when it is set (older Firefox releases, for
one), and the double-click then did nothing. The app now falls back to
`"true"`; the words are read back with `innerText` on blur either way, so
what is saved is still plain text. The test makes Chromium refuse the value
the way such an engine does. Test: `tests/test_app_audit_271.py`.

## 274. A menu's loop point and fade-in, a slideshow's seconds, in range

Audit issue #253, item 57. The fields next to them are brought into their
range as they are typed (a fade-out 0 to 10 s, §181; a held picture 0.5 to
5 s, §165); these four were stored as typed, and a number outside the
schema made the project fail its check (the save was refused):

* a menu's **fade-in**: 0 to 10 s (the check's `fade_max`), 0 leaves no key;
* a menu's **loop point**: 0 or more, 0 leaves no key;
* a slideshow picture's **seconds**: 0.5 to 600, the default 5 leaves no key;
* a slideshow's **transition** length: 0.1 to 5 s, the default 1 leaves no
  key.

A 0 typed in the last two now means the shortest (0.5, 0.1) instead of the
default. A project that sets none of these is unchanged. The comment on the
disc's thumbnail offset said 0 to 10 s; the code has clamped to 120 s since
§177 and the comment now says so (item 54: the code was right). Item 58:
choosing *Off* for loudness and *Auto* for LPCM bits already leave no key
(the generic field binding deletes `"__none__"`, and an empty numeric field
is `undefined`, not 0); checked in the app, nothing changed. Test:
`tests/test_app_audit_271.py`.

## 275. Audit items 59-66: a fade left behind, + Item with no title, Photoshop drops, layer order on a page, Show in Finder

Audit #253 items 59-66 (suspected bugs read from app.js), each tried in the
app first.

* **59, a slideshow's fade.** Removing the last music took `audio` and
  `fit_to_audio` away but left `audio_fade`; its field, greyed out without
  music, kept showing the number and could not be emptied, and the key still
  changed the render's cache key. The fade now goes with the last music, as
  *Advance by hand* already took it.
* **60, + Item in a playlist with no title.** The app never leaves a
  playlist without titles (deleting the last title drops the playlists it
  emptied), but a project written by hand can have one, and the server takes
  it; *+ Item* then threw. It is greyed out when there is no title, and does
  nothing if pressed anyway.
* **61, the playhead before the video's metadata.** Does not reproduce:
  setting `currentTime` before the metadata is the HTML standard's default
  playback start position, and in the test browser the video started at the
  playhead (5.07 s of 5). Left as it is.
* **62, Photoshop files dropped one after another.** A second drop while the
  first still uploaded replaced the set of files to make menus of, so the
  first became only a picture. Drops (and File > Import of a Photoshop file)
  now add to the set, and a file leaves it when its upload ends, failed or
  not, so a later Alt drop of the same name is not made a menu.
* **63, Cancel without a job id.** Not a bug: the server runs one job at a
  time except burns on different writers (§232), and the burn dialog names
  its job; the Build panel's and the transcode's Cancel stop the only job.
* **64, a layer's ▲/▼ on a menu with pages.** The Layers panel lists the
  page shown, but ▲/▼ swapped with the neighbour in the whole list, often
  one on another page, so nothing seemed to change; their greying looked at
  the whole list too. They now move the layer past the next one of its kind
  on the page shown (as dragging does, with `spliceMove`), and are greyed
  when there is none. A menu without pages behaves as before.
* **65, Show in Finder.** `relPath` cut the project folder's path off any
  path that started with it, so a build in an output folder beside the
  project whose name starts with the project folder's (`my-disc-out` beside
  `my-disc`) was asked for as `out/…` inside the project, and not found. It
  now cuts only a path inside the project folder.
* **66, Windows paths in `outputDir`.** Not applicable: oncemore is for the
  Mac; on a Mac, `/` and `~` paths are told apart correctly.

Test: `tests/test_misc_275.py`.

## 279. Audit issue #253, items 67–74: the app's small slips

Items 67 to 74 of the audit were read from app.js; each was tried first
(`tests/test_app_279.py`, every test failing on 1.6.16).

* **67, `kind: "disc"` sent for the web version: not a bug.** The Build
  panel keeps the output kind chosen for a disc (`S.buildKind`) while the
  web version or MP4 is chosen, so going back to DVD finds it as it was. The
  server makes a web or MP4 build a folder whatever kind it is sent
  (`api_post_build`), and the panel hides the disc's fields for them. The
  format and kind live in the session and the web and Blu-ray settings in
  the project by design (Build starts on the project's authoring mode, §126);
  nothing was changed.
* **68, preferences.** A preference was sent 250 ms after it changed, and
  at the next start the server's value won over the browser's. One changed
  just before the page went was never sent, and one the server did not take
  went back to the older value without a word. Now what is waiting is sent
  as the page goes (`pagehide`, and the Mac app's `oncemoreFlush`) in a
  request the browser finishes after it (`keepalive`), and each preference
  not yet taken by the server is named in the browser's storage
  (`oncemore.prefs-unsent`): at the next start the browser's value of those
  wins and is sent again. A preference put back to its default (`null`) no
  longer reads as `null` at start.
* **69, the poster-frame drag.** ⌘ / Ctrl + Alt-drag from a chapter mark had
  no `pointercancel`: a touch the system took back left the drag's marker on
  the track and the handlers on the mark, so the next release set a poster
  frame. It now ends as the chapter drag does: marker gone, nothing set.
* **70, the Layers panel.** Shift / ⌘ / Ctrl-click on a layer always added
  it; on the menu it toggles. The panel now takes a selected one out too.
* **71, the routing cache.** The buttons' layout from `/api/routing` was
  kept for every state of every menu the session had (the key is all of the
  menu, so each edit added one). It keeps the last 8 (`ROUTING_KEPT`), the
  one used last at the end, for both the overlap outlines and the routes.
* **72, File > Render > Slideshows** went on when the project could not be
  saved and rendered the older file. It now waits for the save as Build
  does (`savedOrSay`): a save that fails is said and nothing is rendered.
* **73, the scene dialog.** A setting changed after Find put the hint back
  with no word of why OK went grey (`sc_changed` now says *The settings
  changed: press Find again.*), and one changed while it looked was undone
  by the answer for the old settings, which turned OK on. An answer for
  older settings is now dropped, as the names dialog does (§155).
* **74, the Burn disc image dialog opened again** while a burn ran counted
  copies from 0, stopped the copies by themselves after that disc, and, when
  the image could not be read, showed *Disc image · 0 B*. `POST
  /api/burn_image` takes `copies` (the copies that writer burned before)
  and `target` (the copies wanted when the next starts by itself), whole
  numbers from 0, kept with the job and handed back with a test write's
  `test` in `/api/state`'s `jobs` (only when given, so a burn started as
  before is listed as before). The page counts on from them and starts the
  next copy itself; its drive field (empty after a reload) names the writer
  burning, so *Burn another copy* goes on that writer's count instead of a
  new one at 0; an image not read is shown without a size.

## 280. 1.6.17: audit issue #253, items 27–74

1.6.17 carries §259–§279, items 27–74 of the audit in issue #253, the
items the audit marked as possible bugs. Each was checked against the code
or the running app before anything changed; those that did not reproduce,
or were the app working as designed, are said in their entry with the
evidence and left alone (32, 33, 43, 47, 50, 51, 53, 58, 61, 63, 66, 67).
Item 66 is about Windows paths and does not apply to a Mac-only app. The
numbers §261, §262, §268–§270, §276–§278 were set aside for this batch and
not used. Where two of the batch's changes met in the same code they are
both kept: a SubRip made from a shifted track goes to a file of its own
(§259) and says when it cannot be written (§272); a burn picked up again is
shown again rather than started over (§260) and keeps its copies and
writer (§279); the Build panel's partial redraw (§260) marks a failed step
✕ (§266). `docs/release-notes/v1.6.17.md` says it for the person using it.

## 281. Audit issue #253, items 75 and 77: slideshows rendered as a job

Both items were checked on 1.6.17 first; both were right.

* **75, File > Render > Slideshows** called `POST /api/slideshow` for each
  slideshow in turn, each request held open until its render ended, behind
  a dialog that only named the one being rendered: no progress, no Cancel,
  the app blocked for as long as it took. It now uses the job machinery the
  app already has, as Transcode does, rather than a mechanism of its own:
  `POST /api/slideshows` (`{titles?}`, all by default) starts a job of kind
  `slideshows` (`render_slideshows` in `gui/server.py`: a `work` event
  weighted by each slideshow's length, a `step` and `progress` events for
  each, one already rendered said as such; result `{"slideshows": {id:
  "rendered" | "cached"}}`). The page follows it with `followTranscode`
  (now taking the kind): the status bar says *Rendering 1 of 3: name… 40%*
  with the time left, Pause and Cancel; it is picked up again after a
  reload, the Mac app asks before quitting while it runs (*Rendering
  slideshows*), and another job is refused while it runs
  (`busy_slideshows`). The first slideshow that fails ends the job, as a
  build does (it went on to the next before). When it ends well the status
  bar says *N slideshows rendered.* for a few seconds instead of a dialog.
* **77, a slideshow's Render & play** polled the playback copy with no check
  that the title was still shown: it went on after the title was left, put
  the copy into a `<video>` no longer on the page (which can still play its
  sound) and reached for `#ss-hint`, which was gone. It now stops at each
  wait when the title is no longer shown, as a title's Play does (§174),
  and renders through the same job (progress and Cancel in the status bar;
  Cancel says *Stopped* under the picture). While another job runs it
  renders as before, in the request. The playback copy itself is made by
  the server as for any title and is not stopped by leaving.

Tests: `tests/test_app_281.py` (the job, its refusal of a second job and its
Cancel; Render slideshows and Render & play in the app; the title left while
it waits), each failing on 1.6.17. The item 72 test (§279) also counts the
new request.

## 285. Audit issue #253, item 76: a title plays from its own file when it can

Play on a title waited for a 360-line copy of the whole recording (H.264
or VP8, `.oncemore-cache/proxy`) before anything played; the button was
greyed meanwhile, with the percentage in its tooltip (§174). The audit's
description was right about the wait and partly wrong about the rest: the
copy is made by the server in its own thread, so the person can scrub, add
chapters and go to other views while it is made, and it goes on when they
leave the title (Play there later finds it ready or further on).

A recording most people bring already plays in a browser as it is: a
phone's or camera's H.264 / AAC MP4 or MOV, or a VP8 / VP9 WebM. `POST
/api/proxy` now answers `{"state": "ready", "fraction": 1.0, "direct":
true}` at once for such a file (`App.plays_as_it_is`), and `GET
/api/proxy` serves the file itself, with byte ranges; no copy is made. It
is taken only when the picture looks in the browser as the frames the app
draws from it: square pixels (an anamorphic picture would be shown at the
wrong width), no rotation metadata, 8-bit 4:2:0, not HDR, not interlaced,
and a first sound the browsers all decode (AAC or MP3 in MP4, Opus or
Vorbis in WebM) or none. The page asks for MP4 or WebM by what it plays
(as before), so a WebM is not offered to WebKit for MP4 nor the reverse.
Any other recording, a slideshow and joined clips get the copy as before.

Not done: playing a copy while it is still being made. The MP4 copy is
written with `faststart` (its index at the front, written last) and served
only when whole; playing a growing file would need a fragmented MP4 or
WebM served while it grows, and a player that knows its length is not yet
known. Test: `tests/test_app_285.py` (`TestDirectPlay`,
`test_play_starts_without_a_copy`).

## 286. Audit issue #253, item 82: the timeline's pictures as they are seen

The timeline's picture strip asked for up to 200 frames (`/api/frame`, an
ffmpeg each) at every zoom or redraw, all at once, and those of a zoom
already left stayed in the browser's queue: zooming a 20-minute title in
six times asked for 757 frames, most never seen, and the last zoom's
waited behind them. Right. The strip's pictures are now `loading="lazy"`
(asked for as they come near the view as the timeline scrolls), and before
the strip is drawn again the old pictures lose their `src`, which drops
their requests still waiting. The same six zooms now ask for 126 and drop
the rest of the earlier zooms' (`tests/test_app_285.py`,
`test_timeline_pictures_come_as_they_are_seen`).

## 287. Audit issue #253, item 84: clips joined again only for their picture

The page keyed a title's joined clips by all of its clips and its whole
`audio`: a change of the sound's bit rate, gain or language replaced the
Monitor with *Joining…* and asked `/api/clips` again, which probed every
clip to hand back the same cached file (the server's cache key,
`clips.preview_path`, holds no sound settings). Right, and the key also
missed what does change the joined picture: the title's `fit` and
`background_color`, so after changing them the Monitor went on showing
the old join. `clipKey` is now made of what the server's key is made of:
each clip's source, in, out, still duration and fit, its transition when
it is not a cut, the disc's standard, the aspect ratio, and the title's
fit and bars colour (`tests/test_app_285.py`,
`test_clips_joined_again_only_for_their_picture`). The joined preview's
sound follows the title's channels and LPCM setting (`encode.clip_graph`)
that the server's key does not hold; that is left as it is.

## 289. Scene detection, the exact preview, the check and the player's keys can be stopped

Audit issue #253, items 78, 81, 86 and 88. Each was checked in the code
first; all four were as the audit says.

* **A request the page can stop.** `/api/scenes`, `/api/preview` and
  `/api/validate` take a `stop_id` (any string the page makes); the server
  runs the request with a CancelToken kept under it, and `POST /api/stop
  {stop_id}` cancels it, its programs too, as `/api/chapters_plan_cancel`
  does for the names dialog (§204; the same table, `plans`). Nothing to
  stop is no error. A request sent without `stop_id` runs as before.
  `scenes.detect` now starts ffmpeg through `tools.popen` (with no token, as
  before: the command line is unchanged), and `build.inspect` checks the
  token before each file it reads, so a check stops between files.
* **78, scene detection.** While it looks, *Find* is **Stop**: it stops the
  reading and says *Stopped. Press Find to look again.*; a setting changed
  or the dialog closed stops it as well. An answer for older settings is
  still dropped (§279).
* **81, the player.** ⟲ Restart drops the keys still waiting and the answer
  of the key on its way, and is sent at once instead of after them. A key
  whose answer takes more than 0.2 s shows *Pressing the key…* on the
  screen with the seconds, as inserting the disc does (§199). The key on its
  way is not stopped on the server: `/api/sim` is a short computation with
  no program of its own to stop.
* **86, the exact preview.** While it renders, its button reads *Stop
  rendering (n s)*; pressing it (or the menu command) stops it, on the
  server too. A preview asked again, or one for a menu the person has left,
  stops the one before it instead of letting it finish unseen.
* **88, the check.** Its waiting dialog has **Cancel**; Cancel, ✕ or Esc
  stop the check and no result dialog comes back later.

Test: `tests/test_app_289.py`.

## 293. Cancel asked in the page; editing while a job runs, said

Audit #253 items 79, 85, 89 and 90, each checked on 1.6.17 first.

* **Item 89.** The browser's own `confirm` and `alert` stop every script of
  the page until they are answered (in the Mac app too: WKWebView waits for
  its panel's answer). While Cancel's question waited, a build's or a
  transcode's progress stood still, and in the burn dialog every writer's
  did too; a copy that was to start by itself after a disc (§233) did not
  start, since the page starts it. Checked in Chromium: with the burn's question
  held open 1.8 s, the page polled once (when it was answered) instead of
  every 0.7 s. The questions and errors asked only while a
  job runs now use `jobAsk` / `jobSay`, a small box in the page over the
  dialogs (`.job-ask`, not modal): Cancel's question for a build, a
  transcode, a burn (each writer) and a build in the queue, with **Keep
  going** (the focus, and Esc) and **Stop** (`job_ask_keep`,
  `job_ask_stop`), and the error when Cancel or Pause is refused. The
  app's other `confirm`/`alert` calls are left as they were.
* **Item 79, already there.** Closing the burn dialog does not stop the
  burn, and **File > Burn disc image…** shows that burn's dialog again,
  with its progress and Cancel, while it runs (§260, item 34; tested by
  `test_burn_image_command_while_a_burn_runs_shows_it`). A build and burn
  is shown in the Build panel. The README now says it next to Cancel.
* **Item 85, not a bug.** `flushSave` repeats the save only while edits
  come in during it (at most 20 rounds), and each round is shown: the top
  bar says *Saving…* and Start is grey (§263). Checked in the browser with
  a save held 1.5 s while Start was pressed. Nothing was changed.
* **Item 90, documentation.** The README now says what the code does: the
  project can be edited while a job runs and is saved as usual; only
  opening or making another project, Save As and removing a file from
  `media/` wait (`wait_job`). A build or transcode reads the saved project
  once, when it is started (`start_job` reads it before the job's work,
  so before a *Start at* wait too); later edits go into the next build. A
  build in the queue reads the project when its turn comes. Media files are
  read while the job runs.

Test: `tests/test_app_293.py` (each of its three tests fails on 1.6.17: the
question is a native dialog there).

## 297. Audit issue #253, items 80, 83 and 87: what an edit asks again

Measured first, with a project of 60 titles, 600 chapters, 20 menus and 10
navigation scripts (25 KB of JSON) driven in Chromium through Playwright,
counting the requests each edit sends and profiling the main thread.

* **80, the snapshot and the redraw.** The audit took the full
  `JSON.stringify` of the project in `commit()` for the cost of an edit. It
  is not: it takes 0.03 to 0.3 ms on that project. An edit costs its redraw
  (`renderAll`), mostly the panel the edit was made in (the Properties of a
  title, the disc or a menu, each with several link lists of some 700
  choices) and the Project panel, then layout and style: some 20 to 55 ms of
  script at full speed, four times that at a quarter. Skipping the redraw
  of panels that did not change was tried on the Timeline panel and gave no
  difference the measurement could tell from noise, so it was not kept;
  the snapshot, the redraw and Undo are as they were. What the redraw did
  needlessly was item 87: on the Disc panel its ten requests were the
  second cost of an edit after the panel itself (`fetch` 105 ms of main
  thread per edit under the profiler, 18 to 23 ms after the change; all
  script per edit 360 ms, 150 to 240 ms after).
* **83, the transcode status.** After every save the page sent the whole
  project to `POST /api/encode_status` (22.6 KB per edit on that project),
  the same project the save had just written. When the page has nothing
  more to save (saved, no save under way, no save problem) it now sends
  only `{dir}` and the server reads its own file, as it already did for a
  body without `project`; 34 bytes per edit. A page of another project
  (another window opened one) gets `titles: null` instead of that
  project's dots. With an edit not saved yet, or a save that failed, the
  page sends its project as before.
* **87, the script checks.** Every redraw of the Disc panel sent
  `POST /api/script_check` once for each script: ten scripts, ten requests
  per edit anywhere on the panel. The server's answer depends on the text
  alone, so the page keeps it by text (`SCRIPT_CHECKS`, the last 200) and
  asks only for a text it has not checked; a request that failed is not
  kept. Typing in a script still checks the new text after 300 ms.

`tests/test_app_297.py` counts the requests: three edits of the disc's
name and an Undo send no script check, a new script text sends one, the
transcode status after a save carries no project, and the server answers
`null` for a page of another project.

## 301. Audit issue #253, item 91: Quick disc

The audit's idea 91: a person with a recording gets a playable disc with
as few decisions as possible, from parts the app already has. Every part
was there (File > New project with a built-in preset, §218, or the dialog's
OK; uploads; a slot filled, §184; *Add as title*; Timeline > Add chapter
points at intervals / at scene changes; a title's *Chapter menu* box; Menu
> New menu from the *Classic* template; Build), so the change is one
dialog in the page that takes them one after another, with no new server
endpoint and no new project key.

* **The dialog** (File > Quick disc, *Quick disc…* in the New project
  dialog, or video files dropped on that dialog): the files (dropped or
  chosen; only the server's video kinds, `QD_VIDEO` kept equal to
  `MEDIA_EXT["video"]` by a test), DVD or Blu-ray, the standard and
  aspect (NTSC, 16:9), a preset (*Basic*), the chapters (every 5 minutes,
  or at scene changes) and *Burn a disc when it is built* (off). The choices
  are kept for the next time in the session.
* **The presets offered** are those of the format chosen with as many
  titles as there are files, so a preset's titles are filled one each in
  order and none is left empty (an empty slot fails the check) or overfull.
  *Basic* takes any number: a title of each file with its chapter menu, and
  a top menu from the *Classic* template made after them, so it has their
  buttons and their chapter menus'.
* **The chapters** are those of the two Timeline dialogs with their first
  settings (replacing; medium sensitivity, 10 s apart). The dialogs' and
  Quick disc's planning is one function (`chaptersWith`, `everyTimes`),
  so they cannot drift apart.
* **Build** is the Build panel's (`startBuild`: saved first, the project's
  authoring mode), with the output a disc image, or a disc when *Burn* was
  ticked (`S.buildKind`, as the panel's radio sets it), and the Build panel
  shown.
* With a project open, Quick disc asks for a new folder first (the New
  project folder box, which now takes what to do after it); the open project
  is left as it was. A step that fails stops the chain, says why, and keeps
  what was made, an ordinary project to go on with.
* The upload answers each list the media as they were when that upload
  ended, and can arrive out of order; Quick disc reads the list again once
  all are in (the files themselves are taken from the uploads' paths), so a
  title is never dropped for a stale list.

Test: `tests/test_quick_disc.py` (two recordings with *Basic* built to a
disc image; one with the Recital preset and scene changes from the File
menu with a project open; the drop on the welcome screen and the presets
offered; the video kinds).

## 305. Audit item 92: a DVD too full for one disc made into two

Item 92 of the audit (issue #253, an idea) asked for a DVD-5 that is too
full to be made into two discs. Before, oncemore said so and stopped: the
check (`encode.plan_bitrate`) raises `not_fit`, `not_fit_full` or
`estimate_too_big`, and warns `low_rate` / `low_rate_bigger` ("split the show
over two discs") when the picture gets less than about 4.5 Mbit/s. In the
app, Check project showed those errors as *0 problems* with an empty list:
the server sends `issues: []` with them, and the page took any list, even an
empty one, for a list of problems. It now shows the error's own message
(`err_estimate_too_big` and the others, already translated) when the list is
empty.

`oncemore/splitdisc.py` (`oncemore split-disc`, and *Split into two discs…*
in the check's dialog for a DVD that does not fit or has the low-rate
warning, `POST /api/split_disc`) writes two new projects beside the
project's folder, `<folder>-disc1` and `<folder>-disc2`, and never changes
the project; their paths are made relative to the new folders (the paths
the project check reads, found by recording `_Builder.file`), so the
recordings are not copied.

* **The cut.** Between two titles first, where the two halves are most even
  in length; then, only when none of those fits, at a chapter of one title,
  again the most even first. A title is cut at a chapter only when trimming
  can take it (§205: one recording, no clips, slideshow, angles, own audio
  tracks, copied sound or picture) and it has no buttons over its picture;
  the parts are the same title id with `out` / `in` at the chapter, so links
  stay valid, and chapter links are counted again on the second disc. Each
  candidate's halves are loaded and checked as Check project does
  (`build.inspect`, `prepare=False`); the first where both fit is taken. To
  know the titles' lengths of a project that does not fit, `inspect` takes a
  `capacity` (the split asks with `float("inf")`); left out, it plans as
  before.
* **The menus.** Every menu stays on both discs (a title's chapter menus go
  with it). A link to a title, chapter, playlist or chapter menu on the other
  disc (a menu button, a title's end action, buttons over a title, a menu's
  time-out, `return_to`, `remote_menu`, a chapter menu's back) goes to a
  notice menu added to that disc (`continued`, or `continued_2` … when taken):
  a centred line, *Continued on Disc 2* or *Continued from Disc 1*, and a
  Back button to the first-play menu (or the first menu; `stop` on a disc
  without menus). The app sends the texts in its language; the command
  line takes `--next-text`, `--prev-text`, `--back-text`. Such a button
  loses its `thumbnail`, `override`, `audio` and `subtitle` (a thumbnail
  needs a title link), and the thumbnail is said as a warning. A title cut
  at a chapter ends on the first disc's notice. End actions left out are
  written as they played, so the notice never becomes a title's default end;
  a disc without menus keeps starting with its first title.
* **Refused, writing nothing**, with a reason the app says in its language
  (`split_*` codes): a Blu-ray project, navigation scripts (they may jump to
  either disc), a title with no recording, no cut (one title that cannot be
  cut, or playlists holding titles of both ends), no cut that fits, a half
  that the project check does not accept (the first issue is named), a
  folder that is already there, and a project that fits with a good picture
  (`--even-if-fits` splits it anyway).

A project that is not split is built as before. Test:
`tests/test_split_disc.py` (the cut on small projects, the command with the
recordings said to be 30 minutes long, and the app's check offering the
split in Japanese).

## 309. Chapter-menu labels down to size 2

§228 set the floor of `auto_chapter_menu.label_size` at 6 because that was
the size the person asked for; nothing in the formats needs it. The floor
is 2 now (both schemas, the app's field). Built for real, labels of 2 to 5
draw and the disc builds; at 1 the letters draw no pixel at all and the
build stops with "label of button ... is empty" (`MenuBuilder.measure`), so
1 is refused by the schema before a build starts. The hint under the field
still says that under 12 is hard to read on a TV. Tests that pinned 6 (and
its neighbour 5) now pin 2 (and 1).

* Tests: `tests/test_label_size_309.py` (draws labels of 2 with ffmpeg;
  refuses 1), `tests/test_menus_1614.py`, `tests/test_chapter_grid.py`.

## 310. Text sizes, styles, the chapter menu's numbers, counts and ids, freed

Audit of the limits (ARBITRARY items 1–6, 11–19, 27, 38–41, 43–46, and the
app's mismatches with them). A limit stays only where the formats need it,
where things stop working, or for safety; everything else is free, with a
hint where a value is unwise. Each new extreme was built for real (a `--fast`
DVD and Blu-ray of `oncemore init`'s sample with all of them at once), and
where one broke, the limit is the last value that works:

* **Text sizes** (`text.size`, `button.size`, `menus[].font_size`,
  `theme.font_size`): 2 to 576 (8 to 200 before). At 1 no pixel draws
  (§309); 576 is the PAL frame's height, and a text that size draws (clipped
  at the frame's edge, as any text off it). The app's fields say that under
  12 is hard to read on a TV.
* **The chapter menu** (`nav_size`, `heading_size` from 2, 10 before;
  `label_size`, `nav_size`, `heading_size` and `margin` with no ceiling):
  §157's "pictures too small" error already refuses a layout that does not
  fit, and is now their only ceiling. `page_format` and a chapter's `name`
  (the project and the build request) take any length: what does not fit
  is cut with "...". The menu of names no longer refuses a name past 120
  characters. Measuring a long name took minutes (a 600-character name at
  size 2: over 60 s, the kerning looked up again for every pair of every
  cut); the font now keeps each pair's kerning, a name past 120 characters
  is first cut to the start and end a label can show, and its cut is
  found by halves. Names of 120 characters or fewer are fitted as before.
* **Text style**: `outline_width` 1 to 150 (10 before). ffmpeg's drawtext
  crashed (a segmentation fault) at about 430 pixels in our tests, at any
  size, and a Blu-ray draws the outline 2.25 times as wide: 150 is 338 there,
  which builds. `shadow_offset` 0 to 720 (1 to 20 before; 0 puts the shadow
  right under the letters, and the Blu-ray menu now keeps 0 as 0 instead of
  making it 1). `letter_spacing` -720 to 720 and a paragraph's
  `line_spacing` -576 to 576: beyond the frame either way nothing more can
  show. A text box's `width` / `height`, an image button's `width` and a
  thumbnail's `w` / `h` from 1 (8 before; the image box already draws at
  least 2 pixels). `highlight_width` (the theme's and a menu's) 1 to 576 (12
  before): §191's overlap error is the real limit.
* **Thumbnail offset** (`disc.thumbnail_offset`, the chapter menu's): no
  ceiling (120 before); the code takes it no later than half way through
  the chapter.
* **Animation**: `start` and `duration` up to 1800 s, the longest menu
  (600 and 60 before; key frames already went to 1800); `scale` from 0.0001
  (0.05 before), the step the drawing writes (four decimals). Key frames
  2 to 98, not 100: each key nests one `if()` in ffmpeg's expression, which
  stops at 99 levels, so 99 or 100 key frames passed the check and then
  failed the build. The app's key-frame list keeps the first 98 and says so.
* **Counts**: a menu's `shapes` and `images` (50 before), `disc.rom_files`
  (100) and a navigation script's length (4000 characters) have no limit;
  300 shapes built. A script is still limited by the DVD's 128 commands a
  program chain (vtskit says so at build).
* **Ids**: 1 to 100 characters (40 before), every id and action in the
  schema, the navigation scripts' parser, the app's renames and the server.
  Two ids and a suffix name a working file (`<menu>.<button>.label.wrapped.v1.2.txt`,
  27 characters of suffix), and a file system keeps a name under 255 bytes:
  100 leaves room. An id the names tool makes is made as before (38 at
  most), so a project gets the ids it got.
* **The app** takes what the project takes: the inspector's size, X, Y, box,
  line spacing, outline, shadow, letter spacing and thumbnail fields, the
  menu's font size, highlight width and button offset, the theme's, the
  chapter menu's numbers, the animation's fields and the Drop Shadow dialog
  (which allowed an outline of 20 against the schema's 10, saved and then
  refused) bring a value into the range and say so in the status bar
  (`clampSay`, *Size: 1000 is outside 2 to 576, so 576 is kept.*), never
  silently. The `maxlength` on a chapter's name and on the page number is
  gone. **The button offset** keeps the schema's 98, but the field and the
  schema now say the real rule the check applies: the last button's
  number on the fullest page is 99 at most, so the offset is 99 less those
  buttons, and the field brings a larger one to that and says so.

A project that sets none of these keys builds as before. Tests that pinned
the old limits now pin the new ones (`test_chapter_grid`, `test_names_fixed`,
`test_app_round5`, `test_app_audit_271`, `test_textstyle`, `test_theme`,
`test_menus_fixed`;
`test_thumbnail_offset` no longer refuses 120.5 s, there being no ceiling). Test: `tests/test_limits_310.py`.

## 314. The subtitles' look: any size that draws, any outline, margin and pitch

`disc.subtitle_style` kept its size to 12–80, its outline to 0–8, its margin
to 0–200 and its line pitch to 0.8–3.0 (§183); none of these was a format
rule. Each was tried with the subtitle renderer (`SubtitleRenderer`,
DejaVu Sans, NTSC):

* **`size` 2 to 576.** Size 2 and 4 draw (a 14 and 24 pixel wide picture);
  at 1 no pixel is drawn (§309), so 2 is the floor. A cue too tall or too
  wide is already drawn smaller until it fits (§197): size 576 came out at
  162. The ceiling is the PAL frame's height; the hint says that under about
  20 is hard to read on a TV.
* **`outline_width` 0 to 576.** An outline of 40 at size 30 draws (the
  letters filled in); the hint says so past about a third of the size.
* **`margin` under the frame's height.** At 479 on NTSC the lines are
  drawn at the top edge, smaller; at 480 or more nothing is drawn and the
  cue is lost. The schema takes 0 to 575 and the check refuses a margin of
  the frame's height or more (`subtitle_margin`), so a disc never loses its
  subtitles without a word.
* **`line_spacing` 0.01 or more.** 0.05 and 10 both place the lines (under 1
  they overlap); the last line keeps its place (§197). The schema validator
  has no exclusive minimum, so the floor is written 0.01.

The app's fields take these ranges, and say them in the hint under each;
a number typed outside is brought to the nearest end, which the hint
states (the size, margin and outline were stored as typed, so a size of
100 made the save fail). Test: `tests/test_limits_314.py`.

## 315. Picture quality 1 to 51, a burn at any speed

* **`disc.bluray.quality` and `disc.web.quality`** were 14–28 (§182 gave no
  reason). x264's CRF goes to 51; 0 is lossless, which x264 refuses with the
  High profile both builds ask for ("high profile doesn't support
  lossless", tried), so the range is 1 to 51. CRF 1 and 51 encode with the
  Blu-ray stream's settings (tried at 1080p). The hint says what happens
  under about 16 (much bigger for little to see) and over about 28 (blocks).
* **`disc.burn_speed`** was 1–16 (§200). A writer takes the speed it is
  given as a most and goes no faster than it can, and DVD writers go to
  24x, so any whole number from 1 is taken (`burn.check_speed`, the schema,
  the command line's `--speed`). The app's list adds 20 and 24, and shows a
  project's own speed when it is another number.

A project that sets none of these builds as before. Test:
`tests/test_limits_314.py`.

## 316. Sound, the app's own settings, and two mismatches

* **`audio.loudness`** was -31 to -10 LUFS; ffmpeg's `loudnorm` takes -70
  to -5 (`ffmpeg -h filter=loudnorm`), so that is the range. The app keeps
  its list (off, -23, -16) and has a field beside it for any other value.
* **`audio.gain_db`** was ±20 dB; it is ±144, the range of 24-bit sound:
  further down is silence, further up only the limiter (§208). ffmpeg's
  `volume` and the limiter work at ±300 (tried).
* **`audio.delay_ms`** was ±2000 ms; any whole number now. A delay of the
  title's length or more moves all of its sound out of it: the check warns
  (`sound_shifted_out`).
* **`audio_tracks[].stream`** was 0–31, but it is an index into the source
  file, not a disc stream; the check already refuses a stream the file does
  not have (`inspect`), so the schema has no ceiling.
* **The app's own settings.** Encoder threads (0–64) and the cache limit
  (to 100000 GB) are limits a person sets, not values a tool refuses:
  ffmpeg ran with 5000 threads. Both have no ceiling (a cache limit that
  is not a finite number is not one). Copies of a burn (1–999), the scene
  dialog's least gap (1–300 s), the names list's preroll (0–10 s; at most
  half the silence is taken anyway), edges (0–900 s) and jingle length
  (1–60 s) have no ceiling either; the command line, MCP and the server
  agree. The names list's heading size goes down to 2, the least a menu
  text takes in the schema once §310 lowered it (it was 16; 8 on this
  branch before the two were merged for 1.6.18); 48 stays, where the
  heading still ends above the first row (§180). The app's field, its
  hint, and the dialog's reading of a heading already on a page take the
  same 2 to 48.
* **Two mismatches.** The DVD video bitrate's list starts at 1 Mbit/s, as
  the project does (it offered 2 to 8). A build request's `label` had a
  most of 32 characters while a project takes a longer one, normalises it
  and warns (§168); the request now takes it the same way.

Test: `tests/test_limits_314.py`; `tests/test_media_basics.py` pinned a
delay brought to 2000, a delay of 2500 and burn speeds of 17 and 99
refused: they now pin a delay kept at 3000, a delay of 2500.5 (not a whole
number) and speeds of 0 and -1 refused. Other tests that pinned an old
ceiling now pin the value taken and the floor refused: encoder threads 65
and 99 (`test_job_control`), a cache limit of 10**6 GB (`test_robust_167`),
a least gap of 301 and 400 s and its message (`test_scenes`), an edge of 901 s, a
preroll of 11 s and a heading size of 1 (`test_names_fixed`), a loudness
of -50 (`test_misc_255`), and the bitrate list (`test_subs_fixed`).

## 317. Fades and lengths bounded by what they belong to; Blu-ray menus without 1800 s

Each of these had a ceiling of its own that no format sets; each is now
bounded by the length it belongs to, which the code already checked:

* a clip's **fade** (0.1–2 s): a clip too short for its fades already shares
  its length between them (`encode.clip_fades`), so 0.1 s or more;
* a still clip's **duration** (0.5 s to 1 hour): 0.5 s or more;
* a menu's **fade-in** and **fade-out** (at most 10 s, `fade_max`): the
  check already refuses a fade-in that ends less than 0.5 s before the end
  of the menu and a fade-out that starts before the loop point, so the 10
  s and its error code are gone;
* a link **transition** oncemore makes (0.2–10 s): 0.2 s or more; on a DVD
  it goes in the menus' file, so at most 1800 s there, as a menu;
* a slideshow's **transition** (0.1–5 s): every slide must already be
  longer; a slide's **duration** (to 600 s), the **held** seconds of one
  advanced by hand (to 5 s), the **music fade** (to 10 s; a quarter of the
  show stays the most, `music_graph`) and the number of **music files**
  (99; one concat, §183) have no ceiling;
* **pan & zoom**'s amount (0.02–0.30): 0.001 (the zoom is written to three
  places) to 9, since ffmpeg's `zoompan` stops at 10 times (zoom 10 and 20
  gave the same picture, tried);
* **`adjust.contrast`** (0–3): ffmpeg's `eq` takes -1000 to 1000 (its
  documentation; under 0 a negative). The app's slider is a number field
  now (a slider could not hold the range, and moved a value outside it
  silently), and the server's preview takes the same range.

**Menus on a Blu-ray.** §181 kept every menu to 1800 s because a DVD puts
them all in one file under 1 GiB; a Blu-ray has no such file. The schema
has no ceiling for `menus[].duration`, `theme.menu_duration` and
`auto_chapter_menu.duration`; a DVD build (and `validate` for a DVD)
refuses a menu over 1800 s (`dvd_menu_too_long`), and a length taken from
the music or the video is cut at 1800 s on a DVD only
(`menu_seconds(..., longest)`; the Blu-ray and web menus pass none). The
app's fields keep 1800 for a DVD project. A project that sets none of
these keys builds as 1.6.17 did. Test: `tests/test_limits_314.py`. Tests
that pinned the old ceilings now pin the values taken (a fade-in of 12 s
and 15 s, a fade-out of 10.5 s and 50 s, a menu over 1800 s in the
project, a clip fade of 3 s and 5 s, 100 songs, a slide of 900 s, a music
fade of 10.5 s, 5.5 held seconds, a contrast of 5) and keep refusing what is
outside the real range.

## 318. Help > What do you want to do?

Issue #205 (after #201 and #204): settings that exist were not found
(the thumbnail offset, a title's chapter menu), and a link added for each
one does not keep up as settings grow. **Help > What do you want to do?**
(Shift+F1; the Mac app's Help menu has it too, from the same menu list)
lists tasks by what the person wants to do, in five groups (getting
started, chapters, menus, sound and subtitles, check and write out), with
a search field. Pressing one goes where it is done, the way the chapter
menu's button at the top of a title's Properties already did (§199):

* a dialog opened: the command of the menu bar that opens it, run as the
  menu runs it (greyed there, it says why here instead);
* a setting shown: what it belongs to chosen first (the title open, else
  the last one opened, else the first that fits; a title made from one
  recording for the names dialog; a menu's button for its link; the
  generated chapter menu), then the setting scrolled into view, focused
  and lit for 2.4 s (`.guide-flash`, lit again if its panel is drawn anew
  meanwhile, as the Build panel is when the writers are listed);
* a dialog with a part of it chosen: the names dialog with *where a jingle
  plays* chosen, or with *The menu's look* open.

Each says where it lands in the app's own words, never written twice: the
menu path of its command (from `MENUBAR`) and the labels of the fields it
goes through (`where`, I18N keys), so a renamed label renames the help.

The *Writing out the disc* tab is a chart, as the owner asked: what to make
(DVD, Blu-ray, the web version, MP4, AVCHD, an .iso already made), then
how (a disc image, a folder, a disc burned now, several copies; one MP4 a
title or the whole show; one disc or several), then where the app takes
you: the Build panel with the format and the output already chosen
(`buildAs`, `S.mp4Joined`), or File > Burn disc image… with *Burn the next
copy by itself* ticked for several copies and not for one. Several copies
of a project are two steps, numbered: build the image, then burn it. AVCHD
is made in the Terminal only, so its end opens the help's new AVCHD part.
The chart is a grid of buttons (a column for each step, a box across the
rows of what follows it) with its arrows drawn over it in SVG from where
the boxes are, so it holds in both languages and both themes (tokens
only); a box chosen keeps its way and what follows it and dims the rest.

The entries are one table (`GUIDE`, `GUIDE_CHART`) next to the help code
rather than declared beside each part of the app: the parts are drawn as
HTML strings in many places that other changes edit at the same time, and
one table is read and checked in one place. What keeps it from going stale
is the test: every entry is run in the app and must land (its command run,
its setting or dialog part found, shown in view and lit), and every
command, label and help section it names must exist.

* Tests: `tests/test_guide_318.py` (the table; every entry run in the app;
  the places of #201, #204 and #205 in Japanese; the chart's arrows,
  branches and ends; Japanese and both themes).

## 322. The way to a setting, and why a button is grey

Issues #201, #204, #215, #219 and #230 (the 2026-12-17 usability audit):
settings that exist but were not found, and buttons greyed without a word.
Nothing a project stores changes.

* **#201, the thumbnail offset.** `disc.thumbnail_offset` is set in Disc
  and overridden in a title's chapter menu. The title's field now has
  *Disc setting…*, which opens the disc's Properties scrolled to *Thumbnail
  offset (s)*, flashed and focused (`gotoDiscField`), and the names dialog
  says how far into each chapter the thumbnails are taken and has the same
  button. Already there: the field's placeholder is the disc's value and
  its hint names the disc setting.
* **#204, chapters a page.** The chapter menu's settings already show under
  *Generate a chapter menu with thumbnails*, greyed until it is ticked
  (§227); *Chapters a page* is now their first field, right under the box,
  instead of after the motion background and five text fields.
* **#215.** *+ Angle* greyed because the project has no other video, or
  the title's source is not a single video, now says so under it (the BD
  and the 8-angle limit were said already, §251, §254); *+ Track* greyed on
  a title made of clips says that each clip plays with its own sound (the
  check refuses `audio_tracks` there).
* **#219.** *Fast encoding* and *Encode everything again* were already
  labelled with what they do; a hint under them now says when to use each
  and that both are for the session (they are off again at the next start).
  They stay out of the preferences on purpose: a fast build kept by itself
  would lower the quality of every later disc without a word.
* **#230.** The ◉ in the Menus panel's *First play* column has the tooltip
  *Played when the disc starts*.

Test: `tests/test_app_322.py`.

## 323. The names dialog: a Find result dropped says so; "No attack" shown greyed

Issues #216 and #231. Any change in the names dialog after Find drops what
Find showed (§155), and the preview went blank without a word; it now says
the scene dialog's *The settings changed: press Find again.* (§279), when
Find had answered or was still reading. A change before any Find still
leaves the preview empty. The *No attack* marks were hidden for the silence
way and before any name was typed, so the field was not there to be found;
they are now always shown, greyed (their checkboxes disabled) with *Can be
marked when acts start where a jingle plays, once the names are typed.*
What is sent to the server is unchanged: the marks are still sent only for
the jingle ways. Test: `tests/test_app_322.py`.

## 324. The drive's device field only for Other…

Issue #220. The Build panel's and the Burn disc image dialog's drive field
always showed the free-text device field next to the list, whose
placeholder `/dev/sr0` meant nothing to most people. It is now hidden
while a listed drive (or *First drive*) is chosen and shown for *Other…*,
for a device that is not in the list, and while the list is empty or still
being read (then typing is the only way). The device sent with a build or a
burn is unchanged. `tests/test_app_167.py` typed into the field with a
listed drive chosen; it now chooses *Other…* first and checks that the
field was hidden before. Test: `tests/test_app_322.py`.

## 325. Theme colours: a picker, and a wrong value said

Issue #228. The disc theme's four colours were typed by hand (`#RRGGBB` or
`#RRGGBBAA`), and a value typed wrong was dropped, so the colour went back
to the default without a word. Each now has a colour picker next to the
typed value (choosing a colour keeps the opacity typed in the last two
digits), and a value that is not a colour is said under the field (*Type a
colour as #RRGGBB …, This one is not saved.*) and never reaches the
project: the field's own change handler does not see it. The stored form
and the clean-up of a valid value are unchanged. Test:
`tests/test_app_322.py`.

## 326. Join files: how to choose, and the order changed in the dialog

Issue #226. *Timeline > Join files into one title* is greyed until two or
more videos are chosen, and only the dialog's hint said how; the greyed
command now says it (`why_join`, as the other commands' reasons, §174).
The dialog listed the order (the order clicked) with no way to change it;
each file after the first now has ▲, which moves it up and asks the server
again for that order (its notes are about the first file's size and rate),
keeping the name typed. Test: `tests/test_app_322.py`.

## 327. The issues in the status bar are a button; Replace for each missing file

Issue #229. *⚠ n issue(s)* was a red word that opened the issues when
clicked; it is now a button, *Show n issue(s)*. The issues dialog had one
*Replace asset…* button for the first missing file only; it now has one
*Replace <file>…* button for each missing file, each opening Replace asset
with that file chosen. *✓ No issues* stays a word. Test:
`tests/test_app_322.py`.

## 328. One word for one thing

Issues #217, #218, #221, #222, #223 and #224: the same thing named several
ways, or named in the encoder's words. App strings only (English and
Japanese, the manuals, the READMEs); keys, error codes, the server's and
the command line's English messages are unchanged.

* **#221, when it ends.** A title's, a playlist's and a menu's setting were
  *When it ends* / *After the last item* / *After the last time*, a button's
  *Then (override)*, the check's field name *end action* (ja 「再生終了後」
  「最後まで再生したら」「最後の再生のあと」「終了後（上書き）」「終了時の動作」).
  All are now *When it ends* / 「再生終了後」 (the button's *When it ends
  (override)* / 「再生終了後（上書き）」), in the field name of an error, the
  flowchart's and Preview's log too.
* **#222, states and highlight.** The states are *Selected* / *Activated*
  (「選択中」／「決定時」) everywhere: the title buttons' colours said
  *Selected* / *Pressed* (「選択時」), the names dialog's *Highlight* /
  *Pressed*, the theme's and colour set's *Highlight* / *Activated*. The
  colours are now *Selected colour* / *Activated colour* (*Normal colour*
  in the colour set); *Highlight* names the shape only.
* **#223, menu length.** *Still menu length (s)* (Disc theme), *Loop length
  (s)* (a menu; ja 「ループ長」) and *Menu length (s)* (a title's chapter
  menu) are all *Menu length (s)* / 「メニューの長さ（秒）」, and each says
  what an empty one takes: a menu's own, else its music or video, else
  (a still menu) the disc theme's, else 5 s.
* **#224, previews.** *Preview* (⇧Space) is *Try the disc (Project
  Preview)*; *Exact preview* (ja 「正確なプレビュー」, which made the others
  sound inexact) is *Show as on the disc* (View > *Show the menu as on the
  disc*); a slideshow's *Render & play* is *Render the slideshow & play*.
  The test that looked for *Exact preview* in the Help reference now looks
  for the new name.
* **#218.** The Project panel's column *Transcode* with *Transcoded* /
  *Untranscoded* (ja 「未トランスコード」, which read as a problem) is
  *Encoding* with *Encoded* / *At build* / *Used as it is* (「変換」「変換済み」
  「ビルド時に変換」「変換しない」). The copied-sound message names the
  option (*AC-3 copied unchanged*) instead of "passthrough". Already plain
  before this: loudness, dither, scan and the highlights' view.
* **#217.** The quality fields keep CRF (lower is better), as the schema
  and the encoders do; the label now says so: *Quality (CRF; lower is
  better)* / 「画質（CRF。小さいほど高画質）」, and the scene dialog's
  *Threshold (lower finds more)*. A scale turned round in the app only
  would show a number that is not the one in the project file, the
  command line and the encoder's log, so it was not done.

`tests/test_app_167.py`'s glossary now says to use 「再生終了後」 for
「再生後の動作」. Test: `tests/test_app_322.py` (the words in both
languages, and that none of the old ones is left).

## 330. What a change takes with it is said before it is made

Issues #208, #209, #210 and #211. The app's Undo covers every change to the
project, so a question is asked only where the change is wide and easy to
miss, and named in that question; a file the app writes at once, which
Undo cannot bring back, is asked about first.

* **#208, the subtitle editor.** A cue time that was not a time (or ended
  before it started) was said in an alert and the editor was drawn again
  from the file, so what was typed was gone. The field now keeps what was
  typed, the reason (*Subtitle n: its start and end must be times …*) is
  under it until it is typed in again, and the file is not written. ✕ on a
  cue writes the file at once, outside Undo: it now asks first, naming the
  cue. *Convert to .srt to edit* was made undoable in §259 and is left.
* **#209, Delete and Clear chapter points.** Deleting a title, menu or
  playlist rewrote what pointed at it to Stop and dropped playlists left
  empty, with only *Delete “x”?* asked. The change is now worked out first
  on a copy of the project (`linkEffects`, the same rewrite as `dropRefs`
  by construction) and the question lists the buttons, end actions, the
  disc's start and title key that will stop, and the playlists removed.
  *Clear chapter points* lists the links to its chapters that will play
  the title from its start. Nothing is listed when nothing else changes.
* **#210, a slideshow advanced by hand** drops its music, transitions,
  pictures' seconds and pan and zoom. Ticking it now asks, naming those it
  has; declined, the box is left unticked. Undo brings them back as before.
* **#211, the new-project dialog's primary button** read *OK* and made an
  empty project whatever template was chosen. It reads *Create empty
  project* now (the string was in the dictionary, unused), with a tooltip
  pointing to *Create from template*.

* Tests: `tests/test_confirms_330.py`; `tests/test_gui.py`'s slideshow and
  subtitle editor test now answers the two questions yes.

## 331. Guards that did nothing say why; deletes say the way back

Issues #213 and #214. A short note in the status bar (where a paste's
report goes, `sayNote`, ten seconds) says why a key or button did nothing,
instead of an alert for something done in passing:

* the menu's last button, with Delete, the stage's Delete key, the
  Properties' Delete or the Layers panel's ✕: *A menu keeps at least one
  button …*. The Layers ✕ deleted the last button outright, which every
  other path refused (the real bug in #213); it now refuses it too;
* ◆ Add chapter with a chapter point within half a second;
* the Delete key with a title, menu or playlist chosen (§174 kept it from
  deleting those): it says to use Edit > Delete, the trash button or the
  right-click menu;
* New project / Save As with no name: said in the dialog (*Type a name
  first.*).

Delete Page and the Layers ✕ stay without a question, as the other deletes
of objects (Undo brings them back), and now say what went and that Undo
brings it back (*Deleted page 2 and the 3 object(s) on it …*).

## 332. A value a field refuses is said under it

Issue #212. A title's or menu's ID, a navigation script's ID, a title
button's ID, the chapter menu's page-number format and the disc's label
went back to what they were with no word, and Rename turned characters an
ID cannot have into `_` and said *That id is empty or already used* for an
empty one. One check (`idProblem`) now says which it is: empty, a
character it cannot have or more than 100 (§310; with the ID it could be,
the old `_` form), or used. The field shows the value kept and the reason under it
(`refuseField`) until it is typed in again; Rename says it in the dialog
and changes nothing. The disc's label, emptied, is kept and said. A title
button's ID that is already another button's is refused (it was taken).

## 333. A menu that holds its picture greys its loop point and fade-out

Issue #225. *Hold the picture* refuses a loop point, a fade-out and buttons
at the loop point (`still_moving`), found only at Check. While it is ticked
the two fields are greyed, with the reason as their tooltip; one that
still holds a value stays open to be cleared, and the clash is said under
the box in the words of the check (`err_still_moving`). The project is not
changed by ticking it.

## 334. A job the server stops answering about is not called failed

Issue #227. After `JOB_MISSES` (30) polls in a row that did not reach the
server, a build, a transcode and a burn were ended as failed, though the
job may still run (a sleep, a network drop). §259 made one miss be asked
again; now the misses past 30 say *The app's server is not answering. The
job may still be running …* (the Build panel, the Burn dialog's lane, the
status bar for a transcode) and keep asking every 5 s (`JOB_LOST_POLL`);
when the server answers, the job goes on being shown as it is, and
reopening the page picks it up again (`resumeJob`). A job the server says
it does not know (404) still ends at once.

## 335. Several files, or every unused one, removed with one question

Issue #243. Delete, the trash button and the right-click menu's *Remove
from project* take every file chosen (Cmd / Ctrl-click) with one question
listing them; files still used are left and named in it (one file alone in
use is refused as before, §174). File > *Remove unused files…* takes every
listed file nothing in the project uses (`assetRefs`), with the same
question; it is greyed when there is none. Each goes through
`POST /api/media_remove` as before, to `removed/`.

* Tests (§330–§335): `tests/test_confirms_330.py`, each failing without
  its change.

## 338. Defaults for what was set item by item, and bulk actions (issues #232–#252)

The usability audit of 2026-12-17 listed settings that exist per item with
no default or bulk action, or the reverse. Each follows the pattern oncemore
already had (the disc's thumbnail offset with a title's own; the theme with
a menu's own): a key a project leaves out changes nothing, so a project that
sets none of the new keys builds as 1.6.17 did. Rendered-file cache keys that
hash whole dataclasses (a Blu-ray title's subtitles, a slideshow's code)
change once with the new fields; the output does not.

* **#240, the disc's sound.** `disc.audio {codec, loudness}` fills a title's
  `audio` where it says nothing (`Project.title_audio`). Copied sound
  (passthrough, DTS) takes neither; LPCM is not given to a 5.1 title or one
  with an AC-3 bitrate of its own (it would refuse or warn); a title's
  `loudness: null` stays as recorded. DTS is not a disc default (clips refuse
  it). The app's Disc settings have the two fields; a title's codec and
  loudness offer *The disc's (…)*. The encode presets (§255) still copy the
  whole set to all titles.
* **#235, chapter menus.** `disc.chapter_menu` (an `auto_chapter_menu`
  object) is merged under each title's. `id`, `title`, `back`, `return_to`
  and `thumbnail_offset` name or place one title's menu and are refused
  there (the disc already has `thumbnail_offset`). *Use for every title*
  moves a title's look to the disc; empty fields show the disc's values.
* **#244, highlight style.** `theme.highlight_style` and a menu's
  `highlight_style` (`underline`, `shape`, `frame`) for buttons that give
  none; a picture button never takes `underline`. With one set, the button's
  choice keeps any kind it is given, and *The menu's (…)* is no key.
* **#234, a subtitle track's look.** `subtitles[].style {size, margin,
  outline_width, line_spacing, align}` over `disc.subtitle_style`, used by
  the DVD and Blu-ray renderers and the fit warnings (`build.track_style`).
  Not its font (each font must be checked against the cues and linked per
  track) nor its outline colour (the DVD palette counts one): left for later.
* **#247, a slide's pan and zoom.** `slides[].pan_zoom`: false, true or
  `{amount, direction}`, what it leaves out the slideshow's; in the slide
  card as *Zoom: the slideshow's / on / in / out / none*.
* **#252, a title's web quality.** `titles[].web_quality` (CRF 14–28) for
  the web version and an MP4, in Transcode settings. An MP4 of titles of
  different frame sizes is joined by encoding once more, at the disc's.
* **#236, #237, #238, #245, #249, #250, #251, bulk actions in the app.**
  *To all* by a clip's join and by a picture clip's or slide's seconds;
  *Add each as a title* for several videos; *Apply to all titles* / *menus*
  under the remote keys; *Export all* subtitles; *Show all* and *Hide others*
  in the Layers panel (the page shown; hidden is "not on the disc", so hiding
  others leaves them off the disc until shown); View > Show chapter names is
  one switch for every title (a title's own entry, if a page has one, still
  wins).
* **#242.** Add audio track lists the source's sound streams from the probe
  (number, codec, channels; the probe has no language) beside the stream
  number, which stays for a stream the probe does not list, and marks those
  already a track; *Add all* adds the rest within the track limit.
* **#232.** With several objects selected, size, colour and font for the
  texts and text buttons among them (mixed values shown as such).
* **#233, generated chapter menus, stays open.** Turning them into ordinary
  menus needs a writer from the expanded `Menu` (thumbnails, masks, page
  buttons, label frames, the heading) back to project JSON, which oncemore
  does not have; more than a day's work. Their look can now be set once for
  all titles (#235).
* **Merged with §310–§317 for 1.6.18.** The new keys were written against
  the older limits; they take the freed ones: `disc.audio.loudness` -70 to
  -5 LUFS as a title's (§316), a title's `web_quality` 1 to 51 as
  `disc.web.quality` (§315), a subtitle track's `style` what
  `disc.subtitle_style` takes (size 2 to 576, outline to 576, margin to
  575, line spacing from 0.01; §314), and a slide's own pan & zoom amount
  0.001 to 9 (§317). A track's own margin of the frame's height or more is
  refused as the disc's is (`subtitle_margin`). The app's fields follow
  (the track's size and margin, the title's web quality, the size of
  several objects at once, which takes 2 to 576 as one text's does, §310),
  and the still clip's and slide's seconds and a clip's fade have no
  ceiling in their fields (§317). `test_defaults_338` pinned a disc
  loudness of -5 and a web quality of 30 refused; it now pins -5, -70, 1,
  30 and 51 taken and -4, -71, 0 and 52 refused.

Tests: `tests/test_defaults_338.py`, `tests/test_app_338.py`.

## 350. Flowchart boxes moved by hand, kept in the project

Issue #248: the Flowchart placed every box from the graph's columns and
rows, and a drag on a box always made a link (`startWhip`), so a large
project whose lines crossed could not be tidied. Now Alt-drag (⌥ on a Mac)
moves a box. A plain drag stays the link: it is how the pick whip works in
the Project panel, the menu editor and the Flowchart alike, and a menu's
button rows under its box are themselves drag handles, so a body that moved
and a handle that linked would split one box into two gestures that look
the same. Alt is not taken on a Flowchart box by anything else
(`secondaryClick` is the right button, or Control-click on a Mac). An Alt-click without
moving still opens the item.

* **Kept**: the optional top-level `flowchart.positions`, `{node id: [x,
  y]}` in whole pixels from the chart's top left (both schemas; ids `fp`,
  `title_key`, `playall`, `stop`, `lastmenu`, `menu:`, `title:`,
  `playlist:<id>`). A box named there is drawn there; every other box is
  placed as before, and the chart grows to hold the boxes moved. A project
  without the key draws exactly as 1.6.17 did; nothing the build, the check
  or the simulator reads depends on it.
* **Undo**: the move is one `commit` on release, so it is one step of
  Edit > Undo. A drag the system cancels (`pointercancel`) puts the box back
  and keeps nothing. On release, places of menus, titles and playlists that
  are no longer in the chart are dropped, so deleted items leave none.
* **Renames**: `renameRefs` moves the place of the renamed menu, title or
  playlist to its new id, and, for a title whose chapter menu takes its name
  (`chapters_<title>`, no `id` of its own), those menus' places too.
* **Reset layout**, above the chart (off while nothing was moved), removes
  the key: one step of Undo as well.
* The chart keeps its scroll when it is drawn again after an edit, so a box
  moved down the chart is still in view after the release.

* Tests: `tests/test_flow_layout_350.py` (the schemas; Alt-drag moves and
  keeps, no link changes, Undo, a renamed title and its chapter menu keep
  their places, Reset layout; a plain drag still links).

## 354. Long names are measured once

Finding 1 of the ordinary-input audit (issue #253): a 100-character
Japanese title name and three chapter names of 115 characters took 69 s to
validate, a recital of 99 chapters of 30 characters 216 s, and the app,
which builds the project for every state it fetches, hung for minutes.
Three things multiplied: `Font.glyph` read the cmap's groups one by one
(15,286 in Noto Sans CJK, about 4 ms a character) with nothing kept;
`_fit` cut a character at a time and measured the whole string again each
time; and `_cut_middle` did the same for each start it tried.

* `Font` keeps each character's glyph, each glyph's advance and each pair's
  kerning once looked up, and finds a code point among a format-12 cmap's
  groups by halving (they are sorted, as the OpenType specification says).
  Checked against the old scan for every code point below U+3000 and 40,000
  above, in Noto Sans CJK Bold and DejaVu Sans Bold: the same glyphs.
* `Font.cut_widths(text, size, tail)` gives the width of `text[:k] + tail`
  for every k in one pass, each the same sum in the same order as
  `offsets()` makes it, so `_fit` (silencechapters) and the one-line
  `_cut_middle` (project) take the longest cut that fits from that list and
  give the labels cutting one character at a time gave, to the bit.
* The 69 s and 216 s cases now validate in under a second; the menus of
  seven projects of long Latin and Japanese names (labels cut at the end
  and in the middle) are identical to 1.6.17's.

Test: `tests/test_names_354.py` counts the glyph lookups and the cmap groups
read against the characters of the names (before: about 100 lookups and
7,000 groups a character), and compares `_fit` and `_cut_middle` with the
old loops over many texts, sizes, widths and both fonts.

## 355. Names are one line, without spaces at their ends

Findings 2 and 11 of the audit: a line break in a title's name was drawn on
two lines, the second over the chapter menu's first row of pictures, a
chapter's label wrapped, a tab was a space, and `"   padded   "` was drawn
indented, its highlight box no longer round the letters. A title's and a
chapter's name, a playlist's name, a button's label and a chapter menu's own
`title` (its heading) are drawn as one line, so `project.one_line` makes
them one: each line break (`\r\n`, `\n`, `\r` and the Unicode line and
paragraph separators) and tab is a space, and the spaces at the ends are
left out, when the project is read. A menu's `texts` are left alone: they are
paragraphs (README "Paragraphs", `align`), meant to have several lines. A
name without these characters is as before.

## 356. A chapter named with spaces only has no name

Finding 3 of the audit: a chapter named `"   "` stopped the build with
"menu 'chapters': label of button 'ch1' is empty", a button the person never
made, and the MP4's chapter was titled with spaces. Read through
`one_line` (§355), the name is empty and taken as none: the label is
`label_format`'s ("Chapter 1") and the MP4's chapter title the default.

## 357. "..." on the side a right-to-left name is cut

Finding 12 of the audit: an Arabic chapter name cut to its label came out
as "مرحبا با..." with the "..." next to its first word. Observed with this
ffmpeg's drawtext (libfribidi): a line is laid out left to right, the
Hebrew or Arabic in it right to left, so "..." written after such a text
shows on its right, where the text starts; written before it, on its left,
where it was cut. A right-to-left mark (U+200F) before the "..." changed
nothing. So a label whose first strong letter is right to left
(`silencechapters.right_to_left`) is cut as "..." and its start
(`ellipsized`), in `_fit` and in labels of two lines; a text that starts
left to right is cut as before. A cut in the middle ("head...tail") is left
as it is: between two right-to-left words the "..." is taken into their run
and shows between them (observed: "אבג...דהו" is drawn with the dots
where "אבג דהו" has its space).

## 358. The format's limits follow the format built (extremes audit 4, 5)

The audit of ordinary edge cases found that `validate --format bluray` (and
`build --format bluray`) refused a DVD project's 9 sound tracks: the project
check took the limit from `disc.format` while the project was read, before
the command's format applied. `build_project` and `load_project` now take
`fmt`, the format the project is built as (the command's `--format`, the
queue's, the app's Build format through `start_job`); the DVD, Blu-ray and
AVCHD limits are checked against it, and the web version and an MP4 as the
project's own disc. The message names the format ("a DVD title has at most
8 (a Blu-ray 32)").

A Blu-ray was also held to 99 titles and 99 chapters a title by the schema,
although the vendored bdmvkit allows 999 of each (`plan.MAX_TITLES`,
`MAX_CHAPTERS`: what players are known to accept; it writes the counts as
16-bit fields). The schema allows 999 (both copies); the project check holds
a DVD and an AVCHD card to 99 (`too_many_titles`, `too_many_chapters`, "a
DVD title has at most 99 (a Blu-ray 999)"), counting the chapters as written,
so 99 written with the 0 added are part of chapter 99 as before (build.py).
`input_limits` gives the app's Add buttons 99 on a DVD and 999 on a Blu-ray.
Built for real: a Blu-ray of one title with 150 chapters reads back with
150 chapter marks in libbluray, and one of 100 titles lists 100 titles and
plays title 100 from first play. The names list (`chapters --names`) keeps
its 99 (`silencechapters.MAX_NAMES`): its pages are DVD menus.

* Test: `tests/test_ordinary_358.py` (`TestLimitsFollowTheFormat`,
  `TestBluRayBeyond99`).

## 359. A letter the menu font lacks is said where it is (audit 6)

"no installed font can draw: 🎂" named no place, and told the person to
install a font, which does not help with an emoji. The disc's menu font is
now found through `menu.disc_font`: when none draws a character, the error
names each text it is in, as the project's field where a chapter menu draws
it (`titles[0].name (the heading of its chapter menu)`, `titles[0].chapters:
the name of chapter 2`, `auto_chapter_menu.label_format`) and as the menu
and its text or button otherwise. When every such character is an emoji
(or a part of one), the error is `menu_emoji`: "the menu font cannot draw
emoji ... in ...", with the hint to take them out.

* Test: `tests/test_ordinary_358.py` (`TestMissingLettersSaidWhere`).

## 360. The web version's title and summary (audit 9)

The web version's page showed the volume label ("DVD_VIDEO" for a Japanese
one) as the browser tab's title, and `index.html` said "Disc". The page's
title is now the label as written (`Disc.written`, its spaces made one;
`web.disc_title`), in `index.html` and as `DISC.name`, which the player
sets. `validate --format web` printed a bitrate of 40 Mbit/s, a size "of"
itself and no free space: the web version has no disc and is encoded at a
constant quality. Its summary gives the picture and sound settings instead;
`--json` is unchanged.

* Test: `tests/test_ordinary_358.py` (`TestWebVersion`).

## 361. The disc label keeps its letters (audit 10)

`normalize_label` dropped an accented letter ("Café" gave `CAF`, and "Café
Amélie" written with combining accents `CAFE_AME_LIE_E`). It now takes the
plain letters first (NFKD, combining marks dropped, and Æ Ø Œ Ł Đ ı as their
plain letters). `disc_name` gave up the whole name for one emoji ("発表会 🎂"
showed as `DVD_VIDEO`); it now leaves out what a name cannot hold (past
U+FFFF, with the joiner and variation selector an emoji leaves) and keeps
the rest, with a warning naming what was left out. `test_disc_name` pinned
the old None for such a name, and `test_usability_166` the image name
"2026" for "発表会 💃 2026"; they now expect "発表会" and "発表会 2026".

* Test: `tests/test_ordinary_358.py` (`TestDiscLabel`), `tests/test_disc_name.py`.

## 362. A read-only output folder (audit 13)

A build into a folder that may not be written in stopped before encoding,
but with exit code 4 ("an external tool failed") and the name of
oncemore's hidden work folder (`.x.oncemore-build`, `.web.part`). It is
oncemore's own write, so `tools.os_failure` now gives an `OncemoreError`
(exit 1); when the path is not there and the nearest folder above it may not
be written in, the error names that folder: "cannot write in …: the folder
is read-only" (`folder_read_only`). Tried with the permissions applied
(`setpriv` dropping the override capabilities) for `build`, `iso`, the web
version, the Blu-ray and `export-mp4 --joined`.

* Test: `tests/test_ordinary_358.py` (`TestReadOnlyFolder`).

## 363. Smaller items and notes on odd sources (audit 14, suggestions)

* A chapter `{"at": 0}` was told "expected number, got object; or expected
  string, got object". `schemalite` now reports, of an `anyOf`, a branch the
  value's type matches before those that only say its type is wrong:
  "missing required property 'time'" and "at: unknown property".
* `export-mp4 --joined -o out/joined` wrote a file with no extension; a path
  without one gets `.mp4`.
* Warned, never refused (`build.source_notes`, with codes for the app): a
  title shorter than a second (`title_very_short`: a source of one frame made
  a 0.03 s title); sound with no picture and no `picture` (`sound_only_black`);
  surround sound mixed to stereo because `audio.channels` was not written
  (`surround_to_stereo`; 5.1 stays a choice, §23, and writing 2 or 6 quiets it).

* Test: `tests/test_ordinary_358.py` (`TestSmallerItems`, `TestSourceNotes`).

## 364. The status bar says the menu warnings of validate

Audit (ordinary inputs, item 7): a 300-character menu text and button label
drawn past the picture's edge made `validate` and `build` warn ("menu
'main': text 1 (...) is drawn partly off the picture (720 x 480)"), but the
app's status bar said *✓ No issues*. Reproduced: `/api/state`'s check runs
the schema, references and flowchart, not `build.menu_checks` (build.py),
which draws each text with ffmpeg to find its ink; the app showed none of
the check's warnings either, only its issues.

* `POST /api/menu_check` runs `build.menu_checks` on the project saved,
  with the font `inspect` chooses for the menus' text, and answers its
  issues (buttons that overlap), warnings (off the picture, outside the
  title-safe area) and the revision it read. It is the same function and
  the same words as `validate`; the answer is kept for the same menus,
  disc, font and button pictures (their times), so an edit elsewhere costs
  nothing. It is a request of its own, not part of `/api/state`'s check,
  because it starts ffmpeg per text (seconds for a sample menu on a loaded
  machine) and the state is read after every save.
* The page asks for it half a second after the state or a save comes, when
  the project has menus (its own or generated), and takes the answer only
  for the revision it shows. The status bar adds *⚠ n warning(s)* (the
  check's warnings and these), which lists them; the overlaps join the
  issues. What it said last stays until the next answer, so it does not
  flicker while a menu is dragged.
* One difference is left: `validate` picks the font with the subtitles'
  cues as well when they have no font of their own; the status bar picks
  it for the menus' text alone. Both find the same font unless a cue has a
  character the menus' font lacks.
* Tests: `tests/test_live_checks_178.py` (`/api/menu_check` gives the
  warning `/api/validate` gives; the status bar lists it).

## 365. Long title names cut in the next-step hint and under the Monitor

Audit (ordinary inputs, item 8): with a 300-character title name the
next-step hint ("Next: chapters for "..."") quoted it whole. Measured with
Playwright before the change (a project of two titles and a menu): the
hint was 113 px (7 lines) at 1024 x 700 and 81 px at 1400 x 900 for the
name in English, 210 px (13 lines) and 146 px in Japanese, and with the
Japanese name at 1024 x 700 the project list was squeezed to 15 px, no row
of it in sight. The title name above the chapters under the Monitor wrapped
to 97 px (English) and 178 px (Japanese) and was cut mid-line by the panel.

* The hint quotes the name cut to 40 characters (by code point, so a
  Japanese name is not split in a surrogate pair) and "…"; its title holds
  the whole sentence. The generated chapter menu's note quotes it the same
  way. After: the hint is 32 px (English) or 49 px (Japanese) at
  1024 x 700 and 32 px at 1400 x 900, and the project list keeps all its
  rows in sight at both sizes.
* The Monitor's name line is one line: the name and the source each cut
  with "…" by CSS, each with its whole text as its title (16 px, one line).
* The Timelines panel's *Chapters of ...* heading is one line with "…" and
  its whole text as its title.
* Tests: `tests/test_live_checks_178.py` (300-character English and
  Japanese names, 1024 x 700 and 1400 x 900: hint at most 3.5 lines with the
  name in its title, every project row in sight, the Monitor's name one
  line).

## 366. The Burn disc image dialog closed before its folder list comes

Found while testing §318: File > *Burn disc image…* asks the server for
the folders of `output` (and, when that is not there, of the project's
folder) and wrote the answer into the dialog. Closed before the answer
came (Esc, ✕, or another dialog opened over it), the answer wrote into
nothing and the page threw *Cannot set properties of null (setting
'textContent')*; with another dialog open, its error line could be
overwritten. `burnImageBox` now keeps its own folder list and, when an
answer (the folder list's or a chosen image's) comes after the list has
left the page, does nothing. Left open, the dialog fills as before. Nothing
the person sees changes otherwise.

* Test: `tests/test_app_366.py` (closed with Esc, with ✕, and with another
  dialog over it, the folder list held back until then: no page error, the
  other dialog's text kept; left open, the list comes).

## 367. 1.6.18: issues #201–#252 and audit issue #253, items 75–92

1.6.18 carries §281–§366: items 75–92 of the audit in issue #253 (§281–§305),
the chapter-menu label floor (§309), the limits no format needs (§310,
§314–§317), the usability issues #201–#252 (§318–§350; #233 stays open, as
§338 says, and #239, #241 and #246 were not bugs or done before), the
ordinary-input and extremes audits (§354–§365), and the Burn disc image fix
(§366). The numbers between them were set aside for these branches and not
used. Where two branches met in the same code both are kept:

* **Limits.** §310 (text sizes 2 to 576, ids to 100, chapter names of any
  length), §314–§317 (sound, quality, fades, Blu-ray menus past 1800 s on a
  Blu-ray only) and §358 (999 titles and chapters on a Blu-ray, 99 on a DVD)
  hold together in both schemas, and §309's label floor of 2 with them.
  The names list's heading floor, 8 in §316 because that was the least a
  menu text took, is 2 with §310 (field, hint, command line, MCP, README).
  The keys §338 added take the freed limits (see there), and the id check
  of §332 says 100 characters, not 40 (`test_confirms_330` types 101).
* **Long names.** §310's and §354's speed-ups are both in: the font keeps
  each glyph, advance and kerning pair once (§354's cache, which also covers
  the fonts §310's covered); `_fit` and the one-line `_cut_middle` measure
  every cut in one pass when a font is known (§354), and otherwise first cut
  a name past 120 characters by halves (`_cut_to`, `_longest`, §310); the
  right-to-left "..." of §357 goes through both; `_ends` (§310) is kept for
  the names list.
* **The app.** The check's dialog keeps both its Cancel (§289) and the split
  offer (§305); the new-project dialog both Quick disc (§301) and *Create
  empty project* (§330); the status bar both the issues button (§327) and
  the menu warnings (§364); the server both `/api/stop` and
  `/api/menu_check`. A menu's length, fade and highlight fields take §317's
  and §310's ranges with §328's words and §333's greying; the chapter menu's
  fields keep §322's order and button and §338's disc values. One hint
  (`menu_duration_hint`) of §317 was left with nothing showing it once §328
  gave each length field a hint of its own, and was removed. The split's
  question (§305) says *When it ends* as §328 has it.
* **Tests that met a later change.** `test_app_281` answers the in-page
  Cancel question of §293 after pressing Cancel, and `test_app_289` looks
  for *Show as on the disc*, §328's name for the button. The chart's test
  (§318) found the Build panel's disc choice briefly unlit: the panel is
  drawn again when the writers come in, and the light came back only on the
  next 100 ms tick, which the merged app reached after the test looked. The light now also comes back in the same turn as
  the redraw (a watch on the page's elements while it lasts), so it is never
  seen unlit.

Three checks found on the macOS run of the merged branch, where the branches
had not looked: `test_clips` now expects a still clip's new message ("must be
0.5 s or more", §317); `test_names_edge` refuses an infinite and a NaN edge
instead of 900.5 s, since an edge has no longest any more (§316); and
SKILL.md lists `oncemore split-disc` (§305), which `test_skill` requires of
every command.

Seven browser checks failed on the Ubuntu run of the merged branch. Three met
a later change and now check the same thing its way: `test_burn_options` and
`test_jobs` answer the in-page Cancel question of §293 after pressing Cancel
(`test_jobs` reads its words from that question, not from the browser's
dialog), and `test_edit_168` reads each row of the Join dialog's list by its
file name, since §326 gave the rows a ▲ button. `test_app_281` waited with a
bare expression, which the browser evaluates again on each frame and the
page's Content-Security-Policy refuses (no `eval`); it waits with a function
now, as the other checks do. Three were the app's, and are fixed there:

* **The guide landed before the dialog opened.** An entry whose command asks
  the server first (New menu reads its templates, Import from template its
  list) counted as landed at once; on a slow machine its dialog then opened
  over the guide shown next, or wrote into a dialog already closed. The
  guide now waits for such a command (up to 3 s, as for an entry's part).
  Test: `test_guide_318.test_lands_once_its_dialog_is_open`.
* **A row drag selected text.** Dragging a slide card to a new place
  selected the text it passed over, and the next row pressed (a clip, in
  `test_classic_reorder`) dragged that text instead of the row. A row drag
  now clears the selection when it starts and as it goes.
* **The drive field lost what was typed.** The list of writers comes in a
  moment after the Build panel's disc output is chosen and draws the panel
  again; a device being typed then lost the field's focus, so the rest of
  it went nowhere and the device was not remembered (`test_gui`'s
  conveniences, on the fast Ubuntu runner). The field drawn again keeps the
  focus and the caret. Test: `test_app_322`, typing while the list comes in.

The Ubuntu job was stopped at its 50-minute limit: the suite alone took 48
minutes (2898 s) on the run before, with over 1900 tests. Both CI jobs
(Ubuntu and macOS) now have 80 minutes.

Checked with each merged branch's own tests and the suites they touch
(project, chapter grid, names, menus, text style, theme, silence chapters).
`docs/release-notes/v1.6.18.md` says it for the person using it.

## 368. A chapter menu converted to ordinary menus (#233)

Finding of the app audit (issue #233): a generated chapter menu could only be
changed through its settings, which apply to every page and every chapter at
once (`cm_heading`, `cm_per_page`, `cm_label_format` …). Moving one button,
changing one label or giving one page its own background had no way, while a
menu of one's own has the whole editor. The issue offered two ways: a
command that turns the generated menu into ordinary menus, or overrides per
element on the generated one. The command is taken: the editor already does
everything an override would, and overrides would be a second, partial
editor kept in step with the layout.

* **What it writes.** `convertmenu.convert` reads the project as the build
  does (`project._Builder.chapter_menus` lays the pages out) and writes each
  page it made as an entry of `menus[]`, after the project's own: the
  heading and page number as a text, each chapter as a button with its label,
  its `chapter:` link and its `thumbnail`, BACK, PREV and NEXT with their
  links and their left/right order, the menu's background, video, music,
  length, `still` and `return_to`, and the colours the chapter menu (or the
  disc's `chapter_menu`) gives. Colours it does not give stay out, so the
  disc's theme keeps applying as it did; the chapter menu's own background
  colour (#101820, not an ordinary menu's black) is written where the theme
  gives none. Nothing is laid out twice: the menus the build reads from the
  converted project are the generated ones, field for field, but for
  `generated` (a test compares them).
* **The thumbnails stay thumbnails.** An ordinary button already draws a
  frame of the chapter it plays (`thumbnail`), taken when the disc is built,
  as the generated menu's are; no picture is made now, and a chapter that
  moves (a title of clips, measured at the build) still takes its picture
  along. A chapter's own poster frame is written as the thumbnail's `time`.
  Two things the generated menu has that an ordinary one could not say are
  now keys of the project: `thumbnail.offset` (seconds after the chapter's
  start, where the chapter menu's own `thumbnail_offset` differs from the
  disc's) and the menu's `even_frames` (the label frames as high as the
  page's tallest, §229). A label the chapter menu wrapped to two lines keeps
  them: a button with a thumbnail may have a two-line label (a third line
  and more join the second); every other button's label is one line, as
  §355 has it. The app's label field shows the two lines with a space
  between them, and a label typed there is one line.
* **Links.** The pages keep their ids (`chapters_<title>` or the menu's own
  `id`, then `_2`, `_3` …), so every link to them still goes to the same
  page: buttons, a title's end action and Menu key (`remote_menu`), a menu's
  `return_to`, scripts and `menu:<id>:<button>` (the chapter buttons keep
  `ch<n>`). Nothing has to be repointed. The title's `auto_chapter_menu` is
  taken away; the disc's `chapter_menu` stays for the other titles. Where a
  project had no menu of its own, a menu in `menus[]` would change two
  defaults (the disc would start with it, and a title without an end action
  would go to it), so the old values are written down (`kept` in the
  result).
* **Where.** `oncemore convert-chapter-menu <project> --title ID [--json]`
  (written once the project checks with its files, as `import-psd` writes),
  the MCP tool `convert_chapter_menu`, and in the app *Convert to ordinary
  menus…* at the end of the title's Chapter menu settings. The app asks
  first, saying that the menus then no longer follow the chapters (a chapter
  added or removed later is not on them, and the settings there no longer
  apply); the server converts the project the page has
  (`/api/convert_chapter_menu`), the page commits it as one edit, so one
  Undo takes it back, and the first new menu is selected.
* **Checked.** The sample project (`oncemore init`), its chapter menu two to
  a page, built before and after the conversion with `--fast`: the DVD's six
  files and the Blu-ray's 31 are the same byte for byte. `preview-menu` of
  both pages gives the same PNG (0 pixels differ). The simulator, every
  button of both pages pressed with Enter and each arrow key, goes to the
  same places (chapters 1–3 of the title, NEXT, PREV, BACK).
* Test: `tests/test_convert_368.py` (the menus as the build reads them, with
  a look of their own, two-line labels, a theme and no menus before; links;
  refusals; a picture label of one's own; the command, the MCP tool, the
  preview and the simulator on the sample; the app's button asked, converted,
  selected and undone).

## 372. A check for updates at start, if the person turns it on

§145 kept the network to Help > Check for Updates, and left out a check at
start because it would connect every time. The maintainer now wants the app
to be able to say when a newer version is out, without making that a default.
The promise becomes: no network access but *Help › Check for Updates…* and,
if the person turned it on, one check at start (both to GitHub); the command
line and the MCP tools never connect.

* **The question.** *Check for updates when the app starts* is a setting of
  this computer (`settings.json`: `update_at_start`), not answered at first
  and then off. While it is not answered, the app asks once at start, in an
  in-page dialog that says it connects to GitHub (api.github.com) and sends
  nothing about the person but what any download sends: *Check at start*
  turns it on (and checks there and then), *Don't check* leaves it off; both
  are kept and the question is not asked again. Closed without an answer it
  stays unanswered and off, and is asked at the next start. The question
  waits for any dialog open at start to close. It is changed later in
  *Preferences › Updates* and in the Check for Updates dialog (one checkbox,
  the same setting). `ONCEMORE_UPDATE_AT_START=0` or `1` answers for the
  person, as the other `ONCEMORE_` variables do for Preferences (the
  checkboxes are then disabled); the tests' `GuiServer` sets `0` so that the
  question is not over every page they drive.
* **The check.** `POST /api/update_start_check` calls the same
  `update.check()` as the Check button (no other network code). The server
  refuses it, before `update` is imported, unless the setting is on; it is
  made at most once a launch (a page loaded again is the same launch) and
  once in 24 hours (`update_last_check`, set before the request, so a failed
  check counts too; a last check later than now, a clock set back, does not
  hold it off). Nothing found newer, no connection, GitHub down: nothing is
  shown, no error at start.
* **A newer version.** A dialog *oncemore X.Y.Z is available* with what is
  new in it (the release's text, escaped and shown as plain text, as in the
  Check dialog: one `updateNotesHtml` for both), and **Download** (the Check
  dialog's download, shared), **Later** (nothing kept: asked again at a later
  start, a day on) and **Skip this version** (`update_skip`: that version is
  not offered at start again; a newer one is; the Check button still shows
  it). Off a Mac there is no Download: the pip line, as in the Check dialog.
* **What's new after an update, left out.** Showing once the notes of the
  version just installed needs those notes in the app: `docs/release-notes`
  is not in the Mac app (`build_app.sh` copies the `oncemore` package only)
  nor in the package data, so this part was not done.

* `tests/test_update_start.py`: the setting (off until answered, the
  variable, once a day, a version skipped), the server (no check unless on,
  once a launch and a day, a failure quiet, a skipped version said), and the
  app with `update.check` replaced (no network): the question answered no
  (kept, not asked again, no check; Preferences turns it on) and yes (kept,
  checked at once, not again in the launch; the Check dialog's checkbox on),
  off and checked within the day (no check), a failure silent, and the newer
  version's dialog (its notes as text, HTML in them not read; Later; Download
  to the Downloads folder; Skip kept and not offered again).
  `tests/test_promises.py`: `update` imported in three endpoints only, the
  check at start refused before the import unless on, once a launch and a
  day; the setting off until answered; the page asks for the check at start
  in one place, once on; the README's promise in both languages.

## 374. The status bar's menu check: one at a time, the newest only

The round-7 bug hunt on 1.6.18 (H1) found that the menu check of §364 could
stall the app for minutes. Each save asked for `/api/menu_check` half a
second later; every one ran in full (its key held the whole `disc`, so a
new label was a new check), one after another under the check's lock. A
DVD of 99 chapters with a chapter menu takes about 25 s a check; seven
quick edits of a 999-chapter Blu-ray kept a plain request of the page
waiting 213 s, since the browser's six connections to the server were all
held by checks waiting their turn. Reproduced on the server: three label
edits a second apart, each followed by a check, answered at 28, 55 and
80 s.

* A newer check stops the one running (its `CancelToken`; `menu.glyphs`
  and the text measuring look at it before each ffmpeg run), and that one
  answers `{"stale": true}` at once. One waiting for the lock whose project
  was saved again since it was read (its `rev`) is not started either. A
  stopped check is not kept. The same three edits now answer at 1, 2 and
  27 s, the first two stale.
* The answer is kept for what the menus are laid out from: the menus, the
  disc's standard, aspect and font, the font chosen and the pictures'
  times. An edit of the label, the bitrate or a title's sound does not
  check the menus again.
* The page drops a stale answer, as it drops one for an older revision.
* Test: `tests/test_hunt_179a.py` (`TestOneMenuCheckAtATime`).

## 375. The app's Check takes the Build panel's format for the limits

§358 made `validate --format` check the format's limits, and the app's
Build through `start_job`, but the app's Check (`/api/validate`) read the
project with its own `disc.format`, although the page sends the Build
panel's format (hunt item M4). A DVD project of 110 chapters
checked as a Blu-ray was refused ("a DVD title has at most 99"), and a
Blu-ray project checked as a DVD was passed, which the DVD build then
refused. `/api/validate` now reads the format first and builds the project
with `fmt`, as the command does.

* Test: `tests/test_hunt_179a.py` (`TestCheckTakesTheBuildFormat`).

## 376. A problem with disc.chapter_menu is said there, once

disc.chapter_menu (§338) is merged into each title's `auto_chapter_menu`
before the pages are made, so a missing `background` given there was said
under every title with a chapter menu
(`titles[0].auto_chapter_menu.background`, `titles[1]...`), a key none of
them has, and the app pointed at the title's empty field (hunt item M8).
`chapter_menus` now knows the title's own keys: a problem with a key that
comes from the disc (a file not found, a page format, a layout that does
not fit, the margin, a still menu that moves) is said as
`disc.chapter_menu.<key>` (a layout as `disc.chapter_menu`); one with the
title's own key as before. The project check says an issue with the same
place and words once, so the disc's is said once, and a title's own missing
picture once and not once a page.

* Test: `tests/test_hunt_179a.py` (`TestDiscChapterMenuSaidThere`).

## 377. Smaller items of the round-7 hunt

* **disc.audio's loudness on a title without sound** (L1). Every slideshow
  without music was warned "the title has no sound, so loudness do
  nothing", naming the title, although the title set nothing: the disc's
  value applies to every title with sound. A title now knows whether its
  loudness is its own (`Title.loudness_from_disc`), and only its own is
  said; one key "does nothing". Test: `TestDiscLoudnessOnSilentTitles`.
* **A build request held a Blu-ray to 99 chapters** (L4). The request's
  schema (both copies) allows 999 chapters a title, as §358 allows a
  Blu-ray, and says that a DVD title has at most 99, counted with the one at
  0; the project check holds a DVD to 99, as for a project. Test:
  `TestRequestChaptersFollowTheFormat`.
* **The Blu-ray size estimate counted a still menu by its time-out**
  (suspected item 4). The plan counted each menu's seconds (5 by default)
  at the peak rate, about 25 MiB a menu, but a still Blu-ray menu is
  encoded as a clip of `bdmenu.STILL_SECONDS` (1 s) whose picture is held.
  Measured: a `--fast` Blu-ray of one title with a 99-chapter menu (18
  menus) writes its menus as 0.1 to 0.22 MiB each (3.6 MiB in all); the
  estimate said about 450 MiB for them. A still menu (`bdmenu.plays_still`,
  the test `encode_menu` itself uses) is now counted as its one second at
  the peak, still an upper bound (89 MiB for those 18); a menu with motion
  or music is counted whole as before. Test:
  `TestBluRayStillMenusEstimated`.
* Tests: `tests/test_hunt_179a.py`.

## 378. The Flowchart's places take every id

Bug hunt of 1.6.18 (M1): `flowchart.positions` (§350) took the names
`menu:`, `title:` and `playlist:` with ids of up to 60 characters, while an
id may have 100 since §310. Moving the box of a title of 61 characters, or
renaming an item whose box was moved to such an id, made the project
invalid (*Show 1 issue(s)*; Build and Check refused). A title's chapter
menu is `chapters_<title id>`, so a title of 52 characters was already too
long for it.

* The key's names take `title:` and `playlist:` with ids of up to 100
  characters, and `menu:` with up to 113 (the menus the titles make, §379).
  Both schemas.
* Test: `tests/test_ids_179.py` (`test_positions_take_every_id`).

## 379. A chapter menu named after a long title can be linked to

Bug hunt of 1.6.18 (M2): a title's chapter menu without an id of its own is
`chapters_<title id>`, and its later pages add `_2`, `_3` ... up to `_999`
(a Blu-ray's 999 chapters, one a page). With a title id of 92 to 100
characters the menu had more than 100, and every link that named it was
refused by the schema (`menu:<id>` took 100), though the app offers it in
its lists and the disc builds with it.

* The way chosen: links take what the project makes, rather than the ids
  being made shorter or a title id with a chapter menu held to 91. An id's
  own limit stays 100 (§310); the names of the menus made are not changed,
  so no project's links or Flowchart places move.
* `menu:<id>` in every link of the schema (`#/$defs/action`, the disc's
  first play and Title key, the end actions, the buttons over a title,
  `flowchart.positions`) takes up to 113 characters: 9 for `chapters_`, 100
  for the title id and 4 for `_999`. A new `#/$defs/menu_ref` does the same
  for a menu named without `menu:` (a title's `remote_menu`, a menu's and a
  chapter menu's `return_to`), which the app also offers from every menu.
  A script's `play menu:<id>` takes the same (`navscript`).
* A link to a menu that is not there is still refused by the project check,
  so a longer `menu:` refers to nothing new.
* A working file names at most two ids and a suffix: 113 + 100 stays under
  255 bytes (§310).
* Test: `tests/test_ids_179.py` (`test_long_chapter_menu_can_be_linked_to`,
  `test_script_plays_a_long_chapter_menu`).

## 380. A renamed title takes the links to its chapter menus with it

Bug hunt of 1.6.18 (M3): renaming a title in the app moved the Flowchart
places of its chapter menus (§350) but not the links to them, so main's
`menu:chapters_t2` stayed after `t2` became `t2renamed` (*⚠ Show 1
issue(s)*). The rename also never touched the buttons over a title
(`titles[].buttons[].action`), and the delete (`dropRefs`) left those and a
script's `play` pointing at what was gone.

* `renameRefs` (app.js) works out the menus a rename renames: the menu
  itself, or, for a title whose chapter menu has no id of its own, each of
  its pages (`chapters_<old>`, `_2` ...) to `chapters_<new>` with the same
  page. Every link takes them, with a button after them
  (`menu:chapters_t2_2:c1`): menu buttons, the buttons over a title, end
  actions, the disc's first play and Title key, a chapter menu's BACK,
  playlists and the scripts' text; so do the names of a menu without
  `menu:` (a title's Menu key, a Return), and the Flowchart's places as
  before. The pages are those `generatedMenus` lists, so a title `t1` does
  not take the chapter menu of a title `t1_2`.
* `dropRefs` (a delete): a button over a title whose link goes stops, as a
  menu's button does; a link to a button of a menu deleted
  (`menu:<id>:<button>`) goes with the menu; a title's Menu key naming a
  menu deleted is cleared (the first menu again); and a script's link to
  what is deleted plays `stop` (`play stop;`), which a script takes.
* `linkEffects` (the question before a delete, §330) names those too:
  *button “go” over title “…”* and *script “s”* (English and Japanese).
* Test: `tests/test_ids_179.py` (`TestRenameAndDelete`, in the browser: the
  functions, and the ID changed in Properties leaves a valid project).

## 381. Import from template carries the settings §338 added

Bug hunt of 1.6.18 (M7 and two items suspected from the code):

* **What it carries.** Import from template's disc settings left out
  `disc.audio` and `disc.chapter_menu`, and its title settings a title's
  `web_quality`, without saying so. `DISC_KEYS` and `TITLE_KEYS`
  (`projecttemplates.py`) have them now. `disc.chapter_menu` can name files
  (a background, its music): they are copied into `media/` as the theme's
  are. The report lists `audio` and `chapter_menu` among the disc settings;
  the dialog's two choices, the command line's `--disc` and `--titles` and
  the MCP tool say they include the sound, the look of the chapter menus and
  the web quality.
* **Every page of a chapter menu.** `taken_menu_ids` held back a chapter
  menu's pages `_2` to `_99`; a Blu-ray chapter menu can have up to 999
  (999 chapters, one a page), so a template menu `chapters_t1_120` was
  brought in under a page's id. It holds back `_2` to `_999` now (bdmvkit's
  MAX_CHAPTERS); so does Paste (`clipboard.py`), which did the same.
* **A renamed id keeps its length.** An id the project has already is
  renamed `<id>-2`; `_free_id` cut it to 40 characters first (and Paste cut
  every id to 40), from before §310. Both keep 100 now.
* README's sentence on the ID field said *up to 40*; it is 100 (§310, as
  `idProblem` checks).
* Tests: `tests/test_ids_179.py` (`TestTemplateImport`).

## 382. Chapters planned past the format's limit

Bug hunt of 1.6.18, M5: Quick disc on a recording of 100.5 minutes with a
chapter every minute planned 101 chapters on a DVD, and the chain ended in
"Build failed: titles[0].chapters 101 chapters; a DVD title has at most
99". Scene changes past about 16 minutes did the same. Timeline > Add
chapter points at intervals / at scene changes had no cap either, though
the ◆ button stops at the limit (§254).

`chaptersWith` (app.js), which all three use, now takes the format's limit
(`limitOf("chapters")`: 99 on a DVD, 999 on a Blu-ray, §358). The chapters
kept (the first, or all of them when adding) stay; of the points added,
those nearest an even spread over the title fill the room left, and it
says how many it left out. Widening the step was not chosen: for scene
changes there is no step, and one rule for both is easier to say. The two
dialogs add the count left out to their preview line; Quick disc says it,
title by title, in one message before it builds. Test:
`test_quick_disc.test_chapters_held_to_the_format` (99 kept, said once,
the project valid).

## 383. Use for every title keeps the disc's other chapter-menu settings

Bug hunt of 1.6.18, M6: *Use for every title* (§338) made the title's
look the disc's `chapter_menu` whole, so the disc's settings the title did
not set were dropped (`background_color`, `label_size` gone), and with no
look of its own the disc's settings were deleted. What the title shows is
the disc's settings with its own over them, and that is what the question
offers to every title. The title's look now goes over the disc's
(`{...disc, ...look}`); with no look of its own the button is greyed, its
tip says why, and pressed anyway it changes nothing. Test:
`test_app_338.test_chapter_menu_look_goes_over_the_discs`.

## 384. A name of spaces only, and a slide's own pan & zoom asked

Bug hunt of 1.6.18, L2 and L3.

* A title named with spaces only (`"   \n  "`) got the name `""`: §356
  made a blank chapter name none, but a title's name went through
  `one_line(t.get("name", t["id"]))`, so the id was used only when there
  was no key. The joined MP4's chapters were titled `""`, `" 2"`, `" 3"`,
  and the chapter menu's heading was empty. A blank name is now no name for
  a title and a playlist alike (`one_line(name) or id`, project.py). Test:
  `test_names_354.TestOneLine.test_blank_title_name`.
* Ticking *Advance by hand* deletes each slide's own `pan_zoom` (§338) as
  well as the slideshow's, but the question (§330) named pan and zoom only
  for the slideshow's. It names it for either now. Test:
  `test_confirms_330.test_manual_advance_names_a_slides_own_pan_zoom`.

## 385. A stop that comes before what it stops

Bug hunt of 1.6.18, suspected item 3: the page answers each request on its
own thread, so a Cancel or Stop pressed at once could send `/api/stop`
before the server had registered the request's `stop_id` (§289). The stop
found nothing, and the scene detection, exact preview or check ran to its
end while the page only dropped its answer.

The server now keeps a stop for an id it does not know, for 60 seconds (at
most 1000 kept, the oldest let go first); the request that comes with that
id within that time starts stopped and runs no program. A stop is used
once. The check also takes its `stop_id` before it reads the project, so a
Cancel while the project is read stops it too. The answer to `/api/stop`
is unchanged (`cancelled: false` when nothing was running). Test:
`test_app_289.test_stop_before_the_request`.

## 386. 1.6.19: #233, the check at start and the round-7 bug hunt

1.6.19 carries §368–§385: a generated chapter menu converted to ordinary
menus (#233, §368), the opt-in check for updates at start (§372), and the
fixes of the round-7 bug hunt on 1.6.18 (§374–§385). The numbers between
them (§369–§371, §373) were set aside for these branches and not used.
Where two branches met in the same code both are kept:

* **The app's Check** (`/api/validate`) reads the format the page sends
  first and builds the project with it (§375), inside the `_stoppable`
  block that takes its `stop_id` before the project is read (§385); a
  format that is not one is refused before either.
* **The README** says, for a delete, both the buttons over a title and the
  scripts (§380) and, for *Advance by hand*, a slide's own pan & zoom
  (§384); `disc.audio` and `disc.chapter_menu` keep §376's and §377's notes
  with §383's *Use for every title*. The title Properties keep §383's
  greyed *Use for every title* and §368's *Convert to ordinary menus…*
  below it.
* **The promise.** §372 changed the network promise; CLAUDE.md's
  convention, SKILL.md and the contract (`not_provided`, which other tools
  read) said only *Check for Updates, when asked*, and now name the check at
  start, if the person turned it on, as the README does.
  `tests/test_promises.py` checks the contract and SKILL.md too.

Two meetings of §368 and §379/§380, checked on the merged branch:

* **A converted menu and a title rename.** The menus §368 writes keep the
  ids of the generated pages (`chapters_t2`, `chapters_t2_2`), but they are
  menus of one's own: the title no longer has `auto_chapter_menu`, so
  `renameRefs` (§380) leaves them, the links to them and their Flowchart
  places as they are when the title is renamed, and only the chapter
  buttons' `chapter:` links follow the title. Test:
  `test_ids_179.TestRenameAndDelete.test_converted_menus_stay_on_rename`.
* **A long title.** §379 lets a link name a chapter menu of up to 113
  characters (`chapters_` + a title id of 100 + `_999`), but an ordinary
  menu's own id stays at 100 (§310). Converting such a chapter menu failed
  as "does not match the project schema". The ids are not shortened, since
  that would move every link to them; the conversion is refused before the
  project is changed, with the page and the limit (`convert_id_long`, in
  both languages), and the person is told to shorten the title's ID first,
  which takes the links with it (§380). README in both languages. Test:
  `test_convert_368.TestConvert.test_a_page_too_long_for_a_menu_id_refused`.

One older test had to follow a branch: §379 rewrote the app's renaming of
menu links to go through one `menuId()` map, so
`test_menu_still_return.TestSaidEverywhere` (1.6.11) no longer found the
text `m.return_to === oldId`. The Return-key menu is still renamed with
its menu (`test_ids_179` checks it in the browser); the test now looks
for `m.return_to = menuId(m.return_to)` instead. Nothing else of the
branches' tests had to change after the merge.

CI on Ubuntu then found two more:

* **The folder dialog's message wiped out.** In the folder dialog (Save As,
  Open), pressing OK before the folder list had come set "Type a name
  first.", and the list coming a moment later cleared it, so the person saw
  nothing happen. The message is now cleared when a folder is asked for,
  not when it comes. Test:
  `test_confirms_330.TestConfirms330.test_save_as_error_kept_when_the_folders_come_late`
  (it holds the list back; it fails without the change).
* **A test that waited on the app's promise.** `test_audit_267`'s
  `test_chapter_rename_while_a_chapter_is_added` had Playwright await the
  app's held rename. With the pair CI pins (Playwright 1.56, Chromium 141)
  the DevTools protocol answers that evaluate "Promise was collected", which
  Playwright 1.56 reports as "Execution context was destroyed, most likely
  because of a navigation"; nothing navigated (logged), and the page held
  the expected chapters. It failed 18 times in 20 with that pair and never
  with newer ones. The test now releases the answer without awaiting it and
  waits for the name as before; its assertions are unchanged (20 of 20 with
  that pair, idle and under load).
`docs/release-notes/v1.6.19.md` says it for the person using it.

## 387. Reference outputs and per-layer timings, before any layer is rewritten

Before a layer of oncemore is written again in another language, there
must be a way to show that the new one makes the same disc, and numbers
that say which layers are worth it. Two tools, neither of which changes
what oncemore does:

**`tools/golden.py`** (`record`, `check`, `twice`, `list`) builds fixed
fixtures and compares them with `tests/golden/manifest.json`.

* What was found first, on Ubuntu 24.04's ffmpeg 6.1.1 (x86_64, 4 cores):
  two builds of the `oncemore init` sample, made at the same time in other
  folders, gave the same bytes in every file of VIDEO_TS and of BDMV and in
  every encoded stream, with ffmpeg's default threads; the 2-pass DVD as
  well. The ISOs differed: udfkit stamps an image with the time it is
  written (`date=None`), and a Blu-ray image built a second later differed
  in 528 bytes (its dates and the descriptor checksums over them); written
  again from the same folder with one date, the two images were the same.
  The number of ffmpeg's threads does change the output:
  `ONCEMORE_THREADS=1` and `=3` gave other VOBs and M2TS than each other
  and than the default (as many as the cores), while two builds with the
  same number agreed. `oncemore testdisc`'s Matroska files are not the
  same from one `testdisc` to the next (the muxer's random ids and date),
  yet the discs built from them were.
* So the harness fixes the ISO's date (`FIXED_DATE`, 2000-01-01, given to
  `discimage.write_dvd` / `write_bluray` in the harness's own process
  only), gives ffmpeg one thread (`ONCEMORE_THREADS=1`, Preferences >
  Encoder threads, so the result does not depend on the computer's cores),
  and builds with a new cache and settings folder, `--no-cache` and the
  built-in ISO writer. ffmpeg's `-bitexact` flags were not needed: with
  these, recording and checking minutes apart agreed on all ten fixtures.
  The commands that render a menu's PNGs and grab thumbnails run without
  `-threads` (`thread_args` covers the encodes only); they produced the
  same pixels each time here.
* **What is recorded.** For each build: the SHA-256 of every file of the
  disc, of the ISO, and of the work files that go into them (the encoded
  `.mpg`, the menus' `.sup`, the subtitle streams; `navigation.xml` and
  `build.json` with the build's folders replaced); each PNG by its decoded
  pixels (its rows unfiltered, with its header and palette: a PNG's bytes
  depend on zlib, its pixels do not); and every ffmpeg and ffprobe command,
  with the folders as `<BUILD>`, `<PROJECT>`, `<ISO>`, `<TEMP>` and
  tempfile's random names as `<RANDOM>`, sorted (titles are encoded side
  by side).
* **Catching the commands** without touching oncemore: `tools.find` already
  takes `ONCEMORE_FFMPEG` and `ONCEMORE_FFPROBE`, and every ffmpeg and
  ffprobe oncemore runs, through `tools.run`, `tools.popen` or
  `subprocess.run`, is found by it. The harness points them at a small
  wrapper that writes its argv to a file and `os.execv`s the real program.
  When the harness is not used nothing of this runs, so it costs nothing.
* **Across computers.** The fixtures `lib-*` run udfkit (a DVD and a
  Blu-ray image of a fixed tree), vtskit (subpicture units), bdmvkit (a PG
  and an IG stream), dvdcc (caption user data) and png4 (by pixels) on
  fixed input with no ffmpeg; the manifest has one answer for them, for
  every computer. What ffmpeg encodes depends on its version and the
  computer, and everything after it (IFO sector numbers, CLPI maps, the
  ISO) with it, so the builds' answers are kept per `ffmpeg_key()`
  (version, system, machine). `check` compares a build only where the
  manifest has an answer for this ffmpeg; otherwise it says it built and
  did not compare (`--strict` makes that exit 3). The manifest holds the
  answer for `6.1.1-3ubuntu5 Linux x86_64`, the ffmpeg of CI's Ubuntu
  24.04 runner.
* **Another computer's answer** (macOS first, so the comparison runs on
  both CI platforms; no Mac is at hand where the harness was written):
  `golden.py record --builds-only --out FILE` builds the build fixtures
  only and writes this computer's answers to FILE, in a format of their
  own (`oncemore-golden-builds/1`, with the fixed date and the number of
  threads they were made with), leaving the manifest alone; `golden.py
  merge FILE` puts them into the manifest under their ffmpeg key, replacing
  that key's answers for those fixtures and keeping everything else. A
  file made with another date or other threads, one naming a fixture that
  is not a build, or one whose answers lack their files is refused (exit
  2) and the manifest is not changed. CI's macOS job runs the record after
  its tests and uploads the file as the artifact `golden-builds-macos`
  (`actions/upload-artifact@v6`, as the repository's other uploads); a
  failing record fails the job. Adding it is then: download the artifact,
  `python tools/golden.py merge golden-builds-macos.json`, commit. When
  Homebrew's ffmpeg changes version, the key changes, the new ffmpeg has no
  answer and its builds are not compared until its file is merged.
* Fixtures: `sample-dvd` (init, 2 passes), `sample-bluray` (init,
  `--fast`), `sample-dvd-pal` (init `--standard PAL --aspect 4:3`,
  `--fast`) and `testdisc-dvd` (`oncemore testdisc`: subtitles, 5.1, a
  motion menu; `--fast`). The examples in `examples/` need recordings that
  are not in the repository, so they are not fixtures.

**`tools/measure.py`** builds a project in its own process and puts the
time on layers by looking at every thread's stack every 5 ms
(`sys._current_frames`), the innermost frame of oncemore deciding (vtskit,
udfkit, dvdcc, bdmvkit's `m2ts.py`, the rest of bdmvkit, lpcmfix, png4, the
rest of oncemore), with each thread's own CPU clock
(`time.pthread_getcpuclockid`; Linux) so a thread blocked reading ffmpeg's
output is not counted as working. ffmpeg runs through the same wrapper,
timed (start, end, its CPU from `wait4`). The results for a 65-minute DVD
and a 10-minute Blu-ray are in `docs/measurements/phase0.md`.

Test: `tests/test_golden_387.py`. The library fixtures against the
manifest; the sample project built twice as a DVD and twice as a Blu-ray,
the two builds equal (on any computer), the ISO's date the fixed one, the
commands caught with no folder of the build left in them, and, where the
manifest has an answer for this ffmpeg (CI's Ubuntu), equal to it; PNGs
compared by pixels (the same picture compressed again matches, one pixel
more does not); `check` exits 1 and names the file when the manifest is
changed; `record --builds-only --out` writes only the builds' answers and
leaves the manifest alone, `merge` adds them and keeps the rest, merging
twice changes nothing more, and a file of another date, other threads, a
library fixture or empty answers is refused (the builds faked:
`TestOtherComputers`); the macOS job records and uploads the file after its
tests.

## 388. Subtitle text drawn many cues to an ffmpeg run

The 65-minute DVD of `docs/measurements/phase0.md` ran ffmpeg 792 times,
780 of them one run for each subtitle picture
(`SubtitleRenderer.render_rgba`: a transparent `color` source, the cue's
`drawtext` chain, `scale` to the disc's width, read back as RGBA). Each run
starts ffmpeg, loads the font and draws one frame; the starting is most of
it.

* `render_rgba_many` draws a group of text cues in one run: one
  `-filter_complex` with, for each cue, its own source and render_rgba's
  very chain (`_filter`, unchanged), the chains joined by `concat` and read
  from the pipe as frames one after another (`-fps_mode passthrough`, as
  many frames as cues; fewer bytes is the same error as before). Nothing
  in a cue's chain is shared with another, so each picture is the same,
  byte for byte, as its own run's; `concat` passes the frames as they are.
* `draw_all` is what the DVD (`stream_xml`) and Blu-ray (`bluray_subtitles`)
  tracks use: the text cues in groups (`text_batches`), each group a task
  of the same thread pool as before (as many as the cores, at most 8), and
  an image script's pictures one a task as before. There are as many
  groups as workers, each at most `BATCH_BYTES` (128 MiB) of pictures (a
  DVD frame is 1.3 MiB, an HD one 7.9 MiB: 16 cues) and its filter about
  `BATCH_CHARS` (20 000) characters, so that a command stays well short of
  Windows' 32 767; the length is estimated from the cue's lines.
* `render_rgba` (one run, one cue) stays: the tests draw with it to show
  that a group gives the same pixels.
* Measured (4 cores, ffmpeg 6.1.1, `ONCEMORE_THREADS=1`): a 2-minute DVD
  with 400 SRT cues (one, two, three and four lines, Japanese, a colour,
  at the top, a line drawn smaller), `oncemore iso --fast` with
  `tools/measure.py`: 403 ffmpeg runs and 23.1 s before, 12 runs and
  14.8 s after (ffmpeg CPU 34.2 s to 13.6 s). The rendering alone, the
  same 400 cues: 8.9 s to 3.9 s for the DVD, 9.7 s to 6.3 s at the
  Blu-ray's 1920x1080. All 1037 files of the two builds (VIDEO_TS, the
  muxed title, the subtitle streams' XML and text, the 400 PNGs by their
  pixels) were the same.
* `tools/golden.py check` gave the same files and pixels for every
  fixture; only `testdisc-dvd`'s list of ffmpeg commands changed (its 16
  subtitle runs, two tracks of 8 cues, became 8 runs of 2 cues), and that
  fixture was recorded again.

Test: `tests/test_subs_batch_388.py`. Cues of every kind (one line, four
lines, a line too wide, at the top, a colour, quotes and filter
characters, accented letters, Japanese with Noto Sans CJK where it is
installed, a space that draws nothing) in five styles (sizes, outline
widths 0 to 6, line spacing, left and right), a PAL frame and the
Blu-ray's HD frame: a group's pictures equal one run a cue's, byte for
byte. A track's PNGs and spumux XML from `stream_xml` equal the old
per-cue pictures quantised, with no more runs than workers; a failing run
is a ToolFailedError; groups keep the cues' order, a group's command
stays under 30 000 characters for tall cues, and an HD group holds 16.

`tools/golden.py check` counted every line of a difference as a fixture,
so a fixture whose commands differ (several lines) made "4 of 10 fixtures
match" out of one; it now counts each fixture once. Test:
`test_golden_387.TestLibraryFixtures.test_check_counts_a_fixture_once_whatever_its_lines`.

## 389. A chapter menu without labels

A person asked whether the chapter menu's labels (the chapter names under
the thumbnails) and the frame round the thumbnails can be switched off. The
frame could (`label_frame: "none"`, §229) and the labels' size is free from
2 up (§309), but there was no way to leave the labels out.

`auto_chapter_menu.labels: false` (default true; like the other look keys
it can be given in `disc.chapter_menu`, §338, and a title's own goes over
the disc's) leaves them out:

* **The pictures take the labels' room.** `chapter_grid` keeps, under each
  row of pictures, only the 24 lines (on the 480-line grid) that keep the
  frame of a picture and its button's area clear of the next row's and of
  BACK, instead of the label's 56 and more. The rows and columns are where
  they were. Where the rows' height limits the pictures they grow (4 a
  page: 189 x 126 instead of 141 x 94; 5 and 6: 168 x 112 instead of
  141 x 94; 9 to 12: 114 x 76 instead of 66 x 44). One to three, seven and
  eight a page are as wide as their columns let them be already and keep
  their size; the cap of a picture's width at a column more than there are
  was kept, as it is the layout's choice and not the labels'.
* **The selection shows on the picture.** A button with a thumbnail and no
  label lights up with the frame round its picture (`menu._layout`), on the
  DVD, the Blu-ray (its IG buttons are the same shapes) and the web
  version. `label_frame` is about frames round labels and is not used, nor
  are `label_size`, `label_format` and `label_align`. Labels off with
  `label_frame: "none"` would leave nothing showing which chapter is
  selected; it is not refused (the two can come from different places: the
  disc's `label_frame` and a title's `labels`, and refusing would make the
  person set a frame for labels that are not there), but the frame round
  the picture is drawn all the same and the check warns where the
  `label_frame` is.
* **Converted** (§368), such a page becomes picture buttons with no
  `label`, highlight `frame`. An ordinary menu's button with a thumbnail
  and no label now lights up the same way; before, the schema refused it
  (a button needed a `label`, an `image` or a `highlight_image`; a
  `thumbnail` is now enough) and the layout stopped on its empty label
  (`label_off_menu`). The schema's `label` says so.
* **The app**: *Labels under the pictures* (*サムネイルの下にラベルを付ける*)
  in the title's chapter-menu settings, above the label size; unticked, the
  label format, size, position and frame are greyed. Ticked is no key (or
  `labels: true` when the disc's is false).

The CLI and MCP read and write the project file, which takes the key (the
schema's two copies stay the same); the contract is unchanged. Tests:
`tests/test_cm_labels_389.py` (the grid, the project, the highlight
shapes on DVD and Blu-ray, a DVD built without labels, conversion, the app's
box).

## 390. 1.6.20: labels off, subtitles in groups, the reference outputs

1.6.20 carries §387–§389: the reference outputs and per-layer timings that
any rewritten layer must match (§387, phase 0 of `docs/ROADMAP.md`),
subtitle text drawn many cues to an ffmpeg run (§388), and a chapter menu
without labels (§389), asked for by a person authoring a stage recording.
The branches touch different code; they were merged as they are, with the
DECISIONS sections kept in order. The release also carries 1.6.19's last
fixes (§386), as the branch was made before 1.6.19 was merged.

The macOS answers of `tests/golden/manifest.json` (§387) come from the
first macOS CI run of this release (the `golden-builds-macos` artifact,
`python tools/golden.py merge`); until they are merged, the Mac's test of the
builds against the manifest has nothing to compare with and compares
nothing, as §387 planned (the two builds there are still compared with
each other).

The release also takes vtskit 0.7.1 (`tools/vendor.py vtskit --pypi
0.7.1`): its program-stream reader reads the packs in blocks and finds
start codes with one search, which made writing a 4-minute test title
about 36% faster (2.9 s to 1.85 s on a 4-core Linux test machine). The files it
writes are the same, byte for byte: vtskit's own suite compares 294 files
by digest, and the reference outputs of §387 still match.
`tests/test_vendor.py` now asks for 0.7.1 at least.

## 391. 1.6.21: udfkit 0.3.2, and the reference outputs fixed on the version

udfkit 0.3.2 fixes the Blu-ray image's Logical Volume Integrity Descriptor:
its table of partition sizes (ECMA-167 3/10.10) said the physical partition
was 0 blocks long, as the free-space entries were written two words at a
time and the second overwrote the first size. The Rust port of udfkit found
it while matching the Python bytes. Only that descriptor changes (the size,
its checksum and CRC); the files on the disc are the same. oncemore takes
the release with `tools/vendor.py udfkit --pypi 0.3.2`, and
`tests/test_vendor.py` asks for 0.3.2 at least.

Recording the reference outputs again (§387) showed that the test disc's
menu prints oncemore's version, so every release would change the
`testdisc-dvd` answers by its number alone, and the Linux answers already
did not match 1.6.20. The harness now fixes that version (`FIXED_VERSION`
in `tools/golden.py`, as it fixes the ISO's date); the disc people burn
still shows the real version. The Linux answers are recorded again; the
macOS answers are dropped and merged again from this release's macOS CI
run, as in §390.

## 392. 1.6.22: vtskit 0.7.2, subtitle units of any size

The Rust port of vtskit found that a DVD subtitle unit whose last pack
would leave 1 to 5 bytes free stopped the build (units of 2014 to 2018 and
4038 to 4042 bytes): the padding packet that fills a pack needs 6 bytes at
least, so `spu.insert` raised "no room for the padding packet" and
`subtitles._packets` a `struct.error`. vtskit 0.7.2 puts such a gap into the
packet's PES header as stuffing bytes (0xFF, counted in the header data
length, as MPEG-2 allows), which is what spumux was observed to do; a gap
of 6 bytes or more keeps its padding packet as before, so every other unit
is written byte for byte as in 0.7.1. oncemore takes the release with
`tools/vendor.py vtskit --pypi 0.7.2`; `tests/test_vendor.py` asks for 0.7.2
at least and inserts units of every size round one and two packs, which
fails with 0.7.1.

In oncemore the gap could stop a build only through a DVD menu's highlight
picture (vtskit's `titleset` puts it in with `spu.insert`): subtitles have
avoided it since §197 by making such a cue one line taller. That line
stays, so every subtitle stream is written as before; the test of §197
now checks that vtskit packs the short unit itself (`spu.packs`, which
replaces the private `subtitles._packets` it called).

## 393. How the selected chapter is shown, one setting, with a line

The person who asked for labels off (§389) also asked whether the frame
round the thumbnails can go. With labels it could (`label_frame: "none"`,
the label's letters lit), but without labels the frame round the picture
was the only thing left to show the selection, so it stayed whatever was
asked. In the app the frames were *Frame round the labels*, greyed with the
labels off, which said nothing about why.

What a DVD and a Blu-ray highlight can show: the DVD's is a subpicture with
four colours, one of them the highlight's; the Blu-ray's IG buttons are
pictures of each state made from the same shapes (`menu._layout`'s rects,
frames and masks). Anything drawn in the highlight colour over the
button's area shows on both; a tint over the whole picture would need a
see-through highlight colour, which the menus share with BACK, PREV and NEXT
and which is opaque by default, so it is not offered. A line is.

* **`auto_chapter_menu.selection`**: `"frame"` (default) is what it was;
  `"line"` draws a line under each picture, as wide as it, 2 under it and
  4 high on the 480-line grid (`project.LINE_H`; 9 on a Blu-ray's 1080,
  as its menus are scaled), in the highlight colour (and in
  `normal_color` for the others, as a frame would be), and no frame round
  the picture or the label; `label_frame` is not used. With labels it sits
  in the 8 between the picture and its label, so it needs no room of its
  own and the grid is the same. The line is the button's drawn highlight
  (`highlight: "drawn"` with a `HighlightArea`), which the DVD, the Blu-ray
  (`bdmenu.scale_menu` scales the area) and the web version already draw,
  so no new kind of highlight was made; the button's area is the line's,
  and the remote's moves between lines are the same grid. A converted menu
  (§368) writes the line as the button's `highlight_area`, and its menu is
  the same as the chapter menu's.
* **Nothing at all** is still not a choice without labels: nothing could
  show the selection. `label_frame: "none"` with labels off keeps §389's
  frame and warning, which now names `"selection": "line"` for no frame.
* **Existing projects** have no `selection`, and their menus are the same
  as before: the buttons, their highlights and the layout are not changed
  by the key's absence (the test compares a menu with and without
  `selection: "frame"`).
* **The app**: one setting, *How the selected chapter is shown*
  (*選んでいるチャプターの示し方*), takes the place of *Frame round the
  labels*. With labels: *Frames (automatic)*, *Frames round the picture and
  the label, every label's as high*, *... each fitted to its label*, *The
  label changes colour, no frame* (label_frame's values) and *A line under
  the picture, no frame* (`selection`). Without labels it is not greyed:
  *A frame round the picture* or the line, and the choices for labels stay
  in the list, disabled, saying "(needs labels)"; the hint under it says
  why, and a label frame chosen before is said to be kept for when the
  labels are back. The hint changes with the choice. The preview is the
  menu built from the project, so it follows at once.

**The Project panel drawn in place.** The app tests on CI (Ubuntu) once
found a title's name in the Project panel with no box:
`test_hunt_170`'s narrow panel got the name, and the next moment it was
gone. About a second after a project opens, the durations of its videos
come in and `renderSidebar` drew the whole panel again with `innerHTML`,
so every row became a new element; one found just before (by a test, or
the row under a person's pointer) was then no longer in the page. This is
on main as well, and timing decides whether a test sees it. `renderSidebar`
now puts its HTML in place with `morphInto`: an element still there (the
same tag, `data-view`, `data-id`, `data-media` and `id`) is kept and only
its attributes and text change, the rest is replaced; the handlers are
set again after it, as before (all are `on...` properties, so none is set
twice). Test: `tests/test_sidebar_393.py` (a row's element is the same
after the panel is drawn again with a duration, and shows it).

The CLI and MCP read and write the project file, which takes the key (the
schema's two copies stay the same); the contract is unchanged. Tests:
`tests/test_cm_selection_393.py` (the project, the shapes on DVD and
Blu-ray, a DVD built with the line and its highlight picture, conversion,
the old output unchanged, the app's setting).

## 394. 1.6.23: vtskit 0.7.3 and bdmvkit 0.11.2, clear errors

Porting vtskit and bdmvkit to Rust ran every function with input outside
what oncemore sends, and found places where the Python libraries failed
with Python's own errors (TypeError, struct.error, OverflowError,
IndexError) or, in a few cases, wrote a wrong value without a word: a
jump through the video manager into another title set's chapter 256 or
higher carried the chapter in one byte and arrived elsewhere. vtskit 0.7.3
and bdmvkit 0.11.2 refuse such input with VtsError / their own error that
names the value; their tests feed each case. Input that was accepted
before is written byte for byte as before: `tools/golden.py check` matches
all ten fixtures with both releases. oncemore takes them with
`tools/vendor.py`; `tests/test_vendor.py` asks for 0.7.3 and 0.11.2 at
least. oncemore's own scripts already read `||` and `&&` as `or` and `and`
before vtskit sees them, so 0.7.3 reading them too changes nothing here.

bdmvkit 0.11.2 also stops its own `encode_menu` hanging on a menu
picture ffmpeg cannot decode (it decodes one frame first). oncemore draws
and encodes its Blu-ray menus itself (`bdmenu.encode_menu`) and does not
call that function, so this changes nothing here.

The web player's still-menu tests (`tests/test_web_still.py`) now pause
Playwright's clock once the player has opened. `clock.install()` leaves
the fake clock running with real time, so on a slow machine the time
between two steps could pass a 3-second hold and the menu timed out early
(1.6.23's first CI run on Ubuntu). With the clock paused, it moves only by
`run_for`. Adding a 0.3 s pause between two steps made the test fail
before this change and pass after it.

## 395. 1.6.24: bdmvkit 0.11.3, udfkit 0.3.3 and dvdcc 0.2.2

The three libraries fixed findings left open on their pull requests and
ported the rest of their options to Rust (their `rust/` folders, not used by
oncemore yet). What changes in their Python code, and what it means here:

* **dvdcc 0.2.2** reports a picture in an image script as a problem of its
  own (`check()` kind `image`), so `from_cues` gives a note for it: "cue N at
  T: is a picture (NAME), not text: no caption is sent". oncemore had added
  the same note itself since §217, because dvdcc 0.2.1 gave none, so with
  0.2.2 every picture was named twice. `captions.load` now returns dvdcc's
  notes as they are; `test_captions.test_picture_cue_named` asks for exactly
  one note a picture and fails with oncemore's old note added. The note's
  words are dvdcc's now. dvdcc 0.2.2 also takes a one-shot iterable in
  `from_cues` (oncemore passes a list) and removes a ruby reading (`<rt>`)
  that runs over lines from the caption's text.
* **udfkit 0.3.3** changes its checksum sidecars (GNU escaping for a name
  with a newline or a backslash, clear errors for a sidecar it cannot write
  or read). oncemore does not call `udfkit.manifest`, so nothing changes
  here.
* **bdmvkit 0.11.3** checks the JSON types of its `disc.json` and adds a
  forced subtitle track to it. oncemore does not read or write `disc.json`
  (it calls bdmvkit's modules directly), so nothing changes here.

`tests/test_vendor.py` asks for these versions at least and fails with the
old copies. `tools/golden.py check` matches all fixtures.

**Two settings saved at once.** This release's first CI run on Ubuntu
failed `test_job_control.test_pause_button_and_preferences`: the encoder
threads and lower priority, changed one right after the other in
Preferences, did not both reach `settings.json`. Each change sends its own
request, the server answers requests on threads, and each setter read the
file, changed its key and wrote the file back (through one temp file), so
the second write could carry the old value of the first key. The setters
in `settings.py` (and `update_prefs`) now take one lock, so changes are
made one after the other. `tests/test_settings_together_395.py` makes the
file slow to read and changes two settings, and two preferences, on two
threads; both tests failed before the lock and pass with it.

The same test also read the running job's priority as soon as the setting
was saved, before the server lowers the job; it now waits for both (the
same change as in §396's pull request).

## 396. Rust port of the core, step 1

The first step of the move to Rust (phase 4): oncemore's pure calculations
are ported to Rust under `rust/`, beside the Python package, and proved
equal to it byte for byte. Nothing in `oncemore/` changes; the Python
package is still the one that runs and ships, and the app moves to the
Rust code only when all of oncemore is ported (it becomes 2.0.0 then, not
before). The crate (`oncemore-core`) uses the standard library only, has
`publish = false` (it will ship only inside the Mac app) and is laid out as
bdmvkit's and vtskit's ports are.

**Which modules are pure calculation.** Outside `_vendor/` and `gui/`, a
module counts when it runs no program (no subprocess, nothing of `tools`)
and opens a file three times at most. Ranked by how many modules and tests
import it: `project` (136; its functions, not yet `build_project`),
`errors` (130), `png4` (16), `author` (14), `simulate` (13), `schemalite`
(13), `pulldown` (7), `graph` (7), `uops` (6), `navscript` (6),
`navigation` (4), `typeset`, `request`, `presets`, `namelist`,
`layerbreak`, `fontcheck` (3 each), `templates`, `splitdisc`, `space`,
`psd`, `lpcmfix`, `chapterfile` (2 each) and `encodepresets` (1).

**Ported in this step.**

| Module | Python lines | What |
|---|---|---|
| `errors` | 63 | `issue`, `coded`, the exit codes |
| `uops` | 59 | the DVD and Blu-ray masks |
| `navigation` | 87 | up, down, left, right between buttons |
| `schemalite` | 145 | the whole validator, every keyword, the same messages in the same order |
| `navscript` | 570 | reading and refusing a script, its variables and actions, `expand`, `run` |
| `typeset` | 109 | `wrap`, `wide` |
| `project` (part) | about 400 of 2903 | `parse_time`, `format_time`, `gop_limits`, `keyframe_plan`, `frame_at`, `thumb_time`, `chapter_points`, `parse_bitrate`, `parse_action`, `page_id`, the limits of each format, `input_limits`, `clip_starts`, `source_at`, `button_times`, `button_stretches`, `one_line`, `_picture_label`, `safe_margin`, `nav_row`, `heading_y`, `chapter_grid` |

What Python itself does is ported with them (`rust/src/py.rs`,
`json.rs`, `regex.rs`, `unicode.rs`): `json.load` (ints of any size, NaN
and Infinity, a repeated key keeping its first place), `json.dumps`,
`repr()` of floats and strings, `int()` of a string (digits of every
script, `_`, the 4300-digit limit), `round()` half to even and `round(x,
6)`, Python's `==` and `<` between ints and floats, and the few regular
expressions used (a backtracking matcher, so the same strings match;
`\d`, `\w` and `\s` are Unicode's, from tables `rust/tools/unicode_tables.py`
writes from Python).

**How parity is checked.** `tests/test_rust_parity.py` builds the Rust
driver (`oncemore-core parity CASES.json`) and runs it and
`tests/rust_parity_cli.py`, which calls oncemore's own functions, on the
same cases, and compares their output as bytes: one line a case, the
result as JSON or the exception's class and message, so a refusal must
use the same words. `tests/rust_parity_cases.py` makes 10,238 cases, the
same every time: the example projects, projects made from the schema
itself and projects broken a key at a time (wrong types, NaN, infinities,
huge ints, unknown keys), small schemas for each keyword; every script in
the navscript tests, 700 made from its grammar and 500 of random tokens,
each run in the simulator; times, frames and layouts at their edges.
Without cargo the test is skipped; CI installs a Rust toolchain on Ubuntu
and macOS and runs it on its own first, failing on any skip. It passes
with Python 3.11, 3.12 and 3.13. `python rust/tools/bench.py` times both:
on a 4-core Linux machine the cases took 0.84 s of Python and 0.35 s of
Rust (each less its start, 0.13 s and 0.002 s), most of Rust's in reading
and writing the cases' JSON.

**Two faults of the Python code** were found and ported as they are (the
port matches; fixing them is for a change of its own, with its test):

* A project with an integer too large for a float in a number's place
  (`"thumbnail_offset": 1` followed by 400 zeros) stops `oncemore validate`
  with a traceback, `OverflowError: int too large to convert to float`,
  from `schemalite.validate`'s `math.isfinite`, instead of saying what is
  wrong.
* A script with a number of more than 4300 digits (`$x = 111…1;`) stops it
  with `ValueError: Exceeds the limit (4300 digits) for integer string
  conversion`: `navscript` reads the number with `int()`, and
  `project.build_project` catches only `ScriptError`.

Both were fixed in 1.6.25 (§397, §407), and the Rust now follows the fix:
`schemalite` names such an integer as too large, and `navscript` refuses a
number of more than five digits (and an `s` parameter of more than two)
before reading it, with §397's words; `parse_time`, `parse_bitrate`,
`parse_action` and `format_time` follow §397 too, and the cases have more
of these numbers (10,323 cases now).

**What is not ported.** The rest of the list: `build_project` and the
model of `project` (the largest piece, and what most of the rest needs),
`png4` (its deflate must give zlib's bytes), `author`, `simulate`, `graph`,
`pulldown`, `request`, `presets`, `namelist`, `layerbreak`, `fontcheck`,
`templates`, `splitdisc`, `space`, `psd`, `lpcmfix`, `chapterfile`,
`encodepresets`, and `project`'s label fitting (which measures with the
menu font). The Rust JSON reader does not take a lone surrogate (`"\ud800"`),
which Python's does; the cases have none.

`tests/test_job_control.test_pause_button_and_preferences` now waits until
the running job is lowered, not only until the setting is saved. The server
saves `low_priority` and then lowers the running job, and the test read the
job between the two (this pull request's first CI run on Ubuntu). A 0.5 s
pause between the two steps in the server made it fail every time before
this change and pass after it.

## 397. Numbers too large: a validation error, never a crash

The Rust port of the core found two inputs that stopped `oncemore validate`
with a traceback (exit code 1) instead of the usual list of problems (exit
code 2). `disc.thumbnail_offset` set to `1` followed by 400 zeros, a JSON
integer, reached `math.isfinite` in `schemalite.validate`, which raised
`OverflowError: int too large to convert to float`. A navigation script
`$x = 1111…; play stop;` with 4301 digits reached `int()` in
`navscript._tokens`, which raised Python's `ValueError` for integers of more
than 4300 digits (`sys.get_int_max_str_digits`); `build_project` only takes
`ScriptError`.

The rule is §310's: refuse only what the format or the machine cannot hold,
with the format's own range where it has one.

* **The machine's range.** JSON puts no limit on an integer, but what reads
  a project (Python's `float()` in `project.py`, and the Rust port) keeps a
  number as a 64-bit float, about ±1.8e308. `schemalite.validate` now says
  an integer beyond it is *too large* before anything else is checked
  (`schemalite.TOO_LARGE`), for every number of the schema, so `minimum`,
  `maximum` and the builder's `float()` calls never see one: a schema
  problem stops `build_project` before the builder runs. An integer that a
  float holds is checked as before (`2**64` in an integer field is still
  taken). The message: `disc.thumbnail_offset: too large: a number is at most
  about 1.8e308 and at least about -1.8e308 (what a 64-bit floating-point
  number holds)`.
* **More digits than Python reads.** `json.load` raises the same
  `ValueError` for an integer of more than 4300 digits, before any check.
  `schemalite.loads` reads with a `parse_int` that keeps such a number as
  its digits (`_Long`), and `long_numbers` names each; `project.read_json`,
  `request.read_request` and the app's request body (`server.body_json`)
  refuse the file or the request with them (code `schema_invalid`, exit
  code 2; 422 from the app), and the data is never used. The message ends
  `; this one has 5001 digits`.
* **A script's numbers.** A register holds 16 bits, so a number written in
  a script is 0 to 65535, as `term` said before; one of more than five
  digits (leading zeros aside) is now refused in `_tokens` without `int()`:
  `scripts.s1: 1111111111… (4301 digits) is not 0 to 65535: a DVD register
  holds 16 bits`. `s` and a number of any length is refused the same way
  (`the player's parameters are s0 to s23`), where `int()` raised too.
* **Strings that hold numbers.** A time string (`"1"` and 400 zeros) and a
  bitrate string (`"999…M"`) match the schema's patterns and became
  infinity in `float()`; a time then raised `OverflowError` in
  `format_time`, a bitrate in `parse_bitrate`. Both now say `invalid time
  '…': too large for a number of seconds` / `invalid bitrate '…': too large`
  for that field (the builder's new `bitrate()` records it; the times
  already were). `format_time` also takes a finite time near 1.8e308,
  whose milliseconds overflow.
* **Numbers in ids.** `chapter:<title>:<n>` and a playlist's `<title>:<a>-<b>`
  read `n` with `int()`; no format has a chapter past 999, so an action's
  number of more than four digits is taken as 10000 (refused as `title 't1'
  has only 3 chapters`) and a playlist's of more than three is refused as
  `a title has at most 999 chapters`.
* **A chapter menu size that does not fit.** A `nav_size` of 1e308 already
  got the "do not fit" error, but the menu was then laid out with it, and its
  label measured infinite (`math.ceil`). After that error the menu is made
  with the default sizes, only to find further problems.

What else was looked at: every `int()` and `float()` on a project value in
`project.py` (all after the schema, so covered by the first point; the
string ones are above); `encodepresets.check` (its `parse_bitrate` now
raises a `ValueError` it already reports); the app's server, whose `check()`
promised never to raise and did, and whose request body raised "bad request:
Exceeds the limit" (the test saves and validates such a project through it);
the MCP server, which answers a line it cannot read with JSON-RPC's parse
error and otherwise goes through `build_project`; and the command line's exit
code (2, the test runs it). A finite but huge value that passes the checks
(an `in` of 1e300 seconds) is left to the checks against the source, as
before.

Tests: `tests/test_huge_numbers_397.py`.

## 398. Rust port of the core, step 2

The second step of the move to Rust (§396): `lpcmfix`, which the owner
asked for first, and then `project.build_project`, the project model every
other part reads, are ported to `rust/` and proved equal to the Python
code. As in step 1 nothing in `oncemore/` changes, there is no version
bump, and the crate stays std-only and unpublished. (§397 is the fix for
huge numbers on its own branch; this entry follows it.)

**Ported in this step.**

| Python | Lines | Rust |
|---|---|---|
| `lpcmfix` | 115 (all) | `lpcmfix.rs`: `fix_buffer`, `fix_file` |
| `project`: `build_project` and `_Builder` | 1571 | `build.rs` |
| `project`: the model (`Disc` to `Project`, its properties) | 543 | `model.rs` |
| `project`: label fitting, `_chapter_label`, `_page_format_ok`, `normalize_label`, `disc_name`, `is_image` | about 230 | `labels.rs`, `build.rs` |
| `silencechapters`: `_width`, `_cut_to`, `right_to_left`, `ellipsized`, `_fit` | about 80 | `labels.rs` |
| `fontfaces.Font`: `offsets`, `cut_widths` (the measuring, not the reading of a font file) | about 50 | `labels.rs` |
| `author`: the registers (`button_reg` to `script_registers`), `end_chapters` | about 90 | `author.rs` |
| `slideshow`: `Slide`, `Slideshow` (`starts`, `fade`, `music`) | about 60 | `model.rs` |
| `subtitles`: `TIMECODE`, `timecode_seconds` | about 20 | `subtitles.rs` |
| Python's `str.format` for an int (`label_format`, `page_format`) | | `pyfmt.rs` |

With step 1's 400 lines, `project.py` is ported but for what reads files
(`read_json`, `load_project`, `load_schema`, `resolve_project_path`).

**The seam for files and tools.** A build asks the computer four things:
whether a file (or a folder, for `rom_files`) is there, what `~` is, the
menu font that generated chapter labels are measured with (`_label_font`,
which reads the font file), and where a slideshow's video is in the cache
(`slideshow.output_path`, a hash of slideshow.py's code and the pictures'
sizes and times). In Rust these go through a trait, `build::Host`; the
build itself does nothing else outside. A parity case gives both sides the
same answers as data: `path` (the project file), `files` and `dirs` (the
paths, as `_Builder.file` makes them, that are a file or a folder),
`every_file`, `home`, `font` (none, which is
`silencechapters`' estimate, or a recorded font: units per em, the
advance of each character, kerned pairs, ascender and descender, line
height), `check_files`, `slots`, `fmt`, and `float_sum`.
`tests/rust_parity_cli.py` puts them in place of `project.os`,
`project._label_font` and `slideshow.output_path` for the one call (a
`fontfaces.Font` subclass whose own `offsets` and `cut_widths` measure
with the recorded numbers); the Rust driver implements `Host` with them.
The slideshow's path is the host's, so both write
`slideshow:<folder>:<slides>:<standard>:<aspect>`. ffprobe is not asked:
`build_project` reads no media (the build's inspection does, later).
`float_sum` is there because Python 3.12 made `sum()` of floats
compensated (Neumaier) where 3.11 adds plainly; labels are measured with
`sum()`, and the Rust side does what the Python that made the cases does.

**Parity.** The build's result is compared whole: the model with every
field (as `dataclasses.fields` orders them; scripts as `repr`), what the
build reads off it (the disc's size, rate, aspect and capacity, each
title's bit rates and chapter points, titlesets, `actions`,
`entry_buttons`, `link_transitions`, the stream languages, every register
`author` hands out, `script_registers` with its `ValueError`,
`end_chapters`, the playlist states), and, for a project with problems,
`ProjectError`'s message, code and every issue in order. The cases
(`build` in `tests/rust_parity_cases.py`: 3479 builds, of which 1977
build, 1118 have problems, 382 fail the schema and 2 raise; and 544 calls
of the functions below):

* the example projects (basic and batch) with files missing, present,
  with the recorded font, built as a Blu-ray, as a project template;
* 932 projects that oncemore's own tests build, recorded by
  `rust/tools/record_projects.py --each` (it runs each test module that
  builds a project with `_Builder` watched, for at most 45 s each, and
  keeps the plain-JSON projects with the file facts the build saw, paths
  made `/p`, `/repo`, `/home/u`, `/t/<n>`) in
  `tests/rust_parity_projects.json`;
* three projects written for the port that use nearly every key (titles
  from clips, stills, a slideshow, a trim with in and out, buttons over the
  picture, captions, several audio and subtitle tracks, a menu with pages,
  hidden buttons, key-frame animation, a drawn highlight, a thumbnail,
  playlists, scripts; PAL with long chapter names in four scripts; a
  Blu-ray with DTS), one of them over the player's registers;
* 2500 of those mutated a key at a time from values of the same key
  elsewhere, ordinary values and actions (8 % of the ones the schema
  refuses are kept, for the schema's errors), with the facts drawn at
  random;
* `label_format` and `page_format` in every form `str.format` takes or
  refuses (nested specs, conversions, attributes, indexes), and builds
  that use the ones that raise; `normalize_label` and `disc_name` on
  every script; subtitle timecodes.

`lpcmfix` is compared on the bytes it leaves, in 244 cases on 172 program
streams: made with ffmpeg as `encode.audio_args` and `-f dvd` make them (16-bit with the
80- or 160-sample framing and without it, 24-bit `pcm_dvd`, 48 and
96 kHz, mono, stereo and 5.1, one with an MPEG-2 picture; 20-bit ones are
24-bit streams whose headers say 20, as ffmpeg writes no 20-bit LPCM),
each also cut short three ways, with headers changed six ways, with no PTS
on its first packet; packets holding more than 255 frames (Python's
`bytearray` raises `ValueError: byte must be in range(0, 256)`; the Rust
the same, after writing the chunks before it, as Python does), packets
made by hand in every format, noise with start codes in it, an empty file,
a missing one and a folder; read in chunks of 1 MiB and, for a third of
them, 1, 100, 3000, 2048, 4096 or 14336 bytes, 0, or all at once. Each
implementation fixes its own copy and the test compares the files
(`test_lpcmfix`; ffmpeg is installed on CI before the parity step).

All the parity cases, step 1's and these, are 14,531 (after 1.6.25's
merge, below), and 244 of
`lpcmfix`. They pass with Python 3.11, 3.12 and 3.13.

**Time** (a 4-core Linux machine, ffmpeg 6.1). `python rust/tools/bench.py`,
each less its start (0.14 s and 0.002 s): the build's 4208 cases took
10.05 s of Python and 1.62 s of Rust (6.2 times), much of Rust's in reading
the 6 MB of cases and writing the 46 MB of results; all 14,531 cases 10.38 s
and 1.84 s (measured again after 1.6.25's merge). `python rust/tools/bench.py --lpcm 60`, `fix_file` on
60-minute streams made as above (the file in the page cache; each
implementation on its own copy, the copies compared after):

| Stream | MB | Packets | Python s | Rust s |
|---|---|---|---|---|
| 24-bit 96 kHz stereo | 2113 | 1,031,642 | 3.83 | 1.89 |
| 24-bit 48 kHz stereo | 1056 | 515,821 | 2.19 | 0.39 |
| 16-bit 48 kHz stereo | 704 | 343,539 | 0.99 | 0.21 |

lpcmfix reads and writes the whole file, so the disk sets the time at this
size; in Python each packet costs 2 to 3.5 µs more.

**Python faults found** (ported as they are, not fixed here):

* `auto_chapter_menu.label_format` (or `disc.chapter_menu`'s) `"{n[0]}"`
  stops the build with `TypeError: 'int' object is not subscriptable`
  and `"{n.foo}"` with `AttributeError: 'int' object has no attribute
  'foo'`: `_chapter_label` catches `KeyError`, `IndexError` and
  `ValueError` only (`_page_format_ok` catches `TypeError` too, so a
  `page_format` is refused properly). `"{n.bit_length}"` is taken and
  puts `<built-in method bit_length of int object at 0x…>`, an address
  that changes every run, into each label (Rust says NotPorted there).
* `"{n:{n}}"` makes the label as wide as the chapter's number (a chapter
  999 label is 999 characters), and `"{n:{n}{n}}"` 11 to 999999 wide; at
  1234567 Python raises `MemoryError`. Harmless at real chapter counts,
  but nothing limits it.

Both were fixed in 1.6.25 (§399, §407), and the Rust now follows the fix:
`pyfmt::fill_label` fills a label as `project.fill_label` does (through
`string.Formatter`, whose nesting goes a level deeper than `str.format`'s),
refusing a field that reaches into `n`, a conversion other than `!r`, `!s`
and `!a`, a spec that does not suit the value and one asking for more than
1920 characters with `LabelFormatError`, which the build says as a problem
of `label_format` and then uses `"Chapter {n}"`.

**Where Rust must follow §397 once it is merged** (done when 1.6.25 was
merged into this branch: every item below is ported, with §397's cases and
more for the builder's bit rates, playlist items and menu sizes). The model keeps an
integer in 64 bits; past that a Rust build raises `NotPorted` where Python
goes on (the cases keep their numbers within 64 bits; a project with
2**64 in an integer field is a Python-only case for now). After §397:
`schemalite` must refuse an integer beyond a float's range with
`TOO_LARGE`'s message (step 1's port raises `OverflowError` as Python did);
`navscript` must refuse a number of more than five digits with §397's
words; the builder's `bitrate()` and the time strings that overflow must
say "too large"; a chapter action's number of more than four digits is
taken as 10000 and a playlist item's of more than three refused (Rust's
`playlist_item` raises `NotPorted` past 64 bits today); and after the
chapter menu's "do not fit" error the menu is laid out with the default
sizes. Each comes with the cases §397 adds.

**What is not ported.** `simulate`, `graph`, `request`, `pulldown`,
`presets`, `png4`, `namelist`, `layerbreak`, `fontcheck`, `templates`,
`splitdisc`, `space`, `psd`, `chapterfile`, `encodepresets`, the rest of
`author` (the command text), reading a font file (`fontfaces` beyond
measuring), and `project`'s file reading. Python's `str.format` is ported
for ints only.

## 399. label_format: a field of n with an ordinary format spec

Porting `project._chapter_label` to Rust found three things the
`auto_chapter_menu.label_format` of a project let through. `str.format`
reaches into its values: `"{n[0]}"` stopped `build_project` with a
`TypeError` and `"{n.foo}"` with an `AttributeError` (only `KeyError`,
`IndexError` and `ValueError` were caught), and `"{n.bit_length}"` put
`<built-in method bit_length of int object at 0x…>`, an address that changes
every run, into every label. And a nested width has no end: `"{n:{n}}"`
pads chapter 999 to 999 characters, and `"{n:{n}{n}}"` with n = 1234567 asks
for 12345671234567 and raises `MemoryError`. The menu of names'
`--menu-option label_format` (`silencechapters`) had the same holes, as it
checked a format with `n=1` and filled it in later with `str.format`.

* **One way to fill a label**: `project.fill_label(fmt, n=..., name=...)`, a
  `string.Formatter` that takes each field as it is (`{n}`, `{n!r}`) or with
  a format spec (`{n:02d}`, `{n:>3}`, `{name:.4}`). It raises
  `LabelFormatError` for a field that reaches into a value (`.` or `[...]`,
  looked for in the whole format, nested specs too, before anything is
  filled in), a spec or conversion the value does not take (`{n:q}`,
  `{n!x}`), and a width or precision over `LABEL_FIELD_MAX`; the spec is
  checked after a nested field is filled in and before `format` is called,
  so nothing is allocated for it. A field of another name, `{}` and broken
  braces raise as `str.format` does.
* **The bound, 1920**: the widest menu is a Blu-ray's, 1920 pixels, and a
  character takes a pixel at least, so a field padded or cut to more
  characters could never be shown whole; up to it the label is drawn and cut
  short with "..." as any long label is, so `"{n:{n}}"` still works
  for every chapter a disc can have. Any number in the spec above it is
  refused (a fill character is one character, so it cannot be mistaken for
  one). It is a safety bound, not a style one: 1920 characters for each of
  999 chapters is nothing to hold.
* **The project**: `_chapter_label` keeps its fallback for other braces
  (`"{foo} {n}"` is `"{foo} 3"`, `"Chapter {}"` stays, `tests/test_review_fixes`),
  so every format that made a label before makes the same one. A
  `LabelFormatError` is a problem at `titles[i].auto_chapter_menu.label_format`
  (or `disc.chapter_menu.label_format` when the disc gives it, §376), said
  with the chapter whose number it failed for, as `page_format`'s are. Every
  chapter's number is tried, whether the chapter has a name or not, as a
  nested width grows with the number. `{n:q}` used to come out as the
  letters `{n:q}`; it is now a problem, as it is in the menu of names.
* **The menu of names**: the option is checked with `fill_label(n=1,
  name="x")` as before, so `{n.x}`, `{name[0]}` and too wide a field are
  refused when the options are read; the labels are filled in with it too,
  and one that fails for a later number (`{n:{n}{n}}` from 20 on) stops with
  the same `menu option label_format` message, not a traceback.
* **The app** does not check `label_format` itself: the chapter menu's field
  is the project's, checked when the project is, and the menu of names sends
  the option to the same `menu_options`; the format the app reads back from
  a list already made (`nlMenuOptions`) only ever has `{n}`, `{n:0Nd}` and
  `{name}`. The CLI and MCP pass the option and the project file through.

The schema's description says the same in both copies; the contract is
unchanged. Test: `tests/test_label_format_399.py`.

## 400. Rust port of the core, step 3

The third step of the move to Rust (§396, §398), on the same terms:
nothing in `oncemore/` changes, there is no version bump, the crate stays
std-only and unpublished, and every function ported is proved equal to
the Python code by the parity cases, Python's current behaviour copied
with its faults (listed below, not fixed here). (§399 is another open
change on its own branch; this entry follows it.)

**Ported in this step.**

| Python | Lines | Rust |
|---|---|---|
| `author`: the command text (`button_command` to `build_xml`, the playlist states, the dvdauthor XML) | about 690 | `author.rs` |
| `simulate` | 541 (all) | `simulate.rs`, with Python's `random` (Mersenne Twister, `seed`, `randint`) in `pyrandom.rs` |
| `graph` | 219 (all) | `graph.rs` |
| `request`: `read_request`, `to_project`, `token`, `confirmed`, `expected_chapters` | about 165 (not `dvd_chapters`) | `request.rs`, `pyjson.rs` (where and why `json.loads` refuses a text), `sha256.rs` |
| `pulldown` | 165 (all) | `pulldown.rs` |
| `templates` | 182 (all) | `templates.rs` |
| `encodepresets`: `settings_of`, `check`, `document` | about 60 (not the library's files) | `encodepresets.rs` |
| `presets` (with `projecttemplates.slots`) | 193 (all) | `presets.rs` (the presets' data as JSON) |
| `chapterfile`: `decode` (UTF-8, UTF-16), `detect`, the text and OGM forms, `parse`, `keep_frame`, `clock`, `write` (all three forms), `entries` | about 185 (not reading XML, not Shift_JIS, not `fps_of`) | `chapterfile.rs` |
| `layerbreak`: `chapter_cells`, `vts_bases`, `chapters`, `problem`, `needed`, `pick` | about 145 (not reading an ISO image) | `layerbreak.rs` |
| `space` | 72 (all) | `space.rs` |

**The seam.** `build::Host` gains what these ask of the computer: a
file's bytes and its size and modification time (`request`'s token), a
folder's device and the free space on its disk (`space`). `build::Disk`
answers from the real files (std has no `statvfs`, so its free space is
"not known", which `space.check` skips as Python skips a disk it cannot
ask). The request cases write real files, each case in its own folder
and every file with the same modification time (1,700,000,000.123456789
s), so both sides hash the same; `space` is given made-up disks, and
`pulldown` and `presets.new` work on their own copies (`{impl}`), the
files they leave compared by SHA-256 or text.

**Python's own words.** `read_request` puts `json.loads`'s message in its
error with the line and column, so `pyjson.rs` follows CPython's scanner
(`_json.c`'s order of checks, positions in characters, universal
newlines, the BOM `utf-8-sig` strips and the one it leaves), including
where 3.13 differs from 3.11 and 3.12 (the trailing comma it names, the
`\uXXXX` escape at the end of the text); a case carries the Python minor
version that made it. A JSON int of more than 4300 digits raises
`ValueError` as `int()` does. `struct.unpack_from`'s and indexing's
messages (also at negative offsets) are those of `layerbreak` on broken
IFO files. Python's `str.upper` and `str.lower` come from tables made by
`rust/tools/unicode_tables.py`, as do `isdigit` and the East Asian width.

**Parity.** 25,109 new cases (all: 39,230, and lpcmfix's 244), 0
differences with Python 3.11, 3.12 and 3.13 (after 1.6.25 was merged in,
below: 39,637 in all, with `simulate` 4424, `request` 413, `chapterfile`
2729 and `author` 3544):

| Module | Cases | What |
|---|---|---|
| `author` | 3509 | every built project of `build` and variants (first play, playlists, loops, scripts, cross-titleset ends): the XML or its error, and each action as a menu, button, end and title-button command |
| `simulate` | 4379 | 5 to 30 keys pressed on 2796 different projects (`build`'s and the variants), the state after each and what is on screen; scripts' `random` from the seed |
| `graph` | 3494 | nodes, edges, layout, what is reachable, the checks |
| `json` | 2510 | `json.loads` on texts and 2500 broken copies |
| `request` | 400 | request files read (schema problems, broken JSON, CRLF, two BOMs, none), the project, token and chapters, `confirmed` with no, a wrong and the right token |
| `pulldown` | 1214 (+8 with ffmpeg) | `soft_pulldown` on made-up elementary streams; both file functions on program streams cut anywhere, interlaced, broken, empty, and streams made with ffmpeg |
| `templates` | 2045 | every template on made-up projects (Japanese and other scripts, cut labels, no titles to eight) and refused ones |
| `encodepresets` | 3014 | settings of titles, every key with good and wrong values |
| `presets` | 314 | the list, each project, new projects written |
| `chapterfile` | 2720 | chapter files in both forms, broken ones, every line end; `clock` and `keep_frame` at six frame rates; UTF-8 and UTF-16 bytes |
| `layerbreak` | 700 | made-up IFO files of one to three titlesets, damaged ones, the break picked with and without moving VIDEO_TS |
| `space` | 810 | made-up disks, refusals and warnings; `gb` |

**Time** (a 4-core Linux machine, Python 3.13). `python rust/tools/bench.py`
(best of 3, each process's start included: 0.152 s and 0.002 s; measured
again after 1.6.25 was merged in):

| Module | Cases | Python s | Rust s | Ratio |
|---|---|---|---|---|
| `author` | 3544 | 12.80 | 2.71 | 4.7 |
| `simulate` | 4424 | 19.43 | 2.98 | 6.5 |
| `graph` | 3529 | 8.86 | 1.56 | 5.7 |
| `json` | 2510 | 0.164 | 0.009 | 18.4 |
| `request` | 413 | 1.67 | 0.55 | 3.0 |
| `pulldown` | 1214 | 0.515 | 0.159 | 3.2 |
| `templates` | 2045 | 0.259 | 0.076 | 3.4 |
| `encodepresets` | 3014 | 0.817 | 0.253 | 3.2 |
| `presets` | 314 | 0.279 | 0.070 | 4.0 |
| `chapterfile` | 2729 | 0.243 | 0.030 | 8.0 |
| `layerbreak` | 700 | 0.280 | 0.218 | 1.3 |
| `space` | 810 | 0.150 | 0.008 | 17.9 |
| all 39,637 cases, less start | | 54.65 | 10.67 | 5.1 |

The author, simulate and graph cases build their project first (as
`build` does, 4 to 5 times faster in Rust) and much of Rust's time is in
reading the cases and writing the results; request, pulldown, presets and
layerbreak spend theirs on files. `python rust/tools/bench.py --pulldown
20` (20-minute streams, 720x480 at 6 Mbit/s, the file copied first in
both, the copies compared after):

| Stream | MB | Pictures | Python s | Rust s | Ratio |
|---|---|---|---|---|---|
| film ES, `patch_file` | 683 | 28,773 | 1.69 | 1.29 | 1.3 |
| 29.97p PS, `progressive_program_stream` | 793 | 35,964 | 4.34 | 2.23 | 1.9 |

(Measured again after 1.6.25: `progressive_program_stream` now goes
through the stream twice, once to check it and once to change it, §401.)

pulldown's search for start codes is `bytes.find`, C in Python, so the
copy and the disk set most of either time.

**Python faults found** (ported as they are, not fixed here):

* `simulate`: the key `seek` without `:seconds` in a title raises
  `UnboundLocalError` (`arg` is read before it is set).
* `simulate`: `end` on a title whose end action plays the same title
  again never returns (the harness stops it after 10,000 chapters on one
  key, the same in both).
* `simulate`: `select:²` (a digit `isdigit` takes and `int` does not)
  raises `ValueError` from `int()`; the number key `²` is refused properly.
* `request`: a chapter time beyond a float's range (`10**400`) passes the
  schema (`minimum: 0`) and `to_project` raises `OverflowError`, not
  an `OncemoreError`; a request file that is not UTF-8, a folder in its
  place, or an int of more than 4300 digits in it also escape as
  `UnicodeDecodeError`, `IsADirectoryError` and `ValueError`.
* `pulldown.progressive_program_stream`: a stream that turns out broken
  halfway raises `ValueError` after the pictures before it were changed
  (the map keeps them), leaving the file half done; `patch_file` on an
  empty file raises `ValueError: cannot mmap an empty file`.
* `layerbreak.chapter_cells`: a program or cell number 0 reads the byte or
  the cell entry before its table instead of being refused, and a damaged
  IFO escapes as `struct.error`, `IndexError` or `KeyError`, not
  `OncemoreError`.

All of these were fixed in 1.6.25 (§397, §401, §407), and the Rust now
follows the fixes: `seek` alone and a seek to nan or inf are refused,
`end` stops when the title starts again as it did before (the state, less
its log, compared as `json.dumps` with sorted keys writes it), `select:`
takes decimal digits only; `read_request` reads ints of any length and
names those over 4300 digits, refuses a folder and a file that is not
UTF-8, and the schema now refuses an int beyond a float's range;
`progressive_program_stream` checks the whole stream before it changes a
byte and `patch_file` leaves an empty file as it is; `layerbreak` names a
program chain, program or cell out of its table and a damaged IFO. The
cases' IFO files now count their programs and cells (they had none, which
the new checks refuse), and more cases cover each fix; broken UTF-16
chapter files are refused as §405 says (they were `NotPorted`).

**What is not ported.** `splitdisc`, `namelist` (Unicode NFKC, the CSV
reader and reading a workbook), `fontcheck` and reading a font file
(`fontfaces` beyond measuring), `png4`, `psd`, `project`'s file reading,
reading Matroska chapter XML and Shift_JIS chapter files,
`request.dvd_chapters` and `layerbreak`'s ISO reading, and the encode presets'
library files. Python's `str.format` is still ported for ints only; no
module ported so far needs more.

## 401. Port findings: simulate, request, pulldown and layerbreak, oncemore errors

Porting oncemore to Rust ran these modules with input outside what they
are usually given, and found places where Python's own error escaped (a
traceback where oncemore says what is wrong), one that never returned, and
one that left a file half changed. The owner's rule on limits applies: none
of this limits what a person can make; each is a clear message, or what a
player does.

* **simulate.** The key `seek` with no `:seconds` reached the title's code
  with no number (`UnboundLocalError`); it is now refused as `seek: say
  where, as seek:<seconds into the title>`. `seek:inf` and `seek:nan` read
  as numbers and are refused the same way (no place in a title).
  `select:²` passed `str.isdigit` and failed in `int()` with a plain
  `ValueError` that the command line does not take; `_pick` asks
  `isdecimal`, so it is `no such button here`. `number:²` was already
  refused. `end` played chapters until another title or a menu came, so a
  title whose end plays it again (`end_action: "title:t1"` on t1, or a
  script) never returned. A player plays such a title on and on; `end` now
  stops the first time the title starts again in a state it was in before
  (every register the same, the state's JSON without the log), and the log
  says `title t1 plays again from chapter 1, as it did before: its end leads
  back to it, so a player plays it again and again`. A title played again a
  counted number of times by a script (a variable going up each time) is
  still played through to where it goes next, as before: its states
  differ. A script that draws `random(n)` can come back to a state it was
  in and leave later; `end` stops there, and pressing it again draws again.
* **request.** A request file that is not UTF-8 escaped as
  `UnicodeDecodeError`, a folder in its place as `IsADirectoryError` (on
  Windows `PermissionError`): now `<path>: not UTF-8 text; a build request
  is JSON written in UTF-8` (exit code 2, as invalid JSON) and `<path>: is a
  folder, not a build request file` (exit code 1, as a file not found), and
  any other read error names the file. A chapter time of `10**400` (a JSON
  integer no float holds) and an integer of more than 4,300 digits are
  §397's (PR #267, `schemalite.validate` and `schemalite.loads`, which
  `read_request` uses): they are not changed here. A finite time as large
  as 1.5e308 already reaches the project's checks.
* **pulldown.** `progressive_program_stream` changed the flags pack by pack
  while it read the packs, so a stream found broken halfway (`not a program
  stream at byte …`) was left with its first part changed and its second
  not. It now goes through the stream twice: once without a change, and only
  when that reaches the end (or finds the stream needs nothing) again,
  changing it. A broken stream is left byte for byte as it was, with an
  OncemoreError naming the file. The second pass reads the pack headers
  again; nothing is copied, as a feature-length stream would be by a
  temporary file. `patch_file` on an empty file raised `ValueError: cannot
  mmap an empty file`; it returns 0 pictures, as
  `progressive_program_stream` already did.
* **layerbreak.** Program chain, program and cell numbers in a VTS IFO
  count from 1. A 0 read the entry just before its table without a word,
  and a number past the table what follows it; each is now checked against
  its table (the number of program chains in the PGCIT, a program chain's
  programs and cells in its bytes 2 and 3, dvdinfo's pgc.html) and refused
  as `VTS_01_0.IFO is damaged: title 1 chapter 2 is program 0 of program
  chain 1, which has 2 (numbered from 1)`. A table that points past the end
  of the file (`struct.error`, `IndexError`), a titleset in VIDEO_TS.IFO's
  title table with no VTS_NN_0.IFO, no VIDEO_TS.IFO, and an ISO 9660
  directory record too short for its fields (`KeyError`, `IndexError`) are
  said the same way, naming the file. A disc oncemore builds has none of
  these; they come from an image made elsewhere, or damaged.

Nothing a disc is made of changes: `tools/golden.py check` matches every
reference output. Tests: `tests/test_port_bugs_401.py` (each case; End
on a title that loops, run with a time limit so that the old code fails
rather than hangs; a counted repeat still played through; the command line
says the simulate errors without a traceback).

The project file had the same two cases. `project.read_json` read a file
that is not UTF-8 (a project saved by hand in Shift_JIS) or a folder where
the project file should be with Python's own error: a traceback on the
command line. It now stops with `project_not_utf8` or `project_unreadable`
(the file named), which the app shows in English and Japanese like
`bad_json`. `TestProjectFile` in the same test file reads both, through
`read_json` and through `oncemore validate`.

## 402. Rust port of the core, step 4

Step 4 of the port (method A, §396): more of the core in Rust beside the
Python, which stays the code that runs and ships, each part proved equal
by `tests/test_rust_parity.py`. The patterns of steps 1 to 3 stand: the
standard library only, a crate that is not published, the computer asked
through real files the cases write (or the `build::Host` answers), and
Python's behaviour copied, faults included.

**Ported.**

* `namelist`: a name list from CSV (UTF-8 with or without a BOM, UTF-16,
  Shift_JIS; Python's `csv` reader, field limit included) or from a
  workbook (the active tab, hidden rows and sheets, shared and inline
  strings, readings left out, dates found by their number format), the
  heading found through NFKC, and the template written byte for byte.
  Under it, new to the crate: `zlib.rs` (zlib's deflate at levels 4 to 9,
  byte for byte, lazy matching on its hash chains, and inflate with zlib's
  error messages and `decompressobj`'s length limit), `zip.rs` (zipfile's
  reading with its errors and checks, overlapping entries included, and
  its writing), `xml.rs` (ElementTree on expat: the tree, namespaces, and
  every not-well-formed message with expat's line and column; DOCTYPE is
  refused as not ported, nothing oncemore reads has one), `codecs.rs` and
  `codec_tables.rs` (cp932, Mac Roman, UTF-16 with Python's error words,
  NFKC from Python 3.13's tables, `rust/tools/codec_tables.py`).
* `png4` (canvases, masks, palette PNGs written and read, colours' text)
  and `fontcheck` (a font's cmap, formats 4 and 12, collections, with
  `struct`'s errors on a short file).
* `project.resolve_project_path` and `read_json`, so `load_project` reads
  the file as Python does (CRLF, a BOM, not UTF-8, 5000-digit ints).
* `chapterfile`: Matroska chapter XML and Shift_JIS files.
* `layerbreak.read_folder`, `iso_video_ts`, `iso_chapters` and
  `request.dvd_chapters` (with `batch._iso9660_files`): the directory
  records' big-endian halves in one and little-endian in the other, as
  the Python reads them.
* `encodepresets`' library: `library`, list, save (slugged ids counted
  up), get, import and delete, on real folders.

`str.format` beyond ints was not needed: nothing ported uses it.

**Cases.** New modules zlib (1,166), xml (1,505), namelist (942),
presetlib (267), projectfile (250), iso (649), png4 (1,226) and fontcheck
(820), and chapterfile grew by 900 (XML, Shift_JIS, broken UTF-16): about
7,700 new cases, close to 50,000 in all, each set with broken and damaged
inputs. They pass byte for byte under Python 3.11.18, 3.12.3 and 3.13.18
(expat 2.6.1 and 2.9.0); `struct`'s words for a byte out of range differ
between 3.11 and 3.12, so the cases carry the minor version as the request
cases do. Two behaviours follow the platform, as Python's do: the
encode-preset library's place (macOS's Application Support when
`sys.platform` is darwin, the Rust picking by the system it is built for)
and the words of the zlib Python links (macOS's says "invalid
literal/length/distance code" where zlib 1.3 says "invalid literal/length
code"). The cases write their files (CSVs, workbooks, ISO images,
fonts) when they are made, and the drivers read the same ones.

**Speed.** `python rust/tools/bench.py` (one process per module, best of
3, Python's start 0.2 s, Rust's 2 ms) gives 4.1 times overall less start,
65.7 s against 16.0 s. The step 4 modules run small fast cases, so they
were timed again with each set repeated ten times, start taken off:

| Module | Cases | Python s | Rust s | Ratio |
|---|---|---|---|---|
| zlib | 11,660 | 1.97 | 3.32 | 0.6 |
| xml | 15,050 | 0.36 | 0.19 | 1.9 |
| namelist | 9,260 | 2.60 | 0.95 | 2.7 |
| presetlib | 2,670 | 12.60 | 2.74 | 4.6 |
| projectfile | 2,500 | 7.09 | 1.84 | 3.9 |
| iso | 6,490 | 0.52 | 0.23 | 2.3 |
| png4 | 12,260 | 0.85 | 0.60 | 1.4 |
| fontcheck | 8,200 | 0.22 | 0.10 | 2.2 |
| chapterfile | 36,200 | 1.88 | 0.56 | 3.3 |
| step 4 | | 28.09 | 10.53 | 2.7 |

zlib is slower in Rust: Python's `zlib` is C with its own fast paths
and the Rust deflate is a plain port; the step 4 drivers also pay for hex
in and out. Where Python calls C (zlib, expat, `bytes.find`) the gain is
small; where it runs Python (building the project, the simulator, the
library, the project file) it is 4 to 5 times.

**A whole disc.** `tools/measure.py` (§387) on `examples/basic` (made by
`oncemore init`: two titles, 24 s and 12 s, two menus), 4 cores:

| Build | Wall s | Programs only | Python only | Neither | oncemore CPU s |
|---|---|---|---|---|---|
| DVD | 19.2 | 16.5 s (86.0%) | 1.1 s (5.9%) | 1.6 s (8.1%) | 1.1 |
| Blu-ray | 49.2 | 46.3 s (94.0%) | 1.6 s (3.2%) | 1.4 s (2.8%) | 1.9 |

ffmpeg encoding is 86 to 94 % of a build; oncemore's own code is 3 to 6 %
of the wall time (png4 is half of it: 0.5 s and 0.9 s of CPU), so Rust
can take at most about that share off a build. Longer titles make the
share smaller.

**Python faults found** (ported as they are, not fixed here):

* `namelist`: a CSV whose text is only byte order marks raises
  `IndexError` (`splitlines()[0]` of nothing); in a workbook, a
  relationship without `Target` raises `AttributeError`, a number format
  without `numFmtId` and a shared-string cell with an empty `<v/>` raise
  `TypeError`, a cell reference without letters (`1A`) raises
  `AttributeError`, none of them the "cannot read it" error; a negative
  shared-string index or `activeTab` takes an entry from the end; a damaged
  part's `zlib.error` or `BadZipFile` (bad CRC) escapes, and `sheet_name`
  lets them through too.
* `usertemplates._ID_RE` ends in `$`, so an id with a last newline
  (`"abc\n"`) passes and names the file `abc\n.json`.
* `chapterfile.decode`: broken UTF-16 escapes as `UnicodeDecodeError`.
* `project.read_json`: a file that is not UTF-8, a folder, or an int of
  more than 4300 digits escapes as `UnicodeDecodeError`,
  `IsADirectoryError` or `ValueError`, not `ProjectError`.
* `encodepresets.get`: damaged JSON escapes as `JSONDecodeError`, and a
  file that holds no object as `AttributeError`.
* `layerbreak.iso_chapters`: an image without `VIDEO_TS.IFO` raises
  `KeyError`; a short directory record raises `IndexError`.
  `request.dvd_chapters`: a title number 0 in the title table takes the
  titleset's last title (index -1); damaged tables escape as
  `struct.error`, `IndexError` and `KeyError`.
* `png4`: a bit depth over 8 (but 8) raises `ValueError: range() arg 3
  must not be zero` on writing and `ZeroDivisionError` on reading;
  `Canvas.get` takes negative places from the end; `parse_color` takes
  `#-1-2-3` (signs, other scripts' digits, underscores: `int(s, 16)`).

All of these were fixed in 1.6.25 (§405; §401 and §397 for `read_json`;
§407), and the Rust now follows the fixes: each is the same refusal,
byte for byte, and the same cases pass.

**What is not ported.** `splitdisc` (it runs `build.inspect` and a
recording builder), `fontfaces` beyond measuring (the name, OS/2, hhea,
hmtx, kern and GPOS tables, and finding faces through fc-list) and `psd`.
Before oncemore can switch to the Rust core (phase 5): those three; the
parts that run programs (encode, the menu renderer's ffmpeg calls,
`tools.run`), the build's orchestration (`build.py`), the GUI server and
the CLI; a way to call Rust from Python (a CPython extension built with
the standard library's C API only, or the driver as a subprocess), with
wheels or binaries for each platform CI builds; the zlib speed; and the
vendored libraries (vtskit, udfkit, bdmvkit, dvdcc), which are their own
repositories.

## 403. Angles in the app: the timeline, angle buttons, the Angle key, the flowchart

Issue #75 left open the app's side of multi-angle titles (§93): Properties
> Angles could add, pick, order and remove the videos, but nothing else
showed them or let a viewer reach them. Now, modelled on how the app treats
sound and subtitle streams:

* **The timeline** draws each angle (2, 3, ...) as a lane under the title's
  picture, with the angle's file name and pictures, as long as the title.
  A title made of clips has no angles, so none are drawn there.
* **An `angle:<n>` action** (1–9) for menu buttons and buttons over a
  title, beside `audio:<n>` and `subtitle:<n>`. The navigation already
  has the command: dvdauthor's language, which vtskit.lang compiles, takes
  `angle = n;` and writes it as SetSTN's angle field (dvdinfo: SetSTN sets
  the audio, sub-picture and angle stream numbers; SPRM 3 is the angle).
  Nothing is invented: `author.py` writes `angle = n;` where it writes
  `audio = n - 1;`. Like a stream button it stays on the menu (a
  remembered menu does not take it as its last button; the flowchart draws
  no arrow, and a menu of only angle buttons is "stuck" as one of stream
  buttons is). Over a title it switches and the title plays on.
  libdvdnav, through `tests/dvdnav_sim.py`, shows what a player does with
  it: after the button, a title with two angles starts in angle 2
  (`dvdnav_get_angle_info` gives 2 of 2), and a title of one angle plays
  as before (the register stays 2, 2 of 1: the title has no angle block,
  so there is nothing else to play). The simulator says the same: its
  state keeps `angle` (the register) and `Simulator.angle(state, title)`
  is the angle a title plays, the register when the title has that many,
  else 1.
* **The limit** is the format's: 1 to 9 in the schema. A number no title
  of the project has is not refused; the check says "no title has 3
  angles (the most is 2)" as a hint. The app offers Angle 1 to the
  project's most angles, and none on a Blu-ray project.
* **The Angle key.** `simulate.py` takes the key `angle`: in a title with
  angles the next one (after the last, the first), elsewhere a note that
  there are none. The Project Preview has ANGLE on its remote and the A
  key; its status and the picture's caption say "Angle 2 of 3", and the
  picture is that angle's own video at the same time. `oncemore simulate`
  and the MCP `simulate` tool take `angle`, and print "angle 2 of 3" after
  a title's chapter when it has angles.
* **The flowchart**'s title boxes say "· 2 angles" under the chapters; the
  graph's title nodes carry `angles` (1 for a title without).
* **The web version** had left angles out. It now encodes each angle as an
  MP4 of its own, as the disc encodes it (the title with the angle's
  picture, cut to the title's length), lists them in `disc.js` as the
  title's `angles`, and the player switches between them with the A key or
  an Angle button shown under a title that has angles, going on from the
  same moment. An `angle:<n>` button sets the angle the next title plays
  in, as on the disc.
* **A Blu-ray** has no angles here (§251). bdmvkit refuses an action it
  does not know, and the format's angle change has no title of ours to
  act on, so an angle button is written as a link to its own menu with
  itself selected (it stays where it is), and the build warns that it does
  nothing there; in a pop-up menu it closes the pop-up. That is a hint, not
  a refusal: the same project still builds a DVD with its angles.

Not done: an `angle` key among a title's `prohibit` keys (the DVD's user
operation 22, angle change) and a button's own `angle` beside its `audio`
and `subtitle` (a "play from camera 2" button in one press: today two
buttons, or a script `angle = 2; play title:t2;`). Scripts already set and
read `angle`.

Tests: `tests/test_angles_app.py` (the action, its commands compiled by
vtskit, the simulator's key and button, the graph, the Blu-ray, `oncemore
simulate`, and a web build with its player in Chromium),
`tests/test_angles_gui.py` `TestAnglesInTheApp` (the timeline lane, the
flowchart, the link's options, the Project Preview's ANGLE and A key and
an angle button), and `tests/test_e2e.py` `TestAngles.test_angle_button`
(the built disc through libdvdnav).

## 404. Multi-angle titles on a Blu-ray (bdmvkit 0.12.0)

§93 and §251 left a title's angles off a Blu-ray with a warning: the public
descriptions do not say how seamless angles must be interleaved. bdmvkit
0.12.0 writes angles that change with a break instead (`Disc.add_title(...,
angles=[...])`, `program.Title.angles`): the title's play item carries the
angle block (`is_seamless_angle_change` 0), and each angle is a clip of its
own, numbered after all the others, so a disc without angles keeps its
bytes. A player changes angle by going on in the other clip from its key
frame at the time reached (libbluray: `bd_select_angle`, then
`bd_seek_time`). oncemore takes it:

* **Encoding.** As on the DVD (§93), each angle is the title encoded again
  from the angle's video (`dataclasses.replace(t, source=angle)`), so it
  has the title's frame rate, picture mode, quality, chapter key frames and
  sound tracks (taken from the title's own sources), its subtitles' PGS
  streams muxed in, cut to the title's length and to exactly the title's
  number of pictures (`bluray.picture_count`, `-frames:v`; a video a little
  short has its last picture held with `tpad`, so bdmvkit finds the
  pictures of every angle starting and ending with angle 1's). Each is
  cached as a title of its own (`<id>-angle2`, ...; its key holds the
  picture count). `build._bd_angles`; Transcode now makes them too.
* **Checked before encoding**, with what bdmvkit would refuse said as a
  project problem: more angles than a play item holds
  (`too_many_angles`: 254 besides the source on a Blu-ray, from the
  vendored bdmvkit's `MAX_ANGLES`, 8 on a DVD; `project.angle_limit`, the
  schema's `maxItems` raised to 254 and the app's + Angle stopping at the
  format's number, as audio tracks do, §252); an angle shorter than the
  title (the check that was there, now for a Blu-ray too); a pop-up menu
  (`remote_menu`) on a Blu-ray title with angles (`bd_angles_popup`, whose
  message says to clear the Menu-key menu or the angles; on a DVD the
  Menu-key menu is a menu of its own and stays allowed). An angle without
  the title's sound or subtitle tracks, or with another frame rate, cannot
  come out of oncemore's encoding, so it needs no check.
* **Left out** with a warning, as before: on an AVCHD card (the card's
  limits are not in the public descriptions, §243) and in the web version;
  and on a Blu-ray if the vendored bdmvkit is older than 0.12.0
  (`project.BD_ANGLES` None).
* **The app.** + Angle works in a project made for a Blu-ray; the Angles
  section says that a Blu-ray changes angle with a short break and a DVD
  without one, and, with a Menu-key menu set, that the title cannot keep
  it. The Blu-ray note no longer lists angles as DVD-only.
* **Known limitations**: a Blu-ray's angle change has a short break; a DVD's
  has none.
* **The library.** oncemore takes bdmvkit 0.12.0 from PyPI
  (`tools/vendor.py bdmvkit --pypi 0.12.0`; `tests/test_vendor.py` asks for
  it). It carries 0.11.3 as well, whose changes are to `disc.json` (its
  values' types checked, a title's `forced_subtitle`), which oncemore does
  not write: oncemore builds bdmvkit's Program itself, and a disc without
  angles is written byte for byte as before (`tools/golden.py check`).

Tests: `tests/test_bd_angles.py` (the limits, the checks through
`validate`, a Blu-ray of a title with two angles, chapters and subtitles
built and read back with libbluray: three angles, each angle's clip played,
an angle changed half way going on from a key frame of the other clip;
every clip with the sound and subtitle streams and the same span of
pictures; the angles cached; the app). `tests/bluray_sim.py`, the
libbluray wrapper gained `angles` and `read_angle` (bluray.h's
`bd_select_angle`, `bd_seek_time`), as bdmvkit's tests have them.

## 405. Port findings, step 4: name lists, ids, chapter files, presets, DVD images and PNGs

The Rust port's step 4 (PR #273, §402) copied Python's behaviour, faults
included, and listed the faults it found. These are fixed here, in the same
way as §401: each is now an oncemore error that says what is wrong, or does
what a person expects. Nothing a disc is made of changes:
`tools/golden.py check` matches every reference output.

* **namelist.** A CSV that is nothing but byte order marks stopped with
  `IndexError`; the marks are taken off before the first line is looked
  for, and it is `no names found`. In a workbook, a relationship without
  `Target` (`AttributeError`), a number format without `numFmtId` and a
  shared-string cell with an empty `<v/>` (`TypeError`), and a cell
  reference without letters such as `1A` (`AttributeError`) are now the
  existing `cannot read it as an Excel workbook` with its hint, as is a
  part whose data is damaged (`zipfile.BadZipFile` for a bad CRC,
  `zlib.error` for broken deflate data), which escaped. A negative
  shared-string index or `activeTab` took an entry from the end without a
  word (Python's negative index); both are refused the same way, as a
  shared string past the table already was. An `activeTab` past the sheets,
  or not a number, still opens the first sheet shown, as before.
  `sheet_name` returns None for all of these.
* **Ids.** `usertemplates._ID_RE` (used for menu templates, styles and
  encode presets) and `projecttemplates._ID_RE` ended in `$`, which also
  matches before a last newline: `"abc\n"` passed and named a file
  `abc\n.json`. They end in `\Z`.
* **chapterfile.** A file starting with a UTF-16 byte order mark whose
  rest is not UTF-16 (a lone surrogate, an odd last byte) escaped as
  `UnicodeDecodeError`; it is `chapter_file_text`, as a file in no known
  encoding is.
* **encodepresets.get.** A preset file that is not JSON (or not UTF-8)
  escaped as `JSONDecodeError`, and one holding no object as
  `AttributeError`; both are `ValueError("the encode preset <id> is
  damaged (...)")`, the module's refusal, as are settings it may not hold.
* **layerbreak.iso_chapters.** An image whose VIDEO_TS folder has no
  VIDEO_TS.IFO raised `KeyError`; it is `<image> has no VIDEO_TS.IFO in
  its VIDEO_TS folder` (the same line as §401's PR #271, so the two
  merge).
* **request.dvd_chapters.** A title number 0 in VIDEO_TS.IFO's title table
  read the titleset's last title (index -1), and one past its titles
  raised `IndexError`; both are `<image> is damaged: title 1 is title 0 of
  VTS_01_0.IFO, which has 2 (numbered from 1)`. A titleset without its
  IFO (`KeyError`) and an image too short for its directory or tables
  (`struct.error`, `IndexError`) are said to be damaged too, the image
  named.
* **png4.** A bit depth other than 1, 2, 4 or 8 failed with `range() arg 3
  must not be zero` when written and `ZeroDivisionError` when read; both
  say the bit depth. `Canvas.get` took a negative place from the end (and
  one past a row from the next row); a place outside the canvas is
  `IndexError` naming it. `parse_color` read `#-1-2-3` as a colour, since
  `int(s, 16)` takes signs, underscores, spaces and other scripts' digits;
  it takes hex digits only.

oncemore never writes any of these; they come from files made elsewhere,
or damaged. The Rust port copies the old behaviour; a later step brings it
in line. Tests: `tests/test_port_bugs_405.py` (each case; on main before
this change 22 of its 25 tests fail, the other three check its builders).

## 406. Rust port of the core, step 5

Step 5 of the port (method A, §396): the three modules §402 left out, in
Rust beside the Python, which stays the code that runs and ships, each
proved equal by `tests/test_rust_parity.py`. The patterns of the earlier
steps stand: the standard library only, a crate that is not published,
programs kept out of the crate (their output is the case's), and Python's
behaviour copied, faults included.

**Ported.**

* `splitdisc` (`rust/src/splitdisc.rs`): the cuts in the order they are
  tried, the two halves (`_Half`: links to the other disc turned into the
  notice menu, the cut title's chapters renumbered, chapter menus' pages,
  playlists, labels cut to 30 or 29 characters), `plan`, `rebase`, the
  paths a project reads (`_paths`: `build::recorded_files`, the
  project builder of step 2 recording every path it asks about) and
  `split` itself (the project read and built, the inspection, the two
  folders written as `json.dump(indent=2, ensure_ascii=False)` writes
  them). `build.inspect` encodes nothing but needs ffprobe's answers, so
  it is a seam (`splitdisc::Inspect`) as fc-list is: the cases make up
  each title's length, the bytes a second and the disc's room, and both
  drivers answer from them, too full, low, or refusing a broken title.
* the rest of `fontfaces` (`rust/src/fontfaces.rs`): a font file read as
  `Font` reads it (the name table in its three encodings and ranks, OS/2
  weight and style bits, head, hhea, hmtx with its last advance repeated,
  cmap formats 4 and 12, a GPOS kern feature's pair lookups, formats 1
  and 2, through extension lookups, and the old kern table), `offsets`
  and `cut_widths`, and `faces`/`face`: the folder's fonts first, then
  fc-list's, whose output (or failure, or absence) is the case's. The
  Python's caches (`cached_property` and the per-font dicts) are kept,
  results only, as there; its `lru_cache` of fonts and families per
  process is not, which is the same while the files do not change.
* `psd` (`rust/src/psd.rs`): a PSD or PSB read as `read_psd` reads it
  (header, resources with guides and alpha ids, layer records with masks
  and every additional-info block it looks at, the group tree, 8 and 16
  bits, `Lr16`, channels raw, PackBits, ZIP and ZIP with prediction, the
  merged image), layers' and the document's pixels, masks applied, and
  `png_bytes`. ZIP goes through `zlib.rs` (§402), whose words follow the
  zlib of the platform; the three modules have no other platform branch.

**Cases.** New modules fontfaces (399: about 220 fonts made up, a third of
them damaged, edge files, the computer's own fonts, families in folders
with fc-list's output given or failing), psd (727: documents made with
`tests/psd_writer.py`, a third damaged, from a file or from bytes, and
`png_bytes`) and splitdisc (1,819: cuts and plans on made-up projects and
the projects the tests build, recorded for §398, rebase, paths, and 300 splits of project folders
written to disk). With them the parity cases are about 50,000. They pass
byte for byte under Python 3.11.18, 3.12.3 and 3.13.18, and with four
other seeds; the split and plan cases carry the minor version and the
kind of `sum()` (§398) of the Python that made them.

**Speed.** `python rust/tools/bench.py` (one process per module, best of
3; Python's start 0.16 s, Rust's 2 ms): 4.4 times overall less start,
63.7 s against 14.3 s for 49,900 cases. `bench.py` now takes module names
and `--repeat N`; the step 5 sets, ten times over, start taken off:

| Module | Cases | Python s | Rust s | Ratio |
|---|---|---|---|---|
| fontfaces | 3,990 | 10.39 | 5.70 | 1.8 |
| psd | 7,270 | 2.37 | 0.96 | 2.5 |
| splitdisc | 18,190 | 23.37 | 9.01 | 2.6 |
| step 5 | | 35.95 | 15.67 | 2.3 |

fontfaces spends most of both on reading whole font files (the
computer's fonts are up to 30 MB, and `Font` reads all of a file): the
system's time is most of each. psd's time is PackBits and zlib; splitdisc's
is the project builder, run for each half tried.

**Python faults found** (ported as they are, not fixed here):

* `fontfaces`: a collection whose header is shorter than 16 bytes raises
  `struct.error` from `Font()` (the read is outside its `try`), and
  `faces`/`face` let it through (they catch `OSError` and `FontError`
  only), so a cut-short `.ttc` beside a menu font is a traceback; a
  `numberOfHMetrics` of 0 makes `advance` read the four bytes before the
  hmtx table (or, at the start of the file, from its end through a
  negative offset); `struct.error` from glyph, advance and kern lookups
  in a damaged table escapes as itself, not `FontError`; and a font file
  changed on disk is not read again by a running process (`lru_cache`).
* `splitdisc._Half._links`: `startswith(f"menu:{notice_id}")` takes a
  link to a menu of one's own whose id starts with the notice's
  (`continuedX` when the notice is `continued`) for the notice: the
  first play is moved to the first menu with a note that it "is on the
  other disc" (written once for each disc), and the Title key is dropped.
* `psd.png_bytes`: a negative width and height whose product passes the
  length check raise `struct.error` instead of `ValueError`.

None of these is among 1.6.25's fixes (§407), so the Rust still copies
them; the modules under step 5 that 1.6.25 did fix (from steps 1 to 4)
follow the fixed Python, as §396 to §402 say.
All of them were fixed in 1.6.26 (§408), and the Rust now follows (§412).

**What is not ported.** Before oncemore can switch to the Rust core
(phase 5): the parts that run programs (encode and its bit-rate plan,
`build.inspect`'s ffprobe, the menu renderer's ffmpeg calls,
`tools.run`, fc-list), the build's orchestration (`build.py`), the GUI
server and the CLI; a way to call Rust from Python (a CPython extension
built with the standard library's C API only, or the driver as a
subprocess), with wheels or binaries for each platform CI builds; the
zlib speed; and the vendored libraries (vtskit, udfkit, bdmvkit, dvdcc),
which are their own repositories.

## 407. 1.6.25: the fixes the Rust port found

1.6.25 gathers four pull requests made from what the Rust port of the core
found (§396 to §402): numbers too large for a float or for Python's int
(§397), `label_format` fields that reach into a value or ask for a width
over 1920 (§399), and inputs that stopped oncemore with Python's own error
(§401, §405). They were merged into one branch so that CI runs once for the
four; their DECISIONS entries keep their numbers. `read_json` and
`read_request` take both §397's check of the integers read and §401's
answers for a file that is not UTF-8 or is a folder. Nothing a disc is made
of changes: `tools/golden.py check` matches every reference output. The
release notes are `docs/release-notes/v1.6.25.md`; the version is 1.6.25 in
`oncemore/__init__.py`, `pyproject.toml` and the contract, which
`tests/test_promises.py` and `tests/test_contract_file.py` check.

## 408. The step-5 port's Python bugs

The Rust port's step 5 (PR #277, §406) copied Python's behaviour, faults
included, and listed six faults in `fontfaces`, `splitdisc` and `psd`.
They are fixed here, as §401 and §405 fixed the earlier steps' findings.
No new error: each damaged font is the `FontError` the module already
gives (`damaged font: <file>`, or `not a TrueType/OpenType font`), which
its callers already catch where they read a font; nothing a disc is made
of changes.

* **A collection cut short.** `Font()` read a `.ttc`'s first offset
  (bytes 12 to 16) outside its `try`, so a collection shorter than 16
  bytes raised `struct.error`, and `faces`/`face` (which skip a file on
  `OSError` and `FontError` only) let it through: a cut-short `.ttc`
  beside a menu font stopped the build with a traceback. The read is
  inside the `try`; it is `not a TrueType/OpenType font`, and `faces`
  skips it as any other file that is no font.
* **numberOfHMetrics 0.** The OpenType specification has at least one
  metric; with 0, `advance` read the four bytes before the hmtx table
  (index -1), or, with hmtx at the start of the file, the file's last
  four bytes. It is `damaged font`, as other tables that are not what
  they say are. The check is made when an advance is first asked for,
  not in `Font()`: a font with no advances still gives its names, so
  `faces` still finds its family as before.
* **Lookups in a damaged table.** `struct.error` from `glyph`, `advance`
  and `kern` (a cmap, hmtx, kern or GPOS table that ends early or points
  past the file) escaped as itself. Each is `damaged font` now, as
  `Font()` already said for its own tables. A failed lookup is not
  cached.
* **A font changed on disk.** `font()` was an `lru_cache` on the path, so
  a running app (the GUI, the MCP server) never read a font file again
  after it was replaced. It is now cached on the path with the file's
  modification time (ns) and size, and read again when either changes.
  `faces()` keeps what it found with the times and sizes of the font, its
  folder (a file added, taken away or renamed changes the folder's) and
  each font file it read, and looks again when any has changed; a face
  that fc-list would newly find in another folder is not noticed until
  one of those changes or the process restarts. `font.cache_clear` and
  `faces.cache_clear` still empty them.
* **splitdisc's notice.** `_Half._links` asked
  `startswith(f"menu:{notice_id}")`, so a link to a menu of one's own
  whose id starts with the notice's (`continuedX` when the notice is
  `continued`) was taken for the notice: the first play was moved to the
  first menu with a note that it "is on the other disc" (once for each
  disc), and the Title key was dropped. `fix` writes the notice as exactly
  `menu:<notice_id>`, with no button; `is_notice` compares the parsed
  action's menu id with the notice's id exactly.
* **psd.png_bytes.** A negative width and height whose product passes the
  length check (`-1, -1` with 4 bytes) raised `struct.error` from IHDR's
  `>II`. A width or height outside 0 to 2**31 - 1 (IHDR's range) is now
  `ValueError` before anything is made.

The Rust port copies the old behaviour; a later step brings it in line.
Tests: `tests/test_port_bugs_408.py` (fonts made in the test, with
damaged tables; on main before this change 10 of its 13 tests fail, the
other three check the made font, a good PNG and the notice itself).

## 409. Rust port of the core, step 6

Step 6 of the port (method A, §396): the modules around the build that
mostly compute, in Rust beside the Python, which stays the code that runs
and ships, each proved equal by `tests/test_rust_parity.py` on cases from
`tests/rust_parity_cases.py`. The patterns of §406 stand: the standard
library only, a crate that is not published, Python's behaviour copied
with its faults, and every program kept out: where a module runs ffmpeg,
ffprobe, an ISO tool or the menu renderer, or asks for the menu font, the
Rust takes a trait (`IsoHost`, `LinkHost`, `PsdHost`, `SlideHost`,
`PrintHost`, a probe function) and both drivers answer from the case and
record what was asked, as step 5 did for `build.inspect` and fc-list.
(§407 and §408 are other branches'.)

**Ported** (`rust/src/<module>.rs`; the drivers' side in
`rust/src/parity6.rs` and the step-6 part of `tests/rust_parity_cli.py`):

* `report`: the reporter's lines (for people on stderr, JSON Lines on
  stdout) and `Eta`; the clock and whether stderr is a terminal are given.
* `scenes`: the settings, the ffmpeg command and the
  cuts read from showinfo lines (ffmpeg's exit status and stderr given).
* `avchd`: the video cap, the issues, the 8.3 names and the layout of a
  BDMV folder written to disk.
* `iso`: the command of each tool, the entries of a VIDEO_TS folder (with
  the staging folder of hard links) and `make_iso`'s steps.
* `clips`: lengths in whole frames, resolve, apply, the thumbnails' times,
  the cache keys and folder (`settings.cache_dir`), the rate and the join
  check, with ffprobe's answers given.
* `slideshow`: music, duration (`sum()` as each Python adds, §398), pan
  and zoom, starts, the seeded random transitions (`random.Random(str)`:
  SHA-512 seeding, `rust/src/sha512.rs`), fades, the ffmpeg graph whole
  and in pieces, the music graph, `fit_to`, `overrun`, `output_path` (its
  key reads `oncemore/slideshow.py`'s own text, as `_code()` does),
  `render` and `ensure` with `encode.run_ffmpeg` recorded, and `apply`.
* `videots`: the colours, the clock, the menus' most buttons, a menu's
  seconds, a still's hold and the vtskit `Disc` of the project.
* `titlebuttons`: the stretches, colours and vtskit buttons of each.
* `linkfx`: the transitions, the target menu and `render` (the menu
  pictures and ffmpeg recorded).
* `bdmenu`: still menus, the frame and its map, a menu scaled, what is
  left out, the pop-up states and decorations, the pixels of a look.
* `convertmenu`: page ids, a chapter menu written as menus, `convert` and
  `convert_file` (the project builder of step 2 as `build`).
* `printables`: the sizes, the programme, the background, the drawtext
  filters of the jacket and the label (text measured with `fontfaces`, cut
  with "…"), the PDF writer and `make` (ffmpeg, the font and the work
  folder given).
* `psdmenu`: names to actions, the layers' bounds and alpha, the parts and
  `import_psd` (ffmpeg recorded).

**Left out**, and why: `discimage` (all of it is udfkit's writers, a
vendored library of its own repository); `captions` (since 1.6.25, §395,
it is `load` and `inject_file` only, both dvdcc's: its own `_clock`, ported
first, went with it); `videots.write` and `titlebuttons.compile_buttons`
and the mux (vtskit); `bdmenu`'s interactive streams and encoding
(bdmvkit, ffmpeg); `clips.render_preview` (an ffmpeg run of
`encode.clip_graph`, part of encode); the menu renderer and `find_font`
(fc-list), which the cases answer; a stopped job
(`tools.check_cancelled`), the orchestration's. cli, web, mcp, encode,
build orchestration, `tools.run`, burn, settings and update are not part
of this step.

**Cases.** report 750, scenes 801, avchd 578, isomake 222,
clips 516, slideshow 684, videots 548, titlebuttons 519, linkfx 169,
bdmenu 519, convertmenu 387, printables 224 and psdmenu 470: 6,387 in
all, 56,694 with the earlier steps'. Each module's test also counts
the cases that ran and those refused per function, so a generator change
that stops reaching a path fails. They pass byte for byte under Python
3.11.18, 3.12.3 and 3.13.18. Cases that hash their own folder's path
(`slideshow.output_path`) use one folder for both drivers.

**Speed.** `python rust/tools/bench.py` (one process per module, best of
3; Python's start 0.20 s, Rust's 2 ms): 4.6 times overall less start,
82.9 s against 17.9 s for 56,694 cases. The step 6 sets, ten times over
(`--repeat 10`), start taken off:

| Module | Cases | Python s | Rust s | Ratio |
|---|---|---|---|---|
| report | 7,500 | 0.29 | 0.20 | 1.4 |
| scenes | 8,010 | 0.17 | 0.11 | 1.5 |
| avchd | 5,780 | 15.68 | 3.84 | 4.1 |
| isomake | 2,220 | 5.02 | 3.28 | 1.5 |
| clips | 5,160 | 9.86 | 1.66 | 6.0 |
| slideshow | 6,840 | 6.54 | 2.48 | 2.6 |
| videots | 5,480 | 12.33 | 1.84 | 6.7 |
| titlebuttons | 5,190 | 13.92 | 2.14 | 6.5 |
| linkfx | 1,690 | 7.01 | 1.86 | 3.8 |
| bdmenu | 5,190 | 15.56 | 2.74 | 5.7 |
| convertmenu | 3,870 | 8.12 | 1.63 | 5.0 |
| printables | 2,240 | 96.55 | 11.77 | 8.2 |
| psdmenu | 4,700 | 11.83 | 7.43 | 1.6 |
| step 6 | | 202.90 | 40.97 | 5.0 |

Most of the sets that start from a project (avchd, clips, videots,
titlebuttons, bdmenu, convertmenu) spend their time in the project
builder of step 2. printables's is measuring text: `clip` measures each
shortened line again from its start, so a long name costs its length
squared. isomake, psdmenu and linkfx write and walk folders and files (hard
links, the PSD read, the recorded pictures), which is the system's time in
both; report and scenes are too small to show more than the start.

**Python faults found** (ported as they are, not fixed here; each seen in
the Python driver's output for the cases named):

* `scenes.settings`: a sensitivity that is not hashable (a list) raises
  `TypeError` from `in SENSITIVITY`, and a threshold or gap too large for
  a float (an int of 400 digits) raises `OverflowError`, which the
  `except (TypeError, ValueError)` does not catch; both escape instead of
  the OncemoreError the function promises (`scenes.settings` cases).
* `bdmenu.scale_menu`: an image button without a width whose picture the
  probe cannot size (an answer with no `width`, as for a file that is not
  a picture) raises `KeyError: 'width'` (`bdmenu.built`).
* `convertmenu.convert`: a title or menu that is not an object raises
  `AttributeError` (`'list' object has no attribute 'get'`) before the
  project check that would refuse it as a ProjectError.
* `psdmenu.import_psd`: a disc standard other than NTSC or PAL in the
  project data raises `KeyError` from `STANDARDS[...]` instead of a
  refusal.

All four were fixed in 1.6.26 (§411), and the Rust now follows (§412).

## 410. 1.6.26: angles everywhere, and the step-5 port's fixes

1.6.26 gathers three pull requests on one branch so that CI runs once for
them: #278 (§408, the faults the Rust port's step 5 found in `fontfaces`,
`splitdisc` and `psd`), #272 (§404, multi-angle titles on a Blu-ray, with
bdmvkit 0.12.0) and #275 (§403, angles in the app). Their DECISIONS entries
keep their numbers. #275 was written before #272, when a Blu-ray had no
angles, so the two are reconciled here:

* **The Blu-ray's angle button stays a link back to its menu.** bdmvkit
  0.12.0 writes a title's angles but has no way to change one from a
  button: its actions (`program.parse_action`, its README's list) are
  `title`, `chapter`, `playlist`, `playall`, `menu`, `lastmenu`, `resume`,
  `audio`, `subtitle` and `stop`, and `Program.check` refuses `angle:2` as
  "leads nowhere"; `hdmv.set_streams` sets the audio and subtitle streams
  only, and `hdmv` has no other command that names an angle. oncemore does
  not write navigation commands of its own for bdmvkit (§105), so §403's
  fallback stays: on a Blu-ray an `angle:<n>` button opens its own menu
  with itself selected (`bluray.no_angles`) and closes a pop-up
  (`_bd_popups`), and the build warns. Only the words change: the warning
  no longer says a Blu-ray "has none" of angles but that its button cannot
  change angle (bdmvkit has no command for it; the remote's Angle key
  does), and the README, the app's manual and the schema say the same.
  The app still offers no *Angle n* link in a Blu-ray project. When a
  bdmvkit release takes an angle action, `tests/test_angles_both_410.py`
  `TestBdmvkitHasNoAngleCommand` fails, and the button can be made to work.
* **The web version keeps its angles.** #272 left a title's angles out of
  the web version with a warning ("the web version leaves angles out"),
  and #275 made the web version encode each angle as an MP4 of its own. The
  web version now does what #275 says: `build.inspect` with `web` drops
  angles only for an AVCHD card or a bdmvkit without angles, and the
  Blu-ray's checks (the 254-angle limit, a pop-up menu on a title with
  angles) are not applied to it. #272's test of the web warning is now two:
  an AVCHD card leaves angles out, and the web version keeps them with no
  warning. The app's notes say so (the Angles hint names only the AVCHD
  card; the web note names an MP4 for each angle; the Blu-ray note lists
  angles, with a short break).
* **Merged as written:** `project.parse_action` takes both §397's guard
  on a chapter number of many digits and §403's `angle:<n>`; the README's
  and the manuals' angle items say both what #272 added (DVD and Blu-ray,
  the break, the pop-up menu) and what #275 added (timeline, flowchart,
  the button, the Angle key, the web version). The bdmvkit copy is
  bdmvkit 0.12.0 from PyPI, written again with `tools/vendor.py bdmvkit
  --pypi 0.12.0` (the same bytes as #272's), and `tests/test_vendor.py`
  carries bdmvkit 0.12.0 with main's dvdcc 0.2.2 and udfkit 0.3.3.

A project with a title of two angles and a menu with an `angle:2` button
now builds both formats: the DVD with no warning, its button setting the
angle the title plays in (libdvdnav: angle 2 of 2), and the Blu-ray with
the angle as a clip of its own (libbluray: 2 angles) and one warning for
the button (`tests/test_angles_both_410.py` `TestBothFormats`). A disc
without angles is written as before: `tools/golden.py check` matches every
reference output. The release notes are `docs/release-notes/v1.6.26.md`;
the version is 1.6.26 in `oncemore/__init__.py`, `pyproject.toml` and the
contract, which `tests/test_promises.py` and `tests/test_contract_file.py`
check.

#281 (§411, the faults the step-6 port found in `scenes`, `bdmenu`,
`convertmenu` and `psdmenu`) was merged onto this branch too, before its CI
ran, so that 1.6.26 carries it as well.

## 411. The step-6 port's Python bugs

The Rust port's step 6 (PR #280, §409) found five inputs that stopped
oncemore with Python's own error where the function promises its own. Each
is now an oncemore error that says what is wrong:

* **scenes.settings.** A sensitivity that is not a string (a list, a dict)
  raised `TypeError: unhashable type`; it is `sensitivity [...] is not low,
  medium or high`, as any other unknown name is. A threshold or gap too
  large for a float (`10**400`) raised `OverflowError`, which the `except`
  did not catch; it is `the threshold and the gap are numbers`.
* **bdmenu.scale_menu.** An image button without a width whose picture's
  probe answer had no `width` raised `KeyError: 'width'`. There is no
  sensible size to fall back on (the width comes from the picture), and the
  DVD menu builder (`MenuBuilder.image_box`) already refuses a picture
  without a width and a height with `menu 'm': button 'b': cannot read
  p.png as a picture`; the Blu-ray scaling now says the same
  (`ProjectError`), and so for an empty answer or none.
* **convertmenu.convert.** A title given as a list (or titles that are not
  a list) raised `AttributeError: 'list' object has no attribute 'get'`
  before the project check ran; the project check now runs first for such a
  project and refuses it with its usual message (`does not match the
  project schema`, code `schema_invalid`). The list of titles in the
  `no_title` hint takes ids that are not strings.
* **psdmenu.import_psd.** A disc standard other than NTSC or PAL
  (`"SECAM"`) raised `KeyError` from `STANDARDS`; it is `the disc standard
  'SECAM' is not NTSC or PAL`, said before ffmpeg is looked for or the
  file is read.

No new error code: the messages are the existing ones or name the value.
Nothing a disc is made of changes. Tests: `tests/test_port_bugs_411.py`
(on main before this change 7 of its 9 tests fail; the other two check
that good values work as before).


## 412. The Rust core, steps 1–6, on main

The six step pull requests of the Rust port (#265, #268, #270, #273, #277
and #280; §396 to §409), each based on the one before, land on main
together through one branch, `claude/rust-core-all` (step 6 with main
merged in), so that CI runs once for them. Their DECISIONS entries keep
their numbers.

Main had moved to 1.6.26 (§410) since the stack was last brought up to
date, and the Python it copies had changed. The Rust follows it, byte for
byte as before:

* **Angles (§403, §404).** `project`: `angle:<n>` is parsed (`angle`, no
  target, `int(n)`), `angle_limit` (8 on a DVD, 254 on a Blu-ray) and
  `input_limits`' angles for each format; `build_project` refuses more
  angles than the format takes (`too_many_angles`) and warns of an
  `angle:<n>` past every title's. `author` writes `angle = n;` from a menu
  button, a title button and an end, and a menu button that sets the angle
  does not remember the button. `simulate` has the angle register, the
  Angle key and the `angle:` action; `graph` gives a title node its
  angles and draws no edge for an angle button. `bdmenu.unsupported` warns
  of an angle button on a Blu-ray. (`build.inspect` and the Blu-ray build
  are not ported.)
* **§408.** `fontfaces`: a collection cut short is no font, a
  numberOfHMetrics of 0 and lookups in a damaged table are `damaged font`;
  the Rust reads each font afresh, which is what the Python's new caches
  give. `splitdisc` compares the notice's id exactly; `psd.png_bytes`
  refuses a size outside 0 to 2**31 - 1.
* **§411.** `scenes.settings`, `bdmenu.scale_menu`, `convertmenu.convert`
  and `psdmenu.import_psd` say what is wrong as the Python now does.

The parity cases (`tests/rust_parity_cases.py`) gained what the generator
did not already make: angle actions, projects with angles on each format
(too many included), the Angle key, pictures without a size, angle
buttons on a Blu-ray, titles that are not a list, sensitivities that are
not names and numbers too large for a float, standards that are not NTSC
or PAL, notice ids that are a prefix of a menu's, PNG sizes out of range
and fonts with no horizontal metrics. `test_fontfaces` now checks that no
`struct.error` escapes and that damaged lookups are `FontError`. There are
57,063 cases; they pass byte for byte. `python rust/tools/bench.py`, all
modules, start taken off: 72.5 s for Python against 14.4 s for Rust, 5.0
times.

macOS CI found one more difference in zlib's words. The zlib of macOS
words a bad literal/length or distance code "invalid literal/length/distance
code" only inside its fast decoding loop; outside it, it uses zlib's own
words. A distance code found with 10 bytes of input left came out in
zlib's words, one with 52 left in the joined words. The Rust now picks the
joined words on macOS only when at least 16 bytes of input are left and
there are 258 bytes of output room, where it had used them for every bad
literal/length code. The macOS run of `test_zlib` is the test.

The app does not use the Rust yet: the Python package is still the code
that runs and ships (§396).


## 413. Rust port of the core, step 7a

Step 7a of the port (method A, §396): the core that runs the programs, in
Rust beside the Python, which stays the code that runs and ships, each
module proved equal by `tests/test_rust_parity.py` on cases from
`tests/rust_parity_cases7a.py`. The patterns of §406 and §409 stand: the
standard library only, a crate that is not published, Python's behaviour
copied with its faults. (Steps 7b and 7c are other branches'.)

**The program seam.** No program is run. `tools.rs` has a `Host` trait for
everything the Python asks the computer through `subprocess`, `shutil`,
`os` and `time`: which programs are on PATH, the platform, the
environment, files, a process started and waited on. Both drivers give it
the same made-up world (`rust/src/parity7a.rs`, `tests/rust_parity_cli7a.py`):
a folder of its own, files the case writes there, the programs `which`
finds, and one answer per run (exit status, stdout and stderr, a timeout,
a missing program, a file written at the command's last argument). Each
run is recorded: the command, the folder, the environment changed from
the world's, where stdin, stdout and stderr go, text or bytes, and the
timeout; the folder's files after the call are compared too, with their
text. dvdcc's captions and the menu font are answered the same way until
the libraries are vendored (step 7c).

**Ported** (`rust/src/<module>.rs`):

* `tools`: finding ffmpeg, ffprobe and the other programs (`find`, the
  bundled ones and PATH), `install_hint`, `require` and `doctor`, the
  filter, encoder and drawtext checks and `version` (ffmpeg's answers
  given), `iso_tool`, `still_input`, `tail`, the cancel token
  (`current_token`, `cancellable`, `check_cancelled`, `carry`, `stop`),
  `popen`, `finished` and `run` (its errors as `MissingToolsError` and
  `OncemoreError` with the output's tail).
* `settings`: the settings file read and written, every getter and
  setter (the cache folder and its limit, the encoder's threads, low
  priority, the update check at start, its last date and the skipped
  version), `cache_dir` and the preferences.
* `captions`: `load` and `inject_file` (dvdcc's calls recorded).
* `encode`: probe and its readings (HDR, rotation, chapters, ratios), the
  fit and the filters, the bitrate plan, LPCM, the audio and loudness
  graphs and their measurement, clips, the video arguments, `run_ffmpeg`
  (the progress read from `-progress`, the `.part` file renamed) and
  `encode_title`, `extract_thumbnail`.
* `later`: `parse_at`, `wait_until` and `pause` (the clock and the sleep
  given; a token cancelled after so many sleeps).
* `contract`: the contract document.
* `silencechapters`: silences and envelopes read from ffmpeg's output, the
  jingle's plays (correlation), the cut marker, the plan, the menu of
  names, and writing a plan into a project (`apply`, `route`,
  `set_chapters`, `retheme`, `relabel`).

**Not compared**, ported all the same: real time (the stall watchdog of
`run_ffmpeg`, `tools.watch`'s timeouts against the clock), a real
process's live progress and its priority and signals on cancel, and the
named pipe of `_through` (the Python's `os.mkfifo` is made to fail in the
cases, so both take the `.part` file way). What these do with the answers
given is compared; when they happen is not.

**Cases.** tools 680, settings 320, captions 110, encode 3,920, later 234,
contract 60 and silencechapters 3,410: 8,734 in all, 65,797 with the
earlier steps'. Each module's test counts the cases that ran and those
refused per function. They pass byte for byte under Python 3.11, 3.12
and 3.13.

**Speed.** `python rust/tools/bench.py tools settings captions encode
later contract silencechapters` (best of 3, start taken off): 11.37 s for
Python against 1.43 s for Rust, 7.9 times; encode 7.9, silencechapters
8.3, tools 7.9, settings 5.7 times. captions, later and contract are too
small to show more than the start.

**The Rust's own.** `pulldown.progressive_program_stream` (step 3) raises
the message alone, which its own cases compare; the Python's
`OncemoreError` has a hint ("Build again: …"), which `encode_title` now
adds when it passes the error on.

**Python faults found** (ported as they are, not fixed here):

* `settings`: a cache limit given as a huge int, an encoder thread count
  of `Infinity` and a huge int for the update check's date raise `OverflowError`, which the checks do not catch.
* `encode.encode_title` probes every clip even when `probes` already has
  it (`setdefault(c.source, probe(c.source))` calls the probe first).
* `encode.measure_loudness`: loudnorm's JSON that is not an object (a
  list, a string) raises `TypeError`, not the `OncemoreError` for an
  unreadable measurement.
* `encode`: a ratio without a colon (`_ratio`) raises `ValueError` from
  the unpacking, outside the `try`; `audio_rates` checks `isdigit()` and
  then `int()`, so a superscript digit ("²") raises `ValueError`;
  `probe` lets `JSONDecodeError` (ffprobe's output not JSON) and
  `AttributeError` (JSON that is not an object) escape, as `_hdr` does
  for its frames.
* `encode.shift_filter` and the loudnorm target: a value that is not a
  number raises `TypeError` (or `ValueError` for a string) from the
  comparison or the format.
* `encode.encode_title`: a duration of `None` reaches `f"{:.3f}"` after
  ffmpeg has run, a `TypeError`.
* `silencechapters`: ffmpeg's `max_volume` read as "1.2.3" raises
  `ValueError` from `float()`; `TimeoutExpired` escapes from `silences`,
  `envelope`, `check_sound` and `cut_marker`; `menu` with a heading that
  is not text (after the options) raises `TypeError`.

The app does not use the Rust yet: the Python package is still the code
that runs and ships (§396).
## 414. Rust port of the core, step 7b

Step 7b ports six more modules to `rust/` (oncemore-core, standard library
only), each compared with the Python byte for byte by the parity test as
before (§396, §402, §406, §409, §412): `usertemplates`, `userstyles`,
`discimage`, `discread`, `batch` and `update`. The Python still runs and
ships; nothing a disc is made of changes.

* **usertemplates, userstyles** (`rust/src/usertemplates.rs`,
  `userstyles.rs`): the library's folder (`ONCEMORE_TEMPLATES`,
  `ONCEMORE_STYLES`, XDG or Application Support), saving (files copied,
  names made unique, `_FILE_RE` with `re.I`'s folds of `İ ı K ſ` and `$`
  before a last newline, `os.path.realpath` as posixpath does it), listing,
  applying (files placed in `media/`, the same file not copied twice, links
  the project lacks made "stop") and deleting. The face a style's font is
  drawn with is found by `fontfaces` as in step 5, the font list given as
  data.
* **discimage** (`discimage.rs`): udfkit is a library of its own
  repository (§105) and its crate is step 7c's, so its writers and reader
  are a trait, `Udf`, that the caller gives; a `UdfError` becomes
  `library_failed` as in the Python, and `write_dvd` turns `ecc` on unless
  asked. The parity drivers answer it from the case and record each call.
* **discread** (`discread.rs`): VIDEO_TS folders and ISO 9660 images read
  (titles, chapters, cells, angles, audio, the label), titles copied out of
  the VOBs, and `import_titles`. What it asks of other modules and of
  ffprobe (`tools.find`, ffprobe's audio ids, `encode.probe`,
  `encode.longest_gop`, `encode.dvd_compliance`) is a trait, `Host`; no
  piece of `tools` or `encode` (step 7a's) is copied in.
* **batch** (`batch.rs`): the sessions CSV (with the CSV reader of
  `namelist`, which now also gives each row's line number), `{{column}}`
  filled in, `plan` with `build_project`, `verify` (the image's volume
  names through `Udf`, its VIDEO_TS read through the ISO 9660 reader of
  `layerbreak`), the manifest, and `run`. `build.inspect`, `build.build_iso`,
  `build._remove_on_failure`, the reporter and the clock are the caller's
  (`Inspect`, `Host`).
* **update** (`update.rs`): the version compared (`\d` of any script, the
  4300-digit limit), the address check (`urllib.parse.urlsplit` and its
  `hostname`, bracketed hosts and the NFKC check included), the request
  (its address as `urllib.request.Request` keeps it, `User-agent`,
  `Accept`, the 20 s), redirects followed as `HTTPRedirectHandler` follows
  them (`Location` or `URI`, the schemes it allows, an empty path made
  "/", `quote` in ISO-8859-1, `urljoin`, the loop limits and their words)
  and refused off GitHub's hosts, HTTP errors and a failed connection as
  "cannot reach GitHub", the release read (`json.load` of the bytes: the
  encoding found as `json` finds it, its errors in each Python's words),
  the Mac's zip found, SHA256SUMS read (1 MiB at most) and the zip kept
  only when its SHA-256 matches, with its progress in 64 KiB pieces. The
  settings of the check at start (§372) are ported as functions of the
  settings' data (`update_at_start_env`, `update_at_start`,
  `set_update_at_start`, `update_last_check`, `update_check_due`,
  `note_update_check`, `update_skipped`, `set_update_skipped`, and the
  start check's "off", "launch" and "day" as `gui/server.py` decides them);
  reading and writing the settings file is step 7a's `settings`.

**The fetch runs macOS's curl.** Rust's standard library has no TLS, and
the crate takes no dependency, so `update::Curl` runs `/usr/bin/curl`,
which every Mac has, once for each request the Python would send (the
first address, then each redirect the port decides to follow). Its
arguments: `-q` (no `~/.curlrc`), `--silent --show-error`, `--http1.1`
(urllib's HTTP; the status line keeps the reason phrase that becomes the
error's words), `--proto =https --proto-redir =https` (HTTPS only, as
`SCHEMES`), `--max-redirs 0` and no `-L` (curl follows nothing: redirects
are followed by the ported urllib logic, so only GitHub's hosts are ever
asked), `--globoff --path-as-is` (the address sent as written), the
request's own headers (`User-agent: oncemore/<version>`, `Accept` only when
the Python sends one, an empty `Accept:` taking out curl's own;
`Accept-Encoding: identity` and `Connection: close` as `http.client`
sends them), `--connect-timeout 20` and `--speed-limit 1 --speed-time 20`
(urllib's 20 s for the connection and for any stall, as a socket timeout
works), `--include --suppress-connect-headers` (the head before the body
on standard output; an interim 1xx head is passed over), `--cacert
/etc/ssl/cert.pem` on a Mac when that file is there (the certificates the
Python's TLS context loads there), and `--url` with the address less its
fragment. The body is read from curl's output as the Python reads the
reply: all of it for the release, 1 MiB of SHA256SUMS and no more (curl is
stopped), the zip in 64 KiB pieces. curl's exit 28 is "timed out", as a
socket timeout says; any other failure before the head is curl's own words
as the URLError's reason (out of parity, as a program's words are). No
request is made that the Python does not make: the same addresses, in the
same order, only when the person asks (or the check at start is on).

In the parity test the fetch is kept out the way programs are (§409):
both drivers answer each request from the case (a status, reason, headers
and body, or no connection) and record it as the curl command it is; the
Python driver gets there through a stand-in for urllib's HTTPS handler, so
urllib's own redirect and error handling run. The test checks that every
recorded command is HTTPS only, follows no redirect, has the 20 s and goes
to an allowed address, and that `update.rs` is the one file of the crate
that runs a program (once) and that none uses `std::net`. The real fetch
was tried once by hand against GitHub (the latest release checked, its
SHA256SUMS fetched through the redirect to its download host).

**Cases.** 1,623 new cases (`usertemplates` 300, `userstyles` 90,
`discimage` 120, `discread` 410, `batch` 260, `update` 443): libraries
and project folders written for each case, damaged templates and styles;
DVD-Video discs made up (titlesets with chapters, program chains, angle
cells and audio streams, as folders, folders holding VIDEO_TS, lower-case
names and ISO images) and damaged ones; session CSVs of every shape and
whole batch runs, each image read back; releases and replies made up
(redirects followed, refused and looping, HTTP errors, no connection,
damaged JSON); and the settings of the check at start. They pass byte for
byte on Python 3.11, 3.12 and 3.13. One address is left out:
`https://[V1.x]/` is an IPvFuture host to Python 3.13 but not to 3.11 and
3.12 (a capital V); the port takes 3.13's. `python rust/tools/bench.py`
for these modules, start taken off: 5.8 s for Python against 1.5 s for
Rust (most of both is writing the cases' files; `update` 27 times).

**Faults of the Python found**, ported as they are (Method A) and not
fixed here:

* `usertemplates.list_templates` and `userstyles.list_styles`: one
  `template.json` or `style.json` holding JSON that is not an object (or a
  menu that is not one, or buttons without a length) stops the whole list
  with AttributeError or TypeError.
* `usertemplates.save` with a name (or, without one, a menu id) that is
  not a string: AttributeError. `_folder` and `userstyles._folder` with an
  id that is not a string: TypeError, not "bad template id".
* `usertemplates._link_ok("chapter")`: IndexError. `_targets` with a title
  without an id: KeyError; with an `auto_chapter_menu` id that is not a
  string: TypeError.
* `usertemplates.apply` on a template without a menu, or whose menu is
  not an object: KeyError or TypeError, not "damaged".
* `userstyles.save` with a font that is not a string: TypeError from
  `os.path.join`; `userstyles.apply` with props or a font that is not what
  it expects: TypeError or AttributeError.
* `discread`: damaged IFO files and images escape as `struct.error` or
  IndexError, not `disc_bad_ifo`; `copy_title` leaves `<dest>.part` behind
  when it fails; `import_titles` with `disc` not an object raises
  AttributeError, and with `titles` an object it copies every title first
  and then raises AttributeError.
* `batch.read_sessions`: a CSV the reader refuses (`csv.Error`) escapes as
  it is.
* `update.check`: a reply that is not JSON escapes as JSONDecodeError or
  UnicodeDecodeError, and a release that is not an object or has fields of
  other types as AttributeError, KeyError or TypeError, none of them
  "cannot reach GitHub"; a tag of more than 4300 digits is a ValueError.
* `update.download`: a Content-Length that is not a number is a
  ValueError; a missing folder a raw FileNotFoundError.
* `settings.update_last_check` with a number too large for a float:
  OverflowError.

**Not ported:** the endpoints of `gui/server.py` that call these modules
(the start check's decision is ported, its HTTP is not), reading and
writing the settings file (7a), `tools`, `encode` and `build`'s builds
(given by the caller), and udfkit itself (7c).
## 415. Rust port of the core, step 7c: the four library crates

The disc formats are four libraries of their own repositories (§105), and
each now has a Rust crate beside its Python package, std only, in the
library's `rust/` folder. oncemore's Rust core (`rust/`) takes them the way
the Python package takes `oncemore/_vendor/`:

* `tools/vendor.py <library> --rust <version> [checkout]` copies the crate
  of a release into `rust/vendor/<library>/`, replacing what is there: the
  files git tracks under `rust/` at the commit of the tag `v<version>`
  (no build output), the files the crate reads from beside it at the same
  places (its README, the `contract/contract.json` that bdmvkit, dvdcc and
  udfkit include with `include_str!`; found from Cargo.toml and the
  `include_str!`/`include_bytes!` in the sources, so nothing is edited),
  and the licence files. The tag must be on a remote branch (a release),
  and the crate's Cargo.toml, the pyproject.toml and `__version__` must all
  say that version. UPSTREAM names the tag and its commit. Without a
  checkout the tag is cloned from GitHub. `rust/Cargo.lock` is updated.
  The copies are never edited (CLAUDE.md says so, as for
  `oncemore/_vendor/`); `tests/test_vendor.py` checks that each Rust copy
  is the version of the Python copy, and the library-updates workflow
  takes both in the same pull request.
* `rust/Cargo.toml` has them as path dependencies
  (`vendor/<library>/rust`). Taken: vtskit 0.7.3
  (9e42f2a3a92ce6fe546099d00aed6d54551792e7), udfkit 0.3.3
  (d2b84d29dc72dfe4dc7a2877e467e2165634591b), bdmvkit 0.12.0
  (6b350ae4b28e2b24ca3adb8cd2235934399d31d2), dvdcc 0.2.2
  (8f669eeec18dbc97a5817f97a85d837692bc2a87): the versions
  `oncemore/_vendor/` carries. Still std only; `cargo build` and
  `cargo test` work offline.

Where the Rust core already ports a caller, it now calls the crate:
`project`'s Blu-ray limits are bdmvkit's constants (`MAX_AUDIO_TRACKS`,
`MAX_TITLES`, `MAX_CHAPTERS`, `MAX_ANGLES`), `videots.menu_buttons_most`
uses vtskit's `menu.groups`, `videots.disc_of` gives the `lang.Disc` itself
(`LangDisc::lang`), `titlebuttons.vts_buttons` makes vtskit's
`TitleButtons` and `Button`, and `bdmenu`'s decoration buttons are
bdmvkit's `igs::Button` (the step-6 parity cases print the library objects
now, on both sides, where they printed stand-ins).

The other callers are not ported yet: `build` (the VIDEO_TS and BDMV
writers through `videots` and `bluray`, the scripts' check, the Blu-ray
subtitle tracks), `subtitles` (the DVD subtitle muxer), `encode`
(captions), `bdmenu`'s IG stream and `discimage` (`captions` and
`discimage` themselves are being ported in steps 7a and 7b, over an
interface to the library; their implementation on these crates can follow
once both are on main). For them the parity driver calls the crates the
way the Python calls the libraries, on oncemore's own inputs.
`tests/rust_parity_libs.py record FOLDER ARGS...` runs `oncemore ARGS...`
with every call of a vendored library written down (its arguments as
JSON, the files it reads copied aside, and what it made), and each call is
a parity case: the Python driver replays it on the vendored package, the
Rust driver (`rust/src/parity7c.rs`) on the crate, and their results and
the digests of every file they wrote are compared. `udfkit` goes through
`oncemore.discimage` (an UdfError is an OncemoreError, ECC on by default)
and dvdcc through `oncemore.captions` (a CaptionError from a load is a
ProjectError) on both sides.

`test_libs` records four builds (`oncemore testdisc` and `oncemore init`,
each as a DVD and a Blu-ray, `iso --fast`, the image dated 2000-01-01 as
`tools/golden.py` does): 89 calls (titlesets and the VMG written as a
whole VIDEO_TS, subtitle units and the mux, the command compiler, the ISO
images, plan and volume names, IG streams and their stream type, PGS
timelines, palettes, pictures and .sup files, the BDMV folder with its
.mpls, .clpi and the clips). Each replayed in Python must give what the
build made, so a case is the call oncemore made. To them come cases made
from them (every stream and clip read scanned; a titleset 100, a language
that is not one, a VM command of 1 byte, cues that end first or fall off
the screen, labels a disc cannot carry, a date before 1970, a menu with
no buttons, colours that are none, a playlist of a title that is not
there, chapters past the clip, the clips copied rather than moved),
`oncemore.captions` on SubRip, WebVTT, ASS, text script and .scc files
(broken, empty and missing ones too) at several offsets, positions and
standards with `inject_file` into an MPEG-2 stream ffmpeg makes, bdmvkit's
`Navigation` of the build's projects as `bluray.program` makes them, and
their DVD command texts (`author`'s, ported) compiled by the ported
`videots.disc_of`'s `lang.Disc`. 575 cases, 129 of them refused; all equal
byte for byte. No fault was found in the Python (nor in the crates). The
test takes about 140 s, most of it the four builds; it needs ffmpeg, which
CI has on Ubuntu and macOS.

`python rust/tools/bench.py libs`: 10.5 s for Python, 15.0 s for Rust.
That is the drivers', not the libraries': the Rust driver hashes every
file it checks (the ISO images and the clips, about 1.5 GB) with the core's
SHA-256, which uses no SHA instructions of the processor, and hashlib
does; without the hashing the ISO cases take 1.4 s in Rust against 2.6 s in
Python with it. By function, Rust against Python: IG streams 0.10 s
against 1.92 s, subtitle units 0.01 against 0.27, PGS 0.05 against 0.38,
the command compiler 0.00 against 0.18, VIDEO_TS 2.5 against 3.1 (both
mostly writing files).

**Licences, for the owner.** vtskit and bdmvkit are LGPL-3.0-or-later;
udfkit and dvdcc Apache-2.0. A Rust crate is linked statically into the
program that uses it, so when the Mac app ships the Rust core, the LGPL
(section 4) asks that a person can relink the app with a changed vtskit or
bdmvkit: the app's own object files (or its source) must be offered so
that the program can be relinked, with the library's source, which is
public on GitHub at the commit UPSTREAM names (or the app links the
libraries dynamically, which Rust does not do for crates by default). The
app must also carry the licence texts and notices: COPYING and
COPYING.LESSER for each LGPL library, a notice that it uses them and under
which licence, and LICENSE and NOTICE for udfkit and dvdcc. The vtskit
release carries COPYING.LESSER but not COPYING (the GPL the LGPL builds
on); the copy has what the release has. None of this is decided here: the
app does not ship the Rust yet (§396).
## 416. Rust port of the GUI server, step 7d: the frame

The Mac app starts `python3 -s -m oncemore gui <dir> --no-browser` and
reads the address `http://127.0.0.1:<port>/#token=…` from what it prints.
`oncemore-core gui` (rust/src/gui) is the same server in Rust, standard
library only (`std::net::TcpListener`, a thread for each connection): the
frame of `oncemore/gui/server.py`, with the handlers whose modules are
ported wired to the Rust ports. The app does not use it yet.

**What is ported.**

* The command: `gui [project] [--port N] [--no-browser] [--json] [-v]`, a
  project file taken for its folder, the folder made when missing, the
  recent projects' list written, and the three lines `oncemore GUI for
  <folder>`, the address and `(Ctrl+C to quit)` on standard error (with
  `--json`, the same message as a log event on standard output); the
  argument errors and exit status 2 as argparse gives them.
* HTTP as `BaseHTTPRequestHandler` does it: HTTP/1.0, so one request a
  connection, never kept alive; the request line and header lines at most
  65536 bytes (414, 431 "Line too long"), at most 100 headers (431 "Too many
  headers"), the version checks (400 "Bad request version", 505 for 2.0
  and up), HTTP/0.9 (no status line, GET only), 501 for any method but GET,
  HEAD, POST and PUT, the error page's HTML, `//` at the start of a path
  made `/`, headers read as `email`'s compat32 parser reads them (folded
  lines, no colon). The status words and the error pages follow the Python
  the server stands in for (`ONCEMORE_RUST_AS_PYTHON`, 3.13 if not set):
  3.13 says "Content Too Large", "URI Too Long", "Unprocessable Content",
  3.11 and 3.12 the older words; 3.11 and 3.12 read headers after an
  HTTP/0.9 line and answer a bad version without a status line, 3.13 does
  neither.
* `route`: the Host header (`127.0.0.1:<port>` or `localhost:<port>`, any
  case) or 403 `bad host`; the static files of `oncemore/gui/static` with
  the same `mimetypes` answers (the table of each Python version and the
  system's `mime.types` files, read as `mimetypes` reads them), `; charset=
  utf-8` on text, `Cache-Control: no-store`, `X-Content-Type-Options:
  nosniff` and the Content-Security-Policy, 404 outside the folder, 405 for
  other methods; the token (`X-Oncemore-Token`, or `?token=` for the four
  image endpoints), 401 `missing or wrong token`; `jobs/<id>`,
  `job/cancel`, `job/pause` and `api_<method>_<name>`, 404 `no_endpoint`.
* The errors as `route` maps them: 403 `forbidden`, 400 `bad_request`, 404
  `not_found`, 409 (SaveConflict), 422 for ProjectError (with its issues)
  and OncemoreError (with its hint and details), 500 `io_error`, each with
  its code and params. A ported module's error carries its hint and
  attributes after a NUL in the message; the server reads both forms the
  ports use (JSON, or the hint alone). `presets.project` and `presets.new`
  had dropped their hints; they carry them now (the parity driver's
  messages, `str(e)`, stop at the NUL).
* The request body as `body_json` reads it (`schemalite.loads`, numbers too
  large refused as `schema_invalid`, a body that is not an object refused).
* The jobs registry: jobs and their state as `api_job` answers it (the
  estimate of time left, pausing that stops the clock), the queue (at most
  100), the plans and the stops that came first (kept 60 s, at most 1000),
  and caffeinate (`caffeinate -i -w <pid>` on macOS while a job runs).
  No job kind is ported yet, so the registry stays empty: `jobs/<id>`
  answers `no such job`, cancel and pause `nothing is running`, the queue's
  moves `queue_gone`.
* The project: loading with its revision, saving with the revision and
  conflict checks (§192), backups (every 300 s, 30 kept), the media list,
  paths kept inside the folder, removed/ for media taken out.

**Wired handlers (27).** `GET state`, `PUT project`, `POST new` (blank, and
from a built-in preset), `POST stop`, `POST chapters_plan_cancel`, `POST
script_check`, `POST upload`, `POST link_media`, `POST names`, `POST
convert_chapter_menu`, `POST graph`, `GET templates`, `POST template`, `GET
file`, `POST job_cancel` (and `job/cancel`), `POST job_pause` (and
`job/pause`), `GET queue`, `POST queue_move`, `queue_remove`,
`queue_cancel`, `queue_clear`, `POST media_remove`, `GET backups`, `GET
backup`, `GET stat`, `GET recent`, `GET dirs`; and `jobs/<id>`.

**Remaining work.** These answer 501 with `{"error": "<METHOD /api/name>
is not ported to the Rust server yet", "code": "not_ported", "params":
{"endpoint": …}}` until the modules they need are ported:

* settings and preferences (`settings`, `update`): `GET/PUT settings`,
  `GET/POST prefs`, `GET/POST update_prefs`, `POST update_check`,
  `update_download`, `update_start_check`, `update_reveal`, `GET
  update_status`;
* the build and what runs ffmpeg (`build`, `encode`, `menu`, `bluray`,
  `web`, `silencechapters`, `tools`): `POST menu_check`, `validate`,
  `split_disc`, `scenes`, `chapter_file`, `chapter_rename`,
  `chapters_plan`, `names_menu_preview`, `slideshow`, `clips`, `paste`,
  `join`, `sim`, `routing`, `sim_menu`, `import_psd`, `proxy`, `preview`,
  `build`, `transcode`, `slideshows`, `encode_status`, `queue`; `GET
  font_faces`, `probe`, `adjusted`, `frame`, `subtitles`, `proxy`,
  `waveform`; `PUT subtitles`;
* templates and styles the person saved (`usertemplates`,
  `projecttemplates`, `encodepresets`' library): `GET user_templates`,
  `project_templates`, `user_styles`, `encode_presets`; `POST
  save_template`, `apply_template`, `delete_template`,
  `save_project_template`, `rename_project_template`,
  `delete_project_template`, `import_template`, `save_style`,
  `apply_style`, `delete_style`, `save_encode_preset`,
  `import_encode_preset`, `delete_encode_preset`;
* discs and drives (`discread`, `burn`): `GET drives`, `disc_titles`,
  `disc_image`; `POST import_disc`, `burn_image`;
* the system and other projects (`cli`, `scaffold`, `testdisc`): `POST
  reveal`, `open`, `switch`, `save_as`, `export`.

Parts of wired handlers answer the same 501: `POST new` from a project
template, a sample or the player test disc; `POST graph` of a project with
titles made of clips (`clips.apply_all` probes them); `GET file` of a TIFF
or TGA picture (drawn by ffmpeg).

**Where the Rust differs, on purpose.**

* `Server:` is `oncemore/<version>` without ` Python/<version>`.
* Python reads a body of any length into memory and waits for ever on a
  negative Content-Length; the Rust refuses a JSON body over 64 MiB (413,
  `too_large`) and a negative length (400).
* Python keeps a thread waiting for ever on a client that stops sending;
  the Rust lets it go after 10 s without a byte.
* An upload's free-space check (§188) is not made: the standard library
  cannot ask a disk's free space.
* No menu font is found (`find_font` reads the font list), so labels are
  measured by the estimate, and drawtext's answer in `state` is from
  ffmpeg's filter list (no font) or a draw with `ONCEMORE_FONT`.

**Faults found in the Python (copied, not fixed here).** A token header
that is not ASCII makes `secrets.compare_digest` raise TypeError, which
`route` does not catch: the connection is closed with no answer and a
traceback is printed. The Rust drops the connection the same way. The
body limit and the idle client above are also Python faults.

**Tests.** `tests/rust_gui_parity.py`, run by `tests/test_rust_parity.py`
(so CI's parity step fails on a skip): both servers started as the Mac app
starts them, on the same copy of examples/basic with a picture, a subtitle
and a name list (the folder and an empty config folder put back between
them), PATH without programs, the same 134 requests as raw bytes (the
token right, wrong, missing, in the query and not ASCII; Host right, in
capitals, wrong and missing; the static files, HEAD, `//`, paths outside;
every wired handler with real inputs and refused ones, the examples' name
lists included; JSON that is broken, not an object, too large a number,
not UTF-8, lengths that are words or short; and broken requests), the
answers compared whole but Date, Server and the clock's times; the
startup lines, `--json`, `-v`, `--port` and the argument errors; every
unwired handler answers 501 `not_ported`; the Rust's limits; and a
Playwright check that opens the page from the Rust server, deletes a
title (saved through `PUT project`) and opens the flowchart. They pass
under Python 3.11, 3.12 and 3.13. The browser tests of tests/test_gui.py
and the other `*_gui` tests start the Python server in the test's own
process and read its `App`, so they cannot be pointed at the Rust server.

Time on the test's machine (median of five): the Rust server prints its
address 0.004 s after it is started, the Python one 0.235 s; the 133
requests that are answered take 0.157 s against 0.263 s, most of it the
connections and the 940 KB of app.js.
## 417. Rust port of the CLI, step 7e: arguments and the ported commands

Step 7e of the port (method A, §396): oncemore's command line in Rust,
beside the Python, which stays the code that runs and ships.
`oncemore-core cli ARGS` is `python -m oncemore ARGS`; the binary named
`oncemore` (`cli::PROG`) runs it the same way, so the final program only
changes the name. The standard library only, as before.

**The arguments.** `rust/src/argparse.rs` copies argparse for exactly what
`cli.make_parser` uses (sub-commands and nested ones, store, store_true,
append, help, version, choices, types, defaults, nargs `?` and `+`,
required options, parents, `set_defaults`), and `rust/src/cli.rs` builds
the same parser. The help is the same byte for byte at every width
(`$COLUMNS`, else the terminal's, else 80, as `shutil` reads them), with
textwrap's word splitting in `rust/src/textwrap.rs`; so are the usage
lines, the errors (exit status 2), `--version`, abbreviations, `--`, and
the namespace each command gets. Each Python's argparse is a little
different, and `Flavor` says which is copied: 3.12.8 and later find an
ambiguous abbreviation late, drop `--` by its place, keep empty
positionals for what follows and split `-x=value`; 3.12.8 to 3.12's last
list choices without quotes; 3.13 writes "-o, --output OUTPUT" and wraps
the usage by its parts; before 3.13.11 textwrap keeps the space before a
long word that starts a full line. `oncemore-core cli` copies 3.13.11
(the app's Python); `cli-as X.Y.Z` copies another.

**The ported commands** run for real, with the same stdout, stderr, exit
status and files as the Python: `validate --no-media`, `simulate
--simple-layout` (no title made of clips), `convert-chapter-menu`,
`import-chapters`, `export-chapters` (no chapter at every clip), `new`
(empty, from a preset, `--list-presets`), `chapters --template` (and its
"give a project and --names" refusal) and `contract`; with `--json`, the
same JSON Lines events. `cli.main`'s handling is copied: a ProjectError
with its issues (2), an OncemoreError with its hint and details (its
class's status), an OSError through `tools.os_failure` (a full disk, a
file gone, no permission), and any other error as a traceback whose last
line is Python's (status 1). The menu font the labels are measured with
is found as `menu.find_font` finds it (disc.font, `$ONCEMORE_FONT`, the
Mac's and Linux's font folders, `fc-match`), the slideshow cache as
`settings.cache_folder` says, and a navigation script's random numbers
come from `$ONCEMORE_SEED` when it is set (the test's), else the clock.

**Not ported yet.** These parse their arguments in full (a bad one is
refused as Python refuses it) and then stop with exit status 69
(`NOT_PORTED`, EX_UNAVAILABLE), "oncemore X is not in the Rust core yet:
it needs ..." and the hint to run the Python oncemore; with `--json` an
error event with `"code": "not_ported"`: `doctor` (tools), `init`
(scaffold), `testdisc`, `validate` with media, `split-disc` and `request`
(build.inspect, ffprobe), `simulate` without `--simple-layout` (the menu
layout, menu.MenuBuilder) or on clips (encode.probe), `export-chapters` of
a title with a chapter at every clip (encode.probe), `import-psd` (the
menu's pictures written), `clean` and `cache` (settings), `scenes`,
`build`, `export-mp4`, `iso`, `batch`, `queue`, `transcode` (encode and
the build), `burn`, `preview-menu` and `print-files` (the rendered
pictures), `import-disc` (discread), `gui` (web), `template`
(projecttemplates) and `mcp`, and `chapters` with `--names` (silencechapters).

**The test.** `tests/rust_parity_cmdline.py` makes the cases and is the
Python side of the driver ("cli.parse" and "cli.run"). 5,092 argument
vectors: `--help` of the top level, every sub-command and every
`template` action at 19 widths from 1 to 200, and for every parser its
options in every form (separate, `=`, joined short, abbreviated), good and
bad values of each type and choice, required ones missing, extra words,
`--` in every place, `--json` and `-v` before and after. 664 runs of the
ported commands, each in a folder made afresh from one template: copies of
`examples/`, the parity tests' projects (RICH, TIGHT, SMALL, BLURAY,
ANGLED, a 720p Blu-ray, the presets', 30 of the recorded corpus and broken
ones), empty files where they name media, chapter files in every form
(broken, Shift_JIS, a folder in a file's place), made-up fonts (one
damaged) and none; for each, stdout, stderr, the exit status and a hash
of every file left. `RustCommandLine` in `tests/test_rust_parity.py`
compares them in one process each, then runs 15 of them as the programs
themselves (`python -m oncemore` against `oncemore-core cli-as` this
Python), and checks every not-ported command's status 69. They pass byte
for byte on Python 3.11.18, 3.12.3, 3.12.12 and 3.13.18.

**Rust faults found and fixed.** `xml`: a name token in the prolog takes
":" as expat reads one, so "00:00:00 Opening" read as XML is "syntax
error" at column 0, as Python says, not "not well-formed" at column 2.
`namelist.write_template`: an OSError is said in Python's words (its
class, errno and file), not Rust's.

**Python faults found (copied, not fixed here).** An OSError that
`tools.os_failure` does not name ends in a traceback: `chapters
--template DIR`, `import-chapters P DIR` and `export-chapters P -o DIR`
(IsADirectoryError), and `new FILE/project.oncemore.json`
(NotADirectoryError). `cmd_simulate` names button `v[2] - 1` of the menu,
so a button register of 0 would name the last button.

`python rust/tools/bench.py cli`: 28.3 s for Python against 29.2 s for
Rust on the 5,759 cases, 1.0 times: both drivers spend that time making
each run's folder afresh and looking for an installed menu font, not in
the commands. As programs, with a menu font named: `--help` 228 ms
against 7 ms, `validate rich --no-media` 228 ms against 10 ms, `simulate
--simple-layout` 284 ms against 10 ms, `contract` 175 ms against 11 ms.

Steps 7a to 7e land on main together. Put side by side, three things the
branches did apart had to agree: the crate runs programs in six places
now (tools, update, the GUI server's jobs, its opener and ffmpeg, and
the command line's font list) and listens only in the GUI server, on
127.0.0.1, so `test_only_update_runs_a_program` counts each place
instead of allowing update alone; `oncemore new --preset` leaves the
hints to presets.rs, which gives them since 7d, instead of adding them
again; and `rust_parity_cli` finds the 7a driver when the 7c test
imports it as `tests.rust_parity_cli`. The macOS job installs Playwright as the Ubuntu job does, since 7d's
test of the page the Rust GUI server serves needs a browser and the
parity step fails on any skip.

## 418. The Mac app on the Rust binary, step 7f: the build

For 2.0 the Mac app runs the Rust engine (`rust/`, §396) instead of
Python. This step makes the build able to do that, without changing what
1.x ships:

* **The switch.** `macos/build_app.sh` takes `ONCEMORE_ENGINE=python|rust`;
  the default is `python`, and anything else is refused. With `rust` it
  runs `cargo build --release --locked --bin oncemore-core` for the target
  of `ARCH` (`aarch64-apple-darwin` or `x86_64-apple-darwin`; the release
  builds each on its own runner, as now), with `MACOSX_DEPLOYMENT_TARGET=12.0`
  (the app shell's) and the symbols stripped
  (`CARGO_PROFILE_RELEASE_STRIP=symbols`, so `rust/Cargo.toml` is not
  touched). `lipo -archs` must name `ARCH`. The binary goes to
  `Contents/MacOS/oncemore-core`, beside the app's own executable. The
  Python runtime and the package are left out; only the package's data
  files (`gui/static`, the schemas, the web player: every file under
  `oncemore/` but `.py` and `_vendor/`) go to
  `Contents/Resources/app/oncemore`, laid out as in the package. The build
  stops if a Python is left in. ffmpeg and ffprobe are built and bundled
  as before.
* **Signing.** `oncemore-core` is signed before the bundle (which seals
  it), with the hardened runtime and a timestamp under a Developer ID, as
  notarisation asks, but without `entitlements.plist`: its two
  entitlements are for the Python interpreter, which loads code it did not
  sign. A static Rust binary needs neither.
* **The app.** `ServerProcess` starts `Contents/MacOS/oncemore-core gui
  <dir> --no-browser` when the bundle carries it, else the bundled Python
  as before (else `python3` on the PATH, a development build). It reads the
  same `http://127.0.0.1:<port>/#token=…` line. The Rust engine is told
  where things are rather than finding them beside a package:
  `ONCEMORE_GUI_STATIC` names the page's folder in the bundle (without it
  the server of step 7d, §416, serves from the source it was built from),
  and `ONCEMORE_FFMPEG` and `ONCEMORE_FFPROBE` the app's own programs
  unless the person set them (their choice still wins, §130): the Rust
  copy of `tools._BUNDLED_DIR` takes the folder above the binary's, which
  is `Contents/ffmpeg` for `Contents/MacOS/oncemore-core`, not
  `Contents/Resources/ffmpeg`. The smoke result now also says which
  engine ran and the page's origin.
* **CI.** A job `macos-app-rust` builds the app with the switch on and runs
  `macos/smoke_test.sh`, which checks a Rust app for less, as the Rust
  server does not answer everything the page asks yet: no Python in the
  bundle; `macos/engine_check.py` on the binary, with the bundle's page
  (the startup line and its token, `/` is `oncemore/gui/static/index.html`
  byte for byte, an API call without the token or with a wrong one is 401,
  and `GET /api/state` of `examples/basic`, whose media are not in the
  repository, reads the project and checks it: not valid, the three
  missing files named. `/api/validate` is not ported yet, as it runs
  `build.inspect`; the state's check is the ported `build_project`); then
  the app is launched on the
  example, `oncemore-core` must be its child, and the page it shows must
  come from `127.0.0.1`. `engine_check.py` is tested on Linux against the
  Python engine, which passes, and against engines that print no URL, do
  not check the token or serve another page, which fail
  (`tests/test_mac_rust_engine.py`). The `macos-app` job is unchanged.
* **Release.** The release workflow run by hand takes `engine` (`python` by
  default, or `rust`, which installs the Rust toolchain); a pushed tag
  builds Python, as 1.x does. 2.0 is released with `engine: rust`, or by
  changing that default then.

The `gui` command of `oncemore-core` is step 7d (`claude/rust-core-7d`,
§416). With it merged in (a scratch branch, CI run by hand), the
`macos-app-rust` job passed: `engine_check.py` passed on the bundled
binary, and the app started `oncemore-core gui` and even showed the
project (its name, six items in the list, "3 issues"). Without 7d the
Rust smoke test stops at "the engine printed no URL line", so this step
is based on `claude/rust-core-7` (steps 7a to 7e together, #289) and
lands after it. On that branch's engine, built on Linux, `smoke_test.sh`
passes its Rust part with a stand-in for the Swift app.

**Size.** The zips CI built for this change (Apple silicon, 1.6.26, the
same ffmpeg in both): 46,710,694 bytes with Python (the app 108 MB
unpacked) and 27,471,010 bytes with Rust (54 MB), 19.2 MB or 41 % less.
With step 7d's server in the binary, 27,678,270 bytes: 19.0 MB or 41 %
less than with Python.

## 419. Rust port, step 8a: menu

Step 8a of the port (method A, §396): `oncemore/menu.py`, the DVD menu
renderer, in `rust/src/menu.rs`, beside the Python, which stays the code
that runs and ships. The standard library only, as before.

**What is ported.** The menu font (`find_font`, `disc_font` and where the
characters a font lacks are, `_places`; emoji refused as emoji), the faces
of a family (`face_of`), the elements' own fonts (`check_element_fonts`),
`menu_text`, `menu_seconds` through `videots`, the fade-out, `animated`,
`held_picture`, the expressions of motion (`_progress`, `_keyed`,
`key_opacity`, `_growing`), `mask_filter`, `adjust_filter`, `_hex`, and the
whole `MenuBuilder`: the fonts linked into the work folder, the drawtext
filters (plain, spaced a character at a time, vertical columns with the
vertical forms and small kana, wrapped to a width or a height, aligned,
underlined and struck through), the line metrics measured in gray frames,
the labels' and pictures' masks, turned and mirrored objects and their
highlights, `layout` (frames, underlines, shapes, drawn areas, highlight
pictures, thumbnails, the themed width, even frames, overlaps, the arrow
keys), the highlight, select and normal subpictures, the thumbnails (still,
masked, moving, from a sound file's picture), `compose`, `key_fade`,
`render_base`, `prepare`, `buttons_json`, `encode` (still, held, motion,
the intro apart, the loop point), `encode_transition` and `preview`.
Unicode's So and Sk categories (Python 3.13's tables, Unicode 15.1) are
`rust/src/symbols.rs`, made by `rust/tools/symbol_table.py`; the vertical
forms are a block of their own in `typeset.rs`. menu.rs runs no program
itself: every run goes through `tools::Host`, so
`test_only_update_runs_a_program` counts no new place.

**Not ported, and why.** `_font_candidates`, the system's font search
(font folders, file names in NFC and NFD, globs, `fc-match`), is the
caller's: `find_font` and `MenuBuilder` take the candidates as a list, as
`fontfaces` takes fc-list's output (§406). `drawtext_probe` belongs to
`doctor` (a real render in a temporary folder) and comes with it. Geometry
is read as whole numbers, as the schema gives it.

**The test.** `tests/rust_parity_cases8a.py` makes 583 cases: 263 of the
small functions (quoted characters, emoji, short labels, colours, ink rows,
key frames, masks) and 320 projects built and drawn: NTSC and PAL, 16:9 and
4:3, a Blu-ray now and then, one or two menus with backgrounds (picture,
video, colour, adjusted), music, fades, loop points, still menus, texts in
every style, shapes, pictures that move and grow, buttons with labels,
pictures, highlight pictures, drawn areas and thumbnails, with labels in
kana, accents, CJK and emoji. The fonts are real font files made by the
generator (families with and without their bold and italic faces, some
without every kana, a damaged one), and the cases call the font functions and
the builder's steps one after another on one builder, each answer or
refusal compared. The programs are step 7a's world (§413) with its
answers by rule: the first rule whose words are all in a command line
answers it, so a case says what ffmpeg draws for a label without counting
the runs before it. A gray frame is given as rectangles of light, sized as
the command line says (its black canvas, or the squeeze after it); ffprobe
answers with JSON; ffmpeg writes the pictures and program streams the
case gives (`pulldown` then reads them); some rules refuse (exit 1, a short
frame, a missing program). Both sides print the results, every program
run (command, folder, pipes, time limit), the warnings, the progress
reported and every file left in the case's folder with its SHA-256 (a
link with where it points). `test_menu` in `tests/test_rust_parity.py`
compares them and checks that each step of the builder both finished and
was refused in some cases.

**Rust faults found and fixed.** `encode::run_ffmpeg` with no ffmpeg
refused before writing its log; Python writes the log with "None" for the
program, then Popen refuses the None: so does the port now.
`pulldown::progressive_program_stream`'s refusal has no hint where the
Python's has one; menu.rs adds it where it calls it (pulldown.rs is left
as step 3 made it).

**Python faults found (copied, not fixed here).** `encode_transition` of a
transition that is a picture stops with a TypeError (its duration, None,
formatted), of a sound file with KeyError 'width', not with a refusal
naming the file. `face_path` and `font_for` link an element's own font that
is not there (a dangling `fontN.ttf` in the work folder, which ffmpeg then
fails on); the build refuses such a font first (`check_element_fonts`), so
only a direct caller meets it. With no ffmpeg found, the builder's own
renders give subprocess a None and stop with a TypeError, not
MissingToolsError; the build asks for ffmpeg first.

`python rust/tools/bench.py menu`: 13.8 s for Python against 1.06 s for
Rust on the 583 cases, 13 times faster; most of Python's time is
`png4.Mask.from_gray` reading each gray frame a pixel at a time.

## 420. Rust port, step 8b: bluray and burn

Step 8b of the port (method A, §396): `oncemore/bluray.py` and
`oncemore/burn.py` in Rust (`rust/src/bluray.rs`, `rust/src/burn.rs`),
proved equal to the Python by `tests/test_rust_parity.py` on cases from
`tests/rust_parity_cases8b.py` (drivers `rust/src/parity8b.rs` and
`tests/rust_parity_cli8b.py`). Steps 7a and 7c are built on, not repeated:
the programs go through step 7a's `tools::Host` and its world, and the
BDMV folder is written by the bdmvkit crate of `rust/vendor/` (§415). No
program is run: ffmpeg, ffprobe, hdiutil and growisofs are answered by
the case, each run is recorded and compared, and so is the folder after
the call, file by file.

**Ported.** `bluray`: the frame, rate and format of the disc, the bitrate
plan (with Python's `sum()`, plain under 3.11 and compensated from 3.12),
the H.264 parameter set read for fields, the IDR slices and the picture
count read back, the copy compliance of a source, the audio and video
arguments, x264's and the hardware encoder's, the hardware encoder's
problems and the check of what it made, `encode_title` and
`encode_transition` (through `drop_nulls`), the project as a bdmvkit
Program (`program`, `no_angles`), the navigation and playlist items
oncemore reads back, `scan_m2ts` and `write_bdmv`. `burn`: the speed, the
command (hdiutil on a Mac, growisofs on Linux, none on Windows), the
writers found (hdiutil's list, sysfs), the image's kind (ISO 9660 root,
UDF revision) and size against the discs, the layer break of a dual-layer
DVD image, the progress and its details read from the writer's output,
the failures named from its log, the wait for a blank disc, cancelling,
and `burn_many`, the queue of writers. Menus and PGS streams are made
elsewhere (`bdmenu`, step 6; `pgs`); `bluray` takes their files.

**The seams added.** `burn` asks the computer more than `tools.Host`
covers: whether a device exists, the clock, the pause between tries, a
timer for the "burning" step, threads. Its Rust has a `BurnSys` trait
for those and a `Rep` trait for the reporter (warn, step, progress); in
the cases the clock moves by a given step at each reading and each pause
is recorded. Bytes are made by the case: H.264 Annex B streams with
parameter sets and slices, BDAV streams with a PMT, key frames, null
packets and broken lengths, ISO 9660 and UDF images, DVD-Video images
and sparse dual-layer ones (`{size, parts}` blobs). A world's answer may
now be bytes (`out_hex`, both drivers).

**Shared files touched**, each in a block of its own: `regex.rs` reads
`\b` (the failure patterns use it), `layerbreak.rs` makes `u32_` and
`records_be` public, `parity7a.rs` lends its `World` to step 8b
(`pub(crate)`) and both 7a drivers take `out_hex`; the Python world's
`Popen` now refuses a command holding `None` (a program not found), as
the real one does and as the Rust already did; before, it recorded
"None" and ran. No new place runs a program: `bluray` and `burn` go
through `tools`, so `test_only_update_runs_a_program` is unchanged.

**Not compared**, ported all the same: real time and real threads. The
timer that says "burning" after a while and the threads of `burn_many`
run in the Rust as in the Python, but the cases give a timer that never
fires and run the writers one after another, so when they happen is not
compared; what they do with the answers is.

**Cases.** bluray 1,903 and burn 777: 2,680 in all. Each test counts the
cases that ran and those refused per function. They pass byte for byte
under Python 3.11, 3.12 and 3.13.

**Speed.** `python rust/tools/bench.py bluray burn` (best of 3): bluray
2.53 s against 0.45 s, 5.2 times with the start taken off; burn 0.67 s
against 0.23 s, 2.0 times; 4.1 times for both.

**Python faults found** (ported as they are, not fixed here):

* `bluray.copy_compliance`: a probe whose `level` is `None` raises
  `TypeError` from `info.get("level", 0) > 41`; `hardware_problems` reads
  it with `or 0`.
* `bluray.coded_for_fields` lets `FileNotFoundError` (ffmpeg missing)
  escape, where `idr_slices` catches `OSError`.
* `bluray.write_bdmv`: a title or menu with no stream reaches bdmvkit as
  `None` and ends in `TypeError` from `os.path.abspath`, after the BDMV
  folders are made, not in an error that names it.
* `burn.burn_many` with no writers burns nothing and says
  `"verified": true` (`all([])`).

## 421. Rust port, step 8c: web, scaffold, testdisc, projecttemplates, clipboard, buildqueue

Step 8c ports six more modules to `rust/` (oncemore-core, standard library
only), each compared with the Python byte for byte by the parity test as
in step 7 (§413, §414): `web`, `scaffold`, `testdisc`, `projecttemplates`,
`clipboard` and `buildqueue`. The Python still runs and ships; nothing a
disc is made of changes.

* **web** (`rust/src/web.rs`): the site and the MP4 export: the audio and
  video arguments, the height and frame of each title, the encode of a
  title or clip through step 7a's `Encoder` (ffmpeg run through
  `tools::Host`, so it is recorded and answered as in 7a), WebVTT
  captions and chapters, `disc_data` and `disc.js`, the stills and
  transitions, `build_web` (the `.<name>.part` folder, the player's files
  copied, the work folder and its log kept on failure as
  `build._remove_on_failure` does), and `export_mp4` (ffmetadata, the
  chapters, one file or the titles joined). `build.inspect`, the reporter
  and the menu renderer (`MenuRenderer`, which draws with `menu.MenuBuilder`)
  are the caller's, as traits (`Inspect`, `Reporter`, `Menus`).
* **scaffold, testdisc** (`scaffold.rs`, `testdisc.rs`): the sample
  project and the test disc's project, buttons and checklist, and `init`
  (the folders, the media made with ffmpeg recorded and answered, the
  menu font found through the font list given as data, linked or copied).
* **projecttemplates** (`projecttemplates.rs`): saving a project as a
  template, the library listed, renamed and deleted, the manifest and its
  files, a new project made from a template, and importing a template's
  menus, titles and playlists into an open project (free ids, links made
  to follow the renamed ids, the recordings left out).
* **clipboard** (`clipboard.rs`): `read`, `free` and `paste` of the
  app's payload, with projecttemplates' renaming and linking. The task
  said the macOS pasteboard is reached through a program; it is not:
  `clipboard.py` never reads or writes the system clipboard (the app's
  page does, and the server is given the payload), so there is no
  command to record, and the cases give the payload.
* **buildqueue** (`buildqueue.rs`): the output folder and name, a
  build's output, and `run`. `buildqueue.py` has no thread and no timer
  (the GUI server runs the queue in its own job); the builds and the
  reporter are a trait, `Builds`, and the parity drivers record each call
  to it (its name, arguments and keyword arguments) in order, with each
  build's result or error given by the case, so the events are compared
  as a list.

Shared code changed: `pyos::makedirs` now works as `os.makedirs` does
(the parent made first, then the folder, the error naming the folder that
failed, errno 17 as FileExistsError), which the earlier version did not
for a file in a folder's place (NotADirectoryError named the wrong path);
`build::made_menu_ids` (new) gives projecttemplates' `_made_menus`, None
when a title or menu has no id (Python's builder stops with KeyError
there, where the Rust builder is lenient on data the schema refuses);
`clirun::nfc` is public; `parity7a::world8c` lends 7a's recorded world to
the 8c driver. No new place runs a program: the `Command::new` count of
`test_only_update_runs_a_program` is unchanged.

**Cases.** 1,122 new cases (`web` 360, `scaffold` 70, `testdisc` 102,
`projecttemplates` 150, `clipboard` 170, `buildqueue` 270), driven by
`tests/rust_parity_cases8c.py`, `tests/rust_parity_cli8c.py` and
`rust/src/parity8c.rs`: each in its own folder, every program run
recorded (command, folder, environment) and answered by the case, and
every file left compared (size and text or SHA-256, links and their
targets). Sites built and refused, titles and clips encoded, MP4 exports
one file and joined; init into empty, full and blocked folders, with and
without a font; template libraries damaged and whole, templates saved,
made projects, renamed, read and deleted; payloads of every kind pasted,
foreign, old and broken; queues of every format with builds that pass,
fail and are cancelled. `python rust/tools/bench.py web scaffold
testdisc projecttemplates clipboard buildqueue`, start taken off: 3.1 s for
Python against 1.5 s for Rust, 2.1 times (`web` 1.9, `scaffold` and
`clipboard` 3.5, `projecttemplates` 2.9, `testdisc` 2.2, `buildqueue`
2.0); most of both is writing each case's folder and reading back what
it left.

**Python faults found**, ported as they are (Method A), not fixed here:

* `clipboard.paste`: a pasted menu without an id, or with an id that is
  not a string, stops with TypeError ("object of type 'NoneType' has no
  len()"), not a refusal in the app's words.
* `projecttemplates` structure: a menu of names without an id puts None
  into the set of menus gone.
* `web.encode_title` of a clip title whose clips have no duration (no
  inspect): TypeError formatting None; a height of 0: ZeroDivisionError.
* `web.export_mp4` leaves its work folder in place when it fails with
  anything but Cancelled.
* `web.title_chapters` names chapters "None 2" when the title has no
  name.

**Not ported in this step:** `web.MenuRenderer` and `menu.MenuBuilder`
(the menu pictures; given by the caller), `build.inspect` (given),
the builds `buildqueue` runs and the GUI endpoints that call these
modules, and reading the system clipboard (no module does). The NFC of a
font file's name is still the kana-only one of §417.

## 422. Rust port, step 8d: the MCP server

Step 8d of the port (method A, §396): `oncemore mcp` (oncemore/mcp.py) in
Rust, `rust/src/mcp.rs`, beside the Python, which stays the code that
runs and ships. `oncemore-core cli mcp [--root DIR]` (and `cli-as X.Y.Z
mcp`) starts it where step 7e stopped with status 69. The standard library
only, as before.

**The protocol, as the Python server does it.** JSON-RPC 2.0, one message
a line on stdin, one answer a line on stdout. stdin is read as Python's
text stream reads it: in chunks of up to 8192 bytes, each decoded as
UTF-8 before any of its lines is used (a byte that is not UTF-8 ends the
server with a traceback and status 1, the lines of that chunk unread),
"\r\n" and "\r" made "\n" (a "\r" at the end of what has come waits for
the next byte), each line stripped of Python's whitespace and read by
json.loads's rules (pyjson: NaN, Infinity, ints of any size up to 4300
digits, a repeated key's last value in its first place, each Python's
refusals); the answer is json.dumps with ensure_ascii=False. Both eras:
`initialize` (2024-11-05 to 2025-11-25, an unknown version answered with
the newest) and 2026-07-28 with the version and client capabilities in
each request's `_meta`, `server/discover`, the `resultType` and server
info of a modern answer; notifications and responses unanswered; the
same codes and words for an invalid request, a parse error, missing or
unsupported versions, params that are not an object, unknown methods and
tools, arguments that are not an object; a call's arguments checked
against the tool's schema by schemalite, the problems said as a tool
error. The tool list is the Python server's own (`rust/src/mcp_tools.json`,
written from `Server.tool_list()`), the presets' ids put in from the Rust
presets, so tools/list is the same byte for byte; so are the
instructions.

**The tools that run here**, with the menu font found as the command line
finds it: `project_format`; `create_project` empty and from a preset;
`read_project` (the project, its media as the app lists them, its check);
`write_project` and `edit_project` (RFC 7386 merge patch; checked with the
files first and not written when invalid; a backup kept as the app keeps
one); `import_media` (the copy keeps the file's times); `validate` with
`media: false` (cmd_validate run in the Rust command line, its result and
warnings); `simulate` when ffmpeg does not draw text (the simple layout);
`convert_chapter_menu`; `build_status` (no build is ported, so no job is
known: "no such build"). Every tool's checks of its folder come first, as
in Python: an empty or relative path, one outside the roots (`--root`,
default the home folder; `~` and `~user` expanded as expanduser does),
links resolved, a NUL in the path said in os's words, no project in the
folder.

**Not ported yet** (`NOT_PORTED_TOOLS`): these make the same checks of
their folder and arguments, then answer a tool error, `isError: true`,
with the text "<tool> is not in the Rust core yet: it needs ..." and the
hint to run the Python oncemore, and `structuredContent` `{"error",
"code": "not_ported", "params": {"tool"}}`, as step 7d answers 501 and 7e
exits 69: `create_project` with `sample` or `test_disc` (scaffold,
testdisc), `validate` with media (build.inspect; the project is loaded
with its files first, its refusal said, and without ffprobe the Python's
"Missing external tools" is said, as build.inspect asks for it first),
`preview_menu` (menu), `simulate` when ffmpeg draws text (menu.MenuBuilder)
or on a title made of clips (encode.probe; without ffprobe its refusal is
said), `chapters_from_names` (silencechapters; the names, the names file,
the numbers and the marker are checked first), `import_psd` (psdmenu's
files; the .psd's path checked first), `project_templates` and
`import_from_template` (projecttemplates), `build` (the build) and
`doctor` (tools). `cli mcp` runs now, so `rust_parity_cmdline`'s list of
not-ported commands drops it; clirun's NOT_PORTED_COMMANDS keeps its line,
unused, so that the other steps' edits of that list merge.

**Changes outside the new files**, each in its own block: `clirun.rs`
starts the server for `cmd_mcp`, and gains `run_for_mcp` (a command run
on a namespace as `Server.run_cli` runs it: its JSON Lines and its error
as raised) and `build_for_mcp`; `CliHost` finds the menu font once for
each disc.font, as project._LABEL_FONTS keeps it, and measures it once for
each path and text, in the server's thread only (it builds many times;
the command line and its parity driver, which runs many cases in one
process, find and measure afresh as before); `gui/api.rs` makes `walk` and `backup` public. No program
is run from mcp.rs (has_drawtext and find are gui/sys.rs's, already
counted by `test_only_update_runs_a_program`).

**Where the Rust differs, on purpose.** A lone surrogate escape
("\ud800") is a parse error here: the Rust's strings cannot hold one
(Python reads it, then fails or echoes it by where it is). The free space
is not asked before an import (`space.check` makes no refusal without the
disk's free space, which the standard library cannot ask; as 7d's
upload). JSON nested deeper than Python's server reads (988 on 3.11, 9994
on 3.12, 9995 on 3.13, measured on the running server) ends the server
with Python's RecursionError and status 1; a project file nested near
Python's recursion limit, which its indent=1 encoder would refuse as an
internal error, is answered. A traceback on stderr is one line of the
error, not Python's stack. With HOME unset, `~` is "/" here, pwd's home
in Python.

**Python faults found (copied, not fixed here).** A `_meta` that is not an
object (a string, a list, a number) is an internal error (-32603, "'str'
object has no attribute 'get'") instead of invalid params; so is a tool
name that is a list or an object ("unhashable type"). A byte that is not
UTF-8 ends the server, and the lines read in the same chunk before it are
lost; so does JSON nested past the recursion limit. In
`chapters_from_names`, an int too large for a float (silence, noise,
preroll, match, the lengths and edges) is an internal error
(OverflowError), and a names file or marker outside the roots is said as
"folder: ...". A project file that is a non-empty list, or whose
`disc.output_folder` is not a string, makes `read_project` an internal
error (AttributeError, TypeError in the media list). A path with a NUL is
said in os's words ("lstat: embedded null character in path"; "embedded
null byte" on 3.11). `build_status` can never find a build started before
a restart, and says so, as it should.

**The test.** `tests/rust_mcp_parity.py`, imported by
`tests/test_rust_parity.py` (so CI's parity step runs it): both servers
run as programs (`python -m oncemore mcp --root <folder>` and
`oncemore-core cli-as <this Python> mcp`) on folders made afresh at the
same path from `rust_parity_cmdline.workspace` (examples, the parity
tests' projects, the presets', 30 of the recorded corpus, invalid and
broken ones, a made-up menu font), PATH without programs. About 1,650
lines in 80 sessions: the protocol (705 lines: both eras, every version
case, ids of every type, broken JSON, line ends, whitespace, BOM, big
numbers), every tool's schema refusals, 125 paths, the ported tools on
all 55 project folders (read, validate, simulate with random keys,
convert, write, three random patches, imports), making projects (empty,
labels, every preset, overwrite) and the not-ported tools' checks; streams
not UTF-8, cut short, without a newline, ending in "\r", and nested at
this Python's limit and one past it; the default root, several roots and
"/"; an assistant that waits for each answer. Compared byte for byte:
stdout, exit status and every file left (the backups' names, which hold
the time, numbered). The not-ported tools are checked to answer
`not_ported` (with programs that answer as ffmpeg and ffprobe, so that the
work past them is what is missing). They pass on Python 3.11.18, 3.12.12
and 3.13.18. `cargo test` has the merge patch, the tool list's presets
and the nesting count.

Time (best of five, as programs): starting and answering one ping, 167 ms
for Python against 4 ms for Rust; 50 `read_project` of the RICH project,
0.78 s against 0.19 s (4.0 times); the 55 project sessions as one session
(875 lines), 1.79 s against 1.33 s (1.3 times); 30 `validate`, 0.52 s
against 0.11 s. Without the font caches above the Rust took 2.41 s for
that session, measuring the font again for each build.

## 423. Rust port, step 8f: the library hooks and the build

**The library hooks.** `captions` (7a) and `discimage` (7b) were ported
over an interface to the library (`captions::Dvdcc`, `discimage::Udf`)
whose answers the cases gave. Each now has an implementation on the
crate in `rust/vendor/` (§415), as 7c hooked project, videots,
titlebuttons and bdmenu: `captions::Crate` loads, shifts and injects
through dvdcc (its cues kept as the crate's own between the calls), and
`discimage::Crate` builds, plans and reads images through udfkit (its
UdfError, or what it lets through, raised as the Python raises it). The
7a and 7b cases still give their answers, so both keep their parity;
the new cases `hooks.dvdcc.captions` and `hooks.udfkit.image` are the 7c
recordings of the test disc built as a DVD and as a Blu-ray (and the
cases made from them), run in Python through `oncemore.captions` and
`oncemore.discimage` on the vendored packages and in Rust through
`captions::Crate` and `discimage::Crate` (`rust/src/parity8f.rs`): the
results and the digest of every file written are compared.

**The build.** `rust/src/buildflow.rs` ports what `build.py` does for a
DVD around `project.build_project` (step 2): `inspect` (every source's
media check: picture, sound, LPCM and its 16-bit fit, clips, angles,
captions and subtitles, chapters, scripts, menus and their fonts, link
transitions, the hardware encoder, and the Blu-ray, AVCHD and web
branches up to what bluray answers), the summary and the budget, the
encode cache (keys of titles and menus, entries, the `.running` mark of
a job, pruning to the limit and the `.ref` files), `build` (menus,
titles with their subtitles and LPCM fixed, title buttons, the author
XML, the VIDEO_TS writer, ROM files, `build.json`, the clean-up on a
failure), `build_iso` (the layer break, the image through udfkit, the
lock against a second build, the ISO tools), `transcode` and
`encode_status`. The ported modules are called as they are (encode's
planning, clips, slideshow, avchd, author, iso, layerbreak, space,
lpcmfix, and the crates: captions on dvdcc, discimage on udfkit, the
scripts' compiler and the picture count on vtskit). What the build asks
of modules not ported yet, and of the programs behind encode and the
ISO tools, goes through `buildflow::Env::call` by its Python name and
arguments: the parity driver records each call and answers it from the
case, and the Python driver patches the same functions and records them
the same way. `model::Title` gained the fields the build reads
(`video_mode`, `bd_copy`, `dts_hd`, `audio_peak_bps`, `lpcm_depth`,
`lpcm_dither`). No program is run by the port: no `Command::new` was
added, so `test_only_update_runs_a_program` is unchanged.

**Cases.** `build8f` (`tests/rust_parity_cases8f.py`, driver
`tests/rust_parity_cli8f.py` and `rust/src/parity8f_build.rs`): 297
cases, 39 `hooks.dvdcc.captions`, 26 `hooks.udfkit.image` and 232
`dvdbuild.run`. A `dvdbuild.run` case is a folder of real media (made by
ffmpeg once, probed once for real) copied to the same place for each
side, a project made at random (titles of every kind, menus, subtitles,
captions, scripts, angles, chapters, DVD and Blu-ray, AVCHD and web) and
the steps to run on it: about 90 media checks, 30 builds, 14 images, 10
transcodes, and the answers that fail (a tool that fails with its log,
cancelled, interrupted, VtsError, too little space, a locked or stale
lock, a cache over its limit). What is compared: every step's result or
error (class, message, hint, code, params, details, issues), every call
made with its arguments, the reporter's lines, each title's state after,
and every file left with its digest (an image's size, as it holds the
time it was made). `test_build8f` counts the steps done and refused.

**Rust faults found and fixed.** `bluray.plan`'s menu seconds are the
int 0 of an empty sum, as in Python, not 0.0.

**Python faults found (copied, not fixed here).** `inspect`'s issue for a
link transition longer than a DVD menu names the button's id as its
`menu` parameter (`menu=b.id`). In `_build`, the link transitions use
`mb`, which is made only when there are menus; a link transition comes
from a menu's button, so it cannot be reached.

**Timings** (`python rust/tools/bench.py build8f`): 4.1 s for Python
against 10.5 s for Rust on the 297 cases, 0.4 times. The Rust side is
slower in the crates and in the driver, not in the build: udfkit's crate
takes 7.1 s on the 26 image cases against 2.4 s for the Python package
(the same in 7c's driver), and the driver hashes every file each case
leaves with the crate's std-only SHA-256, where Python's hashlib is C.

**Not ported after this.** `menu` (MenuBuilder: layout, drawing, fonts,
menu text, the menu's encode), `bluray` (the Blu-ray, AVCHD and web
builds: `_build_bluray`, their transcode and status, and their plan,
raise NotPorted), `bdmenu.hd_project` (link effects on an HD frame),
`subtitles`' renderer and muxer, `titlebuttons.mux` and
`compile_buttons`, `videots.write` (which has vtskit write the
VIDEO_TS folder), the slideshow's rendering, `encode.probe`
and `encode_title` (the programs), `linkfx.render`, `load_project`'s
reading of a project into a build and the output name, and the
split-disc plan (a disc of no size raises NotPorted). These are answered
from the cases where the build calls them.

Steps 8a to 8f land on main together, with the Mac app's Rust build
(step 7f, §418), as one change on the branch of step 7. Put side by
side, the branches had added to the same lists (the crate's modules, the
parity driver's dispatch, the case and driver modules, the test's notes)
and each to the same paragraph of the READMEs; these were joined, each
branch's lines kept whole and in step order. §418, written before the
step-8 sections, stands before them. Nothing in step 8 or 7f runs a
program in a new place, so `test_only_update_runs_a_program`'s counts are
those of §417. Together, `cargo test` and the parity, promise, contract,
Mac engine, command-line and GUI tests (195) pass with no skip.

## 424. CI installs what its no-skip steps need, and says so in seconds

The parity steps in CI fail if any test is skipped (§396). Step 7e added a
GUI test that needs Playwright (§416), but only the Ubuntu job installed it.
On macOS the test skipped, and the job failed only after the whole suite
had run, about 15 minutes in. The same miss came back on #289, #290 and
#291, one CI run each, before a15473d added the install.

Two checks now stop this earlier:

* `tools/ci_needs.py MODULE...` runs in each job just before every
  no-skip step. It loads the tests without running them and lists any
  that would be skipped on that runner. A missing tool fails the job in
  seconds, with the test and its reason.
* `tests/test_ci_needs.py` runs with the ordinary tests, so it runs locally
  before a push. It reads `.github/workflows/ci.yml` and finds each no-skip
  step. It checks that the `tools/ci_needs.py` step stands before it.
  It collects every skip reason written in the tests that step loads,
  including the modules they import, as `tests.rust_gui_parity` is
  imported by `tests.test_rust_parity`. For each reason it requires that
  the job installs the tool the reason names (`NEEDS` in
  `tools/ci_needs.py`, for example "playwright" needs `playwright
  install`). A reason that names no known tool fails too, so a new
  tool must be added to the table and to every job that needs it.

Against the workflow of 8fae351, the commit that failed on macOS, the
check reports "macos: tests.test_rust_parity skips without it
('playwright not installed')". The test keeps that case: it removes the
Playwright lines from the macOS job and expects that report.

The same change removes a second copy of the step-7e sentence from
README.ja.md. The step-8 merge had left it there.

## 425. A named program is that program or none; a lock's owner is asked as Python asks

The macOS CI run of #295 failed in three places. Ubuntu passed in all
three.

**The MCP sessions found Homebrew's ffmpeg.** The MCP parity test
(§422) runs both servers with a `PATH` that holds no programs, and it
unsets `ONCEMORE_FFMPEG` and `ONCEMORE_FFPROBE`, so that ffmpeg is not
asked. On macOS, `tools.find` still looks in the `ffmpeg-full` keg
outside `PATH` (§130). The CI runner has that keg, so both servers found
an ffmpeg that draws text. The Rust server then answers `simulate` as
not ported, as §422 says it does, and Python simulates. The test meant
to run with no ffmpeg at all, and on a Mac nothing could arrange that.

A variable that names a program now means that program or none. When
`ONCEMORE_FFMPEG` (or `ONCEMORE_FFPROBE`, `ONCEMORE_XORRISO`, and the
others) is set and names no program, `find` returns none. It no longer
falls back to the bundled copy, a keg or `PATH`. A person who points
oncemore at an ffmpeg wants that ffmpeg. Before, a typo there quietly
used some other ffmpeg; now the missing-tools message says so. An empty
variable still counts as unset. The same rule is in both Rust copies of
`find` (`tools.rs` and `gui/sys.rs`), and the step-7a cases already set
these variables to missing programs with kegs present, so the parity
test holds the two to it.

The MCP test now sets both variables to programs that are not there. The
same change lets `test_cli`'s missing-tools test run on macOS. It skipped
there before ("Homebrew kegs are searched outside PATH").
`tests/test_tool_override.py` checks that a missing named program is not
replaced, by `PATH` or by a keg.

**A stale image lock looked held on macOS.** `buildflow.rs`'s
`pid_alive` read `/proc/PID`, and where there is no `/proc` it said every
process was alive. Python calls `os.kill(pid, 0)`: only "no such process"
means the process is gone. A lock left by process 999999 (a step-8f case)
was free in Python and "being built already" in Rust. Rust now calls
`kill(pid, 0)` too and reads the error the same way.

## 426. Room for the full suites in CI

The macOS job of #289 (step 7) was cancelled at its 80-minute limit. The
parity step had passed, and the full suite had run for 62 minutes without
finishing. On the same commit, Ubuntu took 74 of its 80 minutes. The suite
has grown since 1.6.18, when it took 48 minutes, and the parity tests add
about 15 minutes on each runner. Both jobs now have 130 minutes, and
`tests/test_ci_needs.py` keeps them there.

## 431. The LGPL libraries' copies carry the GPL text too; 2.0 ships its source

LGPL-3.0 is the GPL-3.0 with extra permissions, so a copy of an LGPL
library has to carry both texts. bdmvkit's copies did: `COPYING` and
`COPYING.LESSER`. vtskit's copies in `oncemore/_vendor/vtskit` and
`rust/vendor/vtskit` carried only `COPYING.LESSER`, because
`tools/vendor.py` listed that one file for vtskit. vtskit's repository,
its wheel and its release tag all have both files, so vtskit needs no new
release. `tools/vendor.py` now lists both files for vtskit. The 0.7.3
copies were taken again with `--pypi 0.7.3` and `--rust 0.7.3`; only the
licence file and `UPSTREAM`'s header changed.
`tests/test_vendor.py` checks that every LGPL library lists both files
and that both are in each copy.

The owner's decision for 2.0: in the Rust build of the Mac app, vtskit
and bdmvkit are linked statically into one program. The LGPL then
requires that a person can rebuild it with a changed library. 2.0 meets
this by shipping the complete source: each release carries the source of
oncemore and of the four libraries' crates as built, ready to build. The
app and the README say where to find it. Object files are not shipped,
and the libraries are not linked dynamically. This is done with the
switch to Rust (task "2.0"), not here.

## 427. The Rust port hashes with udfkit's SHA-256, in 1 MB pieces

§423 measured step 8f's DVD build cases at 10.5 s in Rust against 4.1 s in
Python. A trace of one Blu-ray image case (a 120 MB image) showed where the
time went. Writing the image through the udfkit crate took 0.10 s. Hashing
the finished image took 0.68 s. The parity driver read the whole file into
memory, then hashed it with oncemore's own `rust/src/sha256.rs`, which is
plain software. udfkit's `sha256` does the same work with the processor's
SHA instructions where the processor has them.

`rust/src/sha256.rs` now wraps `udfkit::sha256::Sha256`. Its API is
unchanged: `new`, `update` and `hex`. It adds `file_hex` and
`file_size_hex`, which read a file in 1 MB pieces. These now hash every file
the port hashes whole:

* batch's `sha256_file`, which hashes the image it verifies
* slideshow's `_code`
* the file digests of the parity drivers (7c, 8a, 8b, 8f, the 8f build,
  the command line, step 4 and `main.rs`)

The 8f build's tree listing used to read each ISO image whole only to take
its size. It now reads the size from the folder entry.

udfkit uses the SHA instructions only on x86_64. On arm64, which is the Mac
app, it runs its own software rounds, so the gain there is only from not
reading whole files. `rust/vendor` is a copy, so any arm64 change belongs in
udfkit.

The digests are the same bytes: the parity suite passes as before. The
step-8f build cases (`test_build8f`) took 8.8 s in Rust before and 2.6 s
after, against 3.5 s for Python on the same machine (Linux x86_64 with SHA
instructions).

`tests/test_rust_sha256.py` checks three things: the hash is udfkit's, the
piece is 1 MB, and no Rust module hands a whole `fs::read` to `update` or
reads a file whole in a `file_digest` or `sha256_file`. A Rust unit test
hashes a 2.5 MB file in pieces and compares the result with the hash of the
same bytes.

## 428. Rust port, step 9a: the VIDEO_TS writer and the buttons over a title

Step 8f (§423) left the DVD build in Rust answering `videots.write` and
`titlebuttons.mux` from the cases. Step 9a ports both onto the vtskit
crate (rust/vendor, §415).

* `videots::write` follows `videots.write` line for line: titleset 1's
  menu program chains (an intro and its loop for a menu with its buttons
  after the loop point, the link transitions after the menus), a root menu
  of commands in every other titleset, every title with its chapters,
  audio and subpicture streams, palette, cell commands, stills, remote
  keys, angle block and buttons, the video manager's title menu and pads,
  then the crate's `titleset::write` and `vmg::write`. The command texts
  are compiled in the same order as Python compiles them, since the pads
  depend on it. A still menu's hold asks `encode.probe` through the
  caller, as `still_time` already did. `py311` is passed for
  `vmgm_title_command` (§417).
* `titlebuttons::compile_buttons` and `titlebuttons::mux` (one forced
  subpicture per stretch, in subpicture stream 0, written beside the
  stream as `<name>.buttons.mpg`).
* The parity cases are the real calls. `tests/rust_parity_libs.py` records
  `videots.write` and `titlebuttons.mux` while the test disc and the sample
  project are built as DVDs. Each case holds the project file, what the
  build set on its titles (chapters and video mode), the streams it read,
  the menus' layouts, the palettes and `encode.probe`'s answers. Each case
  is replayed by Python and by Rust. The Python replay must also give what
  the build itself wrote. Changed copies of each call make up the
  remaining cases: a missing layout, title file, menu or angle stream; no
  palettes, or palettes of 1 to 17 colours; other chapters, a pulldown
  title, an angle block, the other Python version, a broken project; and,
  for the buttons, other lengths, frame rates and picture sizes, and a
  missing stream. `test_libs` requires at least 18 writes run and 9
  refused, and 5 muxes run and 3 refused. VIDEO_TS is compared by every
  file's size and SHA-256.
* Faults copied from Python: a project whose titleset has no titles
  raises the `max()` error of the running Python version. A missing layout,
  title file or transition stream raises `KeyError`. A menu whose
  `return_to` names no menu raises the `AttributeError` that Python's
  `None.number` raises.

Not ported after this step:

* buildflow still asks `Env::call` for `videots.write` and
  `titlebuttons.mux`. It gets the menus' layouts as JSON from the cases,
  and the step-8f cases stand a recorded VIDEO_TS in for the write. Wiring
  the Rust writer in needs a real `Env` (below).
* the subtitle loaders, renderer and muxer (`subtitles.py`),
* a production `Env` that sends buildflow's calls to the Rust encoder,
  slideshow, linkfx, menu and tools modules,
* `load_project` into a build, and the output name,
* the end-to-end comparison of a whole DVD built by Rust and by Python.

## 429. Rust port, step 9b: the Blu-ray build and split-disc

The Rust build flow (`rust/src/buildflow.rs`, with the Blu-ray part in
`rust/src/buildflow/bd.rs`) now runs `build_bluray`, the AVCHD folder
(`build_avchd`), the Blu-ray image (`build_bluray_iso`), and the Blu-ray
side of `transcode` and `encode_status`, copied from `oncemore/build.py`
in the same order. The real code it uses is Rust: the media check with
`bd=True`, the bitrate plan, the encode cache and its keys, the bdmvkit
navigation and `write_bdmv`, `patch_ig_stream_type`, `avchd::lay_out`,
`discimage::write_bluray`, the size checks and the summary.
`bdmenu.hd_project` is ported too (the project with its menus scaled to
the HD frame), and the link transitions of a Blu-ray menu are drawn from
it, as in Python. `encode.plan_bitrate` takes the capacity as a float, so
`inspect(capacity=inf)` works: the plan shows it as `"inf"`.

Split-disc (`splitdisc.split`, ported in step 5 with the media check
given as data) now asks the real build flow: `buildflow::FlowInspect`
runs `inspect(prepare=False)` with an unlimited capacity, as Python does.

Still answered by the cases through `Env::call`: the encoder
(`bluray.encode_title`, `bluray.encode_transition`,
`bluray.hardware_for`, `bluray.check_hardware_output`,
`bluray.picture_count`), the menu streams (`bdmenu.encode_menu`,
`bdmenu.popup_stream`), the subtitles (`build.bluray_subtitles`),
`encode.probe` and `linkfx.render`. These run ffmpeg or belong to the
DVD build path, which step 9a ports. `HDDisc`'s width, height and
nav_scale are not fields of the Rust project; nothing in the ported code
reads them.

The errors of `splitdisc` (one NUL before their extras) are now read by
`buildflow::parts` too. The free-space refusal's hint and details, which
the Blu-ray cases check as well, came with §432. No new fault of Python was found.

`tests/rust_parity_cases9b.py` makes 153 cases (seed `build9b-429`)
on the step-8f world with a real 1-second Blu-ray clip: about 30 media
checks, 45 Blu-ray builds (pop-up menus, button and title transitions,
angles, subtitles, hardware encoders with too few slices, a disc too
full, no free space, stops), 12 AVCHD folders, 12 images, 14
transcode/encode_status and 30 splits. `test_build9b` checks them byte
for byte and that each operation both finished and failed often enough.
The Python driver runs them in about 1.3 seconds, the Rust driver in
about 1.9.

## 432. The Rust free-space refusal carries its hint and details

`space.check` in Python refuses with a hint (make room, or choose a media
cache folder on another disk) and details (`problem` "no_space", `needed`,
`free`, `folder`), which the app uses to say which disk is full. The Rust
port raised the message alone. A step-8f case with 1000 bytes free showed it
once CI ran the parity cases on #297. `rust/src/space.rs` now raises the same
hint and details, and `test_rust_parity`'s build cases compare them.

## 430. Rust port, step 9c: the ported work behind the server, command line and MCP

Steps 1 to 8 ported modules that the Rust app server (§416), command line
(§417) and MCP server (§422) still answered as not ported. Step 9c connects
those whose work is all in Rust, with the same answers as Python byte for
byte:

* App server: 69 endpoints answered 501 `not_ported`; now 42. Wired:
  settings (get and put), prefs (get and post), update prefs (get and post),
  update status, update reveal, the user's menu templates (list, save, apply,
  delete), project templates (list with the presets, save, rename, delete,
  import), styles (list, save, apply, delete), encode presets (list, save,
  import, delete), paste and chapter files. Settings do not lower a running
  job's limits, as no job runs in the Rust server yet.
* Command line: 26 commands stopped with status 69; now 23. Wired: `clean`,
  `cache` and `template` (list, save, new, rename, delete, import), and
  `simulate` without `--simple-layout`, which lays the menus out with
  `menu.MenuBuilder` (step 8a) and the real ffmpeg, as Python does.
* MCP: 11 tools answered `not_ported`; now 9. Wired: `project_templates`,
  `import_from_template`; `simulate` with an ffmpeg that draws text now lays
  the menus out as above.

Saving a style looks its font's family up with `fc-list`, as
`fontfaces` does in Python: one more place in `rust/src/gui/sys.rs` that runs
a program, counted by `test_only_update_runs_a_program`.

The chapter-file errors in Rust now carry Python's code and params, which
the app shows. A run that writes a project template's manifest is compared
with its "created" time masked, as the other times are.

Still not ported, each needing a full DVD or Blu-ray build (steps 9a and 9b
port it in buildflow), ffmpeg's media work, the network or the desktop:

* App server (42): build, encode, preview, proxy, waveform, transcode,
  slideshows, the build queue, burn, disc images, import disc, drives and
  disc titles; validate with media and split disc (`build.inspect`); scenes,
  frames, probe, adjusted, subtitles, clips, join and slideshow (ffmpeg);
  the simulator's and routing views, menu checks and the names menu preview
  (menu pictures); PSD import; font faces; chapter rename and chapter plans;
  update check, download and start check (network); reveal, open, switch,
  save as and export.
* Command line (23): doctor, init, testdisc, split-disc, import-psd, scenes,
  request, build, export-mp4, iso, batch, queue, burn, transcode,
  preview-menu, print-files, import-disc, gui, validate with media, chapters
  from silences, export-chapters and simulate for a title made of clips
  (`encode.probe`).
* MCP (9): create_project's sample and test disc, validate with media,
  preview_menu, simulate for a title made of clips, chapters_from_names,
  import_psd, build, doctor and build_status.

A title made of clips stops `simulate` before the menus are laid out in
Rust, where Python lays them out first: the answer is "not ported" either
way, and no menu is drawn for nothing.

Tests: the app server's parity requests grew from about 130 to over 200
(`tests/rust_gui_parity.py`, with the chapter-file times compared raw); the
command line's run vectors gained about 45 runs of `clean`, `cache` and
`template`, and `RustCommandLine.test_simulate_laid_out` runs `simulate`
without `--simple-layout` as processes with the real ffmpeg; the MCP parity
gained a templates session and `test_simulate_laid_out`. Both laid-out tests
need ffmpeg, which every no-skip CI job installs (§424).

## 433. Browser tests press the keys the page takes, on a Mac too

§424 installed Playwright in the macOS CI job, so the full suite's browser
tests ran on a Mac for the first time, and 15 of them failed there. The app
was right; the tests were written off a Mac. On a Mac the app takes ⌘ for its
shortcuts and for adding to a selection (`IS_MAC`, `modKey`,
`addsToSelection`), and the browser turns Control-click into a right click.
The tests pressed Control for Undo, Copy, Paste, Duplicate, Preferences, the
Timeline's frame and poster keys, the Preview's chapter keys and adding a
row, a file or a button to a selection.

`tests/pagekeys.py` now asks the page which it is: `mod(page)` is "Meta" on
a page that runs as on a Mac and "Control" elsewhere, as
`test_confirms_330` did already. The layers under the pointer are a
⌘-Control right click on a Mac. Tests that chose by `sys.platform` ask the
page too, so a page told it is a Mac (or not) is tested as one whatever runs
the test. `test_rightclick.test_elsewhere` makes its page run as off a Mac
and sends the events a Ctrl-click sends there, as `test_mac` sends a Mac's.

`test_rotate_flip_and_guides` pressed the Rotate tool at the right edge of
the turned button's box. At 15° that corner of the box lies outside the
button, by an amount that depends on the label's width in the system font,
so on a Mac the press could miss it. It now presses on the button, 15 pixels
right of its centre; the quarter turn and the 45° steps are checked as before.

`tests/test_pagekeys.py` fails on a browser test that presses Control with a
key, holds it, or clicks with Control alone, unless its line says the Control
is on purpose (the Mac test's Control+D, which must do nothing there).

Every changed test passes on Linux as it is. With every page told it runs on
a Mac (`navigator.platform` "MacIntel" before load) all pass but the copy and
paste between two projects: the app leaves ⌘C and ⌘V to the browser's own
copy and paste events (§205), and a browser on Linux sends them for Ctrl+C,
not for ⌘C, whatever the page is told. A real Mac runs them all in CI.

## 434. Share buttons on the site

The site's two pages (`site/index.html`, `site/ja/index.html`) have a row under
the hero buttons: Share on X, Share on Bluesky, Copy link, and the system's own
Share sheet where the browser offers one (`navigator.share`; hidden otherwise).
The X and Bluesky entries are plain links to the services' own compose forms
(`x.com/intent/post`, `bsky.app/intent/compose`) with the page's canonical
address, so the page loads no third-party script and nothing is sent until the
person presses one. Copy link writes the address to the clipboard, or shows it
in a prompt where the clipboard is refused. The sharing image (`og:image`, 1280
x 640) was already in place and is unchanged. `tests/test_site.py` checks that
each page links to both services with its own address and loads no outside
script.

## 435. Rust port, step 10a: the command line builds a DVD

(§434 is the site's share buttons, on another branch.)

`oncemore-core cli build <project> --format dvd` now builds a DVD itself; it
no longer exits 69. `rust/src/prodenv.rs` is the production `buildflow::Env`:
each name the build calls goes to a Rust port and the real programs run, the
same arguments as the parity cases record (`tests/rust_parity_cli8f.py`):

* `tools.*` (find, probe, run): `tools`, through its `ProcessHost`.
* `encode.*` (the titles, the cache keys): `encode`.
* `menu.prepare`, `menu.encode`, `menu.*` and `build.menu_checks`: `menu`
  (prepare also encodes, so the stream is there; encode returns it).
* `subtitles.load_subtitles`, `unfit`, `renderer`, `stream_xml`, `colours`,
  `mux_streams`: `subtitles`, ported byte for byte in this step (method A:
  Python's behaviour, faults included), with the regex engine given groups,
  lazy repeats, look-behind and ignore case, which the subtitle parsers need.
* `titlebuttons.mux`: `titlebuttons`; `videots.write`: `videots` and the
  vtskit crate; images and the UDF through the dvdcc and udfkit crates.
* The free-space check answers "unknown" (it is skipped), as Python does when
  the size cannot be read.

Not ported yet, and the build stops with the not-ported message if a project
needs it: `slideshow.ensure`, `linkfx.render`, every `bluray.*` (so
`--format bluray`/`avchd`), and `--request`/`--at`. The GUI and the MCP
server are not wired to it (GUI 42, MCP 9 not-ported items, as in §430; the
command line goes from 23 to 22). No `Command::new` is added: the programs
run through the existing `ProcessHost`.

`tests/test_rust_parity.py` `RustCommandLine.test_build_dvd` builds the test
disc (`--fast`) and the sample project with Python and with the Rust command
line and compares every VIDEO_TS file byte for byte. It needs ffmpeg, which
every CI job that runs it installs. Timings: docs/measurements/phase0.md
(about the same; ffmpeg's encodes are nearly all of the time).

## 436. Rust port, step 10b: Blu-ray, AVCHD, effects and images on the command line

`oncemore-core cli build` now builds a Blu-ray (`--format bluray`) and an
AVCHD folder (`--format avchd`), and `oncemore-core cli iso` writes a DVD
or Blu-ray image, all on the production `buildflow::Env`
(`rust/src/prodenv.rs`), with the human and JSON results Python's command
line gives. The calls §435 left out now go to Rust:

* `slideshow.ensure` and `linkfx.render`: the `slideshow` and `linkfx`
  ports run with the real ffmpeg (a link transition is drawn by a
  `menu::MenuBuilder` on the project the build drew, the HD one for a
  Blu-ray).
* `bluray.*` (coded_for_fields, copy_compliance, title_max_bps,
  hardware_blocked, hardware_for, hd_frame, plan, encode_title,
  check_hardware_output, picture_count, encode_transition): `bluray`, with
  the plan the build made kept in the Env (`Env::sees_plan`), since the
  recorded arguments leave out the bit rate `title_max_bps` caps at.
* `bdmenu.encode_menu` and `bdmenu.popup_stream`: ported in this step from
  bdmenu.py (the IG stream through the bdmvkit crate, the button commands
  from `bluray::program`); `build.bluray_subtitles` from build.py, with
  `subtitles::Renderer::draw_each`.
* `bdmenu.hd_project` now records the HD frame and the navigation scale
  on the disc (`Disc::hd`), so a `MenuBuilder` lays the HD menus out as
  Python's `HDDisc` does.

Still not ported: `--request` and `--at` (both commands stop with the
not-ported message, so `build` and `iso` keep their lines in
`NOT_PORTED_COMMANDS`), `--format web`, and the GUI and MCP wiring of the
build. Counted as in §430: command line 21 (from 22), GUI 42, MCP 9.

Tests (`tests/test_rust_parity.py`, `RustCommandLine`):
`test_build_bluray` builds the test disc as a Blu-ray and as AVCHD with
both and compares every file byte for byte; `test_effects_and_iso` builds a
DVD with a slideshow (a dissolve) and two link transitions, each side with
its own cache (a transition's file is named by a key that hashes each
side's own code, §435), and writes a DVD image of it and a Blu-ray image of
a plain project. udfkit stamps an image with the time it is written, so the
Rust image is written first and Python then runs with the clock set to the
date in that image's Primary Volume Descriptor; the images are then equal
byte for byte. Both tests need ffmpeg, which every no-skip CI job installs
(§424).

Found, not changed (method A): on a Blu-ray, the HD encode of a slideshow
title can differ from one Python build to the next (two of three builds of
the same project agreed), so the test compares slideshows on a DVD. A
Blu-ray with link transitions numbers its transition clips by the
transitions' file names, which differ between Python and Rust as above, so
two clip numbers can be swapped; everything else matches.

## 437. Rust port, step 10c: every command, endpoint and tool runs in Rust

What §430 counted as not ported is now zero: command line 0 (from 21), app
server 0 of 97 endpoints (from 42), MCP 0 of 17 tools (from 9). Method A as
before: Python's behaviour copied, faults included.

* **Shared work** (`rust/src/work.rs`): what the command line, the app
  server and the MCP server do with real programs is in one `Cx` (inspect,
  the build flow, previews, clips, slideshows, web, MP4 files, burning), on
  the production Env of §435 and §436.
* **Command line** (`rust/src/clirun/media.rs`): doctor, init, testdisc,
  request, `--request`/`--confirm`/`--at` on build and iso, `--format web`,
  export-mp4, batch, queue, burn, transcode, preview-menu, print-files,
  split-disc, scenes, import-psd, import-disc, chapters from silences,
  validate with its media. The progress is written as it comes.
* **App server** (`rust/src/gui/run.rs`, `gui/media.rs`): the jobs, the build
  queue, progress and Stop, pictures, waveforms, playback copies with
  ranges, the checks, the simulator, exports, discs read, folders switched,
  burning and updates. The checks on a request (Host, token, paths inside the
  project) are the frame's, before any handler, as they were.
* **MCP server**: the nine tools left, a build in the background followed
  with `build_status`, and a menu's picture as an image.
* **Stop reaches the programs**: a job's cancel token stops the program
  Python starts through `tools.popen`. The short questions Python asks with
  `subprocess.run` (is there a drawtext filter, a probe) are left to finish
  (`Spawn::alone`): one stopped halfway was remembered as "this ffmpeg has no
  drawtext", and every later build was refused.
* The probe the app keeps has its fractions as text, as Python's `App.probe`
  has; without that `join` lost the frame rates in its notes.

The `not_ported` answers stay in the code for a module that would say so; the
lists are empty and tests hold them there: `test_every_handler_is_ported`
(every `api_*` of server.py is wired, refuses without the token and answers
200 or a 4xx) and `test_every_tool_is_ported`.

Tests, each asking Python and Rust the same and comparing answers and files:
`RustGuiMedia` (five: pictures and checks, the simulator and names, builds
and the queue, folders and exports, playback copies), `RustMcpParity`
(`test_media_tools`), `RustCommandLine` (`test_media_commands`,
`test_requests_and_queue`, `test_burn_commands`). Burning and opening a folder
go to stand-in programs that write down their arguments; the update check
goes to a closed port. Not compared: times, random names, the progress lines,
an image's bytes (they hold the time; §436 compares them), and the random id
ffmpeg puts in a Matroska file. All need ffmpeg, which every no-skip CI job
installs (§424).

Left as it was: Rust does not ask for the disk's free space (Python's
`space.check` before an upload, an import or a build), so a disk too full is
said by the write that fails (§432).

## 438. A release on the Rust engine carries its source

§431 decided how 2.0 meets the LGPL for vtskit and bdmvkit, which the Rust
engine links statically: the release ships the complete source, ready to
build. This is that part.

* `tools/source_archive.py` writes `oncemore-<version>-source.tar.gz` from the
  commit with `git archive`. The engine depends on nothing but the four crates
  in `rust/vendor`, so the archive builds without a download. It is refused
  when a library's crate or licence text is missing from it.
* `release.yml` makes it on the arm64 job and attaches it, with its line in
  `SHA256SUMS`, when the "engine" input is `rust`. A 1.x release carries the
  libraries as Python source inside the app and stays as it was.
* The Rust build of the app has no `_vendor` folder, and with it the licence
  texts were gone. They are now in `Contents/Resources/licenses/<library>`.
* "About oncemore" shows `Credits.html`: the licences, a link to the release
  and one to `docs/REBUILDING.md`, which says how to build the engine with a
  changed library, put it into the app and sign the app again.

`tests/test_source_archive.py` makes the archive and checks that every file
under `rust/` is in it, that no crate comes from a registry, that an archive
lacking a file is refused, and that the workflow, the app and both READMEs
point to it.

## 439. Rust port, step 11a: the free-space check

§437 left one thing out: the Rust core did not ask for the disk's free space,
so a disk too full was said by the write that failed. `space.check` was
ported (step 3), but had no real disk to ask. Now it has, in the five places
Python calls it: a build's plan (DVD and Blu-ray, folders and images),
`transcode` for a DVD and for a Blu-ray, an upload in the app, and
`import_media` in the MCP server. It refuses before anything is written, with
Python's message, hint and details (`problem: "no_space"`, `needed`, `free`,
`folder`), and warns when less than 10 % more is free. A refused upload is
still read to its end, so the page gets the answer.

* **The call** (`space::disk_usage`): `statvfs` on Linux, `statfs` on macOS.
  Python's `os.statvfs` does the same there (cpython's posixmodule.c, 3.13):
  macOS's `statvfs` counts blocks in 32 bits, which overflow at 16 TB with
  blocks of 4 KB; `statfs` counts in 64. On an Intel Mac the symbol is
  `statfs$INODE64`, as the plain name fills the older struct. The layouts are
  those of glibc's `bits/statvfs.h` and Apple's `sys/mount.h`; a unit test
  holds their sizes (112 and 2168 bytes).
* A folder given relative to the current one is made absolute, as Python
  does; the port refused it.
* **For the tests**, `$ONCEMORE_TEST_FREE_SPACE` (bytes) answers in the
  disk's place. It is read by the Rust core only; Python gets the same number
  through a `sitecustomize` module the tests write.

Tests, all in the no-skip CI step (§424): `RustParity.test_disk_usage`
(total, used and free against `shutil.disk_usage` on real folders, and
folders that are not there), `RustCommandLine.test_no_free_space` (every
command that checks, refused, and one run with just enough and its warning),
`RustGuiMedia.test_no_free_space` and `test_more_than_the_disk` (the real
disk asked for a million gigabytes), `RustMcpParity.test_no_free_space`.

## 440. Rust port, step 11b: the app's own page tests on the Rust engine

Until now the Rust engine was compared with Python's answer by answer. The page
itself was driven against the Python server only. `python tools/test_part.py
--engine <oncemore-core>` runs every file that drives the page with the Rust
engine as its server (`EngineApp` in `tests/test_gui.py`, `ONCEMORE_TEST_ENGINE`),
and the CI job `ubuntu-app-rust` does so on each pull request.

* A test that changes the Python server from inside, or looks in it, says so and is
  skipped there (`only_from_outside`): the change would not reach another program.
  What such a test is about has to be covered in another way; the list is in the
  log of the job.
* The first whole run: 99 files, no failure that was the engine's. Three failed for
  what the tests did: one changed the environment of a server already running, one
  ran at a low priority already, one was a fault of the page both engines showed
  (§467).
* **A panic does not end the app.** The server answers each request on a thread of
  its own, and a panic there closed the connection without a word and left the locks
  it held unusable, so each later request that took one panicked too. A request
  that panics is answered now with 500 and the code `internal` (`guarded`), and a
  lock is taken whatever became of the one who held it last. A job that panicked was
  already said to have stopped (§437).

* **The Rust core's own tests** (`cargo test`, 54 of them) were never run in CI. They
  are now, on Linux and on macOS.

Tests: `tests/test_ci_needs.py`; `gui::tests` in `rust/src/gui/mod.rs`.

## 441. Help: a menu of names or a chapter menu

A user with a chapter menu of thumbnails asked whether the menus `program` to
`program-4` were needed. The manual said that a list of names makes them, but
not how they differ from a chapter menu, that one of the two is enough, or
what to change before deleting them (the disc's start and the title's end may
point there). Both manuals now have a section on it, and "When something goes
wrong" names the menu `program` and links to it. The chapter menu's label size
is given as 2 or more, as the schema has it (§309), not 6 to 40.
`tests/test_manual_menus.py` checks the section, the names of the settings it
uses against the app's own, and the links.

## 442. Help: questions and answers

The question of §441 ("do I need these?") is one of many: the manual says how
each thing is made, not which of two like things to use, what may be deleted
or what a name the app chose means. Both manuals now have "Questions and
answers" (`{#faq}`) before "When something goes wrong": 67 questions in ten
groups, from the issues, the release notes and the names and warnings the app
shows. An answer starts with the answer, names the place in the app's own
words and links to the section with the detail. It has no lists in lists, which
the help cannot draw.

What the sections lacked was put there: Quick disc, `removed/` and the hidden
folders, Remove unused files, Convert to ordinary menus, Use for every title, a
menu's ID, how much fits a DVD (from `encode.plan_bitrate`: the check's
warning below 4.5 Mbit/s), Split into two discs, Fast encoding, Pause and the
queue. What was stale was corrected: links to chapters follow when one is added
or removed (§151), the ranges of the sound's delay and volume, a pop-up menu
that shows more than its buttons, a subtitle track's own size (§338), and the
Build panel's folder, which is called Destination.

`tests/test_faq.py` checks that both languages have the same groups, questions
and links, that every link of the manuals leads to a heading, that the words in
bold are the app's own in that language, and that no list is nested.

## 443. The help on the site, from the app's own manual

The site had no help, and its install section still said that the Mac app was
to come. `tools/site_help.py build` makes `help/` and `ja/help/` from the
app's two manuals, with a search field, and `updates/` and `ja/updates/` from
the release notes, which are in both languages. In the app's own help, italics
after a Japanese character showed their asterisks; they no longer do. `pages.yml` runs it at each publication, and publishes when a
manual, the version or the release notes change on main; the pages are not
kept in the repository, so they cannot fall behind it. The menu reference is
made by the app from its menu bar and is not on the site; the page says so.

So that the manual itself does not fall behind the app, `release.yml` runs
`tools/site_help.py check`: a release in which `app.js`, the project schema or
the command line changed since the last one, and either manual did not, is
refused. When the change needs no words, the release notes say so in a comment
(`<!-- help: no change needed: <why> -->`). It cannot judge whether the words
are good; CLAUDE.md asks for them in the same change. Tests: `TestHelpPages` in
`tests/test_site.py`.

## 444. Tests that count what a page does wait for the count

`test_burn_cancel_asked_in_page_while_the_writers_go_on` failed on the macOS
runner: 2 progress requests in 1.5 s, not 3, the machine being busy. What it
checks is that progress goes on while the question waits, not how fast. It and
the two like it in `tests/test_app_293.py` now wait, up to 30 s, until the page
has asked that often, and check that the question is still open. (§439 to §443
are on branches of their own.)

## 445. CI runs the suite in parts, and the Rust comparison once

The macOS job took 106 minutes, 37 of them for `tests/test_rust_parity.py`,
which ran twice: in its no-skip step and again in the whole suite. It now runs
once, in `ubuntu-rust` and `macos-rust`, and the other test files are dealt
out to two jobs a system by `tools/test_part.py` (36 and 27 minutes by that
run's times). No test is left out: `tests/test_ci_needs.py` checks that the
parts are every file, each once.

## 446. The assistant, and a flowchart that can be read

A user sent the flowchart of a disc with one video, 38 chapters, a list of
names in four pages (§386) and the app's own chapter menu in five: 38 lines
from the list to the title, a box a page, and five red boxes of a menu nothing
opened, said five times below without a way to put it right.

* **The flowchart** draws a menu made in pages as one box with its number of
  pages, and links that go the same way as one line; its tooltip counts them.
  "Show each page of a menu" draws them all. The lines of the box under the
  pointer stand out. Pages are the app's own chapter menus, and `<name>-2`,
  `-3`… when each is opened from the page before it: a menu only named alike
  stays its own.
* **The assistant** is a line under the tools, there on every screen: the first
  thing wrong with the links with buttons that repair it, or the next step
  (§167's, which was in the Project panel and is there still when the assistant
  is put away). More opens what a viewer meets in order, every problem, what is
  often done on this screen (the guide's tasks, §318) and the manual's
  questions (§442), searched as one types. No network and no AI: the project,
  the guide's table and the manual. Help > Assistant puts it away and back; the
  choice is one of the kept preferences (§187).
* **The repairs** of a menu nothing opens: a button on the disc's own menu, the
  Menu key while its title plays, or doing without it. With a list of names and
  a menu with pictures for one title, keep either: what led to the other leads
  to it. Each is one edit that Undo takes back, and the line says what was done.

The engine's notes are unchanged: a page is still an item of the check, as the
command line needs. Tests: `tests/test_assistant.py`.

## 447. A name's title stays whole on a label's second line, and the colours where the button is

The same user wanted "36. A-KEY KIDS選抜 『RUN3 BLOCK』" broken before 『, not
inside it. A label on two lines whose break falls inside brackets (『』「」（）
【】 and the like) is now broken before the bracket when what is from it on fits
the second line (`project._whole_bracket`, `labels.rs` the same); otherwise as
before. §355 stays: a name is one line everywhere but there (§448).

They also asked whether the yellow of the first button was the colour while
selected, and could not find it: it was only in Menu > Edit menu colour set and
in the menu's own Properties. The colour set is now in a button's Properties
too, saying that every button of the menu has it, and under Chapter menu in a
title's Properties (`auto_chapter_menu` had the keys, the app no controls).
Tests: `tests/test_labels_447.py`.

## 448. A chapter's name and its line break, edited on the chapter menu

Where a label breaks is seen on the chapter menu, and its name was edited
somewhere else, in a field of one line. A chapter clicked in the picture of the
app's own chapter menu now opens its name there, on two lines: Enter is where
the second starts. The number of a chapter in the timeline, clicked, opens the
same editor (a drag still moves the chapter): a chapter just added there is
named there. The Monitor's list of chapters, the only place before, stood under
a hint of the clips squeezed to one letter a line; the hint has its own line now.
A timeline still waiting for its video is not drawn for a title made of clips
since (the error of the page seen once in the tests).
The project keeps the break in the chapter's `name`; it is
where the label breaks when labels may take two lines, and a space everywhere
else (the MP4's and the web's chapters, lists, one-line menus), as §355 has it.
`Title.chapter_breaks` holds the two lines beside `chapter_names`, in Python and
in Rust. Another edit of the chapters keeps it; a new name in the Monitor's list
is one line again. Tests: `tests/test_labels_447.py`.

## 449. 1.6.27: names edited where they are seen, the assistant, the help on the site

The wishes of §446-§448 and the help (§441-§443) go out together with the Rust
steps 10b and 10c (§436-§438), in one pull request and one run of the CI. The
app still runs on Python. The version is 1.6.27 in `oncemore/__init__.py`,
`pyproject.toml`, `rust/src/contract.rs` and `contract/contract.json`; the notes
are `docs/release-notes/v1.6.27.md`.

## 450. The numbers of the chapters after an added one

A chapter added between numbered names ("19. …", "20. …") left every later
name to be renumbered by hand. The editor of a name (§448) looks at the number
the name starts with and offers to make the row of numbers after it follow:
"20→21 … 36→37". It is ticked when that number is already taken by the next
name by what was typed, and not when a gap would be closed, which may be meant. A row is numbers
counting up by one; names without a number between them stay as they are, and
the row ends at the first number that does not follow. The writing is kept (two
digits, full-width digits), and so are line breaks. All of it is one step of
Undo, and the buttons of a menu of names follow as they do for one name.

## 451. Things that were hard to find or to understand

The app was gone through as a person new to it would, and what stopped them was
changed:

* The list of links is in groups (menus, chapter menus, titles, chapters, other),
  chapters show their names, and a menu's buttons are last.
* A button just added stops the disc when pressed. Properties says so under the
  link, and the assistant lists it with a way to the link.
* The warnings of the status bar are in the app's words, one for all the pages of
  a menu, each with a button that opens what it is about.
* A chapter menu the app makes has actions in Properties and in its right-click
  menu: open its settings, convert it, stop making it (what loses its link is said).
* The project's list has a row for the disc's settings, and says which menus are
  the pages of a menu of names. Their ids stay as they are.
* What follows a video stands right under the title's name, and "Automatic" says
  where it goes. The guide has it too.
* A chapter added to a title with a menu of names, and a copied button, say what
  they did not do.
* Labels of Properties take two lines instead of being cut; up, down, left and
  right are in the app's language; the menu's tab shows the menu that is open from
  the start; a click on the menu's picture takes the Delete key from the project's
  list; the check says that it is running.

Tests: `tests/test_easy_451.py`.

## 452. A chapter's thumbnail, chosen on the chapter menu

A user looked for where a thumbnail is adjusted, asked what the yellow time
beside a chapter was, and wished to do it while seeing the menu. The editor that
opens from a chapter in the menu's picture or from its number in the timeline
(§448) now has the picture too: a slider over the chapter, steps of a second and of a frame, and
"Automatic". Only what was moved is written, as the chapter's `poster`.

The button beside a chapter dropped the frame when pressed while one was set, so
choosing again took two presses, the first of which looked like a mistake. It
now takes the frame at the playhead, and goes back to automatic only when pressed at the same
place. Its tooltip says what yellow means. Test: `tests/test_easy_451.py`.

## 453. The project preview plays the video

A user tried the disc and saw black in every title: the preview showed a still
of the chapter's first frame, and their acts start in the dark. The screen now
says that it is a still, and ▶ on the remote (or Space) plays the video from there, with its sound,
from the small copy the Monitor plays. At the end of a chapter the player goes
on as the disc does, by the key that did it before (`play`); any key of the
remote moves it, and it goes on playing in the title it comes to. A menu ends it.

The thumbnail's buttons (§452) step 3 seconds too, as the same user asked.
Test: `tests/test_easy_451.py`.

## 454. A thumbnail chosen, on every menu that shows it

A user chose a chapter's poster frame and the chapter menu did not change. It
had been made ordinary menus, whose buttons keep a time of their own. A poster
set, moved or cleared now sets the time of every menu button that shows that
chapter's picture (`thumbsFollow`, in each edit's own undo step), and a chapter
renamed renames the ones that carry its name. The editor of §448 and §452
opens from such a button too (Properties, right-click).

The menu editor also drew such a button's picture at the chapter's start plus
its time; the disc takes the time in the title, and now the editor does.
Test: `tests/test_easy_451.py`.

A project without titles is not asked the way through its disc (the server
refuses it). Test: `tests/test_assistant.py`.

## 455. What follows from a chapter changed

1.6.27 let a chapter's name and thumbnail be edited on the menu. What a person
meets next was gone through, and these were put right:

* *The editor of a chapter* (`editChapterLabel`): ▶ plays the recording's
  playable copy (`proxyReady`, shared with the simulator) between the
  chapter's start and end, and where it is stopped is the thumbnail; the time
  is a field; ◀ ▶ and a press on another chapter keep this one and open that
  one; the way to the offset of every automatic thumbnail. Name, thumbnail and
  the numbers after it are one undo step.
* *The chapter menu's own words* (heading, BACK, PREV, NEXT) open where they
  are, and its pages turn beside them.
* *Numbers*: a chapter deleted, or a number typed in the Monitor's list,
  offers to move the numbers after it (`S.chOffer`, gone at the next edit).
* *The menu of names* kept a deleted chapter's name and missed an added one.
  `silencechapters.remake` (`POST /api/names_menu_remake`) writes it again
  with `apply`, from the chapters as they are, their times and posters not
  touched. It is offered when its buttons are not each chapter once (a first
  chapter with no name may be missing: the part before the first act), and is
  always in the menu's Properties. Names with numbers of their own are not
  numbered twice. A person who left a name out on purpose closes the note.
* *A person's line break* in a label too long is kept, each line cut on its
  own (`_label_lines`).
* *A chapter moved* past its thumbnail's moment makes it automatic again. One
  set outside its chapter on purpose is left.

Tests: `tests/test_easy_451.py`, `tests/test_labels_447.py`,
`tests/rust_gui_parity.py`.

## 456. A title plays by itself in Try the disc

§453 made ▶ play a title's video; a title set to play first, or after another,
still stood on its first frame, and a user took it for not playing. A title now
plays as soon as the disc comes to it, until it is paused; a menu starts it
afresh. The Mac app lets the page play without a press
(`mediaTypesRequiringUserActionForPlayback`); a browser that wants one for sound
plays it silent, and ▶ gives the sound. Test: `tests/test_easy_451.py`.

## 457. CI runs several tests at a time, and fewer Mac jobs

A pull request took more than an hour: each job ran its tests one after
another (the last whole runs: 80 minutes on a Mac, 51 on Linux), and its seven
Mac jobs waited for one another, since GitHub runs five at a time.

* `tools/test_part.py` runs as many test files at a time as the machine has
  processors, the slow ones first; `--no-skip` does so test by test for the
  Rust comparison, and fails on a skip as the step before it did.
* On a Mac a pull request leaves out the files that only drive the page in a
  browser (`browser_only`). Linux runs them all, and a nightly run has them on
  a Mac too. No test is left out of CI.
* A pull request makes the Intel app in release.yml and the other in ci.yml,
  not that one twice. Five Mac jobs are left, or four when the app's own files
  did not change.
* A newer push stops the run of the one before.

`tests/test_ci_needs.py` checks the parts, the number of Mac jobs, and that a
failure or a skip still fails a run.

## 458. The disc walked through, and what was not as the disc

A user's first-play title did not show in Try the disc: opened from a menu it
started at that menu. The app was then walked through from end to end (chapters
and names; menus, links and playing), and what was found was put right:

* *Try the disc* starts as the disc does; the menu being edited is a button
  (`S.simEdited`). A title of clips plays the clips joined, as the Monitor does,
  so its in and out points hold. The video plays on over the chapters, and the
  player is asked only where the disc goes elsewhere. A key is sent with the
  time the video is at (`simHold`), and one the disc presses by itself is
  dropped when the person's came first. The buttons over a title follow its
  time. A menu with a number of plays times out (`simWait`: its length, then
  the part after its loop point). A picture held by hand is held. `resume`
  carries the time. What is not played here (a menu's moving picture and
  music, a chosen audio track, subtitles) is said.
* *A converted chapter menu*: `silencechapters.relabel_pictures` fits a changed
  name under its picture with `_label_lines`, on as many lines as the menu has;
  a label is a chapter's however its lines are broken. A deleted chapter's
  picture goes with it, since it would play another chapter.
* *Numbers of the names' own* stay in a pasted list, and the menu then does not
  number them again; they used to be taken off, with a menu or without.
* *A menu's number of plays* has what follows right under it, and says that the
  disc stops while that is not chosen.
* The chapter menu's background picture, colour and music are in Properties. A
  picture chosen takes the background video off, which hid it.
* The assistant says a title by its name, offers to play one nothing leads to
  first or after the main title, and says where a menu left alone goes.
* Smaller: Properties start at the top for another item; the offers under the
  chapters stay in view; chapters imported keep their thumbnails, and the menu
  of names is offered to follow; a template's empty title is offered the video.

Tests: `tests/test_walk_458.py`, `tests/rust_gui_parity.py`.

## 459. Files, saving and building walked through: what was wrong is said early, with the way out

The second half of the walk of §458 (files, saving, checking, building).

* *The project's folder moved or renamed while it is open*: a save used to be
  answered "changed elsewhere", and the reload that offered dropped the edits.
  It is its own answer now (`project_gone`, 409, in both engines). The edits stay in
  the window; opening the folder where it is now puts them in again when the
  project there is at the revision last saved here, and asks first.
* *A video imported again under the same name* is offered to take the old one's
  place wherever that is used. Both files stay, and it is one undo step.
* *Replace a missing file* chose any file with the same extension. It now offers
  only one of the same name; anything else is chosen, from the project or the Mac.
* *A file replaced outside the app*: its time and size are noted when the window
  loses focus and compared when it has it again; what was read of a changed
  file is read again, and its pictures are asked for anew (`v` in their address).
* *Chapters after the end* of a shorter video are one line for each title, with a
  button that deletes them, instead of a line for each.
* *A disc to burn with no drive found* is asked about before the encoding; an
  image is offered instead.
* A picture rate under the lowest one is said in the app's language, with the
  button that splits the show. A result says when the project was changed after
  it. The Build panel keeps its height while a job is shown in it, and
  the job is right under its buttons, not below the settings: the step under
  way first, how it ended above the steps.
* A path typed in *Import from disc*, *Link files* or *Burn image to disc* before
  the first folder had been listed was replaced by that folder's path. It stays.

Tests: `tests/test_walk_459.py`, `tests/test_save_safety.py`.

## 460. Tests that pass only on a fast machine are found before CI finds them

Three CI runs in a row failed on tests that passed here: a panel read before
its answer had come, a question asked half a second after an edit, two backups
made in the same second. Each had been right only while the machine was fast.

* `ONCEMORE_TEST_SLOW=700` makes the test server's `/api/` answers up to 700 ms
  late, each by another time, so they also come in another order.
* `python tools/test_part.py --slow --changed` runs the page tests in the files
  changed since main that way, and those files once more without the delay. It
  is run before every push, and by CI's `ubuntu-slow` job. All page tests run so
  at night.
* It does not find what depends on the clock or on the Mac: two backups of one
  second have their own test (`BackupsOfOneSecond`).
* What the first run of all page tests found was the app's own: the queue's list,
  asked for before a build was added and answered after it, took that build off
  the page and stopped following it. An answer older than what is shown is
  dropped now.

Tests: `tests/test_ci_needs.py`, `tests/test_app_293.py`.

## 461. A name that is cut is said; one name for one thing

* A chapter menu cuts a name too long for its place with "..." (§197), and only
  a careful look at the picture showed it. Over the menu, the page now says
  which chapters are cut, how to shorten or break a name, and has a button to
  the label size. `/api/preview` gives each button's `label` as it is drawn, in
  both engines; the page compares it with the chapter's name.
* The picture of a chapter was a "thumbnail" in the menu's settings and a
  "poster frame" in the timeline, and the folder of a build was "Destination"
  in the Build panel and "Output folder" in the disc's properties. It is
  *Thumbnail* and *Output folder* everywhere. The help still finds "poster
  frame", the word of the classic apps. The project file's `poster` stays.
* Undo and Redo changed things that were not in view, in silence. The status bar
  names what changed, by comparing the project before and after.
* A chapter could be deleted only in the title's list. Its right-click menu is the
  same on the chapter menu's picture, in the timeline and in that list. When the
  page in view goes with its last chapter, the page before it is shown.

Tests: `tests/test_names_461.py`.

## 462. An answer that comes late goes only where it was asked for

The slow run of §460 found a dialog that wrote its list of folders into nothing.
Every command of the app was then run with its dialog replaced before the first
answer had come, and every answer that replaces the project was looked at.

* *A list for a dialog that is gone* (opening a project, linking files, importing a
  disc or a template) raised an error, or filled the dialog that had taken its
  place. It is dropped now; an action that failed after its dialog was closed is
  still said.
* *A dialog that opens after a wait* (new menu, backups, the help and others) took
  the place of one opened meanwhile, with what was typed in it. It does not open
  then. What a print or an export made is said in the status bar instead.
* *What the server made of the project* (a paste from another project, a chapter
  menu made ordinary menus, titles from a disc, parts of a template) was put in as a
  whole. An edit made while a disc was copied was lost, and with another project
  open its content was overwritten. `putAnswer` takes each part from the side
  that changed it, title by title and menu by menu; when both changed the same
  part, or another project is open, nothing is put in and the app says so.
* *Open recent project* opened by place in the list, so a list that came anew while
  the menu was open opened another project than the one shown. It opens the one shown.

Tests: `tests/test_late_462.py`.

## 463. The Mac's own typeface in both skins, one pixel larger

* The Modern skin always asked for the system's typeface (San Francisco, with
  Hiragino Sans for Japanese). The Classic skin asked for Segoe UI and Tahoma, faces
  of another system; it asks for the Mac's now, in its own small sizes.
* Modern's sizes are one pixel larger: 12, 13 and 14 px for what is read, 11 px for
  marks on the timeline. Sizes that were written as numbers follow the
  tokens, and in Classic none is smaller than it was.
* Properties is 300 px wide instead of 280 (a width set by hand stays), and the
  timeline's two times are shown whole; the last digits were cut.

Tests: `tests/test_type_463.py`.

## 464. A change to the page is tried by every test that drives it, before a push

Four tests of 1.6.28 failed in CI, not here. Two opened a recent project by its
place in the list (§462); they would have failed here, but the check had been run
before that last change and only a few tests after it. The other two were in files
nothing had changed, so `--changed` did not run them: one held the old width of
Properties (§463), and one found a fault:

* *The menu's picture moved down* when several objects were selected, because the
  align buttons came in above it; the pointer was then on another place, and a
  click near the picture's edge no longer cleared the selection. They come under
  the picture now.
* `python tools/test_part.py --slow --changed` also runs every file that drives the
  page, at normal speed, when anything in `oncemore/gui/` changed. In CI the
  other jobs do that. It is run after the last change, whole, not in part.
* Two more tests failed in CI's slow run alone, where the answers' delays are drawn
  anew each time: one played a video for 1.2 s and expected it to have got far enough,
  one chose two files and expected them in the order chosen. They wait for the picture
  to pass the point, and for the first file, and so do four others that waited a fixed
  time for something to appear. A fixed wait is right only for "nothing happens".

Tests: `tests/test_classic_drag.py`, `tests/test_ci_needs.py`.

## 465. Black thumbnails, and a converted menu that fell behind, said and put right in one press

A user's chapters start in the dark, so their pictures on the menu were black, and
each one had to be stepped to by hand. The same user's chapter menu had been made
ordinary menus before 1.6.27, when buttons did not follow their chapters: what was
chosen since is still not on them (§454 only follows new changes).

* *Black pictures* (`darkLook`): the automatic picture of each chapter a menu shows
  is read once, 96 pixels wide, a moment after an edit, one at a time. Black is less
  than 1 % of its dots brighter than 40 of 255 in any colour. The assistant names the
  chapters; **Choose bright pictures** (`brighterAt`) takes the first picture with
  15 % of its dots lit, looked for up to 200 s into the chapter, else the brightest
  that is not black. A thumbnail a person chose is never asked about. A chapter
  with nothing bright is left, and not asked about again.
* *In the chapter's editor*, **Next bright picture** goes on to it from where it is.
* *Buttons behind their chapters* (`staleButtons`): a button with a chapter's picture
  whose words or time are not the chapter's. **Show them as they are now** puts both
  on, the words fitted as a rename does (`/api/chapter_rename`).
* *Leave it* keeps what a person did on purpose (`assist_left`), until it changes.

The page does all of it with what the server already answers.

Tests: `tests/test_dark_465.py`.

## 466. A menu's own buttons: lines, the chapter's name, and one look on all pages

What a chapter's editor does on the app's own chapter menu was asked of ordinary
menus too.

* *Lines.* A button's text is a box of lines in Properties; before, it was one line,
  and any change there took the breaks out of a label that had them. On the menu,
  Shift+Enter or Option+Enter starts a line and Enter ends, as before.
* *The chapter's name.* A button that says its chapter's name and is given other
  words offers to rename the chapter with it (`offerName`); a number the menu put
  before the name is not taken into it. Nothing is asked about a button that said
  something else.
* *Pages.* The pages of one menu are menus of their own, so a colour, background or
  music changed on one was not on the others. When they differ, Properties offers
  *Same look on all pages* (`PAGE_LOOK`); buttons and texts stay.

Tests: `tests/test_pages_466.py`.

## 467. Every greyed command says why, and Build has the size of the DVD

Only the commands of chapters and a few others said why they were greyed (§193);
the rest were grey without a word. `whyGrey` gives a reason for each of them: no
project, no menu or timeline open, nothing chosen, or what that command needs.
The menu shows it over the item. A test walks through the app's views and fails
for a greyed command that says nothing, so a new one has to have words.

DVD-5 or DVD-9 was only in the disc's Properties, while the Blu-ray's size is in
Build beside the format; the DVD's is there too now.

Tests: `tests/test_why_467.py`.

## 468. Links follow a chapter menu's pages, and the small editor stays off its picture

A chapter menu the app makes has as many pages as its chapters need. With fewer
chapters, or more of them on a page, the last pages go, and a button that opened
one was left with a link to nothing: an error in the check, found late. Each edit
now compares the pages before and after it (`pagesFollow`), and what linked to a
page that is gone goes to the last page; the app says so, and Undo takes both
back. A chapter menu taken away as a whole is still left to the check: there is
no page to go to.

The small editor of a chapter opened over its own thumbnail when the window had
no room under or over it. It goes to the side then (`placeBeside`).

Tests: `tests/test_follow_468.py`.

## 469. What is seen can be pressed

A person using the app saw a name or a time, pressed it, and nothing happened;
where to change it had to be known. Such places had been put right as each was
reported (§448, §452, §455). They are now looked for by a test: on each of ten
views, in both languages, every text that shows a value of the project (a name, a
file, a time, a folder) and is not a control, a row or something to drag fails it.

It found, and these lead to where the thing is changed:

* the disc's name at the top and in Build, and *Saved* and the project's folder,
  which show the project file in its folder (or save now, when it is not saved);
* under the Monitor, the title's name and its video or clips, the time on the
  picture and the number of the chapter in view;
* in the timeline, the time, the length (it goes to the end), the names of the
  tracks, and the sounds. The two times were underlined like something to press;
* Build's output folder, and the menus and titles *Try the disc* went through;
* the box of what is chosen in the project's list: it opened the disc's settings
  whatever it showed. The name leads to that item's name, and the picture with
  the play mark plays the title. Other items have no play mark;
* the empty part of a chapter menu's picture: the menu's background.

`data-seen` marks such a text (`seen()`), and `SEEN` has the way of each. It works
with Enter and Space too. The headings of the project's list do not sort it.

The same test found that leaving a title while it played raised an error in the
page: the player, taken away, still wrote its time. The time is kept now, and
nothing else is touched.

Tests: `tests/test_seen_469.py`.

## 470. The dialogs, walked too

§469 looked at the views and not into the dialogs. Every function that opens a
dialog is now in a list in the test, which opens each one in both languages (46
of them, some in more than one state) and fails on a value that cannot be
pressed, a greyed button without its reason, something that sticks out of the
dialog, and an error in the page. The test also reads `app.js`, so a dialog that
is added and not listed fails it.

What it and a reading of each dialog found:

* **An OK that is grey says what it waits for**, in words beside it (`data-why`,
  `sayWhyOff`): choose a file in the list first, press Find first, and so on. The
  words go when the button can be pressed.
* The ordinary views had greyed buttons without a reason too (the first row's ▲,
  *Add a track* of a title made of clips, *Animated thumbnails* without a motion
  background, *Reset layout*, …). Each has it as its tooltip (`greyed()`).
* **A problem leads to its place**: the lines of the check, of *Build* and of the
  warnings go to the field, button, chapter or track they are about (`gotoPath`).
* **A keyboard shortcut in the list is done when it is pressed**; one that cannot be
  done now says why, and the list stays open.
* **The times and names found** by *Add chapter points at scene changes* and *Add
  chapters from a list of names* show the picture at that time.
* The titles in the check's table and in its picture of the rates open the title;
  the files a command wrote show themselves in their folder; an earlier version, an
  encode preset and a split disc can be pressed by name, not by their button only.
* Files to be joined are put in order by dragging as well as with ▲.
* A normal colour, or a subtitle's colour, was greyed until the box beside it was
  ticked. Choosing the colour ticks it.
* *Interpret footage*, *Transcode settings* and *Colour set* name what they are
  about in their heading. A heading no longer ends in "…", which in a menu says
  that a dialog comes.
* The unit in *Add chapter points at intervals* stuck out of the dialog.

Two older tests found what §469 had done to the timeline. A finger beside a chapter's
mark took the sound under it: a browser moves a finger to the nearest thing that
answers the pointer, the sounds answer since then, and of the mark only its label
did. The hover is the whole mark's now. And pressing the time puts the cursor in the
time's field, where Home, the arrows and `*` went on after a drag in the ruler, or
after a time typed and entered; both leave the field now.

A name that can be pressed had lost its whole text: where a long one is cut, its
tooltip said only what a press does. It says the name first, then that.

The test's encode preset was saved in the library of whoever ran it, and was there
again in the next run. The test server has a library of its own now, as it has
preferences of its own (§187).

In CI, one job stood still for half an hour while apt fetched the tools, before
any test ran. An install is now stopped after 5 minutes and tried again, three
times at most.

Tests: `tests/test_dialogs_470.py`, `tests/test_ci_needs.py`.

## 471. A chapter menu's look where it is seen, and page by page

A user asked how to put a picture behind the chapter menu. It could be done, in
the title's Properties, a button and a scroll away from the picture they were
looking at. The walks of §469 and §470 had asked whether each *value written in
words* could be pressed, and never asked it of the pictures, the lines and the
empty places. So a grid of points, 8 pixels apart, was laid over every view, and
each point asked what a press there does. What did nothing and looked as if it
should was put right:

* **The empty part of a chapter menu's picture** leads to its background, in the
  Properties of that same page. All of its look is there now: the background, its
  colour, the music, the video behind it, the heading and the colours. The
  right-click menu has *Background…*, and a picture, a video or a sound dropped on
  the picture is used there.
* **For every page, or for one.** `auto_chapter_menu.pages` has what a page has of
  its own, over the menu's; `null` is a page with nothing. A page with a picture
  of its own does not take the menu's video, which would cover it. A choice for
  all pages takes the pages' own away, says so, and Undo brings them back.
  Converting to ordinary menus was the only way to have two backgrounds, and gave
  up the menu's following its chapters.
* **An ordinary menu with pages** had the same gap: `page_looks`, the same way. A
  crop or a brightness set for the menu's background is not used for another one.
* **Import… beside every list of the project's files** brings a file in and uses
  it there. The file had to be brought in first, in another place.
* **The lines of the flowchart** lead to the setting they come from; where two lie
  on top of each other, which one is asked. A button's row under a menu opens that
  button, not only its menu.
* The Monitor's picture plays and stops, as any player's; the preview has *Edit
  this screen*; an empty Monitor and an empty Layers panel list what can be opened;
  the background's line in Layers leads to its setting; *Slideshow* and *2 clips*
  in a title's Properties lead to them.
* **The empty part of a timeline's tracks**, and the room under them, moves the
  playhead there, as the ruler and the picture's track do. A slideshow's picture
  plays it. The TV standard in Build leads to where it is changed.
* **The heads of the lists sort them**, a third press putting back the project's
  order. Only the list: the disc's order is not changed.
* The preview did not count a menu's plays on its page 2 and after.

The other settings were read for the same gap, one value for a whole with no way
to have it one by one: audio, video, subtitles, transitions, slides and texts have
their own already.

`tests/test_touch_471.py`; the two engines are compared over the pages' settings.
The grid is a test of its own now, `tests/test_nothing_dead_471.py`: a word, a
picture or a line in any view with nothing behind it fails, unless it is on the
short list of what only says something (headings, hints, the names of fields).

## 472. The timeline is zoomed around the playhead

A user zoomed in, and the playhead was gone. The zoom kept the left edge where it
was, so everything after it went off to the right.

* **The playhead stays where it is on the screen** as the timeline is zoomed; when
  it was scrolled away from, it comes to the middle. An edit, which draws the
  timeline again, moves nothing.
* **A jump is followed**: a key, a chapter in the list, a timecode, the chapter
  buttons. While playing, the timeline goes on a page when the playhead runs out
  of view, unless it was scrolled away from. Dragged past the edge, the timeline
  scrolls with it.
* **The playhead stood 14 pixels to the left of its time**, and of the chapter
  marks: the tracks' names are 184 pixels wide, and the timeline counted 170. On a
  title of four hours seen whole that is about three minutes.
* **Pictures and marks to the end.** The strip had its first 200 pictures only, so
  a long title zoomed in had none further on. Those around what is seen are drawn,
  and drawn anew as it is scrolled, the last one too.
* **In as far as 100 pixels a second**, whatever the length: 64 times was the end,
  which on four hours is 14 seconds for each picture. The zoom buttons are grey,
  with the reason, at either end.

`tests/test_timeline_zoom_472.py`.

## 473. An edit the server is asked about is not saved before it is there

With the app's answers late (§460), a chapter's new name was missing from the
project though the window said *Saved*. The name goes into the project only once
the server has said which buttons carry it (§167), and until then nothing was
waiting to be saved: Build started with the old name, and a window closed in that
moment lost the new one.

* **`held()`** counts such a change as not saved until it is in the project. The
  window says *Unsaved*, and Save, Build, Check, Transcode, opening another project
  and quitting the Mac app wait for it first. A browser's tab, which cannot wait,
  asks before it closes.
* **Used for** a chapter's name (and the numbers after it), the menu of names made
  again, and a chapter menu made ordinary menus. A file or a disc brought in has its
  own progress and is not waited for: it can take minutes.

`tests/test_held_473.py`.

## 474. What is dragged goes where it is let go, and no text is selected on the way

The page's tests were run for the first time in WebKit, the engine of the Mac app
(until now only in Chromium). Two of the eight that failed there showed faults of the
app; the others were the tests' own ways of asking.

* **Let go is the place.** The pick whip, a row moved in a list and a route's arrow
  took the place of the last *move*, not of the letting go. A browser may join the
  moves of a quick drag and leave the last one out, and then the link was not made,
  or went to what was passed on the way. The place where it is let go is now looked
  at itself.
* **`-webkit-user-select`.** WebKit knows `user-select` by its own name only, so the
  words of the timeline, a menu's picture and the pick whip could be selected while
  dragging in the Mac app. Every rule has both names, and a test sees to it.

`tests/test_let_go_474.py`.

## 475. A menu's labels are measured by one ffmpeg (for 2.0.0)

What makes the app faster or lighter goes in 2.0.0 (`docs/PLAN_2.0.md`, "Faster,
smaller, nothing done twice"). The first of it:

* The preview's start measured every label of every menu to know its button's area, each
  with an ffmpeg of its own. Starting ffmpeg takes longer than drawing a label. On a disc
  of 10 menus with 102 labels it was 102 starts before anything was seen, and on CI's
  Mac 12 seconds.
* `MenuBuilder._measure_together` draws the labels of a menu with one ffmpeg, a picture
  each (`split`, a chain a label, `concat`). The masks are the same as before. What does
  not come out so (a program that fails, a command longer than the system takes) is left
  to `measure`, which draws one label and says what is wrong with it.
* Python and Rust give the same command. Measured here on a busy machine: 12.7 s to 4.4 s
  in Python for that disc's menus; what is left is Python reading the pictures.

`tests/test_measured_together_475.py` counts the programs started, not seconds.

## 476. What the engine says is in Japanese, all of it, and a button's words stay whole

A user's build log had its warnings in English in a Japanese app. The engine says
them in English for every language; the page had the Japanese of the 14 with a code
(§196), and some 70 had none. The log showed even those as they came.

* **The page knows each text.** `SAID_JA` in app.js has the shape of each and what it
  says in Japanese, its values and places filled in (a title by its name). A warning
  with a code keeps the words of its code. Both engines say the same English, so
  nothing changes in them, and the command line and MCP stay English.
* **None is missed again.** The test finds every warning and log line in the engine's
  own source, fills in its values and shows it to the page. One without its Japanese
  fails, one whose text cannot be found fails, and so does a shape nothing says.
* **A button's words stay whole.** Japanese may break between any two letters, so a
  narrow panel had "一時停 / 止". `word-break: keep-all` on every button, and the bars
  of Build and of a title's start and end wrap to a second line.

`tests/test_said_in_japanese_476.py`.

## 477. The writer chosen in the app is given to hdiutil by its path

On a user's Mac a burn failed with "no CD/DVD drives present" with the writer
connected and chosen in the list. The shape of `hdiutil burn -list` had been taken
from its man page, never seen (§199): a path at the left with `Key: Value` lines under
it. The log showed the truth, and hdiutil itself, looked at on macOS 15.8 in CI, has
it as `%@ %@ via %@ (%@)`: vendor and product, the bus, how far Apple supports it. The
path in the I/O Registry is on a line of its own. `-device` looks a writer up by that
path alone (`DRDeviceCopyDeviceForIORegistryEntryPath`); with a name, or with no
writer connected, it says the same sentence, seen there too.

* **The path is what `-device` gets**, wherever its line stands, and the name is shown
  ("PIONEER BD-RW BDR-UD03 (USB)").
* **The only writer is not named at all.** hdiutil uses it by itself, "Unsupported" or
  not (its man page: any device, since 10.4). So the most common case does not hang on
  how the list is read. With no path known for one of several, `-device` is left out.
* **"no CD/DVD drives present" is `no_writer`**, no longer the hint to try another disc
  at a lower speed, which would have cost a good blank.
* **Burn this image again…** beside the error of a build: the image is made (here after
  53 minutes), so only the writing is done again. The error carries `image` for it.
* **Tests that read a changed file by its name are run before a push.** 1.6.30's first
  CI run failed on the help's own questions, which `--changed` did not choose for a
  change to the help page.

Not tried: a real burn with the path of one of two writers.
`tests/test_burn_drive_477.py`, `tests/test_ci_needs.py`.

## 478. An editor's 29.97p goes on a Blu-ray without being encoded again

A user with a show of three and a half hours asked how to export it so that oncemore
does not encode it a second time. The answer was "you cannot": `transcode: false`
took 29.97 only when it was coded for fields, and editors export whole frames
(progressive). A Blu-ray has 1920 x 1080 at 29.97 only as 1080i, and what makes a
stream 1080i is in its headers. A whole frame inside a 1080i stream is ordinary: x264
writes it so with `fake-interlaced`, and oncemore's own encodes do (§53).

* **The headers are written anew, the pictures are not** (`oncemore/h264disc.py`, from
  ITU-T H.264). The sequence parameter set says `frame_mbs_only_flag` 0 with half the
  height in map units and a crop halved to match. Each slice header gets the one bit
  that asks (`field_pic_flag` 0). CABAC data starts on a byte, so it is moved whole;
  CAVLC is shifted by a bit to its end. 90 of 90 pictures of six ways of coding (CABAC,
  CAVLC, four slices, temporal direct, an open group, no B pictures) decode to the
  source's in ffmpeg, and in VideoToolbox (macOS's own decoder, on a runner) to what it
  makes of the source.
* **The clock too, for 23.976 as well.** An editor's file has no buffering periods and no
  picture timing, which a Blu-ray's stream has. They are counted from the real size of
  each picture. The stream says level 4.0 and 24 Mbit/s when that is enough for all of
  it, else 4.1 and 40. A picture bigger than a player reads in time is said in a warning.
* **What is not alike is encoded.** The check reads the start of a file; a picture later on
  with other headers, or a group longer than a second, stops the copy and the title is
  encoded, with the reason, at no more than the rate the copy had on the disc.
* **The packets keep their times.** The stream passes through as ffmpeg writes it (§195);
  a picture that grew takes the place of a null packet.
* **The app says so before anything is built.** *Don't encode again (the picture goes on the
  disc as it is)*: the line under it says whether this file can, and why not
  (`/api/copy_check`). The help has what to export, with rates by length, and a test
  puts each of those through the disc's plan.
* **A copy too big for the disc says that** (`not_fit_copy`). It said the menus' ten minutes
  needed a higher rate.
* **A title with angles is encoded.** Its other angles were copied without being looked at.

Not tried: a set-top player, and a file DaVinci Resolve itself wrote. The buffer and the
clock are checked by the tests' own reading of Annex C, not by a verifier.
`tests/test_copy_478.py`, `tests/test_bdcopy.py`, `test_h264disc` in
`tests/test_rust_parity.py`.

## 479. The tests' temporary folder is a link, as a Mac's is

1.6.30's CI failed on the Mac alone, in one of its tests and not in the app. A Mac's
temporary folder is `/var/…`, a link to `/private/var/…`. The app gives the place a file
really is, and the test compared that with the path it had made. Two
tests of `test_walk_459` do the same; they run on Linux only, and nobody saw it there.
Each time costs a round of CI.

* **`tools/test_part.py` gives every test a temporary folder that is a link**, on Linux
  too. The old test fails there now, before a push.

`tests/test_ci_needs.py` (`ATemporaryFolderAsAMacs`).

## 480. The app says how loud the titles are

A user asked whether the app could show the sound of an MP4: its waveform and its
loudness. The waveform was in the timeline, 22 pixels high, and *Loudness* brought a
title to a level without ever saying what it had been.

* **A title's sound is measured on request** (*Measure how loud it is* in its properties):
  loudness, highest peak and range by ffmpeg's `ebur128`, and how loud it will be on the
  disc with the settings it has. On request, since a long file has to be read whole. It can be
  stopped, and what was measured is kept while the file is the same.
* **All titles are listed beside each other** (*Timeline > Compare how loud the titles are…*, and a
  button in the disc's properties). One that is 3 LU or more from the middle one is marked.
  *Make them all -23 LUFS* sets the disc's loudness and takes away what the titles say themselves;
  sound copied as it is stays. One Undo takes it back.
* **What it will be is worked out, not measured again**: the loudness set, or the file's own, and the
  volume after it. A limiter that has to hold peaks makes it a little less, so the page says "about".
* **The sound's tracks are 44 pixels high**, and the waveform is under the file's name.
* **No level meter beside the Monitor.** In a web view it needs the video's sound led through the
  page (Web Audio), and a sound context the system holds back is silence. Nobody here has a Mac
  to hear it on.

`oncemore/soundlevels.py`, `rust/src/soundlevels.rs`, `POST /api/sound_levels`.
`tests/test_levels_480.py`, `test_soundlevels` in `tests/test_rust_parity.py`.

## 481. The check of the menus starts ffmpeg once, and the font is looked for until one will do

Found while the speeds for 2.0.0 were measured, on a disc of 9 menus with 61 buttons (§475 had
begun it with the labels of one menu).

* **The check drew every text and label with an ffmpeg of its own, twice**: as it stands and from the
  corner, to see whether some of it is cut off. `MenuBuilder.glyphs_together` takes any number of texts,
  and the check gives it those of every menu at once: 85 starts became 1, or one for each 24 MB of
  pictures (72 on a DVD, 12 on a Blu-ray), so that a long list does not fill the memory.
* **The Rust engine looked in every font folder and asked `fc-match` twice before it took the first
  font.** Python's `_font_candidates` is a generator, which stops at the font that will do; the port had
  made a list of it. `menu::Candidates` looks for the next one when it is asked for, and keeps what it
  found.

The warnings, the pictures and the commands are the same on both sides.
`tests/test_check_together_481.py` counts the programs started.

## 482. What the disc starts with is said before it is built

A user's Blu-ray began with the show, not with the making-of they had meant for it. *When the
disc starts* was on the other title, and they saw it only after building the disc and playing it.
**Build** says the disc's name, its standard and its size, and said nothing of what plays first.

* **Build's Disc Info names it** (*When the disc starts*): the title, the menu or the playlist, in the
  words of the setting. Pressing it opens the setting (§469). With nothing chosen it names what the
  engine takes, the first menu or else the first title. An MP4 starts with nothing, so it has no line.
* **The help answers "the main film starts"**: this line first, then the player. Their disc was built
  again here both ways. Where the setting is right, libbluray and VLC start with the making-of; mpv
  starts the longest video whatever the disc says, an opened folder is played file by file, and VLC
  skips a DVD's first video for its menu, by a setting of its own.

`tests/test_first_shown_482.py`, `tests/test_faq.py`.

## 483. A thumbnail on a menu is grabbed

A user made a button with a thumbnail and asked for three things: to drag the thumbnail as
the button is dragged, to change the scene it shows, and to have it without words. The first
could be done only by typing numbers in Properties, the second only by typing seconds there,
and the third left an empty box with handles beside the picture.

* **It is a part of its button.** Pressing it chooses the button, dragging it moves the
  button's words and its drawn highlight with it, and the four corners resize it. The
  selection's box, the snapping, the marquee, Align and Distribute count the picture as well
  as the words. **Move the picture and the words separately** (Properties) is for placing
  one against the other.
* **A double-click opens the small window of a chapter's picture** (§455): the scene, with
  its slider and its steps, and the words. Without words the button is the picture alone,
  and is called *Thumbnail* in the lists where it was called by its id.
* **No black beside it by surprise.** The disc draws the title's whole frame into the
  rectangle. The stage stretched the picture to fill it and hid the bars; it shows them now,
  says so in Properties, and one press takes them off. A new thumbnail starts with the
  picture's own shape.

`tests/test_thumb_483.py`.

## 484. The stage shows a button's colours and lines as the disc does

The same user set the Normal colour to yellow and saw nothing change: the stage did not show
it. On the disc every button of the menu would have been yellow, the one selected too, and
nobody could have told which one it was.

* **The stage draws what the disc draws**: the Selected colour on the button chosen first
  and the Normal colour on the others, as each one's highlight is (letters, a line, a frame,
  a picture's own pixels, a drawn shape). `buttonLook` in `app.js` says for the page what
  `_layout` in `menu.py` says for the disc. A thumbnail with no words, or only spaces, has no
  letters to light up: a frame round the picture, whatever its look (the disc had it since §389,
  the page showed nothing).
* **A colour picked for Normal is whole.** Its box was off at 40 %, and a colour picked then
  kept the 40 %.
* **Said when it cannot be told**: when the button selected looks like the others,
  Properties says so and names the ways out. The heading says that the colours are every
  button's.
* **A button's words have a line of their own** (`underline`, `strikethrough`), as a text's
  do. They asked for yellow words that are always underlined. A text put over the button was
  the only way, and it did not move with it. `highlight: underline` adds no second line to
  one that has its own.
* **The text tool says what a click does**, on the stage. They chose the tool with a button
  selected and waited for the text's properties. Words that are there are now typed over
  where they stand; Esc puts the tool down.
* **A text made a button, and a button a text**, leave out what the other cannot have. A
  paragraph made a button gave a project that did not open again.
* **Show the menu as on the disc** starts on the menu's default button, not on the first in
  the list.

`tests/test_lines_484.py`, `tests/test_thumb_483.py`; buttons with lines in
`tests/rust_parity_cases8a.py`. Those cases came upon one the two sides did apart: with no ffmpeg
found, a thumbnail's log is begun before the error, and the Rust side left it out.

## 485. What is seen is pressed, by a test

"What looks as if it can be pressed must be" (§469, §470, §471) had been checked three times
when §483 came. The checks asked the page which elements take a press. A thumbnail let the
press through to the menu behind it, so it was never in the answer, and the sample they ran
on had no thumbnail.

* **`tests/press_all.py` finds what is drawn, not what takes a press.** For the asking alone
  every element is made to take the pointer. Each thing found, one of each kind in each
  view, is then pressed with a real mouse, and dragged when its pointer says so. If the
  page, the selection, the focus and the server all stay as they were, it is pressed again
  in the app opened anew. What does nothing then is a fault.
* **Plain words and the empty parts of panels are on a list with the reason** (`QUIET`), and
  never when the pointer over them says they can be pressed.
* **The window is high enough for the whole of every panel.** What had to be scrolled to was
  not looked at: a chapter's number was found only on a Blu-ray project, whose panel is
  shorter.
* **The sample must hold everything.** A property added to the schema's menus, buttons,
  texts, pictures, titles, playlists or slideshows fails the test until it is in the sample
  or is said to put nothing new on the screen.
* **Each part drawn of an object chooses and moves that object**: its words, its picture,
  its thumbnail, its drawn highlight.
* **Found and put right**: a drawn highlight on the menu; the chapters listed in the left
  panel with a menu open, and their numbers in a title's own list; the picture of a title's
  other angles in the timeline; the menu's name with an object chosen; *No problems* in the
  status bar (it checks now); the names of the timeline's two times; the chapter and the
  angle in the Simulator's line; the assistant's warning and its *3 more*. What was deleted
  has *Undo* beside the words that say so.

`tests/test_press_menus_485.py`, `tests/test_press_titles_485.py`,
`tests/test_press_panels_485.py`, `tests/test_press_bluray_485.py` (four files, so that CI runs them
at the same time).

The settings the app remembers go back after each press as well as the project: the × of the assistant put it away for
good, and every press after it met an empty place.

## 486. A title's start and end are reached from its Properties

A user looked for a way to end a title earlier and did not find one. *Start and end* (§205's part
of a recording) is under the picture in the Monitor, and in a window of an ordinary height it is
below what the Monitor shows: nothing says that there is more to scroll to.

* **The title's Properties have *Start and end***, beside its video: a button that says what is kept
  now ("All of it", a time to a time, or clip by clip) and goes to the fields, which are lit.
* **Timeline > Start and End…** does the same, above *Set start at playhead*; so do *What do you want
  to do?* and the assistant, under the words a person would look for: a part of a video.
* The fields stay where they are, beside the picture they are set from.

`tests/test_trim_486.py`.

## 487. The timeline's keys are the timeline's

A test that drags in the ruler and then presses Home failed once with late answers. The app was at
fault, twice.

* **While the Monitor still reads the video**, the ruler moved the playhead and Home, End and the
  arrow keys did nothing. They now move it as the ruler does (`putPlayhead`), and the Monitor starts
  there.
* **The list on the left took the keys back.** A title is clicked, the ruler is dragged, and the
  length of a video comes in: the list was drawn again, gave its row the focus it had, and was the
  panel in use from then on. Home opened the first item of the list, an arrow key the next title.
  Drawing it again no longer changes which panel is in use.

The same late answers showed three more.

* **The scene of a thumbnail (§483), chosen before the length of the video is known**, could only be
  taken from the video's first second; a later time that was typed was lost. The window now takes any
  time until the length comes in, and the last picture is then as far as it goes.
* **The press test (§485) looked and pressed too early.** It waits now until the page has drawn
  nothing for half a second and the app has answered every question, before it lists what is seen.
* With that it saw what it had missed, and these answer now: **the words of a note under the
  flowchart** (only the name in front of them opened the item), **the name of a slideshow's music**
  (shows the file in the list, as the other names of files do), **the number and the empty places of
  a clip's row** (go to the clip, as its name does), and **the angle on the Simulator's picture**
  (the next one, as below the picture). The words of a box that cannot be ticked, such as *Italic*
  for a font without one, are greyed with the box.

And one test was at fault and not the app: it gave the Simulator a minute to start. Every menu of the
disc is laid out before it starts, which took longer on a computer busy with other work. The tests now
wait for what the page says, that the disc is in or that it could not be read (`disc_in`).

**An answer waits while something is held.** A button is dragged on the menu, and an answer of the app
comes in: the length of a video, the faces of a font, a file changed in another app while one was away.
What it says is drawn, the menu with it, and the button is no longer under the mouse: the drag was lost,
and a click half done did nothing. Every answer goes through `api()`, so that is where it waits, until
the mouse is let go (`letGo`); a font that has loaded waits there too. Not for a field: its own list or
caret may keep the letting go to itself. For the same reason a move with no button down, or the window
left, ends the waiting as well.

**The press test found a window's edge on one machine and not on another.** The edge is a pixel wide and
the points looked at are five apart, so the fonts and the size of the window decided it. What the points
do not meet is now asked at its own four edges, on every machine. Edges of windows and the lines between
groups of buttons are not for pressing, and are on the test's list of such things by that name. The test
also waits for the pictures: one that is still on its way has no height, so there is nothing to see of
it, and nothing to press.

And before each press it waits until the app has answered and the pictures are there: what they drew was
taken for an answer to the press. That had hidden **the dashed box that adds a picture to a slideshow**,
of which only the list in it could be pressed; the whole of it opens the list now. It had also hidden
**the video playing in the Simulator**: a press on it stops it and lets it go on, as ▶ does. The still
picture there (two presses open what is on the screen, §471), the line of words over it and the body of
the remote are a television and its remote, and are on the list by name.

Looking at the edges of thin things showed two that should not have been there. A class that says how a
thing is laid out wins over the mark that hides it, and so **the line that shows what a dragged object
lines up with** stood along the left and the top of every menu, always; and **a Blu-ray title had the DVD's
Video bitrate** among its properties, which does nothing there. What is marked hidden is hidden now,
whatever its class says, and the press test looks in every view for something marked so and shown.

`tests/test_classic_timeline.py`, `tests/test_thumb_483.py`, `tests/press_all.py`,
`tests/test_press_menus_485.py`, `tests/test_assistant.py`.

## 488. Black after a title on a Blu-ray

A user's show of 4 hours 19 minutes ended too early on their set-top player: at 17 seconds before
the end the picture and the sound stopped together, stood for 0.8 s, one picture of three seconds
later was shown, and then the menu came. We have neither that disc nor that player. A disc made here in
the same way has every picture, and libbluray reads it to the end. VLC does in little what that player
does: at the jump to the menu it drops the last five to seven pictures of the title.

What we take from it, and have not proved for that player: a player reads and decodes ahead of what it
shows, and when the reading of a title ends it goes on to the navigation command at once and drops what
it has not shown yet. What is lost is then an amount of data and not of time, here some 17 MB at the
disc's 8 Mbit/s, and a title of a low bit rate loses the more seconds by it. What a disc can do is to
have something else there to lose.

* **A title is followed by eight seconds of black and silence**, as a second play item of its playlist
  (bdmvkit's `Title.tail`), at 36 Mbit/s, near the most a Blu-ray lets pass: some 36 MB, twice what was
  seen to be cut (the end of a show may have more bits than its average). A good player shows black for
  eight seconds before the menu.
* **VLC shows the title whole with it.** A title of 192 numbered pictures, then a menu: without the black
  the last one shown was the 187th, with it the 192nd. So the step from one play item to the next is
  not where such a player drops anything; the jump out of the playlist is.
* **It is black, and still that large.** Black compresses to nothing, so the picture carries noise of one
  step round black (luma 15, 16), which no screen shows, and the encoder is told to fill its rate with
  it. The other way, filler data between the pictures, was tried and gave as much; whether a player's
  reader counts what its decoder throws away is not known, so the noise was taken.
* **One thread makes it.** With several, x264 shares out a fixed rate by which of them is ahead, and no two
  runs gave the same file; two builds of a project are the same disc. It takes a few seconds, once.
* **Its frames say what colours they have.** The app's ffmpeg (9) converts a picture that does not say so to
  the colours it is to be coded in, which made every sample 16 and the clip a hundredth of its size; the
  older ffmpeg here does not. Only the run on a Mac showed it, so the size of the clip is a test, and those
  tests run on CI's Mac too.
* **An item and not the title's own last seconds.** The title's clip stays as it was encoded or copied,
  its cache too; it works for a copied stream and for every kind of sound; one clip does for all titles
  of the same rate and sound tracks. It does not help with a player that cuts at the end of every
  clip and not only at the end of a title; such a player would skip on each disc whose film is made of
  several clips.
* **Not after a title that goes on to another title** (its end action, a playlist, Play all): the black
  would stand between them. Only the last one of a playlist has it.
* **`disc.bluray.end_black`** (*Black added to the end of a video*, in the disc's Blu-ray settings): the seconds, 8
  when absent, 0 for none. Its data is in the plan of the disc's room. The setting and the help say "video":
  what a person sees cut is the end of their video, and タイトル reads as its name.
* The black has no chapter of its own.
* A DVD has nothing of the kind: none was seen to end early, and the decoder of a DVD holds 1.8 Mbit
  ahead of the picture where a Blu-ray's holds 30.

Beside it, two things a player may stumble on at the end of a clip were put right in the libraries: a
clip is now a whole number of aligned units of 6144 bytes (bdmvkit 0.13.0; libbluray gave back up to 21
packets less than a clip held), and the extents of a file over 1 GiB and the end of the image keep to
the units too (udfkit 0.3.4).

`tests/test_title_end_488.py`.

## 489. A title cut short stops the build

Looking for the cause of §488 we asked what a disc looks like when the title's data is not all there,
and found that oncemore would write it without a word. A recording whose file was cut off (a copy that
stopped, a full card) has its length in its head, and ffmpeg reads as far as the data goes, says
something on the way and ends without an error. The sound, padded to the title's length, hid it.

* **What was encoded or copied is measured** before it is used or cached: when the picture ends more than
  half a second before the title does, the build looks at why. When the source is cut off, it stops
  with `source_cut_off` and says at what time the file ends. When the source has pictures there, it stops
  with `title_cut_short`: something went wrong, and a second try may do. When the source has no
  picture there (its sound is longer, its last picture stays), nothing is wrong and the build goes on.
* **Check project says it before**: an MP4, MOV or Matroska file whose head names more data than the file
  has is told as a warning, with the file's name. It costs a few reads, so the check stays quick. A
  transport stream names no length; the build finds that only where it can see pictures missing.
* A part of a cut file that is there can be used: the warning stays, the build goes on.
* In 1.6.33 the same warning in a build's log was left in English; it has its Japanese there too now
  (`SAID_JA`). The test that says so ran after that release, as did one of §485's that pressed the assistant's
  panel before the list of problems, an answer of the app, had moved what is under it: it waits for the list
  (`tests/press_all.py`, `THERE`). Waited for, the list no longer drew itself just as something was pressed,
  which had been taken for an answer: the panel's plain words, its empty part and the mark before a problem
  do nothing, as in the other panels, and are named so (`QUIET`); what is pressed there is the buttons by them.

`tests/test_title_end_488.py`, `tests/test_said_in_japanese_476.py`, `tests/test_press_panels_485.py`.

## 490. A Mac runs every test that needs no page

The black of §488 was empty with the Mac's ffmpeg, 98 kB for 8 MB, and every test here had passed. Its
tests would have passed CI too: the Mac's job leaves out the files that drive the page in a browser
(§457), and theirs has one test of the setting in the page beside those of the disc. 188 classes of 69
files were left out in this way, seen on a Mac only by the nightly run, which comes after a release of
the same day.

* **What is left out is a class and not a file** (`tools/test_part.py without_page`): one that names the
  browser, or something in its file that does (a helper, a base class, a mark). The others run on the Mac
  with each pull request.
* **They are run by two jobs**: half by `macos`, half by `macos-app`, which was done in two minutes.
  GitHub gives five Mac jobs at a time, and there are five already.
* **A build changed for what an encoder gives out is tried on a Mac before its pull request**: the ffmpeg
  of the app and that of CI's Linux are three major versions apart.

`tests/test_ci_needs.py`.

## 491. 2.0.0: the app runs on the Rust engine, and what is new comes with it

What was made after 1.6.31 (§482–§490) was to come in 2.0.0, in one release with the engine in Rust and the
new things below. A user's disc ended before its video did, so it came before, as 1.6.33. §480, §481 and what
follows here are 2.0.0's.

* **Rust is the default** of `macos/build_app.sh` and of the release workflow, for a pushed tag too;
  `ONCEMORE_ENGINE=python` still builds the app as 1.x was. CI builds both: `macos-app` with Python,
  `macos-app-rust` with Rust.
* **What 2.0 adds is written once, in Rust.** A project that uses a key only 2.0 knows is refused by the
  Python engine with a message that says so, and the page shows a new control only when the engine
  behind it has it. The Python engine stays what the Rust one is compared with, for everything 1.6 did.

How that is done, the same for every part of 2.0:

* A key of the schema, or a new value of an old key (a branch of `anyOf`), carries `"since": "2.0"`. Both
  validators pass over the word; Python then walks project and schema together (`schemalite.newer`) and
  refuses with `needs_2_0`, naming each place.
* `GET /api/state` of the Rust engine says `"engine": "rust"`; the page asks `is2()` before it draws a control.
  A command marked `in2: true` in `COMMANDS` is in no menu, key or list without that engine, and so is a line
  of the guide; `MENU_2` puts 2.0's commands into the menu bar, each after the item it belongs to.
* A new endpoint is in `NEW_IN_2` of `rust/src/gui/api.rs`, a new MCP tool in `rust/src/mcp_tools_2.json`.
  A new command or option is declared in both engines, so that the help and the contract stay one, and
  Python's refuses it (`cli.in_2_0`, `cli.needs_2_0`).
* An old project gives the same disc as in 1.6. Where 2.0 corrects something for it too, the correction is
  left out under `ONCEMORE_AS_1_6=1` (`contract::as_1_6`), which only the parity tests set.

* Its tests are `tests/test_2_*.py`, on the parts of `tests/engine20.py`. They need the engine and are skipped
  without one, so `tools/test_part.py --engine` fails when one of them skips. CI runs them on Linux, the page's
  with late answers once more (§460), and on a Mac what needs no page (§490).

The list of how loud the titles are (§480) met the rule of §469 here: a title's name, or one of its files,
pressed there opens that title's loudness (`tests/test_dialogs_470.py`).

`tests/test_since_491.py`, `tests/test_2_engine.py`, `tests/test_ci_needs.py`.

## 492. A title's own picture: cut, turned, brighter; text and pictures over it

In 1.6 a title went on the disc as it was recorded, only fitted to the frame:
a phone's video on its side, bars recorded with the picture or a dark hall
could not be put right in oncemore, and a caption or a logo needed another
program.

* **The look** of a title (`adjust`, `rotate`, `flip`; `$defs/look`) is not
  the menus' `$defs/adjust`: the two grow apart. A clip or an angle has its own over the
  title's, key by key. `warmth` and `tint` were added to both.
* **The order** is one list in `fit_filter`: cut, tone map, deinterlace, turn,
  scale, colours, bars, text and pictures, fields. A progressive picture is cut first (less
  to work on); an interlaced one after it is made whole, as cutting at an
  odd line would swap its fields. Colours come before the bars, which keep theirs.
* **Text and pictures** (`overlays`) are drawn once, on black and on white; how
  much shows through is the difference of the two. So the menus' own
  drawing is used, and a text over a title looks as on a menu. They are
  drawn for the frame of the disc, kept in the cache's `overlays`, and laid
  on by ffmpeg, over a clip join too. Interlaced titles take them before the fields
  are made, at twice the rate, so that a fade is even.
* **What is seen is what is made**: the Monitor asks the engine for the
  picture (`/api/title_frame`) and for each text (`/api/overlay`). While a
  slider moves or the title plays, the page does the same sums itself.
* A title that is copied to the disc as recorded (`transcode: false`) cannot
  have any of it. It is asked about once, and saying yes makes both changes in one step:
  it is then `"auto"` (§502), so it is copied again when the changes are taken away.
* A chapter's thumbnail shows the look and not the texts: a caption of one
  scene would stand in its small picture as a mistake.
* An old project gives the same commands and the same cache names as before.

Tried and left: ffmpeg's `drawtext` straight in the title's filter (another
drawing than the menus', and no fade of an outline with its letters), and
cutting by `cropdetect` alone (it takes a dark scene for bars; places all
through the recording are looked at and only what is black in all of them goes).

* **Angles**: `angles` stays a list of files, as 1.6 reads it; a look of
  its own is in `angle_looks` beside it, in the same order. The texts are
  over every angle: they belong to the title. While it plays, the Monitor
  shows angle 1, the simulator the angle chosen.
* **A copied title, a template and a replaced file** take the pictures and
  fonts of its overlays along: these walks look at every file named in the
  project, so nothing was added for them.
* **One thing is chosen at a time.** A text chosen over a title takes the
  title's place in Properties; a press on another row's name in the timeline, or on a line
  of the check, brings the title's back. The name of the row chooses the first.
* **The player test disc** has a title with all of it: a black frame cut off,
  small thin letters and a logo that fades.

Not known: how it plays on a Mac's WebKit (the filter over the playing
video is checked in Chromium), and how small letters look on a tube TV.
A logo narrower than about 20 of 640 dots alone in a black bar is taken for
part of the bar by *Find black bars*: the frame can be moved before it is used.

## 493. Music that steps back for a voice, a voice recorded in the app, less noise, fades

A recital film with an old song under it, a word said over it, less hiss, and a beginning and an end that are not
cut off. None of it could be done here, and a program that could wanted the volume drawn by hand, key point by key
point. New keys, all "since 2.0" and all from the Rust engine (`rust/src/soundmix.rs`): `audio.music[]`,
`audio.voice[]`, `audio.speech`, `audio.own_db`, `audio.denoise_db`, `audio.mix_tracks`, `fade`, and `own_db` and
`denoise_db` of one joined clip. A title without them makes the same commands, cache names and bytes as before.

* **One graph for everything heard**: the DVD, the Blu-ray, the web version, the MP4, the loudness measured and the
  Monitor. The order: the title's own sound (less noise, `delay_ms`, its volume, down under a voice), the songs
  (volume, their fades, down where somebody speaks), the voices; then the sum, `loudness`, `gain_db`, the title's
  fade, the limiter. Loudness comes after the sum, because what is as loud as the other titles is the title, and the
  fade after the loudness, because a measured correction would lift it again. `delay_ms` moves the own sound alone:
  it puts that in step with the picture, and a song has no lips.
* **No `sidechaincompress`.** It lowers the music after the voice has begun, by as much as the voice happens to be
  loud, and nobody can see or correct where. Here the places are a list of times, found once and kept, drawn as dips
  and moved by hand; the volume is a curve of 100 values a second multiplied in (`amultiply`), down in the quarter of
  a second BEFORE the first word and back in 0.8 seconds. The page draws the same curve (`gainLine`), and a test holds
  the two to each other.
* **Where somebody speaks** is read from levels of 20 ms: 9 dB over the noise of the half minute around, and going up
  and down as syllables do in the second around. No model is carried for it. A song sung in the title may count as speech, a
  steady tone or a fan does not. It is a proposal; the hand has the last word, and a list written once is never
  overwritten by a later search.
* **Less noise** is `afftdn` with the noise measured in the pauses. The filter gives the sound back late, by how much
  depends on the ffmpeg, so the engine asks it once with a click, pads the end by as much and cuts the start: a title is not out of step
  for having less hiss, and keeps its last word. Its own tracking of the noise was tried and took 2.5 dB where 12 were asked.
* **A song that repeats** is cut at its loop and written once, in whole samples, to the project's `sound` folder in the
  cache; a compressed file's padding would be heard as a gap at each round.
* **Fades** of the picture come after the frame rate and before the encoder, with the first and the last picture all
  black. On a DVD a picture used as it is cannot fade and Check says so; on a Blu-ray it is encoded, with the reason.
  Copied sound can have nothing mixed in, on either.
* **The Monitor** (ends §200's note that it plays the recording as it is): a title that has any of this, or a delay, a
  volume or a loudness, is heard as on the disc. The engine makes the sound from the playhead on while it is played,
  beside the muted picture, and the page keeps the two within 60 ms. While a loudness is not measured yet the
  Monitor says so and plays without. *As recorded* is one press away.
* **The microphone** is asked for at the first recording and never before. The page records (`getUserMedia`,
  `MediaRecorder`); the engine writes 24-bit FLAC to the project's `media`. The recorder runs through the count of three, so the first
  syllable is not lost, and `from` leaves the count out. Echo cancelling, noise reduction and automatic level of the
  browser are off: they are made for calls and pump. A silent recording is not kept and says so. On the Mac the shell answers
  WebKit for 127.0.0.1 and the microphone only (never a camera); macOS itself asks the person.
* **A new song starts at -12 dB**, a place to begin from that leaves speech on top of a normally recorded song, and *Match the speech* measures both and
  sets the difference. A new voice takes the title down by 9 dB.
* **One selection** (`S.piece`) for what lies on these rows; Delete asks it first. Each drag is one Undo.
* **When only the sound changed, the picture is not encoded again.** Volume, music, voices, noise, tracks and a fade of
  the sound alone leave the picture as it was, so it is taken out of the title encoded before (`-c:v copy`) and only the
  sound is made. A note in the `sound` folder says which file has that picture; the result is used when its picture is as
  long and as far from its sound as before, else the title is encoded. Not for film that a DVD player repeats pictures of,
  closed captions, and Blu-rays set to fill the disc (§501): there the picture is encoded again.
* **The timeline's rows** for texts, music and voices are there once they hold something. Until then, and for more, one
  low row has all the buttons that add (three empty rows pushed the sound out of the panel). A slideshow has the same
  rows, and plays in the Monitor with its music and voices. A line of the check about a song, a voice, the own sound or
  a fade opens it.
* **Clips that change under them.** A song, a voice, a text has the title's time, not a clip's. When a clip (or a
  slideshow's picture) is moved, shortened or taken out they stay, and the page says to check them if something else
  is under them now, with Undo beside it. To move them along would be a guess: a song may belong to the scene or to
  the film. A song that plays to the title's end is over everything anyway, so it is not a reason to say it. A trimmed
  title that gets a second clip is another case: its start is cut off for good, so everything goes back by that, as
  its chapters did (songs, voices, places, texts, buttons, thumbnails, what is taken off its subtitles' times), and
  what began before comes in part-way through, as on the disc. A clip that is left alone and whole is the title again,
  with the volume, noise and picture set for it.
* **The Monitor's sound is made five minutes ahead**, not to the end. The engine's program host took a program's
  output into memory as fast as it came, so the wait was in vain: half an hour of film meant 350 MB and all of the
  work at each press of Play. What is taken as it comes (`Spawn.passing`) now holds a megabyte, and the program waits.
* **The free space** a build asks for has the songs that repeat: each round is kept once, 17 MB a minute.

`tests/test_2_sound.py` (what is on the discs), `tests/test_2_sound_page.py` (the app, with a browser's false microphone).

## 494. Menus made from the footage, in twelve designs

A menu made in 1.6 began as a blank page or as one of four plain layouts: the
picture, the words, the colours and the places were all left to the person,
and most discs went out with white words on one colour. *Menu > Make menus
from a design…* (`oncemore design`, the assistant's `make_menus`) fills
twelve designs with pictures of the disc's own videos and the titles' names,
shows all twelve, and makes the one chosen, with the list of titles and the
chapter pages where they are needed.

**What is made is an ordinary menu.** `rust/src/designs.rs` writes elements a
person could have placed (pictures, shapes, texts, buttons), so everything of
the app still works on them, 1.6's own output rules draw them, and there is no
second way of drawing. `menu.design` notes which design, which menus belong
together and which scenes; it draws nothing. An element's `role` says what
part of the design it is, and that is how *Change…* knows what is the
person's: words, labels, links, order and elements without a role stay,
places, colours and fonts become the new design's. A to B and back to A gives
the same project. A menu made by hand takes a design too: its largest text is
the heading, and its shapes are switched off, not deleted.

**The designs are data** (`oncemore/designs.json`): places on the 720 grid
with a baseline for each line, two sizes between which the words are fitted
with the fonts' own widths, and three colours that may move toward the
pictures' hues. Two things were done to keep them from looking like
templates: a row is set on one baseline from the ink of the letters, and there
is one accent. What was tried and dropped after looking at each at full size,
in both shapes and both languages: a short bar of colour over the heading of
*Report* (a hairline above the buttons now), the two vertical bars 3 px wide
(2), *Diploma* laid over the whole picture (the buttons crossed whoever stood
there; the picture now ends in the paper), a cloth of chroma 0.12 (0.095: the
purple of a stage light shouted), and marking the choice by colour alone in
*Postcards* (a line under it).

**The pictures** (`stills.rs`): each title is looked at in up to a few dozen
places, small, and scored by light, sharpness and colour; black, one-coloured
and blurred ones are out, a scene is taken once, and every title gives one
before any gives two. The first answer comes from key pictures; a second look
then keeps a blink or a flash out. The rules are numbers written in one table,
the same on every computer; there is no model and no network. A face is not
known, so the strip of pictures and *Choose the scene…* are on the first
screen. A chosen scene is written as a file of the project
(`media/stills/t1-000613500.jpg`) by the graph that the disc itself uses
(`stills::pre`), so that a joined, trimmed or turned title gives the picture
that plays at that time.

**The colours** (`looks.rs`): two hues from a histogram in OKLCH, in steps, so
that a compression artefact cannot move them. A guard measures the light
behind every word on a small canvas and thickens the veil until the contrast
is 4.5 (3 for large words); a veil nobody needs is left out.

Looking at the designs again with lamps at night, a stage and misty hills
showed what the numbers had missed, and changed these:

* An accent mixed half-way between two hues went grey. The mix keeps its
  strength and turns the short way; two hues more than 90 degrees apart are
  not mixed, the one there is more of stays.
* A veil had the hue the picture has most of: brown, over a blue night. It
  takes the hue of the shadows under the words.
* A design that darkens the picture only when it must now counts that against
  a picture, and on a light sky *Horizon* sets its words in a dark blue
  instead of darkening it.
* The cloth of *Curtain* went brown with orange lamps: those hues become wine,
  yellow ones bottle green.
* A title filmed in mist had no picture at all, since each was "blurred".
  Where every picture of a title is soft, its sharpest are taken.
* *Postcards* showed one title twice and another not at all: each is shown
  once first.
* *Tracklist* with one title said the title's name as the heading and again
  below it, with "01" before it. A list of one is a button: *Play*.
* A column's pitch was a number. "Play all" has letters below the line, and
  its lit area met the next one's, which the disc refuses; the pitch now comes
  from the ink of the words themselves.

A menu notes the shape of the disc it was made for (`design.shape`). When the
standard or the aspect is changed later, the bar over the menu says so and
offers to fit the design again: the same change as to another design, so the
person's words, links and own elements stay.

**New in a menu's own settings**, useful without a design: a shape's *Fade
out*, a picture's *Fade the edges* and *Blur*, fonts for a generated chapter
menu. `fades.rs` draws them; it is part of the code signature, or a disc in
the cache would keep an old fade. The keys carry `"since": "2.0"` and the
Python engine names them when it refuses. The description of `page_looks` in
the schema says what it now takes.

**The stage showed words up to a fifth of their size away from where the disc
has them**: a browser's line box is not the font's ink. It is set from the
ink now, on every menu; what the disc draws did not change.

**Fonts**: fourteen files (18 MB) under the SIL Open Font License, made by
`tools/menu_fonts.py` from the makers' own files, with their checksums in
`oncemore/fonts/SOURCES.txt`. A font whose licence reserves its name is
renamed where a weight was cut out of it. They are in every list of fonts;
choosing one copies it into `media/fonts/`, so the project moves whole.

*Quick disc* takes a design too (*Any*, one of the twelve, or *Plain*, which
is the menu it made before).

**Added when the designs were tried in the app.** The large view of the
dialog was the page's own drawing; it is the disc's picture now, made as
`/api/preview` makes it, with nothing written into the project
(`designs::tried`). A menu from a template keeps the template's pictures until
the person takes new ones, and the bar says so. A pop-up menu shows its
buttons over the film and leaves its background out, so dark words made for
paper could not be read there: the bar offers to show the whole menu, and the
paper comes as a panel that is nine tenths solid. The line under the chosen
button is on the stage where the disc has it, as long as its letters and as
thick.

**A menu made larger than its frame was squeezed**, in every version until
now: the stage was a flex item, and those shrink, so from 150 % on it grew in
height alone. It keeps its size and the frame scrolls to every edge
(`tests/test_gui.py`, both engines).

Not known: how the choice of pictures does on hours of real footage (the
numbers come from made films), thin letters of *Horizon* on an interlaced
television, and the app's own window on a Mac, whose text is laid out by
another engine than the one of the tests.

## 495. The look of 2.0

Nothing in 1.6 said where to begin: every main button was grey, and yellow was
on progress bars, links, headings, menus and what was chosen alike. A chosen row
could not be read in Light (1.6:1), a subtitle's words on its clip neither
(2.1:1), and the picture tool's icon was black on dark.

**Yellow says two things.** A solid yellow button is the one next step; a yellow
line or wash is what is chosen. Everything else gave its yellow up. What follows:

* The keyboard's ring is white, or it would be taken for what is chosen.
* A warning is orange, or it would be taken for the next step.
* Menus are straw instead of yellow: they looked chosen in every list. Somebody
  who knew them by the yellow has the same icon and the word.
* A chosen object on the picture has a white line with a dark edge. A yellow line
  there is the disc's highlight.
* One yellow button at a time, in CSS alone (`:has`): the assistant's is quiet
  while the Build panel's says the same, both while a job asks something or a
  chapter is being edited. A dialog covers the page, so what is behind it does not
  count. A step that cannot be pressed yet is grey.

**Near-black, not mid grey.** The panels have a trace of blue; what lies round a
picture has none, as pictures are judged there. Brightness still moves every
grey. The type sizes of §463 stay; what tells a heading from a name from a hint
is weight and grey now. Buttons, fields and rows are 24 px high (19 to 22
before), so a list shows about one row in five fewer. Classic keeps 1.6's values,
rows of 19 px among them, for whoever wants more on the screen. It takes the new
rules that are not values, so it is not 1.6 to the pixel.

**Dark when nothing was chosen.** It was Auto: on a Mac set to Light a person
opening 2.0 would never have seen the look it was made for. A theme already
chosen, Auto among them, is kept. The cost: who never chose, on a light Mac, sees
the app turn dark. The Mac's title bar follows the page (`oncemoreLook`), not the
system; with Auto the window has no look of its own, or the page in it would be
told the window's as the system's.

**One hand for the icons**, and icons where a letter or an emoji stood in
(✕ ▲ ▼ ◎ ⇤ …). Kept as letters: the remote's keys, the build steps' ✓ and ✕, and
the sentence of the folder chooser.

**The mark** has round ends and a slimmer rim on the new black (`--brand-ink`
#0b0b0d; yellow on it is 13.7:1). No glow and no glass: macOS 26 lights a layered
icon itself, older ones show the flat picture. Beside the word it is drawn at nine
tenths, as the arrowhead stands out over the rim. `make_logo.py` runs without the
font now and keeps the word's outlines.

**The site** has the same black and one yellow button, and asks no other server
for anything (it fetched a font).

Seen in a browser and put right after the values were chosen: the frames stood
apart unevenly; Properties was a wall of bars, so its headings are quiet words and
its groups filled sections; the ticks' sentences ran under their ticks; the four
tabs did not fit in Japanese at 960 px, nor the play button at 960 x 572, where an
old rule for narrow windows also left a dead area under Properties; the timecode on
the picture could not be read in Light.

Not known: how the title bar, the Dock's icon and the system's own ticks look on a
Mac (this was made on Linux). At the ends of the Brightness slider six pairs fall
under the contrast asked for; the name or the icon says the same there.

## 496. The disc is tried before it is burned

(2.0, check.) A blank disc and an evening are lost when a button leads to the wrong chapter. So the finished image is played
on paper before it is burned, and one with a fault is not burned.

**Reading a finished disc** (`rust/src/tried/`). Before a disc can be tried, its own bytes must say what is on it, and the same
readers open a disc again (§497).

* `files.rs`: an image or a folder as files. ISO 9660 with its long names, UDF 1.02 to 2.50 with the metadata partition; the copies
  of the anchor, of the descriptors and of the metadata are used when the first is broken, with a note.
* `dvdnav.rs`: titles, chapters, program chains, cells, streams with their languages, palettes, commands, and the buttons in the
  navigation packs. `bdnav.rs`: the index, the movie objects, playlists, clip information with the entry points, the pages of
  buttons, commands.
* `dvdplay.rs`: a DVD player without a picture. A key goes in, a menu with its lit button or a title with its chapter comes out.

What was decided:

* **No number is taken from the crates that write.** vtskit, bdmvkit and udfkit have the same tables, but a place wrong in both would
  never be seen. The readers follow the public descriptions again.
* **Not known is an answer.** A command, a stream or a table that is not described there is `disc_not_known` (in the player
  `Dead::NotKnown`), never the likeliest meaning. The compressed commands of a DVD (types 4 to 6) and chains that play at random are
  such: neither oncemore nor dvdauthor's discs here had one to compare with.
* **A broken byte is an error that names the file.** Every place is checked before it is read, tables that point at themselves end,
  and an IFO, a playlist or a clip information that cannot be read is taken from its copy, with a note.
* **Copy-protected discs are refused** by one function (`Files::refuse_protected`): files in a folder of keys, or scrambled streams in
  a sample of each. An empty folder of keys, which a 4K disc without protection may have, is none.
* The Menu key opens the menu of the title set the player was in last, as libdvdnav does; before the first one it does nothing.
* A jump to a chapter runs the title's first commands, whichever chapter it is; a link from inside the title, Resume, Next and
  Previous do not. The trial in Python had this wrong: on a disc of oncemore it makes no difference. The disc of dvdauthor counts.

Tried: the files of UDF 1.02, UDF 2.50 and ISO 9660 images against libudfread, xorriso and the folders they were made from; the
navigation of a DVD and a Blu-ray of oncemore and of a DVD of dvdauthor (two title sets, a manager's menu, registers, calls that come
back) against libdvdnav and libbluray; random keys against libdvdnav, with Return, Resume, the end of a title and of a menu that
plays once, angles, and buttons in a title. The entry points of a clip are held against the stream itself. Some thousand damaged
copies: none crashed. **Not tried**: discs that were pressed, discs of other programs than dvdauthor, a camera's AVCHD card, 4K.

**What is done with it.** `bdplay.rs`: the Blu-ray player beside `dvdplay.rs`. `expect.rs`: what should come, from the project and the
layouts the build used. `walk.rs`: which keys are pressed. `streams.rs`: each stream read once from its beginning to its end.
`pictures.rs`, `every.rs`: what ffmpeg decodes. `judge.rs`, `bdrun.rs`: the rules, one table by kind of disc (`judge::rules`); a kind
without a row is not looked at and never stops a burn. `report.rs`: the report, as JSON and as one HTML file. `job.rs`: the only way
in for builds, burns, the queue, the command line and MCP.

* **No key in the project.** Trying is what the app does with a disc, not a part of the disc; the tick is a preference (`try_disc`).
* **A fault stops the burn** (`job::FAULTS_STOP`, one constant). The job *ends* (`disc_faults`) and does not wait for an answer: a
  build that runs at night must not hold a question open, and the command line does the same. The image is kept, so "Burn it
  anyway…" costs no build. The answer names the report (`accepted`), so it holds for that image and all its copies, and for no other.
* **A check that cannot run is no fault** (`try_failed`): it stops the burn once and offers the same two ways on.
* **A false alarm is worse than no check.** Where a place could not be worked out it is "not looked at" (`unseen`), never a fault; what
  is odd but plays is a note (`notes`: a title that begins again for ever, a menu only the remote leads out of, a title nothing leads
  to, a rule that a copied title breaks), and neither stops a burn. Limits from descriptions were held against discs of many kinds
  first: a clip's entry times stand in steps of 512 ticks, so a chapter may lie 514 off; packs of subtitles come one tick after the
  pack before, so the rate is a bucket that leaks and not a distance.
* **Two keys at each place**, not every path: every key at every menu, button, title and chapter, and every key again after each of
  those, as a remembered button or what plays next shows only then. Then a long run of keys by chance, always the same one. The disc
  and the project go side by side and must answer the same.
* **The report is kept by the image's bytes** (size, time and number of the file, all navigation files, the first and the last
  megabyte), in `<cache>/tried`. Renamed it is still known; written to since and it is not. Each report has the project as it was built beside it, so that a second
  try is held against that and the page can say that the project was changed since.
* **A burned disc** is only compared when it is asked for: the Mac has read it back already, and it takes as long as the burn.
* **What is never claimed**: that the disc plays in every player. The report always ends with what was not looked at.
* On a Blu-ray a button that only chooses a sound turns subtitles off, and Stop does nothing: both are how the pages are written now, and
  are notes (`try_sound_hides`, `try_no_stop`).
* `ONCEMORE_AS_1_6=1` leaves the step out: the parity tests compare 1.6 with 1.6.

**The page.** The card says what was pressed and leads to the report; the report's pictures are the disc's own, with one button for each
button of the disc, a sign beside the colour, and a list of the same for the keyboard. Nothing in it can be dragged: it is a picture
of a finished disc. "Open this button" leads to where it can be. The burn dialog says what is known of the image before a disc is asked
for. The words are in `app.js`, "2.0: check".

*Checked*: no fault on every example project and on DVDs and Blu-rays of many kinds built by the tests (`tests/check_kinds.py`: NTSC,
PAL, pages, playlists, scripts, pop-up menus, angles, slideshows, copied titles, joined clips, 30 titles); each kind of fault planted
in a finished disc is found at its place; the Blu-ray player beside libbluray. Two cannot be planted from outside: another film in a
title's place (`try_wrong_film`: what is counted for it is held against both titles' own files) and a part a drive cannot read
(`try_unread`: a unit test cuts the file while it is read). **Not checked**: pressed discs, a disc in a Mac's drive (the tests stand
a folder in for it), the time it takes on a Mac, a player under a TV.

`tests/test_2_check_try.py`, `tests/test_2_check_jobs.py`, `tests/test_2_check_page.py`, `tests/test_2_check_read.py`; `cargo test tried::`.

**What came is written on the menu's picture only where there is room**: beside
the button as far as the next one, inside a large one, and of a small button
in a row only the sign, over its corner; the words are in its tip and in the
list. Written at a fixed width it lay over the next button. The names of the
menus and titles lead to them, as everywhere in the app.

## 497. Discs opened again

A disc that is finished can be opened again (2.0): burned or made into an image as it is, its titles used in another
disc without an encode, its picture subtitles and its menus taken along. The engine is `rust/src/reopen/`; what is on a
disc is read by `rust/src/tried/` (§496). The 1.6 engine refuses all of it, but for a DVD's titles (§240).

* **A copy-protected disc is refused, always**, before anything else is done with it, with one sentence that says why
  (`tried/files.rs`, `refuse_protected`; a unit found scrambled while it is copied ends the job the same way). A folder for
  keys without files in it is no protection. A file that cannot be read is said by itself, never with a guess at protection.
* **A finished folder** (`whole.rs`): looked through first (files the disc names and has not, files that are shorter than it
  says), then `disc-image` writes the image, `burn` takes the folder itself. The image is kept beside the folder with a note
  of what it was made from, and made again only when the folder changed. It is tried before it is burned, as any image is
  (§496). A 4K disc's goes on a BD-100 too: its index says that it is one.
* **A Blu-ray's titles** (`titles.rs`) are its playlists that are no menu, in the order the disc's index starts them. A
  title that only plays others one after another, the same one twice, or one shorter than 10 seconds is listed and not
  ticked. The seconds of black that this program puts at a title's end are left out: a new disc gets its own.
* **Used as they are** (`ready.rs`): the clip is copied with its .clpi and an .mpls of its own beside it, the part a title
  plays is cut out of a longer one, and the new disc takes the packets and the stream numbers as they were
  (bdmvkit 0.14, `Title.ready`). Whatever stands in the way is said by name (its sound is changed or has music over it, its
  picture is adjusted, fades or is cut to fill the frame, a pop-up menu, another size), and then the title is encoded. A 4K
  disc takes none of them.
* **Picture subtitles** (`pictures.rs`): `subtitles[].stream` names the track in its file, `palette` a DVD's colours,
  `pictures` the ones moved or taken out, by number. On a Blu-ray of the same size the stream goes on as it was; a DVD
  gets them drawn at its size in its few colours, a pixel being there or not (what was half clear is no longer).
* **Menus** (`menus.rs`, `import-disc --menus`): a button's commands are never compared with patterns. The players on
  paper (§496) press every button of every menu that a button, the menu keys or the end of a title leads to, and where it
  comes out is its action. Before a press the sound and subtitle are set to tracks no disc has, so a button that chooses
  one shows. Two buttons to the first title of which one goes on to the next title and one back to a menu: the first plays
  them all. What cannot be told, or leads to a title left on the disc, stops the disc, and is said for each button.
  The picture is one frame, or the film when it moves; the words are in it. A button is its light (white, in the menu's
  highlight colour; a light of several colours becomes one), cut to its pixels so that it is in the same place in the next
  disc. Of a menu with pages the first is taken; pop-up menus and BD-J are not, and that is said.
* An import is one step of Undo, and leaves nothing behind when it fails or is stopped.

Not made: the project kept on the disc (`disc.keep_project`), picture subtitles out of an MKV from the app (a project file
can name one), their picture over the preview (the rows and the timeline show them small), Return keys of a DVD's menus.

`tests/test_2_reopen_folder.py`, `_import.py`, `_subtitles.py`, `_menus.py`, `_page.py`.

## 498. Nothing keeps running when the app is gone

The app asks "A build is running. Quit and stop it?", then sent the engine SIGTERM. The engine had nothing that
listened, so it died and ffmpeg went on for hours, or stayed paused for ever. The same after a crash, a Force Quit, a
`kill` of a command, and when the program that asks the MCP server went away.

* **One place starts programs**: `rust/src/children.rs`. `spawn` and `output` stand for std's and keep the process id
  until the program was waited for; the id leaves the list in the moment in which it is freed, under one lock, so no
  signal reaches a program that got the same number later. What opens a window (the browser, the Finder, a file's own
  program) is the person's and is started past it; a test counts those.
* **`end_all`**: nothing new is started; SIGTERM, then SIGCONT, to every program (a paused one does not act on
  SIGTERM alone; in this order it does not run on for a moment); every job's controls are cancelled, so what is half
  written goes as when the person stops it (§188); SIGKILL after two seconds; a second more for the jobs to tidy.
* **Signals**: SIGTERM, SIGINT and SIGHUP, for the server, a command and MCP alike; the exit status is 128 + the
  signal. A second one ends at once, after a SIGKILL to all. `nohup` is respected. A command that is told to stop says
  "interrupted", as with Ctrl-C.
* **The app is gone without a word**: macOS cannot be asked to end a program with its parent. The app holds a pipe that
  is the engine's standard input (`gui --lifeline`) and never writes to it; however the app goes, `kill -9` too, the
  engine reads the end of it and calls `end_all`. The programs get /dev/null and not that pipe.
* **The engine is gone without a word**: with `--lifeline` it leads a group of processes, and the app signals the
  group when the engine ended, however it did. On Quit the app waits up to four seconds for the engine.
* **A burn** ends too, as it does with Stop: quitting asked first. After a crash of the app its disc is spoiled.

*Tried* on Linux with a real build: each signal, running and paused; the app killed with -9; the engine killed with -9
and its group signalled as main.swift does it; a command whose encoder was paused; MCP. main.swift was not compiled
here (no Swift): `macos/smoke_test.sh` checks on a Mac that the engine ends when the app quits and when it is killed.

*Not possible*: ending the encoder when the app and the engine are both killed with -9 in the same moment. The next
start removes the marks they left in the cache.

`tests/test_2_encode.py` (NothingLeftRunning).

## 499. The free space asked for is what is needed

A build asks for free space before it encodes (§188). It asked for too much: each title in the media cache and again
in the disc's folder, though the second is a hard link of the first; on a Blu-ray the titles that were encoded already
too; and a video used as it is, in Matroska, at the rate of its whole file, so that a film with lossless sound counted
double. In one place it asked for too little: a Blu-ray title was written with its padding and then a second time
without it, both on the disk at once.

* **A named pipe** (`rust/src/pipe.rs`) between ffmpeg and what takes the padding out, as the Python engine has. A title
  is on the disk once and is written once. `mkfifo` is called through FFI; a disk without named pipes gets the old way.
  The engine holds an end for writing itself until ffmpeg is done, so the reader ends also when ffmpeg never opened
  the pipe. When both sides fail, the one that failed first is the cause and is what is said.
* **`space::needs`**, a pure function, gives the folders and their bytes: the cache, the titles that are not in it, and
  the menus where the disc's folder does not hold the same files; the
  disc's folder, its menus and other files; the image, the whole disc. A DVD's folder is asked for the whole disc: its VOB
  files are written from the titles and are no links of them. A title with subtitles or buttons on a DVD counts once
  more for each copy that they are put into. Whether a file can be linked from the cache into the folder is tried with
  an empty one; if not (two disks), every title counts there too.
* **After each title** what is left is asked for again. A disk that something else fills stops the build between two
  titles with the sentence, and what is encoded stays in the cache.
* **`source_video_bps`**: a picture whose rate the file does not name is the file's rate less its sound, when every track
  names its own; never under half the file's. FLAC in Matroska names none but in the notes of the program that wrote
  the file (`BPS`); they are taken when all of them together make the file's rate within a tenth, because such notes stay
  behind when a file is encoded again. The plan uses the same number, so more discs fit.
* A budget is the most a disc can take, so the number stays "about".
* A project built as 1.6 (`contract::as_1_6`) asks and writes as before; the Python engine is not changed.

## 500. The colours of an HD video that names none

The numbers in a video are turned into colours by one of two tables: BT.601 for SD, BT.709 for HD. A file can name its
table; many do not (screen recordings, exports of editors). Players then go by the size. ffmpeg does not: it takes what is not named for
BT.601, so such an HD recording came out with other colours on the disc: a red of 192 48 32 as 180 31 34 on a
Blu-ray, 180 33 35 on a DVD.

* **`untagged_hd`** in `encode.probe`'s answer, only when it is so: no table named (or "unknown", "reserved"), numbers
  that are neither RGB nor grey, no HDR, 1280 or more wide or over 576 lines in the size it was coded in (a phone's upright
  video too), and not a still picture. Any other file's answer is as it was.
* **`encode::untagged`** is the one place that knows what to do: `setparams=colorspace=bt709` as the first filter. It is in
  `fit_filter`, so in titles, clips, chapter pictures, transitions, moving pictures on buttons and the web version, and in the chains that do not go
  through it: a menu's moving background and a video put into one, the frame for the printed insert, the app's frame, adjusted frame and saved frame. A
  test reads the sources and fails when a function scales a picture and neither asks nor is listed with the reason.
* **The app's frame** is a JPEG, which is BT.601 always. The frame of every HD video was a little off in the app, also of one
  that names BT.709: the numbers went into the JPEG as they were. They are converted now.
* **The preview's small copy** (360 lines) named no table, so a browser took it for SD whatever it was made of. It is made
  into BT.601 and says so. An interlaced recording's
  copy is deinterlaced (it had both fields in each picture). Its name in the cache has a version, so
  the copies made before are not used.
* **The cache.** The key of a title, a menu and a transition has `colours` when one of its videos is such a one, so
  only those are encoded again. A title used as it is keeps its numbers and its key.
* A project that is opened again and built comes out with the right colours, that is with others than its last disc.
  Under `contract::as_1_6` everything is as before.
* Not done: a file that names the wrong table is believed. There is no way to tell.

## 501. A long Blu-ray uses the whole disc

A Blu-ray's titles were encoded once, at a constant quality with one ceiling: 40 Mbit/s, or what the disc's length left when
that was less. On a disc of three hours the ceiling was 16 Mbit/s. A calm scene took a tenth of it and left the rest of the
disc empty, and the scene that needed more did not get it.

* **`disc.bluray.fit`**: `"disc"` or `"peak"`. Left out it is `"peak"`, the disc of 1.6: no command, no name in the cache and
  no byte is another. New Blu-ray projects of the app say `"disc"`; an older one is offered it where it would help, in the Build
  panel, and the switch is in the disc's Properties.
* **The first pass** has a ceiling of 40 Mbit/s for every scene (less only beside a sound that takes much) and writes what the second needs.
  When everything fits, that is the disc: no second pass. A disc short enough for 40 Mbit/s throughout is made as with `"peak"`.
* **The second pass** gives every title the same part of what it took: titles keep their weight against each other, and the
  busiest scenes still get up to 40 Mbit/s. The parts are steps of 2 % (0.98^n), so a title added or a chapter moved
  leaves the passes made before of use, and what is written is measured: more than the room, and it is a step less. 3 % of
  the disc are kept free, as in 1.6. A picture used as it is and one of a title that is all black are taken out of the sum
  first.
* **Not kept beyond use.** A first pass that is sure not to fit stops writing its picture when it has passed the whole disc and goes on for its
  numbers alone, so it never takes more than one disc. The numbers of a title are about 16 kB for each picture of
  1080 lines and lie beside it in the cache. They are kept as long as the title is, so another length needs the second pass alone.
  The room asked for them goes by each title's own pictures: 23.976 a second for a film on a disc of 29.97.
* **The Mac's encoder** has no second pass. With `"disc"` it is given the average that fits, where it had the ceiling as its
  aim; the key in the cache has `average`.
* **Fast** builds are one pass, and the Build panel says so. AVCHD and 4K leave `fit` out.
* **What it came to**: five seconds of noise on a disc of 16 MB: the first pass made 29.3 MB, the second 15.3 MB of
  the 15.5 there are.
* **The rate is called what it is.** With `"disc"` the plan's `video_bps` is an average and `title_peak` the most a scene may
  use. Check Project says "Average video bitrate" and the log both numbers; with `"peak"` both say "up to", as in 1.6.
* **The cache.** It also held sounds, stills, readers' notes and overlays that nothing ever took away. They count and go now,
  oldest first, but for those used in the last ten minutes: a build under way may be about to read them.
* **A fault of before**, put right for every project: a long Blu-ray's status in the list and Transcode now
  worked with 40 Mbit/s and not with the plan's ceiling, so the build did not find what Transcode now had made and encoded it again.

A test's disc is small: `ONCEMORE_TEST_BD_CAPACITY` is its size in bytes, and it is only for tests.

Not known: how set-top players take 40 Mbit/s in a long scene from a burned BD-R (it is within the format, and 1.6 did it on
short discs); how near the Mac's encoder comes to the average it is given.

## 502. A video that is already right goes on as it is

An editor's H.264 that keeps to a Blu-ray's rules, or a DVD's MPEG-2, was encoded again unless one knew the tick for it (§478).

* **`transcode: "auto"`**, beside `true` and `false`. New titles of one video get it in the app. A project without it is as before.
* **Settled in one place**, `buildflow/auto.rs`, while the project is looked at: every `"auto"` is true or false afterwards, in
  memory and never in the file. So nothing else knows of it, the names in the cache are those of true and false, and one
  project is settled for a DVD and for a Blu-ray each for itself. The titles left to
  themselves are settled after the loop over all of them, when each is known; a title with `false` is asked inside it, in 1.6's order.
* **As it is only when nothing is lost by it**: the disc's rules hold (the same that `false` asks), the disc is one that takes
  such a file (not the web version, not 4K), and there is room. Room: from the lowest rate up, one is taken when the plan still holds and the titles
  that are encoded keep 20 Mbit/s (720 lines: 10; a DVD: 6), or as much as they had without it.
* **`needs_encoding(title)`** is the list of settings that only an encode of the picture can carry out: a cut or a join, a
  slideshow, angles, a still, filling the frame, a chosen scan, a title's own bitrate (on a DVD). One line for each, and
  the app has its sentence, `au_<code>`. A setting of the sound is not in it: the sound is made anew beside a copied picture.
* **29.97p and 25p of whole frames** go on a Blu-ray as 1080i, and their headers are written anew to say so (§478). That stays the person's own
  choice: "auto" encodes them, says why, and that `false` keeps the picture. At 23.976, and at 50 and 59.94 on a 720 disc, the headers
  only get the clock that a Blu-ray has; without that nothing from an editor could ever be right. It is the title's rate that is
  asked, not the disc's: a film on a disc of 29.97 is 23.976.
* **What is said**: the plan has `auto: {title: {copy, bps}}` or `{copy: false, why, said}`; the title's Properties say it under the choice, and
  the list of titles says "As it is", which leads to the choice. The list goes by the plan, for `false` too (`as_it_is` beside the
  titles' status): a file that breaks the rules is encoded whatever is set, and is listed so. `/api/copy_check` with `auto` answers for one title,
  also on a DVD. Titles that are used as they are and do not fit are said in words that hold for the tick of 1.6's page and for this
  choice: they can be encoded, which is set in a title's Properties.
* **Its price**: the chapters of a copied picture land on its own key frames, up to a second away on a Blu-ray and half a
  second on a DVD. "Encode it" puts them where they were set. It is said under the choice, over the title's chapters, and in a warning of
  the check and the build for titles left to themselves; one with `false` has been chosen, and gets no new warning.
* The app writes the key only when the file is, or may be, H.264 or MPEG-2, so a project of other files is still one
  that 1.6 opens.

Not known: a file that keeps to every rule that is asked and is wrong further in. When its headers cannot be written the title is encoded, as with
`false`; a picture inside it that is too big for a player is said, not mended.

## 503. 1080 at 59.94 pictures a second, on AVCHD

AVCHD was made by the command line only (§243). The Build panel has it now, and 1080 at 50 / 59.94 full pictures a
second ("AVCHD Progressive") as a choice beside the usual picture.

* **The kinds of picture of a Blu-ray's folders are one table** (`rust/src/bdkind.rs`): size, level, the stream's rate, the
  picture's most and least, its buffer, its rates. `"1080p"` is a kind for a *title*, not for the disc: the menus, the
  transitions and the usual titles stay 1080i / 1080p 23.976. A title settled so has it in every key of the cache.
* **Which titles.** The disc's answer (`disc.avchd.video`) reaches only sources of more than 30.5 pictures a second or
  with fields. Film and 25 / 29.97p gain nothing: each picture would be shown twice. A title's own answer
  (`titles[].avchd_video`) is done as asked, with a warning (`avchd_repeats`); film marked for pull-down stays film (`avchd_film`).
* **Rates.** 28 Mbit/s for the stream, less its packing and the title's own sound; 24 for the others. The clip file says 3,500,000
  bytes a second and the frame rate codes 6 and 7. A recording copied as it is may reach level 4.2; one that is over the 28 with
  its sound stops with both numbers (`avchd_copy_fast`).
* **The encoder keeps 18 Mbit ahead**, not 25: ffmpeg's muxer sends a picture at most 0.7 s before it is due, and 28 Mbit/s
  bring less than 25 Mbit in that time. Measured with noise from the first picture on: the last byte of a picture came 59 ms
  after it was due, now 161 ms before (139 beside LPCM). A Blu-ray's 1080 has 285 ms (30 Mbit at 48 Mbit/s; 202 beside LPCM 7.1)
  and a 4K disc 353, so those stay. The try (§496) found it: the tests of AVCHD and 4K try every disc they build.
* **On a disc** `iso --format avchd` writes the BDMV folder with its long names through the Blu-ray image's writer. No DVD-R is
  offered: AVCHD on a DVD has a lower rate, and nobody here can try one.
* **It is called experimental** and says each time that only a player made for AVCHD 2.0 shows it. The text of AVCHD 2.0 is not
  public to us: 28 Mbit/s and level 4.2 are from public descriptions. **Nobody has tried a card in a player.**
* A project without the keys gives the bytes it gave. The Python engine names the keys and refuses them.

## 504. 4K Blu-ray, an experiment

(2.0, uhd.) It replaces what §238 says of UHD discs and HDR10. The reports by player are dated (December 2026) and promise nothing, so
the word *experimental* is in the format's name wherever it is chosen.

### The disc: `disc.format: "uhd"`, `disc.uhd`

* **A format of its own, made by the Blu-ray's code.** `as_uhd` turns the project into a Blu-ray of 2160p when it is built as one; the
  menus, pop-ups, subtitles and links are then the Blu-ray's. A DVD and a Blu-ray of the same project have the same commands
  and cache names as before (a test builds both with and without `disc.uhd`).
* **Four rates**: 23.976, 25, 50 and 59.94. 30p is shown twice at 59.94; fields become pictures. 29.97 is not in the clip
  files' table for this kind.
* **50 Mbit/s for the picture at most.** The format allows more; a burned disc read at its slowest does not. The room on the disc can lower it, and
  under 15 Mbit/s the check says so and names the next size.
* **HDR10, or ordinary.** HLG is changed to HDR10, SDR in an HDR10 title gets white at 203 nits (BT.2408), HDR in an SDR title is tone-mapped as
  on a Blu-ray. What a recording says of its display and light goes to the disc once; where it says nothing, nothing is made up.
* **Ten bits all the way.** With a look or text over it the filters work at ten bits; `lutyuv` takes the place of `eq`, which has eight.
  A drawn overlay is changed to the title's colours before it is laid on.
* **Buttons and subtitles are drawn at 1920x1080** and the player scales them, as every description found says. How bright a player shows them over
  HDR is not known.
* **x265's own rules** (`uhd-bd=1`): when it switches them off it says so in its log and goes on; the build stops then.
* **HEVC as it is** (`transcode: false`), when it keeps to the rules; the check says why not. `"auto"` (§502) never does so by
  itself here: hardly any HEVC is made for a disc, and what its encoder left out (the stream's own clock) is not written anew. The app says so, and that
  *Use it as it is* puts it on unchanged. The check of a project does not read the file for it; the page's question about one title does.
* **The Mac's encoder** (`hardware_encoder`) for SDR titles only: what it makes is read back. Written from Apple's and ffmpeg's descriptions; **not tried on a Mac**.
  A test has an ffmpeg that lists that encoder and makes the stream with x265: it showed that the rate was read as a number where it is
  a fraction, so that every stream would have been refused.
* **An empty AACS folder** is offered and off. It is no protection.
* **The names in the cache** have the text of the modules that make a picture in them, so that a fault put right in one does not leave its
  old encodes behind. Besides this part's, ten that draw letters, read pictures or write into a stream were missing. `tests/test_2_uhd_cache.py`
  holds every module that a listed one calls to be listed too, or named there with why it makes no picture.

### In the app

New Project, Quick disc, the disc's settings and Build offer it, with one box that says that not every player reads one and a
dialog with what is known (Help > Who can play a 4K disc?). A title and a menu have *Colour on the disc*, a title gives it to
others at once, and a button under the Monitor says HDR10 or SDR: that window shows ordinary colours, and says so.

**How long it takes** is said in Build before it is begun. The speed of an encode here cannot be known before one was
made, and a guess from the processor would be wrong by times; so the pictures a second of the last 4K title are kept
beside the preferences (`uhd_speed.json`; x265, x265 at *fast* and the Mac's encoder each its own), and a title of under 240
pictures counts only until there is a longer one. `GET /api/uhd_time` adds up the titles whose encode is not in the cache. It plans the
project for all three sizes of disc on the way, so each size in the list says what it has for the picture, or that the project is too long for it. What *Check* found is kept with the
project it checked: the page threw it away with the dialog, so a title never said its rate. Until
the first title it says that it cannot say.

The chart of *What do you want to do?* has a branch for 4K, and AVCHD's leads to Build. The assistants' tool `build` takes `uhd` and
`avchd`. **The case insert is a Blu-ray's**: 4K cases have its size and are black.

### Not tried

No player under a TV, no burned disc, no HDR television; the Mac's encoder; an x265 build at full length. `oncemore testdisc
--format uhd` makes a disc with a list to tick for whoever has a player.

`tests/test_2_uhd.py`, `tests/test_2_uhd_more.py`, `tests/test_2_uhd_page.py`, the units of `rust/src/uhd.rs` and `burn.rs`.

### The app's ffmpeg: x265, zimg and the Mac's own encoders

`macos/build_ffmpeg.sh` (§130) builds two libraries more and switches on what was left out by mistake.

* **x265 4.2, 10 bits only.** A 4K disc takes HEVC Main 10. x265 is built for one number of bits at a time; the
  8- and 12-bit builds would make the programs bigger for nothing. It is GPL, as x264 is. On an Apple chip its code for SVE is
  left out: x265 never asks a Mac for it.
* **zimg 3.0.6** gives ffmpeg `zscale`. Without it the app showed the HDR video of a phone flat on every
  disc, with a warning (§200), while the command line with Homebrew's ffmpeg turned it into ordinary colours.
  The names of such titles in the cache already say whether there is a `zscale`, so they are encoded again by themselves.
* **VideoToolbox**, the Mac's own encoders. `--disable-autodetect` leaves it out unless it is asked for, and nobody had
  asked: the Blu-ray's *Encode with the Mac's hardware encoder* (§235) could only ever warn, in the app, that there is
  no such encoder.
* **What oncemore needs is looked for after each build**: the filters, encoders and bitstream filters in three lists of the
  script. A filter the Rust engine names and the list lacks fails a test, so one cannot be forgotten. Then ten
  pictures of 3840x2160 go through zimg to HDR10 and through x265 by the disc's rules (`uhd-bd=1`). x265 says
  in its log that it has switched those rules off, and ends as if all were well; so the build reads the log.
* The licences of both are in the app (`Resources/ffmpeg/licenses`), both source archives are attached to the release with
  the other four, and *About oncemore* names all of them. CI's cache has the script's hash in its key, so the first run builds anew.

**Tried** on Linux with the sources the script names: FFmpeg 9.0.2 configured, built and passed those looks (42 MB each for ffmpeg
and ffprobe on x86-64). It showed that zimg's file for pkg-config has to name `libm` there. With 9.0.2: the mastering
data given to x265 is in the stream once, also when the source has its own; `scale` keeps
the place of the colour samples when told (`in_chroma_loc=3:out_chroma_loc=3`, numbers and not names).
Of the filters for a picture's colours `eq` alone still goes down to 8 bits; `colorcorrect`, `lutyuv` and `hue` keep 10.
**Not tried**: the build on a Mac, how long it takes there and how big it gets, and VideoToolbox itself. CI's Macs do the first.

`tests/test_bundled_ffmpeg.py`.

## 505. Faster, smaller, nothing done twice

For the Rust engine and the page. The Python engine is as it was, and what is
answered, written and drawn is the same byte for byte (the parity tests).

**Counted first.** `tools/count_work.py` puts a stand-in for each program in
PATH that notes its words (and what is in the temporary files they name) and
becomes the real one, and drives the app's page through a disc of 10 menus and
30 titles. Before (`08513b4`) and after, one after the other on one machine with
nothing else on it (4 cores, Linux, debug builds; "again": started before with
the same words and the same files):

| action | ffmpeg | ffprobe | of them again | MB read | processor s |
|---|---|---|---|---|---|
| open the project | 8 → 8 | 58 → 32 | 29 → 0 | 172 → 129 | 4.1 → 4.0 |
| the page read again | 1 → 0 | 11 → 0 | 9 → 0 | 44.7 → 1.5 | 0.6 → 0.2 |
| a label changed (its check) | 3 → 1 | 49 → 0 | 50 → 0 | 144 → 21 | 3.3 → 0.9 |
| a title's name changed | 1 → 0 | 13 → 0 | 14 → 0 | 43.9 → 0.1 | 0.7 → 0.2 |
| a menu's preview | 8 → 5 | 57 → 0 | 59 → 0 | 101 → 23 | 2.9 → 0.5 |
| the same preview again | 7 → 0 | 33 → 0 | 40 → 0 | 74.0 → 0.4 | 1.8 → 0.1 |
| another menu's preview | 6 → 2 | 30 → 0 | 32 → 0 | 115 → 21 | 1.6 → 0.3 |
| two titles and the flowchart, the first time (their pictures) | 58 → 58 | 0 | 0 | 18.6 → 18.6 | 3.6 → 3.8 |
| the simulator, back to the menu, the disc, the flowchart, the simulator | 23 → 1 | 3 → 0 | 13 → 0 | 406 → 1.0 | 1.8 → 0.5 |
| the Monitor plays, the first time | 4 → 4 | 0 | 0 | 1.5 → 1.5 | 0.9 → 0.5 |
| a build on the command line | 106 → 96 | 74 → 62 | 48 → 34 | 367 → 290 | 23.2 → 22.3 |
| the same build again | 14 → 4 | 32 → 32 | 46 → 36 | 152 → 113 | 3.9 → 3.7 |

(A build on the command line is a process of its own, so what the app had asked
before counts as asked again.)

**What a program answered is kept** (`rust/src/kept.rs`). Python keeps some
answers for the process; the Rust engine made its caches new at each request.
Rather than one cache more for each caller, the question is known where every
program is started (`tools::ProcessHost`): what ffprobe says of a file, what an
ffmpeg can do, a measurement of a file (`-f null -`) and one picture
(`-frames:v 1`). The key is the program, its words and the files they name: a
file by its device, number, size and both its times, one in the folder a menu is
drawn in by its content (the folder has another name each time). So a file put
in another's place under the same name, size and date is asked about again. Not
kept: a file written less than two seconds ago (it may change again with nothing
of that changing), a list that names other files, a pass or a filter that leaves
a file, a program that failed. Two who ask the same at once wait for one answer. A
measurement that sends its (empty) output nowhere is kept like one that sends it to a
pipe: the loudness of a title with its music was measured again at each question.
At most 32 MB, what was used longest ago first; an answer over 4 MB is not kept.
Pictures drawn for measuring are nearly all black and are kept as runs (a frame
of 415 KB in about 3 KB).

The labels of all menus are drawn by one ffmpeg (§481); each of its pictures is
kept as if it had been drawn alone, so after an edit only the label that changed
is drawn, and a build does not measure what its own check has measured.

**A font** for Japanese is some 20 MB and was read whole by every look at its
tables, four times a preview. The engine reads it but for the tables with the
letters' shapes, which it never looks at, once while the file stays as it is
(24 MB at most).

**Memory.** Read in pieces or mapped now, no longer whole: an encoded title whose
flags are set (`pulldown`; a title of hours is gigabytes) or
whose pictures are counted (angles), a Blu-ray's subtitle streams for the cache's
key, a Photoshop file, the two files a template compares, a font or picture given
to the page. The pictures of the check come 30 to 60 at a time and are now taken
one by one. Limits where there was none: what is known of files (2,000) and of
their sound (200). The most memory, in MB (debug builds, 10 menus and 30 titles;
the long title is one of 4 minutes in 24p with an angle, a disc of 477 MB):

| | before | after |
|---|---|---|
| at the start | 18.6 | 20.2 |
| the first check of the menus | 60.4 | 50.4 |
| a menu's preview | 39.3 | 30.9 |
| between them, at rest | 20 to 22 | 31 to 36 |
| a video of 94 MB brought in | 21.7 | 30.9 |
| a build of the long title: its own memory | 241.0 | 24.8 |
| the same, with the mapped files, which the system takes back when it needs them | 500.7 | 500.9 |

So the engine holds some 10 MB more at rest, the font and the answers, for the work
not done again; bringing a video in was in pieces before.

**The page.** Each view was gone round seven times: 206 to 210 listeners, 1,520
nodes each time, nothing is drawn while nothing happens, and a video left while
it plays is stopped and freed, so nothing was changed there. Asked for once now: what a file is, when two places want it at the
same moment, and the ways through the disc, which the flowchart asked for each
time it was opened and the assistant once more (13 KB each).

**The app.** The engine carried the parity tests' driver: without it
(`--no-default-features`) the binary is 11.5 MB instead of 13.2 (Linux, x86_64,
symbols stripped). Left out of the bundle: the web player's files, which are in
the engine, and the style guide (28 KB). Link-time optimisation of the whole engine takes
another 0.04 MB (0.4 %) and two thirds more processor time for each release build (276 s,
not 167), so it is not used. On CI's Mac (Apple silicon) the zip of the app went from
30,857,051 bytes (`9d99058`) to 30,247,454 (0.6 MB less, the app itself from 61 to
60 MB, of which the two ffmpeg programs are 48), with the new look and the first
part of the encoder in it as well. There the app starts, its page opens without
the files left out, and it makes a DVD and a Blu-ray (§508).

**Looked at and left.** Reading and checking the project at each request: 0.02 s
of a debug build for 10 menus and 30 titles, less than keeping it would risk. The
15 pictures of a title's timeline are 15 starts of ffmpeg, each a seek; one
program for all would read a long recording from end to end. A command line's
build again asks ffprobe about each file once, as it is a process of its own; an
answer kept on the disk would have to be trusted over versions of ffprobe.
Functions nothing calls any more in `rust/` are taken out when all parts of 2.0
are together.

Counted once more with the look and the first part of the encoder merged
(`2a71975`): the same starts, and none again in the app.

Each other part of 2.0 was tried merged with this one alone, before all are together: `encode`,
`sound` (with `picture`), `menus`, `uhd`, `check` and `reopen`. The starts of the table are the same in each (`encode`:
one ffprobe more for each title that is opened, once), and nothing is started again in the
app. With `encode` in the base (`0b4caf6`) before and after were counted once more, with the same result. What is new in them was asked twice as well: a title's picture with its look, the black bars,
a text over it, where somebody speaks, the designs, their pictures and previews, a disc opened again start nothing the
second time. Started again: the sound that is played (it is made while it is heard), the loudness of a mix that steps back
for a voice (the page remembers it while it is open), and ffprobe for the files a disc's titles are brought in as (new
files each time). A build in the app after a build starts nothing; after a change of one
title's sound, fade or text it starts 3 or 4 programs, not the 15 of the whole disc (3 titles, 2 menus). A 4K and an
AVCHD build starts 7 and 5 programs for one title, the same again 4 and 2 (all of them asked by
the process before it).

The most memory of what is new, for a title of 4 minutes (a DVD of 239 MB, a Blu-ray of 681 MB): the try of the disc
33 MB, opened again and its titles brought in 39 MB, made into an image 32 MB; a 4K build of 20 seconds 28 MB and an AVCHD
build of 2 minutes 26 MB. No disc is read whole.

**Not known.** The starts, the bytes and the memory were not measured on a Mac. There the time a file's
attributes changed also moves when Finder or Spotlight writes one: the file is
then asked about once more, which costs a start and no wrong answer.

## 506. The page is tried in the Mac app's own browser, on the app's own engine

The Mac app shows its page in WebKit; every test of the page ran in Chromium. The first run in WebKit
(99 files on a Mac) failed in eight. Two were faults of the app: a drag that began on some words chose text
on its way and ended nowhere (§474). One compared two paths of one folder (§479). Five were the tests':

* the preview's opening, two seconds long, was over before a slow machine was asked whether it played:
  the page notes what plays, and the test asks it afterwards;
* a finger is something only Chromium lets a test have (a Mac has none);
* a picture given up is not reported by WebKit: what the page does is looked at, in both;
* the inner text of a closed list is empty there, and that of a button ends with a line break.

**Twelve files were never run on the Rust engine.** `--engine` looked for the files that start the app's
server, and these borrow another file's set-up: among them the four that press everything there is (§485).
They are found now, and `tests/test_ci_needs.py` fails for a page test that is in neither list.

CI's `macos-app-rust` runs them with both, WebKit and the Rust engine, after it has built the app: the files a
pull request changes, and all at night or when the run is started by hand. It has that place because
GitHub gives five Mac jobs at a time (§457). Its first run stopped at once: the app's engine is built for a named
processor, in a folder of that name, and the step looked in the usual one. A test now asks of every job that names
an engine whether a step before it builds that file.

The disk's free space was compared at two moments, and on a machine that writes all the time they never agreed in
fifty tries: Python is asked before and after now, and Rust's answer lies between.

The tests that press everything (§485) put the app back after each press, but not what the app remembers: the × of the
assistant put it away for good, and every press after it met an empty place and was passed over. The settings go back
too, and the whole panel is pressed.

`python tools/test_part.py --webkit [--engine <oncemore-core>]`, `tests/test_ci_needs.py`.

## 507. What did nothing in the Mac app, and why the tests had not said so

All 116 files that drive the page ran in WebKit on the Rust engine for the first time (§506), and eight failed. What the page
is told there was asked on one of GitHub's Macs, in the tests' own WebKit and in a web view set up as the app's, with the
mouse really moved and pressed. The second showed two faults that no test here can see: a drag made by the tests does not pass
through the Mac, and a question of the browser's own is answered by the tests.

**Put right in the page.**

* **The first press after a drag did nothing.** After a title, a menu, a chapter or a file was dragged by the browser's own
  drag, WebKit goes on as if the mouse were held: the next press comes as a `pointermove` whose button went down, and there is
  no `pointerdown`, which a button on the menu, a mark on the timeline and the pick whip listen to. The page makes one of such
  a move, before anything else hears it.
* **What was dragged to be linked was not taken.** A title, menu, playlist or chapter dragged onto a button, onto the menu or
  onto the flowchart said it was a *link*, and the app's web view gives such a drop to nobody, whatever the drag allows. It is
  a *copy* now, as a file of the project always was, and that one worked.
* **A name was never asked for.** The browser's `prompt()` is shown only by an app that draws it itself. In this one it answered
  "nothing" at once, so *Save selection as style…* and the new name of a project template did nothing. The page asks in a
  dialog of its own (`askText`).
* **⏭ after the last chapter** did nothing, in Chromium too. It says why now, and so do PgDn, and ⏮ and PgUp at the start.
* **The two times beside the timeline** are wider in the Mac's own figures, and ran into the edge of their box.

**Put right in the tests.**

* Chromium gives a pressed button, tick box or slider the focus, and WebKit does not. The focus was taken for an answer, so a
  dead button passed in Chromium: the line around it was all that came of it. It counts now only where something is typed or a
  list opens. What it had stood for is looked at itself: what a field holds (a tick; a slider, whose knob is dragged), a
  question of the browser's, the colours it opens over the page. Chromium finds ⏭ as well since then.
* One of each kind is pressed, and it was the first. Where that was the chosen one of two, or greyed, none of the kind was
  pressed: the first that can be is taken now.
* WebKit puts a press on a whole pixel. A line of the flowchart was looked for at 307.9 and pressed at 307, beside it.

`tests/test_webkit_507.py`, `tests/press_all.py`, `tests/test_touch_471.py`.

## 508. The released app makes a disc on CI's Mac, and takes the place of 1.6.31

Nobody working on oncemore has a Mac at hand. The app with the Rust engine, the one that is released from 2.0 on, was
only started there: its smoke test was written when its server answered little (§418), and stayed so. Nobody had seen
it make a disc.

* `macos/smoke_test.sh` now asks of it what it asked of the Python one (the engine's own tools, a DVD and a Blu-ray with the
  app's ffmpeg, the project's name, the menu bar), and then has a disc made in the app itself: `macos/app_tour.js` is run in its page
  and presses what a person presses. A DVD is started, stopped once it is under way, made to the end, and made
  again as a Blu-ray. The DVD is read back. When the app has quit, nothing of it may still run (§498).
* The script reaches the app through the environment (`ONCEMORE_SMOKE_SCRIPT`), and only in a smoke test
  (`ONCEMORE_SMOKE_RESULT`). Who can set a program's environment can already run anything as that person.
* `macos/update_test.sh` does what somebody with 1.6.31 will do. The released 1.6.31 is fetched and opens a project; its own
  *Check for Updates* is asked for this app, given to it as a release gives it (the zip's name, `SHA256SUMS`), and downloads it;
  the app takes the old one's place, opens the project that was open last without being told, and saves a change; and 1.6.31, put back, opens that
  project again.
* The same script runs in a browser on every computer that has the engine (`tests/test_2_mac_app.py`), so a change of the page that breaks
  it is seen before a Mac has built the app.
* The Mac's screen is photographed on the way (`Oncemore-macOS-pictures`, kept two weeks): the only way to see the app here.

## 509. Found while the parts of 2.0 were put together

**A build that stood still.** Since §499 a Blu-ray title goes from ffmpeg through a named pipe to a thread that writes what is kept.
A program that opens a named pipe to write waits until somebody opens it to read. When the thread had failed before ffmpeg opened
its output (the file could not be made, for one), ffmpeg waited for a reader that would never come, the build waited for ffmpeg,
and what was said at last was that ffmpeg had stopped answering.

* The file is made before ffmpeg starts: where that fails, it is said at once and ffmpeg does not run.
* A reader that has failed opens its end again for a moment, until ffmpeg is over: ffmpeg's open goes through, its next write
  fails, and the reader's own error is what is said.

It was seen because `rust/tools/speed.py` does the parity cases many times over: one run stood for an hour. The parity tests
themselves run the engine as 1.6 had it (`ONCEMORE_AS_1_6`), without the pipe, and could not see it. The tool does so too
now, since it compares with Python; the pipe has its own tests (`rust/src/pipe.rs`).

**Seen only with the parts together**, by the tests of the whole app:

* A key of the page's texts defined by two parts: the later one silently took the other's place (`why_no_recording`,
  `err_disc_not_found`). One of each is left.
* With no project open, a command of the new sounds asked for its title and stopped the page (`curTitle`).
* A slideshow's timeline had its name as a greyed button; it opens the list of timelines, as any timeline's does.
* The volume lines were yellow, which says *chosen* or *next* (§495); they are the colour of text.
* *Done* pressed right after a take, while its picture was still being made ready, stopped the take from being heard.
* A 4K title of which only the sound changed has its picture used again (§493), and the moment that takes is not kept as the
  speed of a 4K encode, from which Build says how long one will take.
* Folders and images of AVCHD and 4K are tried after a build in the app and in the queue too, not only a Blu-ray's.
* The pictures in the report of a tried disc were a DVD's in their colours, whatever the disc was: a Blu-ray's red was too
  dark, and a 4K disc's HDR a dull grey. The colours go by the disc now, not by what the film says of itself (§500).
* Words of a button that the browser draws itself (upright text) had two lines under them when chosen: its own, and the one
  that 2.0 draws where the disc has it (§494).
* The Rust engine had the list of commands twice, and `oncemore contract` printed the one that did not name `design`.
* A title joined of a disc's own clips (§497) was tried (§496) by its first clip alone, and a good disc was said to have a
  title too short. Each clip is looked at now, and a clip that two titles play is not taken for the wrong title.
* Two that waited for the project to be saved (Build, and the time a 4K disc will take) took turns at sending the same
  project, twenty times each: Quick disc stood at "Making the menu" for half a minute. The save under way is waited for first.
* An assistant's request was not answered, or answered as a broken one, while a build ran (§493's and §501's new calls of
  ffmpeg): a program begun by the engine was given the engine's own input, and ffmpeg reads its input while it works. No program
  is given it now where it is somebody's words: the app's lifeline (§498), and what an assistant asks.
* The burn's dialog was drawn over whatever dialog was opened while a disc was burned, each time the burn said something. It
  is drawn only while it is the one shown; **Burn disc image** brings it back. (1.6 has this too.)

## 510. How somebody begins: the start screen, files brought in, the Project panel

People made discs with a real mouse and keyboard and wrote down what went wrong at the beginning. Each of the
32 faults was done again before it was repaired, and with each the other places that had the same mistake.

**Nothing is lost.**

* *OK* before the folders have come (*Save as*, *New project*, *Open*): the place was still empty, and a copy
  went to the top of the disk. It is the folder the dialog was opened for now, and is shown from the start.
* **A file taken out of the project is a step of Undo.** It was none, so Undo took the edit before it: the
  photo stayed away and a title went. The step is there once the question is answered, as Undo is pressed
  while files are still being moved too. Undo asks the engine to move them back (`/api/media_restore`, from
  `removed/` to `media/`, beside a file that has the name by now), Redo takes them out again. One that somebody
  has deleted from `removed/` since is named, and the others come back all the same. §174 and §335
  hold: one question, and nothing is deleted. A linked recording could not be taken out at all; its link is
  moved, the recording stays.
* **What the start screen shows is what is made.** Blu-ray ticked with a DVD preset below made a DVD. The
  presets listed are those of the mode ticked, as in Quick disc. One of the person's own templates shows the
  mode, standard and aspect it was made with, and what is changed then is made (`/api/new` takes the three
  with `template`). Quick disc begins with what was chosen there and has a field for the name, which was lost.
* **A new project with the name of one that is there** opened the old one as if it were new. It is said, with a
  button to open that one. The Mac app's own panel did the same, after macOS had asked whether to replace it.
* A project template, menu template, style or encode preset saved under a name there is asks whether it takes
  its place: two of one name could not be told apart. The old one goes once the new one is kept.

**A drop is for what lies under it.** The cover shown while files are dragged over the window took every drop,
so the box of an empty title never got one. (The test sent its drop to the box itself and did not see it; the
new ones go to what lies at the point.) The cover lets the pointer through. All of the Monitor is that box, and
of several files the title takes the first video, else the first sound. A file of the list goes where it is
dropped: a video becomes a title or opens the one it is, subtitles are the open title's, pictures a
slideshow's; a double-click on a video is the same. What a place cannot take is said there.

**A sound on the timeline is what its row says.** Three parts of 2.0 each had a rule of their own for it: another
audio track, music (§493), or neither. Now the row of the title's own sound makes another track of it, the row of
the voices a voice, and every other place music from there on; of several each begins as the one before ends. Music
is what is dropped on a recital most often, and a second language is put beside the first. On the Monitor it is
music from the playhead on. The note says which it became, with Undo. A picture let go on the Monitor is laid over
the title, beside the picture as on it. Videos and pictures on a title's timeline are joined to it (§512).

**A slideshow advanced by hand has no music or voice on its timeline either.** Its own music was refused, a song
beside it was not: a picture held until *Next* has no time for it to go on in. The check says so, the buttons are
greyed with the reason, and ticking *Advance by hand* names what goes.

**Every file that arrived is in the list.** Each upload's answer lists the files as they were when it was
written, and an older one could come last. The list is read again once all are in.

**What is not taken is said once, for all files, with what to do.** A refusal a person can reach has a code of
its own (`Refused`, `Fail::Refused`; HTTP 400 as before), for which the page has a sentence in both languages.
The other `bad request` texts of the engine answer a program that asks wrongly, and stay as they are.

**No "nothing to repair" beside a problem.** A video that cannot be read counts as one, in the status bar and the
assistant, and Quick disc stops before it makes anything of the others. (A save is checked without opening the
videos; the page adds what it was told when it read them.) A template's empty title comes before its chapters and
before links that lead nowhere, and a project with nothing in it is told to bring videos in (while the Monitor
has its own button for that, that one is the yellow one; §495).

**The list.** Shift-click takes all between, *Select all* every file shown while the panel is in use, and never
the words of the window. A chosen file is the only row that looks chosen; what is open keeps a mark at its side.
The letters are the look's own on it (white on pale blue had 1.6 to 1). A search without a result says so.

**The start screen** left the menu bar under it and had no way out: the menus open, and it has *Open project…*, the
last projects and *Back* (Esc). It says that a project is being made, and presses nothing twice. It and the
panels fit a window of 960 × 572.

**Words.** The warnings, what a layered picture or a disc split in two leaves out, the kind of a file and what a
template brings in are in the page's language, by the names the app uses. A blank menu is headed by the disc's name,
as small as it must be to fit, as the templates' menus are. A disc split in two lists its titles by their names.

A list beside something is as wide as its words, everywhere (`select.shrink`); it took the whole row, and the
button beside it was outside the panel.

Not changed: bringing files in is no step of Undo (the list's own *Remove from project* takes them out).

Tests: `tests/test_early_start_510.py`; the start screen and Quick disc are pressed all over with the other views
(`tests/press_all.py`).

## 511. What is seen on a menu can be taken hold of, and the menu shown is the disc's

People used 1.6 with a real mouse and keyboard and wrote down what went wrong in the menu editor. 37 things
were done again by someone else, and each was seen once more before it was repaired.

**The stage was moved, never the disc.** Where the two differed, the discs of projects that exist would have
changed, and it was the stage that showed something else than it said:

* *What is in front.* The disc draws rectangles, pictures, thumbnails, buttons with a picture, texts and
  the words of buttons, in this order, and what is turned of the last two after them (`menu.py`). The stage had the
  thumbnails at the back and every button in front, so a picture laid over a thumbnail, or a picture button
  over a text, was in front here and behind there. It stacks as the disc does (`layerOf`).
* *How far apart lines are.* The disc takes it from the font (§197), about 1.45 sizes with many fonts; the
  stage had 1. A text of four lines that fitted ran out of the picture on the disc. The engine's answer about a font's
  faces says its line too (`line` of `font_faces`), and the stage sets the lines by it. The words of a button
  stand on one line on the disc, under a thumbnail on two: so they do on the stage, and Properties says so.

**Bring to front goes as far as it can and says when it cannot.** The project keeps the order within one kind,
and a new field for an order across the kinds would change how discs are drawn, in both engines: not in a repair.
The command goes past the next of its own kind that is seen on this page. Where there is none it did nothing
and said nothing; it says now what lies over what.

**Nothing on a menu is left empty.** A text without words, a button without words, picture and thumbnail, a
rectangle without a place: each made a project no disc can be made of, with nothing to see on the menu.
What was there before comes back, and one sentence says so and how to take the thing away (`keepPlace`, `keepSeen`,
`wordsTyped`). There are six ways to link a button (Properties, two kinds of drop, the pick whip, the
Flowchart, a title deleted) and only the first took away what the new link cannot have: all go through
`setLink` now. Places and sizes are kept on the menu's picture, typed or dragged (the disc's format, §310), those typed
for a button over a title's picture as well, and of a thing dragged into the corner 24 pixels stay in sight: before, a
single one did, and it could not be found again.

**A thing is what is drawn of it** (§483, §485), also for what is dropped, for the arrows of the remote, for the
right-click menu and for the list of what lies under the pointer: a thumbnail or a drawn highlight is its
button there too. A thumbnail does not turn on the disc; the turn tool says so, where it saved an angle nobody saw.
A drawn highlight is dragged by itself, as §91 has it, from the first drag on. §484 let the first drag take the
button along and the next only the shape: the same movement did two things.

**A press right after typing counts.** The field left writes its value, that draws the page anew, and the thing just
pressed was replaced under the mouse: its click, its drag, its list never came. This was so for everything in the
window, not only on the menu, and with Tab the focus was lost with the field, so that the next keys went nowhere. The
value is taken at once; the drawing waits until the press is over (`left`, `drawLeft`), as the answers of the engine
do since §487. On the menu, where the press begins a drag, it is drawn first and the press goes on to the same thing
as it is drawn now. The focus stays in the field gone to. ⌘Z there was the project's by accident before (no field had
the focus); it still is until something is typed in that field, in the Mac app too (`oncemoreIdle`).

**The magnifier keeps the place pressed under the pointer**, and a menu drawn anew stays where it was looked at. A
zoomed menu wider than the window was squeezed, and its right side was cut off (`.stage { flex: none }`).

**What is dropped is there.** Of several pictures dropped together one came; all are placed now, each a little
beside the other, and several videos get a button each. Where a menu takes only one (a sound; with Alt, a background) that is said.
Files are sent side by side, and each answer brings the list of files as it was then: when an older one came last, a file was
not in it and was not placed. The list is read again then (`uploadFiles`, for all that brings files in; the Quick disc had met it).
A copy pasted again lies beside the first, and on the page it was pasted on.

**A title of joined videos has its thumbnail at once.** It stayed black, and its small window had no picture, until the
joined preview was made, which opening the title does. Where a clip starts can be told from the lengths of the files (`clipLayout`).

*Left as it was.* The words stand two or three pixels higher on the disc than on the stage with some fonts. A button with a
picture and no width is drawn 160 pixels wide here and in the picture's own size there. The Layers list has the kinds in
groups, not in the order they are drawn in.

`tests/test_menu_editor_511.py`; `tests/test_lines_484.py` and `tests/test_press_menus_485.py` expected the first drag of a
drawn highlight to take the button along. `font_faces`' new field: `tests/test_textstyle.py`, `tests/rust_gui_parity.py`.

## 512. A title worked on by hand

People made discs with the mouse and the keyboard and wrote down where they were stopped; the steps were done
again before anything was changed. This is what was wrong with titles.

**What lost work, or made another disc than was meant**

* **Two subtitles that start together** are one image with the words of both. A disc shows one at a time, and the
  reader cut the first to nothing and left it out: off the disc without a word, and out of the file with the next
  change in the editor. It joins those that start within 0.04 s now, for every kind of file, in both engines. The
  editor makes no second one there: it goes to the words of the one that is there and says so.
* **What is done in the subtitle editor is a step of Undo**, as everything else on the page. The file is still
  written at once; the step keeps its subtitles before and after, and Undo writes them. So ✕ no longer asks first,
  which it did because Undo did not bring the subtitle back (§330). An emptied start or end is no time; it was 0.
* ***+ Track* takes the next sound of the file that is no track yet**, with the language the file says (`probe` gives
  `lang` now). It took the first again: two tracks, one language. A sound that is there twice is said under the track.
  *+ Subtitle file* and the dialog of Timeline > Add audio track… choose the next one too.
* **A start or an end, and several sounds, angles, or sound and video copied as they are, exclude each other**
  (§205). Each is off beside the other, with the reason there; before, only the check at the foot of the window said it.
  So it is in Properties, in Transcode settings… and in 2.0's choice of how the picture goes on the disc (§502), which is not given to
  a cut title with the others either. Joined clips are encoded, so sound copied as it is is off for them too, and an encode preset
  (§255) leaves it out for both.
* **A clip joined to a title takes everything away that joined clips cannot have**, and asks first (§260). A picture used as
  it is stayed set: the engine refused the title, and no field was left to change it. A title made from a sound takes no clips (the
  engine refuses one with no picture): its list of clips is off and says so.
* **The Monitor's time field refuses what is no time.** It went to "NaN", and the next chapter was put somewhere.
* **A title with a fault took the preview from the others**: joined clips and a slideshow are read alone, and what
  is wrong with one is said with its file.

**What looked as if it could be taken hold of**

* **Files let go on a title are used by it**, wherever they come from (the desktop or the Project panel), in one step
  of Undo. A slideshow takes pictures where they are let go, and music; a title without a recording takes the
  recording; the timeline of any other title takes subtitles, sounds, lists of chapters, and videos and pictures as
  clips. While files are held, the place is outlined and the text over the window names the title. What a title cannot
  use stays in the project, and that is said. Until now they went to the project's list alone (§471 did this for menus).
  Files are sent together, and the answer heard last can have been given before the others were there: the page's list
  lacked them, and so would the title. The list is asked for again then, for every place that takes several files.
* **The rows of titles, menus and playlists are put in order by dragging them** (they could be held, for §98's
  links). In a list sorted by a head there is no place between two rows: that is said. Such a drag is a copy or a
  move, never a link, which the Mac app's web view gives to nobody (§507).
* **The chapter marks over the Monitor's slider** are dragged and have the menu that the timeline's have. A
  chapter's time in the list is a field.
* **The playhead's line** goes with the mouse over sounds and subtitles too; a click there is still theirs.
* **A subtitle in the timeline** leads to its words, with a double-click or from its menu.

**What could not be read, or was not said**

* The subtitle at the playhead is drawn over the picture, with its place, colour and about its size; the timeline shows
  a change at once.
* Letters on the dark boxes over the picture and over the window are light in the light appearance as well.
* The sounds and the look of the subtitles in Properties have a word at each number, and nothing is wider than the panel; the
  table of joined clips can be read at 960 × 600; a long note in the status bar is one line, whole in its tooltip.
* The Project panel shows a slideshow's or joined title's own picture, number and length.
* The timeline's clock and the chapter's number go on while a title plays.
* Full-width digits are read in every field for a time. Chapters every 0 minutes: OK is off, with the reason.

**Left as it is.** A subtitle's block, a clip and the shade of a start or an end are not moved in the timeline: nothing there says
they can be, and each has its fields. A dropped file that the project has already is copied again under another name: the
same name and size are no proof that it is the same.

`tests/test_titles_512.py`, `tests/test_subtitles.py`, `tests/test_confirms_330.py`; parity: `tests/rust_gui_parity.py`,
`tests/rust_parity_cases7a.py`.

## 513. Buttons and links: a press is for what it meets, and a link goes where a disc can go

The app was used with the mouse and the keys, as somebody making the disc of a school play would, and each
step that went wrong was done again by a second person: 24 faults in buttons and links, and 11 more beside
them. Those of the menu's own stage (its drawing, its words, its thumbnails) are §511.

**What lost work**

* *Delete took the title when a button over its video was meant.* A row of the Project panel kept the keys
  wherever was pressed next; only the menu's stage took them away (§451). Every press outside the panel, its
  menus and the menu bar takes them now. A button over the video is chosen by a press on its box or in its
  row: both are lit, and Delete, the right-click menu and ✕ take out that button alone (one function,
  `deleteTbox`). With none chosen Delete says how a title is deleted, as before.
* *The Assistant broke the project, or offered to throw a menu away, for a page nothing turned to.* It wrote
  a link to `menu:second~2`, which the project format has not, so that nothing opened or built until Undo.
  Such a page is now said to be one that nothing turns to, and its one repair is a button that turns to it
  (NEXT on the page before; BACK, for a first page).
* *A page's box moved in the flowchart broke the project too*: `flowchart.positions` had no word for it. It
  takes `menu:<id>~<n>` now, and a menu that is renamed takes its pages' places along.
* *Clear All Chapters* and deleting a title left links to what was gone (in a button over a video, a script,
  the layer break; a playlist that was all of the title), and the project was refused from then on.

**A page is not a menu.** `<id>~<n>` is the disc's name of a page (§84) and the chart's; the project says
`page:<n>` from a button of the same menu, and from anywhere else `menu:<id>:<button>`, which opens the page
its button is on. `pageLink` translates, in one place, for the chart, the pick whip and the Assistant: the
default button if it is on that page, else the page's first of its own. What cannot be is refused by one
sentence that says what to do, and is not lit while it is dragged over (`linkWhy`): the disc's start and the
Title key open a first page only, a page needs a button of its own, a button does not lead to the menu it is
on, and what no link starts from says where one does. The formats could take more here (a button before the
first play); that is a feature, not a repair.

**The flowchart**

* The question which of a menu's buttons is meant stays until it is answered. The click that ends a drag
  closed it in the moment it opened, so a drag from a menu seemed to do nothing.
* All of a menu's buttons are in its box (more than eight: seven, and a row that shows the rest), and the boxes
  of a column stand below each other as high as they are. The rows went on behind the next box before, where
  no press reached them, and the fifth button and those after it were nowhere.
* A menu with `pages` (§84) is one box with its number of pages, as every menu made in pages (§446: that knew
  the app's own chapter menus and those named `-2`, `-3`…). Titles made of clips and slideshows have their
  picture.
* The chart scrolls on by itself where a drag is held at its edge, in the panel that really scrolls (the
  Monitor's), and stays where it was after an edit.
* A right-click opens a menu on everything in it: what the Project panel has for a title, menu or playlist;
  *Open where it is set* and *Take the link away* (or *Back to automatic*) on a button and on a line; the
  chart's own two settings on an empty place. The boxes for stop, the last menu and play all say what they are
  when pressed: they looked like the others and did nothing.
* The app's own chapter menu took no link and said nothing. Its buttons follow the chapters; the drag offers
  what can be chosen: where its BACK goes, its settings, and to make an ordinary menu of it.
* A title dropped on a playlist's box is what follows the playlist (§98), and now that is said, with the way
  to put it in the list instead.

**Playlists** take a title or a chapter dropped on them, before the item it is dropped on, on the page and on
the row in the Project panel; a menu is refused by a sentence. Ninety-nine items at most, as the schema has it.
The rows have a right-click menu.

**The preview**

* A slideshow that was not rendered yet stood still on an error, and its thumbnail was black on the menu, in
  the exact preview and in the preview's menus. `slide_at` (both engines) gives the picture seen at a time as
  long as there is no rendered file; a build renders first, so a disc is what it was. The preview makes the
  slideshow the first time it plays, as its own page does, with its progress and Cancel.
* A Blu-ray's pop-up menu hid the film behind a whole menu. The engines draw such a menu over nothing too
  (`popup` in the answer of `sim_menu`), and the page puts its buttons, or all but its background (§248), over
  the picture that plays. The film stands still behind it here, and the line below says that on the disc it
  goes on. A menu the preview begins with is no pop-up: there is no film.
* The slider and the time of a title go with its video, but while the slider is held. They stood at 0.
* The keys are the remote's wherever in the preview was pressed last. An arrow after a press on the remote on
  the screen went to the Project panel, which opened another item and closed the preview.
* A title with a start and an end of its own was played whole, with the file's times. It plays from the one to
  the other, in the disc's times. A slideshow fitted to its music has the chapters it will have.

**For all, and for one**

* The words of a chapter menu have a colour, for all pages or one (`text_color`, which the project had and the
  page did not show).
* Several objects of a menu are set at once in all that one has: outline, shadow, bold, italic, underline,
  strikethrough, spacing and kerning for those with words, *Highlight* and *Run on selection* for the
  buttons. A box half ticked is one that some of them have.
* A colour chosen just after its box was ticked was seen at 40 %, the opacity of a colour nobody had chosen
  (§484 repaired the other order). It is seen whole; 40 % set by hand stays.
* A chapter without a name is called *Chapter 2* on the menu. The box its name is typed in says so, and leads
  to the setting that takes the names of all away. One chapter alone without words is a setting neither the format
  nor the two engines have; left for later.

One report was no fault: the pictures of the app's own chapter menu do not move one by one. The line above it,
the pointer and both panels beside it say so, with *Convert to ordinary menus…* there.

`tests/test_links_513.py` (the page with the mouse and the keys, and the engine's answers), and both engines
compared in `tests/rust_gui_parity.py`: the thumbnail and the preview of a slideshow that is not rendered,
fitted, or without its music, and a pop-up menu.

## 514. Checks, builds and burns, as people tried them

People used 1.6 with a real mouse and with things that go wrong: a recording that cannot be read, a folder that only
reads, a full disk, a writer without a blank. What they were told was often English, or led nowhere.

**What is found is said in the page's language, by the names a person gave, and leads to its place.** A refusal without a
code has its own sentence in both languages. Titles, menus, buttons and settings are named as the page shows them, never
as the project file calls them. A line of the check, of a build's end and of the status bar opens what it is about, and the
status bar keeps what the last check or build found until something changes.

**What decides comes first.** A picture so thin that it breaks into blocks was the last of ten warnings, below the dialog's
edge. It stands first, with the button that splits the show into two discs. A web version and MP4s are not checked as a disc:
no size of a disc, no share of it, no menus an MP4 does not have.

**Every file is looked at before anything is said.** The first one that could not be read ended the check. All of them are
named now, each at its place, where another file can be chosen; a subtitle file that is none is a problem of its track.

**A folder that cannot be written is said to be that.** The Rust engine asks the system (`access`), as Python does: a disk that
only reads has the bits of one that writes. A full disk names the folder a person knows, not oncemore's hidden one. The card of
a failed build shows a program's own lines only when the cause is not known.

**The image burned is the one shown as chosen.** Nothing is chosen from the moment another folder or file is asked for, and only
the answer to what was asked for last counts. An image dropped on the window is no file of the project: it is burned, or its titles
are imported (§497's two dialogs).

**A burn goes on behind its closed dialog, and is seen.** The status bar says how far it is, then how it ended until that has been
looked at. A build whose image could not be written says that it was burned once it was. An image that no disc holds is refused
before it is tried (§496): a try takes time and changes nothing.

**The queue says what went wrong and leads on**: the problems of a failed build, a way to each when it is the project open, else a
button that opens the other one; and once more, as it was asked for.

In 2.0 a sentence that told a person to untick "Don't encode again" names the choice of three that took its place (§502), and what
that choice says of a title is said for the disc that Build makes, not for the project's own format.

## 515. Dialogs, the keyboard, the light look and small windows, as people tried them

People used 1.6 with a real mouse and keyboard and wrote down what went wrong. This is the part of the dialogs, the
menu bar, the preferences, the light look, small windows and the keyboard: 34 things, each seen again before it was
repaired. Some were gone with the look of 2.0 (§495); those of titles, menus and links are in §511 to §513.

**A list is never swapped under a double-click.** A click on a folder steps into it, and the second click fell on what lay
there then: two folders deep, or into the `media` folder of the project somebody wanted to open, which closed the one they
had. A row that is a project is chosen by a click, as a recording or a disc image is, and opened by two, by OK or by Enter. In
every list of folders the second click counts only for the row the first was on. A pause before the first click counts
would have kept the double-click too, and made every click slow.

**Enter does what the main button does, and a dialog begins in its first field.** The focus was on ✕, so Enter at once closed
what had just been opened, and Enter after a name did nothing. Enter keeps a meaning of its own in a text of several lines, in a
path (it shows the folder) and while an input method makes a word; and it never starts a burn, which cannot be taken back.
Where OK waits for a search, Enter begins the search. In a list ↑ ↓ Home End go through the rows, and the list keeps the
focus when it is filled anew. A dialog without a main button begins on ✕ as before.

**What is drawn again and again keeps the focus.** While something is built, burned or in the queue, that part of the page is
drawn anew every moment, and the focus went with it: Tab came no further than the first button, and with the keyboard nothing
could be paused or cancelled. What had the focus has it again, found by its name.

**What is typed in the preferences counts when the field is left**, not by a button beside it alone, and what cannot be used is
said under the field. A number that cannot be is put back; a path stays, to be corrected. So it is with an encoding preset
without a name and a quick disc with chapters every 0 minutes, whose buttons had done nothing, and said nothing.

**Files for computers are ticked in a list**, in any folder (`/api/dirs?files=any`, both engines). The dialog asked for
lines typed by hand, took any, and closed; the project then had a fault nobody had been told of. A name that is not there
stops OK with one sentence. It asks the check every save has, so it refuses what a build would. In the disc's
settings such a line is kept and said under the field: a file may lie on a disk that is not plugged in just now.

**Undo stays where one is.** With the copy gone, what it was made from is shown, or what stands nearest, not the disc's
settings. The preview closes to what was open before it, also when nothing was chosen since the start.

**What looks like a window is one.** The preview is moved by its title, sized at its corner, and closed by Esc when no dialog
or menu is open over it. Its title never leaves the page.

**A grey command says what it waits for.** A chapter menu the app makes is open, so "open a menu first" was wrong: it says that
it is made automatically and what to press. A shadow on a picture waits for words, not for fewer things chosen. A
submenu says what its first command waits for, in the Mac's own menu bar too. A playlist could be copied and pasted, and
so it is duplicated and cut too.
On such a chapter menu **View** did not open at all: the tick of one of its commands asked for a page that is not there.

**The objects of a menu are chosen in Layers with the keyboard**, by the rules of the project's list (§212), and have there the
right-click menu they have on the stage. The menu of a title, a menu and a playlist has *Rename…*. The flowchart and a
playlist's items have theirs in §513; a clip, a slide and the Monitor's picture have none of ours yet.

**Brightness and Classic count in the light look.** Its colours were fixed and stood after both. Its greys follow the slider
through `--ui-l`: down as far as the dark ones, up by a third, for they are near white. Classic in Light has the greys it had in 1.6
and the amber timecode, dark enough for a light ground; its other words are a little darker than they were, for they
could not be read on the bar at the bottom. Greying the two settings would have been less work, and *Auto* is what a new Mac has.
At the ends of the slider the contrast is not promised, in Light as in Dark.

**Words on a black plate are white in every look.** The plate is black because a picture is behind it; the words took the
text colour, which is dark in Light.

**In a small window** the rows of a playlist wrap, a menu longer than the window scrolls, the tabs in the middle shorten the names
the person gave and keep the others whole, and a menu that fits its panel is fitted again when the panel's border was moved.
On the start screen the menu bar lies above it and the keys of the commands that need no project work.

*Left as it was.* In Classic, dark, the names of the tabs behind have 3.6:1, as in 1.6.

`tests/test_early_dialogs_515.py`; `tests/test_gui.py` asks the contrasts of Classic in Light too.

## 516. Everything that leads to something is in one list, and no edit leaves a link to what is gone

People tried the whole app and wrote down what could not be set for one thing alone, and what was lost on the way. Half of it was
links: a menu cut and pasted to move it down the list came back with every way to it on *stop*; a deleted button that another
button's arrow key, or its menu's *first chosen*, still pointed at, or one moved to another page, left a project no disc
could be made from; the question before a title goes did not name the playlist it was an item of.

**One list** (`everyLink`): each place of the project that leads to something, with where it leads, what the person knows it by, and
how another target is written there. Each edit used to have a list of its own, and each of those had forgotten something. A new
kind of link is added there, and in `renameRefs`.

* **After every edit** (`commit` → `mendLinks`) a link that did lead somewhere, or is new, and now leads to nothing goes to
  what is left of its target: a button's menu, a chapter's title. Else it stops, or is taken out. It is named beside *Undo*. A
  link that led nowhere before the edit is the person's own and is left alone, as are the words of a script.
* **The questions** of Delete, Cut and *stop making this chapter menu* come from the same list, worked out on a copy: what goes back to
  *automatic* is named too, and the playlists that lose an item.
* **Cut and paste.** Cut keeps the project as it was before and after; Paste in the same project puts back what the cut changed, wherever it
  still is as the cut left it, so a link changed in between stays changed. The tick of the chapter menu does the same: set again, it has its settings
  and what led to it. Both are kept while the project is open, not in its file.
* **A copy of a title** has its chapter menu, under its own id.

**A button that is hidden** (the eye in Layers, §45) is not on the disc. A link to it was an error, so hiding a button a title went
to at its end stopped the build. The link opens the button's menu, in both engines (`shown_links`), with a warning, and
the page says so at once. It stays written as it is: shown again, the button is led to again. Changing the link
would have lost it.

`tests/test_each_516.py`.

## 517. Nothing takes the place of a person's work, and a bad file is said for what it is

People used 1.6 from the command line, as an agent and with bad files, and wrote down what went wrong: 35 things, each seen
again before it was repaired. Both engines were repaired, but for what only 2.0 has.

**A project file is changed by one at a time.** Two chapter imports at the same moment both said "Written", and one was lost;
a chapter search of minutes put the project back as it was when the search began. Every command that changes a project now
reads, changes and writes it while the others wait (a lock beside it), whole or not at all, with the version it replaces kept
in `.oncemore-backup/`; a search puts what it found into the project as it is by then. A project file that is a link stays
one: what it leads to is written. In the app too.

**No output takes the place of a file the project uses.** `-o` with the name of a source, of the menu's picture or of the
project wiped that file without a word. Every output is looked at before anything is made (`writes.output`): one of the
project's own files or a folder that has one in it, a folder where a file is written, a file where a folder is, a card with
recordings of a camera, a web version's folder with other files in it. In 2.0 the image of a finished disc and the report of
a try are not written over a part of that disc either. A name list that is filled in is not made empty by `--template`.

**An image copied by half is refused.** It was read, and burned, as a disc whose last title is shorter. The image says how long
it is (its ISO 9660 volume, else its UDF partition), and its films say where they end. A drive reads a disc a few sectors
short at its end, so that much may be missing where an image is burned. A file that is no disc image uses up no blank disc.
A damaged IFO is read from the copy every disc has of it (`.BUP`). What an import wrote before it failed is taken away.

**A text nested without end is a bad file, not the end of the app.** Each level of a list in a list is a call of its own, and
a chapter file or a request with a thousand of them ended the program with all that was open. At most 200 are read; a
project has about ten.

**An error of the disk is said by what it means**: the folder that does not exist, a folder given for a file, a name that is
too long, a link that leads back to itself, a disk that gives errors. Its advice ends in "try again", since what failed need
not be a build. In a queue it ends that project alone, and the next ones are built.

**What was refused though it was good**: a project file with the mark some editors begin a file with (a byte order mark); a
folder with `%d` in its name, which ffmpeg takes for a row of numbered pictures (it is told not to, only for such a name);
chapter names with a heart in them, whose menus use a wider font than the one their labels were measured with, so the
buttons ran into each other; a project divided over two discs when a button is only a picture (it gets the name of what it
opened as its label, since nothing would show it on the other disc).

**What passed without a word is said**: a subtitle that ends before it starts, a key that does nothing in `simulate`, `clean`
without a cache, a row of a batch whose name is too long (it was called a name with bad characters). The command to type next
is written so that it works for a folder with a space in its name.

## 518. Builds and burns are asked of the Rust engine from outside

The tests of 1.x for burning and for builds that break replace parts of the Python package, so on the Rust engine they are skipped.
2.0 is the Rust engine. `tests/standins.py` puts programs of the test's own first on PATH (hdiutil on a Mac, growisofs on Linux, and
an ffmpeg that fails or waits in the middle): they note how they were called, and say and do what the test lets them. The command
line, the app's jobs and the dialogs are then asked as people have them: a build that fails, is stopped or was cut off, two builds of
one image, the cache's limit, several copies, two writers, a burn for later.

Found by it: MP4 files that failed left a hidden folder of half titles, and half of a file from their last step. What a writer said on
its standard error was not heard, so a burn's log held only the command and the advice was always the same.

## 519. The buttons of a Blu-ray menu come again at each repeat

(1.6.34. The numbers between are kept for 2.0.)

* A menu of a Blu-ray that repeats from its loop point, or after its fade-in,
  lost its buttons at the first repeat: nothing was lit, and the arrows and
  Enter did nothing. Found by pressing the keys of discs made here in
  libbluray for longer than one round of the menu.
* The cause: a repeat reads the clip from the key frame of the loop point on.
  The buttons lay in the clip once, at its start or just before that key
  frame, so a repeat never read them.
* They lie half a picture behind the key frame now: once more, as an
  acquisition point that keeps the button that is lit, in a menu that shows
  them from the start; there alone where they appear at the loop point.
* `tests/test_bluray_remote.py` plays a disc of each engine in libbluray and
  presses the keys after repeats. A DVD has its buttons in every navigation
  pack, and never lost them.
* **This update encodes nothing again.** The text of the encoding code is part
  of every key of the cache, so a release made everything anew: hours for a
  long show. This one changed only how a Blu-ray menu is made, and that is
  never kept, so its text counts as 1.6.33's (`SAME_ENCODES` in `build.py`).
  Tried: a disc built with 1.6.33 and then with this release from the same
  cache: no title is encoded, and the disc is byte for byte the one made
  without a cache. The entry is for this release alone; the next change of
  that code takes it away.

## 530. CI's parts take as long as each other

A pull request of 1.6 took 27 minutes, and the first of 2.0 more than an hour. The tests were cut into two
halves by their number: one had a file of 17 minutes in it, and everything waited for that. The page's tests in
WebKit (§506) all ran on one of the five Macs, the others long done.

* **Dealt out by the time they take** (`tools/test_part.py`: `TIMES`, `dealt`). The longest goes first, each to
  the part that has least. A file of more than two minutes is run in pieces, on several machines if need be; a
  class that makes something once for all its tests stays whole. The seconds are those of one CI run and need
  not be exact.
* **More machines.** GitHub runs 20 jobs of a public repository at a time, five of them on a Mac. A pull request
  starts 15 and 5: five for the suite, two for the comparison of the two engines, five for the app's tests on
  the Rust engine, three for the late answers (§460).
* **The five Macs share all that runs on a Mac** (`--on-mac`): what needs no page (§490), the comparison, what
  2.0 added, and the page in WebKit. The job that makes the app gets as much less as the app takes (`APP`).
* **What Homebrew pours is kept** (`macos/ci_tools.sh`): 68 packages, three minutes in every Mac job. The files
  are packed under the name of the runner's image and the week, and unpacked in seconds; a new image or a new
  week has them poured anew, so a new ffmpeg is still met.
* **Built faster, not as it ships**: `CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16` in the jobs that only test. The app
  is built as `rust/Cargo.toml` says, in the job that starts it.
* **Not twice**: the job with late answers ran the changed files at normal speed too, which other jobs do.
* **The app on the Python engine** is made at night and by hand. It is not what is released (§491).
* A pull request that changes the app's own files has the Intel app made too (release.yml): a sixth Mac job of
  five minutes, which waits for a place or makes one wait.

`tests/test_ci_needs.py` runs the parts' lists through and compares: every test once, on Linux and on the Macs.

## 531. An update keeps every encoded video

Every version made all of a person's videos again, hours for a long disc: the
names of what the cache keeps had the text of the encoding modules in them, so
a comment was enough.

* The names have a number instead, `RECIPE` in `rust/src/prodenv.rs`. It is
  raised by hand when the same project gives other bytes.
* `python tools/recipe.py --engine <oncemore-core>` makes ten reference titles
  and compares what the cache keeps of them with `tests/golden/recipe.json`.
  The same: it notes the modules' text there. Not the same: it says so, and the
  number is raised. `tests/test_same_encodes_531.py` fails while a module was
  changed and nobody looked.
* What 1.6.33, 1.6.34 and 1.6.35 encoded is used as it is: their titles are the
  same bytes as those of 2.0 (compared for both formats, with sound as AC-3 and
  LPCM, clips and subtitles). Not used again: a source that names no colours
  (2.0 reads HD as BT.709 then) and, on a Blu-ray, a title with a pop-up menu
  (§533).

## 532. The line under a button's words is the same in the app and on the disc

(1.6.35. The numbers between are kept for 2.0.)

* A person ticked **Underline** for the words under a thumbnail. In the app the
  line ran against the letters, and their black outline covered half of it; it
  looked nothing like the line of the buttons beside it.
* **The app.** The stage left that line to the browser, which puts it where the
  font says. The disc draws it 8 % of the size below the letters, a fifteenth of
  the size thick. The stage does the same now, for texts and buttons. At the
  size of a usual button that is the line of the highlight, to the pixel.
  The browser also gave the line the letters' outline, which filled the room
  above it; a disc's lines have none. A copy of the words behind them carries
  the outline and the shadow now (`.words.lined` in app.css): a line does not
  reach a child that is out of the flow.
* **A Blu-ray.** The menu is laid out for a DVD and drawn 2.25 times as large;
  the letters and the outlines grew, but the lines and frames of the highlight
  did not (`highlight_width`, and the room between letters and line). On a
  Blu-ray they were 3 pixels thick, 3 below the letters, where the app showed
  7 and 7. They grow with the frame now, frames round pictures too. Found by
  measuring what libbluray draws for a disc made with 1.6.34.
* The room round a button's area does not grow, so no button that was apart from
  the next comes to overlap it.
* A DVD does not change. A title is not encoded again: only a Blu-ray's menus
  changed, which are never kept (`SAME_ENCODES`, §519).
* `tests/test_own_line_532.py` compares the stage with what the disc's drawing
  asks ffmpeg for, and a menu on the Blu-ray's frame with the same one on the
  DVD's.
* The outline of a stage's words (`--edge`) has its first value in the style
  too: the variables of the style are all defined there (`tests/test_gui.py`,
  `test_variables_defined`). 1.6.35 went out without it; it looks the same.

## 533. A Blu-ray's menus answer as a person expects

Found by pressing the buttons of built discs with libbluray
(`tests/test_2_bluray_keys.py`).

* The pop-up menu did not come when the film was started at a chapter: its
  buttons were in the stream at the start only. They are there once more at
  every chapter, half a picture behind its key frame (as a menu's loop, §519).
* In a menu with music or a moving background the lit button went back to the
  first at each repeat. The buttons take the lit one from the player now, and
  the menu is told which one it opens on: one of the links to it names its
  button in what bdmvkit gets.
* What a Blu-ray's button cannot do is said and no longer offered: to stop the
  disc, to go on with the film the Menu key left (but in a pop-up menu), and to
  choose subtitles alone, which the film sets again when it starts. "Come back
  to the button used last" is not shown for a Blu-ray, which opens a menu on
  its first button.
* On a DVD (`tests/test_2_dvd_keys.py`): a script of `if` and `else` after a
  title or a menu that has buttons is written, with a stop behind it, where the
  player comes to neither way; it was refused at the very end of the build. A
  menu that does not remember its button says that it opens on the first one;
  the player kept the number used in the menu before.

## 534. A burn is not given the encoding's time left

A person's build said "less than a minute left" over a full yellow bar for most
of an hour, and they took the burn for hung. The estimate is the encoding's
(§188): it had come to its end and stayed at nothing left, while hdiutil wrote
the disc and read it back, saying no percentage; and a bar that means "not
known" was drawn as one that is full.

* The estimate ends with the encoding (`Events.estimate`, `rust/src/gui/jobs.rs`):
  the first step after it, and the burn, begin without one. A burn that says how
  far it is, and the reading back, have their own.
* A bar of a step that says nothing is pale, with *in progress* beside it, not
  yellow with "…".
* Under a burn: how long one takes, that a Mac's drive reads the whole disc back
  after it, and that the disc and the cable stay where they are.
* The reading back is a step of its own, `burn_check` (`burn::At`): it begins
  when the writer says so after the writing or, where its words are in another
  language, when its count starts anew after the end.
* A Mac's burn is asked with `-puppetstrings`: hdiutil then writes `PERCENT:N`
  lines ("progress output that is easy for another program to parse", its
  manual; −1 where it does not know). macOS takes the option for a burn, which
  was seen on a CI Mac without a drive; what a drive then says was not seen, so
  the pale bar stays for a burn that gives no number.

## 535. A menu over the picture is called that where it is chosen

A person chose the disc's menu at a Blu-ray title's *Menu key opens*, as the
menu to go back to, and burned a disc whose menu lay over the playing video.
On a Blu-ray that choice is the title's pop-up menu (§403); the hint said so,
the choice itself read *Menu: …*, as on a DVD, where the key leaves the title.
On a Blu-ray the choices now read *Over the picture (pop-up menu): …*, and the
hint says what to choose to go back to the menu screen instead. What the disc
does is unchanged.

## 536. Comparing is greyed while a picture is cropped

*Compare with the original (while held)* did nothing while the crop frame was
open, and looked as if it would (found by the pressed views of §485, in WebKit
on a Mac). The whole picture is shown then: the button is greyed and says so.

## 537. ffmpeg 7.1, a request without end, and a workbook with a DOCTYPE

A review of 2.0.0 on Debian 13 found slideshows with a transition and the
preview of joined clips failing there. Debian 13 has ffmpeg 7.1; the app
brings 9.0.2 and is not affected (tried with the released app on a Mac).

* **After `setpts`, ffmpeg 7.1 knows no frame rate**, and its `xfade` refuses a
  picture without one ("current rate of 1/0 is invalid"). A slideshow's
  pictures are now cut with `trim` alone. A piece of a long show whose first
  picture is cut at its start gets its time back to 0 after the last
  transition, not before the first. An `fps` after the `setpts` works too, but
  rounds the times anew: a wipe's edge in a piece was then not where the whole
  show has it. The pictures are the same as before, byte for byte (48 shows
  compared), so nothing is encoded again.
* **The preview of joined clips says its frame rate** (`-r`). Without one,
  MPEG-4 was given a time base of a millionth and refused it.
* CI runs these tests on Debian 13 as well.
* **The Python server reads a request of 64 MB at most** (413), as the Rust
  server did already. A larger length ended in a `MemoryError`.
* **A workbook with a DOCTYPE is not read as a name list.** Excel writes none,
  and one can name entities that grow without end. Python read it; Rust
  refused it with a message for developers. Both now say that it cannot be
  read as an Excel workbook.
* `rust-version` said 1.82, but `encode.rs` needs 1.86 (built with it).

## 538. The same words said again stay their ten seconds

What a paste, a cut or a key says in the bar at the foot stays ten seconds.
Each time had a timer of its own, which looked whether its words still stood
there: the same words said again went when the first time's ten seconds were
over, at once if the second came nine seconds later. There is one timer now.
Found by a test that failed once on a busy Mac.

## 539. A try on a Mac is set up as CI's Mac job is

A fault that only CI's Mac shows is looked for on one, by a workflow written
for it. One was written with another ffmpeg than CI's, which draws no text:
its answer said nothing. `tools/mac_probe.py` writes the workflow now, with
the steps of CI's own job as they stand in `ci.yml`, its check for missing
tools among them, so a try that lacks one stops before it says anything.

## 540. A press that did nothing says what stood there

Once, on a Mac in WebKit, the button CHAPTERS did nothing when it was pressed
(§485's views), with the stage 30 pixels lower than it is at rest. It was not
met again in 100 presses of that button on two Macs with CI's tools, and the
report did not say why. The report now carries the button's box, what lay
under the press, what was chosen, and what stood above the stage with its
height; and the next one that failed was explained by them.

An element is found again by its place in the page and by what it is called.
The guides and the safe area had been switched off by an earlier press when a
menu was looked at, and were there when it was pressed: three elements more
stood before a button, and the press went beside a text. Those switches go
back with the rest too, and a test reads them out of `app.js`.

## 541. A copied picture has a time for every picture

With *Do not re-encode* on a DVD, an `.mpg` lost chapters or had them up to
two seconds away, and an `.m2v` could not be made into a disc at all. Nothing
was said, and a button to a lost chapter stopped the player.

A picture's time stands in the packet it begins in. Where several pictures
share a packet, only the first has one, and an elementary stream has none.
ffmpeg's DVD muxer starts no navigation pack at a key frame without a time,
and a chapter can stand only at a navigation pack. The copy asks ffmpeg for the
missing times now (`-fflags +genpts`): a recording with 17 key frames has 17
navigation packs, not 6, and its eight chapters are all there, each within
0.1 s of where it was asked for.

What the cache keeps of such a title is made again once (`copy` is 2 in its
key). Every other encoded video is used again as before, so `RECIPE` stays.

## 542. A slide's chapter stands where the slide is all there

A slide with a transition into it had its chapter at the transition's start:
chosen in the menu, whose picture shows that slide, it opened on the slide
before for about a third of a second and then dissolved. The chapter now
stands where the transition is over. Slides after a cut, slideshows advanced
by hand (which have no transitions) and chapters a person set stay where
they were. A slideshow with transitions is encoded again once, because its key
frames move.

## 543. A sound that ends says which one

A change to a title's sound while it plays ends the preview's sound and asks
for a new one, in two requests. Where the first came to the engine after the
second, it ended the new sound: the title went on silent, or stopped. The page
now names the sound it is done with, and the engine ends that one only. A
sound that was made after its player had gone is ended by its name too.

## 544. The tests on a Mac have every tool, and say what they measure

The first run of 2.0.1's tests on GitHub's Macs failed where the app was
right. Homebrew's ffmpeg has no `flite`: the speech is a Mac's own `say`
there. It has no genisoimage: cdrtools' `mkisofs` makes the images, whose
Japanese names it cannot write (every coding was tried), so the reader is
held to the names that are there; Linux holds it to the Japanese ones. The
distance of two lines is measured between lines of words, not the box round
them, and a port is taken out of an answer only where it stands as a number
of its own.

## 545. A line is as high as FreeType says

drawtext puts two lines of a face apart by FreeType's height of it. That is
the `hhea` table's, but the OS/2 table's sTypo values where the font asks for
them (USE_TYPO_METRICS, bit 7 of fsSelection) or `hhea` has none. Both engines
read `hhea` only, so that the lines of such a face stood elsewhere on the
stage than on the disc. An OS/2 table that is cut short counts as none: a
damaged font is a font with a default height, not an error.

## 546. A letter and its mark are one character

A USB stick (ExFAT, HFS+) gives the name "ダンス.mp4" as "タ", a mark and
"ンス". Such a name became a title's and a menu's words, and few fonts have the
mark by itself. Names are joined where they come in (the page, the server)
and where they are drawn (menus, overlays, subtitles, designs). Only a letter
and its marks are joined: NFC of the whole text would also turn a kanji of a
person's name (U+FA1B) into its other form.

## 547. The stage's lines are boxes of their own

WebKit makes a line of text a whole number of points high and Chromium does
not, so that the third line of a text stood a point away from where the disc
has it. Every line is a box of its own now, set where drawtext sets it, and an
outline is a second copy of the words behind them, drawn from the same place.

## 548. The guide's light burns from when it is seen

*What do you want to do?* lights the place it leads to for 2.4 seconds. They
were counted from the press; a busy Mac was still drawing the panel when the
light went out. They are counted from the second picture after it was lit.

## 549. The final check

A person who authors dance recitals said that the many small checks are most
of the work. What a program can decide, oncemore checks already (§496: every
button pressed, every chapter opened). *Final Check* is for what is left to
the eye and the ear, in the order of a disc: the words of each page of a
menu, the start of each chapter, the first five and last ten seconds of each
video, where each button leads, and the places that are black, silent or
still.

* One key says "right" and brings the next: a disc of a hundred things is
  looked at without the mouse. "To fix" takes a note. The number left is
  always in sight.
* What was said of a thing is kept with a sum of all it was made of (`on`),
  and it is asked again when that has changed. A chapter's place is asked
  again when it moves, not when its name changes; a menu's page when its words
  or its look change, not when a chapter is moved by a picture.
* It is kept in `oncemore.check.json` beside the project and not in it. It is
  no part of the disc, an older oncemore opens the project as before, and
  undoing an edit does not undo having looked. Save As takes it along.
* The picture shown as a chapter's first is the disc's: the first at or after
  its time (`project.frame_at`). A time the page writes is cut to the
  millisecond below, for the one above is the next picture's.
* A recording that a browser cannot play is made playable from two seconds
  before to three after (`/api/proxy` with `from` and `to`), a moment's work
  where a copy of three hours takes many minutes.
* Black is 1 second at the least, silence 2, stillness 3. Stillness is a
  difference of less than 0.0002 of the whole picture: a person in the
  distance of a dark stage, 40 points of 1920 wide, moves more than that, and
  they were "still" at 0.0015.
* Names are compared letter by letter. Wide and narrow letters are the same;
  an old form of a kanji is another letter, for it looks different.
* What is written there can be pressed (§469, §470): the name of the disc, a
  video or a menu, the words of a page, what happens at the end of a video and
  at the menu key, and a name of the pasted list. Each goes to the field where
  it is changed.
* The Build panel and the check read the marks once, together. They asked at
  the same time each, and on a slow computer the later answer took the place
  of the marks that had been set in between.
* The app's ffmpeg has to have `blackdetect` and `freezedetect`:
  `macos/build_app.sh` stops without them.

## 550. Damaged discs are judged too

A review named places where the judge of a disc could stop with an error on a
damaged one. They are reached with bytes that the readers before it refuse.
The tests of damaged discs now also judge every disc that can still be read,
by itself and against its project: thousands of each kind, none stopped.

## 551. A name as long as the disk takes

A file's name may have 255 letters on a Mac and 255 bytes elsewhere. oncemore
adds to names: `.part` while a file comes in, `.bak`, a temporary name while
it saves, `-2` beside another of the same name. With a name near the limit
that failed: the file was not imported, the subtitles were not saved. The disk
is asked whether it takes the longer name (its answer needs no knowledge of
which disk it is). Where it does not, a file of oncemore's own gets a short
name, the same one each time, and a person's file has its name cut before the
number and the ending.

## 552. A copy that is not finished leaves nothing behind

Save As looks whether the disk has room for what it copies, as an import and a
build do (§188). What still fails halfway is taken away again: a half-made
folder was "something in it already" when the person tried once more. All that
is in the folder was made by that copy, for it had to be empty or not there.

## 553. A part of a workbook is 256 MB at the most

An Excel workbook is a zip whose parts unpack into memory, and a few kilobytes
may unpack into gigabytes. A part that says that it is larger than 256 MB is
not read, and one that unpacks into more than it says is damaged. A sheet of
names has a few megabytes at the most.

## 554. The app stops listening to an engine that has ended

macOS calls the handler of a pipe that was closed again and again, with
nothing to read. Measured on a Mac: a million calls and a whole processor for
as long as the window stayed open after the engine had stopped. The handler
takes itself away at the end of the pipe.

## 555. Paste brings the newest copy

A copy goes to the system's clipboard too, so that another project's window
can paste it (§205). The browser takes a moment to write it and may refuse.
Paste in between brought what lay there before, a copy of another project.
Paste waits for the writing now, and where it was refused, what the clipboard
held at that time is passed over: this window's copy is the newer one.

## 556. An answer is for the project it was asked about

Which videos are encoded is asked a moment after a change. Where another
project was opened before the answer came, the answer was shown in that one
until the next. Every command was tried with the engine's answers held back
and the project left before they came (291 of them, from the disc, a video and
a menu): the one other fault was the new *Final Check*, repaired before it was
released.

## 557. The command is the Rust engine too

oncemore 2.0 had two engines: the Mac app ran on Rust, and `pip` installed the
Python package that 1.x was, which knows nothing of 2.0. Every repair was made
twice. From 2.1 on there is one:

* On a Mac the `oncemore` command is the app's engine under another name (a
  link). It finds the page, the fonts and the app's ffmpeg from where it
  really is, not from where it was called.
* For Linux each release has `oncemore-linux-<arch>.tar.gz`: the engine, the
  page and the fonts. It is built on the oldest Ubuntu that GitHub has, whose
  C library newer systems have too.
* The Python package stays in the repository as 1.6 was: some 200 test files
  read it and 58,000 cases compare the engine with it. It is not shipped, and
  gets no new feature and no repair. Tests and tools stay in Python; they are
  in nothing a person installs.

## 558. The sound of a cut video is moved clip by clip

*Sound delay* moved the joined sound of a title as a whole. A video whose
beginning was cut was silent for as long as the sound was delayed, although the
recording has the sound that belongs there, just before the cut. At a join, the
clip before went on under the next one's picture for as long.

Each clip's own sound is now read as much earlier (or later) as it is moved, so
every picture has the sound that belongs to it. Only what was never recorded is
silent. A delay longer than the title is no longer said to leave it without
sound when the recording has sound there. The app plays and draws it the same
way. Videos with both cuts and a delay have their sound encoded again once;
`RECIPE` stays.

## 559. A cut recording keeps its sound where its picture is

Some recordings have a sound that begins later than the picture, or a picture
that begins later than the sound. Used whole they were right. Cut or joined,
each clip's picture and sound were both counted from their own first piece, so
a sound that begins half a second late came half a second early.

A clip's time 0 is now its first picture, and its sound is placed from there:
silent until the recording's sound begins. The probe says where the two begin
(`starts`) when they are more than 20 ms from the beginning of the file. Only
videos cut from such recordings have their sound encoded again.

## 560. The home page is a disc to try, and an AI can read the manual

The home page was 1.x's: a list of functions beside pictures of the window.
Written anew for 2.x:

* **A television with a remote.** Whether a menu works is what a person wants to
  know of a disc, so the page has four discs whose menus are worked with the
  arrow keys, the mouse, a finger, or the remote beside them. Their pictures are
  what a player shows of a disc built from the app's own designs, and each key
  leads where it led there (`site/menus/<disc>-<language>/menu.json`).
  The titles play and come back to the button they were chosen with.
* **From the video to the burned disc**, in the order it is done, then what else
  there is, with a link to its part of the help.
* **The speed of 2.0** as two bars that run as long as it took
  (docs/measurements/speed.md).
* **Yellow** is what to press next, what is chosen, and Rust's bar (§495).

The two pages are one page in two languages: the same parts and the same script,
which a test compares. No script, font or picture comes from another server
(§495). The headings are set in two of the fonts the app brings for menus, cut
down to the letters the headings have; in Japanese the kana are set as wide as
they look, which the font has no table for.

`tools/site_pictures.py` makes the pictures of the window, the steps, the
printed sheets, the sharing pictures and the fonts again; the README shows the
same ones. The recital in them is made up. The picture at the top is one frame
of the renderer that made 2.0's film (branch `claude/film-2`).

**The manual for an AI.** Asked how something is done in oncemore, an AI knows
nothing, or guesses. The site has the manual once more for it: a page of
contents that says what each topic is about and which questions it answers, a
short page for each topic (some read only the beginning of a long one), the
whole manual as one text file for an AI that opens no links, and `llms.txt`.
Every page says which version it is for, and the contents ask for an answer from
what is written only. The home page has the text to copy into the AI; each
section of the help can be copied with where it is from. All of it is made from
the app's manual at each publication, so there is no second manual to keep.

**The version and the two files for the Mac** on the home page are those of the
latest release that is out, asked of GitHub when the site is put together. A
release starts that at its end. `python tools/site_help.py build <folder>` puts
the whole site together as it is published, and the tests look at that.

## §561 The oldest Python reads every file

`pyproject.toml` promises Python 3.11, CI's Ubuntu jobs run on it, and the
Macs and most machines have a newer one. 3.12 takes a backslash and the same
quotes inside the braces of an f-string, 3.11 refuses the whole file: one line
of `tools/site_help.py` passed every test on 3.13 and on a Mac, and the site's
tests could not be imported on 3.11. `rust/tools/codec_tables.py`, which no
test imports, had the same line for longer.

A test reads every Python file of the repository with the oldest Python that is
promised, the running one when it is that, or `python3.11` when the machine has
it. CI has it, so a file it cannot read is found whether a test imports it or
not.
