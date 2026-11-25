"""Tests para los casos cuya respuesta es la norma y no una ficha.

Son el 81% de las provisiones del grafo, y hasta §M24 el camino que las
atiende no tenía un solo caso de evaluación. Lo que estos tests fijan es
sobre todo **qué no puede entrar al set**: un caso mal clasificado acá se
puntúa con el criterio equivocado y el error no se ve en ningún total.
"""

import pytest

from evaluation.cases import (
    both_escalafones,
    from_law,
    save_from_law,
    without_question,
)
from kg.build import Graph
from kg.vocabulary import Edge

NODES = {
    "provision:ANEXO_II:10:-": {
        "kind": "provision", "escalafon": "Docente", "annex": "ANEXO II"},
    "provision:ANEXO_II:11:-": {
        "kind": "provision", "escalafon": "Docente", "annex": "ANEXO II"},
    # El capítulo disciplinario del estatuto: fuera del alcance del POC.
    "provision:EPCAPP:38:-": {
        "kind": "provision", "escalafon": "General", "titulo": "REGIMEN DISCIPLINARIO"},
    # Y su capítulo de licencias: **dentro**, son las del escalafón General.
    "provision:EPCAPP:61:-": {
        "kind": "provision", "escalafon": "General", "titulo": "LICENCIAS"},
    "provision:ANEXO_II:6:g": {"kind": "provision", "escalafon": "Docente"},
    "sheet:M:63:0": {"kind": "sheet", "title": "LICENCIA POR MATRIMONIO"},
    "form:002": {"kind": "form"},
}
GRAPH = Graph(
    NODES, (Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),)
)


def test_a_provision_with_no_sheet_becomes_a_case():
    cases = from_law(GRAPH, {"provision:ANEXO_II:10:-": "que pasa con la lactancia"}, "gemma2:9b")
    assert len(cases) == 1
    assert cases[0].expects == {"provision": "provision:ANEXO_II:10:-"}
    assert cases[0].form == "ley"
    assert cases[0].escalafon == "Docente"
    assert cases[0].source == "gemma2:9b"


def test_a_provision_that_does_have_a_sheet_is_refused():
    """Un caso de los dos tipos no se puede puntuar con ninguno de los dos
    criterios, y mezclarlo en silencio infla el tamaño del set."""
    with pytest.raises(ValueError, match="sí tiene hoja"):
        from_law(GRAPH, {"provision:ANEXO_II:6:g": "me caso"}, "gemma2:9b")


def test_a_node_the_graph_does_not_hold_is_refused():
    with pytest.raises(ValueError, match="no está en el grafo"):
        from_law(GRAPH, {"provision:NO_ESTA:1:-": "x"}, "gemma2:9b")


def test_a_node_that_is_not_a_provision_is_refused():
    with pytest.raises(ValueError, match="no es una provisión"):
        from_law(GRAPH, {"form:002": "x"}, "gemma2:9b")


def test_the_licence_chapter_of_the_statute_is_in_scope():
    """El bug que esto fija: atar el alcance a la **norma** dejó fuera las

    50 provisiones del capítulo `LICENCIAS` del EPCAPP, que son las
    licencias del escalafón **General** — exactamente la razón por la que
    el EPCAPP está en el corpus. La norma es proxy del escalafón, no del
    tema, y el tema lo trae la fuente en su propio título de capítulo.
    """
    cases = from_law(GRAPH, {"provision:EPCAPP:61:-": "cuanto dura la licencia por enfermedad"},
                     "gemma2:9b")
    assert cases[0].topic == "licencias"
    assert cases[0].escalafon == "General"


def test_the_scope_separates_by_topic_and_not_by_norm():
    """El Régimen entero entra; del estatuto, solo su capítulo de licencias."""
    cases = from_law(
        GRAPH,
        {"provision:ANEXO_II:10:-": "lactancia", "provision:EPCAPP:38:-": "plazos del tribunal"},
        "gemma2:9b",
    )
    porscope = {c.expects["provision"]: c.topic for c in cases}
    assert porscope["provision:ANEXO_II:10:-"] == "licencias"
    assert porscope["provision:EPCAPP:38:-"] == "estatuto-general"


def test_a_provision_with_no_question_is_skipped_but_reported():
    asked = {"provision:ANEXO_II:10:-": "   ", "provision:ANEXO_II:11:-": "algo"}
    assert len(from_law(GRAPH, asked, "gemma2:9b")) == 1
    assert without_question(asked) == ["provision:ANEXO_II:10:-"]


def test_the_overlap_travels_with_the_case():
    """La circularidad es una columna del set, no una advertencia al pie."""
    cases = from_law(
        GRAPH, {"provision:ANEXO_II:10:-": "x"}, "gemma2:9b",
        {"provision:ANEXO_II:10:-": (2, 6)},
    )
    assert (cases[0].overlap, cases[0].words) == (2, 6)


def test_the_report_says_how_much_the_questions_copy(tmp_path):
    cases = from_law(
        GRAPH,
        {"provision:ANEXO_II:10:-": "a", "provision:ANEXO_II:11:-": "b"},
        "gemma2:9b",
        {"provision:ANEXO_II:10:-": (0, 5), "provision:ANEXO_II:11:-": (4, 5)},
    )
    said = save_from_law(cases, tmp_path / "ley.jsonl")
    assert "copia del texto" in said
    assert "ninguna en 1 casos" in said
    assert "más de la mitad en 1" in said


# ----- quién tiene que preguntar el escalafón -------------------------
#
# `both_escalafones` decide cuáles casos del set son **conversaciones**:
# 21 de los 100. No tenía un solo test, y su normalización de títulos
# cortaba a 46 caracteres, que fusionaba cinco grupos de licencias
# distintas (§M35).


def sheet(title: str, escalafon: str | None) -> dict:
    return {"kind": "sheet", "title": title, "escalafon": escalafon}


def graph_of(*sheets: dict) -> Graph:
    return Graph({f"sheet:M:{i}:0": s for i, s in enumerate(sheets)}, ())


def test_a_title_both_escalafones_document_has_to_be_asked():
    """§M16 §D midió cuatro, y los días y la antigüedad difieren en los
    cuatro: `LICENCIA POR ADOPCION` son 45 días para un docente y 60 para
    un administrativo."""
    got = both_escalafones(
        graph_of(sheet("LICENCIA POR ADOPCION", "Docente"),
                 sheet("LICENCIA POR ADOPCION", "General"))
    )
    assert got == {"LICENCIA POR ADOPCION"}


def test_a_title_only_one_escalafon_documents_is_not_asked():
    """Preguntar donde no hace falta cuesta: §F riesgo 3 midió 53% de
    abandono en las aclaraciones."""
    got = both_escalafones(
        graph_of(sheet("LICENCIA POR MATRIMONIO", "Docente"),
                 sheet("LICENCIA POR ADOPCION", "General"))
    )
    assert got == set()


def test_the_same_title_with_and_without_an_accent_is_the_same_licence():
    """Es para lo que el plegado existe: medido, de las 86 hojas los dos
    únicos pares que fusiona a largo completo son de tilde."""
    got = both_escalafones(
        graph_of(sheet("LICENCIA POR COMPLICACION DE EMBARAZO", "Docente"),
                 sheet("LICENCIA POR COMPLICACIÓN DE EMBARAZO", "General"))
    )
    assert len(got) == 2, "no reconoció que son la misma licencia"


def test_two_licences_that_agree_in_their_first_words_are_not_the_same():
    """El error que §M35 sacó: cortar a 46 caracteres hacía una sola clave
    de las cinco variantes de `LICENCIA POR INCOMPATIBILIDAD AL SER
    DESIGNADO…`, que son licencias distintas con artículos distintos."""
    largo = "LICENCIA POR INCOMPATIBILIDAD AL SER DESIGNADO EN "
    got = both_escalafones(
        graph_of(sheet(largo + "HORAS CATEDRA TOTALIZADAS", "Docente"),
                 sheet(largo + "UN CARGO DIRECTIVO DE NIVEL MEDIO", "General"))
    )
    assert got == set(), f"fusionó dos licencias distintas: {got}"


def test_a_sheet_with_no_escalafon_does_not_make_a_title_ambiguous():
    """Un `None` no es un tercer escalafón: la hoja sin etiquetar no dice
    que la licencia exista en los dos."""
    got = both_escalafones(
        graph_of(sheet("LICENCIA POR ADOPCION", "Docente"),
                 sheet("LICENCIA POR ADOPCION", None))
    )
    assert got == set()


def test_nodes_that_are_not_sheets_are_ignored():
    graph = Graph(
        {
            "provision:A:1:-": {"kind": "provision", "title": "X", "escalafon": "Docente"},
            "sheet:M:0:0": sheet("X", "General"),
        },
        (),
    )
    assert both_escalafones(graph) == set()
