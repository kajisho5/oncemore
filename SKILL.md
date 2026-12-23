---
name: oncemore
description: Author DVD-Video and Blu-ray discs with real menus, chapters, playlists and subtitles from finished video files, with oncemore (a Mac app over a scriptable CLI and an MCP server) - make a project, check it, render a menu to PNG, press remote keys in a simulator, then build a VIDEO_TS or BDMV folder, a playable .iso image or a version that plays in a browser, and burn the image to a blank DVD or BD only when asked. Use when the user wants a DVD or Blu-ray made, a disc menu or chapter menu, a disc image (ISO), a disc for testing a set-top player, or chapter suggestions from a video's scene changes. Local and offline, Python 3.11+ and ffmpeg with drawtext (check with oncemore doctor). Not for editing, grading or mixing the videos, and never copy protection.
---

# oncemore

oncemore turns video files into a DVD-Video or Blu-ray disc with menus. A
**project** is a folder holding `project.oncemore.json` (the only input; schema
in `oncemore/project.schema.json`) and the media it uses, usually in `media/`.
Two ways in, the same engine behind both:

* the **CLI**: `oncemore <command> ... --json` (`python -m oncemore` from a
  checkout). Install: `pip install git+https://github.com/kajisho5/oncemore`
  (it is not on PyPI).
* the **MCP server**: `oncemore mcp`, registered once with
  `claude mcp add --scope user oncemore -- oncemore mcp`. Prefer it when it is
  connected: its tools read and write the project JSON for you and refuse an
  invalid project before writing it.

Run `oncemore doctor --json` first. `ready: false` (exit 3) means ffmpeg,
ffprobe or ffmpeg's `drawtext` filter is missing; tell the user and quote
the install hint from the output.

## CLI commands

`<project>` is a `project.oncemore.json` file or the folder holding it.

| Task | Command |
|---|---|
| Check the tools | `oncemore doctor --json` |
| Sample project (two titles, a menu, a chapter menu; media made with ffmpeg) | `oncemore init <dir> [--standard NTSC\|PAL] [--aspect 16:9\|4:3] [--force] --json` |
| Player test disc, with `TEST-CHECKLIST.md` | `oncemore testdisc <dir> [--format dvd\|bluray] [--standard NTSC\|PAL] [--aspect 16:9\|4:3] [--force] --json` |
| Check project, media and size plan | `oncemore validate <project> [--no-media] [--format dvd\|bluray\|web] --json` |
| Look at a menu | `oncemore preview-menu <project> --menu main -o main.png [--button ID] [--state highlight\|select\|normal] [--outline] --json` |
| Press the remote (no encoding) | `oncemore simulate <project> --keys down,enter,menu [--simple-layout] --json` |
| Menu from a layered Photoshop file | `oncemore import-psd <project> design.psd --menu main [--first-play] --json` |
| Menus from one of twelve designs, with pictures taken from the titles' videos (2.0); look at the result with `preview-menu` and choose another design when the words cross a face | `oncemore design make <project> [--design ID \| --occasion recital\|wedding\|travel\|birthday\|graduation\|film\|sport\|seasons\|company] [--heading TEXT] [--sub TEXT] --json`; `oncemore design change <project> --design ID --json` keeps the words, buttons and links; `oncemore design list --json` |
| A title's generated chapter menu as ordinary menus, one a page, to edit element by element (same ids, look and links; they no longer follow the chapters) | `oncemore convert-chapter-menu <project> --title ID --json` |
| Chapter suggestions | `oncemore scenes video.mp4 [--sensitivity low\|medium\|high] [--min-gap SECONDS] --json` |
| Chapters at the pauses of a one-take stage recording, named from a list, with a menu of the names | `oncemore chapters <project> --names teams.xlsx [--silence 5] [--noise -40] --json` (shows them), then the same with `--write`; `--template teams.xlsx` writes the list to fill in; `--marker attack.wav [--match 0.6] [--marker-at start\|end]` cuts at each play of a recurring jingle instead of at silences, or `--marker-from 12:30 [--marker-length 8]` takes the jingle from the recording itself |
| Encode titles ahead of the build | `oncemore transcode <project> [--title ID] [--fast] [--status] --json` |
| Disc folder (VIDEO_TS, BDMV, or web; `avchd` for a memory card; `uhd`, a 4K Blu-ray, is an experiment of 2.0 that not every player reads) | `oncemore build <project> -o out/ [--format dvd\|bluray\|web\|avchd\|uhd] [--fast] [--keep-work] [--no-cache] --json` |
| Disc image | `oncemore iso <project> -o disc.iso [--format dvd\|bluray\|avchd\|uhd] [--iso-tool auto\|builtin\|hdiutil\|genisoimage\|mkisofs\|xorriso] [--build-dir DIR] [--fast] [--keep-work] [--no-cache] --json` |
| One verified DVD image per CSV row (`{{column}}` in the template's texts), with `manifest.json` | `oncemore batch <template> sessions.csv -o out/ [--fast] [--no-cache] --json` |
| Several projects built one after another, each into its own output folder (`disc.output_folder`, else `output/`) as the app's Build does | `oncemore queue <project> <project> ... [--kind iso\|folder] [--format dvd\|bluray\|avchd\|uhd\|web\|mp4] [--fast] [--no-cache] --json` |
| A disc from a typed build request (titles, named chapters, menu texts, subtitle tracks; `schema/build-request.schema.json`): check it and get its token | `oncemore request request.json --json` |
| Build that request once the user has confirmed what `request` showed | `oncemore iso --request request.json --confirm <token> -o disc.iso [--fast] --json` (or `build --request ... -o out/`) |
| Try a finished disc before it is burned (2.0) | `oncemore try disc.iso [--project DIR] [--every-picture] [--save report.html] --json` (exit 5: a fault was found) |
| A finished VIDEO_TS or BDMV folder as a disc image, unchanged (2.0; `burn` takes such a folder too) | `oncemore disc-image <folder> [-o disc.iso] [--label NAME] [--check] --json` |
| Burn the image (only on request) | `oncemore burn disc.iso [--device DEV ...] [--layer-break auto\|none\|SECTOR] [--copies N [--auto]] [--speed max\|1-16] [--test] [--at HH:MM] --json` |
| A case insert and a disc label as PDF, in `exports/` | `oncemore print-files <project> [--only jacket\|label] [--case dvd\|bluray] [--paper a4\|letter] [-o DIR] --json` |
| A disc's titles and chapters taken back as titles of a project (a DVD's; in 2.0 a Blu-ray's too, picture subtitles and, with `--menus`, the menus) | `oncemore import-disc <disc folder \| disc.iso> [<project>] [--title N] [--list] [--menus] --json` |
| A title's chapters and names from a chapter file (`HH:MM:SS.mmm name` lines, `CHAPTER01=` text, Matroska XML) | `oncemore import-chapters <project> chapters.txt [--title ID] [--format auto\|text\|ogm\|xml] --json` |
| A title's chapters written out as a chapter file | `oncemore export-chapters <project> [--title ID] [--format text\|ogm\|xml] [-o FILE] --json` |
| The titles as MP4 to share, with chapters | `oncemore export-mp4 <project> -o mp4/ [--joined] [--title ID] [--fast] --json` (`--joined`: `-o show.mp4`, the whole show in one file) |
| Delete the encode cache | `oncemore clean <project> --json` |
| What the encode cache holds, its limit | `oncemore cache <project> [--limit GB] --json` |
| The same disc again next year: keep a project's menus and settings without its recordings, start the next from it | `oncemore template save <project> <name> --json`, then `oncemore template new <id> <folder> --json` (its titles are empty slots: set each `source`, validation names the missing ones); `oncemore template list --json`; parts of one into a project: `oncemore template import <project> <id> --json` with `--menus` (default), `--disc`, `--titles` |
| A 4K Blu-ray (2.0, experimental: not every Ultra HD Blu-ray player reads one; say so) | `oncemore iso <project> --format uhd -o film.iso`; `disc.uhd` has the size (`BD25`, `BD50`, `BD100`) and the colours (`dynamic_range`) |
| A new project from a built-in preset (a recital, a wedding, a concert with LPCM sound on a Blu-ray or a DVD, home movies) | `oncemore new --list-presets --json`, then `oncemore new <folder> --preset <id> [--label NAME] [--standard PAL] [--aspect 4:3] --json` (its titles are empty slots: set each `source`) |
| A DVD too full for one disc as two projects beside it (`<folder>-disc1`, `-disc2`), cut between titles or at a chapter | `oncemore split-disc <project> [--into DIR] [--even-if-fits] [--next-text T] [--prev-text T] [--back-text T] --json` |
| What this skill declares | `oncemore contract --json` |

A title's own picture and what stands over it are keys of the title (README has them all), for example
`{"id": "t1", "source": "media/show.mp4", "rotate": 90, "adjust": {"brightness": 0.1, "crop": {"x": 0, "y": 0.125, "w": 1, "h": 0.75}},
"overlays": [{"text": "Summer", "x": 90, "y": 370, "size": 36, "start": 2, "end": 7, "fade_in": 0.5, "fade_out": 0.5}]}`:
places on a 720 x 480 (576) grid, times in the title's seconds. The title is encoded for them (not with `transcode: false`).

`oncemore gui [<dir>] [--port N] [--no-browser]` (the authoring app in a
browser) and `oncemore mcp [--root DIR]` (the MCP server) keep running until
stopped: start them only when the user asks for the app, or to register the
server.

## MCP tools

Every tool takes `folder`, an absolute path inside the server's roots
(`oncemore mcp --root DIR`, repeatable; default the home folder).

| Tool | What it does |
|---|---|
| `doctor` | which external tools are found |
| `project_format` | the project JSON Schema and the rules for writing one; read it before `write_project` / `edit_project` |
| `create_project` | an empty project, the sample (`sample: true`), the player test disc (`test_disc: dvd\|bluray`) or a built-in preset (`preset`, its titles empty slots); `overwrite: true` to replace one |
| `read_project` | the JSON, the media in the folder, and what is wrong with it |
| `write_project` | replace the JSON (checked first; the old one kept in `.oncemore-backup`) |
| `edit_project` | a JSON Merge Patch (RFC 7386); arrays are replaced whole |
| `import_media` | copy files into `media/`; returns the project paths to use |
| `validate` | as a build would check it; `media: false` checks only the JSON |
| `preview_menu` | a menu as a PNG image, one button highlighted |
| `simulate` | `keys` pressed in order; where the disc is after each |
| `chapters_from_names` | a stage recording's chapters at its pauses (or a jingle's plays), named from `names` or a `names_file`, with a menu of the names; shows them, writes with `write: true` |
| `import_psd` | a menu from a layered `.psd` in the project |
| `convert_chapter_menu` | a title's generated chapter menu as ordinary menus (`oncemore convert-chapter-menu`) |
| `project_templates` | the project templates (a project's menus, settings and title slots, saved without recordings), and the built-in `presets` |
| `import_from_template` | a template's menus (default), disc settings or title settings into the project; an id it has becomes `<id>-2` |
| `build` | starts a background build (`format: dvd\|bluray\|web`, in 2.0 also `avchd` and `uhd`, `output: iso\|folder`, `fast`) into `<folder>/output`; returns a `job` |
| `build_status` | that job's steps, progress, and finally `result` or `error` |

Typical flow: `create_project` (or `read_project`) -> `import_media` ->
`project_format` -> `write_project` with the first title and its menu in one
write -> `validate` -> `preview_menu` -> `simulate` -> `build`, then poll
`build_status` until `done`. Menus are laid out on a 720-wide grid (480 high
NTSC, 576 PAL); times are seconds or `"HH:MM:SS"`.

## Output and exit codes

With `--json` (before or after the command) stdout is JSON Lines: `step`,
`progress` (`fraction` 0-1; a burn's may add `detail`), `log`, then one final `result` (`ok: true`) or
`error` (`ok: false`, `message`, `hint`, and `issues` for an invalid
project). Read the last line. Exit codes: `0` ok, `1` error, `2` invalid
project (or bad arguments), `3` missing tools (also `doctor` not ready),
`4` an external tool failed, `130` interrupted.

`validate` puts navigation problems (titles or menus nothing leads to, menus
with no way out) in `navigation`, and size warnings in `warnings`; `iso`
returns `iso`, `iso_bytes` and, for a dual-layer DVD, `layer_break`; `batch`
returns `manifest` (the path of `manifest.json`) and `images` (each `name`,
`image`, `label`, `bytes`, `sha256` and what `verified` read back); `queue`
returns `builds` (each `project`, `ok`, and `output` or `error`) and `failed`,
and exits 1 when one failed (the ones after it are built all the same);
`request` returns the project it makes (`project`), the size plan,
`chapters` per title and the `confirm` token (plus `next`, the command that
builds it); `iso --request` adds `verified: {"chapters": [...]}` for a DVD.
Show the user what `request` returned and build only after they confirm; a
changed request or media file needs a new token (exit 2 otherwise).

## What needs macOS

* **Oncemore.app** (the double-click Mac app, Apple silicon or Intel, with
  its own ffmpeg) is macOS only. The CLI, the browser app and the MCP server
  run on macOS and Linux with Python 3.11+ and an installed ffmpeg; Windows
  is not supported.
* On macOS install ffmpeg as `brew install ffmpeg-full` (plain `ffmpeg` has
  no `drawtext`, so menus cannot be drawn); oncemore finds the keg-only build
  itself.
* `--iso-tool hdiutil` is macOS only (elsewhere it fails as a missing tool).
  The default (`auto` = the built-in writer, UDF + ISO 9660) needs nothing
  installed on any system.
* `burn` uses `hdiutil burn` on macOS and `growisofs` (dvd+rw-tools) on Linux;
  on Windows it is refused. hdiutil chooses a dual-layer disc's layer break
  itself.

## Safety

* **Burning writes a physical disc and closes it.** Run `burn` only when the
  user asked for a disc to be burned, with a blank disc in the writer; name
  the device when there is more than one. The MCP server has no burn tool.
* `build` replaces `VIDEO_TS` / `AUDIO_TS` (or `BDMV`) inside its output
  folder, `iso` writes its output file and `batch` writes `<name>.iso` and
  `manifest.json` into its output folder, and `queue` writes each project's
  image or folder into that project's output folder: point them at a folder or file
  that may be replaced. `init` / `testdisc` refuse an existing project
  unless `--force`; `create_project` unless `overwrite: true`.
* `clean` deletes only `<project>/.oncemore-cache`; the next build encodes
  everything again (minutes per title).
* Encoding takes minutes per title. Use `transcode`, or `--fast` for drafts
  (1 pass on a DVD), and give `transcode` the same `--fast` as the build.
* oncemore never uses the network (but for the app's Help > Check for Updates,
  when the person presses it, and the app's one check at start if the person
  turned it on; the CLI and MCP never connect) and adds no copy protection;
  projects are plain JSON.

## Errors: report them as they are

* Exit `2` / `issues`: name each issue; nothing was written or built. Fix
  the JSON (or the MCP call) and validate again.
* Exit `3`: quote the missing tools and the `hint`; do not try another way
  of encoding.
* Exit `4`: an external tool (usually ffmpeg) failed; its log is in
  `.work/logs/` (kept with `--keep-work`).
* A font without a character used in a menu stops the build rather than
  drawing empty boxes: choose another font (`ONCEMORE_FONT` or the
  project's font). Emoji are not supported.
* A built image is done only when the final `result` says so. Say "playable"
  only for a `builtin`, `hdiutil`, `genisoimage` or `mkisofs` image: an
  `xorriso` image is ISO 9660 only and most players do not open it.
* `build_status` with "no such build" means the MCP server restarted: start
  the build again.

## Not this skill's job

Cutting, trimming, colour, loudness and subtitle making
(ffmpeg-skill, the video production skills): oncemore makes the disc from the
videos it is given and does its own final encode to the DVD and Blu-ray
rules. Copy protection of any kind, and network access (but the app's own
Check for Updates, and one check at start if the person turned it on; the
command line and the MCP tools never connect), are never provided.
