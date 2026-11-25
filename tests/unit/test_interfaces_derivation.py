"""Tests de lo que sale del sistema.

El modo de falla no es que el aviso salga mal: es que **no salga y nadie
se entere**. Un directivo cuya consulta se derivó y nunca llegó queda
esperando una respuesta que no existe, y eso no se ve en ninguna métrica
del barrido.

Por eso lo que más se fija acá es: que registre aunque el destino falle,
que no derive lo que el sistema sí pudo contestar, y que el sello lleve
la fecha vieja y no la nueva.
"""

import json
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from interfaces.derivation import (
    Derivation,
    Seal,
    ToLedger,
    ToWebhook,
    derivation,
    seal_of,
)
from kg.ficha import Case
from policies.gate import Evidence, Outcome, Verdict

CUANDO = datetime(2026, 11, 24, 15, 30, tzinfo=UTC)
SELLO = Seal(harvested="2026-11-14", documents=104)


def abstains(rule: str = "sin_hoja") -> Verdict:
    return Verdict(Outcome.REFER, rule, "ninguna hoja documenta esto", Evidence())


def aviso(**kwargs) -> Derivation:
    return derivation(
        Case(asked="se casa un portero", escalafon="General"),
        kwargs.pop("verdict", abstains()),
        kwargs.pop("cited", ("provision:ANEXO_II:7:g",)),
        SELLO,
        now=CUANDO,
        **kwargs,
    )


# ----- el sello de vigencia -------------------------------------------


def test_the_seal_carries_the_oldest_harvest_and_not_the_newest():
    """El sello dice **desde cuándo** puede estar desactualizado lo que se
    leyó. La fecha más nueva prometería una frescura que el documento más
    viejo no tiene."""
    records = [
        {"source": {"harvested_on": "2026-11-15", "document": "a.pdf"}},
        {"source": {"harvested_on": "2026-11-14", "document": "b.pdf"}},
    ]
    assert seal_of(records).harvested == "2026-11-14"


def test_the_seal_counts_documents_and_not_passages():
    """1.667 pasajes salen de 104 documentos: prometer 1.667 fuentes sería
    prometer dieciséis veces lo que hay."""
    records = [
        {"source": {"harvested_on": "2026-11-14", "document": "a.pdf"}},
        {"source": {"harvested_on": "2026-11-14", "document": "a.pdf"}},
        {"source": {"harvested_on": "2026-11-14", "document": "b.pdf"}},
    ]
    assert seal_of(records).documents == 2


def test_a_corpus_with_no_harvest_date_refuses_to_be_sealed():
    """Un sello con una fecha inventada es peor que no tener sello: dice
    que el corpus es de un día que nadie verificó."""
    with pytest.raises(ValueError, match="cuándo se cosechó"):
        seal_of([{"source": {"document": "a.pdf"}}])


def test_the_seal_reads_as_the_sentence_section_f_asks_for():
    assert str(SELLO) == "corpus cosechado de neuquen.edu.ar al 2026-11-14, 104 documentos"


# ----- qué se deriva y qué no -----------------------------------------


def test_what_the_system_could_answer_is_not_derived():
    """Derivar una respuesta que el sistema sí dio sería mandarle a
    Dirección de Personal trabajo que no tiene que hacer."""
    emite = Verdict(Outcome.EMIT, "completa", "cada campo lleva su artículo", Evidence())
    with pytest.raises(ValueError, match="no hay nada que derivar"):
        aviso(verdict=emite)


def test_a_request_for_a_datum_is_derived_too():
    """`pedir_dato` también es una consulta sin contestar: el directivo que
    no vuelve a responder la pregunta queda igual de esperando."""
    pide = Verdict(Outcome.ASK, "falta_dato_determinante", "falta el escalafón", Evidence())
    assert aviso(verdict=pide).rule == "falta_dato_determinante"


def test_the_notice_carries_what_personnel_needs_to_act():
    """Sin la consulta y el motivo, quien lo recibe tiene que adivinar qué
    pasó; sin la normativa consultada, tiene que empezar de cero."""
    texto = aviso(entry="provision:ANEXO_II:7:g").as_text()
    for debe_estar in (
        "se casa un portero", "General", "ninguna hoja documenta esto",
        "sin_hoja", "provision:ANEXO_II:7:g", "2026-11-14", "2026-11-24",
    ):
        assert debe_estar in texto, debe_estar


def test_a_case_with_no_escalafon_says_so_instead_of_leaving_it_blank():
    """Un campo vacío se lee como un error de formato; «no declarado» se
    lee como lo que es, y es justamente el dato que faltaba."""
    sin = derivation(Case(asked="x"), abstains(), (), SELLO, now=CUANDO)
    assert "Escalafón: no declarado" in sin.as_text()


# ----- que salga, y que quede anotado aunque no salga -----------------


def test_the_ledger_appends_and_does_not_overwrite(tmp_path):
    """Es historia: una derivación que pisa a la anterior borra la prueba
    de que el sistema dejó a alguien esperando."""
    ledger = ToLedger(tmp_path / "logs" / "d.jsonl")
    ledger.deliver(aviso())
    ledger.deliver(aviso())
    assert len(ledger.path.read_text(encoding="utf-8").strip().splitlines()) == 2


def test_what_the_ledger_writes_can_be_read_back(tmp_path):
    ledger = ToLedger(tmp_path / "d.jsonl")
    ledger.deliver(aviso(entry="provision:ANEXO_II:7:g"))
    leido = json.loads(ledger.path.read_text(encoding="utf-8"))
    assert leido["rule"] == "sin_hoja"
    assert leido["seal"].startswith("corpus cosechado")


class Buzon(BaseHTTPRequestHandler):
    recibido: list[dict] = []

    def do_POST(self):  # noqa: N802
        largo = int(self.headers["Content-Length"])
        Buzon.recibido.append(json.loads(self.rfile.read(largo)))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):  # noqa: ANN002
        pass


@pytest.fixture
def buzon():
    """Un destino de verdad, local. El webhook se prueba cruzando el borde
    y no doblando `urlopen`: lo que puede fallar es el HTTP."""
    Buzon.recibido = []
    server = HTTPServer(("127.0.0.1", 0), Buzon)
    hilo = threading.Thread(target=server.serve_forever, daemon=True)
    hilo.start()
    yield f"http://127.0.0.1:{server.server_port}/aviso"
    server.shutdown()
    hilo.join(timeout=5)


def test_the_webhook_crosses_the_border(buzon, tmp_path):
    """Es el ítem: un formulario precargado no califica, esto sí."""
    salida = ToWebhook(buzon, ledger=ToLedger(tmp_path / "d.jsonl")).deliver(aviso())
    assert "entregado" in salida
    assert len(Buzon.recibido) == 1
    assert "se casa un portero" in Buzon.recibido[0]["text"]
    assert Buzon.recibido[0]["rule"] == "sin_hoja"


def test_a_destination_that_is_not_there_still_leaves_the_notice_written(tmp_path):
    """El fallo que importa: si el destino está caído y el aviso se pierde,
    nadie sabe que el directivo quedó esperando."""
    ledger = ToLedger(tmp_path / "d.jsonl")
    salida = ToWebhook("http://127.0.0.1:1/nada", ledger=ledger, timeout=1).deliver(aviso())
    assert "no se pudo entregar" in salida
    assert ledger.path.exists() and ledger.path.read_text(encoding="utf-8").strip()


def test_the_webhook_writes_the_ledger_before_it_tries_to_send(buzon, tmp_path):
    """El orden importa: anotar después de mandar pierde el aviso si el
    proceso muere en el medio."""
    ledger = ToLedger(tmp_path / "d.jsonl")
    ToWebhook(buzon, ledger=ledger).deliver(aviso())
    assert len(ledger.path.read_text(encoding="utf-8").strip().splitlines()) == 1
