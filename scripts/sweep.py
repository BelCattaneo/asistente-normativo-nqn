"""Corre el set de evaluación sin pasar por la interfaz.

Tercera tarea de la épica ⑤, y el arnés del que cuelgan los cuatro brazos. Lo
que hace es trivial —leer `cases.jsonl`, correr un brazo por caso, escribir
los resultados— y la razón de que exista aparte de la interfaz es que la
interfaz todavía no existe y los números no pueden esperarla.

Los cuatro brazos que el plan compromete, y en qué estado está cada uno:

  A  NotebookLM sobre los PDF crudos       manual, con transcripciones fechadas
  B  RAG híbrido sobre los crudos          falta: necesita un corpus sin parsear
  C  sobre la estructura recuperada        el índice híbrido, §M11
  D  C + grafo                             `answer.resolve`, §M17

**Lo que la comparación mide es la tesis del proyecto**: C contra B es cuánto
vale recuperar la estructura que el escaneo destruyó, y D contra C cuánto vale
el grafo. Las dos están medidas por separado (§M11, §M14) y lo que falta es
correrlas sobre el mismo set, con las mismas métricas, de una.

Para que los brazos sean comparables, **todos devuelven un ranking de
pasajes**. El brazo D no es un recuperador —entrega un conjunto, no un
orden— así que su ranking se arma insertando, después de cada pasaje, los
pasajes que su clausura alcanza. Es la forma estándar de comparar un
recuperador contra recuperador+expansión, y deja nDCG y MRR legibles.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, "src")

from answer import CONSIDERED, resolve, retriever  # noqa: E402
from evaluation.cases import OUT as CASES  # noqa: E402
from evaluation.metrics import hit_rate_at_k, mrr, ndcg_at_k, precision_at_k, recall_at_k  # noqa: E402
from evaluation.rubrica import corpus_texts, parts_of, rubric  # noqa: E402
from evaluation.scoring import VERDICTS, answerable, columns, verdict  # noqa: E402
from kg.build import Graph, load, node_of  # noqa: E402
from kg.ficha import Case  # noqa: E402
from kg.query import closure  # noqa: E402
from rag.retrievers.hybrid import Hybrid, serves  # noqa: E402

RUNS = Path("data/evaluation/runs")

#: Los cortes que la rúbrica pide. `@10` es lo que llega al redactor y `@20`
#: es la meta que la lámina 44 fija para Recall — «≥ 0.85 @20».
CUTS = (5, 10, 20)


def passage_ids(hybrid: Hybrid) -> list[str]:
    """Un nombre **único** por pasaje, para que los rankings se comparen.

    El nodo del grafo cuando lo identifica sin ambigüedad, y `capa:posición`
    cuando no. Las dos mitades de esa condición hacen falta:

    El nodo, porque el brazo D inyecta nombres de nodo en su ranking y tienen
    que coincidir con el conjunto relevante.

    Y la posición, porque **el nombre de nodo no siempre es único**: medido,
    399 de los 1.667 pasajes comparten uno con otro, todos del Estatuto, y
    `provision:Ley_14.473:168:-:reglamentacion` lo comparten **43** — esa
    reglamentación son 43 ítems numerados y `provision_id` no tiene lugar
    para el ítem. Hoy no afecta ninguna métrica porque los objetivos del set
    son provisiones del Régimen y del EPCAPP, y cero ids relevantes
    colisionan; mordería en cuanto el Estatuto entre al grafo, que es lo que
    §F lista como el próximo trabajo.
    """
    names = [node_of(record) for record in hybrid.records]
    once = {name for name in names if name and names.count(name) == 1}
    return [
        name if name in once else f"{record['corpus']}:{position}"
        for position, (record, name) in enumerate(zip(hybrid.records, names, strict=True))
    ]


def relevant_for(case: dict, names: list[str], hybrid: Hybrid) -> set[str]:
    """Los pasajes que **son** la provisión que el caso espera."""
    wanted = case["expects"]["provision"]
    return {
        names[i] for i, record in enumerate(hybrid.records) if node_of(record) == wanted
    }


def arm_structure(
    case: dict, graph: Graph, hybrid: Hybrid, names: list[str], texts: dict[str, str]
) -> dict:
    """Brazo C: el índice híbrido sobre la estructura recuperada.

    Pasa por `search` y no por `lexically`/`densely`/`fuse`/`weave` a mano,
    que es como estaba y por qué la comparación contra el brazo D no valía:
    `search` reordena y recorta a la ventana, los atajos no. Los dos brazos
    recibían el mismo `retriever()` —con reordenador— y solo uno lo usaba.
    Medido, el brazo C con reordenador cae de 0,606 a 0,586 de R@20, que es
    exactamente el número que §M18 le atribuía al grafo.
    """
    found = hybrid.search(case["asked"], top=max(CUTS), keep=serves(case.get("escalafon")))
    where = {id(record): i for i, record in enumerate(hybrid.records)}
    return {"ranked": [names[where[id(f.record)]] for f in found]}


def arm_nodes(
    case: dict, graph: Graph, hybrid: Hybrid, names: list[str], texts: dict[str, str]
) -> dict:
    """Brazo C′: lo mismo, pero solo los pasajes que el grafo sostiene.

    Existe porque sin él la comparación C contra D mide **dos** cosas a la
    vez: el brazo D solo puede nombrar nodos —descarta el pasaje sin nodo
    antes de rankearlo— y el C nombra cualquiera de los 1.667, así que D
    llega con más lugares útiles entre sus 20. C′ es el control.

    **Mismo presupuesto de entrada que C y D**: los mismos `max(CUTS)`
    pasajes de `search`, quedándose con los que el grafo sostiene. Así D
    contra C′ aísla la clausura, porque las dos parten de la misma
    recuperación y solo una expande.

    Esto hace que C′ devuelva **menos** ids que C y D —se contrae donde D
    se expande—, y eso es el resultado y no un defecto: el recall a 20 de
    una lista de 7 mide exactamente lo que el índice alcanza sin el grafo.
    La comparación alternativa —escanear más profundo hasta llenar 20
    lugares de nodo— contesta otra pregunta, «a igual largo de salida», y
    da vuelta el signo. Las dos están en §M18; la de acá es la del mismo
    presupuesto, que es la que §M18 pregunta.
    """
    found = hybrid.search(case["asked"], top=max(CUTS), keep=serves(case.get("escalafon")))
    ranked: list[str] = []
    for f in found:
        name = node_of(f.record)
        if name and name in graph.nodes and name not in ranked:
            ranked.append(name)
    return {"ranked": ranked[: max(CUTS)]}


def arm_graph(
    case: dict, graph: Graph, hybrid: Hybrid, names: list[str], texts: dict[str, str]
) -> dict:
    """Brazo D: lo mismo, más lo que la clausura alcanza desde cada pasaje.

    Y además el resultado de la ficha, que es lo que mide §M17 y ninguna
    métrica de IR captura: una ficha completa de la licencia equivocada
    puntúa igual que una correcta en Recall@k.
    """
    # Dos llamadas y no una, porque miden cosas distintas.
    #
    # El **ranking** se arma con `max(CUTS)` pasajes para que R@20 se pueda
    # comparar contra el del brazo C, que ve 20. Con el default el brazo D
    # veía la mitad y la comparación era un handicap disfrazado.
    #
    # La **ficha** se arma con `CONSIDERED`, que es el punto de operación que
    # §M19 fijó. Informarla a 20 diría que el sistema emite 32 fichas
    # equivocadas cuando en su configuración emite 10.
    asked = Case(asked=case["asked"], escalafon=case.get("escalafon"))
    answer = resolve(asked, graph, hybrid, top=max(CUTS))
    emitted = resolve(asked, graph, hybrid, top=CONSIDERED)
    ranked: list[str] = []
    for found in answer.passages:
        name = node_of(found.record)
        here = name if name else None
        if here and here not in ranked:
            ranked.append(here)
        if here and here in graph.nodes:
            for kind_nodes in closure(graph, here).reached.values():
                for reached in kind_nodes:
                    if reached not in ranked:
                        ranked.append(reached)

    # El veredicto lo da `evaluation.scoring` y no este script. La versión
    # que vivía acá cruzaba por prefijo —`acierta` si algún título empieza
    # con el esperado— y en seis de los 99 casos el título esperado es
    # prefijo del de **el otro escalafón**, que es justo el error que
    # `Ficha.answered_for` existe para impedir. Y colapsaba «sin entrada en
    # el grafo» con «la entrada no llega a ninguna hoja», que son dos
    # fallas distintas.
    # Y las 12 columnas, que son el entregable y hasta §M21 no tenían
    # número: `ficha` sola no distingue una ficha completa de una con el
    # título bien y todo en blanco.
    cols = columns(graph, emitted, case["expects"]["sheet"])
    return {
        "ranked": ranked[: max(CUTS)],
        "ficha": verdict(graph, emitted, case["expects"]["title"]),
        "columns": {
            "expected": cols.expected, "answered": cols.answered, "exact": cols.exact,
            "differs": cols.differs, "missing": cols.missing, "spurious": cols.spurious,
        },
        "answerable": answerable(graph, case["expects"]["provision"], case["expects"]["sheet"]),
        "by_elimination": emitted.by_elimination,
        # Las cuatro métricas de la rúbrica, por caso, para que `rubric`
        # las pliegue. Van desde `emitted` y no desde `answer`: el punto
        # de operación es `CONSIDERED`, y con `max(CUTS)` el sistema arma
        # 96 fichas en vez de 77 y tres de los cuatro titulares cambian.
        "rubrica": parts_of(graph, emitted, texts, case["expects"]),
        "notes": list(emitted.notes),
    }


ARMS: dict[str, Callable[[dict, Graph, Hybrid, list[str], dict[str, str]], dict]] = {
    "C-estructura": arm_structure,
    "C2-solo-nodos": arm_nodes,
    "D-estructura+grafo": arm_graph,
}


def report(rows: list[dict], arm: str) -> str:  # noqa: C901
    """Las métricas de la rúbrica, por forma de pregunta y en total.

    Separadas por forma porque §M11 ya midió que las muestras fáciles y las
    difíciles miden tareas distintas, y el set lo heredó: la forma «por
    título» comparte el 88% de sus palabras con la respuesta y la forma «por
    documento» el 24%. Un promedio las taparía.
    """
    lines = [f"=== {arm}: {len(rows)} casos"]
    forms = sorted({r["form"] for r in rows}) + ["TOTAL"]
    header = "  ".join(f"R@{k}  nDCG@{k}" for k in CUTS)
    lines.append(f"    {'forma':16} {'n':>3}   {header}   MRR")
    for form in forms:
        group = rows if form == "TOTAL" else [r for r in rows if r["form"] == form]
        if not group:
            continue
        cells = []
        for k in CUTS:
            cells.append(f"{statistics.mean(r[f'recall@{k}'] for r in group):.2f}")
            cells.append(f"{statistics.mean(r[f'ndcg@{k}'] for r in group):.2f}")
        mean_mrr = statistics.mean(r["mrr"] for r in group)
        lines.append(
            f"    {form:16} {len(group):>3}   "
            + "  ".join(f"{c:>5}" for c in cells)
            + f"   {mean_mrr:.2f}"
        )
    if any("ficha" in r for r in rows):
        # Las conversaciones aparte de las preguntas sueltas. Un caso que
        # espera un `pedir_dato` prueba **si el sistema pregunta**, y
        # puntuarlo por su respuesta es puntuar otra cosa — mide bien una
        # pregunta que el caso nunca hizo. Hasta que la épica ④ pueda
        # preguntar, se corren igual y se reportan separadas.
        for kind, group in (
            ("pregunta suelta", [r for r in rows if not r["conversation"]]),
            ("conversación — espera pedir_dato", [r for r in rows if r["conversation"]]),
        ):
            if not group:
                continue
            tally = Counter(r["ficha"] for r in group if "ficha" in r)
            # En el orden de `VERDICTS` y no alfabético: `acierta` y las dos
            # formas de equivocarse van primero porque son lo que se lee.
            lines.append(
                f"    ficha · {kind} ({len(group)}): "
                + " · ".join(f"{v} {tally[v]}" for v in VERDICTS if tally[v])
            )
    if any("columns" in r for r in rows):
        # Condicionado al veredicto: una ficha de la licencia equivocada
        # puede tener doce columnas exactas **de otra licencia**, así que
        # el promedio sobre todas no significaría nada.
        aciertan = [r for r in rows if r.get("ficha") == "acierta"]
        emitidas = [r for r in rows if "columns" in r and r["columns"]["answered"] >= 0]
        for etiqueta, grupo in (("de las que aciertan", aciertan), ("de todas", emitidas)):
            if not grupo:
                continue
            c = [r["columns"] for r in grupo]
            exacto = sum(x["exact"] for x in c)
            esperado = sum(x["expected"] for x in c)
            contestado = sum(x["answered"] for x in c)
            vacias = sum(1 for x in c if x["answered"] == 0)
            lines.append(
                f"    columnas · {etiqueta} ({len(grupo)}): "
                f"exactas {exacto}/{esperado} ({100 * exacto / esperado:.0f}%) · "
                f"contestadas {contestado} · difieren {sum(x['differs'] for x in c)} · "
                f"sin contestar {sum(x['missing'] for x in c)} · fichas en blanco {vacias}"
            )
    if any("rubrica" in r for r in rows):
        # Las cuatro de la lámina 44 que estaban computadas y sin nombre. El
        # pliegue —y a qué población va condicionada cada una— lo decide
        # `evaluation.rubrica.rubric`, no este script (regla 9).
        four = rubric(rows)
        lines.append(
            f"    Context Recall      {four.coverage.rate:>4.0%}   "
            f"{four.coverage.resolved}/{four.coverage.expected} columnas, "
            "de las fichas que aciertan"
        )
        lines.append(
            f"    Citación correcta   {four.cited.rate:>4.0%}   "
            f"{four.cited.grounded}/{four.cited.checkable} valores sustantivos con número "
            f"(piso: la hoja escribe 100% donde la norma dice «íntegra») · "
            f"{four.cited.administrative} de columna administrativa · "
            f"{four.cited.unverifiable} sin dígitos"
        )
        lines.append(
            f"    Abstención correcta {four.abstained.rate:>4.0%}   "
            f"{four.abstained.unanswerable}/{four.abstained.abstentions} abstenciones caen "
            "en un caso no contestable — el set derivado no la puede medir, porque §M22 "
            "verificó que los 99 lo son"
        )
        lines.append(
            f"    Formato/contrato    {four.contract.rate:>4.0%}   "
            f"{four.contract.built} fichas construidas · {four.contract.refused} que el "
            f"contrato rechazó · {len(rows) - four.contract.asked} casos que nunca la pidieron"
        )
    missing = sum(1 for r in rows if not r["relevant"])
    if missing:
        lines.append(
            f"    {missing} casos cuyo objetivo no está en el corpus — cuentan aparte, "
            "no como cero"
        )
    return "\n".join(lines)


def sweep(arm: str, cases_path: Path = CASES, out_dir: Path = RUNS) -> str:
    # `retriever()` y no `Hybrid()`: el punto de operación del pipeline
    # lleva el reordenador, que §M19 midió partiendo a la mitad las
    # fichas equivocadas.
    graph, hybrid = load(), retriever()
    names = passage_ids(hybrid)
    texts = corpus_texts(hybrid.records)
    run = ARMS[arm]
    rows: list[dict] = []
    with cases_path.open(encoding="utf-8") as handle:
        cases = [json.loads(line) for line in handle if line.strip()]

    for case in cases:
        relevant = relevant_for(case, names, hybrid)
        found = run(case, graph, hybrid, names, texts)
        row = {
            "id": case["id"],
            "form": case["form"],
            "conversation": bool(case.get("turns")),
            "relevant": sorted(relevant),
            "mrr": mrr(found["ranked"], relevant),
            **{f"recall@{k}": recall_at_k(found["ranked"], relevant, k) for k in CUTS},
            **{f"precision@{k}": precision_at_k(found["ranked"], relevant, k) for k in CUTS},
            **{f"ndcg@{k}": ndcg_at_k(found["ranked"], relevant, k) for k in CUTS},
            **{f"hit@{k}": hit_rate_at_k(found["ranked"], relevant, k) for k in CUTS},
            **{k: v for k, v in found.items() if k != "ranked"},
        }
        rows.append(row)

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{arm}.jsonl"
    with path.open("w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
    return f"{path}\n{report(rows, arm)}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=sorted(ARMS), nargs="?", default=None)
    args = parser.parse_args()
    for arm in [args.arm] if args.arm else sorted(ARMS):
        print(sweep(arm))
        print()


if __name__ == "__main__":
    main()
