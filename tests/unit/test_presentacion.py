"""Que el mazo cite el mismo sistema que el informe y que la corrida.

`docs/presentacion.html` repite quince cifras que ya viven en
`docs/informe.html`. Un segundo documento con los mismos números y sin
guarda es exactamente el modo de falla que `test_informe` documenta y que
`docs/INFORME.md` nombra: **duplicar un número crea un segundo sitio donde
queda viejo**. Y acá es peor que en el informe, porque el mazo se presenta
una vez y nadie lo relee después.

Se mira en dos direcciones, según de dónde sale cada cifra.

**Contra la corrida**, las que salen derechas del archivo: el titular, las
llamadas, las dos tablas y el conjunto apartado. Es la misma fuente que
`test_informe` usa, así que si la corrida cambia fallan los dos a la vez
y no uno solo.

**Contra el informe**, las que el informe afirma y esta guarda no
recalcula: el canje del Verificador y la Figura 1. No es una guarda más
débil, es la que corresponde — el informe ya está diffeado contra la
corrida, de modo que el mazo queda atado por transitividad, y además se
entera si alguien corrige el informe y se olvida del mazo.

La latencia no se fija, por la misma razón que allá: depende de la
máquina y no se persiste en la fila.
"""

from __future__ import annotations

import json
import re
import statistics
from pathlib import Path

import pytest

from evaluation.objectives import read, scored
from evaluation.real_cases import BASE_RUN, RUN

MAZO = Path("docs/presentacion.html")
INFORME = Path("docs/informe.html")
DERIVADAS = Path("data/evaluation/runs/D-estructura+grafo.jsonl")
APARTADAS = Path("data/evaluation/runs/holdout.jsonl")


def _plano(path: Path) -> str:
    """El documento con los espacios colapsados.

    Los dos se reflowean al editarlos, así que un patrón que fije dónde
    cae el salto de línea falla por la razón equivocada: la cifra sigue
    bien y la guarda grita. Lo que importa es la secuencia de palabras.
    """
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def mazo() -> str:
    return _plano(MAZO)


@pytest.fixture(scope="module")
def informe() -> str:
    return _plano(INFORME)


@pytest.fixture(scope="module")
def corrida():
    if not RUN.exists():
        pytest.skip("no hay corrida — correr `make check-handwritten`")
    return scored(read(RUN))


def _unico(pagina: str, patron: str) -> re.Match:
    hallados = list(re.finditer(patron, pagina))
    assert len(hallados) == 1, (
        f"el patrón {patron!r} matcheó {len(hallados)} veces: la redacción del mazo "
        "cambió y esta guarda dejó de mirar lo que cree"
    )
    return hallados[0]


def _filas(path: Path) -> list[dict]:
    if not path.exists():
        pytest.skip(f"no hay corrida en {path}")
    crudo = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(linea) for linea in crudo if linea.strip()]


# --------------------------------------------------------------------
# Contra la corrida
# --------------------------------------------------------------------

def test_the_headline_slide_quotes_the_committed_run(mazo, corrida):
    """La lámina 7, que es la que el jurado se lleva."""
    resuelve = _unico(mazo, r'<span class="n">(\d+)<small>/60</small></span>')
    assert int(resuelve.group(1)) == corrida.right
    porcentaje = _unico(mazo, r"resuelve, (\d+)%")
    assert int(porcentaje.group(1)) == round(corrida.solved * 100)
    precision = _unico(mazo, r'<span class="n">(\d+)<small>%</small></span>')
    assert int(precision.group(1)) == round(corrida.precision * 100)


def test_the_breakdown_of_the_failures_adds_up(mazo, corrida):
    """Que callan 15 y afirman mal 4, y que los dos salen de la corrida.

    Es la cifra con la que se defiende el diseño —callar es preferible a
    afirmar sin respaldo—, así que no puede ser la única a ojo.
    """
    dicho = _unico(mazo, r"de los (\d+) fallos callan,<br>y solo (\d+) afirman mal")
    fallos, mal = (int(g) for g in dicho.groups())
    assert fallos == corrida.cases - corrida.right
    assert mal == corrida.wrong
    callan = _unico(mazo, r'<span class="n">(\d+)<small> y \d+</small></span>')
    assert int(callan.group(1)) == fallos - mal


def test_the_cost_line_quotes_the_committed_run(mazo):
    """Las llamadas y las que resolvió la caché, que son deterministas."""
    filas = read(RUN)
    llamadas = sum(row["llamadas"] for row in filas)
    cacheadas = sum(row["cacheadas"] for row in filas)
    dicho = _unico(mazo, r"consumieron (\d+) llamadas al modelo, (\d+) resueltas por la caché")
    assert (int(dicho.group(1)), int(dicho.group(2))) == (llamadas, cacheadas)


def test_the_answer_table_quotes_the_committed_run(mazo):
    """Las cuatro filas de la tabla de la respuesta, con su denominador."""
    from evaluation.rubric import rubric

    c = rubric(_filas(RUN), right="pasa", key="veredicto")
    esperado = {
        "Context Recall": (c.coverage.resolved, c.coverage.expected, "columnas"),
        "Citación correcta": (c.cited.grounded, c.cited.checkable, "valores"),
        "Abstención correcta": (c.abstained.unanswerable, c.abstained.abstentions, "abstenciones"),
        "Formato / contrato": (c.contract.built, c.contract.asked, "formularios"),
    }
    for nombre, (parte, total, unidad) in esperado.items():
        fila = _unico(mazo, rf"<tr><td>{re.escape(nombre)}</td><td class=\"num\">(\d+)%")
        assert int(fila.group(1)) == round(100 * parte / total), nombre
        assert _unico(mazo, rf">{parte} de {total} {unidad}<"), nombre


def test_the_ranking_table_quotes_the_derived_run(mazo):
    """La tabla de ranking va transpuesta respecto del informe, y vale igual."""
    filas = _filas(DERIVADAS)

    def media(clave: str) -> float:
        return statistics.mean(f[clave] for f in filas)

    for etiqueta, clave in (("Recall@k", "recall"), ("Precision@k", "precision"),
                            ("nDCG@k", "ndcg")):
        fila = _unico(
            mazo,
            rf"<tr><td>{re.escape(etiqueta)}</td>"
            r"<td class=\"num\">0,(\d\d)</td><td class=\"num\">0,(\d\d)</td>"
            r"<td class=\"num\">0,(\d\d)</td></tr>",
        )
        for dicho, k in zip(fila.groups(), (5, 10, 20), strict=True):
            assert int(dicho) == round(media(f"{clave}@{k}") * 100), f"{clave}@{k}"
    mrr = _unico(mazo, r"<tr><td>MRR</td><td class=\"num\" colspan=\"3\">0,(\d\d)</td></tr>")
    assert int(mrr.group(1)) == round(media("mrr") * 100)


def test_the_held_out_slide_quotes_its_single_run(mazo):
    """El 5 de 20 de la lámina 7, y el detalle del anexo C."""
    filas = _filas(APARTADAS)
    pasan = sum(1 for f in filas if f["veredicto"] == "pasa")
    dicho = _unico(mazo, r'<span class="n">(\d+)<small>/(\d+)</small></span>\s+'
                         r'<span class="et">en el conjunto apartado')
    assert (int(dicho.group(1)), int(dicho.group(2))) == (pasan, len(filas))
    responden = [f for f in filas if f.get("espera") == "responde"]
    assert _unico(mazo, rf'<span class="n">\d+<small>/{len(responden)}</small></span>'), (
        f"el anexo C dice otra cosa que las {len(responden)} que esperan respuesta"
    )


def test_the_annex_trade_table_quotes_both_committed_runs(mazo):
    """El anexo A compara los dos brazos, y los dos están en disco."""
    if not BASE_RUN.exists():
        pytest.skip("no hay corrida base")
    for etiqueta, corrida in (("sin", scored(read(BASE_RUN))), ("con", scored(read(RUN)))):
        fila = _unico(
            mazo,
            rf"<tr><td>{etiqueta} el índice de facetas</td>"
            r'<td class="num">(\d+)</td><td class="num">(\d+)</td>'
            r'<td class="num">(\d+)</td><td class="num">(\d+)</td>'
            r'<td class="num">(\d+)%</td></tr>',
        )
        resuelve, emite, mal, sin_abstener, precision = (int(g) for g in fila.groups())
        assert (resuelve, emite, mal) == (corrida.right, corrida.emitted, corrida.wrong)
        assert sin_abstener == corrida.unabstained
        assert precision == round(corrida.precision * 100)


# --------------------------------------------------------------------
# Contra el informe
# --------------------------------------------------------------------

def test_the_verifier_trade_matches_the_report(mazo, informe):
    """El canje del Verificador, que el informe afirma y acá no se recalcula.

    El informe lo escribe en letras y el mazo en dígitos, así que se
    traducen las tres antes de comparar. Si el informe se corrige y el
    mazo no, esto falla.
    """
    letras = {"treinta y siete": 37, "treinta": 30, "siete": 7, "veinticinco": 25}
    alla = _unico(
        informe,
        r"De los (treinta y siete) formularios equivocados, (treinta) quedan "
        r"detenidos antes de llegar a destino y (siete) pasan",
    )
    cuesta = _unico(informe, r"(veinticinco) formularios correctos terminaron en")
    aca = _unico(
        mazo,
        r"De (\d+) formularios equivocados el Verificador detiene (\d+) y pasan (\d+)\. "
        r"Cuesta (\d+) formularios correctos abstenidos",
    )
    esperado = [letras[g] for g in (*alla.groups(), cuesta.group(1))]
    assert [int(g) for g in aca.groups()] == esperado


def test_the_diagram_is_the_one_the_report_ships():
    """La Figura 1 está copiada, no referenciada, y una copia se queda vieja.

    Es la misma razón por la que el informe copia los tokens de color en
    vez de enlazar la hoja de estilo: el mazo se proyecta desde cualquier
    máquina. Lo que la copia necesita y el enlace no es alguien que avise
    cuando el original se mueve, y eso es esto.

    Se compara el cuerpo del `<svg>` y no la etiqueta de apertura, porque
    el mazo le cambia el `style` a propósito: en A4 manda el ancho y en
    16:9 manda el alto. Y se lee el archivo crudo y no la fixture: acá
    un espacio de más **sí** es una diferencia.
    """
    def cuerpo(path: Path) -> str:
        pagina = path.read_text(encoding="utf-8")
        hallado = re.search(r'<svg viewBox="0 0 620 557".*?>(.*?)</svg>', pagina, re.S)
        assert hallado, f"no está la Figura 1 en {path}"
        return hallado.group(1)

    assert cuerpo(MAZO) == cuerpo(INFORME), (
        "la Figura 1 del mazo dejó de ser la del informe: volver a correr la "
        "sustitución o explicar la diferencia acá"
    )
