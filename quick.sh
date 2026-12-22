# quick.sh name "frames at 60 fps" [spp] [w h]: small pictures side by side, two processes
cd /tmp/claude-0/s/917731324191/scratchpad/pv4; mkdir -p out/$1; rm -f out/$1/*; W=${4:-640}; H=${5:-360}
A=""; B=""; n=0; for f in $2; do if [ $((n%2)) = 0 ]; then A="$A,$f"; else B="$B,$f"; fi; n=$((n+1)); done
for L in "${A#,}" "${B#,}"; do [ -n "$L" ] && (nice timeout 100 ./engine/target/release/film still $L -o out/$1 --root . --spp ${3:-6} -w $W -h $H --ow 960 --oh 540 -t 2 2>&1 | grep -v "^kit" ) & done; wait
./venv/bin/python - $1 <<'P'
from PIL import Image; import glob,sys
d='out/'+sys.argv[1]; f=sorted(glob.glob(d+'/f*.ppm')); a=[Image.open(x) for x in f]; n=len(a); c=3 if n>4 else 2; o=Image.new('RGB',(960*c,540*((n+c-1)//c)))
for i,x in enumerate(a): o.paste(x,(960*(i%c),540*(i//c)))
o.save(d+'/sheet.png'); print([x[-9:-4] for x in f])
P
