#!/bin/bash
# Final delivery encodes from the rendered picture (work/build/video_master.mp4) and the mastered
# soundtrack (work/build/mix_final.wav):
#   1080p master  two-pass 8.8 Mbps H.264 + AAC 320k (about 380 MiB: above YouTube's 8 Mbps
#                 recommendation for 1080p uploads, and small enough to share as one file)
#   720p preview  capped CRF 22 + AAC 192k
# usage: bash scripts/encode.sh [1080|720|all]
set -e
cd "$(dirname "$0")/.."
which="${1:-all}"
V=work/build/video_master.mp4; A=work/build/mix_final.wav
COMMON=(-map 0:v:0 -map 1:a:0 -c:v libx264 -preset slow -tune film -profile:v high -pix_fmt yuv420p
        -colorspace bt709 -color_trc bt709 -color_primaries bt709 -color_range tv
        -metadata title="北极 · 冰封王国 ARCTIC · KINGDOM OF ICE" -metadata:s:a:0 language=zho
        -movflags +faststart -shortest)
X264="keyint=48:min-keyint=12:aq-mode=3"
if [ "$which" = all ] || [ "$which" = 1080 ]; then
  PL=$(mktemp -d)/x264
  ffmpeg -v error -y -i $V -i $A "${COMMON[@]}" -b:v 8800k -maxrate 13M -bufsize 26M -level 4.1 \
    -x264-params "$X264" -pass 1 -passlogfile "$PL" -an -f null -
  ffmpeg -v error -y -i $V -i $A "${COMMON[@]}" -b:v 8800k -maxrate 13M -bufsize 26M -level 4.1 \
    -x264-params "$X264" -pass 2 -passlogfile "$PL" -c:a aac -b:a 320k -ar 48000 output/arctic_kingdom_of_ice_1080p.mp4
  rm -rf "$(dirname "$PL")"
  echo "1080p done"
fi
if [ "$which" = all ] || [ "$which" = 720 ]; then
  ffmpeg -v error -y -i $V -i $A "${COMMON[@]}" -vf "scale=1280:720:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt709" \
    -crf 22 -maxrate 4500k -bufsize 9M -level 4.0 -x264-params "$X264" \
    -af volume=-0.2dB -c:a aac -b:a 192k -ar 48000 output/arctic_kingdom_of_ice_720p_preview.mp4
  echo "720p done"
fi
