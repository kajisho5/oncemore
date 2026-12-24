# Plan for 2.0.0

What is left between 1.6.33 and 2.0.0, in the order it is done. Each part is a pull request of its own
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
- [ ] Quitting while a build is paused: its ffmpeg is a stopped process that nobody continues or ends (one was
      found four hours later on the machine the tests run on). The engine ends what it started when it is ended

## 2. What 2.0 adds

- [x] Sound levels (§480)
- [ ] The dark design with yellow (direction "B"), app and site
- [x] 1080 at 59.94p (and 50p), as AVCHD 2.0 ("AVCHD Progressive"): H.264 up to level 4.2, at most
      28 Mbit/s for the whole stream, on a card, a USB stick or a disc. A choice of its own, never the default,
      and it says that only a player made for AVCHD 2.0 shows it: a Blu-ray's own 1080 formats end at 59.94i
      and 23.976p. No player here to try it on, so it is called experimental until somebody has
- [x] (§501) A long Blu-ray uses the whole disc: `bluray.plan` caps the *peak* at the average that fits, and the
      quality is constant, so a show of 3.5 hours filled 15.6 of 25 GB with its busiest scenes held at about
      13 Mbit/s. Two passes at that average, with the format's own peak, give those scenes the room.
- [x] A 29.97p (and 25p) H.264 picture on a Blu-ray without encoding it again (1.6.31, §478)
- [x] (§500) **The colours of an HD video that does not say which it has.** ffmpeg takes a picture without colour tags for
      BT.601 whatever its size, and every player takes one of 1280 or more pixels a line, or over 576 lines, for
      BT.709. Measured on four patches (2026-12-22; ffmpeg 6.1, 9.0.2 and 9.1): up to 12 of 256 steps off on a
      Blu-ray, 9 on a DVD; 0 to 3 with the tag, SD 0 to 1. To do: the probe says so (`color_space` absent, a YUV
      picture, that size), `setparams=colorspace=bt709` goes first in `encode.fit_filter`, and in each chain that
      reads a video without it: a menu's background video, chapter pictures, a frame saved as a file, the app's
      frames and previews, printed covers. The cache key changes only for such a title. A copied title is not
      touched. Tests: the patches on a DVD and on a Blu-ray, with and without tags
- [x] (§499) The free space asked before a build counts a copied title at its own size, not at the disc's

### Faster, smaller, nothing done twice

Everything that makes the app quicker or lighter goes in 2.0.0, not in 1.6. Each point is measured before
and after on the same machine, gives the same bytes and pictures as before, and has a test that fails when
the work is done twice again (it counts programs started, never seconds).

- [x] The preview's start (§481; each label is kept too, §505): every label of every menu was measured by an ffmpeg of its own. One ffmpeg a menu
      (a disc of 10 menus with 102 labels: 12.7 s to 4.4 s, Python, a busy machine; `claude/speed-2.0`)
- [x] The menus' check: 85 starts of ffmpeg became 1, and the Rust engine stops looking for a font at the
      first that will do (§481)
- [x] The other places that start ffmpeg or ffprobe once an item: thumbnails, chapter pictures, the build's
      menus. Listed by counting the programs each action starts (`tools/count_work.py`, §505)
- [ ] A video that already is what the disc needs is not encoded again without being asked. Since 1.6.31 the
      title's properties say whether the file can go on as it is; the tick is still the person's. To be decided
      and tried: the app sets it by itself when the file is added and the disc has room
- [x] What is worked out again although nothing changed (§505; reading the project costs 0.02 s and is left): probes, layouts, pictures, the project read and
      checked at every request
- [x] Memory (§505), at the start and at its most, in a preview, an import and a build of a long title: files read
      whole that could be read in pieces, pictures and answers kept without a limit
      (at the start, on Linux: Python 30.6 MB in 0.2 s, Rust 8.2 MB in 0.01 s)
- [x] The page (§505): what is drawn again although it did not change, pictures and videos kept after they are left
      (going round 8 views three times: 4.3, 4.6, 4.7 MB and 383 listeners each time, so nothing piles up there)
- [x] The app's size: what is in it and not used (§505)
- [ ] Code nothing calls any more, once the Python engine is out of the app

### Eight new things (decided 2026-12-22)

The manuals and product pages of eight other authoring apps for the Mac and Windows were read, and each thing they have was
looked for here in the schema and the manual. What they have and oncemore does not is filled in, and three things go
past all of them (marked *). All eight are in 2.0.0, and the film for 2.0 shows each of them; one that is dropped is
taken out of the film too.

Written once, in Rust: 2.0's app runs on the Rust engine, and the Python one stays what 1.6 was, for the parity
tests. The schema and the page are shared. Each has page tests, engine tests on real files, both
READMEs, the manual in ten languages, and a DECISIONS entry.

- [ ] * **Menus from the footage.** The best still pictures of the titles (sharp, bright enough, nobody mid-blink, not
      alike), a palette taken from them, and the calm part of the picture for the words. From them many designs by occasion
      (recital, wedding, travel, birthday, film, sport, seasons), with fonts that may be shipped (OFL). Every one is an ordinary
      menu afterwards: each element can be moved and changed. Others: 50 to 130 fixed designs; here 4 now
- [ ] * **The disc is tried before it is burned.** A player's rules are played through on the finished image: every button of
      every menu, every chapter, each title to its last picture, Return and Top Menu, sound and subtitle choices. The report says
      what was pressed and what came, and a fault stops the burn unless the person says go on
- [x] * **4K discs, with menus** (below, §504). Called experimental until somebody has seen one play on a player
- [x] **1080 at 59.94p**, as AVCHD 2.0 (above)
- [x] **The title's own picture** (§492): crop, black bars taken off, a quarter turn and a mirror, brightness, contrast and
      saturation, seen in the preview as on the disc. Now only pictures on a menu have them (`adjust`)
- [x] **Text and pictures over a title** (§492): place, size, opacity, from when to when, moved with the mouse on the picture
- [x] **Sound** (§493): music under a title that steps back where somebody speaks, a voice recorded over it, fades, less noise
- [ ] **Discs opened again**: titles and chapters read back from a Blu-ray folder or image as from a DVD, without a second
      encode where the format allows it (discs without copy protection only), and a disc folder made elsewhere
      (VIDEO_TS, BDMV) burned as it is

### 4K discs (Ultra HD Blu-ray), experimental

It replaces §238's "not planned" when it is built. It is a format of its own, not a
setting of the Blu-ray one: HEVC Main 10 at 2160p up to 59.94p, and its own version of the index, playlists and clip
files, which bdmvkit does not write yet.

- [x] Tried by hand (2026-12-22): HEVC Main 10 at 3840x2160, 23.976p and 59.94p, HDR10, encoded with x265
      (`uhd-bd=1`) and laid out by a changed copy of bdmvkit (files of version 0300, stream type 0x24, video
      format 8: the values of libbluray's public header). libbluray, VLC and mpv open both titles and show
      the pictures. It says nothing about a player under a TV; the fields for HDR in the playlist and the
      clip file are not written yet
- [ ] What can be written from public descriptions (bdmvkit's rule); there is no public specification
- [x] Menus on it (HDMV at 1920x1080 over the 4K picture); not yet tried in the same players
- [x] HDR10 beside SDR; the sources' 10 bits kept
- [x] The free space, the discs offered (25, 50, 100 GB) and the words that say who can play it.
      Reports of people who burned one differ by player and by disc size: nine players and recorders that
      played one, four recorders that did not, 100 GB discs more often refused or stuttering; one tester
      needed an (empty) AACS folder beside BDMV, and a key frame at 0 s. No maker promises it. No player here
- [x] The encoder in the app: x265 (GPL, as the app) is built into its own ffmpeg (`macos/build_ffmpeg.sh`), with
      zimg for HDR, and the Mac's own encoders are switched on (§504). The Mac's own HEVC encoder is
      the quick choice beside it; not tried on a Mac yet

## 3. The switch

- [x] The Rust engine the default of `macos/build_app.sh` and `release.yml` (§491); the app is built on no other since §564
- [ ] The source beside the release (§438), the licences of the four libraries in the app
- [x] vtskit, udfkit, bdmvkit and dvdcc 1.0.0, then vendored (§567)
- [ ] Speed measured again, Python against Rust, on one machine: the table in `docs/measurements/`
- [ ] README, the manual, the site and the release notes for 2.0.0

## 4. Checked without a Mac at hand

Nobody working on this has a Mac. What a person would try there is done in CI's macOS runners, on the
app as it is released:

- [x] A build started, stopped and finished in the app itself (`macos/app_tour.js`; §508)
- [x] An update from the released 1.6 app to a 2.0 one, found and downloaded by the old app's own updater, and back to 1.6
      (`macos/update_test.sh`; §508)
- [ ] Burning: no runner has a drive, so the commands, their order and what is read from their answers
      are compared with the Python engine's, which people burn with today
- [ ] A pre-release (`2.0.0-beta.1`), marked as one, with 1.6 left as the latest: people who have a Mac
      and a drive can try a real disc before 2.0.0
