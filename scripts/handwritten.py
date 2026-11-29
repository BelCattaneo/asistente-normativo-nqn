"""Corre los casos escritos a mano contra el sistema entero y reporta.

Veinte líneas que llaman y tabulan, como manda la regla 9: lo que decide
—cargar, validar y puntuar— vive en `src/evaluation/real_cases.py` y
lleva tests. Acá está lo que necesita grafo y modelos, que es lo que no
se puede testear.

    make check-handwritten
"""

from __future__ import annotations

import json
import sys
from collections import Counter

sys.path.insert(0, "src")

# Los imports van después del `sys.path` porque `src` no es un paquete
# instalable (`#107`) y sin esto no resuelven. Acá había una supresión de
# `E402` por línea: no suprimían nada —esa regla no la reporta `ruff` ni
# con `--preview`— así que afirmaban una regla que este repo no corre.

from answer import retriever
from evaluation.objectives import scored
from evaluation.real_cases import CASES, PASA, RUN, RealCase, check, load
from evaluation.scoring import sheets_of
from graphs.flow import run
from interfaces.api import verifier_on
from kg.build import load as load_graph
from kg.ficha import Case

#: **Lo mismo que corre en producción, y no una conducta propia.**
#:
#: Este arnés nació con `ask=False` hardcodeado, y el día que §M39 prendió
#: el Verificador por omisión pasó a medir una configuración que el
#: producto no tiene. Es exactamente el defecto que `#82` le encontró al
#: barrido —medir una capa antes de donde vive la experiencia— cometido
#: acá horas después de escribirlo.
#:
#: Lee la misma variable que `interfaces.api.serve`, así que `VERIFIER=0`
#: apaga las dos cosas a la vez y no se pueden desincronizar por descuido.
VERIFICA = verifier_on()


def ran(
    case: RealCase, graph, hybrid  # noqa: ANN001
) -> tuple[str, tuple[str, ...], str | None, tuple[str, ...]]:
    """Lo que el directivo recibe: el veredicto **de la política**.

    `state.verdict` y no `answer.verdict`: el segundo lo arma `resolve`
    con la evidencia que tiene ahí, y el recorrido lo recalcula después
    con lo que agregó el Verificador. El que se muestra es el del
    recorrido, así que es el que hay que puntuar.

    Devuelve los **nodos** además de los títulos porque el título no
    identifica la hoja: §M54 midió 10 títulos repartidos entre 27 de las
    86, seis de ellas con la misma antigüedad escrita de dos formas
    distintas. Puntuar sigue siendo por título —es lo que el directivo
    lee— pero el archivo de la corrida guarda los dos, y sin el nodo no
    se puede saber cuál de las seis contestó.
    """
    state = run(Case(asked=case.pregunta, escalafon=case.escalafon), graph, hybrid, ask=VERIFICA)
    ficha = state.answer.ficha if state.answer else None
    titulos = sheets_of(graph, ficha.supports) if ficha else {}
    nodos = tuple(n for n in (ficha.supports if ficha else ()) if n.startswith("sheet:"))
    dias = ficha.fields["days"].value if ficha and "days" in ficha.fields else None
    return state.verdict.outcome, tuple(titulos), dias, nodos


def row_of(case: RealCase, outcome: str, licences: tuple[str, ...],
           days: str | None, got: str, sheets: tuple[str, ...]) -> dict:
    """La fila que queda en disco, para poder diferir dos corridas.

    Nada de timestamps ni de rutas absolutas: lo único que tiene que
    cambiar entre dos corridas es lo que el sistema decidió. Si el
    archivo sale igual byte a byte, el piso de ruido es cero y un +2
    medido acá es un +2 y no el modelo bailando.
    """
    return {
        "pregunta": case.pregunta,
        "espera": case.espera,
        "licencia": case.licencia,
        "dias": case.dias,
        "dato": case.dato,
        "escalafon": case.escalafon,
        "circular": case.circular,
        "hoja_esperada": case.hoja,
        "outcome": outcome,
        "licencias": list(licences),
        "hojas": list(sheets),
        "dias_dichos": days,
        "veredicto": got,
    }


def main() -> int:
    casos = load(CASES)
    graph, hybrid = load_graph(), retriever()
    cuenta: Counter[str] = Counter()
    circulares = 0
    rows: list[dict] = []

    print(f"\n{len(casos)} casos escritos a mano, contra el recorrido entero"
          f" · verificador {'prendido' if VERIFICA else 'APAGADO'}\n")
    for case in casos:
        outcome, licencias, dias, nodos = ran(case, graph, hybrid)
        resultado = check(case, outcome, licencias, dias)
        rows.append(row_of(case, outcome, licencias, dias, resultado, nodos))
        cuenta[resultado] += 1
        circulares += case.circular and resultado == PASA
        marca = "  ok  " if resultado == PASA else f" {resultado} "
        print(f"  [{marca:^22}] {case.pregunta[:62]}")
        if resultado != PASA:
            esperado = case.licencia or case.dato or "que no conteste"
            print(f"       esperaba {esperado!r}")
            print(f"       obtuvo   {outcome!r}" + (f" · {list(licencias)}" if licencias else ""))

    RUN.parent.mkdir(parents=True, exist_ok=True)
    with RUN.open("w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    pasan = cuenta[PASA]
    print(f"\n  {RUN}")
    # El vector canónico, que es con lo que se decide (`objectives`). Va
    # acá y no sólo en `scripts/decide.py` porque el número que se lee es
    # el que se usa: dejar `pasan` solo invita a decidir con O1 nada más,
    # y C1 es la restricción.
    print(f"  {scored(rows)}")
    print(f"\n  pasan {pasan} de {len(casos)}")
    for etiqueta, n in sorted(cuenta.items(), key=lambda kv: -kv[1]):
        if etiqueta != PASA:
            print(f"    {n:3}  {etiqueta}")
    if circulares:
        print(
            f"\n  `[!]` {circulares} de los {pasan} que pasan tienen la expectativa sacada de "
            "`licencias.json`,\n        que es el archivo que el sistema también lee: prueban que "
            "la consulta llegue\n        a la hoja correcta, no que la hoja esté bien parseada."
        )
    # Informa y no corta, como `verify-corpus`: hoy casi todos fallan y un
    # objetivo que nunca puede pasar enseña a ignorarlo. Se pone en 0 el
    # día que la lista esté verde.
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
