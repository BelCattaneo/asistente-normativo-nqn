"""Que la etapa de consulta no pueda tirar la consulta.

Lo que se cuida acá no es el término que el modelo escribe —eso es el
modelo— sino las tres decisiones que hacen que la etapa sea segura de
tener puesta: que esté apagada por omisión porque la medición lo dice,
que un modelo caído no rompa la consulta, y que el caché no devuelva
generaciones de otro prompt haciéndolas pasar por las de éste.
"""

import json

from rag.retrievers.imagined import GENERATOR, TERSE, imagined, imagining_on


def test_it_is_off_unless_someone_turns_it_on(monkeypatch):
    """Al revés que el Verificador, y lo decide el número: sobre las 51
    preguntas reales queda neutra en aciertos y agrega dos licencias
    equivocadas. Un `IMAGINED` mal tipeado **no** la puede prender."""
    monkeypatch.delenv("IMAGINED", raising=False)
    assert not imagining_on(), "apagada por omisión"
    for valor in ("0", "", "si", "true", "yes", "2"):
        monkeypatch.setenv("IMAGINED", valor)
        assert not imagining_on(), f"{valor!r} no la prende"
    monkeypatch.setenv("IMAGINED", "1")
    assert imagining_on()


def test_a_model_that_is_not_there_returns_no_term_instead_of_raising(tmp_path, monkeypatch):
    """Una etapa de recuperación caída no puede tirar la consulta.

    Devuelve `""` y entonces `resolve` busca con la pregunta sola, que es
    exactamente lo que el sistema hacía antes de que esta etapa
    existiera. Es la misma decisión que `judges` devolviendo `None`.
    """
    monkeypatch.setattr("rag.retrievers.imagined.ENDPOINT", "http://127.0.0.1:1/api/generate")
    assert imagined("una portera se casa", cache=tmp_path) == ""


def test_the_cache_is_keyed_by_the_prompt_and_not_only_by_the_model(tmp_path, monkeypatch):
    """Cambiar el prompt es **otra medición**, y reusar en silencio las
    generaciones viejas la esconderia: el número saldría de un prompt que
    ya no es el que corre.

    Se verifica sin modelo: se escribe a mano el archivo que le
    corresponde a este prompt, se lee de ahí, y después se comprueba que
    con otro prompt ese archivo **no** se usa.
    """
    import hashlib

    stamp = hashlib.sha256((GENERATOR + TERSE).encode()).hexdigest()[:12]
    archivo = tmp_path / f"{GENERATOR.replace(':', '_')}.{stamp}.json"
    archivo.write_text(json.dumps({"una portera se casa": "Licencia por matrimonio. Días."}),
                       encoding="utf-8")
    assert imagined("una portera se casa", cache=tmp_path) == "Licencia por matrimonio. Días."

    # Con otro prompt, la clave cambia: el archivo de arriba no aplica y
    # sin modelo no hay de dónde sacarlo.
    monkeypatch.setattr("rag.retrievers.imagined.TERSE", TERSE + " Y algo más.")
    monkeypatch.setattr("rag.retrievers.imagined.ENDPOINT", "http://127.0.0.1:1/api/generate")
    assert imagined("una portera se casa", cache=tmp_path) == ""


def test_a_cached_term_costs_no_call(tmp_path, monkeypatch):
    """El caché es lo que hace que una medición reproduzca sin ollama. Con
    el endpoint muerto y el término en disco, tiene que salir igual."""
    import hashlib

    stamp = hashlib.sha256((GENERATOR + TERSE).encode()).hexdigest()[:12]
    (tmp_path / f"{GENERATOR.replace(':', '_')}.{stamp}.json").write_text(
        json.dumps({"x": "Licencia por vacaciones. Días."}), encoding="utf-8")
    monkeypatch.setattr("rag.retrievers.imagined.ENDPOINT", "http://127.0.0.1:1/api/generate")
    assert imagined("x", cache=tmp_path) == "Licencia por vacaciones. Días."


def test_the_prompt_never_names_a_licence_an_article_or_a_number():
    """La condición que vuelve honesta a la medición: el prompt se escribió
    **una vez, en genérico y congelado** antes de generar un solo caso. Si
    nombrara una licencia, el término que produce no probaría nada."""
    bajo = TERSE.lower()
    assert "{question}" in TERSE, "la pregunta entra por el molde"
    for palabra in ("matrimonio", "maternidad", "licencia por", "artículo", "art.", "decreto"):
        assert palabra not in bajo, f"el prompt nombra «{palabra}»"
    assert not any(c.isdigit() for c in TERSE.replace("{question}", "")), "sin números"


def test_multiquery_ships_on_and_one_variable_turns_it_off(monkeypatch):
    """**Prendido por omisión**, al revés que `imagining_on`, porque la
    regla de §M52 lo aceptó: C1 7 → 4 y O1 31 → 36 sobre las 60.

    Y un solo lugar lo apaga, para que no se pueda desincronizar de lo
    medido: lo mismo que `verifier_on` hace con el Verificador.
    """
    from rag.retrievers.imagined import multiquery_on

    monkeypatch.delenv("MULTIQUERY", raising=False)
    assert multiquery_on() is True
    monkeypatch.setenv("MULTIQUERY", "0")
    assert multiquery_on() is False
    monkeypatch.setenv("MULTIQUERY", "1")
    assert multiquery_on() is True
