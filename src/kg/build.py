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
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from kg.vocabulary import UNPOPULATED, Edge, EdgeKind, node_id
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


@dataclass(frozen=True)
class Graph:
    """Nodes with their attributes, and the edges between them.

    A plain structure and not a `networkx` object on purpose: this is
    what gets serialised, diffed in git and read by a person. The
    `networkx` view is built from it when a query needs one.
    """

    nodes: dict[str, dict]
    edges: tuple[Edge, ...]

    def neighbours(self, node: str, kind: EdgeKind | None = None) -> tuple[str, ...]:
        """What this node reaches, in the order the edges were built."""
        return tuple(
            edge.end
            for edge in self.edges
            if edge.start == node and (kind is None or edge.kind == kind)
        )

    @property
    def by_kind(self) -> dict[str, int]:
        counted: dict[str, int] = defaultdict(int)
        for edge in self.edges:
            counted[edge.kind] += 1
        return dict(sorted(counted.items()))

    @property
    def orphans(self) -> tuple[str, ...]:
        """Nodes no edge touches.

        Not an error on its own — a harvested norm nothing cites yet is
        still worth finding — but a count that grows is the signature of
        a builder that stopped matching.
        """
        touched = {end for edge in self.edges for end in (edge.start, edge.end)}
        return tuple(sorted(set(self.nodes) - touched))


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

    built = {edge.kind for edge in edges}
    missing = [
        f"{kind}: {why}" for kind, why in UNPOPULATED.items() if kind not in built
    ]
    missing += [
        f"{kind}: declared but nothing was built"
        for kind in ("conditions", "regulates", "processed_by", "has_procedure", "supported_by")
        if kind not in built
    ]
    return Graph(nodes, tuple(edges)), missing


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
        granted = node_id("provision", record.get("annex") or "-", article, inciso or "-")
        if record["nature"] == "norma":
            nodes.setdefault(granted, _passage(record, article, inciso))
            if inciso:
                by_letter[article][inciso] = granted
            continue
        # The regulation is a passage of its own — a different legal text
        # with different force — so it is a node and not an attribute,
        # and the edge is what keeps the two together.
        regulating = f"{granted}:reglamentacion"
        nodes.setdefault(regulating, _passage(record, article, inciso))
        edges.append(Edge("regulates", regulating, granted, "regimen.json"))

    for letter, granting in by_letter.get(GRANTS, {}).items():
        if conditioning := by_letter.get(CONDITIONS, {}).get(letter):
            edges.append(Edge("conditions", granting, conditioning, "regimen.json"))
    return edges


def _passage(record: dict, article: int, inciso: str | None) -> dict:
    return {
        "kind": "provision",
        "nature": record["nature"],
        "article": article,
        "inciso": inciso,
        "annex": record.get("annex"),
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
    seen: dict[tuple[str, int], int] = defaultdict(int)

    for licence in licences:
        document, page = licence["source"]["document"], licence["pdf_page"]
        row = seen[(document, page)]
        seen[(document, page)] += 1
        sheet = node_id("sheet", Path(document).stem, page, row)
        nodes[sheet] = {
            "kind": "sheet",
            "title": licence["title"],
            "escalafon": escalafon(licence["source"].get("volume"), page),
            "code": licence["code"],
            "paid": licence["paid"],
            "days": licence["days"],
            "regulation": licence["regulation"],
            "citation": licence.get("citation"),
        }

        if (document, page) in drawn:
            procedure = node_id("procedure", Path(document).stem, page)
            nodes.setdefault(
                procedure,
                {
                    "kind": "procedure",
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
        key = (Path(licence["source"]["document"]).stem, licence["pdf_page"])
        rows[key].append(node_id("sheet", key[0], key[1], len(rows[key])))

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
        if not entry["pdf_page"]:
            continue
        stem = MANUAL_STEMS.get(entry["volume"])
        for sheet in rows.get((stem, entry["pdf_page"]), ()):
            edges.append(
                Edge("processed_by", licence, sheet, "indice.json", entry["escalafon"])
            )
    return edges


GRAPH = Path("data/graph/normativa.json")


def save(graph: Graph, path: Path = GRAPH) -> str:
    """Write the graph where git can keep it, and say what was written.

    Versioned, unlike the corpus, for the reason #19 gives: the graph's
    errors are silent — a missing edge makes the closure come back short
    and the verifier, which checks against the graph, cannot see it. A
    file in git is the only thing that makes a lost edge show up as a
    diff somebody reads.

    Sorted throughout and written with one node or edge per line, so
    that a diff shows the edge that changed and not a reflowed blob.
    """
    payload = {
        "nodes": dict(sorted(graph.nodes.items())),
        "edges": [
            {
                "kind": edge.kind,
                "start": edge.start,
                "end": edge.end,
                "source": edge.source,
                **({"escalafon": edge.escalafon} if edge.escalafon else {}),
            }
            for edge in sorted(graph.edges, key=lambda e: (e.kind, e.start, e.end))
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"{path}: {len(graph.nodes)} nodes, {len(graph.edges)} edges"


def load(path: Path = GRAPH) -> Graph:
    """Read back what `save` wrote, so a consumer need not rebuild it."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    return Graph(
        payload["nodes"],
        tuple(
            Edge(e["kind"], e["start"], e["end"], e["source"], e.get("escalafon"))
            for e in payload["edges"]
        ),
    )
