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

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

from rag.ingestion.columns import PageColumns, Word, inherit_gutter, split_words, words_of
from rag.ingestion.estatuto import parse_articles
from rag.ingestion.patterns import (
    ALPHABET,
    ANNEX_RE,
    ARTICLE_RE,
    INCISO_RE,
    LABEL_RE,
    REGULATION_ITEM_RE,
)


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
        # `ch` belongs to the Spanish alphabet but this decree never uses
        # it — Art. 3° runs `c, d` — so expecting it would report a gap on
        # every article. Dropping it unless the document actually uses it
        # is one named exception; filtering the alphabet down to whatever
        # the article happens to contain would make every run its own
        # expectation and the check could never fail.
        alphabet = ALPHABET if "ch" in found else [c for c in ALPHABET if c != "ch"]
        expected = alphabet[: len(found)]
        if found == expected:
            continue
        detail = f"Art. {article}°: incisos {''.join(found)}"
        if missing := [letter for letter in expected if letter not in found]:
            detail += f"; missing {', '.join(missing)}"
        if len(found) != len(set(found)):
            detail += "; repeated"
        report.add("inciso_sequence", detail)


ROMAN = {
    "I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000,
}


def from_roman(numeral: str) -> int | None:
    """`XLVIII` to 48, or None when it is not a numeral we can read."""
    total = previous = 0
    for char in reversed(numeral.upper()):
        value = ROMAN.get(char)
        if value is None:
            return None
        total += value if value >= previous else -value
        previous = max(previous, value)
    return total or None


def check_hierarchy(levels: list[tuple[str, str]], report: Report) -> None:
    """Titles and chapters run from one, consecutively, in order of first use.

    A gap is a heading the parser did not recognise, and every article
    under it inherits the wrong place in the hierarchy — which is how a
    provision ends up cited under the chapter before its own.
    """
    for kind in ("título", "capítulo"):
        seen: list[int] = []
        for level, numeral in levels:
            if level != kind:
                continue
            value = from_roman(numeral)
            if value is None:
                report.add("hierarchy", f"{kind} {numeral!r} is not a roman numeral")
            elif value not in seen:
                seen.append(value)
        if not seen:
            continue
        expected = list(range(1, len(seen) + 1))
        if seen == expected:
            continue
        if sorted(seen) != seen:
            out_of_order = [n for a, n in zip(seen, seen[1:], strict=False) if n < a]
            report.add(
                "hierarchy",
                f"{kind}s are out of order: {', '.join(map(str, out_of_order))} "
                f"appear after a higher one",
            )
            continue
        missing = ", ".join(str(n) for n in sorted(set(expected) - set(seen)))
        report.add(
            "hierarchy",
            f"{kind}s reach {seen[-1]} in {len(seen)} steps; missing {missing}",
        )


def check_articles_are_accounted_for(
    numbers_by_norm: dict[str, set[int]],
    main_norm: str,
    report: Report,
) -> None:
    """No article number may be absent from every norm in the compilation.

    A number missing from the main law is normally present under the law
    that replaced it. Missing from all of them is a provision the corpus
    lacks with nothing to announce it.
    """
    own = numbers_by_norm.get(main_norm, set())
    if not own:
        return
    everywhere = set().union(*numbers_by_norm.values())
    absent = sorted(set(range(1, max(own) + 1)) - everywhere)
    if absent:
        report.add(
            "articles_accounted_for",
            f"{main_norm}: {', '.join(map(str, absent))} appear under no norm at all",
        )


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


def _verify_compilation(pages: list[PageColumns], report: Report) -> None:
    """Checks for a flow document, where the parser supplies the structure.

    The sequence of article numbers means nothing here — the law and its
    regulation are interleaved and both write `Artículo N.-` — so what is
    checkable is the hierarchy and whether every number is accounted for
    somewhere in the compilation.
    """
    articles = parse_articles(pages)
    if not articles:
        report.skip("hierarchy", "no articles were parsed from this document")
        return

    levels: list[tuple[str, str]] = []
    for article in articles:
        if article.title:
            levels.append(("título", article.title))
        if article.chapter:
            levels.append(("capítulo", article.chapter))
    check_hierarchy(levels, report)

    by_norm: dict[str, set[int]] = defaultdict(set)
    for article in articles:
        by_norm[article.norm].add(article.number)
    main = max(by_norm, key=lambda n: len(by_norm[n]))
    check_articles_are_accounted_for(by_norm, main, report)
    report.counts["articles"] = len(articles)
    report.counts["compilation_norms"] = len(by_norm)
    report.counts["main_norm"] = main


def verify_document(pdf_path: Path | str) -> Report:
    """Run every invariant over a document and collect what needs a look."""
    report = Report()
    with pdfplumber.open(str(pdf_path)) as pdf:
        total_pages = len(pdf.pages)
        scanned = [(words_of(page), float(page.width)) for page in pdf.pages]
    words = [page_words for page_words, _ in scanned]

    # Split the way the parsers do, gutter inherited and all. Checking a
    # page on its own left the verifier certifying a different document:
    # 43 two-column pages of the Regimen where the parser reads 58, so
    # the pages whose heading crosses the gutter were conserved as the
    # single column that nothing downstream ever sees.
    pages = inherit_gutter(
        [
            split_words(page_words, width, number)
            for number, (page_words, width) in enumerate(scanned, start=1)
        ],
        words,
    )
    for page, page_words in zip(pages, words, strict=True):
        check_conservation(page, page_words, report)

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
        _verify_compilation(pages, report)

    # Labels only ever appear in a normative segment, so resolve against
    # those and leave the excerpts out.
    incisos: dict[int, set[str]] = defaultdict(set)
    for mapping, is_normative in zip(by_segment, normative, strict=True):
        if is_normative:
            for article, found in mapping.items():
                incisos[article] |= found

    # Skipped on a flow, and not for want of a parser: measured over the
    # 260 articles the Estatuto parser returns, 41 of the 61 that carry
    # incisos come back as `abcabc`. Art. 7° is the reason — it
    # classifies establishments under `I.-`, `II.-` and `III.-`, and the
    # letters restart under each. There is no one run per article there
    # to check, so this is a property the document does not have rather
    # than one nobody got round to checking.
    if side_by_side:
        for mapping, is_normative in zip(ordered, normative, strict=True):
            if is_normative:
                check_inciso_sequence(mapping, report)
    else:
        report.skip(
            "inciso_sequence",
            "this document restarts its letters under each roman numeral — Art. 7° runs "
            "a) b) c) under I.-, II.- and III.- — so there is no one run per article",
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

    # Updated, not replaced: the compilation checks have already put
    # their own counts here and overwriting would silently drop them.
    report.counts = {
        "pages": total_pages,
        "two_column_pages": sum(p.is_split for p in pages),
        "grid_pages": len(grids),
        "layout": "side-by-side" if side_by_side else "flow",
        # Headings, not articles. On a side-by-side document the two are
        # the same number, but a compilation prints `Artículo N.-` once
        # for the law and again for each norm that replaced its text —
        # the Estatuto shows 411 headings over 260 articles — and a
        # report that called those 411 articles would be read as a count
        # of the law.
        "article_headings": len(articles),
        "headings_in_excerpts": excerpted,
        "incisos": sum(len(v) for v in incisos.values()),
        "regulation_labels": len(labels),
        **report.counts,
    }
    return report
