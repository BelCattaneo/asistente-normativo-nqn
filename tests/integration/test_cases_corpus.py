"""Que el set de evaluación committeado sea el que el grafo da hoy.

**La guarda que faltaba, y el error que la pide ya ocurrió.** `#44` pide
que el barrido sea comparable entre corridas. Lo que lo rompió no fue una
semilla ni una temperatura: fue que `data/evaluation/cases_derived.jsonl` quedó
**viejo respecto del código del que sale**.

La forma `documento` pregunta por un documento que la hoja exige, y el
partido lo hace `tools.licences.required_documents`. Cuando esa tool
aprendió a sacar el `Form. N* 003` del principio —commit `5b1a4e8`, épica
④— **diez de las preguntas del set cambiaron de texto** y nadie regeneró
el archivo. Los números de §M18 a §M32 quedaron sobre un set que el repo
no podía reproducir, y nada avisaba.

No es revisable leyendo: el archivo es correcto, el código es correcto, y
la relación entre los dos es la que se rompió. Por eso va una guarda y no
un paso en un README.
"""

import json

import pytest

from evaluation.cases import OUT, build
from evaluation.real_cases import CASES as HANDWRITTEN_CASES
from evaluation.real_cases import load as load_handwritten
from evaluation.real_cases import same_licence
from kg.graph import load


@pytest.fixture(scope="module")
def graph():
    try:
        return load()
    except FileNotFoundError:
        pytest.skip("no graph — run `make build-graph`")


@pytest.fixture(scope="module")
def committed():
    if not OUT.exists():
        pytest.skip("no set — run `make build-eval-set`")
    with OUT.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def test_the_committed_set_is_what_the_graph_yields_today(graph, committed):
    """Si esto se pone rojo, `make build-eval-set` y rehacer las corridas:
    el set cambió porque cambió el código del que sale, y los números
    guardados son de otro set."""
    fresh = build(graph)
    por_id = {case.id: case for case in fresh}
    guardados = {case["id"]: case for case in committed}

    faltan = sorted(set(por_id) - set(guardados))
    sobran = sorted(set(guardados) - set(por_id))
    assert not faltan, f"el grafo da {len(faltan)} casos que el archivo no tiene: {faltan[:3]}"
    assert not sobran, f"el archivo tiene {len(sobran)} casos que el grafo ya no da: {sobran[:3]}"

    movidas = [
        caso_id
        for caso_id, caso in por_id.items()
        if caso.asked != guardados[caso_id]["asked"]
    ]
    assert not movidas, (
        f"{len(movidas)} preguntas cambiaron de texto sin regenerar el set — "
        f"la primera: {movidas[0]}"
    )


def test_the_expected_labels_still_point_where_the_graph_says(graph, committed):
    """La etiqueta de un caso son **nodos**, y un nodo que el grafo ya no
    tiene convierte la métrica en cero sin que nada esté mal."""
    huerfanos = [
        (case["id"], node)
        for case in committed
        for key, node in case["expects"].items()
        if key in ("sheet", "provision") and node not in graph.nodes
    ]
    assert not huerfanos, f"{len(huerfanos)} etiquetas apuntan a nodos ausentes: {huerfanos[:3]}"


def test_the_runs_on_disk_cover_the_same_cases_as_the_set(committed):
    """Y la otra mitad del mismo error: una corrida guardada de un set
    anterior se lee igual que una de ahora. Las corridas son el insumo de
    §M31 y §M32.

    `[!]` **Comprueba sólo las corridas del set derivado, y la lista de
    las otras sale de los sets y no de una excepción escrita a mano.**
    El directorio empezó con una sola clase de corrida —los brazos del
    barrido—, sumó la del set a mano y después la del held-out; las dos
    veces esta guarda se puso roja primero, que es exactamente para lo
    que está. La primera vez la arreglé sacando **un** archivo por
    identidad, y la segunda clase volvió a romperla: ahora lo que decide
    es la convención del arnés —`cases_X.jsonl` deja su corrida en
    `runs/X.jsonl`— así que un set nuevo no necesita tocar este test, y
    un archivo que no corresponde a ningún set **sí** lo rompe.

    `[!]` **Y la convención creció una vez más: un set puede tener más de
    un brazo.** §M75 compara `FACETS=0` contra `FACETS=1` sobre el mismo
    set a mano, y las dos corridas tienen que estar en disco o la mitad
    «antes» del canje no se puede verificar. `X-<brazo>.jsonl` es otro
    brazo de `cases_X.jsonl`, así que se excluye de acá —no corrió el set
    derivado— y la guarda de abajo lo chequea contra **su** set. Lo que
    no cambia es lo que esto cuida: un archivo que no corresponde a
    ningún set sigue poniéndolo rojo.
    """
    from pathlib import Path

    nombres = {
        s.stem.removeprefix("cases_") for s in Path("data/evaluation").glob("cases_*.jsonl")
    }
    runs = [
        run
        for run in sorted(Path("data/evaluation/runs").glob("*.jsonl"))
        if not any(run.stem == n or run.stem.startswith(f"{n}-") for n in nombres)
    ]
    if not runs:
        pytest.skip("no runs — run `make sweep`")
    esperados = {case["id"] for case in committed}
    for run in runs:
        with run.open(encoding="utf-8") as handle:
            vistos = {json.loads(line)["id"] for line in handle if line.strip()}
        assert vistos == esperados, (
            f"{run.name} corrió sobre {len(vistos)} casos y el set tiene "
            f"{len(esperados)}: rehacer la corrida"
        )


def test_every_handwritten_run_covers_the_same_questions_as_its_set():
    """Y la corrida de cada set del arnés se chequea contra **su** set.

    Sacarlas de la guarda de arriba las dejaba sin ninguna, que es
    cambiar un falso rojo por un silencio: una corrida a la que le falta
    un caso sigue dando un «24 de 51» que nadie puede desmentir. El par
    de corridas que fija el piso de ruido (§M51) se difiere byte a byte,
    y eso sólo significa algo si las dos cubren el set entero.

    Recorre **todos** los `cases_*.jsonl` que el arnés sabe correr, así
    que el set que se agregue mañana entra sin tocar esto — y el
    held-out, que se mide una vez, también queda cubierto.

    Y **todos los brazos de cada uno**: `X.jsonl` y `X-<brazo>.jsonl`.
    Un canje se decide difiriendo dos corridas caso por caso
    (`objectives.decides` se niega si no cubren el mismo set), así que un
    brazo al que le falta una pregunta no da un número peor sino un
    número que no significa nada.
    """
    from pathlib import Path

    sets = [s for s in sorted(Path("data/evaluation").glob("cases_*.jsonl"))
            if s.stem != "cases_derived"]
    assert sets, "no hay ningún set del arnés: esta guarda no estaría mirando nada"
    for set_path in sets:
        nombre = set_path.stem.removeprefix("cases_")
        carpeta = Path("data/evaluation/runs")
        brazos = sorted(
            run
            for run in {carpeta / f"{nombre}.jsonl", *carpeta.glob(f"{nombre}-*.jsonl")}
            if run.exists()
        )
        if not brazos:
            # **Y el set no se carga.** `load_handwritten` se niega sobre
            # un archivo que no es del arnés, y hay `cases_*.jsonl` que no
            # lo son: calcular esto antes de saber si hay algo que
            # comparar rompía la guarda con un error de formato en vez de
            # saltear el set como siempre hizo.
            continue
        wanted = [case.pregunta for case in load_handwritten(set_path)]
        for run in brazos:
            with run.open(encoding="utf-8") as handle:
                asked = [json.loads(line)["pregunta"] for line in handle if line.strip()]
            assert asked == wanted, (
                f"{run.name} cubre {len(asked)} preguntas y {set_path.name} tiene "
                f"{len(wanted)}, o están en otro orden: rehacer la corrida"
            )


def test_every_expected_licence_is_one_some_sheet_can_produce(graph):
    """Que ninguna expectativa sea imposible de cumplir.

    `[!]` **El error ya había pasado, y el propio caso lo avisaba.** «un
    docente de educación física quiere ir a una competencia de escalada»
    esperaba `LICENCIA POR ACTIVIDADES DEPORTIVAS NO RENTADAS`, que es
    como la nombra el **decreto**; el Manual la tabula como `LICENCIA
    ESPECIAL DEPORTIVA`, y ni por prefijo matchean. Su `fuente` decía
    *«SIN VERIFICAR contra la hoja del Manual»* — la advertencia estaba
    escrita y no la seguía nada.

    Es la tercera vez que este set tiene un defecto de emparejamiento
    silencioso: el rol que peleaba con el escalafón, el trozo
    `RAZONES PARTICULARES` que matcheaba tres licencias, y esto. Las tres
    se cazan contando, no leyendo, así que van como guarda.
    """
    titles = [
        attrs["title"]
        for attrs in graph.nodes.values()
        if attrs.get("kind") == "sheet" and attrs.get("title")
    ]
    imposibles = [
        case.licencia
        for case in load_handwritten(HANDWRITTEN_CASES)
        if case.licencia and not any(same_licence(title, case.licencia) for title in titles)
    ]
    assert not imposibles, (
        f"{len(imposibles)} expectativas que ninguna hoja puede producir: {imposibles} — "
        "el caso no puede pasar nunca y se cuenta como falla del sistema"
    )


def test_every_declared_gold_sheet_exists_and_is_the_licence_it_names(graph):
    """Que `hoja` sea un nodo de verdad y el que su `licencia` dice.

    Son los dos modos de derivar que este campo tiene: apuntar a un nodo
    que el grafo ya no trae —el defecto que §M33 le encontró al set
    derivado, el archivo viejo respecto del código— y apuntar a una hoja
    de **otra** licencia, que haría que «Context Recall» midiera las
    columnas de la hoja equivocada sin que nada avise.

    `[m]` **34 de los 44 casos que esperan respuesta la declaran.** Los
    otros 10 no se pueden determinar y no se inventan: 8 porque varias
    hojas del mismo escalafón llevan ese título (§M54) y 2 porque el caso
    no declara escalafón, así que la pregunta tampoco la determina.
    """
    casos = load_handwritten(HANDWRITTEN_CASES)
    declaran = [c for c in casos if c.hoja]
    assert len(declaran) >= 30, (
        f"solo {len(declaran)} casos declaran su hoja patrón: sin eso «Context Recall» "
        "sobre este set mide contra una hoja elegida por azar"
    )
    for case in declaran:
        attrs = graph.nodes.get(case.hoja)
        assert attrs, f"«{case.pregunta[:40]}» declara {case.hoja}, que el grafo no tiene"
        assert attrs.get("kind") == "sheet", f"{case.hoja} no es una hoja"
        assert same_licence(attrs.get("title") or "", case.licencia or ""), (
            f"«{case.pregunta[:40]}» espera «{case.licencia}» y su hoja se titula "
            f"«{attrs.get('title')}»: los dos campos derivaron"
        )


def test_every_sheet_of_the_manual_declares_a_readable_situacion(graph):
    """Que la columna que separa las filas que comparten título se pueda
    leer en **todas** las hojas.

    `[m]` **35 valores crudos, 8 conjuntos canónicos, ninguna hoja sin
    mapear.** Es la condición para lo que viene —filtrar por situación de
    revista como `serves` filtra por escalafón, y pedirla cuando decide—
    y si el escaneo trae una forma nueva que las raíces no reconocen, esto
    se pone rojo antes de que un filtro deje una hoja afuera en silencio.
    """
    from rag.ingestion.record import SITUACIONES

    hojas = {
        name: attrs for name, attrs in graph.nodes.items() if attrs.get("kind") == "sheet"
    }
    ciegas = [name for name, attrs in hojas.items() if not attrs.get("situaciones")]
    assert not ciegas, f"{len(ciegas)} hojas sin situación de revista legible: {ciegas[:3]}"
    fuera = {
        valor
        for attrs in hojas.values()
        for valor in attrs["situaciones"]
        if valor not in SITUACIONES
    }
    assert not fuera, f"valores que no están en el vocabulario cerrado: {sorted(fuera)}"


def test_a_hand_declared_grounding_does_not_enter_the_derived_set(graph):
    """`[!]` **Es la definición del set y por eso va con la guarda de
    arriba.** Éste mide lo que el grafo sabe **por los documentos** —«so
    the sample is not four by hand»—, y `kg.build.SUPERSEDED` es
    literalmente a mano: afirma que la hoja docente de maternidad se rige
    por la `Ley 2622` porque su `Art. 8°` derogó la `Ley 1492`. Contarla
    sería medir el sistema contra una etiqueta que él mismo trae puesta.

    Y tiene su número: incluirla lleva el control de **100 a 103**, así
    que `test_the_committed_set_is_what_the_graph_yields_today` se
    pondría rojo y la comparación de §M32 dejaría de tener el mismo
    denominador.

    Los dos lados se afirman: que la declarada no entre, y que las 48 del
    Manual **sí** — un filtro que se lleve todo pasaría la primera mitad.
    """
    from evaluation.cases import both_escalafones, build
    from kg.build import BY_DECLARATION, SUPERSEDED

    declaradas = [e for e in graph.edges if e.source == BY_DECLARATION]
    assert len(declaradas) == len(SUPERSEDED), "sin aristas declaradas esto no afirma nada"
    del_manual = [
        e for e in graph.edges if e.kind == "grounded_in" and e.source != BY_DECLARATION
    ]
    assert len(del_manual) == 48, f"las del Manual son 48 y hay {len(del_manual)}"

    casos = build(graph, both_escalafones(graph))
    hojas = {c.expects["sheet"] for c in casos}
    for e in declaradas:
        assert e.start not in hojas, f"{e.start} entró al set por una arista declarada"
    assert {e.start for e in del_manual} <= hojas | {
        e.start for e in del_manual if not (graph.nodes[e.start].get("title") or "").strip()
    }, "el filtro se llevó alguna de las 48 del Manual"
