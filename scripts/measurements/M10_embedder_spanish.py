"""M10 - Does the embedder collapse in Spanish the way the cross-encoder did?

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
from pathlib import Path

from sentence_transformers import SentenceTransformer

CONTROL = "all-MiniLM-L6-v2"
MULTILINGUAL = "paraphrase-multilingual-MiniLM-L12-v2"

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

#: What a director would actually type, and the passage that answers it. The
#: query never shares the words of its answer — that is the point: «evento
#: deportivo» against «justas internacionales», «me caso» against «matrimonio del
#: agente». A retriever that only works when the words match is not needed here.
CASES = [
    ("un profesor fue convocado a un torneo, que licencia le corresponde", 7, "h"),
    ("me caso el mes que viene, cuantos dias me dan", 6, "g"),
    ("tengo que rendir una materia de la facultad", 6, "c"),
    ("mi mama esta internada y tengo que acompanarla", 4, "e"),
]


def separation(model: SentenceTransformer, query: str, good: str, bad: str) -> dict:
    """How far the model puts the relevant passage above the irrelevant one."""
    import numpy as np

    vectors = model.encode([query, good, bad], normalize_embeddings=True)
    hit, miss = (float(np.dot(vectors[0], vectors[i])) for i in (1, 2))
    return {"relevante": hit, "irrelevante": miss, "separacion": hit - miss}


def controlled(model: SentenceTransformer) -> None:
    for language, query, good, bad in (
        ("ingles", QUERY_EN, RELEVANT_EN, IRRELEVANT_EN),
        ("espanol", QUERY_ES, RELEVANT_ES, IRRELEVANT_ES),
    ):
        found = separation(model, query, good, bad)
        print(
            f"    {language:8} relevante {found['relevante']:+.3f}  "
            f"irrelevante {found['irrelevante']:+.3f}  "
            f"separacion {found['separacion']:+.3f}"
        )


def over_the_corpus(model: SentenceTransformer, passages: list[dict]) -> None:
    """Where the answering passage lands among the whole corpus."""
    import numpy as np

    texts = [p["text"] for p in passages]
    matrix = model.encode(texts, normalize_embeddings=True, batch_size=64, show_progress_bar=False)

    for question, article, inciso in CASES:
        wanted = [
            i
            for i, p in enumerate(passages)
            if p.get("article") == article and p.get("inciso") == inciso
        ]
        if not wanted:
            print(f"    Art. {article}° {inciso}) no esta en el corpus — se omite")
            continue
        scores = matrix @ model.encode(question, normalize_embeddings=True)
        order = np.argsort(-scores)
        rank = min(int(np.where(order == w)[0][0]) + 1 for w in wanted)
        print(f"    puesto {rank:5}  de {len(passages)}   «{question[:46]}»")


def lexical(passages: list[dict]) -> None:
    """BM25 over the same cases, as the reference line.

    Not to crown a winner: to show that where the dense arm fails, the
    lexical one is not waiting to catch it. The two are complementary in
    principle and both weak here, which is the finding.
    """
    import re

    import numpy as np
    from rank_bm25 import BM25Okapi

    def words(text: str) -> list[str]:
        return re.findall(r"\w+", text.lower())

    index = BM25Okapi([words(p["text"]) for p in passages])
    for question, article, inciso in CASES:
        wanted = [
            i
            for i, p in enumerate(passages)
            if p.get("article") == article and p.get("inciso") == inciso
        ]
        if not wanted:
            continue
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
    print(f"corpus: {len(passages)} pasajes\n")

    for name in (CONTROL, MULTILINGUAL):
        print(f"=== {name}")
        model = SentenceTransformer(name)
        print("  A. pares controlados (los mismos textos de M4)")
        controlled(model)
        print("  B. sobre el corpus real: donde cae el pasaje que contesta")
        over_the_corpus(model, passages)
        print()

    print("=== BM25 (referencia: el otro brazo del hibrido)")
    lexical(passages)


if __name__ == "__main__":
    main()
