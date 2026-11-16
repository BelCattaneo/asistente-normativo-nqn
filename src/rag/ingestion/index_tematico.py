"""The Manual's thematic index, and what it is worth as ground truth.

Volume II lists every licence with its escalafón and the page of its
procedure. It is the **only** index the corpus has — neither the Regimen
nor the Estatuto carries one, and what looks like one in the Regimen's
annexes is a stack of blank forms. So it is the one place that says what
the Manual *should* contain, which makes it the reference the extracted
tables are checked against.

It is read **twice**, from the original scan and from the re-OCRed copy,
because the two fail differently and that is what makes the agreement
worth something. Measured over the five entries where they disagree: the
re-OCR reads words better (`LICENCL4S POR ENFEmfEDAD` becomes `LICENCIAS
POR ENFERMEDAD`) and digits worse (`53` as `33`, `91` as `9]`). Taking
either alone imports its own blind spot; taking both leaves the
disagreements visible.
"""

from __future__ import annotations

import re
import subprocess
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# `<name>   <escalafón>   <page>`, with the columns set apart by runs of
# spaces. Names wrap over several lines and only the last carries the
# other two fields.
ENTRY_RE = re.compile(
    r"^(?P<name>.{8,80}?)\s{2,}(?P<escalafon>Docente|General|Ambos)\s+(?P<page>\S+)\s*$"
)

# Group headings are printed in capitals and carry no escalafón.
GROUP_RE = re.compile(r"^[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ\s,/()-]{10,}$")


# Where the index is printed in volume II.
INDEX_PAGES = (78, 82)


@dataclass(frozen=True)
class Entry:
    """One licence the Manual says it documents, and where."""

    name: str
    escalafon: str
    printed_page: int | None
    topic: str | None = None
    disagreement: str | None = None



def layout_text(pdf_path: Path | str, first: int = 1, last: int | None = None) -> str:
    """Page text with its columns preserved, read by poppler.

    Public, and depended on by the harvest, the sources and the command
    line as well as by this module: how the package gets text out of a
    PDF is not private to the thematic index.

    `pdfplumber` is used everywhere else in this package and would avoid
    a subprocess, but it is measurably worse here: its `layout=True`
    reading of this index yields 51 entries where `pdftotext -layout`
    yields 76. The index is the corpus's only ground truth, so the
    consistency is not worth a third of it.
    """
    page_range = ["-f", str(first)] + (["-l", str(last)] if last else [])
    return subprocess.run(
        ["pdftotext", "-layout", *page_range, str(pdf_path), "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def _page_number(raw: str) -> int | None:
    """The page an entry cites, or None when the scan left it unreadable.

    `54/5`, `SY5` and `57'8` all appear. A number that cannot be read is
    not guessed at: the entry keeps its name and says it has no page.
    """
    digits = re.fullmatch(r"(\d{1,3})", raw.strip())
    return int(digits.group(1)) if digits else None


def read_index(
    pdf_path: Path | str, first: int = INDEX_PAGES[0], last: int = INDEX_PAGES[1]
) -> list[Entry]:
    """Every entry of the index, in order, from one reading of the file."""
    entries: list[Entry] = []
    topic: str | None = None
    continuation = ""
    for line in layout_text(pdf_path, first, last).split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        if match := ENTRY_RE.match(stripped):
            name = match.group("name").strip()
            if continuation and name[:1].islower():
                # A long name wraps, and only its last line carries the
                # escalafón and the page. Read on its own it looks like a
                # licence called `apoderados de lista`, which the index
                # does not list and no page holds.
                name = f"{continuation} {name}"
                continuation = ""
            entries.append(
                Entry(
                    name=name,
                    escalafon=match.group("escalafon"),
                    printed_page=_page_number(match.group("page")),
                    topic=topic,
                )
            )
        elif GROUP_RE.match(stripped):
            topic = stripped
            continuation = ""
        elif len(stripped) > 15:
            continuation = f"{continuation} {stripped}".strip()[-120:]
    return entries


def _key(name: str) -> str:
    """A name reduced to what both readings agree on.

    Compared loosely because the whole reason for reading twice is that
    the two spell things differently.
    """
    return re.sub(r"[^a-z]", "", name.lower())[:28]


def cross_read(original: Path | str, reocred: Path | str) -> list[Entry]:
    """Read the index from both scans and keep the disagreements visible.

    The name is taken from the re-OCRed reading and the page from the
    original, which is where each is the stronger of the two. Where they
    give different pages the entry says so rather than silently choosing,
    because a wrong page sends the check looking at another licence.
    """
    by_key = {_key(entry.name): entry for entry in read_index(original)}
    merged: list[Entry] = []
    for entry in read_index(reocred):
        other = by_key.get(_key(entry.name))
        if other is None:
            merged.append(entry)
            continue
        disagreement = None
        page = entry.printed_page
        if other.printed_page != entry.printed_page:
            disagreement = (
                f"page read as {entry.printed_page} and as {other.printed_page}; "
                "kept the original scan's, which reads digits better"
            )
            page = other.printed_page
        merged.append(
            Entry(entry.name, entry.escalafon, page, entry.topic, disagreement)
        )
    return merged


STOPWORDS = frozenset(
    {"licencia", "licencias", "justificacion", "por", "para", "del", "los", "las",
     "con", "sin", "que", "sea", "una", "sus", "este", "esta", "docente", "general",
     "ley", "decreto", "cuando", "haber", "sido", "ser"}
)


def title_words(text: str) -> frozenset[str]:
    """A licence title reduced to its distinguishing words.

    Accents and case go, and so do the words every title shares, because
    `LICENCIA` and `POR` tell two licences apart in no way at all.
    """
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    words = re.findall(r"[a-z]{3,}", plain.lower())
    return frozenset(words) - STOPWORDS


@dataclass(frozen=True)
class Match:
    """An index entry and the page that documents it.

    This pairing is the whole point of the contrast and it used to be
    thrown away: `matched` recorded that an entry had found a page, not
    which one. It is the `processed_by` edge of the graph — from the
    licence the index names to the sheet that says how it is processed.

    `page` is the page of the file, read from the page itself. It is not
    the printed number minus an offset: measured over volume II, that
    distance drifts from 65 to 60, so the arithmetic misplaces 20 of the
    76 entries — among them maternidad, adopción and matrimonio.
    """

    entry: Entry
    volume: str
    page: int


@dataclass(frozen=True)
class Contrast:
    """What the index promises against what the pages actually hold."""

    matched: tuple[Match, ...]
    missing_table: tuple[Entry, ...]
    unlisted_pages: tuple[tuple[str, int], ...]
    unreadable: tuple[Entry, ...]
    other_escalafon: tuple[Match, ...] = ()

    @property
    def contested(self) -> tuple[tuple[str, int], ...]:
        """Sheets claimed by more than one entry of the same escalafón.

        Legitimately a sheet can serve the docente and the general entry
        of one licence, when it sits in the Manual's common part. Two
        entries of the *same* escalafón on one sheet is something else:
        the index wraps its long lines and the OCR turns the second half
        into an entry of its own — `Po razones particulares`, `ras
        Licencia por incompatibili`. Reported rather than cleaned,
        because a fragment is still evidence of a line that exists.
        """
        seen: dict[tuple[str, int, str], int] = {}
        for match in self.matched:
            key = (match.volume, match.page, match.entry.escalafon)
            seen[key] = seen.get(key, 0) + 1
        return tuple(sorted({(v, p) for (v, p, _), n in seen.items() if n > 1}))

    @property
    def summary(self) -> tuple[str, ...]:
        """One finding per line: a single line this long is not read."""
        sheets = len({(m.volume, m.page) for m in self.matched})
        # Counted by identity: the index wraps a long line and the OCR
        # makes the tail an entry of its own, so two entries can hold the
        # same words and still be two lines of the page.
        found = [
            f"{len({id(m.entry) for m in self.matched})} entries land, over {sheets} sheets",
        ]
        for count, what in (
            (len(self.missing_table), "entries land on no sheet of their escalafón"),
            (len(self.other_escalafon), "sheets set aside as the other escalafón's"),
            (len(self.unlisted_pages), "sheets no entry of the index claims"),
            (len(self.unreadable), "entries whose page could not be read"),
            (len(self.contested), "sheets two entries of one escalafón both claim"),
        ):
            if count:
                found.append(f"/!\\ {count} {what}")
        return tuple(found)


def contrast(
    entries: list[Entry],
    titles: dict[tuple[str, int], str],
    escalafon_of: Callable[[str, int], str | None] | None = None,
) -> Contrast:
    """Check the index against the pages, matched by title and not by page.

    The page number looked like the obvious key and is not: volume II's
    printed numbering does not keep a constant distance from the file's,
    so arithmetic on it produces mismatches that are the mapping's fault
    rather than the corpus's. What the index really identifies is the
    licence, and the page prints its own title, so the names are matched
    and the page is kept as a second opinion.
    """
    pages = {where: title_words(title) for where, title in titles.items()}
    matched, missing, unreadable, foreign = [], [], [], []
    claimed: set[tuple[str, int]] = set()

    for entry in entries:
        wanted = title_words(entry.name)
        if not wanted:
            unreadable.append(entry)
            continue
        # Two words apart is enough for most, but `Licencia por
        # maternidad` has only one once the shared words are gone, and
        # demanding two leaves it unmatched against the page that says
        # exactly that.
        needed = min(2, len(wanted))
        # The best match, not the first one found. `LICENCIA POR
        # MATERNIDAD Y ADOPCION` shares every word the entry has, and
        # taking whichever came first in the file pairs the entry with
        # that page instead of the one that names only it.
        candidates = [
            (len(wanted & words) - len(words - wanted), where)
            for where, words in pages.items()
            if len(wanted & words) >= needed
        ]
        if not candidates:
            missing.append(entry)
            continue
        # Every page that fits equally well, and only those of this
        # entry's own escalafón.
        #
        # Equally well, because the Manual documents one licence on
        # several sheets — one per region and per escalafón: measured, 15
        # titles occupy 34 sheets. Keeping one made the other three look
        # like sheets the index forgot. But equally well and not merely
        # well enough: `LICENCIA POR MATERNIDAD Y ADOPCION` shares every
        # word `maternidad` has and scores strictly lower, so it stays out.
        #
        # Of this escalafón, because both sections of the Manual use the
        # same titles, so the title alone pairs the general entry with
        # the docente sheet — which is the one thing this index exists to
        # stop. What is set aside is reported and not dropped: a sheet
        # whose only claimant was set aside goes back to being unclaimed,
        # and the caller has to be able to see that.
        best = max(score for score, _ in candidates)
        own = []
        for score, where in candidates:
            if score != best:
                continue
            match = Match(entry, *where)
            (own if _same_escalafon(match, escalafon_of) else foreign).append(match)

        if not own:
            missing.append(entry)
            continue
        for match in own:
            claimed.add((match.volume, match.page))
            matched.append(match)

    unlisted = sorted(where for where in pages if where not in claimed)
    return Contrast(
        tuple(matched), tuple(missing), tuple(unlisted), tuple(unreadable), tuple(foreign)
    )


def _same_escalafon(
    match: Match, escalafon_of: Callable[[str, int], str | None] | None
) -> bool:
    """Whether a sheet documents the escalafón its entry asks for.

    A sheet the rule places in neither — the Manual's common part, before
    either specific section opens — serves both and is never set aside.
    """
    if escalafon_of is None:
        return True
    sheet = escalafon_of(match.volume, match.page)
    return sheet is None or match.entry.escalafon in ("Ambos", sheet)


# What a procedure page calls itself. Not every one is a `LICENCIA`: the
# Manual also documents justificaciones, franquicias and the cases where
# an absence is simply not counted, and a pattern that only looks for
# licences reports those as entries the corpus is missing.
PAGE_TITLE_RE = re.compile(
    r"^\s*((?:LICENCIAS?|JUSTIFICACI[OÓ]N(?:ES)?|FRANQUICIAS?|NO\s+C[OÓ]MPUTO)[^\n]{4,70})",
    re.MULTILINE,
)


def page_titles(pdf_path: Path | str) -> dict[int, str]:
    """What each page of a document says it documents, by page of the file.

    The one place that reads a sheet's own title. Callers key it as they
    need — by page alone within a volume, or by volume and page across
    both — but what counts as a title is decided here.
    """
    return {
        number: match.group(1).strip()
        for number, page in enumerate(layout_text(pdf_path).split("\f"), start=1)
        if (match := PAGE_TITLE_RE.search(page))
    }
