#!/bin/bash
# M2 - OCR degradation per page, with a token threshold.
# Usage: ./M2_ocr_per_page.sh document.txt [min_tokens]
# The threshold discards chapter dividers, where a couple of stray marks
# would otherwise yield a meaningless percentage.
awk -v MIN="${2:-50}" 'BEGIN{RS="\f"} {
  n=split($0,w,/[^A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+/); total=0; broken=0;
  for(i=1;i<=n;i++){ if(length(w[i])>0){ total++;
    if (w[i]~/^[a-záéíóúñ]+[A-ZÁÉÍÓÚÑ]/||w[i]~/^[A-Z][a-z]*[A-Z]{2}/||w[i]~/[A-Za-z][0-9]|[0-9][A-Za-z]/) broken++ } }
  if(total>=MIN){ pages++; rate=100*broken/total
    if(rate>15){ printf "  page %3d  tokens=%4d  broken=%4.1f%%\n", NR, total, rate; bad++; bad_tokens+=total }
    else { ok_tokens+=total; ok++ } }
} END{ printf "\n  %d of %d pages (>=%d tokens) exceed 15%%\n", bad, pages, MIN;
       if(bad) printf "  degraded: %.0f tokens/page | clean: %.0f tokens/page\n", bad_tokens/bad, ok_tokens/ok }' "$1"
