"""The hybrid retriever: lexical and dense, fused, then woven.

Each stage is here because it was measured over this corpus, in
`docs/ESTADO.md` §M10 and §M11:

  BM25        finds «justas internacionales» when the words are there.
              On the 24 cases whose query repeats the sheet's own title
              it reaches 18 of 24 in the top ten. On four questions
              written the way a director writes them, sharing no word
              with the answer, it reaches **0 of 4** — and does not even
              enter the window.
  denso       finds the passage when the words differ. The other way
              round: it carries the four hard ones, and on the literal
              ones it is **beaten** by BM25 — 15 of 24 against 18.
  RRF         fuses by position and not by score, which is what lets
              two scales that mean nothing to each other be combined.
  tejido      makes the three layers take turns, because the harvested
              one is whole pages and wins the fusion on length alone.
  reordenador reads query and passage together. **Off by default**: it
              has never gained a case in three measurement setups.

Neither arm dominates, which is the whole argument for fusing them —
and it is `Weighted/RRF gain` of the Teoría 1 rubric, the improvement of
the hybrid over each signal on its own. Measured on the 24 derived
cases, in the top ten: BM25 18, denso 15, the two fused and woven
**20**. On the four by hand the fusion alone is *worse* than the dense
arm (1 of 4 against 2) and the weave is what recovers it.

Two things here are ours rather than the cátedra's. The tokeniser folds
accents, for the reason written at `tokenize` — and it does **not** stem,
which is a step this module carried until §M11 measured it costing a
case of 24. The weave replaces the rubric's `per_doc_cap`, for the reason
written where it is defined. The dense arm's `query:`/`passage:` prefixes
are not ours: they are E5's own convention, and forgetting them is not a
worse reading of the model but asking it a question in a form it was
never taught.
"""

from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from common import telemetry
from rag.ingestion.harvested import ARTICULATED

#: The dense arm. Asymmetric, and the prefixes are part of it, so they
#: travel together: a name without its prefixes is an invitation to use it
#: wrong.
#:
#: **It was `e5-large` and §M19 changed it.** §M10 compared five embedders
#: and chose the large one over this by 24 of 24 against 23 of 24 — the
#: criterion being how many cases fall inside the 30-candidate window the
#: reranker reads. That criterion died when §M19 measured the operating
#: point at **5** candidates with the reranker **on**, and remeasured
#: against what the system actually produces:
#:
#:                    aciertos   erradas   precisión   dim
#:   e5-large            44        10         81%      1024
#:   e5-base             45         8         85%       768
#:   mpnet-base-v2       45        11         80%       768
#:
#: The base model **dominates** the large one — more right, fewer wrong —
#: at two thirds of the dimensions, so the switch costs nothing. §M10 was
#: right under its own question and wrong for the system, which is the
#: third time in this project that the question decided the answer.
DENSE = "intfloat/multilingual-e5-base"
ASK, SAY = "query: ", "passage: "
#: The multilingual cross-encoder M5 chose over the cátedra's English one.
#: Available and **not the default**. It has now been measured in three
#: setups — the first with the target of each case defined wrongly, then
#: corrected, then with the stemming gone — and in none of them did it
#: gain a case: it costs two of the 24 derived in the top ten and is
#: neutral on the 4 by hand. Two cases of 28 is thin evidence, which is
#: why the direction being the same in all three is what carries it, and
#: #36 re-decides with the large set.
#: `Hybrid(reranker=RERANKER)` turns it on, which is how §M11 measures it.
RERANKER = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"

#: How many candidates each arm offers, and how wide the window is that
#: reaches the drafter. The window is what the reranker would read pair by
#: pair when it is on, so a passage below it is lost whatever the
#: cross-encoder would have said about it.
PER_ARM = 50
WINDOW = 30

#: Si el reordenador **decide** el orden final o solo opina sobre él.
#:
#: Es una decisión de producto, tomada con la tabla de §M35, y no un
#: parámetro de tuning. Las tres conductas, sobre los 100 casos:
#:
#:     modo            acierta  FICHA EQUIVOCADA  sin entrada  precisión
#:     decidiendo           52                 8           15        87%
#:     opinando             57                15            4        79%
#:     sin reordenador      55                21            1        72%
#:
#: **Decidiendo**, y el canje está medido: opinar compra 5 respuestas
#: correctas al precio de **7 fichas equivocadas más**. Una ficha
#: equivocada es una ficha completa y confiada de la licencia **que no
#: corresponde**, en la mano de un directivo que la firma; un «sin
#: entrada» es el sistema diciendo que no puede, y eso ya tiene su
#: maquinaria —`interfaces/derivation.py` lo deriva a Dirección de
#: Personal con el sello de vigencia—. Los 8 errores no tienen red; los
#: 15 «no sé» sí.
#:
#: Es además la preferencia que el proyecto ya reveló dos veces: §M19
#: eligió prender el reordenador justamente por partir a la mitad las
#: fichas equivocadas, y `CONSIDERED = 5` se eligió porque informar a 20
#: diría «32 fichas equivocadas» donde el sistema emite 10.
#:
#: `[!]` **Y el mecanismo sigue siendo el que `fuse` prohíbe**, a
#: sabiendas. `fuse` une por posición porque las escalas de BM25 y del
#: denso no tienen unidades comunes; el logit del cross-encoder es una
#: tercera escala sin unidades, así que dejarlo mandar es exactamente lo
#: que ese razonamiento no permite. Se elige igual porque la conducta que
#: produce es la que el dominio pide, y la contradicción queda **elegida
#: y escrita** en vez de accidental. Poner esto en `False` es la forma
#: coherente de meter la opinión del reordenador, y cuesta 7 fichas
#: equivocadas: está implementada y medida, no descartada.
RERANKER_DECIDES = True

#: Reciprocal rank fusion, as `raglib/fusion.py` has it. Kept at 60
#: because that is the value the cátedra's code uses and nothing here
#: measured a better one.
RRF_K = 60.0


#: La consulta descartable con la que se calientan los encoders. Del
#: dominio y no `"x"`: una cadena de un carácter tokeniza distinto y
#: podría no ejercitar el mismo camino que una pregunta real.
WARMUP = "una consulta de prueba para calentar los modelos"

_WORD = re.compile(r"\w+")


def tokenize(text: str) -> list[str]:
    """Words, accent-folded, for the lexical arm. **No stemming.**

    Stemming was here and was measured out, which is worth keeping in
    the open because the argument for it sounded right: Spanish inflects,
    the decree says `actividades deportivas` and a director writes `un
    torneo deportivo`, and without a stemmer those share nothing.
    Measured over the 1.507-passage corpus (§M11) it **costs** a case of
    24 in the top ten and in the window, takes the median from 2 to 3,
    and on the four hard questions takes it from 964 to 1030:

      crudo (la cátedra)   18/24 · mediana 2
      solo plegado         18/24 · mediana 2
      solo lematizado      17/24 · mediana 3
      plegado + lematizado 17/24 · mediana 3

    The mechanism is IDF: collapsing distinct words onto one stem raises
    that stem's document frequency, which lowers the weight of exactly
    the terms that discriminate — and the harvested layer added 744 long
    pages for every stem to appear in. §M10 had measured the opposite
    over 763 passages, where the step was worth a case; it compared raw
    against folded **and** stemmed together, so it never saw that
    folding alone got that same case.

    Folding stays, and the table above is why it is not claimed as a
    gain: it is **neutral** on both samples. It is kept because
    `antigüedad` appears 505 times in the corpus and `antiguedad` 15,
    and unfolded those are two words. Seniority is a column of every
    ficha, and no query in these 28 cases asks about it — which is
    precisely why the samples cannot speak to it. It does not rescue the
    36 occurrences the OCR broke into `antigiedad` or `antiglledad`:
    nothing at this layer does.
    """
    folded = unicodedata.normalize("NFD", (text or "").lower())
    folded = "".join(c for c in folded if unicodedata.category(c) != "Mn")
    return _WORD.findall(folded)


def soonest(*ranked: list[int]) -> list[int]:
    """Combinar rankings por el **mejor puesto** que cada pasaje alcanzó.

    Es para fundir **las formas de preguntar de un mismo brazo**, no los
    brazos entre sí, y la asimetría no es estética: tres formas de la
    misma pregunta **no son tres opiniones independientes** —es la misma
    pregunta dicha de tres maneras, y la mejor posición es la
    información—, mientras BM25 y el denso **sí** son dos opiniones
    distintas sobre el mismo texto y ahí el acuerdo vale. Entre brazos
    sigue `fuse`, que es lo que la materia prescribe y lo que §M11 y §M18
    midieron.

    `[!]` **Existe porque RRF entierra lo que una sola forma encuentra, y
    eso se demostró sobre la pregunta más básica del Manual.** «cuántos
    días de vacaciones le tocan a una docente» tiene su respuesta en el
    `Art. 3°` del Régimen —«la licencia ordinaria para descanso anual»—
    y el directivo dice *vacaciones*, que la norma no dice. Medido:

        consulta                      bm25        denso
        la pregunta                   no entra    no entra
        el término reescrito          no entra    puesto 6
        la pregunta + el término      no entra    no entra

    RRF suma `1/(k + puesto)` sobre todas las listas, así que un pasaje
    que **una sola** de las seis encuentra en el puesto 6 suma ≈0,015 y
    pierde contra uno mediocre que aparece en tres listas en el puesto 10
    (≈0,043). O sea que premia el **acuerdo entre formas** y castiga
    justo al caso que multi-query existe para rescatar: con RRF el
    objetivo **no entra en la ventana de 30**, y por mejor puesto entra
    **29**.

    Los empates se rompen por orden de aparición —`sorted` es estable y
    el diccionario conserva el orden de inserción— así que dos pasajes
    con el mismo mejor puesto quedan en el orden de la lista que los
    trajo primero. Determinista entre procesos, que es lo que
    `verify-determinism` exige.

    `[!]` **Y no se usa: la regla de §M52 lo rechazó, con el canje
    medido.** Cableado entre las formas de cada brazo, sobre las 60
    preguntas:

        antes   60 casos · emite 27 · C1 4 · O1 36 · precisión 85%
        con él  60 casos · emite 26 · C1 5 · O1 33 · precisión 81%

        RECHAZA: la restricción dura empeora, 4 → 5

    Predije «+1 a +3 y C1 puede subir hasta 2»: **O1 bajó 3** y C1 subió
    1, así que falla en los dos niveles. Lo que el número dice es que **el
    acuerdo entre formas que RRF premia no era un defecto: era señal.**
    Un puesto alto que una sola forma encontró es, la mayoría de las
    veces, ruido de esa forma; el caso de las vacaciones —donde el único
    que acierta es el término reescrito— es la minoría, y pagarlo cuesta
    tres respuestas.

    Queda acá **medido y no descartado**, igual que HyDE y la
    configuración alternativa del reordenador: es la pieza que habría que
    volver a mirar si algún día la reescritura de consulta deja de ser
    ruido —por ejemplo con un generador que entienda el dominio— porque
    entonces el único que acierta dejaría de ser casualidad.
    """
    best: dict[int, int] = {}
    for order in ranked:
        for position, found in enumerate(order):
            if found not in best or position < best[found]:
                best[found] = position
    return sorted(best, key=lambda found: best[found])


#: Cuánto pesa el brazo léxico en la fusión **entre** brazos. Uno es lo
#: que RRF hace por definición y lo que la cátedra implementa, así que es
#: el default y cambiarlo es una decisión que se mide.
#:
#: `[m]` **Y hay con qué medirla: el aporte único del brazo léxico es
#: cero.** Localizada la provisión que funda la hoja patrón en los dos
#: brazos, sobre los 33 casos de las 60 donde se puede:
#:
#:     sólo el léxico la encuentra :  0
#:     sólo el denso la encuentra  :  8
#:     los dos                     : 21
#:     ninguno                     :  4
#:
#: Y en los 21 donde los dos la tienen, el denso la pone en el puesto 1
#: catorce veces y el léxico en 46, 48, 49, 51, 52. RRF le da al puesto 1
#: de un brazo el mismo valor sin importar qué tan lejos esté el otro, así
#: que el brazo que no aporta ningún caso propio igual mueve el orden.
#:
#: **No se baja a cero aunque el aporte único lo sea**, y eso es
#: deliberado: borrar el brazo pierde la capacidad de volver a medirlo
#: cuando el corpus cambie, y lo que esta medición dice es «sobre este
#: corpus y estas 60 preguntas», no «BM25 no sirve» (regla 7).
def lexical_weight() -> float:
    """El peso del brazo léxico, con `LEXICAL` para moverlo sin editar."""
    return float(os.environ.get("LEXICAL", "1.0"))


def fuse(
    *ranked: list[int], k: float = RRF_K, weights: tuple[float, ...] | None = None
) -> list[int]:
    """Combine ranked lists by position, as `raglib/fusion.py` does.

    By position and not by score on purpose: BM25 returns an unbounded
    sum of term weights and the dense arm a cosine in [-1, 1]. There is
    no honest way to add those, and every way of normalising them
    smuggles in an assumption about their distributions. Positions have
    no units.

    **It is not symmetric in its arguments.** A passage found only by the
    first list at position p scores exactly what a passage found only by
    the second at the same p does, and that tie is broken by insertion
    order — so the first list wins it. Measured, `fuse(lexical, dense)`
    and `fuse(dense, lexical)` differ on all 28 cases of §M11, and
    change no hit count on either sample (only the median of the hard
    four, 12 against 11). It is kept because it is exactly what
    `raglib/fusion.py:11` does — `sorted(..., reverse=True)` is stable,
    so the cátedra's version breaks ties the same way — and a silent
    divergence from the reference implementation would be worse than a
    declared asymmetry that costs nothing.
    """
    if weights is not None and len(weights) != len(ranked):
        raise ValueError(
            f"{len(weights)} pesos para {len(ranked)} listas: no se puede saber cuál pesa cuánto"
        )
    pesos = weights or (1.0,) * len(ranked)
    scores: dict[int, float] = {}
    for weight, order in zip(pesos, ranked, strict=True):
        for position, item in enumerate(order):
            scores[item] = scores.get(item, 0.0) + weight / (k + position + 1.0)
    return [item for item, _ in sorted(scores.items(), key=lambda s: -s[1])]


def weave(order: list[int], records: list[dict]) -> list[int]:
    """Re-order so the layers take turns, keeping each layer's own order.

    `Diversidad por documento` of the Teoría 1 rubric, which prescribes a
    `per_doc_cap`. A cap is the wrong instrument for *this* corpus: the
    harvested layer is 744 whole pages of median 348 words against the
    decree's 124 provisions of median 50, so it wins the fusion on length
    and takes 62% of the window. Capping it either discards the answer when
    the answer is the fourth of its layer, or — pushing the overflow back
    instead of dropping it — barely changes the composition at all.
    Measured over the 28 cases of M11:

                    a mano          derivadas
                    top-10  ventana top-10  ventana  cosechadas
      sin nada      1/4     2/4     31/38   33/38    56%
      descarta 3    2/4     2/4     32/38   32/38    26%
      promueve 3    2/4     3/4     32/38   33/38    52%
      round robin   1/4     4/4     32/38   34/38    29%

    Taking turns has **the best window on both samples** — 4/4 and 34/38,
    which is what reaches the reranker and the graph — bounds the
    composition near a quarter per layer by construction, and discards
    nothing. So there is no cap to tune and no number here that had to be
    chosen. A layer with fewer candidates simply runs out and the others
    go on.

    What it does **not** have is the best top ten everywhere, and an
    earlier version of this docstring claimed it did. Reading the EPCAPP
    added 160 passages and the hand-written four fell from 2/4 to 1/4,
    where capping still gets 2/4. So the weave trades one case of the top
    ten on the hard sample for two of the window — defensible while the
    graph is what completes the answer, and stated rather than papered
    over.

    Which layer opens each round is not arbitrary and is not configured:
    `queues` is filled in fused order, so the layer whose best candidate
    ranked highest goes first and keeps that first turn throughout.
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


#: The three documents the harvest holds a **second time**, by filename.
#: Measured: `estatuto.json` reads the Estatuto as 639 passages by
#: título/capítulo and the harvest holds the same PDF as 240 pages;
#: `regimen.json` 124 by article against 70 pages; `epcapp.json` 194
#: against 28. That is **338 of the 744 harvested** (45%) and 338 of the
#: 1.701 retrievable (20%).
#:
#: `[!]` **El total era 1.667 y la prosa del repo todavía lo dice en
#: diecinueve lugares.** Medido hoy sobre los archivos: 124 + 639 + 194 +
#: 744 = **1.701**, sin contar la capa `articuladas`. La capa cosechada
#: creció 34 pasajes y la prosa no la siguió; nada lo guardaba, que es
#: exactamente por qué derivó (regla 2), y
#: `test_the_retrievable_total_is_the_sum_of_its_layers` lo convierte en
#: un rojo de acá en adelante.
#:
#: Las diecinueve quedan para una pasada propia y **no para un sed**: diez
#: en `src/`, cinco en `tests/` y cuatro en `scripts/`, y varias hacen
#: cuentas con el total —«399 de los 1.667», «744 of the 1.667», «763 de
#: sus 1.667»— así que cambiar el divisor sin volver a medir el dividendo
#: deja afirmada una proporción que nadie verificó.
#:
#: No text hash matches between the two copies, because the chunking
#: differs — article against page — so no content-based deduplication
#: would ever catch it. What catches it is the filename.
#:
#: **They cannot be a graph entry, ever.** A raw page carries no article,
#: so it has no node, and §M32 says so when it settles how to measure the
#: raw arm. The only thing they can do in a window is displace a passage
#: that *can* be the entry — which is the neck `#101` measured, and in
#: its trace four of the five entering passages were harvested pages.
#:
#: Excluded **by layer and filename together**: the parsed layers carry
#: the same filename, so by name alone this would also drop the EPCAPP's
#: 194 provisions. Measured: 338 by both, **656** by name alone.
#:
#: And the files **stay on disk**: §M32's control arm *is* that
#: representation, and `scripts/sweep.py` reaches it with its own `keep`.
#: Two consumers with two corpora, which is what sharing one constant
#: made impossible.
TWICE = (
    "Doc-LEY-N-14473-Estatuto-del-Docente-1.pdf",
    "EPCAPP-1.pdf",
    "RegimenLicenciasJustificacionesFranquicias.pdf",
)


def once(record: dict) -> bool:
    """Whether this passage is not the harvest's second copy of one of
    the parsed documents.

    **Layer and filename, and the measurement is why.** `#114` proposed
    filtering by `source.document` alone, and it removes **656** passages
    instead of 338: the parsed layers carry the *same* filename —
    `epcapp.json` says `EPCAPP-1.pdf` — so by name alone this would also
    drop the EPCAPP's 194 provisions, which are the entry for the whole
    escalafón general (§M15, §M41). And by layer alone it would drop the
    406 harvested passages that are the only copy of their document.

    `[!]` **Y `articuladas` es el mismo caso, que es por qué entra acá.**
    Una norma que `harvested.ARTICULATED` promueve queda en el corpus dos
    veces: sus páginas planas en `cosechadas` y sus artículos en
    `articuladas`. Es exactamente la condición que esta función existe
    para resolver —el mismo texto a dos granularidades, que ningún hash
    de contenido empareja porque el troceado difiere— y la plana es la
    que no puede ser entrada del grafo.

    Se filtra **por la norma** y no por el nombre del archivo, porque es
    la norma lo que `ARTICULATED` declara y un documento cosechado puede traer
    más de una. Y se importa el nombre en vez de repetir la lista: cuatro
    copias de un hecho ya se desincronizaron una vez en este corpus.

    Los dos archivos quedan en disco por la misma razón que `TWICE`: el
    brazo de control de §M32 **es** esa representación y `sweep.py` la
    alcanza con su propio `keep`.
    """
    if record.get("corpus") == "articuladas":
        return articulated_on()
    if record.get("corpus") != "cosechadas":
        return True
    if articulated_on() and record.get("norm") in ARTICULATED:
        return False
    return record.get("source", {}).get("document") not in TWICE


def articulated_on() -> bool:
    """Si la capa de articulado cosechado se sirve. **Apagada por omisión.**

    `[!]` **Y está apagada porque la regla de §M52 la rechazó, no porque
    esté a medio hacer.** Medida sobre los 60 a mano: 39/60 contra 37/60,
    C1 de 4 respuestas mal a 5, cero casos ganados y **dos perdidos**.
    Los dos perdidos no son errores de la `Ley 2622` —los dos aterrizan
    en otra hoja del Manual, 17 en vez de 16 y 58 en vez de 65— sino
    desplazamiento: la ventana es de 30 y doce pasajes nuevos corren el
    ranking.

    `[v]` **Y el titular no podía subir, que es el hallazgo.** Ninguno de
    los 60 ejercita la hoja **docente** de maternidad: los cinco casos de
    maternidad del set son del escalafón General y caen todos en
    `sheet:…_parte_II:58:0`, que es la hoja general. La hoja docente —la
    que descansa en la `Ley 1492` derogada y la que esta capa alcanzaría—
    no tiene caso. Así que el canje medido es todo costo y ninguna de las
    ganancias que el mecanismo habilita, y agregar el caso que lo
    ejercite es cambiar el instrumento de medición, que no se hace en la
    misma corrida (regla 4).

    Un interruptor y no un borrado, como `TITLES`, `MULTIQUERY` y
    `LEXICAL`: lo que decide es una corrida, y la capa queda construida,
    testeada y medida para la corrida que la acepte.

    Apagada, el corpus es el mismo que antes **bit a bit**: `search` toma
    sus `PER_ARM` desde dentro de lo que `keep` permite, así que un
    registro excluido no compite y no desplaza a nadie.
    """
    return os.environ.get("ARTICULATED_LAYER") == "1"


def serves(escalafon: str | None) -> Callable[[dict], bool]:
    """A `keep` predicate for one escalafón, or `None` to search everything.

    The two escalafones are **not** interchangeable: the same licence has
    different articles, a different day count and a different procedure
    under each, so answering a portero from the docente sheet is the
    failure the Manual's own index exists to prevent.

    Three rules, and the middle one is the one that matters.

    **An unlabelled passage is kept.** Of the 1.667 retrievable passages,
    763 are docente, 160 general and **744 carry no escalafón** — the
    harvested norms, where nothing in the file says which set of rules it
    serves. `sources.py` leaves them unlabelled on purpose rather than
    guessing, and the filter has to honour that: dropping them would be a
    guess with the opposite sign, a filter quietly discarding the right
    answer. So the predicate is inclusive, not equal.

    **No escalafón means no filter.** `Case` says it: when the escalafón
    is missing «the answer is a question, not a guess». The retriever
    searches everything and the agent asks; narrowing on a default would
    answer the wrong half of the staff without saying so.

    **And it narrows inside the arms, not over the results** — see
    `search`. Filtering afterwards would spend both candidate budgets on
    passages the case cannot use.

    **A fourth rule, and it is not about escalafón: the harvest's second
    copy of three parsed documents never serves** (`TWICE`, `#114`). So
    the predicate is never `None` any more — «no escalafón» means no
    *escalafón* filter, not no filter.
    """
    if escalafon is None:
        return once
    return lambda record: once(record) and record.get("escalafon") in (None, escalafon)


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
#:
#: `epcapp` is the statute of the escalafón general and was added last.
#: Without it the retrievable corpus held **763 docente passages and no
#: general ones at all**, so a filter by escalafón emptied it — the guard
#: in `search` fires on exactly that — and §M14 measured 0 of the 24
#: general sheets grounded in any norm.
#: `[!]` **`hojas` NO está acá, y la razón es una medición.**
#:
#: Los 86 títulos del Manual son los nombres de las licencias y es lo que
#: una persona escribe, así que parecía obvio indexarlos junto a los
#: pasajes — la clase 6 lo pide así, *«el retriever = KG + VectorRAG»*—.
#: Se hizo y **empeoró**: el marcador de los casos a mano no se movió de
#: 1 de 8, y el tejido ponía la hoja correcta en el puesto 3 mientras el
#: reordenador la mandaba al 26.
#:
#: El porqué no es un defecto del reordenador. Medido sobre «una portera
#: se casa, cuántos días tiene»:
#:
#:     -0,823  el pasaje del Régimen que da los diez días
#:     -6,284  un distractor cualquiera
#:     -7,829  «licencia por matrimonio del agente»
#:     -8,883  «LICENCIA POR MATRIMONIO DEL AGENTE»
#:
#: **El título puntúa peor que un distractor en cualquier capitalización**,
#: y agregarle prosa lo empeora. El cross-encoder contesta *«¿este texto
#: contiene la respuesta?»* y tiene razón: un título no contiene ninguna
#: respuesta, es una etiqueta. Lo que una hoja contesta es *«¿es ésta la
#: licencia correcta?»*, que es **otra pregunta y otra escala**.
#:
#: Así que las hojas **no compiten en este ranking**, y eso es lo único
#: que esta constante decide.
#:
#: `[!]` **Y acá decía además «las hojas se buscan aparte y las juzga el
#: Verificador», que era falso.** Nada las buscaba: `hojas.json` se
#: escribía y ningún módulo lo leía.
#:
#: `[!]` **Eso cambió y este comentario lo decía en presente.** Desde
#: §M70 lo lee `rag/retrievers/sheets.py:73`, que construye la ruta por
#: título — apagada por omisión (`TITLES`), porque la regla la rechazó. Lo que el
#: Verificador juzga son los títulos que la recuperación **de pasajes**
#: ya alcanzó —`judges(question, titles)` sobre `ficha.supports`— que es
#: otra cosa: juzga lo que se encontró, no busca entre los 86.
#:
#: La ruta separada que sí tendría sentido —la hoja contestando «¿es ésta
#: la licencia correcta?» sin pasar por el cross-encoder— **no está
#: construida**, y §M40 midió por qué no se priorizó: lo que daría está
#: concentrado en la forma de pregunta que copia el título, que es la que
#: ya anda al 94% (§M48). Es `#111`, cerrado con esa medición.
#: `[!]` **`articuladas` va al final, y la posición no es estética.** El
#: cache denso se indexa por **posición**: agregar `epcapp` en el medio
#: movió todas las posteriores, y se cazó sólo porque el total también se
#: movió. El sello incluye las capas y el total, así que esta capa nueva
#: lo invalida y se reencodea una vez — pero una capa insertada entre dos
#: del mismo tamaño no movería el total y cada pasaje quedaría apareado
#: con el vector de otro, en silencio.
RETRIEVABLE = ("regimen", "estatuto", "epcapp", "cosechadas", "articuladas")


def load_corpus(corpus: Path = CORPUS) -> list[dict]:
    """Every record that can be returned as an answer, in a stable order.

    Stable because the vector cache is keyed by position: a corpus that
    comes back in a different order would silently pair each passage
    with another's vector, and nothing downstream could tell.

    A layer whose file is missing **raises**. Skipping it would run the
    retriever over 763 passages instead of 1.507 and answer every
    question without ever mentioning that half the corpus was not there:
    the same silent loss the ingestion chain is built to refuse.
    """
    found: list[dict] = []
    for name in RETRIEVABLE:
        path = corpus / f"{name}.json"
        if not path.exists():
            raise FileNotFoundError(
                f"{path} is missing, so the `{name}` layer would answer nothing — "
                "run `make parse-corpus`"
            )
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

        # `SAY` is in the stamp because it is part of how the vectors were
        # made: the same model with and without its prefix produces two
        # different spaces, and a file named only after the model would
        # serve one as the other.
        #
        # The layers are in it because the count alone is not enough. The
        # cache is keyed by **position**, and adding `epcapp` in the
        # middle of `RETRIEVABLE` moved every position after it — caught
        # only because the total moved too. Reordering two layers of the
        # same size would not move the total, and every passage would then
        # be paired with another's vector with nothing to show it.
        layers = "-".join(name[:3] for name in RETRIEVABLE)
        stamp = (
            f"{self.dense_name.replace('/', '_')}.{SAY.strip(': ')}"
            f".{layers}.{len(self.records)}.npy"
        )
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

    def affinity(self, question: str, keep: Callable[[dict], bool] | None = None) -> float:
        """Lo más parecido que hay en el corpus a esta pregunta, en coseno.

        No es un puntaje de relevancia: es **si hay algo de qué hablar**.
        El cross-encoder no puede contestar eso —medido, las preguntas en
        registro de directivo bajan hasta −2,98 y las que no son del
        dominio llegan a +0,79, así que se solapan casi del todo, que es
        la separación de 0,446 de §M4 llegando acá—. El coseno del denso
        sí separa:

            en registro real   min 0,819 · mediana 0,838 · max 0,853
            fuera de dominio   min 0,760 · mediana 0,795 · max 0,832

        Encodea solo la pregunta, no el corpus, así que cuesta
        milisegundos al lado del cross-encoder puntuando treinta pares.
        """
        import numpy as np

        allowed = (
            [i for i, record in enumerate(self.records) if keep(record)]
            if keep
            else list(range(len(self.records)))
        )
        # **Levanta, como `search`, y por la misma razón.** Devolver `0.0`
        # cuando el filtro no deja nada era el mismo vacío silencioso en
        # el otro extremo: `0.0` es la afinidad más baja posible, así que
        # la política lo lee como «fuera de dominio» —su regla dispara
        # bajo un piso (`gate.py:187`)— y le contesta «esto no es de
        # licencias» a una pregunta que podía serlo. Lo que falló es el
        # predicado, no la pregunta, y son dos respuestas distintas.
        #
        # Hoy no puede pasar: el único `keep` que corre es `serves`, que
        # es inclusivo y conserva lo que no lleva etiqueta (§M16). Esto es
        # para el predicado más angosto de mañana.
        if not allowed:
            raise ValueError("the `keep` predicate allows no record in the corpus")
        asked = self.dense.encode(ASK + question, normalize_embeddings=True)
        close = self.vectors @ asked
        return float(np.max(close[allowed]))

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
        also: tuple[str, ...] = (),
    ) -> list[Retrieved]:
        """Lo mismo que `_searched`, cronometrado.

        **Acá y no en el arnés** porque la etapa sabe cuándo empieza y
        cuándo termina, y el arnés no: entre que llama y que recibe hay
        también el mapeo a nodos y la clausura del grafo. Medido afuera,
        el «tiempo de recuperación» del informe incluiría dos etapas que
        no son recuperación.

        En `finally` para que una consulta que levanta quede anotada
        igual: una etapa que falla rápido y no se anota baja la mediana
        de las que sí contestaron.
        """
        started = time.perf_counter()
        try:
            return self._searched(question, top, window, keep, also)
        finally:
            telemetry.staged("recuperacion", time.perf_counter() - started)

    def _searched(
        self,
        question: str,
        top: int,
        window: int,
        keep: Callable[[dict], bool] | None,
        also: tuple[str, ...],
    ) -> list[Retrieved]:
        """Both arms, fused, woven, reordered, and cut to `top`.

        `keep` is a predicate on a record, and each arm takes its top
        `PER_ARM` **from inside** what the predicate allows — it is not a
        filter over the results. Filtering afterwards spends both
        candidate budgets on passages the case cannot use and returns
        fewer than asked for: on an escalafón that is half the corpus it
        would throw away about half of every arm, and on a narrow
        predicate, nearly all of it. The escalafón filter of #26 is
        exactly that kind of predicate.

        Both guards below are there because the failure they catch is
        silent — fewer passages than asked for, with nothing in the
        result saying so.
        """
        if top > window:
            raise ValueError(
                f"asked for {top} passages out of a window of {window}: the window "
                "is the cut, so the extra would never be returned"
            )
        allowed = {i for i, r in enumerate(self.records) if keep(r)} if keep else None
        if allowed is not None and not allowed:
            # The project has already shipped this bug once, as `escalafon`
            # accepting any string: `'docente'` against a corpus that
            # stores `'Docente'` matches nothing, and a silent empty
            # result reads exactly like a question with no answer.
            raise ValueError("the `keep` predicate allows no record in the corpus")
        # **Multi-query**: cada forma de preguntar aporta su propio
        # ranking por brazo y se funden todos. `also` son las otras
        # formas; vacío deja exactamente el comportamiento de antes —dos
        # rankings— y por eso el default no cambia ninguna medición.
        #
        # Es la cuarta de la lámina 28 y resuelve el dilema de §M50 en vez
        # de elegir un lado: la pregunta literal sirve cuando la entrada
        # es texto del documento, el término reescrito sirve cuando es una
        # situación de verdad, y fundiendo las dos no hay que decidir cuál.
        # Medido sobre los 37 casos que el brazo denso perdía: trae 29
        # contra 22 y mete 12 en el top 20 contra 7.
        #
        # El reordenador sigue puntuando contra **la pregunta** y no
        # contra las reescrituras: lo que juzga es si el pasaje contesta
        # lo que se preguntó, y el término es un medio para encontrarlo.
        # `[!]` **Sin plegar, prender `IMAGINED` y `MULTIQUERY` a la vez
        # funde la concatenación consigo misma.** `answer.resolve` arma
        # `buscado = pregunta + término` para el primero y `otras =
        # (pregunta + término, término)` para el segundo, así que las tres
        # formas salen `('p t', 'p t', 't')`: la concatenada dos veces y
        # **la pregunta pelada ninguna**. Y `fuse` suma `peso/(k+puesto)`,
        # de modo que una lista repetida pesa el doble — `fuse(a, a, b)`
        # devuelve toda `a` antes de tocar `b`.
        #
        # El comentario de `answer.py:286-291` dice que prender las dos es
        # «una tercera configuración y no la suma de dos», lo cual es
        # cierto; lo que hacía no era esa tercera configuración. Con el
        # pliegue sí lo es. En la configuración por omisión —`IMAGINED`
        # apagado— las tres formas ya eran distintas, así que esto no
        # mueve ningún número medido.
        asks = tuple(dict.fromkeys((question, *also)))
        lexical = fuse(*[self.lexically(ask, PER_ARM, allowed) for ask in asks])
        dense = fuse(*[self.densely(ask, PER_ARM, allowed) for ask in asks])

        arms = {"bm25": set(lexical), "denso": set(dense)}
        # El peso va acá y no dentro de cada brazo: lo que se pondera es
        # **el brazo** contra el otro, no una forma de preguntar contra
        # otra —eso es `soonest`, que §M52 rechazó midiendo—.
        order = weave(
            fuse(lexical, dense, weights=(lexical_weight(), 1.0)), self.records
        )[:window]
        if not order:
            return []

        if self.reranker is not None:
            pairs = [(question, self.records[i]["text"]) for i in order]
            scores = self.reranker.predict(pairs)
            said = dict(zip(order, (float(s) for s in scores), strict=True))
            # Ordenar por puntaje es una **ordenación estable sobre el
            # orden tejido**, así que un empate conserva la posición. En
            # el corpus real eso casi nunca actúa —dos logits no empatan—
            # y por eso decidir es decidir de verdad: `RERANKER_DECIDES`
            # lleva la tabla que lo justifica y el precio que tiene.
            by_score = sorted(order, key=lambda i: -said[i])
            # Opinando, el orden tejido va **primero** porque `fuse` no es
            # simétrico y el primero gana los empates.
            chosen = by_score if RERANKER_DECIDES else fuse(order, by_score)
            ranked = [(i, said[i]) for i in chosen]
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

    def warm(self) -> float:
        """Carga los dos encoders antes de que alguien pregunte, y dice cuánto tardó.

        `[!]` **Medido: la primera consulta de un proceso tardaba 13,5 s y
        las siguientes 1,8 s.** No era el recorrido —el modelo generativo
        son 1,6 s de esos 13,5— sino `sentence-transformers` trayendo sus
        pesos en el **primer uso**: construir el `Hybrid` cuesta 0,27 s y
        no toca ninguno de los dos. Desglosado: 8,4 s el denso y 3,0 s el
        reordenador. Después de calentar, la primera consulta real da
        1,34 s.

        O sea que los once segundos que un directivo esperaba eran los de
        **la primera pregunta de la demo**, que es la que peor momento
        tiene para esperar. Calentar los mueve al arranque, donde nadie
        mira.

        Una consulta descartable y no un `encode` pelado: lo que hay que
        forzar es el camino entero —`affinity` toca el denso, `search`
        toca el denso y el cross-encoder— y hacerlo por la puerta de
        adelante garantiza que se calienta lo que se usa y no lo que yo
        creo que se usa.

        **No levanta.** Un calentamiento que tira el arranque es peor que
        una primera consulta lenta: sin modelos el sistema ya degrada solo
        y tiene que poder servir igual. Devuelve los segundos que tardó —0
        si no pudo— para que el llamador lo diga en voz alta en vez de
        suponerlo.
        """
        started = time.perf_counter()
        try:
            self.affinity(WARMUP)
            self.search(WARMUP, top=1)
        except Exception:  # noqa: BLE001 — cualquier falla acá es una consulta lenta, no un arranque roto
            return 0.0
        return time.perf_counter() - started
