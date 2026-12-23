# Rust port: handoff (step 11a)

Where the Rust port stands, for the session that continues it. DECISIONS
§396–§439 have the detail; README's "The Rust port" paragraph the summary.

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

## Not ported (answer "not ported")

Nothing: command line 0, app server 0, MCP 0 (DECISIONS §437). The lists
(`NOT_PORTED` in `rust/src/gui/api.rs`, `NOT_PORTED_TOOLS` in
`rust/src/mcp.rs`) are empty, and tests keep them so. A new endpoint or tool in
Python goes to the Rust side in the same change, or on its list.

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

## Status after step 10c (DECISIONS §437)

Where things are:

* `rust/src/work.rs`: `Cx`, the work with real programs that all three
  front ends share. `rust/src/prodenv.rs`: the build flow's production Env.
* `rust/src/clirun.rs` and `clirun/media.rs`: the commands;
  `run_for_mcp` runs one for the MCP server.
* `rust/src/gui/api.rs` (no programs), `gui/media.rs` (programs),
  `gui/run.rs` (jobs, queue, caches), `gui/jobs.rs` (one job's state).
* Programs run through `tools::ProcessHost` only. A program that Python
  starts with `subprocess.run` has `Spawn::alone` set: Stop leaves it.

Tests: `RustGuiMedia` and `RustGuiParity` (tests/rust_gui_parity.py),
`RustMcpParity` (tests/rust_mcp_parity.py), `RustCommandLine`
(tests/test_rust_parity.py). Run one with
`python -m unittest -k RustGuiMedia tests.test_rust_parity`.

Next steps:

1. The Mac app on the Rust engine (`ONCEMORE_ENGINE=rust`, §418), used by
   hand on a Mac: builds, Stop, a real burn, VideoToolbox, the updater.
   None of these is covered here beyond stand-ins.
2. The browser tests (Playwright) against the Rust server: they only
   run against the Python one.
3. Known difference, in neither list: for a damaged glyph in a menu font,
   Python can stop with an uncaught FontError where Rust estimates the width.

## Status after step 11a (DECISIONS §439)

The free-space check runs in Rust everywhere Python has it: the build flow
(`Build::space_check`, through the Env's `free_space`), `post_upload` and the
MCP's `import_media` (`space::check_here`). `space::disk_usage` asks the
system. `ONCEMORE_TEST_FREE_SPACE=<bytes>` makes the disk look that full, for
the tests (`full_disk` in tests/rust_gui_parity.py does the same to Python).

## 2.0: `rust/src/tried/` has no Python twin

The disc is tried before it is burned (DECISIONS §496) in the Rust engine alone: `oncemore try` and its options answer
`needs_2_0` in Python, and `ONCEMORE_AS_1_6=1` leaves the step out. Nothing there is compared with Python; it is held against
libdvdnav, libbluray and discs with planted faults (`tests/test_2_check*.py`).
