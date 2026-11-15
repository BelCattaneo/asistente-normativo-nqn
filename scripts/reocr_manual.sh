#!/bin/bash
# Rebuilds the text layer of the Manual de Procedimientos.
# Usage: ./reocr_manual.sh [source dir] [destination dir]
#
# Its embedded text comes from Readiris Build 4787 (1995) and carries
# 10.9% and 12.2% corrupt tokens. The scan underneath is clean, so the
# fix is to discard that layer and read the image again with a current
# engine. Measured on volume I: 24 seconds, +3,415 words (+25%), and the
# six reference errors of page 43 corrected, `Formo W002` among them.
#
# --force-ocr, not --redo-ocr: the latter leaves the Readiris layer alone
# and every error survives. Verified.
set -eu
SRC="${1:-data/raw}"; DEST="${2:-data/interim}"; mkdir -p "$DEST"

for name in Manual_de_procedimientos Manual_de_procedimientos_parte_II; do
  in="$SRC/$name.pdf"; out="$DEST/$name.reocr.pdf"
  [ -f "$in" ] || { echo "missing $in — run fetch_corpus.sh first"; exit 1; }
  uv run python -m ocrmypdf --force-ocr -l spa --jobs 4 --quiet "$in" "$out"
  before=$(pdftotext "$in" - 2>/dev/null | wc -w)
  after=$(pdftotext "$out" - 2>/dev/null | wc -w)
  printf "%-38s %s -> %s words\n" "$name" "$before" "$after"
done
