#!/bin/bash
# Launch the built app on a sample project and check that the real UI loads.
#   macos/smoke_test.sh dist/Oncemore.app
#
# The app that is released has the Rust engine (Contents/MacOS/oncemore-core;
# DECISIONS §418, §491). It is checked for more than the Python one: no Python
# in it, the engine's startup line, token, a static file and one API
# (macos/engine_check.py), a DVD and a Blu-ray made by the engine with the
# app's own ffmpeg, and then in the app itself, on the buttons a person
# presses, a disc made, stopped on the way, made to the end and made again as
# a Blu-ray (macos/app_tour.js), with nothing left running afterwards (§508).
# Pictures of the screen go into $ONCEMORE_SMOKE_PICTURES when it is set.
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
  about="$(codesign -dv "$APP" 2>&1 || true)"
  if grep -q 'flags=.*runtime' <<< "$about"; then
    grep -q "com.apple.security.device.audio-input" <<< "$signed" || { echo "the app may not use the microphone"; exit 1; }
  fi
  filters="$("$APP/Contents/Resources/ffmpeg/ffmpeg" -hide_banner -filters)"
  for f in afftdn amultiply amix aformat afade adelay apad fade tpad; do
    grep -qE "^ *[^ ]+ +$f " <<< "$filters" || { echo "the app's ffmpeg has no $f"; exit 1; }
  done

  # (what the app names to its engine)
  export ONCEMORE_GUI_STATIC="$APP/Contents/Resources/app/oncemore/gui/static"
  export ONCEMORE_FFMPEG="$APP/Contents/Resources/ffmpeg/ffmpeg" ONCEMORE_FFPROBE="$APP/Contents/Resources/ffmpeg/ffprobe"
  CORE=("$APP/Contents/MacOS/oncemore-core" cli)
  echo "==> bundled engine"
  "${CORE[@]}" --version
  "${CORE[@]}" doctor || true
  "${CORE[@]}" --json doctor > "$TMP/doctor.json" || true
  python3 - "$TMP/doctor.json" "$APP" <<'EOF2'
import json, sys
d = json.load(open(sys.argv[1]))
d = d.get("result", d)
paths = {t["name"]: t["path"] for t in d["tools"]}
for name in ("ffmpeg", "ffprobe"):
    assert paths[name] == sys.argv[2] + "/Contents/Resources/ffmpeg/" + name, paths
assert d["ready"], d
print("doctor: ready, with the app's own ffmpeg and ffprobe")
EOF2
  "${CORE[@]}" init "$TMP/Sample Project" > /dev/null
  echo "==> a DVD and a Blu-ray with the app's ffmpeg"
  "${CORE[@]}" iso "$TMP/Sample Project" -o "$TMP/dvd.iso" > /dev/null
  "${CORE[@]}" iso "$TMP/Sample Project" --format bluray -o "$TMP/bd.iso" > /dev/null
  ls -l "$TMP/dvd.iso" "$TMP/bd.iso"

  echo "==> a disc made, stopped and made again in the app"
  # (its first title long enough to be stopped on the way)
  "${CORE[@]}" init "$TMP/Our Show" > /dev/null
  python3 - "$TMP/Our Show" "$ONCEMORE_FFMPEG" <<'EOF2'
import json, os, subprocess, sys
folder, ffmpeg = sys.argv[1:]
path = os.path.join(folder, "project.oncemore.json")
p = json.load(open(path, encoding="utf-8"))
t = p["titles"][0]
video = os.path.join(folder, t["source"])
kind = os.path.splitext(video)[1]
os.replace(video, video + ".short" + kind)
subprocess.run([ffmpeg, "-v", "error", "-y", "-stream_loop", "11", "-i", video + ".short" + kind, "-c", "copy", video], check=True)
os.remove(video + ".short" + kind)
p["disc"]["label"] = "OUR SHOW"
json.dump(p, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
EOF2
  unset ONCEMORE_GUI_STATIC ONCEMORE_FFMPEG ONCEMORE_FFPROBE   # the app sets its own
  ONCEMORE_CONFIG="$TMP/config" ONCEMORE_UPDATE_AT_START=0 \
  ONCEMORE_PROJECT="$TMP/Our Show" ONCEMORE_SMOKE_RESULT="$TMP/result.json" ONCEMORE_SMOKE_SCRIPT="$ROOT/macos/app_tour.js" \
    "$APP/Contents/MacOS/Oncemore" > "$TMP/app.log" 2>&1 &
  PID=$!
  ENGINE=""
  for n in $(seq 1 1500); do
    # (the engine the app started, seen while it runs)
    [ -z "$ENGINE" ] && ENGINE="$(pgrep -P "$PID" -l -f oncemore-core || true)"
    [ -s "$TMP/result.json" ] && break
    kill -0 "$PID" 2>/dev/null || break
    if [ -n "${ONCEMORE_SMOKE_PICTURES:-}" ] && [ $((n % 8)) = 1 ]; then
      mkdir -p "$ONCEMORE_SMOKE_PICTURES"
      /usr/sbin/screencapture -x "$ONCEMORE_SMOKE_PICTURES/$(printf %04d "$n").png" 2>/dev/null || true
    fi
    sleep 1
  done
  if [ ! -s "$TMP/result.json" ]; then
    echo "no result from the app"; cat "$TMP/app.log"; exit 1
  fi
  cat "$TMP/result.json"; echo
  echo "engine process: ${ENGINE:-(not seen)}"
  [ -n "$ENGINE" ] || { echo "the app did not start oncemore-core"; cat "$TMP/app.log"; exit 1; }
  # (the app quit by itself, as after ⌘Q: its engine and the encoders end with it)
  for _ in $(seq 1 10); do
    pgrep -f "$APP/Contents/" > /dev/null || break
    sleep 1
  done
  if pgrep -l -f "$APP/Contents/"; then echo "these still run after the app is gone"; exit 1; fi
  python3 - "$TMP/result.json" "$TMP/Our Show" <<'EOF2'
import json, os, re, sys
r = json.load(open(sys.argv[1]))
assert not r.get("error"), r
assert r.get("engine") == "rust", r
assert re.fullmatch(r"http://127\.0\.0\.1:[0-9]+", r.get("page", "")), r
# a voice can be recorded: the page is secure, has getUserMedia, and WebKit's recorder writes MP4 (DECISIONS §493)
assert r.get("recorder") == [True, True, True], r
assert r.get("disc") == "OUR SHOW", r
assert (r.get("script") or {}).get("rows", 0) >= 5, r
# the menu bar is the page's (posted to the app): File … Help, in that order
menus = r.get("menus", [])
assert menus[1:] == ["File", "Edit", "Object", "Menu", "Timeline", "View", "Window", "Help"], menus
tour = r.get("script") or {}
assert not tour.get("failed"), tour
assert "Stopped" in (tour.get("stoppedWith") or ""), tour
for kind in ("dvd", "bluray"):
    size = os.path.getsize(tour[kind])
    # (macOS says /private/var for /var)
    assert os.path.realpath(tour[kind]).startswith(os.path.realpath(sys.argv[2]) + os.sep) and size > 1 << 20, (tour[kind], size)
    print(kind, tour[kind], size)
print("smoke test passed: the app started the Rust engine, showed the page its server serves, and made its discs")
EOF2
  echo "==> the DVD the app made, read back"
  export ONCEMORE_FFMPEG="$APP/Contents/Resources/ffmpeg/ffmpeg" ONCEMORE_FFPROBE="$APP/Contents/Resources/ffmpeg/ffprobe"
  "${CORE[@]}" import-disc --list "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["script"]["dvd"])' "$TMP/result.json")"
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
