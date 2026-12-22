# sq.sh name "times in s" [spp] [size]: small square pictures side by side, two processes
cd /tmp/claude-0/s/917731324191/scratchpad/pv4; python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1],True)" out/$1; mkdir -p out/$1; W=${4:-300}
A=""; B=""; n=0; for t in $2; do f=$(python3 -c "print(round($t*60))"); if [ $((n%2)) = 0 ]; then A="$A,$f"; else B="$B,$f"; fi; n=$((n+1)); done
for L in "${A#,}" "${B#,}"; do [ -n "$L" ] && (nice -n 10 timeout 105 ./sq/target/release/film still $L -o out/$1 --root . --spp ${3:-4} --rough 0.05 -w $W -h $W --ow 540 --oh 540 -t 1 --fps 60 --shutter 0.55 2>&1 | grep -v "^kit" | cut -c1-110 ) & done; wait
./venv/bin/python - $1 <<'P'
from PIL import Image; import glob,sys
d='out/'+sys.argv[1]; f=sorted(glob.glob(d+'/f*.ppm')); a=[Image.open(x) for x in f]; n=len(a); c=min(4,n); o=Image.new('RGB',(540*c,540*((n+c-1)//c)))
for i,x in enumerate(a): o.paste(x,(540*(i%c),540*(i//c)))
o=o.resize((o.width*3//4,o.height*3//4)); o.save(d+'/sheet.jpg',quality=88); print([int(x[-9:-4])/60 for x in f])
P
