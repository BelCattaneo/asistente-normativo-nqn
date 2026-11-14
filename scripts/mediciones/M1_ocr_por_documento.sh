#!/bin/bash
# M1 - Degradacion OCR por documento. Uso: ./M1_ocr_por_documento.sh *.pdf
for f in "$@"; do
  t="${f%.pdf}.txt"; pdftotext -layout "$f" "$t" 2>/dev/null
  tot=$(tr -cs 'A-Za-zÁÉÍÓÚÜÑáéíóúüñ' '\n' < "$t" | grep -c '.')
  bad=$(tr -cs 'A-Za-zÁÉÍÓÚÜÑáéíóúüñ' '\n' < "$t" | grep -cE '^[a-záéíóúñ]+[A-ZÁÉÍÓÚÑ]|^[A-Z][a-z]*[A-Z]{2}')
  prod=$(pdfinfo "$f" 2>/dev/null | awk -F': *' '/^Producer/{print $2}')
  printf "%-50s %5s/%-6s = %5.1f%%  | %s\n" "$(basename "$f")" "$bad" "$tot" \
    "$(echo "scale=4;100*$bad/$tot" | bc)" "$prod"
done
