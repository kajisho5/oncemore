#!/bin/bash
# The app updated as a person does it, on a Mac (DECISIONS §508).
#   macos/update_test.sh dist/Oncemore.app
#
# 1.6.31, the last version on the Python engine, is fetched from its release and
# opens a project. Its own Help > Check for Updates is asked for this app, given
# to it as a release gives it (the zip's name, SHA256SUMS), and downloads it. The
# app downloaded takes the old one's place, opens by itself the project that was
# open last, and saves a change. 1.6.31 is put back and opens that project again.
set -euo pipefail
OLD=1.6.31
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
BUNDLE=io.github.kajisho5.oncemore
KIND=AppleSilicon; [ "$(uname -m)" = x86_64 ] && KIND=Intel
TMP="$(mktemp -d)"; TMP="$(cd "$TMP" && pwd -P)"
# (the app's own settings on this Mac are put back at the end)
defaults export "$BUNDLE" "$TMP/settings.plist" 2>/dev/null || true
back() {
  defaults delete "$BUNDLE" 2>/dev/null || true
  if [ -s "$TMP/settings.plist" ]; then defaults import "$BUNDLE" "$TMP/settings.plist" || true; fi
  rm -rf "$TMP"
}
trap back EXIT
cd "$TMP"
export PATH="/usr/bin:/bin:/usr/sbin:/sbin" ONCEMORE_CONFIG="$TMP/config" ONCEMORE_UPDATE_AT_START=0
mkdir -p Applications Downloads old
INSTALLED="$TMP/Applications/Oncemore.app"

echo "==> $OLD, as it was released"
BASE="https://github.com/kajisho5/oncemore/releases/download/v$OLD"
curl -fsSL --retry 4 --retry-delay 5 -o "old/Oncemore-$OLD-$KIND.zip" "$BASE/Oncemore-$OLD-$KIND.zip"
curl -fsSL --retry 4 --retry-delay 5 -o old/SHA256SUMS "$BASE/SHA256SUMS"
(cd old && grep " Oncemore-$OLD-$KIND.zip\$" SHA256SUMS | shasum -a 256 -c -)
ditto -x -k "old/Oncemore-$OLD-$KIND.zip" Applications
PY="$INSTALLED/Contents/Resources/python/bin/python3"
OLDENV=(env "PYTHONPATH=$INSTALLED/Contents/Resources/app")
"${OLDENV[@]}" "$PY" -s -m oncemore init "$TMP/Our Show" > /dev/null

# what the app shows, by its own report (`launch <report> [NAME=value …]`)
launch() {
  local report="$1"; shift
  env "$@" ONCEMORE_SMOKE_RESULT="$report" "$INSTALLED/Contents/MacOS/Oncemore" > "$report.log" 2>&1 &
  local pid=$!
  for _ in $(seq 1 120); do
    [ -s "$report" ] && break
    kill -0 "$pid" 2>/dev/null || break
    sleep 1
  done
  sleep 1
  pkill -P "$pid" 2>/dev/null || true
  kill "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
  [ -s "$report" ] || { echo "no report from the app"; cat "$report.log"; exit 1; }
  cat "$report"; echo
}
# `shows <report> <disc> <engine>`: the project is open, on that engine
shows() {
  python3 - "$@" <<'EOF'
import json, sys
r = json.load(open(sys.argv[1]))
assert r.get("disc") == sys.argv[2], r
assert r.get("engine", "python") == sys.argv[3], r
assert r.get("navItems", 0) >= 5 and not (r.get("script") or {}).get("failed"), r
EOF
}

echo "==> $OLD opens a project"
launch "$TMP/1.json" ONCEMORE_PROJECT="$TMP/Our Show"
shows "$TMP/1.json" SAMPLE_DISC python

echo "==> its Help > Check for Updates finds this app and downloads it"
VERSION="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$APP/Contents/Info.plist")"
mkdir release
ditto -c -k --keepParent "$APP" "release/Oncemore-$VERSION-$KIND.zip"
(cd release && shasum -a 256 Oncemore-*.zip > SHA256SUMS)
"${OLDENV[@]}" "$PY" -s - "$VERSION" "$TMP/release" "$TMP/Downloads" > "$TMP/downloaded" <<'EOF'
import io, json, os, sys
from oncemore import update
version, folder, downloads = sys.argv[1:]
base = f"https://github.com/kajisho5/oncemore/releases/download/v{version}/"
names = sorted(os.listdir(folder))


class Answer(io.BufferedReader):
    headers = {}


def release(url, accept=None):
    """What GitHub would answer, once this app is its latest release."""
    assert update._allowed(url), url
    if url == update.API_URL:
        return io.BytesIO(json.dumps({"tag_name": "v" + version, "html_url": base, "body": "", "assets": [
            {"name": n, "size": os.path.getsize(os.path.join(folder, n)), "browser_download_url": base + n} for n in names]}).encode())
    return Answer(io.FileIO(os.path.join(folder, url.rsplit("/", 1)[1])))


update._open = release
found = update.check()
assert found["newer"] and found["latest"] == version, found
assert found["asset"], ("the old app sees no file for this Mac", names)
print(update.download(found["asset"], downloads))
EOF
NEW="$(cat "$TMP/downloaded")"
echo "$NEW"

echo "==> it takes the old one's place and opens the project that was open last"
rm -rf "$INSTALLED"
ditto -x -k "$NEW" Applications
cat > "$TMP/rename.js" <<'EOF'
commit((p) => { p.disc.label = "SAVED_BY_THE_NEW"; });
const ok = await window.oncemoreFlush();
return JSON.stringify(ok ? { saved: true } : { failed: "not saved" });
EOF
launch "$TMP/2.json" ONCEMORE_SMOKE_SCRIPT="$TMP/rename.js"
shows "$TMP/2.json" "SAVED_BY_THE_NEW" rust

echo "==> and $OLD again, on what the new one saved"
rm -rf "$INSTALLED"
ditto -x -k "old/Oncemore-$OLD-$KIND.zip" Applications
launch "$TMP/3.json"
shows "$TMP/3.json" "SAVED_BY_THE_NEW" python
echo "update test passed: $OLD found and downloaded $VERSION, which opened its project, and $OLD opened it again"
