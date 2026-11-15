"""Inspect how a document splits into columns.

The ingestion pipeline has no user-facing output of its own, so this is
how a human checks that the detector did the right thing on a page before
trusting the records a parser builds from it.

    python -m rag.ingestion.cli show   data/raw/<file>.pdf
    python -m rag.ingestion.cli show   data/raw/<file>.pdf --page 9
    python -m rag.ingestion.cli verify data/raw/<file>.pdf
    python -m rag.ingestion.cli parse  data/raw/<regimen>.pdf --article 3
"""

from __future__ import annotations

import argparse
from pathlib import Path

from rag.ingestion.columns import PageColumns, split_document, split_page
from rag.ingestion.regimen import ParseResult, parse_regimen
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    show = sub.add_parser("show", help="how a document or page splits into columns")
    show.add_argument("pdf", type=Path)
    show.add_argument("--page", type=int, help="inspect a single 1-indexed page")
    show.add_argument("--lines", type=int, default=8, help="lines shown per column")

    check = sub.add_parser("verify", help="run the invariants over a document")
    check.add_argument("pdf", type=Path)

    parse = sub.add_parser("parse", help="one record per inciso of the Regimen")
    parse.add_argument("pdf", type=Path)
    parse.add_argument("--article", type=int, help="show only this article")

    args = parser.parse_args(argv)
    if not args.pdf.exists():
        parser.error(f"{args.pdf} not found — run scripts/fetch_corpus.sh")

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
