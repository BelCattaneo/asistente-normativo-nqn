"""Inspect how a document splits into columns.

The ingestion pipeline has no user-facing output of its own, so this is
how a human checks that the detector did the right thing on a page before
trusting the records a parser builds from it.

    python -m rag.ingestion.cli show   data/raw/<file>.pdf
    python -m rag.ingestion.cli show   data/raw/<file>.pdf --page 9
    python -m rag.ingestion.cli verify data/raw/<file>.pdf
    python -m rag.ingestion.cli parse  data/raw/<regimen>.pdf --article 3
    python -m rag.ingestion.cli build                      # corpus -> data/processed
    python -m rag.ingestion.cli crops data/interim/<manual>.pdf   # carriles -> PNG
    python -m rag.ingestion.cli harvest                    # ~100 normas -> data/raw/rrhh
    python -m rag.ingestion.cli watch                      # novedades por sitemap
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from kg.build import sheet_id
from rag.ingestion import harvest as harvesting
from rag.ingestion import sources
from rag.ingestion.columns import PageColumns, split_document, split_page
from rag.ingestion.epcapp import parse_epcapp
from rag.ingestion.estatuto import parse_estatuto
from rag.ingestion.harvested import ARTICULATED, parse_harvested
from rag.ingestion.index_tematico import (
    Entry,
    contrast,
    cross_read,
    page_titles,
)
from rag.ingestion.record import (
    LICENCE_FIELDS,
    Catalogued,
    Findable,
    Licence,
    Procedure,
    Record,
    Source,
)
from rag.ingestion.regimen import ParseResult, parse_regimen
from rag.ingestion.swimlanes import crop_diagram, find_diagram, load_transcriptions
from rag.ingestion.tables import CANONICAL_HEADERS, REQUIRED, Table, merge, read_tables
from rag.ingestion.verify import Report, verify_document


def summarise(pages: list[PageColumns]) -> str:
    """One line per layout finding, plus the pages that need a human look."""
    split = [p for p in pages if p.is_split]
    flat = [p.number for p in pages if not p.is_split]
    lines = [
        f"{len(pages)} pages | {len(split)} two-column | {len(flat)} single-column",
    ]
    if split:
        xs = [p.gutter.x for p in split if p.gutter]
        widths = [p.gutter.width for p in split if p.gutter]
        lines.append(f"gutter x: {min(xs):.0f} to {max(xs):.0f}")
        lines.append(f"gutter width: {min(widths):.0f} to {max(widths):.0f}")
    if flat:
        shown = ", ".join(str(n) for n in flat[:20])
        more = f" (+{len(flat) - 20} more)" if len(flat) > 20 else ""
        lines.append(f"single-column pages: {shown}{more}")
    return "\n".join(lines)


def show_page(page: PageColumns, limit: int) -> str:
    """Both columns side by side, so a wrong split is obvious at a glance."""
    head = f"page {page.number}"
    if page.gutter:
        head += f" | gutter x={page.gutter.x:.0f} width={page.gutter.width:.0f}"
    else:
        head += " | single column"
    out = [head, ""]
    for label, lines in (("LEFT", page.left), ("RIGHT", page.right)):
        out.append(f"--- {label} ({len(lines)} lines)")
        for ln in lines[:limit]:
            out.append(f"    {ln.text[:92]}")
        if len(lines) > limit:
            out.append(f"    ... {len(lines) - limit} more")
        out.append("")
    return "\n".join(out)


def render_report(report: Report) -> str:
    """Counts first, then every finding grouped by check."""
    out = ["  ".join(f"{k}={v}" for k, v in report.counts.items()), ""]
    for check, why in report.skipped.items():
        out.append(f"!!! {check} DID NOT RUN — {why}")
    if report.skipped:
        out.append("")
    if report.ok:
        out.append("no findings" + (" among the checks that ran" if report.skipped else ""))
        return "\n".join(out)

    by_check: dict[str, list] = {}
    for f in report.findings:
        by_check.setdefault(f.check, []).append(f)

    for check, findings in by_check.items():
        out.append(f"--- {check} ({len(findings)})")
        for f in findings:
            where = f"p{f.page}: " if f.page else ""
            out.append(f"    {where}{f.detail}")
        out.append("")
    n = len(report.findings)
    plural = "" if n == 1 else "s"
    out.append(f"{n} finding{plural} — each is a parser miss or a defect in the source")
    return "\n".join(out)


def show_provisions(result: ParseResult, article: int | None) -> str:
    """One block per record, so a wrong split is obvious at a glance."""
    provisions = result.provisions
    chosen = [p for p in provisions if article is None or p.article == article]
    out = [
        f"{len(provisions)} records | "
        + f"{sum(1 for p in provisions if p.inciso)} incisos | "
        + f"{sum(1 for p in provisions if p.conflict)} conflicts",
        "",
    ]
    for orphan in result.unpaired:
        out.append(f"/!\\  regulation attached to no inciso: {orphan[:110]}")
    if result.unpaired:
        out.append("")
    for p in chosen:
        out.append(f"--- {p.citation}   page {p.page}   [{p.regulation_status}]")
        out.append(f"    norma: {p.text[:150]}")
        if p.regulation:
            out.append(f"    regl.: {p.regulation[:150]}")
        if p.conflict:
            out.append(f"    /!\\  {p.conflict}")
        out.append("")
    return "\n".join(out)


PROCESSED = Path("data/processed")


def build(out_dir: Path) -> str:
    """Parse the corpus and write one JSON file of records per document.

    Until this runs, the records exist only inside a process. The rest of
    the system — index, graph, evaluation — consumes this file, so the
    epic has delivered nothing until it is on disk.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []

    regimen = parse_regimen(sources.raw_path(sources.REGIMEN.document))
    records: list[Record] = [
        r for p in regimen.provisions for r in p.to_records(sources.REGIMEN, annex="ANEXO II")
    ]
    written.append(write_json(out_dir / "regimen.json", records))
    if regimen.unpaired:
        written.append(f"  /!\\ {len(regimen.unpaired)} regulation blocks attached to no inciso")

    articles = parse_estatuto(sources.raw_path(sources.ESTATUTO.document))
    estatuto = [r for a in articles for r in a.to_records(sources.ESTATUTO)]
    written.append(write_json(out_dir / "estatuto.json", estatuto))

    # The statute of the escalafón general. Read last and added late: it
    # arrived with the harvest of #58 and `sources.py` went on saying the
    # corpus did not hold it, which §M14 measured as 0 of its 24 sheets
    # grounded in any norm.
    reading = parse_epcapp(sources.raw_path(sources.EPCAPP.document))
    epcapp = [r for a in reading.articles for r in a.to_records(sources.EPCAPP)]
    written.append(write_json(out_dir / "epcapp.json", epcapp))
    if reading.appendix_from:
        written.append(
            f"  ... EPCAPP: pages {reading.appendix_from}+ hold decrees that regulate it, "
            "with their own numbering, and are not read"
        )
    written += [f"  /!\\ EPCAPP: {repair}" for repair in reading.repairs]
    # The index first, because it is what knows the thematic group of
    # each sheet, and the sheets carry it: the retriever filters on it
    # and the evaluation samples by it, and both read the corpus and not
    # the graph.
    catalogued, found = build_index(out_dir)
    written += build_manual(out_dir, _topics(catalogued))
    written += found
    written += build_harvested(out_dir)
    return "\n".join(written)


def _topics(catalogued: list[Catalogued]) -> dict[tuple[str, int], str]:
    """Each sheet's thematic group, where exactly one entry claims it.

    More than one is left out rather than picked from: the Manual prints
    a licence on several sheets and the index files it once, so two
    groups on one sheet means two entries matched it and only one can be
    right. Measured: 56 of the 86 sheets get a group, 3 are ambiguous
    and 27 are claimed by no entry at all.
    """
    claimed: dict[tuple[str, int], set[str]] = {}
    for entry in catalogued:
        if entry.located and entry.topic:
            claimed.setdefault((entry.volume, entry.pdf_page), set()).add(entry.topic)
    return {where: topics.pop() for where, topics in claimed.items() if len(topics) == 1}


def build_index(out_dir: Path) -> tuple[list[Catalogued], list[str]]:
    """The Manual's own index of licences, and the sheet each one lands on.

    It is the only inventory the corpus gives itself — the CPE tabulated
    which licences exist, under which escalafón and on which sheet — and
    it is the seed of the graph: each entry that lands on a page is an
    edge from the licence to the procedure that documents it.

    The index is read twice and crossed, because the two readings fail
    differently: the original scan keeps the page numbers the re-OCR
    loses, and the re-OCR reads the names the original mangles.

    Where an entry lands is decided by **matching its title against what
    each page calls itself**, never by arithmetic on the printed number.
    That distance is not constant — measured over volume II it drifts
    from 65 to 60 — and subtracting it misplaces 20 of the 76 entries,
    among them maternidad, adopción and matrimonio.
    """
    # The volume the index is printed in, and its first reading, taken
    # from the same table the tables are read from rather than named
    # again here: a second spelling of the path is one that can drift.
    reocred = next(r[0] for source, r in MANUAL_VOLUMES if source is sources.MANUAL_II)
    if not reocred.exists():
        return [], [f"  /!\\ {reocred.name} missing — run scripts/reocr_manual.sh"]

    # The first reading of each volume wins, as it does when the tables
    # are read. `|=` would let the last one overwrite the title text, and
    # which OCR pass names a sheet would then depend on tuple order.
    titles: dict[tuple[str, int], str] = {}
    for manual, readings in MANUAL_VOLUMES:
        for pdf in readings:
            if pdf.exists() and manual.volume:
                for number, title in page_titles(pdf).items():
                    titles.setdefault((manual.volume, number), title)

    entries = cross_read(sources.raw_path(sources.MANUAL_II.document), reocred)
    found = contrast(entries, titles, sources.escalafon)

    # The source is the volume that holds the **sheet**, not the one that
    # holds the index: the index is printed in tomo II and a third of
    # what it catalogues lives in tomo I, so citing the index's own
    # volume links a director to the wrong document at the right page —
    # which is worse than no link, because it opens.
    volumes = {source.volume: source for source, _ in MANUAL_VOLUMES}

    def record(entry: Entry, volume: str | None = None, page: int | None = None) -> Catalogued:
        return Catalogued(
            source=volumes.get(volume) or sources.MANUAL_II,
            name=entry.name,
            escalafon=entry.escalafon,
            topic=entry.topic,
            claimed_page=entry.printed_page,
            volume=volume,
            pdf_page=page,
            disagreement=entry.disagreement,
        )

    # One record per sheet and not per entry: the same licence is
    # documented on several — one per region and per escalafón — and
    # each of those is an edge of its own.
    catalogued = [record(m.entry, m.volume, m.page) for m in found.matched]
    catalogued += [record(e) for e in found.missing_table + found.unreadable]
    return catalogued, [write_json(out_dir / "indice.json", catalogued)] + [
        f"  {line}" for line in found.summary
    ]


def show_closure(node: str, as_diagram: bool = False) -> str:
    """What else necessarily applies, for a person auditing the graph.

    The graph is versioned to be read by eye, and reading a JSON of 294
    edges is not reading it. This answers the question the graph exists
    for, one node at a time.
    """
    from kg.build import load
    from kg.draw import draw
    from kg.query import closure

    graph = load()
    if node not in graph.nodes:
        near = [n for n in graph.nodes if node.lower() in n.lower()][:8]
        if not near:
            return f"no node {node!r}"
        return f"no node {node!r}\n  did you mean:\n    " + "\n    ".join(near)

    found = closure(graph, node)
    if as_diagram:
        return draw(graph, found)
    lines = [f"{node}  —  {'closes over both halves' if found.complete else 'INCOMPLETE'}"]
    for kind, reached in found.reached.items():
        lines.append(f"  {kind}")
        for other in reached:
            edge = found.why[other]
            lines.append(f"    {other:52} {edge.kind} {edge.source}")
    return "\n".join(lines)


def build_eval_set() -> str:
    """The evaluation set of épica ⑤, derived from the graph.

    Here rather than in a script of its own because it is part of the chain:
    it reads the graph, so it has to run after `graph`, and the Makefile
    enforces that.
    """
    from evaluation.cases import both_escalafones, build, save
    from kg.build import load

    graph = load()
    if not graph.nodes:
        return "graph missing — run `cli graph` first"
    return save(build(graph, ask_escalafon=both_escalafones(graph)))


def build_graph() -> str:
    """Join the corpus into the graph, and say what it could not join.

    Kept out of `build` on purpose: that one turns documents into
    records, this one turns records into relations, and a failure in
    either should not look like a failure in the other.
    """
    from kg.build import build as join
    from kg.build import save

    graph, findings = join()
    lines = [save(graph), f"  {' '.join(f'{k}={v}' for k, v in graph.by_kind.items())}"]
    if graph.orphans:
        lines.append(f"  {len(graph.orphans)} nodes no edge touches")
    # Each finding names what it is about and says its own kind. They
    # used to share a `not built` prefix, which read as if `governs_for`
    # had no edges when it has 137 and the shortfall is in what they can
    # be checked against.
    lines += [f"  /!\\ {finding}" for finding in findings]
    return "\n".join(lines)


def build_harvested(out_dir: Path) -> list[str]:
    """The hundred harvested norms, as one passage per page — and the few
    that `ARTICULATED` declares, a second time, parsed to the article.

    Flat **by default**, and that was the whole story until `#126`: the
    four documents that govern the POC's licences are worth reading
    closely, the other ninety-six are worth being findable. The measured
    cost of stopping there is that a flat page carries no article, so
    `node_of` gives it no node, the closure cannot start from it and the
    walk discards it. Measured with «una maestra tuvo un bebé», the four
    top passages of the window were harvested pages — `Ley 2622` first,
    which is exactly the right norm — and all four were dropped.

    So a declared few are parsed, and `articuladas.json` is the second
    file. Not in place of `cosechadas.json`: §M32's control arm **is**
    the flat representation, and `scripts/sweep.py` reads it with its own
    `keep`. Two representations of the same text is the condition `once`
    exists to handle, and it handles this one too.
    """
    manifest = HARVEST_DIR / "manifest.json"
    if not manifest.exists():
        return ["  /!\\ nothing harvested yet — run `cli harvest`"]

    passages, skipped = harvesting.ingest(HARVEST_DIR, Path("data/interim/rrhh"), manifest)
    named = sum(1 for p in passages if p.norm_declared)
    lines = [
        write_json(out_dir / "cosechadas.json", passages),
        f"  {named} of {len(passages)} passages under a named norm",
    ]
    lines += [f"  /!\\ {reason}" for reason in skipped]
    lines += build_articulated(out_dir, [p.model_dump(mode="json") for p in passages])
    return lines


def build_articulated(out_dir: Path, passages: list[dict]) -> list[str]:
    """The declared harvested norms, parsed to the article.

    Writes the file even when it comes back empty, because `load_corpus`
    **raises** on a layer whose file is absent: a corpus parsed before
    the harvest ran would otherwise leave the retriever unable to start
    rather than simply without those passages.

    And a declared norm the harvest does not hold is reported and not
    passed over. It is the one failure this cannot see by itself — the
    parser returning `[]` for a norm nobody cosechó looks exactly like a
    norm with no recognisable articles.

    Takes the passages as dicts, which is the shape they have on disk,
    so that a re-parse of `cosechadas.json` and this pass read the same
    thing.
    """
    provisions = parse_harvested(passages)
    found = {p.norm for p in provisions}
    lines = [write_json(out_dir / "articuladas.json", provisions)]
    if provisions:
        lines.append(
            f"  {len(provisions)} provisions from {len(found)} of the "
            f"{len(ARTICULATED)} declared norms"
        )
    lines += [
        f"  /!\\ {norm} is declared and the harvest holds no page of it"
        for norm in sorted(set(ARTICULATED) - found)
    ]
    return lines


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


def build_manual(out_dir: Path, topics: dict[tuple[str, int], str] | None = None) -> list[str]:
    """Turn the Manual's tables and diagrams into corpus.

    Until this runs they exist only inside whichever command built them,
    which left the volume holding the procedures — the half of the answer
    the decree does not give — parsed and outside the corpus.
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

    lines = [
        write_json(out_dir / "licencias.json", licences),
        write_json(out_dir / "procedimientos.json", procedures),
        write_json(out_dir / "hojas.json", as_findable(licences)),
    ]
    pending = sum(1 for p in procedures if not p.transcribed)
    lines.append(f"  {pending} procedures still untranscribed")
    lines += [f"  /!\\ held back — {reason}" for reason in held_back]
    return lines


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
    borraría cómo se obtuvo. Hoy **nada lo lee** (`#111`, `#106`).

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
DERIVED = ("citation", "link", "printed_page")


def write_json(path: Path, items: list) -> str:
    """Serialise records of any kind, and say what was written.

    `source` is kept rather than flattened so the file round-trips back
    into its model: an export that cannot be re-validated is a copy of
    the data with the contract stripped off.
    """
    payload = [
        {
            **item.model_dump(mode="json"),
            **{name: getattr(item, name) for name in DERIVED if hasattr(item, name)},
        }
        for item in items
    ]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    flagged = sum(1 for item in items if getattr(item, "conflict", None))
    suffix = f", {flagged} flagged" if flagged else ""
    return f"{path}: {len(payload)} records{suffix}"


def crops(pdf: Path, out_dir: Path) -> str:
    """Export every swimlane as an image, for a person to transcribe.

    The arrows are read by hand because nothing reads them reliably — the
    best published pipeline recovers 54.6% of edges on scans, and its
    errors are invented arrows. What a machine can do is find them all
    and cut them out, which is this.
    """
    import pdfplumber

    with pdfplumber.open(str(pdf)) as document:
        total = len(document.pages)

    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for page in range(1, total + 1):
        if find_diagram(pdf, page) is None:
            continue
        image = crop_diagram(pdf, page)
        path = out_dir / f"{pdf.stem}.p{page:03d}.png"
        image.save(path)
        written.append(path.name)
    return f"{len(written)} diagrams in {out_dir}\n  " + "\n  ".join(written)


HARVEST_DIR = Path("data/raw/rrhh")
SITEMAP_STATE = Path("data/interim/sitemap.json")


def run_harvest(destination: Path) -> str:
    documents = harvesting.catalogue()
    result = harvesting.download(documents, destination)
    harvesting.write_manifest(documents, destination / "manifest.json", result)
    topics = {d.topic for d in documents}
    lines = [
        f"{len(documents)} documents across {len(topics)} topics",
        f"  fetched {len(result['fetched'])} · already there {len(result['skipped'])}"
        f" · failed {len(result['failed'])}",
    ]
    lines += [f"  /!\\ {f['file']}: {f['error']}" for f in result["failed"]]
    return "\n".join(lines)


def run_watch(state: Path) -> str:
    """Compare the site against the last run, and record this one."""
    current = harvesting.sitemap_urls()
    if not state.exists():
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps(current, indent=1), encoding="utf-8")
        return f"{len(current)} urls recorded as the baseline; nothing to compare yet"

    previous = json.loads(state.read_text(encoding="utf-8"))
    changes = harvesting.changes_since(previous, current)
    state.write_text(json.dumps(current, indent=1), encoding="utf-8")
    lines = [
        f"{len(current)} urls | {len(changes['new'])} new · "
        f"{len(changes['changed'])} changed · {len(changes['gone'])} gone"
    ]
    for kind in ("new", "changed"):
        lines += [f"  {kind}: {url}" for url in changes[kind][:20]]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    show = sub.add_parser("show", help="how a document or page splits into columns")
    show.add_argument("pdf", type=Path)
    show.add_argument("--page", type=int, help="inspect a single 1-indexed page")
    show.add_argument("--lines", type=int, default=8, help="lines shown per column")

    check = sub.add_parser("verify", help="run the invariants over a document")
    check.add_argument("pdf", type=Path)

    made = sub.add_parser("build", help="parse the corpus into data/processed")
    made.add_argument("--out", type=Path, default=PROCESSED)

    grab = sub.add_parser("harvest", help="fetch the normativa the CPE index lists")
    grab.add_argument("--out", type=Path, default=HARVEST_DIR)

    watch = sub.add_parser("watch", help="report what the site published since last run")
    watch.add_argument("--state", type=Path, default=SITEMAP_STATE)

    joined = sub.add_parser("graph", help="join the corpus into the normative graph")
    joined.add_argument("--closure", help="instead, show what else applies given this node")
    joined.add_argument(
        "--mermaid", action="store_true", help="draw it: the shape of the graph, or a closure"
    )
    sub.add_parser("eval-set", help="derive the evaluation set of épica 5 from the graph")

    cut = sub.add_parser("crops", help="export the swimlane diagrams as images")
    cut.add_argument("pdf", type=Path)
    cut.add_argument("--out", type=Path, default=Path("data/interim/swimlanes"))

    parse = sub.add_parser("parse", help="one record per inciso of the Regimen")
    parse.add_argument("pdf", type=Path)
    parse.add_argument("--article", type=int, help="show only this article")

    args = parser.parse_args(argv)
    if args.command == "build":
        print(build(args.out))
        return 0

    if args.command == "eval-set":
        print(build_eval_set())
        return 0

    if args.command == "graph":
        if args.closure:
            print(show_closure(args.closure, args.mermaid))
        elif args.mermaid:
            from kg.build import load
            from kg.draw import shape

            print(shape(load()))
        else:
            print(build_graph())
        return 0

    if args.command == "harvest":
        print(run_harvest(args.out))
        return 0

    if args.command == "watch":
        print(run_watch(args.state))
        return 0

    if not args.pdf.exists():
        parser.error(f"{args.pdf} not found — run scripts/fetch_corpus.sh")

    if args.command == "crops":
        print(crops(args.pdf, args.out))
        return 0

    if args.command == "parse":
        print(show_provisions(parse_regimen(args.pdf), args.article))
        return 0

    if args.command == "verify":
        report = verify_document(args.pdf)
        print(render_report(report))
        # A non-zero exit lets CI fail on a regression without parsing text.
        return 0 if report.ok else 1

    if args.page:
        print(show_page(split_page(args.pdf, args.page), args.lines))
    else:
        print(summarise(split_document(args.pdf)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
