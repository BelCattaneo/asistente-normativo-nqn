"""Tests de la licencia ordinaria: los de ejemplo y los de propiedad.

Los de ejemplo fijan los tramos que cada artículo escribe y sus bordes,
que es donde viviría un off-by-one. Los de propiedad —Hypothesis, que el
plan de la épica ④ pide por nombre— fijan lo que vale para **toda**
antigüedad: que la función sea monótona, que no devuelva un número que el
artículo no nombra, y que ninguna antigüedad quede sin tramo.

Y la mitad de los tests están acá porque la licencia ordinaria se rige por
**dos** normas: el Anexo II para el escalafón Docente y el EPCAPP para el
General, con otros tramos, otra unidad y otra elegibilidad.
"""

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tools.licencias import (
    DOCENTE,
    GENERAL,
    REGIMES,
    eligible_for,
    months_at,
    ordinary_leave,
    ordinary_leave_days,
    regime_for,
    seniority_at,
)

ESCALAFONES = st.sampled_from(sorted(REGIMES))


# ----- los tramos, como los escribe cada artículo ----------------------


@pytest.mark.parametrize(
    ("seniority", "days"),
    [(0, 20), (1, 20), (5, 20), (6, 25), (10, 25), (11, 30), (15, 30), (16, 35), (40, 35)],
)
def test_the_docente_tiers_as_the_anexo_writes_them(seniority, days):
    assert ordinary_leave_days(seniority, "Docente") == days


@pytest.mark.parametrize(
    ("seniority", "days"),
    [(1, 10), (5, 10), (6, 15), (10, 15), (11, 20), (15, 20),
     (16, 25), (20, 25), (21, 30), (40, 30)],
)
def test_the_general_tiers_as_the_epcapp_writes_them(seniority, days):
    assert ordinary_leave_days(seniority, "General") == days


def test_hasta_is_inclusive_which_is_the_only_boundary_that_matters():
    """«Hasta cinco (5) años: veinte (20) días» y «no exceda de cinco (5)
    años: diez (10) días laborales» cierran igual: cinco años caen en el
    primer tramo en las dos normas."""
    assert ordinary_leave_days(5, "Docente") == 20
    assert ordinary_leave_days(5, "General") == 10
    assert ordinary_leave_days(6, "Docente") == 25
    assert ordinary_leave_days(6, "General") == 15


# ----- la falla que esto existe para impedir ---------------------------


def test_the_two_escalafones_do_not_get_the_same_answer():
    """El plan de la épica ④ especificaba **una** tool, con los tramos del
    Anexo II. Para un agente del escalafón General eso son 35 días
    corridos donde la norma dice 25 laborales."""
    docente = ordinary_leave(date(2010, 1, 1), 2026, "Docente")
    general = ordinary_leave(date(2010, 1, 1), 2026, "General")
    assert docente.seniority == general.seniority
    assert docente.days != general.days
    assert docente.kind != general.kind
    assert (docente.days, docente.kind) == (35, "corridos")
    assert (general.days, general.kind) == (25, "laborales")


def test_the_unit_travels_with_the_number_because_ten_working_days_are_not_ten():
    for escalafon, kind in (("Docente", "corridos"), ("General", "laborales")):
        got = ordinary_leave(date(2020, 1, 1), 2026, escalafon)
        assert got.kind == kind
        assert kind in got.citation


def test_asking_without_an_escalafon_raises_instead_of_choosing_one():
    """Elegir uno por omisión contestaría a la mitad del personal con la
    norma de la otra mitad. El proyecto ya envió una vez un filtro que
    aceptaba cualquier cadena (§M16)."""
    for bad in (None, "", "docente", "DOCENTE", "general", "otro"):
        with pytest.raises(ValueError, match="escalafón"):
            ordinary_leave_days(5, bad)


def test_the_citation_names_the_norm_that_actually_governs():
    assert "Anexo II" in ordinary_leave(date(2020, 1, 1), 2026, "Docente").citation
    assert "EPCAPP" in ordinary_leave(date(2020, 1, 1), 2026, "General").citation
    assert regime_for("Docente").provision == "provision:ANEXO_II:3:a"
    assert regime_for("General").provision == "provision:EPCAPP:53:-"


# ----- la antigüedad y la elegibilidad, distintas en cada norma --------


def test_seniority_is_counted_on_the_thirty_first_of_december():
    """«la antigüedad que registre el agente al 31 de diciembre del año al
    que corresponde el beneficio» — no a la fecha del pedido."""
    assert seniority_at(date(2020, 7, 1), 2024) == 4
    assert seniority_at(date(2019, 12, 31), 2024) == 5


def test_a_year_before_the_hire_raises():
    with pytest.raises(ValueError, match="no seniority to count"):
        seniority_at(date(2024, 3, 1), 2023)


def test_eligibility_is_the_calendar_year_after_entry_for_docente():
    """`Art. 3° inciso e)`: «a partir del año calendario siguiente al de
    su ingreso»."""
    assert eligible_for(date(2026, 3, 1), 2026, "Docente") is False
    assert eligible_for(date(2026, 12, 31), 2027, "Docente") is True


def test_eligibility_is_six_months_of_seniority_for_general():
    """`Art. 52°`: «se acordará a partir de los seis (6) meses de
    antigüedad», y el tramo a) del 53° lo repite. Debajo del mínimo **no
    hay tramo que aplicar**, que es distinto de cero días."""
    assert eligible_for(date(2026, 9, 1), 2026, "General") is False  # 4 meses
    assert eligible_for(date(2026, 3, 1), 2026, "General") is True   # 9 meses
    assert eligible_for(date(2026, 6, 30), 2026, "General") is False  # 6 meses justos


def test_months_counts_completed_months():
    assert months_at(date(2026, 1, 15), date(2026, 7, 14)) == 5
    assert months_at(date(2026, 1, 15), date(2026, 7, 15)) == 6
    with pytest.raises(ValueError):
        months_at(date(2026, 7, 1), date(2026, 1, 1))


# ----- propiedades: lo que vale para toda antigüedad y escalafón -------


@given(st.integers(min_value=0, max_value=120), ESCALAFONES)
def test_every_seniority_falls_in_a_tier_its_article_names(seniority, escalafon):
    regime = REGIMES[escalafon]
    assert ordinary_leave_days(seniority, escalafon) in (
        {days for _, days in regime.tiers} | {regime.beyond}
    )


@given(st.integers(min_value=0, max_value=120), st.integers(min_value=0, max_value=120),
       ESCALAFONES)
def test_more_seniority_is_never_fewer_days(a, b, escalafon):
    """Monótona no decreciente: la antigüedad no puede castigar."""
    if a <= b:
        assert ordinary_leave_days(a, escalafon) <= ordinary_leave_days(b, escalafon)


@given(st.integers(min_value=0, max_value=120), ESCALAFONES)
def test_the_tier_is_the_first_ceiling_the_seniority_does_not_exceed(seniority, escalafon):
    """La propiedad que define «primera regla que matchea gana», que es el
    motor que la política de la épica ④ va a usar para todo."""
    regime = REGIMES[escalafon]
    expected = next((d for c, d in regime.tiers if seniority <= c), regime.beyond)
    assert ordinary_leave_days(seniority, escalafon) == expected


@given(st.integers(min_value=0, max_value=120))
def test_the_docente_regime_is_never_stingier_than_the_general_one(seniority):
    """No es una propiedad de la aritmética sino de **estas dos normas**, y
    si alguna vez deja de valer es porque una de las dos cambió."""
    assert ordinary_leave_days(seniority, "Docente") >= ordinary_leave_days(
        seniority, "General"
    )


@given(
    st.dates(min_value=date(1950, 1, 1), max_value=date(2030, 12, 31)),
    st.integers(min_value=1950, max_value=2040),
    ESCALAFONES,
)
def test_the_leave_is_consistent_with_its_parts(hired, year, escalafon):
    """`ordinary_leave` no puede decir otra cosa que sus dos mitades."""
    if date(year, 12, 31) < hired:
        with pytest.raises(ValueError):
            ordinary_leave(hired, year, escalafon)
        return
    got = ordinary_leave(hired, year, escalafon)
    assert got.seniority == seniority_at(hired, year)
    assert got.days == ordinary_leave_days(got.seniority, escalafon)
    assert got.escalafon == escalafon
    assert got.kind == REGIMES[escalafon].kind


@given(st.dates(min_value=date(1950, 1, 1), max_value=date(2030, 12, 31)))
def test_seniority_grows_by_one_every_year(hired):
    for year in range(hired.year + 1, hired.year + 25):
        assert seniority_at(hired, year) - seniority_at(hired, year - 1) == 1


def test_the_two_regimes_are_the_only_ones_and_they_differ_in_every_axis():
    """Si aparece un tercer escalafón, este test lo obliga a declararse."""
    assert set(REGIMES) == {"Docente", "General"}
    assert len(DOCENTE.tiers) == 3 and DOCENTE.beyond == 35
    assert len(GENERAL.tiers) == 4 and GENERAL.beyond == 30
    assert DOCENTE.kind != GENERAL.kind
    assert DOCENTE.minimum_months is None and GENERAL.minimum_months == 6
