"""The hybrid retriever: lexical and dense, fused, then woven.

Each stage is here because it was measured over this corpus, in
`docs/ESTADO.md` §M10 and §M11 — including the one that was measured and
then **turned off**:

  BM25        finds «justas internacionales» when the words are there.
              On the 24 cases whose query repeats the sheet's own title
              it reaches 23 of 24. On four questions written the way a
              director writes them, sharing no word with the answer, it
              reaches **0 of 4**.
  denso       finds the passage when the words differ. The other way
              round: it carries the four hard ones and is beaten by
              BM25 on the literal ones.
  RRF         fuses by position and not by score, which is what lets
              two scales that mean nothing to each other be combined.
  tejido      makes the three layers take turns, because the harvested
              one is whole pages and wins the fusion on length alone.
  reordenador reads query and passage together. **Off by default**: on
              both samples of §M11 it loses cases in the top ten and
              gains none, which is M4's finding arriving downstream.

Neither arm dominates, which is the whole argument for fusing them —
and it is `Weighted/RRF gain` of the Teoría 1 rubric, the improvement of
the hybrid over each signal on its own. Measured on the 24 derived
cases: BM25 18, denso 18, the two fused and woven **20**.

Three things here are ours rather than the cátedra's, and all three were
measured before being chosen. The tokeniser folds and stems in Spanish:
`raglib.simple_tokenize` lowercases and splits, which leaves `deportivo`
and `deportivas` as different words and cost BM25 a point of 24. The
weave replaces the rubric's `per_doc_cap`, for the reason written where
it is defined. And the dense arm carries the `query:`/`passage:` prefixes
that E5 was trained to expect — forgetting them is not a worse reading
of the model, it is asking it a question in a form it was never taught.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

#: The models M10 settled on. The dense one is asymmetric and the
#: prefixes are part of it, so they travel together: a name without its
#: prefixes is an invitation to use it wrong.
DENSE = "intfloat/multilingual-e5-large"
ASK, SAY = "query: ", "passage: "
#: The multilingual cross-encoder M5 chose over the cátedra's English one.
#: Available and **not the default**: measured over both samples of M11 it
#: costs a case of 4 and two of 24 in the top ten and never gains one.
#: `Hybrid(reranker=RERANKER)` turns it on, which is how M11 measures it.
RERANKER = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"

#: How many candidates each arm offers, and how wide the window is that
#: reaches the drafter. The window is what the reranker would read pair by
#: pair when it is on, so a passage below it is lost whatever the
#: cross-encoder would have said about it.
PER_ARM = 50
WINDOW = 30

#: Reciprocal rank fusion, as `raglib/fusion.py` has it. Kept at 60
#: because that is the value the cátedra's code uses and nothing here
#: measured a better one.
RRF_K = 60.0

_WORD = re.compile(r"\w+")


def tokenize(text: str) -> list[str]:
    """Words, folded and stemmed, for the lexical arm.

    Spanish inflects, and a legal text and a director's question inflect
    differently: the decree says `actividades deportivas` and the
    director writes `un torneo deportivo`. Without stemming those share
    nothing. Measured in §M10: folding and stemming moves BM25 from 22
    of 24 to 23, and its median on the hard questions from 270 to 191.

    The two steps are not redundant, but less overlapping than it looks:
    Snowball's Spanish stemmer already drops the accent of the suffixes
    it cuts, so `acordará` and `acordara` meet at `acord` either way.
    What folding adds is the diaeresis, which the stemmer keeps —
    counted over the corpus, `antigüedad` appears 505 times and
    `antiguedad` 15, and seniority is a column of every ficha. It does
    not rescue the 36 occurrences the OCR broke into `antigiedad` or
    `antiglledad`: nothing at this layer does.
    """
    stemmer = _stemmer()
    folded = unicodedata.normalize("NFD", (text or "").lower())
    folded = "".join(c for c in folded if unicodedata.category(c) != "Mn")
    return [stemmer.stemWord(word) for word in _WORD.findall(folded)]


def _stemmer() -> object:
    global _CACHED_STEMMER
    if _CACHED_STEMMER is None:
        import snowballstemmer

        _CACHED_STEMMER = snowballstemmer.stemmer("spanish")
    return _CACHED_STEMMER


_CACHED_STEMMER = None


def fuse(*ranked: list[int], k: float = RRF_K) -> list[int]:
    """Combine ranked lists by position, as `raglib/fusion.py` does.

    By position and not by score on purpose: BM25 returns an unbounded
    sum of term weights and the dense arm a cosine in [-1, 1]. There is
    no honest way to add those, and every way of normalising them
    smuggles in an assumption about their distributions. Positions have
    no units.
    """
    scores: dict[int, float] = {}
    for order in ranked:
        for position, item in enumerate(order):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + position + 1.0)
    return [item for item, _ in sorted(scores.items(), key=lambda s: -s[1])]


def weave(order: list[int], records: list[dict]) -> list[int]:
    """Re-order so the layers take turns, keeping each layer's own order.

    `Diversidad por documento` of the Teoría 1 rubric, which prescribes a
    `per_doc_cap`. A cap is the wrong instrument for *this* corpus: the
    harvested layer is 744 whole pages of median 348 words against the
    decree's 124 provisions of median 50, so it wins the fusion on length
    and takes 63% of the window. Capping it either discards the answer when
    the answer is the fourth of its layer, or — pushing the overflow back
    instead of dropping it — barely changes the composition at all.
    Measured over the 28 cases of M11:

      sin nada      a mano 2/4 en la ventana · derivadas 20/24 · 63% cosechadas
      descarta 3    a mano 2/4              · derivadas 20/24 · 34%
      promueve 3    a mano 3/4              · derivadas 21/24 · 61%
      round robin   a mano 4/4              · derivadas 21/24 · 38%

    Taking turns is best or tied-best on every hit count of both samples,
    bounds the composition near a third per layer **by construction**, and
    discards nothing — so there is no cap to tune and no number here that
    had to be chosen. A layer with fewer candidates simply runs out and the
    others go on.
    """
    queues: dict[str, list[int]] = {}
    for i in order:
        queues.setdefault(records[i].get("corpus", ""), []).append(i)
    taking_turns: list[int] = []
    while any(queues.values()):
        for queue in queues.values():
            if queue:
                taking_turns.append(queue.pop(0))
    return taking_turns


@dataclass
class Retrieved:
    """One passage the retriever offers, with where it came from.

    `found_by` is not decoration: it is what `Weighted/RRF gain` needs
    reported, and what tells a tuning session whether an arm is earning
    its latency.
    """

    record: dict
    rank: int
    found_by: tuple[str, ...] = field(default_factory=tuple)
    score: float | None = None

    @property
    def text(self) -> str:
        return self.record["text"]

    @property
    def citation(self) -> str | None:
        return self.record.get("citation")


CORPUS = Path("data/processed")
VECTORS = Path("data/interim/vectors")

#: Which files hold text to retrieve. Three of the six, and the three
#: left out are left out for different reasons.
#:
#: The **index** holds claims about where a licence is documented, not
#: text to answer from; returning one would hand back a pointer as if
#: it were a passage.
#:
#: The **ficha** and the **circuito** have no running text at all — a
#: ficha is twelve fields and a circuito is a drawing. They are not
#: missing from the answer: they are reached from the passage that
#: grounds them, through `grounded_in` and `has_procedure`, which is
#: the graph expansion of #27. Retrieving them by similarity would be
#: asking a question of a form, and the form has no prose to match.
RETRIEVABLE = ("regimen", "estatuto", "cosechadas")


def load_corpus(corpus: Path = CORPUS) -> list[dict]:
    """Every record that can be returned as an answer, in a stable order.

    Stable because the vector cache is keyed by position: a corpus that
    comes back in a different order would silently pair each passage
    with another's vector, and nothing downstream could tell.
    """
    found: list[dict] = []
    for name in RETRIEVABLE:
        path = corpus / f"{name}.json"
        if not path.exists():
            continue
        for record in json.loads(path.read_text(encoding="utf-8")):
            if record.get("text"):
                found.append({**record, "corpus": name})
    return found


class Hybrid:
    """BM25 and dense, fused and woven.

    Built once and asked many times: the lexical index and the passage
    vectors are the expensive part and neither depends on the query.
    """

    def __init__(
        self,
        records: list[dict] | None = None,
        dense: str = DENSE,
        reranker: str | None = None,
        cache: Path | None = VECTORS,
    ) -> None:
        from rank_bm25 import BM25Okapi

        self.records = records if records is not None else load_corpus()
        if not self.records:
            raise ValueError("no corpus to retrieve from — run `make parse-corpus` first")
        self.lexical = BM25Okapi([tokenize(r["text"]) for r in self.records])
        self.dense_name, self.reranker_name = dense, reranker
        # Records handed in get no disk cache. The stamp below is the model
        # and the count, and two different lists of 1.507 passages share
        # both — that cache hit would pair every text with another's
        # vector and nothing downstream could tell.
        self.cache = cache if records is None else None
        self._dense = None
        self._vectors = None
        self._reranker = None

    # --- the expensive halves, built on first use -----------------------

    @property
    def dense(self) -> object:
        if self._dense is None:
            from sentence_transformers import SentenceTransformer

            self._dense = SentenceTransformer(self.dense_name)
        return self._dense

    @property
    def vectors(self) -> object:
        """The passage vectors, read from disk when they are still valid.

        Keyed by the model and by how many passages there are. Not a
        content hash: the corpus is rebuilt often and rehashing 1.507
        texts on every start costs more than it saves. The count catches
        a rebuilt corpus, and `make parse-corpus` is the moment to
        expect a re-encode.

        A count is only enough because the only thing it has to tell
        apart is one build of the corpus from the next. That is why
        `__init__` switches the cache off when the records are handed in
        rather than loaded: a caller's own list of the same length would
        hit the same file.
        """
        if self._vectors is not None:
            return self._vectors

        import numpy as np

        stamp = f"{self.dense_name.replace('/', '_')}.{len(self.records)}.npy"
        path = (self.cache / stamp) if self.cache else None
        if path and path.exists():
            self._vectors = np.load(path)
            return self._vectors

        self._vectors = self.dense.encode(
            [SAY + r["text"] for r in self.records],
            normalize_embeddings=True,
            batch_size=32,
            show_progress_bar=False,
        )
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            np.save(path, self._vectors)
        return self._vectors

    @property
    def reranker(self) -> object | None:
        if self._reranker is None and self.reranker_name:
            from sentence_transformers import CrossEncoder

            self._reranker = CrossEncoder(self.reranker_name)
        return self._reranker

    # --- the query path -------------------------------------------------

    def lexically(
        self, question: str, top: int = PER_ARM, allowed: set[int] | None = None
    ) -> list[int]:
        import numpy as np

        scores = np.asarray(self.lexical.get_scores(tokenize(question)))
        order = (
            np.argsort(-scores)
            if allowed is None
            else sorted(allowed, key=lambda i: -scores[i])
        )
        # Only what the query actually matched. BM25 scores every passage,
        # and a zero means no term in common — offering those as
        # candidates fills the fusion with whatever happened to sort first
        # among the ties.
        return [int(i) for i in order[:top] if scores[i] > 0]

    def densely(
        self, question: str, top: int = PER_ARM, allowed: set[int] | None = None
    ) -> list[int]:
        import numpy as np

        asked = self.dense.encode(ASK + question, normalize_embeddings=True)
        close = self.vectors @ asked
        order = (
            np.argsort(-close)
            if allowed is None
            else sorted(allowed, key=lambda i: -close[i])
        )
        return [int(i) for i in order[:top]]

    def search(
        self,
        question: str,
        top: int = 10,
        window: int = WINDOW,
        keep: Callable[[dict], bool] | None = None,
    ) -> list[Retrieved]:
        """Both arms, fused, reordered, and cut to `top`.

        `keep` is a predicate on a record, and each arm takes its top
        `PER_ARM` **from inside** what the predicate allows — it is not a
        filter over the results. Filtering afterwards spends both
        candidate budgets on passages the case cannot use and returns
        fewer than asked for: on an escalafón that is half the corpus it
        would throw away about half of every arm, and on a narrow
        predicate, nearly all of it. The escalafón filter of #26 is
        exactly that kind of predicate.
        """
        allowed = {i for i, r in enumerate(self.records) if keep(r)} if keep else None
        lexical = self.lexically(question, PER_ARM, allowed)
        dense = self.densely(question, PER_ARM, allowed)

        arms = {"bm25": set(lexical), "denso": set(dense)}
        order = weave(fuse(lexical, dense), self.records)[:window]
        if not order:
            return []

        if self.reranker:
            pairs = [(question, self.records[i]["text"]) for i in order]
            scores = self.reranker.predict(pairs)
            ranked = sorted(zip(order, scores, strict=True), key=lambda s: -s[1])
        else:
            ranked = [(i, None) for i in order]

        return [
            Retrieved(
                record=self.records[i],
                rank=place,
                found_by=tuple(name for name, found in arms.items() if i in found),
                score=None if score is None else float(score),
            )
            for place, (i, score) in enumerate(ranked[:top], start=1)
        ]
