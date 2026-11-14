#!/bin/bash
# Descarga el corpus normativo de Neuquen. Uso: ./fuentes.sh [destino]
# Las fuentes son documentos publicos del CPE de Neuquen (neuquen.edu.ar).
set -u
DEST="${1:-corpus}"; mkdir -p "$DEST"
BASE="https://www.neuquen.edu.ar/wp-content/uploads"
declare -a SRC=(
  "$BASE/2022/07/RegimenLicenciasJustificacionesFranquicias.pdf"
  "$BASE/2022/10/Manual_de_procedimientos.pdf"
  "$BASE/2017/10/Manual_de_procedimientos_parte_II.pdf"
  "$BASE/2020/03/Estatuto-del-Docente-Ley-14473.pdf"
)
for u in "${SRC[@]}"; do
  n=$(basename "$u")
  code=$(curl -sL -o "$DEST/$n" -w '%{http_code}' --max-time 120 "$u")
  pages=$(pdfinfo "$DEST/$n" 2>/dev/null | awk '/^Pages/{print $2}')
  printf "HTTP %s  %-48s %s pags\n" "$code" "$n" "${pages:-?}"
done
