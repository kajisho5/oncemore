# oncemore: notes for Claude Code

Read `README.md` and `docs/DECISIONS.md` (newest last) first.

## The libraries (DECISIONS §105)

The disc formats are four libraries, each in its own repository and released
to PyPI: vtskit, udfkit, bdmvkit and dvdcc.

* A change to a disc format is made, tested and released in the library's
  repository; oncemore then takes the release with
  `python tools/vendor.py <library> --pypi <version>`.
* Never edit `oncemore/_vendor/`: it is a copy, replaced as a whole.
* `rust/vendor/` is a copy too (the libraries' Rust crates, `tools/vendor.py <library> --rust <version>`, the same version as `oncemore/_vendor/`; §415): never edit it.
* `.github/workflows/library-updates.yml` opens a draft pull request
  (`library/<name>-<version>`) when PyPI has a newer release; check CI and
  the library's changes before merging it, and change oncemore on that
  branch when the release needs it (§109).
* vtskit is worked on by its own session; do not change its repository.
* oncemore itself is not published to PyPI.

## Conventions

* Python 3.11+, standard library only. No outbound network in the package,
  but `oncemore/update.py` (HTTPS to GitHub): Help > Check for Updates when
  the person asks (DECISIONS §145), and one check at the app's start only if
  the person turned it on (`update_at_start`, off until answered; §372). The
  command line and the MCP tools never connect.
* Tests: `python -m unittest discover -s tests -t .`; never skip or weaken one.
* A test that skips without a tool, in a CI step that allows no skip, needs
  that tool installed in every such job; `tests/test_ci_needs.py` checks it
  (run it before pushing a change to tests or `ci.yml`; DECISIONS §424).
* Every change: README (en) and README.ja.md in step, a DECISIONS entry, and
  a test that fails without it.
* The classic authoring apps are "the classic apps"; never name a vendor.
