//! oncemore's command line (oncemore/cli.py): the same arguments, help,
//! usage and errors (rust/src/argparse.rs), and the commands whose work is
//! already ported run as the Python runs them, with the same output, exit
//! status and files written. The other commands read their arguments in
//! full and then say that they are not ported yet (DECISIONS §417).
//!
//! `run` is the whole of `python -m oncemore ARGS`: the arguments, the
//! environment it reads ($COLUMNS, $HOME, $ONCEMORE_FONT) and the two
//! streams are given, so the parity driver runs it in process and the
//! binary (`oncemore-core cli ARGS`, later `oncemore ARGS`) on the real ones.

use crate::argparse::{float_type, int_type, Action, Ctx, Flavor, Io, Namespace, Parser, Stop, Type, TypeFail};
use crate::json::Json;
use crate::project::PROJECT_FILENAME;

/// The program's name, in the help and the errors.
pub const PROG: &str = "oncemore";

/// oncemore.__version__, read from the package it is ported from.
pub fn version() -> String {
    let text = include_str!("../../oncemore/__init__.py");
    for line in text.lines() {
        if let Some(rest) = line.strip_prefix("__version__ = \"") {
            return rest.trim_end_matches('"').to_string();
        }
    }
    "0".into()
}

fn is_digits(v: &str) -> bool {
    !v.is_empty() && v.chars().all(crate::unicode::digit)
}

/// cli._layer_break_arg
fn layer_break_arg(v: &str) -> Result<Json, TypeFail> {
    if v == "auto" || v == "none" {
        return Ok(Json::str(v));
    }
    if is_digits(v) {
        let n = crate::py::int_text(v).map_err(|_| TypeFail::Value)?;
        if n != "0" {
            return Ok(Json::str(v));
        }
    }
    Err(TypeFail::ArgumentType("a sector number, auto or none".into()))
}

/// cli._copies_arg
fn copies_arg(v: &str) -> Result<Json, TypeFail> {
    if is_digits(v) {
        let n = crate::py::int_text(v).map_err(|_| TypeFail::Value)?;
        if n != "0" {
            return Ok(Json::int_text(&n));
        }
    }
    Err(TypeFail::ArgumentType("a number of discs, 1 or more".into()))
}

fn common() -> Vec<Action> {
    vec![
        Action::arg(&["--json"]).store_true().suppress().help("machine-readable JSON Lines output on stdout"),
        Action::arg(&["-v", "--verbose"]).store_true().suppress(),
    ]
}

fn s(v: &str) -> Json {
    Json::str(v)
}

fn cmd(p: &mut Parser, name: &str) {
    p.set_default("func", Json::str(&format!("cmd_{}", name.replace('-', "_"))));
}

/// cli.make_parser()
pub fn make_parser() -> Parser {
    let mut p = Parser::new(PROG, common());
    p.description = Some("DVD and Blu-ray authoring: menus, chapters, ISO - once more.".into());
    p.add(Action::version("--version", &format!("oncemore {}", version())));
    p.add(Action::subparsers("command", "<command>"));
    let proj_help = format!("project file or directory containing {PROJECT_FILENAME}");
    let proj = || Action::arg(&["project"]).help(&proj_help);
    let force = |h: &str| Action::arg(&["--force"]).store_true().help(h);
    let standard = || Action::arg(&["--standard"]).choices(&["NTSC", "PAL"]).default(s("NTSC"));
    let aspect = || Action::arg(&["--aspect"]).choices(&["16:9", "4:3"]).default(s("16:9"));

    let x = p.add_parser("init", Some("create a sample project"), common());
    x.add(Action::arg(&["dir"]));
    x.add(standard());
    x.add(aspect());
    x.add(force("overwrite an existing project file"));
    cmd(x, "init");

    let presets: Vec<String> = match crate::presets::list_presets(None) {
        Json::Arr(items) => items.iter().filter_map(|x| x.get("id").map(Json::to_str)).collect(),
        _ => vec![],
    };
    let x = p.add_parser(
        "new",
        Some("create a project: empty, or from a built-in preset (its titles wait for their recordings)"),
        common(),
    );
    x.add(Action::arg(&["folder"]).optional().help("the new project's folder (created if missing)"));
    x.add(Action::arg(&["--preset"]).metavar("NAME").help(&format!(
        "a built-in preset: {} (--list-presets says what each holds)",
        presets.join(", ")
    )));
    x.add(Action::arg(&["--list-presets"]).store_true().help("list the built-in presets"));
    x.add(Action::arg(&["--label"]).help("the disc's name (default: the preset's, or MY_DISC)"));
    x.add(Action::arg(&["--standard"]).choices(&["NTSC", "PAL"]).help("TV standard (default: NTSC)"));
    x.add(Action::arg(&["--aspect"]).choices(&["16:9", "4:3"]).help("picture shape (default: 16:9)"));
    x.add(force("overwrite a project in the folder"));
    cmd(x, "new");

    let x = p.add_parser(
        "testdisc",
        Some("create a disc project for testing a set-top player, with a checklist"),
        common(),
    );
    x.add(Action::arg(&["dir"]));
    x.add(Action::arg(&["--format"]).choices(&["dvd", "bluray", "uhd"]).default(s("dvd")));
    x.add(standard());
    x.add(aspect());
    x.add(force("overwrite an existing project file"));
    cmd(x, "testdisc");

    let x = p.add_parser("validate", Some("check project, media and size"), common());
    x.add(proj());
    x.add(Action::arg(&["--no-media"]).store_true().help("only check the JSON (no file checks, no ffprobe)"));
    x.add(Action::arg(&["--format"]).choices(&["dvd", "bluray", "web", "avchd", "uhd"]).help(
        "check for a DVD, a Blu-ray, the web version, an AVCHD card or a 4K Blu-ray (uhd) (default: the project's disc.format)",
    ));
    cmd(x, "validate");

    let texts = [
        ("next", "Continued on Disc 2"),
        ("prev", "Continued from Disc 1"),
        ("back", "Back"),
    ];
    let t = |k: &str| crate::py::repr_str(texts.iter().find(|(n, _)| *n == k).unwrap().1);
    let x = p.add_parser(
        "split-disc",
        Some("a DVD too full for one disc as two projects beside it (<folder>-disc1, -disc2); the project is not changed"),
        common(),
    );
    x.add(proj());
    x.add(Action::arg(&["--into"]).metavar("DIR").help("where the two project folders go (default: beside the project's folder)"));
    x.add(Action::arg(&["--even-if-fits"]).store_true().help("split a project that fits on one disc too"));
    x.add(Action::arg(&["--next-text"]).metavar("TEXT").help(&format!("the first disc's notice (default: {})", t("next"))));
    x.add(Action::arg(&["--prev-text"]).metavar("TEXT").help(&format!("the second disc's notice (default: {})", t("prev"))));
    x.add(Action::arg(&["--back-text"]).metavar("TEXT").help(&format!("the notice's button (default: {})", t("back"))));
    cmd(x, "split-disc");

    let x = p.add_parser("import-psd", Some("make a menu from a layered Photoshop file"), common());
    x.add(proj());
    x.add(Action::arg(&["psd"]).help("the .psd / .psb file"));
    x.add(Action::arg(&["--menu"]).required().help("id of the menu to add or update"));
    x.add(Action::arg(&["--first-play"]).store_true().help("also make it the menu the disc starts with"));
    cmd(x, "import-psd");

    let x = p.add_parser(
        "convert-chapter-menu",
        Some("make a title's generated chapter menu ordinary menus, one a page, to edit element by element (they no longer follow the chapters)"),
        common(),
    );
    x.add(proj());
    x.add(Action::arg(&["--title"]).required().help("id of the title whose chapter menu it is"));
    cmd(x, "convert-chapter-menu");

    let x = p.add_parser("design", Some("make the disc's menus from a design, with pictures taken from its videos"), common());
    x.add(Action::arg(&["what"]).choices(&["list", "make", "change"]).help(
        "list the designs; make the menus of one; change menus that are there to one, with their words and buttons",
    ));
    x.add(proj().optional());
    x.add(Action::arg(&["--design"]).metavar("ID").help("the design (make: default the one that suits the pictures best; change: default the one it has, set again)"));
    x.add(Action::arg(&["--occasion"]).choices(&["recital", "wedding", "travel", "birthday", "graduation", "film", "sport", "seasons", "company"]).help(
        "what the disc is for: the best of the designs made for it",
    ));
    x.add(Action::arg(&["--heading"]).metavar("TEXT").help("the large words (default: the only title's name, else the disc's)"));
    x.add(Action::arg(&["--sub"]).metavar("TEXT").help("the small line under them (default: none)"));
    x.add(Action::arg(&["--lang"]).choices(&["en", "ja"]).help("the language of the buttons (default: that of the names)"));
    x.add(Action::arg(&["--menu"]).metavar("ID").help("change: the menu; those made with it change too (default: the first with a design)"));
    x.add(Action::arg(&["--only"]).store_true().help("change: this menu alone"));
    x.add(Action::arg(&["--no-chapters"]).store_true().help("make: no chapter pages"));
    cmd(x, "design");

    let x = p.add_parser("simulate", Some("press remote-control keys on the project (no encoding)"), common());
    x.add(proj());
    x.add(Action::arg(&["--keys"]).default(s("")).help(
        "comma-separated keys: up, down, left, right, enter, menu, title, next, prev, play, end, timeout, return, angle, select:<button>, a number, seek:<seconds> (into the title: its buttons answer then)",
    ));
    x.add(Action::arg(&["--simple-layout"]).store_true().help(
        "lay buttons out in a column instead of measuring the labels (no ffmpeg needed; arrow keys may differ from the disc)",
    ));
    cmd(x, "simulate");

    let build_opts = |x: &mut Parser| {
        x.add(Action::arg(&["--fast"]).store_true().help(
            "quicker encoding: 1 pass on a DVD (default 2), a faster preset on a Blu-ray or the web version",
        ));
        x.add(Action::arg(&["--keep-work"]).store_true().help("keep intermediate files (.work/) after success"));
        x.add(Action::arg(&["--no-cache"]).store_true().help(
            "encode everything again (default: reuse unchanged titles and menus from <project>/.oncemore-cache)",
        ));
        x.add(Action::arg(&["--at"]).metavar("HH:MM").help(
            "start at this time of day (24-hour; tomorrow when it has gone by), after checking the project now",
        ));
        x.add(Action::arg(&["--try"]).store_true().help("try the disc when it is made (`oncemore try`); ends with 5 when faults are found"));
        x.add(Action::arg(&["--no-try"]).store_true().help("do not try it (as when --try is not given)"));
    };
    let request_opts = |x: &mut Parser| {
        x.add(Action::arg(&["--request"]).help("build a confirmed build request (request.json) instead of a project"));
        x.add(Action::arg(&["--confirm"]).help("the token `oncemore request` gave for that request"));
    };

    let x = p.add_parser(
        "request",
        Some("check a build request (titles, chapters, menu texts, subtitles) and give the token that confirms it"),
        common(),
    );
    x.add(Action::arg(&["request"]).help("the request file (oncemore/build-request@1)"));
    cmd(x, "request");

    let x = p.add_parser("build", Some("author VIDEO_TS (or a Blu-ray BDMV) into a directory"), common());
    x.add(proj().optional());
    request_opts(x);
    x.add(Action::arg(&["-o", "--output"]).required().help("output directory"));
    x.add(Action::arg(&["--format"]).choices(&["dvd", "bluray", "web", "avchd", "uhd"]).help(
        "dvd = VIDEO_TS; bluray = BDMV in HD; web = a folder a browser plays as the disc (index.html, MP4 titles, the menus); avchd = the Blu-ray as PRIVATE/AVCHD/BDMV for an SD card or USB stick; uhd = a 4K Blu-ray's BDMV (experimental: not every player reads it). Default: the project's disc.format (dvd unless it says bluray)",
    ));
    build_opts(x);
    cmd(x, "build");

    let x = p.add_parser(
        "export-mp4",
        Some("the titles as MP4 to share, with their chapters: one file per title, or the whole show joined in one"),
        common(),
    );
    x.add(proj().optional());
    request_opts(x);
    x.add(Action::arg(&["-o", "--output"]).required().help("a folder (one <title id>.mp4 per title), or with --joined the .mp4 file"));
    x.add(Action::arg(&["--joined"]).store_true().help(
        if crate::contract::as_1_6() {
            "one MP4 of the titles one after another, a chapter at each of their chapters (the first named after the title)"
        } else {
            "one MP4 of the titles one after another, a chapter at each of their chapters (existing chapter names take priority, otherwise the first uses the title name)"
        },
    ));
    x.add(Action::arg(&["--title"]).append().metavar("ID").help("only this title (again for more, in that order; default: all)"));
    x.add(Action::arg(&["--fast"]).store_true().help("a faster x264 preset"));
    x.add(Action::arg(&["--keep-work"]).store_true().help("keep intermediate files after success"));
    cmd(x, "export-mp4");

    let x = p.add_parser("iso", Some("build and write an ISO image"), common());
    x.add(proj().optional());
    request_opts(x);
    x.add(Action::arg(&["-o", "--output"]).required().help("output .iso file"));
    x.add(
        Action::arg(&["--iso-tool"])
            .default(s("auto"))
            .choices(&["auto", "builtin", "hdiutil", "genisoimage", "mkisofs", "xorriso"])
            .help("auto = the built-in writer (UDF 1.02 + ISO 9660, nothing to install)"),
    );
    x.add(Action::arg(&["--build-dir"]).help("where to author VIDEO_TS or BDMV (default: next to the ISO)"));
    x.add(Action::arg(&["--format"]).choices(&["dvd", "bluray", "avchd", "uhd"]).help(
        "dvd, bluray: a Blu-ray image (UDF 2.50, built-in writer), avchd: AVCHD on a Blu-ray disc, in an image to burn, or uhd: a 4K Blu-ray image (experimental). Default: the project's disc.format",
    ));
    build_opts(x);
    cmd(x, "iso");

    let x = p.add_parser(
        "batch",
        Some("one verified DVD image per row of a CSV, from a template project, with a manifest"),
        common(),
    );
    x.add(Action::arg(&["template"]).help("the template project (file or directory); {{column}} in its texts takes each row's value"));
    x.add(Action::arg(&["sessions"]).help("CSV with a header row and a `name` column (each image is <name>.iso)"));
    x.add(Action::arg(&["-o", "--output"]).required().help("folder for the images and manifest.json"));
    x.add(Action::arg(&["--fast"]).store_true().help("1-pass encoding (default 2)"));
    x.add(Action::arg(&["--no-cache"]).store_true().help("encode everything again (default: reuse the template's cache)"));
    cmd(x, "batch");

    let x = p.add_parser(
        "queue",
        Some("build several projects one after another, each into its own output folder as the app's Build does"),
        common(),
    );
    x.add(Action::arg(&["projects"]).one_or_more().metavar("project").help(&proj_help));
    x.add(
        Action::arg(&["--kind"])
            .choices(&["iso", "folder"])
            .default(s("iso"))
            .help("iso = a disc image (default); folder = VIDEO_TS or BDMV"),
    );
    x.add(
        Action::arg(&["--format"])
            .choices(&["dvd", "bluray", "avchd", "uhd", "web", "mp4"])
            .help("the same for every project (default: each project's disc.format)"),
    );
    x.add(Action::arg(&["--fast"]).store_true().help("quicker encoding, as build --fast"));
    x.add(Action::arg(&["--no-cache"]).store_true().help("encode everything again"));
    cmd(x, "queue");

    // (2.0: the disc is tried)
    let x = p.add_parser("try", Some("try a disc: press its keys and read it to its end, and say what is wrong (nothing on it changes)"), common());
    x.add(Action::arg(&["path"]).help("a disc image, a folder with VIDEO_TS or BDMV, or a disc in the drive"));
    x.add(Action::arg(&["--project"]).metavar("PROJECT").help("the project it was made from: what comes is compared with what the project asks for"));
    x.add(Action::arg(&["--every-picture"]).store_true().help("open every picture too, not only the first, the last and each chapter's (slow)"));
    x.add(Action::arg(&["--save"]).metavar("FILE").help("write the report as one HTML file with its pictures inside"));
    cmd(x, "try");

    let x = p.add_parser("burn", Some("write a disc image to a blank DVD or BD"), common());
    x.add(Action::arg(&["iso"]).help("the .iso made by `oncemore iso`, or a finished disc's folder (VIDEO_TS or BDMV): its image is made first, beside it"));
    x.add(Action::arg(&["--device"]).append().help(
        "disc writer (macOS: as `hdiutil burn -list` names it; elsewhere e.g. /dev/sr0; default: the first one). Again for more writers: the image is burned on all of them at the same time",
    ));
    x.add(
        Action::arg(&["--layer-break"])
            .default(s("auto"))
            .ty(Type { name: "_layer_break_arg", call: layer_break_arg })
            .help("dual-layer disc: the sector where the second layer starts (as `oncemore iso` reports it), auto (the first chapter that can be one) or none"),
    );
    x.add(Action::arg(&["--speed"]).metavar("SPEED").help(
        "max, or a speed from 1 (times the disc's base speed, passed to the burner's own speed option). Default: the writer chooses. A lower speed is often more reliable on cheap blanks",
    ));
    x.add(
        Action::arg(&["--copies"])
            .ty(Type { name: "_copies_arg", call: copies_arg })
            .default(Json::Int(1))
            .metavar("N")
            .help("burn N discs of the image, one after another; between them it waits for you to put in a blank disc and press Return (needs a terminal)"),
    );
    x.add(Action::arg(&["--auto"]).store_true().help(
        "with --copies: start each copy by itself once a blank disc is in (it tries every few seconds, for up to 30 minutes), without Return",
    ));
    x.add(Action::arg(&["--test"]).store_true().help(
        "a test write: the whole burn with the laser off, nothing written (macOS, hdiutil -testburn; DVD-R blanks, most others refuse it)",
    ));
    x.add(Action::arg(&["--at"]).metavar("HH:MM").help(
        "start at this time of day (24-hour; tomorrow when it has gone by). Keep the Mac awake until then, e.g. caffeinate -i oncemore burn ...",
    ));
    x.add(Action::arg(&["--try"]).store_true().help("try the image first (it is, unless --no-try is given; an image already tried is not tried again)"));
    x.add(Action::arg(&["--no-try"]).store_true().help("burn without trying the image first"));
    x.add(Action::arg(&["--burn-anyway"]).store_true().help("burn even when faults are found (without it nothing is burned then, and it ends with 5)"));
    cmd(x, "burn");

    let x = p.add_parser(
        "disc-image",
        Some("an image (.iso) of a finished disc's folder (VIDEO_TS or BDMV), every file as it is"),
        common(),
    );
    x.add(Action::arg(&["disc"]).help("the folder with VIDEO_TS or BDMV in it, or one of these"));
    x.add(Action::arg(&["-o", "--output"]).metavar("FILE").help("the image (default: beside the folder, under its name)"));
    x.add(Action::arg(&["--label"]).metavar("NAME").help("the disc's name (default: the folder's)"));
    x.add(Action::arg(&["--check"]).store_true().help("only say whether all of the disc is there and which blank disc it fits"));
    cmd(x, "disc-image");

    let x = p.add_parser("clean", Some("delete the encode cache (<project>/.oncemore-cache)"), common());
    x.add(proj());
    cmd(x, "clean");

    let x = p.add_parser(
        "cache",
        Some("what the encode cache holds and its limit (50 GB per project unless set); --clear deletes it, --limit sets the limit"),
        common(),
    );
    x.add(proj().optional());
    x.add(Action::arg(&["--clear"]).store_true().help("delete the project's cache (as `clean`)"));
    x.add(Action::arg(&["--limit"]).metavar("GB").help("keep at most this many GB per project (0: no limit; default: 50)"));
    cmd(x, "cache");

    let x = p.add_parser("scenes", Some("find the scene changes (cuts) in a video: chapter suggestions"), common());
    x.add(Action::arg(&["video"]));
    x.add(
        Action::arg(&["--sensitivity"])
            .choices(&["high", "low", "medium"])
            .default(s("medium"))
            .help("how small a change counts as a cut (default medium)"),
    );
    x.add(Action::arg(&["--threshold"]).ty(float_type()).metavar("0.05-0.95").help(
        "instead of --sensitivity: the scene score a cut is over (lower finds smaller changes; high is 0.2, medium 0.35, low 0.5)",
    ));
    x.add(
        Action::arg(&["--min-gap"])
            .ty(float_type())
            .default(Json::Float(10.0))
            .metavar("SECONDS")
            .help("the least time between two cuts, 1 or more (default 10)"),
    );
    cmd(x, "scenes");

    let x = p.add_parser(
        "chapters",
        Some("chapters where a recording falls silent, named from a list (.xlsx or .csv), with a menu of the names"),
        common(),
    );
    x.add(proj().optional());
    x.add(Action::arg(&["--names"]).metavar("FILE").help(
        "the names in order: .xlsx or .csv, the column headed チーム名 (or Name), else the first column",
    ));
    x.add(Action::arg(&["--title"]).help("the title holding the recording (default the first)"));
    let fl = |name: &str, v: f64, meta: &str, h: &str| {
        Action::arg(&[name]).ty(float_type()).default(Json::Float(v)).metavar(meta).help(h)
    };
    x.add(fl("--silence", 5.0, "SECONDS", "how long a pause between two acts lasts at least (default 5)"));
    x.add(fl("--noise", -40.0, "DB", "quieter than this counts as silence (default -40 dB)"));
    x.add(fl("--preroll", 1.0, "SECONDS", "start each chapter this long before the sound comes back (default 1)"));
    x.add(Action::arg(&["--marker"]).metavar("SOUND").help(
        "instead of silences: a sound played before every act (the music of an attack video), as a file; each play starts an act",
    ));
    x.add(Action::arg(&["--marker-from"]).metavar("TIME").help(
        "instead of a file: the jingle as it plays in the recording, from this time (e.g. 12:30)",
    ));
    x.add(fl("--marker-length", 8.0, "SECONDS", "how much of the recording from --marker-from is the jingle (default 8)"));
    x.add(fl("--match", 0.6, "0-1", "how closely a play must match the marker (default 0.6)"));
    x.add(
        Action::arg(&["--marker-at"])
            .choices(&["start", "end"])
            .default(s("start"))
            .help("the act starts where the marker starts (default) or after it"),
    );
    x.add(Action::arg(&["--first-at-play"]).store_true().help(
        "with --marker or --marker-from: the first name is at the first play of the jingle, not at the recording's start; the part before it is a chapter with no name and no button",
    ));
    x.add(Action::arg(&["--menu-id"]).help("the menu of names (default program; program_<title> when program is another title's)"));
    x.add(fl(
        "--edge",
        1.0,
        "SECONDS",
        "a pause or a jingle this close to the start or the end of the recording starts no act, 0 or more (default 1)",
    ));
    x.add(Action::arg(&["--edge-start"]).ty(float_type()).metavar("SECONDS").help(
        "as --edge, for the start only (the announcements before the curtain), 0 or more (default --edge)",
    ));
    x.add(Action::arg(&["--edge-end"]).ty(float_type()).metavar("SECONDS").help(
        "as --edge, for the end only, 0 or more (default --edge)",
    ));
    x.add(Action::arg(&["--menu-option"]).append().metavar("KEY=VALUE").help(
        "the menu of names: playall_label, prev_label, next_label, label_format ({n} the number, {name} the name; default \"{n:02d}  {name}\"), background_color, highlight_color, select_color, text_color (#RRGGBB), per_page (2 to 24, default 12), columns (1 to 3, default 2), heading (default the disc's label), heading_size (2 to 48, default 36); again for each",
    ));
    x.add(Action::arg(&["--no-menu"]).store_true().help(
        "the chapters and their names only: no menu of names, the disc's first play and the title's end action left (a chapter menu made from the names, auto_chapter_menu, and a top menu of one's own)",
    ));
    x.add(Action::arg(&["--write"]).store_true().help(
        "write the chapters and the menu into the project (else only show them)",
    ));
    x.add(Action::arg(&["--template"]).metavar("FILE.xlsx").help("write an Excel template for the names and stop"));
    cmd(x, "chapters");

    let x = p.add_parser("transcode", Some("encode titles now; the next build or iso reuses them"), common());
    x.add(proj());
    x.add(Action::arg(&["--title"]).append().metavar("ID").help("only this title (repeat for several; default: all)"));
    x.add(Action::arg(&["--fast"]).store_true().help("1-pass encoding (use the same choice as the build)"));
    x.add(Action::arg(&["--status"]).store_true().help("only show which titles are transcoded"));
    cmd(x, "transcode");

    let x = p.add_parser("preview-menu", Some("render a menu to PNG"), common());
    x.add(proj());
    x.add(Action::arg(&["--menu"]).help("menu id (default: the first-play/root menu)"));
    x.add(Action::arg(&["-o", "--output"]).required().help("output .png"));
    x.add(Action::arg(&["--button"]).help("button to show highlighted (default: first)"));
    x.add(Action::arg(&["--state"]).choices(&["highlight", "select", "normal"]).default(s("highlight")));
    x.add(Action::arg(&["--outline"]).store_true().help("draw every button's hit area"));
    x.add(Action::arg(&["--keep-work"]).store_true());
    p_set(x, "func", "cmd_preview");

    let x = p.add_parser(
        "print-files",
        Some("a case insert (jacket) and a disc label as PDF files to print, in the project's exports/"),
        common(),
    );
    x.add(proj());
    x.add(Action::arg(&["--only"]).choices(&["jacket", "label"]).help("only this one (default: both)"));
    x.add(Action::arg(&["--case"]).choices(&["dvd", "bluray"]).help("the case's size (default: the project's format)"));
    x.add(
        Action::arg(&["--paper"])
            .choices(&["a4", "letter"])
            .default(s("a4"))
            .help("the paper printed on (default a4)"),
    );
    x.add(Action::arg(&["-o", "--output"]).metavar("DIR").help("the folder (default <project>/exports)"));
    cmd(x, "print-files");

    let x = p.add_parser(
        "import-disc",
        Some("a DVD's or a Blu-ray's titles (its folder or an .iso) as titles of a project, with their chapters"),
        common(),
    );
    x.add(Action::arg(&["disc"]).help("a VIDEO_TS or BDMV folder, a folder holding one, or an .iso"));
    x.add(
        Action::arg(&["project"])
            .optional()
            .default(s("."))
            .help("the project (made when the folder has none; default: current folder)"),
    );
    x.add(
        Action::arg(&["--title"])
            .ty(int_type())
            .append()
            .metavar("N")
            .help("only this title, as players number them (repeat for several)"),
    );
    x.add(Action::arg(&["--list"]).store_true().help("only list the disc's titles"));
    x.add(Action::arg(&["--menus"]).store_true().help("bring the disc's menus too, their buttons doing what they did (2.0)"));
    cmd(x, "import-disc");

    let x = p.add_parser(
        "import-chapters",
        Some("a title's chapters and their names from a chapter file: HH:MM:SS.mmm lines, CHAPTER01= text or Matroska XML"),
        common(),
    );
    x.add(proj());
    x.add(Action::arg(&["file"]).help("the chapter file (.txt or .xml)"));
    x.add(Action::arg(&["--title"]).metavar("ID").help("the title (default: the project's only one)"));
    x.add(
        Action::arg(&["--format"])
            .choices(&["auto", "text", "ogm", "xml"])
            .default(s("auto"))
            .help("the file's form (default: told from its text)"),
    );
    if !crate::contract::as_1_6() {
        x.add(Action::arg(&["--start"]).metavar("HH:MM:SS:FF").help("the markers of an EDL: the timecode the video starts with (default: its file's own)"));
        x.add(Action::arg(&["--color"]).metavar("COLORS").help("the markers of an EDL: only these colours, as Blue,Red"));
    }
    cmd(x, "import-chapters");

    let x = p.add_parser("export-chapters", Some("a title's chapters and their names as a chapter file"), common());
    x.add(proj());
    x.add(Action::arg(&["--title"]).metavar("ID").help("the title (default: the project's only one)"));
    x.add(Action::arg(&["--format"]).choices(&["text", "ogm", "xml"]).help(
        "text (HH:MM:SS.mmm name), ogm (CHAPTER01=) or xml (Matroska); default: xml for -o *.xml, else text",
    ));
    x.add(Action::arg(&["-o", "--output"]).metavar("FILE").help("the file (default: print it)"));
    cmd(x, "export-chapters");

    let x = p.add_parser("gui", Some("open the authoring GUI in your browser"), common());
    x.add(
        Action::arg(&["project"])
            .optional()
            .default(s("."))
            .help("project folder (created if missing; default: current folder)"),
    );
    x.add(
        Action::arg(&["--port"])
            .ty(int_type())
            .default(Json::Int(0))
            .help("port (default: any free port)"),
    );
    x.add(Action::arg(&["--no-browser"]).store_true().help("only print the URL"));
    cmd(x, "gui");

    let x = p.add_parser("doctor", Some("check external tools"), common());
    cmd(x, "doctor");

    let x = p.add_parser("contract", Some("print the machine-readable contract (JSON)"), common());
    cmd(x, "contract");

    let x = p.add_parser(
        "template",
        Some("project templates: a project's menus, settings and title slots without its recordings"),
        common(),
    );
    x.add(Action::subparsers("template_command", "<action>"));
    let t = x.add_parser("save", Some("save a project as a template"), common());
    t.add(proj());
    t.add(Action::arg(&["name"]).help("the template's name"));
    let t = x.add_parser("new", Some("a new project from a template"), common());
    t.add(Action::arg(&["name"]).help("the template (its id, as `template list` shows)"));
    t.add(Action::arg(&["folder"]).help("the new project's folder (created if missing)"));
    t.add(force("overwrite a project in the folder"));
    x.add_parser("list", Some("the project templates"), common());
    let t = x.add_parser("rename", Some("rename a template"), common());
    t.add(Action::arg(&["name"]).help("the template's id"));
    t.add(Action::arg(&["new_name"]));
    let t = x.add_parser("delete", Some("delete a template"), common());
    t.add(Action::arg(&["name"]).help("the template's id"));
    let t = x.add_parser(
        "import",
        Some("bring parts of a template into a project (default: its menus)"),
        common(),
    );
    t.add(proj());
    t.add(Action::arg(&["name"]).help("the template's id"));
    t.add(Action::arg(&["--menus"]).store_true().help(
        "its menus, with their files (an id the project has is renamed <id>-2)",
    ));
    t.add(Action::arg(&["--disc"]).store_true().help(
        "its disc settings: first play, theme, font, thumbnail offset, subtitle style, sound, the look of the chapter menus",
    ));
    t.add(Action::arg(&["--titles"]).store_true().help(
        "its titles' end action, Menu key, chapter menu and web quality, on the project's titles of the same id",
    ));
    cmd(x, "template");

    let x = p.add_parser("mcp", Some("serve oncemore's tools to AI assistants (MCP over stdio)"), common());
    x.add(Action::arg(&["--root"]).append().metavar("DIR").help(
        "a folder the assistant may use, with everything in it (repeat for several; default: your home folder)",
    ));
    cmd(x, "mcp");
    p
}

fn p_set(x: &mut Parser, k: &str, v: &str) {
    x.set_default(k, Json::str(v));
}

/// The parsed arguments only: the namespace (func as its command's name),
/// or the exit status of a help, a version or an error.
pub fn parse(argv: &[String], flavor: Flavor, columns: i64, io: &mut Io) -> Result<Namespace, Stop> {
    let parser = make_parser();
    let mut ctx = Ctx { flavor, columns, io };
    parser.parse_args(argv, &mut ctx)
}
