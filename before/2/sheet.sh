#!/bin/sh
# usage: sheet.sh layout name t1 t2 ...  -> work/st/name.png contact sheet
PV2=/tmp/claude-0/s/917731324191/scratchpad/pv2; L=$1; N=$2; shift 2
rm -rf $PV2/work/st/$N; mkdir -p $PV2/work/st/$N; args=""; i=0
for t in "$@"; do i=$((i+1)); args="$args $t $PV2/work/st/$N/$(printf %02d $i).png"; done
/tmp/claude-0/s/917731324191/scratchpad/pv/venv/bin/python $PV2/src/film.py $L --still $args 2>&1 | grep -v Fontconfig
ffmpeg -v error -y -pattern_type glob -i "$PV2/work/st/$N/*.png" -vf "scale=${SW:-800}:-1,tile=${TILE:-3x3}:padding=6" -frames:v 1 $PV2/work/st/$N.png
