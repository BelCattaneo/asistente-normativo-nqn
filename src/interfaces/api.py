"""La API del asistente: una consulta entra, una ficha fundada sale.

Ítem 1 de la consigna, que pide *«API funcional, FastAPI (preferido por
escalabilidad) o Streamlit»*. Lo que hace es delgado a propósito: el
recorrido ya existe y está medido en `graphs.caso.run`, así que acá no se
decide nada — se traduce HTTP a `Case` y `State` a JSON.

**Las entradas y las salidas se validan con los modelos del dominio y no
con esquemas paralelos** (`#45`). El cuerpo de `POST /consultar` **es**
`kg.ficha.Case`, que ya es un modelo Pydantic con el escalafón como
`Literal` de dos valores, así que una petición con `escalafon: "docente"`
en minúscula la rechaza el contrato y no un `if` de este archivo. Dos
esquemas de la misma cosa se separan en silencio.

**El grafo y el índice se construyen una vez**, en el arranque y no por
petición: la mitad cara de `Hybrid` son el índice léxico y los vectores,
y ninguno depende de la consulta (`rag/retrievers/hybrid.py:320-321`).
Por eso `create_app` los recibe en vez de cargarlos: así la app se puede
testear contra un grafo de dos nodos sin bajar un modelo de 1 GB.

**Y la ficha viaja incluso cuando el veredicto es abstenerse.** No es una
licencia: es el contrato que el proyecto ya tiene escrito —*«la ficha se
muestra siempre, incluso cuando el veredicto es abstenerse, con los
campos resueltos y el artículo de cada uno»* (`answer.py:134-141`)—. El
veredicto gobierna si el sistema **actúa**, no si el directivo puede
leer. `ficha: null` significa «no se pudo construir», que es otra cosa.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from graphs.caso import run
from kg.build import Graph
from kg.ficha import BLANK, DISAGREE, UNDOCUMENTED, Case, Ficha
from policies.gate import Outcome
from rag.retrievers.hybrid import Hybrid

#: La interfaz, al lado del código que la sirve. Un archivo y no una
#: plantilla: `#46` pide *«HTML servido por FastAPI con los tokens de marca
#: como variables CSS. Sin SPA»*, y una plantilla con motor sería una
#: dependencia más para una página que no varía.
#:
#: **Sin nada de red**: ni CDN, ni fuente remota, ni framework. La
#: presentación son quince minutos y un aula sin wifi deja una página en
#: blanco; hay un test que lo fija.
PAGE = Path(__file__).with_name("consulta.html")

#: Por qué una columna quedó sin contestar, **dicho en castellano**.
#:
#: Traducir acá y no en `kg.ficha` es lo que deja las dos convenciones en
#: pie: el dominio queda en inglés —identificadores, docstrings, motivos—
#: y lo que el directivo lee queda en español. El borde es el único lugar
#: donde las dos se tocan.
#:
#: Lo encontró **correr la aplicación**, no los tests: la ficha se veía en
#: pantalla con «2 sheets disagree, and which governs is not settled» en
#: la columna «Cantidad de días». Dieciocho tests de la API estaban en
#: verde y ninguno miraba el idioma de ese texto.
SPANISH = {
    BLANK: "las hojas del Manual la dejan en blanco",
    UNDOCUMENTED: "ninguna hoja del Manual documenta esta licencia",
    DISAGREE: "{n} hojas del Manual no coinciden, y cuál rige no está resuelto",
}

#: El patrón para reconocer el motivo parametrizado sin parsear inglés.
_DISAGREE = re.compile(re.escape(DISAGREE).replace(r"\{n\}", r"(\d+)"))


def spanish(reason: str) -> str:
    """El motivo en castellano, y **sin inventar uno** si no lo conoce.

    Un motivo sin traducción vuelve tal cual en vez de desaparecer o
    convertirse en una frase genérica: es la regla 10 del método —lo que
    no se puede resolver se devuelve y se informa— y hace que el fallo se
    vea en pantalla en vez de esconderse detrás de «no se pudo
    determinar», que es indistinguible de una respuesta.
    """
    if directa := SPANISH.get(reason):
        return directa
    if hallado := _DISAGREE.fullmatch(reason):
        return SPANISH[DISAGREE].format(n=hallado.group(1))
    return reason


class Respuesta(BaseModel):
    """Lo que el directivo recibe, y de dónde sale cada parte.

    `cita` y `entrada` no son salida de depuración: son la respuesta a
    «¿de dónde sacaste eso?», que es la pregunta que el proyecto existe
    para poder contestar, y son el ítem 3 de la consigna —*«relevancia
    del contenido y trazabilidad de fuentes»*—.
    """

    model_config = {"frozen": True}

    decision: Outcome = Field(description="si el sistema emite, pregunta o deriva")
    regla: str = Field(description="qué regla de la política decidió")
    motivo: str = Field(description="por qué, redactado para el directivo")
    ficha: Ficha | None = Field(default=None, description="la ficha, aunque se abstenga")
    entrada: str | None = Field(default=None, description="el nodo por el que entró")
    considerados: tuple[str, ...] = Field(default=(), description="los nodos que miró")
    sin_contestar: dict[str, str] = Field(
        default_factory=dict,
        description="columna → por qué no se pudo decir nada, en castellano",
    )
    recorrido: tuple[str, ...] = Field(default=(), description="los nodos del grafo que corrió")


class Salud(BaseModel):
    """Si el sistema puede contestar, y con qué.

    Existe porque las dos mitades fallan distinto: sin grafo no hay
    clausura y sin corpus no hay recuperación, y un 500 en la primera
    consulta no distingue una de la otra.
    """

    model_config = {"frozen": True}

    nodos: int = Field(description="nodos del grafo normativo")
    pasajes: int = Field(description="pasajes recuperables del corpus")
    verificador: bool = Field(description="si el juicio del modelo está prendido")


@dataclass(frozen=True)
class Servicio:
    """El grafo y el índice, ya construidos, más la configuración.

    Un objeto y no tres variables de módulo: una app de test y la app real
    conviven en el mismo proceso cuando corren los tests, y un estado
    global las hace pisarse.
    """

    graph: Graph
    hybrid: Hybrid
    #: Si el Verificador consulta el modelo. **Apagado por omisión**, y es
    #: una decisión y no un atajo: `run(..., ask=False)` corre el recorrido
    #: entero —los dos agentes, las dos aristas, la política— sin tocar
    #: `gemma2:9b` (`agents/verificador.py:107-108`). Prenderlo cuesta 5,4
    #: GB de memoria y §M28 midió que el chequeo computado caza lo que el
    #: modelo no. Se prende por configuración, no por defecto.
    verificador: bool = False


def create_app(service: Servicio) -> FastAPI:
    """La app, con el servicio inyectado.

    Inyectado y no cargado acá: `load()` y `retriever()` leen disco y
    bajan modelos, y una app que no se puede construir sin eso no se
    puede testear.
    """
    app = FastAPI(
        title="Asistente normativo — Neuquén",
        description=__doc__,
        version="0.1.0",
    )

    # Leída una vez y no por petición: no cambia entre consultas, y un
    # archivo que falta tiene que fallar al arrancar y no en la demo.
    page = PAGE.read_text(encoding="utf-8")

    @app.get("/", response_class=HTMLResponse, summary="La interfaz del directivo")
    def interfaz() -> HTMLResponse:
        return HTMLResponse(page)

    @app.get("/salud", response_model=Salud, summary="Si el sistema puede contestar")
    def salud() -> Salud:
        return Salud(
            nodos=len(service.graph.nodes),
            pasajes=len(service.hybrid.records),
            verificador=service.verificador,
        )

    @app.post("/consultar", response_model=Respuesta, summary="Resolver un caso")
    def consultar(case: Case) -> Respuesta:
        state = run(case, service.graph, service.hybrid, ask=service.verificador)
        # `state.verdict` nunca es `None` después de `run`: `politica` es el
        # último nodo del recorrido y siempre asigna (`graphs/caso.py:112`).
        # La guarda está igual porque un recorrido que cambie de forma
        # devolvería un 500 sin decir qué le faltó.
        if state.verdict is None:
            raise RuntimeError("el recorrido terminó sin veredicto de la política")
        return Respuesta(
            decision=state.verdict.outcome,
            regla=state.verdict.rule,
            motivo=state.verdict.because,
            ficha=state.answer.ficha if state.answer else None,
            entrada=state.answer.entry if state.answer else None,
            considerados=state.answer.considered if state.answer else (),
            sin_contestar={
                column: spanish(reason)
                for column, reason in (
                    state.answer.ficha.unanswered
                    if state.answer and state.answer.ficha
                    else {}
                ).items()
            },
            recorrido=tuple(state.trace),
        )

    return app


def serve() -> FastAPI:
    """La app con el grafo y el corpus de verdad, para `uvicorn`.

    Una función y no un `app = create_app(...)` de módulo: importar este
    archivo no puede costar cargar un grafo y un modelo de embeddings, o
    los tests de cualquier otra cosa lo pagan. `uvicorn` sabe llamar a una
    factory con `--factory`.

    El Verificador se prende por entorno —`VERIFICADOR=1`— y no por
    omisión, porque cuesta 5,4 GB de memoria y el recorrido entero corre
    sin él (§M28).
    """
    import os

    from answer import retriever
    from kg.build import load

    return create_app(
        Servicio(
            graph=load(),
            hybrid=retriever(),
            verificador=os.environ.get("VERIFICADOR") == "1",
        )
    )
