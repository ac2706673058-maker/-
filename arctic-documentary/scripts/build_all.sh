#!/bin/bash
# Rebuild 北极 · 冰封王国 (ARCTIC · KINGDOM OF ICE) from its public sources, in the order it was made.
#
#   bash scripts/build_all.sh          build from sources already in work/raw (about 1.5 h on 4 cores)
#   bash scripts/build_all.sh fetch    download the sources first (several GB)
#
# Downloads need these hosts: images-api.nasa.gov, images-assets.nasa.gov,
# inaturalist-open-data.s3.amazonaws.com, noaa-cdr-sea-ice-concentration-pds.s3.amazonaws.com,
# naturalearth.s3.amazonaws.com and github.com (sherpa-onnx model releases).
# Python that reads downloaded files runs with -I (isolated mode).
set -euo pipefail
cd "$(dirname "$0")/.."
PY="python3 -I"
mkdir -p work/raw/{nasa,nasa_img,inat_orig,seaice,naturalearth} work/build/{narration,music,retouch} work/models output

fetch() {
  # NASA Image and Video Library (public domain): aerials, aurora footage, ISS photographs
  (cd work/raw/nasa && for id in "ARCSIX Greenland" GSFC_20170517_Zigzag_m12608_East \
      GSFC_20150422_OIB_m11862_southwest_coastal GSFC_20160826_Arctic_m12353_SeaIce \
      GSFC_20170810_Arctic_m12682_Tundra "How Can I See the Northern Lights"; do
    bash ../../../scripts/nasa_dl.sh "$id" orig; done)
  for id in iss046e015599 iss072e188141 iss072e451060; do
    curl -sfL --retry 4 -o "work/raw/nasa_img/$id.jpg" "https://images-assets.nasa.gov/image/$id/$id~orig.jpg"
  done
  # iNaturalist open data: the CC0 / CC BY originals listed in work/meta/photo_picks.json
  python3 -c 'import json; [print(p["photo_id"], p["ext"]) for p in json.load(open("work/meta/photo_picks.json")).values()]' |
    while read -r id ext; do
      [ -s "work/raw/inat_orig/$id.$ext" ] || curl -sfL --retry 4 -o "work/raw/inat_orig/$id.$ext" \
        "https://inaturalist-open-data.s3.amazonaws.com/photos/$id/original.$ext"
    done
  # NOAA/NSIDC Sea Ice Concentration CDR v4: Arctic monthly grids for March and September, plus ancillary
  B="https://noaa-cdr-sea-ice-concentration-pds.s3.amazonaws.com"
  (cd work/raw/seaice &&
    curl -s "$B/?list-type=2&prefix=data/final/north/monthly/&max-keys=1000" |
      python3 -c "import sys,re; [print(k) for k in re.findall(r'<Key>([^<]*)</Key>', sys.stdin.read()) if re.search(r'_nh_\d{4}(03|09)_', k)]" > keys.txt &&
    while read -r k; do curl -sf --retry 3 -o "$(basename "$k")" "$B/$k"; done < keys.txt &&
    curl -sf -o anc_nh.nc "$B/data/final/ancillary/G02202-cdr-ancillary-nh.nc")
  # Natural Earth (public domain)
  (cd work/raw/naturalearth && for f in 10m_raster/NE1_HR_LC_SR_W_DR 10m_physical/ne_10m_land 10m_physical/ne_10m_coastline; do
    curl -sfL --retry 4 -o "$(basename $f).zip" "https://naturalearth.s3.amazonaws.com/$f.zip"
    unzip -oq "$(basename $f).zip" -d "$(basename $f)"; done)
  # narration models: Kokoro v1.1-zh multi-lang (TTS) and SenseVoice (ASR check), both via sherpa-onnx
  R="https://github.com/k2-fsa/sherpa-onnx/releases/download"
  (cd work/models &&
    curl -sfL -o k.tar.bz2 "$R/tts-models/kokoro-multi-lang-v1_1.tar.bz2" && tar xjf k.tar.bz2 && rm k.tar.bz2 &&
    curl -sfL -o s.tar.bz2 "$R/asr-models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09.tar.bz2" &&
    tar xjf s.tar.bz2 && rm s.tar.bz2)
}
[ "${1:-}" = "fetch" ] && fetch

# 1. narration (voice 60, speed 0.86), each line checked by ASR; then the master timeline
$PY scripts/narrate.py script/narration.json 60 0.86 work/build/narration
$PY scripts/timeline.py script/narration.json work/build/narration work/build/timeline.json

# 2. original score (MIDI per stem -> FluidSynth -> hall reverb and stem mix)
$PY scripts/music.py work/build/music
$PY scripts/music_mix.py work/build/music work/build/music/score.wav 343

# 3. maps and data graphics
$PY -c "
from PIL import Image; import numpy as np, cv2
Image.MAX_IMAGE_PIXELS = None
a = np.asarray(Image.open('work/raw/naturalearth/NE1_HR_LC_SR_W_DR/NE1_HR_LC_SR_W_DR.tif').convert('RGB'))
cv2.imwrite('work/build/earth_10800.png', cv2.cvtColor(cv2.resize(a, (10800, 5400), interpolation=cv2.INTER_AREA), cv2.COLOR_RGB2BGR))"
mkdir -p work/preview
$PY scripts/earth_texture.py work/build/earth_10800.png work/raw/naturalearth/ne_10m_land/ne_10m_land.shp \
  work/build/earth_graded.png work/preview/earth_graded_preview.jpg
$PY scripts/seaice_extent.py work/raw/seaice work/meta/seaice_extent.json
$PY scripts/globe.py map work/build/earth_graded.png work/build/gfx_map_v2.mp4 21
$PY scripts/night_globe.py work/build/earth_graded.png work/build/gfx_night.mp4
$PY scripts/seaice_globe.py work/build/earth_graded.png work/raw/seaice work/meta/seaice_extent.json work/build/gfx_seaice.mp4

# 4. photo retouch (sensor-defect streaks in one original), edit decision list, picture render
$PY scripts/retouch.py work/raw/inat_orig/560773792.jpg work/build/retouch/560773792.png
python3 scripts/edl.py
python3 scripts/compose.py all work/build/video_master.mp4 4

# 5. sound: narration + ducked score + synthesized effects, mastered to -14 LUFS / -1 dBTP
python3 scripts/mix.py

# 6. deliverables
bash scripts/encode.sh
python3 scripts/compose.py srt output/arctic_kingdom_of_ice.zh-Hans.srt
python3 scripts/credits_md.py
python3 scripts/thumbnail.py
echo "done: see output/"
