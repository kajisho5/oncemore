# crops.sh name binary "frame60 x y" ...: parts of frames at their full size (400 x 300 each), three across
cd /tmp/claude-0/s/917731324191/scratchpad/pv4; O=out/$1; B=$2; shift 2; python3 -c "import shutil,sys; shutil.rmtree(sys.argv[1],True)" $O; mkdir -p $O; i=0; for q in "$@"; do mkdir -p $O/$i; echo "$q" > $O/$i/q; i=$((i+1)); done; n=$i
run() { for i in $(seq $1 2 $((n-1))); do read f x y < $O/$i/q; nice -n 3 timeout 100 $B still $f -o $O/$i --root . --spp 5 --rough 0.03 --crop "$x $y 1080" -w 400 -h 300 --ow 400 --oh 300 -t 1 --fps 60 --shutter 0.55 2>/dev/null; done; }
run 0 & run 1 & wait
./venv/bin/python - $O $n <<'P'
from PIL import Image, ImageDraw; import sys,glob
O,n=sys.argv[1],int(sys.argv[2]); c=3; o=Image.new('RGB',(400*c,300*((n+c-1)//c))); d=ImageDraw.Draw(o)
for i in range(n):
    f=glob.glob(f'{O}/{i}/*.ppm')
    if f: o.paste(Image.open(f[0]),(400*(i%c),300*(i//c)))
    d.text((400*(i%c)+8,300*(i//c)+286),open(f'{O}/{i}/q').read().strip(),fill=(0,255,255))
o.save(O+'/sheet.jpg',quality=92)
P
