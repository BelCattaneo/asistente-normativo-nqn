"""Inspect how a document splits into columns.

The ingestion pipeline has no user-facing output of its own, so this is
how a human checks that the detector did the right thing on a page before
trusting the records a parser builds from it.

    python -m rag.ingestion.cli data/raw/<file>.pdf            # summary
    python -m rag.ingestion.cli data/raw/<file>.pdf --page 9   # one page
"""

from __future__ import annotations

import argparse
from pathlib import Path

from rag.ingestion.columns import PageColumns, split_document, split_page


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--page", type=int, help="inspect a single 1-indexed page")
    parser.add_argument("--lines", type=int, default=8, help="lines shown per column")
    args = parser.parse_args(argv)

    if not args.pdf.exists():
        parser.error(f"{args.pdf} not found — run scripts/fetch_corpus.sh")

    if args.page:
        print(show_page(split_page(args.pdf, args.page), args.lines))
    else:
        print(summarise(split_document(args.pdf)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
