"""Column detection and splitting for the two-column source documents.

Both PDFs in the corpus are laid out in two columns at roughly the same
gutter position, but the two layouts mean opposite things:

- The Regimen is **side by side**: the left column carries the decree text
  and the right column carries the regulation of the very inciso next to
  it. Its columns must be *paired*.
- The Estatuto is a **newspaper-style flow**: the left column continues
  into the right one, mid-sentence. Its columns must be *concatenated*.

This module only locates the gutter and assigns text to a side. What the
two sides mean is the caller's problem, which is why the pairing and the
concatenation live elsewhere.

It splits a page in **two**, and says so rather than guessing when a page
is something else. A salary table is a grid, and the widest gap in a grid
is not a gutter: splitting there returns two halves of a table that read
as prose and are false. Those pages come back as `layout="grid"` for the
table reconstruction to handle.

The gutter is found as the widest vertical strip that **no word crosses**,
rather than as a gap between word start positions. A strip no glyph spans
is what a human reads as a column separator, and it stays correct when one
column is ragged or mostly empty.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pdfplumber

# A gutter narrower than this is more likely to be word spacing than a
# column separator. Measured: 16pt in the Regimen, 42-61pt in the Estatuto.
MIN_GUTTER_WIDTH = 8.0

# Words on the same line rarely differ in `top` by more than a few points.
LINE_TOLERANCE = 3.0

# A side holding fewer words than this is page furniture, not a column: a
# page number alone on the right would otherwise pass as a second column.
MIN_COLUMN_WORDS = 3

# A column is a stack of lines, not a fragment of one. A letter-spaced
# title like `A N E X O II` has gaps wide enough to look like a gutter,
# and splitting it loses the heading entirely. Measured: that title is the
# only place in either document where a side holds a single line.
MIN_COLUMN_LINES = 2

# This module splits a page in two. A salary table is a grid, and the
# widest gap in a grid is not a gutter — splitting there yields two halves
# of a table, which reads as prose and is false. Measured over both
# documents, a page has 0, 1, 2, 4, 5 or 9 strips that split text and
# never 3: one or two are a layout, four or more are a grid.
MAX_COLUMN_GAPS = 3

# The same gutter measures 420 on one page and 422 on the next, so
# positions this close are the one layout seen twice.
GUTTER_AGREEMENT = 6.0

Layout = Literal["single-column", "two-column", "grid"]


@dataclass(frozen=True)
class Word:
    """A single word with its bounding box, in PDF points."""

    text: str
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass(frozen=True)
class Line:
    """Words sharing a baseline, left to right."""

    words: tuple[Word, ...]

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def x0(self) -> float:
        return min(w.x0 for w in self.words)

    @property
    def x1(self) -> float:
        return max(w.x1 for w in self.words)

    @property
    def top(self) -> float:
        return min(w.top for w in self.words)


@dataclass(frozen=True)
class Gutter:
    """A vertical strip no word crosses.

    `width` is what tells a real column separator from a coincidental gap,
    so callers can decide whether to trust it.
    """

    x: float
    width: float


@dataclass(frozen=True)
class PageColumns:
    """One page split into sides. `gutter` is None unless `layout` is two-column.

    `layout` separates the two reasons a page comes back unsplit, which a
    caller must not confuse: a single column can be read top to bottom,
    while a grid cannot — reading a table linearly is what destroyed the
    Manual, and a caller that treats the two alike repeats that.
    """

    number: int
    left: tuple[Line, ...]
    right: tuple[Line, ...]
    gutter: Gutter | None
    layout: Layout = "single-column"

    @property
    def is_split(self) -> bool:
        return self.gutter is not None


def words_of(page: pdfplumber.page.Page) -> list[Word]:
    """Extract the words of an already-open page."""
    return [
        Word(w["text"], w["x0"], w["x1"], w["top"], w["bottom"]) for w in page.extract_words()
    ]


def read_words(pdf_path: Path | str, page_number: int) -> tuple[list[Word], float]:
    """Return the words of a 1-indexed page, plus the page width."""
    with pdfplumber.open(str(pdf_path)) as pdf:
        page = pdf.pages[page_number - 1]
        return words_of(page), float(page.width)


def assign_sides(words: list[Word], gutter: Gutter) -> tuple[list[Word], list[Word]]:
    """Assign each word to one side of the gutter.

    Every word lands on exactly one side: a word that straddles the gutter
    would mean the gutter is wrong, and dropping it would silently lose
    text, so it falls back to its midpoint instead.
    """
    left: list[Word] = []
    right: list[Word] = []
    for w in words:
        if w.x1 <= gutter.x:
            left.append(w)
        elif w.x0 >= gutter.x:
            right.append(w)
        elif (w.x0 + w.x1) / 2 < gutter.x:
            left.append(w)
        else:
            right.append(w)
    return left, right


def valid_gutters(
    words: list[Word],
    page_width: float,
    *,
    min_width: float = MIN_GUTTER_WIDTH,
    min_words: int = MIN_COLUMN_WORDS,
) -> list[Gutter]:
    """Every vertical strip that no word crosses and that splits text, widest first.

    A strip counts only when both sides hold at least `min_words` words
    spread over at least `MIN_COLUMN_LINES` lines.
    The margins are empty strips too, and wider than the real gutter, but
    they never survive that check: everything lands on one side of a
    margin. That is why there is no restriction on where a strip may sit,
    which matters because the Regimen also carries a marginal-reference
    layout whose gutter sits far off centre.

    How many come back is what tells a layout from a grid, so the count
    matters as much as the first element.
    """
    if not words:
        return []

    crossed = bytearray(int(page_width) + 1)
    for w in words:
        start = max(int(w.x0), 0)
        end = min(int(w.x1) + 1, len(crossed))
        for x in range(start, end):
            crossed[x] = 1

    runs: list[tuple[int, int]] = []
    run_start = None
    for i, busy in enumerate([*crossed, 1]):
        if not busy:
            if run_start is None:
                run_start = i
        elif run_start is not None:
            runs.append((run_start, i - run_start))
            run_start = None

    # A page with one empty column also has a wide empty strip, and calling
    # that a gutter is how a single-column page gets split — which silently
    # moves its only line to the wrong side. Requiring text on both sides
    # is what rules those out.
    found: list[Gutter] = []
    for start, length in sorted(runs, key=lambda r: -r[1]):
        if length < min_width:
            break
        candidate = Gutter(x=start + length / 2, width=float(length))
        left, right = assign_sides(words, candidate)
        if len(left) < min_words or len(right) < min_words:
            continue
        if min(len(group_lines(left)), len(group_lines(right))) < MIN_COLUMN_LINES:
            continue
        found.append(candidate)
    return found


def find_gutter(
    words: list[Word],
    page_width: float,
    *,
    min_width: float = MIN_GUTTER_WIDTH,
    min_words: int = MIN_COLUMN_WORDS,
) -> Gutter | None:
    """The one gutter of a two-column page, or None.

    None covers both a single column and a grid; `split_words` keeps them
    apart in `layout`, because only one of the two can be read linearly.

    Known limitation: a title page whose few words happen to fall on both
    sides can still pass. Callers that care must strip page furniture —
    running heads and page numbers — which they need to do anyway to keep
    it out of the article text.
    """
    gutters = valid_gutters(words, page_width, min_width=min_width, min_words=min_words)
    if not gutters or len(gutters) >= MAX_COLUMN_GAPS:
        return None
    return gutters[0]


def group_lines(words: list[Word], *, tolerance: float = LINE_TOLERANCE) -> list[Line]:
    """Group words into lines by vertical position, each sorted left to right."""
    lines: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w.top, w.x0)):
        if lines and abs(lines[-1][0].top - w.top) <= tolerance:
            lines[-1].append(w)
        else:
            lines.append([w])
    return [Line(tuple(sorted(group, key=lambda w: w.x0))) for group in lines]


def split_words(words: list[Word], page_width: float, number: int) -> PageColumns:
    """Split one page's words into columns. Pure: no file access.

    When no gutter is found the page is returned whole on the left, so a
    caller that ignores `gutter` still sees every word exactly once.
    """
    gutters = valid_gutters(words, page_width)

    if len(gutters) >= MAX_COLUMN_GAPS:
        # A grid. Everything comes back on the left so nothing is lost, but
        # `layout` warns that reading it in order is meaningless.
        return PageColumns(number, tuple(group_lines(words)), (), None, "grid")

    if not gutters:
        return PageColumns(number, tuple(group_lines(words)), (), None, "single-column")

    gutter = gutters[0]
    left, right = assign_sides(words, gutter)
    return PageColumns(
        number,
        tuple(group_lines(left)),
        tuple(group_lines(right)),
        gutter,
        "two-column",
    )


def split_page(pdf_path: Path | str, page_number: int) -> PageColumns:
    """Split one 1-indexed page of a document."""
    words, page_width = read_words(pdf_path, page_number)
    return split_words(words, page_width, page_number)


def _shared_gutter(pages: list[PageColumns]) -> Gutter | None:
    """The gutter the document agrees on, if most split pages share one.

    A document is laid out once, not page by page, so knowing where its
    gutter sits lets a page that cannot find its own inherit it.

    Positions are clustered rather than compared exactly: the same gutter
    measures 420 on one page and 422 on the next. And the Regimen holds
    two layouts — the decree beside its regulation, and a narrow column of
    marginal references — so only a clear majority counts as agreement.
    """
    found = [p.gutter for p in pages if p.gutter]
    if len(found) < 3:
        return None

    positions = sorted(g.x for g in found)
    best: list[float] = []
    for centre in positions:
        cluster = [x for x in positions if abs(x - centre) <= GUTTER_AGREEMENT]
        if len(cluster) > len(best):
            best = cluster
    if len(best) <= len(found) / 2:
        return None

    middle = best[len(best) // 2]
    widths = [g.width for g in found if abs(g.x - middle) <= GUTTER_AGREEMENT]
    return Gutter(x=middle, width=min(widths))


def split_document(pdf_path: Path | str) -> list[PageColumns]:
    """Split every page, opening the document once.

    A page whose heading runs across the gutter cannot find it on its own
    — the heading crosses every strip — and handing that page back as a
    single column merges the decree with its regulation into text that
    exists nowhere. So pages that find nothing are offered the gutter the
    rest of the document agrees on, and keep it only if it splits them
    into two real columns.
    """
    with pdfplumber.open(str(pdf_path)) as pdf:
        words = [words_of(page) for page in pdf.pages]
        widths = [float(page.width) for page in pdf.pages]
    pages = [
        split_words(page_words, width, number)
        for number, (page_words, width) in enumerate(zip(words, widths, strict=True), start=1)
    ]
    return inherit_gutter(pages, words)


def inherit_gutter(pages: list[PageColumns], words: list[list[Word]]) -> list[PageColumns]:
    """Offer the document's own gutter to the pages that found none. Pure.

    Separate from `split_document` so that anything else reading the same
    document reaches the same split. The verifier used to run its
    invariants page by page, which left it checking 43 two-column pages
    of the Regimen where the parser reads 58 — certifying a split that
    nothing downstream used.
    """
    shared = _shared_gutter(pages)
    if shared is None:
        return pages
    return [
        _retry_with(page, shared, page_words) if page.layout == "single-column" else page
        for page, page_words in zip(pages, words, strict=True)
    ]


def _retry_with(page: PageColumns, gutter: Gutter, words: list[Word]) -> PageColumns:
    """Apply the document's gutter, keeping it only if it really splits."""
    left, right = assign_sides(words, gutter)
    left_lines, right_lines = group_lines(left), group_lines(right)
    if (
        len(left) < MIN_COLUMN_WORDS
        or len(right) < MIN_COLUMN_WORDS
        or min(len(left_lines), len(right_lines)) < MIN_COLUMN_LINES
    ):
        return page
    return PageColumns(page.number, tuple(left_lines), tuple(right_lines), gutter, "two-column")
