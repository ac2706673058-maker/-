#!/bin/bash
# Final delivery encodes: 1080p master (capped CRF 20, AAC 320k) and 720p preview, from the rendered
# picture (work/build/video_master.mp4) and the mastered soundtrack (work/build/mix_final.wav).
set -e
cd "$(dirname "$0")/.."
V=work/build/video_master.mp4; A=work/build/mix_final.wav
COMMON=(-map 0:v:0 -map 1:a:0 -c:v libx264 -preset slow -tune film -profile:v high -pix_fmt yuv420p
        -colorspace bt709 -color_trc bt709 -color_primaries bt709 -color_range tv
        -metadata title="北极 · 冰封王国 ARCTIC · KINGDOM OF ICE" -metadata:s:a:0 language=zho
        -movflags +faststart -shortest)
ffmpeg -v error -y -i $V -i $A "${COMMON[@]}" -crf 20 -maxrate 12M -bufsize 24M -level 4.1 \
  -x264-params "keyint=48:min-keyint=12:aq-mode=3" -c:a aac -b:a 320k -ar 48000 output/arctic_kingdom_of_ice_1080p.mp4
echo "1080p done"
ffmpeg -v error -y -i $V -i $A "${COMMON[@]}" -vf "scale=1280:720:flags=lanczos:in_color_matrix=bt709:out_color_matrix=bt709" \
  -crf 22 -maxrate 4500k -bufsize 9M -level 4.0 -x264-params "keyint=48:min-keyint=12:aq-mode=3" \
  -af volume=-0.2dB -c:a aac -b:a 192k -ar 48000 output/arctic_kingdom_of_ice_720p_preview.mp4
echo "720p done"
