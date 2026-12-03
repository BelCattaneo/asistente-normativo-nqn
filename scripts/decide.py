"""Aplica la regla de decisión a una corrida, o a dos.

Veinte líneas que llaman y tabulan, como manda la regla 9: la regla vive
en `src/evaluation/objectives.py` y lleva tests, incluidos los cinco
mutantes que la sostienen.

    python scripts/decide.py                     el vector de la corrida de ahora
    python scripts/decide.py antes.jsonl         esa corrida contra la de ahora

El orden de los argumentos es **antes primero**, porque la pregunta que
la regla contesta es «¿acepto este cambio?» y el cambio es lo último que
corrió. Guardar la corrida de antes es una copia del archivo antes de
tocar el código:

    cp data/evaluation/runs/handwritten.jsonl /tmp/antes.jsonl
    # … el cambio, y `make check-handwritten` …
    python scripts/decide.py /tmp/antes.jsonl

El canje de §M75 no necesita ese `/tmp`: las dos corridas están
comiteadas, así que se reproduce entero desde el repositorio.

    python scripts/decide.py data/evaluation/runs/handwritten-sin-facetas.jsonl
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, "src")

from evaluation.metrics import paired
from evaluation.objectives import (
    NEUTRAL,
    REJECTED,
    UNORDERED,
    decides,
    dominates,
    read,
    scored,
)
from evaluation.real_cases import RUN


def main() -> int:
    if not RUN.exists():
        print(f"no hay corrida en {RUN} — correr `make check-handwritten`")
        return 1
    now = read(RUN)
    if len(sys.argv) == 1:
        print(f"\n  {RUN}\n  {scored(now)}\n")
        return 0

    before = read(Path(sys.argv[1]))
    decision = decides(before, now)
    print(f"\n  antes    {decision.before}")
    print(f"  ahora    {decision.after}")
    print(f"\n  {decision.verdict}: {decision.because}")
    # Y el test apareado al lado, que contesta **otra** pregunta: la regla
    # decide sobre este sistema y estos casos; el `p` dice si la
    # diferencia se generaliza. Reportar una sin la otra es afirmar de más
    # o de menos.
    gana, pierde, p = paired(
        [row["veredicto"] == "pasa" for row in before],
        [row["veredicto"] == "pasa" for row in now],
    )
    significativa = "sí" if p < 0.05 else "no"
    print(f"  pares discordantes: gana {gana} · pierde {pierde} — McNemar exacto p = {p:.3f}"
          f" · significativa al 0,05: {significativa}")
    # Y si ninguna domina, se dice: el informe muestra las dos y nombra
    # la regla que eligió, en vez de presentar un ganador que no lo es.
    #
    # El empate hay que excluirlo a mano: dos vectores iguales no se
    # dominan —dominar pide ser mejor en algo— y la primera versión de
    # esto le decía «el canje es real» a una corrida comparada consigo
    # misma. Un empate no es un frente de Pareto, es nada.
    if decision.verdict != NEUTRAL and not dominates(
        decision.after, decision.before
    ) and not dominates(decision.before, decision.after):
        print("  (ninguna domina a la otra: el canje es real y la regla es la que eligió)")
    # Sale distinto de cero cuando la regla rechaza, para que esto se
    # pueda poner en un `make` o en CI sin leer la salida — y **también**
    # cuando no ordena, con otro código: un canje que la regla no puede
    # ordenar no es un rechazo, pero tampoco puede pasar en silencio. Es
    # el caso que pide una decisión declarada, así que lo que no se
    # quiere es que un verde lo tape.
    if decision.verdict == REJECTED:
        return 1
    return 2 if decision.verdict == UNORDERED else 0


if __name__ == "__main__":
    raise SystemExit(main())
