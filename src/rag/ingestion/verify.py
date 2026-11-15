"""Invariant checks over a split document.

A parser over a scanned 1973 decree cannot be proven correct, but it can
be made to fail loudly. These checks exploit redundancy the documents
already carry, so a silent loss shows up as a number instead of waiting
for someone to notice a missing article months later.

The strongest one is label resolution: the Regimen's two columns were
typed separately, and the right one names the article and inciso it
regulates. Every label that fails to resolve is either a parser miss or a
defect in the source, and both are worth knowing about.

What these checks do NOT do is establish truth. A regulation labelled
with the wrong article is internally consistent and passes every check
here; catching that needs a human reading the page. The two are
complementary, which is why the sampling plan in the epic survives.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

from rag.ingestion.columns import PageColumns, Word, split_words, words_of

# A heading is `Art. 3°-` or `Artículo 1°-`; a citation in running text is
# `Art. 3°, inciso b)`. The dash is what separates them, and a column this
# narrow wraps citations onto the start of a line, so matching on the
# degree sign alone collects citations as if they were headings.
#
# Everything between the number and the dash is optional, because the two
# documents disagree and each disagrees with itself. Measured forms:
# `Art. 3°-` and `Art. 10-` in the Regimen, `Artículo N.-` (307 times,
# no degree sign), `Artículo N°-`, `Artículo N°.-` and `Artículo N-` in
# the Estatuto. Pinning any single form drops articles silently.
ARTICLE_RE = re.compile(r"^\s*Art(?:ículo)?\.?\s*(\d+)\s*°?\s*\.?\s*[-–]")
LABEL_RE = re.compile(r"^Art\.?\s*(\d+)\s*°?-?\s*inciso\s+([a-z])\)")
INCISO_RE = re.compile(r"^\s*([a-z])\)\s")
ALPHABET = "abcdefghijklmnopqrstuvwxyz"

# The decree is followed by annexes that transcribe *selected* articles of
# other laws, so their numbering jumps by design. Sequence is only
# meaningful inside a segment that is a complete normative text, and the
# marker for that is the presence of regulation labels.
ANNEX_RE = re.compile(r"^\s*A\s*N\s*E\s*X\s*O\b", re.IGNORECASE)

# The Estatuto marks its regulation differently: roman-numbered items
# citing the decree, as `I.- D. 8.188/59- ...`. Same role as the Regimen's
# labels — it says this text is the complete law, not an excerpt of one.
REGULATION_ITEM_RE = re.compile(r"^\s*[IVXLC]+\s*\.-\s*D\.\s*\d")


@dataclass(frozen=True)
class Finding:
    """Something a human should look at. `page` is None for whole-document."""

    check: str
    detail: str
    page: int | None = None


@dataclass
class Report:
    counts: dict[str, object] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.findings

    def add(self, check: str, detail: str, page: int | None = None) -> None:
        self.findings.append(Finding(check, detail, page))

    def skip(self, check: str, why: str) -> None:
        """Record a check that could not run.

        A clean report means nothing if half the checks never looked, so
        the skips are printed next to the findings rather than hidden.
        """
        self.skipped[check] = why


def _ascending_runs(values: list[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """Split (page, number) pairs into runs that never decrease.

    A decrease marks a new numbering scope — the decree is followed by
    annexes that restart at 1 — so gaps are only meaningful inside a run.
    """
    runs: list[list[tuple[int, int]]] = []
    for item in values:
        if runs and item[1] >= runs[-1][-1][1]:
            runs[-1].append(item)
        else:
            runs.append([item])
    return runs


def check_conservation(page: PageColumns, original: list[Word], report: Report) -> None:
    """Every word of the page must appear in exactly one column.

    Compared as multisets rather than counts: losing one word while
    duplicating another keeps the count identical, and that is exactly the
    shape a bad split takes when a word lands on both sides.
    """
    kept = Counter(w for ln in (*page.left, *page.right) for w in ln.words)
    started = Counter(original)
    if kept == started:
        return
    lost = sum((started - kept).values())
    gained = sum((kept - started).values())
    report.add(
        "conservation",
        f"{len(original)} words in, {sum(kept.values())} out ({lost} lost, {gained} duplicated)",
        page.number,
    )


def check_article_sequence(articles: list[tuple[int, int]], report: Report) -> None:
    """Inside one numbering scope, article numbers must not skip or repeat.

    A repeat is as much a defect as a gap — it means a heading was counted
    twice, or a citation slipped past the heading pattern — but a run of
    equal numbers hides it from a gap check, so it is reported on its own.
    """
    for run in _ascending_runs(articles):
        for (_, a), (page, b) in zip(run, run[1:], strict=False):
            if b == a:
                report.add("article_sequence", f"Art. {a} appears twice in a row", page)
            elif b > a + 1:
                missing = ", ".join(str(n) for n in range(a + 1, b))
                report.add("article_sequence", f"after Art. {a} comes {b}; missing {missing}", page)


def check_inciso_sequence(
    incisos: dict[int, list[str]],
    report: Report,
) -> None:
    """Incisos run a), b), c) from the start, without gaps or repeats.

    A gap is a missed inciso — a whole provision absent from the corpus
    with nothing to announce it. The alphabet makes the expected sequence
    knowable, which is why this is checkable at all.
    """
    for article, found in sorted(incisos.items()):
        if len(found) > len(ALPHABET):
            report.add(
                "inciso_sequence",
                f"Art. {article}°: {len(found)} incisos, more than the alphabet holds",
            )
            continue
        expected = list(ALPHABET[: len(found)])
        if found == expected:
            continue
        detail = f"Art. {article}°: incisos {''.join(found)}"
        if missing := [letter for letter in expected if letter not in found]:
            detail += f"; missing {', '.join(missing)}"
        if len(found) != len(set(found)):
            detail += "; repeated"
        report.add("inciso_sequence", detail)


def check_label_resolution(
    labels: set[tuple[int, str]],
    incisos: dict[int, set[str]],
    report: Report,
) -> None:
    """Each regulation label must name an article and inciso we actually found."""
    for article, inciso in sorted(labels):
        if article not in incisos:
            report.add("label_resolution", f"Art. {article}° inciso {inciso}): article not found")
        elif inciso not in incisos[article]:
            report.add(
                "label_resolution",
                f"Art. {article}° inciso {inciso}): article found, inciso not",
            )


def verify_document(pdf_path: Path | str) -> Report:
    """Run every invariant over a document and collect what needs a look."""
    report = Report()
    with pdfplumber.open(str(pdf_path)) as pdf:
        total_pages = len(pdf.pages)
        pages = []
        for number, page in enumerate(pdf.pages, start=1):
            words = words_of(page)
            columns = split_words(words, float(page.width), number)
            check_conservation(columns, words, report)
            pages.append(columns)

    labels: set[tuple[int, str]] = set()
    for page in pages:
        for line in page.right:
            if match := LABEL_RE.match(line.text):
                labels.add((int(match.group(1)), match.group(2)))

    # Which column holds the body depends on what the two columns mean. In
    # the Regimen they sit side by side and only the left one is the
    # decree, so reading both would count every regulation label twice. In
    # the Estatuto they are one flow, so reading only the left half loses
    # the other half. Regulation labels are the signal that tells them
    # apart, and a document without them is read as a flow.
    side_by_side = bool(labels)

    segments: list[list[tuple[int, int]]] = [[]]
    normative: list[bool] = [False]
    # Keyed per segment, not per document: each annex restarts at Art. 1,
    # so a single map would let a label resolve against the inciso of a
    # different law's article that happens to share its number. Art. 6
    # exists in two annexes of the Regimen, so this is not hypothetical.
    by_segment: list[dict[int, set[str]]] = [defaultdict(set)]
    # Ordered, unlike `by_segment`, because a gap is only visible in order.
    ordered: list[dict[int, list[str]]] = [defaultdict(list)]
    current_article: int | None = None

    grids = [p.number for p in pages if p.layout == "grid"]

    for page in pages:
        # A grid has no reading order, so an `Artículo N.-` found in one is
        # an accident of how a table flattened, not a heading. Counting it
        # would corrupt the sequence check with text that was never prose.
        if page.layout == "grid":
            continue
        body = page.left if side_by_side else (*page.left, *page.right)
        if any(LABEL_RE.match(line.text) for line in page.right):
            normative[-1] = True
        for line in body:
            if ANNEX_RE.match(line.text):
                segments.append([])
                normative.append(False)
                by_segment.append(defaultdict(set))
                ordered.append(defaultdict(list))
                current_article = None
            elif match := ARTICLE_RE.match(line.text):
                current_article = int(match.group(1))
                segments[-1].append((page.number, current_article))
            elif REGULATION_ITEM_RE.match(line.text):
                normative[-1] = True
            elif (match := INCISO_RE.match(line.text)) and current_article is not None:
                by_segment[-1][current_article].add(match.group(1))
                ordered[-1][current_article].append(match.group(1))

    # In a flow the law and its regulation are interleaved and both write
    # `Artículo N.-`, so a numbering run mixes two sequences and every gap
    # it reports is noise. Running it anyway would teach a reader to
    # ignore the check, which is worse than not having it.
    if side_by_side:
        checked = 0
        for segment, is_normative in zip(segments, normative, strict=True):
            if is_normative:
                check_article_sequence(segment, report)
                checked += len(segment)
        if not checked:
            report.skip("article_sequence", "no segment looked like a complete normative text")
    else:
        report.skip(
            "article_sequence",
            "flow layout interleaves the law with its regulation; needs the parser from #11",
        )

    # Labels only ever appear in a normative segment, so resolve against
    # those and leave the excerpts out.
    incisos: dict[int, set[str]] = defaultdict(set)
    for mapping, is_normative in zip(by_segment, normative, strict=True):
        if is_normative:
            for article, found in mapping.items():
                incisos[article] |= found

    # Skipped on a flow for the same reason as the sequence of articles:
    # the law and its regulation are interleaved, so one article's context
    # is entered several times and its incisos pile up as `abcabcabc`.
    if side_by_side:
        for mapping, is_normative in zip(ordered, normative, strict=True):
            if is_normative:
                check_inciso_sequence(mapping, report)
    else:
        report.skip(
            "inciso_sequence",
            "flow layout re-enters each article, piling its incisos; needs the parser from #11",
        )

    if labels:
        check_label_resolution(labels, incisos, report)
    else:
        report.skip("label_resolution", "this document carries no regulation labels")

    articles = [a for seg in segments for a in seg]
    excerpted = sum(len(seg) for seg, n in zip(segments, normative, strict=True) if not n)
    if grids:
        report.skip(
            "grid_pages",
            f"{len(grids)} page(s) are tables, not prose, and were not read: "
            + ", ".join(str(n) for n in grids[:10]),
        )

    report.counts = {
        "pages": total_pages,
        "two_column_pages": sum(p.is_split for p in pages),
        "grid_pages": len(grids),
        "layout": "side-by-side" if side_by_side else "flow",
        "articles": len(articles),
        "articles_in_excerpts": excerpted,
        "incisos": sum(len(v) for v in incisos.values()),
        "regulation_labels": len(labels),
    }
    return report
