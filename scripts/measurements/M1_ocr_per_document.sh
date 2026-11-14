#!/bin/bash
# M1 - OCR degradation per document. Usage: ./M1_ocr_per_document.sh *.pdf
# Flags tokens with anomalous internal capitalisation or letter/digit mixing,
# which is the signature of a bad optical character recognition pass.
for pdf in "$@"; do
  txt="${pdf%.pdf}.txt"; pdftotext -layout "$pdf" "$txt" 2>/dev/null
  total=$(tr -cs 'A-Za-zÁÉÍÓÚÜÑáéíóúüñ' '\n' < "$txt" | grep -c '.')
  broken=$(tr -cs 'A-Za-zÁÉÍÓÚÜÑáéíóúüñ' '\n' < "$txt" \
           | grep -cE '^[a-záéíóúñ]+[A-ZÁÉÍÓÚÑ]|^[A-Z][a-z]*[A-Z]{2}')
  producer=$(pdfinfo "$pdf" 2>/dev/null | awk -F': *' '/^Producer/{print $2}')
  printf "%-50s %5s/%-6s = %5.1f%%  | %s\n" "$(basename "$pdf")" "$broken" "$total" \
    "$(echo "scale=4;100*$broken/$total" | bc)" "$producer"
done
