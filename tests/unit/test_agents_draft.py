"""Tests de la respuesta fundada: que diga lo que sabe y nada más.

Lo que estos tests fijan es sobre todo lo que **no** puede faltar: el
reparo cuando la política no emite, y que ninguna frase afirme algo que
no salga de un campo.
"""

from dataclasses import dataclass

from agents.draft import FIRST, LABELS, PROPOSAL, draft
from kg.build import Graph
from policies.gate import Evidence, Outcome, Verdict

NODES = {
    "sheet:M:63:0": {"kind": "sheet", "title": "LICENCIA POR MATRIMONIO DEL AGENTE"},
    "sheet:M:5:0": {"kind": "sheet", "title": "LICENCIA POR MATRIMONIO (Con goce)"},
    "provision:ANEXO_II:10:-": {"kind": "provision"},
}
GRAPH = Graph(NODES, ())


@dataclass
class Field:
    value: str


@dataclass
class FakeFicha:
    supports: tuple[str, ...]
    fields: dict


@dataclass
class FakeAnswer:
    ficha: FakeFicha | None
    entry: str | None = None
    notes: tuple[str, ...] = ()


@dataclass
class FakeState:
    answer: FakeAnswer | None
    verdict: Verdict | None
    checked: object = None


def emitting(**fields):
    return FakeState(
        answer=FakeAnswer(FakeFicha(("sheet:M:63:0",), {k: Field(v) for k, v in fields.items()})),
        verdict=Verdict(Outcome.EMIT, "completa", "cada campo lleva su artículo", Evidence()),
    )


def test_an_emitted_answer_names_the_licence_and_the_first_columns():
    said = draft(GRAPH, emitting(days="Diez (10) días", paid="Con sueldo"))
    assert "LICENCIA POR MATRIMONIO DEL AGENTE" in said
    assert "Días: Diez (10) días" in said
    assert "Goce de haberes: Con sueldo" in said
    assert PROPOSAL[Outcome.EMIT] in said


def test_it_offers_the_ficha_instead_of_dumping_it():
    """«Respuesta fundada primero; la ficha solo si el directivo la pide.»"""
    said = draft(GRAPH, emitting(days="Diez (10) días", notes="algo largo"))
    assert "ficha completa" in said
    assert len(said.splitlines()) <= 4, "breve: no es un formulario"


def test_the_reason_is_never_omitted_when_it_does_not_emit():
    """Una respuesta que no dice su reparo afirma más de lo que sabe."""
    state = FakeState(
        answer=FakeAnswer(FakeFicha(("sheet:M:63:0",), {"days": Field("Diez (10) días")})),
        verdict=Verdict(
            Outcome.REFER, "norma_ausente", "su vigencia no se puede verificar", Evidence()
        ),
    )
    said = draft(GRAPH, state)
    assert "**Reparo:**" in said
    assert "vigencia no se puede verificar" in said
    assert PROPOSAL[Outcome.REFER] in said


def test_several_sheets_are_declared_and_not_hidden():
    """Si el Manual parte la licencia en varias filas, el texto lo dice:
    §M23 midió que leerlas juntas es lo que llena las columnas."""
    state = emitting(days="Diez (10) días")
    state.answer.ficha.supports = ("sheet:M:63:0", "sheet:M:5:0")
    said = draft(GRAPH, state)
    assert "2 hojas" in said


def test_a_provision_with_no_sheet_says_so_and_names_the_norm():
    """El tercer camino: §M24 midió 231 de 284 provisiones sin hoja."""
    state = FakeState(
        answer=FakeAnswer(FakeFicha((), {}), entry="provision:ANEXO_II:10:-"),
        verdict=Verdict(Outcome.REFER, "sin_hoja", "ninguna hoja documenta esto", Evidence()),
    )
    said = draft(GRAPH, state)
    assert "No hay ficha del Manual" in said
    assert "provision:ANEXO_II:10:-" in said


def test_nothing_found_says_nothing_found():
    state = FakeState(
        answer=FakeAnswer(None),
        verdict=Verdict(Outcome.REFER, "fuera_de_dominio", "nada se parece", Evidence()),
    )
    assert "No encontré nada" in draft(GRAPH, state)


def test_the_missing_conditioning_article_is_named():
    state = emitting(days="Diez (10) días")
    state.verdict = Verdict(Outcome.REFER, "x", "y", Evidence())
    state.checked = type("C", (), {"missing_conditions": ("provision:ANEXO_II:7:g",)})()
    said = draft(GRAPH, state)
    assert "provision:ANEXO_II:7:g" in said


def test_asking_for_a_datum_proposes_giving_it():
    state = emitting(days="Diez (10) días")
    state.verdict = Verdict(Outcome.ASK, "falta_dato_determinante", "sin ese dato", Evidence())
    assert PROPOSAL[Outcome.ASK] in draft(GRAPH, state)


def test_only_the_first_columns_are_shown_and_they_are_labelled():
    """El resto está en la ficha. Y cada columna que se muestra tiene
    etiqueta: `days` no es algo que un directivo lea."""
    assert set(FIRST) <= set(LABELS)
    said = draft(GRAPH, emitting(**{c: f"v{c}" for c in FIRST}))
    for column in FIRST:
        assert LABELS[column] in said
    assert "days:" not in said


def test_no_model_is_imported_here():
    """La respuesta no lleva modelo, y eso es la decisión que §M28
    registra: todo está resuelto y citado, así que un modelo solo puede
    cambiar «diez (10) días laborables» por «diez días hábiles»."""
    import agents.draft as module

    source = module.__file__
    with open(source, encoding="utf-8") as handle:
        code = handle.read()
    for forbidden in ("ollama", "langchain", "urllib", "judges("):
        assert forbidden not in code.split('"""')[2], f"la respuesta no debe usar {forbidden}"


def test_the_reason_is_not_omitted_when_it_emits_with_a_caveat_either():
    """El comentario de `draft` dice que el reparo **nunca se omite**, y la

    condición lo omitía en cuanto el veredicto emitía. Desde §M41
    `norma_ausente` emite con su salvedad, así que la redacción en prosa
    se quedaba sin lo único que califica lo que acaba de afirmar.
    """
    state = FakeState(
        answer=FakeAnswer(FakeFicha(("sheet:M:63:0",), {"days": Field("Diez (10) días")})),
        verdict=Verdict(
            Outcome.EMIT, "norma_ausente", "su vigencia no se puede verificar", Evidence(),
            caveat=True,
        ),
    )
    said = draft(GRAPH, state)
    assert "**Reparo:**" in said and "vigencia no se puede verificar" in said


def test_an_emission_with_nothing_to_qualify_carries_no_reason():
    """`completa` dice «cada campo resuelto lleva el artículo que lo
    sostiene», que es cierto y no es un reparo: ponerlo enseña a
    ignorarlos."""
    state = FakeState(
        answer=FakeAnswer(FakeFicha(("sheet:M:63:0",), {"days": Field("Diez (10) días")})),
        verdict=Verdict(Outcome.EMIT, "completa", "cada campo lleva su artículo", Evidence()),
    )
    assert "**Reparo:**" not in draft(GRAPH, state)

