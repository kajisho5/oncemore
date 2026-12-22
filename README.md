# The film for oncemore 2.0

A path tracer, a denoiser hook and the shots of the film, in Rust with the
standard library only. This branch is not for `main`.

* `engine/` draws the frames: `film still <frames> -o <dir> --root <this folder>`.
* `data/parts.txt` holds the measured ratios, Python time over Rust time.
* `src/` turns the open fonts into outlines (`fonts/*.txt`, not kept here).
