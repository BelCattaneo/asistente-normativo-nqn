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
from kg.build import load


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
    §M31 y §M32."""
    from pathlib import Path

    runs = sorted(Path("data/evaluation/runs").glob("*.jsonl"))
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
