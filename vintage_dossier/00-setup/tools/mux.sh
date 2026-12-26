#!/usr/bin/env bash
# usage: bash mux.sh <muted_video.mp4> <mix.wav> <out.mp4> [share_crf=22]
# Attaches the studio mix to a muted render (video stream copied, no re-encode) and also writes <out>_share.mp4 (smaller, grain-tuned).
set -e; V="$1"; A="$2"; O="$3"; CRF="${4:-22}"
ffmpeg -v error -y -i "$V" -i "$A" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 320k -ar 48000 -shortest -movflags +faststart "$O"
ffmpeg -v error -y -i "$O" -c:v libx264 -preset slow -crf "$CRF" -tune grain -pix_fmt yuv420p -c:a copy -movflags +faststart "${O%.mp4}_share.mp4"
for f in "$O" "${O%.mp4}_share.mp4"; do echo "$f $(ffprobe -v error -show_entries format=duration,size -of csv=p=0 "$f")"; done
ffmpeg -hide_banner -i "$O" -af ebur128=peak=true -f null - 2>&1 | grep -E "^\s+(I|Peak):" | tail -2
