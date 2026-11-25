"""Tests de fechas: plazos de presentación y fecha de reintegro.

Los de propiedad son los que importan acá, porque la aritmética de fechas
falla en los bordes que un caso de ejemplo no elige: el fin de semana, el
cambio de mes, el término de un día.
"""

from datetime import date, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tools.deadlines import (
    BY_NAME,
    DEADLINES,
    IMMEDIATE,
    WEEKEND,
    Unit,
    deadline,
    ends_on,
    is_working,
    next_working,
    returns_on,
)

DIAS = st.integers(min_value=1, max_value=400)
FECHAS = st.dates(min_value=date(2020, 1, 1), max_value=date(2030, 12, 31))


# ----- los tres plazos del alcance -------------------------------------


def test_the_three_measured_deadlines_are_the_data():
    """§M26: el plan pedía «24 h, 3 días, 5 días, 30 días» y los de 3 y 5
    **no existen** en el alcance — el de 5 está en el capítulo
    disciplinario del EPCAPP."""
    assert {p.amount for p in DEADLINES} == {24, 72, 30}
    assert set(BY_NAME) == {
        "denuncia_policial_accidente", "certificado_medico", "reintegro_cargo_electivo"
    }
    assert all(p.provision and p.article for p in DEADLINES), "cada plazo con su cita"


def test_the_same_inciso_sets_two_deadlines_and_one_has_no_number():
    """«deberá efectuarse ante la autoridad administrativa (…)
    **inmediatamente de ocurrido** aquél, y ante autoridad policial,
    dentro de las veinticuatro (24) horas». Omitir el primero haría ver un
    plazo donde el inciso pone dos."""
    assert "inmediatamente" in IMMEDIATE
    assert BY_NAME["denuncia_policial_accidente"].amount == 24


def test_hours_are_clock_hours_and_not_working_days():
    """Leerlas como hábiles le daría al agente hasta el martes para
    denunciar un accidente del viernes."""
    viernes = datetime(2026, 11, 20, 18, 0)
    assert deadline(viernes, "denuncia_policial_accidente") == datetime(2026, 11, 21, 18, 0)


def test_a_deadline_in_days_lands_on_a_date():
    desde = datetime(2026, 11, 2, 9, 0)
    assert deadline(desde, "reintegro_cargo_electivo").date() == date(2026, 12, 1)


# ----- el término en fecha ---------------------------------------------


def test_a_term_of_one_day_starts_and_ends_the_same_day():
    """Inclusivo del primer día: contar exclusivo daría un día más de
    licencia que el que la norma concede."""
    assert ends_on(date(2026, 11, 23), 1, Unit.CORRIDOS) == date(2026, 11, 23)
    assert ends_on(date(2026, 11, 23), 1, Unit.LABORALES) == date(2026, 11, 23)


def test_the_two_escalafones_land_on_different_dates():
    """Es el punto de esta tool: `calcular_dias` da «25 laborales» para el
    General y «35 corridos» para el Docente, y no terminan igual."""
    lunes = date(2026, 11, 23)
    general = ends_on(lunes, 25, Unit.LABORALES)
    docente = ends_on(lunes, 35, Unit.CORRIDOS)
    assert general != docente
    assert (general, docente) == (date(2026, 12, 25), date(2026, 12, 27))


def test_working_days_skip_the_weekend():
    viernes = date(2026, 11, 20)
    assert ends_on(viernes, 2, Unit.LABORALES) == date(2026, 11, 23)  # viernes y lunes
    assert ends_on(viernes, 2, Unit.CORRIDOS) == date(2026, 11, 21)  # viernes y sábado


def test_an_asueto_is_not_a_working_day_and_comes_from_outside():
    """`Art. 53°` del EPCAPP: «Se considera como no laborables los días de
    asueto total para la administración, **dispuesto por la autoridad
    competente**». No se inventan: entran como dato."""
    navidad = date(2026, 12, 25)
    assert is_working(navidad), "sin calendario, un feriado cuenta como laborable"
    assert not is_working(navidad, {navidad})
    assert ends_on(date(2026, 12, 24), 2, Unit.LABORALES, {navidad}) == date(2026, 12, 28)


def test_a_leave_begins_on_a_working_day():
    """`Art. 3° inc. a)` reglamentación: «En todos los casos el periodo de
    licencia comenzará en día laborable»."""
    sabado = date(2026, 11, 21)
    assert next_working(sabado) == date(2026, 11, 23)
    assert next_working(date(2026, 11, 23)) == date(2026, 11, 23)


def test_the_agent_returns_the_working_day_after_the_term():
    assert returns_on(date(2026, 11, 23), 5, Unit.CORRIDOS) == date(2026, 11, 30)


def test_a_term_of_zero_days_raises_instead_of_inventing_a_date():
    with pytest.raises(ValueError, match="no tiene último día"):
        ends_on(date(2026, 1, 1), 0, Unit.CORRIDOS)


def test_hours_have_no_last_day_and_say_so():
    with pytest.raises(ValueError, match="usá `deadline`"):
        ends_on(date(2026, 1, 1), 24, Unit.HOURS)


# ----- propiedades -----------------------------------------------------


@given(FECHAS, DIAS)
def test_a_calendar_term_is_exactly_the_days_asked(start, amount):
    assert (ends_on(start, amount, Unit.CORRIDOS) - start).days == amount - 1


@given(FECHAS, DIAS)
def test_a_working_term_is_never_shorter_than_a_calendar_one(start, amount):
    """Saltear días solo puede empujar la fecha hacia adelante."""
    assert ends_on(start, amount, Unit.LABORALES) >= ends_on(start, amount, Unit.CORRIDOS)


@given(FECHAS, DIAS)
def test_a_working_term_always_ends_on_a_working_day(start, amount):
    assert is_working(ends_on(start, amount, Unit.LABORALES))


@given(FECHAS, DIAS, DIAS)
def test_more_days_never_end_earlier(start, a, b):
    """Monótona en el término, en las dos unidades."""
    if a <= b:
        for unit in (Unit.CORRIDOS, Unit.LABORALES):
            assert ends_on(start, a, unit) <= ends_on(start, b, unit)


@given(FECHAS, DIAS)
def test_the_return_is_always_after_the_term_and_on_a_working_day(start, amount):
    for unit in (Unit.CORRIDOS, Unit.LABORALES):
        back = returns_on(start, amount, unit)
        assert back > ends_on(start, amount, unit)
        assert is_working(back)


@given(FECHAS)
def test_the_next_working_day_is_within_the_weekend_length(day):
    """Sin asuetos, nunca hay más de dos días no laborables seguidos."""
    assert 0 <= (next_working(day) - day).days <= len(WEEKEND)


@given(FECHAS, st.sampled_from(sorted(BY_NAME)))
def test_every_deadline_is_after_its_start(start, name):
    desde = datetime.combine(start, datetime.min.time()) + timedelta(hours=9)
    assert deadline(desde, name) > desde
