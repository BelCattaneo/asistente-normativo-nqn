"""M12 - ¿HyDE rescata las preguntas que ningún brazo encuentra?

§M11 dejó un agujero que ninguna de sus etapas toca: sobre las cuatro preguntas
escritas como las escribe un directivo, BM25 saca **0 de 4** y no entra ni en la
ventana, y el denso 2 de 4. La causa es que la pregunta no comparte una palabra
con la respuesta — «me caso el mes que viene» contra «matrimonio del agente».

HyDE es la técnica que la materia propone para eso. `Clase1_PLN3.pdf` lámina 28,
«RAG - Estrategias de Recuperación», la lista junto a query rewriting, query
decomposition y multi-query: *«HyDE embeddings hipotéticos — Embeddings
hipotéticos mejoran recuperación y QA»*. El mecanismo: en vez de buscar con la
pregunta, se le pide a un LLM que **escriba el pasaje que la contestaría** y se
busca con ése. El pasaje hipotético puede ser fáctualmente falso y servir igual,
porque lo único que aporta es el **vocabulario** del documento que se busca.

Dos cosas se miden por separado, porque son dos apuestas distintas:

  el brazo denso    HyDE le acerca un texto largo a textos largos. Es lo que
                    el paper original propone.
  el brazo léxico   es donde la apuesta es más fuerte: BM25 falla por
                    vocabulario, que es exactamente lo que HyDE inyecta. Si
                    HyDE sirve para algo acá, tendría que verse primero sobre
                    BM25, que hoy está en 0 de 4.

Y se controla un confundidor que ya mordió en §M10: **el prefijo**. E5 es
asimétrico y el pipeline manda `query: ` en la consulta y `passage: ` en el
texto. Un pasaje hipotético *es* un pasaje, así que mandarlo con `query: ` lo
trata como pregunta y con `passage: ` vuelve la comparación simétrica — que es
otra tarea. Se miden los dos y se reporta la diferencia.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, "src")

import numpy as np  # noqa: E402

from rag.retrievers.hybrid import (  # noqa: E402
    ASK,
    PER_ARM,
    SAY,
    WINDOW,
    Hybrid,
    fuse,
    weave,
)

sys.path.insert(0, "scripts/measurements")
from evaluation.metrics import REPORTED_AT as TOP  # noqa: E402
from evaluation.metrics import place  # noqa: E402
from evaluation.sample import BY_HAND, derived, targets  # noqa: E402
from kg.build import load  # noqa: E402

#: Which generator writes the hypothetical passages. Pass another as argv[1]
#: to re-measure with it; the cache is keyed by model, so each one keeps its
#: own generations and nothing is silently reused.
#:
#: `qwen2.5:3b` was first, small on purpose: if a 3B is enough to supply the
#: vocabulary, the finding is stronger, because the stage would not depend on
#: having a good model of the domain. It was not enough, so the obvious
#: objection — «you used a small model» — had to be closed with a number.
#:
#: `gemma2:9b` is the answer to it, and it is not an arbitrary bigger model.
#: Couto Seller et al., *Evaluating Compact LLMs for Zero-Shot Iberian
#: Language Tasks on End-User Devices* (arXiv 2504.03312) measures ten
#: compact models on five Iberian languages, and Gemma 2-9B leads Spanish
#: generation: ChrF 0.532 and BLEU 0.233 on Flores, above Llama-3.1-8B
#: (0.510), Qwen2.5-7B (0.473) and even Mistral Small 3-24B. The same paper
#: shows the 3B class collapsing on generation — Ministral-3B-it scores ChrF
#: 0.080 and BLEU 0.001 in Spanish — and, against intuition, Salamandra, the
#: Spanish-trained model of the Barcelona Supercomputing Center, landing
#: below the general multilingual ones (ChrF 0.479).
GENERATOR = "gemma2:9b"
BASELINE = "qwen2.5:3b"
OLLAMA = "http://localhost:11434/api/generate"

#: Written **once**, generic, and frozen before any case was generated. It
#: never names a licence, an article or a number, and there is no per-case
#: variant — but it was written by someone who knows the corpus, and that is
#: declared rather than corrected: the 24 derived cases are the counter-sample,
#: because those labels come off the graph and not from me.
PROMPT = "\n".join([
    "Sos un redactor de normativa laboral de la provincia de Neuquen.",
    "Un directivo escolar plantea:",
    "",
    '"{question}"',
    "",
    "Escribi el articulo del decreto provincial que resolveria ese planteo,",
    "como si lo copiaras del boletin oficial. Nombra la situacion con el",
    "termino formal que usaria la norma, no con las palabras del directivo.",
    "Usa el vocabulario del decreto: agente, licencia, goce de haberes, se",
    "acordara, dias corridos, antiguedad. Un solo parrafo. Sin explicaciones,",
    "sin markdown, sin titulos.",
])

CACHE = Path("data/interim/hyde")


#: The same idea asked for **terse**, which is the second half of the
#: measurement. The provisions of this decree are line items —
#: `g) Matrimonio: - Del agente: diez (10) días laborables.` is the whole
#: passage, 50 words is the median of the layer — while the paragraph the
#: first prompt asks for runs to about 150 and arrives full of legal
#: furniture that matches other passages better. If dilution is the
#: mechanism, this prompt recovers what the other one loses.
TERSE = "\n".join([
    "Un directivo escolar de Neuquen pregunta:",
    "",
    '"{question}"',
    "",
    "Respondé SOLO con el nombre formal que la normativa laboral le daria a",
    "esa situacion, y la unidad en que se mide el beneficio. Maximo diez",
    "palabras. Sin explicaciones, sin verbos, sin oraciones completas.",
])


def imagined(
    question: str,
    cache: Path = CACHE,
    model: str | None = None,
    prompt: str | None = None,
) -> str:
    """The hypothetical passage, generated once and kept.

    Cached so the measurement reproduces without the model loaded, and so a
    re-run costs nothing. Keyed by model **and** by the prompt, because
    changing either makes a different measurement and silently reusing the
    old generations would hide that.
    """
    import hashlib
    import urllib.request

    model, prompt = model or GENERATOR, prompt or PROMPT
    stamp = hashlib.sha256((model + prompt).encode()).hexdigest()[:12]
    path = cache / f"{model.replace(':', '_')}.{stamp}.json"
    held = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if question in held:
        return held[question]

    body = json.dumps({
        "model": model,
        "prompt": prompt.format(question=question),
        "stream": False,
        "options": {"temperature": 0.2, "num_predict": 200, "seed": 7},
    }).encode()
    request = urllib.request.Request(OLLAMA, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as answer:
        written = json.loads(answer.read())["response"].strip()

    held[question] = written
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(held, ensure_ascii=False, indent=1), encoding="utf-8")
    return written


def densely(hybrid: Hybrid, text: str, prefix: str, top: int = PER_ARM) -> list[int]:
    """The dense arm with the prefix named explicitly, which is the point."""
    asked = hybrid.dense.encode(prefix + text, normalize_embeddings=True)
    return [int(i) for i in np.argsort(-(hybrid.vectors @ asked))[:top]]


def pipeline(hybrid: Hybrid, lexical: list[int], dense: list[int]) -> list[int]:
    """What ships: fuse the two arms and let the layers take turns."""
    return weave(fuse(lexical, dense), hybrid.records)


def arms(
    hybrid: Hybrid, question: str, written: str, terse: str
) -> dict[str, list[int]]:
    """Every variant worth comparing, over one case."""
    by_question = hybrid.lexically(question, PER_ARM)
    by_written = hybrid.lexically(written, PER_ARM)
    by_both = hybrid.lexically(question + " " + written, PER_ARM)
    by_terse = hybrid.lexically(terse, PER_ARM)
    by_question_terse = hybrid.lexically(question + " " + terse, PER_ARM)
    asked = densely(hybrid, question, ASK)
    said = densely(hybrid, written, SAY)
    as_query = densely(hybrid, written, ASK)
    both = densely(hybrid, question + " " + written, ASK)
    short = densely(hybrid, terse, ASK)
    question_terse = densely(hybrid, question + " " + terse, ASK)
    return {
        # the two arms alone, to see which one HyDE actually moves
        "bm25 · pregunta": by_question,
        "bm25 · hyde": by_written,
        "bm25 · pregunta+hyde": by_both,
        "bm25 · hyde corto": by_terse,
        "bm25 · pregunta+corto": by_question_terse,
        "denso · pregunta": asked,
        "denso · hyde (passage:)": said,
        "denso · hyde (query:)": as_query,
        "denso · pregunta+hyde": both,
        "denso · hyde corto": short,
        "denso · pregunta+corto": question_terse,
        # the whole pipeline, which is what a decision would change
        "pipeline · pregunta": pipeline(hybrid, by_question, asked),
        "pipeline · hyde": pipeline(hybrid, by_written, said),
        "pipeline · pregunta+hyde": pipeline(hybrid, by_both, both),
        "pipeline · hyde corto": pipeline(hybrid, by_terse, short),
        "pipeline · pregunta+corto": pipeline(
            hybrid, by_question_terse, question_terse
        ),
        # and asking twice, fusing the two rankings — multi-query of lámina 28
        "pipeline · las dos consultas": weave(
            fuse(by_question, asked, by_written, said), hybrid.records
        ),
    }


def run(hybrid: Hybrid, cases: list, name: str) -> None:
    found: dict[str, list[int | None]] = {}
    for question, node in cases:
        wanted = targets(hybrid.records, node)
        if not wanted:
            continue
        written, terse = imagined(question), imagined(question, prompt=TERSE)
        for key, order in arms(hybrid, question, written, terse).items():
            found.setdefault(key, []).append(place(order, wanted))

    total = len(next(iter(found.values())))
    print(f"=== {name}: {total} casos sobre {len(hybrid.records)} pasajes")
    header = f"{'top-' + str(TOP):>8} {'top-' + str(WINDOW):>8} {'mediana':>9} {'fuera':>6}"
    print(f"    {'':26} {header}")
    for key, places in found.items():
        got = sorted(p for p in places if p)
        median = got[len(got) // 2] if len(got) > total / 2 else None
        print(
            f"    {key:26} {sum(1 for p in places if p and p <= TOP):>4}/{total:<3}"
            f" {sum(1 for p in places if p and p <= WINDOW):>4}/{total:<3}"
            f" {median if median else '—':>9} {total - len(got):>6}"
        )
    print()


def show(cases: list, how_many: int = 2) -> None:
    """A couple of generations in full, because the table cannot show them."""
    print("=== qué escribe el generador (muestra)")
    for question, _ in cases[:how_many]:
        print(f"    «{question}»")
        print(f"    párrafo -> {imagined(question)[:220]}")
        print(f"    corto   -> {imagined(question, prompt=TERSE)[:120]}\n")


def main() -> None:
    global GENERATOR
    if len(sys.argv) > 1:
        GENERATOR = sys.argv[1]
    hybrid = Hybrid()
    print(f"corpus: {len(hybrid.records)} pasajes · generador: {GENERATOR}\n")
    by_hand, from_graph = BY_HAND, derived(load())
    show(by_hand)
    run(hybrid, by_hand, "escritas a mano (ninguna comparte palabra con su respuesta)")
    run(hybrid, from_graph, "derivadas del grafo (el título de la hoja vs. su artículo)")


if __name__ == "__main__":
    main()
