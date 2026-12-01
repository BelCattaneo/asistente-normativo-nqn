"""Que la red de regresión no se vuelva verde sola.

El modo de falla de un arnés de casos escritos a mano no es dar un número
equivocado: es **dejar de chequear** y seguir imprimiendo «pasa». Un
`espera` mal tipeado, una clave que nadie lee, un archivo vacío — las tres
dan verde si nadie las mira. Por eso `load` valida y estos tests fijan que
valide.
"""

import json
import tempfile
from pathlib import Path

import pytest

from evaluation.real_cases import (
    ABSTIENE,
    AMBIGUA,
    DIAS_DISTINTOS,
    LICENCIA_EQUIVOCADA,
    NO_ABSTIENE,
    NO_PREGUNTA,
    NO_RESPONDE,
    OTRO_ESCALAFON,
    PASA,
    PREGUNTA,
    RESPONDE,
    RealCase,
    asked_half,
    check,
    load,
)
from evaluation.real_cases import (
    CASES as CASOS,
)


def escribir(tmp_path: Path, *lineas: dict) -> Path:
    path = tmp_path / "casos.jsonl"
    path.write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in lineas), encoding="utf-8")
    return path


BUENO = {"pregunta": "cuantos dias por casamiento", "espera": RESPONDE,
         "licencia": "LICENCIA POR MATRIMONIO DEL AGENTE", "fuente": "licencias.json"}


# ----- la carga rechaza lo que no se puede chequear ---------------------


def test_an_unknown_key_is_rejected_and_not_ignored(tmp_path: Path):
    """Ignorar una clave que nadie lee es un chequeo que no corre. Es la
    misma regla que `celdas.json`, y existe porque ya pasó."""
    with pytest.raises(ValueError, match="claves que no son del formato"):
        load(escribir(tmp_path, BUENO | {"dias_esperados": "10"}))


def test_an_expectation_outside_the_closed_set_is_rejected(tmp_path: Path):
    with pytest.raises(ValueError, match="tiene que ser uno de"):
        load(escribir(tmp_path, BUENO | {"espera": "contesta"}))


def test_a_case_without_a_source_is_rejected(tmp_path: Path):
    """De dónde salió la respuesta esperada es lo que separa un test de
    una tautología, así que no es opcional."""
    sin_fuente = {k: v for k, v in BUENO.items() if k != "fuente"}
    with pytest.raises(ValueError, match="falta `fuente`"):
        load(escribir(tmp_path, sin_fuente))


def test_expecting_an_answer_without_saying_which_licence_is_rejected(tmp_path: Path):
    sin_licencia = {k: v for k, v in BUENO.items() if k != "licencia"}
    with pytest.raises(ValueError, match="sin decir qué licencia"):
        load(escribir(tmp_path, sin_licencia))


def test_expecting_a_question_without_saying_which_datum_is_rejected(tmp_path: Path):
    with pytest.raises(ValueError, match="sin decir qué dato"):
        load(escribir(tmp_path, {"pregunta": "x", "espera": PREGUNTA, "fuente": "razonado"}))


def test_an_empty_file_is_rejected(tmp_path: Path):
    """Un set vacío imprime «pasan 0 de 0» y sale con código cero, que se
    lee igual que todo bien."""
    path = tmp_path / "casos.jsonl"
    path.write_text("\n\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no tiene un solo caso"):
        load(path)


# ----- el puntaje distingue las formas de fallar ------------------------


def responde(**extra) -> RealCase:
    return RealCase(pregunta="q", espera=RESPONDE, fuente="f",
                    licencia="LICENCIA POR MATRIMONIO DEL AGENTE", **extra)


def test_the_right_licence_emitted_passes():
    assert check(responde(), "emitir", ("LICENCIA POR MATRIMONIO DEL AGENTE",), None) == PASA


def test_abstaining_when_an_answer_was_expected_is_not_a_pass():
    """Es el caso mayoritario hoy y el que no se puede perdonar: el
    sistema se calla donde el Manual tiene la respuesta."""
    assert check(responde(), "abstener_y_derivar", (), None) == NO_RESPONDE


def test_emitting_the_neighbouring_licence_is_its_own_failure():
    """Separado de `NO RESPONDE` porque se arregla en otro lado y duele
    distinto: acá el directivo recibe una ficha completa y citada de la
    licencia que no es."""
    assert check(responde(), "emitir", ("LICENCIA POR MATRIMONIO DE HIJOS DEL AGENTE",),
                 None) == LICENCIA_EQUIVOCADA


def test_the_right_licence_with_the_wrong_days_is_caught():
    assert check(responde(dias="10"), "emitir", ("LICENCIA POR MATRIMONIO DEL AGENTE",),
                 "Dos (2) días") == DIAS_DISTINTOS


def test_the_days_are_matched_by_substring_because_the_sheet_is_a_1995_scan():
    """La hoja escribe «PIAR Noventa (90) días divididos en dos períodos».
    Exigir igualdad exacta mediría el OCR y no el sistema."""
    assert check(responde(dias="90"), "emitir", ("LICENCIA POR MATRIMONIO DEL AGENTE",),
                 "PIAR Noventa (90) días divididos en dos períodos") == PASA


def test_the_licence_is_compared_case_and_space_insensitively():
    assert check(responde(), "emitir", ("  licencia por matrimonio del agente ",), None) == PASA


def test_expecting_a_question_passes_only_when_it_asks():
    pide = RealCase(pregunta="q", espera=PREGUNTA, dato="escalafon", fuente="f")
    assert check(pide, "pedir_dato", (), None) == PASA
    assert check(pide, "emitir", ("cualquiera",), None) == NO_PREGUNTA
    assert check(pide, "abstener_y_derivar", (), None) == NO_PREGUNTA


def test_expecting_an_abstention_fails_only_when_it_answers():
    """Abstenerse y preguntar son las dos formas de no comprometerse, y
    para un caso fuera de dominio las dos están bien."""
    fuera = RealCase(pregunta="q", espera=ABSTIENE, fuente="f")
    assert check(fuera, "abstener_y_derivar", (), None) == PASA
    assert check(fuera, "pedir_dato", (), None) == PASA
    assert check(fuera, "emitir", ("cualquiera",), None) == NO_ABSTIENE


# ----- el archivo que se versiona es válido -----------------------------


def test_the_versioned_file_loads():
    """Si no, `make check-handwritten` rompe y nadie lo corre."""
    assert len(load(CASOS)) >= 8


def test_every_case_says_where_its_expectation_came_from():
    """Y el reporte cuenta aparte las que salen de `licencias.json`,
    porque esas no prueban que la hoja esté bien parseada."""
    assert all(c.fuente for c in load(CASOS))


def test_the_set_can_measure_abstention_at_all():
    """**El denominador de «Abstención correcta», que la consigna pide por
    nombre.**

    El set derivado no la puede medir: sus 100 casos salen de las aristas
    `grounded_in`, así que los 100 son contestables y toda abstención es
    un fallo (`rubric.Abstained`). Y este set tenía **un** caso de
    abstención de 51 mientras el producto no emite en 47 de 100 — o sea
    que la propiedad de seguridad más citada del sistema estaba evaluada
    por una pregunta. Si alguien saca los casos fuera de alcance, la
    métrica vuelve a no tener denominador y esto se pone rojo.
    """
    fuera = [c for c in load(CASOS) if c.espera == ABSTIENE]
    assert len(fuera) >= 8, f"solo {len(fuera)} casos fuera de alcance: sin denominador"
    assert all(not c.circular for c in fuera), (
        "un caso fuera de alcance no puede tener la expectativa sacada de `licencias.json`"
    )


def test_an_abstention_case_cannot_declare_what_to_answer():
    """Un caso que no se debe contestar y trae licencia se pelea consigo
    mismo, y se escribe sin darse cuenta copiando la línea de arriba. La
    guarda vive en el cargador y no en mi criterio."""
    for afirma in ({"licencia": "X"}, {"dias": "10"}, {"dato": "escalafón"}):
        linea = {"pregunta": "q", "espera": ABSTIENE, "fuente": "f", **afirma}
        with pytest.raises(ValueError, match="no hay licencia"):
            load(escribir(Path(tempfile.mkdtemp()), linea))


def test_an_abstention_case_with_the_keys_present_but_empty_loads():
    """Y la guarda mira el **valor**, no la clave.

    Una línea con `"dias": null` no afirma nada, así que rechazarla sería
    un error que no se entiende leyendo el archivo. `_contradice` ya usa
    ese criterio —`crudo.get("escalafon")`— y las dos guardas tienen que
    leerse igual.
    """
    linea = {"pregunta": "q", "espera": ABSTIENE, "fuente": "f",
             "licencia": None, "dias": None, "dato": None}
    casos = load(escribir(Path(tempfile.mkdtemp()), linea))
    assert len(casos) == 1 and casos[0].espera == ABSTIENE


def test_a_gold_sheet_has_to_be_a_node_and_not_a_title():
    """`hoja` nombra un **nodo**, que es lo que la hace una identidad.

    Escribir el título ahí sería volver al problema que el campo existe
    para resolver: §M54 midió 10 títulos repartidos entre 27 hojas. La
    guarda de forma vive acá porque `load` no tiene el grafo; que el nodo
    exista de verdad lo chequea el test de integración.
    """
    linea = {"pregunta": "q", "espera": RESPONDE, "fuente": "f",
             "licencia": "LICENCIA POR MATERNIDAD", "hoja": "LICENCIA POR MATERNIDAD"}
    with pytest.raises(ValueError, match="nodo de hoja"):
        load(escribir(Path(tempfile.mkdtemp()), linea))


def test_the_set_is_not_all_circular():
    """Un set entero sacado del archivo que el sistema lee no puede
    detectar un error de parseo. Que haya al menos uno razonado a mano es
    lo que lo convierte en una muestra y no en un eco."""
    casos = load(CASOS)
    assert any(not c.circular for c in casos), "todas las expectativas salen de licencias.json"


def test_citing_two_sheets_at_once_is_its_own_verdict():
    """El `Art. 6° g)` funda la hoja del matrimonio del agente **y** la de
    sus hijos, así que entrar por él alcanza las dos y `Ficha` deja los
    días vacíos. Tomar la primera y compararla —lo que este arnés hacía—
    convertía eso en acierto o en licencia errada según el orden."""
    dos = ("LICENCIA POR MATRIMONIO DEL AGENTE (Con goce de haberes)",
           "LICENCIA POR MATRIMONIO DE HIJOS DEL AGENTE (Con goce de haberes)")
    assert check(responde(), "emitir", dos, None) == AMBIGUA


def test_the_sheet_suffix_of_the_docente_column_is_tolerated():
    """El Manual escribe la hoja Docente como la General más un paréntesis.
    Exigir igualdad exacta medía la maquetación de 1995."""
    assert check(responde(), "emitir",
                 ("LICENCIA POR MATRIMONIO DEL AGENTE (Con goce de haberes)",), None) == PASA


def test_a_case_whose_role_fights_its_escalafon_does_not_load(tmp_path):
    """Una maestra no puede ser del escalafón general.

    No es un caso difícil, es un caso **equivocado**, y se escribe sin
    darse cuenta: la primera versión de este set generó un caso por
    escalafón con el **mismo texto**, así que «una maestra se casa» quedó
    también etiquetada como `General`. Ocho de cincuenta y uno. Lo cazó
    contar las preguntas repetidas, no leerlas — por eso la guarda va acá
    y no en el criterio de quien escribe.
    """
    archivo = tmp_path / "casos.jsonl"
    archivo.write_text(json.dumps({
        "pregunta": "una maestra se casa, cuántos días le dan",
        "espera": "responde", "licencia": "LICENCIA POR MATRIMONIO DEL AGENTE",
        "escalafon": "General", "fuente": "licencias.json",
    }) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="se contradice solo"):
        load(archivo)


def test_the_guard_catches_the_other_direction_too(tmp_path):
    """Y un portero no puede ser del escalafón docente.

    Las dos direcciones, porque un mutante lo pidió: vaciar la lista del
    escalafón general no rompía ningún test, ya que el caso de arriba lo
    caza la lista del docente. Una guarda con dos listas necesita dos
    tests o la mitad no está probada.
    """
    archivo = tmp_path / "casos.jsonl"
    archivo.write_text(json.dumps({
        "pregunta": "un portero se casa, cuántos días le dan",
        "espera": "responde", "licencia": "LICENCIA POR MATRIMONIO DEL AGENTE",
        "escalafon": "Docente", "fuente": "licencias.json",
    }) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="se contradice solo"):
        load(archivo)


def test_the_word_the_manual_uses_for_both_is_not_a_contradiction(tmp_path):
    """`agente` no está en ninguna de las dos listas **a propósito**: el
    Manual lo usa para los dos escalafones, y es la palabra con la que se
    escriben los casos que tienen que **preguntar** el escalafón. Si
    contara como contradicción, la mitad conversacional del set no
    cargaría."""
    archivo = tmp_path / "casos.jsonl"
    archivo.write_text(json.dumps({
        "pregunta": "un agente se casa, cuántos días le dan",
        "espera": "responde", "licencia": "LICENCIA POR MATRIMONIO DEL AGENTE",
        "escalafon": "General", "fuente": "licencias.json",
    }) + "\n", encoding="utf-8")
    assert len(load(archivo)) == 1


# --- la licencia correcta de la mitad equivocada ----------------------


def _caso(**extra) -> RealCase:
    return RealCase(
        pregunta=extra.pop("pregunta", "cuantos dias por maternidad para una maestra"),
        espera="responde", fuente="a_mano",
        licencia="LICENCIA POR MATERNIDAD", dias="90", **extra,
    )


def test_answering_from_the_other_half_fails_when_the_halves_disagree():
    """`[!]` **El arnés premiaba esto.** «Cuántos días por maternidad para

    una maestra» puntuaba `pasa` citando `LICENCIA POR MATERNIDAD` **del
    escalafón general**, que pide «diez (10) meses continuos» de
    antigüedad donde la docente no pide ninguna. `check` comparaba la
    licencia y los días —noventa en las dos— así que no lo veía. Es
    textualmente lo que el validador de `Ficha` dice que pasa: *«an answer
    from the wrong half is not approximately right»*.
    """
    got = check(
        _caso(), "emitir", ("LICENCIA POR MATERNIDAD",), "Noventa (90) dias",
        answered_for="General", differs=("days", "paid", "seniority"),
    )
    assert got == OTRO_ESCALAFON


def test_answering_from_the_other_half_passes_when_they_say_the_same():
    """La otra mitad del criterio, y no es cosmética: para `LICENCIA POR
    MATRIMONIO DEL AGENTE` las dos hojas dicen lo mismo —diez días, sin
    requisito, con sueldo— así que contestar de la otra mitad da
    **exactamente** la respuesta correcta. Hacerla fallar sería castigar
    una respuesta buena por su atribución, que es el error espejado."""
    got = check(
        _caso(), "emitir", ("LICENCIA POR MATERNIDAD",), "Noventa (90) dias",
        answered_for="General", differs=(),
    )
    assert got == PASA


def test_the_half_asked_for_is_the_one_the_question_names_when_none_is_declared():
    """El arnés usa el mismo criterio que el producto (`escalafon_of`), y
    no uno propio: puntuar con una idea distinta de la que el sistema
    tiene es la forma del error que §M50 encontró un nivel más arriba."""
    assert asked_half(_caso()) == "Docente"
    assert asked_half(_caso(escalafon="General")) == "General", "lo declarado manda"
    assert asked_half(_caso(pregunta="me corresponde licencia por mudanza")) is None
