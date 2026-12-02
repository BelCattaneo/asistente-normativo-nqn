"""Tests del registro: que escriba, que no acumule, y que no escriba la consulta.

Las dos mitades vienen de la misma Clase 2. La lámina de Monitoreo pide
registrar «llamadas a herramientas, decisiones de agentes, errores y
resultados de los controles de seguridad», y la de Protección de
registros pide «evitar almacenar información sensible innecesaria en
prompts, logs y trazas». El `Art. 4°` del Régimen son licencias por
enfermedad y maternidad, así que el texto de una consulta es un dato de
salud de una persona identificable: lo que se anota es el recorrido.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from common.log import NAME, SHAPE, destination, level, logger


@pytest.fixture
def limpio(monkeypatch, tmp_path):
    """Un registro recién nacido, apuntado a un archivo de este test.

    `logging` cachea por nombre para todo el proceso, así que sin esto el
    primer test que escriba se lleva el archivo de todos los demás.
    """
    def apuntado(**entorno):
        for clave, valor in entorno.items():
            monkeypatch.setenv(clave, valor)
        monkeypatch.setenv("LOG_FILE", str(tmp_path / "recorrido.log"))
        logging.getLogger(NAME).handlers.clear()
        return tmp_path / "recorrido.log"
    yield apuntado
    logging.getLogger(NAME).handlers.clear()


def test_what_gets_logged_lands_in_a_file(limpio):
    """La Clase 1 lo pide así: «los logs se guardan en archivos para

    referencia posterior». Antes de esto el proyecto no importaba
    `logging` en ningún archivo de `src/`, así que una consulta que el
    sistema contestaba no dejaba rastro de ninguna clase.
    """
    archivo = limpio()
    logger().info("consulta 3f2a1b9c · normativo(top=5)")
    assert "normativo(top=5)" in archivo.read_text(encoding="utf-8")


def test_the_level_is_written_so_it_can_be_filtered(limpio):
    archivo = limpio()
    logger().warning("algo que alguien tiene que mirar")
    assert "WARNING" in archivo.read_text(encoding="utf-8")
    assert "%(levelname)s" in SHAPE


def test_a_lower_level_is_dropped_and_not_written(limpio):
    """`LOG_LEVEL` es configuración de despliegue y no una constante: un

    servidor que sólo quiera los avisos pone `WARNING` y no toca código.
    """
    archivo = limpio(LOG_LEVEL="WARNING")
    assert level() == "WARNING"
    logger().info("rutina")
    logger().warning("aviso")
    escrito = archivo.read_text(encoding="utf-8")
    assert "aviso" in escrito and "rutina" not in escrito


def test_calling_it_twice_does_not_write_twice(limpio):
    """**El modo de falla clásico de `logging`.** Sin la guarda de

    `handlers`, cada consulta le agrega un handler más al mismo logger y
    la línea mil se escribe mil veces. Se ve recién cuando el archivo ya
    es ilegible.
    """
    archivo = limpio()
    for _ in range(5):
        logger().info("una vez")
    assert archivo.read_text(encoding="utf-8").count("una vez") == 5


def test_it_does_not_also_print_through_the_root(limpio):
    """El recorrido va al archivo y el traceback de una excepción sigue

    yendo a la consola de `uvicorn`: son dos lectores distintos, y
    duplicarlos haría parecer que una falla son dos.
    """
    limpio()
    assert logger().propagate is False


def test_a_directory_it_cannot_create_does_not_break_the_query(monkeypatch, tmp_path):
    """No poder anotar lo que pasó no es razón para no contestar.

    Se fuerza con un archivo donde tendría que ir el directorio, que es
    lo que `mkdir` no puede resolver.
    """
    estorbo = tmp_path / "ocupado"
    estorbo.write_text("no soy un directorio", encoding="utf-8")
    monkeypatch.setenv("LOG_FILE", str(estorbo / "recorrido.log"))
    logging.getLogger(NAME).handlers.clear()
    try:
        logger().info("esto no se escribe en ningún lado y no tira")
        assert isinstance(logger().handlers[0], logging.NullHandler)
    finally:
        logging.getLogger(NAME).handlers.clear()


def test_the_destination_is_read_from_the_environment_on_every_call(monkeypatch):
    """Función y no constante, por lo mismo que `telemetry.endpoint`: así

    un test la mueve con `monkeypatch.setenv` en vez de parchear
    atributos de módulo, que ata el test a la forma del código.
    """
    monkeypatch.delenv("LOG_FILE", raising=False)
    assert destination() == Path("logs/recorrido.log")
    monkeypatch.setenv("LOG_FILE", "/tmp/otro.log")
    assert destination() == Path("/tmp/otro.log")


def test_it_writes_where_the_derivations_already_go(monkeypatch):
    """Un segundo directorio para la segunda cosa que se escribe sería

    inventar un lugar donde nadie va a mirar. `logs/` ya lo escribe
    `interfaces.derivation` y el `.gitignore` ya lo excluye.

    `delenv` porque `tests/conftest.py` apunta la suite a un temporal
    para no escribir en el repositorio, y lo que este test mira es el
    valor por omisión del despliegue.
    """
    from interfaces.derivation import LEDGER

    monkeypatch.delenv("LOG_FILE", raising=False)
    assert destination().parent == LEDGER.parent
