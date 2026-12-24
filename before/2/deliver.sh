#!/bin/sh
# Encode the two deliverables from the picture masters, then run the review steps.
set -e
PV2="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PV2"
S=/home/user/leonxlnx/cinetic/skills/cinetic-studio/scripts
PY=../pv/venv/bin/python
enc() {
  ffmpeg -hide_banner -v error -y -i "work/picture-$1.mp4" -i ../pv/teaser.wav -map 0:v:0 -map 1:a:0 \
    -vf setsar=1 -c:v libx264 -preset slow -crf 20 -maxrate 10M -bufsize 20M -pix_fmt yuv420p \
    -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
    -af "volume=1.5dB,afade=t=out:st=29.5:d=0.5" -c:a aac -b:a 192k -ar 48000 -ac 2 -t 30 -movflags +faststart "$2"
}
enc wide out/oncemore-teaser-1080p.mp4
enc square out/oncemore-teaser-square.mp4
ls -la out
"$PY" $S/review.py out/oncemore-teaser-1080p.mp4 --out work/review-wide --web --size 1920x1080 --fps 30 --seconds 30 --max-peak -0.5 2>&1 | grep -A3 -E '"errors"|lufs|peak' || true
"$PY" $S/review.py out/oncemore-teaser-square.mp4 --out work/review-square --web --size 1080x1080 --fps 30 --seconds 30 --max-peak -0.5 2>&1 | grep -A3 -E '"errors"|lufs|peak' || true
"$PY" $S/tempo.py out/oncemore-teaser-1080p.mp4 out/oncemore-teaser-square.mp4 --out work/pace.json --tail 3 2>&1 | tail -12
echo "bright frames (time, mean luma):"
ffmpeg -v error -i out/oncemore-teaser-1080p.mp4 -vf "scale=64:36,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-" -f null - \
  | awk '/pts_time/{split($0,a,"pts_time:");t=a[2]} /YAVG/{split($0,b,"=");if(b[2]>150)print t,b[2]}'
mkdir -p work/final
SEL="eq(n,30)+eq(n,95)+eq(n,160)+eq(n,222)+eq(n,290)+eq(n,318)+eq(n,372)+eq(n,410)+eq(n,470)+eq(n,500)+eq(n,575)+eq(n,640)+eq(n,690)+eq(n,728)+eq(n,790)+eq(n,860)"
for L in 1080p square; do
  ffmpeg -v error -y -i out/oncemore-teaser-$L.mp4 -vf "select='$SEL',scale=640:-1,tile=4x4:padding=4" -frames:v 1 work/final/$L.png
done
