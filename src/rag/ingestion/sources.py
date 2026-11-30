"""Where each document came from, and how its pages are numbered.

Separated from the parsers because it is the one part no algorithm can
discover: the URL it was fetched from, the day it was fetched, and how
the sheets number themselves relative to the file. All three were
measured rather than assumed — see `Source.printed_page_offset`.
"""

import re
from datetime import date
from pathlib import Path

from rag.ingestion.index_tematico import layout_text
from rag.ingestion.record import Source

BASE = "https://www.neuquen.edu.ar/wp-content/uploads"
RAW = Path("data/raw")
#: Where `cli harvest` leaves the hundred norms of the RRHH index. The
#: EPCAPP arrived with them, which is how it went unread for so long —
#: see its `Source` below.
HARVESTED_DIR = RAW / "rrhh"

# Used only when the file is not on disk, so that importing this module
# never fails. A stamp this stale is meant to be noticed.
UNKNOWN_HARVEST = date(1970, 1, 1)


#: The documents that live in the harvest rather than in `data/raw`,
#: named one by one and **not** found by falling back when the direct
#: path is absent. A fallback looked right and is a trap: the harvest
#: also holds a file called `RegimenLicenciasJustificacionesFranquicias
#: .pdf`, and it is **a different edition** — 71 pages against the 66
#: that `REGIMEN.page_count` records, with different text on page 25. If
#: the fetched copy were ever missing, a fallback would parse the other
#: one and every citation would name a page the director cannot find.
IN_HARVEST = frozenset({"EPCAPP-1.pdf"})


def raw_path(document: str) -> Path:
    """Where the file is, by declaration and not by guessing.

    The four documents of `fetch_corpus.sh` land in `data/raw`; the
    hundred norms of the RRHH index land in `data/raw/rrhh`. The EPCAPP
    is both — a base document that arrived with the harvest — which is
    how it stayed unread, so it is listed rather than discovered.
    """
    return (HARVESTED_DIR if document in IN_HARVEST else RAW) / document


def harvested(document: str) -> date:
    """When the file was fetched, taken from the file itself.

    The freshness stamp is the whole point of the vigencia decision, and
    a constant written by hand goes stale the first time someone re-runs
    `fetch_corpus.sh` without editing this module — which is the same
    silent ageing the project exists to call out. Reading the mtime makes
    the stamp maintain itself.
    """
    path = raw_path(document)
    if not path.exists():
        return UNKNOWN_HARVEST
    return date.fromtimestamp(path.stat().st_mtime)

REGIMEN = Source(
    norm="Decreto 1.429/73",
    document="RegimenLicenciasJustificacionesFranquicias.pdf",
    url=f"{BASE}/2022/07/RegimenLicenciasJustificacionesFranquicias.pdf",
    harvested_on=harvested("RegimenLicenciasJustificacionesFranquicias.pdf"),
    # Measured: none of its 66 pages prints a number.
    printed_page_offset=None,
    page_count=66,
)

ESTATUTO = Source(
    norm="Ley 14.473",
    document="Estatuto-del-Docente-Ley-14473.pdf",
    url=f"{BASE}/2020/03/Estatuto-del-Docente-Ley-14473.pdf",
    harvested_on=harvested("Estatuto-del-Docente-Ley-14473.pdf"),
    # Measured: printed and file agree on all 240 pages.
    printed_page_offset=0,
    page_count=240,
)

MANUAL_I = Source(
    norm="Manual de Procedimientos",
    document="Manual_de_procedimientos.pdf",
    url=f"{BASE}/2022/10/Manual_de_procedimientos.pdf",
    harvested_on=harvested("Manual_de_procedimientos.pdf"),
    volume="tomo I",
    printed_page_offset=0,
    page_count=72,
)

MANUAL_II = Source(
    norm="Manual de Procedimientos",
    document="Manual_de_procedimientos_parte_II.pdf",
    url=f"{BASE}/2017/10/Manual_de_procedimientos_parte_II.pdf",
    harvested_on=harvested("Manual_de_procedimientos_parte_II.pdf"),
    volume="tomo II",
    # Measured: its numbering continues from the first volume, so printed
    # 114 is file 49. The thematic index cites printed numbers, which is
    # why the offset has to be known to use it as ground truth.
    printed_page_offset=65,
    page_count=84,
)

EPCAPP = Source(
    #: **El decreto que lo aprueba, al lado del nombre con que se lo cita.**
    #:
    #: `[!]` **Y resuelve 22 de las 48 hojas que el producto marcaba sin
    #: norma.** El Manual funda esas hojas en «EPCAPP Ley 1974 Decreto
    #: 1853/58», y `held` se calcula con las identidades que los
    #: documentos **declaran** (`kg/build.py:1111-1117`). Esta copia
    #: arranca en «ESTATUTO DEL PERSONAL CIVIL…» —sin el encabezado del
    #: decreto, verificado— así que declaraba `EPCAPP`, que `norms.read`
    #: no reconoce como identidad: devuelve `[]`. El decreto quedaba «no
    #: tenido» mientras su texto estaba en el corpus desde el principio,
    #: y 22 respuestas salían con la salvedad de vigencia de más.
    #:
    #: El **Decreto 1853 del 27 de febrero de 1958 aprueba el Estatuto
    #: del Personal Civil de la Administración Pública de la Provincia
    #: del Neuquén** como parte integrante, 66 fojas. La evidencia es
    #: externa al corpus —el Boletín Oficial de Neuquén y el digesto de
    #: ATEN publican el decreto con el estatuto como anexo— y por eso se
    #: declara acá, en la ficha de la fuente, y no se sintetiza en el
    #: parseo: esto es un dato de procedencia, no una lectura del PDF.
    #:
    #: `[!]` **Y va en `enacted_by` y no en `norm`.** El primer intento lo
    #: puso en `norm`, que es el nombre con que se arman los ids: renombró
    #: los 160 nodos del EPCAPP —`provision:EPCAPP:62:-` pasó a
    #: `provision:EPCAPP_(Decreto_1853/58):62:-`— y con eso rompía el set
    #: derivado y toda cita escrita. Lo cazó diferir el grafo antes de
    #: commitearlo.
    #:
    #: `[i]` **Lo correcto sería que el documento lo dijera.** Existe una
    #: copia con el encabezado del decreto; bajarla haría que la
    #: identidad salga del archivo y no de esta línea, que es la regla 3
    #: del método. Queda anotado: mientras no esté, la identidad la
    #: afirma esta ficha con su fuente escrita.
    norm="EPCAPP",
    enacted_by="Decreto 1853/58",
    document="EPCAPP-1.pdf",
    url=f"{BASE}/2022/10/EPCAPP-1.pdf",
    harvested_on=harvested("EPCAPP-1.pdf"),
    # Measured: 28 pages, none printing a number. The harvest manifest
    # recorded 29; the file has 28, and the parser reads the file.
    printed_page_offset=None,
    page_count=28,
)

ALL = (REGIMEN, ESTATUTO, MANUAL_I, MANUAL_II, EPCAPP)


# What each sheet prints on itself. Read rather than computed: the
# Manual's second volume drifts from +65 to +60 against the file, so a
# citation built by arithmetic names a sheet the director will not find.
PRINTED_NUMBER_RE = re.compile(r"-\s*(\d{1,3})\s*-?\s*$|^\s*-?\s*(\d{1,3})\s*-\s*$", re.MULTILINE)


# Where the Manual splits into its two escalafones, which it declares
# itself: page 45 of volume I opens `PARTE II — ASPECTOS ESPECIFICOS
# PARA EL ESCALAFON DOCENTE`, and page 46 of volume II opens `PARTE III
# … PARA EL ESCALAFON GENERAL`. What comes before the first is common to
# both, which is why it is `None` and not a guess.
#
# Cross-checked against a signal that does not share its blind spot —
# which statute each sheet cites under REGLAMENTACION VIGENTE, the
# Régimen and the Estatuto for the docente and the EPCAPP for the
# general. Of the 58 sheets whose citation says, **58 agree and none
# disagree**; the other 28 cite a norm that names neither, and there the
# section is the only thing that knows.
DOCENTE_OPENS = ("tomo I", 45)
GENERAL_OPENS = ("tomo II", 46)


#: Which escalafón each document of the base corpus serves, where the
#: document settles it.
#:
#: The Regimen takes reading. Its `Art. 1°` fixes the regime **for the
#: national civil service** — not for teachers — and it is its own
#: regulation of `Art. 1° inciso a)` that extends it: «El presente
#: régimen es de aplicación al personal docente titular y alcanza a los
#: docentes interinos y suplentes en aquellos aspectos que lo establezca
#: el Estatuto del Docente». Stamping it `Docente` on the strength of
#: its scope article alone would have been wrong.
#:
#: What settles it is how the Manual uses it, measured: of the 31 sheets
#: that ground in the Regimen, **31 are docente and 0 are general** —
#: the general section cites the EPCAPP, the provincial statute.
#:
#: That last clause used to end «which the corpus does not hold», and it
#: was true when written and false once `cli harvest` ran: the EPCAPP
#: came in with the hundred norms of #58 and nothing reconciled the two.
#: §M14 measured what the gap cost — **0 of the 24 general sheets
#: grounded in any norm**, against 31 of 56 docente — and a filter by
#: escalafón would have returned an empty corpus, because 763 of the
#: 1.507 retrievable passages were docente and none were general.
#:
#: The rest of the harvested norms are not here on purpose. They serve
#: one escalafón or both depending on the norm, nothing in the file says
#: which, and a guess there would be a filter quietly dropping the right
#: answer. The EPCAPP is the exception and it says so itself: its
#: `Artículo 1°` fixes its own ambit as «todas las personas que presten
#: servicios remunerados en organismos dependientes del Poder Ejecutivo
#: Provincial» and its `inciso i)` **excludes** «El personal comprendido
#: en el Decreto-Ley N° 16767/56 Estatuto del Docente». It defines the
#: escalafón general by excluding the docente, in its own text.
#:
#: Confirmed from the other side: of the 24 sheets of the general
#: section, **24 name the EPCAPP** under `REGLAMENTACION VIGENTE`.
DOCUMENT_ESCALAFON = {
    "RegimenLicenciasJustificacionesFranquicias.pdf": "Docente",
    "Estatuto-del-Docente-Ley-14473.pdf": "Docente",
    "EPCAPP-1.pdf": "General",
}


def escalafon(volume: str | None, page: int) -> str | None:
    """Which escalafón a sheet of the Manual documents, or None if both.

    It decides which of two parallel sets of rules applies, and they are
    not interchangeable: the same licence has different articles and a
    different procedure under each. Sending an agent of the escalafón
    general to the docente sheet is the failure the Manual's own index
    exists to prevent.
    """
    if volume == DOCENTE_OPENS[0]:
        return "Docente" if page >= DOCENTE_OPENS[1] else None
    if volume == GENERAL_OPENS[0]:
        return "General" if page >= GENERAL_OPENS[1] else "Docente"
    return None


def printed_pages(pdf_path: Path) -> dict[int, int]:
    """Each page's own printed number, where the scan kept it legible."""
    found: dict[int, int] = {}
    for number, page in enumerate(layout_text(pdf_path).split("\f"), start=1):
        if match := PRINTED_NUMBER_RE.search(page[:500]):
            found[number] = int(match.group(1) or match.group(2))
    return found
