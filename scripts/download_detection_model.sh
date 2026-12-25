#!/usr/bin/env bash
# Download MobileNet-SSD (Caffe, ~23 MB) into models/. Run from anywhere.
set -euo pipefail
DEST="$(cd "$(dirname "$0")/.." && pwd)/models"
BASE="https://github.com/djmv/MobilNet_SSD_opencv/raw/master"
mkdir -p "$DEST"
for f in MobileNetSSD_deploy.caffemodel MobileNetSSD_deploy.prototxt; do
    [ -s "$DEST/$f" ] && { echo "have $f"; continue; }
    curl -fL --retry 3 --retry-delay 3 -o "$DEST/$f" "$BASE/$f"
done
ls -lh "$DEST"
