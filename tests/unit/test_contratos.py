"""Que los dobles de los tests sigan describiendo las clases reales.

Varios tests usan `FakeFicha`, `FakeAnswer` y `FakeSupported` en lugar de
construir los de verdad, y con razón: una `Ficha` real sale de `fill`
sobre un grafo, y un `Answer` real necesita un modelo de 1 GB. Pero un
doble **escrito a mano se desacopla en silencio**: si `Ficha.supports`
pasa a ser otra cosa, los dobles siguen pasando y el código real se rompe.

Esto es lo que ata una cosa a la otra. No prueba comportamiento: prueba
que los dobles no mientan sobre la forma de lo que reemplazan.
"""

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
    """`agents.respuesta` lee `verdict.because` y `verdict.outcome`, y los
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


def test_a_case_only_declares_what_something_can_read():
    """Lo contrario sería pedirle un dato al directivo que no cambia nada.
    Ver `Case.missing` y su medición."""
    assert "escalafon" in attributes(Case)
    assert Case(asked="x").missing == ("escalafon",)
