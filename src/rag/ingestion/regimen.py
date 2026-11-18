"""Parse the Regimen de Licencias into one record per inciso.

The unit is the inciso because **the unit of retrieval has to match the
unit of citation**. Retrieve half a page and the citation "Art. 3° inciso
h)" names something that does not exist as such in the document, which is
the one thing an assistant quoting regulation cannot do.

The page is laid out side by side: the decree on the left, the regulation
of the very inciso beside it on the right. Pairing is by vertical
position, and the label the right column carries is used to check that
pairing rather than to make it — see `Provision.conflict`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from rag.ingestion.columns import Line, PageColumns, split_document
from rag.ingestion.patterns import (  # noqa: I001
    ANNEX_RE,
    ARTICLE_RE,
    INCISO_RE,
    LABEL_RE,
    REGULATION_ITEM_RE,
    UNREGULATED_RE,
    squash,
)
from rag.ingestion.record import Record, RegulationStatus, Source
from rag.ingestion.sources import DOCUMENT_ESCALAFON

# Measured over the 60 labels of the document: the largest gap between an
# inciso and the regulation beside it is 0.5pt, and the nearest inciso
# always carries the letter the label names. Three is slack, not guesswork.
PAIRING_TOLERANCE = 3.0


@dataclass(frozen=True)
class Provision:
    """One inciso of the decree, with the regulation that applies to it.

    `article` and `inciso` come from the left column; `label_article` and
    `label_inciso` from the right. They normally agree, and where they do
    not the record says so instead of picking one.
    """

    article: int
    inciso: str | None
    text: str
    page: int
    regulation: str | None = None
    regulation_status: RegulationStatus = "unpaired"
    label_article: int | None = None
    label_inciso: str | None = None

    @property
    def conflict(self) -> str | None:
        """What the label claims, when it contradicts the layout.

        The Regimen has at least one: beside inciso i) of Art. 3° sits a
        regulation labelled `Art. 4°- inciso i)`, and Art. 4° has no
        inciso i). Picking the label files the text under the wrong
        article; picking the position in silence hides a defect in the
        source. So the record carries both and declares the disagreement.
        """
        if self.label_article is None:
            return None
        if self.label_article == self.article and self.label_inciso == self.inciso:
            return None
        return (
            f"la reglamentación de al lado dice "
            f"«Art. {self.label_article}°- inciso {self.label_inciso})»"
        )

    @property
    def citation(self) -> str:
        inciso = f" inciso {self.inciso})" if self.inciso else ""
        return f"Art. {self.article}°{inciso}"

    def to_records(self, source: Source, annex: str | None = None) -> list[Record]:
        """The citable passages this provision holds: one or two.

        Two when the inciso is regulated, because the decree text and the
        text of its regulation are different legal texts and an answer
        resting on the second has to be able to say which it used.
        """
        common = {
            "source": source,
            "escalafon": DOCUMENT_ESCALAFON.get(source.document),
            "annex": annex,
            "article": self.article,
            "inciso": self.inciso,
            "regulation_status": self.regulation_status,
            "pdf_page": self.page,
            "conflict": self.conflict,
        }
        records = [Record(nature="norma", text=self.text, **common)]
        if self.regulation:
            records.append(Record(nature="reglamentacion", text=self.regulation, **common))
        return records


@dataclass
class _Block:
    """Lines accumulating under one heading, from where it started."""

    top: float
    lines: list[str]
    page: int = 0

    @property
    def text(self) -> str:
        return squash(self.lines)


@dataclass(frozen=True)
class ParseResult:
    """The provisions, and the regulation that could not be attached to one.

    `unpaired` exists so that losing regulation text is impossible to do
    quietly. It is empty on the current corpus — all 60 blocks attach —
    and if it ever stops being empty that is a defect to look at, not a
    number to let slide.
    """

    provisions: list[Provision]
    unpaired: list[str]


def _normative_pages(pages: list[PageColumns]) -> list[PageColumns]:
    """The pages of the one annex that is a complete normative text.

    The Regimen is five annexes: ANEXO I is the Resolución 396 that
    approves it, ANEXO II is the decree itself, and III, 4 and 5 are
    excerpts of other laws and blank forms. Regulation labels are what
    tell them apart, so the annex is found rather than hardcoded.
    """
    segments: list[list[PageColumns]] = [[]]
    has_labels: list[bool] = [False]
    for page in pages:
        if any(ANNEX_RE.match(ln.text) for ln in (*page.left, *page.right)):
            segments.append([])
            has_labels.append(False)
        segments[-1].append(page)
        if any(LABEL_RE.match(ln.text) for ln in page.right):
            has_labels[-1] = True
    return [p for seg, labelled in zip(segments, has_labels, strict=True) if labelled for p in seg]


def _regulation_blocks(lines: tuple[Line, ...]) -> list[tuple[_Block, int, str]]:
    """Split the right column into blocks, each running label to label."""
    blocks: list[tuple[_Block, int, str]] = []
    current: _Block | None = None
    for line in lines:
        if match := LABEL_RE.match(line.text):
            current = _Block(line.top, [line.text])
            blocks.append((current, int(match.group(1)), match.group(2)))
        elif current is not None and not REGULATION_ITEM_RE.match(line.text):
            current.lines.append(line.text)
    return blocks


def _read_provisions(pages: list[PageColumns]) -> list[tuple[int, str | None, _Block]]:
    """Walk the left column, opening a block at each article and inciso."""
    provisions: list[tuple[int, str | None, _Block]] = []
    article: int | None = None
    block: _Block | None = None

    for page in pages:
        for line in page.left:
            if match := ARTICLE_RE.match(line.text):
                article = int(match.group(1))
                block = _Block(line.top, [line.text], page.number)
                provisions.append((article, None, block))
            elif (match := INCISO_RE.match(line.text)) and article is not None:
                block = _Block(line.top, [line.text], page.number)
                provisions.append((article, match.group(1), block))
            elif block is not None:
                # Text continues the open inciso, across the page break
                # if need be: an inciso that starts on page 9 and ends on
                # page 10 is still one provision.
                block.lines.append(line.text)
    return provisions


def _nearest_inciso(candidates: list[tuple[int, _Block]], top: float) -> int | None:
    """Index of the inciso on the same line, if one is close enough."""
    if not candidates:
        return None
    index, block = min(candidates, key=lambda c: abs(c[1].top - top))
    return index if abs(block.top - top) <= PAIRING_TOLERANCE else None


def _pair_regulations(
    pages: list[PageColumns],
    provisions: list[tuple[int, str | None, _Block]],
) -> tuple[dict[int, tuple[int, str, str]], list[str]]:
    """Attach each regulation block to the inciso beside it.

    Pairing is within a page and by vertical position: a label and the
    inciso it regulates sit on the same line. Anything that finds no
    inciso, or whose inciso already has one, comes back in the second
    list rather than disappearing.
    """
    by_page: dict[int, list[tuple[int, _Block]]] = {}
    for index, (_, inciso, blk) in enumerate(provisions):
        if inciso is not None:
            by_page.setdefault(blk.page, []).append((index, blk))

    paired: dict[int, tuple[int, str, str]] = {}
    unpaired: list[str] = []
    for page in pages:
        candidates = by_page.get(page.number, [])
        for blk, label_article, label_inciso in _regulation_blocks(page.right):
            index = _nearest_inciso(candidates, blk.top)
            if index is None or index in paired:
                # No inciso beside it, or that inciso already has its
                # regulation. Either way the text goes nowhere, so it is
                # reported instead of dropped.
                unpaired.append(blk.text)
            else:
                paired[index] = (label_article, label_inciso, blk.text)
    return paired, unpaired


def _build(
    provisions: list[tuple[int, str | None, _Block]],
    paired: dict[int, tuple[int, str, str]],
) -> list[Provision]:
    records = []
    for index, (article_number, inciso, blk) in enumerate(provisions):
        label = paired.get(index)
        if label is None:
            records.append(Provision(article_number, inciso, blk.text, blk.page))
            continue
        label_article, label_inciso, regulation = label
        unregulated = bool(UNREGULATED_RE.search(regulation))
        records.append(
            Provision(
                article=article_number,
                inciso=inciso,
                text=blk.text,
                page=blk.page,
                regulation=None if unregulated else regulation,
                regulation_status="unregulated" if unregulated else "regulated",
                label_article=label_article,
                label_inciso=label_inciso,
            )
        )
    return records


def parse_pages(pages: list[PageColumns]) -> ParseResult:
    """Parse already-split pages. Pure: no file access.

    Narrows to the normative annex itself, so a caller cannot get a
    plausible answer built from the annexes of excerpts by forgetting a
    step.
    """
    normative = _normative_pages(pages)
    provisions = _read_provisions(normative)
    paired, unpaired = _pair_regulations(normative, provisions)
    return ParseResult(_build(provisions, paired), unpaired)


def parse_regimen(pdf_path: Path | str) -> ParseResult:
    """One record per inciso of the decree, in reading order."""
    return parse_pages(split_document(pdf_path))
