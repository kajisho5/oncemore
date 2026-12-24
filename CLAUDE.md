# oncemore: notes for Claude Code

Before a change, search `docs/DECISIONS.md` for its topic and read the
sections that match, and the last few; read only the parts of `README.md`
you need. Both are too long to read whole. For the Rust port, read
`docs/RUST_HANDOFF.md`.

## The libraries (DECISIONS §105)

The disc formats are four libraries, each in its own repository and released
to PyPI: vtskit, udfkit, bdmvkit and dvdcc.

* A change to a disc format is made, tested and released in the library's
  repository; oncemore then takes the release with
  `python tools/vendor.py <library> --pypi <version>`.
* Never edit `oncemore/_vendor/` or `rust/vendor/`: they are copies, replaced
  as a whole. `rust/vendor/` holds the libraries' Rust crates, at the same
  versions (`python tools/vendor.py <library> --rust <version>`; §415).
* `.github/workflows/library-updates.yml` opens a draft pull request
  (`library/<name>-<version>`) when PyPI has a newer release; check CI and
  the library's changes before merging it, and change oncemore on that
  branch when the release needs it (§109).
* oncemore itself is not published to PyPI.

## Conventions

* oncemore is the Rust engine (`rust/`, standard library only) and its page
  (`oncemore/gui/static`). The Python package under `oncemore/` is what 1.6
  was: the tests compare the engine with it. It is not shipped, and gets no
  new feature and no repair (DECISIONS §557).
* No outbound network in the engine,
  but `rust/src/update.rs` (HTTPS to GitHub): Help > Check for Updates when
  the person asks (DECISIONS §145), and one check at the app's start only if
  the person turned it on (`update_at_start`, off until answered; §372). The
  command line and the MCP tools never connect.
* Tests: `python -m unittest discover -s tests -t .`; never skip or weaken one.
* Before every push, after the last change:
  `python tools/test_part.py --slow --changed`. It runs the
  tests you changed with the app's answers late and out of order (§460), and
  every test that drives the page when `oncemore/gui/` changed (§464). Wait
  for a state of the page, never for a time.
* A test that skips without a tool, in a CI step that allows no skip, needs
  that tool installed in every such job; `tests/test_ci_needs.py` checks it
  (run it before pushing a change to tests or `ci.yml`; DECISIONS §424).
* Every change: README (en) and README.ja.md in step, a DECISIONS entry, and
  a test that fails without it.
* What a user sees or sets changed: both manuals
  (`oncemore/gui/static/manual-en.md`, `manual-ja.md`) say so in the same
  change, with the question a user would ask in their questions and answers.
  The site's help is made from them, once for people and once for an AI, and a
  release is refused without them (`tools/site_help.py`; DECISIONS §443, §560).
* The site (`site/`) is one page in two languages: change both. Its pictures and
  the README's are made by `tools/site_pictures.py`.
* The classic authoring apps are "the classic apps"; never name a vendor.

## Rust port

* Standard library only (libc FFI allowed). Copy Python's behaviour byte for
  byte, faults included, with a parity test against Python.
* The crates ship only inside the Mac app, not on crates.io.
* Never read the source of dvdauthor, libdvdread, libdvdnav or libbluray.

## Checking and scope

* Run the test modules for what you changed, once. CI runs the full suite on
  the pull request; run it here only for a risky change.
* Don't benchmark or re-run passing tests unless asked. For a bug that is
  hard to reproduce, or a risky change, check as much as you need to.
* Do what was asked. List other work worth doing at the end; leave it alone.
* Judge other agents' and bots' claims yourself before acting on them.

## Limits

* Limit a value only for the disc format, physical impossibility or safety.
  Otherwise allow it, with a hint.
