"""Rebuild the tables of the Manual from the lines drawn on the page.

The Manual is a scan: `pdfplumber` reports `lines=0, rects=0, images=1`
for every page, so its rules are pixels and nothing in the text layer
knows they exist. They are still there, and a scan of dark pixel runs
finds them exactly — thirteen verticals on page 43, which are the twelve
boundaries of its eleven-column table.

Clustering gaps in the text does not work here, and was tried: on page 43
the wrapped text of the cells, summed over the rows, covers every gap and
leaves no strip at all. The rules are the signal.

The grid is found per page rather than once per layout, because the same
table lands up to ten points away from page to page.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pdfplumber
import pypdfium2
from PIL import Image

from rag.ingestion.columns import Word, group_lines, words_of

# Enough to resolve a printed rule without making the scan slow.
RENDER_DPI = 150

# Below this the pixel is ink. The scans are grey, not black.
INK = 140

# A table rule runs across the page; nothing else drawn on these pages
# does. Measured on page 43: its three horizontals cover 78%, 84% and
# 82% of the width, and the next widest thing is 51%.
FULL_WIDTH = 0.6

# Down the table's band, an internal rule is interrupted wherever a
# horizontal crosses it, so this is coverage and not an unbroken run.
# Swept over the twelve licence tables of volume I: 0.5 finds 7 to 12
# columns, 0.3 starts inventing them (up to 29). 0.4 is the widest value
# that never invents one.
FULL_HEIGHT = 0.4

# Rules are a few pixels thick, so neighbouring inked columns are one
# rule seen more than once.
RULE_MERGE = 3


@dataclass(frozen=True)
class Grid:
    """Cell boundaries of one table, in PDF points."""

    columns: tuple[float, ...]
    rows: tuple[float, ...]

    @property
    def shape(self) -> tuple[int, int]:
        return max(len(self.rows) - 1, 0), max(len(self.columns) - 1, 0)


# What the CPE tabulated in 1995. Verified on pages 39, 43, 64 and 72:
# every licence table in the Manual uses this same template, so a table
# that does not come back with this many columns lost some.
CANONICAL_COLUMNS = 12


@dataclass(frozen=True)
class Table:
    """A table read off a page, with the words that fell outside it.

    `spilled` is not decoration. A silent loss is the failure mode of
    every table extractor we measured, so the words that matched no cell
    are returned rather than dropped.
    """

    page: int
    grid: Grid
    cells: tuple[tuple[str, ...], ...]
    spilled: tuple[str, ...]

    @property
    def complete(self) -> bool:
        """Whether the grid holds the whole template.

        A short table is not a smaller table: it is this one with a rule
        the scan did not show, so some column's text sits in its
        neighbour. Reading that as data moves a licence's day count into
        the column beside it, which is worse than having no row at all —
        hence the rule that an incomplete table is held back for manual
        transcription rather than entered into the corpus.
        """
        return self.grid.shape[1] == CANONICAL_COLUMNS


def render(pdf_path: Path | str, page_number: int, dpi: int = RENDER_DPI) -> Image.Image:
    """One page as a greyscale image, 1-indexed."""
    document = pypdfium2.PdfDocument(str(pdf_path))
    try:
        return _image_of(document[page_number - 1], dpi)
    finally:
        document.close()


def _image_of(page: pypdfium2.PdfPage, dpi: int) -> Image.Image:
    return page.render(scale=dpi / 72).to_pil().convert("L")


def _grid_of(page: pypdfium2.PdfPage, dpi: int) -> Grid | None:
    """The cell boundaries of an already-open page."""
    image = _image_of(page, dpi)
    rows = horizontal_rules(image)
    if len(rows) < 2:
        return None
    columns = vertical_rules(image, rows[0], rows[-1])
    if len(columns) < 2:
        return None
    scale = 72 / dpi
    return Grid(tuple(x * scale for x in columns), tuple(y * scale for y in rows))


def _merge(positions: list[int], gap: int = RULE_MERGE) -> list[int]:
    """One centre per group of neighbouring positions: a rule is a few px thick."""
    groups: list[list[int]] = []
    for position in positions:
        if groups and position - groups[-1][-1] <= gap:
            groups[-1].append(position)
        else:
            groups.append([position])
    return [sum(group) // len(group) for group in groups]


def horizontal_rules(image: Image.Image, fraction: float = FULL_WIDTH) -> list[int]:
    """Rows of pixels that run across most of the page.

    These are the table's own rules. Nothing else on the page is that
    wide — the swimlane drawn below the table is a row of narrow boxes,
    so it contributes none and stays out of the grid.
    """
    ink = _ink(image)
    height, width = ink.shape
    return _merge(np.flatnonzero(ink.sum(axis=1) > width * fraction).tolist())


def vertical_rules(
    image: Image.Image, top: int, bottom: int, fraction: float = FULL_HEIGHT
) -> list[int]:
    """Columns of pixels inked down most of the table's own band.

    Measured by coverage rather than by an unbroken run: an internal rule
    is interrupted wherever it crosses a horizontal one, and asking for
    continuity finds only the outer borders.
    """
    if bottom <= top:
        return []
    band = _ink(image)[top:bottom]
    return _merge(np.flatnonzero(band.sum(axis=0) > (bottom - top) * fraction).tolist())


def _ink(image: Image.Image) -> np.ndarray:
    """Where the page is dark. The scans are grey, so the threshold is not zero."""
    return np.asarray(image) < INK


def find_grid(pdf_path: Path | str, page_number: int, dpi: int = RENDER_DPI) -> Grid | None:
    """The table's cell boundaries, in PDF points, or None if there is no table."""
    document = pypdfium2.PdfDocument(str(pdf_path))
    try:
        return _grid_of(document[page_number - 1], dpi)
    finally:
        document.close()


def _bucket(value: float, edges: tuple[float, ...]) -> int | None:
    """Which band of `edges` holds `value`, or None when it falls outside."""
    for index in range(len(edges) - 1):
        if edges[index] <= value < edges[index + 1]:
            return index
    return None


def read_table(pdf_path: Path | str, page_number: int, dpi: int = RENDER_DPI) -> Table | None:
    """Read one page's table, keeping whatever did not fit in a cell.

    Reads the page alone, so a table with rules the scan lost comes back
    short. Use `read_tables` to let the whole pages repair it.
    """
    grid = find_grid(pdf_path, page_number, dpi)
    if grid is None:
        return None
    with pdfplumber.open(str(pdf_path)) as document:
        return _read(document.pages[page_number - 1], page_number, grid)


def _read(page: pdfplumber.page.Page, page_number: int, grid: Grid) -> Table:
    words = words_of(page)

    rows, columns = grid.shape
    buckets: dict[tuple[int, int], list[Word]] = {}
    spilled: list[Word] = []
    for word in words:
        row = _bucket((word.top + word.bottom) / 2, grid.rows)
        column = _bucket((word.x0 + word.x1) / 2, grid.columns)
        if row is None or column is None:
            spilled.append(word)
        else:
            buckets.setdefault((row, column), []).append(word)

    cells = tuple(
        tuple(
            " ".join(line.text for line in group_lines(buckets.get((row, column), [])))
            for column in range(columns)
        )
        for row in range(rows)
    )
    return Table(page_number, grid, cells, tuple(w.text for w in spilled))


def _relative(columns: tuple[float, ...]) -> tuple[float, ...]:
    """Column positions as fractions of the table's own width."""
    left, right = columns[0], columns[-1]
    span = right - left
    return tuple((x - left) / span for x in columns) if span else ()


def templates(grids: list[Grid]) -> list[tuple[float, ...]]:
    """The column layouts the complete tables agree on, as fractions.

    The Manual prints one table design over and over, so a page that only
    shows eight rules is this design with four rules the scan lost — not
    a narrower table. Pages that do come back whole are the only source
    of truth for where the missing ones sat.

    More than one layout comes back because the Manual uses two: measured,
    their second rule falls at 0.070 and at 0.058 of the width.
    """
    found: list[tuple[float, ...]] = []
    for grid in grids:
        if len(grid.columns) - 1 != CANONICAL_COLUMNS:
            continue
        shape = _relative(grid.columns)
        if not any(_matches(shape, known) for known in found):
            found.append(shape)
    return found


def _matches(shape: tuple[float, ...], template: tuple[float, ...], slack: float = 0.02) -> bool:
    """Whether every rule of `shape` sits where `template` has one."""
    return len(shape) == len(template) and all(
        abs(a - b) <= slack for a, b in zip(shape, template, strict=True)
    )


def _fits(
    shape: tuple[float, ...],
    template: tuple[float, ...],
    slack: float = 0.02,
    agreement: float = 0.8,
) -> bool:
    """Whether `shape` is this template, read imperfectly.

    A scan loses rules and it also invents them — page 43 shows one at
    0.243 where the design has none, probably a column of text read as a
    line. Demanding that every rule be explained rejects that page
    outright; asking that most of them are lets the design correct both
    kinds of error, while a genuinely different table still fails.
    """
    explained = sum(
        1 for position in shape if any(abs(position - known) <= slack for known in template)
    )
    return explained >= len(shape) * agreement


def complete_with(grid: Grid, templates: list[tuple[float, ...]]) -> Grid:
    """Restore the rules the scan did not show, from a layout that fits.

    Only a template every detected rule already agrees with is used: if
    the page is some other table, its rules will not line up and it is
    returned untouched rather than forced into a shape it never had.
    """
    shape = _relative(grid.columns)
    if not shape:
        return grid
    left, span = grid.columns[0], grid.columns[-1] - grid.columns[0]
    for template in templates:
        if _fits(shape, template):
            return Grid(tuple(left + f * span for f in template), grid.rows)
    return grid


def read_tables(
    pdf_path: Path | str, pages: list[int], dpi: int = RENDER_DPI
) -> list[Table]:
    """Read several tables, letting the whole ones repair the damaged.

    Done over a document rather than a page because that is the only way
    the repair is possible: a page missing four rules has no way to know
    where they went, and a page that came back whole does. Each file is
    opened once for the same reason the splitter was changed to — a page
    is cheap and an open is not.
    """
    document = pypdfium2.PdfDocument(str(pdf_path))
    try:
        grids = {page: _grid_of(document[page - 1], dpi) for page in pages}
    finally:
        document.close()

    known = templates([grid for grid in grids.values() if grid])
    with pdfplumber.open(str(pdf_path)) as pages_of:
        return [
            _read(pages_of.pages[page - 1], page, complete_with(grid, known))
            for page, grid in grids.items()
            if grid is not None
        ]
