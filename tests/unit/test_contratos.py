"""Que los dobles de los tests sigan describiendo las clases reales.

Varios tests usan `FakeFicha`, `FakeAnswer` y `FakeSupported` en lugar de
construir los de verdad, y con razón: una `Ficha` real sale de `fill`
sobre un grafo, y un `Answer` real necesita un modelo de 1 GB. Pero un
doble **escrito a mano se desacopla en silencio**: si `Ficha.supports`
pasa a ser otra cosa, los dobles siguen pasando y el código real se rompe.

Esto es lo que ata una cosa a la otra. No prueba comportamiento: prueba
que los dobles no mientan sobre la forma de lo que reemplazan.
"""

from hypothesis import given
from hypothesis import strategies as st

from answer import Answer
from kg.ficha import Case, Ficha, Supported
from policies.gate import Evidence, Verdict

#: Lo que cada doble promete, leído de su definición. Si se agrega un
#: campo a un doble, va acá o este test no lo cubre.
DOUBLES = {
    "FakeFicha": (Ficha, {"supports", "fields", "unanswered"}),
    "FakeSupported": (Supported, {"value", "support"}),
    "FakeAnswer": (Answer, {"case", "ficha", "entry", "notes", "verdict"}),
}


def attributes(cls) -> set[str]:
    """Campos y propiedades que una clase expone, sea pydantic o dataclass."""
    fields = set(getattr(cls, "model_fields", {})) | set(
        getattr(cls, "__dataclass_fields__", {})
    )
    return fields | {
        name for name in dir(cls) if isinstance(getattr(cls, name, None), property)
    }


def test_every_double_only_promises_what_the_real_class_has():
    for name, (real, promised) in DOUBLES.items():
        missing = promised - attributes(real)
        assert not missing, f"{name} promete {missing}, que {real.__name__} no tiene"


def test_the_fields_the_doubles_use_are_the_ones_the_code_reads():
    """Y al revés: lo que el código lee de una ficha tiene que estar entre
    lo que los dobles ofrecen, o los tests prueban otra cosa."""
    leidos = {"supports", "fields", "unanswered"}
    assert leidos <= DOUBLES["FakeFicha"][1]
    assert leidos <= attributes(Ficha)


def test_a_verdict_carries_what_the_answer_shows():
    """`agents.draft` lee `verdict.because` y `verdict.outcome`, y los
    tests lo doblan: si cambian de nombre, esto se pone rojo primero."""
    assert {"outcome", "rule", "because", "evidence"} <= attributes(Verdict)
    assert "emits" in attributes(Verdict)


def test_the_evidence_fields_the_policy_reads_exist():
    """Cada regla de la política lee un campo de `Evidence` por nombre. Si
    se renombra uno, las lambdas fallan en runtime y no al importar."""
    from policies.gate import RULES

    campos = attributes(Evidence)
    for rule in RULES:
        got = rule.when(Evidence())  # no debe levantar AttributeError
        assert isinstance(got, bool), f"{rule.name} no devolvió un booleano"
    for esperado in (
        "entered", "answered", "expected", "governing", "governing_held", "has_sheet",
        "contradictions", "decisive_gaps", "superseded", "affinity",
        "answers_the_question", "by_elimination",
    ):
        assert esperado in campos, f"la política espera `{esperado}` en Evidence"


@given(
    st.integers(min_value=0, max_value=12),
    st.booleans(),
    st.booleans(),
    st.booleans(),
    st.one_of(st.none(), st.floats(min_value=0.0, max_value=1.0)),
    st.booleans(),
)
def test_a_reason_that_names_a_field_cannot_fire_without_it(
    answered, entered, has_sheet, held, affinity, by_elimination,
):
    """Un motivo puede nombrar un campo —«se rige por … —{governing}—»— y
    `_said` rompe fuerte si ese campo es `None`, que es lo correcto: un
    reparo que dijera «se rige por None» afirma algo falso sobre la norma.

    La guarda de import de `gate.py` solo mira la **ortografía** del
    marcador. Lo que cierra el caso es el `when` de la regla, y acá se
    verifica: con el campo nombrado vacío, no hay evidencia que la haga
    disparar. Cuatro campos de `Evidence` son `| None`, así que sin esto
    una regla nueva puede nombrar uno y romper frente al directivo.

    **Y con los otros campos variando, que es lo que lo vuelve una
    prueba.** La primera versión ponía el campo en `None` y dejaba el
    resto en sus defaults: pasaba porque con esos defaults la regla no
    dispara *por otro motivo*, y un mutante que nombra `superseded` en
    `sin_entrada` —cuyo `when` solo mira `entered`— la sobrevivió.

    Vive acá y no en otro `assert` de módulo porque `python -O` los
    borra: el de `gate.py` protege el runtime, esto protege la propiedad.
    """
    from string import Formatter

    from policies.gate import RULES

    named = [
        (rule, name)
        for rule in RULES
        for _, name, _, _ in Formatter().parse(rule.because)
        if name is not None
    ]
    assert named, "si ningún motivo nombra un campo, esto dejó de medir algo"
    for rule, name in named:
        fields = {
            "answered": answered, "entered": entered, "has_sheet": has_sheet,
            "governing_held": held, "affinity": affinity,
            "by_elimination": by_elimination,
        }
        # Después de los otros, para que nombrar uno de ellos lo gane.
        fields[name] = None
        assert not rule.when(Evidence(**fields)), (
            f"«{rule.name}» nombra «{name}» y dispara con ese campo vacío"
        )


def test_a_case_only_declares_what_something_can_read():
    """Lo contrario sería pedirle un dato al directivo que no cambia nada.
    Ver `Case.missing` y su medición."""
    assert "escalafon" in attributes(Case)
    assert Case(asked="x").missing == ("escalafon",)


# ----- lo mismo implementado dos veces, atado ------------------------
#
# Este proyecto ya pagó un `derived()` implementado dos veces con el
# mismo docstring y tipos de retorno distintos: al arreglar uno, el otro
# quedó con el bug. Lo que sigue no refactoriza nada — ata las parejas
# que hoy coinciden, para que separarse cueste un test rojo.


#: Texto como el que el corpus tiene de verdad: tildes, eñe, grados,
#: puntuación de cita y el daño del OCR.
PLEGADOS = (
    "DÍAS Corridos",
    "Año calendario vencido",
    "Art. 6° inc. h)",
    "veinte (20) días",
    "CÓMPUTO de la ANTIGÜEDAD",
    "Certificado * Médico",
    "niño ÑANDÚ",
    "",
)


def test_the_ficha_folds_exactly_like_the_retriever_tokenises():
    """`kg.ficha.folded` dice ser «el mismo plegado que usa el tokenizador
    del recuperador», y lo es — pero son **dos implementaciones**.

    Y `tokenize` ya cambió una vez: §M11 le agregó lematizado y después lo
    sacó midiendo que costaba un caso de 24. Si vuelve a cambiar, el
    `_settle` de la ficha deja de comparar lo mismo y **nada falla**.
    """
    from kg.ficha import folded
    from rag.retrievers.hybrid import tokenize

    for texto in PLEGADOS:
        assert folded(texto) == frozenset(tokenize(texto)), texto


def test_the_two_coverages_of_evaluation_are_the_same_number():
    """`Columns.coverage` y `Coverage.rate` viven en el mismo paquete con
    nombres parecidos y calculan la misma razón por dos caminos. Hoy
    coinciden por construcción —`rubric.coverage` se arma desde
    `columns`—, y esto es lo que hace que separarse cueste rojo."""
    from evaluation.rubric import Coverage
    from evaluation.scoring import Columns

    # `answered` distinto de `exact` a propósito: con los dos iguales el
    # test pasa aunque la propiedad mida la columna equivocada, que es
    # exactamente el pase vacío que esta sección existe para evitar.
    # Medido: con `answered=exact` el mutante sobrevivía.
    for expected, answered, exact in ((12, 10, 7), (0, 0, 0), (3, 3, 3), (9, 4, 0)):
        columns = Columns(
            expected=expected, answered=answered, exact=exact,
            differs=answered - exact, missing=expected - exact, spurious=0,
        )
        assert columns.coverage == Coverage(expected=expected, resolved=exact).rate


#: Los pares reales del Manual, como los escribe: la hoja Docente es la
#: General más un paréntesis, y las expectativas a mano van en minúscula.
TITULOS = (
    ("LICENCIA POR MATRIMONIO DEL AGENTE", "LICENCIA POR MATRIMONIO DEL AGENTE"),
    ("LICENCIA POR MATRIMONIO DE HIJOS DEL AGENTE (Con goce de haberes)",
     "LICENCIA POR MATRIMONIO DE HIJOS DEL AGENTE"),
    ("licencia por maternidad", "LICENCIA POR MATERNIDAD"),
    ("LICENCIA POR MATERNIDAD", "LICENCIA POR ADOPCION"),
    ("", "LICENCIA POR MATERNIDAD"),
)


def test_the_two_same_licence_predicates_agree():
    """`real_cases.same_licence` y `scoring._same_licence` contestan la
    misma pregunta, y hasta ahora la contestaban con dos cuerpos.

    El docstring del primero afirmaba que `scoring.py` «ya tiene esta
    misma tolerancia» y al lado la volvía a escribir: la forma exacta del
    `derived()` duplicado. Ahora delega, y esto lo ata — lo único propio
    del de `real_cases` es plegar el caso, porque sus expectativas las
    escribe una persona y el barrido las toma del corpus en mayúsculas.
    """
    from evaluation.real_cases import same_licence
    from evaluation.scoring import _same_licence

    for dicho, esperado in TITULOS:
        assert same_licence(dicho, esperado) == _same_licence(
            dicho.strip().upper(), esperado.strip().upper()
        ), f"{dicho!r} contra {esperado!r}"


def test_the_prefix_notion_and_the_parenthesis_notion_differ_in_exactly_one_pair():
    """Y el tercero **no es la misma pregunta**, con su diferencia medida.

    `_same_licence` acepta que un título sea **prefijo** del otro;
    `kg.licence_of` saca el paréntesis y compara. Sobre los 69 títulos
    distintos del Manual difieren en **un** par, y es cruzado de
    escalafón: `LICENCIA PARA RENDIR EXAMEN` (Docente) contra
    `… EN ESTABLECIMIENTOS INCORPORADOS, NACIONALES, PROV…` (General).

    Consecuencia: `scoring.verdict` le da `OTHER_ESCALAFON` a esa
    confusión y `ambiguous_titles` **no** la marca ambigua, así que nunca
    dispara la repregunta. Cuál de las dos corresponde es una decisión de
    autor; esto la deja **visible** y fija el número, para que el día que
    alguien unifique los criterios aparezca un rojo en vez de un cambio
    silencioso en la repregunta.
    """
    import itertools
    import json
    from pathlib import Path

    from evaluation.scoring import _same_licence
    from kg.build import licence_of

    with Path("data/processed/licencias.json").open(encoding="utf-8") as handle:
        hojas = json.load(handle)
    titulos = sorted({x["title"] for x in hojas if x.get("title")})
    assert len(titulos) == 69, f"el corpus cambió: {len(titulos)} títulos"
    difieren = [
        (a, b)
        for a, b in itertools.combinations(titulos, 2)
        if _same_licence(a, b) != (licence_of(a) == licence_of(b))
    ]
    assert len(difieren) == 1, difieren
    uno, otro = difieren[0]
    assert uno == "LICENCIA PARA RENDIR EXAMEN"
    assert otro.startswith("LICENCIA PARA RENDIR EXAMEN EN ESTABLECIMIENTOS")
    assert _same_licence(uno, otro), "el prefijo dice que son la misma"
    assert licence_of(uno) != licence_of(otro), "y el paréntesis dice que no"
