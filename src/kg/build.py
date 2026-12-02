"""Build the normative graph from the corpus on disk.

Populated from the parsed corpus rather than by hand, for the reason the
épica gives: an edge nobody can trace back to a document is one nobody
can check, and the graph's errors are silent. Everything here reads
`data/processed/` and nothing re-parses a PDF.

The closure this exists to deliver is the one the decree hides. Asking
for a sports licence finds `Art. 6° inc. h)`, which grants it and says
`Sin reglamentación`. The condition that makes the answer true — only
for international events, with a certificate from the Comité Olímpico —
is in `Art. 7° inc. h)`, a different article with almost no words in
common. No similarity search is obliged to bring both; `conditions`
brings them by construction.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

from kg.graph import Graph
from kg.norms import read, rules
from kg.vocabulary import UNPOPULATED, Edge, EdgeKind, node_id
from rag.ingestion.record import (
    LICENCE_FIELDS,
    STATED_BY_THE_NORM,
    facets,
    situaciones,
)
from rag.ingestion.sources import ALL as SOURCES
from rag.ingestion.sources import MANUAL_I, MANUAL_II, escalafon

CORPUS = Path("data/processed")

#: The one pair of articles where the second states the conditions of the
#: first, verified in `docs/ESTADO.md` §B2: the `Art. 6°` enumerates the
#: special licences by inciso and the `Art. 7°` gives the conditions of
#: the very same letters.
GRANTS, CONDITIONS = 6, 7

#: How a volume names the file its sheets live in.
MANUAL_STEMS = {
    MANUAL_I.volume: Path(MANUAL_I.document).stem,
    MANUAL_II.volume: Path(MANUAL_II.document).stem,
}

#: The form numbers the Manual names in `DOCUMENTACION QUE AVALA`. Read
#: as `Form. N° 002` with every mangling the 1995 scan produces: the
#: degree sign comes back as `*`, `?` or nothing, and `Form.` loses its
#: stop. Measured over the 86 sheets: 61 mentions of 6 distinct forms.
FORM_RE = r"Form\w*\.?\s*N\s*[°º*?o]?\s*(\d{3})"


def provision_id(record: dict) -> str:
    """How a passage of the Regimen is named, in one place.

    The nature is part of the name because a provision and the text that
    regulates it are two passages with different force — same article,
    same inciso, two nodes — and sharing a name made `regulates` point a
    node at itself.
    """
    # The annex names the Regimen's provisions and keeps them apart from
    # everything else. A document without one borrows its norm instead:
    # the EPCAPP and the Estatuto both number from 1 with no annex and no
    # inciso, so `provision:-:52:-` would be the same node in two statutes
    # — one of which governs the escalafón general and the other the
    # docente. That is the id-sharing bug this project has already paid
    # for once, in `regulates` pointing a node at itself.
    where = record.get("annex") or record.get("source", {}).get("norm") or "-"
    name = node_id("provision", where, record["article"], record["inciso"] or "-")
    return name if record["nature"] == "norma" else f"{name}:reglamentacion"


def node_of(record: dict) -> str | None:
    """The graph node a corpus record **is**, if the graph holds one.

    The bridge between the two halves: the retriever returns records and
    the closure walks nodes, so something has to map one to the other.

    `None` for a record the graph does not hold, and that is a result and
    not an error — §M14 counts how often the retriever hands back a
    passage there is no walking from. Measured over the 1.667 retrievable
    passages: 284 are nodes, 744 cannot be (the harvested layer is whole
    pages, with no article) and 639 **would have a name and have no
    node** — the Estatuto del Docente, which nobody has built yet. So the
    caller has to check membership and not just a non-`None` name.
    """
    # **Un registro que sabe su nodo lo dice, y se le cree.** Es la
    # regla 3 —buscar, no construir— y es lo que distingue la capa de
    # hojas: su nodo salió de `sheet_id` en el build, no de recomponerlo
    # acá. Lo de abajo sigue siendo construcción y sigue fabricando 639
    # ids que el grafo no tiene (`#100`), que es otro ticket.
    if nombrado := record.get("node"):
        return nombrado
    if not record.get("article") or not record.get("nature"):
        return None
    try:
        return provision_id(record)
    except (KeyError, TypeError):
        return None


#: El paréntesis con que el Manual marca la hoja docente de una licencia
#: que los dos escalafones documentan — `… (Con goce de haberes)`.
#: `evaluation/scoring.py` lo tenía medido y nombrado en `_same_licence`
#: mientras esto comparaba cadenas exactas.
#:
#: `[!]` **Y no son la misma pregunta, aunque el comentario lo sugería.**
#: `_same_licence` acepta que un título sea **prefijo** del otro; esto
#: saca el paréntesis y compara. Medido sobre los 69 títulos distintos:
#: los dos criterios difieren en **exactamente un par**, y es cruzado de
#: escalafón —
#:
#:     'LICENCIA PARA RENDIR EXAMEN'                     Docente
#:     'LICENCIA PARA RENDIR EXAMEN EN ESTABLECIMIENTOS
#:      INCORPORADOS, NACIONALES, PROV…'                 General
#:
#: donde el prefijo dice «la misma» y el paréntesis dice «distintas».
#: Consecuencia concreta: `scoring.verdict` le da `OTHER_ESCALAFON` a esa
#: confusión y `ambiguous_titles` **no** la marca ambigua, así que nunca
#: dispara la repregunta. Cuál de las dos corresponde es una decisión de
#: autor y no se toma acá: queda medida y fijada por un test, que es lo
#: contrario de que se resuelva sola en silencio.
_SPELLING_RE = re.compile(r"\s*\([^)]*\)\s*$")


def licence_of(title: str) -> str:
    """La licencia que ese título nombra, sin el paréntesis del Manual."""
    return _SPELLING_RE.sub("", title or "").strip()


def ambiguous_titles(graph: Graph) -> frozenset[str]:
    """Los títulos donde **no saber el escalafón cambia la respuesta**.

    Dos condiciones y antes tenía una. Que la licencia esté en los dos
    escalafones, leída por `licence_of` porque el Manual escribe la hoja
    docente como la general más un paréntesis; **y que algo que enuncia
    la norma difiera**, que es lo que esta función promete desde que se
    escribió y no chequeaba. Se lo pregunta a `differs_between`, que ya
    lo computaba para justificar la repregunta en una línea: un solo
    lugar decide qué cambia entre escalafones.

    Medido sobre el grafo real, las dos condiciones se pagan solas:

    * la comparación exacta escondía `LICENCIA POR MATRIMONIO DE HIJOS
      DEL AGENTE`, que da **dos días al docente y uno al general**, así
      que el sistema elegía uno de los dos en silencio;
    * y `LICENCIA POR MATRIMONIO DEL AGENTE`, que también está en los
      dos, **no difiere en nada** —diez días a los dos— así que
      preguntar ahí es gastarle una vuelta al directivo. Sin la segunda
      condición el arreglo de la primera se vuelve un formulario.

    §M16 midió 4 de 69 con la versión exacta; con ésta son 5 licencias,
    y Tlaxcala mide **53,33% de abandono** cuando el sistema pide
    aclaraciones, que es por qué la segunda condición no es opcional.
    """
    by_licence: dict[str, dict[str, list[str]]] = {}
    for attrs in graph.nodes.values():
        if attrs.get("kind") == "sheet" and attrs.get("title") and attrs.get("escalafon"):
            (by_licence
             .setdefault(licence_of(attrs["title"]), {})
             .setdefault(attrs["escalafon"], [])
             .append(attrs["title"]))
    return frozenset(
        title
        for licence, by_escalafon in by_licence.items()
        if len(by_escalafon) > 1 and differs_between(graph, licence)
        for titles in by_escalafon.values()
        for title in titles
    )


def sheet_id(document: str, page: int, row: int) -> str:
    """How a row of the Manual's template is named, in one place.

    The row comes from the record and is never recounted: the gate can
    hold one row of a page back, and renumbering what survives would
    rename the other one between builds.
    """
    return node_id("sheet", Path(document).stem, page, row)


def _load(name: str, corpus: Path) -> list[dict]:
    path = corpus / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def build(corpus: Path = CORPUS) -> tuple[Graph, list[str]]:
    """The graph, and what could not be built.

    The second value is not decoration. A graph that comes back without
    saying what it could not join reads as complete, and the whole
    design leans on the closure being complete — so every edge kind that
    found nothing is reported, including the two that cannot yet exist.
    """
    regimen, licences = _load("regimen", corpus), _load("licencias", corpus)
    index, procedures = _load("indice", corpus), _load("procedimientos", corpus)
    if not regimen or not licences:
        return Graph({}, ()), ["corpus missing — run `cli build` first"]

    nodes: dict[str, dict] = {}
    edges: list[Edge] = []
    edges += _provisions(regimen, nodes)
    edges += _sheets(licences, procedures, nodes)
    edges += _licences(index, licences, nodes)
    docente, ungrounded = _grounds(regimen, licences, nodes)
    edges += docente
    # The escalafón general, which had no normative half at all until the
    # EPCAPP was parsed: §M14 measured 0 of its 24 sheets grounded.
    epcapp = _load("epcapp", corpus)
    _epcapp_provisions(epcapp, nodes)
    general, outside = _general_grounds(epcapp, licences, nodes)
    edges += general
    # Las normas cosechadas que `harvested.ARTICULATED` promueve a artículo.
    # Van **después** del EPCAPP y antes de `_norms` porque `setdefault`
    # da la prioridad al primero que llega, y lo que estas aportan es
    # alcanzable y nuevo: ninguna comparte id con una provisión del
    # Régimen ni del EPCAPP, que se nombran por su anexo y por `EPCAPP`.
    articulated = _load("articuladas", corpus)
    _articulated_provisions(articulated, nodes)
    # Después de las hojas y de las provisiones articuladas, porque busca
    # las dos puntas entre los nodos ya construidos y no las fabrica.
    regrounded, authored = _superseded(nodes)
    edges += regrounded
    edges += _norms(licences, _load("cosechadas", corpus), nodes)

    graph = Graph(nodes, tuple(edges))
    built = {edge.kind for edge in edges}
    missing = [f"not built — {kind}: {why}" for kind, why in UNPOPULATED.items()
               if kind not in built]
    missing += [
        f"not built — {kind}: declared in the vocabulary and nothing was built"
        for kind in EdgeKind.__args__
        if kind not in built and kind not in UNPOPULATED
    ]
    if not epcapp:
        missing.append(
            "incomplete — grounded_in: epcapp.json is absent, so the 24 sheets of the "
            "escalafón general rest on no norm at all"
        )
    missing += [f"suspect — grounded_in: {note}" for note in (*ungrounded, *outside)]
    missing += [f"authored — grounded_in: {note}" for note in authored]
    if ciegas := [
        name
        for name, attrs in graph.nodes.items()
        if attrs.get("kind") == "sheet" and not attrs.get("situaciones")
    ]:
        missing.append(
            f"incomplete — sheet: {len(ciegas)} sheets whose situación de revista the scan "
            f"left unreadable ({ciegas[0]}), so nothing can filter or ask for it"
        )
    # Y lo mismo para el título. **Un vocabulario que no cubre una hoja no
    # se nota**: esa hoja queda sin `event` y deja de competir, en
    # silencio, en toda consulta de ese tema. Dicho acá, agregar una hoja
    # al Manual o cambiar el OCR dispara en vez de encogerse — que es la
    # regla 2 y la 10 en el mismo lugar. Son 2 de los 69 títulos hoy.
    if sin_tema := [
        name
        for name, attrs in graph.nodes.items()
        if attrs.get("kind") == "sheet" and not attrs.get("event")
    ]:
        missing.append(
            f"incomplete — sheet: {len(sin_tema)} sheets whose title names no event the "
            f"vocabulary knows ({sin_tema[0]}), so nothing can tell what they are about"
        )
    # Los 86 títulos empiezan con una de las cuatro palabras con que el
    # Manual nombra el instrumento, y **por eso mismo** esto tiene que
    # poder fallar: hoy no reporta nada, así que lo que vigila es que un
    # re-OCR que se coma la primera palabra lo diga en vez de dejar la
    # hoja sin instrumento, callada.
    if sin_instrumento := [
        name
        for name, attrs in graph.nodes.items()
        if attrs.get("kind") == "sheet" and not attrs.get("instrument")
    ]:
        missing.append(
            f"incomplete — sheet: {len(sin_instrumento)} sheets whose title names no "
            f"instrument ({sin_instrumento[0]}), so nothing can tell a licencia from a "
            "justificación"
        )
    if fused := {entry["name"] for entry in index if welded(entry["name"])}:
        missing.append(
            f"incomplete — processed_by: {len(fused)} index names are two rows the OCR "
            "welded together, and claim no sheet"
        )
    return graph, missing + _unreadable(graph) + _conserved(
        graph, regimen, licences, index, procedures, epcapp, articulated
    )


def _unreadable(graph: Graph) -> list[str]:
    """Sheets whose governing norm the corpus cannot show.

    The Manual is of 1995 and its `REGLAMENTACION VIGENTE` column means
    vigente **then**. The system can still answer from the council's own
    tabulation — that is what the Manual is for — but it cannot check
    that the norm still says what the Manual says it says, and an answer
    that does not carry that distinction claims more than it knows.
    """
    sheets = [name for name, node in graph.nodes.items() if node["kind"] == "sheet"]
    unruled = [name for name in sheets if "ruled_by" not in graph.nodes[name]]
    unreadable = [
        name
        for name in sheets
        if (ruling := graph.nodes[name].get("ruled_by"))
        and not graph.nodes[ruling]["held"]
    ]
    found = []
    if unreadable:
        found.append(
            f"unverifiable — governs_for: {len(unreadable)} of {len(sheets)} sheets rest "
            "on a norm the corpus does not hold, so their vigencia cannot be checked"
        )
    if unruled:
        found.append(
            f"incomplete — governs_for: {len(unruled)} "
            + ("sheet names" if len(unruled) == 1 else "sheets name")
            + " no norm at all"
        )
    return found


def _digits_apart(one: str, other: str) -> int | None:
    """How many digits two years differ in, or None when they do not compare.

    The discriminator the edge counts cannot give. The years are stored
    with four digits, so `1958` against `1953` is **one** digit — the
    shape §B3 measured the re-OCR producing, `53`→`33`, `91`→`9]` —
    while `1988` against `2013` is all four. And the corpus holds exactly
    that second pair: `Res. N? 1405/88` on a sheet and `Res 1405/13` in
    the harvested layer, which `norms.py:73` already documents as **two
    different norms**.

    So the note carries the distance and never a verdict. A real
    amendment can also land one digit away, and nothing here can tell
    those apart — what this buys is that the person reading the build
    sees which of the two shapes it is.
    """
    if len(one) != len(other) or not (one.isdigit() and other.isdigit()):
        return None
    return sum(a != b for a, b in zip(one, other, strict=True))


def _glued(number: str, other: str) -> bool:
    """Whether `number` is `other`'s number with its year glued on.

    `1429173` against `norm:decreto:1429:1973`: starts with `1429` and
    ends with `73`, which is `1429/73` with the slash read as a digit.
    """
    _, _, its_number, its_year = other.split(":")
    return number.startswith(its_number) and number.endswith(its_year[-2:])


def _how_many_sheets(edges: dict[str, int], name: str) -> str:
    """`1 sheets` is what a count printed without its grammar.

    Named the long way because `_sheets` is taken by the builder that
    makes the sheet nodes, and the short name shadowed it — the tests
    import both from this module and only the collision said so.
    """
    return f"{edges[name]} sheet" + ("" if edges[name] == 1 else "s")


def _same_number(graph: Graph, edges: dict[str, int]) -> list[str]:
    """Two nodes of the same kind and number, one year apart or misread.

    Measured, the graph has one: `Decreto 1853/58` with 22 sheets against
    `Decreto 1853/53` with 1, which is the 8 read as a 3. The edge counts
    travel in the note because they are what tells a twin from a real
    amendment — 22 against 1 is a scan, not a reform.
    """
    found: list[str] = []
    by_number: dict[tuple[str, str], list[str]] = defaultdict(list)
    for name, node in graph.nodes.items():
        if node["kind"] != "norm":
            continue
        _, kind, number, _ = name.split(":")
        by_number[(kind, number)].append(name)

    for (kind, number), names in sorted(by_number.items()):
        if len(names) < 2:
            continue
        said = " against ".join(
            f"{graph.nodes[name]['citation']} ({_how_many_sheets(edges, name)})"
            for name in sorted(names, key=lambda n: -edges[n])
        )
        years = [name.split(":")[3] for name in names]
        apart = _digits_apart(*years) if len(years) == 2 else None
        if "-" in years:
            # One of them carries no year, which is the one shape where
            # merging would be **right**: the Manual wrote the number
            # without its year, and both citations name one norm. Said
            # apart so nobody reads it as the scan's doing.
            how = "one of them written without its year, so they may be one norm"
        elif apart is None:
            how = "whose years cannot be compared"
        else:
            how = f"whose years differ in {apart} digit" + ("" if apart == 1 else "s")
        found.append(
            f"SAME NUMBER — norm: {kind} {number} is {len(names)} nodes {how} — {said}"
        )
    return found


def _other_kind(graph: Graph, edges: dict[str, int]) -> list[str]:
    """The number shared across **kinds**, which grouping by (kind, number)
    can never see.

    Measured, the graph has one: `Ley 1429` with 1 sheet and `held=False`
    against `Decreto 1429/73` with 31 and `held=True`, and one cell names
    both — `«… Dto. 1429/73 Dto. 389/87 Adultos Ley 1429»`. It matters
    because `RANK` puts a law over a decree (`norms.py:35`), so `rules()`
    leaves that sheet ruled by the node the corpus does not have, and the
    sheet counts among the 46 whose vigencia cannot be checked while the
    corpus holds a norm it names. That is why the note says which of the
    two is held: it is the half that explains why to look.

    Reported and not resolved, same as every other one here: «Adultos
    **Ley 1429**» reads like a real separate citation about adult
    education, not like the decree misread, and the corpus cannot settle
    it. What it buys is that the doubt is on screen.
    """
    found: list[str] = []
    by_bare: dict[str, list[str]] = defaultdict(list)
    for name, node in graph.nodes.items():
        if node["kind"] == "norm":
            by_bare[name.split(":")[2]].append(name)
    for number, names in sorted(by_bare.items()):
        kinds = {name.split(":")[1] for name in names}
        if len(kinds) < 2:
            continue
        said = " against ".join(
            f"{graph.nodes[name]['citation']} ({_how_many_sheets(edges, name)}"
            + (", held)" if graph.nodes[name].get("held") else ", not held)")
            for name in sorted(names, key=lambda n: -edges[n])
        )
        found.append(
            f"SAME NUMBER, OTHER KIND — norm: {number} is {' and '.join(sorted(kinds))} "
            f"— {said}"
        )
    return found


def _number_too_long(
    graph: Graph, edges: dict[str, int], named_by: dict[str, set[str]]
) -> list[str]:
    """A number longer than five digits: the year read **into** it.

    `Decreto 1429173` is `1429/73` with the slash eaten, and it is the
    shape that makes `_same_number` blind — the year moved inside the
    number, so there is nothing to group by. Five and not four because
    `Ley 14473` is a real national law of five digits.

    **And the co-occurrence is the strongest thing this check has.**
    `1 sheet names it` reads like isolation, and the corpus has the
    opposite: the one sheet that names `Dto. 1429173` names
    `Dto. 1429/73` in the **same cell**. A number that begins with
    another's number and ends with its two-digit year, cited beside it,
    is near proof that the slash was eaten — and leaving it out of the
    note threw away the evidence the reader needs.
    """
    found: list[str] = []
    for name, node in sorted(graph.nodes.items()):
        if node["kind"] != "norm":
            continue
        number = name.split(":")[2]
        if len(number) <= 5:
            continue
        beside = sorted({
            graph.nodes[other]["citation"]
            for named in named_by.values() if name in named
            for other in named
            if other != name and _glued(number, other)
        })
        found.append(
            f"NUMBER TOO LONG — norm: «{node['citation']}» carries {len(number)} digits "
            f"and {_how_many_sheets(edges, name)} names it"
            + (f", in the same cell as {' and '.join(beside)}" if beside else "")
            + ", so the year may have been read into the number"
        )
    return found


def _suspect_numbers(graph: Graph) -> list[str]:
    """Norm nodes whose number may not be the number the norm carries.

    Reported and **not merged**, and that is the whole decision: merging
    `Decreto 1853/53` into `Decreto 1853/58` asserts they are the same
    norm, and nothing in the corpus says so. A year read wrong and a
    genuine amendment of the same number look identical from here. What
    the build can do is refuse to let it pass unseen — §M45 is the same
    shape, one level up: the honest move is to carry the doubt, not to
    resolve it by construction.

    **Three checks, each exact rather than fuzzy**, because a fuzzy one
    over 39 nodes would report noise and get ignored. Each one lives in
    its own function and each is blind to what the next one sees: the
    same number under one kind, the same number across kinds, and the
    number that swallowed its year. Measured, each catches exactly one
    node of the graph and no other.

    They were one function and `C901` measured it at **19** — the third
    worst of the repo — which is what a loop per check inside one body
    reads like. The two indexes they share are built once, here.
    """
    edges: dict[str, int] = defaultdict(int)
    named_by: dict[str, set[str]] = defaultdict(set)
    for edge in graph.edges:
        if edge.kind == "governs_for":
            edges[edge.end] += 1
            named_by[edge.start].add(edge.end)

    return (
        _same_number(graph, edges)
        + _other_kind(graph, edges)
        + _number_too_long(graph, edges, named_by)
    )


def _conserved(
    graph: Graph,
    regimen: list[dict],
    licences: list[dict],
    index: list[dict],
    procedures: list[dict],
    epcapp: list[dict],
    articulated: list[dict],
) -> list[str]:
    """Every record that should have become a node did.

    The graph's failures are silent, and this one has already happened:
    a graph was committed holding 37 `regulates` where the corpus held
    38, because the corpus on disk had been written by a broken build
    and nothing compared the two. A short closure reads exactly like a
    complete one.

    These are identities and not thresholds — one node per record, no
    judgement involved — so anything but equality is a builder that
    stopped matching or a corpus that is not the one it was built from.
    """
    kinds: dict[str, int] = defaultdict(int)
    for node in graph.nodes.values():
        kinds[node["kind"]] += 1

    expected = {
        "sheet": len(licences),
        "procedure": len(procedures),
        "licence": len({(entry["name"], entry["escalafon"]) for entry in index}),
        # Both statutes contribute provisions, and the count has to say
        # so: adding the EPCAPP's 160 articles without teaching this to
        # expect them fired the invariant, which is the invariant doing
        # its job. The EPCAPP contributes only its `norma` records —
        # `epcapp.py` reads no regulation, because the statute's own lives
        # in the decrees appended after its page 24.
        # Both statutes and the parsed harvest contribute provisions, and
        # the count has to say so for the three.
        "provision": sum(1 for record in regimen if record["article"])
        + sum(1 for r in epcapp if r.get("article") and r["nature"] == "norma")
        + sum(1 for r in articulated if r.get("article") and r["nature"] == "norma"),
    }
    found = [
        f"NOT CONSERVED — {kind}: {kinds[kind]} nodes for {count} records of the corpus"
        for kind, count in expected.items()
        if kinds[kind] != count
    ]
    # La política **nombra** la norma que falta —«se rige por una norma que
    # el corpus no contiene —Ley 1974—»—, así que `answer._evidence` le
    # pide su cita a cada nodo `norm` que rige una hoja. Un nodo sin cita
    # hace romper esa lectura con `KeyError`, que es la salida que se
    # eligió —`answer.py:440-452`— porque el silencio ahí no falla, miente.
    #
    # Esto lo reporta **en el build**, que es donde se puede arreglar. No
    # es un portón de runtime: `load()` solo parsea el JSON, así que lo
    # que esta línea evita es publicar un grafo que recién rompería al
    # contestar.
    #
    # No es una identidad como las de arriba —no hay un registro por
    # nodo que contar— y va igual acá: es la misma clase de falla
    # silenciosa del grafo que esta función existe para hacer ruidosa.
    uncited = sorted(
        name for name, node in graph.nodes.items()
        if node["kind"] == "norm" and not node.get("citation")
    )
    if uncited:
        found.append(
            f"NO CITATION — norm: {len(uncited)} of them carry none and the policy "
            f"names the one that rules each sheet — {uncited[0]}"
        )
    found += _suspect_numbers(graph)
    regulations = sum(
        1 for r in regimen if r["article"] and r["nature"] == "reglamentacion"
    )
    if graph.by_kind.get("regulates", 0) != regulations:
        found.append(
            f"NOT CONSERVED — regulates: {graph.by_kind.get('regulates', 0)} edges for "
            f"{regulations} regulation records"
        )
    return found


def _provisions(regimen: list[dict], nodes: dict[str, dict]) -> list[Edge]:
    """Each inciso of the Regimen, what regulates it and what conditions it.

    `conditions` runs from the right an article grants to the condition
    the next one puts on it, matched **by letter**: `Art. 6° inc. h)`
    with `Art. 7° inc. h)`. It is a rule of the decree and not a
    similarity, which is the whole reason the graph exists — and
    measured, the two carry 11 incisos each and every letter pairs.

    Only that pair. The `Art. 3°` and the `Art. 4°` also run a, b, c,
    but they are two families of licence and not a right and its
    condition, so pairing them by letter would invent five edges the
    decree does not make.
    """
    edges: list[Edge] = []
    by_letter: dict[int, dict[str, str]] = defaultdict(dict)

    for record in regimen:
        article, inciso = record.get("article"), record.get("inciso")
        if not article:
            continue
        name = provision_id(record)
        nodes.setdefault(name, _passage(record, article, inciso))
        if record["nature"] == "norma":
            if inciso:
                by_letter[article][inciso] = name
            continue
        # The regulation is a passage of its own, so the edge is what
        # keeps the two together.
        edges.append(
            Edge("regulates", name, provision_id({**record, "nature": "norma"}), "regimen.json")
        )

    for letter, granting in by_letter.get(GRANTS, {}).items():
        if conditioning := by_letter.get(CONDITIONS, {}).get(letter):
            edges.append(Edge("conditions", granting, conditioning, "regimen.json"))
    return edges


def _passage(record: dict, article: int, inciso: str | None) -> dict:
    """One provision as a node.

    `escalafon` is carried and not left to the reader. The architecture
    claims the graph supplies the filter's metadata — «el escalafón es un
    atributo de nodo y no algo a inferir del texto» — and that was true of
    sheets and **false of provisions**, which came out `None` for all 124.
    It mattered little while the graph held one statute; with the EPCAPP
    in it there are two, governing people who answer to different rules,
    and a node that does not say which is a filter waiting to mix them.

    `topic` comes with it for the same reason it exists in the record: the
    EPCAPP's `Artículo 53°` says «El término de la licencia anual será»
    and never «vacaciones», so without its heading the node is as hard to
    recognise as the passage was to retrieve.
    """
    return {
        "kind": "provision",
        "nature": record["nature"],
        "article": article,
        "inciso": inciso,
        "annex": record.get("annex"),
        "escalafon": record.get("escalafon"),
        "topic": record.get("topic"),
        #: El título del estatuto bajo el que cae la provisión —`LICENCIAS`,
        #: `REGIMEN DISCIPLINARIO`, `INGRESO`, `EGRESO`…—, que es **la
        #: clasificación temática de la propia fuente** y no una inferida.
        #: Sin esto el alcance se tiene que adivinar desde la norma, y la
        #: norma es proxy del **escalafón** y no del tema: atar el alcance
        #: al EPCAPP manda fuera a las licencias del escalafón General, que
        #: son la razón por la que el EPCAPP está en el corpus (§M15).
        "titulo": record.get("titulo"),
        "citation": record.get("citation"),
        "regulation_status": record["regulation_status"],
    }


def _sheets(
    licences: list[dict], procedures: list[dict], nodes: dict[str, dict]
) -> list[Edge]:
    """Each row of the Manual's template, its swimlane and the forms it needs.

    A sheet is keyed by document, page and row because a page can
    tabulate two licences — one per situación de revista, each with its
    own regulation and its own day count — and collapsing them loses the
    second.

    The swimlane belongs to the page, not to the row, so two sheets of
    one page share it. That is the sheet saying what corresponds and the
    diagram saying who does what, which is the other half of the answer.
    """
    edges: list[Edge] = []
    drawn = {(p["source"]["document"], p["pdf_page"]): p for p in procedures}

    for licence in licences:
        document, page = licence["source"]["document"], licence["pdf_page"]
        sheet = sheet_id(document, page, licence["row"])
        # De qué trata la licencia, leído del título. Las seis claves van
        # sueltas y no anidadas porque el nodo se serializa y se difiere a
        # ojo: seis campos que están siempre se leen en el diff, y un
        # diccionario que a veces trae dos y a veces seis no.
        about = facets(licence["title"])
        # Every column of the template, not a chosen few. A ficha built
        # from a node missing a column cannot tell «the sheet leaves it
        # blank» from «nobody carried it here», and it reports the first.
        nodes[sheet] = {
            "kind": "sheet",
            "title": licence["title"],
            "page": page,
            "row": licence["row"],
            "escalafon": escalafon(licence["source"].get("volume"), page),
            # La columna `status` normalizada a un conjunto cerrado, al
            # lado de la cruda: comparar la cruda es comparar el estado
            # del papel —35 valores distintos en 86 hojas— y es el dato
            # que separa las filas que comparten título (§M54, §M55).
            # `list` y no la tupla que `situaciones` devuelve: el nodo
            # va a JSON y vuelve, y `test_the_graph_round_trips_through_
            # its_file` compara lo construido contra lo leído — una tupla
            # vuelve como lista y el grafo deja de ser el mismo. Lo que
            # importaba era el **orden** fijo, que la lista conserva.
            "situaciones": list(situaciones(licence.get("status"))),
            # El título normalizado a los conjuntos cerrados de
            # `record.EVENTS`, `SUBJECTS` y `GENDERS`, al lado del crudo y
            # por la misma razón que `situaciones`: comparar el crudo es
            # comparar el impreso del 95, y son 69 títulos distintos en 86
            # hojas. Medido: las licencias que el sistema confunde
            # **coinciden** en escalafón, nivel, con o sin sueldo, norma
            # que las rige y situación de revista, y el título es el único
            # campo que las separa.
            "event": about.event,
            # `list` y no la tupla, por lo mismo que `situaciones`: el nodo
            # va a JSON y vuelve, y el test de round-trip compara lo
            # construido contra lo leído.
            "subjects": list(about.subjects),
            "gender": about.gender,
            # `instrument` y no `kind`: la clave `kind` de este mismo
            # diccionario ya dice que el nodo es una hoja, y el grafo
            # entero se consulta por `kind == "sheet"`.
            "instrument": about.instrument,
            "purpose": about.purpose,
            "duration": about.duration,
            "citation": licence.get("citation"),
            **{column: licence.get(column) for column in LICENCE_FIELDS},
        }

        if (document, page) in drawn:
            procedure = node_id("procedure", Path(document).stem, page)
            nodes.setdefault(
                procedure,
                {
                    "kind": "procedure",
                    "page": page,
                    "crop": drawn[(document, page)]["crop"],
                    "steps": len(drawn[(document, page)]["steps"]),
                    "transcribed": bool(drawn[(document, page)]["steps"]),
                },
            )
            edges.append(Edge("has_procedure", sheet, procedure, "procedimientos.json"))

        for number in sorted(set(re.findall(FORM_RE, licence["supported_by"] or ""))):
            form = node_id("form", number)
            nodes.setdefault(form, {"kind": "form", "number": number})
            edges.append(Edge("supported_by", sheet, form, "licencias.json"))
    return edges


def _licences(index: list[dict], licences: list[dict], nodes: dict[str, dict]) -> list[Edge]:
    """What the index catalogues, joined to the sheets that document it.

    The index names a licence once per escalafón and the Manual prints
    it on several sheets — one per region — so this is one to many. The
    join is the page the contrast already resolved by title, never
    arithmetic on the printed number.
    """
    edges: list[Edge] = []
    rows: dict[tuple[str, int], list[str]] = defaultdict(list)
    for licence in licences:
        document = licence["source"]["document"]
        key = (Path(document).stem, licence["pdf_page"])
        rows[key].append(sheet_id(document, licence["pdf_page"], licence["row"]))

    for entry in index:
        licence = node_id("licence", entry["name"], entry["escalafon"])
        nodes.setdefault(
            licence,
            {
                "kind": "licence",
                "name": entry["name"],
                "escalafon": entry["escalafon"],
                "topic": entry["topic"],
                "located": bool(entry["pdf_page"]),
            },
        )
        # An entry whose name holds two licences cannot say which sheet
        # processes which, and matching on it claims both — measured, 3
        # of the 71 names. The node stays, because the line exists on
        # the page; the edge does not, because it would be an invention.
        if not entry["pdf_page"] or welded(entry["name"]):
            continue
        stem = MANUAL_STEMS.get(entry["volume"])
        for sheet in rows.get((stem, entry["pdf_page"]), ()):
            edges.append(
                Edge("processed_by", licence, sheet, "indice.json", entry["escalafon"])
            )
    return edges


#: How the Manual cites an article of the Régimen under `REGLAMENTACION
#: VIGENTE`. The canonical `Art. 4° a` appears **zero** times in that
#: column: measured over the 31 sheets that cite the decree, the degree
#: sign comes back as `*`, `%`, `?`, `”` or nothing, the inciso arrives
#: inside quotes, and `Art.` loses its stop or turns into `Ant.`.
#: `[íi]culos?` and the colon are for the plural form the general sheets
#: use — `Artículos: 62-63-64` — which the first version missed, because
#: between `Art` and the digits it put `ículos:`. Measured before
#: widening: the Docente side stays at 31 of 31 with **not one citation
#: changed**, and the general side goes from 15 to 17 of 24.
CITATION_RE = re.compile(
    r"""\bA[rn][tl]?(?:[íi]culos?)?\.?,?\s*:?\s*["“']?\s*(\d{1,3})"""
    r"""\s*[°ºo*%”?9'"\s]*["“']?\s*(ll|[a-zñ])?\b""",
    re.IGNORECASE,
)
REGIMEN_RE = re.compile(r"R[eé]gimen\s+de\s+Licencias", re.IGNORECASE)

#: Cómo escribe la columna `ARTICULO` del Manual lo que `REGLAMENTACION
#: VIGENTE` escribe como cita. **Sin el prefijo `Art.`**: la celda trae el
#: número pelado y, si lo tiene, su inciso — `4° d`, `78 Inc e)`, y con el
#: escaneo encima `6%”g` y `69`.
#:
#: Existe porque `CITATION_RE` **exige** el prefijo, así que esta columna
#: no resolvía nunca y la hoja quedaba fundada en lo que dijera la
#: reglamentación. El grado leído como dígito lo arregla `_readings`, que
#: ya lo hacía para la otra columna.
ARTICLE_CELL_RE = re.compile(
    r"""(\d{1,3})\s*[°ºo*%”?9'"\s]*["“']?\s*(?:Inc(?:iso)?\.?\s*,?\s*)?(ll|[a-zñ])?\)?""",
    re.IGNORECASE,
)

#: How a general sheet names the inciso **inside** the article, which is
#: the unit its licence actually is. Measured over the 24: eight print
#: one, and the spelling moves as everything in this column moves —
#: `Art. 78 Inc. a)`, `Art 78 inc. f`, `An. 77 Inc. a)`, and one trailing
#: a stray `0` from the scan.
#:
#: Two of the 24 print a **run** of them —`Art. 76 Incisos a) b) c) d)`,
#: `Art. 80 Incisos a) yb)`— and the plural deliberately does not match:
#: that sheet documents the whole enumeration, so grounding it in the
#: first item would answer with a quarter of what it says.
#:
#: The `\b` before the letter is what makes the plural miss, and it was
#: the real build that said so: without it `Inciso` matches and the `s`
#: of `Incisos` is read as the letter, so both sheets grounded in «Art.
#: 76° inciso s)» — a citation to an inciso that cannot exist. The test
#: that was supposed to pin this passed anyway, because the note it
#: asserted is the one the fallback writes.
#:
#: Separate from `CITATION_RE` and not an extension of it, because that
#: one is shared with the docente side, where `Inciso 1)`, `Inciso 2)`
#: and `Inciso 4)` appear on ten sheets and belong to **other decrees** —
#: 675/87, 395/88, 679/87 — not to the Regimen. Widening the shared
#: pattern would move 31 citations that all resolve today.
EPCAPP_CITATION_RE = re.compile(
    r"""\bA[rn][tl]?(?:[íi]culos?)?\.?,?\s*:?\s*(\d{1,3})"""
    r"""\s*[°ºo*%”?9'"\s]*(?:Inc(?:iso)?\.?\s*,?\s*\b(ll|[a-zñ])\)?)?""",
    re.IGNORECASE,
)

#: How a sheet of the escalafón general names its statute. Measured: all
#: **24** general sheets print `EPCAPP` under `REGLAMENTACION VIGENTE`,
#: usually beside `Ley 1974` and `Decreto 1853/58` — the statute, its law
#: number and its regulation, the same family.
EPCAPP_RE = re.compile(r"\bEPCAPP\b", re.IGNORECASE)

#: The chapter of the EPCAPP that holds the licences, read off its own
#: index. It is not decoration: the statute has 160 articles, so unlike
#: the Regimen's 17 **any** small number a scan produces resolves to
#: something. A licence sheet whose citation lands outside this chapter is
#: citing another law that the column lists after it — the measured case
#: is `... Art. 73 y 74 Ley 1159 Art. 42`, where 42 is an article of the
#: Ley 1159 and also, by coincidence, of the EPCAPP's chapter on rights.
LICENCES_CHAPTER = "VI"

#: How a licence names itself at the head of an index line.
HEADING = r"licencias?|justificaci[oó]n(?:es)?|franquicias?|no\s+c[oó]mputo"
HEADING_RE = re.compile(rf"\b(?:{HEADING})\b", re.IGNORECASE)

#: The index wraps its long lines and the OCR welds the pieces back in
#: the wrong order, so a name can carry a whole second row. Two shapes,
#: both measured over the 71 names: the escalafón of one row followed by
#: the heading of the next (3 names), and two headings with the escalafón
#: column lost between them (3 more).
#:
#: Length alone does not tell them apart — a sound name reaches 140
#: characters — and neither does the escalafón alone: `Justificación de
#: ausencia (Artículo 114 Estatuto del Docente)` is a name, not a weld.
WELDED_RE = re.compile(rf"\b(?:Docente|General|Ambos)\s+(?:{HEADING})\b", re.IGNORECASE)


def welded(name: str) -> bool:
    """Whether an index name is two rows the OCR read as one."""
    return bool(WELDED_RE.search(name)) or len(HEADING_RE.findall(name)) > 1


#: Las palabras que **toda** provisión del Régimen trae, y que por eso no
#: reconocen ninguna licencia en particular. Sin sacarlas, «licencia»
#: corrobora cualquier cosa contra cualquier cosa.
#:
#: Son las que la lista enumera y no una lista de parada general: medidas
#: sobre los 124 registros del Régimen, `licencia` aparece en 71 y
#: `agente` en 62, así que compartirlas no es evidencia de nada.
EVERYWHERE = frozenset(
    {
        "licencia", "licencias", "justificacion", "justificaciones",
        "agente", "agentes", "dias", "haberes", "goce", "personal",
        "articulo", "inciso", "incisos", "decreto", "regimen",
        "franquicias", "computo", "sera", "seran", "podra", "hasta",
        "cada", "anos",
    }
)


def content_words(text: str) -> frozenset[str]:
    """Con qué palabras un título de hoja y una provisión se reconocen.

    Sin tildes y de cuatro letras para arriba, que es lo que deja afuera
    `de`, `por`, `del`, `su` y `las` sin tener que enumerarlas, y sin las
    de `EVERYWHERE`, que están en casi todas.

    No es una medida de parecido y no se puede volver una: lo único que
    se le pregunta es si **comparten alguna**. Un puntaje de solapamiento
    sobre textos cortos ya se midió en este proyecto y dio 32 falsos
    positivos de 35 (regla 6bis); lo que acá funciona es que el Régimen
    **repite el nombre de la licencia** en el inciso que la concede —
    «matrimonio:», «razones particulares:», «para ausentarse del país
    acompañando a su cónyuge»— así que la pregunta es de presencia y no
    de grado.
    """
    plano = unicodedata.normalize("NFKD", text.lower())
    plano = "".join(c for c in plano if not unicodedata.combining(c))
    # `[a-z]` y no `[a-zñ]`: la clase tenía una `ñ` **inalcanzable**. El
    # `NFKD` de arriba la descompone en `n` + tilde combinante y la línea
    # siguiente tira la tilde, así que para cuando el regex mira ya no hay
    # ninguna `ñ` que ver — «acompañando» llega como «acompanando». No
    # cambiaba el resultado; afirmaba un cuidado que el código no tenía.
    return frozenset(
        w for w in re.findall(r"[a-z]+", plano) if len(w) >= 4 and w not in EVERYWHERE
    )


def _readings(article: int, inciso: str | None, last: int) -> list[tuple[int, str | None]]:
    """The ways a citation could be read, best first.

    One fallback, and it is measured rather than general: the decree has
    17 articles, so a citation naming 70 or 80 is the degree sign read as
    a digit and not an article that exists. Three of the 31 sheets need
    it — `Art 70 "k`, `Art. 79 ""`, `An. 80 ef` — and with it every one
    of the 31 resolves.
    """
    found = [(article, inciso)]
    if article > last:
        found.append((article // 10, inciso))
    return found


def _grounds(
    regimen: list[dict], licences: list[dict], nodes: dict[str, dict]
) -> tuple[list[Edge], list[str]]:
    """Each sheet joined to the provision it names as its own ground.

    This is what closes the gap between the two halves of the corpus:
    without it the decree and the Manual are separate islands, and a
    reader landing on `Art. 6° inc. h)` can reach its condition but
    never the sheet that says how to process it.

    The citation is **resolved against the corpus** rather than trusted:
    the scan offers several readings and only one of them names an
    article and inciso that exist. It is the same move as the épica 1
    invariant that resolves a regulation label against the incisos it
    claims — propose, then keep what the document confirms.
    """
    known = {
        (record["article"], record["inciso"]): provision_id(record)
        for record in regimen
        if record["article"] and record["nature"] == "norma"
    }
    # El texto de cada lectura posible, que es contra lo que se corrobora.
    # Va acá y no se vuelve a leer por hoja: son 124 registros contra 31
    # hojas.
    says = {
        (record["article"], record["inciso"]): record.get("text") or ""
        for record in regimen
        if record["article"] and record["nature"] == "norma"
    }
    if not known:
        return [], []
    last = max(article for article, _ in known)

    def nombrados(pattern: re.Pattern[str], text: str) -> list[tuple[int, str | None]]:
        return [
            (int(article), (inciso or "").lower() or None)
            for article, inciso in pattern.findall(" ".join(text.split()))
        ]

    def confirmada(propuestas: list[tuple[int, str | None]], title: str) -> str | None:
        """La primera lectura que el corpus confirma, o nada.

        **Con inciso antes que sin inciso**, y eso no es cosmético: el
        encabezado de un artículo sólo **anuncia** sus incisos y la
        licencia *es* el inciso, así que fundar una hoja en el lead manda
        a leer un texto que no tiene el plazo. El build ya reporta ese
        patrón como `suspect` cuando ocurre.

        `[!]` **Y existir no es ser correcto, que es el error que esta
        guarda paga.** La primera versión de esto aceptaba cualquier
        lectura que estuviera en `known`, y en una enumeración densa
        —el Art. 5° tiene incisos a..k y el 6° también— existir es casi
        gratis: la celda `ARTICULO` de `AUSENTARSE DEL PAIS ACOMPAÑANDO A
        SU CONYUGE` trae `5% j` del escaneo, `provision:ANEXO_II:5:j`
        existe, y es el **parto diferido**. La hoja quedó colgada de un
        texto de maternidad, y entonces «una maestra tuvo un bebé» dejó
        de llegar a `LICENCIA POR MATERNIDAD` y llegó a acompañar al
        cónyuge al exterior. Es la regla 3 otra vez —construir no falla
        nunca, buscar sí— con la existencia haciendo de falsa búsqueda.

        Así que una lectura **a nivel inciso** tiene que compartir una
        palabra con el título de la hoja, y un **encabezado de artículo**
        se acepta sin corroborar: un lead no habla de ninguna licencia,
        sólo las anuncia, así que no hay nada contra qué corroborarlo.
        Medido sobre las 31 hojas docentes que citan el decreto: 30
        corroboran y la única que no es exactamente esa. Un inciso
        equivocado es peor que un artículo grueso — el grueso manda a
        leer de más, el equivocado manda a leer otra cosa.
        """
        wanted = content_words(title)
        con_inciso = [p for p in propuestas if p[1]]
        for propuesta in [*con_inciso, *(p for p in propuestas if not p[1])]:
            for reading in _readings(*propuesta, last):
                if reading in known and (
                    reading[1] is None or wanted & content_words(says[reading])
                ):
                    return known[reading]
        return None

    edges: list[Edge] = []
    notes: list[str] = []
    for licence in licences:
        regla = " ".join((licence.get("regulation") or "").split())
        if not REGIMEN_RE.search(regla):
            continue
        sheet = sheet_id(licence["source"]["document"], licence["pdf_page"], licence["row"])
        # **La columna `ARTICULO` primero y `REGLAMENTACION VIGENTE` después.**
        #
        # `[!]` **Leer sólo la reglamentación fundaba la hoja en el artículo
        # que la condiciona y no en el que la concede.** El Manual tiene las
        # dos columnas y el Régimen está escrito así: el `Art. 6°` lista las
        # licencias con sus días y el `Art. 7°` es su reglamentación —con o
        # sin sueldo—. Las dos hojas de matrimonio traen `ARTICULO: 6° g` y
        # `REGLAMENTACION: Art. 7° "g"`, y quedaban fundadas en `7:g`, cuyo
        # texto completo son 98 caracteres que **no nombran ni un día**:
        #
        #     7° g)  «las licencias por matrimonio, del agente o de sus
        #             hijos, serán concedidas con goce de haberes.»
        #     6° g)  «matrimonio: — del agente: diez (10) días laborables.
        #                          — de sus hijos: dos (2) días laborables.»
        #
        # Lo encontró auditar los días contra el texto de la norma citada:
        # tres de los dieciocho casos que chequean días mandaban al directivo
        # a un artículo que no tiene el plazo. La respuesta era correcta —el
        # número sale de la tabulación del Manual— y la **cita** no.
        #
        # El orden no es una preferencia: `grounded_in` quiere decir «la
        # provisión que funda esta hoja», y la que funda es el artículo. La
        # reglamentación queda como respaldo para las hojas cuya columna
        # `ARTICULO` el escaneo dejó ilegible.
        del_articulo = nombrados(ARTICLE_CELL_RE, licence.get("article") or "")
        de_la_regla = nombrados(CITATION_RE, regla)
        # El número lo manda la columna `ARTICULO`; el inciso lo puede
        # aportar cualquiera de las dos. Es «proponer y quedarse con lo que
        # el documento confirma», que es el invariante de la épica ①: la
        # hoja de `MATRIMONIO DE HIJOS` trae `ARTICULO: 69` sin inciso y
        # `REGLAMENTACION: Art. 7° "g"`, y la lectura que el corpus confirma
        # es el `6° g)` — el que concede.
        incisos = [i for _, i in (*del_articulo, *de_la_regla) if i]
        propuestas = [
            (numero, inciso)
            for numero, propio in del_articulo
            for inciso in ([propio] if propio else incisos) or [None]
        ]
        title = licence["title"]
        provision = confirmada(propuestas, title) or confirmada(de_la_regla, title)
        if provision and sheet in nodes:
            edges.append(Edge("grounded_in", sheet, provision, "licencias.json"))
        elif sheet in nodes:
            # Reportado y no descartado en silencio (regla 10), por el
            # mismo canal que usa el lado general. Hoy la lista sale
            # vacía: las 31 hojas que citan el decreto resuelven. Si el
            # escaneo se rehace y una deja de resolver, esto lo dice en
            # vez de restar una arista sin que nadie la extrañe.
            notes.append(
                f"{sheet} cites «{regla[:60]}» and no reading of it names a "
                f"provision that speaks of «{title[:40]}»"
            )
    return edges, notes


def _epcapp_provisions(epcapp: list[dict], nodes: dict[str, dict]) -> None:
    """Each article of the EPCAPP as a node. No edges of its own.

    It returns nothing because there is nothing to return, and saying so
    in the signature is clearer than an empty list the caller adds to.
    The statute interleaves no regulation — measured: its nine mentions
    of «reglamentación» are all prose, and its own regulation lives in the
    three decrees of 1958-1960 appended after page 24, which `epcapp.py`
    leaves unread and says so — and it runs no `6° ↔ 7°` pairing to
    condition one article with another. So these nodes exist to be
    **landed on**:
    they are what gives the escalafón general a provision for a sheet to
    ground in, and a passage for the retriever to return that the graph
    can then walk from.
    """
    for record in epcapp:
        if record.get("article") and record["nature"] == "norma":
            nodes.setdefault(
                provision_id(record), _passage(record, record["article"], record.get("inciso"))
            )


def _articulated_provisions(articulated: list[dict], nodes: dict[str, dict]) -> None:
    """Each article of a parsed harvested norm as a node. No edges of its own.

    The same move as `_epcapp_provisions` and for the same reason: these
    exist to be **landed on**. The measurement that forced them is in
    `rag.ingestion.harvested` — asking «una maestra tuvo un bebé» ranks
    `Ley 2622` **first**, and the walk discarded it because a flat
    harvested page carries no article, so `node_of` gave it no node and
    the closure could not start.

    No edges, and that is a scoping decision with a measured
    consequence. Grounding a sheet in one of these would be an edge of
    kind `grounded_in`, and `cases_derived.jsonl` is built **from**
    `grounded_in`: adding one grows the derived control set, which
    invalidates a published comparison. Widening the gate for two correct
    edges already cost that once and was reverted. So the pilot adds
    reachable passages and moves no control.

    `[!]` **And the Manual's own sheet is not corrected by this.** The
    docente maternity sheet still tabulates ninety days; what this adds
    is the norm that says a hundred and twenty, citable, for the answer
    to show next to it. Deciding which of the two the system states is
    `#127` and is a decision for an author, not for a build pass.

    `[!]` **And these nodes are not reachable today, which is measured
    and not an oversight.** The retriever's `articuladas` layer is behind
    `ARTICULATED_LAYER`, **off by default**, because §M52's rule rejected
    it: 39/60 against 37/60, nothing gained and two cases lost to window
    displacement, and none of the 60 exercises the docente maternity
    sheet these would serve (§M71). So the nodes are built — the graph is
    the artefact that outlives the switch and `_conserved` counts them —
    and nothing retrieves a record that maps to them until the switch is
    on. A node nobody can enter is still the thing a closure walks
    *through*, which is why building them costs nothing and why they are
    not deleted.
    """
    for record in articulated:
        if record.get("article") and record["nature"] == "norma":
            nodes.setdefault(
                provision_id(record), _passage(record, record["article"], record.get("inciso"))
            )


#: Hojas cuya norma fue **derogada**, con la provisión de la norma que las
#: rige hoy. Una por línea, con su razón, y es **una afirmación de autor**:
#: la hoja no la cita.
#:
#: `[!]` **Por qué no sale del corpus.** La hoja docente de maternidad
#: tabula «PIAR Noventa (90) días» y su columna de reglamentación dice
#: `Ley 1492 Dto. 2907/83`, de 1983. El `Artículo 8°` de la `Ley 2622`
#: —6 de noviembre de 2008— dice «Derógase la Ley 1492», y su `Artículo
#: 2°` concede **ciento veinte (120) días**. Las dos cosas están en el
#: corpus; lo que no está en ninguna parte es la oración «entonces la
#: hoja se rige por la 2622». El vocabulario de aristas está cerrado y
#: **no tiene una arista de derogación** (`vocabulary.py:40-49`), así que
#: la única forma de decirlo es `grounded_in`, que afirma que la hoja se
#: funda en esa provisión. Eso lo firma una persona, no una pasada de
#: build, y por eso está acá arriba y no escondido en un `if`.
#:
#: `[!]` **Y no es lo mismo que leer la columna `ARTICULO`.** Esa hoja
#: dice `4° d` ahí, que es el `Art. 4° inciso d)` del Régimen —
#: «Maternidad: conforme a las leyes vigentes»—, y fundarla ahí sería
#: leer un campo que el corpus ya trae en vez de afirmar nada. Pero ese
#: artículo es un **puntero de seis palabras**: alcanza para llegar a la
#: hoja y entonces el sistema contesta los noventa días del Manual, que
#: son los superados. Las dos rutas son distintas y **esta elige citar la
#: ley en vigor**. La otra está medida en §M71 y cuesta 100 → 106 casos
#: del set derivado contra los 103 de ésta.
#: El `source` con que viajan estas aristas, para distinguirlas de las 48
#: que el Manual funda.
BY_DECLARATION = "kg/build.py:SUPERSEDED"


def from_documents(edge: Edge) -> bool:
    """Si esta arista salió de los documentos y no de una persona.

    `[!]` **Una función y no un `!=` repetido en cada consumidor, y la
    razón es que el repetido ya ocurrió.** La exclusión se escribió
    primero sólo en `evaluation.cases.build`, y `evaluation.sample.derived`
    —la otra noción de «derivado», que consumen seis scripts de medición—
    quedó contando la declarada: 39 casos donde debía haber 38. Es el
    `derived()` implementado dos veces, otra vez, y esta vez en el arreglo
    de otra cosa.

    Lo que la pregunta decide es si un muestreo puede usar esta arista
    como etiqueta. No puede: `SUPERSEDED` afirma lo que ningún campo del
    Manual dice, así que medir el sistema contra ella sería medirlo contra
    una etiqueta que él mismo trae puesta. La clausura **sí** la camina
    —`kg/query.py:53` la recorre en los dos sentidos— porque ahí la
    pregunta es otra: cómo se llega a la hoja, no con qué se puntúa.
    """
    return edge.source != BY_DECLARATION

SUPERSEDED: dict[str, tuple[str, str]] = {
    "sheet:Manual_de_procedimientos:64:0": (
        "provision:Ley_2622:2:-",
        "la Ley 1492 en que se funda fue derogada por el Art. 8° de la Ley 2622, "
        "cuyo Art. 2° concede 120 días contra los 90 que tabula el Manual",
    ),
}


def _superseded(nodes: dict[str, dict]) -> tuple[list[Edge], list[str]]:
    """Las hojas que `SUPERSEDED` vuelve a fundar, y lo que no pudo.

    Pasada aparte y no dentro de `_articulated_provisions`, que no
    construye ninguna arista a propósito: mezclarlas haría imposible
    testear esa propiedad y escondería la única afirmación de autor del
    build entre nodos derivados del corpus.

    **Los dos extremos se buscan en el grafo y no se construyen** (regla
    3): una arista a un nodo que no existe es una clausura que no camina
    y nada avisa. Lo que falta se reporta — es cómo se vería que alguien
    renombró una provisión o que la norma salió de
    `harvested.ARTICULATED` y sus nodos ya no se construyen.

    **Y la razón de cada una sale por `notes` en toda corrida**, no
    sólo cuando algo falla. Es la única afirmación que el build hace sin
    respaldo en el corpus, así que se anuncia: una razón que nadie
    imprime se puede vaciar y el grafo sigue saliendo igual (regla 2). El
    `source` de la arista dice dónde está declarada y no un archivo del
    corpus, porque de ahí no salió.
    """
    edges: list[Edge] = []
    notes: list[str] = []
    for sheet, (provision, why) in sorted(SUPERSEDED.items()):
        faltan = [name for name in (sheet, provision) if name not in nodes]
        if faltan:
            notes.append(
                f"declared in SUPERSEDED and the graph holds no {', '.join(faltan)} — "
                f"{sheet} stays grounded in nothing"
            )
            continue
        edges.append(Edge("grounded_in", sheet, provision, BY_DECLARATION))
        notes.append(f"{sheet} grounded in {provision} by declaration: {why}")
    return edges, notes


def _items_of(
    provision: str, known: dict[tuple[int, str | None], tuple[str, str | None]]
) -> tuple[int, int] | None:
    """The article this lead belongs to and how many items it enumerates.

    `None` unless `provision` is the **lead** of a run — the record with
    no inciso of an article that has them — which makes this the one
    place that decides it. The caller used to ask the same question by
    the id's suffix first, and a mutation run showed what two guards for
    one fact cost: neither of them could be killed, because removing
    either left the other answering.

    Read off the same dictionary the grounding resolves against, so it
    cannot drift from it: asking the records again would be a second
    source of truth for one fact.
    """
    for (article, inciso), (name, _) in known.items():
        if inciso is None and name == provision:
            count = sum(1 for number, letter in known if number == article and letter)
            return (article, count) if count else None
    return None


def _general_grounds(
    epcapp: list[dict], licences: list[dict], nodes: dict[str, dict]
) -> tuple[list[Edge], list[str]]:
    """Each general sheet joined to the EPCAPP article it names.

    The same move as `_grounds` on the docente side, with one addition
    the Regimen does not need. The Regimen has 17 articles, so a citation
    naming 70 is obviously a mis-scan; the EPCAPP has 160, so almost any
    number resolves to *something*. What tells a real citation from an
    imported one is the **chapter**: these are licence sheets, their
    articles live in `CAPITULO VI`, and a reading landing elsewhere is
    the column's next law — `... Art. 73 y 74 Ley 1159 Art. 42`.

    So a reading inside the chapter on licences is preferred, one outside
    it is accepted only when nothing better resolves, and every such
    fallback is returned to be reported. So is the opposite case: a sheet
    that names the statute and no article of it, which is **not** the same
    absence as `governs_for` reports. There the norm is missing from the
    corpus; here we hold it and the Manual did not say which article —
    measured, 7 of the 24 print only «EPCAPP Ley 1974 Decreto 1853/58».

    One edge per sheet, as on the docente side. The limit is shared and
    worth naming: a sheet citing `Art. 52 53 54 58 60` grounds in 52
    alone, so landing on `Art. 53` is a dead end even though a sheet
    names it. Measured, 4 of the 11 cited articles of the chapter are in
    that position.
    """
    known: dict[tuple[int, str | None], tuple[str, str | None]] = {
        (record["article"], record.get("inciso")): (provision_id(record), record.get("capitulo"))
        for record in epcapp
        if record.get("article") and record["nature"] == "norma"
    }
    if not known:
        return [], []
    last = max(article for article, _ in known)

    edges: list[Edge] = []
    notes: list[str] = []
    silent = 0
    for licence in licences:
        text = " ".join((licence.get("regulation") or "").split())
        if not EPCAPP_RE.search(text):
            continue
        sheet = sheet_id(licence["source"]["document"], licence["pdf_page"], licence["row"])
        if sheet not in nodes:
            continue
        resolved: list[tuple[str, str | None]] = []
        fell_back = False
        for cited, named in EPCAPP_CITATION_RE.findall(text):
            for reading in _readings(int(cited), (named or "").lower() or None, last):
                if reading in known:
                    resolved.append(known[reading])
                    break
                # The inciso is named and the parse does not have it: a
                # mis-scanned letter, or a line the read lost. The
                # article is the best true answer and the only one left,
                # so it is taken and said out loud — the alternative is a
                # sheet that reaches nothing and nobody notices.
                if reading[1] and (reading[0], None) in known:
                    notes.append(
                        f"{sheet} cites Art. {reading[0]}° inciso {reading[1]}), which the "
                        f"statute as read does not have — grounded in the article"
                    )
                    resolved.append(known[(reading[0], None)])
                    fell_back = True
                    break
        inside = [name for name, chapter in resolved if chapter == LICENCES_CHAPTER]
        if inside:
            edges.append(Edge("grounded_in", sheet, inside[0], "epcapp.json"))
            if not fell_back and (items := _items_of(inside[0], known)):
                # The sheet names the article of an enumeration — the two
                # that print `Incisos a) b) c) d)`— so it lands on the
                # lead, which announces the items without stating any of
                # them. Not an error and not silent either: it is the
                # ceiling of «one edge per sheet» for a sheet that really
                # documents four.
                notes.append(
                    f"{sheet} grounds in Art. {items[0]}°, whose {items[1]} incisos are "
                    "nodes of their own — the lead only announces them"
                )
        elif resolved:
            edges.append(Edge("grounded_in", sheet, resolved[0][0], "epcapp.json"))
            notes.append(
                f"{sheet} grounds outside CAPITULO {LICENCES_CHAPTER} — «{text[:60]}»"
            )
        else:
            silent += 1
    if silent:
        notes.append(
            f"{silent} general sheets name the EPCAPP and no article of it, so the statute "
            "is held and the provision still cannot be reached — measured, 7 of them print "
            "only «EPCAPP Ley 1974 Decreto 1853/58»"
        )
    return edges, notes


def _norms(licences: list[dict], harvested: list[dict], nodes: dict[str, dict]) -> list[Edge]:
    """Each sheet joined to the norms it names, and which of them rules.

    `held` is the field that matters. Measured on the committed graph,
    **29 of the 39 norms the sheets name are not in the corpus**, and 46
    of the 86 sheets have a ruling norm nobody can read. The system can still answer from
    the Manual's own tabulation — that is what the Manual is for — but
    it cannot check that the norm still says what the Manual says it
    says, and an answer that does not carry that distinction is claiming
    more than it knows.
    """
    # Lo que el corpus **tiene** son las normas que cualquiera de sus
    # capas declara, y no sólo la cosechada.
    #
    # `[!]` **Leer sólo la cosecha hacía que un documento parseado contara
    # como ausente.** El EPCAPP está en el corpus desde el principio —194
    # provisiones, su capítulo `LICENCIAS` incluido— y sus 28 pasajes
    # cosechados declaran `norm: None`, porque el nombre que la cosecha
    # les pone es el del archivo. Así que `Decreto 1853/58` —el decreto
    # que **aprueba** ese estatuto (`sources.EPCAPP`)— figuraba como no
    # tenido, y 22 hojas salían con la salvedad de vigencia de más.
    #
    # Y el Régimen y el Estatuto del Docente estaban tenidos **por
    # accidente**: su segunda copia vive en la cosecha (§M49, los 338
    # pasajes). El día que esa copia se saque, `held` se habría dado
    # vuelta en silencio para 34 hojas más. Declarar las fuentes lo vuelve
    # independiente de qué capa guarde el texto.
    corpus = {
        identity
        for declared in (
            *(str(record["norm"]) for record in harvested if record.get("norm")),
            *(source.enacted_by or source.norm for source in SOURCES),
        )
        for identity in read(declared)
    }

    edges: list[Edge] = []
    for licence in licences:
        named = read(licence.get("regulation") or "")
        if not named:
            continue
        sheet = sheet_id(licence["source"]["document"], licence["pdf_page"], licence["row"])
        if sheet not in nodes:
            continue
        ruling = rules(named)
        for identity in named:
            name = node_id("norm", identity.kind, identity.number, identity.year or "-")
            nodes.setdefault(
                name,
                {
                    "kind": "norm",
                    "citation": str(identity),
                    "rank": identity.rank,
                    "year": identity.year,
                    # Set membership, so the year has to match too:
                    # `Res. 1405/13` is not the `Res. 1405/88` that rules.
                    "held": identity in corpus,
                },
            )
            edges.append(
                Edge(
                    "governs_for",
                    sheet,
                    name,
                    "licencias.json",
                    nodes[sheet].get("escalafon"),
                )
            )
            if identity == ruling:
                nodes[sheet]["ruled_by"] = name
    return edges


def differs_between(graph: Graph, title: str) -> dict[str, dict[str, str]]:
    """Qué columnas cambian entre los dos escalafones, para esa licencia.

    Existe para que **preguntar el escalafón se pueda justificar en una
    línea** en vez de exigir un campo. Medido sobre `LICENCIA POR
    MATERNIDAD`: los días son los mismos —noventa— y lo que cambia es la
    antigüedad, «sin requisito» contra «diez meses continuos». Un sistema
    que pide el dato sin decir eso es un formulario; uno que lo dice está
    explicando por qué no puede contestar todavía.

    Devuelve columna → escalafón → valor, **solo** de las columnas que
    difieren. Las que coinciden no justifican la pregunta y nombrarlas
    sería ruido: §M16 midió que de 69 títulos solo 4 difieren en algo.

    Y solo mira las que **enuncian una regla de la norma**
    (`STATED_BY_THE_NORM`). Medido sobre `MATERNIDAD`, las doce difieren,
    pero diez de esas diferencias son el OCR —`code` da `244d1` contra
    `2273 Con sueldo 22731 | Sin sueldo`, `level` da `---`— y ofrecerlas
    como motivo sería justificar la pregunta con basura de escaneo.
    """
    said: dict[str, dict[str, str]] = {}
    wanted = licence_of(title)
    for node in graph.nodes.values():
        # Por licencia y no por cadena: la hoja docente de la misma
        # licencia puede venir con el paréntesis, y entonces buscar el
        # título exacto encuentra una sola y no hay nada que comparar —
        # la repregunta saldría sin poder decir qué cambia.
        if node.get("kind") != "sheet" or licence_of(node.get("title") or "") != wanted:
            continue
        if not (escalafon := node.get("escalafon")):
            continue
        for column in STATED_BY_THE_NORM:
            if value := node.get(column):
                said.setdefault(column, {}).setdefault(escalafon, str(value).strip())
    return {
        column: por_escalafon
        for column, por_escalafon in said.items()
        if len(por_escalafon) > 1 and len(set(por_escalafon.values())) > 1
    }
