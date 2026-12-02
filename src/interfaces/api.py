"""La API del asistente: una consulta entra, una ficha fundada sale.

Ítem 1 de la consigna, que pide *«API funcional, FastAPI (preferido por
escalabilidad) o Streamlit»*. Lo que hace es delgado a propósito: el
recorrido ya existe y está medido en `graphs.flow.run`, así que acá no se
decide nada — se traduce HTTP a `Case` y `State` a JSON.

**Las entradas y las salidas se validan con los modelos del dominio y no
con esquemas paralelos** (`#45`). El cuerpo de `POST /askar` **es**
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

import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from agents.verifier import BROKE, SMUGGLED
from answer import NO_SHEET_REACHED, SUBSTITUTED
from common.log import logger
from graphs.flow import State, run
from interfaces.derivation import Outbox, Seal, ToLedger, derivation, reference, seal_of
from interfaces.steps import Step, cited, steps_of
from interfaces.wording import Wording, wording
from kg.build import ambiguous_titles, differs_between
from kg.ficha import BLANK, DISAGREE, UNDOCUMENTED, Case, Ficha
from kg.graph import Graph
from kg.query import closure
from policies.gate import Outcome
from rag.retrievers.hybrid import Hybrid, once
from tools.licences import requirements_for

#: La interfaz, al lado del código que la sirve. Un archivo y no una
#: plantilla: `#46` pide *«HTML servido por FastAPI con los tokens de marca
#: como variables CSS. Sin SPA»*, y una plantilla con motor sería una
#: dependencia más para una página que no varía.
#:
#: **Sin nada de red**: ni CDN, ni fuente remota, ni framework. La
#: presentación son quince minutos y un aula sin wifi deja una página en
#: blanco; hay un test que lo fija.
PAGE = Path(__file__).with_name("index.html")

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
IN_SPANISH = {
    BLANK: "las hojas del Manual la dejan en blanco",
    UNDOCUMENTED: "ninguna hoja del Manual documenta esta licencia",
    DISAGREE: "{n} hojas del Manual no coinciden, y cuál rige no está resuelto",
}

#: El patrón para reconocer el motivo parametrizado sin parsear inglés.
_DISAGREE = re.compile(re.escape(DISAGREE).replace(r"\{n\}", r"(\d+)"))

#: Los reparos de `resolve`, en castellano y **sin nombres de nodo**.
#:
#: `SUBSTITUTED` lleva `provision:ANEXO_II:6:h` adentro, y mostrarle eso a
#: un directivo es el bug que `#103` describe: un identificador interno no
#: es una cita. Lo que el reparo tiene que comunicar no es *cuál* nodo,
#: es **que la respuesta puede no ser de la licencia que preguntó** — y
#: eso se dice sin un solo id.
_WARNINGS = {
    NO_SHEET_REACHED: (
        "Encontré la norma pero **ninguna hoja del Manual documenta su trámite**, "
        "así que esto es lo que dice la ley y nada del procedimiento."
    ),
    SUBSTITUTED: (
        "**Esta ficha puede no ser de la licencia que preguntaste.** Ninguna hoja del "
        "Manual se funda en lo que tu consulta encontró, así que respondí desde una "
        "licencia vecina. Conviene verificar el artículo antes de firmar."
    ),
}
#: `SUBSTITUTED` se formatea con dos nodos, así que no se puede buscar por
#: igualdad. Se lo reconoce por su forma, igual que a `DISAGREE`.
_SUBSTITUTED = re.compile(
    re.escape(SUBSTITUTED).replace(r"\{found\}", r".+").replace(r"\{entry\}", r".+")
)


def warning_in_spanish(note: str) -> str:
    """Un reparo en castellano, y **el inglés tal cual si no lo conoce**.

    Devolver el original y no una cadena vacía: un reparo que el borde no
    supo traducir sigue siendo un reparo, y tragárselo sería volver a
    `#87` por otra puerta.
    """
    if directo := _WARNINGS.get(note):
        return directo
    if _SUBSTITUTED.fullmatch(note):
        return _WARNINGS[SUBSTITUTED]
    return note


def in_spanish(reason: str) -> str:
    """El motivo en castellano, y **sin inventar uno** si no lo conoce.

    Un motivo sin traducción vuelve tal cual en vez de desaparecer o
    convertirse en una frase genérica: es la regla 10 del método —lo que
    no se puede resolver se devuelve y se informa— y hace que el fallo se
    vea en pantalla en vez de esconderse detrás de «no se pudo
    determinar», que es indistinguible de una respuesta.
    """
    if directa := IN_SPANISH.get(reason):
        return directa
    if hallado := _DISAGREE.fullmatch(reason):
        return IN_SPANISH[DISAGREE].format(n=hallado.group(1))
    return reason


def verifier_on() -> bool:
    """Si el Verificador consulta el modelo, leído del entorno.

    **Una función y no dos lecturas de `os.environ`.** El arnés de casos
    a mano tenía `ask=False` escrito a mano, y el día que §M39 prendió el
    Verificador pasó a medir una configuración que el producto no tiene —
    el mismo defecto que `#82` le encontró al barrido. Con esto no se
    pueden desincronizar: `VERIFIER=0` apaga las dos cosas o ninguna.

    `!= "0"` y no `== "1"`: prendido por omisión, y apagarlo pide
    escribirlo. Una variable mal tipeada no puede apagar en silencio un
    chequeo que parte a la mitad las fichas equivocadas.
    """
    return os.environ.get("VERIFIER") != "0"


class Reply(BaseModel):
    """Lo que el directivo recibe, y de dónde sale cada parte.

    `cita` y `entrada` no son salida de depuración: son la respuesta a
    «¿de dónde sacaste eso?», que es la pregunta que el proyecto existe
    para poder contestar, y son el ítem 3 de la consigna —*«relevancia
    del contenido y trazabilidad de fuentes»*—.
    """

    model_config = {"frozen": True}

    decision: Outcome = Field(description="si el sistema emite, pregunta o deriva")
    rule: str = Field(description="qué regla de la política decidió")
    reason: str = Field(description="por qué, redactado para el directivo")
    ficha: Ficha | None = Field(default=None, description="la ficha, aunque se abstenga")
    entry: str | None = Field(default=None, description="el nodo por el que entró")
    considered: tuple[str, ...] = Field(default=(), description="los nodos que miró")
    reasons: dict[str, str] = Field(
        default_factory=dict,
        description="columna → por qué no se pudo decir nada, en castellano",
    )
    asks_for: tuple[str, ...] = Field(
        default=(),
        description="qué datos faltan, cuando la decisión es pedirlos",
    )
    seal: str = Field(
        default="",
        description="de cuándo es el corpus que contestó esto",
    )
    changes: dict[str, dict[str, str]] = Field(
        default_factory=dict,
        description="qué cambia según el dato que falta, para poder justificar la pregunta",
    )
    #: Por qué nodos pasó y en qué terminó cada uno. **Es el mismo
    #: registro que escribe `_audit` y que lee el paso de desambiguación
    #: del panel**, renderizado: `graphs.flow.Transition` guarda el nodo y
    #: el desenlace por separado y `__str__` los junta en la forma que
    #: este campo ya publicaba.
    trace: tuple[str, ...] = Field(default=(), description="los nodos del grafo que corrió")
    #: **Qué hizo el sistema, paso a paso** (`#80`). El `trace` dice por
    #: qué nodos pasó y es para nosotros; esto dice qué hizo cada uno y es
    #: para el directivo: el piso de parecido, cuántos pasajes recuperó y
    #: de qué capas, cuántos estaban en el grafo, por dónde entró —con la
    #: cita y no con el id—, cuál de las hojas hermanas se eligió y por
    #: qué no cuando no se pudo, cuántas columnas llenó, qué dijo el
    #: verificador y con qué regla decidió la política.
    #:
    #: Se deriva del estado, así que no puede contar otra cosa que lo que
    #: pasó. Y el detalle del paso del verificador lleva `quoted`, porque
    #: son **palabras del modelo**: es el único lugar donde texto generado
    #: llega al directivo, y el borde lo etiqueta en vez de hacerlo pasar
    #: por prosa del sistema.
    steps: tuple[Step, ...] = Field(default=(), description="qué hizo, paso a paso")
    #: Cada nodo del soporte de la ficha, con la cita que el grafo le
    #: tiene (`#103`). `Supported.support` guarda **nombres de nodo** y
    #: tiene que seguir guardándolos —*«a citation can be written from a
    #: node; a node cannot be written from a citation»*, `kg/ficha.py:117-123`,
    #: y es lo que el Verificador chequea contra el grafo—. Así que la
    #: cita viaja **al lado** y se resuelve en el borde, igual que los
    #: motivos y los reparos.
    cited: dict[str, str] = Field(
        default_factory=dict, description="nodo del soporte → cómo se cita"
    )
    #: Cómo se llama la licencia que se contestó, para poder nombrarla en
    #: una frase. Vacío cuando la ficha se apoya en más de una hoja: ahí
    #: no hay **una** licencia que nombrar, y decir la primera sería
    #: elegir en silencio lo que `flow.disambiguate` no pudo resolver.
    licence: str = Field(default="", description="el título de la hoja que contestó")
    #: **La respuesta en sus cuatro ranuras**, armada en un solo lugar
    #: para las cinco formas en que el sistema puede contestar. Ver
    #: `interfaces.wording`: qué, de dónde, bajo qué supuesto, y qué
    #: hacer. La interfaz la dibuja y no la decide.
    says: Wording | None = Field(default=None, description="la respuesta, en cuatro ranuras")
    #: **Los reparos, que son lo contrario de depuración.** `resolve`
    #: detecta cuándo la ficha no es de la provisión que la pregunta
    #: matcheó y lo escribe; hasta `#87` eso no salía de la API y el
    #: directivo recibía esa ficha con la misma pinta y la misma
    #: confianza que una fundada en lo que preguntó.
    #:
    #: §M17 midió que es la señal más filosa que hay y sin constante que
    #: calibrar: contestar desde la provisión encontrada acierta **25 de
    #: 26**; desde una sustituta, **5 de 7**. Y el propio código nombra
    #: este caso como el fallo más peligroso del proyecto — *«substituting
    #: silently is how "un profesor convocado a un torneo" came back with
    #: the form for scientific research, complete and wrong»*.
    notes: tuple[str, ...] = Field(
        default=(), description="por qué esta respuesta puede no ser la que se preguntó"
    )
    #: Los artículos que **condicionan** la entrada y no están en el
    #: soporte de la ficha. El Verificador los computa sobre el grafo y no
    #: cuesta un modelo. Es el `Art. 7° h)` que convierte «la licencia
    #: existe» en «existe solo para justas internacionales».
    #:
    #: `[!]` **Acá decía que su único lector era `draft()`, y era falso
    #: cuando se escribió.** Este mismo módulo lo lee para agregar el
    #: reparo de vigencia y lo emite en la respuesta. Lo descubrió borrar
    #: `draft()`: el comentario quedó nombrando una función que ya no
    #: existe, y al ir a corregirlo apareció que tampoco era cierto antes.
    missing_conditions: tuple[str, ...] = Field(
        default=(), description="artículos que condicionan y no están en el soporte"
    )


class Health(BaseModel):
    """Si el sistema puede contestar, y con qué.

    Existe porque las dos mitades fallan distinto: sin grafo no hay
    clausura y sin corpus no hay recuperación, y un 500 en la primera
    consulta no distingue una de la otra.
    """

    model_config = {"frozen": True}

    nodes: int = Field(description="nodos del grafo normativo")
    passages: int = Field(description="pasajes recuperables del corpus")
    verifier: bool = Field(description="si el juicio del modelo está prendido")


class Derived(BaseModel):
    """Lo que el directivo recibe después de confirmar la derivación."""

    model_config = {"frozen": True}

    delivered: str = Field(description="qué pasó con el envío, en una línea")
    notice: str = Field(description="el aviso tal como salió, para que vea qué mandó")


@dataclass(frozen=True)
class Service:
    """El grafo y el índice, ya construidos, más la configuración.

    Un objeto y no tres variables de módulo: una app de test y la app real
    conviven en el mismo proceso cuando corren los tests, y un estado
    global las hace pisarse.
    """

    graph: Graph
    hybrid: Hybrid
    #: Si el Verificador consulta el modelo. **Prendido por omisión desde
    #: §M39**, y el cambio lo decidió una medición.
    #:
    #: Estuvo apagado porque §M28 midió que el chequeo **de completitud**
    #: caza 0 de 8 — cierto, y de otro chequeo. El que sí importa es si la
    #: ficha contesta lo que se preguntó, y sobre los 100 casos, entregado
    #: al directivo:
    #:
    #:     apagado   entrega 37 · acierta 29 · EQUIVOCADA 8 · precisión 78%
    #:     prendido  entrega 32 · acierta 28 · EQUIVOCADA 4 · precisión 88%
    #:
    #: **Parte a la mitad las fichas equivocadas y cuesta una respuesta
    #: correcta.** Es el mejor canje medido en el proyecto: el reordenador
    #: (§M37) costaba 6 equivocadas por 0 correctas.
    #:
    #: `[v]` **Y prenderlo es seguro sin `ollama`.** `judges` devuelve
    #: `None` cuando el modelo no está, la regla exige `is False`, y el
    #: sistema degrada exactamente a la conducta anterior. El recorrido lo
    #: anota como `verificador(sin juicio)` en el `trace`, así que la
    #: degradación se ve y no se supone.
    #:
    #: Se apaga con `VERIFIER=0`, que es lo que hacen las mediciones que
    #: quieren el pipeline sin modelo.
    verifier: bool = True
    #: Por dónde sale una derivación. Por omisión **al registro y a ningún
    #: lado**: cruzar el borde pide configurar un destino, y un destino
    #: por omisión sería mandar sin que nadie lo haya pedido.
    outbox: Outbox | None = None


def _licence_of(graph: Graph, state) -> str:  # noqa: ANN001 — graphs.flow.State
    """El título de la hoja que la ficha contestó, si es una sola."""
    ficha = state.answer.ficha if state.answer else None
    if not ficha:
        return ""
    titulos = {
        graph.nodes[node]["title"]
        for node in ficha.supports
        if node.startswith("sheet:") and graph.nodes.get(node, {}).get("title")
    }
    return titulos.pop() if len(titulos) == 1 else ""


def _form_of(graph: Graph, state) -> str:  # noqa: ANN001 — graphs.flow.State
    """El formulario de la licencia, **resuelto por la tool contra el grafo**.

    `[!]` **Es la única tool que el recorrido llama, y antes no llamaba
    ninguna.** `tools/licences.py` y `tools/deadlines.py` estaban
    escritas y testeadas y **ningún agente las invocaba**: 1 de sus 15
    funciones públicas tenía un llamador fuera de `tools/`, y era el
    armador del set de evaluación. El ítem 2 de la consigna pide
    herramientas que el agente llame, no herramientas que existan.

    Resuelve contra la arista `supported_by` que `kg.build` ya verificó,
    y **mirando todas las filas de la licencia**: la columna del texto la
    deja el OCR del 95 y eso borró el número en siete hojas de las 86.
    Levanta si una licencia nombra dos formularios distintos —elegir uno
    sería elegir el trámite— y eso no puede pasar hoy, medido 0 de 8.

    Vacío cuando no hay **una** hoja: con la ficha apoyada en varias no
    hay una licencia cuyo formulario nombrar, que es el mismo criterio
    que `_licence_of` usa para el título.
    """
    ficha = state.answer.ficha if state.answer else None
    if not ficha:
        return ""
    hojas = {n for n in ficha.supports if n.startswith("sheet:")}
    if len(hojas) != 1:
        return ""
    try:
        return requirements_for(graph, hojas.pop()).form or ""
    except ValueError:
        # Dos formularios para una licencia: la tool se niega a elegir y
        # el borde no inventa uno. Lo que el directivo ve es lo de antes.
        return ""


def _wording_of(graph: Graph, state) -> Wording:  # noqa: ANN001 — graphs.flow.State
    """Las ranuras, con las citas del grafo y los reparos traducidos."""
    answer, verdict = state.answer, state.verdict
    ficha = answer.ficha if answer else None
    dias = ficha.fields["days"].support if ficha and "days" in ficha.fields else ()
    reparos = tuple(warning_in_spanish(n) for n in (answer.notes if answer else ()))
    if state.checked and state.checked.missing_conditions:
        reparos = (*reparos, "Esta licencia tiene condiciones que no pude verificar: "
                             "el Manual la concede y hay artículos que la condicionan "
                             "que no entraron en lo que leí.")
    return wording(
        ficha,
        verdict.outcome,
        verdict.because,
        licence=_licence_of(graph, state),
        cites=tuple(cited(graph, n) for n in dias if n.startswith("provision:")),
        caveats=reparos,
        caveat=verdict.caveat,
        gaps=verdict.evidence.decisive_gaps,
        form=_form_of(graph, state),
        # **Decide el mismo criterio que decide si vale preguntarlo.**
        # `ambiguous_titles` son las licencias que existen en los dos
        # escalafones **y en las que algo difiere**; fuera de ésas el dato
        # no cambia la respuesta —por eso la política no lo pide— y
        # entonces tampoco es parte de la respuesta. Un solo lugar define
        # «el escalafón decide acá», y lo lee tanto la repregunta como la
        # redacción.
        escalafon_decide=bool(
            (titulo := _licence_of(graph, state)) and titulo in ambiguous_titles(graph)
        ),
    )


def _one_line(error: dict) -> str:
    """Un error de validación de Pydantic, dicho en una línea.

    `loc` viene como `("body", "escalafon")` y el `body` no le dice nada a
    nadie: lo que importa es el campo y qué se esperaba.
    """
    where = ".".join(str(part) for part in error.get("loc", ()) if part != "body")
    return f"{where}: {error.get('msg')}" if where else str(error.get("msg"))


def _errors_speak_one_shape(app: FastAPI) -> None:
    """Que todo error de esta API tenga la **misma forma**: `detail`, texto.

    `#85`, y es el borde no delegando una decisión. Medido sobre esta app,
    contestaba de tres formas distintas y la página tenía que saberlas:

        422 de Pydantic   application/json   detail = [ {type, loc, msg, …} ]
        500 sin manejar   text/plain         body  = 'Internal Server Error'
        409 de /derive    application/json   detail = "…"   ← la única usable

    La lista hacía que la página mostrara `[object Object]`, y el
    `text/plain` que `respuesta.json()` tirara y el error terminara
    reportado como «no se pudo llegar al servidor» — el peor de los tres,
    porque manda a revisar la red cuando hay que revisar el log.

    La semántica es la de la **RFC 9457** para `detail`: una explicación
    legible por una persona, propia de esta ocurrencia. No su objeto
    completo —`type`, `title`, `instance`— porque el 409 que ya existe usa
    la forma de FastAPI y el único cliente es esta interfaz: adoptar el
    objeto entero cambiaría los dos lados sin que nadie lo pida.

    **No loguea.** Starlette re-lanza la excepción después de que el
    manejador contesta —verificado, y hay un test que lo fija— así que el
    traceback sigue llegando al log del servidor; loguear acá lo
    duplicaría y haría parecer que son dos fallas.
    """

    @app.exception_handler(RequestValidationError)
    async def _rejected(request: Request, exc: RequestValidationError) -> JSONResponse:  # noqa: ARG001
        return JSONResponse(
            status_code=422,
            content={"detail": "; ".join(_one_line(e) for e in exc.errors())},
        )

    @app.exception_handler(Exception)
    async def _failed(request: Request, exc: Exception) -> JSONResponse:  # noqa: ARG001
        # La clase **y** el mensaje: «RuntimeError» solo no dice qué pasó y
        # el mensaje solo no dice de qué tipo de falla se trata. Es la
        # línea chica de la interfaz, no lo que el directivo lee primero.
        return JSONResponse(status_code=500, content={"detail": f"{type(exc).__name__}: {exc}"})


#: Los desenlaces que suben el nivel del registro de `INFO` a `WARNING`.
#: **Son los dos que alguien tiene que ir a mirar**: el control de
#: seguridad que frenó una llamada y el modelo que no contestó. Los demás
#: —el verificador apagado, el que miró y no eligió— son recorridos
#: normales de un sistema que prefiere abstenerse.
#:
#: La lista vive acá y no en `common.log` porque es la capa que conoce el
#: recorrido: que `common` supiera cómo se llaman los desenlaces del
#: verificador lo obligaría a importar hacia arriba.
ALERTS = frozenset({SMUGGLED, BROKE})


def _audit(case: Case, state: State) -> None:
    """Anota el recorrido de una consulta. **Sin la consulta.**

    Es lo que la Clase 2 pide en Monitoreo —*«registrar llamadas a
    herramientas, decisiones de agentes, errores y resultados de los
    controles de seguridad»*— y lo que la Clase 1 pide con niveles y en
    un archivo. Hasta acá el sistema sólo escribía cuando derivaba, así
    que de las consultas que contesta no quedaba nada.

    La consulta se nombra con `reference` y no se escribe, que es el
    mismo mecanismo del aviso de derivación y por la misma razón: el
    `Art. 4°` del Régimen son licencias por enfermedad y maternidad
    (`interfaces/derivation.py:114-140`).

    **No puede tirar.** Una consulta que se resolvió bien no se convierte
    en un 500 porque el disco esté lleno, así que `logging` ya traga sus
    propios errores de escritura y acá no se agrega nada que pueda.
    """
    alerta = next((paso for paso in state.trace if paso.outcome in ALERTS), None)
    logger().log(
        logging.WARNING if alerta else logging.INFO,
        "consulta %s · escalafon=%s · %s",
        reference(case.asked),
        case.escalafon or "no declarado",
        " · ".join(str(paso) for paso in state.trace) or "sin recorrido",
    )


def create_app(service: Service) -> FastAPI:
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

    _errors_speak_one_shape(app)

    # Leída una vez y no por petición: no cambia entre consultas, y un
    # archivo que falta tiene que fallar al arrancar y no en la demo.
    page = PAGE.read_text(encoding="utf-8")

    @app.get("/", response_class=HTMLResponse, summary="La interfaz del directivo")
    def index() -> HTMLResponse:
        return HTMLResponse(page)

    # **Los pasajes que el producto puede alcanzar, no todos los cargados.**
    # Desde `#114` el `keep` del producto deja afuera la segunda copia que
    # la cosecha tiene de tres documentos parseados, y uno de los tres
    # —la copia del Estatuto— es el único registro de su nombre de
    # archivo. Sin este filtro el sello diría «101 documentos» cuando el
    # sistema llega a 100: una cifra que el directivo lee, y que el
    # docstring de `seal_of` promete que sólo puede subestimar.
    #
    # Se calcula una vez y lo leen los dos, el sello y `/health`: el corpus
    # no cambia entre peticiones.
    #
    # `[!]` **Y `/health` informaba el otro número, contra lo que su propio
    # campo promete.** `passages` se describe como «pasajes recuperables
    # del corpus» y devolvía `len(hybrid.records)`, que son los cargados:
    # 1.713 contra los 1.363 que `serves` deja buscar. La diferencia son
    # las 338 segundas copias y los 12 de la capa articulada que el
    # interruptor deja afuera. Dos lugares del mismo archivo contaban el
    # corpus distinto, que es el `derived()` duplicado en chico.
    alcanzables = [r for r in service.hybrid.records if once(r)]

    @app.get("/health", response_model=Health, summary="Si el sistema puede contestar")
    def health() -> Health:
        return Health(
            nodes=len(service.graph.nodes),
            passages=len(alcanzables),
            verifier=service.verifier,
        )

    seal: Seal = seal_of(alcanzables)
    outbox = service.outbox or ToLedger()

    def why_it_asks(state) -> dict[str, dict[str, str]]:  # noqa: ANN001
        """Qué cambia según el escalafón, para la licencia que se encontró.

        Sin esto la interfaz solo puede exigir un campo. Con esto puede
        decir *«la antigüedad cambia: sin requisito para docente, diez
        meses para el general»*, que es la diferencia entre un formulario
        y alguien explicando por qué todavía no puede contestar.

        Se calcula acá y no en `Evidence` a propósito: la política decide
        **si** falta un dato, y con qué palabras se pide es del borde.
        """
        if not state.answer or not state.answer.entry:
            return {}
        # **Del cierre y no de `ficha.supports`.** Los supports salen solo
        # de los campos contestados, y el caso que hay que explicar es
        # justamente aquel donde **ninguna** columna se pudo contestar
        # porque las dos hojas discrepan — ahí supports está vacío y esto
        # devolvía `{}` justo cuando más tenía que decir algo. Es el mismo
        # error que `answer._evidence` tenía, en un segundo lugar.
        ambiguos = ambiguous_titles(service.graph)
        for node in sorted(closure(service.graph, state.answer.entry).of("sheet")):
            titulo = service.graph.nodes.get(node, {}).get("title")
            if titulo in ambiguos:
                return differs_between(service.graph, titulo)
        return {}

    #: `[!]` **Era `/consult`, y era un calco.** «Consult» en inglés es lo
    #: que hace una persona cuando consulta a otra —*to consult someone*—
    #: y como sustantivo de ruta no existe: era «consulta» traducida
    #: palabra por palabra. `/ask` es un verbo que sí se usa así, y además
    #: **coincide con el vocabulario que el código ya eligió**: el campo
    #: del modelo se llama `asked` (`kg/ficha.py:79`). El convenio del
    #: repo pide identificadores en inglés en todas las capas, y una ruta
    #: es un identificador.
    @app.post("/ask", response_model=Reply, summary="Resolver un caso")
    def ask(case: Case) -> Reply:
        state = run(case, service.graph, service.hybrid, ask=service.verifier)
        _audit(case, state)
        # `state.verdict` nunca es `None` después de `run`: `politica` es el
        # último nodo del recorrido y siempre asigna (`graphs/flow.py:112`).
        # La guarda está igual porque un recorrido que cambie de forma
        # devolvería un 500 sin decir qué le faltó.
        if state.verdict is None:
            raise RuntimeError("el recorrido terminó sin veredicto de la política")
        return Reply(
            decision=state.verdict.outcome,
            rule=state.verdict.rule,
            reason=state.verdict.because,
            # Qué dato falta, y no solo que falta alguno: sin esto la
            # interfaz sabe que tiene que preguntar y no sabe qué, así que
            # el `pedir_dato` de la política no se puede atender. Son los
            # `decisive_gaps` que `answer._evidence` ya calcula.
            asks_for=state.verdict.evidence.decisive_gaps,
            # §F dejó de tratarlo como adorno: el corpus base es de 1973 y
            # está superado para los procedimientos de salud, así que una
            # respuesta sin fecha de cosecha es una que no se puede fechar
            # después. Iba solo en la derivación; va en todas.
            seal=str(seal),
            changes=why_it_asks(state) if state.verdict.evidence.decisive_gaps else {},
            ficha=state.answer.ficha if state.answer else None,
            entry=state.answer.entry if state.answer else None,
            considered=state.answer.considered if state.answer else (),
            reasons={
                column: in_spanish(reason)
                for column, reason in (
                    state.answer.ficha.unanswered
                    if state.answer and state.answer.ficha
                    else {}
                ).items()
            },
            trace=tuple(str(paso) for paso in state.trace),
            notes=tuple(warning_in_spanish(n) for n in state.answer.notes)
            if state.answer else (),
            missing_conditions=state.checked.missing_conditions if state.checked else (),
            steps=steps_of(service.graph, state),
            licence=_licence_of(service.graph, state),
            says=_wording_of(service.graph, state),
            cited={
                node: cited(service.graph, node)
                for node in (state.answer.ficha.supports if state.answer and state.answer.ficha
                             else ())
            },
        )

    @app.post(
        "/derive",
        response_model=Derived,
        summary="Derivar una consulta que el sistema no pudo contestar",
    )
    def derive(case: Case) -> Derived:
        """El segundo acto, y **solo si el directivo lo pide**.

        `#47` lo dice y el lab de la cátedra lo escribe igual: *«quien
        aprueba es el directivo, después de ver la respuesta; no va en el
        camino de leer una respuesta»*. Por eso es otro endpoint y no una
        bandera de `/ask`: leer no puede tener un efecto, y un
        `confirmar=true` que por omisión fuera `false` sería un efecto a
        un parámetro de distancia.

        Se resuelve de nuevo en vez de guardar el caso entre las dos
        llamadas. Es seguro porque **la resolución es determinista**, y
        eso está fijado: `tests/unit/test_determinism.py` y
        `make verify-determinism`, que corre un brazo dos veces y exige
        los mismos bytes. Sin esa propiedad habría que guardar estado, y
        el aviso podría no ser el que el directivo vio.
        """
        state = run(case, service.graph, service.hybrid, ask=service.verifier)
        if state.verdict is None:
            raise RuntimeError("el recorrido terminó sin veredicto de la política")
        if state.verdict.emits:
            # 409 y no 400: la petición está bien formada, es el estado del
            # caso el que no admite derivarlo. Y el motivo va en el cuerpo
            # porque «no se puede» sin el porqué manda a adivinar.
            raise HTTPException(
                status_code=409,
                detail=(
                    f"el sistema sí pudo contestar esta consulta (regla "
                    f"«{state.verdict.rule}»), así que no hay nada que derivar"
                ),
            )
        notice = derivation(
            case,
            state.verdict,
            cited=state.answer.considered if state.answer else (),
            seal=seal,
            entry=state.answer.entry if state.answer else None,
        )
        return Derived(delivered=outbox.deliver(notice), notice=notice.as_text())

    return app


def serve() -> FastAPI:
    """La app con el grafo y el corpus de verdad, para `uvicorn`.

    Una función y no un `app = create_app(...)` de módulo: importar este
    archivo no puede costar cargar un grafo y un modelo de embeddings, o
    los tests de cualquier otra cosa lo pagan. `uvicorn` sabe llamar a una
    factory con `--factory`.

    El Verificador viene **prendido** y se apaga con `VERIFIER=0`
    (§M39: parte a la mitad las fichas equivocadas, de 8 a 4 sobre 100
    casos, al precio de una correcta). Sin `ollama` degrada solo, así que
    prenderlo no obliga a tenerlo.
    """
    from answer import retriever
    from interfaces.derivation import ToWebhook
    from kg.graph import load

    # Sin `DERIVE_TO` no se cruza el borde: solo queda anotado. Un destino
    # por omisión sería mandar a algún lado sin que nadie lo haya puesto.
    destino = os.environ.get("DERIVE_TO")
    hybrid = retriever()
    # Los encoders se traen sus pesos en el **primer uso**, no al
    # construirse: medido, la primera consulta de un proceso tardaba
    # 13,5 s y las siguientes 1,8 s. Calentarlos acá mueve esos once
    # segundos al arranque, donde nadie espera, en vez de dejárselos a la
    # primera pregunta que alguien haga — que en una demo es la peor.
    #
    # Se imprime y no se asume: si devuelve 0 el calentamiento no pudo
    # —sin modelos el sistema degrada solo y sirve igual— y entonces la
    # primera consulta va a ser lenta y conviene saberlo antes y no
    # mientras alguien mira.
    tardo = hybrid.warm()
    print(
        f"  encoders calientes en {tardo:.1f} s" if tardo
        else "  /!\\ los encoders no se pudieron calentar: la primera consulta va a ser lenta"
    )
    return create_app(
        Service(
            graph=load(),
            hybrid=hybrid,
            verifier=verifier_on(),
            outbox=ToWebhook(destino) if destino else None,
        )
    )
