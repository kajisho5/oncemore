# Phase 0 measurements: where a build's time goes

Measured with `tools/measure.py` (DECISIONS §387) on oncemore 1.6.19.
Facts first; what follows from them is in the last section.

## The machine

| | |
|---|---|
| CPU | Intel Xeon @ 2.10 GHz, 4 virtual cores (a cloud container) |
| Memory | 15 GB |
| System | Linux 6.18, x86_64 |
| Python | 3.13.18 (CI runs 3.11 and 3.12) |
| ffmpeg | 6.1.1-3ubuntu5 (Ubuntu 24.04's, as CI's Ubuntu runner) |

Nothing else ran during the two runs reported below. ffmpeg ran with its
default threads (as many as the cores), as a build does unless
Preferences > Encoder threads says otherwise.

## The projects

* **DVD.** One title, 65 minutes (3900 s) of `testsrc2` at 640×360,
  29.97 fps, with a 440 Hz sine, made with ffmpeg (x264 ultrafast, 754 MB).
  LPCM sound (1536 kbit/s), 13 chapters, 780 subtitles (one every 5 s) as a
  subtitle track and the same file as line-21 captions, a menu with one
  button. `oncemore iso`, default settings (2 passes, 7.62 Mbit/s
  planned). The ISO came out at **3.33 GB** (3.10 GiB): the encoder used less
  than planned on this easy picture (the plan was 4.29 GiB).
* **Blu-ray.** One title, 10 minutes of `testsrc2` at 1280×720 with heavy
  noise (so that the encoder spends its 40 Mbit/s), LPCM, 5 chapters, 120
  subtitles (PGS), a menu. `oncemore iso --format bluray --fast` (x264
  ultrafast; the default preset would take hours on this noise). The ISO is
  **3.28 GB**.

A full single-layer DVD (4.7 GB) was not reached with this source; a 25 GB
Blu-ray was not attempted. The per-GB figures below are used to
extrapolate, linearly, for the layers whose work is proportional to the
bytes they read and write.

## How it is measured

`tools/measure.py` runs the build in its own process. Every 5 ms it looks at
every thread's stack and puts the CPU time the thread used since the last
look (its own CPU clock) on the layer of the innermost oncemore frame:
vtskit, udfkit, dvdcc, bdmvkit's `m2ts.py` (scanning the streams), the rest
of bdmvkit, `lpcmfix.py`, `png4.py`, or the rest of oncemore. ffmpeg and
ffprobe run through a wrapper that writes each command's start, end and CPU
time. "Wall s" of a layer is the time at least one thread was in it, busy
or blocked. The build's wall time is split by whether, in each 5 ms,
oncemore's process used at least half of it on the CPU ("Python") and
whether a program was running.

## DVD, 65 minutes, 3.33 GB

Total wall time **563 s** (a first run of the same build: 494 s; the
libraries' and lpcmfix's CPU times of the two runs are within 0.5 s of each
other, the rest of oncemore within 1.2 s; the difference is in ffmpeg).

| layer | CPU s | wall s | per GB of disc |
|---|---:|---:|---:|
| vtskit (VIDEO_TS: navigation packs, IFO) | 38.7 | 41.6 | 11.6 s |
| dvdcc (captions into the video stream) | 7.1 | 10.1 | 2.1 s |
| lpcmfix (LPCM packets) | 3.7 | 3.7 | 1.1 s |
| png4 (780 subtitle bitmaps, the menu's highlight) | 2.6 | 2.7 | — |
| udfkit (the ISO) | 2.2 | 5.8 | 0.65 s |
| the rest of oncemore | 10.0 | 472.6 (mostly waiting) | — |
| waiting for a program (in `subprocess`) | 1.1 | 27.9 | — |
| not put on a layer | 1.8 | | |

oncemore's process used 77.6 s of CPU, 10.4 s of it the measuring itself.

| program | calls | wall (sum) | wall (union) | CPU s |
|---|---:|---:|---:|---:|
| ffmpeg | 792 | 531.8 | 482.8 | 871.1 |
| ffprobe | 3 | 0.3 | 0.3 | 0.2 |

The 792 ffmpeg calls are the two passes of the title, the menu, and one call
for each of the 780 subtitle pictures (they render the text with
`drawtext`).

| the build's wall time | s | share |
|---|---:|---:|
| Python working, no program running | 66.0 | 11.7 % |
| a program running, Python not working | 482.0 | 85.6 % |
| both | 1.3 | 0.2 % |
| neither (disk, waits between steps) | 13.7 | 2.4 % |

Extrapolated linearly to a full DVD-5 (4.7 GB): vtskit about 55 s, dvdcc
about 10 s, udfkit about 3 s; about 95 s of Python in all, against an
ffmpeg time that depends on the length and the picture, not the bytes.

## Blu-ray, 10 minutes, 3.28 GB (`--fast`)

Total wall time **195 s** (a first run: 194 s).

| layer | CPU s | wall s | per GB of disc |
|---|---:|---:|---:|
| udfkit (the ISO) | 2.0 | 2.1 | 0.62 s |
| bdmvkit `m2ts.py` (scanning the streams) | 1.8 | 1.8 | 0.54 s |
| bdmvkit, the rest (clips, playlists, IG, PGS) | 0.5 | 0.7 | — |
| png4 | 0.1 | 0.2 | — |
| the rest of oncemore | 0.6 | 186.0 (mostly waiting) | — |
| waiting for a program | 0.7 | 5.7 | — |
| not put on a layer | 7.4 | | |

oncemore's process used 16.7 s of CPU, 3.4 s of it the measuring. The 7.4 s
not put on a layer were used by the process between or outside the looks;
where it went was not found.

| program | calls | wall (sum) | wall (union) | CPU s |
|---|---:|---:|---:|---:|
| ffmpeg | 130 | 197.1 | 189.2 | 634.3 |
| ffprobe | 3 | 0.3 | 0.3 | 0.2 |

| the build's wall time | s | share |
|---|---:|---:|
| Python working, no program running | 4.3 | 2.2 % |
| a program running, Python not working | 188.1 | 96.3 % |
| both | 1.5 | 0.8 % |
| neither | 1.5 | 0.8 % |

Extrapolated linearly to a full BD-25 (25 GB): udfkit about 16 s, bdmvkit's
stream scanning about 14 s. lpcmfix does not run on a Blu-ray.

## What follows (judgement)

* ffmpeg is 85–96 % of a build's wall time here. Making every Python layer
  infinitely fast would take a 65-minute DVD from about 9.4 to about
  8.3 minutes, and a 10-minute Blu-ray from 195 to about 190 s.
* Of the Python, vtskit is the one layer of weight: about 40 s for 3.3 GB,
  a minute for a full DVD, during which nothing else runs. It is the first
  candidate if any layer is rewritten for speed. dvdcc (7 s) and lpcmfix
  (4 s) come next on a DVD with captions and LPCM.
* udfkit and bdmvkit's stream scanning already run at close to disk speed
  (about 0.6 s per GB); a rewrite would gain little time.
* On a DVD with many subtitles, one ffmpeg run per subtitle picture (780
  here) is time spent starting programs; it is not a Python layer, but it
  is worth a look before any rewrite.
* The source here is synthetic and easy to encode, so ffmpeg's share on a
  real recording (and with the Blu-ray's default preset) would be larger,
  not smaller.

## Whole DVD builds, Python and Rust (step 10a, DECISIONS §435)

`oncemore build <project> -o <dir> --no-cache` against `oncemore-core cli-as
3.13.18 build ...` (the same command in Rust), wall clock, three runs each,
one after another on the same machine (Linux x86_64, Intel Xeon 2.10 GHz,
4 CPUs, ffmpeg 6.1.1, Python 3.13.18, `cargo build --release`). Both write
the same VIDEO_TS byte for byte.

| Project | Python (s) | Rust (s) |
|---|---|---|
| test disc (`oncemore testdisc --format dvd`, `--fast`): 4 menus, 4 titles, 2 subtitle streams, buttons over a title | 19.86, 20.28, 19.58 | 19.83, 20.86, 21.39 |
| sample project (`oncemore init`), 2-pass | 9.16, 8.80, 8.60 | 8.22, 8.23, 8.66 |

ffmpeg's encodes take nearly all of the time, and both run the same ffmpeg
commands, so the two take about as long. The Rust side does not start
Python (about 0.3 s) and draws the subtitles with the same ffmpeg runs.
