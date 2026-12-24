# The speed of 2.0.0: the Rust engine and the Python one

Measured on 2026-12-23 on GitHub's Linux machines, Python 3.11.18, with
`rust/tools/speed.py`. ffmpeg's own encoding is not in any of these numbers.

| | Python | Rust | |
|---|---|---|---|
| 55 parts of the program, 58,381 cases | 111.1 s | 15.2 s | 7.3× (geometric mean 4.2×) |
| of these: menu rendering, 587 cases | 8.35 s | 0.704 s | 11.9× |
| of these: DVD authoring, 3669 cases | 11.8 s | 1.56 s | 7.5× |
| a command starts | 118 ms | 1.9 ms | |
| check a project, its media not read | 153.5 ms | 31 ms | 4.9× |
| check a project, its media read | 2484 ms | 1243 ms | 2.0× |
| the app starts | 133 ms | 3.6 ms | 37× |
| the app checks after an edit | 2759 ms | 98 ms | 28× |
| memory, a project open | 55.9 MB | 16.5 MB | 3.4× less |
| memory, after edits | 103 MB | 24 MB | |
| the app's flow chart | 7.8 ms | 30.8 ms | **slower** |

The parts that gained most: subtitle pictures 43.1×, update check 42.2×, pop-up menus 26.8×, printables 16.7×, command texts 13.0×, menu rendering 11.9×.
The least: PNG 1.5×, font check 1.5×, scene detection 1.4×, image writing 1.3×, layer break 0.7×
(the last is slower in Rust).

## An hour of sound or picture, passed through

| | size | Python | Rust | |
|---|---|---|---|---|
| 24-bit 96 kHz stereo | 2113 MB | 12.33 s | 19.78 s | **slower** (0.6×) |
| 24-bit 48 kHz stereo | 1056 MB | 1.62 s | 0.19 s | 8.5× |
| 16-bit 48 kHz stereo | 704 MB | 0.91 s | 0.12 s | 7.6× |
| film ES, patch_file | 2050 MB | 20.1 s | 2.09 s | 9.6× |
| 29.97p PS, progressive | 2379 MB | 28.16 s | 4.71 s | 6.0× |

The first line was 5.1× faster in Rust with a third as much sound (704 MB,
1.79 s and 0.35 s); why the long one is slower is not known.
