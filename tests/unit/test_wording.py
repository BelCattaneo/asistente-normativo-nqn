"""Tests del formato de respuesta: las mismas cuatro ranuras en las cinco formas.

Lo que fijan es que ninguna forma invente una respuesta que no tiene y
que ninguna esconda lo que falta: las dos son la misma regla mirada desde
los dos lados.
"""

import pytest

from interfaces.wording import clean, wording
from kg.ficha import Case, Ficha, Supported
from policies.gate import Evidence, Outcome, decide

CASO = Case(asked="una docente se casa", escalafon="Docente")


def ficha(**campos) -> Ficha:
    todos = {"article", "code", "level", "status", "regulation", "days", "day_kind",
             "seniority", "if_exceeded", "supported_by", "paid", "notes"}
    return Ficha(
        case=CASO,
        licence="provision:ANEXO_II:6:g",
        answered_for="Docente",
        fields={k: Supported(value=v, support=("sheet:M:1:0",)) for k, v in campos.items()},
        unanswered=dict.fromkeys(todos - set(campos), "las hojas del Manual la dejan en blanco"),
    )


def test_a_full_answer_carries_the_number_with_its_unit_and_its_pay():
    """«Diez días» solo es ambiguo: ni hábiles ni corridos, ni con ni sin sueldo.

    `[!]` **Y ya no nombra el escalafón, porque en esta licencia no
    decide.** `LICENCIA POR MATRIMONIO DEL AGENTE` existe en las dos
    mitades y da diez días en las dos —por eso `ambiguous_titles` no la
    marca y la política no pregunta el dato—. La oración lo decía igual,
    y medido sobre cinco consultas que nombran un rol docente **tres**
    contestaban «para el escalafón general»: el número bien y la cláusula
    afirmando la mitad que no era.
    """
    dicho = wording(
        ficha(days="Diez (10) días", day_kind="Hábiles", paid="Con sueldo",
              seniority="Sin requisito"),
        Outcome.EMIT, "cada campo lleva su artículo",
        licence="LICENCIA POR MATRIMONIO DEL AGENTE (Con goce de haberes)",
    )
    assert dicho.says == ("La licencia por matrimonio del agente, sin requisito de antigüedad, "
                          "es de diez (10) días hábiles con sueldo.")
    assert dicho.caveats == ()
    assert dicho.next == ""


def test_the_escalafon_is_named_when_it_changes_the_answer():
    """Y cuando sí decide, se dice: `LICENCIA POR ADOPCION` son 45 días
    para el escalafón docente y 60 para el general, así que de qué mitad
    sale la respuesta **es** parte de la respuesta. Es el mismo criterio
    que decide si vale preguntarlo —`ambiguous_titles`— leído desde la
    redacción en vez de desde la política."""
    dicho = wording(
        ficha(days="Cuarenta y cinco (45) días", paid="Con sueldo",
              seniority="Sin requisito"),
        Outcome.EMIT, "cada campo lleva su artículo",
        licence="LICENCIA POR ADOPCION", escalafon_decide=True,
    )
    assert "para el escalafón docente" in dicho.says


def test_the_sentence_stays_under_thirty_words():
    """La *Guía SAIJ de lenguaje claro*: un concepto por oración, menos de 30 palabras."""
    dicho = wording(
        ficha(days="Noventa (90) días", day_kind="Corridos", paid="Con sueldo",
              seniority="Diez (10) meses continuos o discontinuos"),
        Outcome.EMIT, "x", licence="LICENCIA POR MATERNIDAD",
    )
    assert len(dicho.says.split()) < 30, dicho.says


def test_what_the_manual_does_not_say_is_said_in_words():
    """Una columna vacía no se muestra vacía: se dice que falta."""
    dicho = wording(ficha(days="Dos (2) días"), Outcome.EMIT, "x", licence="LICENCIA X")
    assert "El Manual no dice si los días son hábiles o corridos." in dicho.caveats
    assert "El Manual no dice si es con o sin sueldo." in dicho.caveats
    assert dicho.next == "Conviene confirmarlo antes de firmar."


def test_a_question_does_not_pretend_to_be_an_answer():
    """Lo que cuida: un `ASK` no sale con forma de respuesta — ni licencia,
    ni días, ni citas."""
    dicho = wording(None, Outcome.ASK, "sin ese dato no se puede determinar qué artículo aplica",
                    caveats=("La antigüedad cambia según el escalafón.",),
                    gaps=("situacion_de_revista",))
    assert dicho.says == (
        "Para contestar esto necesito saber en qué situación de revista está: "
        "titular, interino, suplente, permanente o temporario."
    )
    assert dicho.cites == ()
    assert "Decime ese dato" in dicho.next


def test_the_two_questions_the_system_can_ask_are_not_the_same_question():
    """`[!]` **Y antes había una sola redacción para las dos.**

    Con `gaps` lo que falta es un **dato** —la situación de revista, el
    escalafón— y la oración lo nombra. Sin `gaps`, desde que
    `no_contesta_lo_preguntado` pregunta en vez de derivar (§M64), lo que
    falta es **cuál licencia**: el sistema tiene todos los datos y no tiene
    la hoja, así que «necesito un dato más» era falso.

    El caso sin `gaps` **no era alcanzable** cuando ese fallback se
    escribió: `falta_dato_determinante` dispara con `bool(e.decisive_gaps)`,
    así que su `ASK` siempre los trae. La primera versión de este test
    pasaba el motivo de esa regla **sin** gaps, que es una combinación que
    la política no produce, y afirmaba el fallback sobre ella.
    """
    sin_hoja = wording(None, Outcome.ASK,
                       "la ficha encontrada es de otra licencia que la que se preguntó")
    assert sin_hoja.says == "La ficha encontrada es de otra licencia que la que se preguntó."
    assert "de qué licencia se trata" in sin_hoja.next
    assert sin_hoja.cites == ()


def test_with_no_number_the_reason_is_the_answer_and_not_a_fake_one():
    """No hay días que dar: la oración dice qué pasó, con el motivo que la
    política ya redactó para el directivo."""
    dicho = wording(None, Outcome.REFER,
                    "ninguna hoja del Manual documenta esto",
                    cites=("Decreto 1.429/73 ANEXO II · Art. 14°",))
    assert dicho.says == "Ninguna hoja del Manual documenta esto."
    assert dicho.cites == ("Decreto 1.429/73 ANEXO II · Art. 14°",)
    assert "Dirección de Personal" in dicho.next


def test_the_documentation_comes_out_as_a_list():
    dicho = wording(
        ficha(days="Diez (10) días", day_kind="Hábiles", paid="Con sueldo",
              supported_by="- Solicitud de licencia Form. N* 003 - Copia del acta"),
        Outcome.EMIT, "x", licence="LICENCIA X",
    )
    assert dicho.needs == ("Solicitud de licencia Form. N° 003", "Copia del acta")


@pytest.mark.parametrize("basura", ["---", "=--", ".-.-", "", "   ", "6%"])
def test_the_scanner_leftovers_are_not_content(basura):
    assert clean(basura) == ""


def test_the_degree_sign_is_restored_only_after_an_n():
    """Tocar el `%` rompería «100%», que es un valor real de la columna de haberes."""
    assert clean("Form. N* 003") == "Form. N° 003"
    assert clean("100% del sueldo") == "100% del sueldo"


def test_a_licence_with_no_name_does_not_get_one_invented():
    dicho = wording(ficha(days="Dos (2) días", day_kind="Hábiles", paid="Con sueldo"),
                    Outcome.EMIT, "x", licence="")
    assert dicho.says.startswith("Lo que corresponde")


def test_the_answer_sentence_only_exists_when_the_policy_decided_to_answer():
    """Medido corriendo la app: «una portera se casa» entra por el inciso

    del fallecimiento, la ficha sale con sus 12 columnas, el Verificador
    dice que no contesta lo preguntado y la política se abstiene — y esto
    redactaba igual «es de dos (2) días hábiles con sueldo». Decir el
    contenido de una respuesta que el sistema decidió no dar es la falla
    que el proyecto más teme, con la cara de una respuesta correcta.
    """
    dicho = wording(
        ficha(days="Dos (2) días", day_kind="Hábiles", paid="Con sueldo",
              seniority="Sin requisito", supported_by="Acta de defunción"),
        Outcome.REFER,
        "la ficha encontrada es de otra licencia que la que se preguntó",
        licence="LICENCIA POR FALLECIMIENTO DE PARIENTES AFINES",
    )
    assert "dos (2) días" not in dicho.says
    assert dicho.says == "La ficha encontrada es de otra licencia que la que se preguntó."
    assert dicho.needs == (), "ni la documentación de una licencia que no se afirma"
    assert dicho.next == "Conviene derivarlo a Dirección de Personal."


def test_a_caveat_from_the_policy_travels_with_the_answer_and_not_instead_of_it():
    """La vigencia no verificable califica la respuesta: el número se dice

    igual —el Manual lo tabula y para eso está— y al lado va lo que no se
    pudo chequear. Si el motivo ocupara la primera ranura, una respuesta
    que el sistema decidió dar se leería como una que no pudo dar.
    """
    dicho = wording(
        ficha(days="Diez (10) días", day_kind="Hábiles", paid="Con sueldo",
              seniority="Sin requisito"),
        Outcome.EMIT,
        # El motivo **que la política produce hoy**, pedido a `decide` y no
        # escrito acá: la versión anterior traía la oración vieja —sin la
        # norma nombrada— y afirmaba sólo «vigencia no se puede
        # verificar», así que habría quedado verde aunque el nombrado se
        # rompiera entero. Un golden escrito a mano envejece sin avisar.
        decide(Evidence(answered=9, governing="Ley 1974", governing_held=False)).because,
        licence="LICENCIA POR MATRIMONIO DEL AGENTE",
        caveat=True,
    )
    assert "diez (10) días hábiles con sueldo" in dicho.says
    assert any("vigencia no se puede verificar" in c for c in dicho.caveats)
    assert any("Ley 1974" in c for c in dicho.caveats), "la salvedad nombra la norma"


def test_without_the_mark_the_reason_does_not_become_a_caveat():
    """`completa` dice «cada campo resuelto lleva el artículo que lo
    sostiene», que es cierto y no es una salvedad: ponerlo ahí enseñaría
    al directivo a ignorar la ranura."""
    dicho = wording(
        ficha(days="Diez (10) días", day_kind="Hábiles", paid="Con sueldo"),
        Outcome.EMIT, "cada campo resuelto lleva el artículo que lo sostiene",
        licence="LICENCIA X",
    )
    assert dicho.caveats == ()


def test_the_question_names_the_datum_it_needs():
    """**La repregunta dice cuál dato**, porque por la API no hay botones
    al lado que lo revelen. Y en castellano: pedirle a un directivo
    «situacion_de_revista» es pedirle que adivine un identificador."""
    dicho = wording(None, Outcome.ASK, "x", gaps=("situacion_de_revista",))
    assert "situación de revista" in dicho.says
    assert "titular" in dicho.says and "interino" in dicho.says
    assert "situacion_de_revista" not in dicho.says


def test_two_missing_data_are_both_named():
    """Los dos productores de `decisive_gaps` pueden pedir a la vez, y la
    oración tiene que decir los dos o el directivo contesta uno y vuelve
    a la misma pregunta."""
    dicho = wording(None, Outcome.ASK, "x", gaps=("escalafon", "situacion_de_revista"))
    assert "escalafón" in dicho.says and "situación de revista" in dicho.says


def test_a_datum_with_no_phrasing_is_still_named():
    """Regla 10: lo que no se sabe decir se nombra con su identificador en
    vez de desaparecer de la oración."""
    dicho = wording(None, Outcome.ASK, "x", gaps=("sexo",))
    assert "«sexo»" in dicho.says


def test_the_form_the_tool_resolved_reaches_its_own_slot():
    """**Va al lado de la documentación y no adentro**, y por eso es una
    ranura propia: `needs` sale del texto de una fila —lo que el escaneo
    del 95 dejó— y esto lo resuelve una tool contra la arista
    `supported_by` del grafo, mirando todas las filas de la licencia.
    Dos procedencias distintas no se mezclan en una lista."""
    dicho = wording(
        ficha(days="Diez (10) días", paid="Con sueldo"),
        Outcome.EMIT, "cada campo lleva su artículo", form="003",
    )
    assert dicho.form == "003"
    assert "003" not in " ".join(dicho.needs), "la lista del texto no lo absorbe"


def test_a_licence_with_no_numbered_form_leaves_the_slot_empty():
    """19 de las 86 hojas piden un certificado o una declaración jurada y
    no un formulario numerado. Vacío es la respuesta, no una falta."""
    dicho = wording(ficha(days="Diez (10) días"), Outcome.EMIT, "x")
    assert dicho.form == ""
