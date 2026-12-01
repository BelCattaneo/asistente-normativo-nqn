"""Que el Manual se vuelva hojas, y que cada hoja sepa de dónde salió.

**El documento que es la respuesta era el único sin archivo de tests
propio.** El Régimen, el Estatuto y el EPCAPP tienen cada uno el suyo; lo
del Manual vivía dentro de `test_cli.py` desde cuando su armado vivía en
el argparse. Al salir a `rag/ingestion/manual.py` quedó la asimetría, y
medida: `as_findable`, `_fields` y `_key` tenían **cero menciones** en
toda la carpeta de tests.

Lo que `_licences` decide —qué fila entra, cuál se frena, qué celda la
contesta una persona— sigue en `test_cli.py` y no se mueve: moverlo sería
un diff grande la noche antes sin nada que lo pida.
"""

from datetime import date

import pytest
from pydantic import ValidationError

from rag.ingestion.manual import _fields, _key, as_findable
from rag.ingestion.record import LICENCE_FIELDS, Licence, Source

MANUAL = Source(
    norm="Manual de Procedimientos",
    document="Manual_de_procedimientos.pdf",
    url="https://example.org/Manual.pdf",
    harvested_on=date(2026, 11, 15),
    volume="tomo I",
    printed_page_offset=0,
    page_count=72,
)


def hoja(**extra) -> Licence:
    base = dict(
        source=MANUAL, pdf_page=64, row=0, title="LICENCIA POR MATERNIDAD",
        code="244d1", paid="sueldo", days="90", regulation="Ley 1492 Dto. 2907/83",
        supported_by="", citation="pág. 64", escalafon="Docente",
    )
    return Licence(**{**base, **extra})


# ----- la fila del template como campos --------------------------------


def test_each_column_of_the_row_becomes_its_field():
    """El orden lo fija `LICENCE_FIELDS` y no este módulo: son las doce
    columnas que una licencia siempre contesta, derivadas de los
    encabezados para que las dos no puedan separarse."""
    row = tuple(f"v{i}" for i in range(len(LICENCE_FIELDS)))
    assert _fields(row) == {name: f"v{i}" for i, name in enumerate(LICENCE_FIELDS)}


def test_an_empty_cell_is_none_and_not_an_empty_string():
    """`None` dice «la hoja no lo contesta» y `''` dice «lo contesta con
    nada». La ficha distingue las dos: una columna vacía se reporta como
    sin contestar y una cadena vacía se mostraría como respuesta."""
    row = ("  ", "\t", *["x"] * (len(LICENCE_FIELDS) - 2))
    got = _fields(row)
    assert got[LICENCE_FIELDS[0]] is None
    assert got[LICENCE_FIELDS[1]] is None


def test_a_short_row_gives_the_fields_it_has_and_not_a_crash():
    """El OCR del 95 corta filas, y una fila corta es una hoja con menos
    columnas — no un error que frene el parseo de las otras 85."""
    got = _fields(("solo", "dos"))
    assert set(got) == set(LICENCE_FIELDS[:2])


def test_surrounding_whitespace_never_reaches_a_field():
    assert _fields(("  LICENCIA  ",))[LICENCE_FIELDS[0]] == "LICENCIA"


# ----- cómo se nombra una página a mano --------------------------------


def test_a_page_is_named_without_its_extension():
    """Es la clave que una persona escribe en el archivo de correcciones
    de celda: con `.pdf` adentro nadie la tipea igual dos veces."""
    assert _key(MANUAL, 64) == "Manual_de_procedimientos:64"
    assert ".pdf" not in _key(MANUAL, 64)


# ----- las hojas como capa buscable ------------------------------------


def test_the_findable_text_is_the_title_and_nothing_else():
    """`[!]` **Y es lo que se midió** (§M40): agregarle el tema o la norma
    sería ensanchar la consulta sin un número que lo sostenga."""
    got = as_findable([hoja()])
    assert [f.text for f in got] == ["LICENCIA POR MATERNIDAD"]


def test_each_findable_carries_the_node_of_its_sheet():
    """Es lo que vuelve útil la ruta por título: `closest` devuelve nodos
    para que la clausura arranque, no títulos para comparar cadenas. Sin
    el nodo, encontrar el título no sirve de nada."""
    got = as_findable([hoja(pdf_page=64, row=0), hoja(pdf_page=64, row=1)])
    assert [f.node for f in got] == [
        "sheet:Manual_de_procedimientos:64:0",
        "sheet:Manual_de_procedimientos:64:1",
    ]


def test_two_sheets_of_one_page_do_not_share_a_node():
    """Cuatro páginas tabulan la misma licencia dos veces, una por
    situación de revista. Sin la fila en el nombre serían un nodo y una
    de las dos desaparecería del grafo en silencio."""
    got = as_findable([hoja(row=0), hoja(row=1)])
    assert len({f.node for f in got}) == 2


def test_the_escalafon_travels_so_the_route_can_be_filtered():
    """Las dos hojas de una misma licencia difieren en días y antigüedad
    según el escalafón, y `closest` filtra por eso: una capa que lo
    pierde contesta a un portero desde la hoja docente."""
    got = as_findable([hoja(escalafon="Docente"), hoja(row=1, escalafon="General")])
    assert [f.escalafon for f in got] == ["Docente", "General"]


def test_the_link_of_a_findable_opens_the_page_of_its_sheet():
    """La capa es buscable **y** citable: un título que se encuentra y no
    se puede abrir no deja verificar nada."""
    assert as_findable([hoja(pdf_page=64)])[0].link.endswith("#page=64")


def test_no_sheets_is_an_empty_layer_and_not_an_error():
    """`by_title` ya sabe seguir sin el índice; que acá levante sería
    romper el parseo entero por una capa de respaldo."""
    assert as_findable([]) == []


@pytest.mark.parametrize("titulo", ["", "   ", "\t\n"])
def test_a_sheet_with_no_readable_title_never_becomes_a_licence(titulo):
    """`[!]` **La guarda está en el modelo y faltaba la mitad.** `min_length`
    rechazaba la cadena vacía y dejaba pasar los espacios —`min_length`
    los cuenta—, que es el mismo defecto que `Record.text` ya había
    arreglado en el campo hermano con `_text_is_not_blank`.

    Importa acá porque `as_findable` no filtra: una hoja con el título en
    blanco sería una fila de la capa buscable cuyo texto no se puede
    buscar, y un nodo del grafo sin nombre. Que levante en el modelo es
    lo que hace que nunca llegue.
    """
    with pytest.raises(ValidationError):
        hoja(title=titulo)
