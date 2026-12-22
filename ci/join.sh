#!/bin/bash
# puts the pieces together: the film at its size and at 720 x 720 (without sound), and pictures of it to look at
set -euo pipefail
F=$(python3 -c "import json;print(json.load(open('order.json'))['fps'])"); mkdir -p film; ls parts/*.mkv | sort | sed "s/.*/file '&'/" > list
C="-pix_fmt yuv420p -profile:v high -preset slow -g $F -bf 2 -color_primaries bt709 -color_trc bt709 -colorspace bt709 -movflags +faststart"
ffmpeg -v error -y -safe 0 -f concat -i list -c copy all.mkv
ffmpeg -v error -y -i all.mkv -vf scale=out_color_matrix=bt709:out_range=tv -c:v libx264 -crf 13 -maxrate 30M -bufsize 60M $C film/film.mp4 &
ffmpeg -v error -y -i all.mkv -vf scale=720:720:flags=lanczos:out_color_matrix=bt709:out_range=tv -c:v libx264 -crf 15 -maxrate 14M -bufsize 28M $C film/film720.mp4 &
# four pictures a second, 48 on a sheet
ffmpeg -v error -y -i all.mkv -vf "select='not(mod(n,round($F/4)))',scale=270:270:flags=area,tile=8x6:padding=4:color=0x404040" -fps_mode vfr -q:v 3 film/sheet%02d.jpg &
wait; ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames,width,height -of csv=p=0 film/film.mp4; ls -la film; cat logs/*.log > film/log.txt || true
