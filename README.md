# The film for oncemore 2.0

A path tracer, a denoiser hook and the shots of the film, in Rust with the
standard library only. This branch is not for `main`.

* `engine/` draws the frames: `film still <frames> -o <dir> --root <this folder>`.
* `data/parts.txt` holds the measured ratios, Python time over Rust time.
* `src/` turns the open fonts into outlines (`fonts/*.txt`, not kept here).
* `sq/` is the square film (1080 x 1080), the one that is made. `sq.sh` draws
  small stills, `crops.sh` parts of frames at their full size, `sqdraft.sh` a
  small moving draft, `tm.sh` measures the noise.

## Not kept here, all of it CC0

* The light of the studios (`hdri/`, `src/hdr.py`): `wooden_studio_05`,
  `wooden_studio_17`, `wooden_studio_19` and `ferndale_studio_07`, 2K, from
  [Poly Haven](https://polyhaven.com/hdris).
* What the surfaces are like (`tex/`, `src/packtex.py`): `Fingerprints009`,
  `Scratches003`, `Metal009`, `Concrete030`, `Rust005`,
  `SurfaceImperfections003` and `SurfaceImperfections013`, 1K, from
  [ambientCG](https://ambientcg.com).

## The teasers before it

`before/1`, `before/2` and `before/3` hold the code of the three teasers that
were made before the film: flat pictures drawn by `film.py`, put together by
`build.sh`. The songs are not kept here, nor the pictures of the app, which
`before/1/capture/*.js` takes.
