#!/usr/bin/env bash
# Render the film in parts (a timeout or crash only costs one part), then join them without re-encoding.
#   bash render_parts.sh [first_part]
set -e
cd "$(dirname "$0")"
TOTAL=$(node -e "const t=require('./src/timeline.json');console.log(Math.round(t.duration*30))")
STEP=800
i=0; s=0
while [ $s -lt $TOTAL ]; do
  e=$(( s + STEP - 1 )); [ $e -ge $TOTAL ] && e=$(( TOTAL - 1 ))
  if [ $i -ge "${1:-0}" ] && [ ! -s out/final/part_$i.mp4 ]; then
    npx remotion render src/index.ts Film out/final/part_$i.mp4 --frames=$s-$e --codec=h264 --crf=16 --pixel-format=yuv420p \
      --color-space=bt709 --muted --timeout=180000 > out/final/part_$i.log 2>&1 || { echo "part $i failed"; exit 1; }
    echo "part $i done ($s-$e)"
  fi
  echo "file 'part_$i.mp4'" >> out/final/parts.tmp
  i=$((i+1)); s=$((e+1))
done
mv out/final/parts.tmp out/final/parts.txt
ffmpeg -v error -y -f concat -safe 0 -i out/final/parts.txt -c copy out/final/film.mp4 && echo joined
