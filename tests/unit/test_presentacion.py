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
    dicho = _unico(mazo, r"<b>(\d+) de (\d+) · (\d+)%</b>")
    assert (int(dicho.group(1)), int(dicho.group(2))) == (corrida.right, corrida.cases)
    assert int(dicho.group(3)) == round(corrida.solved * 100)
    emite = _unico(mazo, r"Emite (\d+) con (\d+)% de\s+precisión")
    assert int(emite.group(1)) == corrida.emitted
    assert int(emite.group(2)) == round(corrida.precision * 100)


def test_the_breakdown_of_the_failures_adds_up(mazo, corrida):
    """Que callan 15 y afirman mal 4, y que los dos salen de la corrida.

    Es la cifra con la que se defiende el diseño —callar es preferible a
    afirmar sin respaldo—, así que no puede ser la única a ojo.
    """
    dicho = _unico(mazo, r"de los (\d+) fallos (\d+) callan y (\d+) afirman mal")
    fallos, callan, mal = (int(g) for g in dicho.groups())
    assert fallos == corrida.cases - corrida.right
    assert mal == corrida.wrong
    assert callan == fallos - mal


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
    dicho = _unico(mazo, r"<b>(\d+) de (\d+)</b>\s+y los 5 son callar o preguntar")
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


def test_the_corpus_size_is_the_same_on_both_slides(mazo):
    """La lámina 2 dice el tamaño del corpus en prosa y el diagrama en su caja.

    Son dos lugares, así que son dos que se pueden desincronizar. El del
    diagrama ya está atado al informe por la comparación del SVG, de modo
    que alcanza con exigir que el de la prosa diga lo mismo.
    """
    prosa = _unico(mazo, r"<li>(\d+) documentos, de \d{4} a \d{4}</li>")
    figura = _unico(mazo, r">(\d+) PDF a [\d.]+ pasajes citables<")
    assert prosa.group(1) == figura.group(1), (
        f"la lámina 2 dice {prosa.group(1)} y el diagrama {figura.group(1)}"
    )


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
        r"de <i>(\d+)</i>\s+equivocados detiene <i>(\d+)</i> y cuesta <i>(\d+)</i>",
    )
    esperado = [letras[g] for g in (alla.group(1), alla.group(2), cuesta.group(1))]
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

    `[!]` **Y el bloque `<style>` queda fuera de la comparación, por un
    bug que esta guarda ayudó a encontrar.** Un `<style>` dentro de un
    SVG inline **no está encapsulado**: son reglas del documento. El mazo
    lleva cuatro figuras y la del Verificador define `.m` con
    `text-anchor:middle` donde la Figura 1 lo define `start`, así que le
    pisaba el anclaje y su texto se salía de las cajas. La corrección es
    calificar cada regla con el `id` de su figura, y eso hace que los dos
    bloques difieran legítimamente. Lo que tiene que seguir siendo igual
    es el dibujo: las cajas, las flechas y las etiquetas.
    """
    def cuerpo(path: Path) -> str:
        pagina = path.read_text(encoding="utf-8")
        hallado = re.search(r'<svg[^>]*viewBox="0 0 620 557".*?>(.*?)</svg>', pagina, re.S)
        assert hallado, f"no está la Figura 1 en {path}"
        return re.sub(r"<style>.*?</style>", "", hallado.group(1), flags=re.S)

    assert cuerpo(MAZO) == cuerpo(INFORME), (
        "la Figura 1 del mazo dejó de ser la del informe: volver a correr la "
        "sustitución o explicar la diferencia acá"
    )


# --------------------------------------------------------------------
# Las notas del orador
# --------------------------------------------------------------------
#
# El guion repite once cifras del mazo, y es el peor lugar donde puede
# quedar una vieja: una lámina equivocada se ve, una cifra equivocada
# dicha en voz alta no. Se mira igual que el mazo, contra la corrida lo
# que sale de ella y contra el mazo lo demás.

NOTAS = Path("docs/presentacion-notas.html")


@pytest.fixture(scope="module")
def notas() -> str:
    return _plano(NOTAS)


def test_the_notes_quote_the_committed_run(notas, corrida):
    """El titular, el reparto y el apartado, como los va a decir."""
    dicho = _unico(notas, r"titular: (\d+) de (\d+), intervalo de \d+ a \d+ "
                          r"y precisión (\d+)%")
    resuelve, casos, precision = (int(g) for g in dicho.groups())
    assert (resuelve, casos) == (corrida.right, corrida.cases)
    assert precision == round(corrida.precision * 100)

    reparto = _unico(notas, r"De los (\d+) que falla, (\d+) callan y solo (\d+) afirman mal")
    fallos, callan, mal = (int(g) for g in reparto.groups())
    assert fallos == corrida.cases - corrida.right
    assert mal == corrida.wrong
    assert callan == fallos - mal

    apartado = _unico(notas, r"dan (\d+) de (\d+)\. Es un defecto")
    filas = _filas(APARTADAS)
    assert (int(apartado.group(1)), int(apartado.group(2))) == (
        sum(1 for f in filas if f["veredicto"] == "pasa"), len(filas))


def test_the_notes_agree_with_the_deck(notas, mazo):
    """Lo que el guion dice del corpus y del Verificador, contra la lámina.

    No se recalcula acá: el mazo ya está diffeado contra la corrida y
    contra el informe más arriba, así que atar el guion al mazo lo deja
    atado a las dos cosas. Lo que esto caza es el caso real, que es
    corregir una lámina y olvidarse del guion.

    `[!]` **Se comparan frases y no cifras sueltas, y eso lo enseñó un
    mutante que sobrevivió.** La primera versión preguntaba `"30" in mazo`,
    y en un documento con cuarenta números eso es verdadero casi siempre:
    al mutar el guion a 31 el test siguió pasando porque el mazo tiene un
    31 en otra tabla. Un `in` sobre un número suelto no es una guarda, es
    una búsqueda que no puede fallar.
    """
    corpus = _unico(notas, r"los (\d+) PDF se vuelven ([\d.]+) pasajes citables, de los "
                           r"que el índice sirve ([\d.]+) y un grafo de (\d+) nodos")
    pdfs, pasajes, servidos, nodos = corpus.groups()
    assert f"{pdfs} PDF a {pasajes} pasajes citables" in mazo
    assert f"{pasajes} en disco, {servidos} servidos sin duplicados" in mazo
    assert f"{nodos} nodos" in mazo

    verificador = _unico(notas, r"de (\d+) formularios\s+equivocados, (\d+) no llegan al directivo")
    en_lamina = _unico(mazo, r"de <i>(\d+)</i>\s+equivocados detiene <i>(\d+)</i>")
    assert verificador.groups() == en_lamina.groups()

    sesgo = _unico(notas, r"El acierto va de (\d+)% a (\d+)% según cuánto copie")
    en_lamina = _unico(mazo, r"[Ee]l acierto va de (\d+)% cuando no comparten ninguna palabra "
                             r"a (\d+)% cuando copia más de la mitad")
    assert sesgo.groups() == en_lamina.groups()


def test_the_deck_quotes_todays_test_count(mazo, request):
    """La cifra de tests del mazo, contra la corrida que la contiene.

    `[!]` **Existe porque esa cifra derivó.** El mazo decía 1.270 cuando
    la suite ya tenía 1.341: nada la contradecía, así que se reescribía
    sola cada vez que alguien la miraba. Es la misma forma que el 49 de
    las hojas alcanzables, que todavía no la tiene.

    Se saltea en una corrida parcial, donde el total no es el total. La
    guarda vale en `make run-tests`, que es donde la cifra importa.
    """
    reunidos = request.session.testscollected
    if reunidos < 1_000:
        pytest.skip(f"corrida parcial de {reunidos}: no es comparable con el total")
    dicho = _unico(mazo, r"([\d.]+) tests")
    assert int(dicho.group(1).replace(".", "")) == reunidos, (
        f"el mazo dice {dicho.group(1)} tests y la suite reúne {reunidos}"
    )
