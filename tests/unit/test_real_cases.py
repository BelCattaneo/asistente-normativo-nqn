"""Que la red de regresión no se vuelva verde sola.

El modo de falla de un arnés de casos escritos a mano no es dar un número
equivocado: es **dejar de chequear** y seguir imprimiendo «pasa». Un
`espera` mal tipeado, una clave que nadie lee, un archivo vacío — las tres
dan verde si nadie las mira. Por eso `load` valida y estos tests fijan que
valide.
"""

import json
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
    PASA,
    PREGUNTA,
    RESPONDE,
    RealCase,
    check,
    load,
)

CASOS = Path("data/evaluation/casos_reales.jsonl")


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
    """Si no, `make check-casos-reales` rompe y nadie lo corre."""
    assert len(load(CASOS)) >= 8


def test_every_case_says_where_its_expectation_came_from():
    """Y el reporte cuenta aparte las que salen de `licencias.json`,
    porque esas no prueban que la hoja esté bien parseada."""
    assert all(c.fuente for c in load(CASOS))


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
