#!/bin/bash
# Ask Bit POC: script -> scratch audio + timing -> Blender build + EEVEE render -> mux.
set -euo pipefail
cd "$(dirname "$0")"
BLENDER=${BLENDER:-/Applications/Blender.app/Contents/MacOS/Blender}

python3 tools/make_audio.py
rm -rf build/frames
"$BLENDER" -b -P blender/build_episode.py -- --render 2>&1 | grep -E 'built:|Error|Traceback' || true
mkdir -p out
ffmpeg -v error -y -framerate 24 -start_number 0 -i build/frames/f%04d.png -i build/mix.wav \
  -c:v libx264 -pix_fmt yuv420p -crf 18 -c:a aac -b:a 192k -shortest out/ask_bit_ep01_short.mp4
cp build/captions.srt out/ask_bit_ep01_short.srt
echo "done: out/ask_bit_ep01_short.mp4"
