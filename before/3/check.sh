#!/bin/sh
cd "$(dirname "$0")/.."
S=/home/user/leonxlnx/cinetic/skills/cinetic-studio/scripts
PY=../pv/venv/bin/python
ls -la out
for L in 1080p square; do
  ffprobe -v error -show_entries stream=codec_name,width,height,r_frame_rate,duration,sample_rate,channels -of csv=p=0 out/oncemore-teaser-$L.mp4
done
"$PY" $S/review.py out/oncemore-teaser-1080p.mp4 --out work/review-wide --web --size 1920x1080 --fps 30 --seconds 51.87 --max-peak -0.5 > work/review-wide.txt 2>&1
"$PY" $S/review.py out/oncemore-teaser-square.mp4 --out work/review-square --web --size 1080x1080 --fps 30 --seconds 51.87 --max-peak -0.5 > work/review-square.txt 2>&1
grep -h -A4 -E '"errors"|"warnings"|lufs|peak|offset' work/review-wide.txt work/review-square.txt | head -70
echo "flash frames (luma jump > 45 over previous frame):"
ffmpeg -v error -i out/oncemore-teaser-1080p.mp4 -vf "scale=64:36,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-" -f null - \
  | awk '/pts_time/{split($0,a,"pts_time:");t=a[2]} /YAVG/{split($0,b,"=");if(b[2]-p>45)print t,b[2];p=b[2]}'
