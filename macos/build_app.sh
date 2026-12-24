#!/bin/bash
# Build dist/Oncemore.app (and dist/Oncemore-<version>-<kind>.zip, the kind of
# Mac it is for: AppleSilicon or Intel) on macOS.
#
#   macos/build_app.sh                 # ad-hoc signed, for local use / CI artifacts
#   CODESIGN_IDENTITY="Developer ID Application: Name (TEAMID)" macos/build_app.sh
#
# The app has the engine (rust/, built here; DECISIONS §418), the page with its
# fonts and schemas, and its own ffmpeg and ffprobe (macos/build_ffmpeg.sh), so
# users need nothing else. Needs: Xcode 26 or later (swiftc, codesign, iconutil,
# sips, and actool for the layered icon), cargo (rustup) and what build_ffmpeg.sh
# needs (pkg-config, meson, ninja; nasm on Intel).
#
# Environment:
#   ARCH=arm64|x86_64     this machine's architecture (the default; the build runs
#                         the app's ffmpeg, so it cannot cross-build)
#   CODESIGN_IDENTITY     signing identity (default "-" = ad-hoc)
#   NO_LAYERED_ICON=1     leave out the macOS 26 layered icon (no Xcode 26)
#   NO_FFMPEG=1           leave out ffmpeg (a development build: Homebrew's is used)
#   FFMPEG_CACHE          where build_ffmpeg.sh keeps sources and builds
#   NOTARIZE=1            notarize + staple (needs APPLE_ID, APPLE_TEAM_ID,
#                         APPLE_APP_PASSWORD and a Developer ID identity)
#   CARGO_TARGET_DIR      where cargo builds (default rust/target)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${OUT:-$ROOT/dist}"
ARCH="${ARCH:-$(uname -m)}"
IDENTITY="${CODESIGN_IDENTITY:--}"
case "$ARCH" in
  arm64) RUST_TARGET=aarch64-apple-darwin; KIND=AppleSilicon ;;
  x86_64) RUST_TARGET=x86_64-apple-darwin; KIND=Intel ;;
  *) echo "unsupported ARCH $ARCH" >&2; exit 2 ;;
esac

VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/oncemore/__init__.py")"
BUILD="$(git -C "$ROOT" rev-list --count HEAD 2>/dev/null || echo 1)"
APP="$OUT/Oncemore.app"
echo "==> oncemore $VERSION ($BUILD) for $ARCH"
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

if [ -z "${NO_FFMPEG:-}" ]; then
  echo "==> ffmpeg and ffprobe"
  FF="$OUT/ffmpeg-$ARCH"
  ARCH="$ARCH" FFMPEG_CACHE="${FFMPEG_CACHE:-$OUT/.cache/ffmpeg}" "$ROOT/macos/build_ffmpeg.sh" "$FF"
  mkdir -p "$APP/Contents/Resources/ffmpeg"
  cp "$FF/ffmpeg" "$FF/ffprobe" "$FF/README.txt" "$APP/Contents/Resources/ffmpeg/"
  # (what the engine has come to need since build_ffmpeg.sh was written: its own list, which takes these over the next
  # time it changes, is checked when ffmpeg is built)
  FILTERS="blackdetect freezedetect"
  has="$("$FF/ffmpeg" -hide_banner -filters | awk '{print $2}')"
  for f in $FILTERS; do
    grep -qx "$f" <<< "$has" || { echo "error: the app's ffmpeg has no $f" >&2; exit 1; }
  done
  cp -R "$FF/licenses" "$APP/Contents/Resources/ffmpeg/licenses"
  # (the sources stay in $FF/sources: a release attaches them)
fi

# The engine (DECISIONS §418): one program beside the app's own,
# built for this Mac's kind, as old a macOS as the app shell, and without
# its symbols (the zip is smaller; a crash still names the functions) and
# without what only the tests start (--no-default-features; DECISIONS §505).
echo "==> the engine (rust/, $RUST_TARGET)"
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
# the package's data files only (the page, the fonts and the schemas); no Python
echo "==> oncemore data files"
sh "$ROOT/tools/data_files.sh" "$APP/Contents/Resources/app"
if [ -e "$APP/Contents/Resources/python" ] ||
   [ -n "$(find "$APP/Contents/Resources/app" -name '*.py' -print -quit)" ]; then
  echo "the app carries Python" >&2; exit 1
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
# the engine beside the app's own executable: the hardened runtime and a
# timestamp as every other, but none of the entitlements, which it does not need
if [ "$IDENTITY" != "-" ]; then
  codesign --force --sign "$IDENTITY" --timestamp --options runtime "$APP/Contents/MacOS/oncemore-core"
else
  codesign "${SIGN_OPTS[@]}" "$APP/Contents/MacOS/oncemore-core"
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
echo "==> zip: $(stat -f %z "$ZIP") bytes"
echo "==> $APP"
