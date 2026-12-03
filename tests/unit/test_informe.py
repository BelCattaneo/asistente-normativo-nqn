"""Que el entregable cite el sistema que se entrega.

`[!]` **El informe describía la otra configuración y nada lo decía.** El
interruptor de facetas quedó prendido en el producto y las cifras del
informe siguieron siendo las del brazo apagado: el resumen decía 65% y
precisión 86%, la sección de resultados 39 de 60 con 28 emitidas, y la
de costo 131 llamadas con 59 de caché. Todas correctas para `FACETS=0` y
ninguna para lo que se entrega.

Es el mismo modo de falla que §M18 pagó y que `test_mapa` y `test_citas`
ya cuidan para otros documentos: **prosa que afirma un número y ninguna
guarda que la contradiga**. La corrida comiteada es la fuente, y acá se
diffea contra ella.

Se fijan las cifras que salen **derechas** de la corrida. La latencia no:
depende de la máquina, no se persiste en la fila, y el propio informe la
reporta como orden de magnitud con su `PENDIENTE` al lado.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from evaluation.objectives import read, scored
from evaluation.real_cases import BASE_RUN, RUN

INFORME = Path("docs/informe.html")


@pytest.fixture(scope="module")
def pagina() -> str:
    return INFORME.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def corrida():
    if not RUN.exists():
        pytest.skip("no hay corrida — correr `make check-handwritten`")
    return scored(read(RUN))


def _unico(pagina: str, patron: str) -> re.Match:
    hallados = list(re.finditer(patron, pagina))
    assert len(hallados) == 1, (
        f"el patrón {patron!r} matcheó {len(hallados)} veces: la redacción cambió "
        "y esta guarda dejó de mirar lo que cree"
    )
    return hallados[0]


def test_the_results_section_quotes_the_committed_run(pagina, corrida):
    """El titular de la sección 5, contra el archivo."""
    dicho = _unico(pagina, r"el sistema resuelve (\d+), lo que da un (\d+)%")
    assert int(dicho.group(1)) == corrida.right
    assert int(dicho.group(2)) == round(corrida.solved * 100)


def test_the_abstract_quotes_the_committed_run(pagina, corrida):
    """Y el resumen, que es lo único que mucha gente lee."""
    dicho = _unico(pagina, r"el sistema resuelve el (\d+)%, con un intervalo de")
    assert int(dicho.group(1)) == round(corrida.solved * 100)
    precision = _unico(pagina, r"una precisión del (\d+)% sobre lo que afirma")
    assert int(precision.group(1)) == round(corrida.precision * 100)


def test_the_cost_section_quotes_the_committed_run(pagina):
    """Las llamadas y las que resolvió la caché, que son deterministas.

    Los segundos no se fijan acá a propósito: dependen de la máquina y
    dos corridas del mismo código movieron la mediana un 45%.
    """
    filas = read(RUN)
    llamadas = sum(row["llamadas"] for row in filas)
    cacheadas = sum(row["cacheadas"] for row in filas)
    dicho = _unico(pagina, r"consumieron (\d+) llamadas al modelo, de las cuales (\d+)")
    assert (int(dicho.group(1)), int(dicho.group(2))) == (llamadas, cacheadas)


def test_the_declared_trade_table_quotes_both_committed_runs(pagina):
    """La Tabla 6 compara los dos brazos, y los dos están en disco.

    Es la tabla sobre la que descansa la decisión declarada en 5.1: si
    una de las dos corridas cambia y la tabla no, el informe afirma un
    canje que el repositorio ya no sostiene.
    """
    if not BASE_RUN.exists():
        pytest.skip("no hay corrida base")
    for etiqueta, corrida in (("sin", scored(read(BASE_RUN))), ("con", scored(read(RUN)))):
        fila = _unico(
            pagina,
            rf"<tr><td>{etiqueta} el índice de facetas</td>"
            r"<td>(\d+)</td><td>(\d+)</td><td>(\d+)</td><td>(\d+)</td><td>(\d+)%</td></tr>",
        )
        resuelve, emite, mal, sin_abstener, precision = (int(g) for g in fila.groups())
        assert (resuelve, emite, mal) == (corrida.right, corrida.emitted, corrida.wrong)
        assert sin_abstener == corrida.unabstained
        assert precision == round(corrida.precision * 100)


def test_the_switch_the_product_ships_with_is_named_in_the_deliverable(pagina):
    """`[!]` **Y que esté nombrado, que es de lo que esto empezó.**

    Un interruptor prendido en el producto, que cuesta una llamada al
    modelo por consulta y que la regla del proyecto no ordena, no puede
    vivir sólo en el documento interno: declarar la decisión donde el
    lector del entregable no la ve es donde pierde el valor que tiene.
    """
    assert "FACETS=0" in pagina, "el entregable no dice cómo reproducir el otro brazo"
    assert "5.1" in pagina and "índice de facetas" in pagina
    readme = Path("README.md").read_text(encoding="utf-8")
    assert "FACETS=0" in readme, "quien corre el proyecto no se entera del interruptor"


#: Las cifras de las tablas 3 y 4 y de la caché no las miraba nada, y son
#: las que más se movieron al prender el índice de facetas. Es el mismo
#: modo de falla que este archivo ya cuida arriba, un escalón más abajo.
DERIVADAS = Path("data/evaluation/runs/D-estructura+grafo.jsonl")
APARTADAS = Path("data/evaluation/runs/holdout.jsonl")

#: Sólo las que el informe escribe con letras hoy. Un valor nuevo rompe
#: el `KeyError` a propósito: que alguien lo agregue mirando la corrida.
EN_LETRAS = {51: "cincuenta y una", 52: "cincuenta y dos", 53: "cincuenta y tres",
             54: "cincuenta y cuatro", 55: "cincuenta y cinco"}


def _filas(path: Path) -> list[dict]:
    import json

    if not path.exists():
        pytest.skip(f"no hay corrida en {path}")
    crudo = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(linea) for linea in crudo if linea.strip()]


def test_the_ranking_table_quotes_the_derived_run(pagina):
    """Las diez celdas de la Tabla 3, contra el brazo que las produce."""
    import statistics

    filas = _filas(DERIVADAS)
    def media(clave: str) -> float:
        return statistics.mean(f[clave] for f in filas)

    for k in (5, 10, 20):
        fila = _unico(
            pagina,
            rf"<tr><td>{k}</td><td>0,(\d\d)</td><td>0,(\d\d)</td><td>0,(\d\d)</td></tr>",
        )
        claves = (f"recall@{k}", f"precision@{k}", f"ndcg@{k}")
        for dicho, clave in zip(fila.groups(), claves, strict=True):
            assert int(dicho) == round(media(clave) * 100), f"{clave}: el informe dice 0,{dicho}"
    mrr = _unico(pagina, r"El MRR es 0,(\d\d)\.")
    assert int(mrr.group(1)) == round(media("mrr") * 100)


def test_the_answer_table_quotes_the_committed_run(pagina):
    """Las cuatro filas de la Tabla 4, con su numerador y su denominador."""
    from evaluation.rubric import rubric

    c = rubric(_filas(RUN), right="pasa", key="veredicto")
    esperado = {
        "Context Recall": (c.coverage.resolved, c.coverage.expected),
        "Citación correcta": (c.cited.grounded, c.cited.checkable),
        "Abstención correcta": (c.abstained.unanswerable, c.abstained.abstentions),
        "Formato/contrato": (c.contract.built, c.contract.asked),
    }
    for nombre, (parte, total) in esperado.items():
        fila = _unico(pagina, rf"<tr><td>{re.escape(nombre)}</td><td>(\d+)%")
        assert int(fila.group(1)) == round(100 * parte / total), nombre
        assert _unico(pagina, rf"<td>{parte} de {total} ")


def test_the_cache_sentence_counts_the_committed_run(pagina):
    """Las 53 que entraron con la caché caliente, que es la salvedad de la latencia."""
    cuantas = sum(1 for f in _filas(RUN) if f["cacheadas"] >= 2)
    assert f"{EN_LETRAS[cuantas]} de las sesenta consultas entraron" in pagina, (
        f"son {cuantas} y el informe dice otra cosa"
    )


def test_the_held_out_set_quotes_its_single_run(pagina):
    """El conjunto apartado se mide una vez y el informe publica ese número."""
    filas = _filas(APARTADAS)
    pasan = sum(1 for f in filas if f["veredicto"] == "pasa")
    responden = [f for f in filas if f.get("espera") == "responde"]
    aciertan = sum(1 for f in responden if f["veredicto"] == "pasa")
    dicho = _unico(pagina, r"resuelve (\d+) de las (\d+), y de las ([a-zñáéíóú]+) que esperan")
    assert (int(dicho.group(1)), int(dicho.group(2))) == (pasan, len(filas))
    assert aciertan == 0, "el informe dice que no acierta ninguna"
    assert len(responden) == 14, f"son {len(responden)} y el informe dice catorce"
