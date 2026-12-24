#!/bin/sh
# data_files.sh DEST: the package's data files (the page, the fonts and the
# schemas) into DEST, laid out as in the package; no Python. (The web player is
# in the engine; the style guide is for those who work on the page.)
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$1"
DEST="$(cd "$1" && pwd)"
cd "$ROOT"
find oncemore \( -path oncemore/_vendor -o -path oncemore/webplayer -o -name 'styleguide.*' \) -prune -o -type f \
  ! -name '*.py' ! -name '*.pyc' ! -path '*/__pycache__/*' -print |
while IFS= read -r f; do
  mkdir -p "$DEST/$(dirname "$f")"
  cp "$f" "$DEST/$f"
done
[ -f "$DEST/oncemore/gui/static/index.html" ]
