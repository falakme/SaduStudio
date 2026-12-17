#!/bin/sh
# Run from the repository root after changing the source photos or UV maps.
# Map channels encode discrete surfaces and coordinates. Never average pixels.
set -eu
mkdir -p static/thumb
for pair in scarf-sample:scarf bookmark-sample:bookmark pillow-rounded:pillow-rounded hooded-dress:dress; do
    photo=${pair%:*}
    warp=${pair#*:}
    convert "static/$photo.webp" -resize '384x384>' -strip -quality 88 "static/thumb/$photo.webp"
    convert "static/$warp-warp.png" -sample '384x384>' -strip "PNG32:static/thumb/$warp-warp.png"
done
