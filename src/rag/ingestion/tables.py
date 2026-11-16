"""Rebuild the tables of the Manual from the lines drawn on the page.

The Manual is a scan: `pdfplumber` reports `lines=0, rects=0, images=1`
for every page, so its rules are pixels and nothing in the text layer
knows they exist. They are still there, and a scan of dark pixel runs
finds them exactly — thirteen verticals on page 43, which are the
boundaries of its twelve columns.

Clustering gaps in the text does not work here, and was tried: on page 43
the wrapped text of the cells, summed over the rows, covers every gap and
leaves no strip at all. The rules are the signal.

The grid is found per page rather than once per layout, because the same
table lands up to ten points away from page to page.
"""

from __future__ import annotations

import re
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
#
# Set at 0.55 and not higher because the bottom border fades in some
# scans: on pages 49 and 58 of volume II it covers 0.56 and 0.59, and at
# 0.6 the band stops at the header strip — 54 pixels tall, where every
# letter stroke then passes for a column rule and the page comes back
# with 33 of them.
FULL_WIDTH = 0.55

# Down the table's band, an internal rule is interrupted wherever a
# horizontal crosses it, so this is coverage and not an unbroken run.
# Swept over the twelve licence tables of volume I: 0.5 finds 7 to 12
# columns, 0.3 starts inventing them (up to 29). 0.4 is the widest value
# that never invents one.
FULL_HEIGHT = 0.4

# Rules are a few pixels thick, so neighbouring inked columns are one
# rule seen more than once.
RULE_MERGE = 3

# How much of a cell's width a horizontal rule has to cover to count as
# drawn across it. Measured on the two pages of tomo I whose template
# merges a cell down: a rule that is there covers 0.94 to 1.00 of the
# cell, one that is not covers 0.00. Faded borders read as low as 0.38,
# which is why this sits below them — a faded rule is still a rule, and
# calling it absent would merge two cells that the sheet keeps apart.
RULE_DRAWN = 0.3


@dataclass(frozen=True)
class Grid:
    """Cell boundaries of one table, in PDF points.

    `crossed` says, for each band between two rules, what fraction of
    the table's columns are actually drawn through it. It separates the
    table's own rows from the band below its last rule, which holds the
    footnotes and reaches down to the swimlane. Empty means nobody
    measured it, not that nothing crosses.

    `joined` says, for each cell, whether the rule above it is missing
    there — which is how the sheet writes a cell shared by two rows.
    Empty means the same thing: unmeasured, not unjoined.
    """

    columns: tuple[float, ...]
    rows: tuple[float, ...]
    crossed: tuple[float, ...] = ()
    joined: tuple[tuple[bool, ...], ...] = ()

    @property
    def shape(self) -> tuple[int, int]:
        return max(len(self.rows) - 1, 0), max(len(self.columns) - 1, 0)


# What the CPE tabulated in 1995. Verified on pages 39, 43, 64 and 72:
# every licence table in the Manual uses this same template, so a table
# that does not come back with this many columns lost some.
CANONICAL_HEADERS = (
    "ARTICULO",
    "CODIGO A INFORMAR",
    "NIVEL Y/O MODALIDAD",
    "SITUACION DE REVISTA",
    "REGLAMENTACION VIGENTE",
    "CANTIDAD DE DIAS",
    "DIAS HABILES O CORRIDOS",
    "ANTIGÜEDAD REQUERIDA",
    "QUE PASA SI SUPERA LOS DIAS PERMITIDOS",
    "DOCUMENTACION QUE AVALA",
    "CON O SIN SUELDO",
    "OBSERVACIONES",
)
CANONICAL_COLUMNS = len(CANONICAL_HEADERS)

# Columns a licence always answers. The others legitimately hold `---`:
# a licence may require no seniority and have no observations. But every
# one of them cites an article, carries a code, and either pays or does
# not — an empty cell in these three is text that was not read, and the
# last of them is the answer a school is asking for.
#
# Named rather than numbered so that reordering the template cannot
# quietly move the check onto a different column.
REQUIRED = ("ARTICULO", "CODIGO A INFORMAR", "CON O SIN SUELDO")
REQUIRED_COLUMNS = tuple(CANONICAL_HEADERS.index(name) for name in REQUIRED)

# Which row holds a licence is decided by what a licence always does:
# cite the norm that grants it. Recognising the header instead does not
# work — it sits on a grey screen and the OCR leaves it as
# `REGLAMENTACIÓN - VIGENTE DE DIAS HABILES`, too mangled to match
# reliably — while every data row opens with `Art.`, `Res.`, `Ley` or a
# decree.
CITES_NORM = re.compile(r"\b(Art|Res|Ley|Decreto|Dto)\b", re.IGNORECASE)

# Citing a norm is not enough on its own, because the page goes on citing
# norms below the table: most licences are followed by footnotes, and the
# band between the table's last rule and the swimlane's own strip sweeps
# them up as if they were a row. Two things tell that band from a row.
#
# A row of the table is crossed by the table's columns. Measured over the
# 91 bands the Manual admits: every licence row is crossed by at least
# 75% of them, and every band of footnotes by at most 30% — the rules
# stop where the table does.
MIN_COLUMNS_CROSSED = 0.5

# And a row of the table is as tall as a row of text. The header is
# inside the table and its columns cross it like any row; what it is not
# is tall. Measured: the one header the OCR mangles into something that
# cites a norm — page 60 of tomo I — is 12% of its table's tallest band,
# and the shortest real licence row is 36%.
MIN_RELATIVE_HEIGHT = 0.25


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
    def problems(self) -> tuple[str, ...]:
        """What this page, on its own, could not answer.

        The table's own account of itself, which is not the same as the
        verdict: whether a licence enters the corpus is settled where
        the cells read off the page by a person are known, and a row
        held back here can still be answered there. What does not change
        is the rule it came from — a column of text sitting in its
        neighbour reads as data and is wrong, so it is held back rather
        than entered.
        """
        return self.structural + tuple(
            f"row {number}: nothing read under {', '.join(missing)}"
            for number, missing in enumerate(self.unread)
            if missing
        )

    @property
    def structural(self) -> tuple[str, ...]:
        """What is wrong with the table as a table, before reading a row.

        Kept apart from the rest because the two cannot be answered the
        same way. A cell the scan lost can be read off the page by a
        person; a table whose rules were not all found cannot, because
        nobody knows which column the text in it belongs to.
        """
        found = []
        if not self.data_rows:
            found.append("no data row was read: there is nothing here to check")
        if not self.complete:
            found.append(
                f"{self.grid.shape[1]} columns, not {CANONICAL_COLUMNS}: "
                "some rule was not drawn clearly enough to be read"
            )
        return tuple(found)

    @property
    def unread(self) -> tuple[tuple[str, ...], ...]:
        """Per licence row, the columns a licence must answer and this one does not."""
        return tuple(
            tuple(
                CANONICAL_HEADERS[column]
                for column in REQUIRED_COLUMNS
                if column < len(row) and not row[column].strip()
            )
            for row in self.data_rows
        )

    @property
    def usable(self) -> bool:
        return not self.problems

    @property
    def data_rows(self) -> tuple[tuple[str, ...], ...]:
        """The rows that hold a licence, in the order the page prints them.

        A row is recognised by what it is, not by where it sits. Pages 40
        and 41 come back with a single row because the scan did not show
        the rule under their header, and dropping the first row regardless
        left those two with nothing to check — they passed every test by
        having no data at all.

        Three things have to hold at once, and each one was measured
        against a band that fails only it: the row cites the norm that
        grants the licence, the table's columns are drawn through it, and
        it is as tall as a row of text rather than a header strip.

        What nobody measured counts as sound. A grid built by hand
        carries no such reading, and refusing its rows would be inventing
        a failure out of an absence.
        """
        heights = self.band_heights
        tallest = max(heights, default=0.0)

        def is_row(band: int, row: tuple[str, ...]) -> bool:
            crossed = self.grid.crossed[band] if band < len(self.grid.crossed) else 1.0
            height = heights[band] if band < len(heights) else tallest
            return (
                _is_data(row)
                and crossed >= MIN_COLUMNS_CROSSED
                and (not tallest or height / tallest >= MIN_RELATIVE_HEIGHT)
            )

        return tuple(row for band, row in enumerate(self.cells) if is_row(band, row))

    @property
    def band_heights(self) -> tuple[float, ...]:
        """How tall each band between two rules is, in PDF points."""
        return tuple(
            bottom - top for top, bottom in zip(self.grid.rows, self.grid.rows[1:], strict=False)
        )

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


def merge(readings: list[Table]) -> Table:
    """One table out of several readings of the same page.

    The two OCR passes do not fail on the same cells: on page 54 of
    tomo I the default mode reads the code and loses whether the licence
    pays, and the single-block mode reads the pay and loses the code.
    Keeping whichever table passed the gate first threw away the half
    the other one had, and the page was held back although between them
    the two readings had read every cell.

    Merging is sound because the grid is detected from the rendered
    scan, not from the text layer, and re-OCRing replaces only the text:
    measured, all 85 tables of the Manual come back with a byte-identical
    grid under both modes, so cell (row, column) is the same box in both.

    Where both readings filled a cell the first one's text is kept. That
    is not a vote on spelling — the merge adds what a reading missed, it
    does not arbitrate between two readings of the same ink.
    """
    if not readings:
        raise ValueError("no readings to merge")
    first = readings[0]
    if any(other.grid != first.grid for other in readings):
        raise ValueError(
            f"page {first.page}: the readings disagree on the grid, "
            "so their cells are not the same boxes and cannot be merged"
        )

    cells = [list(row) for row in first.cells]
    spilled = list(first.spilled)
    for other in readings[1:]:
        for row, read in zip(cells, other.cells, strict=False):
            for column, cell in enumerate(read[: len(row)]):
                if not row[column].strip():
                    row[column] = cell
        spilled += [word for word in other.spilled if word not in spilled]

    return Table(
        page=first.page,
        grid=first.grid,
        cells=tuple(tuple(row) for row in cells),
        spilled=tuple(spilled),
    )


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
    return Grid(
        tuple(x * scale for x in columns),
        tuple(y * scale for y in rows),
        _crossings(image, rows, columns),
        _joins(image, rows, columns),
    )


def _crossings(image: Image.Image, rows: list[int], columns: list[int]) -> tuple[float, ...]:
    """How much of the table each band between two rules really carries.

    A rule drawn down the whole table crosses every one of its rows and
    stops at its last line, so counting how many of them reappear inside
    a band tells a row of the table from whatever the band below it
    happens to contain.
    """
    found = []
    for top, bottom in zip(rows, rows[1:], strict=False):
        inside = vertical_rules(image, top, bottom)
        hit = sum(1 for x in columns if any(abs(x - other) <= RULE_MERGE for other in inside))
        found.append(hit / len(columns))
    return tuple(found)


def _joins(image: Image.Image, rows: list[int], columns: list[int]) -> tuple[tuple[bool, ...], ...]:
    """Per band of the grid and per column, whether the rule above is missing there.

    That is how the template writes one cell shared by two rows: page 57
    of tomo I prints `4° a` once and rules the row below it only from the
    third column on, so the cell below is blank because nothing is
    written there and not because nothing was read. Measured there and on
    page 58: the dividing rule covers 0.00 of the first two columns and
    0.94 to 1.00 of the other ten.

    One entry per band and not per rule, so that it lines up with
    `Grid.crossed` and with the cells: the last rule is the table's foot
    and has no band under it.
    """
    ink = _ink(image)
    found = []
    for y in rows[:-1]:
        band = ink[max(y - RULE_MERGE, 0) : y + RULE_MERGE + 1]
        drawn = []
        for left, right in zip(columns, columns[1:], strict=False):
            inside = band[:, left + RULE_MERGE : right - RULE_MERGE]
            drawn.append(inside.size > 0 and bool(inside.any(axis=0).mean() >= RULE_DRAWN))
        found.append(tuple(not is_drawn for is_drawn in drawn))
    return tuple(found)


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
    cells, displaced = _share(cells, grid.joined)
    return Table(page_number, grid, cells, tuple(w.text for w in spilled) + displaced)


def _share(
    cells: tuple[tuple[str, ...], ...], joined: tuple[tuple[bool, ...], ...]
) -> tuple[tuple[tuple[str, ...], ...], tuple[str, ...]]:
    """Give every band of a cell shared with the row above its one text.

    The template merges ARTICULO and CODIGO across the situaciones de
    revista of one licence: page 57 of tomo I prints `4° a` once and
    rules the row below it only from the third column on. Cutting that
    cell at a rule that is not drawn makes a second, empty copy of it,
    and reading that as unread text held two correct pages back.

    The sheet writes a shared cell once, at the top, so the bands below
    take that text. What the scan read in them is a speck inside the
    same cell — page 56 of tomo I shows a `y` under a code of `2000` —
    and it comes back as displaced rather than being dropped, because
    quietly losing text is the failure this whole module is built
    against.
    """
    if not joined:
        return cells, ()
    shared: list[tuple[str, ...]] = []
    displaced: list[str] = []
    for number, row in enumerate(cells):
        above = shared[number - 1] if number else ()
        marks = joined[number] if number < len(joined) else ()
        kept = []
        for column, cell in enumerate(row):
            if column < len(marks) and marks[column] and column < len(above):
                displaced += cell.split()
                kept.append(above[column])
            else:
                kept.append(cell)
        shared.append(tuple(kept))
    return tuple(shared), tuple(displaced)


def _is_data(row: tuple[str, ...]) -> bool:
    """Whether a row holds a licence: every one of them cites its norm."""
    return bool(CITES_NORM.search(" ".join(row)))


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

    A page can also invent a great many at once, and then the proportion
    is the wrong question. Page 56 of tomo I comes back with twenty
    rules: the thirteen of the design, every one of them within 0.001 of
    where it belongs, and seven more bunched between 0.917 and 0.960 —
    the wrapped lines of a long observation, read as rules inside the
    last column. Only 0.65 of its rules are explained, so it failed and
    the page was held back. A shape that holds the whole design is
    therefore accepted on that ground instead: having all thirteen at the
    right relative positions is itself the evidence that this is the
    design, whatever else the scan drew inside a cell.
    """
    explained = sum(1 for position in shape if _near(position, template, slack))
    if explained >= len(shape) * agreement:
        return True
    return all(_near(position, shape, slack) for position in template)


def _near(position: float, known: tuple[float, ...], slack: float) -> bool:
    """Whether some rule of `known` sits where `position` does."""
    return any(abs(position - other) <= slack for other in known)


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
            columns = tuple(left + f * span for f in template)
            return Grid(columns, grid.rows, grid.crossed, _remap(grid, columns))
    return grid


def _remap(grid: Grid, columns: tuple[float, ...]) -> tuple[tuple[bool, ...], ...]:
    """Carry the shared cells onto a repaired set of columns.

    Which cells the template shares with the row above was read off the
    rules the scan showed, and a repair moves those rules: page 56 of
    tomo I is read with nineteen columns and restored to twelve. Each
    restored cell covers one or more of the gaps that were detected, and
    the rule above it is drawn either across the whole cell or across
    none of it, so the cell is shared exactly when every gap beneath it
    was. A cell that covers no detected gap is left unshared, which is
    the reading that cannot invent one.
    """
    if not grid.joined:
        return ()
    middles = [(a + b) / 2 for a, b in zip(grid.columns, grid.columns[1:], strict=False)]
    inside = [
        [gap for gap, middle in enumerate(middles) if left <= middle < right]
        for left, right in zip(columns, columns[1:], strict=False)
    ]
    # A gap with no reading leaves the cell unshared rather than passing
    # an empty `all()`, which would mark it shared on no evidence at all.
    return tuple(
        tuple(
            bool(covered) and all(gap < len(band) and band[gap] for gap in covered)
            for covered in inside
        )
        for band in grid.joined
    )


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
