"""Draw the graph so a person can check it.

The graph is versioned to be audited by eye, and reading a JSON of 283
edges is not auditing it. Two drawings, because there are two questions.

**The shape** answers «what can this graph say?» — the kinds of node and
how they connect, with how many of each. It fits on a slide and it is
what shows an edge kind that was declared and never populated.

**A closure** answers «what else applies to this?» — and that one has to
be small to be read, which it is: measured, a closure covers a median of
1 node and at most 14 of the 369.

Mermaid and not an image library: it is text, so it goes in the
terminal, renders in GitHub and in the architecture page, and survives
in git as something a diff can show. Nothing to install.
"""

from __future__ import annotations

from collections import Counter

from kg.build import Graph
from kg.query import Closure
from kg.vocabulary import UNPOPULATED

#: Enough of a name to recognise the node without the diagram turning
#: into a wall of text. The kind is already the node's shape and colour.
LABEL = 34


def _label(graph: Graph, node: str) -> str:
    """What to write inside a box: what tells this node from its siblings.

    Not the citation. Every provision of the decree begins `Decreto
    1.429/73 ANEXO II · …`, so truncating one leaves every box reading
    the same and the diagram says nothing. What distinguishes them is
    the article, the page, the number — so that is what goes in.
    """
    attributes = graph.nodes.get(node, {})
    text = _short(attributes) or (node.split(":", 1)[1] if ":" in node else node)
    text = " ".join(str(text).split())
    if len(text) > LABEL:
        text = text[: LABEL - 1] + "…"
    # Mermaid takes the quotes as its own, and a bracket closes the box.
    return text.replace('"', "'").replace("[", "(").replace("]", ")")


def _short(attributes: dict) -> str:
    """The shortest thing that identifies a node among its own kind."""
    kind = attributes.get("kind")
    if kind == "provision":
        inciso = f" {attributes['inciso']})" if attributes.get("inciso") else ""
        regulation = " regl." if attributes.get("nature") == "reglamentacion" else ""
        return f"Art. {attributes.get('article')}°{inciso}{regulation}"
    if kind == "sheet":
        # The page leads. Three sheets of one licence carry the same
        # title, and a title that gets truncated leaves them identical.
        row = f"·{attributes['row']}" if attributes.get("row") else ""
        return f"p{attributes.get('page', '')}{row} {attributes.get('title', '')}"
    if kind == "form":
        return f"Form. N° {attributes.get('number')}"
    if kind == "licence":
        return f"{attributes.get('name', '')} ({attributes.get('escalafon')})"
    if kind == "procedure":
        steps = attributes.get("steps")
        page = attributes.get("page", "")
        return f"p{page} carriles · " + (f"{steps} pasos" if steps else "sin transcribir")
    return ""


def _safe(node: str) -> str:
    """A mermaid identifier: it refuses the colons the node names use."""
    return node.replace(":", "_").replace(".", "_").replace("-", "_")


def shape(graph: Graph) -> str:
    """The kinds of node and how they connect, with counts.

    This is the drawing that shows what is missing. An edge kind that
    was declared and never built appears dotted, because a graph whose
    picture is clean reads as a graph that is complete — and the whole
    danger of this one is that a short closure looks exactly like a full
    one.
    """
    kinds = Counter(attributes["kind"] for attributes in graph.nodes.values())
    between: Counter[tuple[str, str, str]] = Counter()
    for edge in graph.edges:
        start = graph.nodes.get(edge.start, {}).get("kind", "?")
        end = graph.nodes.get(edge.end, {}).get("kind", "?")
        between[(start, edge.kind, end)] += 1

    lines = ["flowchart LR"]
    for kind, count in sorted(kinds.items()):
        lines.append(f'  {kind}["{kind}<br/>{count}"]')
    for (start, relation, end), count in sorted(between.items()):
        lines.append(f"  {start} -->|{relation} {count}| {end}")
    for relation in sorted(UNPOPULATED):
        lines.append(f'  {relation}_missing[/"{relation}<br/>not built"/]')
        lines.append(f"  {relation}_missing -.-> {relation}_missing")
    return "\n".join(lines)


def draw(graph: Graph, found: Closure) -> str:
    """One closure, with the relation that reached each node on its arrow.

    The arrows carry the rule because that is the claim being made: the
    `Art. 7°` applies **because it conditions** the `Art. 6°`, not
    because it looked similar.
    """
    lines = ["flowchart TD", f'  {_safe(found.entry)}["{_label(graph, found.entry)}"]']
    for node, edge in sorted(found.why.items()):
        lines.append(f'  {_safe(node)}["{_label(graph, node)}"]')
        # The edge as the graph asserts it. Half of them are walked
        # backwards to build the closure, and drawing the walk would
        # reverse the claim: `regulates` runs from the regulation to
        # what it regulates, never the other way.
        lines.append(f"  {_safe(edge.start)} -->|{edge.kind}| {_safe(edge.end)}")
    lines.append(f"  style {_safe(found.entry)} stroke-width:3px")
    return "\n".join(lines)
