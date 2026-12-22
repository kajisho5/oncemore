# Plan for 2.0.0

What is left between 1.6.29 and 2.0.0, in the order it is done. Each part is a pull request of its own
with green CI. What a part finds goes into its DECISIONS entry, and is ticked off here.

## 1. The app on the Rust engine gives what the Python one gives

- [x] Free space asked before a build, an upload and an import (§439)
- [x] The app's own page tests against the Rust engine (`tools/test_part.py --engine`, §440): no failure,
      and the CI job `ubuntu-app-rust`
- [ ] The tests skipped there because they change the Python server from inside: each one's behaviour
      covered by a parity test or by a program put in the real one's place
- [ ] Panics: no input, file or stopped program ends the engine (a request that panics is answered and
      the server goes on, §440; what can panic is still to be gone through)
- [ ] What only a Mac has: `hdiutil`, `drutil`, VideoToolbox, `statfs`, the updater, Finder and the
      default browser (`macos-app-rust` and `macos-rust` in CI)
- [ ] Endpoints added since step 10c, compared with both engines

## 2. What 2.0 adds

- [ ] Sound levels (`claude/sound-levels`, its plan in `docs/SOUND_LEVELS_2.0.md`)
- [ ] The dark design with yellow (direction "B"), app and site

- [ ] 1080 at 59.94p (and 50p), as AVCHD 2.0 ("AVCHD Progressive"): H.264 up to level 4.2, at most
      28 Mbit/s for the whole stream, on a card, a USB stick or a disc. A choice of its own, never the default,
      and it says that only a player made for AVCHD 2.0 shows it: a Blu-ray's own 1080 formats end at 59.94i
      and 23.976p. No player here to try it on, so it is called experimental until somebody has
- [ ] A long Blu-ray uses the whole disc: `bluray.plan` caps the *peak* at the average that fits, and the
      quality is constant, so a show of 3.5 hours filled 15.6 of 25 GB with its busiest scenes held at about
      13 Mbit/s. Two passes at that average, with the format's own peak, give those scenes the room.
- [ ] A 29.97p (and 25p) H.264 picture on a Blu-ray without encoding it again: the pictures stay as they are,
      and only the stream's headers are written anew so that it is one that may hold fields
      (`frame_mbs_only_flag` 0, `field_pic_flag` 0 in each slice, `pic_struct`), as an encoder does for such a
      picture. First a trial: every decoded picture the same as the source's, in ffmpeg and in a
      second decoder. What else `copy_compliance` asks (a key frame a second, the level, the rate) stays

### Faster, smaller, nothing done twice

Everything that makes the app quicker or lighter goes in 2.0.0, not in 1.6. Each point is measured before
and after on the same machine, gives the same bytes and pictures as before, and has a test that fails when
the work is done twice again (it counts programs started, never seconds).

- [ ] The preview's start: every label of every menu was measured by an ffmpeg of its own. One ffmpeg a menu
      (a disc of 10 menus with 102 labels: 12.7 s to 4.4 s, Python, a busy machine; `claude/speed-2.0`)
- [ ] The other places that start ffmpeg or ffprobe once an item: thumbnails, chapter pictures, the menu's
      check, the build's menus. Listed by counting the programs each action starts
- [ ] A video that already is what the disc needs is not encoded again. Today every title is, unless "Don't
      transcode" is ticked, and only the check of a build says why a file cannot be used as it is. The app
      looks at the file when it is added, says "goes on the disc as it is" or what keeps it from that, and
      uses it as it is when the disc has room (asked for by a user who saw an MP4 encoded for a Blu-ray)
- [ ] What is worked out again although nothing changed: probes, layouts, pictures, the project read and
      checked at every request
- [ ] Memory, at the start and at its most, in a preview, an import and a build of a long title: files read
      whole that could be read in pieces, pictures and answers kept without a limit
      (at the start, on Linux: Python 30.6 MB in 0.2 s, Rust 8.2 MB in 0.01 s)
- [ ] The page: what is drawn again although it did not change, pictures and videos kept after they are left
      (going round 8 views three times: 4.3, 4.6, 4.7 MB and 383 listeners each time, so nothing piles up there)
- [ ] The app's size: what is in it and not used
- [ ] Code nothing calls any more, once the Python engine is out of the app

## 3. The switch

- [ ] `ONCEMORE_ENGINE=rust` the default of `macos/build_app.sh` and `release.yml`; the Python app can still be built
- [ ] The source beside the release (§438), the licences of the four libraries in the app
- [ ] vtskit, udfkit, bdmvkit and dvdcc 1.0.0, then vendored
- [ ] Speed measured again, Python against Rust, on one machine: the table in `docs/measurements/`
- [ ] README, the manual, the site and the release notes for 2.0.0

## 4. Checked without a Mac at hand

Nobody working on this has a Mac. What a person would try there is done in CI's macOS runners, on the
app as it is released:

- [ ] A build started, stopped and finished in the app itself
- [ ] An update from the released 1.6 app to a 2.0 one, by the app's own updater, and back to 1.6
- [ ] Burning: no runner has a drive, so the commands, their order and what is read from their answers
      are compared with the Python engine's, which people burn with today
- [ ] A pre-release (`2.0.0-beta.1`), marked as one, with 1.6 left as the latest: people who have a Mac
      and a drive can try a real disc before 2.0.0
