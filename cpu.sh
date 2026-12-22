# cpu.sh "<frames>" [spp] [w h]: CPU seconds of one frame each, one thread, two at a time
cd /tmp/claude-0/s/917731324191/scratchpad/pv4; TIMEFORMAT='%U s CPU'; mkdir -p out/cpu
m(){ for f in $1; do { time nice timeout 110 ./engine/target/release/film still $f -o out/cpu --root . --spp $2 -w $3 -h $4 --ow 960 --oh 540 -t 1 2>&1 | grep -v "^kit" | cut -c1-110; } 2>&1 | tr '\n' ' '; echo; done; }
a=($1); A=""; B=""; for i in ${!a[@]}; do if [ $((i%2)) = 0 ]; then A="$A ${a[$i]}"; else B="$B ${a[$i]}"; fi; done; m "$A" ${2:-8} ${3:-640} ${4:-360} & m "$B" ${2:-8} ${3:-640} ${4:-360} & wait
