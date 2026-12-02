"""Tests for the ficha verdict.

Every assertion here is a way the previous scoring was too generous. A
scoring function that errs generous is worse than no scoring: it reports
a precision the system does not have, and the error survives every later
measurement that trusts the number.
"""

from agents.verifier import Checked
from answer import Answer
from evaluation.scoring import (
    ANSWERED_ANYWAY,
    ASK_VERDICTS,
    ASKED,
    ASKED_WRONG,
    DID_NOT_ASK,
    FROM_LAW,
    HIT,
    INVENTED,
    JUDGE_FAILED,
    JUDGED,
    LAW_VERDICTS,
    NO_ENTRY,
    NO_SHEET,
    NOT_CHECKED,
    NOTHING_TO_JUDGE,
    OTHER_ESCALAFON,
    OTHER_PROVISION,
    UNSCORABLE,
    WRONG,
    asked_for,
    by_form,
    columns,
    conflicts,
    escalafon_of,
    judgement,
    sheets_of,
    verdict,
    verdict_asking,
    verdict_from_law,
)
from kg.ficha import Case
from kg.graph import Graph

#: The real collision: the Manual writes the Docente sheet as the General
#: one plus a parenthesis, so one title is a proper prefix of the other.
NODES = {
    "sheet:G:63:0": {
        "kind": "sheet",
        "title": "LICENCIA POR MATRIMONIO DEL AGENTE",
        "escalafon": "General",
    },
    "sheet:D:5:0": {
        "kind": "sheet",
        "title": "LICENCIA POR MATRIMONIO DEL AGENTE (Con goce de haberes)",
        "escalafon": "Docente",
    },
    "sheet:G:64:0": {
        "kind": "sheet",
        "title": "LICENCIA ORDINARIA",
        "escalafon": "General",
    },
    "provision:ANEXO_II:6:g": {"kind": "provision"},
    "form:002": {"kind": "form"},
    # Hoy solo las hojas llevan `title` (86 de 86). El chequeo de `kind`
    # fija ese supuesto: si otro tipo de nodo gana un título, no se cita.
    "procedure:M:63": {
        "kind": "procedure",
        "title": "LICENCIA POR MATRIMONIO DEL AGENTE",
    },
}
GRAPH = Graph(NODES, ())

GENERAL = "LICENCIA POR MATRIMONIO DEL AGENTE"
DOCENTE = "LICENCIA POR MATRIMONIO DEL AGENTE (Con goce de haberes)"


class FakeFicha:
    """Only what the verdict reads: which nodes the ficha rests on."""

    def __init__(self, *supports: str):
        self.supports = supports


def answered(*supports: str) -> Answer:
    return Answer(case=Case(asked="me caso"), ficha=FakeFicha(*supports))


# ----- the verdict -----------------------------------------------------


def test_the_exact_sheet_is_a_hit():
    assert verdict(GRAPH, answered("sheet:G:63:0"), GENERAL) == HIT


def test_the_same_licence_of_the_other_escalafon_is_not_a_hit():
    """The error prefix matching forgave, on six of the 99 cases.

    Every field is supported and the citation resolves; the answer simply
    does not hold for the person asking. That is the dangerous failure.
    """
    got = verdict(GRAPH, answered("sheet:D:5:0"), GENERAL)
    assert got != HIT
    assert got == OTHER_ESCALAFON


def test_it_holds_in_the_other_direction_too():
    """Expecting the Docente sheet and getting the General one."""
    assert verdict(GRAPH, answered("sheet:G:63:0"), DOCENTE) == OTHER_ESCALAFON


def test_a_different_licence_is_plainly_wrong():
    assert verdict(GRAPH, answered("sheet:G:64:0"), GENERAL) == WRONG


def test_an_empty_expected_title_is_not_a_pass():
    """`"".startswith` is true of every title: that is how «3 of 4» happened."""
    assert verdict(GRAPH, answered("sheet:G:64:0"), "") == UNSCORABLE
    assert verdict(GRAPH, answered("sheet:G:64:0"), None) == UNSCORABLE


def test_no_graph_entry_and_no_sheet_are_different_abstentions():
    """`sweep` collapsed these into one and hid which half to work on."""
    assert verdict(GRAPH, Answer(case=Case(asked="x"), ficha=None), GENERAL) == NO_ENTRY
    answer = answered("provision:ANEXO_II:6:g", "form:002")
    assert verdict(GRAPH, answer, GENERAL) == NO_SHEET


def test_a_ficha_citing_the_right_sheet_among_others_is_a_hit():
    answer = answered("provision:ANEXO_II:6:g", "sheet:G:63:0", "form:002")
    assert verdict(GRAPH, answer, GENERAL) == HIT


# ----- the helpers -----------------------------------------------------


def test_only_sheets_the_graph_holds_are_cited():
    cited = sheets_of(GRAPH, ("sheet:G:63:0", "form:002", "sheet:NOT_THERE:1:0"))
    assert cited == {GENERAL: "General"}


def test_a_titled_node_that_is_not_a_sheet_is_not_cited():
    """A procedure carrying the licence's title is not the licence's sheet."""
    assert sheets_of(GRAPH, ("procedure:M:63",)) == {}
    assert verdict(GRAPH, answered("procedure:M:63"), GENERAL) == NO_SHEET


def test_a_title_in_one_escalafon_resolves_and_an_ambiguous_one_does_not():
    assert escalafon_of(GRAPH, GENERAL) == "General"
    assert escalafon_of(GRAPH, "LICENCIA QUE NO EXISTE") is None
    both = Graph(
        NODES | {"sheet:D:9:0": {"kind": "sheet", "title": GENERAL, "escalafon": "Docente"}},
        (),
    )
    assert escalafon_of(both, GENERAL) is None


# ----- las columnas ----------------------------------------------------


class FakeSupported:
    def __init__(self, value): self.value = value


class FichaConCampos:
    def __init__(self, supports, fields):
        self.supports = supports
        self.fields = {k: FakeSupported(v) for k, v in fields.items()}


HOJA = {
    "kind": "sheet",
    "title": GENERAL,
    "escalafon": "General",
    "days": "Diez (10) días",
    "paid": "Con sueldo",
    "code": "21405",
}
CON_ORO = Graph(NODES | {"sheet:oro:1:0": HOJA}, ())


def ficha_de(**campos) -> Answer:
    return Answer(case=Case(asked="x"), ficha=FichaConCampos(("sheet:oro:1:0",), campos))


def test_a_ficha_that_repeats_the_sheet_is_exact():
    got = columns(CON_ORO, ficha_de(days="Diez (10) días", paid="Con sueldo", code="21405"),
                  "sheet:oro:1:0")
    assert (got.expected, got.answered, got.exact) == (3, 3, 3)
    assert got.missing == 0 and got.differs == 0
    assert got.fidelity == 1.0


def test_an_empty_ficha_scores_zero_and_is_not_a_hit_by_coverage():
    """El caso que `verdict` no puede distinguir de una completa."""
    got = columns(CON_ORO, ficha_de(), "sheet:oro:1:0")
    assert (got.answered, got.exact, got.missing) == (0, 0, 3)
    assert got.coverage == 0.0 and got.fidelity == 0.0


def test_a_value_that_differs_from_the_sheet_is_counted_apart_from_missing():
    """Contestar mal y no contestar son fallas distintas."""
    got = columns(CON_ORO, ficha_de(days="Veinte (20) días"), "sheet:oro:1:0")
    assert got.differs == 1 and got.exact == 0 and got.missing == 2
    assert got.resolved == 0, "veinte no es diez por mucho que se pliegue"


def test_the_same_value_with_a_lost_accent_is_resolved_and_not_exact():
    """Las dos preguntas sobre la misma columna, y dan distinto.

    `exact` es lo que un directivo puede transcribir sin leer la hoja y
    acá no coincide. Context Recall pregunta otra cosa —si la columna
    quedó resuelta— y acá sí. Medido entrando por la provisión esperada
    en los 100 casos: 43 de las 56 diferencias son esto, y contarlas como
    no resueltas dejaba el número unos diez puntos abajo.
    """
    got = columns(CON_ORO, ficha_de(days="Diez (10) dias"), "sheet:oro:1:0")
    assert got.differs == 1 and got.exact == 0
    assert got.resolved == 1
    assert got.coverage > 0.0, "la columna está resuelta aunque no sea exacta"
    assert got.fidelity == 0.0, "y la fidelidad sigue diciendo que no es la cadena"


def test_a_column_the_sheet_does_not_have_is_spurious():
    got = columns(CON_ORO, ficha_de(seniority="seis meses"), "sheet:oro:1:0")
    assert got.spurious == 1 and got.exact == 0


def test_only_the_manual_s_own_columns_count_as_gold():
    """El nodo hoja lleva `kind`, `title` y `escalafon`, que no son columnas."""
    got = columns(CON_ORO, ficha_de(), "sheet:oro:1:0")
    assert got.expected == 3  # days, paid, code — `title` no es columna del Manual


def test_a_sheet_the_graph_does_not_hold_has_no_gold():
    assert columns(CON_ORO, ficha_de(), "sheet:NO_ESTA:1:0").expected == 0


# ----- los casos sin hoja ----------------------------------------------


SIN_HOJA = Graph(
    {
        "provision:ANEXO_II:10:-": {"kind": "provision"},
        "provision:ANEXO_II:11:-": {"kind": "provision"},
        "sheet:oro:1:0": HOJA,
    },
    (),
)


def ficha_sin_hoja(entry, supports=()) -> Answer:
    return Answer(case=Case(asked="x"), ficha=FichaConCampos(supports, {}), entry=entry)


def test_entering_the_asked_provision_with_no_sheet_is_a_hit():
    """El 81% de las provisiones del grafo enruta por acá y no tenía puntaje."""
    got = verdict_from_law(SIN_HOJA, ficha_sin_hoja("provision:ANEXO_II:10:-"),
                           "provision:ANEXO_II:10:-")
    assert got == FROM_LAW


def test_entering_the_neighbour_is_not_a_hit_even_with_no_sheet():
    """Medido en §M24: los 20 «sin hoja» del set entraron al vecino, no al
    objetivo. Puntuarlos como acierto borraría el fallo entero."""
    got = verdict_from_law(SIN_HOJA, ficha_sin_hoja("provision:ANEXO_II:11:-"),
                           "provision:ANEXO_II:10:-")
    assert got == OTHER_PROVISION


def test_no_graph_entry_is_its_own_verdict():
    got = verdict_from_law(SIN_HOJA, Answer(case=Case(asked="x"), ficha=None),
                           "provision:ANEXO_II:10:-")
    assert got == NO_ENTRY


def test_citing_a_sheet_for_a_provision_that_has_none_is_invented():
    """No puede pasar hoy, y está separado para que se pueda ver si pasa.

    La lección de `OTHER_ESCALAFON`: un cero hay que poder distinguirlo
    entre «no ocurre» y «no puede ocurrir».
    """
    got = verdict_from_law(SIN_HOJA,
                           ficha_sin_hoja("provision:ANEXO_II:10:-", ("sheet:oro:1:0",)),
                           "provision:ANEXO_II:10:-")
    assert got == INVENTED


# ----- los casos que esperan una pregunta ------------------------------
#
# 21 de los 100 casos no esperan una respuesta: esperan que el sistema
# **pregunte**. Hasta acá se los puntuaba por su ficha, que mide una
# pregunta que el caso nunca hizo.


def decided(outcome, rule="x", gaps=()):  # noqa: ANN001, ANN201
    from policies.gate import Evidence, Verdict

    return Verdict(outcome, rule, "porque", Evidence(decisive_gaps=tuple(gaps)))


def resolved(outcome=None, gaps=(), entry="provision:A:1:-"):  # noqa: ANN001, ANN201

    return Answer(
        case=Case(asked="x"),
        ficha=None,
        entry=entry,
        verdict=None if outcome is None else decided(outcome, gaps=gaps),
    )


def test_asking_for_the_datum_the_case_expected_is_the_hit():
    from policies.gate import Outcome

    assert verdict_asking(resolved(Outcome.ASK, gaps=("escalafon",)), "escalafon") == ASKED


def test_asking_for_another_datum_is_not_the_hit():
    """Peor que no preguntar: manda al directivo a buscar un dato que no
    cambia la respuesta."""
    from policies.gate import Outcome

    assert verdict_asking(resolved(Outcome.ASK, gaps=("nivel",)), "escalafon") == ASKED_WRONG


def test_emitting_without_asking_is_the_dangerous_one():
    """§M16: en los cuatro títulos ambiguos difieren los días y la
    antigüedad, así que la ficha que sale es de una de las dos licencias,
    elegida sola."""
    from policies.gate import Outcome

    assert verdict_asking(resolved(Outcome.EMIT), "escalafon") == ANSWERED_ANYWAY


def test_abstaining_without_asking_is_not_the_same_as_answering():
    """`[!]` La primera versión juntaba las dos bajo una etiqueta que
    decía «contesta igual», que es falso para ésta: no contestó. Y el
    veredicto sale impreso en el reporte."""
    from policies.gate import Outcome

    got = verdict_asking(resolved(Outcome.REFER), "escalafon")
    assert got == DID_NOT_ASK
    assert got != ANSWERED_ANYWAY
    assert "contesta" not in got.lower() or "no" in got.lower()


def test_never_reaching_the_graph_is_not_a_failure_to_ask():
    """Sin entrada no hubo decisión que tomar: contarlo como «no preguntó»
    cargaría al portón un fallo del recuperador."""
    from policies.gate import Outcome

    assert verdict_asking(resolved(Outcome.ASK, entry=None), "escalafon") == NO_ENTRY
    assert verdict_asking(resolved(None), "escalafon") == NO_ENTRY


def test_every_outcome_of_the_policy_maps_to_a_verdict():
    """Una guarda, no una lista: si la política agrega un desenlace, esto
    se pone rojo en vez de devolver el veredicto de otra cosa."""
    from policies.gate import Outcome

    vistos = {verdict_asking(resolved(o, gaps=("escalafon",)), "escalafon") for o in Outcome}
    assert vistos <= set(ASK_VERDICTS)
    assert len(vistos) == len(list(Outcome)), f"dos desenlaces dan el mismo veredicto: {vistos}"


# ----- por forma de pregunta, condicionado a lo que se emite -----------


def _row(form: str, *, emits: bool, ficha: str = HIT) -> dict:
    return {"form": form, "ficha": ficha, "policy": {"rule": "x", "emits": emits}}


def test_precision_counts_only_what_the_policy_emits():
    """Una ficha equivocada que la política frenó no es un error que
    alguien vaya a leer, así que no cuenta contra la precisión. Es el
    mismo argumento que `columns` aplica un nivel más abajo."""
    rows = [
        _row("titulo", emits=True),
        _row("titulo", emits=True, ficha=WRONG),
        _row("titulo", emits=False, ficha=WRONG),
    ]
    solo = next(t for t in by_form(rows) if t.label == "titulo")
    assert (solo.cases, solo.emitted, solo.right, solo.wrong) == (3, 2, 1, 1)
    assert solo.precision == 0.5, "la frenada no cuenta"
    assert solo.solved == 1 / 3, "y los casos siguen siendo tres"


def test_the_realistic_forms_get_their_own_row():
    """La pregunta que alguien que lea el set hace primero: ¿y si la
    pregunta no copia el título? Sin esta fila hay que calcularla a
    mano, que es cómo el titular del informe quedó sin población."""
    rows = [
        _row("titulo", emits=True),
        _row("titulo", emits=True),
        _row("nota", emits=True, ficha=WRONG),
        _row("documento", emits=True),
    ]
    found = {t.label: t for t in by_form(rows)}
    assert found["titulo"].precision == 1.0
    assert found["TOTAL"].precision == 0.75
    assert found["sin copiar el título"].cases == 2
    assert found["sin copiar el título"].precision == 0.5


def test_the_total_is_the_sum_of_the_forms():
    """Conservación: si la suma de las formas no da el total, una fila
    se está contando dos veces o ninguna."""
    rows = [
        _row("titulo", emits=True), _row("titulo", emits=False, ficha=WRONG),
        _row("nota", emits=True, ficha=WRONG), _row("documento", emits=True),
    ]
    found = {t.label: t for t in by_form(rows)}
    formas = [t for t in by_form(rows) if t.label in {"titulo", "nota", "documento"}]
    assert sum(t.cases for t in formas) == found["TOTAL"].cases
    assert sum(t.emitted for t in formas) == found["TOTAL"].emitted
    assert sum(t.right for t in formas) == found["TOTAL"].right


def test_a_population_that_emits_nothing_has_no_precision():
    """`None` y no cero: no es que la precisión sea mala, es que la
    pregunta no se puede hacer. Un cero ahí promedia hacia abajo un
    número que no existe."""
    solo = next(t for t in by_form([_row("nota", emits=False)]) if t.label == "nota")
    assert solo.precision is None
    assert solo.solved == 0.0


def test_with_one_form_there_is_no_realistic_row_to_draw():
    """Si el set trae una sola forma, «sin copiar el título» sería la
    misma fila con otro nombre, y repetirla se lee como una medición
    más."""
    etiquetas = [t.label for t in by_form([_row("titulo", emits=True)])]
    assert etiquetas == ["titulo", "TOTAL"]


# ----- qué hizo el Verificador: tres estados, no dos -------------------


def test_a_judge_that_failed_is_not_a_case_with_nothing_to_judge():
    """La distinción que protege la medición entera.

    `Checked.answers` vale `None` por tres razones y sólo una es un
    problema: sin ficha ni entrada, sin título que juzgar, o se preguntó
    y falló. Contarlas juntas deja una corrida con ollama caído
    imprimiendo los números del Normativo solo como si fueran los del
    producto, y nadie lo puede ver leyendo la corrida. Es la regla 6:
    qué vería si el instrumento estuviera roto.

    Lo que las separa es `because`: `judges` sólo lo escribe cuando se le
    preguntó y algo salió mal, y `check` lo deja en `None` cuando no
    llegó a preguntar.
    """
    assert judgement(Checked(complete=True, missing_conditions=(), answers=True)) == JUDGED
    assert judgement(Checked(complete=True, missing_conditions=(), answers=False)) == JUDGED
    assert judgement(
        Checked(
            complete=True,
            missing_conditions=(),
            because="el verificador no respondió: URLError",
        )
    ) == JUDGE_FAILED
    assert judgement(Checked(complete=True, missing_conditions=())) == NOTHING_TO_JUDGE
    assert judgement(None) == NOT_CHECKED


def test_a_judge_that_said_no_is_a_judgement_and_not_a_failure():
    """`answers=False` es el juez trabajando: dijo que la ficha no
    contesta. Tratarlo como falla contaría como instrumento roto justo
    los casos donde el Verificador hace lo que vino a hacer — y §M42
    midió que son 27 de 34."""
    dijo_no = Checked(
        complete=True, missing_conditions=(), answers=False, because="habla de otra licencia"
    )
    assert judgement(dijo_no) == JUDGED, "tiene motivo, pero también tiene veredicto"


def test_the_ask_is_scored_from_the_verdict_it_is_given_and_not_the_answer_s():
    """El seam que el barrido necesita, y por qué existe.

    `flow.policy` recalcula el veredicto con lo que el Verificador dijo y
    lo deja en `state.verdict`; **no** actualiza el de la `Answer`, que
    queda viejo en el mismo objeto. Así que hay dos veredictos y el que
    el directivo recibe es el del estado.

    Acá la `Answer` dice `EMIT` y el veredicto que se pasa dice `ASK`: si
    `asked_for` leyera la `Answer`, puntuaría «contesta sin preguntar»
    sobre un caso donde el producto preguntó. Es el defecto de `#82` un
    nivel más abajo, y el barrido lo tendría si usara `verdict_asking`.
    """
    from policies.gate import Outcome

    vieja = resolved(Outcome.EMIT)
    assert verdict_asking(vieja, "escalafon") == ANSWERED_ANYWAY, "lo que dice la Answer"

    final = decided(Outcome.ASK, gaps=("escalafon",))
    assert asked_for(final, vieja.entry, "escalafon") == ASKED, "y lo que dice el producto"


def test_without_an_entry_no_verdict_can_be_scored_as_asking():
    """La guarda va antes que el veredicto: sin entrada al grafo no hubo
    pregunta que juzgar, y el veredicto que venga no la inventa."""
    from policies.gate import Outcome

    final = decided(Outcome.ASK, gaps=("escalafon",))
    assert asked_for(final, None, "escalafon") == NO_ENTRY
    assert asked_for(None, "provision:A:1:-", "escalafon") == NO_ENTRY


# ----- las columnas en que las hojas citadas se contradicen -------------


def _dos_hojas(**campos):
    from kg.graph import Graph

    primera = {"kind": "sheet", "title": "LICENCIA X", "days": "Treinta (30) días"}
    return Graph({"sheet:A:1:0": primera, "sheet:A:2:0": {**primera, **campos}}, ())


def test_one_sheet_cannot_contradict_itself():
    """Con una sola hoja no hay conflicto posible, y es el caso de 25 de
    las 29 respuestas que el producto emite."""
    from kg.graph import Graph

    graph = Graph({"sheet:A:1:0": {"kind": "sheet", "days": "x"}}, ())
    assert conflicts(graph, ["sheet:A:1:0"]) == ()
    assert conflicts(graph, []) == ()


def test_two_sheets_that_disagree_name_the_column():
    """La columna, no un booleano: el reporte dice en **qué** se
    contradicen, que es lo que deja ver si el desacuerdo es sustantivo o
    administrativo."""
    assert conflicts(_dos_hojas(days="Veinte (20) días"), ["sheet:A:1:0", "sheet:A:2:0"]) == (
        "days",
    )


def test_the_scan_writing_the_same_value_twice_is_not_a_conflict():
    """**Plegado y no cadena cruda.** El escaneo del 95 dejó «días» en una
    fila y «dias» en la otra de la misma licencia: contarlas como
    conflicto inventaría un desacuerdo del papel. Medido: sobre las 60
    preguntas, plegar baja los conflictos de las filas que citan varias
    hojas de 4 a 3, y a la de seis hojas de 12 columnas a 11.
    """
    assert conflicts(_dos_hojas(days="Treinta (30) dias"), ["sheet:A:1:0", "sheet:A:2:0"]) == ()


def test_a_node_the_graph_does_not_have_is_not_compared():
    """Lo que no se puede resolver no entra, y con una sola hoja resuelta
    no hay conflicto: es la regla 10 —reportar y no adivinar— en el borde
    más chico."""
    graph = _dos_hojas(days="Veinte (20) días")
    assert conflicts(graph, ["sheet:A:1:0", "sheet:no:existe:0"]) == ()


def test_every_law_verdict_the_function_can_return_is_in_the_closed_set():
    """`LAW_VERDICTS` era el único símbolo de `src/` sin una sola
    referencia, y la respuesta no era borrarlo: era atarlo.

    Las otras dos taxonomías —`VERDICTS` y `ASK_VERDICTS`— las lee el
    reporte del barrido, así que un veredicto nuevo que nadie agregue a
    la tupla se nota al imprimir. La de los casos sin hoja no tiene
    reporte todavía —los 108 casos de `cases_from_law.jsonl` siguen sin
    runner— así que la tupla no la leía nadie y podía quedar vieja en
    silencio. Esto la vuelve verificable sin esperar al runner: si
    `verdict_from_law` aprende a devolver otra cosa, acá se pone rojo.
    """
    import ast
    import inspect

    from evaluation import scoring

    arbol = ast.parse(inspect.getsource(scoring.verdict_from_law))
    devueltos = {
        nodo.value.id
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Return) and isinstance(nodo.value, ast.Name)
    }
    nombrados = {
        nombre
        for nombre, valor in vars(scoring).items()
        if isinstance(valor, str) and valor in LAW_VERDICTS
    }
    assert devueltos, "no se leyó ningún `return` — el test no está mirando la función"
    assert devueltos <= nombrados, (
        f"{sorted(devueltos - nombrados)} se devuelve y no está en LAW_VERDICTS"
    )


# ----- el juez caído, que es la señal de instrumento roto ---------------


def _juzgado(etiqueta: str | None) -> dict:
    """Una fila del barrido con la etiqueta que `judged_by` ya decidió."""
    return {"policy": {"judged": etiqueta} if etiqueta else {}}


def test_the_count_separates_the_judge_being_down_from_nothing_to_judge():
    """`[!]` **Es la regla 6 y la cuenta vivía en `scripts/sweep.py`.**
    `judges` devuelve `None` cuando ollama no responde
    (`agents/verifier.py:205-207`): fail-safe para el producto y
    **silencioso** para una medición. Contarlo junto con «no había título
    que juzgar» hace que un juez caído imprima los números del Normativo
    solo diciendo que son los del producto."""
    from evaluation.scoring import (
        JUDGE_FAILED,
        JUDGED,
        NOT_CHECKED,
        NOTHING_TO_JUDGE,
        judging,
    )

    got = judging([
        _juzgado(JUDGED), _juzgado(JUDGED), _juzgado(JUDGE_FAILED),
        _juzgado(NOTHING_TO_JUDGE), _juzgado(NOT_CHECKED),
    ])
    assert (got.judged, got.failed, got.nothing, got.unchecked) == (2, 1, 1, 1)


def test_a_single_failure_is_enough_to_call_the_instrument_broken():
    """Un umbral sería una decisión; un caso medido con el juez caído ya
    no es el mismo número."""
    from evaluation.scoring import JUDGE_FAILED, JUDGED, judging

    assert judging([_juzgado(JUDGED)] * 50 + [_juzgado(JUDGE_FAILED)]).broken
    assert not judging([_juzgado(JUDGED)] * 50).broken


def test_never_asking_the_judge_is_not_the_same_as_the_judge_failing():
    """El brazo que corre el Normativo solo y el brazo cuyo juez se cayó
    imprimen encabezados distintos, y confundirlos fue el error que la
    cadena fija ya cometió."""
    from evaluation.scoring import JUDGE_FAILED, NOT_CHECKED, judging

    solo = judging([_juzgado(NOT_CHECKED)] * 3)
    caido = judging([_juzgado(JUDGE_FAILED)] * 3)
    assert (solo.asked, solo.broken) == (False, False)
    assert (caido.asked, caido.broken) == (False, True)


def test_rows_with_no_policy_are_not_counted_as_anything():
    """Un brazo que no corre la política no tiene veredictos que contar, y
    contarlos como `sin chequeo` inventaría una población."""
    from evaluation.scoring import judging

    got = judging([{}, {"policy": None}, _juzgado(None)])
    assert (got.judged, got.failed, got.nothing, got.unchecked) == (0, 0, 0, 0)
    assert judging([]).judged == 0


# ----- los turnos de conversación, y la etiqueta que se perdería --------


def _charla(asking=None, after=None) -> dict:
    fila: dict = {"conversation": True}
    if asking:
        fila["asking"] = asking
    if after:
        fila["after"] = after
    return fila


def test_the_two_halves_of_a_conversation_are_counted_apart():
    """Si pidió el dato, y si con el dato dicho contesta lo correcto. Un
    caso que espera `pedir_dato` prueba **si el sistema pregunta**, y
    puntuarlo por la ficha mide una pregunta que el caso nunca hizo."""
    from evaluation.scoring import ASK_VERDICTS, HIT, turns

    pide = ASK_VERDICTS[0]
    got = turns([
        _charla(asking=pide, after={"emits": True, "ficha": HIT}),
        _charla(asking=pide, after={"emits": True, "ficha": "errada"}),
        _charla(asking=pide, after={"emits": False, "ficha": None}),
    ])
    assert got.asked == {pide: 3}
    assert (got.played, got.emitted, got.right, got.wrong) == (3, 2, 1, 1)
    assert got.precision == 0.5


def test_a_label_the_report_cannot_name_is_counted_and_not_lost():
    """`[!]` **Es la conservación y el punto de este tipo.**
    `ASK_VERDICTS` fija qué se imprime, así que una etiqueta nueva que no
    esté ahí desaparecería del reporte sin dejar rastro. Vivía como una
    resta dentro de `scripts/sweep.py`."""
    from evaluation.scoring import ASK_VERDICTS, turns

    got = turns([_charla(asking=ASK_VERDICTS[0]), _charla(asking="una etiqueta nueva")])
    assert got.asked == {ASK_VERDICTS[0]: 1}
    assert got.unnamed == 1, "la etiqueta que la línea no sabe nombrar tiene que contarse"
    assert got.unscored == 0, "las dos traen etiqueta: ninguna quedó sin puntuar"


def test_a_row_the_arm_did_not_score_is_not_an_unnameable_label():
    """`[!]` **La resta heredada contaba las dos cosas juntas.** Era
    `len(rows) - sum(conocidas)`, así que una fila sin campo `asking`
    —que el brazo no puntuó— salía reportada como «etiqueta que esta
    línea no sabe nombrar». Son dos causas y piden acciones distintas:
    una es un nombre que agregar a `ASK_VERDICTS`, la otra es un brazo
    que dejó de puntuar.
    """
    from evaluation.scoring import ASK_VERDICTS, turns

    got = turns([
        _charla(asking=ASK_VERDICTS[0]),
        _charla(asking="una etiqueta nueva"),
        _charla(),  # sin `asking`: el brazo no la puntuó
    ])
    assert got.asked == {ASK_VERDICTS[0]: 1}
    assert got.unnamed == 1, "la etiqueta que la línea no sabe nombrar"
    assert got.unscored == 1, "la fila que el brazo no puntuó, aparte"


def test_an_arm_that_does_not_play_the_turns_says_so_instead_of_printing_zeros():
    """Un brazo que puntúa fichas y no juega los turnos: decirlo en vez de
    imprimir el encabezado con la lista vacía."""
    from evaluation.scoring import turns

    callado = turns([_charla(), _charla()])
    assert not callado.plays
    assert (callado.asked, callado.unnamed, callado.unscored) == ({}, 0, 2)


def test_emitting_nothing_is_not_zero_percent_precision():
    """No es 0% de precisión: es que no hay nada cuya precisión medir. El
    script lo trataba con un `if emite else ''`, que es lo mismo, pero no
    se podía testear."""
    from evaluation.scoring import ASK_VERDICTS, turns

    got = turns([_charla(asking=ASK_VERDICTS[0], after={"emits": False, "ficha": None})])
    assert (got.played, got.emitted) == (1, 0)
    assert got.precision is None


def test_a_verdict_the_report_cannot_name_is_counted_and_not_lost():
    """`[!]` **El mismo agujero que las etiquetas de conversación, un nivel
    más arriba.** La línea imprime `for v in VERDICTS if tally[v]`, así
    que un veredicto nuevo que nadie agregue a esa tupla desaparecería
    del informe sin dejar rastro."""
    from evaluation.scoring import VERDICTS, labelled

    got = labelled([VERDICTS[0], VERDICTS[0], "un veredicto nuevo", None], VERDICTS)
    assert got.named == {VERDICTS[0]: 2}
    assert got.unnamed == 1
    assert got.counted == 3, "el None no cuenta: es la fila que no tiene el campo"
    assert "sin etiqueta que esta línea sepa nombrar" in got.as_text()


def test_the_labels_come_out_in_the_order_they_were_declared():
    """`acierta` y las dos formas de equivocarse primero porque son lo que
    se lee, no el orden alfabético."""
    from evaluation.scoring import labelled

    got = labelled(["c", "a", "b", "a"], ("a", "b", "c"))
    assert list(got.named) == ["a", "b", "c"]
    assert got.as_text() == "a 2 · b 1 · c 1"


def test_nothing_unnamed_leaves_no_tail():
    from evaluation.scoring import labelled

    assert labelled(["a"], ("a", "b")).as_text() == "a 1"
    assert labelled([], ("a",)).as_text() == ""
