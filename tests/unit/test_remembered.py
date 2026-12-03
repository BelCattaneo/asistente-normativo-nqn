"""Tests de la caché que comparten las dos llamadas que se repiten.

Lo que importa acá es lo que la caché **no** hace: no guardar la consulta
del directivo, no tirar la respuesta cuando el archivo está roto, y no
reusar generaciones de otro modelo o de otro prompt.
"""

from __future__ import annotations

import json


def test_the_key_is_the_digest_and_not_the_question():
    """La consulta del directivo no entra al archivo.

    `data/interim/` va versionado a propósito para que una medición
    reproduzca sin el modelo, así que la clave es el digest: la misma
    consulta da la misma clave y la re-corrida sigue sin costar, pero el
    contenido del caso no queda escrito. Es la razón que `imagined` ya
    tenía y que esta caché hereda.
    """
    from common.remembered import key_for

    key = key_for("una maestra tuvo un bebe")
    assert "maestra" not in key
    assert key == key_for("  Una   Maestra  Tuvo Un Bebe  "), "pliega espacios y mayúsculas"
    assert key != key_for("un portero se casa")


def test_a_broken_file_reads_as_empty_and_not_as_an_error(tmp_path):
    """Una caché ilegible es una caché vacía: se pierde la velocidad, no
    la respuesta. Un JSON truncado —lo que deja una corrida interrumpida,
    o dos pedidos pisándose— no puede volverse un 500 permanente."""
    from common.remembered import held

    roto = tmp_path / "roto.json"
    roto.write_text('{"a": "b"', encoding="utf-8")
    assert held(roto) == {}
    assert held(tmp_path / "no-existe.json") == {}


def test_what_is_remembered_comes_back(tmp_path):
    from common.remembered import held, remember

    path = tmp_path / "c.json"
    remember(path, {}, "k", "el valor")
    assert held(path) == {"k": "el valor"}
    remember(path, held(path), "otra", "y otro")
    assert held(path) == {"k": "el valor", "otra": "y otro"}


def test_the_write_is_atomic(tmp_path):
    """Dos pedidos concurrentes hacían read-modify-write sobre el mismo
    archivo y podían dejarlo a medias. Los endpoints son `def`, así que
    Starlette los corre en un threadpool y eso pasa de verdad."""
    from common.remembered import remember

    path = tmp_path / "c.json"
    remember(path, {}, "k", "v")
    assert not list(tmp_path.glob("*.tmp")), "no queda el intermedio"
    assert json.loads(path.read_text(encoding="utf-8")) == {"k": "v"}


def test_the_file_is_named_by_who_answers_and_by_the_prompt(tmp_path):
    """`[!]` **Dos razones distintas y las dos ya costaron una medición.**

    Por **quién contesta**: una corrida contra el proveedor remoto
    escribía en el archivo del modelo local, y la corrida local siguiente
    acertaba esas entradas sin llamar a nadie — midiendo un término que
    escribió otro proveedor, en silencio.

    Por el **prompt**: cambiarlo es otra medición, y reusar las viejas la
    escondería.
    """
    from common.remembered import path_for

    uno = path_for(tmp_path, "gemma2:9b", "un prompt")
    otro = path_for(tmp_path, "gemma2:9b", "otro prompt")
    remoto = path_for(tmp_path, "groq:openai/gpt-oss-20b", "un prompt")
    assert uno != otro, "otro prompt, otro archivo"
    assert uno != remoto, "otro proveedor, otro archivo"
    for p in (uno, otro, remoto):
        assert ":" not in p.name and "/" not in p.name, "servible como nombre"
    assert "gemma2_9b" in uno.name, "y legible al abrir el directorio"
