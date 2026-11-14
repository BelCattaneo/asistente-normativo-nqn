#!/bin/bash
# M2 - Degradacion OCR por pagina, con umbral de tokens. Uso: ./M2_ocr_por_pagina.sh doc.txt [umbral]
awk -v MIN="${2:-50}" 'BEGIN{RS="\f"} {
  n=split($0,w,/[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+/); tot=0; bad=0;
  for(i=1;i<=n;i++){ if(length(w[i])>0){ tot++;
    if (w[i]~/^[a-záéíóúñ]+[A-ZÁÉÍÓÚÑ]/||w[i]~/^[A-Z][a-z]*[A-Z]{2}/||w[i]~/[A-Za-z][0-9]|[0-9][A-Za-z]/) bad++ } }
  if(tot>=MIN){ np++; r=100*bad/tot
    if(r>15){ printf "  pag %3d  tokens=%4d  basura=%4.1f%%\n", NR, tot, r; d++; dt+=tot } else { ct+=tot; c++ } }
} END{ printf "\n  %d de %d paginas (>=%d tokens) superan 15%%\n", d, np, MIN;
       if(d)printf "  sucias: %.0f tokens/pag | limpias: %.0f tokens/pag\n", dt/d, ct/c }' "$1"
