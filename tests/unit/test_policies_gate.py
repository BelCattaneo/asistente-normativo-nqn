"""Tests de la política: el orden, el motivo, y que la omisión sea cerrada.

Lo que estos tests fijan no es cada regla por separado sino **las tres
propiedades que el plan dice que no son accidentales**: que las de
abstención se evalúen primero y gane la primera que matchea, que cada
veredicto lleve su motivo, y que no haya camino que emita por descuido.
"""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from policies.gate import (
    ENOUGH_COLUMNS,
    FLOOR,
    RULES,
    Evidence,
    Outcome,
    Rule,
    decide,
)

BIEN = {"answered": 9, "governing": "Ley 1878", "governing_held": True}


# ----- las tres propiedades que no son accidentales --------------------


def test_the_default_is_closed_when_no_rule_matches():
    """El valor por omisión de un portón tiene que ser no emitir. Con
    `RULES` no puede pasar, y se testea igual porque la política se edita
    como datos y un hueco no debe emitir."""
    got = decide(Evidence(**BIEN), rules=())
    assert got.outcome is Outcome.REFER
    assert got.rule == "ninguna_regla"
    assert "por omisión" in got.because


def test_abstention_wins_over_emission_because_of_the_order():
    """Una evidencia que matchea una regla de abstención **y** la de
    emisión sale abstenida: el orden es la política."""
    got = decide(Evidence(**BIEN | {"governing": None}))
    assert got.outcome is Outcome.REFER
    assert got.rule == "sin_norma"


def test_a_norm_absent_from_the_corpus_answers_and_carries_what_it_could_not_check():
    """**La vigencia no verificable califica una respuesta, no la cancela.**

    Medido sobre los 100 casos: la regla frenaba 20 fichas —**14
    correctas** y 6 equivocadas— y de las 34 equivocadas que llegan a
    `completa` el Verificador caza 27 y deja 7. Retener 14 respuestas
    buenas para evitar 6 que otro filtro ya ataja es el canje al revés.

    `kg/build.py:738-745` ya tenía escrito qué corresponde: desde la
    tabulación del Manual se puede contestar —para eso está el Manual—
    pero no se puede chequear que la norma siga diciendo lo que el Manual
    dice, *«y una respuesta que no lleva esa distinción afirma más de lo
    que sabe»*. Así que emite **llevándola**, y `caveat` es lo que marca
    que el motivo va como salvedad y no como la respuesta.
    """
    got = decide(Evidence(**BIEN | {"governing_held": False}))
    assert got.rule == "norma_ausente"
    assert got.outcome is Outcome.EMIT
    assert got.caveat, "el motivo viaja como salvedad"
    assert "vigencia" in got.because


def test_only_the_rule_that_qualifies_an_answer_marks_a_caveat():
    """Las demás no: en una abstención el motivo **es** la respuesta, y
    marcarlo como salvedad lo pondría al lado de una respuesta que no
    existe."""
    marcadas = [rule.name for rule in RULES if rule.caveat]
    assert marcadas == ["norma_ausente"]
    assert all(rule.outcome is Outcome.EMIT for rule in RULES if rule.caveat)


def test_every_rule_carries_a_reason_and_it_reaches_the_verdict():
    """«La política no solo decide, explica» — y el motivo es lo que va a
    la respuesta o a la derivación."""
    assert all(rule.because.strip() for rule in RULES)
    for evidence in (
        Evidence(**BIEN),
        Evidence(**BIEN | {"governing_held": False}),
        Evidence(**BIEN | {"affinity": 0.5}),
        Evidence(**BIEN | {"decisive_gaps": ("escalafon",)}),
    ):
        assert decide(evidence).because.strip()


def test_the_abstention_rules_come_before_the_emitting_ones():
    """Fail-safe por construcción, leído del orden de la lista.

    Dos emiten desde §M41 —`norma_ausente` con su salvedad y `completa`—
    y las dos van al final: una abstención detrás de una emisión no se
    podría leer del orden, aunque sus condiciones no se pisen.
    """
    outcomes = [rule.outcome for rule in RULES]
    emiten = [i for i, o in enumerate(outcomes) if o is Outcome.EMIT]
    assert emiten == list(range(len(RULES) - len(emiten), len(RULES)))


# ----- cada regla, y el número que la justifica ------------------------


def test_out_of_domain_uses_the_measured_floor():
    """§M22: las ocho preguntas fuera de dominio que devolvían ficha
    completa están todas debajo de 0,80, y el piso no cuesta un caso.

    El **0,80 va literal** y no como `FLOOR`: con la constante, mover el
    piso movería el test con él y el número medido no quedaría fijado por
    nada. Lo encontró un mutante que ponía `FLOOR = 0.0` y sobrevivía.
    """
    assert FLOOR == 0.80, "si el piso cambia, tiene que cambiar con una medición"
    assert decide(Evidence(**BIEN | {"affinity": 0.80})).emits
    assert decide(Evidence(**BIEN | {"affinity": 0.799})).rule == "fuera_de_dominio"
    assert decide(Evidence(**BIEN | {"affinity": 0.786})).rule == "fuera_de_dominio"  # Francia


def test_an_unmeasured_affinity_does_not_abstain():
    """`None` es «no se midió», no «dio bajo». Tratarlo como bajo
    abstendría en todo caso que no pasó por el recuperador."""
    assert decide(Evidence(**BIEN | {"affinity": None})).emits


def test_a_missing_governing_norm_is_reported_on_every_answer_it_touches():
    """Medido: 46 de 86 hojas se fundan en una norma que el corpus no
    tiene, y esta regla dispara en el 44% de los casos. Dispara igual
    desde que emite — lo que cambió es dónde va el motivo, no si se
    dice."""
    got = decide(Evidence(**BIEN | {"governing_held": False}))
    assert got.rule == "norma_ausente"
    assert "vigencia" in got.because and got.caveat


def test_the_caveat_names_the_norm_without_claiming_the_corpus_lacks_it():
    """El reparo nombra la norma, y afirma sólo lo que se sabe de ella.

    Nombrarla lo pidió usar la app: «la hoja se funda en una norma que el
    corpus no contiene» salía justo debajo de «EPCAPP Cap. VI · Art. 78°
    inciso a)» y se leía como si la norma ausente fuera el artículo que se
    acababa de citar. Son dos cosas distintas: el artículo es **de dónde
    sale** la respuesta, la norma es **lo que no se puede chequear**.

    Y nombrarla volvió la oración verificable, que destapó la segunda
    mitad: era falsa en la mitad de los disparos. Medido, **17 de las 24**
    hojas que rige la Ley 1974 se fundan en un artículo del EPCAPP que el
    corpus **sí** tiene, y si esa norma es el EPCAPP no se puede decidir
    —el documento no se identifica a sí mismo—. Así que la oración dice
    que no hay documento **bajo ese nombre**, que es cierto siempre, en
    vez de que el corpus no la tiene, que es más de lo que sabe.
    """
    got = decide(Evidence(**BIEN | {"governing_held": False}))
    assert "Ley 1878" in got.because
    assert "{" not in got.because, "el marcador quedó sin rellenar"
    assert "no contiene" not in got.because, (
        "afirmaría que el corpus no tiene la norma, y de 24 hojas 17 citan "
        "un artículo del EPCAPP que sí tiene"
    )


def test_a_reason_that_names_a_datum_that_is_not_there_breaks_loud():
    """Un reparo que dijera «se rige por None» afirma algo falso sobre la
    norma, así que romper es lo correcto y callar no.

    No puede pasar con `RULES` —el `when` de `norma_ausente` exige la
    norma, así que el dato que el motivo nombra está garantizado por la
    propia condición— y se testea igual porque la política se edita como
    datos y una regla nueva puede nombrar lo que no tiene.
    """
    inventada = (Rule("inventada", lambda e: True, Outcome.EMIT,
                      "nombra {superseded}, que esta evidencia no trae"),)
    with pytest.raises(KeyError):
        decide(Evidence(answered=9), rules=inventada)


def test_a_sheet_naming_no_norm_at_all_is_its_own_rule():
    """Una hoja sin norma y una con una norma ausente son dos problemas
    distintos: el primero es del Manual, el segundo del corpus."""
    got = decide(Evidence(answered=9, governing=None))
    assert got.rule == "sin_norma"


def test_contradictory_supports_abstain():
    got = decide(Evidence(**BIEN | {"contradictions": (("a", "b"),)}))
    assert got.outcome is Outcome.REFER
    assert got.rule == "soportes_contradictorios"


def test_a_decisive_gap_asks_instead_of_abstaining():
    """`ASK` y no `REFER`: el dato se puede conseguir. Pero tiene costo —
    Tlaxcala mide 53,33% de abandono— así que solo cuando **cambia qué
    artículo aplica**, que §M16 midió en 4 de 69 títulos."""
    got = decide(Evidence(**BIEN | {"decisive_gaps": ("escalafon",)}))
    assert got.outcome is Outcome.ASK


def test_a_contradiction_outranks_a_missing_datum():
    """Pedir un dato para después no poder usarlo es gastarle el 53% de
    abandono al directivo por nada."""
    got = decide(
        Evidence(**BIEN | {"decisive_gaps": ("escalafon",), "contradictions": (("a", "b"),)})
    )
    assert got.outcome is Outcome.REFER


def test_a_ficha_too_thin_to_be_an_answer_abstains():
    """El umbral va literal por lo mismo: es el único número del módulo
    que no sale de una medición, así que tiene que estar fijado donde se
    lea, no derivado de sí mismo."""
    assert ENOUGH_COLUMNS == 3
    assert decide(Evidence(**BIEN | {"answered": 2})).rule == "ficha_demasiado_fina"
    assert decide(Evidence(**BIEN | {"answered": 3})).emits
    assert decide(Evidence(**BIEN | {"answered": 0})).rule == "ficha_demasiado_fina"


def test_by_elimination_is_not_a_rule_because_it_was_measured_useless():
    """§M22 lo midió: como portón cuesta 5 aciertos para quitar 1 errada y
    la precisión queda igual. Está en la evidencia para que el motivo lo
    pueda nombrar, no para decidir."""
    assert decide(Evidence(**BIEN | {"by_elimination": True})).emits
    assert not any("by_elimination" in rule.name for rule in RULES)


# ----- propiedades -----------------------------------------------------


@given(
    st.integers(min_value=0, max_value=12),
    st.booleans(),
    st.one_of(st.none(), st.floats(min_value=0.5, max_value=1.0)),
    st.booleans(),
)
def test_every_evidence_gets_exactly_one_verdict(answered, held, affinity, bye):
    """Total y determinista: ninguna evidencia queda sin decisión y ninguna
    recibe dos."""
    evidence = Evidence(
        answered=answered, governing="Ley X", governing_held=held,
        affinity=affinity, by_elimination=bye,
    )
    got = decide(evidence)
    assert got.outcome in set(Outcome)
    assert decide(evidence).outcome is got.outcome


@given(st.integers(min_value=0, max_value=12), st.booleans())
def test_what_emits_without_a_verified_norm_always_carries_the_caveat(answered, held):
    """La propiedad que reemplaza al portón de vigencia.

    Era «no emite sin norma verificada», y §M41 la midió costando 14
    respuestas correctas para evitar 6 equivocadas que el Verificador
    ataja. La propiedad que queda es más débil **y la que el proyecto
    puede sostener**: lo que sale sin poder verificar la vigencia lo
    dice, siempre, para cualquier cantidad de columnas.
    """
    got = decide(Evidence(answered=answered, governing="Ley X", governing_held=held))
    if got.emits and not held:
        assert got.caveat and "vigencia" in got.because

@given(st.floats(min_value=0.0, max_value=1.0))
def test_below_the_floor_never_emits_whatever_else_is_true(affinity):
    got = decide(Evidence(answered=12, governing="Ley X", affinity=affinity))
    if affinity < FLOOR:
        assert not got.emits


def test_the_rules_are_data_that_can_be_shown():
    """«Son datos, no prompt — se leen, se versionan y se pueden mostrar.»"""
    assert all(isinstance(rule, Rule) for rule in RULES)
    shown = "\n".join(f"{r.name}: {r.outcome} — {r.because}" for r in RULES)
    assert "norma_ausente" in shown and "emitir" in shown


def test_a_hole_in_an_edited_policy_does_not_emit():
    """Si alguien edita la lista y deja un rango sin cubrir, cae en la
    omisión cerrada y no en emitir."""
    sin_emitir = tuple(r for r in RULES if r.outcome is not Outcome.EMIT)
    assert not decide(Evidence(**BIEN), rules=sin_emitir).emits


def test_not_entering_the_graph_is_its_own_reason():
    """Sin este campo caía en `sin_norma` y el motivo decía «la hoja no
    nombra ninguna norma»: falso, no hay hoja. §M24 lo midió en 22 de 99,
    y la causa es que ningún pasaje recuperado es un nodo."""
    got = decide(Evidence(entered=False))
    assert got.outcome is Outcome.REFER
    assert got.rule == "sin_entrada"
    # Una sola condición y la exacta. La primera versión era
    # `"no está en el grafo" in because or "en el grafo" in because`, y la
    # segunda es **subcadena de la primera**: el `or` la volvía la única
    # que contaba y era la más débil. Es el `or True` disfrazado, el mismo
    # patrón que costó un error en la épica ①.
    assert "ninguno de los pasajes recuperados está en el grafo" in got.because


def test_out_of_domain_outranks_not_entering():
    """Una pregunta fuera de dominio tampoco entra al grafo, y el motivo
    que le sirve al directivo es el primero: «esto no es algo que el
    Manual cubra», no «no encontré de dónde partir»."""
    got = decide(Evidence(entered=False, affinity=0.5))
    assert got.rule == "fuera_de_dominio"


# ----- el orden, que es la política ------------------------------------


def test_asking_for_the_datum_outranks_warning_about_the_currency():
    """El escalafón cambia **qué licencia** aplica; la vigencia sin
    verificar solo califica una respuesta que puede ser correcta. Medido:
    el reorden mueve 15 de 99 a un motivo más verdadero y emite lo mismo."""
    got = decide(Evidence(answered=9, governing="Ley X", governing_held=False,
                          decisive_gaps=("escalafon",)))
    assert got.outcome is Outcome.ASK
    assert got.rule == "falta_dato_determinante"


def test_a_thin_ficha_outranks_the_unverifiable_norm():
    got = decide(Evidence(answered=1, governing="Ley X", governing_held=False))
    assert got.rule == "ficha_demasiado_fina"


def test_no_sheet_outranks_a_thin_ficha_because_it_explains_it():
    """Una ficha sin hoja tiene cero columnas, así que `ficha_demasiado_fina`
    la atraparía primero y perdería los 20 casos del tercer camino.
    «Ninguna hoja documenta esto» explica **por qué** está fina."""
    got = decide(Evidence(answered=0, has_sheet=False))
    assert got.rule == "sin_hoja"


def test_the_order_is_the_one_that_was_measured():
    """Si alguien reordena, esto dice qué medición hay que repetir."""
    assert [rule.name for rule in RULES] == [
        "fuera_de_dominio", "sin_entrada", "soportes_contradictorios",
        "categoria_superada", "no_contesta_lo_preguntado", "falta_dato_determinante",
        "sin_hoja", "ficha_demasiado_fina", "sin_norma", "norma_ausente", "completa",
    ]
