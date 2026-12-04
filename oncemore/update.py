"""Help > Check for Updates: the one place oncemore reaches the network, and
only when someone chooses it (DECISIONS §145).

`check()` asks GitHub for the latest release of oncemore; `download()`
fetches the Mac app's zip for this Mac (Apple silicon or Intel) into the
Downloads folder, checking it against the SHA-256 the release lists in
SHA256SUMS before it keeps it. Nothing is installed or run: the person
unzips the app and replaces the old one. HTTPS to GitHub's hosts only
(the release files redirect to its download host); nothing about the
person or the machine is sent but what any download sends.
"""

import hashlib
import json
import os
import platform
import re
import ssl
import sys
import urllib.parse
import urllib.request

from . import __version__
from .errors import OncemoreError

REPO = "kajisho5/oncemore"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{REPO}/releases"
HOSTS = ("api.github.com", "github.com", "objects.githubusercontent.com",
         "release-assets.githubusercontent.com")
SCHEMES = ("https",)
TIMEOUT = 20


def version_tuple(v):
    return tuple(int(n) for n in re.findall(r"\d+", v)[:3])


def _allowed(url):
    u = urllib.parse.urlsplit(url)
    return u.scheme in SCHEMES and (u.hostname or "") in HOSTS


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to the hosts allowed."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed(newurl):
            raise OncemoreError(f"refused a redirect to {urllib.parse.urlsplit(newurl).hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _context():
    """The TLS context: the system's certificates (the Python inside the Mac
    app finds none of its own, so macOS's /etc/ssl/cert.pem is used)."""
    ctx = ssl.create_default_context()
    if sys.platform == "darwin" and os.path.isfile("/etc/ssl/cert.pem"):
        ctx.load_verify_locations("/etc/ssl/cert.pem")
    return ctx


def _open(url, accept=None):
    if not _allowed(url):
        raise OncemoreError(f"not a GitHub address: {url}")
    opener = urllib.request.build_opener(_Redirects(),
                                         urllib.request.HTTPSHandler(context=_context()))
    req = urllib.request.Request(url, headers={
        "User-Agent": f"oncemore/{__version__}", **({"Accept": accept} if accept else {})})
    try:
        return opener.open(req, timeout=TIMEOUT)
    except OncemoreError:
        raise
    except OSError as e:          # (URLError, a timeout, a refused connection)
        raise OncemoreError("cannot reach GitHub", hint="Check the internet connection, "
                            f"or open {RELEASES_URL} in a browser.",
                            details={"reason": str(getattr(e, "reason", e))})


def mac_kind(machine=None):
    """The word in the Mac app's zip name for this Mac, None elsewhere."""
    if sys.platform != "darwin" and machine is None:
        return None
    m = (machine or platform.machine()).lower()
    return "AppleSilicon" if m in ("arm64", "aarch64") else "Intel" if m == "x86_64" else None


def _asset_for(assets, version, kind):
    # (up to 1.4.0 the zips were named for the CPU architecture)
    names = [f"Oncemore-{version}-{kind}.zip",
             f"Oncemore-{version}-{'arm64' if kind == 'AppleSilicon' else 'x86_64'}.zip"]
    for name in names:
        for a in assets:
            if a.get("name") == name:
                return a
    return None


def check(machine=None):
    """{"current", "latest", "newer", "notes", "url", "asset"} for the latest
    release (asset: the zip for this Mac, or None off a Mac)."""
    with _open(API_URL, "application/vnd.github+json") as r:
        rel = json.load(r)
    latest = (rel.get("tag_name") or "").lstrip("v")
    if not latest:
        raise OncemoreError("GitHub gave no release")
    kind = mac_kind(machine)
    assets = rel.get("assets") or []
    asset = _asset_for(assets, latest, kind) if kind else None
    sums = next((a for a in assets if a.get("name") == "SHA256SUMS"), None)
    return {"current": __version__, "latest": latest,
            "newer": version_tuple(latest) > version_tuple(__version__),
            "notes": rel.get("body") or "", "url": rel.get("html_url") or RELEASES_URL,
            "asset": ({"name": asset["name"], "size": asset.get("size"),
                       "url": asset["browser_download_url"],
                       "sums": sums and sums["browser_download_url"]} if asset else None)}


def downloads_dir():
    d = os.path.join(os.path.expanduser("~"), "Downloads")
    return d if os.path.isdir(d) else os.path.expanduser("~")


def download(asset, folder=None, progress=None):
    """Fetch `asset` (from check) into `folder` (the Downloads folder),
    checked against its line in SHA256SUMS; returns the file's path.
    progress(received, total) is called as it comes."""
    if not asset.get("sums"):
        raise OncemoreError("the release lists no SHA256SUMS: not downloaded")
    with _open(asset["sums"]) as r:
        sums = r.read(1 << 20).decode("utf-8", "replace")
    want = next((line.split()[0].lower() for line in sums.splitlines()
                 if len(line.split()) == 2 and line.split()[1].lstrip("*") == asset["name"]), None)
    if not want or not re.fullmatch(r"[0-9a-f]{64}", want):
        raise OncemoreError(f"SHA256SUMS has no line for {asset['name']}: not downloaded")
    folder = folder or downloads_dir()
    dest = os.path.join(folder, asset["name"])
    base, ext = os.path.splitext(dest)
    n = 2
    while os.path.exists(dest):
        dest, n = f"{base}-{n}{ext}", n + 1
    part = dest + ".part"
    h = hashlib.sha256()
    got = 0
    try:
        with _open(asset["url"]) as r, open(part, "wb") as f:
            total = int(r.headers.get("Content-Length") or asset.get("size") or 0)
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if progress:
                    progress(got, total)
        if h.hexdigest() != want:
            raise OncemoreError(f"{asset['name']} does not match its SHA-256: not kept",
                                hint="Try again, or download it from the releases page.")
        os.replace(part, dest)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return dest
