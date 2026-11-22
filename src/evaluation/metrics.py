"""The IR metrics of the Teoría 1 rubric, as the cátedra computes them.

`precision_at_k`, `recall_at_k`, `ndcg_at_k` and `mrr` are **copied from**
`Teoria1/Codigo/RAG/raglib/metrics.py` rather than reimplemented, and that is
a decision §M11 paid for: it kept its own BM25 and the tokeniser handicap
stayed hidden for a week, because a measurement of a reimplementation
measures the reimplementation. Here it matters more — these four numbers are
what the rubric asks for by name, so they have to be the rubric's own
arithmetic and not ours.

`hit_rate_at_k` is not in that file. Lámina 44 names it separately —
«Hit rate@k: % de queries con ≥1 pasaje válido en top-k» — and with a
single relevant passage per case it coincides with recall; with more than
one it does not, which is why both are reported.
"""

from __future__ import annotations

import math


def precision_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return 0.0 if k == 0 else sum(d in relevant for d in ranked[:k]) / k


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return 0.0 if not relevant else sum(d in relevant for d in ranked[:k]) / len(relevant)


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    gain = sum(
        (1.0 if d in relevant else 0.0) / math.log2(i + 2) for i, d in enumerate(ranked[:k])
    )
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return 0.0 if ideal == 0 else gain / ideal


def mrr(ranked: list[str], relevant: set[str]) -> float:
    for position, found in enumerate(ranked, start=1):
        if found in relevant:
            return 1.0 / position
    return 0.0


def hit_rate_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    """Whether **any** relevant passage made the top k. Lámina 44's own."""
    return float(bool(relevant) and any(d in relevant for d in ranked[:k]))


#: El corte al que reportan las mediciones §M: cuántos casos caen en los
#: primeros diez. **No es el punto de operación** — eso es
#: `answer.CONSIDERED`, que §M19 fijó en 5 midiendo fichas equivocadas y
#: no posiciones. Son dos preguntas distintas y confundirlas es el error
#: que §M19 encontró: un corte de reporte sobre el ranking no dice cuál
#: pasaje entra primero a la clausura.
REPORTED_AT = 10


def place(order: list[int], wanted: set[int]) -> int | None:
    """Dónde cae el primer pasaje que contesta, en base 1, o `None`.

    La base de MRR —que es `1 / place`— y lo que las §M reportan como
    «dentro de los diez». Vivía en `M11` y la importaban tres scripts más.
    """
    for position, i in enumerate(order, start=1):
        if i in wanted:
            return position
    return None
