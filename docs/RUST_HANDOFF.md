# Rust port: handoff (step 10b)

Where the Rust port stands, for the session that continues it. DECISIONS
§396–§433 have the detail; README's "The Rust port" paragraph the summary.

## Ported (runs in Rust, checked byte for byte against Python)

Everything in steps 1–9c: the project model and checks, author, simulate,
graph, request, presets, chapter files, namelist, png4, fonts, psd,
splitdisc, report, scenes, avchd, iso, clips, slideshow, videots (the
VIDEO_TS writer on the vtskit crate), titlebuttons, linkfx, bdmenu,
convertmenu, printables, psdmenu, tools, settings, captions, encode, later,
contract, silencechapters, usertemplates, userstyles, discimage, discread,
batch, update, menu (MenuBuilder), bluray, burn, web, scaffold, testdisc,
projecttemplates, clipboard, buildqueue, the MCP server frame, and the build
flow (`rust/src/buildflow.rs`: inspect, the cache, build, build_iso,
transcode, encode_status; Blu-ray, AVCHD, split-disc).

Step 10a so far (branch `claude/rust-10`):

* `rust/src/regex.rs`: capturing groups, lazy repeats, `(?<!x)`,
  IGNORECASE, search/findall/sub/split.
* `rust/src/subtitles.rs`: the rest of `subtitles.py` (SRT, WebVTT, ASS,
  text and image scripts, cue_layout, unfit, the renderer, stream_xml,
  mux_streams through the vtskit crate). Not yet compared with Python.

## Not ported (answer "not ported")

From DECISIONS §430: app server 42 endpoints, command line 23 commands,
MCP 9 tools (build, iso, transcode, encode, preview and the rest listed
there). The build flow still answers every `buildflow::Env::call` from
recorded cases only; no production Env exists yet.

## Next steps, in order

1. `rust/src/prodenv.rs`: a production `buildflow::Env` whose `call`
   dispatches each name (see the list from
   `grep -o '"[a-z]*\.[a-z_]*"' rust/src/buildflow.rs`) to the Rust modules:
   tools.* to `tools::Tools` on a `ProcessHost`; encode.* to
   `encode::Encoder`; menu.* to one `menu::MenuBuilder` kept across calls
   (layouts kept in the Env for videots.write); subtitles.* to
   `subtitles::Renderer` and `mux_streams`; titlebuttons.mux, videots.write,
   linkfx.render, slideshow.ensure to their modules. `build.menu_checks`
   still needs porting (build.py `menu_checks`). `subtitles.unfit` needs the
   subtitle font: give the Env a hook for it.
2. `oncemore-core cli build` (DVD) on that Env, so it no longer exits 69.
3. A test that builds the test disc (`oncemore testdisc`) and the sample
   (`oncemore init`) with `python -m oncemore build` and
   `oncemore-core cli-as` and compares VIDEO_TS byte for byte; never
   skipped in CI (ffmpeg and cargo are installed there; see §424).
4. Timings (3 runs each) appended to `docs/measurements/`.
5. README, README.ja.md, DECISIONS §435.
6. Then: `iso`, Blu-ray, the GUI and MCP build endpoints.

## Status after step 10a (DECISIONS §435)

`oncemore-core cli build --format dvd` works and matches Python byte for byte
on the test disc and the sample project (`RustCommandLine.test_build_dvd`).
Still not ported: `slideshow.ensure`, `linkfx.render`, `bluray.*`,
`--request`/`--at`, and the GUI and MCP wiring of the build.

## Status after step 10b (DECISIONS §436)

`oncemore-core cli build` covers DVD, Blu-ray and AVCHD, slideshows and link
transitions; `oncemore-core cli iso` writes DVD and Blu-ray images. Checked
byte for byte by `RustCommandLine.test_build_dvd`, `test_build_bluray` and
`test_effects_and_iso`. On the Blu-ray test disc Rust took 26.6 s and Python
37.8 s (one run each, `--fast`).

Not ported: `--request`/`--at` on build and iso, `--format web`, and the GUI
and MCP build endpoints (command line 21, GUI 42, MCP 9 not-ported items).

Known differences, not bugs of the port: a Blu-ray with link transitions can
swap two transition clip numbers (the transition files are named by a key
of each side's own code); a slideshow's HD encode is not stable between two
Python builds.

Next: wire the build into the Rust app server and MCP server (build,
build_status, iso, transcode, encode), then `--request`/`--at` and web.
