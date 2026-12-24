#!/bin/sh
# Render the picture masters: sh build.sh [wide] [square]; then run deliver.sh.
set -e
PV="$(cd "$(dirname "$0")/.." && pwd)"
PY="$PV/../pv/venv/bin/python"
mkdir -p "$PV/work" "$PV/out"
for L in ${@:-wide square}; do
  "$PY" "$PV/src/film.py" "$L" "$PV/work/picture-$L.mp4" 2>&1 | grep -v Fontconfig
  echo "wrote picture-$L"
done
