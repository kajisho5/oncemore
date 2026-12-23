#!/bin/bash
# draw.sh <pieces...>: draws pieces of the film, two at a time with two threads each, and keeps them nearly without loss
set -euo pipefail
g() { python3 -c "import json;print(json.load(open('order.json'))['$1'])"; }
F=$(g fps); W=$(g size); Q=$(g out); S=$(g spp); R=$(g rough); N=$(g near); M=$(g more); SH=$(g shutter); export F W Q S R N M SH; mkdir -p parts logs
one() { a=${1%-*}; b=${1#*-}; n=$(printf %05d "$a"); ./film range "$a" "$b" --fps "$F" --shutter "$SH" --root . --spp "$S" --rough "$R" --near "$N" --more "$M" -w "$W" -h "$W" --ow "$Q" --oh "$Q" -t 2 2> "logs/$n.log" | ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s "${Q}x$Q" -r "$F" -i - -vf scale=out_color_matrix=bt709:out_range=tv -c:v libx264 -preset fast -crf 5 -pix_fmt yuv444p10le -color_primaries bt709 -color_trc bt709 -colorspace bt709 "parts/$n.mkv"; tail -n 2 "logs/$n.log" | cut -c1-150; }
export -f one
printf '%s\n' "$@" | xargs -P 2 -I{} bash -c 'set -euo pipefail; one {}'
