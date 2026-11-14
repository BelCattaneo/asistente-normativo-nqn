#!/bin/bash
# Downloads the Neuquen regulatory corpus. Usage: ./fetch_corpus.sh [destination]
# Sources are public documents published by the provincial education council.
set -u
DEST="${1:-data/raw}"; mkdir -p "$DEST"
BASE="https://www.neuquen.edu.ar/wp-content/uploads"
SOURCES=(
  "$BASE/2022/07/RegimenLicenciasJustificacionesFranquicias.pdf"
  "$BASE/2022/10/Manual_de_procedimientos.pdf"
  "$BASE/2017/10/Manual_de_procedimientos_parte_II.pdf"
  "$BASE/2020/03/Estatuto-del-Docente-Ley-14473.pdf"
)
for url in "${SOURCES[@]}"; do
  name=$(basename "$url")
  code=$(curl -sL -o "$DEST/$name" -w '%{http_code}' --max-time 120 "$url")
  pages=$(pdfinfo "$DEST/$name" 2>/dev/null | awk '/^Pages/{print $2}')
  printf "HTTP %s  %-48s %s pages\n" "$code" "$name" "${pages:-?}"
done
