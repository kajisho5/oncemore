"""Time the Python package and the Rust port on the parity cases.

    python rust/tools/bench.py [--repeat N] [MODULE ...]
    python rust/tools/bench.py --lpcm MINUTES
    python rust/tools/bench.py --pulldown MINUTES

For each ported module (step 4 added zlib, xml, namelist, presetlib,
projectfile, iso, png4 and fontcheck; DECISIONS §402): the cases of tests/rust_parity_cases.py run by
tests/rust_parity_cli.py (Python) and by the Rust driver (built first with
`cargo build --release`), each as its own process, best of 3; and the same
with no cases, which is what starting each costs (Python's start includes
importing oncemore). MODULE names limit the run to those modules;
--repeat N runs each module's cases N times over in one process, for the
sets too small and fast to time once (step 5 added fontfaces, psd and
splitdisc; §406; step 6 report, scenes, avchd, isomake, clips,
slideshow, videots, titlebuttons, linkfx, bdmenu, convertmenu, printables
and psdmenu; §409; step 8c web, scaffold, testdisc, projecttemplates,
clipboard and buildqueue; §421).

--lpcm: lpcmfix.fix_file on long program streams made with ffmpeg as
oncemore's encoder makes them (24-bit 96 kHz stereo, 24-bit 48 kHz stereo,
16-bit 48 kHz stereo, MINUTES long), each implementation on its own copy;
the files they leave are compared too.

--pulldown: pulldown.patch_file on an MPEG-2 elementary stream of film
(23.976 fps, 720x480, 6 Mbit/s, MINUTES long) and
progressive_program_stream on a DVD program stream of 29.97p video made
the same way, each implementation on its own copy; the copies are
compared after."""

import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from tests import rust_parity_cases  # noqa: E402

BIN = os.path.join(ROOT, "rust", "target", "release", "oncemore-core")


def best(cmd, runs=3):
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        subprocess.run(cmd, check=True, capture_output=True, cwd=ROOT)
        out.append(time.perf_counter() - t)
    return min(out)


def lpcm(minutes):
    import filecmp
    import shutil
    subprocess.run(["cargo", "build", "--release", "--quiet", "--manifest-path",
                    os.path.join(ROOT, "rust", "Cargo.toml")], check=True)
    ffmpeg = shutil.which("ffmpeg")
    streams = [("24-bit 96 kHz stereo", rust_parity_cases.LPCM_STREAMS[6]),
               ("24-bit 48 kHz stereo", rust_parity_cases.LPCM_STREAMS[5]),
               ("16-bit 48 kHz stereo", rust_parity_cases.LPCM_STREAMS[0])]
    print(f"{'stream':<24}{'MB':>7}{'packets':>9}{'Python s':>10}{'Rust s':>8}{'ratio':>7}")
    with tempfile.TemporaryDirectory() as tmp:
        for what, (_, codec, rate, channels, framing) in streams:
            src = os.path.join(tmp, "src.mpg")
            rust_parity_cases.lpcm_stream(ffmpeg, src, codec, rate, channels, framing, minutes * 60)
            times, outs = {}, {}
            for name, cmd in (("py", [sys.executable, os.path.join(ROOT, "tests", "rust_parity_cli.py")]),
                              ("rs", [BIN, "parity"])):
                out = outs[name] = os.path.join(tmp, name + ".mpg")
                shutil.copyfile(src, out)
                cases = os.path.join(tmp, name + ".json")
                with open(cases, "w") as f:
                    json.dump([{"fn": "lpcmfix.fix_file", "args": [None, out, 2048 * 512]}], f)
                t = time.perf_counter()
                r = subprocess.run(cmd + [cases], check=True, capture_output=True, cwd=ROOT)
                times[name] = (time.perf_counter() - t, json.loads(r.stdout)["ok"])
            same = filecmp.cmp(outs["py"], outs["rs"], shallow=False)
            if not same or times["py"][1] != times["rs"][1]:
                raise SystemExit(f"{what}: the implementations differ")
            mb = os.path.getsize(src) / 1e6
            print(f"{what:<24}{mb:>7.0f}{times['py'][1]:>9}{times['py'][0]:>10.2f}{times['rs'][0]:>8.2f}"
                  f"{times['py'][0] / times['rs'][0]:>7.1f}")
            for p in [src] + list(outs.values()):
                os.remove(p)


def pulldown(minutes):
    import filecmp
    import shutil
    subprocess.run(["cargo", "build", "--release", "--quiet", "--manifest-path",
                    os.path.join(ROOT, "rust", "Cargo.toml")], check=True)
    ffmpeg = shutil.which("ffmpeg")
    jobs = [("film ES, patch_file", "pulldown.patch_file", "m2v",
             ["-r", "24000/1001", "-f", "mpeg2video"]),
            ("29.97p PS, progressive", "pulldown.progressive", "mpg",
             ["-r", "30000/1001"] + rust_parity_cases.DVD_MUX)]
    print(f"{'stream':<24}{'MB':>7}{'pictures':>10}{'Python s':>10}{'Rust s':>8}{'ratio':>7}")
    with tempfile.TemporaryDirectory() as tmp:
        for what, fn, ext, opts in jobs:
            src = os.path.join(tmp, "src." + ext)
            subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"testsrc2=size=720x480:duration={minutes * 60}", "-c:v", "mpeg2video",
                            "-b:v", "6M", "-g", "12", "-bf", "2"] + opts + [src], check=True)
            times, outs = {}, {}
            for name, cmd in (("py", [sys.executable, os.path.join(ROOT, "tests", "rust_parity_cli.py")]),
                              ("rs", [BIN, "parity"])):
                outs[name] = os.path.join(tmp, f"{name}.{ext}")
                cases = os.path.join(tmp, name + ".json")
                with open(cases, "w") as f:
                    json.dump([{"fn": fn, "args": [src, os.path.join(tmp, "{impl}." + ext), False]}], f)
                t = time.perf_counter()
                r = subprocess.run(cmd + [cases], check=True, capture_output=True, cwd=ROOT)
                times[name] = (time.perf_counter() - t, json.loads(r.stdout)["ok"])
            if not filecmp.cmp(outs["py"], outs["rs"], shallow=False) or times["py"][1] != times["rs"][1]:
                raise SystemExit(f"{what}: the implementations differ")
            mb = os.path.getsize(src) / 1e6
            print(f"{what:<24}{mb:>7.0f}{times['py'][1]['ok']:>10}{times['py'][0]:>10.2f}{times['rs'][0]:>8.2f}"
                  f"{times['py'][0] / times['rs'][0]:>7.1f}")
            for p in [src] + list(outs.values()):
                os.remove(p)


def main(modules=(), repeat=1):
    subprocess.run(["cargo", "build", "--release", "--quiet", "--manifest-path",
                    os.path.join(ROOT, "rust", "Cargo.toml")], check=True)
    py = [sys.executable, os.path.join(ROOT, "tests", "rust_parity_cli.py")]
    with tempfile.TemporaryDirectory() as tmp:
        empty = os.path.join(tmp, "empty.json")
        with open(empty, "w") as f:
            json.dump([], f)
        py0, rs0 = best(py + [empty]), best([BIN, "parity", empty])
        print(f"{'module':<12}{'cases':>7}{'Python s':>11}{'Rust s':>9}{'ratio':>8}{'ratio less start':>18}")
        print(f"{'(start)':<12}{0:>7}{py0:>11.3f}{rs0:>9.3f}")
        total = [0, 0.0, 0.0]
        for module in modules or rust_parity_cases.MODULES:
            cases = rust_parity_cases.cases(module) * repeat
            path = os.path.join(tmp, module + ".json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(cases, f)
            p, r = best(py + [path]), best([BIN, "parity", path])
            total[0] += len(cases)
            total[1] += p - py0
            total[2] += r - rs0
            net = (p - py0) / max(r - rs0, 1e-3)
            print(f"{module:<12}{len(cases):>7}{p:>11.3f}{r:>9.3f}{p / r:>8.1f}{net:>18.1f}")
        print(f"{'all (less start)':<16}{total[0]:>3}{total[1]:>11.3f}{total[2]:>9.3f}"
              f"{total[1] / max(total[2], 1e-9):>8.1f}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--pulldown"]:
        pulldown(int(sys.argv[2]) if len(sys.argv) > 2 else 60)
    elif sys.argv[1:2] == ["--lpcm"]:
        lpcm(int(sys.argv[2]) if len(sys.argv) > 2 else 60)
    else:
        args = sys.argv[1:]
        repeat = 1
        if args[:1] == ["--repeat"]:
            repeat, args = int(args[1]), args[2:]
        main(args, repeat)
