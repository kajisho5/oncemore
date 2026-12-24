#!/bin/sh
# Re-render the teaser after editing pv/src/compare.json:
#   sh /tmp/claude-0/s/917731324191/scratchpad/pv/src/build.sh            # both versions
#   sh /tmp/claude-0/s/917731324191/scratchpad/pv/src/build.sh wide       # 16:9 only
set -e
PV="$(cd "$(dirname "$0")/.." && pwd)"
PY="$PV/venv/bin/python"
mkdir -p "$PV/work" "$PV/out"
for LAYOUT in ${1:-wide square}; do
  case $LAYOUT in
    wide) OUT="$PV/out/oncemore-teaser-1080p.mp4" ;;
    square) OUT="$PV/out/oncemore-teaser-square.mp4" ;;
  esac
  PIC="$PV/work/picture-$LAYOUT.mp4"
  rm -f "$PIC"
  "$PY" "$PV/src/film.py" "$LAYOUT" "$PIC"
  # Score: the licensed Suno track, +1.5 dB (about -14.6 LUFS), 0.5 s fade at the end; AAC 192k, faststart.
  ffmpeg -hide_banner -v error -y -i "$PIC" -i "$PV/teaser.wav" -map 0:v:0 -map 1:a:0 \
    -c:v copy -af "volume=1.5dB,afade=t=out:st=29.5:d=0.5" -c:a aac -b:a 192k -ar 48000 -ac 2 \
    -t 30 -movflags +faststart "$OUT"
  echo "wrote $OUT"
done
