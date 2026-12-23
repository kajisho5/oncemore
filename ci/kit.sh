#!/bin/bash
# everything the drawing needs, made from its sources: the outlines of the letters, the light, the surfaces, the denoiser, the pictures, the program
set -euo pipefail
cd "$(dirname "$0")/.."
get() { curl -sSfL --retry 4 --retry-delay 3 -m 180 -A "generic-client/1.0" -o "$1" "$2"; }
fonts() { npm install --silent --no-audit --no-fund --no-save @fontsource-variable/anybody@5.3.1 @fontsource-variable/archivo@5.3.1 @fontsource-variable/jetbrains-mono@5.3.1; mkdir -p fonts; python3 src/fonts.py; }
light() { mkdir -p hdri; for i in wooden_studio_05 wooden_studio_17 wooden_studio_19 ferndale_studio_07; do get hdri/$i.hdr "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/2k/${i}_2k.hdr"; done; python3 src/hdr.py wooden_studio_05 wooden_studio_17 wooden_studio_19 ferndale_studio_07; }
surfaces() { mkdir -p tex; for i in Fingerprints009 Scratches003 Metal009 Concrete030 Rust005 SurfaceImperfections003 SurfaceImperfections013; do mkdir -p tex/$i; get tex/$i/a.zip "https://ambientcg.com/get?file=${i}_1K-JPG.zip"; unzip -q -o -j tex/$i/a.zip -d tex/$i; done; (cd tex && python3 ../src/packtex.py); }
quiet() { mkdir -p oidn/x; pip download -q --no-deps -d oidn oidn==0.2.1; unzip -q -o oidn/oidn-0.2.1*.whl 'oidn/lib.linux.x64/*' -d oidn/x; }
program() { (cd sq && RUSTFLAGS="-C target-cpu=x86-64-v3" CARGO_TARGET_DIR=target cargo build --release); }
pids=(); for f in fonts light surfaces quiet program; do $f > /tmp/$f.log 2>&1 & pids+=($!); done
i=0; bad=0; for f in fonts light surfaces quiet program; do wait ${pids[$i]} || { bad=1; echo "== $f failed"; tail -30 /tmp/$f.log; }; i=$((i+1)); done; [ $bad = 0 ]
cp sq/target/release/film ./film
./film paint -w 1920 -h 1080 --root .
python3 - <<'P'
from PIL import Image
import glob, os
for f in ['data/app.png'] + sorted(glob.glob('data/menus/*.jpg')):
    i = Image.open(f).convert('RGB'); open('data/pics/%s.ppm' % os.path.splitext(os.path.basename(f))[0], 'wb').write(b'P6\n%d %d\n255\n' % i.size + i.tobytes())
P
tar -cf kit.tar film fonts/*.txt data hdri/*.bin tex/*.bin oidn/x ci order.json look.json
ls -la kit.tar
