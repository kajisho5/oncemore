#!/bin/sh
# The `oncemore` command and the browser app for Linux, in one archive that is
# unpacked anywhere (DECISIONS §557): dist/oncemore-linux-<arch>.tar.gz with
#   oncemore/bin/oncemore            the engine
#   oncemore/Resources/app/oncemore  the page, the fonts and the schemas
# ENGINE=<program>  put in that one, not built here;  OUT=<folder>  not dist/
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ARCH="$(uname -m)"
OUT="${OUT:-$ROOT/dist}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
if [ -z "${ENGINE:-}" ]; then
  export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$ROOT/rust/target}"
  # (without its symbols and what only the tests start, as in the Mac app; §505)
  CARGO_PROFILE_RELEASE_STRIP=symbols cargo build --release --locked --manifest-path "$ROOT/rust/Cargo.toml" \
    --bin oncemore-core --no-default-features
  ENGINE="$CARGO_TARGET_DIR/release/oncemore-core"
fi
mkdir -p "$WORK/oncemore/bin" "$OUT"
cp "$ENGINE" "$WORK/oncemore/bin/oncemore"
chmod 755 "$WORK/oncemore/bin/oncemore"
sh "$ROOT/tools/data_files.sh" "$WORK/oncemore/Resources/app"
cp "$ROOT/LICENSE" "$WORK/oncemore/LICENSE"
tar -czf "$OUT/oncemore-linux-$ARCH.tar.gz" -C "$WORK" oncemore
echo "$OUT/oncemore-linux-$ARCH.tar.gz"
