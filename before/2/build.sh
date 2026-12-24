#!/bin/sh
# Rebuild the teaser: sh build.sh [wide] [square]
set -e
PV2="$(cd "$(dirname "$0")/.." && pwd)"
PY="$PV2/../pv/venv/bin/python"
MUSIC="$PV2/../pv/teaser.wav"
mkdir -p "$PV2/work" "$PV2/out"
for L in ${@:-wide square}; do
  case $L in wide) OUT="$PV2/out/oncemore-teaser-1080p.mp4";; square) OUT="$PV2/out/oncemore-teaser-square.mp4";; esac
  PIC="$PV2/work/picture-$L.mp4"
  "$PY" "$PV2/src/film.py" "$L" "$PIC" 2>&1 | grep -v Fontconfig
  # Score: teaser.wav, +1.5 dB, 0.5 s fade at the end; AAC 192k 48 kHz stereo.
  ffmpeg -hide_banner -v error -y -i "$PIC" -i "$MUSIC" -map 0:v:0 -map 1:a:0 -c:v libx264 -preset slow -crf 19 -maxrate 16M -bufsize 32M -pix_fmt yuv420p -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
    -af "volume=1.5dB,afade=t=out:st=29.5:d=0.5" -c:a aac -b:a 192k -ar 48000 -ac 2 -t 30 -movflags +faststart "$OUT"
  echo "wrote $OUT"
done
