"""M10 - Does the embedder collapse in Spanish the way the cross-encoder did?

**Los números de §M10 en ESTADO se produjeron con la versión anterior de
esta medición y no con este código.** Cruzaba el objetivo por `(artículo,
inciso)` sobre todo el corpus, así que los artículos propios del Estatuto
contaban como respuesta. Eso queda corregido acá usando el muestreo de
`evaluation.sample`, pero volver a correrla no la haría comparable con el
sistema: sigue midiendo sobre dos capas de las cuatro que recupera
`RETRIEVABLE`, con su propio BM25. La decisión viva de embedder es la de
§M19, medida con el pipeline real sobre los 99 casos. Lo que esta
medición sigue aportando intacto es su sección A, separación controlada,
que no usa la muestra.

M4 measured the cátedra's cross-encoder and found its power to separate relevant
from irrelevant fall 22x on changing language. The embedder was never measured and
the project has been carrying that as an inference, marked `[i]` in ESTADO. It is
the weaker half of the hybrid to leave unmeasured: the cross-encoder only reorders
thirty candidates, while the dense arm decides which thirty those are.

Two models, and the comparison is as clean as it gets: same family, same size, same
384 dimensions. Only the training language changes.

  all-MiniLM-L6-v2                        the cátedra's, English-trained — the control
  paraphrase-multilingual-MiniLM-L12-v2   the same thing, trained on 50+ languages

Two measurements, because they answer different questions:

  A. The controlled pairs of M4, word for word, so the language effect is isolated
     from the content. Cosine similarity here, not the cross-encoder's logits — the
     numbers are NOT comparable across M4 and M10 in absolute terms, only within a
     model across languages.

  B. The real corpus — the 763 passages of the decree and the statute. Whether the
     embedder puts the one that answers above the 762 that do not is the only thing
     the pipeline needs, and it is where the controlled test stops predicting.

Four questions is a sample, not a benchmark. They are deliberately hard — none
shares a word with its answer — and the number that counts comes from the 70 to 80
of the evaluation set (#36). What they are enough to settle is the model choice,
because one of the two is not merely worse: it is inverted.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sentence_transformers import SentenceTransformer

sys.path.insert(0, "src")

from evaluation.sample import BY_HAND, derived, targets, unreachable
from kg.graph import load
from rag.retrievers.hybrid import WINDOW

#: Each model with the prefixes it was trained to expect. The E5 family
#: is asymmetric — it wants `query: ` on the question and `passage: ` on
#: the text — and measuring it without them is not a fair reading of a
#: weaker model, it is a misuse of a model that was never asked the
#: question the way it understands it.
MODELS = [
    ("all-MiniLM-L6-v2", "", "", "la cátedra, entrenado en inglés — control"),
    ("paraphrase-multilingual-MiniLM-L12-v2", "", "", "el mismo, multilingüe — 384 dim"),
    ("sentence-transformers/paraphrase-multilingual-mpnet-base-v2", "", "",
     "su hermano mayor — 768 dim"),
    ("intfloat/multilingual-e5-base", "query: ", "passage: ", "asimétrico — 768 dim"),
    ("intfloat/multilingual-e5-large", "query: ", "passage: ", "asimétrico — 1024 dim"),
]

#: Cuántos candidatos ve el reordenador, **importado y no copiado**: era
#: un `30` escrito acá, así que el día que `hybrid.WINDOW` se mueva esta
#: tabla mediría otra ventana sin decirlo — la regla 6 textual. M11, M12 y
#: M16 ya lo importaban; sólo este lo tenía a mano.
#:
#: Es el número que decide la
#: lectura de la tabla B: un pasaje que cae fuera de esta ventana no
#: llega al cross-encoder, así que **el peor caso importa más que la
#: mediana** — una mediana excelente con un caso en el puesto 261 es un
#: modelo que pierde esa pregunta entera.
RERANKED = WINDOW


# Word for word from M4, so the two measurements can be read together.
QUERY_ES = (
    "Que licencia corresponde a un docente para participar de un evento deportivo "
    "y con que condiciones?"
)
QUERY_EN = (
    "What leave is a teacher entitled to for participating in a sporting event, "
    "and under what conditions?"
)
RELEVANT_ES = (
    "La licencia por actividades deportivas no rentadas se acordara con goce de sueldo, "
    "cuando sea para justas internacionales, a requerimiento expreso del agente designado "
    "miembro integrante de delegacion, quien debera acompanar la constancia expedida por el "
    "Comite Olimpico Argentino."
)
RELEVANT_EN = (
    "Leave for non-paid sporting activities shall be granted with full pay when it is for "
    "international competitions, at the express request of the employee appointed as a member "
    "of the delegation, who must attach the certificate issued by the Argentine Olympic Committee."
)
IRRELEVANT_ES = (
    "El agente debera presentar la solicitud de licencia anual ordinaria antes del 31 de diciembre."
)
IRRELEVANT_EN = "The employee must submit the ordinary annual leave request before December 31."

def separation(
    model: SentenceTransformer, query: str, good: str, bad: str, ask: str = "", say: str = ""
) -> dict:
    """How far the model puts the relevant passage above the irrelevant one."""
    import numpy as np

    vectors = model.encode([ask + query, say + good, say + bad], normalize_embeddings=True)
    hit, miss = (float(np.dot(vectors[0], vectors[i])) for i in (1, 2))
    return {"relevante": hit, "irrelevante": miss, "separacion": hit - miss}


def controlled(model: SentenceTransformer, ask: str = "", say: str = "") -> None:
    for language, query, good, bad in (
        ("ingles", QUERY_EN, RELEVANT_EN, IRRELEVANT_EN),
        ("espanol", QUERY_ES, RELEVANT_ES, IRRELEVANT_ES),
    ):
        found = separation(model, query, good, bad, ask, say)
        print(
            f"    {language:8} relevante {found['relevante']:+.3f}  "
            f"irrelevante {found['irrelevante']:+.3f}  "
            f"separacion {found['separacion']:+.3f}"
        )


def over_the_corpus(
    model: SentenceTransformer,
    passages: list[dict],
    ask: str = "",
    say: str = "",
    cases: list | None = None,
    quiet: bool = False,
) -> list[int]:
    """Where the answering passage lands among the whole corpus."""
    import numpy as np

    texts = [say + p["text"] for p in passages]
    matrix = model.encode(texts, normalize_embeddings=True, batch_size=64, show_progress_bar=False)

    found: list[int] = []
    for question, node in ((c.question, c.node) for c in cases or BY_HAND):
        wanted = targets(passages, node)
        if not wanted:
            continue  # ajeno a este corpus de dos capas; `unreachable` lo lista
        scores = matrix @ model.encode(ask + question, normalize_embeddings=True)
        order = np.argsort(-scores)
        rank = min(int(np.where(order == w)[0][0]) + 1 for w in wanted)
        found.append(rank)
        if not quiet:
            print(f"    puesto {rank:5}  de {len(passages)}   «{question[:46]}»")
    return found


def lexical(passages: list[dict], cases: list | None = None) -> None:
    """BM25 over the same cases, as the reference line.

    Not to crown a winner: to show that where the dense arm fails, the
    lexical one is not waiting to catch it. The two are complementary in
    principle and both weak here, which is the finding.
    """
    import re
    import unicodedata

    import numpy as np
    import snowballstemmer
    from rank_bm25 import BM25Okapi

    stem = snowballstemmer.stemmer("spanish")

    def words(text: str) -> list[str]:
        """Folded and stemmed — and §M11 later retired the stemming.

        `deportivo` and `deportivas` do not match on raw tokens, and
        `acordará` and `acordara` are two words. Measured: the fair
        tokeniser takes BM25 from 22/24 to 23/24 on the derived cases
        and its median on the hard four from 270 to 191 — better, and
        still 0/4 inside the window. The handicap was real and it did
        not change the conclusion, which is worth knowing separately.

        Kept as it was run, so this script still reproduces the table of
        §M10. It is **not** what the retriever does now: this comparison
        never separated folding from stemming, and §M11 separated them
        over the full 1.507-passage corpus — folding alone got that same
        case and stemming cost one, by IDF dilution over the 744
        harvested pages this corpus does not contain.
        `rag.retrievers.hybrid.tokenize` folds and does not stem.
        """
        folded = unicodedata.normalize("NFD", text.lower())
        folded = "".join(c for c in folded if unicodedata.category(c) != "Mn")
        return [stem.stemWord(w) for w in re.findall(r"\w+", folded)]

    index = BM25Okapi([words(p["text"]) for p in passages])
    for question, node in ((c.question, c.node) for c in cases or BY_HAND):
        wanted = targets(passages, node)
        if not wanted:
            continue  # ajeno a este corpus de dos capas; `unreachable` lo lista
        order = np.argsort(-np.array(index.get_scores(words(question))))
        rank = min(int(np.where(order == w)[0][0]) + 1 for w in wanted)
        print(f"    puesto {rank:5}  de {len(passages)}   «{question[:46]}»")


def main() -> None:
    corpus = Path("data/processed")
    passages = [
        record
        for name in ("regimen", "estatuto")
        for record in json.loads((corpus / f"{name}.json").read_text(encoding="utf-8"))
    ]
    print(f"corpus: {len(passages)} pasajes — 2 capas de las 4 que recupera el sistema")
    graph = load()
    from_graph = derived(graph)
    for label, sample in (("a mano", BY_HAND), ("derivadas", from_graph)):
        absent = unreachable(passages, sample)
        print(f"  {label}: {len(sample)} casos, {len(absent)} sin pasaje en este corpus")
        if absent:
            from collections import Counter
            by_norm = Counter(case.node.split(":")[1] for case in absent)
            print(f"      fuera del puntaje, por norma: {dict(by_norm)}")
    print()

    for name, ask, say, what in MODELS:
        print(f"=== {name}  —  {what}")
        model = SentenceTransformer(name)
        print("  A. pares controlados (los mismos textos de M4)")
        controlled(model, ask, say)
        print("  B. sobre el corpus real: donde cae el pasaje que contesta")
        ranks = over_the_corpus(model, passages, ask, say)
        print("  C. los casos que el grafo deriva solo")
        wide = over_the_corpus(model, passages, ask, say, from_graph, quiet=True)
        if wide:
            print(
                f"    {len(wide)} casos · mediana {sorted(wide)[len(wide) // 2]} · "
                f"dentro de {RERANKED}: {sum(1 for r in wide if r <= RERANKED)}/{len(wide)}"
            )
        if ranks:
            inside = sum(1 for r in ranks if r <= RERANKED)
            print(
                f"    mediana {sorted(ranks)[len(ranks) // 2]}  peor {max(ranks)}  "
                f"dentro de los {RERANKED} que ve el reordenador: {inside}/{len(ranks)}"
            )
        print()

    print("=== BM25 (referencia: el otro brazo del hibrido)")
    lexical(passages)
    print("  C. los casos que el grafo deriva solo")
    lexical(passages, from_graph)


if __name__ == "__main__":
    main()
