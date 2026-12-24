#!/bin/sh
# Encode the two deliverables from the picture masters, then run the review steps.
set -e
PV="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PV"
S=/home/user/leonxlnx/cinetic/skills/cinetic-studio/scripts
PY=../pv/venv/bin/python
# Score: dubstep.wav as it is (no loop, no stretch), 0.3 s fade at the very end.
enc() {
  ffmpeg -hide_banner -v error -y -i "work/picture-$1.mp4" -i dubstep.wav -map 0:v:0 -map 1:a:0 \
    -vf setsar=1 -c:v libx264 -preset slow -crf 20 -maxrate 10M -bufsize 20M -pix_fmt yuv420p \
    -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
    -af "afade=t=out:st=51.55:d=0.3" -c:a aac -b:a 192k -ar 48000 -ac 2 -t 51.867 -movflags +faststart "$2"
}
enc wide out/oncemore-teaser-1080p.mp4
enc square out/oncemore-teaser-square.mp4
ls -la out
"$PY" $S/review.py out/oncemore-teaser-1080p.mp4 --out work/review-wide --web --size 1920x1080 --fps 30 --seconds 51.87 --max-peak -0.5 2>&1 | grep -A6 -E '"errors"|"warnings"|lufs|peak|offset' || true
"$PY" $S/review.py out/oncemore-teaser-square.mp4 --out work/review-square --web --size 1080x1080 --fps 30 --seconds 51.87 --max-peak -0.5 2>&1 | grep -A6 -E '"errors"|"warnings"|lufs|peak|offset' || true
"$PY" $S/tempo.py out/oncemore-teaser-1080p.mp4 out/oncemore-teaser-square.mp4 --out work/pace.json --tail 3 2>&1 | tail -12
echo "bright frames (time, mean luma):"
ffmpeg -v error -i out/oncemore-teaser-1080p.mp4 -vf "scale=64:36,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-" -f null - \
  | awk '/pts_time/{split($0,a,"pts_time:");t=a[2]} /YAVG/{split($0,b,"=");if(b[2]>150)print t,b[2]}'
mkdir -p work/final
SEL="eq(n,40)+eq(n,100)+eq(n,150)+eq(n,200)+eq(n,260)+eq(n,330)+eq(n,400)+eq(n,450)+eq(n,486)+eq(n,560)+eq(n,640)+eq(n,700)+eq(n,740)+eq(n,800)+eq(n,900)+eq(n,1000)+eq(n,1120)+eq(n,1160)+eq(n,1215)+eq(n,1270)+eq(n,1320)+eq(n,1400)+eq(n,1435)+eq(n,1530)"
for L in 1080p square; do
  ffmpeg -v error -y -i out/oncemore-teaser-$L.mp4 -vf "select='$SEL',scale=640:-1,tile=6x4:padding=4" -frames:v 1 work/final/$L.png
done
