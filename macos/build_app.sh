#!/bin/bash
# Build dist/Oncemore.app (and dist/Oncemore-<version>-<kind>.zip, the kind of
# Mac it is for: AppleSilicon or Intel) on macOS.
#
#   macos/build_app.sh                 # ad-hoc signed, for local use / CI artifacts
#   CODESIGN_IDENTITY="Developer ID Application: Name (TEAMID)" macos/build_app.sh
#
# The app bundles a standalone CPython (python-build-standalone, pinned
# release, checksum-verified), the oncemore package and its own ffmpeg and
# ffprobe (macos/build_ffmpeg.sh), so users need nothing else. Needs: Xcode
# 26 or later (swiftc, codesign, iconutil, sips, and actool for the layered
# icon), `gh` (to fetch the Python build) and what build_ffmpeg.sh needs
# (pkg-config, meson, ninja; nasm on Intel).
#
# Environment:
#   ARCH=arm64|x86_64     this machine's architecture (the default; the build runs
#                         the app's Python and ffmpeg, so it cannot cross-build)
#   PY_TAG, PY_MINOR      python-build-standalone release and Python version
#   CODESIGN_IDENTITY     signing identity (default "-" = ad-hoc)
#   NO_LAYERED_ICON=1     leave out the macOS 26 layered icon (no Xcode 26)
#   NO_FFMPEG=1           leave out ffmpeg (a development build: Homebrew's is used)
#   FFMPEG_CACHE          where build_ffmpeg.sh keeps sources and builds
#   NOTARIZE=1            notarize + staple (needs APPLE_ID, APPLE_TEAM_ID,
#                         APPLE_APP_PASSWORD and a Developer ID identity)
#   ONCEMORE_ENGINE=python|rust
#                         the engine the app runs (default rust; python is what
#                         1.x shipped, DECISIONS §491). rust: `cargo build --release` of rust/ for
#                         ARCH, put in Contents/MacOS/oncemore-core, and no
#                         Python and no oncemore package, only the package's
#                         data files (gui/static, the schemas) in Contents/Resources/app/oncemore. Needs
#                         cargo (rustup); DECISIONS §418.
#   CARGO_TARGET_DIR      where cargo builds (default rust/target)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${OUT:-$ROOT/dist}"
ARCH="${ARCH:-$(uname -m)}"
PY_TAG="${PY_TAG:-20260924}"
PY_MINOR="${PY_MINOR:-3.12}"
IDENTITY="${CODESIGN_IDENTITY:--}"
ENGINE="${ONCEMORE_ENGINE:-rust}"
case "$ARCH" in
  arm64) PBS_ARCH=aarch64; KIND=AppleSilicon ;;
  x86_64) PBS_ARCH=x86_64; KIND=Intel ;;
  *) echo "unsupported ARCH $ARCH" >&2; exit 2 ;;
esac
# (the Rust engine's target: the same Mac)
RUST_TARGET="$PBS_ARCH-apple-darwin"
case "$ENGINE" in
  python|rust) ;;
  *) echo "unsupported ONCEMORE_ENGINE $ENGINE (python or rust)" >&2; exit 2 ;;
esac

VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/oncemore/__init__.py")"
BUILD="$(git -C "$ROOT" rev-list --count HEAD 2>/dev/null || echo 1)"
APP="$OUT/Oncemore.app"
echo "==> oncemore $VERSION ($BUILD) for $ARCH, the $ENGINE engine"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources/app"

echo "==> compiling the app shell"
swiftc -O -target "$ARCH-apple-macos12.0" \
  -o "$APP/Contents/MacOS/Oncemore" "$ROOT/macos/Oncemore/main.swift" \
  -framework Cocoa -framework WebKit -framework UserNotifications

sed -e "s/@VERSION@/$VERSION/g" -e "s/@BUILD@/$BUILD/g" "$ROOT/macos/Info.plist" \
  > "$APP/Contents/Info.plist"
plutil -lint "$APP/Contents/Info.plist"
# the project package type (a folder named *.oncemore opens in the app; DECISIONS §212)
[ "$(/usr/libexec/PlistBuddy -c "Print :UTExportedTypeDeclarations:0:UTTypeIdentifier" \
     "$APP/Contents/Info.plist")" = "io.github.kajisho5.oncemore.project" ]

echo "==> icon"
ICONSET="$OUT/AppIcon.iconset"
rm -rf "$ICONSET"; mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
  sips -z $s $s "$ROOT/macos/AppIcon.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  d=$((s * 2))
  sips -z $d $d "$ROOT/macos/AppIcon.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
rm -rf "$ICONSET"

# macOS 26 and later: the layered icon (macos/AppIcon.icon, made by
# docs/images/logo/make_logo.py), compiled into Assets.car and named by
# CFBundleIconName; the system masks it and adds its light. Earlier macOS
# keep AppIcon.icns. Needs Xcode 26 or later (actool reading .icon);
# NO_LAYERED_ICON=1 builds without it.
if [ -z "${NO_LAYERED_ICON:-}" ]; then
  echo "==> layered icon (Xcode at ${DEVELOPER_DIR:-$(xcode-select -p)})"
  ICONTMP="$OUT/AppIcon.actool"
  rm -rf "$ICONTMP"; mkdir -p "$ICONTMP"
  xcrun actool "$ROOT/macos/AppIcon.icon" --compile "$ICONTMP" \
    --output-format human-readable-text --notices --warnings --errors \
    --output-partial-info-plist "$ICONTMP/partial.plist" \
    --app-icon AppIcon --include-all-app-icons --enable-on-demand-resources NO \
    --development-region en --target-device mac --minimum-deployment-target 12.0 \
    --platform macosx
  # (only the asset catalog: actool's own AppIcon.icns is smaller than ours)
  cp "$ICONTMP/Assets.car" "$APP/Contents/Resources/Assets.car"
  # (read whole: grep -q would stop assetutil midway, and pipefail fails)
  info="$(xcrun assetutil --info "$APP/Contents/Resources/Assets.car")"
  grep -q 'AppIcon' <<< "$info" || { echo "Assets.car has no AppIcon" >&2; exit 1; }
  rm -rf "$ICONTMP"
else
  /usr/libexec/PlistBuddy -c "Delete :CFBundleIconName" "$APP/Contents/Info.plist"
fi

if [ "$ENGINE" = python ] && [ -z "${NO_PYTHON:-}" ]; then
  echo "==> Python $PY_MINOR (python-build-standalone $PY_TAG)"
  CACHE="${PY_CACHE:-$OUT/.cache}"
  mkdir -p "$CACHE"
  PATTERN="cpython-$PY_MINOR.*+$PY_TAG-$PBS_ARCH-apple-darwin-install_only.tar.gz"
  if ! ls "$CACHE"/$PATTERN >/dev/null 2>&1; then
    gh release download "$PY_TAG" -R astral-sh/python-build-standalone -D "$CACHE" \
      -p "$PATTERN" --clobber
  fi
  # (the checksums are fetched until they are there: never an unchecked interpreter)
  SUMS="$CACHE/SHA256SUMS-$PY_TAG"
  if [ ! -s "$SUMS" ]; then
    gh release download "$PY_TAG" -R astral-sh/python-build-standalone -D "$CACHE" \
      -p "SHA256SUMS" --clobber
    mv "$CACHE/SHA256SUMS" "$SUMS"
  fi
  TARBALL="$(ls "$CACHE"/$PATTERN | head -1)"
  (cd "$CACHE" && grep " $(basename "$TARBALL")\$" "$SUMS" | shasum -a 256 -c -)
  tar -xzf "$TARBALL" -C "$APP/Contents/Resources"
  PYLIB="$APP/Contents/Resources/python/lib/python$PY_MINOR"
  # trim what a DVD tool never uses (~40 MB)
  rm -rf "$PYLIB"/test "$PYLIB"/idlelib "$PYLIB"/tkinter "$PYLIB"/turtledemo \
         "$PYLIB"/ensurepip "$PYLIB"/lib2to3 "$PYLIB"/pydoc_data \
         "$PYLIB"/lib-dynload/_tkinter.* \
         "$APP/Contents/Resources/python/lib"/{tcl,tk,itcl,thread,libtcl,libtk}* \
         "$APP/Contents/Resources/python/share"
  find "$APP/Contents/Resources/python" -name '__pycache__' -prune -exec rm -rf {} +
  "$APP/Contents/Resources/python/bin/python3" -c "import sys, ssl, zlib, json; print(sys.version)"
fi

if [ -z "${NO_FFMPEG:-}" ]; then
  echo "==> ffmpeg and ffprobe"
  FF="$OUT/ffmpeg-$ARCH"
  ARCH="$ARCH" FFMPEG_CACHE="${FFMPEG_CACHE:-$OUT/.cache/ffmpeg}" "$ROOT/macos/build_ffmpeg.sh" "$FF"
  mkdir -p "$APP/Contents/Resources/ffmpeg"
  cp "$FF/ffmpeg" "$FF/ffprobe" "$FF/README.txt" "$APP/Contents/Resources/ffmpeg/"
  cp -R "$FF/licenses" "$APP/Contents/Resources/ffmpeg/licenses"
  # (the sources stay in $FF/sources: a release attaches them)
fi

if [ "$ENGINE" = rust ]; then
  # The Rust engine (DECISIONS §418): one binary beside the app's own,
  # built for this Mac's kind, as old a macOS as the app shell, and without
  # its symbols (the zip is smaller; a crash still names the functions) and
  # without what only the tests start (--no-default-features; DECISIONS §505).
  echo "==> the Rust engine (rust/, $RUST_TARGET)"
  if command -v rustup >/dev/null 2>&1; then
    rustup target add "$RUST_TARGET"
  fi
  export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$ROOT/rust/target}"
  MACOSX_DEPLOYMENT_TARGET=12.0 CARGO_PROFILE_RELEASE_STRIP=symbols \
    cargo build --release --locked --manifest-path "$ROOT/rust/Cargo.toml" \
      --target "$RUST_TARGET" --bin oncemore-core --no-default-features
  cp "$CARGO_TARGET_DIR/$RUST_TARGET/release/oncemore-core" "$APP/Contents/MacOS/oncemore-core"
  [ "$(lipo -archs "$APP/Contents/MacOS/oncemore-core")" = "$ARCH" ] ||
    { echo "oncemore-core is not built for $ARCH" >&2; exit 1; }
  # the package's data files only (the page and the schemas), laid out as in
  # the package; no Python. (The web player is in the engine; the style guide
  # is for those who work on the page.)
  echo "==> oncemore data files"
  (cd "$ROOT" && find oncemore \( -path oncemore/_vendor -o -path oncemore/webplayer -o -name 'styleguide.*' \) -prune -o -type f \
     ! -name '*.py' ! -name '*.pyc' ! -path '*/__pycache__/*' -print) |
  while IFS= read -r f; do
    mkdir -p "$APP/Contents/Resources/app/$(dirname "$f")"
    cp "$ROOT/$f" "$APP/Contents/Resources/app/$f"
  done
  [ -f "$APP/Contents/Resources/app/oncemore/gui/static/index.html" ]
  if [ -e "$APP/Contents/Resources/python" ] ||
     [ -n "$(find "$APP/Contents/Resources/app" -name '*.py' -print -quit)" ]; then
    echo "the Rust build carries Python" >&2; exit 1
  fi
  # the licences of the libraries linked into the engine, and where their
  # source is: "About oncemore" shows Credits.html (DECISIONS §438)
  for lib in vtskit bdmvkit udfkit dvdcc; do
    mkdir -p "$APP/Contents/Resources/licenses/$lib"
    for f in COPYING COPYING.LESSER LICENSE NOTICE; do
      [ ! -f "$ROOT/rust/vendor/$lib/$f" ] ||
        cp "$ROOT/rust/vendor/$lib/$f" "$APP/Contents/Resources/licenses/$lib/"
    done
  done
  sed "s/@VERSION@/$VERSION/g" "$ROOT/macos/Credits.html" > "$APP/Contents/Resources/Credits.html"
else
  echo "==> oncemore package"
  cp -R "$ROOT/oncemore" "$APP/Contents/Resources/app/"
  find "$APP/Contents/Resources/app" -name '__pycache__' -prune -exec rm -rf {} +
fi
cp "$ROOT/LICENSE" "$APP/Contents/Resources/LICENSE.txt"
# what macOS asks before the microphone, in Japanese
mkdir -p "$APP/Contents/Resources/ja.lproj"
cp "$ROOT/macos/ja.lproj/InfoPlist.strings" "$APP/Contents/Resources/ja.lproj/InfoPlist.strings"
plutil -lint "$APP/Contents/Resources/ja.lproj/InfoPlist.strings"

echo "==> signing ($IDENTITY)"
SIGN_OPTS=(--force --sign "$IDENTITY" --timestamp=none)
if [ "$IDENTITY" != "-" ]; then
  SIGN_OPTS=(--force --sign "$IDENTITY" --timestamp --options runtime
             --entitlements "$ROOT/macos/entitlements.plist")
fi
# nested Mach-O files first (inside-out), then the bundle
while IFS= read -r -d '' f; do
  if [[ "$(file -b "$f")" == *Mach-O* ]]; then
    codesign "${SIGN_OPTS[@]}" "$f"
  fi
done < <(find "$APP/Contents/Resources" -type f \( -perm -u+x -o -name '*.so' -o -name '*.dylib' \) -print0)
# the Rust engine beside the app's own executable: the hardened runtime
# and a timestamp as every other, but none of the entitlements, which only
# the Python interpreter needs (it loads code it did not sign; §418)
if [ -f "$APP/Contents/MacOS/oncemore-core" ]; then
  if [ "$IDENTITY" != "-" ]; then
    codesign --force --sign "$IDENTITY" --timestamp --options runtime "$APP/Contents/MacOS/oncemore-core"
  else
    codesign "${SIGN_OPTS[@]}" "$APP/Contents/MacOS/oncemore-core"
  fi
fi
codesign "${SIGN_OPTS[@]}" "$APP"
codesign --verify --strict --verbose=2 "$APP"

# (named for the kind of Mac, which people know, not the CPU architecture)
ZIP="$OUT/Oncemore-$VERSION-$KIND.zip"
rm -f "$ZIP"
ditto -c -k --keepParent "$APP" "$ZIP"

if [ -n "${NOTARIZE:-}" ]; then
  echo "==> notarizing"
  xcrun notarytool submit "$ZIP" --apple-id "$APPLE_ID" --team-id "$APPLE_TEAM_ID" \
    --password "$APPLE_APP_PASSWORD" --wait
  # the ticket is fetched from Apple's servers, which sometimes drop the
  # connection right after the submission is accepted (validating asks the
  # same servers): try a few times
  for try in 1 2 3 4 5; do
    if xcrun stapler staple "$APP" && xcrun stapler validate "$APP"; then break; fi
    if [ "$try" = 5 ]; then echo "stapling failed $try times" >&2; exit 1; fi
    echo "stapling failed (try $try); trying again in $((try * 20)) s"
    sleep $((try * 20))
  done
  rm -f "$ZIP"
  ditto -c -k --keepParent "$APP" "$ZIP"
fi

du -sh "$APP" "$ZIP"
# (the zip's size in bytes, which §418 compares between the two engines)
echo "==> zip: $(stat -f %z "$ZIP") bytes, the $ENGINE engine"
echo "==> $APP"
