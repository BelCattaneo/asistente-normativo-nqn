"""Tests de la API: que el borde no decida nada y que no mienta.

Lo que se cuida acá no es FastAPI —eso ya está testeado por FastAPI— sino
las tres cosas que este borde puede romper y que el resto del sistema no
puede ver:

1. Que la validación sea **la del dominio** y no un esquema paralelo. Un
   escalafón en minúscula tiene que morir en el contrato, no en un `if`.
2. Que **la ficha viaje aunque el veredicto sea abstenerse**, que es el
   contrato que `answer.py:134-141` ya fija y que una API «prolija»
   rompería devolviendo 204 o un error.
3. Que la trazabilidad llegue al cliente: sin `entrada` y `cita` la
   respuesta no se puede auditar, que es el ítem 3 de la consigna.
"""

import json
import logging
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from interfaces.api import Service, create_app
from kg.graph import Graph
from kg.vocabulary import Edge
from rag.retrievers.hybrid import Retrieved

NODES = {
    "provision:ANEXO_II:6:g": {"kind": "provision"},
    "sheet:M:63:0": {
        "kind": "sheet",
        "title": "LICENCIA POR MATRIMONIO DEL AGENTE",
        "escalafon": "Docente",
        "days": "Diez (10) días",
        "paid": "Con sueldo",
        "code": "21405",
    },
}
GRAPH = Graph(
    NODES, (Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),)
)


@dataclass
class Returning:
    """Un `Hybrid` de juguete: devuelve lo que se le dio, sin modelo denso."""

    records: list[dict]

    def affinity(self, question, keep=None):  # noqa: ANN001, ANN201, ARG002
        return 0.9

    def search(self, question, top=10, keep=None, also=()):  # noqa: ANN001, ANN201, ARG002
        kept = [r for r in self.records if keep is None or keep(r)]
        return [Retrieved(record=r, rank=i) for i, r in enumerate(kept[:top], start=1)]

    def warm(self) -> float:
        """`serve()` calienta los encoders al arrancar, así que el doble
        tiene que saber hacerlo. Cero porque no hay nada que cargar — que
        es también lo que devuelve el real cuando no puede."""
        return 0.0


def passage(article, inciso=None):
    """Un registro del corpus, **con su `source`**.

    El `source` no es decoración del fixture: de ahí sale el sello de
    vigencia, y `seal_of` se niega a sellar un corpus que no dice cuándo
    se cosechó. Un fixture sin él describía un corpus que no existe.
    """
    return {
        "article": article, "inciso": inciso, "nature": "norma", "annex": "ANEXO II",
        "corpus": "regimen", "text": "x", "escalafon": "Docente",
        "source": {"document": "Regimen.pdf", "harvested_on": "2026-11-14"},
    }


@pytest.fixture
def client() -> TestClient:
    """**`verifier=False` explícito y no por omisión.**

    Desde §M39 el default de producción es prendido, y heredarlo acá
    pondría a toda la suite a hablar con `gemma2:9b`. Ya pasó una vez y
    está medido en el test de más abajo: 8,90 s en vez de 0,21 y nada en
    rojo. Un test unitario que depende de 5,4 GB instalados no es un test
    unitario.
    """
    hybrid = Returning(records=[passage(6, "g")])
    return TestClient(create_app(Service(graph=GRAPH, hybrid=hybrid, verifier=False)))


# ----- que el borde no decida ------------------------------------------


def test_the_verdict_comes_from_the_policy_and_not_from_the_endpoint(client):
    """La regla que decidió viaja con su nombre, así que se puede cruzar
    contra `policies.gate.RULES` sin leer la prosa."""
    from policies.gate import RULES

    answer = client.post("/ask", json={"asked": "me caso, qué licencia tengo"})
    assert answer.status_code == 200
    body = answer.json()
    assert body["rule"] in {rule.name for rule in RULES}
    assert body["reason"], "un veredicto sin motivo no se puede derivar a nadie"


def test_the_ficha_travels_even_when_the_verdict_is_to_abstain(client):
    """Es el contrato de `answer.py:134-141`, y una API que devolviera 204
    o un error lo rompería: el veredicto gobierna si el sistema **actúa**,
    no si el directivo puede leer.

    El fixture **se abstiene a propósito**: su hoja no nombra una norma
    vigente, así que la política cae en `sin_norma`. Afirmarlo sin
    condición es lo que hace que el test pruebe algo — un `if decision !=
    "emitir"` no afirmaría nada el día que el fixture empiece a emitir, y
    es el mismo `or True` que este proyecto ya pagó dos veces.
    """
    answer = client.post("/ask", json={"asked": "cuántos días por matrimonio"})
    body = answer.json()
    assert answer.status_code == 200
    assert body["decision"] == "abstener_y_derivar"
    assert body["rule"] == "sin_norma"
    assert body["ficha"] is not None, "se abstuvo y además escondió la ficha"
    assert body["ficha"]["licence"], "la ficha no dice de qué licencia habla"


def test_the_answer_says_where_it_entered_and_what_it_looked_at(client):
    """Sin esto la respuesta no se puede auditar, que es el ítem 3."""
    body = client.post("/ask", json={"asked": "licencia por matrimonio"}).json()
    assert body["entry"], "una ficha sin nodo de entrada no se puede rastrear"
    assert body["considered"], "no dice qué pasajes miró"
    assert body["trace"], "no dice qué nodos del grafo corrieron"


def test_the_ficha_names_the_escalafon_its_fields_hold_under(client):
    """`answered_for` es el supuesto bajo el que vale cada campo, y es el
    fallo más peligroso del proyecto si se pierde en la serialización."""
    body = client.post(
        "/ask", json={"asked": "licencia por matrimonio", "escalafon": "Docente"}
    ).json()
    assert body["ficha"]["answered_for"] == "Docente"


# ----- que valide con el contrato del dominio --------------------------


def test_an_escalafon_the_domain_does_not_know_is_refused_by_the_contract(client):
    """`'docente'` en minúscula contra un corpus que guarda `'Docente'` es
    un bug que el proyecto ya tuvo: `serves` lo aceptaba y no matcheaba
    nada, y un resultado vacío se lee igual que una pregunta sin
    respuesta. Acá muere en el contrato."""
    assert client.post(
        "/ask", json={"asked": "x", "escalafon": "docente"}
    ).status_code == 422


def test_an_empty_question_is_refused(client):
    """`Case.asked` tiene `min_length=1`: una consulta vacía no es una
    consulta, y contestarla sería recuperar sobre la nada."""
    assert client.post("/ask", json={"asked": ""}).status_code == 422


def test_a_request_with_no_question_at_all_is_refused(client):
    assert client.post("/ask", json={}).status_code == 422


def test_the_columns_of_the_ficha_are_the_manual_s_own(client):
    """Y no un esquema propio de la API, que derivaría del contrato."""
    from rag.ingestion.record import LICENCE_FIELDS

    body = client.post("/ask", json={"asked": "licencia por matrimonio"}).json()
    devueltas = set(body["ficha"]["fields"]) | set(body["ficha"]["unanswered"])
    assert devueltas <= set(LICENCE_FIELDS)


# ----- salud -----------------------------------------------------------


def test_health_tells_the_two_halves_apart(client):
    """Sin grafo no hay clausura y sin corpus no hay recuperación, y un 500
    en la primera consulta no distingue una cosa de la otra."""
    body = client.get("/health").json()
    assert body["nodes"] == len(NODES)
    assert body["passages"] == 1


def test_health_counts_what_the_product_can_reach_and_not_what_it_loaded():
    """`passages` promete «pasajes recuperables» y contaba los cargados.

    El índice carga las cinco capas y `serves` deja buscar en menos: las
    segundas copias que la cosecha tiene de tres documentos parseados no
    sirven, y la capa articulada depende de un interruptor. Medido sobre
    el corpus de verdad, 1.713 cargados contra 1.363 alcanzables, y el
    sello de este mismo archivo ya usaba el segundo. Dos cuentas del
    mismo corpus en un archivo es el `derived()` duplicado en chico.

    El fixture trae **uno de cada uno** a propósito: con dos alcanzables
    el test pasaría igual contando mal.
    """
    from rag.retrievers.hybrid import TWICE

    segunda_copia = {
        **passage(9),
        "corpus": "cosechadas",
        "source": {"document": TWICE[0], "harvested_on": "2026-11-14"},
    }
    salud = TestClient(
        create_app(Service(graph=GRAPH, hybrid=Returning(records=[passage(8), segunda_copia]),
                           verifier=False))
    ).get("/health").json()
    assert salud["passages"] == 1, (
        "cuenta los pasajes cargados y no los que el producto puede recuperar"
    )


def test_health_says_whether_the_model_is_on(client):
    """Prenderlo cuesta 5,4 GB, así que quien opera tiene que poder saber
    si lo que contestó pasó por el modelo o no."""
    assert client.get("/health").json()["verifier"] is False
    hybrid = Returning(records=[passage(6, "g")])
    prendido = TestClient(
        create_app(Service(graph=GRAPH, hybrid=hybrid, verifier=True))
    )
    assert prendido.get("/health").json()["verifier"] is True


def test_the_verifier_is_on_by_default_because_it_halves_the_wrong_fichas():
    """§M39: sobre los 100 casos, prendido entrega 32 con **4** fichas
    equivocadas y apagado entrega 37 con **8**. Parte a la mitad el único
    modo de falla que el proyecto declara inaceptable, al precio de una
    respuesta correcta.

    Estuvo apagado porque §M28 midió que el chequeo **de completitud**
    caza 0 de 8 — otro chequeo. Este test fija la decisión para que nadie
    la revierta por el docstring viejo.
    """
    from dataclasses import fields

    por_omision = next(f for f in fields(Service) if f.name == "verifier")
    assert por_omision.default is True


def test_the_harness_and_the_product_read_the_same_switch():
    """**La guarda de que el instrumento mida el producto.**

    `scripts/handwritten.py` nació con `ask=False` escrito a mano, y el
    día que §M39 prendió el Verificador pasó a medir una configuración
    que el producto no tiene — el mismo defecto que `#82` le encontró al
    barrido, cometido horas después de escribirlo.

    Ahora los dos llaman a `verifier_on()`. Esto fija que el arnés no
    vuelva a decidirlo por su cuenta.
    """
    import ast

    arbol = ast.parse(Path("scripts/handwritten.py").read_text(encoding="utf-8"))
    # Sobre el AST y no sobre el texto: el docstring de ese módulo **cuenta**
    # que alguna vez tuvo `ask=False`, y un `in fuente` lo encuentra ahí y
    # se pone rojo por una mención en prosa. Un chequeo que confunde el
    # comentario con el código no es un chequeo.
    fijos = [
        n.lineno
        for n in ast.walk(arbol)
        if isinstance(n, ast.Call)
        for kw in n.keywords
        if kw.arg == "ask" and isinstance(kw.value, ast.Constant)
    ]
    assert not fijos, f"el arnés fija su propia configuración en la línea {fijos}"
    assert "verifier_on" in {
        n.id for n in ast.walk(arbol) if isinstance(n, ast.Name)
    } | {
        a.name for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom) for a in n.names
    }, "el arnés dejó de leer el interruptor del producto"


def test_turning_the_verifier_off_takes_an_explicit_zero():
    """`VERIFIER=0` y no «cualquier cosa que no sea 1». Una variable mal
    tipeada no puede apagar en silencio un chequeo que parte a la mitad
    las fichas equivocadas."""
    import os
    from unittest import mock

    from interfaces.api import serve

    leido = {}

    def espia(service, **kwargs):  # noqa: ANN001, ANN003, ANN202
        leido["service"] = service
        return mock.MagicMock()

    with mock.patch("interfaces.api.create_app", espia), \
         mock.patch("kg.graph.load", return_value=GRAPH), \
         mock.patch("answer.retriever", return_value=Returning(records=[passage(6, "g")])):
        for value, expected in (("0", False), ("1", True), ("", True), (None, True)):
            entorno = {} if value is None else {"VERIFIER": value}
            with mock.patch.dict(os.environ, entorno, clear=True):
                serve()
            assert leido["service"].verifier is expected, f"VERIFIER={value!r}"


# ----- que apagado signifique apagado ---------------------------------


def nunca(*args, **kwargs):  # noqa: ANN002, ANN003, ANN201, ARG001
    raise AssertionError("el modelo se consultó con el Verificador apagado")


def test_with_the_verificador_off_the_model_is_never_consulted(monkeypatch):
    """La propiedad de la que depende que la API arranque sin ollama.

    Sin esto el test pasa igual con `ask=True` **porque el modelo
    contesta**: medido, la suite tardaba 8,90 s en vez de 0,21 y nada se
    ponía rojo. El mutante sobrevivía por su efecto y no por su
    resultado, así que lo que hay que afirmar es que la llamada no
    ocurre, no que la respuesta sea igual.
    """
    monkeypatch.setattr("agents.verifier.judges", nunca)
    hybrid = Returning(records=[passage(6, "g")])
    client = TestClient(create_app(Service(graph=GRAPH, hybrid=hybrid, verifier=False)))
    assert client.post("/ask", json={"asked": "licencia por matrimonio"}).status_code == 200


def test_with_the_verificador_on_the_model_is_consulted(monkeypatch):
    """Y la contracara, que es la única forma de que el test de arriba
    signifique algo: si el modelo no se llamara nunca, los dos pasarían."""
    called: list[tuple] = []

    def espia(question, titles, model=None):  # noqa: ANN001, ANN201
        # `judges` devuelve `(contesta, motivo)`, y `None` no es «no»: es
        # «el modelo no está o no contestó en el formato pedido»
        # (`verificador.py:149-150`). El doble devuelve eso, que es lo
        # que un verificador caído devuelve.
        called.append((question, tuple(titles)))
        return None, "doble de test"

    monkeypatch.setattr("agents.verifier.judges", espia)
    hybrid = Returning(records=[passage(6, "g")])
    client = TestClient(
        create_app(Service(graph=GRAPH, hybrid=hybrid, verifier=True))
    )
    assert client.post("/ask", json={"asked": "licencia por matrimonio"}).status_code == 200
    assert called, "el Verificador estaba prendido y no consultó el modelo"


# ----- la interfaz -----------------------------------------------------


def test_the_interface_is_served_and_is_html(client):
    answer = client.get("/")
    assert answer.status_code == 200
    assert answer.headers["content-type"].startswith("text/html")
    assert "<!doctype html>" in answer.text.lower()


def test_the_interface_asks_nothing_from_the_network(client):
    """Quince minutos de presentación en un aula sin wifi dejan una página
    en blanco si hay un CDN. Nada de red: ni script, ni hoja de estilo, ni
    fuente, ni imagen remota."""
    page = client.get("/").text
    for prohibido in ("http://", "https://", "//cdn", "googleapis", "unpkg", "jsdelivr"):
        assert prohibido not in page, f"la interfaz pide {prohibido} a la red"


def test_the_interface_posts_to_the_endpoint_that_exists(client):
    """Si el endpoint se renombra, esto se pone rojo antes que la demo."""
    page = client.get("/").text
    assert '"/ask"' in page
    assert "/ask" in {route.path for route in client.app.routes}


def test_the_interface_names_the_twelve_columns_of_the_manual(client):
    """Las etiquetas en español son las del propio Manual. Si se agrega una
    columna al contrato y acá no, la ficha se muestra incompleta sin que
    nada falle."""
    from rag.ingestion.record import LICENCE_FIELDS

    page = client.get("/").text
    missing = [col for col in LICENCE_FIELDS if f"{col}:" not in page]
    assert not missing, f"la interfaz no sabe mostrar {missing}"


def test_the_interface_has_a_word_for_each_decision_of_the_policy(client):
    """Una decisión sin título se muestra con su nombre interno, que no es
    castellano para un directivo."""
    from policies.gate import Outcome

    page = client.get("/").text
    for outcome in Outcome:
        assert f"{outcome.value}:" in page, f"la interfaz no sabe decir «{outcome.value}»"


def test_the_interface_escapes_what_comes_from_the_corpus(client):
    """El corpus pasó por OCR y por un modelo de visión, así que su texto
    no es de confianza: va al DOM por `textContent` y no por `innerHTML`
    directo. Es la mitad barata del guardia de inyección (#49)."""
    page = client.get("/").text
    assert "textContent" in page
    assert "function escaped" in page


# ----- que lo que el directivo lee esté en castellano ------------------


def test_every_reason_the_ficha_can_give_has_a_spanish_rendering():
    """La guarda que el defecto pide. Lo encontró **correr la app**, no los
    tests: la ficha mostraba «2 sheets disagree, and which governs is not
    settled» en la columna «Cantidad de días», con dieciocho tests en
    verde y ninguno mirando el idioma.

    Barre las constantes de `kg.ficha` en vez de listarlas acá: una cuarta
    razón agregada allá se pone roja sola.
    """
    import kg.ficha as ficha
    from interfaces.api import IN_SPANISH

    motivos = {v for k, v in vars(ficha).items() if k.isupper() and isinstance(v, str)}
    assert motivos, "el barrido no encontró ninguna razón: el detector está roto"
    missing = motivos - set(IN_SPANISH)
    assert not missing, f"estas razones salen en inglés a la pantalla: {missing}"


def test_an_untranslated_reason_comes_back_as_it_is_instead_of_vanishing():
    """Regla 10: lo que no se puede resolver se devuelve y se informa. Una
    frase genérica de relleno sería indistinguible de una respuesta."""
    from interfaces.api import in_spanish

    assert in_spanish("una razón que nadie tradujo") == "una razón que nadie tradujo"


def test_the_disagreement_reason_keeps_how_many_sheets_disagreed(client):
    """El número es la mitad del motivo: «2 hojas no coinciden» y «6 hojas
    no coinciden» mandan al directivo a lugares distintos."""
    from interfaces.api import in_spanish
    from kg.ficha import DISAGREE

    assert in_spanish(DISAGREE.format(n=7)).startswith("7 hojas")


def test_the_answer_sends_the_reasons_already_in_spanish(client):
    """De punta a punta: lo que sale por HTTP no tiene inglés adentro."""
    body = client.post("/ask", json={"asked": "licencia por matrimonio"}).json()
    assert body["reasons"], "la ficha del fixture deja columnas sin contestar"
    for motivo in body["reasons"].values():
        assert "sheets" not in motivo and "Manual documents" not in motivo, motivo


def test_a_question_longer_than_the_limit_is_refused(client):
    """El filtrado de inputs del ítem 4. Sin esto la API acepta dos
    millones de caracteres y los manda a tokenizar y a vectorizar: medido,
    `Case(asked='x' * 2_000_000)` se construía sin chistar."""
    from kg.ficha import ASKED_AT_MOST

    largo = {"asked": "x" * (ASKED_AT_MOST + 1)}
    assert client.post("/ask", json=largo).status_code == 422


def test_a_question_at_the_limit_still_goes_through(client):
    """Y el límite no puede estar tan bajo que corte a un directivo que
    escribe un párrafo: la consulta más larga del set son 200 caracteres."""
    from kg.ficha import ASKED_AT_MOST

    assert ASKED_AT_MOST >= 1_000, "un párrafo de un directivo no entra"
    justo = {"asked": "licencia por matrimonio " * (ASKED_AT_MOST // 24)}
    assert len(justo["asked"]) <= ASKED_AT_MOST
    assert client.post("/ask", json=justo).status_code == 200


# ----- el portón: nada sale sin que lo pidan (#47) ---------------------


class Spied:
    """Un destino que anota en vez de salir."""

    def __init__(self):
        self.sent: list = []

    def deliver(self, notice):  # noqa: ANN001, ANN201
        self.sent.append(notice)
        return "doble de test"


def served(outbox=None) -> tuple[TestClient, Spied]:
    buzon = outbox or Spied()
    hybrid = Returning(records=[passage(6, "g")])
    servicio = Service(graph=GRAPH, hybrid=hybrid, outbox=buzon, verifier=False)
    return TestClient(create_app(servicio)), buzon


def test_reading_an_answer_never_sends_anything():
    """La propiedad que `#47` pide por nombre: «no va en el camino de leer
    una respuesta». Un `/ask` que derivara convertiría cada lectura en
    un aviso a Dirección de Personal."""
    client, buzon = served()
    for _ in range(3):
        client.post("/ask", json={"asked": "licencia por matrimonio"})
    assert buzon.sent == [], "leer mandó algo"


def test_deriving_is_a_second_act_that_the_director_has_to_ask_for():
    client, buzon = served()
    answer = client.post("/derive", json={"asked": "licencia por matrimonio"})
    assert answer.status_code == 200
    assert len(buzon.sent) == 1


def test_what_was_sent_comes_back_so_the_director_sees_what_he_sent():
    """Confirmar a ciegas no es confirmar."""
    client, _ = served()
    body = client.post("/derive", json={"asked": "licencia por matrimonio"}).json()
    assert "no pudo resolver" in body["notice"]
    assert "corpus cosechado" in body["notice"], "el aviso salió sin sello de vigencia"


#: Un grafo donde la política **emite**: la hoja nombra la norma que la
#: rige y la norma está vigente, así que `completa` gana. Hace falta
#: aparte de `GRAPH` —que abstiene por `sin_norma`— porque un test sobre
#: «qué pasa cuando emite» contra un grafo que abstiene no prueba nada, y
#: condicionarlo con un `if` lo dejaría verde sin afirmar.
EMITE = Graph(
    {
        **NODES,
        "sheet:M:63:0": {**NODES["sheet:M:63:0"], "ruled_by": "norm:ley:1878:-"},
        "norm:ley:1878:-": {"kind": "norm", "held": True, "citation": "Ley 1878",
                            "rank": 3, "year": None},
    },
    GRAPH.edges,
)


def test_an_answer_the_system_could_give_is_refused_with_its_reason():
    """Derivar lo que el sistema contestó le manda a Dirección de Personal
    trabajo que no tiene que hacer. 409 y no 400: la petición está bien,
    el estado del caso no admite derivarla."""
    buzon = Spied()
    hybrid = Returning(records=[passage(6, "g")])
    servicio = Service(graph=EMITE, hybrid=hybrid, outbox=buzon, verifier=False)
    client = TestClient(create_app(servicio))

    emitio = client.post(
        "/ask", json={"asked": "LICENCIA POR MATRIMONIO DEL AGENTE", "escalafon": "Docente"}
    ).json()
    assert emitio["decision"] == "emitir", f"el fixture no emite: {emitio['rule']}"

    answer = client.post(
        "/derive", json={"asked": "LICENCIA POR MATRIMONIO DEL AGENTE", "escalafon": "Docente"}
    )
    assert answer.status_code == 409
    assert "no hay nada que derivar" in answer.json()["detail"]
    assert buzon.sent == []


def test_with_no_destination_configured_it_still_records(tmp_path):
    """Por omisión no cruza el borde —mandar sin que nadie lo configure
    sería mandar sin que nadie lo pida— pero tampoco se pierde."""
    from interfaces.derivation import ToLedger

    ledger = ToLedger(tmp_path / "d.jsonl")
    client, _ = served(outbox=ledger)
    client.post("/derive", json={"asked": "licencia por matrimonio"})
    assert ledger.path.exists() and "sin_" in ledger.path.read_text(encoding="utf-8")


def test_the_derivation_is_validated_by_the_same_contract_as_the_query():
    """El mismo `Case`: un escalafón en minúscula no puede entrar por esta
    puerta si no entra por la otra."""
    client, buzon = served()
    assert client.post("/derive", json={"asked": "x", "escalafon": "docente"}).status_code == 422
    assert buzon.sent == []


def test_the_interface_only_offers_to_derive_when_the_system_did_not_answer(client):
    """El portón, visible: ofrecer derivar una respuesta que el sistema dio
    invita a mandarle a Dirección de Personal trabajo que no tiene."""
    page = client.get("/").text
    assert 'r.decision === "abstener_y_derivar"' in page
    assert '"/derive"' in page


def test_while_it_is_asking_it_only_asks(client):
    """Mostrar la ficha a medio llenar mientras se pide el dato que falta
    es pedirle al directivo que lea doce filas —ocho «no coinciden»— para
    contestar una pregunta de dos opciones. La ficha es la respuesta."""
    page = client.get("/").text
    assert 'const pregunta = r.decision === "pedir_dato"' in page
    assert "if (r.ficha && !pregunta)" in page


def test_the_question_does_not_quote_the_scanned_values(client):
    """Citarlos salía «PIAR Noventa (90) días divididos en dos períodos»:
    el valor viene de un escaneo de 1995 y la basura del OCR convierte la
    explicación en ruido."""
    page = client.get("/").text
    assert "const nombres = cuales.map" in page


def test_the_interface_derives_the_case_it_consulted_and_not_what_is_typed(client):
    """Si mandara lo que hay en la caja al apretar el botón, un directivo
    que empezó a escribir otra cosa derivaría algo que nunca consultó.

    Fija **la propiedad y no el mecanismo**: la versión anterior exigía
    `JSON.stringify(CASO)` textual, y se puso roja cuando `#84` cambió
    justamente ese global por el caso capturado —que cumple lo mismo
    mejor—. Un test que fija la implementación bloquea el arreglo.
    """
    page = client.get("/").text
    body = page[page.index("async function derive("):]
    body = body[: body.index("\n}")]
    assert 'asked").value' not in body, "derivar lee la caja de texto"
    assert "/derive" in body and "JSON.stringify" in body


def test_the_interface_has_no_fields_to_pick_from_before_asking(client):
    """El directivo manda la situación en prosa; si falta un dato, el
    sistema lo pregunta. Un desplegable de escalafón delante le pide algo
    que todavía no sabe que importa — y para la mitad de las licencias no
    importa."""
    page = client.get("/").text
    assert "<select" not in page, "la interfaz tiene campos para elegir"
    assert page.count("<textarea") == 1, "hay más de un campo de entrada"


def test_a_typed_answer_continues_the_case_instead_of_starting_another(client):
    """Si el sistema pregunta el escalafón y el directivo escribe
    «docente» en la caja, eso es **la respuesta**: mandar un caso nuevo
    con la palabra suelta pierde todo lo que había contado."""
    page = client.get("/").text
    assert "function understood" in page
    assert "supply(ASKING," in page


def test_the_interface_does_not_guess_the_missing_datum():
    """Reconoce los valores del dominio y nada más. Que un portero sea

    escalafón General lo sabe el Manual, no una heurística de la
    interfaz, y adivinarlo es el fallo que `answered_for` impide.

    **Esto era un grep de la página** —`"No reconocí eso como" in page`—
    y el ticket `#83` lo señaló como el motivo de que el bucle estuviera
    verde: afirmaba que la frase existía, no que el sistema no adivinara.
    Ahora se ejecuta: «una portera» nombra un cargo del escalafón general
    y el sistema **no** completa el dato con eso.
    """
    seen = _run(
        ("understood", "submitted"),
        'submitted("una portera");',
        _asking(),
    )
    assert not [t for t in seen["received"] if "given" in t], "adivinó el escalafón"


def test_the_interface_shows_examples_and_what_it_does(client):
    """Alguien que abre esto por primera vez tiene que saber qué
    preguntar sin que se lo expliquen."""
    page = client.get("/").text
    assert "EXAMPLES" in page
    assert "¿Qué caso tenés?" in page
    assert "¿Qué puedo preguntar?" in page


def test_the_help_says_what_it_covers_beyond_licences(client):
    """El sistema lee el EPCAPP entero y el Estatuto del Docente, no solo
    el Régimen de Licencias. Prometer menos de lo que hace manda al
    directivo a buscar en otro lado algo que está acá."""
    page = client.get("/").text
    for cubre in ("EPCAPP", "Estatuto del Docente", "RRHH"):
        assert cubre in page, cubre


def test_the_help_says_what_it_does_not_do(client):
    """Y lo que no: para las 255 provisiones sin hoja encuentra la norma y
    se abstiene. Prometerlo entero sería el modo de falla que el proyecto
    existe para evitar."""
    assert "del trámite no sé nada" in client.get("/").text


def test_asking_for_a_datum_puts_the_question_first_and_the_motive_short():
    """«Necesito el escalafón» es un formulario; decir qué cambia es
    alguien explicando por qué no puede contestar todavía, y §M16 midió
    que cambia de verdad en las cuatro. Pero **la pregunta primero**: al
    revés hay que atravesar el motivo entero para llegar a lo que a uno
    le están preguntando.

    Y el verbo antes de la lista, que es lo que arregla la concordancia:
    «la antigüedad que se exige **cambian**» salía mal porque el relativo
    cae entre el sustantivo y el verbo.

    Corrido en node y no buscado como cadena en la página: la aserción
    anterior era `"…según el puesto. ¿Es docente…" in page` y pasaba
    igual si nadie llamaba a `why`.
    """
    question = "¿De qué escalafón es la persona?"
    one = '{"seniority": {"Docente": "Sin requisito", "General": "Diez meses"}}'
    two = '{"days": {"Docente": "90", "General": "90"}, ' + one[1:]
    seen = _run(
        ("why",),
        f"received.push({{ said: why({one}, {question!r}) }});"
        f"received.push({{ said: why({two}, {question!r}) }});"
        f"received.push({{ said: why({{}}, {question!r}) }});",
        "\n".join((_js_const("FIRST"), _js_const("WHAT_CHANGES"))),
    )
    said = [turn["said"] for turn in seen["received"]]
    assert said[0] == f"{question} Según el puesto cambia la antigüedad que se exige."
    assert said[1] == (
        f"{question} Según el puesto cambian la cantidad de días y "
        "la antigüedad que se exige."
    )
    assert said[2] == question, "sin nada que decir del motivo, la pregunta sola"
    assert all(line.startswith("¿") for line in said), "la pregunta va primero"


def test_a_datum_the_page_cannot_offer_is_said_and_not_dropped():
    """Lo que el borde pide y la pantalla no sabe ofrecer se nombra.

    Antes un `continue` lo tiraba, y la burbuja quedaba muda: la política
    decide `pedir_dato`, la respuesta dice «necesito un dato más» y no
    había ni cuál dato ni nada que tocar. El directivo no tiene de dónde
    saber que la que no llega es la pantalla.

    `[!]` **Los dos productores que hay están en `OPTIONS`.** Esto decía
    que `decisive_gaps` tenía uno solo; `answer._gaps` agrega
    `situacion_de_revista`, y la pantalla lo ofrece con botones. Así que
    esta rama sigue sin alcanzarse por el camino real —y por eso se fija
    acá— pero por una razón distinta: no es que haya un productor, es que
    los dos están declarados.
    """
    seen = _run(
        ("unofferable",),
        'received.push({ said: unofferable(["sexo"]) });'
        'received.push({ said: unofferable(["escalafon"]) });'
        'received.push({ said: unofferable(["escalafon", "sexo"]) });'
        "received.push({ said: unofferable(undefined) });",
        _js_const("OPTIONS"),
    )
    said = [turn["said"] for turn in seen["received"]]
    assert said[0] == ["Me falta un dato que esta pantalla todavía no sabe pedir: «sexo»."]
    assert said[1] == [], "el escalafón sí lo sabe ofrecer, y con botones"
    assert said[2] == said[0], "nombra solo el que no sabe, no los dos"
    assert said[3] == [], "sin nada pedido no inventa un reparo"


def test_everything_interpolated_into_innerHTML_goes_through_the_guard(client):
    r"""El guardia de la página, auditado donde sí se puede.

    `escaped()` escapa usando `textContent` + `innerHTML`, que es el
    serializador del navegador — **node no lo tiene**, así que ejecutar el
    real en el arnés mediría el doble y no el guardia. Lo que sí se puede
    verificar, y es lo que de verdad protege, es que **nada entre a
    `innerHTML` sin pasar por él**: el agujero no sería un `escaped()`
    roto, sería una interpolación nueva que no lo use.

    Hacía falta porque el único test que lo nombraba buscaba la cadena
    `"function escaped"` en la página, y el stub del arnés lo tenía como
    `return asText(s)` —un no-op—. O sea que vaciar el guardia dejaba los
    99 tests de la página en verde, con 31 lugares metiendo texto de OCR,
    salida del modelo y lo que el directivo tipea dentro de `innerHTML`.

    Las excepciones van nombradas una por una **a propósito**: agregar una
    tiene que ser una edición deliberada con su razón, no un descuido que
    el test tolera.
    """
    page = client.get("/").text
    js = page[page.index("<script>") + len("<script>") : page.rindex("</script>")]

    #: Lo que puede entrar sin escapar, y por qué. `html` es el parámetro
    #: de «HTML ya armado» de `turn`, y lo que lo arma escapa sus partes;
    #: `chips`, `HELP` y `estado` son HTML construido en la página, y sus
    #: partes variables ya pasan por el guardia; `clase` es una clase CSS
    #: y `pasos.length` un número.
    POR_CONSTRUCCION = {"html", "chips", "HELP", "estado", "clase", "pasos.length"}

    crudas = set()
    for m in re.finditer(r"innerHTML\s*=\s*`", js):
        fin = js.index("`;", m.end())
        for hueco in re.finditer(r"\$\{([^}]*)\}", js[m.end() : fin], re.S):
            expr = " ".join(hueco.group(1).split())
            if "escaped(" in expr or "asCaveat(" in expr:
                continue
            crudas.add(expr)

    assert crudas, "si no hay ninguna interpolación, este test dejó de mirar la página"
    assert crudas <= POR_CONSTRUCCION, (
        f"entra a innerHTML sin pasar por `escaped`: {sorted(crudas - POR_CONSTRUCCION)}"
    )


def test_the_interface_shows_what_was_sent_and_not_just_a_tick(client):
    """Confirmar a ciegas no es confirmar."""
    assert "cuerpo.notice" in client.get("/").text


def test_the_logo_travels_inside_the_page_and_not_over_the_network(client):
    """La firma va embebida como `data:` y no como archivo aparte: la
    presentación puede ser en un aula sin red, y un logo que no carga es
    lo primero que se ve roto."""
    page = client.get("/").text
    assert 'src="data:image/png;base64,' in page
    assert "desarrollado por" in page
    assert 'alt="Lawal"' in page


# ----- qué cambia según el dato que falta ------------------------------


AMBIGUA = Graph(
    {
        "provision:ANEXO_II:6:g": {"kind": "provision"},
        "sheet:D:1:0": {
            "kind": "sheet", "title": "LICENCIA POR ADOPCION", "escalafon": "Docente",
            "days": "Cuarenta y cinco (45) días", "seniority": "Sin requisito",
        },
        "sheet:G:2:0": {
            "kind": "sheet", "title": "LICENCIA POR ADOPCION", "escalafon": "General",
            "days": "Sesenta (60) dias", "seniority": "Diez (10) meses",
        },
    },
    (
        Edge("grounded_in", "sheet:D:1:0", "provision:ANEXO_II:6:g", "l.json"),
        Edge("grounded_in", "sheet:G:2:0", "provision:ANEXO_II:6:g", "l.json"),
    ),
)


def ambigua() -> TestClient:
    hybrid = Returning(records=[passage(6, "g")])
    return TestClient(create_app(Service(graph=AMBIGUA, hybrid=hybrid, verifier=False)))


def test_when_it_asks_it_says_what_changes_without_the_datum():
    """Sin esto la interfaz solo puede exigir un campo. §M16 midió que en
    los cuatro títulos ambiguos difieren los días y la antigüedad, así que
    hay algo concreto que decir."""
    body = ambigua().post("/ask", json={"asked": "LICENCIA POR ADOPCION"}).json()
    assert body["asks_for"] == ["escalafon"]
    assert set(body["changes"]) == {"days", "seniority"}
    assert body["changes"]["days"] == {
        "Docente": "Cuarenta y cinco (45) días", "General": "Sesenta (60) dias"
    }


def test_a_case_that_does_not_need_a_datum_says_nothing_changes():
    """Mandar las diferencias cuando no se pregunta nada haría que la
    interfaz ofrezca opciones sobre una respuesta ya dada."""
    body = ambigua().post(
        "/ask", json={"asked": "LICENCIA POR ADOPCION", "escalafon": "Docente"}
    ).json()
    assert body["asks_for"] == []
    assert body["changes"] == {}


def test_only_the_columns_the_norm_states_are_offered_as_a_reason():
    """`code` y `level` difieren entre escalafones por daño del OCR —
    medido, `2273 Con sueldo 22731 | Sin sueldo` contra `244d1`— y
    ofrecerlas como motivo sería justificar la pregunta con basura."""
    from rag.ingestion.record import STATED_BY_THE_NORM

    body = ambigua().post("/ask", json={"asked": "LICENCIA POR ADOPCION"}).json()
    assert set(body["changes"]) <= set(STATED_BY_THE_NORM)


# ----- los reparos llegan al borde (#87) -------------------------------


def test_every_warning_resolve_can_raise_has_a_spanish_rendering():
    """La misma guarda que las razones de la ficha, para los reparos.

    `resolve` sabe levantar dos y los dos pasan por la API. Si alguien
    agrega un tercero en `answer.py` y no lo traduce, esto se pone rojo
    en vez de mandarle inglés al directivo.
    """
    import answer
    from interfaces.api import _WARNINGS

    reparos = {
        v for k, v in vars(answer).items()
        if k in ("NO_SHEET_REACHED", "SUBSTITUTED") and isinstance(v, str)
    }
    assert len(reparos) == 2, "el barrido no encontró los dos reparos: está roto"
    assert not reparos - set(_WARNINGS), "hay un reparo que sale en inglés"


def test_the_substitution_warning_carries_no_node_identifiers():
    """`SUBSTITUTED` lleva `provision:ANEXO_II:6:h` adentro, y un
    identificador interno no es una cita (`#103`). Lo que el reparo tiene
    que comunicar es **que la ficha puede no ser de la licencia que se
    preguntó**, y eso se dice sin un solo id."""
    from answer import SUBSTITUTED
    from interfaces.api import warning_in_spanish

    said = warning_in_spanish(
        SUBSTITUTED.format(found="provision:ANEXO_II:6:h", entry="sheet:Manual:43:0")
    )
    assert "provision:" not in said and "sheet:" not in said
    assert "puede no ser de la licencia" in said


def test_an_untranslated_warning_comes_back_instead_of_being_swallowed():
    """Regla 10, y `#87` por otra puerta: un reparo que el borde no supo
    traducir sigue siendo un reparo. Tragárselo es volver al defecto."""
    from interfaces.api import warning_in_spanish

    assert warning_in_spanish("un reparo nuevo") == "un reparo nuevo"


def test_the_reply_carries_the_conditions_the_verifier_found_missing():
    """El chequeo computado del Verificador —gratis, sobre el grafo— tenía
    como único lector a `draft()`, que el recorrido no llama. Es el
    `Art. 7° h)` que convierte «la licencia existe» en «existe solo para
    justas internacionales»."""
    from interfaces.api import Reply

    assert "missing_conditions" in Reply.model_fields
    assert "notes" in Reply.model_fields


def test_the_endpoint_sends_the_warnings_it_was_given(client):
    """Que los campos existan no es que viajen: hasta `#87` `resolve` los
    calculaba y el borde los descartaba."""
    body = client.post("/ask", json={"asked": "licencia por matrimonio"}).json()
    assert "notes" in body and "missing_conditions" in body


def test_the_interface_draws_the_warnings_above_the_ficha(client):
    """**Arriba y no adentro.** Un reparo metido entre doce filas de ficha
    se pierde igual que descartado, que es el defecto de `#87`.

    Desde que la respuesta se arma en `interfaces.wording` el orden dejó
    de ser un accidente del orden de los `push`: las salvedades son la
    tercera ranura y la ficha va después, detrás de un desplegable.
    """
    page = client.get("/").text
    assert "function asCaveat" in page, "la interfaz no sabe dibujar un reparo"
    assert ".reparo{" in page, "el reparo no tiene estilo propio y se lee como prosa"
    salvedades = page.index("for (const salvedad of (says.caveats")
    ficha = page.index("const completa = table(r.ficha")
    assert salvedades < ficha, "las salvedades se dibujan debajo de la ficha"


def test_the_answer_warns_about_conditions_it_could_not_check(client):
    """El chequeo computado del Verificador es gratis y su único lector era
    `draft()`, que el recorrido no llama. Es el `Art. 7° h)` que convierte
    «la licencia existe» en «existe sólo para justas internacionales».

    Se chequea sobre la respuesta y no sobre la fuente de la página: la
    salvedad la arma el borde en castellano, así que es testeable.
    """
    said = client.post("/ask", json={"asked": "matrimonio", "escalafon": "Docente"}).json()
    assert said["says"] is not None
    assert isinstance(said["says"]["caveats"], list)



def test_the_derive_button_carries_the_case_it_was_drawn_for(client):
    """**`#84`: derivar cruza el borde, así que mandar el equivocado no se
    arregla después.**

    `CASO` es un único global y cada consulta lo pisa. `derivar()` lo leía
    **en el momento del clic**, así que un botón de un turno anterior
    mandaba a Dirección de Personal el caso de la consulta posterior — uno
    que el directivo nunca vio ni aprobó, lo cual también rompe el HITL de
    `#47`.

    Se fija sobre la fuente: `derivar` recibe el caso por parámetro y no
    lee el global.
    """
    page = client.get("/").text
    body = page[page.index("async function derive("):]
    body = body[: body.index("\n}")]
    assert "CASE" not in body, "derivar volvió a leer el caso global al hacer clic"
    assert "JSON.stringify(caso)" in body, "derivar no manda el caso que recibió"
    assert "const suyo = CASE" in page, "el botón ya no captura el caso que le toca"


def test_the_interface_does_not_draw_twelve_rows_saying_the_same_thing(client):
    """**`#78`.** Ante `sin_hoja` la ficha vuelve con las doce columnas
    repitiendo «ninguna hoja del Manual documenta esta licencia» — una
    pantalla entera para una frase que ya está escrita arriba.

    La tabla sirve cuando las columnas **difieren**. Cuando todas dan el
    mismo motivo y ninguna se contestó, va la frase sola.
    """
    page = client.get("/").text
    assert "function emptyAndRepeated" in page
    body = page[page.index("function table("):]
    body = body[: body.index("\n}")]
    assert "emptyAndRepeated" in body, "la tabla se dibuja sin preguntar si es toda igual"


def test_the_interface_shows_something_that_moves_while_it_waits(client):
    """**`#79`.** «Buscando en la normativa…» era texto quieto, y un texto
    quieto no distingue «está pensando» de «se colgó». La espera es real:
    el reordenador suma ~1,5 s (§M19) y con el Verificador prendido entra
    `gemma2:9b` encima.

    **Tres puntos y no una barra de progreso**: el sistema no sabe cuánto
    falta, y una barra que avanza sola afirma algo que nadie puede
    verificar.
    """
    page = client.get("/").text
    assert "@keyframes" in page, "no hay una sola animación en toda la interfaz"
    assert "function waiting" in page
    assert "prefers-reduced-motion" in page, (
        "una animación que no se puede desactivar es una barrera de accesibilidad"
    )


def test_the_answer_says_what_it_did_step_by_step(client):
    """`#80`: el recorrido se puede leer sin mirar el log del servidor.

    El `trace` dice por qué nodos pasó y es para nosotros; `steps` dice qué
    hizo cada uno y es para el directivo.
    """
    from interfaces.steps import STAGES

    said = client.post("/ask", json={"asked": "matrimonio", "escalafon": "Docente"}).json()
    assert tuple(s["stage"] for s in said["steps"]) == STAGES
    assert all(s["says"] for s in said["steps"]), "ninguna etapa llega muda"


def test_the_step_of_the_policy_agrees_with_the_verdict_it_reports(client):
    """Dos lugares que cuentan la misma decisión no pueden discrepar."""
    said = client.post("/ask", json={"asked": "matrimonio", "escalafon": "Docente"}).json()
    paso = next(s for s in said["steps"] if s["stage"] == "politica")
    assert said["rule"] in paso["detail"]
    assert said["decision"].replace("_", " ") in paso["says"]


def test_with_the_verifier_off_the_step_says_so_instead_of_implying_a_judgment(client):
    """Un paso que no dijera nada deja al lector creyendo que el modelo opinó."""
    said = client.post("/ask", json={"asked": "matrimonio", "escalafon": "Docente"}).json()
    paso = next(s for s in said["steps"] if s["stage"] == "verificador")
    assert "no dio juicio" in paso["says"]
    assert paso["quoted"] is False, "si no hay palabras del modelo, no se marcan como tales"


def test_the_interface_reveals_the_steps_one_at_a_time(client):
    """`#80`: verlo moverse es la mitad de poder depurarlo."""
    page = client.get("/").text
    assert "async function reveal" in page
    assert "const STEP_MS" in page


def test_the_words_of_the_model_are_labelled_as_the_models(client):
    """El sistema no redacta; si muestra texto generado, lo dice.

    Es la propiedad que `draft.py` defiende y que §M38 midió: ponerla en
    pantalla sin etiquetar la rompería de hecho aunque no de diseño.
    """
    page = client.get("/").text
    assert "el modelo dijo:" in page


def test_the_steps_collapse_once_the_ficha_is_on_screen(client):
    """Lo que el directivo vino a leer es la ficha, no el recorrido."""
    page = client.get("/").text
    assert "panel.open = false" in page


# --- la regla que la página aplica a cada celda --------------------------
#
# El único test del JavaScript, y existe porque la regla que decide si una
# celda de la ficha es contenido o basura del escaneo **no se puede leer
# del código**: es una expresión regular por columna. Se corre la función
# de verdad, extraída de la página, con `node`.


def _page() -> str:
    return (Path(__file__).parents[2] / "src/interfaces/index.html").read_text(encoding="utf-8")


def _js_const(name: str) -> str:
    """La declaración de una constante de la página, por nombre.

    Se saca de la página y no se copia acá: una constante duplicada en el
    test deja de fallar cuando la de la página cambia, que es tener dos
    fuentes para un mismo hecho.
    """
    page = _page()
    start = page.index(f"const {name} =")
    return page[start:page.index(";", start) + 1]


def _js(name: str) -> str:
    """El código de una función de la página, por nombre.

    Llaves balanceadas y no una expresión regular: el cuerpo tiene
    llaves adentro —plantillas, objetos— y un `.*?}` corta en la primera.
    """
    page = _page()
    start = page.index(f"function {name}(")
    # El `async` es parte de la función y no del contexto: sin él, node
    # compila el cuerpo como síncrono y el primer `await` es un
    # `SyntaxError`. El extractor sólo había sacado funciones síncronas
    # hasta ahora, así que el hueco salió recién al extraer `leer`.
    if page[max(0, start - 6):start] == "async ":
        start -= 6
    depth, at = 0, page.index("{", start)
    for position in range(at, len(page)):
        depth += (page[position] == "{") - (page[position] == "}")
        if depth == 0:
            return page[start:position + 1]
    raise AssertionError(f"la función {name} no cierra sus llaves")


@pytest.mark.parametrize(
    ("value", "column", "shows"),
    [
        # Las celdas vacías del escaneo del 95: 131 valores así en
        # `licencias.json`, y mostrarlas afirma que la norma dice eso.
        ("---", "notes", False),
        ("=--", "paid", False),
        ("-.-- + . . . .", "level", False),
        # Contenido sin una sola letra: 64 valores, y 62 están en las dos
        # columnas que son un número. El código a informar es lo que la
        # escuela escribe en el formulario.
        ("21405", "code", True),
        ("76", "article", True),
        ("23951 23955", "article", True),
        # Y los dos únicos letreros de basura con dígito están en
        # columnas de prosa, donde la regla sigue pidiendo una letra.
        ("2", "day_kind", False),
        ("2", "if_exceeded", False),
        ("Diez (10) días", "days", True),
    ],
)
def test_the_page_tells_content_from_scanner_leftovers_per_column(value, column, shows):
    node = shutil.which("node")
    if not node:
        pytest.skip("node no está instalado")
    program = "\n".join((
        _js_const("NUMERIC"),
        _js("content"),
        f"process.stdout.write(content({value!r}, {column!r}));",
    ))
    out = subprocess.run([node, "-e", program], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert bool(out.stdout) is shows, f"{value!r} en {column}: salió {out.stdout!r}"


# --- el camino de error, que es el único que nadie mira ------------------
#
# `#85`. Las tres formas que esta app contesta están medidas: el 422 de
# Pydantic traía `detail` como **lista de objetos**, el 500 salía en
# `text/plain` con el cuerpo `Internal Server Error`, y el 409 de
# `/derive` ya era una cadena. Tres formas para que la página elija qué
# hacer con cada una es la decisión que el borde no tiene que delegar.
#
# El 409 no se re-testea acá: `test_an_answer_the_system_could_give_is_refused_with_its_reason`
# ya afirma que su `detail` es una cadena, así que si los manejadores le
# cambiaran la forma, ese test cae. Un segundo test del mismo hecho se
# vuelve verde por el otro el día que uno de los dos se rompa.


@dataclass
class Breaks(Returning):
    """Un recuperador que falla, que es lo que pasa cuando el modelo no está."""

    def search(self, question, top=10, keep=None, also=()):  # noqa: ANN001, ANN201, ARG002
        raise RuntimeError("el índice no se pudo leer")


def breaking() -> TestClient:
    servicio = Service(graph=GRAPH, hybrid=Breaks(records=[passage(6, "g")]), verifier=False)
    return TestClient(create_app(servicio), raise_server_exceptions=False)


def test_a_body_the_contract_rejects_comes_back_as_one_readable_line(client):
    """Medido: `escalafon: "docente"` daba `detail` como lista de objetos

    —`[{type, loc, msg, input, ctx}]`— y la página la interpolaba, así que
    el directivo leía `[object Object]`. El contrato sigue siendo el que
    rechaza; lo que cambia es que el borde lo dice en una línea.
    """
    r = client.post("/ask", json={"asked": "x", "escalafon": "docente"})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, str), detail
    assert "escalafon" in detail and "Docente" in detail


def test_a_failure_inside_the_walk_comes_back_as_json_and_not_as_plain_text():
    """Medido: FastAPI contesta la excepción en `text/plain` con el cuerpo

    `Internal Server Error`, así que `respuesta.json()` **tira** y la
    página terminaba diciendo «no se pudo llegar al servidor» — cuando el
    servidor contestó y lo que hay que mirar es el log.
    """
    r = breaking().post("/ask", json={"asked": "x"})
    assert r.status_code == 500
    assert r.headers["content-type"].startswith("application/json")
    detail = r.json()["detail"]
    assert detail.startswith("RuntimeError:"), detail
    assert "el índice no se pudo leer" in detail


def test_the_server_still_sees_the_exception_so_the_log_keeps_the_traceback():
    """**El manejador no se la come.** Starlette re-lanza después de

    contestar —verificado— así que uvicorn sigue imprimiendo el traceback
    y no hace falta loguear a mano, que duplicaría. Sin esta propiedad el
    directivo vería un mensaje prolijo y nadie podría arreglar la causa.
    """
    servicio = Service(graph=GRAPH, hybrid=Breaks(records=[passage(6, "g")]), verifier=False)
    with pytest.raises(RuntimeError, match="el índice no se pudo leer"):
        TestClient(create_app(servicio)).post("/ask", json={"asked": "x"})


# --- el camino de error de la página, ejecutado ------------------------
#
# `#85` otra vez, del otro lado. Lo que se corre son **las funciones de
# la página**, extraídas por nombre, con `fetch` y el DOM stubbeados: lo
# que se afirma es qué texto recibió `turno`, no cómo se ve. `escapar` se
# stubbea —necesita un `document`— así que lo que haga con los caracteres
# no está bajo prueba acá; lo está en el test de `contenido`.

_STUBS = """
let CASE = null;
const received = [];
const button = { disabled: false };
const asText = (s) => String(s ?? "");
// **Escapa**, no pasa de largo. Era `return asText(s)` —un no-op— así
// que todos los tests de la página renderizaban con el guardia apagado,
// y un `escaped()` vaciado habría salido en verde. No es el escapado del
// navegador —eso lo hace el serializador de `innerHTML`, que node no
// tiene— así que lo que vale acá es el carácter que no debe salir crudo;
// que el real use el mecanismo correcto lo audita `test_every_...`.
function escaped(s) {
  return asText(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
function waiting(t) { return "<p>" + asText(t) + "</p>"; }
function turn(who, name, html, cssClass = "") {
  received.push({ who, name, html, cssClass });
  return {
    remove() {},
    querySelector() { return { remove() {} }; },
    querySelectorAll() { return []; },
  };
}
async function reveal() { return null; }
function render(body) { received.push({ drawn: true, rule: body.rule }); }
"""


def _run(functions: tuple[str, ...], script: str, preamble: str = "") -> list[dict]:
    """Las funciones de la página corridas en node, y lo que `turn` recibió.

    `preambulo` va **al tope** y no adentro del IIFE: lo que se declara
    con `let` dentro del IIFE no lo ve una función declarada afuera, y
    el escenario de la repregunta es precisamente una variable de estado
    que las funciones de la página leen.
    """
    node = shutil.which("node")
    if not node:
        pytest.skip("node no está instalado")
    program = "\n".join((
        _STUBS,
        preamble,
        *(_js(name) for name in functions),
        "(async () => {",
        script,
        'process.stdout.write(JSON.stringify({ received, button }));',
        "})();",
    ))
    out = subprocess.run([node, "-e", program], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


#: Los cuatro escenarios, con los cuerpos **medidos** sobre esta app.
_FAILURES = {
    "500 con json": (
        'globalThis.fetch = async () => ({ ok: false, status: 500,'
        ' text: async () => \'{"detail":"RuntimeError: el índice no se pudo leer"}\' });',
        "El servidor falló", "el índice no se pudo leer",
    ),
    "500 en texto plano": (
        "globalThis.fetch = async () => ({ ok: false, status: 500,"
        " text: async () => 'Internal Server Error' });",
        "El servidor falló", "Internal Server Error",
    ),
    "422 del contrato": (
        'globalThis.fetch = async () => ({ ok: false, status: 422,'
        ' text: async () => \'{"detail":"escalafon: Input should be Docente or General"}\' });',
        "no se pudo procesar", "escalafon",
    ),
    "el fetch tira": (
        "globalThis.fetch = async () => { throw new Error('Failed to fetch'); };",
        "No se pudo llegar al servidor", "Failed to fetch",
    ),
}


@pytest.mark.parametrize("case", list(_FAILURES))
def test_the_page_tells_a_server_error_from_a_server_it_could_not_reach(case):
    """**Tres cosas distintas y la página decía la tercera para las tres.**

    `index.html` parseaba con `respuesta.json()` antes de mirar
    `respuesta.ok`, así que el 500 en `text/plain` —medido: es lo que
    FastAPI contesta sin manejador— hacía tirar el parseo, caía en el
    `catch` y el directivo leía «no se pudo llegar al servidor». El
    servidor había contestado, y el mensaje manda a revisar la red cuando
    hay que revisar el log.

    Los tres estados son los que HTTP puede expresar más el que no puede:
    4xx es de la consulta, 5xx es del servidor, y «no hubo respuesta» no
    tiene status porque no hubo respuesta.
    """
    script, title, detail = _FAILURES[case]
    seen = _run(
        ("read", "problem", "failure", "ask"),
        script + '\nawait ask({ asked: "x" });',
    )
    said = " ".join(t.get("html", "") for t in seen["received"])
    assert title in said, said[:200]
    assert detail in said, said[:200]


@pytest.mark.parametrize("case", list(_FAILURES))
def test_the_delivery_says_the_same_three_things(case):
    """`derivar()` tenía el mismo defecto y uno propio: interpolaba

    `cuerpo.detail` sin serializar, así que la lista del 422 salía como
    `[object Object]`. Desde que la API contesta una sola forma no hay
    nada que serializar, y lo que falta es que distinga las tres fallas
    igual que `preguntar`.
    """
    script, title, detail = _FAILURES[case]
    seen = _run(
        ("read", "problem", "failure", "derive"),
        script + '\nawait derive(button, { asked: "x" });',
    )
    said = " ".join(t.get("html", "") for t in seen["received"])
    assert title in said, said[:200]
    assert detail in said, said[:200]
    assert "[object Object]" not in said


_DELIVERED = (
    "globalThis.fetch = async () => ({ ok: true, status: 200,"
    " text: async () => '{\"delivered\":\"anotado en logs/derivaciones.jsonl\","
    "\"notice\":\"El asistente no pudo resolver…\"}' });"
)


@pytest.mark.parametrize("case", list(_FAILURES))
def test_the_delivery_button_comes_back_when_the_delivery_fails(case):
    """`derivar()` deshabilitaba el botón al entrar y no lo rehabilitaba en

    ninguna de sus dos ramas de error, así que un corte de red dejaba esa
    derivación sin forma de reintentarla: recargar la pierde, porque el
    caso vive en memoria (`index.html`, `CASO`).
    """
    script, _, _ = _FAILURES[case]
    seen = _run(
        ("read", "problem", "failure", "derive"),
        script + '\nawait derive(button, { asked: "x" });',
    )
    assert seen["button"]["disabled"] is False, "no se puede reintentar"


def test_the_delivery_button_stays_down_when_the_delivery_worked():
    """**Y rehabilitar siempre sería peor que no rehabilitar nunca.**

    `ToLedger.deliver` abre el registro en modo `a` y agrega una línea
    (`interfaces/derivation.py:171-175`), y con webhook son dos POST: dos
    clics son dos derivaciones de la misma consulta. Por eso el `finally`
    no deja el botón como estaba sino que lo deja **según el resultado**,
    que es lo que una rama nueva no puede olvidar.
    """
    seen = _run(
        ("read", "problem", "failure", "derive"),
        _DELIVERED + '\nawait derive(button, { asked: "x" });',
    )
    assert seen["button"]["disabled"] is True, "se podría derivar dos veces"
    assert any("Derivado" in t.get("html", "") for t in seen["received"])


def test_a_consult_that_works_draws_the_answer_and_blames_nobody():
    """**El camino feliz también cambió y no lo afirmaba nada.**

    `preguntar()` pasó de `respuesta.json()` a `leer()`, y los
    escenarios de arriba son todos de error: lo encontró una corrida de
    mutación —`contesta({})` y borrar la llamada sobrevivían las dos—.
    Lo que se fija es que el cuerpo llegue a dibujarse y que en el camino
    feliz no se culpe a nadie.
    """
    script = (
        "globalThis.fetch = async () => ({ ok: true, status: 200,"
        " text: async () => '{\"rule\":\"completa\",\"steps\":[]}' });"
    )
    seen = _run(
        ("read", "problem", "failure", "ask"),
        script + '\nawait ask({ asked: "x" });',
    )
    assert any(t.get("rule") == "completa" for t in seen["received"]), seen["received"]
    said = " ".join(t.get("html", "") for t in seen["received"])
    assert "servidor" not in said, said[:160]


# --- qué hace la página con lo que el directivo tipea ------------------
#
# `#83`. El manejador del submit era una arrow anónima, así que **no se
# podía extraer por nombre y no se podía testear**: lo único que lo
# miraba era un grep de la página. Ahora es `submitted()`.

#: El estado de la repregunta y las opciones del dominio. `OPTIONS` se lee
#: de la página —es un dato, no una copia— y `ASKING` se fija acá porque
#: **es** el escenario: qué dato está esperando el sistema.
def _asking(dato: str | None = "escalafon") -> str:
    """El escenario completo: qué dato espera el sistema, y los dobles.

    `folded` sale por `_js_const` y no por `_js` porque es una arrow:
    el extractor busca `function <name>(` y no la encuentra. Esa
    diferencia escondió un bug del renombre —las llamadas quedaron en
    `folded(` y la declaración en `const plegado =`, así que la página
    tiraba `ReferenceError` y ningún test la ejecutaba—.
    """
    return "\n".join((
        f"let ASKING = {'null' if dato is None else repr(dato)};",
        _js_const("folded"),
        _js_const("OPTIONS"),
        "function supply(field, value) { received.push({ given: [field, value] }); }",
        "function send(said) { received.push({ started: said }); }",
    ))


def test_a_domain_value_answers_the_question_however_it_was_typed():
    """Se reconoce contra los valores del dominio y **no se adivina**: que

    un portero sea escalafón General lo sabe el Manual, no una heurística
    de la interfaz. Lo que sí se pliega son tildes y mayúsculas, que es
    cómo tipea una persona.
    """
    for typed in ("Docente", "docente", "DOCENTE", " docente "):
        seen = _run(
            ("understood", "submitted"),
            f"submitted({typed!r});",
            _asking(),
        )
        given = [t["given"] for t in seen["received"] if "given" in t]
        assert given == [["escalafon", "Docente"]], f"{typed!r} → {seen['recibido']}"


def test_with_nothing_pending_what_was_typed_starts_a_case():
    seen = _run(
        ("understood", "submitted"),
        'submitted("una portera se casa");',
        _asking(None),
    )
    assert [t["started"] for t in seen["received"] if "started" in t] == ["una portera se casa"]


def test_anything_else_starts_the_case_it_describes():
    """**`#83`.** Con una repregunta pendiente, cualquier texto que no sea

    uno de los dos valores volvía a la misma burbuja —`send()` quedaba
    detrás de ese `if`— así que las únicas salidas eran clickear o
    recargar, y recargar pierde el caso porque vive en memoria. La
    burbuja ofrecía «O contame otra situación y arrancamos de nuevo» y
    ese camino no existía.

    Ahora existe, y la repregunta se cierra en el mismo movimiento: si no
    se cerrara, el valor del dominio tipeado en el turno siguiente se
    sumaría al caso **nuevo** con el dato que pidió el viejo.
    """
    seen = _run(
        ("understood", "submitted"),
        'submitted("la portera");\nreceived.push({ asking: ASKING });',
        _asking(),
    )
    assert [t["started"] for t in seen["received"] if "started" in t] == ["la portera"]
    assert not [t for t in seen["received"] if "given" in t], "lo tomó como el dato"
    assert [t["asking"] for t in seen["received"] if "asking" in t] == [None]


#: Lo que el navegador trae puesto. La lista es corta a propósito: si
#: crece, es que la página empezó a depender de algo nuevo del entorno y
#: eso conviene verlo.
_FROM_THE_BROWSER = frozenset({
    "String", "Number", "Boolean", "Object", "Array", "JSON", "Math", "Set", "Map",
    "Promise", "Date", "RegExp", "document", "fetch", "setTimeout", "clearTimeout",
    "requestAnimationFrame", "parseInt", "parseFloat", "isNaN", "encodeURIComponent",
    "console", "matchMedia", "getComputedStyle",
})
#: Palabras del lenguaje que se escriben pegadas al paréntesis.
_KEYWORDS = frozenset({"switch", "catch", "typeof", "function", "return", "await", "new", "if",
                       "for", "while", "else", "do", "void", "delete", "in", "of"})


def test_every_function_the_page_calls_is_declared_in_the_page():
    """**Lo que rompió el renombre a inglés y ninguna red vio.**

    `plegado` y `texto` son arrows —`const plegado = (s) => …`— así que
    el patrón `name(` renombró las **llamadas** y dejó la declaración:
    quedó `folded(...)` apuntando a algo declarado `const plegado`, o sea
    `ReferenceError` en la primera consulta. `node --check` no lo ve
    —es error de ejecución, no de sintaxis— y la suite tampoco, porque
    los dobles de este arnés declaran su propio `asText`.

    Esto es la mitad que faltaba: **lo que se llama tiene que estar
    declarado**. Se mira sin espacio antes del paréntesis, que es cómo se
    escribe una llamada y no cómo se escribe «Diez (10) días».
    """
    js = re.search(r"<script>(.*)</script>", _page(), re.S).group(1)
    # Sin los comentarios: la prosa de esta página nombra funciones con
    # sus paréntesis —«`text()` no puede tirar y `json()` sí»— y son
    # exactamente lo que no hay que auditar.
    code = re.sub(r"//.*", "", js)
    called = {m.group(1) for m in re.finditer(r"(?<![.\w$])([A-Za-z_$][\w$]*)\(", code)}
    declared = {
        m.group(1)
        for m in re.finditer(r"\b(?:function|const|let)\s+([A-Za-z_$][\w$]*)", js)
    }
    missing = sorted(called - declared - _FROM_THE_BROWSER - _KEYWORDS)
    assert not missing, f"la página llama a algo que no declara: {missing}"


def test_the_datum_fills_the_case_it_was_asked_about():
    """El dato se suma al caso que lo pidió, no al global.

    `supply()` leía `CASE`, que es uno solo y cada consulta lo pisa. Con
    el parámetro, quien dibuja el botón decide **cuál** caso completa, y
    el valor por omisión deja igual el camino en que el directivo tipea
    la respuesta: ahí el caso vigente es el correcto.
    """
    seen = _run(
        ("supply",),
        'supply("escalafon", "Docente", { asked: "la vieja" });'
        "\nreceived.push({ asking: ASKING });",
        # `CASE` ya viene declarada en los dobles: acá se le pone el
        # escenario, no se la vuelve a declarar.
        'CASE = { asked: "la nueva" };\nlet ASKING = "escalafon";'
        "\nfunction ask(c) { received.push({ resolved: c }); }",
    )
    resolved = [t["resolved"] for t in seen["received"] if "resolved" in t]
    assert resolved == [{"asked": "la vieja", "escalafon": "Docente"}], resolved
    # `.get()` devuelve `None` también cuando la clave no está, así que
    # un `any(... is None)` pasaba con la repregunta abierta: lo cazó la
    # mutación que le saca el `ASKING = null`.
    assert [t["asking"] for t in seen["received"] if "asking" in t] == [None], (
        "la repregunta quedó abierta"
    )
    assert any(t.get("who") == "yo" and "Docente" in t.get("html", "")
               for t in seen["received"]), "el turno del directivo no quedó en la charla"


def test_an_old_button_answers_the_case_it_was_drawn_for():
    """**El mismo defecto que `#84` arregló en Derivar, en los botones de

    la repregunta.** Leían `CASE` al hacer clic, no al dibujarse: un
    botón de un turno anterior completaba la consulta **posterior** con
    un dato que el directivo eligió para otra, y en silencio.

    Hoy no muerde porque con una repregunta pendiente no se puede
    arrancar otro caso —es el bucle de `#83`—, y el commit que arregla
    ese bucle lo vuelve alcanzable. Por eso la captura va primero.
    """
    seen = _run(
        ("supply", "wire"),
        "wire(box, CASE);"
        '\nCASE = { asked: "la nueva" };'
        "\nbuttons[0].handlers[0]();",
        'CASE = { asked: "la vieja" };\nlet ASKING = "escalafon";'
        "\nfunction ask(c) { received.push({ resolved: c }); }"
        # `dataset.campo` y `dataset.valor` **son de la página**: salen de
        # los atributos `data-campo`/`data-valor` del HTML, así que el
        # doble los escribe como ella los nombra y no como los nombra el
        # test.
        "\nconst buttons = [{ dataset: { campo: 'escalafon', valor: 'Docente' }, handlers: [],"
        "  addEventListener(ev, h) { this.handlers.push(h); } }];"
        "\nconst box = { querySelectorAll: () => buttons };",
    )
    resolved = [t["resolved"] for t in seen["received"] if "resolved" in t]
    assert resolved == [{"asked": "la vieja", "escalafon": "Docente"}], resolved
    # **Y que `render` le pase el caso.** Esto es un grep y lo digo: la
    # línea vive dentro de `render`, que dibuja la ficha entera y
    # necesitaría un DOM falso para ejecutarse. La mutación mostró que sin
    # esta aserción `wire(caja, undefined)` pasa la suite: el caso se
    # vacía —`{...undefined}` es `{}` en JS— y la consulta sale sin
    # `asked`.
    assert "wire(caja, CASE)" in _page(), "render dejó de pasarle el caso al cableado"


def test_a_new_case_carries_only_what_was_typed():
    """**La guarda que `#81` pedía, y que resultó ya estar cumplida.**

    El ticket `#83` pide limpiar `CASE` junto con `ASKING` «porque si
    queda el escalafón de la conversación anterior la siguiente contesta
    sobre la persona equivocada y lo hace en silencio». No hacía falta:
    `send()` arma `{ asked: dicho }` y `ask()` reemplaza el objeto
    entero. Pero eso lo verifiqué **leyendo**, y la mutación mostró que
    `ask({ ...CASE, asked: dicho })` pasaba la suite: la afirmación no
    tenía quién la sostenga.
    """
    seen = _run(
        ("send",),
        'send("una portera se casa");',
        'CASE = { asked: "la vieja", escalafon: "Docente" };'
        "\nfunction ask(c) { received.push({ resolved: c }); }"
        "\nconst document = { body: { classList: { remove() {} } }, querySelector: () => null };",
    )
    resolved = [t["resolved"] for t in seen["received"] if "resolved" in t]
    assert resolved == [{"asked": "una portera se casa"}], resolved


# ----- la tool que el recorrido llama ---------------------------------


#: Una licencia con su formulario puesto **en el grafo** y no en el texto
#: de la fila, que es la diferencia que la tool existe para cubrir.
CON_FORM = Graph(
    {
        **NODES,
        "form:003": {"kind": "form", "number": "003"},
    },
    (
        Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),
        Edge("supported_by", "sheet:M:63:0", "form:003", "l.json"),
    ),
)


def _con_ficha(graph, supports):
    """Un estado con una ficha que se apoya en esas hojas."""
    from types import SimpleNamespace

    ficha = SimpleNamespace(supports=tuple(supports))
    return SimpleNamespace(answer=SimpleNamespace(ficha=ficha))


def test_the_form_is_resolved_against_the_graph_and_not_read_from_the_row():
    """`[!]` **Es la única tool que el recorrido llama.**

    `tools/licences.py` y `tools/deadlines.py` estaban escritas y
    testeadas y ningún agente las invocaba: 1 de sus 15 funciones
    públicas tenía un llamador fuera de `tools/`, y era el armador del
    set de evaluación. El ítem 2 de la consigna pide herramientas que el
    agente **llame**.

    Y resolver contra el grafo no es lo mismo que leer la columna: el
    número lo borró el OCR del 95 en siete hojas de las 86, y la arista
    `supported_by` lo tiene igual.
    """
    from interfaces.api import _form_of

    assert _form_of(CON_FORM, _con_ficha(CON_FORM, ["sheet:M:63:0"])) == "003"


def test_a_ficha_on_more_than_one_sheet_names_no_form():
    """Con la ficha apoyada en varias hojas no hay **una** licencia cuyo
    formulario nombrar, que es el mismo criterio que `_licence_of` usa
    para el título: decir el de la primera sería elegir en silencio."""
    from interfaces.api import _form_of

    estado = _con_ficha(CON_FORM, ["sheet:M:63:0", "sheet:M:64:0"])
    assert _form_of(CON_FORM, estado) == ""


def test_a_licence_naming_two_forms_leaves_the_edge_silent():
    """La tool levanta cuando una licencia nombra dos formularios —elegir
    uno sería elegir el trámite— y el borde no inventa: el directivo ve
    lo de antes, sin un número que la tool se negó a dar."""
    from interfaces.api import _form_of

    dos = Graph(
        {**CON_FORM.nodes, "form:007": {"kind": "form", "number": "007"}},
        (*CON_FORM.edges, Edge("supported_by", "sheet:M:63:0", "form:007", "l.json")),
    )
    assert _form_of(dos, _con_ficha(dos, ["sheet:M:63:0"])) == ""


def test_a_licence_with_no_numbered_form_is_an_answer_and_not_a_gap():
    """19 de las 86 hojas no piden formulario numerado sino un
    certificado o una declaración jurada. Vacío ahí es la respuesta."""
    from interfaces.api import _form_of

    assert _form_of(GRAPH, _con_ficha(GRAPH, ["sheet:M:63:0"])) == ""


def test_without_a_ficha_there_is_no_form_to_resolve():
    from types import SimpleNamespace

    from interfaces.api import _form_of

    assert _form_of(CON_FORM, SimpleNamespace(answer=None)) == ""


def test_no_class_the_body_carries_styles_its_whole_subtree_as_empty(client):
    r"""`[!]` **Una clase que hacía dos trabajos puso la página en itálica.**

    `vacio` nombraba dos cosas: el **estado de arranque** —centra el chat,
    saca el borde del pie— y un párrafo o una celda que **no dice nada**,
    que es lo que gris e itálica comunican. Como el estado iba en el
    `<body>`, mientras el chat estaba vacío heredaban la itálica el
    título, los cuatro ejemplos, el placeholder y el pie: la pantalla que
    todo el mundo ve primero.

    Lo que esto fija no es el nombre sino la propiedad: **ninguna clase
    que el `<body>` lleve puede traer estilo de contenido**. Hoy el
    estado se llama `inicio` y el contenido `p.vacio`/`td.vacio`, pero lo
    que rompe el día que alguien las vuelva a juntar es esto y no el
    nombre que elijan.
    """
    import re

    page = client.get("/").text
    css = page[page.index("<style>") : page.index("</style>")]
    # Sin comentarios: `[^{}]+` se los come dentro del selector y entonces
    # el `fullmatch` de abajo no reconoce la clase. Lo encontró mutar la
    # página y ver que este test sobrevivía.
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    clases = set(re.search(r'<body class="([^"]*)"', page).group(1).split())
    assert clases, "el body dejó de declarar su estado: este test dejó de mirar"

    sueltas = set()
    for selector, cuerpo in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if "font-style" not in cuerpo and "color:var(--muted)" not in cuerpo:
            continue
        for uno in selector.split(","):
            if (hallado := re.fullmatch(r"\s*\.([a-z-]+)\s*", uno)):
                sueltas.add(hallado.group(1))
    assert not (clases & sueltas), (
        f"el <body> lleva {sorted(clases & sueltas)}, que también estila contenido: "
        "toda la página hereda lo que esa clase diga"
    )


# ----- el escalafón se nombra sólo cuando decide -----------------------


#: Las dos fixturas de abajo llevan **norma**, y eso no es decorado: sin
#: `ruled_by` la política corta por `sin_norma` y la oración nunca llega
#: a nombrar una licencia. Con eso, un test sobre la cláusula del
#: escalafón pasaría sin haber mirado una respuesta — lo cazó escribirlo
#: mal la primera vez.
NORMA = {"kind": "norm", "held": True, "citation": "Ley 1878", "rank": 3, "year": None}
CON_NORMA = Graph(
    {**NODES, "sheet:M:63:0": {**NODES["sheet:M:63:0"], "ruled_by": "norm:ley:1878:-"},
     "norm:ley:1878:-": NORMA},
    GRAPH.edges,
)

#: La misma licencia en las dos mitades y **con días distintos**, que es
#: lo que `ambiguous_titles` exige: existe en los dos escalafones y algo
#: difiere. Con una sola hoja —como el `GRAPH` de arriba— no es ambigua.
DOS_MITADES = Graph(
    {
        "provision:ANEXO_II:6:g": {"kind": "provision"},
        "provision:EPCAPP:78:a": {"kind": "provision"},
        "norm:ley:1878:-": NORMA,
        "sheet:M:63:0": {
            "kind": "sheet", "title": "LICENCIA POR ADOPCION", "escalafon": "Docente",
            "days": "Cuarenta y cinco (45) días", "paid": "Con sueldo", "code": "21405",
            "ruled_by": "norm:ley:1878:-",
        },
        "sheet:M:64:0": {
            "kind": "sheet", "title": "LICENCIA POR ADOPCION", "escalafon": "General",
            "days": "Sesenta (60) dias", "paid": "Con sueldo", "code": "21406",
            "ruled_by": "norm:ley:1878:-",
        },
    },
    (
        Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),
        Edge("grounded_in", "sheet:M:64:0", "provision:EPCAPP:78:a", "l.json"),
    ),
)


def _dice(graph, escalafon=None):
    """La oración que el borde arma para esa consulta, contra ese grafo."""
    hybrid = Returning(records=[passage(6, "g")])
    cliente = TestClient(create_app(Service(graph=graph, hybrid=hybrid, verifier=False)))
    cuerpo = {"asked": "x"} | ({"escalafon": escalafon} if escalafon else {})
    return (cliente.post("/ask", json=cuerpo).json().get("says") or {}).get("says", "")


def test_the_sentence_does_not_name_the_escalafon_when_it_changes_nothing():
    """`[!]` **La oración afirmaba de qué mitad salió un valor que las dos
    comparten, y a veces nombraba la que no era.**

    Medido contra el sistema corriendo, sobre cinco consultas que dicen
    «docente» o «maestra»: **tres** contestaban *«para el escalafón
    general»*. No es §M69 —ahí las mitades difieren y la ficha sale de la
    equivocada—: acá la licencia dice lo mismo en las dos, que es por lo
    que `ambiguous_titles` con razón no pregunta el dato. Si no cambia la
    respuesta, no es parte de la respuesta.
    """
    dicho = _dice(CON_NORMA)
    assert "licencia por matrimonio del agente" in dicho.lower(), (
        f"la política no emitió, así que esto no miró una respuesta: {dicho}"
    )
    assert "escalafón" not in dicho


def test_the_sentence_names_the_escalafon_when_it_decides():
    """Y cuando decide se dice: `LICENCIA POR ADOPCION` son 45 días para
    el docente y 60 para el general, así que de qué mitad sale la
    respuesta **es** la respuesta. Un solo criterio —`ambiguous_titles`—
    lo lee la repregunta y lo lee la redacción."""
    assert "para el escalafón docente" in _dice(DOS_MITADES, escalafon="Docente")


# ----- el registro de lo que pasó, que antes sólo existía al derivar ----


#: El `Art. 6° g)` del Régimen, que funda **dos títulos** en un inciso.
#: `AMBIGUA` no sirve acá: sus dos hojas comparten título, así que
#: `flow.siblings` las junta en una y no hay nada que desambiguar.
HERMANAS = Graph(
    {
        "provision:ANEXO_II:6:g": {"kind": "provision"},
        "sheet:M:63:0": {
            "kind": "sheet", "title": "LICENCIA POR MATRIMONIO DEL AGENTE",
            "escalafon": "Docente", "days": "Diez (10) días",
        },
        "sheet:M:64:0": {
            "kind": "sheet", "title": "LICENCIA POR MATRIMONIO DE HIJOS",
            "escalafon": "Docente", "days": "Dos (2) días",
        },
    },
    (
        Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),
        Edge("grounded_in", "sheet:M:64:0", "provision:ANEXO_II:6:g", "l.json"),
    ),
)


@pytest.fixture
def anotado(monkeypatch, tmp_path):
    """Apunta el registro a un archivo de este test y lo devuelve."""
    from common.log import NAME

    archivo = tmp_path / "recorrido.log"
    monkeypatch.setenv("LOG_FILE", str(archivo))
    logging.getLogger(NAME).handlers.clear()
    yield archivo
    logging.getLogger(NAME).handlers.clear()


def test_a_query_that_is_answered_leaves_a_record(client, anotado):
    """**Antes sólo quedaba rastro de las que se derivaban.**

    `interfaces.derivation` escribe un aviso cuando la política deriva, y
    eso es otra cosa: algo que alguien tiene que atender. De las consultas
    que el sistema contesta no quedaba nada, así que «¿por qué el martes
    contestó esto?» no se podía contestar. La Clase 1 lo pide por su
    nombre: registrar «eventos relevantes, errores y ejecución del
    pipeline», en archivos y con niveles.
    """
    client.post("/ask", json={"asked": "matrimonio", "escalafon": "Docente"})
    escrito = anotado.read_text(encoding="utf-8")
    assert "normativo(top=5)" in escrito
    assert "politica(" in escrito
    assert "INFO" in escrito


def test_the_record_names_the_query_without_writing_it(client, anotado, monkeypatch):
    """`[!]` **La otra mitad de la Clase 2**, en la lámina de Protección de

    registros: «evitar almacenar información sensible innecesaria en
    prompts, logs y trazas». El `Art. 4°` del Régimen son licencias por
    enfermedad y maternidad, así que el texto de una consulta es un dato
    de salud de una persona identificable. Se nombra con `reference`, que
    es el mecanismo que §F ya dejó resuelto para el aviso de derivación.

    `MULTIQUERY=0` porque la consulta es larga y nueva a propósito —para
    que haya algo que filtrar— y la reescritura está prendida por
    omisión: sin esto el test le pide un término al modelo y lo escribe
    en la caché versionada, o sea deja de ser un test unitario.
    """
    from interfaces.derivation import reference

    monkeypatch.setenv("MULTIQUERY", "0")
    consulta = "una docente con un tratamiento prolongado pide licencia"
    client.post("/ask", json={"asked": consulta, "escalafon": "Docente"})
    escrito = anotado.read_text(encoding="utf-8")
    assert "tratamiento prolongado" not in escrito
    assert "docente con" not in escrito
    assert reference(consulta) in escrito


def test_the_record_keeps_the_escalafon_because_it_is_not_a_person(client, anotado):
    """Es una categoría de puesto, igual que en el aviso de derivación, y

    es lo que permite leer después si el sistema se porta distinto con una
    mitad del Manual que con la otra.
    """
    client.post("/ask", json={"asked": "matrimonio", "escalafon": "Docente"})
    assert "escalafon=Docente" in anotado.read_text(encoding="utf-8")


def test_a_security_control_that_fires_is_logged_louder(anotado, monkeypatch):
    """La Clase 2 pide registrar «resultados de los controles de seguridad»,

    y un marcador del protocolo en la entrada no es una consulta más: es
    la inyección indirecta, porque los títulos de las hojas vienen del OCR
    del corpus. Sube a `WARNING` para poder filtrarlo sin leer el archivo
    entero.
    """
    import graphs.flow as flow
    from agents.verifier import SMUGGLED

    monkeypatch.setattr(flow, "chooses", lambda q, titles: (None, SMUGGLED))  # noqa: ARG005
    hybrid = Returning(records=[passage(6, "g")])
    servido = TestClient(create_app(Service(graph=HERMANAS, hybrid=hybrid, verifier=True)))
    servido.post("/ask", json={"asked": "matrimonio", "escalafon": "Docente"})
    escrito = anotado.read_text(encoding="utf-8")
    assert "WARNING" in escrito
    assert SMUGGLED in escrito


def test_an_ordinary_walk_is_not_logged_as_something_to_look_at(client, anotado):
    """Si todo subiera a `WARNING` el nivel no separaría nada, que es el

    mismo defecto que tener un solo nivel.
    """
    client.post("/ask", json={"asked": "matrimonio", "escalafon": "Docente"})
    assert "WARNING" not in anotado.read_text(encoding="utf-8")
