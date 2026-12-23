# The speed of 2.0.0: the Rust engine and the Python one

Measured on 2026-12-23 on GitHub's Linux machines, Python 3.11.18, with
`rust/tools/speed.py`. ffmpeg's own encoding is not in any of these numbers.

| | Python | Rust | |
|---|---|---|---|
| 55 parts of the program, 58,381 cases | 111.1 s | 15.2 s | 7.3× (geometric mean 4.2×) |
| a command starts | 118 ms | 1.9 ms | |
| check a project, its media not read | 153.5 ms | 31 ms | 4.9× |
| check a project, its media read | 2484 ms | 1243 ms | 2.0× |
| the app starts | 133 ms | 3.6 ms | 37× |
| the app checks after an edit | 2759 ms | 98 ms | 28× |
| memory, a project open | 55.9 MB | 16.5 MB | 3.4× less |
| memory, after edits | 103 MB | 24 MB | |
| the app's flow chart | 7.8 ms | 30.8 ms | **slower** |

The parts that gained most: subtitle pictures 43.1×, pop-up menus 26.8×,
printables 16.7×, menu rendering 11.9×. Least: project files 1.6×, image
writing 1.3×, and the layer break, 0.7×, where most of the time went into
reading the test's own data.
