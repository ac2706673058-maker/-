#!/bin/bash
# usage: nasa_dl.sh <nasa_id> <variant> ; downloads https://images-assets.nasa.gov/video/<id>/<id>~<variant>
id="$1"; var="$2"; ext="${3:-mp4}"
enc=$(python3 -c "import urllib.parse,sys; print(urllib.parse.quote(sys.argv[1]))" "$id")
out="$(echo "$id" | tr ' ' '_')~$var.$ext"
[ -s "$out" ] && { echo "have $out"; exit 0; }
curl -sfL --retry 4 -A "ArcticDocBuilder/1.0" -o "$out.part" "https://images-assets.nasa.gov/video/$enc/$enc~$var.$ext" && mv "$out.part" "$out" && echo "ok $out $(du -h "$out" | cut -f1)" || echo "FAIL $id $var"
