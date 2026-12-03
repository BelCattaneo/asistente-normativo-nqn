"""Lo que vale para todos los tests unitarios.

`[!]` **Un test unitario no abre una conexión, y desde que las facetas se
prendieron por omisión eso dejó de pasar solo.** `answer.resolve` consulta
`asked_facets` en cada consulta, así que al cambiar el default la suite
pasó de 28 s a **4:56** —estaba hablando con `ollama` una vez por test— y
en CI, donde no hay modelo, cada una se iba a esperar el timeout.

Es la regla que `test_agents_verifier` ya tenía escrita para su módulo:
*«un test que llama a `ollama` no corre en CI ni es determinista»*. Acá
se aplica a la suite entera en vez de confiar en que cada test se
acuerde.

**Se corta el borde y no la función.** El primer intento fue poner
`FACETS=0` en todos lados, y está mal por lo que deja sin probar: apagar
la feature para que los tests pasen hace que el camino **por omisión**
—el que corre en producción— no se ejercite nunca. Cortando `_asked`, el
interruptor queda prendido como en el producto, `resolve` recorre el
bloque de facetas de verdad, y lo que no pasa es la conexión.

Lo que el stub devuelve es exactamente lo que devuelve un modelo caído,
que es una salida que el sistema ya sabe tratar y tiene su propio test:
`asked_facets` contesta las seis vacías, `contradict` no veta nada y la
entrada queda donde la dejó el ranking. Así que el default se prueba en
su rama de fail-safe, que es la honesta para un test sin modelo.

Un test que necesita una respuesta concreta la pone él: los del
Verificador con su helper `_dice`, los de `answer` inyectando
`facets_for`. Su `monkeypatch` corre después de esta fixture y la pisa.
"""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _sin_conexion(monkeypatch: pytest.MonkeyPatch) -> None:
    """Corta la única puerta por la que los agentes salen a la red.

    `_asked` es la salida compartida de `judges`, `chosen` y
    `asked_facets` —por eso vive una sola vez, y por eso alcanza con
    cortarla acá—. Devuelve la forma documentada de «no hubo juicio»:
    `(None, motivo)`.
    """
    monkeypatch.setattr(
        "agents.verifier._asked",
        lambda *a, **k: (None, "sin modelo: test unitario"),
    )


@pytest.fixture(autouse=True)
def _sin_escribir_en_el_repo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Y la caché de facetas tampoco va al directorio de trabajo.

    `asked_facets` guarda lo que el modelo contestó en
    `data/interim/facetas/`, que es un directorio **del repositorio** —el
    de `imagined` va versionado a propósito—. Un test que la llama sin
    decir dónde lo escribía ahí, y además se contaminaban entre sí: el
    segundo acertaba la caché del primero y no veía el prompt que venía
    a mirar. Es la misma regla que `tests/conftest.py` ya aplica al
    registro del recorrido.
    """
    monkeypatch.setattr("agents.verifier.FACET_CACHE", tmp_path / "facetas")
