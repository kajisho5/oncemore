//! oncemore.contract: the machine-readable contract (`oncemore contract
//! --json`), as the registry reads it (DECISIONS §413).

use crate::json::Json;
use crate::tools::REQUIRED;

/// oncemore.__version__ (the Python package's; tests/test_rust_parity.py
/// compares the contract, which carries it)
pub const VERSION: &str = "2.2.0";

/// ONCEMORE_AS_1_6=1, set by the parity tests alone: what 2.0 does otherwise
/// for an old project too (a correction, a word in an answer) is left out,
/// so that the rest can be compared with the Python engine (DECISIONS §491)
pub fn as_1_6() -> bool {
    static AS: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *AS.get_or_init(|| std::env::var_os("ONCEMORE_AS_1_6").is_some_and(|v| v == "1"))
}

pub const SKILL_ID: &str = "oncemore";
pub const CONTRACT_VERSION: &str = "1.0";

/// COMMANDS: capability id -> (command, what it does)
pub const COMMANDS: [(&str, &str, &str); 18] = [
    ("disc.create_project", "init", "create a sample project"),
    ("disc.test_disc", "testdisc", "create a disc project for testing a set-top player"),
    ("disc.validate", "validate", "check project, media and size"),
    ("disc.menu_from_psd", "import-psd", "make a menu from a layered Photoshop file"),
    ("disc.menus_from_design", "design", "make the disc's menus from a design, with pictures taken from its videos"),
    ("disc.simulate", "simulate", "press remote-control keys on the project (no encoding)"),
    ("disc.author", "build", "author VIDEO_TS (or a Blu-ray BDMV) into a directory"),
    ("disc.image", "iso", "build and write an ISO image"),
    ("disc.batch_images", "batch", "one verified DVD image per row of a CSV, with a manifest"),
    ("disc.queue_builds", "queue", "build several projects one after another, each into its own output folder"),
    (
        "disc.build_request",
        "request",
        "check a typed build request (titles, chapters, menu texts, subtitle tracks) and give the token build / iso --request --confirm need",
    ),
    ("disc.folder_image", "disc-image", "make a disc image of a finished disc's folder, or say whether all of it is there"),
    ("disc.try", "try", "try a disc image, folder or disc: its keys pressed and all of it read, faults named"),
    ("disc.burn", "burn", "write a disc image to a blank DVD or BD"),
    ("disc.chapter_suggestions", "scenes", "find the scene changes in a video: chapter suggestions"),
    (
        "disc.chapters_from_silence",
        "chapters",
        "chapters where a recording falls silent, named from an Excel or CSV list, with a menu of the names",
    ),
    ("disc.transcode", "transcode", "encode titles now; the next build or iso reuses them"),
    ("disc.preview_menu", "preview-menu", "render a menu to PNG"),
];

fn o(pairs: Vec<(&str, Json)>) -> Json {
    Json::Obj(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect())
}

fn strs(v: &[&str]) -> Json {
    Json::Arr(v.iter().map(|s| Json::str(s)).collect())
}

/// contract()
pub fn contract() -> Json {
    let provides = COMMANDS
        .iter()
        .map(|(cap, cmd, _)| {
            o(vec![
                ("id", Json::str(cap)),
                ("lifecycle", Json::str("STABLE")),
                ("tool_id", Json::Str(format!("{SKILL_ID}/{cmd}"))),
            ])
        })
        .collect();
    let tools = COMMANDS
        .iter()
        .map(|(_, cmd, desc)| {
            o(vec![
                ("tool_id", Json::Str(format!("{SKILL_ID}/{cmd}"))),
                ("command", Json::str(cmd)),
                ("description", Json::str(desc)),
            ])
        })
        .collect();
    o(vec![
        ("skill_id", Json::str(SKILL_ID)),
        ("id", Json::str(SKILL_ID)),
        ("version", Json::str(VERSION)),
        ("contract_version", Json::str(CONTRACT_VERSION)),
        ("provides", Json::Arr(provides)),
        ("dependencies", Json::Arr(vec![])),
        ("vendored", strs(&["bdmvkit", "vtskit", "udfkit", "dvdcc"])),
        (
            "external_tools",
            o(vec![("required", strs(&REQUIRED)), ("report", strs(&["oncemore", "doctor", "--json"]))]),
        ),
        (
            "not_provided",
            strs(&[
                "editing, grading or mixing the titles (the video production Skills)",
                "copy protection of any kind",
                "network access (but the app's own Help > Check for Updates, when asked, and one check at start if the person turned it on)",
            ]),
        ),
        ("tools", Json::Arr(tools)),
        (
            "build_request",
            o(vec![
                ("schema", Json::str("oncemore/build-request@1")),
                ("schema_file", Json::str("schema/build-request.schema.json")),
                ("check", strs(&["oncemore", "request", "<request.json>", "--json"])),
                (
                    "run",
                    strs(&["oncemore", "iso", "--request", "<request.json>", "--confirm", "<token>", "-o", "<disc.iso>", "--json"]),
                ),
                (
                    "confirm",
                    Json::str(
                        "the token is the request's SHA-256 with the size and modification time of every file it names; a changed request or file needs a new one",
                    ),
                ),
                ("verified", Json::str("a DVD image is read back: each title's chapters are the request's")),
            ]),
        ),
        (
            "execution",
            o(vec![
                ("canonical_invocation", strs(&["oncemore", "<command>", "...", "--json"])),
                ("output", Json::str("JSON Lines on stdout with --json; the last line is the result")),
                ("mcp", strs(&["oncemore", "mcp"])),
                ("network", Json::Bool(false)),
                ("shell", Json::Bool(false)),
            ]),
        ),
    ])
}
