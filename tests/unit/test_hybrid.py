"""Tests for the hybrid retriever.

The parts that need a model are measured in `scripts/measurements` and
pinned in §M10; what is tested here is everything else — the tokeniser
that decides what BM25 can match, the fusion that lets two incomparable
scales be combined, and the two places where a wrong default would
degrade the whole pipeline in silence.
"""

from unittest import mock

import pytest

from rag.retrievers import hybrid
from rag.retrievers.hybrid import (
    RETRIEVABLE,
    Hybrid,
    Retrieved,
    fuse,
    lexical_weight,
    load_corpus,
    once,
    soonest,
    tokenize,
    weave,
)


def layered(*layers: str) -> list[dict]:
    """A corpus where position `i` belongs to layer `layers[i]`."""
    return [{"corpus": name, "text": name} for name in layers]


def test_the_tokeniser_does_not_stem():
    """Which is the opposite of what this module did at first.

    Stemming `deportivas` to meet `deportivo` is the obvious move and it
    was measured out: over the 1.507-passage corpus it costs a case of
    24 in the top ten and in the window, because collapsing words onto
    one stem lowers the IDF of the terms that discriminate. The test is
    here so the step is not reintroduced on the strength of the argument
    that sounds right (§M11).
    """
    assert tokenize("deportivas") != tokenize("deportivo")
    assert tokenize("Licencias") == ["licencias"]


def test_the_tokeniser_drops_punctuation():
    """Which splitting on whitespace would not, and the corpus is made of

    `Art. 6°-`, `inciso h)` and `Decreto 1.429/73`. With the punctuation
    glued on, a query saying `art 7` never matches a passage saying
    `Art. 7°-`.
    """
    assert tokenize("Art. 6°- inciso h)") == ["art", "6", "inciso", "h"]
    assert tokenize("Decreto 1.429/73") == ["decreto", "1", "429", "73"]


def test_the_tokeniser_folds_the_diaeresis():
    """Which is the part the stemmer does **not** already do.

    Snowball's Spanish stemmer strips the accents of the suffixes it cuts,
    so `acordará` and `acordara` land on `acord` with folding or without —
    the folding step was justified here on an example that did not need
    it. What needs it is `ü`: counted over the corpus, `antigüedad`
    appears 505 times and `antiguedad` 15, and without folding those are
    two words. Seniority is a column of every ficha.
    """
    assert tokenize("antigüedad") == tokenize("antiguedad")


def test_the_tokeniser_keeps_different_words_apart():
    """Stemming that collapses everything matches everything."""
    assert tokenize("matrimonio") != tokenize("maternidad")
    assert tokenize("docente") != tokenize("decreto")


def test_fusion_ranks_by_position_and_not_by_score():
    """BM25 returns an unbounded sum and the dense arm a cosine.

    There is no honest way to add those, and every normalisation
    smuggles in an assumption about their distributions.
    """
    assert fuse([1, 2, 3], [1, 9, 8])[0] == 1, "agreed at the top wins"


def test_fusion_keeps_what_only_one_arm_found():
    """Losing those is losing the reason for having two arms."""
    assert set(fuse([1, 2], [3, 4])) == {1, 2, 3, 4}


def test_fusion_prefers_two_mediocre_mentions_to_one_good():
    """Which is the whole bet of RRF: agreement beats confidence.

    `1` is third in both lists and `9` is first in one of them. The
    reciprocal ranks have to **add up** for `1` to win — 2/63 against
    1/61 — and a fusion that overwrites instead of accumulating gets this
    backwards while still looking like a fusion.
    """
    assert fuse([9, 8, 1], [7, 6, 1])[0] == 1


def test_the_flat_layer_and_the_forms_are_not_retrievable():
    """A ficha is twelve fields and a circuito is a drawing: neither has

    prose to match. They are reached from the passage that grounds them,
    through the graph, not by similarity.
    """
    assert "licencias" not in RETRIEVABLE
    assert "procedimientos" not in RETRIEVABLE
    assert "indice" not in RETRIEVABLE


def written(tmp_path, **layers) -> None:
    """Write one json file per layer, so `load_corpus` finds all three."""
    import json

    for name in RETRIEVABLE:
        (tmp_path / f"{name}.json").write_text(json.dumps(layers.get(name, [])))


def test_only_records_with_text_enter_the_index(tmp_path):
    """One without it would take a position in the vector matrix and

    pair every later passage with another's vector.
    """
    written(tmp_path, regimen=[
        {"text": "con texto", "article": 1},
        {"article": 2},
        {"text": "", "article": 3},
    ])
    found = load_corpus(tmp_path)
    assert [r["article"] for r in found] == [1]
    assert found[0]["corpus"] == "regimen"


def test_a_missing_layer_is_reported_and_not_skipped(tmp_path):
    """Skipping it would retrieve over 763 passages instead of 1.507 and

    answer every question without saying half the corpus was absent.
    """
    import pytest

    written(tmp_path, regimen=[{"text": "algo"}])
    (tmp_path / "cosechadas.json").unlink()
    with pytest.raises(FileNotFoundError, match="cosechadas"):
        load_corpus(tmp_path)


def test_a_result_says_which_arm_found_it():
    """`Weighted/RRF gain` of the rubric needs it reported, and it is

    what tells whether an arm is earning its latency.
    """
    found = Retrieved(record={"text": "x", "citation": "Art. 1°"}, rank=1, found_by=("bm25",))
    assert found.found_by == ("bm25",)
    assert found.citation == "Art. 1°"


# --- the weave -----------------------------------------------------------
#
# What makes it the right instrument here is not its hit count — that moved
# by single cases over 28 questions — but two properties a `per_doc_cap`
# does not have, and both are testable without a model.


def test_the_weave_discards_nothing():
    """A cap drops the answer when the answer is the fourth of its layer.

    Measured in §M11: `descarta 3` loses two cases of the window on the
    hand-written four that the weave keeps.
    """
    records = layered(*(["cosechadas"] * 5), "regimen")
    assert sorted(weave(list(range(6)), records)) == list(range(6))


def test_the_weave_lets_the_layers_take_turns():
    """The harvested layer is 744 whole pages against 124 provisions and

    wins the fusion on length, taking 63% of the window. Taking turns
    bounds that near a third with no constant to tune.
    """
    records = layered("cosechadas", "cosechadas", "cosechadas", "regimen")
    assert weave([0, 1, 2, 3], records) == [0, 3, 1, 2]


def test_the_weave_keeps_each_layer_in_its_own_order():
    """The fusion's ranking inside a layer is the only signal there is

    about which of its passages is better; reordering within a layer would
    throw that away in exchange for nothing.
    """
    records = layered("a", "b", "a", "b", "a")
    woven = weave([0, 1, 2, 3, 4], records)
    assert [i for i in woven if records[i]["corpus"] == "a"] == [0, 2, 4]


def test_a_layer_that_runs_out_does_not_hold_the_others():
    """Most questions touch one layer deeply and another barely."""
    records = layered("a", "b", "a", "a")
    assert weave([0, 1, 2, 3], records) == [0, 1, 2, 3]


def test_the_weave_does_not_care_how_many_layers_there_are():
    """`RETRIEVABLE` is three today and #27 may add one."""
    records = layered("a", "a", "b", "c")
    assert weave([0, 1, 2, 3], records) == [0, 2, 3, 1]


def test_the_reranker_is_off_by_default():
    """Measured in three setups and never once gaining a case.

    The first of the three defined each case's target by `(article,
    inciso)` over the whole corpus, so hitting any of 17 unrelated
    Estatuto passages counted; the second corrected that; the third
    dropped the stemming. The numbers moved every time — neutral on the
    derived sample in one of them — and the **direction never did**.
    That consistency is what carries two cases of 28; #36 re-decides.
    """
    import inspect

    from rag.retrievers.hybrid import Hybrid

    assert inspect.signature(Hybrid).parameters["reranker"].default is None


# --- the filter ----------------------------------------------------------
#
# `keep` is the hook #26 fills with the escalafón, and it is the one place
# where a plausible implementation — filter the results — fails silently
# by returning fewer passages than asked for.


def indexed(*texts: str):
    """A retriever over hand-written texts. No dense model is touched:

    `lexically` needs only BM25, which is why the filter is testable here
    and the dense arm's half is left to §M11.
    """
    from rag.retrievers.hybrid import Hybrid

    return Hybrid(
        records=[{"text": t, "corpus": "a" if i < 3 else "b"} for i, t in enumerate(texts)],
        cache=None,
    )


def test_the_lexical_arm_picks_its_best_from_inside_the_filter():
    """And not from the global ranking, narrowed afterwards.

    Here the three best matches for `licencia` are all in layer `a`. A
    filter applied to the results would hand back nothing at all; the
    budget has to be spent inside what the predicate allows.
    """
    retriever = indexed(
        "licencia licencia licencia",
        "licencia licencia",
        "licencia",
        "licencia por matrimonio del agente",
        "antigüedad del agente",
    )
    only_b = {3, 4}
    found = retriever.lexically("licencia", top=2, allowed=only_b)
    assert found == [3], "the one passage of b that matches, not nothing"


def test_the_filter_does_not_invent_candidates_that_match_nothing():
    """A zero BM25 score means no term in common, inside the filter too."""
    retriever = indexed("licencia", "licencia", "licencia", "nada que ver", "tampoco")
    assert retriever.lexically("licencia", top=5, allowed={3, 4}) == []


def test_records_handed_in_never_touch_the_vector_cache():
    """The cache stamp is the model and the count, so two different lists

    of the same length share a file — and that hit would pair every text
    with another's vector with nothing downstream able to tell.
    """
    from pathlib import Path

    from rag.retrievers.hybrid import Hybrid

    mine = [{"text": "uno", "corpus": "a"}, {"text": "dos", "corpus": "a"}]
    assert Hybrid(records=mine, cache=Path("data/interim/vectors")).cache is None


def test_an_empty_corpus_says_so_instead_of_failing_later():
    import pytest

    from rag.retrievers.hybrid import Hybrid

    with pytest.raises(ValueError, match="parse-corpus"):
        Hybrid(records=[])


def test_asking_for_more_than_the_window_is_refused():
    """The window is the cut, so the extra would never arrive — and the

    caller would get fewer passages than it asked for with nothing in
    the result saying why.
    """
    import pytest

    retriever = indexed("licencia", "matrimonio", "antigüedad", "estudio", "torneo")
    with pytest.raises(ValueError, match="window"):
        retriever.search("licencia", top=40, window=30)


def test_a_predicate_that_allows_nothing_is_refused():
    """This project has already shipped the bug it catches: `escalafon`

    accepting any string, so `'docente'` against a corpus storing
    `'Docente'` matched nothing. An empty result reads exactly like a
    question that has no answer.
    """
    import pytest

    retriever = indexed("licencia", "matrimonio", "antigüedad", "estudio", "torneo")
    with pytest.raises(ValueError, match="keep"):
        retriever.search("licencia", keep=lambda r: r["corpus"] == "no existe")


def test_the_fusion_is_asymmetric_and_that_is_on_purpose():
    """A passage found only by the first list at position p ties exactly

    with one found only by the second at the same p, and insertion order
    breaks it. Kept because `raglib/fusion.py:11` does the same —
    `sorted(..., reverse=True)` is stable — and measured in §M11 to
    change no hit count on either sample.
    """
    assert fuse([10, 11], [20, 21]) == [10, 20, 11, 21]
    assert fuse([20, 21], [10, 11]) == [20, 10, 21, 11]


def test_the_vector_cache_is_keyed_by_the_layers_and_not_just_the_count():
    """Adding `epcapp` in the middle of `RETRIEVABLE` moved every position

    after it, and only the changed total caught that. Two layers of the
    same size swapped would keep the total and pair every passage with
    another's vector, with nothing downstream able to tell.
    """
    from rag.retrievers.hybrid import RETRIEVABLE

    stamp = "-".join(name[:3] for name in RETRIEVABLE)
    assert stamp == "reg-est-epc-cos-art"
    assert len(set(name[:3] for name in RETRIEVABLE)) == len(RETRIEVABLE), (
        "two layers sharing a three-letter prefix would share a cache file"
    )


# --- el filtro por escalafón (#26) ---------------------------------------


def test_the_filter_keeps_what_carries_no_escalafon():
    """744 of the 1.667 passages are harvested norms, and nothing in the

    file says which set of rules they serve. `sources.py` leaves them
    unlabelled on purpose; dropping them would be a guess with the
    opposite sign — a filter quietly discarding the right answer.
    """
    from rag.retrievers.hybrid import serves

    keep = serves("General")
    assert keep({"escalafon": "General"})
    assert keep({"escalafon": None}), "the harvested layer stays"
    assert keep({}), "and so does a record that never had the field"
    assert not keep({"escalafon": "Docente"})


def test_no_escalafon_narrows_no_escalafon_and_still_drops_the_second_copy():
    """`Case` says it: when the escalafón is missing «the answer is a

    question, not a guess». Narrowing on a default would answer the wrong
    half of the staff without saying so — y eso no cambió.

    Lo que cambió es que el predicado **ya no es `None`** (`#114`): el
    producto tampoco busca la segunda copia que la cosecha tiene de los
    tres documentos parseados, y eso es ortogonal al escalafón. «Sin
    escalafón» quiere decir sin filtro **de escalafón**, no sin filtro.
    """
    from rag.retrievers.hybrid import serves

    sin_dato = serves(None)
    assert sin_dato is not None, "ya no es None: la segunda copia se saca siempre"
    for escalafon in ("Docente", "General", None):
        assert sin_dato({"escalafon": escalafon, "corpus": "regimen"}), (
            "no adivina el escalafón: con el dato ausente pasan los tres"
        )
    assert not sin_dato(
        {"corpus": "cosechadas", "source": {"document": "EPCAPP-1.pdf"}}
    ), "y la página cruda del EPCAPP no entra, que es lo que `#114` midió"


def test_the_two_escalafones_are_not_interchangeable():
    """Which is the whole reason the filter exists: the same licence has

    another article, another day count and another procedure under each.
    """
    from rag.retrievers.hybrid import serves

    docente, general = serves("Docente"), serves("General")
    only_general = {"escalafon": "General"}
    assert general(only_general) and not docente(only_general)


# ----- `search`, que es la única puerta de producción -------------------
#
# `answer.py:209` es la única llamada: todo —las mediciones, los cuatro
# brazos, la API— pasa por acá. Y hasta esta sección los **dos** tests que
# la tocaban disparaban sus guardas y salían antes de ejecutar el cuerpo,
# así que la fusión, el tejido, el corte de ventana y el reordenador no
# los corría nadie. Medido con coverage: `hybrid.py` al 68%, y las líneas
# sin cubrir eran justo esas.
#
# El brazo denso se dobla porque pide un modelo de 1 GB. Todo lo demás
# —BM25, `fuse`, `weave`, el corte, el reordenador— corre de verdad.


class Dense(Hybrid):
    """Un `Hybrid` con el brazo denso puesto a mano.

    Subclase y no `monkeypatch`: así `search` llama al brazo por el mismo
    camino que en producción, y un cambio de firma rompe el test en vez
    de que el doble lo tape.
    """

    def __init__(self, records, dense_order, reranker=None):  # noqa: ANN001
        super().__init__(records=records, cache=None)
        self._dense_order = dense_order
        self._fake_reranker = reranker

    def densely(self, question, top=10, allowed=None):  # noqa: ANN001, ANN201, ARG002
        kept = [i for i in self._dense_order if allowed is None or i in allowed]
        return kept[:top]

    @property
    def reranker(self):  # noqa: ANN201
        return self._fake_reranker


#: Documentos que **no** mencionan lo que se busca. Hacen falta: BM25 le
#: da IDF cero a un término que está en todos los documentos, y
#: `lexically` descarta el puntaje cero —«un cero significa ningún
#: término en común»—. Sin distractores, un corpus donde todo matchea
#: devuelve **vacío**, y un test escrito sin saberlo falla por una razón
#: que no es la suya. Pasó al escribir esta sección.
NOISE = [{"corpus": "ruido", "text": f"nada que ver {i}"} for i in range(12)]


def buscar(retriever, question="licencia", **kw):  # noqa: ANN001, ANN003
    """`search`, con la guarda de que el fixture tenga IDF.

    Un corpus donde el término buscado está en la mitad o más de los
    documentos da IDF cero, `lexically` descarta el puntaje cero, y
    `search` devuelve **vacío**. Entonces un test sobre el orden pasa o
    falla por una razón que no es la suya. Lo documenté una vez en
    `NOISE` y volví a caer igual: un comentario no es una guarda.
    """
    found = retriever.search(question, **kw)
    assert found, (
        "el fixture no tiene IDF: el término buscado está en demasiados "
        "documentos, así que BM25 lo descarta y el orden no se puede leer"
    )
    return found


def corpus_of(*pairs: tuple[str, str]) -> list[dict]:
    """Registros `(capa, texto)` más los distractores que BM25 necesita.

    Aparte de `layered`, que da capa y texto iguales: acá el texto tiene
    que ser distinto de la capa para que BM25 tenga qué puntuar.
    """
    return [{"corpus": capa, "text": texto} for capa, texto in pairs] + NOISE


def test_search_returns_what_both_arms_found_and_says_which_found_it():
    """`found_by` no es decoración: es lo que el `RRF gain` de la rúbrica
    necesita reportado, y lo que dice si un brazo se gana su latencia."""
    records = corpus_of(("a", "licencia por matrimonio"), ("a", "antigüedad del agente"))
    found = Dense(records, dense_order=[1]).search("licencia", top=2)
    por_texto = {f.record["text"]: f.found_by for f in found}
    assert por_texto["licencia por matrimonio"] == ("bm25",)
    assert por_texto["antigüedad del agente"] == ("denso",)


def test_a_passage_both_arms_find_is_credited_to_both():
    records = corpus_of(("a", "licencia por matrimonio"), ("a", "otra cosa"))
    found = Dense(records, dense_order=[0]).search("licencia", top=2)
    assert found[0].found_by == ("bm25", "denso")


def test_search_weaves_the_layers_instead_of_letting_one_take_the_window():
    """El tejido es lo que impide que la capa cosechada —744 páginas
    enteras contra 124 provisiones— se lleve la ventana por largo."""
    records = corpus_of(
        ("cosechadas", "licencia licencia licencia licencia"),
        ("cosechadas", "licencia licencia licencia"),
        ("cosechadas", "licencia licencia"),
        ("regimen", "licencia"),
    )
    found = Dense(records, dense_order=[]).search("licencia", top=4)
    capas = [f.record["corpus"] for f in found]
    assert capas[:2] == ["cosechadas", "regimen"], (
        f"la otra capa no entró segunda: {capas}"
    )


def test_the_window_cuts_before_the_reranker_reads():
    """La ventana es el presupuesto del reordenador, y que corte **antes**
    es lo que hace que `WINDOW` signifique algo."""
    leidos: list[tuple[str, str]] = []

    class Spy:
        def predict(self, pairs):  # noqa: ANN001, ANN201
            leidos.extend(pairs)
            return [0.0] * len(pairs)

    records = corpus_of(*[("a", f"licencia {i}") for i in range(10)])
    Dense(records, dense_order=[], reranker=Spy()).search("licencia", top=2, window=3)
    assert len(leidos) == 3, f"el reordenador leyó {len(leidos)} y la ventana era 3"


class Backwards:
    """Un reordenador que prefiere el último: puntaje creciente."""

    def predict(self, pairs):  # noqa: ANN001, ANN201
        return list(range(len(pairs)))


class Flat:
    """Un reordenador sin opinión: todo igual de malo.

    Es el caso de #71 medido sobre el corpus real: ante una pregunta en
    registro coloquial, los 30 candidatos puntúan negativo y el mejor
    está a 1,1 del objetivo. Ese orden es ruido.
    """

    def __init__(self, scores):  # noqa: ANN001
        self.scores = scores

    def predict(self, pairs):  # noqa: ANN001, ANN201
        return self.scores[: len(pairs)]


def test_the_rank_follows_the_final_order():
    """Si el `rank` no siguiera al orden final, el consumidor leería una
    lista ordenada de una forma con los números de otra."""
    records = corpus_of(("a", "licencia uno"), ("a", "licencia dos"))
    found = Dense(records, dense_order=[], reranker=Backwards()).search("licencia", top=2)
    assert [f.rank for f in found] == [1, 2]


def test_the_reranker_changes_the_order_it_is_given():
    """Sin esto el fundido podría estar ignorando al reordenador y el test
    de abajo pasaría igual."""
    records = corpus_of(*[("a", f"licencia {i}") for i in range(5)])
    sin = buscar(Dense(records, dense_order=[], reranker=None), top=5)
    con = buscar(Dense(records, dense_order=[], reranker=Backwards()), top=5)
    assert [f.record["text"] for f in sin] != [f.record["text"] for f in con]


def test_the_reranker_decides_the_order_and_may_drop_what_the_weave_put_first():
    """**La conducta elegida, con su precio pegado.**

    `RERANKER_DECIDES = True` deja que el cross-encoder mande, y eso
    incluye **tirar** lo que el tejido había puesto primero. No es un
    descuido: es lo que compra la precisión. Medido en §M35 sobre los 100
    casos, decidir deja **8 fichas equivocadas** y opinar **15**, porque
    decidir suprime entradas — 15 casos sin entrada en el grafo contra 4.

    Lo que cuesta está medido en el mismo lugar y este test lo nombra para
    que nadie lo lea como una mejora gratis: son **5 respuestas correctas
    menos**, y el caso real que las representa es «un docente se casa,
    cuántos días le corresponden», donde el objetivo queda 3º tras el
    tejido y el reordenador —que puntúa los 30 candidatos en negativo— lo
    manda afuera del top 5.

    Con `RERANKER_DECIDES = False` este test se pone rojo, que es la
    propiedad que lo hace creíble: fija una conducta y no un invariante.
    """
    records = corpus_of(*[("a", f"licencia {i}") for i in range(5)])
    arriba = buscar(Dense(records, dense_order=[], reranker=None), top=5)[0].record["text"]

    # El reordenador lo odia: el peor puntaje de los cinco, por un margen
    # enorme contra un pelotón apretado — la forma que tiene el caso real
    # (30 candidatos entre -0,12 y -8,5).
    peor_el_primero = Flat([-9.0, -1.0, -1.1, -1.2, -1.3])
    decidido = buscar(Dense(records, dense_order=[], reranker=peor_el_primero), top=3)
    assert arriba not in [f.record["text"] for f in decidido], (
        "el reordenador decide, así que lo que puntuó peor tiene que caerse"
    )


def test_fusing_instead_is_implemented_and_keeps_what_the_weave_put_first():
    """La otra conducta **existe y funciona**, y no está descartada: es la
    forma que `fuse` permite —unir por posición, porque el logit del
    cross-encoder es una tercera escala sin unidades—. Se eligió la otra
    por lo que cuesta, no porque ésta no ande.

    Que esté testeada es lo que hace que `RERANKER_DECIDES` sea una
    decisión reversible con un número y no un camino de ida.
    """
    records = corpus_of(*[("a", f"licencia {i}") for i in range(5)])
    arriba = buscar(Dense(records, dense_order=[], reranker=None), top=5)[0].record["text"]
    peor_el_primero = Flat([-9.0, -1.0, -1.1, -1.2, -1.3])

    with mock.patch.object(hybrid, "RERANKER_DECIDES", False):
        fundido = buscar(Dense(records, dense_order=[], reranker=peor_el_primero), top=3)
    assert arriba in [f.record["text"] for f in fundido], (
        "opinando, el reordenador no puede tirar lo que el tejido puso primero"
    )


def test_without_a_reranker_the_woven_order_is_what_comes_out():
    """`Hybrid` lo deja apagado por omisión y `retriever()` lo prende: las
    dos formas tienen que ser legibles, y sin reordenador lo que sale es
    exactamente el orden que la fusión y el tejido produjeron."""
    records = corpus_of(*[("a", f"licencia {i}") for i in range(4)])
    sin = buscar(Dense(records, dense_order=[], reranker=None), top=4)
    assert all(f.score is None for f in sin)
    assert [f.rank for f in sin] == [1, 2, 3, 4]


def test_without_a_reranker_the_score_is_none_and_not_a_zero():
    """Un cero es un puntaje; `None` es «no hubo reordenador». Confundirlos
    haría que una corrida sin reordenador parezca una con todo en cero."""
    records = corpus_of(("a", "licencia"))
    assert Dense(records, dense_order=[]).search("licencia", top=1)[0].score is None


def test_search_never_returns_a_record_the_filter_excluded():
    """Lo que este test **no** prueba: que el filtro achique *adentro* de
    cada brazo y no después. Con `PER_ARM` mayor que el corpus los dos
    caminos dan lo mismo, así que esa propiedad está fijada un nivel más
    abajo, en `test_the_lexical_arm_picks_its_best_from_inside_the_filter`,
    que le pasa `allowed` al brazo y cuenta qué eligió.

    Lo que sí prueba: que `search` honre el filtro de punta a punta, que
    es el fallo que mandaría la hoja del escalafón equivocado.
    """
    records = corpus_of(("a", "licencia buena"), ("b", "licencia vetada"))
    found = Dense(records, dense_order=[1]).search(
        "licencia", top=2, keep=lambda r: r["corpus"] == "a"
    )
    assert [f.record["text"] for f in found] == ["licencia buena"]


def test_search_returns_at_most_top_even_when_the_window_is_wider():
    records = corpus_of(*[("a", f"licencia {i}") for i in range(8)])
    assert len(Dense(records, dense_order=[]).search("licencia", top=3, window=8)) == 3


def test_an_exact_tie_in_score_keeps_the_woven_position():
    """Decidir se implementa como una **ordenación estable** sobre el orden
    tejido, así que dos candidatos con el mismo puntaje salen en el orden
    en que el tejido los dejó.

    No es un detalle de implementación: es lo único que queda del tejido
    cuando el reordenador manda. En el corpus real casi nunca actúa —dos
    logits del cross-encoder no empatan— y por eso está acá en chico y
    allá no se puede medir.
    """
    records = corpus_of(("a", "licencia una"), ("a", "licencia otra"))
    tejido = [f.record["text"]
              for f in buscar(Dense(records, dense_order=[], reranker=None), top=2)]

    sin_opinion = Flat([-1.0, -1.0])
    salida = buscar(Dense(records, dense_order=[], reranker=sin_opinion), top=2)
    assert [f.record["text"] for f in salida] == tejido, (
        "con el puntaje empatado, el orden tejido es lo único que decide"
    )


def test_fusing_is_not_symmetric_and_the_weave_is_the_first_argument():
    """De la otra conducta, y sigue siendo una decisión y no un detalle.

    `fuse` **no es simétrico**: lo dice su propio docstring, y el primer
    argumento gana los empates porque el dict conserva el orden de
    inserción y `sorted` es estable.

    Con dos candidatos, el tejido diciendo [A, B] y el reordenador
    prefiriendo B por poco, los dos suman `1/61 + 1/62` y empatan
    **exactamente**. Cuál gana es la diferencia entre
    `fuse(order, por_puntaje)` y `fuse(por_puntaje, order)`: con el tejido
    primero, un reordenador sin opinión —el caso de §M35, donde los 30
    puntajes entran en 8 décimas— no mueve nada.
    """
    records = corpus_of(("a", "licencia una"), ("a", "licencia otra"))
    tejido = [f.record["text"]
              for f in buscar(Dense(records, dense_order=[], reranker=None), top=2)]

    prefiere_al_segundo = Flat([-1.0, -0.9])
    with mock.patch.object(hybrid, "RERANKER_DECIDES", False):
        fundido = buscar(
            Dense(records, dense_order=[], reranker=prefiere_al_segundo), top=2
        )
    assert [f.record["text"] for f in fundido] == tejido, (
        "el reordenador ganó un empate que el orden tejido tenía que ganar"
    )


def test_the_second_copy_is_dropped_by_layer_and_name_and_not_by_either_alone():
    """`#114` proponía filtrar por `source.document`, y por nombre solo
    saca **656** pasajes en vez de 338: las capas parseadas llevan el
    mismo nombre de archivo —`epcapp.json` dice `EPCAPP-1.pdf`— así que
    se llevaría puestas las 194 provisiones del EPCAPP, que son la
    entrada de todo el escalafón general (§M15, §M41).

    Y por capa sola se llevaría los 406 pasajes cosechados que son la
    única copia de su documento, que es lo que permite contestar desde
    la ley. Hacen falta las dos condiciones.
    """
    from rag.retrievers.hybrid import once

    crudo = {"corpus": "cosechadas", "source": {"document": "EPCAPP-1.pdf"}}
    parseado = {"corpus": "epcapp", "source": {"document": "EPCAPP-1.pdf"}}
    otra = {"corpus": "cosechadas", "source": {"document": "02-2642-Disposicion.pdf"}}
    assert not once(crudo), "la página cruda del documento parseado no entra"
    assert once(parseado), "la provisión parseada sí, aunque el archivo se llame igual"
    assert once(otra), "y la cosechada que es única copia de su documento también"


def test_dropping_the_second_copy_cannot_lose_a_graph_entry(monkeypatch):
    """La propiedad que vuelve el canje defendible: **ninguno de los que
    salen puede ser entrada al grafo**, porque una página cruda no tiene
    artículo. Si alguno tuviera, sacarlo costaría respuestas en vez de
    liberar lugares, y habría que medirlo de nuevo.

    `[!]` **La cuenta depende del interruptor, y los dos lados van.**
    Prendida salen **340**: los 338 más las 2 páginas planas de la `Ley
    2622`, que `ARTICULATED` promovió a artículo — el mismo texto a otra
    granularidad, y ahí el canje es estrictamente mejor porque la copia
    que las reemplaza **sí** puede ser entrada. Apagada salen **350**: los
    338 más las 12 provisiones, que no se sirven.

    Y la propiedad no es la misma de los dos lados, así que se enuncia
    dos veces en vez de forzar una. Prendida: ninguno de los que salen
    tiene artículo. Apagada: los únicos que salen **con** artículo son
    las 12, y por cada una sigue servida la página plana de su norma —
    que es la diferencia entre no servir una representación y perder el
    texto.
    """
    from kg.build import node_of
    from rag.retrievers.hybrid import load_corpus, once

    corpus = load_corpus()

    monkeypatch.setenv("ARTICULATED_LAYER", "1")
    fuera = [r for r in corpus if not once(r)]
    assert len(fuera) == 340, f"prendida salieron {len(fuera)}"
    assert not [r for r in fuera if r.get("article")], (
        "alguno de los que se sacan tiene artículo, así que podría ser entrada"
    )
    # La mitad que entra en lugar de las dos planas sí tiene nombre de
    # nodo, que es la razón por la que la capa existe.
    sustitutas = [r for r in corpus if r["corpus"] == "articuladas"]
    assert sustitutas, "sin la capa articulada esto no afirma nada"
    assert all(once(r) and node_of(r) for r in sustitutas)

    monkeypatch.setenv("ARTICULATED_LAYER", "0")
    fuera = [r for r in corpus if not once(r)]
    assert len(fuera) == 350, f"apagada salieron {len(fuera)}"
    con_articulo = [r for r in fuera if r.get("article")]
    assert {r["corpus"] for r in con_articulo} == {"articuladas"}
    servidas = {r.get("norm") for r in corpus if once(r) and r["corpus"] == "cosechadas"}
    assert {r["norm"] for r in con_articulo} <= servidas, (
        "una norma salió de las dos capas: ahí sí se pierde el texto"
    )


# ----- multi-query: varias formas de preguntar, un solo ranking ---------


def _solo_lexico(retriever, monkeypatch):
    """El brazo denso en cero, para que el test mida la fusión y no el
    modelo. `densely` pide `sentence-transformers` y 1.667 vectores; lo
    que esta prueba cuida es que **cada forma de preguntar aporte su
    propio ranking**, y eso se ve con BM25 solo."""
    monkeypatch.setattr(type(retriever), "densely", lambda *a, **k: [])
    return retriever


def test_another_phrasing_brings_its_own_candidates(monkeypatch):
    """**Lo que compra multi-query**: la pregunta literal y el término
    reescrito encuentran pasajes distintos, y fundir los dos rankings no
    obliga a elegir cuál registro premiar (§M50).
    """
    # Cinco pasajes y no dos: con `N = 2` el IDF de un término que está
    # en una sola mitad es **cero** y `lexically` descarta el cero, así
    # que la primera versión de este test medía un BM25 mudo. Lo dice la
    # nota de arriba sobre el puntaje cero, y me lo encontró el rojo.
    retriever = _solo_lexico(
        indexed(
            "me caso el mes que viene",
            "licencia por matrimonio del agente",
            "antiguedad del agente",
            "licencia por maternidad",
            "justificacion por fallecimiento",
        ),
        monkeypatch,
    )
    sola = [found.record["text"] for found in retriever.search("me caso", top=1, window=1)]
    assert sola == ["me caso el mes que viene"], "sin la otra forma, entra la literal"

    fundidas = [
        found.record["text"]
        for found in retriever.search(
            "me caso", top=3, window=3, also=("licencia matrimonio",)
        )
    ]
    assert "me caso el mes que viene" in fundidas, "la literal no se pierde"
    assert "licencia por matrimonio del agente" in fundidas, "y entra lo que trajo la otra"


def test_with_no_other_phrasing_nothing_changes(monkeypatch):
    """El default **no mueve ninguna medición**: sin `also`, los dos
    rankings de siempre. Es la condición para que §M11 a §M49 sigan
    describiendo lo que corre."""
    retriever = _solo_lexico(indexed("licencia licencia", "licencia", "otra cosa"), monkeypatch)
    antes = [f.record["text"] for f in retriever.search("licencia", top=2, window=2)]
    igual = [f.record["text"] for f in retriever.search("licencia", top=2, window=2, also=())]
    assert antes == igual == ["licencia licencia", "licencia"]


def test_affinity_raises_on_an_empty_filter_like_search_does(monkeypatch):
    """El mismo vacío silencioso, en el otro extremo del módulo.

    `search` levanta cuando el predicado no deja nada y `affinity`
    devolvía **`0.0`**, que es la afinidad más baja posible: la política
    tiene una regla que dispara bajo un piso, así que leía «fuera de
    dominio» y le contestaba «esto no es de licencias» a una pregunta que
    podía serlo. Lo que falló es el predicado, no la pregunta.
    """
    retriever = indexed("licencia", "otra cosa")
    monkeypatch.setattr(type(retriever), "vectors", property(lambda self: None))
    with pytest.raises(ValueError, match="allows no record"):
        retriever.affinity("licencia", keep=lambda r: False)


# ----- fundir las formas de preguntar por el mejor puesto ---------------


def test_what_one_phrasing_found_well_is_not_buried_by_the_others():
    """**El caso de las vacaciones, reducido a números.**

    El pasaje `9` lo encuentra una sola forma, en el puesto 1. El pasaje
    `7` lo encuentran las tres, en el puesto 3. Con RRF el acuerdo gana
    —`3/(60+3)` contra `1/(60+1)`— y con el mejor puesto gana el 9, que
    es lo que multi-query existe para rescatar: una forma de preguntar
    que da en el blanco mientras las otras dos no.
    """
    una = [9, 0, 1, 7]
    otra = [0, 1, 7]
    tercera = [0, 1, 7]
    assert soonest(una, otra, tercera)[0] == 9
    assert fuse(una, otra, tercera)[0] != 9, "RRF premia el acuerdo, que es el problema"


def test_with_a_single_list_it_changes_nothing():
    """Una sola forma de preguntar tiene que dar la lista tal cual: es la
    condición para que el default —sin `also`— no mueva ninguna medición."""
    assert soonest([4, 1, 9]) == [4, 1, 9]
    assert soonest() == []


def test_a_tie_keeps_the_order_the_first_list_brought():
    """Determinista entre procesos, que es lo que `verify-determinism`
    exige: dos pasajes con el mismo mejor puesto quedan en el orden de la
    lista que los trajo primero, porque `sorted` es estable y el
    diccionario conserva la inserción."""
    assert soonest([1, 2], [3, 4]) == [1, 3, 2, 4]
    assert soonest([3, 4], [1, 2]) == [3, 1, 4, 2]


def test_the_best_position_wins_and_not_the_last_one_seen():
    """Y es el **mejor** puesto, no el último que se vio.

    `9` entra cuarto en la primera lista y primero en la segunda, así que
    sube a la posición 0 y **empata** con el `0`, que ya estaba ahí. El
    empate se rompe por aparición, no por «el último gana»: si la
    comparación fuera `<=` en vez de `<`, el `9` desplazaría al `0` y el
    orden dejaría de ser el que la primera lista trajo.
    """
    assert soonest([0, 1, 2, 9], [9]) == [0, 9, 1, 2]
    assert soonest([9], [0, 1, 2, 9]) == [9, 0, 1, 2], "y al revés, manda quien llegó primero"


# --- el peso por brazo en la fusión -----------------------------------


def test_weighting_every_list_the_same_is_what_plain_rrf_already_did():
    """El default no cambia nada, y eso va afirmado: el mecanismo aterriza
    sin mover una conducta medida, y el peso se decide después con su
    corrida."""
    uno, otro = [3, 1, 2], [1, 2, 3]
    assert fuse(uno, otro, weights=(1.0, 1.0)) == fuse(uno, otro)


def test_a_lighter_list_loses_the_tie_it_used_to_win():
    """Para qué sirve el peso, en el caso mínimo que lo aísla.

    Cada lista trae **un** pasaje distinto y los dos en el puesto 1, así
    que con pesos iguales empatan y gana el de la primera lista por orden
    de inserción —la asimetría que `fuse` ya documenta—. Con la primera a
    un cuarto, el empate se rompe al revés.

    `[!]` **Y el primer intento de este test estaba mal calculado**: puse
    un pasaje que las dos listas traen y afirmé que ganaba el que traía
    sólo una. Un pasaje que aparece en los dos brazos **acumula**, que es
    justamente lo que RRF premia, así que ganaba el compartido y el test
    medía la acumulación en vez del peso.
    """
    solo_lexico, solo_denso = [9], [5]
    assert fuse(solo_lexico, solo_denso, weights=(1.0, 1.0))[0] == 9
    assert fuse(solo_lexico, solo_denso, weights=(0.25, 1.0))[0] == 5


def test_a_weight_of_zero_removes_a_list_without_removing_its_items():
    """Un peso cero no es borrar el brazo: sus pasajes siguen entrando al
    conjunto de candidatos con puntaje cero, así que un pasaje que **sólo**
    ese brazo trae queda al final en vez de desaparecer. Es la diferencia
    entre despriorizar y no buscar, y es la que deja el experimento
    reversible."""
    fundido = fuse([7, 8], [1, 2], weights=(0.0, 1.0))
    assert fundido[:2] == [1, 2]
    assert set(fundido) == {1, 2, 7, 8}


def test_a_count_of_weights_that_does_not_match_the_lists_refuses():
    """Regla 2: el supuesto es que cada lista tiene su peso, y una guarda
    que dispara es lo único que lo sostiene. Sin esto, pasar un peso de
    menos ponderaría la lista equivocada en silencio."""
    with pytest.raises(ValueError, match="2 pesos para 3 listas"):
        fuse([1], [2], [3], weights=(1.0, 1.0))


def test_the_lexical_weight_is_one_unless_the_environment_says_otherwise(monkeypatch):
    monkeypatch.delenv("LEXICAL", raising=False)
    assert lexical_weight() == 1.0
    monkeypatch.setenv("LEXICAL", "0.25")
    assert lexical_weight() == 0.25


def test_the_same_query_form_twice_does_not_weigh_double():
    """`[!]` **Prender `IMAGINED` y `MULTIQUERY` a la vez fundía la

    concatenación consigo misma.** `resolve` arma la forma concatenada
    para el primero y la vuelve a poner en `also` para el segundo, así
    que las tres formas salían `('p t', 'p t', 't')`: la pregunta pelada
    no se buscaba y la concatenada pesaba el doble, porque `fuse` suma
    `peso/(k+puesto)` por lista.

    Se afirma sobre `search` y no sobre `resolve` porque el pliegue vive
    acá: cualquier llamador queda protegido, y el de `resolve` es sólo el
    que lo destapó.

    **Se cuenta cuántas veces se consulta cada forma, y no el orden que
    sale.** Un corpus de juguete no fuerza el reordenamiento —lo probé:
    con tres pasajes el top sale igual duplicando o no— así que afirmar
    el orden dejaría pasar el defecto. Lo que la duplicación hace está
    abajo, en la aritmética, que sí es exacta.
    """
    retriever = indexed("licencia por matrimonio", "licencia por maternidad", "vacaciones")
    veces: list[str] = []
    original = retriever.lexically

    def contando(question, top=50, allowed=None):  # noqa: ANN001, ANN202
        veces.append(question)
        return original(question, top, allowed)

    retriever.lexically = contando
    retriever.search("matrimonio", top=3, also=("matrimonio", "maternidad"))
    assert veces == ["matrimonio", "maternidad"], "la forma repetida se consulta una vez"


def test_repeating_a_list_in_the_fusion_doubles_its_weight():
    """Por qué la repetición importa, en la aritmética donde es exacta.

    `fuse` suma `peso/(k+puesto)` por lista, así que una lista repetida
    pesa el doble y su **segundo** resultado salta por encima del
    **primero** de la otra:

        fuse([10, 11], [20])            → [10, 20, 11]
        fuse([10, 11], [10, 11], [20])  → [10, 11, 20]

    Con `IMAGINED` y `MULTIQUERY` prendidos a la vez, la lista repetida
    era la consulta concatenada y la que quedaba relegada el término
    reescrito solo — que es la única forma que encuentra la licencia
    cuando la pregunta no comparte palabras con la norma (§M56).
    """
    assert fuse([10, 11], [20]) == [10, 20, 11]
    assert fuse([10, 11], [10, 11], [20]) == [10, 11, 20]


# --- la capa de articulado cosechado (#126) ------------------------------


PLANA = {"corpus": "cosechadas", "norm": "Ley 2622",
         "source": {"document": "Ley_2622_maternidad.pdf"}}
ARTICULO = {"corpus": "articuladas", "norm": "Ley 2622", "article": 8,
            "source": {"document": "Ley_2622_maternidad.pdf"}}


def test_with_the_layer_off_nothing_changes_for_anybody(monkeypatch):
    """`[!]` **Apagada por omisión porque la regla de §M52 la rechazó**:
    39/60 contra 37/60, cero ganados y dos perdidos por desplazamiento de
    ventana. Lo que este test fija es que apagarla sea un no-op de
    verdad: la página plana se queda donde estaba y el artículo no
    compite, así que el ranking es el de antes.
    """
    monkeypatch.delenv("ARTICULATED_LAYER", raising=False)
    assert once(PLANA), "con la capa apagada la página plana sigue siendo la única copia"
    assert not once(ARTICULO), "y el artículo no entra a competir"


def test_the_flat_pages_of_an_articulated_norm_do_not_compete_with_its_articles(monkeypatch):
    """`[!]` **Es la condición que `once` ya existía para resolver.** Una
    norma que `ARTICULATED` promueve está en el corpus dos veces: sus
    páginas planas en `cosechadas` y sus artículos en `articuladas`. El
    mismo texto a dos granularidades, que ningún hash empareja porque el
    troceado difiere — y la plana no puede ser entrada del grafo, así que
    lo único que puede hacer en la ventana es desplazar a la que sí.

    Medido: las 2 páginas planas de la `Ley 2622` salen, sus 12 artículos
    entran. Las dos mitades del canje van juntas y por eso las afirma el
    mismo test: servir las dos representaciones sería meter el mismo
    texto dos veces en la misma ventana.
    """
    monkeypatch.setenv("ARTICULATED_LAYER", "1")
    assert not once(PLANA), "la página plana de una norma articulada sale"
    assert once(ARTICULO), "su artículo entra"


def test_a_harvested_norm_nobody_articulated_stays_whole(monkeypatch):
    """Son 404 pasajes y son la única copia de su documento: filtrar por
    capa sola los tiraría a todos. Vale con la capa prendida, que es
    cuando el filtro nuevo corre."""
    monkeypatch.setenv("ARTICULATED_LAYER", "1")
    assert once({"corpus": "cosechadas", "norm": "Res. 1728/15",
                 "source": {"document": "Res_1728_15.pdf"}})


@pytest.mark.parametrize("prendida", [False, True])
def test_the_second_copy_of_a_parsed_document_still_goes_out(monkeypatch, prendida):
    """La propiedad vieja sigue en pie con la capa prendida y apagada: el
    filtro nuevo se suma, no reemplaza. Son 338 pasajes y entrarían de
    nuevo si alguien pensara que la norma articulada los cubre."""
    monkeypatch.setenv("ARTICULATED_LAYER", "1" if prendida else "0")
    assert not once({"corpus": "cosechadas", "norm": None,
                     "source": {"document": "EPCAPP-1.pdf"}})
    assert once({"corpus": "epcapp", "norm": None,
                 "source": {"document": "EPCAPP-1.pdf"}}), "la capa parseada se queda"


def test_the_articulated_layer_is_last_so_no_position_moves():
    """El cache denso se indexa por **posición**. Agregar `epcapp` en el
    medio movió todas las posteriores y se cazó sólo porque el total
    también se movió: una capa insertada entre dos del mismo tamaño no
    movería el total y cada pasaje quedaría apareado con el vector de
    otro, en silencio."""
    from rag.retrievers.hybrid import RETRIEVABLE

    assert RETRIEVABLE[-1] == "articuladas"
    assert RETRIEVABLE[:4] == ("regimen", "estatuto", "epcapp", "cosechadas")


def test_the_retrievable_total_is_the_sum_of_its_layers():
    """`[!]` **La prosa del repo decía 1.667 y son 1.701 sin la capa
    nueva.** Nada lo guardaba, que es exactamente por qué derivó 34
    pasajes sin que nadie lo viera. Esto no fija un número —el corpus
    crece— sino la identidad: el corpus que el recuperador sirve es
    **exactamente** la suma de los archivos de sus capas, sin pasajes
    perdidos ni duplicados.
    """
    import json
    from pathlib import Path

    from rag.retrievers.hybrid import CORPUS, RETRIEVABLE, load_corpus

    if not all((CORPUS / f"{name}.json").exists() for name in RETRIEVABLE):
        pytest.skip("corpus sin parsear — correr `make parse-corpus`")

    por_capa = {
        name: sum(
            1
            for record in json.loads(
                Path(CORPUS / f"{name}.json").read_text(encoding="utf-8")
            )
            if record.get("text")
        )
        for name in RETRIEVABLE
    }
    corpus = load_corpus()
    assert len(corpus) == sum(por_capa.values()), por_capa
    servido = {}
    for record in corpus:
        servido[record["corpus"]] = servido.get(record["corpus"], 0) + 1
    assert servido == por_capa, "una capa sirve otra cantidad que la que tiene"
