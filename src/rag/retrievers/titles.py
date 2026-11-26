"""The Manual's own licence names, asked as an index before the passages.

What a director types is **the name of a licence** — «se casa», «por
maternidad» — and until now the only thing the retriever compared that
against was running text: 1.667 passages of decree, statute and harvested
norm. The 86 titles the Manual gives its own sheets were in the graph as
nodes and in no index at all.

Measured over the eight hand-written cases, comparing the question against
those 86 titles alone names the right sheet in **5**; the whole fused
pipeline over the 1.667 passages names it in **2**.

**And it is an index of its own and not a layer of `RETRIEVABLE`** (`#111`).
Adding the titles to the corpus was tried and measured: inside the fused and
woven ranking the expected sheet lands at places **18, 25, 27 and 28** — in
the window of 30 for 4 of the 8 cases and inside `answer.CONSIDERED` for
**none** of them, because 86 short titles are 4,9% of the corpus and the
weave hands out turns by layer. Worse, it put a **wrong** sheet at place 2
on one case, and a sheet retrieved directly satisfies the entry rule by
construction —`Closure.of` counts the entry— so the rule that was chosen
over «the first node» degenerates into it. Separate, the titles answer the
question they are good at and the measured operating point of §M19 does not
move.

**It proposes, it does not decide.** `best` returns the title and the sheets
that carry it, and the caller asks the Verificador whether that title
answers the question — measured in §M39 rejecting exactly the error this
index makes with the highest confidence of the eight: «escalada» against
`ESTUDIOS CIENTIFICOS` scores 0,852 and is wrong.

**Why the sheets and not a sheet.** Measured, **17 of the 86** titles are
carried by more than one sheet, because the same licence is tabulated once
per escalafón. Returning one of them when the case does not say which
escalafón applies would answer one half of the staff in silence, which is
the failure `Ficha.answered_for` and `gate.decisive_gaps` exist to prevent.
So the ambiguity travels out of here intact.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rag.retrievers.hybrid import ASK, SAY, serves

#: Where `cli build` leaves the sheets as findable records.
TITLES = Path("data/processed/hojas.json")


@dataclass(frozen=True)
class Candidate:
    """A licence name the question may be asking for, and where it is.

    `nodes` holds every sheet that carries this title **and serves the
    escalafón asked about**, so more than one means the corpus cannot
    tell them apart on what the case says — not that the index is unsure.
    """

    title: str
    nodes: tuple[str, ...]
    affinity: float


def load_titles(path: Path = TITLES) -> list[dict]:
    """The findable sheets, or a loud failure.

    Raises rather than returning nothing: an index that silently holds no
    titles answers every question with «no candidate», which reads exactly
    like a question no licence covers.
    """
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing — run `make parse-corpus`")
    found = json.loads(path.read_text(encoding="utf-8"))
    if missing := [r for r in found if not r.get("node") or not r.get("text")]:
        raise ValueError(f"{len(missing)} findable sheets carry no node or no title")
    return found


class Titles:
    """The title index. Built once, asked per question.

    `encode` is handed in rather than built here so that this shares the
    embedder the passages were encoded with — two copies of the same model
    is a gigabyte of memory and, worse, two vector spaces that cannot be
    compared if either name ever changes.
    """

    def __init__(
        self,
        encode: Callable[[Sequence[str]], Any],
        records: list[dict] | None = None,
        path: Path = TITLES,
    ) -> None:
        self.records = records if records is not None else load_titles(path)
        self._encode = encode
        self._vectors: Any = None

    @property
    def vectors(self) -> Any:  # noqa: ANN401 — numpy, imported where it is used
        """The title vectors, encoded on first use with the passage prefix.

        `SAY` and not `ASK`: a title is a thing being looked for, and the
        two prefixes are two different spaces for this embedder.
        """
        if self._vectors is None:
            self._vectors = self._encode([SAY + r["text"] for r in self.records])
        return self._vectors

    def best(self, question: str, escalafon: str | None = None) -> Candidate | None:
        """The closest licence name, with every sheet that carries it.

        `None` when the escalafón allows no sheet at all, which is a
        corpus that cannot serve this case rather than a question with no
        answer — the caller reports it instead of treating it as a miss.
        """
        import numpy as np

        keep = serves(escalafon)
        allowed = [i for i, r in enumerate(self.records) if keep is None or keep(r)]
        if not allowed:
            return None
        asked = self._encode([ASK + question])[0]
        close = self.vectors[allowed] @ asked
        best = allowed[int(np.argmax(close))]
        title = self.records[best]["text"]
        return Candidate(
            title=title,
            nodes=tuple(
                sorted(self.records[i]["node"] for i in allowed
                       if self.records[i]["text"] == title)
            ),
            affinity=float(np.max(close)),
        )
