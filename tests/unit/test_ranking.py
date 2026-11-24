"""Que el conjunto relevante sea el que las métricas de IR necesitan.

Esto decide el denominador de Recall@k, nDCG y MRR de los cuatro brazos.
Vivía en `scripts/sweep.py` sin un test, y el modo de falla no es un
error: es un **cero que parece una medición**. Si un pasaje relevante
queda nombrado por posición, el brazo del grafo —que nombra nodos— no
puede acertarle ninguno, y el recall del brazo que la tesis compara daría
cero con todo el pipeline funcionando.
"""

import pytest

from evaluation.ranking import (  # noqa: I001
    SHINGLE,
    delivered,
    passage_ids,
    relevant_by_text,
    relevant_for,
    shingles,
    text_of,
)


def passage(article, inciso="-", *, annex="ANEXO_II", corpus="regimen", text="x"):
    """Un registro del corpus con lo que `node_of` necesita para nombrarlo.

    El anexo y no un `norm` suelto: `provision_id` lee
    `record["annex"] or record["source"]["norm"]` (`kg/build.py:105`), así
    que un registro con la norma arriba se nombra `provision:-:3:a` y el
    test estaría afirmando contra su propia suposición.
    """
    return {
        "article": article,
        "inciso": inciso,
        "nature": "norma",
        "annex": annex,
        "corpus": corpus,
        "text": text,
    }


def test_a_passage_the_graph_names_without_ambiguity_keeps_its_node_name():
    """Tiene que ser el nombre del nodo: el brazo del grafo inyecta nombres
    de nodo en su ranking y el conjunto relevante tiene que coincidir."""
    assert passage_ids([passage(3, "a")]) == ["provision:ANEXO_II:3:a"]


def test_two_passages_that_share_a_node_name_are_both_named_by_position():
    """Los 43 ítems de `Ley_14.473:168:-:reglamentacion` comparten nombre:
    dejarles el nombre del nodo haría que un ranking de 43 lugares pareciera
    uno de uno."""
    got = passage_ids([passage(168, corpus="estatuto"), passage(168, corpus="estatuto")])
    assert got == ["estatuto:0", "estatuto:1"]
    assert len(set(got)) == 2


def test_a_record_the_graph_cannot_name_gets_a_position():
    """Las 744 páginas cosechadas no tienen artículo. No se pierden del
    ranking: entran con su posición."""
    assert passage_ids([{"corpus": "cosecha", "text": "una página"}]) == ["cosecha:0"]


def test_positions_count_over_the_whole_corpus_and_not_within_a_layer():
    """Si contaran por capa, dos pasajes de capas distintas podrían
    compartir `capa:posición` y el ranking volvería a colapsar."""
    got = passage_ids(
        [{"corpus": "a"}, {"corpus": "b"}, passage(168), passage(168)]
    )
    assert got == ["a:0", "b:1", "regimen:2", "regimen:3"]


def test_the_relevant_set_is_every_passage_that_is_the_expected_provision():
    records = [passage(3, "a"), passage(7, "b"), passage(3, "a", corpus="otra")]
    names = passage_ids(records)
    # Los dos registros de 3:a colisionan entre sí, así que esta provisión
    # es justamente la que la guarda frena: se pregunta por una que no.
    assert relevant_for(records, names, "provision:ANEXO_II:7:b") == {
        "provision:ANEXO_II:7:b"
    }


def test_a_target_whose_passages_collided_stops_the_run_instead_of_scoring_zero():
    records = [passage(168), passage(168)]
    names = passage_ids(records)
    with pytest.raises(ValueError, match="nombrado por posición"):
        relevant_for(records, names, "provision:ANEXO_II:168:-")


def test_a_target_that_is_not_in_the_corpus_is_empty_and_does_not_raise():
    """No es una colisión y no es un cero: el reporte lo cuenta aparte."""
    records = [passage(3, "a")]
    assert relevant_for(records, passage_ids(records), "provision:ANEXO_II:99:z") == set()


def test_the_guard_names_the_colliding_ids_so_it_can_be_acted_on():
    """Un error que no dice cuál pasaje colisionó obliga a volver a medir."""
    records = [passage(168, corpus="estatuto"), passage(168, corpus="estatuto")]
    names = passage_ids(records)
    with pytest.raises(ValueError) as raised:
        relevant_for(records, names, "provision:ANEXO_II:168:-")
    assert "estatuto:0" in str(raised.value) and "estatuto:1" in str(raised.value)


# ----- la relevancia por texto ----------------------------------------


def pagina(text, *, corpus="cosechadas"):
    """Una página cruda: texto y nada más, sin artículo ni nodo."""
    return {"corpus": corpus, "text": text}


PROVISION = (
    "la licencia ordinaria para descanso anual se acordara por año calendario "
    "vencido con goce integro de haberes"
)


def test_a_raw_page_that_contains_the_provision_is_relevant():
    """Es el único criterio que el brazo B puede cumplir: sus páginas no
    tienen artículo, así que no tienen nodo con el que cruzarlas."""
    records = [pagina(f"encabezado de la pagina. {PROVISION}. y lo que sigue despues")]
    got = relevant_by_text(records, passage_ids(records), PROVISION)
    assert got == {"cosechadas:0"}


def test_a_page_about_something_else_is_not_relevant():
    records = [pagina("el agente que deba rendir examen presentara el certificado")]
    assert relevant_by_text(records, passage_ids(records), PROVISION) == set()


def test_containment_and_not_jaccard_so_a_long_page_is_not_punished():
    """Una página de 2.000 caracteres que contiene una provisión de 450 la
    contiene entera, y Jaccard la castigaría por el resto de la página —
    que es justo lo que el brazo B tiene y el C no."""
    relleno = " ".join(f"palabra{i}" for i in range(400))
    records = [pagina(f"{relleno} {PROVISION} {relleno}")]
    assert relevant_by_text(records, passage_ids(records), PROVISION) == {"cosechadas:0"}


def test_a_page_with_half_the_provision_counts_and_with_a_third_does_not():
    """El nivel medido: al 50% hay exactamente un relevante por caso en los
    dos brazos, al 60% quedan 15 casos sin ninguno y al 40% entran los
    vecinos. Un ítem con un tercio no es el que responde."""
    partes = PROVISION.split()
    mitad = pagina(" ".join(partes[: len(partes) // 2 + 3]))
    tercio = pagina(" ".join(partes[: len(partes) // 3]))
    assert relevant_by_text([mitad], passage_ids([mitad]), PROVISION)
    assert not relevant_by_text([tercio], passage_ids([tercio]), PROVISION)


def test_relevance_is_computed_inside_what_the_arm_could_return():
    """Un pasaje que el brazo no ve no es un relevante que no encontró. Sin
    esto Recall@k mediría cosas distintas en cada brazo."""
    records = [pagina(PROVISION, corpus="cosechadas"), pagina(PROVISION, corpus="regimen")]
    names = passage_ids(records)
    solo_crudas = relevant_by_text(
        records, names, PROVISION, allowed=lambda r: r["corpus"] == "cosechadas"
    )
    assert solo_crudas == {"cosechadas:0"}


def test_the_shingles_survive_a_line_break_the_scan_put_elsewhere():
    """Las dos copias del decreto están repaginadas, así que el texto llega
    con los saltos en otro lugar. Comparar por palabras y no por caracteres
    es lo que lo tolera."""
    roto = PROVISION.replace(" ", "\n   ")
    records = [pagina(roto)]
    assert relevant_by_text(records, passage_ids(records), PROVISION) == {"cosechadas:0"}


def test_a_target_shorter_than_a_shingle_stops_instead_of_matching_nothing():
    """Sin n-grama no hay con qué buscar, y el conjunto relevante vacío
    leería igual que «el brazo no encontró nada»."""
    records = [pagina(PROVISION)]
    with pytest.raises(ValueError, match="n-grama"):
        relevant_by_text(records, passage_ids(records), "dos palabras")


def test_single_words_in_common_are_not_enough_to_be_relevant():
    """El solapamiento de palabras sueltas se acierta por azar entre dos
    textos legales: todos dicen «el agente», «licencia», «haberes»."""
    revuelto = " ".join(sorted(PROVISION.split()))
    records = [pagina(revuelto)]
    assert relevant_by_text(records, passage_ids(records), PROVISION) == set()


def test_a_target_of_exactly_one_shingle_is_searchable():
    """El borde: con `SHINGLE` palabras justas hay **un** n-grama, no cero.
    Perderlo haría que la guarda frene un objetivo que sí se puede buscar,
    y en los objetivos largos se come un n-grama de la contención sin que
    nada lo diga.
    """
    corto = " ".join(f"palabra{i}" for i in range(SHINGLE))
    assert len(shingles(corto)) == 1
    records = [pagina(f"antes {corto} despues")]
    assert relevant_by_text(records, passage_ids(records), corto) == {"cosechadas:0"}


def test_the_text_of_a_node_is_looked_up_and_not_rebuilt():
    records = [passage(3, "a", text="veinte dias corridos por año calendario"), passage(7, "b")]
    assert text_of(records, "provision:ANEXO_II:3:a").startswith("veinte dias")


def test_a_node_that_is_not_in_the_corpus_stops_instead_of_matching_nothing():
    """Un objetivo sin texto daría conjunto relevante vacío, que lee igual
    que «el brazo no encontró nada»."""
    with pytest.raises(ValueError, match="no está en el corpus"):
        text_of([passage(3, "a")], "provision:ANEXO_II:99:z")


def test_two_passages_sharing_a_node_with_different_texts_stop_the_run():
    """Los 43 ítems de la reglamentación del art. 168 comparten nodo: elegir
    cuál texto usar para buscar decidiría el conjunto relevante."""
    records = [passage(168, text="el primer item"), passage(168, text="el segundo item")]
    with pytest.raises(ValueError, match="textos distintos"):
        text_of(records, "provision:ANEXO_II:168:-")


def test_two_passages_sharing_a_node_with_the_same_text_are_not_a_conflict():
    """Solo el espaciado del PDF las separa, y eso no es un desacuerdo."""
    records = [passage(168, text="el mismo item"), passage(168, text="el  mismo\n item")]
    assert text_of(records, "provision:ANEXO_II:168:-") == "el mismo item"


def test_delivered_measures_the_text_each_passage_hands_back():
    """Un pasaje parseado son 657 caracteres y una página cruda 2.096, así
    que a igual `k` el brazo crudo entrega 3,2 veces más texto."""
    records = [pagina("corto"), pagina("un texto bastante mas largo que el otro")]
    sizes = delivered(records, passage_ids(records))
    assert sizes == {"cosechadas:0": 5, "cosechadas:1": 39}


def test_two_passages_with_the_same_name_stop_the_count():
    """`passage_ids` garantiza que no pase, y por eso mismo la versión
    anterior —un `setdefault`— era código muerto que habría contado el
    contexto una sola vez sin decirlo. El test de antes pasaba porque
    `passage_ids` ya los separaba, o sea que no probaba nada."""
    records = [passage(168, text="el primero"), passage(168, text="el segundo")]
    with pytest.raises(ValueError, match="comparten nombre"):
        delivered(records, ["mismo", "mismo"])


def test_passage_ids_never_hands_delivered_a_repeated_name():
    """Y la contracara: con los nombres que `passage_ids` da, no hay
    colisión que contar. Es el supuesto del que `delivered` depende."""
    records = [passage(168), passage(168), pagina("una pagina"), {"corpus": "x"}]
    names = passage_ids(records)
    assert len(set(names)) == len(names)
