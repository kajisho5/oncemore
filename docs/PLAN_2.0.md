# Plan for 2.0.0

What is left between 1.6.29 and 2.0.0, in the order it is done. Each part is a pull request of its own
with green CI. What a part finds goes into its DECISIONS entry, and is ticked off here.

## 1. The app on the Rust engine gives what the Python one gives

- [x] Free space asked before a build, an upload and an import (§439)
- [ ] The app's own page tests against the Rust engine (`tools/test_part.py --engine`, §440): no failure,
      and the CI job `ubuntu-app-rust`
- [ ] The tests skipped there because they change the Python server from inside: each one's behaviour
      covered by a parity test or by a program put in the real one's place
- [ ] Panics: no input, file or stopped program ends the engine
- [ ] What only a Mac has: `hdiutil`, `drutil`, VideoToolbox, `statfs`, the updater, Finder and the
      default browser (`macos-app-rust` and `macos-rust` in CI)
- [ ] Endpoints added since step 10c, compared with both engines

## 2. What 2.0 adds

- [ ] Sound levels (`claude/sound-levels`, its plan in `docs/SOUND_LEVELS_2.0.md`)
- [ ] The dark design with yellow (direction "B"), app and site

## 3. The switch

- [ ] `ONCEMORE_ENGINE=rust` the default of `macos/build_app.sh` and `release.yml`; the Python app can still be built
- [ ] The source beside the release (§438), the licences of the four libraries in the app
- [ ] vtskit, udfkit, bdmvkit and dvdcc 1.0.0, then vendored
- [ ] Speed measured again, Python against Rust, on one machine: the table in `docs/measurements/`
- [ ] README, the manual, the site and the release notes for 2.0.0

## 4. Needs a person at a Mac before the release

- [ ] A build started, stopped and finished; a real disc burned and played; an update from 1.6 to 2.0
