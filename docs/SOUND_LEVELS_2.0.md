# Sound levels, for 2.0.0

Decided on 2026-12-22: the app shows how loud a title's sound is, and this goes in 2.0.0,
not in a 1.6 release. The branch is `claude/sound-levels`.

There already: the waveform of every sound track in the timeline, the Monitor's sound,
*Loudness* (-23, -16 or any LUFS) and *Volume (dB)* of a title, *Titles' loudness* of the disc.

Made on the branch:

* `oncemore/soundlevels.py` and `rust/src/soundlevels.rs`: loudness (LUFS), range (LU) and
  true peak (dBTP) of a file's sound stream, by ffmpeg's ebur128.
* `POST /api/sound_levels {path, stream, stop_id}` in both engines, kept while the file is the same,
  and stopped by `/api/stop`.
* Parity cases (`soundlevels` in `tests/rust_parity_cases.py`, `sound levels` in `tests/rust_gui_parity.py`).
  `tests/test_rust_parity.py` still needs its `check6("soundlevels", …)`.

To make:

1. *Properties of a title*: **Measure**, then "-27.3 LUFS, peak -3.1 dB, range 12 LU", what the build
   will make of it, and one press for -23 LUFS. Cancel while it measures.
2. *Properties of the disc*: every title measured, in a table, so that one that is too quiet is seen,
   with one press for the same loudness.
3. *Monitor*: a level meter while it plays.
4. *Timeline*: the sound tracks taller, so that the waveform can be read.
5. Tests, the manuals, READMEs, a DECISIONS entry (the code says §464; take the next free number).
