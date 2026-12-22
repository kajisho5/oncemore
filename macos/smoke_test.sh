#!/bin/bash
# Launch the built app on a sample project and check that the real UI loads.
#   macos/smoke_test.sh dist/Oncemore.app
#
# An app built with ONCEMORE_ENGINE=rust (Contents/MacOS/oncemore-core;
# DECISIONS §418) is checked for less, as its server does not answer
# everything the page asks yet: no Python in it, the engine's startup line
# and token, a static file and one API (macos/engine_check.py), and that
# the app starts that engine and shows the page its server serves.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

if [ -x "$APP/Contents/MacOS/oncemore-core" ]; then
  cd "$TMP"
  export PATH="/usr/bin:/bin:/usr/sbin:/sbin"
  export ONCEMORE_CONFIG="$TMP/config"   # (the engine notes the project as recent)
  echo "==> the Rust engine, no Python"
  file "$APP/Contents/MacOS/oncemore-core"
  if [ -e "$APP/Contents/Resources/python" ] ||
     [ -n "$(find "$APP/Contents/Resources/app" -name '*.py' -print -quit)" ]; then
    echo "the app carries Python"; exit 1
  fi
  echo "==> its server: startup line, token, a static file, the project's state"
  cp -R "$ROOT/examples/basic" "$TMP/Engine Project"
  # (the bundle's copy of the page, as the app names it)
  ONCEMORE_GUI_STATIC="$APP/Contents/Resources/app/oncemore/gui/static" \
    python3 "$ROOT/macos/engine_check.py" "$TMP/Engine Project" "$APP/Contents/MacOS/oncemore-core"

  echo "==> what the microphone and the sound of a title need"
  [ -n "$(/usr/libexec/PlistBuddy -c "Print :NSMicrophoneUsageDescription" "$APP/Contents/Info.plist")" ]
  [ -f "$APP/Contents/Resources/ja.lproj/InfoPlist.strings" ]
  # (an app signed for this Mac alone has no entitlements and no hardened runtime: nothing to look at)
  signed="$(codesign -d --entitlements - "$APP" 2>&1 || true)"
  if codesign -dv "$APP" 2>&1 | grep -q 'flags=.*runtime'; then
    grep -q "com.apple.security.device.audio-input" <<< "$signed" || { echo "the app may not use the microphone"; exit 1; }
  fi
  filters="$("$APP/Contents/Resources/ffmpeg/ffmpeg" -hide_banner -filters)"
  for f in afftdn amultiply amix aformat afade adelay apad fade tpad; do
    grep -qE "^ *[^ ]+ +$f " <<< "$filters" || { echo "the app's ffmpeg has no $f"; exit 1; }
  done

  echo "==> launching the app"
  cp -R "$ROOT/examples/basic" "$TMP/Sample Project"
  ONCEMORE_PROJECT="$TMP/Sample Project" ONCEMORE_SMOKE_RESULT="$TMP/result.json" \
    "$APP/Contents/MacOS/Oncemore" > "$TMP/app.log" 2>&1 &
  PID=$!
  ENGINE=""
  for _ in $(seq 1 120); do
    # (the engine the app started, seen while it runs)
    [ -z "$ENGINE" ] && ENGINE="$(pgrep -P "$PID" -l -f oncemore-core || true)"
    [ -s "$TMP/result.json" ] && break
    sleep 1
  done
  pkill -P "$PID" 2>/dev/null || true
  kill "$PID" 2>/dev/null || true
  if [ ! -s "$TMP/result.json" ]; then
    echo "no result from the app"; cat "$TMP/app.log"; exit 1
  fi
  cat "$TMP/result.json"; echo
  echo "engine process: ${ENGINE:-(not seen)}"
  [ -n "$ENGINE" ] || { echo "the app did not start oncemore-core"; cat "$TMP/app.log"; exit 1; }
  python3 - "$TMP/result.json" <<'EOF2'
import json, re, sys
r = json.load(open(sys.argv[1]))
assert not r.get("error"), r
assert r.get("engine") == "rust", r
assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]+", r.get("page", "")), r
# a voice can be recorded: the page is secure, has getUserMedia, and WebKit's recorder writes MP4 (DECISIONS §493)
assert r.get("recorder") == [True, True, True], r
print("smoke test passed: the app started the Rust engine and showed the page its server serves")
EOF2
  exit 0
fi
# away from the checkout: `python -m oncemore` must load the app's own package
cd "$TMP"
PY="$APP/Contents/Resources/python/bin/python3"
export PYTHONPATH="$APP/Contents/Resources/app"
# only macOS's own programs: the app must work without Homebrew
export PATH="/usr/bin:/bin:/usr/sbin:/sbin"

echo "==> bundled engine"
"$PY" -s -m oncemore --version
"$PY" -s -m oncemore doctor || true
"$PY" -s -m oncemore --json doctor > "$TMP/doctor.json" || true
"$PY" - "$TMP/doctor.json" "$APP" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1]))
d = d.get("result", d)
paths = {t["name"]: t["path"] for t in d["tools"]}
import oncemore
assert oncemore.__file__.startswith(sys.argv[2] + "/"), oncemore.__file__
for name in ("ffmpeg", "ffprobe"):
    assert paths[name] == sys.argv[2] + "/Contents/Resources/ffmpeg/" + name, paths
assert d["ready"], d
print("doctor: ready, with the app's own ffmpeg and ffprobe")
EOF
"$PY" -s -m oncemore init "$TMP/Sample Project" >/dev/null

echo "==> a DVD and a Blu-ray with the app's ffmpeg"
"$PY" -s -m oncemore iso "$TMP/Sample Project" -o "$TMP/dvd.iso" >/dev/null
"$PY" -s -m oncemore iso "$TMP/Sample Project" --format bluray -o "$TMP/bd.iso" >/dev/null
ls -l "$TMP/dvd.iso" "$TMP/bd.iso"

echo "==> launching the app"
unset PYTHONPATH   # the app sets its own
ONCEMORE_PROJECT="$TMP/Sample Project" ONCEMORE_SMOKE_RESULT="$TMP/result.json" \
  "$APP/Contents/MacOS/Oncemore" > "$TMP/app.log" 2>&1 &
PID=$!
for _ in $(seq 1 120); do
  [ -s "$TMP/result.json" ] && break
  sleep 1
done
pkill -P "$PID" 2>/dev/null || true   # (the engine it started: SIGTERM skips the app's own clean-up)
kill "$PID" 2>/dev/null || true
if [ ! -s "$TMP/result.json" ]; then
  echo "no result from the app"; cat "$TMP/app.log"; exit 1
fi
cat "$TMP/result.json"; echo
python3 - "$TMP/result.json" <<'EOF'
import json, sys
r = json.load(open(sys.argv[1]))
assert r.get("disc") == "SAMPLE_DISC", r
assert r.get("navItems", 0) >= 5, r
assert r.get("stage") is True, r
# the menu bar is the page's (posted to the app): File … Help, in that order
menus = r.get("menus", [])
assert menus[1:] == ["File", "Edit", "Object", "Menu", "Timeline", "View", "Window", "Help"], menus
print("smoke test passed: the app loaded the project UI and its menu bar")
EOF
