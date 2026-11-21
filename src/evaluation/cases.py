"""Generate the evaluation set from the structure of the corpus.

The first task of épica ⑤, and the plan says why it comes early: «sin set de
evaluación no hay informe, pase lo que pase con el resto».

**Derived and not written.** The four questions §M11 uses were written by hand
and that threat cannot be measured away — the person who wrote them knew the
answers. Everything here comes off the graph: the question is built from one
column of a sheet and the label from the `grounded_in` edge of another, so
neither the selection nor the expected answer passes through a judgement.

Three question forms, and what separates them is **measured difficulty** —
the fraction of the query's words that appear in the provision that answers
it, the same metric §M12 used:

    por título      48 hojas   88% de solapamiento   plumbing
    por nota        18 hojas   39%                   intermedia
    por documento   33 hojas   24%                   la más dura

They are reported apart and never pooled, for the reason §M11 gives about its
own two samples: they measure different tasks. A set that averaged them would
hide that the system is good at repeating a title back and worse at everything
else.

**And the set can only cover what the graph can answer.** Its labels come from
`grounded_in`, so it reaches the **48 of 86** sheets that rest on a norm the
corpus holds — and systematically excludes the 38 that do not, which are the
hard half (§M9: 46 of 86 rest on absent norms, 29 of 38 cited norms missing).
The set therefore **flatters the system**, and by a known amount. Closing that
needs the norms, not more questions.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

from kg.build import Graph

OUT = Path("data/evaluation/cases.jsonl")

#: How the sheets glue their required documents together. The column is one
#: run of text and the documents inside it start either with `Form.` or with
#: a capital after a closing bracket — read off the 48 sheets, not guessed.
DOCUMENT_SPLIT = re.compile(r"(?=Form\.)|(?<=\))\s+(?=[A-ZÁÉÍÓÚ])|\s{2,}")

#: A column too short to be a question. `Sin requisito` is not something a
#: director would say, and asking from it would measure nothing.
ENOUGH = 14

#: What each form asks for, and the measured overlap of its questions with
#: the provision that answers them. The number is in the name of honesty:
#: a form at 88% is testing the plumbing and should not be reported as
#: though it tested recall.
FORMS = {
    "titulo": "88%",
    "nota": "39%",
    "documento": "24%",
}


@dataclass(frozen=True)
class Case:
    """One case of the set: what is asked, and what has to come back.

    `expects` names **nodes** and not prose, so a run can be scored against
    the graph instead of by reading — the same reason `Supported` holds node
    names. `turns` is empty for a one-shot question and carries the expected
    `pedir_dato` when the case cannot be answered without a datum.
    """

    id: str
    form: str
    asked: str
    expects: dict[str, str]
    escalafon: str | None = None
    topic: str | None = None
    turns: list[dict[str, str]] = field(default_factory=list)


def documents(sheet: dict) -> list[str]:
    """The documents one sheet requires, split as the column glues them."""
    found = []
    for part in DOCUMENT_SPLIT.split(sheet.get("supported_by") or ""):
        text = " ".join(part.split())
        if len(text) > ENOUGH:
            found.append(text[:60])
    return found


def build(graph: Graph, ask_escalafon: set[str] | None = None) -> list[Case]:
    """One case per (sheet, form) the structure can label on its own.

    `ask_escalafon` is the set of licence titles both escalafones document —
    §M16 §D measured four of them, differing on the days and the seniority in
    all four. Those cases leave the escalafón out and expect the system to
    ask for it, which is what makes the set a set of **conversations** and
    not of questions.
    """
    grounded = {edge.start: edge.end for edge in graph.edges if edge.kind == "grounded_in"}
    topics = {
        edge.end: graph.nodes[edge.start].get("topic")
        for edge in graph.edges
        if edge.kind == "processed_by"
    }
    # A document shared by two sheets names neither of them.
    shared: Counter[str] = Counter()
    for sheet in grounded:
        shared.update(set(documents(graph.nodes[sheet])))

    cases: list[Case] = []
    for sheet, provision in sorted(grounded.items()):
        node = graph.nodes[sheet]
        title = (node.get("title") or "").strip()
        if not title:
            continue
        expects = {"sheet": sheet, "provision": provision, "title": title}
        escalafon = node.get("escalafon")
        turns: list[dict[str, str]] = []
        if ask_escalafon and title in ask_escalafon:
            turns = [{"expects": "pedir_dato", "datum": "escalafon", "answer": escalafon or ""}]

        asked = {"titulo": title}
        if len((node.get("notes") or "").strip()) > ENOUGH:
            asked["nota"] = " ".join(node["notes"].split())[:200]
        unique = [d for d in documents(node) if shared[d] == 1]
        if unique:
            asked["documento"] = unique[0]

        for form, question in asked.items():
            cases.append(
                Case(
                    id=f"{form}:{sheet}",
                    form=form,
                    asked=question,
                    expects=expects,
                    # A case that expects to be asked for the escalafón must
                    # not carry it, or there is nothing to ask.
                    escalafon=None if turns else escalafon,
                    topic=topics.get(sheet),
                    turns=turns,
                )
            )
    return cases


def save(cases: list[Case], path: Path = OUT) -> str:
    """One JSON object per line, and a count of what the set covers."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as out:
        for case in cases:
            out.write(json.dumps(asdict(case), ensure_ascii=False) + "\n")

    by_form = Counter(c.form for c in cases)
    by_escalafon = Counter(c.escalafon or "a preguntar" for c in cases)
    groups: dict[str | None, set[str]] = defaultdict(set)
    for case in cases:
        groups[case.topic].add(case.expects["sheet"])
    lines = [
        f"{path}: {len(cases)} casos sobre {len({c.expects['sheet'] for c in cases})} hojas",
        "  por forma:     " + " · ".join(
            f"{form} {by_form[form]} ({overlap} de solapamiento)" for form, overlap in FORMS.items()
        ),
        "  por escalafón: " + " · ".join(f"{k} {v}" for k, v in sorted(by_escalafon.items())),
        f"  grupos temáticos cubiertos: {len(groups)}, "
        f"{sum(1 for t in groups if t is None)} sin grupo",
        f"  conversaciones que esperan un pedir_dato: {sum(1 for c in cases if c.turns)}",
    ]
    return "\n".join(lines)


def both_escalafones(graph: Graph) -> set[str]:
    """Sheet titles that **both** escalafones document, so the escalafón must

    be asked. §M16 §D measured four of them, and the days and the seniority
    differ in all four — `LICENCIA POR ADOPCION` is 45 days for a teacher and
    60 for an administrative agent. A set that handed the escalafón over
    would never exercise the one question the system has to ask.
    """
    import unicodedata

    def key(title: str) -> str:
        bare = unicodedata.normalize("NFD", (title or "").upper())
        folded = "".join(c for c in bare if unicodedata.category(c) != "Mn")
        return " ".join(re.sub(r"[^A-Z0-9 ]", " ", folded).split())[:46]

    seen: dict[str, set[str | None]] = defaultdict(set)
    titles: dict[str, set[str]] = defaultdict(set)
    for node in graph.nodes.values():
        if node.get("kind") == "sheet" and node.get("title"):
            seen[key(node["title"])].add(node.get("escalafon"))
            titles[key(node["title"])].add(node["title"])
    return {
        title
        for shape, escalafones in seen.items()
        if escalafones >= {"Docente", "General"}
        for title in titles[shape]
    }
