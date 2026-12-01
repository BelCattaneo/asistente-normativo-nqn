"""El Manual de Procedimientos: sus hojas y sus circuitos, leídos.

Es el documento que **es** la respuesta —las doce columnas de la ficha
son sus columnas— y hasta acá era el único de los cuatro cuyo armado
vivía dentro de `cli.py`, entre el `argparse` y los renderizadores de
terminal. El Régimen, el Estatuto y el EPCAPP tienen cada uno su módulo;
éste no, y era el que más decide.

Lo que decide, concretamente: qué filas de una tabla escaneada se
vuelven una licencia, qué celdas leídas a mano pisan al OCR, y qué fila
queda retenida porque no se pudo leer la columna que la identifica. Eso
no es línea de comandos: es la frontera entre lo que el escaneo del 95
dejó y lo que el resto del sistema puede tratar como verdad.

**Devuelve registros y no escribe archivos**, igual que los otros tres
parsers. Persistir es de `cli.build`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from kg.build import sheet_id
from rag.ingestion import sources
from rag.ingestion.index_tematico import page_titles
from rag.ingestion.record import LICENCE_FIELDS, Findable, Licence, Procedure, Source
from rag.ingestion.swimlanes import find_diagram, load_transcriptions
from rag.ingestion.tables import CANONICAL_HEADERS, REQUIRED, Table, merge, read_tables


@dataclass(frozen=True)
class Manual:
    """Lo que el Manual dejó leer, y lo que no.

    `held_back` no es un detalle de implementación: es la regla 10 —lo
    que no se puede leer se **reporta**— y lo que `cli` imprime para que
    una tabla ilegible no desaparezca del conteo.
    """

    licences: tuple[Licence, ...]
    procedures: tuple[Procedure, ...]
    held_back: tuple[str, ...]


# Each volume read twice, under the two page segmentation modes. Neither
# wins everywhere — 60 tables pass under the default, 49 under psm 6, and
# 72 under either — so both are kept and the better reading of each page
# is the one that survives the quality gate.
MANUAL_VOLUMES = (
    (
        sources.MANUAL_I,
        (
            Path("data/interim/Manual_de_procedimientos.reocr.pdf"),
            Path("data/interim/Manual_de_procedimientos.reocr-block.pdf"),
        ),
    ),
    (
        sources.MANUAL_II,
        (
            Path("data/interim/Manual_de_procedimientos_parte_II.reocr.pdf"),
            Path("data/interim/Manual_de_procedimientos_parte_II.reocr-block.pdf"),
        ),
    ),
)

TRANSCRIPTIONS = Path("data/transcriptions/swimlanes.json")
CELL_FIXES = Path("data/transcriptions/celdas.json")

# The fields behind the columns a licence always answers, derived from
# the headers rather than listed again, so that the two cannot drift.
MUST_ANSWER = tuple(LICENCE_FIELDS[CANONICAL_HEADERS.index(name)] for name in REQUIRED)


def _tables(readings: tuple[Path, ...]) -> tuple[dict[int, str], dict[int, Table]]:
    """Each page's title, and its table read from every OCR pass at once.

    Neither page segmentation mode wins everywhere, and they do not fail
    on the same cells: page 54 of tomo I loses the code under one and
    whether the licence pays under the other. Keeping whichever table
    passed the gate first threw away the half the other one had, so the
    readings are merged cell by cell instead — see `tables.merge` for
    why that is sound.
    """
    # Merged across the readings rather than taken from one: measured,
    # the two agree on all 88 titles, but a page the first loses is a
    # table nobody reads and the merge costs nothing.
    titles: dict[int, str] = {}
    for pdf in readings:
        for number, title in page_titles(pdf).items():
            titles.setdefault(number, title)

    read: dict[int, list[Table]] = {}
    for pdf in readings:
        for table in read_tables(pdf, sorted(titles)):
            read.setdefault(table.page, []).append(table)
    return titles, {page: merge(tables) for page, tables in read.items()}


def load_cell_fixes(path: Path = CELL_FIXES) -> dict[str, dict[str, str | None]]:
    """Cells read by eye where the scan defeated the OCR.

    Keyed `<document>:<page>:<row>`, because a page can tabulate two
    licences and they do not fail together. A handful of rows come back
    missing a cell the gate requires — the article, the code, or whether
    the licence pays — and the alternative to reading those off the page
    is leaving a correct licence out of the corpus.

    A field present with a null value is a person reporting that the
    sheet leaves that cell empty, which is an answer and not a miss:
    page 56 of tomo I really does print nothing under CON O SIN SUELDO
    for its second situación de revista.

    Checked on load rather than trusted. A field name that is not one of
    the template's columns would otherwise be dropped without a word —
    the record model ignores what it does not know — and the row would
    then be held back for a cell somebody had already read off the page.
    """
    if not path.exists():
        return {}
    fixes = json.loads(path.read_text(encoding="utf-8"))
    for key, cells in fixes.items():
        document, _, rest = str(key).partition(":")
        page, _, row = rest.partition(":")
        if not document or not page.isdigit() or not row.isdigit():
            raise ValueError(f"{path}: `{key}` is not <document>:<page>:<row>")
        if unknown := sorted(set(cells) - set(LICENCE_FIELDS)):
            raise ValueError(
                f"{path}: `{key}` names no column of the template: {', '.join(unknown)}"
            )
    return fixes


def _licences(
    source: Source,
    page: int,
    title: str,
    table: Table,
    fixes: dict[str, dict[str, str | None]],
    topic: str | None = None,
) -> tuple[list[Licence], list[str], set[str]]:
    """Every licence a page tabulates, what held a row back, and which
    hand-read cells were applied.

    One licence per row and not one per page: four pages of the Manual
    tabulate the same article twice, once per situación de revista, and
    each has its own regulation, its own day count and its own
    consequence. Taking only the first row dropped the other silently.

    A table whose rules were not all found has no trustworthy row at all
    — nobody can say which column its text belongs to — so there the
    hand-read cells are not a correction but the row itself.

    Which keys were applied comes back so that a transcription nobody's
    page ever claimed is reported instead of sitting in the file unused.
    """
    prefix = f"{_key(source, page)}:"
    by_hand = {key[len(prefix) :]: value for key, value in fixes.items() if key.startswith(prefix)}

    if table.structural:
        if not by_hand:
            return [], [f"{source.volume} p{page}: {table.structural[0]}"], set()
        rows = [(label, {}, by_hand[label]) for label in sorted(by_hand, key=int)]
    else:
        rows = [
            (str(number), _fields(row), by_hand.get(str(number), {}))
            for number, row in enumerate(table.data_rows)
        ]

    made: list[Licence] = []
    held: list[str] = []
    for label, read, answered in rows:
        fields = {**read, **answered}
        missing = [
            header
            for field, header in zip(MUST_ANSWER, REQUIRED, strict=True)
            if field not in answered and fields.get(field) is None
        ]
        where = f"{source.volume} p{page}" + (f" row {label}" if len(rows) > 1 else "")
        if missing:
            held.append(f"{where}: nothing read under {', '.join(missing)}")
            continue
        made.append(
            Licence(
                source=source,
                pdf_page=page,
                row=int(label),
                escalafon=sources.escalafon(source.volume, page),
                topic=topic,
                title=title,
                **fields,
            )
        )

    # A key only counts as applied when a row of this page claimed it,
    # which is what makes the ones nobody claimed visible.
    return made, held, {prefix + label for label, _, answered in rows if answered}


def _fields(row: tuple[str, ...]) -> dict[str, str | None]:
    """One row of the template, as the fields of a licence."""
    return {
        name: (row[index].strip() or None)
        for index, name in enumerate(LICENCE_FIELDS)
        if index < len(row)
    }


def _key(source: Source, page: int) -> str:
    """How a page is named in the files a person fills in by hand."""
    return f"{source.document.removesuffix('.pdf')}:{page}"


def as_findable(licences: list[Licence]) -> list[Findable]:
    """Las hojas del Manual como **capa buscable**, no sólo como nodos.

    La clase 6 lo dice sin rodeos: *«GraphRAG no sustituye al RAG… en
    resumen el retriever = KG + VectorRAG»*. Hasta acá el grafo era sólo
    expansión río abajo: se buscaba sobre 1.667 pasajes de texto y recién
    después se caminaba la clausura. Los 86 títulos de hoja —que son los
    **nombres de las licencias**, lo que un directivo escribe— no estaban
    en el índice.

    `[!]` **El número que justificaba esto resultó un artefacto, y esta
    capa es la evidencia de §M40.** Decía: *«comparar la pregunta contra
    estos 86 títulos encuentra la hoja correcta en 5 de los 8 casos
    escritos a mano; el pipeline entero encuentra 2»*. Cinco de esos 8
    casos **nombran la licencia casi literalmente**, y partido por forma
    sobre los 100 el resultado es otro:

        documento   4 de 34   12%
        nota        1 de 18    6%
        titulo     48 de 48  100%   <- la pregunta ES el título
        TOTAL      53 de 100  53%

    El 53% lo carga entero el 48% circular, y en las dos formas que se
    parecen a una consulta real da **6% y 12%, peor que el pipeline que ya
    existe**. Indexarlas junto a los pasajes tampoco movió nada, y §M40
    midió la causa: el cross-encoder puntúa un título **peor que un
    distractor al azar**, porque contesta «¿este texto contiene la
    respuesta?» y un título no contiene ninguna.

    **Se sigue escribiendo igual, y por la misma razón que la
    configuración alternativa del reordenador sigue implementada**: es el
    mecanismo detrás de una medición que el informe lleva, y borrarlo
    borraría cómo se obtuvo.

    `[!]` **Y ya no es cierto que nada lo lea, aunque esto lo decía.**
    `rag/retrievers/sheets.py:73` lee `hojas.json` para la ruta por
    título que §M70 construyó y midió — apagada por omisión (`TITLES`),
    porque la regla la rechazó, pero construida y leída. La frase era
    verdadera cuando se escribió y dejó de serlo sin que nada avisara,
    que es exactamente el modo de falla que la regla 2 nombra.

    El texto es **el título y nada más**, que es lo que se midió. Agregarle
    el tema o la norma sería ensanchar la consulta sin número que lo
    sostenga.
    """
    return [
        Findable(
            source=licence.source,
            pdf_page=licence.pdf_page,
            node=sheet_id(licence.source.document, licence.pdf_page, licence.row),
            text=licence.title,
            escalafon=licence.escalafon,
        )
        for licence in licences
    ]


# Computed on the model and therefore absent from `model_dump`, yet the
# link is the whole mechanism by which a director checks an answer
# against the document.


def parse_manual(topics: dict[tuple[str, int], str] | None = None) -> Manual:
    """Las hojas y los circuitos que el Manual tabula, leídos de los dos escaneos.

    **Devuelve y no escribe**, que es la forma que ya tienen los otros
    tres documentos: `parse_regimen`, `parse_estatuto` y `parse_epcapp`
    entregan registros y `cli.build` los persiste. El Manual era el
    único que se armaba dentro del `argparse` — y es el documento que
    **es** la respuesta, el que tabula las doce columnas de la ficha.
    """
    licences: list[Licence] = []
    procedures: list[Procedure] = []
    held_back: list[str] = []
    transcribed = load_transcriptions(TRANSCRIPTIONS)
    cell_fixes = load_cell_fixes()
    applied: set[str] = set()

    for source, readings in MANUAL_VOLUMES:
        available = tuple(pdf for pdf in readings if pdf.exists())
        if not available:
            held_back.append(f"{readings[0].name} missing — run scripts/reocr_manual.sh")
            continue

        # The printed numbers are read from the file the tables came
        # from, so the citation names the sheet rather than a number
        # arithmetic guessed at.
        source = source.model_copy(update={"printed_pages": sources.printed_pages(available[0])})
        titles, tables = _tables(available)
        pdf = available[0]
        for page in sorted(tables):
            table = tables[page]
            # The swimlane is drawn below the table and read off the
            # page as pixels, so it survives a table nobody could read.
            if find_diagram(pdf, page) is not None:
                read = transcribed.get(_key(source, page))
                procedures.append(
                    Procedure(
                        source=source,
                        pdf_page=page,
                        crop=f"data/interim/swimlanes/{pdf.stem}.p{page:03d}.png",
                        steps=tuple(
                            {
                                "number": step.number,
                                "actor": step.actor,
                                "text": step.text,
                                "next": list(step.next_steps),
                            }
                            for step in (read.steps if read else ())
                        ),
                    )
                )
            made, held, used = _licences(
                source,
                page,
                titles.get(page, "?"),
                table,
                cell_fixes,
                (topics or {}).get((source.volume, page)),
            )
            licences += made
            held_back += held
            applied |= used

    # A hand transcription nobody's page ever claimed is work that was
    # done and then quietly ignored — the same silent loss the gate
    # exists to prevent, only on the other side of it.
    held_back += [
        f"{CELL_FIXES}: `{key}` was read by hand and matched no row"
        for key in sorted(set(cell_fixes) - applied)
    ]
    return Manual(tuple(licences), tuple(procedures), tuple(held_back))
