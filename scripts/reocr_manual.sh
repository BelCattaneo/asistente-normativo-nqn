#!/bin/bash
# Rebuilds the text layer of the Manual de Procedimientos, twice.
# Usage: ./reocr_manual.sh [source dir] [destination dir]
#
# Its embedded text comes from Readiris Build 4787 (1995) and carries
# 10.9% and 12.2% corrupt tokens. The scan underneath is clean, so the
# fix is to discard that layer and read the image again.
#
# --force-ocr, not --redo-ocr: the latter leaves the Readiris layer alone
# and every error survives. Verified.
#
# Two passes, because neither page segmentation mode wins everywhere.
# Tesseract's default splits the page into blocks and reads prose well;
# --psm 6 treats it as one block and reads dense tables better — page 43
# comes back without `21405` or `Con sueldo` under the default, and with
# both under 6. Measured over the two volumes: 60 licence tables pass the
# quality gate under the default, 49 under psm 6, and **72 under either**.
# So both are produced and the reader keeps whichever works per page.
set -eu
SRC="${1:-data/raw}"; DEST="${2:-data/interim}"; mkdir -p "$DEST"

for name in Manual_de_procedimientos Manual_de_procedimientos_parte_II; do
  in="$SRC/$name.pdf"
  [ -f "$in" ] || { echo "missing $in — run fetch_corpus.sh first"; exit 1; }
  uv run python -m ocrmypdf --force-ocr -l spa --jobs 4 --quiet \
    "$in" "$DEST/$name.reocr.pdf"
  uv run python -m ocrmypdf --force-ocr -l spa --tesseract-pagesegmode 6 --jobs 4 --quiet \
    "$in" "$DEST/$name.reocr-block.pdf"
  before=$(pdftotext "$in" - 2>/dev/null | wc -w)
  after=$(pdftotext "$DEST/$name.reocr.pdf" - 2>/dev/null | wc -w)
  printf "%-38s %s -> %s words (two passes)\n" "$name" "$before" "$after"
done
