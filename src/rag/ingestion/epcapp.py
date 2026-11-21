"""Parse the EPCAPP — the statute of the escalafón general — by article.

The last of the four base documents to be read, and that delay is a
finding of its own. `sources.py` carried a note saying the corpus did
**not** hold the provincial statute; the harvest of the hundred norms of
#58 brought it in as `EPCAPP-1.pdf`, and nothing reconciled the two. The
cost was measured in §M14: **0 of the 24 sheets of the escalafón general
were grounded in any norm**, against 31 of 56 on the docente side, and a
`keep(escalafon == "General")` filter would have returned an empty
corpus — 763 of the 1.507 retrievable passages are docente and none are
general.

It is the easiest of the three statutes to read: one column, embedded
text, no OCR damage, so neither `columns.py` nor a re-OCR pass applies.
What it does need is the **boundary**. The file is a compilation:

    páginas  1-24   el EPCAPP, artículos 1 a 160
    página  25      DECRETO N° 1945 · 31 de marzo de 1958
    página  26      DECRETO N° 1656 · 31 de diciembre de 1959
    páginas 27-28   DECRETO N° 0565 · 09 de mayo de 1960

Each appended decree restarts its numbering at 1, which is why a naive
read finds 173 article headings for 160 numbers. Merging them would file
`Artículo 2°` of the statute and `Artículo 2°` of a 1960 decree under one
name — the same failure `estatuto.py` avoids through its inline norm
markers. There are none here; what marks the boundary is the decree's
own heading, which the document prints in full.

The licence headings of `CAPITULO VI` go in `topic`. They are the
statute's own thematic grouping, the same **kind** of fact as the
council's index groups, and they matter for retrieval: `Artículo 53°.-
El término de la licencia anual será:` never says «vacaciones», and
without its heading the passage cannot be found by anyone asking about
vacaciones.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from rag.ingestion.patterns import ARTICLE_RE, CHAPTER_RE, squash
from rag.ingestion.record import Record, Source
from rag.ingestion.sources import DOCUMENT_ESCALAFON

#: Where the statute ends. The appended decrees announce themselves by
#: number on a line of their own — the city and date land on the *next*
#: line, which is why this does not ask for them. Measured: a line
#: starting this way occurs on pages 25 to 28 and nowhere else, while the
#: statute's prose mentions a decree eleven times and never at the start
#: of a line. So the boundary is the document stating it, not a heuristic.
APPENDED_RE = re.compile(r"^\s*DECRETO\s+N[°º]?\s*\d", re.IGNORECASE)

#: How the index on the first page lists the chapters. It is the ground
#: truth for two things the body gets wrong or omits — see `declared`.
#: The title stops at the next entry or the end of its line. Without the
#: lookahead the quantifier is greedy and swallows the `C` of the
#: following `Capitulo`, which the document hides by printing one entry
#: per line and a one-line index exposes.
INDEX_RE = re.compile(
    r"Cap[ií]tulo\s+([IVXLC]+)\s*\.?-?\s*"
    r"([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ ]{1,39}?)\s*(?=Cap[ií]tulo|$)",
    re.MULTILINE,
)

#: A licence heading inside the chapter on licences: a line in capitals,
#: no lowercase, long enough not to be an initialled signature. Measured:
#: 12 of these, three of which the typesetter wrapped onto a second line,
#: which is why a continuation in capitals is appended rather than
#: starting a new heading.
HEADING_RE = re.compile(r"^[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 ()/,.\-]{8,}$")

#: A chapter's title, which needs no length guard: `_title_after` only
#: looks at the line directly below a chapter heading, so position already
#: says what it is. The guard in `HEADING_RE` exists to keep initialled
#: signatures out of the licence topics, and applying it here dropped
#: `INGRESO`, `EGRESO` and `DERECHOS` for being under nine characters.
TITLE_LINE_RE = re.compile(r"^[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9 ()/,.\-]{2,}$")

#: The chapter the licences live in, and the range its articles occupy.
#: Both read off the document, and the range is what lets a citation to
#: `Art. 549` be rejected as a mis-scan of 54 instead of accepted as an
#: article the statute does not have.
LICENCES = "VI"


@dataclass(frozen=True)
class Article:
    """One article of the statute, with the headings that place it."""

    number: int
    text: str
    page: int
    capitulo: str | None = None
    capitulo_title: str | None = None
    topic: str | None = None

    def to_records(self, source: Source) -> list[Record]:
        """One record: the article. The statute interleaves no regulation.

        Its regulation lives in the three decrees appended after page 24,
        which are separate norms with their own numbering and are not
        read here — `parse_epcapp` reports how many articles they hold so
        that leaving them out is a declared decision and not a silence.
        """
        return [
            Record(
                source=source,
                escalafon=DOCUMENT_ESCALAFON.get(source.document),
                article=self.number,
                capitulo=self.capitulo,
                titulo=self.capitulo_title,
                topic=self.topic,
                nature="norma",
                text=self.text,
                regulation_status="unpaired",
                pdf_page=self.page,
            )
        ]


def read_pages(pdf_path: Path | str) -> list[tuple[int, str]]:
    """Each page's text, in order, one column and as the file has it."""
    import pdfplumber

    with pdfplumber.open(str(pdf_path)) as pdf:
        return [(number, page.extract_text() or "") for number, page in enumerate(pdf.pages, 1)]


def declared(pages: list[tuple[int, str]]) -> list[tuple[str, str]]:
    """The chapters the first page declares, in order, with their titles.

    The body needs this for two reasons, both measured. It **misprints
    two chapter numbers** — `CAPITULO IV` appears on pages 3 and 4, and
    `CAPITULO VII` on pages 17 and 21, so the fifth and the eighth are
    never announced and reading the body alone files 42 articles of
    `DERECHOS` under `DEBERES`. And the body prints chapter headings
    **without their titles**: page 8 is `CAPITULO VI` followed straight
    by `Artículo 51°`, so «LICENCIAS» exists only here.
    """
    return [
        (roman, squash(title)) for roman, title in INDEX_RE.findall(pages[0][1] if pages else "")
    ]


def statute_of(pages: list[tuple[int, str]]) -> tuple[list[tuple[int, str]], int]:
    """The statute's own pages, and where the appended decrees start.

    Returns the page number of the first appended decree so the caller
    can report what was left out. Zero when the file holds no appendix.
    """
    for position, (number, text) in enumerate(pages):
        if any(APPENDED_RE.match(line) for line in text.splitlines()):
            return pages[:position], number
    return pages, 0


def _differ(printed: str, declared: str) -> bool:
    """Whether two spellings of a title are a real disagreement.

    Three of the four differences the first version reported were not
    contradictions but variants: `APLICACION` against `APLICACIÓN` is an
    accent the index kept, and `DISCIPLINARIO` against `REGIMEN
    DISCIPLINARIO` is the index abbreviating. Reporting those alongside
    `INGRESO` against `EGRESO` buries the one that matters — the mirror
    image of the lesson that fixing a single spelling loses content:
    treating every variant as a contradiction loses the signal.
    """
    import unicodedata

    def fold(text: str) -> str:
        bare = unicodedata.normalize("NFD", text.upper())
        return "".join(c for c in bare if unicodedata.category(c) != "Mn")

    one, two = fold(printed), fold(declared)
    return one not in two and two not in one


def _title_after(page: str, heading: str) -> str | None:
    """The chapter's title as the body prints it, on the line below.

    `None` where the body prints none, which is the case for the chapter
    that matters: page 8 runs `CAPITULO VI` straight into `Artículo 51°`.
    """
    lines = page.splitlines()
    for position, line in enumerate(lines[:-1]):
        if line == heading:
            below = lines[position + 1].strip()
            return squash(below) if TITLE_LINE_RE.match(below) else None
    return None


def parse_articles(
    pages: list[tuple[int, str]], chapters: list[tuple[str, str]] | None = None
) -> tuple[list[Article], list[str]]:
    """One `Article` per heading, plus the chapter repairs it had to make.

    The chapter headings of the body are **aligned against the index**
    rather than trusted: each heading consumes the next chapter the index
    declares, and when the printed numeral disagrees the index wins and
    the disagreement is returned. Trusting the body merges two chapters;
    trusting the index silently would hide that the source contradicts
    itself, which is the one thing this project does not do.

    The index does not win on **titles**, only on numbers, and that
    distinction was measured: the index prints `Capitulo III.- EGRESO`
    where the body prints `INGRESO`, and the body is right — ingreso
    comes before egreso and the eighth chapter is the one about leaving.
    But the index is the only place `CAPITULO VI` is named `LICENCIAS`
    at all, because the body jumps straight from the heading to
    `Artículo 51°`. So the title is taken from the body where the body
    prints one, from the index where it does not, and a disagreement
    between them is returned rather than resolved by preference.
    """
    found: list[Article] = []
    repairs: list[str] = []
    expected = list(chapters or [])
    at = 0
    capitulo: str | None = None
    capitulo_title: str | None = None
    topic: str | None = None
    number: int | None = None
    page = 0
    seen_chapters = 0
    held: list[str] = []

    def close() -> None:
        if number is not None and (text := squash(" ".join(held))):
            found.append(Article(number, text, page, capitulo, capitulo_title, topic))

    for page_number, text in pages:
        for line in text.splitlines():
            if chapter := CHAPTER_RE.match(line):
                close()
                number, held = None, []
                printed = squash(chapter.group(1))
                if at < len(expected):
                    capitulo, declared_title = expected[at]
                    if capitulo != printed:
                        repairs.append(
                            f"page {page_number}: prints CAPITULO {printed}, "
                            f"the index declares {capitulo} ({declared_title})"
                        )
                    at += 1
                else:
                    capitulo, declared_title = printed, None
                printed_title = _title_after(text, line)
                if printed_title and declared_title and _differ(printed_title, declared_title):
                    repairs.append(
                        f"page {page_number}: CAPITULO {capitulo} is titled "
                        f"{printed_title!r} in the body and {declared_title!r} in the index"
                    )
                capitulo_title = printed_title or declared_title
                # A new chapter drops the licence heading: outside the
                # chapter on licences there is none, and carrying the
                # last one forward would file an article on discipline
                # under «licencia por vacaciones».
                topic = None
                seen_chapters += 1
                continue
            if article := ARTICLE_RE.match(line):
                close()
                number, page, held = int(article.group(1)), page_number, []
                held.append(line[article.end():])
                continue
            # A heading in capitals, only where the licences are. The
            # same shape outside that chapter is a section title of the
            # statute's prose and naming it a topic would be inventing one.
            if capitulo == LICENCES and HEADING_RE.match(line.strip()):
                close()
                caught = squash(line)
                # Three of the twelve are wrapped onto a second line, so a
                # capital line arriving with no article between it and the
                # last one continues it rather than replacing it. The limit
                # is that **three** consecutive headings would all merge;
                # measured, the document has no such run.
                topic = f"{topic} {caught}" if topic and number is None else caught
                number, held = None, []
                continue
            if number is not None:
                held.append(line)
    close()
    # The alignment is sequential, so a count that does not match means
    # every chapter after the first difference may have taken the wrong
    # numeral — and that failure is otherwise **silent**: a body with more
    # headings than the index falls through to the printed numeral, and a
    # body with fewer leaves the index's tail unconsumed. Neither says
    # anything on its own.
    if expected and seen_chapters != len(expected):
        repairs.append(
            f"the body prints {seen_chapters} chapter headings and the index declares "
            f"{len(expected)}: the alignment between them cannot be trusted"
        )
    elif not expected and seen_chapters:
        repairs.append(
            f"the first page declares no chapters, so the {seen_chapters} the body prints "
            "are taken as printed, misprints included"
        )
    return found, repairs


@dataclass(frozen=True)
class Reading:
    """What one read of the file produced, including what it had to fix.

    The appendix and the repairs travel with the articles so the caller
    can report them. Dropping four pages of regulation and overruling two
    printed chapter numbers are decisions, and a parser that makes them
    without saying so is the silent loss this corpus is full of.
    """

    articles: list[Article]
    appendix_from: int
    repairs: list[str]


def parse_epcapp(pdf_path: Path | str) -> Reading:
    """The statute's articles, where its appendix starts, and the repairs."""
    pages = read_pages(pdf_path)
    statute, appendix = statute_of(pages)
    articles, repairs = parse_articles(statute, declared(pages))
    return Reading(articles, appendix, repairs)
