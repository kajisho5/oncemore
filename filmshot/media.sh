#!/bin/bash
# the pictures of the film as videos: a slow move over each, then joined into titles of a believable length (joined without encoding again)
cd "$(dirname "$0")"; mkdir -p clips media; P=pics
for n in ballet concert candles city hills sea; do [ -s clips/$n.mp4 ] && continue
  # (for a picture of the window: nothing in it moves, so the frames are cheap)
  ffmpeg -v error -y -loop 1 -framerate 30000/1001 -t 20.02 -i $P/$n.jpg -vf format=yuv420p -frames:v 600 -c:v libx264 -preset ultrafast -tune stillimage -crf 20 -g 30 clips/$n.mp4
done
join() { # name, clips
  out=$1; shift; L=clips/${out// /_}.txt; : > $L; for c in "$@"; do echo "file '$PWD/clips/$c.mp4'" >> $L; done
  n=$(( $# * 20 ))
  ffmpeg -v error -y -f concat -safe 0 -i $L -stream_loop -1 -ss $S -i film.m4a -t $n -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -movflags +faststart media/"$out".mp4
}
ffmpeg -v error -y -f lavfi -i color=c=black:s=1920x1080:r=30000/1001:d=1 -c:v libx264 -pix_fmt yuv420p clips/second.mp4
S=12 join "Opening night" ballet concert ballet city candles ballet concert hills ballet sea concert ballet candles city ballet concert ballet sea
S=16 join "Act one" ballet city ballet hills ballet candles
S=30 join "Act two" ballet concert ballet sea ballet city ballet
S=50 join "Behind the scenes" candles city concert hills
S=5 join "The summer tour" sea hills city sea hills
ls -la media | awk '{print $5,$9,$10,$11}'
