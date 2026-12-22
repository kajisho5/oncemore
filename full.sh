# full.sh out binary frame "sky or -" [spp] [near]: one frame at its full size
cd /tmp/claude-0/s/917731324191/scratchpad/pv4; mkdir -p $1; [ "$4" != "-" ] && export SKY="$4"; nice -n 4 $2 still $3 -o $1 --root . --spp ${5:-5} --rough 0.03 -w 1080 -h 1080 --ow 1080 --oh 1080 -t 1 --fps 60 --shutter 0.55 --near ${6:-0} 2>&1 | cut -c1-120
