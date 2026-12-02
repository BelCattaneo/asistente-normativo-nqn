"""Corre el set de evaluación sin pasar por la interfaz.

Tercera tarea de la épica ⑤, y el arnés del que cuelgan los cuatro brazos. Lo
que hace es trivial —leer `cases_derived.jsonl`, correr un brazo por caso, escribir
los resultados— y la razón de que exista aparte de la interfaz es que la
interfaz todavía no existe y los números no pueden esperarla.

Los cuatro brazos que el plan compromete, y en qué estado está cada uno:

  A  NotebookLM sobre los PDF crudos       manual, con transcripciones fechadas
  B  RAG híbrido sobre los crudos          ✅ §M32 — la capa cosechada
  C3 sobre la estructura sola               ✅ §M32 — el par del brazo B
  C  sobre el corpus entero                 el índice híbrido, §M11
  D  C + grafo                              `answer.resolve`, §M17

**Lo que la comparación mide es la tesis del proyecto**: B contra C3 es cuánto
vale recuperar la estructura que el escaneo destruyó, y D contra C cuánto vale
el grafo.

Y la comparación **no se lee a igual `k`**. Un pasaje parseado son 657
caracteres y una página cruda 2.096, así que a igual `k` el brazo crudo entrega
3,2 veces más texto: Recall@20 contra Recall@20 compara 47 KB contra 25 KB y
llama empate a lo que no lo es. Medido en §M32, a igual contexto la estructura
vale **+0,21 de recall**, y a igual recall vale **la mitad del contexto**.

Para que los brazos sean comparables, **todos devuelven un ranking de
pasajes**. El brazo D no es un recuperador —entrega un conjunto, no un
orden— así que su ranking se arma insertando, después de cada pasaje, los
pasajes que su clausura alcanza. Es la forma estándar de comparar un
recuperador contra recuperador+expansión, y deja nDCG y MRR legibles.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, "src")

# Los imports van después del `sys.path` porque `src` no es un paquete
# instalable (`#107`) y sin esto no resuelven. Acá había una supresión de
# `E402` por línea: no suprimían nada —esa regla no la reporta `ruff` ni
# con `--preview`— así que afirmaban una regla que este repo no corre.

from answer import resolve, retriever
from common import telemetry
from evaluation.cases import OUT as CASES
from evaluation.metrics import (
    context_delivered,
    exactness,
    hit_rate_at_k,
    means_by_form,
    mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)
from evaluation.ranking import (
    delivered,
    passage_ids,
    relevant_by_text,
    relevant_for,
    text_of,
)
from evaluation.rubric import corpus_texts, parts_of, rubric
from evaluation.scoring import (
    COPIES_THE_TITLE,
    HIT,
    VERDICTS,
    answerable,
    asked_for,
    by_form,
    columns,
    judgement,
    judging,
    labelled,
    turns,
    verdict,
)
from graphs.flow import State, run
from interfaces.api import verifier_on
from kg.build import node_of
from kg.ficha import Case
from kg.graph import Graph, load
from kg.query import closure
from rag.retrievers.hybrid import Hybrid, serves

RUNS = Path("data/evaluation/runs")

#: Los cortes que la rúbrica pide. `@10` es lo que llega al redactor y `@20`
#: es la meta que la lámina 44 fija para Recall — «≥ 0.85 @20».
CUTS = (5, 10, 20)

#: Las capas del corpus, y la frontera que el brazo B contra el C mide.
#:
#: `PARSED` son las tres capas que salieron de recuperar la estructura:
#: una provisión por artículo e inciso, con su escalafón y su título.
#: `RAW` es la capa cosechada, que son **páginas enteras** tal como
#: `pdfplumber` las extrae, sin artículo y por lo tanto sin nodo.
#:
#: Y la capa cruda **ya tiene los dos documentos objetivo**: medido, 70
#: páginas de `RegimenLicenciasJustificacionesFranquicias.pdf` y 28 de
#: `EPCAPP-1.pdf`, que es donde viven los objetivos del set. Así que el
#: brazo B no necesita un corpus aparte: es el mismo índice, las mismas
#: consultas y el mismo tejido, restringido a la otra representación de
#: los mismos documentos. Dos corpus construidos por separado habrían
#: metido el tokenizador, los vectores y el tejido como confounds.
PARSED = ("regimen", "epcapp", "estatuto")
RAW = ("cosechadas",)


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


def _turn_played(case: dict, graph: Graph, hybrid: Hybrid, judged: State) -> dict:
    """Si pidió el dato, y si con el dato dicho contesta lo correcto.

    Dos campos y no uno porque son dos fallas distintas: pedir el dato
    equivocado y, habiéndolo pedido bien, contestar mal después. Un solo
    número las taparía, y el plan de la épica ④ promete las dos.

    El dato se pasa como lo pasaría el borde —un `Case` nuevo con el
    escalafón puesto— y no inyectando en el estado: es el mismo camino
    que `interfaces.api` recorre cuando el directivo clickea el botón.

    Las dos guardas son la misma y van juntas a propósito: `flow.run`
    fija `state.answer` en su primera línea, así que un `None` no es un
    caso a cubrir sino que el recorrido cambió. La versión anterior tenía
    la primera como aserción y la segunda como `if … else None`, que es
    peor que cualquiera de las dos sola: leído, decía que una podía
    pasar y la otra no, sobre el mismo invariante.
    """
    turn = case["turns"][0]
    said = Case(asked=case["asked"], escalafon=turn["answer"])
    after = run(said, graph, hybrid, ask=verifier_on())
    assert judged.answer is not None and after.answer is not None, (
        "el recorrido no dejó respuesta"
    )
    return {
        "asking": asked_for(judged.verdict, judged.answer.entry, turn["datum"]),
        "after": {
            "ficha": verdict(graph, after.answer, case["expects"]["title"]),
            "rule": after.verdict.rule if after.verdict else None,
            "emits": bool(after.verdict and after.verdict.emits),
        },
    }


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
    # equivocadas cuando en su configuración emite 10. Desde que esto
    # corre `flow.run`, ese `top` no se escribe acá: lo pone el default de
    # `flow.normative`, que es el mismo `CONSIDERED`. Queda dicho porque
    # el comentario se podía leer contra una línea que ya no está.
    # Y la mitad que puntúa corre **el camino del producto** y no
    # `resolve()` solo: `flow.run` es normativo → desambiguación →
    # verificador → política, que es lo que el directivo recibe. Medido,
    # la diferencia no era de detalle — §M42 midió que el Verificador
    # caza 27 de 34 fichas equivocadas, así que un barrido sin él
    # informaba un piso llamándolo precisión (§M47, `#82`, `#125`).
    #
    # `ask=verifier_on()` y no una bandera de este script: el interruptor
    # es el de la app, y dos interruptores es cómo se desincronizan — el
    # docstring de `verifier_on` lleva ese error con su número.
    asked = Case(asked=case["asked"], escalafon=case.get("escalafon"))
    answer = resolve(asked, graph, hybrid, top=max(CUTS))
    judged = run(asked, graph, hybrid, ask=verifier_on())
    # Guarda y no `or resolve(...)`: `flow.normative` fija `state.answer`
    # en la primera línea del recorrido, así que un `None` acá no es un
    # caso a cubrir, es que el recorrido cambió — y un fallback silencioso
    # correría una segunda recuperación midiendo otra cosa.
    assert judged.answer is not None, "el recorrido no dejó respuesta"
    emitted = judged.answer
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
            # `resolved` va en la fila y no se recalcula al tabular: es el
            # numerador de Context Recall y la única forma de ver, leyendo
            # el archivo, cuánto de lo que `exact` cuenta como distinto es
            # la grafía del escáner.
            "resolved": cols.resolved,
            "differs": cols.differs, "missing": cols.missing, "spurious": cols.spurious,
        },
        "answerable": answerable(graph, case["expects"]["provision"], case["expects"]["sheet"]),
        "by_elimination": emitted.by_elimination,
        # **La decisión de la política, por caso.** Estaba acá y no se
        # guardaba, y por eso el titular del informe —«52 aciertos, 8
        # fichas equivocadas, 87%»— había que calcularlo a mano: el
        # `ficha` de arriba es el veredicto de la **ficha**, que existe
        # igual cuando la política decide no emitirla. Sin este campo,
        # «precisión» no se podía condicionar a lo que el sistema
        # realmente afirma, que es lo único que se le puede contar como
        # acierto o error.
        # **De `judged.verdict` y no de `emitted.verdict`**, que son dos.
        # `flow.policy` recalcula el veredicto con lo que el Verificador
        # dijo y lo deja en `state.verdict`; el de la `Answer` es el de
        # antes del juez y queda viejo ahí mismo. Leer el de la `Answer`
        # habría hecho todo este cambio para nada: el campo diría
        # «emite» donde el producto se abstiene.
        #
        # Y `judged` son **tres estados y no un booleano**, porque
        # `Checked.answers` vale `None` por tres razones distintas
        # (`verifier.py:119`, `:133`, `:136`): no había ficha ni entrada,
        # no había título que juzgar, o se le preguntó y falló. Las dos
        # primeras son casos legítimos; la tercera es el **instrumento
        # roto**, y una medición que las cuenta juntas no puede distinguir
        # «el juez dijo que no hay nada que juzgar» de «ollama no está».
        # `because` es lo que las separa: sólo viene cuando se preguntó.
        "policy": (
            {
                "rule": judged.verdict.rule,
                "emits": judged.verdict.emits,
                "judged": judgement(judged.checked),
            }
            if judged.verdict
            else None
        ),
        # Las cuatro métricas de la rúbrica, por caso, para que `rubric`
        # las pliegue. Van desde `emitted` y no desde `answer`: el punto
        # de operación es `CONSIDERED`, y con `max(CUTS)` el sistema arma
        # 96 fichas en vez de 77 y tres de los cuatro titulares cambian.
        "rubric": parts_of(graph, emitted, texts, case["expects"], judged.verdict),
        "notes": list(emitted.notes),
        # **El turno que el set declara, jugado.** Los 21 casos de
        # conversación traen `{"expects": "pedir_dato", "datum":
        # "escalafon", "answer": "General"}` y el barrido los puntuaba
        # por una ficha resuelta con `escalafon=None`: medía bien una
        # pregunta que el caso nunca hizo (`#82`). Son dos cosas y las
        # dos se pueden puntuar — si pidió el dato, y si con el dato
        # dicho contesta lo correcto— y hasta hoy ninguna se medía:
        # `verdict_asking` existía con 6 tests y **cero llamadores**.
        **(_turn_played(case, graph, hybrid, judged) if case.get("turns") else {}),
    }


def arm_raw(
    case: dict, graph: Graph, hybrid: Hybrid, names: list[str], texts: dict[str, str]
) -> dict:
    """Brazo B: RAG sobre los PDF crudos, sin nada de la estructura.

    Páginas enteras como `pdfplumber` las entrega. No hay artículo, no hay
    inciso, no hay escalafón —así que **tampoco hay filtro de escalafón**,
    y eso no es un handicap que haya que corregir: la etiqueta de
    escalafón sale del parseo, así que su ausencia es parte de lo que
    recuperar la estructura compra.

    Lo que **sí** se iguala es el presupuesto: `search` toma sus `PER_ARM`
    candidatos desde dentro de lo que `keep` permite
    (`rag/retrievers/hybrid.py:505-513`), así que el brazo no sale a
    competir con menos.
    """
    found = hybrid.search(case["asked"], top=max(CUTS), keep=lambda r: r["corpus"] in RAW)
    where = {id(record): i for i, record in enumerate(hybrid.records)}
    return {"ranked": [names[where[id(f.record)]] for f in found]}


def arm_parsed(
    case: dict, graph: Graph, hybrid: Hybrid, names: list[str], texts: dict[str, str]
) -> dict:
    """El par del brazo B: las mismas consultas sobre la estructura sola.

    Existe porque el brazo C ve el corpus entero —las 1.667, páginas
    crudas incluidas— y entonces C contra B no mide la estructura sino la
    estructura **más** las crudas contra las crudas solas. Acá cada brazo
    ve una representación y nada más.

    Sí lleva el filtro de escalafón, porque es lo que la estructura
    habilita y el brazo B no puede tener.
    """
    escalafon = serves(case.get("escalafon"))
    found = hybrid.search(
        case["asked"],
        top=max(CUTS),
        keep=lambda r: r["corpus"] in PARSED and escalafon(r),
    )
    where = {id(record): i for i, record in enumerate(hybrid.records)}
    return {"ranked": [names[where[id(f.record)]] for f in found]}


#: Los cinco brazos, con **una sola firma**: `(case, graph, hybrid, names,
#: texts)`. Por eso varios ignoran argumentos —el crudo no toca el grafo,
#: el de nodos no necesita los textos— y eso no es descuido: es lo que
#: permite que `main` los corra en un bucle y que agregar un brazo no
#: cambie a los demás. `ruff --extend-select ARG` reporta nueve, y son
#: estos; están acá nombrados para que la próxima revisión no los
#: "arregle" rompiendo el tipo del diccionario.
ARMS: dict[str, Callable[[dict, Graph, Hybrid, list[str], dict[str, str]], dict]] = {
    "B-crudas": arm_raw,
    "C3-parseadas": arm_parsed,
    "C-estructura": arm_structure,
    "C2-solo-nodos": arm_nodes,
    "D-estructura+grafo": arm_graph,
}


#: Con qué conjunto relevante se puntúa cada brazo, y **por qué no es uno
#: solo**. Los tres brazos viejos cruzan por **nodo**, que es lo que §M11,
#: §M14 y §M18 midieron y lo que el brazo del grafo puede nombrar. El
#: brazo B recupera páginas crudas, que no tienen artículo y por lo tanto
#: no tienen nodo: medirlo por nodo le daría cero en todos los casos y la
#: tesis quedaría «probada» por construcción.
#:
#: `[v]` Las dos nociones **coinciden en los 100 casos** sobre las capas
#: parseadas, y no comparten punto ciego —una sale de los metadatos del
#: parseo y la otra del texto—, así que `C3-parseadas` por texto es
#: comparable con `C-estructura` por nodo salvo por el recorte del corpus,
#: que es lo que se quiere aislar.
BY_TEXT = ("B-crudas", "C3-parseadas")

#: Lo que cada brazo por texto podía devolver, para calcular su relevancia
#: adentro de eso. Un pasaje que el brazo no ve no es un relevante que no
#: encontró.
SEEN: dict[str, tuple[str, ...]] = {"B-crudas": RAW, "C3-parseadas": PARSED}


def relevance(arm: str, case: dict, records: list[dict], names: list[str]) -> set[str]:
    """El conjunto relevante del caso, en la moneda que el brazo puede pagar."""
    wanted = case["expects"]["provision"]
    if arm not in BY_TEXT:
        return relevant_for(records, names, wanted)
    layers = SEEN[arm]
    return relevant_by_text(
        records,
        names,
        text_of(records, wanted),
        allowed=lambda r: r["corpus"] in layers,
    )


def report(rows: list[dict], arm: str) -> str:  # noqa: C901
    """Las métricas de la rúbrica, por forma de pregunta y en total.

    Separadas por forma porque §M11 ya midió que las muestras fáciles y las
    difíciles miden tareas distintas, y el set lo heredó: la forma «por
    título» comparte el 88% de sus palabras con la respuesta y la forma «por
    documento» el 24%. Un promedio las taparía.
    """
    moneda = "contención de texto" if arm in BY_TEXT else "identidad de nodo"
    vistos = ", ".join(SEEN[arm]) if arm in SEEN else "el corpus entero"
    lines = [f"=== {arm}: {len(rows)} casos · ve {vistos} · relevancia por {moneda}"]
    header = "  ".join(f"R@{k}  nDCG@{k}" for k in CUTS)
    lines.append(f"    {'forma':16} {'n':>3}   {header}   MRR")
    # La aritmética vive en `evaluation.metrics` y acá sólo se dibuja: es
    # la regla 9, que este archivo violaba justo donde más caro sale —
    # son los números que el informe cita.
    for fila in means_by_form(rows, CUTS):
        cells = [f"{x:.2f}" for par in zip(fila.recall, fila.ndcg, strict=True) for x in par]
        lines.append(
            f"    {fila.form:16} {fila.cases:>3}   "
            + "  ".join(f"{c:>5}" for c in cells)
            + f"   {fila.mrr:.2f}"
        )
    # A igual `k` los brazos entregan unidades distintas, así que esta
    # fila es la que hace comparable la de arriba. La cuenta la hace
    # `evaluation.metrics.delivered` y no este archivo: es el titular de
    # §M32 y acá no tenía un solo test (regla 9).
    if (entregado := context_delivered(rows, CUTS)) is not None:
        cells = "  ".join(
            f"@{k} {c / 1000:.1f}k"
            for k, c in zip(CUTS, entregado.chars, strict=True)
        )
        lines.append(f"    contexto entregado por consulta: {cells}")
        if entregado.nodes:
            lines.append(
                f"    y {entregado.nodes} nodos del grafo que no son pasajes del corpus — su "
                "contenido no son caracteres, así que no entran en la fila de arriba"
            )
    if any("ficha" in r for r in rows):
        # Las conversaciones aparte de las preguntas sueltas. Un caso que
        # espera un `pedir_dato` prueba **si el sistema pregunta**, y
        # puntuarlo por su respuesta es puntuar otra cosa — mide bien una
        # pregunta que el caso nunca hizo. Hasta que la épica ④ pueda
        # preguntar, se corren igual y se reportan separadas.
        suelta = [r for r in rows if not r["conversation"]]
        charla = [r for r in rows if r["conversation"]]
        # En el orden de `VERDICTS` y no alfabético: `acierta` y las dos
        # formas de equivocarse van primero porque son lo que se lee. Y la
        # cuenta la hace `evaluation.scoring.labelled`, que cuenta aparte
        # lo que esta lista no sabe nombrar: un veredicto nuevo
        # desaparecía de esta línea sin dejar rastro.
        fichas = labelled((r.get("ficha") for r in suelta), VERDICTS)
        lines.append(f"    ficha · pregunta suelta ({len(suelta)}): {fichas.as_text()}")
        if charla:
            # **Los de conversación se puntúan por lo que prueban.** La
            # versión anterior los listaba por veredicto de ficha al lado
            # de los sueltos, y eso es puntuar una pregunta que el caso
            # nunca hizo: un caso que espera `pedir_dato` prueba **si el
            # sistema pregunta**, y la ficha que se muestre al lado no lo
            # cambia. Ahora se juega el turno declarado, así que se
            # reportan las dos mitades: si pidió el dato, y si con el
            # dato dicho contesta lo correcto.
            # El recuento y la conservación los hace
            # `evaluation.scoring.turns`: la etiqueta que `ASK_VERDICTS`
            # no sabe nombrar se cuenta allá, donde hay un test que
            # verifica que no desaparezca.
            jugo = turns(charla)
            if jugo.plays:
                # Las dos colas por separado: una fila sin etiqueta no es
                # una etiqueta desconocida, es un brazo que no la puntuó.
                falta = ""
                if jugo.unnamed:
                    falta += f" · {jugo.unnamed} sin etiqueta que esta línea sepa nombrar"
                if jugo.unscored:
                    falta += f" · {jugo.unscored} que este brazo no puntuó"
                lines.append(
                    f"    pregunta · conversación ({jugo.cases}): "
                    + " · ".join(f"{v} {n}" for v, n in jugo.asked.items())
                    + falta
                )
            else:
                # Un brazo que puntúa fichas y no juega los turnos: decirlo
                # en vez de imprimir el encabezado con la lista vacía.
                lines.append(
                    f"    conversación ({jugo.cases}): este brazo no juega los turnos, "
                    "así que no se puntúa si el sistema pregunta"
                )
            if jugo.played:
                precision = (
                    f" · precisión {jugo.precision:.0%}" if jugo.precision is not None else ""
                )
                lines.append(
                    f"    y con el dato dicho ({jugo.played}): emite {jugo.emitted} · "
                    f"acierta {jugo.right} · errada {jugo.wrong}{precision}"
                )
    if any(r.get("policy") for r in rows):
        # **Por forma de pregunta, y condicionado a lo que la política
        # emite.** Las dos mitades son necesarias y por separado no
        # alcanzan.
        #
        # Condicionado, porque «precisión» sólo puede contar lo que el
        # sistema **afirma**: una ficha equivocada que la política frenó
        # no es un error que nadie vaya a leer. Es el mismo argumento que
        # el bloque de columnas de abajo ya aplicaba un nivel más abajo.
        #
        # Y por forma, porque §M25 midió que el acierto va del **33%**
        # cuando la pregunta no comparte una palabra con la hoja al
        # **89%** cuando copia más de la mitad. La forma `titulo` copia
        # el título, así que promediar las tres da un número que no
        # describe a ninguna — y el titular del informe salía de ese
        # promedio. La última fila es la que contesta la pregunta que un
        # jurado hace primero: ¿y si la pregunta no copia el título?
        #
        # **Y esto mide el Normativo solo, sin Verificador**, que es lo
        # que este script corre: `resolve()` no lo invoca, el flujo con
        # el juez vive en `graphs.flow.run(ask=…)` y lo corre
        # `handwritten.py`. La diferencia no es de detalle: §M42 midió
        # que el Verificador **caza 27 de 34 fichas equivocadas**, así
        # que la precisión de acá es un piso y no el número del producto.
        # Decirlo en el encabezado es la misma lección del ticket un
        # nivel más arriba — un número sin su población no describe nada.
        #
        # La columna de la derecha **no** se llama «cobertura» a
        # propósito: esa palabra ya nombra Context Recall (372/599
        # columnas) y la fracción de casos contestados, y la misma
        # palabra para dos números es cómo se escribió el titular que
        # este bloque viene a arreglar.
        # **El encabezado lo dice la corrida y no una cadena fija.** La
        # primera versión decía «sin Verificador» porque el barrido
        # llamaba a `resolve()`; cuando pasó a correr el camino del
        # producto, la cadena quedó afirmando lo contrario de lo que el
        # número medía. Y hay un tercer estado que importa más: `judges`
        # devuelve `None` cuando ollama no está (`verifier.py:205-207`),
        # que es fail-safe para el producto y **silencioso** para una
        # medición — sin esta cuenta, un juez caído imprime los números
        # del Normativo solo diciendo que son los del producto.
        # El recuento lo hace `evaluation.scoring.judging`, que es donde
        # se puede testear que un juez caído no se confunda con «no había
        # nada que juzgar» (regla 6). Acá sólo se elige la cadena.
        juez = judging(rows)
        if juez.broken:
            # Primero y con nombre propio: es el instrumento roto, y un
            # número medido con el juez caído no es el mismo número.
            said = (
                f"← Verificador: juzgó {juez.judged}, **falló en {juez.failed}** — "
                "esos miden el Normativo solo"
            )
        elif not juez.asked:
            said = "← Normativo solo: no se le preguntó al Verificador en ningún caso"
        else:
            sin = juez.nothing + juez.unchecked
            said = f"← con Verificador, que juzgó {juez.judged}" + (
                f" · {sin} sin título que juzgar" if sin else ""
            )
        lines.append(
            f"    {'emite · por forma':24} {'n':>3} {'emite':>6} {'acierta':>8}"
            f" {'errada':>7} {'precisión':>10} {'aciertos/n':>11}   {said}"
        )
        for t in by_form(rows):
            precision = "—" if t.precision is None else f"{t.precision:.0%}"
            lines.append(
                f"      {t.label:22} {t.cases:>3} {t.emitted:>6} {t.right:>8}"
                f" {t.wrong:>7} {precision:>10} {t.solved:>10.0%}"
            )
        # Y las cuatro de la lámina 44 con el mismo corte, porque al menos
        # Context Recall se calcula «de las fichas que aciertan» y esa
        # población está dominada por una forma.
        lines.append(
            f"    {'rúbrica · por forma':24} {'recall':>7} {'citación':>9}"
            f" {'abstención':>11} {'contrato':>9}"
        )
        forms = sorted({r["form"] for r in rows})
        for label, group in (
            *((form, [r for r in rows if r["form"] == form]) for form in forms),
            ("TOTAL", rows),
            ("sin copiar el título",
             [r for r in rows if r["form"] != COPIES_THE_TITLE]),
        ):
            if not group or not any("rubric" in r for r in group):
                continue
            four = rubric(group)
            lines.append(
                f"      {label:22} {four.coverage.rate:>6.0%} {four.cited.rate:>9.0%}"
                f" {four.abstained.rate:>11.0%} {four.contract.rate:>9.0%}"
            )
    if any("columns" in r for r in rows):
        # Condicionado al veredicto: una ficha de la licencia equivocada
        # puede tener doce columnas exactas **de otra licencia**, así que
        # el promedio sobre todas no significaría nada.
        # `HIT` y no el literal: es el único lugar del repo que lo
        # escribía a mano, y si la constante cambia esta fila se vacía en
        # silencio. Y `emitidas` tenía un `and answered >= 0` que no
        # filtraba nada —`answered = len(got)`, nunca negativo—.
        aciertan = [r for r in rows if r.get("ficha") == HIT]
        emitidas = [r for r in rows if "columns" in r]
        for etiqueta, grupo in (("de las que aciertan", aciertan), ("de todas", emitidas)):
            if not (medido := exactness(grupo)).cases:
                continue
            # `rate` es `None` y no 0% cuando no se esperaba ninguna
            # columna: cero sobre cero no es un fracaso. Este archivo
            # imprimía 0% ahí.
            tasa = "—" if medido.rate is None else f"{medido.rate:.0%}"
            # `resueltas` al lado de `exactas`, que es lo que vuelve
            # legible Context Recall: la brecha entre las dos es la
            # grafía del escáner y no una columna que falte.
            lines.append(
                f"    columnas · {etiqueta} ({medido.cases}): "
                f"exactas {medido.exact}/{medido.expected} ({tasa}) · "
                f"resueltas {medido.resolved} · "
                f"contestadas {medido.answered} · difieren {medido.differs} · "
                f"sin contestar {medido.missing} · fichas en blanco {medido.blank}"
            )
    if any("rubric" in r for r in rows):
        # Las cuatro de la lámina 44 que estaban computadas y sin nombre. El
        # pliegue —y a qué población va condicionada cada una— lo decide
        # `evaluation.rubric.rubric`, no este script (regla 9).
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
            f"en un caso no contestable — el set derivado no la puede medir, porque los "
            f"{len(rows)} casos salen de las aristas `grounded_in` y por construcción "
            "todos lo son (§M22)"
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
    names = passage_ids(hybrid.records)
    texts = corpus_texts(hybrid.records, graph)
    sizes = delivered(hybrid.records, names)
    run = ARMS[arm]
    rows: list[dict] = []
    with cases_path.open(encoding="utf-8") as handle:
        cases = [json.loads(line) for line in handle if line.strip()]

    for case in cases:
        relevant = relevance(arm, case, hybrid.records, names)
        # `[!]` **Una corrida contra el proveedor remoto escribía filas
        # idénticas a una local.** El brazo `D` tiene el Verificador en el
        # recorrido, así que sus veredictos los produce un modelo, y desde
        # que hay dos proveedores no era el mismo modelo en las dos
        # corridas sin que el archivo lo dijera. El reset es por caso, como
        # en el arnés de las 60, para que la fila diga quién contestó **esa**
        # y no quién contestó alguna anterior.
        #
        # En los brazos que no llaman al modelo queda vacía, que también es
        # la verdad: nadie contestó.
        telemetry.reset()
        found = run(case, graph, hybrid, names, texts)
        row = {
            "id": case["id"],
            "modelos": list(telemetry.spent().models),
            "form": case["form"],
            "conversation": bool(case.get("turns")),
            "relevant": sorted(relevant),
            "mrr": mrr(found["ranked"], relevant),
            **{f"recall@{k}": recall_at_k(found["ranked"], relevant, k) for k in CUTS},
            **{f"precision@{k}": precision_at_k(found["ranked"], relevant, k) for k in CUTS},
            **{f"ndcg@{k}": ndcg_at_k(found["ranked"], relevant, k) for k in CUTS},
            **{f"hit@{k}": hit_rate_at_k(found["ranked"], relevant, k) for k in CUTS},
            # Los caracteres que el brazo **entrega** en cada corte, porque
            # los brazos no entregan la misma unidad y el presupuesto de un
            # generador es de contexto y no de ítems.
            #
            # `sizes.get(n, 0)` y no `sizes[n]`: el brazo del grafo inyecta
            # nombres de nodo que **no son pasajes del corpus** —una hoja,
            # un formulario, un procedimiento— y esos no entregan
            # caracteres de corpus. Darles el largo de un pasaje sería
            # inventarlo, así que se cuentan aparte y se informan.
            **{f"chars@{k}": sum(sizes.get(n, 0) for n in found["ranked"][:k]) for k in CUTS},
            **{
                f"nodes@{k}": sum(1 for n in found["ranked"][:k] if n not in sizes)
                for k in CUTS
            },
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
