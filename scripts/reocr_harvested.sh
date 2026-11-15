#!/bin/bash
# Rebuilds the text layer of the harvested norms that arrived as scans.
# Usage: ./reocr_harvested.sh [source dir] [destination dir]
#
# Measured over the 100 files of the RRHH index: 38 have no usable text
# layer, 37 none at all. A quarter were produced by Readiris, the same
# tool that left the Manual unreadable — including Build 5644 on files
# uploaded in 2025, so this is not only a problem of old material.
set -eu
SRC="${1:-data/raw/rrhh}"; DEST="${2:-data/interim/rrhh}"; mkdir -p "$DEST"
done_count=0; skipped=0

for in in "$SRC"/*.pdf; do
  name=$(basename "$in")
  out="$DEST/$name"
  [ -f "$out" ] && { skipped=$((skipped+1)); continue; }
  # Only the ones without a usable text layer; the rest are already fine.
  words=$(pdftotext "$in" - 2>/dev/null | wc -w)
  if [ "$words" -gt 200 ]; then skipped=$((skipped+1)); continue; fi
  uv run python -m ocrmypdf --force-ocr -l spa --jobs 4 --quiet "$in" "$out" 2>/dev/null || {
    echo "FAILED $name"; continue; }
  done_count=$((done_count+1))
done
echo "re-OCR: $done_count rebuilt, $skipped left as they were"
