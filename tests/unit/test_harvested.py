"""Que el articulado cosechado se parta donde dice partirse.

Lo que este parser produce son **nodos del grafo y citas**, y los dos
modos de falla son silenciosos: un artículo que se parte mal entra al
índice con el texto de otro, y una página mal estampada da un `link` que
abre un PDF que existe, en una página que no tiene lo que la cita dice.
Ninguno de los dos levanta una excepción.

Por eso cada test de acá nombra el defecto que vio, y los que están
medidos sobre la `Ley 2622` dicen el número.
"""

import json
from pathlib import Path

import pytest

from rag.ingestion.harvested import (
    ARTICLE_RE,
    ARTICULATED,
    flattened,
    page_at,
    parse_harvested,
    provisions_of,
    stitched,
)

#: El corpus cosechado, si ya se parseó. Los tests que lo piden se saltan
#: cuando no está en vez de fallar: no todos los clones traen `data/`.
COSECHADAS = Path("data/processed/cosechadas.json")


def harvested() -> list[dict]:
    if not COSECHADAS.exists():
        pytest.skip(f"{COSECHADAS} no está — correr `make parse-corpus`")
    return json.loads(COSECHADAS.read_text(encoding="utf-8"))


def page(number: int, text: str, **extra) -> dict:
    """Un registro cosechado a mano, con la forma que `cli` deja en disco."""
    return {
        "source": {
            "norm": "Ley 9999",
            "document": "x.pdf",
            "url": "https://x.gov.ar/x.pdf",
            "harvested_on": "2026-11-15",
        },
        "pdf_page": number,
        "norm": "Ley 9999",
        "norm_declared": True,
        "text": text,
        "topic": "MATERNIDAD",
        "escalafon": None,
        "article": None,
        "inciso": None,
        "nature": "norma",
        "regulation_status": "unpaired",
        **extra,
    }


def read(records: list[dict]) -> list[tuple]:
    """Lo que `provisions_of` saca, en la forma que los tests comparan."""
    return [(r.article, r.inciso, r.text) for r in provisions_of(records)]


# ----- partir en artículos ---------------------------------------------


def test_an_article_becomes_one_provision():
    assert read([page(1, "Artículo 1° Lo primero. Artículo 2° Lo segundo.")]) == [
        (1, None, "Lo primero."),
        (2, None, "Lo segundo."),
    ]


def test_text_with_no_article_gives_nothing_and_that_is_a_result():
    """La mayoría de lo cosechado son páginas de tabla o de índice. Que
    devuelva `[]` y no una excepción es lo que deja prender el parser
    sobre las 81 normas sin que 69 de ellas rompan la corrida."""
    assert provisions_of([page(1, "CUADRO DE LICENCIAS Dias Haberes Antiguedad")]) == []
    assert provisions_of([]) == []


@pytest.mark.parametrize(
    "spelling",
    ["Artículo 8°", "Articulo 8º", "ARTÍCULO 8%", "Artículo 8*", "Artículo 8.", "artículo 8"],
)
def test_every_spelling_the_scan_returns_opens_an_article(spelling):
    """El grado vuelve del escaneo como `°`, `º`, `%`, `*` o nada, y la
    tilde se pierde. Fijar una sola forma pierde artículos en silencio:
    es el mismo error que el Régimen ya pagó."""
    assert read([page(1, f"{spelling} Derógase la Ley 1492.")]) == [
        (8, None, "Derógase la Ley 1492.")
    ]


def test_the_word_inside_a_sentence_does_not_open_an_article():
    """`\\b` adelante y por qué: «subartículo» y «el artículo 5 de la ley»
    aparecen en el cuerpo de los decretos reglamentarios, y cortar ahí
    parte un artículo en dos provisiones con la mitad del texto cada una."""
    assert read([page(1, "Artículo 1° Lo que el subartículo 3 dispone sigue igual.")]) == [
        (1, None, "Lo que el subartículo 3 dispone sigue igual.")
    ]


def test_a_repeated_article_keeps_the_first():
    """`[!]` Medido en el `Decreto 2907/83`: su `Artículo 1°` aparece dos
    veces —una como artículo propio y otra como reglamentación del
    artículo 1 de la ley— y quedarse con el último deja la provisión con
    el texto equivocado sin que nada avise."""
    assert read([page(1, "Artículo 1° El propio. Artículo 1° La reglamentación.")]) == [
        (1, None, "El propio.")
    ]


def test_an_article_with_an_empty_body_becomes_no_provision():
    """Un nodo con texto vacío es un nodo en el que se puede aterrizar sin
    nada que decir. Pasa de dos formas: dos marcas de artículo pegadas
    —el escaneo repite el encabezado— y un artículo cuyo cuerpo entero
    era el pie del Diario de Sesiones."""
    assert read([page(1, "Artículo 1° Artículo 2° El único con texto.")]) == [
        (2, None, "El único con texto.")
    ]
    assert provisions_of([page(1, "Artículo 9° Editado en Dirección de Diario de Sesiones")]) == []


# ----- incisos ---------------------------------------------------------


def test_the_head_before_the_first_inciso_travels_with_it():
    """Sin el encabezado, el inciso a) es «Disponer de dos descansos» sin
    decir de qué ni quién: son los incisos del `Artículo 6°` de la Ley
    2622 y lo que los vuelve legibles es «Toda madre de lactante tendrá
    derecho a optar por»."""
    assert read([page(1, "Artículo 6° Podrá optar por: a) Lo uno. b) Lo otro.")]) == [
        (6, "a", "Podrá optar por: a) Lo uno."),
        (6, "b", "b) Lo otro."),
    ]


def test_a_single_letter_in_the_body_is_not_an_inciso():
    """Pide **dos** marcas. Una sola es una letra del texto —«el inciso
    d) del Régimen»— y partir ahí deja el artículo sin su primera mitad."""
    assert read([page(1, "Artículo 4° Conforme al inciso d) del Régimen.")]) == [
        (4, None, "Conforme al inciso d) del Régimen.")
    ]


def test_a_numeric_enumeration_is_not_an_inciso():
    """«dos (2) descansos de media (1/2) hora» está en el `Artículo 6°` de
    la Ley 2622, y cortar en `2)` lo parte en dos provisiones."""
    assert read([page(1, "Artículo 6° Dos (2) descansos de media (1/2) hora cada uno.")]) == [
        (6, None, "Dos (2) descansos de media (1/2) hora cada uno.")
    ]


def test_the_double_letter_is_an_inciso_of_its_own():
    """`ll)` da `ll` y no `l`, y convive con un `l)` propio.

    `[!]` **Y no es el orden de la alternativa el que lo logra, aunque
    esto lo decía.** Una mutación que la invierte a `([a-z]|ll)` no mata
    ningún test: `[a-z]` casa la primera `l`, el `\\)` no encuentra su
    paréntesis y el motor retrocede a `ll`. Lo que desambigua es el
    paréntesis. El test se queda porque la propiedad —`ll` entero— es la
    que importa; la razón escrita era falsa.
    """
    assert read([page(1, "Artículo 3° Casos: k) Uno. ll) Otro. l) Tres.")]) == [
        (3, "k", "Casos: k) Uno."),
        (3, "ll", "ll) Otro."),
        (3, "l", "l) Tres."),
    ]


# ----- la página, que es la cita ---------------------------------------


def test_pages_are_stitched_in_order_and_not_in_file_order():
    whole, _ = stitched([page(2, "Segunda."), page(1, "Primera.")])
    assert whole == "Primera. Segunda."
    assert flattened([page(2, "Segunda."), page(1, "Primera.")]) == whole


def test_an_article_is_stamped_with_the_page_it_opens_on():
    """`[!]` **El defecto que esto caza se cometió.** Estampar a todos la
    página del primer registro mandaba el `Artículo 8°` de la Ley 2622 —la
    derogación de la Ley 1492, que es el hallazgo— a `#page=1`, y está en
    la 2. Un `link` a la página equivocada es una cita falsa que nada
    chequea, porque el PDF existe y la página también."""
    out = provisions_of([page(1, "Artículo 1° Lo primero."), page(2, "Artículo 8° Derógase.")])
    assert [(r.article, r.pdf_page, r.link) for r in out] == [
        (1, 1, "https://x.gov.ar/x.pdf#page=1"),
        (8, 2, "https://x.gov.ar/x.pdf#page=2"),
    ]


def test_an_article_that_crosses_pages_is_cited_where_it_opens():
    """Donde el lector lo va a encontrar al abrir el link, y además es lo
    único verificable: la mitad de abajo no tiene marca propia."""
    out = provisions_of([page(1, "Artículo 6° Empieza acá"), page(2, "y termina en la otra.")])
    assert [(r.article, r.pdf_page, r.text) for r in out] == [
        (6, 1, "Empieza acá y termina en la otra.")
    ]


def test_the_offsets_point_into_the_text_they_claim():
    """Que `stitched` devuelva marcas no es que las marcas sean las
    posiciones correctas: una lista de ceros pasaría los tests de arriba
    para una norma de una página. Esto afirma el corte."""
    whole, marks = stitched([page(1, "Primera."), page(2, "Segunda."), page(3, "Tercera.")])
    for start, record in marks:
        assert whole[start:].startswith(" ".join(record["text"].split()))
    assert [page_at(start, marks)["pdf_page"] for start, _ in marks] == [1, 2, 3]
    assert page_at(len(whole) - 1, marks)["pdf_page"] == 3


def test_a_page_the_scan_left_empty_takes_no_mark():
    """Si tomara marca, el artículo siguiente se citaría con la página en
    blanco y el link abriría una hoja vacía."""
    whole, marks = stitched([page(1, "Primera."), page(2, "   "), page(3, "Tercera.")])
    assert whole == "Primera. Tercera."
    assert [record["pdf_page"] for _, record in marks] == [1, 3]


def test_the_footer_of_the_session_diary_is_not_part_of_an_article():
    """Queda pegado al último artículo de cada página, y si entra al texto
    la cita del `Artículo 10°` sale con un mail adentro."""
    out = provisions_of(
        [page(1, "Artículo 10° Comuníquese al Poder Ejecutivo. "
                 "Editado en Dirección de Diario de Sesiones diario@legislaturaneuquen.gov.ar")]
    )
    assert [r.text for r in out] == ["Comuníquese al Poder Ejecutivo."]


# ----- el modelo deriva la cita ----------------------------------------


def test_the_citation_and_the_link_come_from_the_model():
    """No se arman acá: `Record.citation` es la única definición y ya se
    desincronizó una vez cuando hubo cuatro copias.

    Y la página impresa entra sola cuando la fuente la sabe —acá el
    `printed_page_offset` por omisión es 0, así que la 2 del PDF es la 2
    impresa—. Sobre el corpus real la `Ley 2622` no declara ninguna y la
    cita sale sin página, que es lo que afirma
    `test_the_pilot_norm_parses_to_what_was_measured`. Las dos formas
    salen del modelo y ninguna de las dos se escribe acá.
    """
    out = provisions_of([page(2, "Artículo 6° Podrá optar por: a) Lo uno. b) Lo otro.")])
    assert [r.citation for r in out] == [
        "Ley 9999 · Art. 6° inciso a), pág. 2",
        "Ley 9999 · Art. 6° inciso b), pág. 2",
    ]
    assert all(r.link.endswith("#page=2") for r in out)


def test_the_topic_and_the_escalafon_travel_from_the_harvested_page():
    """El recuperador filtra por escalafón y la evaluación muestrea por
    topic: una provisión que los pierde queda fuera de los dos."""
    out = provisions_of([page(1, "Artículo 1° Algo.", topic="MATERNIDAD", escalafon="Docente")])
    assert [(r.topic, r.escalafon) for r in out] == [("MATERNIDAD", "Docente")]


# ----- la lista declarada ----------------------------------------------


def test_only_the_declared_norms_are_parsed():
    """La lista no dice qué *se puede* parsear —el parser corre sobre
    cualquier texto— sino qué se promueve a nodo. Es la regla 4: lo que
    entra, entra con su corrida."""
    out = parse_harvested([
        page(1, "Artículo 1° De una norma que nadie declaró.", norm="Ley 9999"),
        page(1, "Artículo 1° De la que sí.", norm="Ley 2622"),
    ])
    assert [(r.norm, r.text) for r in out] == [("Ley 2622", "De la que sí.")]


def test_every_declared_norm_says_why_it_is_there():
    for norm, why in ARTICULATED.items():
        assert why and len(why) > 20, f"{norm} entró sin razón escrita"


def test_a_declared_norm_that_the_harvest_does_not_hold_is_not_an_error():
    """`parse_harvested` sobre un corpus sin esa norma devuelve `[]`. Si
    rompiera, declarar una norma antes de cosecharla dejaría el build
    rojo en vez de simplemente sin esos nodos."""
    assert parse_harvested([page(1, "Artículo 1° Otra cosa.", norm="Ley 1")]) == []


# ----- sobre el corpus real --------------------------------------------


def test_the_declared_norms_are_in_the_harvest():
    """Una norma declarada que el corpus no tiene es una lista de deseos,
    y este test la convierte en un rojo en vez de en cero nodos."""
    norms = {r.get("norm") for r in harvested()}
    assert set(ARTICULATED) <= norms, f"declaradas y no cosechadas: {set(ARTICULATED) - norms}"


def test_the_pilot_norm_parses_to_what_was_measured():
    """§M71: 12 provisiones de la Ley 2622 —artículos 1° a 10°, con los
    incisos a/b/c del 6°—, y el `Artículo 8°` en la página 2."""
    out = [r for r in parse_harvested(harvested()) if r.norm == "Ley 2622"]
    assert len(out) == 12
    assert [r.article for r in out] == [1, 2, 3, 4, 5, 6, 6, 6, 7, 8, 9, 10]
    assert [r.inciso for r in out if r.article == 6] == ["a", "b", "c"]
    ocho = [r for r in out if r.article == 8][0]
    assert ocho.text == "Derógase la Ley 1492."
    assert ocho.pdf_page == 2
    assert ocho.citation == "Ley 2622 · Art. 8°"
    assert ocho.link.endswith("#page=2")


def test_the_article_that_grants_the_days_says_a_hundred_and_twenty():
    """`[v]` **El hallazgo del proyecto, fijado por un test.** La hoja
    docente del Manual tabula «Noventa (90) días» fundada en la `Ley 1492`
    de 1983; el `Artículo 2°` de la que la derogó concede **ciento veinte
    (120)**. Si alguna vez el parser deja de traer este texto, lo que se
    cae es la conclusión y no sólo un nodo."""
    out = {r.article: r.text for r in parse_harvested(harvested()) if r.norm == "Ley 2622"}
    assert "ciento veinte (120) días" in out[2]
    assert "Derógase la Ley 1492" in out[8]


def test_no_provision_carries_the_footer_or_an_empty_text():
    for r in parse_harvested(harvested()):
        assert r.text.strip(), f"{r.citation} quedó sin texto"
        assert "Diario de Sesiones" not in r.text, f"{r.citation} trae el pie"
        assert "@" not in r.text, f"{r.citation} trae un mail"


def test_the_detector_sees_the_articles_the_corpus_really_has():
    """La señal de instrumento roto (regla 6): si `ARTICLE_RE` dejara de
    reconocer nada, los tests de `[]` de arriba pasarían todos y éste es
    el único que lo vería."""
    ley = [r for r in harvested() if r.get("norm") == "Ley 2622"]
    assert ley, "sin páginas de la Ley 2622 no hay nada que reconocer"
    assert len(ARTICLE_RE.findall(flattened(ley))) == 10
