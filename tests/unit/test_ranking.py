"""Que el conjunto relevante sea el que las métricas de IR necesitan.

Esto decide el denominador de Recall@k, nDCG y MRR de los cuatro brazos.
Vivía en `scripts/sweep.py` sin un test, y el modo de falla no es un
error: es un **cero que parece una medición**. Si un pasaje relevante
queda nombrado por posición, el brazo del grafo —que nombra nodos— no
puede acertarle ninguno, y el recall del brazo que la tesis compara daría
cero con todo el pipeline funcionando.
"""

import pytest

from evaluation.ranking import passage_ids, relevant_for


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
