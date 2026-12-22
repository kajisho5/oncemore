# tm.sh binary frame30 "crop": how much the noise differs between two drawings of one frame, alone and helped by its neighbours; and how far each is from a clean one
cd /tmp/claude-0/s/917731324191/scratchpad/pv4; B=$1; F=$2; C="$3"; O=out/tm
g() { mkdir -p $O/$1; SEED=$2 nice -n 2 $B still $F -o $O/$1 --root . --spp $3 --rough $5 --crop "$C" -w 330 -h 280 --ow 330 --oh 280 -t 1 --fps 30 --shutter 0.55 --near $4 2> $O/$1/log; }
if [ "$4" != again ]; then (g a1 1 5 0 0.03; g a2 2 5 0 0.03) & (g ref 5 90 0 0.004) & fi; (g b1 1 5 2 0.03) & (g b2 2 5 2 0.03) & wait
./venv/bin/python - <<'P'
from PIL import Image; import numpy as np,glob
r=lambda n: np.asarray(Image.open(glob.glob(f'out/tm/{n}/*.ppm')[0])).astype(float)
a1,a2,b1,b2,ref=map(r,('a1','a2','b1','b2','ref')); e=lambda x,y: np.sqrt(((x-y)**2).mean()); from PIL import ImageFilter
lo=lambda x: np.asarray(Image.fromarray(x.astype(np.uint8)).filter(ImageFilter.GaussianBlur(4))).astype(float)
print('two drawings differ: alone',round(e(a1,a2),2),'helped',round(e(b1,b2),2),'| slow blotches: alone',round(e(lo(a1),lo(a2)),2),'helped',round(e(lo(b1),lo(b2)),2),'| from the clean one: alone',round(e(a1,ref),2),'helped',round(e(b1,ref),2))
o=Image.new('RGB',(330*3,280)); [o.paste(Image.fromarray(x.astype(np.uint8)),(330*i,0)) for i,x in enumerate((a1,b1,ref))]; o=o.resize((330*6,560),Image.LANCZOS); o.save('out/tm/three.jpg',quality=92)
P
grep -h "^f" $O/a1/log $O/b1/log $O/ref/log
