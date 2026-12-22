# Plan for 2.0.0

What is left between 1.6.31 and 2.0.0, in the order it is done. Each part is a pull request of its own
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

- [x] Sound levels (§480)
- [ ] The dark design with yellow (direction "B"), app and site
- [ ] 1080 at 59.94p (and 50p), as AVCHD 2.0 ("AVCHD Progressive"): H.264 up to level 4.2, at most
      28 Mbit/s for the whole stream, on a card, a USB stick or a disc. A choice of its own, never the default,
      and it says that only a player made for AVCHD 2.0 shows it: a Blu-ray's own 1080 formats end at 59.94i
      and 23.976p. No player here to try it on, so it is called experimental until somebody has
- [ ] A long Blu-ray uses the whole disc: `bluray.plan` caps the *peak* at the average that fits, and the
      quality is constant, so a show of 3.5 hours filled 15.6 of 25 GB with its busiest scenes held at about
      13 Mbit/s. Two passes at that average, with the format's own peak, give those scenes the room.
- [x] A 29.97p (and 25p) H.264 picture on a Blu-ray without encoding it again (1.6.31, §478)

### Faster, smaller, nothing done twice

Everything that makes the app quicker or lighter goes in 2.0.0, not in 1.6. Each point is measured before
and after on the same machine, gives the same bytes and pictures as before, and has a test that fails when
the work is done twice again (it counts programs started, never seconds).

- [ ] The preview's start: every label of every menu was measured by an ffmpeg of its own. One ffmpeg a menu
      (a disc of 10 menus with 102 labels: 12.7 s to 4.4 s, Python, a busy machine; `claude/speed-2.0`)
- [x] The menus' check: 85 starts of ffmpeg became 1, and the Rust engine stops looking for a font at the
      first that will do (§481)
- [ ] The other places that start ffmpeg or ffprobe once an item: thumbnails, chapter pictures, the build's
      menus. Listed by counting the programs each action starts
- [ ] A video that already is what the disc needs is not encoded again without being asked. Since 1.6.31 the
      title's properties say whether the file can go on as it is; the tick is still the person's. To be decided
      and tried: the app sets it by itself when the file is added and the disc has room
- [ ] What is worked out again although nothing changed: probes, layouts, pictures, the project read and
      checked at every request
- [ ] Memory, at the start and at its most, in a preview, an import and a build of a long title: files read
      whole that could be read in pieces, pictures and answers kept without a limit
      (at the start, on Linux: Python 30.6 MB in 0.2 s, Rust 8.2 MB in 0.01 s)
- [ ] The page: what is drawn again although it did not change, pictures and videos kept after they are left
      (going round 8 views three times: 4.3, 4.6, 4.7 MB and 383 listeners each time, so nothing piles up there)
- [ ] The app's size: what is in it and not used
- [ ] Code nothing calls any more, once the Python engine is out of the app

### What other authoring apps have and this one does not

Read in the manuals and product pages of eight other apps for the Mac and Windows (2026-12-22), then
checked here in the schema and the manual. The most useful first:

- [ ] More ready-made menus: 4 here, 50 to 130 there, by occasion (recital, wedding, travel, birthday, seasons)
- [ ] The title's own picture: crop, rotate, brightness, contrast and saturation. Here only pictures on a menu have
      them (`adjust`); a video has fit or fill
- [ ] A logo or a line of text over a title's video, with a place, a size and an opacity
- [ ] A disc folder made elsewhere (VIDEO_TS, BDMV) burned as it is
- [ ] Titles read back from a Blu-ray folder or image, as from a DVD
- [ ] Music under a title's own sound, and a voice recorded over it; less noise in the sound
- [ ] BD-R of 100 GB (with the 4K discs)

What nobody else in that list does on a Mac: 4K discs with menus from one's own footage (one app does it, on Windows with a
graphics card of its own), and 1080 at 59.94p as a plain Blu-ray (the one that offers it writes AVCHD 2.0, as planned above).

## After 2.0: 4K discs (Ultra HD Blu-ray)

Asked for by the owner; it replaces §238's "not planned" when it is built. It is a format of its own, not a
setting of the Blu-ray one: HEVC Main 10 at 2160p up to 59.94p, and its own version of the index, playlists and clip
files, which bdmvkit does not write.

- [ ] First a disc of a few minutes, to learn whether it plays: BD-R 25 or 50 GB, no menu, then one menu.
      Reports of people who burned one differ by player and by disc size: nine players and recorders that
      played one, four recorders that did not, 100 GB discs more often refused or stuttering; one tester
      needed an (empty) AACS folder beside BDMV, and a key frame at 0 s. No maker promises it. No player here:
      the build goes on only after somebody has seen one play
- [x] Tried by hand (2026-12-22): HEVC Main 10 at 3840x2160, 23.976p and 59.94p, HDR10, encoded with x265
      (`uhd-bd=1`) and laid out by a changed copy of bdmvkit (files of version 0300, stream type 0x24, video
      format 8: the values of libbluray's public header). libbluray, VLC and mpv open both titles and show
      the pictures. It says nothing about a player under a TV; the fields for HDR in the playlist and the
      clip file are not written yet
- [ ] What can be written from public descriptions (bdmvkit's rule); there is no public specification
- [ ] HDR10 beside SDR; the sources' 10 bits kept
- [ ] The free space, the discs offered (25, 50, 100 GB) and the words that say who can play it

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
