#!/usr/bin/env python3
"""The source a release's Mac app was built from, as one archive.

The Rust engine links vtskit and bdmvkit (LGPL) statically, so a release
carries everything needed to build it again with a changed library
(DECISIONS §431, §438; docs/REBUILDING.md).

    python tools/source_archive.py -o DIR [--rev HEAD]

writes DIR/oncemore-<version>-source.tar.gz and prints its path. It holds the
commit's files, not the working folder's.
"""
import argparse
import os
import re
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBRARIES = {"vtskit": ("COPYING", "COPYING.LESSER"),
             "bdmvkit": ("COPYING", "COPYING.LESSER"),
             "udfkit": ("LICENSE", "NOTICE"),
             "dvdcc": ("LICENSE", "NOTICE")}


def needed():
    """The files a build of the engine cannot do without."""
    names = ["LICENSE", "docs/REBUILDING.md", "macos/build_app.sh",
             "macos/build_ffmpeg.sh", "rust/Cargo.toml", "rust/Cargo.lock",
             "rust/src/main.rs", "rust/src/lib.rs"]
    for lib, licences in LIBRARIES.items():
        names += [f"rust/vendor/{lib}/{n}" for n in licences]
        names += [f"rust/vendor/{lib}/rust/Cargo.toml",
                  f"rust/vendor/{lib}/rust/src/lib.rs"]
    return names


def write(out, rev="HEAD", root=ROOT):
    """Write the archive of commit `rev` into the folder `out`; its path."""
    init = subprocess.run(["git", "show", f"{rev}:oncemore/__init__.py"], cwd=root,
                          check=True, capture_output=True, text=True).stdout
    version = re.search(r'^__version__ = "(.+)"', init, re.M).group(1)
    top = f"oncemore-{version}"
    os.makedirs(out, exist_ok=True)
    path = os.path.join(os.path.abspath(out), f"{top}-source.tar.gz")
    subprocess.run(["git", "archive", "--format=tar.gz", f"--prefix={top}/",
                    "-o", path, rev], cwd=root, check=True)
    with tarfile.open(path) as tar:
        names = set(tar.getnames())
    missing = [n for n in needed() if f"{top}/{n}" not in names]
    if missing:
        os.remove(path)
        raise SystemExit("the source archive lacks " + ", ".join(missing))
    return path


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--rev", default="HEAD")
    a = p.parse_args(argv)
    print(write(a.out, a.rev))


if __name__ == "__main__":
    sys.exit(main())
