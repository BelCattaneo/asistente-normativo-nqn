"""Parse the Estatuto del Docente into one record per article.

Its two columns are the opposite of the Regimen's. There they sit side by
side and must be *paired*; here they are one newspaper-style flow and must
be *concatenated* — the left column continues into the right mid-sentence.
Pairing them would join unrelated halves of the same paragraph.

And it is not one law but a compilation. Each article names the norm it
belongs to: `Artículo 1°.- L. 14.473-` is the Estatuto's own text,
`Artículo 9°.- L. 19.464-` is what a later law put in its place, and
`Artículo 5°.- D. 8.188/59-` is regulation. Reading that marker is what
keeps an amended article from being quoted as the original.

Regulation is interleaved rather than beside, in two forms: a single
block written inline as `Artículo N°.- D. 8.188/59- ...`, or a header
`Artículo N°.- Reglamentación:` followed by roman-numbered items.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from rag.ingestion.columns import PageColumns, split_document
from rag.ingestion.patterns import (
    ARTICLE_RE,
    CHAPTER_RE,
    NORM_MARKER_RE,
    REGULATION_ENTRY_RE,
    REGULATION_HEADER_RE,
    TITLE_RE,
)
from rag.ingestion.record import Record, Source

# Some headings carry no norm marker at all. Naming that instead of
# leaving the field empty keeps "we do not know which norm" apart from
# "the norm is missing from the record".
UNMARKED = "sin marcador"


@dataclass(frozen=True)
class Article:
    """One article, under the norm that currently gives it its text."""

    number: int
    norm: str
    text: str
    page: int
    title: str | None = None
    chapter: str | None = None
    amended_by: str | None = None
    regulation: tuple[str, ...] = ()

    @property
    def citation(self) -> str:
        where = f"{self.norm} · Art. {self.number}°"
        return f"{where} (texto según {self.amended_by})" if self.amended_by else where

    def to_records(self, source: Source) -> list[Record]:
        """The citable passages: the article, then each regulation item.

        Each item is its own passage because they are numbered and cited
        separately, and because one article can carry a dozen of them —
        merging them would return a wall of text for a question about one.
        """
        # An article the compilation leaves unmarked falls back to the
        # document's own norm, with the uncertainty surfaced rather than
        # printed into the citation: `sin marcador · Art. 2°` tells a
        # director nothing they can act on, and claiming Ley 14.473
        # outright would assert what the document does not say.
        declared = self.norm != UNMARKED
        common = {
            "source": source,
            "norm": self.norm if declared else None,
            "annex": self.chapter and f"Cap. {self.chapter}",
            "article": self.number,
            "pdf_page": self.page,
            "conflict": None if declared else "el documento no declara la norma de este artículo",
        }
        status = "regulated" if self.regulation else "unpaired"
        records = [
            Record(nature="norma", text=self.text, regulation_status=status, **common)
        ]
        records += [
            Record(nature="reglamentacion", text=item, regulation_status="regulated", **common)
            for item in self.regulation
        ]
        return records


@dataclass
class _Open:
    """The article being read, and whichever block is accumulating."""

    article: Article
    lines: list[str]
    regulation: list[list[str]] = field(default_factory=list)

    def close(self) -> Article:
        squash = lambda parts: re.sub(r"\s+", " ", " ".join(parts)).strip()  # noqa: E731
        return Article(
            **{
                **vars(self.article),
                "text": squash(self.lines),
                "regulation": tuple(squash(item) for item in self.regulation),
            }
        )


def read_flow(pages: list[PageColumns]) -> list[tuple[int, str]]:
    """The document in reading order: left column, then right, then on.

    Grid pages are left out. A salary table has no reading order, so the
    `Artículo N.-` that falls out of one flattened is an accident of the
    layout, not a heading — counting it files a column of figures under
    an article number.
    """
    return [
        (page.number, line.text)
        for page in pages
        if page.layout != "grid"
        for line in (*page.left, *page.right)
    ]


def _marker(rest: str) -> tuple[str, str | None, str] | None:
    """The norm, the norm that amended it, and the article's own text.

    The marker is not part of the article: leaving `L. 14.473-` at the
    head of the text makes every passage begin by quoting its own
    citation, which is noise for retrieval and for the reader.
    """
    match = NORM_MARKER_RE.match(rest)
    if not match:
        return None
    kind, number, fraction = match.group(1), match.group(2), match.group(3)
    norm = f"{kind}. {number}{fraction.replace(' ', '') if fraction else ''}"
    tail = rest[match.end() :].lstrip()
    if match.group(0).rstrip().endswith("y"):
        amended, _, body = tail.partition("-")
        return norm, amended.strip() or None, body.strip()
    return norm, None, tail


def parse_articles(pages: list[PageColumns]) -> list[Article]:
    """One record per article, in reading order."""
    articles: list[Article] = []
    title: str | None = None
    chapter: str | None = None
    open_article: _Open | None = None
    in_regulation = False

    def close() -> None:
        nonlocal open_article
        if open_article is not None:
            articles.append(open_article.close())
            open_article = None

    for page, text in read_flow(pages):
        if found := TITLE_RE.match(text):
            close()
            title, chapter, in_regulation = found.group(1).replace(" ", ""), None, False
            continue
        if found := CHAPTER_RE.match(text):
            close()
            chapter, in_regulation = found.group(1).replace(" ", ""), False
            continue

        heading = ARTICLE_RE.match(text)
        if heading:
            rest = ARTICLE_RE.sub("", text).strip()
            if REGULATION_HEADER_RE.match(rest):
                # Announces the regulation of the article just read, so
                # the article stays open to receive it.
                in_regulation = open_article is not None
                continue
            marker = _marker(rest)
            if marker is not None:
                norm, amended, body = marker
                if (
                    norm.startswith("D.")
                    and open_article is not None
                    and open_article.article.number == int(heading.group(1))
                ):
                    # `Artículo 5°.- D. 8.188/59- ...` is article 5's
                    # regulation written inline, not an article of the
                    # decree. Opening a record for it would file the
                    # regulation as if it were a law of its own.
                    open_article.regulation.append([body])
                    in_regulation = True
                    continue
                close()
                open_article = _Open(
                    Article(
                        number=int(heading.group(1)),
                        norm=norm,
                        text="",
                        page=page,
                        title=title,
                        chapter=chapter,
                        amended_by=amended,
                    ),
                    lines=[body],
                )
                in_regulation = False
                continue

            # A heading with no norm marker still opens an article: the
            # compilation writes some without one, and a few that only
            # say `Derogado`. Letting it fall through appends its text to
            # the article before it, which is how one provision ends up
            # quoted as part of another.
            close()
            open_article = _Open(
                Article(
                    number=int(heading.group(1)),
                    norm=UNMARKED,
                    text="",
                    page=page,
                    title=title,
                    chapter=chapter,
                ),
                lines=[rest],
            )
            in_regulation = False
            continue

        if in_regulation and open_article is not None:
            if entry := REGULATION_ENTRY_RE.match(text):
                open_article.regulation.append([entry.group(2)])
            elif open_article.regulation:
                open_article.regulation[-1].append(text)
            continue

        if open_article is not None:
            open_article.lines.append(text)

    close()
    return articles


def parse_estatuto(pdf_path: Path | str) -> list[Article]:
    """One record per article of the Estatuto, in reading order."""
    return parse_articles(split_document(pdf_path))
