#!/usr/bin/env python3
"""Update oncemore's copy of one of its libraries (vtskit, udfkit, bdmvkit,
dvdcc), from PyPI or from a checkout of its repository.

    python tools/vendor.py udfkit --pypi 0.1.0
    python tools/vendor.py udfkit --pypi            (the latest release)
    python tools/vendor.py udfkit ../udfkit         (a checkout)
    python tools/vendor.py --outdated               (what PyPI has that oncemore does not)
    python tools/vendor.py udfkit --rust 0.3.3      (the Rust crate of that release, from GitHub)
    python tools/vendor.py udfkit --rust 0.3.3 ../udfkit   (the same, from a checkout)

The libraries are worked on, tested and released in their own
repositories; oncemore takes a release (DECISIONS §105).

From PyPI: the release's wheel is downloaded, checked against the SHA-256
PyPI publishes for it and against the version inside it, and the package's
*.py and its licence files are copied; UPSTREAM names the version and the
wheel's digest.

From a checkout (for work not released yet): the package's *.py of that
checkout (its tests stay upstream) are copied, and UPSTREAM names the
checkout's commit. The checkout must be clean and on a commit that its
origin has, so that UPSTREAM names a commit anyone can fetch.

Either way the copy goes into oncemore/_vendor/<library>, replacing what is
there. Run oncemore's tests afterwards.

--rust copies the library's Rust crate (its rust/ folder: Cargo.toml,
Cargo.lock and src/, as the release's commit has them), the files the crate
reads from beside it (its README, the contract it includes) at the same
places, and its licence files into rust/vendor/<library>, replacing what
is there, for oncemore's Rust core (rust/, whose Cargo.toml takes
vendor/<library>/rust as a path dependency; DECISIONS §415). The release is the
tag v<version>, and its Cargo.toml, pyproject.toml and __version__ must all
say that version; UPSTREAM names the tag and its commit. Without a
checkout the tag is cloned from GitHub. rust/Cargo.lock is updated to the
new version. Take the same version as the Python copy (tests/test_vendor.py
checks the two agree), then run cargo test and the Rust parity tests.

--outdated prints "<library> <version oncemore has> <latest on PyPI>", a
line for each library with a newer release; .github/workflows/
library-updates.yml runs it every day and opens a pull request for each.
"""

import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
VENDOR_ROOT = os.path.join(os.path.dirname(HERE), "oncemore", "_vendor")
RUST_ROOT = os.path.join(os.path.dirname(HERE), "rust")
RUST_VENDOR_ROOT = os.path.join(RUST_ROOT, "vendor")

# each library: its licence and the licence files that go with the copy
LIBRARIES = {
    "vtskit": ("LGPL-3.0-or-later", ["COPYING", "COPYING.LESSER"]),
    "udfkit": ("Apache-2.0", ["LICENSE", "NOTICE"]),
    "bdmvkit": ("LGPL-3.0-or-later", ["COPYING", "COPYING.LESSER"]),
    "dvdcc": ("Apache-2.0", ["LICENSE", "NOTICE"]),
}


def header(name):
    licence, files = LIBRARIES[name]
    return (f"{name}, https://github.com/kajisho5/{name} "
            f"({licence}, see {' and '.join(files)})\n")


def git(checkout, *args):
    return subprocess.run(["git", "-C", checkout, *args], check=True, capture_output=True, text=True).stdout.strip()


def _clear(vendor):
    os.makedirs(vendor, exist_ok=True)
    for entry in os.listdir(vendor):
        if entry != "__pycache__":
            path = os.path.join(vendor, entry)
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)


def from_checkout(name, checkout, vendor=None):
    vendor = vendor or os.path.join(VENDOR_ROOT, name)
    files = LIBRARIES[name][1]
    if git(checkout, "status", "--porcelain", "--", name, *files):
        raise SystemExit(f"the {name} checkout has uncommitted changes in {name}/ or its licence")
    commit = git(checkout, "rev-parse", "HEAD")
    branch = git(checkout, "rev-parse", "--abbrev-ref", "HEAD")
    if not git(checkout, "branch", "-r", "--contains", commit):
        raise SystemExit(f"commit {commit[:12]} is not on any remote branch: push it first")
    _clear(vendor)
    copied = []
    entries = sorted(os.listdir(os.path.join(checkout, name)))
    others = [e for e in entries if not e.endswith(".py")
              and e not in ("__pycache__", "py.typed", "tests")]   # (its tests stay upstream)
    if others:
        # (only the package's own modules are copied: anything else would be lost)
        raise SystemExit(f"{name}/ has more than modules ({', '.join(others)}): vendor.py "
                         "copies only the top-level .py files")
    for entry in entries:
        if entry.endswith(".py"):
            shutil.copy(os.path.join(checkout, name, entry), os.path.join(vendor, entry))
            copied.append(entry)
    for f in files:
        shutil.copy(os.path.join(checkout, f), os.path.join(vendor, f))
    where = "main" if branch == "main" else branch
    with open(os.path.join(vendor, "UPSTREAM"), "w", encoding="utf-8") as f:
        f.write(header(name) + f"copied from commit {commit} ({where})\n"
                f"the package {name}/ only; its tests stay upstream\n")
    return f"copied {len(copied)} modules from {name} {commit[:12]} ({where})"


def from_wheel(name, data, version, filename, vendor=None):
    """Copy the package and its licence files out of a wheel's bytes."""
    vendor = vendor or os.path.join(VENDOR_ROOT, name)
    files = LIBRARIES[name][1]
    digest = hashlib.sha256(data).hexdigest()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        modules = sorted(n for n in names if re.fullmatch(rf"{name}/[^/]+\.py", n))
        others = [n for n in names if n.startswith(f"{name}/") and not n.endswith("/")
                  and n not in modules and n != f"{name}/py.typed"
                  and not n.startswith((f"{name}/tests/", f"{name}/__pycache__/"))]
        if others:
            raise SystemExit(f"the {filename} wheel has more than modules in {name}/ "
                             f"({', '.join(others)}): vendor.py copies only the top-level .py files")
        licences = {}
        for f in files:
            found = [n for n in names if re.fullmatch(rf"{name}-[^/]+\.dist-info/(licenses/)?{re.escape(f)}", n)]
            if found:
                licences[f] = found[0]
        if f"{name}/__init__.py" not in modules or len(licences) != len(files):
            missing = [f for f in files if f not in licences]
            raise SystemExit(f"{filename}: no {name} package, or no {', '.join(missing) or 'package'} in it")
        init = z.read(f"{name}/__init__.py").decode("utf-8")
        m = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', init, re.M)
        if not m or m[1] != version:
            raise SystemExit(f"{filename}: {name}/__init__.py says {m and m[1]!r}, not {version!r}")
        _clear(vendor)
        for n in modules:
            with open(os.path.join(vendor, os.path.basename(n)), "wb") as f:
                f.write(z.read(n))
        for f, n in licences.items():
            with open(os.path.join(vendor, f), "wb") as out:
                out.write(z.read(n))
    with open(os.path.join(vendor, "UPSTREAM"), "w", encoding="utf-8") as f:
        f.write(header(name) + f"copied from PyPI {name} {version} ({filename}, sha256 {digest})\n"
                f"the package {name}/ only; its tests stay upstream\n")
    return f"copied {len(modules)} modules from {name} {version} on PyPI"


def _get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def from_pypi(name, version=None, vendor=None):
    base = f"https://pypi.org/pypi/{name}"
    info = json.loads(_get(f"{base}/{version}/json" if version else f"{base}/json"))
    version = info["info"]["version"]
    wheels = [u for u in info["urls"] if u["packagetype"] == "bdist_wheel"]
    if not wheels:
        raise SystemExit(f"{name} {version} has no wheel on PyPI")
    wheel = wheels[0]
    data = _get(wheel["url"])
    if hashlib.sha256(data).hexdigest() != wheel["digests"]["sha256"]:
        raise SystemExit(f"{wheel['filename']}: its SHA-256 is not the one PyPI publishes")
    return from_wheel(name, data, version, wheel["filename"], vendor)


def _version_in(text, pattern):
    m = re.search(pattern, text, re.M)
    return m[1] if m else None


def rust_from_git(name, version, checkout, vendor=None, lock=None):
    """Copy the Rust crate of release `version` (the tag v<version>) out of
    a git checkout of the library: rust/ as the tag's commit has it (only
    the files git tracks, so no build output) and the licence files, into
    rust/vendor/<name>."""
    vendor = vendor or os.path.join(RUST_VENDOR_ROOT, name)
    files = LIBRARIES[name][1]
    tag = f"v{version}"
    try:
        commit = git(checkout, "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}")
    except subprocess.CalledProcessError:
        raise SystemExit(f"{name}: no tag {tag} in {checkout} (git fetch --tags first)") from None
    if not git(checkout, "branch", "-r", "--contains", commit):
        raise SystemExit(f"{tag} ({commit[:12]}) is not on any remote branch: it is not a release")

    def show(path):
        try:
            return subprocess.run(["git", "-C", checkout, "show", f"{commit}:{path}"], check=True,
                                  capture_output=True).stdout
        except subprocess.CalledProcessError:
            raise SystemExit(f"{name} {tag}: no {path}") from None
    cargo = show("rust/Cargo.toml").decode("utf-8")
    said = {"rust/Cargo.toml": _version_in(cargo, r'^version\s*=\s*"([^"]+)"'),
            "pyproject.toml": _version_in(show("pyproject.toml").decode("utf-8"), r'^version\s*=\s*"([^"]+)"'),
            f"{name}/__init__.py": _version_in(show(f"{name}/__init__.py").decode("utf-8"),
                                               r'^__version__\s*=\s*["\']([^"\']+)["\']')}
    wrong = [f"{k} says {v!r}" for k, v in said.items() if v != version]
    if wrong:
        raise SystemExit(f"{name} {tag}: {', '.join(wrong)}, not {version!r}")
    if _version_in(cargo, r'^name\s*=\s*"([^"]+)"') != name:
        raise SystemExit(f"{name} {tag}: rust/Cargo.toml is not the crate {name}")
    listed = git(checkout, "ls-tree", "-r", "--name-only", commit, "rust").splitlines()
    # (and what the crate reads from beside rust/: its README, the contract
    # include_str! takes; kept at the same places, so nothing is edited)
    outside = set()
    for m in re.finditer(r'^(?:readme|license-file)\s*=\s*"([^"]+)"', cargo, re.M):
        outside.add(posixpath.normpath(posixpath.join("rust", m[1])))
    for path in listed:
        if path.endswith(".rs"):
            for m in re.finditer(r'include_(?:str|bytes)!\(\s*"([^"]+)"', show(path).decode("utf-8")):
                outside.add(posixpath.normpath(posixpath.join(posixpath.dirname(path), m[1])))
    outside = sorted(p for p in outside if not p.startswith("rust/"))
    if any(p.startswith("../") for p in outside):
        raise SystemExit(f"{name} {tag}: the crate reads {outside} outside its repository")
    contents = {p: show(p) for p in listed + outside}
    licences = {f: show(f) for f in files}
    _clear(vendor)
    for path, data in contents.items():
        out = os.path.join(vendor, *path.split("/"))
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)
    for f, data in licences.items():
        with open(os.path.join(vendor, f), "wb") as out:
            out.write(data)
    with open(os.path.join(vendor, "UPSTREAM"), "w", encoding="utf-8") as f:
        f.write(header(name) + f"copied from tag {tag}, commit {commit}\n"
                f"the crate rust/ only (the Rust port of the Python package {name} {version}), and what it "
                f"reads beside it ({', '.join(outside) or 'nothing'}); the Python package and its tests "
                f"stay upstream\n")
    _lock(name, version, lock)
    return f"copied the {name} {version} crate ({len(listed)} files, {len(outside)} beside it) from {commit[:12]}"


def _lock(name, version, lock=None):
    """Set the library's version in rust/Cargo.lock, where it is a path
    dependency of oncemore-core (cargo would on the next build)."""
    lock = lock or os.path.join(RUST_ROOT, "Cargo.lock")
    if not os.path.isfile(lock):
        return
    with open(lock, encoding="utf-8") as f:
        text = f.read()
    new = re.sub(rf'(\[\[package\]\]\nname = "{re.escape(name)}"\nversion = )"[^"]*"', rf'\1"{version}"', text)
    if new != text:
        with open(lock, "w", encoding="utf-8") as f:
            f.write(new)


def rust_from_github(name, version, vendor=None):
    """rust_from_git on a clone of the tag from GitHub."""
    import tempfile
    with tempfile.TemporaryDirectory(prefix=f"vendor-{name}-") as tmp:
        subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", f"v{version}",
                        f"https://github.com/kajisho5/{name}", tmp], check=True)
        # (a shallow clone knows no remote branch holds the tag: GitHub's does)
        subprocess.run(["git", "-C", tmp, "fetch", "-q", "--depth", "1", "origin",
                        f"+refs/tags/v{version}:refs/tags/v{version}", "+HEAD:refs/remotes/origin/HEAD"],
                       check=True)
        tip = git(tmp, "rev-parse", "refs/remotes/origin/HEAD")
        tag = git(tmp, "rev-parse", f"refs/tags/v{version}^{{commit}}")
        if tip != tag:
            # (the tag is behind the default branch: take its history to check)
            subprocess.run(["git", "-C", tmp, "fetch", "-q", "--unshallow", "origin"], check=True)
        return rust_from_git(name, version, tmp, vendor)


def rust_carried_version(name, vendor=None):
    """The version of the crate copy rust/vendor/<name> holds."""
    vendor = vendor or os.path.join(RUST_VENDOR_ROOT, name)
    try:
        with open(os.path.join(vendor, "rust", "Cargo.toml"), encoding="utf-8") as f:
            return _version_in(f.read(), r'^version\s*=\s*"([^"]+)"')
    except FileNotFoundError:
        return None


def carried_version(name, vendor=None):
    """The version of the copy oncemore carries (its __version__)."""
    vendor = vendor or os.path.join(VENDOR_ROOT, name)
    with open(os.path.join(vendor, "__init__.py"), encoding="utf-8") as f:
        m = re.search(r'^__version__ = "([^"]+)"', f.read(), re.M)
    return m[1] if m else None


def latest_version(name):
    return json.loads(_get(f"https://pypi.org/pypi/{name}/json"))["info"]["version"]


def _key(version):
    return tuple(int(x) if x.isdigit() else -1 for x in re.split(r"[.+-]", version or "0"))


def outdated(latest=latest_version, vendor_root=None):
    """[(library, version carried, newer version on PyPI)]."""
    out = []
    for name in LIBRARIES:
        vendor = os.path.join(vendor_root or VENDOR_ROOT, name)
        if not os.path.isdir(vendor):
            continue
        have, new = carried_version(name, vendor), latest(name)
        if _key(new) > _key(have):
            out.append((name, have, new))
    return out


def main(argv):
    args = argv[1:]
    if args == ["--outdated"]:
        for row in outdated():
            print(*row)
        return 0
    if not args or args[0] not in LIBRARIES:
        print(__doc__, file=sys.stderr)
        return 2
    name, rest = args[0], args[1:]
    if rest[:1] == ["--rust"] and len(rest) in (2, 3):
        if len(rest) == 3:
            done = rust_from_git(name, rest[1], os.path.abspath(rest[2]))
        else:
            done = rust_from_github(name, rest[1])
        print(f"{done} into {os.path.relpath(os.path.join(RUST_VENDOR_ROOT, name))}")
        return 0
    if rest[:1] == ["--pypi"] and len(rest) <= 2:
        done = from_pypi(name, rest[1] if len(rest) == 2 else None)
    elif len(rest) == 1 and os.path.isdir(os.path.join(rest[0], name)):
        done = from_checkout(name, os.path.abspath(rest[0]))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    print(f"{done} into {os.path.relpath(os.path.join(VENDOR_ROOT, name))}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
