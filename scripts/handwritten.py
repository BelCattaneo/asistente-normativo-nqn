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
import time
from collections import Counter
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, "src")

# Los imports van después del `sys.path` porque `src` no es un paquete
# instalable (`#107`) y sin esto no resuelven. Acá había una supresión de
# `E402` por línea: no suprimían nada —esa regla no la reporta `ruff` ni
# con `--preview`— así que afirmaban una regla que este repo no corre.

from answer import retriever
from common import telemetry
from evaluation.metrics import said
from evaluation.objectives import EMITS, scored
from evaluation.real_cases import ABSTIENE, CASES, PASA, RUN, RealCase, check, load
from evaluation.rubric import corpus_texts, parts_of, rubric
from evaluation.scoring import conflicts, sheets_of
from graphs.flow import run
from interfaces.api import verifier_on
from kg.build import differs_between
from kg.ficha import Case
from kg.graph import load as load_graph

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


class Ran(NamedTuple):
    """Lo que una corrida de un caso deja, con nombre.

    Era una tupla de cuatro y la quinta —el estado entero, que la rúbrica
    necesita para leer la ficha y el veredicto— la volvía ilegible en el
    punto de llamada. Nombrarla es más barato que contar posiciones.
    """

    outcome: str
    licences: tuple[str, ...]
    days: str | None
    sheets: tuple[str, ...]
    state: object
    unanswered: tuple[str, ...]
    rule: str
    #: Lo que tardó la consulta entera. Medido acá y no adentro porque
    #: lo que el directivo espera es esto, no una etapa.
    seconds: float = 0.0


def ran(case: RealCase, graph, hybrid) -> Ran:  # noqa: ANN001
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
    arranco = time.perf_counter()
    state = run(Case(asked=case.pregunta, escalafon=case.escalafon), graph, hybrid, ask=VERIFICA)
    entera = time.perf_counter() - arranco
    ficha = state.answer.ficha if state.answer else None
    titulos = sheets_of(graph, ficha.supports) if ficha else {}
    nodos = tuple(n for n in (ficha.supports if ficha else ()) if n.startswith("sheet:"))
    dias = ficha.fields["days"].value if ficha and "days" in ficha.fields else None
    sin = tuple(ficha.unanswered) if ficha else ()
    return Ran(
        state.verdict.outcome, tuple(titulos), dias, nodos, state, sin, state.verdict.rule, entera
    )


def cost_of(gastado: telemetry.Spent) -> dict:
    """Lo que ese caso costó, para que la corrida lo pueda diferir.

    Va en la fila y no sólo en el total porque el total no deja ver de
    dónde sale la cola: el p95 de la corrida es **un** caso, y sin el
    costo por fila no se puede decir cuál ni por qué —si pidió el juicio
    de dos hojas, si el Verificador reintentó, si la reescritura no estaba
    cacheada—.

    `[!]` **Y estos números no son comparables entre máquinas**, a
    diferencia del resto del archivo: los veredictos son deterministas
    (§M51 lo midió byte a byte) y los segundos dependen de la máquina, la
    carga y si el modelo estaba cargado en memoria. Por eso van con su
    nombre aparte y `verify-determinism` no los mira.

    `modelos` va primero porque sin él los demás no se pueden leer: desde
    que hay dos proveedores, una fila contestada por el servicio remoto y
    una contestada en la máquina eran idénticas, y son otro sistema.
    """
    return {
        "modelos": list(gastado.models),
        "llamadas": gastado.calls,
        "cacheadas": gastado.cached,
        "tokens_prompt": gastado.prompt_tokens,
        "tokens_salida": gastado.output_tokens,
        "segundos": round(gastado.seconds, 3),
    }


def row_of(case: RealCase, got: str, salio: Ran, parts: dict, roces: tuple[str, ...]) -> dict:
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
        "outcome": salio.outcome,
        "licencias": list(salio.licences),
        "hojas": list(salio.sheets),
        "dias_dichos": salio.days,
        "veredicto": got,
        # La regla de la política, para poder contar **cómo** contesta y
        # no sólo si acierta: multi-query hizo que más respuestas lleguen
        # a hojas del escalafón general, cuya norma el corpus no tiene,
        # así que llevan la salvedad de vigencia (`norma_ausente`). Sin
        # este campo eso no se puede medir sin volver a correr.
        "regla": salio.rule,
        # Las columnas que las hojas citadas se contradicen y las que la
        # ficha dejó sin contestar. Van acá porque **no aparecen en
        # ninguna otra métrica**: los casos donde la ficha sale fina son
        # los de título compartido, que no tienen hoja patrón, así que
        # Context Recall los deja fuera del denominador y `check` sólo
        # mira la licencia y los días (§M55).
        "en_conflicto": list(roces),
        "sin_contestar": sorted(salio.unanswered),
        "rubric": parts,
    }


def parts_for(graph, case: RealCase, salio: Ran, texts: dict[str, str]) -> dict:  # noqa: ANN001
    """Las cuatro de la lámina 44 para un caso del set a mano.

    Dos cosas que este set tiene y el derivado no, y que entran por los
    dos argumentos que `#M53` y `#M54` agregaron:

    * **la contestabilidad la declara el caso** (`can_be_answered`), que
      es la única forma de que «Abstención correcta» tenga denominador:
      las 10 preguntas fuera de alcance no tienen provisión que caminar;
    * **la hoja patrón es un nodo** (`case.hoja`) y no un título, porque
      10 títulos están repartidos entre 27 de las 86 hojas. Donde el caso
      no la puede determinar va `""`, y entonces `coverage` devuelve
      `Coverage(0, 0)` y no suma al denominador — que es exactamente lo
      que corresponde: no hay patrón contra el que contar columnas.
    """
    return parts_of(
        graph,
        salio.state.answer,
        texts,
        {"sheet": case.hoja or "", "provision": ""},
        salio.state.verdict,
        can_be_answered=case.espera != ABSTIENE,
    )


def which() -> tuple[Path, Path]:
    """Qué set correr y dónde dejar la corrida.

    Sin argumento, el set de 60 que decide los cambios. Con uno, el que
    se le pase —`data/evaluation/cases_holdout.jsonl` son las **20
    apartadas**— y la corrida sale al lado, con el mismo nombre.

    `[!]` **El held-out se mide una vez y no decide nada.** Las 60 son el
    instrumento con el que se aceptan o rechazan cambios (§M52), y por eso
    las tres decisiones de esta semana se tomaron sobre ellas: eso hace
    que su 60% sea una **estimación optimista**, que es la convención que
    este proyecto no estaba cumpliendo. Las 20 existen para ponerle número
    a ese sesgo, y pierden ese valor en cuanto alguien use su resultado
    para elegir un cambio.
    """
    if len(sys.argv) < 2:
        return CASES, RUN
    set_path = Path(sys.argv[1])
    nombre = set_path.stem.removeprefix("cases_")
    return set_path, RUN.parent / f"{nombre}.jsonl"


def main() -> int:
    set_path, run_path = which()
    casos = load(set_path)
    graph, hybrid = load_graph(), retriever()
    # Una sola pasada sobre el corpus para «Citación correcta», como el
    # barrido: leer el texto por campo serían miles de pasadas.
    texts = corpus_texts(hybrid.records, graph)
    cuenta: Counter[str] = Counter()
    circulares = 0
    rows: list[dict] = []

    print(f"\n{len(casos)} casos de {set_path.name}, contra el recorrido entero"
          f" · verificador {'prendido' if VERIFICA else 'APAGADO'}\n")
    gastadas: list[telemetry.Call] = []
    recuperando: list[float] = []
    enteras: list[float] = []
    for case in casos:
        telemetry.reset()
        salio = ran(case, graph, hybrid)
        gastadas += telemetry.calls()
        recuperando.extend(telemetry.timings("recuperacion"))
        enteras.append(salio.seconds)
        # De qué mitad salió la ficha, y si las dos mitades dicen lo
        # mismo. Las dos vienen del grafo —que este arnés tiene y `check`
        # a propósito no— y la decisión la toma `check`, que es donde
        # lleva tests (regla 9).
        ficha = salio.state.answer.ficha if salio.state.answer else None
        difieren = tuple(
            columna
            for titulo in salio.licences
            for columna in differs_between(graph, titulo)
        )
        resultado = check(
            case, salio.outcome, salio.licences, salio.days,
            answered_for=ficha.answered_for if ficha else None,
            differs=difieren,
        )
        roces = conflicts(graph, salio.sheets)
        rows.append(
            row_of(case, resultado, salio, parts_for(graph, case, salio, texts), roces)
            | cost_of(telemetry.spent())
        )
        cuenta[resultado] += 1
        circulares += case.circular and resultado == PASA
        marca = "  ok  " if resultado == PASA else f" {resultado} "
        print(f"  [{marca:^22}] {case.pregunta[:62]}")
        if resultado != PASA:
            esperado = case.licencia or case.dato or "que no conteste"
            print(f"       esperaba {esperado!r}")
            print(f"       obtuvo   {salio.outcome!r}"
                  + (f" · {list(salio.licences)}" if salio.licences else ""))

    run_path.parent.mkdir(parents=True, exist_ok=True)
    with run_path.open("w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    cuatro = rubric(rows, right=PASA, key="veredicto")
    con_patron = sum(1 for row in rows if row["hoja_esperada"])
    pasan = cuenta[PASA]
    print(f"\n  {run_path}")
    # El vector canónico, que es con lo que se decide (`objectives`). Va
    # acá y no sólo en `scripts/decide.py` porque el número que se lee es
    # el que se usa: dejar `pasan` solo invita a decidir con O1 nada más,
    # y C1 es la restricción.
    print(f"  {scored(rows)}")
    # Con su intervalo, **las tasas y no el vector**: el vector sirve para
    # comparar dos corridas del mismo set, donde las preguntas son las
    # mismas y el sistema es determinista, así que un intervalo ahí
    # invitaría justo a la confusión que `metrics.interval` documenta.
    print(f"  Context Recall      {said(cuatro.coverage.resolved, cuatro.coverage.expected)}"
          f"  columnas, de los {con_patron} casos con hoja patrón que aciertan")
    print(f"  Citación correcta   {said(cuatro.cited.grounded, cuatro.cited.checkable)}"
          "  valores con número")
    sin_contestar = cuatro.abstained
    print(f"  Abstención correcta {said(sin_contestar.unanswerable, sin_contestar.abstentions)}"
          "  abstenciones en un caso que no se debía contestar")
    print(f"  Formato/contrato    {said(cuatro.contract.built, cuatro.contract.asked)}"
          "  fichas que el contrato dejó pasar")
    finas = [
        row for row in rows if row["outcome"] == EMITS and row["en_conflicto"]
    ]
    # El costo, que hasta §M62 el sistema tenía y tiraba. Va con su
    # denominador porque la caché de la reescritura lo puede volver
    # engañoso: en una re-corrida acierta en todas y su costo sale 0.
    print(f"  costo del modelo    {telemetry.summarize(tuple(gastadas))}")
    print(f"  latencia            consulta entera mediana {telemetry.rank(enteras, 0.50):.2f} s"
          f" · p95 {telemetry.rank(enteras, 0.95):.2f} s"
          f"  ·  recuperación mediana {telemetry.rank(recuperando, 0.50):.2f} s"
          f" · p95 {telemetry.rank(recuperando, 0.95):.2f} s"
          f"  ·  {len(recuperando)} búsquedas en {len(enteras)} consultas")
    print(f"  fichas finas        {len(finas)} de {sum(1 for r in rows if r['outcome'] == EMITS)}"
          "  emitidas con columnas en blanco porque las hojas citadas discrepan")
    for row in finas:
        print(f"      {len(row['hojas'])} hojas · {len(row['en_conflicto'])} columnas · "
              f"[{row['veredicto']}] «{row['pregunta'][:44]}»")
    print(f"\n  pasan {said(pasan, len(casos))}")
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
