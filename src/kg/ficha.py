"""The shape of the answer, and of the case it answers.

This is the contract the whole system turns on, which is why it is
written before the agents that fill it. The architecture's rule — **the
model does not decide, it writes** — only means something if the fields
it writes around are already settled and already supported. A ficha
whose fields carry no support is a ficha the model could have invented.

So the unit here is not the value but the **supported value**: what it
says, which passages hold it up, and under what assumption. That is the
pattern Teoría 7 names *guardar (hecho, soporte, supuestos)*, and it is
what lets the vigencia seal exist at all: when a later resolution is
known to rule a category, the facts resting on the old assumption
become nogoods for that category and can be withdrawn by name.

A field with no support does not enter the ficha. Not because an unsaid
answer is better than a wrong one in general, but because this answer is
read by someone who will act on it, and «no lo sé» is a thing a director
can work with while a confident wrong number is not.
"""

from __future__ import annotations

import re
import unicodedata
from typing import ClassVar

from pydantic import BaseModel, Field, model_validator

from kg.graph import Graph
from kg.query import Closure
from rag.ingestion.record import LICENCE_FIELDS, Escalafon, situaciones
from tools.licences import defers_to_seniority, regime_for, seniority_table

#: Por qué una columna quedó sin contestar. Son tres y van con nombre
#: porque **salen a la pantalla**: la convención del proyecto es código en
#: inglés e interfaz en español, así que el borde las traduce
#: (`interfaces/api.py`) y una guarda allá exige que ninguna quede sin
#: traducir. Antes eran literales sueltos y el directivo leía
#: «2 sheets disagree, and which governs is not settled» en la interfaz.
#: El largo máximo de una consulta. Es el *filtrado de inputs* que el ítem
#: 4 de la consigna pide por nombre, y sin él la API acepta dos millones
#: de caracteres y los manda a tokenizar y a vectorizar.
#:
#: El número sale del dato y no del gusto: la consulta más larga del set
#: son **200 caracteres** y las escritas a mano rondan 66. Dos mil deja
#: diez veces la más larga —un directivo que escribe un párrafo entra sin
#: problema— y corta el abuso.
ASKED_AT_MOST = 2_000

BLANK = "the sheets leave it blank"
UNDOCUMENTED = "no sheet of the Manual documents this"
DISAGREE = "{n} sheets disagree, and which governs is not settled"


#: Los roles que el Manual reparte entre los dos escalafones: una maestra
#: no puede ser del escalafón general ni un portero del docente. Es una
#: regla del Manual, no una heurística: su índice temático existe
#: justamente para que un agente del general no termine en la hoja
#: docente, y `sources.escalafon` ya la aplica del lado del documento.
#:
#: `[!]` **Vivía en `evaluation/real_cases.py` y el producto no la veía.**
#: Estaba ahí para chequear que un caso de prueba no mezclara escalafones
#: —pasó: ocho de cincuenta y uno quedaron etiquetados con los dos— y
#: mientras tanto el sistema le preguntaba «¿es docente o general?» a
#: quien había escrito «una maestra tuvo un bebé». El conocimiento estaba
#: en el repo, del lado que mide y no del que contesta.
ROLES: dict[str, tuple[str, ...]] = {
    "Docente": ("maestra", "maestro", "docente", "preceptor", "preceptora", "profesor"),
    # `maestranza` va declarado y no se deduce: es personal de servicios
    # de una escuela, o sea escalafón **General**, y lleva adentro la
    # palabra `maestra`, que es Docente. Sin nombrarlo, la coincidencia
    # por prefijo lo mandaba al lado contrario.
    "General": (
        "portero", "portera", "auxiliar", "administrativo", "administrativa",
        "maestranza",
    ),
}

#: Cada rol como palabra entera y con su plural. **No por subcadena**, que
#: es como estaba y es lo que rompía.
ROLE_RE = {
    escalafon: re.compile(r"\b(?:" + "|".join(f"{role}s?" for role in roles) + r")\b")
    for escalafon, roles in ROLES.items()
}


def escalafon_of(asked: str) -> str | None:
    """El escalafón que la consulta nombra, o `None` si no nombra ninguno.

    **`None` también cuando nombra los dos**, y eso no es prudencia
    genérica: una consulta que dice «maestra» y «portero» está preguntando
    por dos personas, y elegir una sería adivinar justo donde el Manual
    separa. Medido sobre las 19 preguntas del set que no declaran
    escalafón: **6 nombran un rol y ninguna nombra los dos**.

    `[!]` **Palabra entera con plural opcional, y no subcadena.** Acá
    decía lo contrario —«exigir el límite de palabra los dejaría afuera
    sin ganar nada: ninguno de estos diez es prefijo de otra cosa que
    aparezca en una consulta de licencias»— y era **falso**, escrito sin
    medirlo. Corrido:

        «una señora de maestranza se casa»      → Docente   (es General)
        «el personal de maestranza…»            → Docente   (es General)
        «el profesorado tiene licencia…»        → Docente   (no es un rol)

    `maestra` es prefijo de `maestranza`, que es personal de servicios de
    una escuela y por lo tanto del escalafón **contrario**. El límite de
    palabra lo arregla y el plural opcional conserva lo que la subcadena
    daba gratis: «maestras», «docentes», «porteros».

    `[v]` **Y `auxiliar docente` devolviendo `None` es la regla de los dos
    escalafones trabajando bien**, no un hueco: nombra un rol de cada lado
    y elegir sería adivinar.
    """
    low = asked.lower()
    found = {escalafon for escalafon, pattern in ROLE_RE.items() if pattern.search(low)}
    return found.pop() if len(found) == 1 else None


class Case(BaseModel):
    """The situation a director brings, as far as it is known.

    Not a query string. The same question has different answers under
    the two escalafones — different articles, different procedure — so
    the escalafón is part of the case and not something to infer from
    wording. When it is missing the answer is a question, not a guess.
    """

    #: `extra="forbid"` además de `frozen`, y es una corrección.
    #:
    #: `[!]` **Un campo que el modelo no conoce se descartaba en
    #: silencio.** El endpoint toma un `Case` como cuerpo del pedido
    #: (`interfaces/api.py:466`), así que `{"asked": "...",
    #: "escalafón": "Docente"}` —con tilde, que es como lo escribiría
    #: cualquiera— entraba, perdía el escalafón y el sistema contestaba
    #: **sin** el dato, o lo repreguntaba teniéndolo delante. El cliente
    #: no tenía forma de notarlo: la respuesta llega con 200.
    #:
    #: Con `forbid` el pedido sale 422 nombrando el campo, y `_rejected`
    #: ya lo traduce a una línea legible. Es la regla 10 —reportar y no
    #: descartar en silencio— en la puerta de entrada.
    model_config = {"frozen": True, "extra": "forbid"}

    asked: str = Field(
        min_length=1,
        max_length=ASKED_AT_MOST,
        description="what the director actually wrote",
    )
    escalafon: Escalafon | None = Field(
        default=None, description="which of the two parallel sets of rules applies"
    )
    situacion_de_revista: str | None = Field(
        default=None, description="titular, interino, suplente — the sheets split on it"
    )
    nivel: str | None = Field(default=None, description="inicial, primario, medio, superior")
    antiguedad_meses: int | None = Field(
        default=None, ge=0, description="several licences turn on a seniority threshold"
    )
    dias_pedidos: int | None = Field(default=None, ge=0)

    #: Lo que `missing` pide. **Uno, y es una corrección.**
    #:
    #: La primera versión ordenaba los cinco campos de arriba, y medido,
    #: **cuatro no los lee nada**: `situacion_de_revista`, `nivel`,
    #: `antiguedad_meses` y `dias_pedidos` aparecen solo en su propia
    #: declaración. Preguntarlos le gasta al directivo una vuelta de
    #: conversación por un dato que no cambia la respuesta, y Tlaxcala
    #: mide **53,33% de abandono** cuando el sistema pide aclaraciones.
    #:
    #: `escalafon` se queda porque sí se consume en tres lugares —el
    #: filtro `serves`, el validador de `Ficha`, y `regime_for` de las
    #: tools, que sin él no puede elegir entre 35 días corridos y 25
    #: laborales— y porque §M16 midió que decide la respuesta.
    #:
    #: Los otros cuatro **no se borran**: son la entrevista que la épica
    #: ④ planea y el contrato declarado. Lo que no se hace es pedirlos
    #: antes de que algo los use. `antiguedad_meses` es el primero que va
    #: a entrar, porque los tramos de la licencia ordinaria lo necesitan
    #: — pero solo para **esa** licencia, así que pertenece a una demanda
    #: por licencia y no a una entrevista genérica.
    ASKED_FOR: ClassVar[tuple[str, ...]] = ("escalafon",)

    @property
    def missing(self) -> tuple[str, ...]:
        """What is not known yet **and something reads**, in asking order.

        `escalafon` leads and, today, is the whole list: without it there
        is no single answer to give — the question has two, and picking
        one is the failure the Manual's own index is organised to
        prevent. Ver `ASKED_FOR` para por qué los otros cuatro no están.
        """
        return tuple(name for name in self.ASKED_FOR if getattr(self, name) is None)


class Supported(BaseModel):
    """One field of the ficha: what it says and what holds it up.

    `support` holds node names of the graph, not prose. A citation can
    be written from a node; a node cannot be written from a citation,
    and the verifier has to be able to check the support against the
    graph rather than read it.
    """

    model_config = {"frozen": True}

    value: str = Field(min_length=1)
    support: tuple[str, ...] = Field(min_length=1, description="the nodes this rests on")
    assumption: str | None = Field(
        default=None,
        description="what has to hold for it to be true — normally that the corpus is current",
    )

    @model_validator(mode="after")
    def _support_is_not_blank(self) -> Supported:
        """A support of empty strings is no support, and it would pass `min_length`."""
        if not all(node.strip() for node in self.support):
            raise ValueError("every support has to name a node")
        return self


class Ficha(BaseModel):
    """The answer, field by field, each one held up by something.

    The fields are the Manual's own columns, taken from `LICENCE_FIELDS`
    rather than listed again: the sheet's template is the shape of the
    reply, and two lists of it would drift.

    `unanswered` is as much of the answer as the rest. A ficha that
    silently lacks `paid` reads as a licence that does not pay.
    """

    model_config = {"frozen": True}

    case: Case
    licence: str = Field(min_length=1, description="the node the answer is about")
    answered_for: Escalafon | None = Field(
        default=None,
        description="the escalafón of the sheets the fields came from — the assumption "
        "under which every one of them holds",
    )
    fields: dict[str, Supported] = Field(default_factory=dict)
    unanswered: dict[str, str] = Field(
        default_factory=dict, description="column → why nothing could be said"
    )

    @model_validator(mode="after")
    def _answers_the_escalafon_it_was_asked_about(self) -> Ficha:
        """A ficha may not answer one escalafón for a case about the other.

        It is the failure the Manual's own thematic index exists to
        prevent, and measured over the five licences that both escalafones
        document —six titles, because one of them is printed twice with and
        without its parenthesis— **the days and the seniority differ** —
        `LICENCIA POR ADOPCION` is 45 days for a teacher and 60 for an
        administrative agent, with no seniority against ten months. So an
        answer from the wrong half is not approximately right.

        Nothing in the graph produces this today: no edge crosses the two
        escalafones, so no closure reaches sheets of both, and the two
        halves of a licence that exists in each live in separate
        components. That is exactly why this is here — the ficha is the
        boundary where a retriever handing over the wrong half would
        otherwise be answered with confidence and no mention of the other.
        """
        asked = self.case.escalafon
        if asked and self.answered_for and asked != self.answered_for:
            raise ValueError(
                f"asked about the escalafón {asked} and answered from {self.answered_for} "
                "sheets: the two carry different days and different seniority"
            )
        return self

    @model_validator(mode="after")
    def _fields_are_the_template(self) -> Ficha:
        """Nothing outside the twelve columns, and nothing in both halves.

        A name the template does not have would be silently ignored by
        a consumer reading the columns, and a column both answered and
        unanswered says two things at once.
        """
        known = set(LICENCE_FIELDS)
        if unknown := sorted((set(self.fields) | set(self.unanswered)) - known):
            raise ValueError(f"not columns of the template: {', '.join(unknown)}")
        if both := sorted(set(self.fields) & set(self.unanswered)):
            raise ValueError(f"answered and unanswered at once: {', '.join(both)}")
        return self

    @property
    def complete(self) -> bool:
        """Whether every column the template has was settled one way or the other."""
        return set(self.fields) | set(self.unanswered) == set(LICENCE_FIELDS)

    @property
    def supports(self) -> tuple[str, ...]:
        """Every node the answer rests on, so the verifier can check them."""
        return tuple(sorted({node for field in self.fields.values() for node in field.support}))


def fill(graph: Graph, found: Closure, case: Case) -> Ficha:
    """Build the ficha from a closure, taking each column from its sheet.

    Nothing is inferred and nothing is merged. When the closure reaches
    more than one sheet — the same licence printed for the capital and
    for the interior — and they disagree on a column, the column is left
    unanswered saying so. Choosing between two sheets is a decision
    about which one governs, and that is #60, not something to do
    quietly here.
    """
    # Asked about one sheet, the answer is that sheet. Its siblings are
    # in the closure because they document the same licence for another
    # region or situación de revista, and merging them turns a question
    # that had an answer into three that disagree. The most specific
    # thing asked about wins; a licence is where the merge belongs.
    # `[!]` **Ordenadas, y el orden de la clausura no servía.** `of` las
    # devuelve en el orden en que el recorrido encontró las aristas, así
    # que `graph.edges` entraba a decidir dos cosas: `_settle` rompe el
    # empate de dos grafías por el orden de inserción de `said`, y el
    # soporte de cada columna sale en el orden de estas hojas. Y los dos
    # grafos no traen las aristas igual —`graph.save` las ordena por
    # `(kind, start, end)` y `kg.build` las deja como las armó— así que
    # la misma pregunta podía contestar distinto según de dónde saliera
    # el grafo. Medido sobre el guardado: 100 columnas empatan, y con las
    # aristas invertidas `licence:Licencia_por_corto_tratamiento_de_
    # salud:General` contesta `Hasta 45 días` donde antes `Hasta 45 dias`.
    sheets = (
        [found.entry]
        if found.entry_kind == "sheet"
        else sorted(found.of("sheet"))
    )
    if not sheets:
        return Ficha(
            case=case,
            licence=found.entry,
            unanswered=dict.fromkeys(LICENCE_FIELDS, UNDOCUMENTED),
        )
    sheets = _serving(graph, sheets, case.situacion_de_revista)

    # Si todas las hojas alcanzadas llevan el mismo título, no son varias
    # licencias: es **una, partida en varias filas** del Manual, y sus
    # diferencias son daño de OCR y no un desacuerdo normativo.
    one_licence = len({graph.nodes[sheet].get("title") for sheet in sheets}) == 1

    fields: dict[str, Supported] = {}
    unanswered: dict[str, str] = {}

    for column in LICENCE_FIELDS:
        # Which sheets say what, so a field names the ones that say *it*
        # and not every sheet the closure happened to reach. Support
        # that covers everything cannot be checked against anything.
        said: dict[str, list[str]] = {}
        for sheet in sheets:
            if value := graph.nodes[sheet].get(column):
                said.setdefault(value, []).append(sheet)

        settled = _settle(said, one_licence)
        if not said:
            unanswered[column] = BLANK
        elif settled is None:
            unanswered[column] = DISAGREE.format(n=len(said))
        else:
            value, from_sheets = settled
            # `[!]` **La única columna del Manual que no contesta.** Las 86
            # hojas tabulan un número y las dos de licencia ordinaria dicen
            # «los que correspondan de acuerdo ala antiguedad», que es un
            # puntero a una tabla que el Manual no trae. Ahí la tool la
            # calcula contra la norma, y el soporte pasa a ser la provisión
            # que fija los tramos en vez de la hoja que no los dice.
            #
            # **Es la primera tool que un agente llama**, y no el borde: lo
            # que había hasta ahora era `requirements_for` invocada
            # desde `interfaces/api.py` al componer la respuesta.
            escalafon = _escalafon_of(graph, from_sheets)
            if column == "days" and defers_to_seniority(value) and escalafon:
                regime = regime_for(escalafon)
                fields[column] = Supported(
                    value=seniority_table(escalafon),
                    support=(regime.provision,),
                    assumption=(
                        "sin la fecha de ingreso no hay un número, "
                        "así que se dan los tramos que fija la norma"
                    ),
                )
                continue
            fields[column] = Supported(
                value=value,
                support=tuple(from_sheets) + _grounds_of(graph, from_sheets),
                assumption="the corpus is current for this category",
            )
    return Ficha(
        case=case,
        licence=found.entry,
        answered_for=_escalafon_of(graph, sheets),
        fields=fields,
        unanswered=unanswered,
    )


def _serving(graph: Graph, sheets: list[str], situacion: str | None) -> list[str]:
    """Las hojas que sirven a esa situación de revista, si se sabe cuál.

    **Es la otra mitad de `answer._gaps`**: ese pide el dato cuando las
    hojas en juego no comparten su conjunto de situaciones, y esto lo usa
    cuando llega. Sin las dos, preguntar no cambia nada y filtrar no se
    puede: el Manual tabula una fila por (situación de revista × nivel)
    —`provision:ANEXO_II:4:a` funda cuatro hojas— y `_settle` deja la
    columna sin contestar cuando discrepan (§M55).

    `[!]` **Inclusivo, y lo decidió una medición ajena.** §M16 midió el
    filtro por escalafón y el hallazgo fue que un filtro estricto **saca
    la hoja correcta del pozo** cuando la etiqueta falta: `serves`
    conserva lo que no lleva etiqueta por eso. Acá se conserva la hoja
    que dice `todos` —es la que sirve a cualquiera— y, si el filtro deja
    la lista **vacía**, se devuelven todas: quedarse sin hojas convertiría
    una respuesta parcial en un «ninguna hoja documenta esto», que es
    falso y es la falla cara.

    El dato llega como lo escribe una persona —«Titular», «interino»— y
    las hojas lo llevan normalizado al vocabulario cerrado de
    `record.SITUACIONES`, así que se compara plegado y por prefijo de
    palabra, no por igualdad de cadena.
    """
    if not situacion:
        return sheets
    wanted = situaciones(situacion)
    if not wanted:
        return sheets
    serving = [
        sheet
        for sheet in sheets
        if not (held := graph.nodes[sheet].get("situaciones"))
        or "todos" in held
        or set(held) & set(wanted)
    ]
    return serving or sheets


def _settle(said: dict[str, list[str]], one_licence: bool) -> tuple[str, list[str]] | None:
    """Qué dice la licencia cuando sus filas no dicen lo mismo, o `None`.

    Medido sobre los 99 casos con entrada oráculo: la clausura de la
    provisión correcta alcanza **2 o más hojas en 60 de los 99**, y todas
    del mismo escalafón, así que el filtro no resuelve ninguna. De esas 60
    la mitad lleva **el mismo título**: no son licencias distintas, es una
    partida en varias filas del Manual. Y sus «desacuerdos» son el OCR:

        days = 'Treinta (30) días por año calendario'   ×4 filas
        days = 'Treinta (30) dias por año calendario'   ×2 filas

    Abstenerse ahí no es prudencia, es perder un dato que seis filas
    acuerdan. Es el principio que el proyecto ya aplica dos veces —la
    plantilla de tablas, donde las páginas enteras le prestan las
    fronteras a las dañadas, y la fusión de las dos pasadas de OCR celda
    por celda—: **las filas sanas le ganan a la dañada**.

    Dos reglas, y ninguna inventa:

    1. Si al plegar tildes y puntuación son **el mismo valor**, es una
       sola cosa mal escaneada: gana la grafía que más filas comparten.
    2. Si no, gana la que tenga **mayoría estricta**. Empate, se abstiene.

    Medido contra el valor de la hoja esperada, de 112 campos que esto
    contesta y antes quedaban en blanco, **102 están bien y 10 mal**: 63
    coinciden exacto, 39 coinciden al plegar —el mismo valor con otra
    tilde— y 10 son errores reales. 91% de precisión sobre lo que agrega.

    La alternativa medida y **rechazada** fue preferir el valor más
    completo cuando uno contiene a los otros en palabras, pensada para el
    caso en que la mayoría trunca —`'Certificado Médico'` ganándole a
    `'Solicitud de licencia Form. N° 003 Certificado Médico'`, que pierde
    el formulario que hay que adjuntar—. Contesta más (mediana 10 contra
    7) y **triplica los errores**, 26 contra 10. Perder un formulario
    queda entre los 10 errores que esta regla deja pasar: es el precio de
    no triplicarlos.

    Solo corre cuando `one_licence`: entre hojas de títulos distintos la
    ambigüedad es real y la tiene que resolver la pregunta, no un conteo.

    `[!]` **La regla 1 puede empatar, y ahí no elige: toma la primera que
    `said` itere, o sea la primera hoja que la trajo.** Es correcto porque
    entre dos grafías que pliegan igual **ninguna es la buena** —
    `Contínuos` y `Continuos` son la misma palabra escaneada dos veces y
    la acentuada es la errada— así que no hay nada que acertar. Lo que sí
    importa es que no cambie entre corridas, y eso **lo da `fill`, que
    ordena las hojas**: desempatar también acá sería un segundo lugar
    donde decidir lo mismo, y medido sobre el grafo guardado —100
    columnas empatan— el mutante que lo deshace no pone rojo ningún test,
    porque con las hojas ordenadas es código muerto. La guarda es
    `test_ficha.test_the_spelling_a_tie_picks_does_not_depend_on_the_edges`,
    que entra por `fill` y no por acá.
    """
    if len(said) == 1:
        return next(iter(said.items()))
    if not one_licence or not said:
        return None

    if len({folded(value) for value in said}) == 1:
        spelling = max(said, key=lambda value: len(said[value]))
        return spelling, said[spelling]

    rows = {value: len(sheets) for value, sheets in said.items()}
    most = max(rows.values())
    winning = [value for value, count in rows.items() if count == most]
    if len(winning) > 1:
        return None
    return winning[0], said[winning[0]]


def folded(text: str) -> frozenset[str]:
    """Las palabras del valor sin tildes ni puntuación, para compararlo.

    El mismo plegado que usa el tokenizador del recuperador, y por la
    misma razón: `días` y `dias` son la misma palabra escaneada dos veces.
    """
    stripped = unicodedata.normalize("NFD", (text or "").lower())
    return frozenset(
        re.findall(r"\w+", "".join(c for c in stripped if unicodedata.category(c) != "Mn"))
    )


def _escalafon_of(graph: Graph, sheets: list[str]) -> str | None:
    """Which escalafón the answer is for, read off the sheets it used.

    `None` when the sheets do not agree — which the graph cannot produce
    today and which must not be resolved by picking one: the four
    licences both escalafones document disagree on the days in all four,
    so choosing would be inventing an answer for half the staff.
    """
    found = {graph.nodes[sheet].get("escalafon") for sheet in sheets}
    found.discard(None)
    return found.pop() if len(found) == 1 else None


def _grounds_of(graph: Graph, sheets: list[str]) -> tuple[str, ...]:
    """The provisions those sheets name as their own ground, plus what conditions them.

    Not every provision the closure reached — the condition on a
    *neighbouring* licence is in the closure and holds up nothing here.
    **One** hop over `conditions`, which in this corpus is not a neighbour
    at all but the other half of the same licence.

    The Régimen splits a licence across two articles of the same inciso:
    `ANEXO_II:6:g` sets the days («Matrimonio: — Del agente: diez (10)
    días laborables») and `ANEXO_II:7:g` the pay («serán concedidas con
    goce de haberes»). The Manual's sheet cites the second. So a `days`
    column read «Diez (10) días» and cited an article where no ten
    appears, and a director following the citation did not find the
    number.

    Measured before widening it: of the 34 day-counts with a digit and a
    declared ground, **13 cited no article containing it**; one hop over
    `conditions` brings that to 10. And the hop stays inside the licence —
    of the 8 provisions it adds across all 86 sheets, **8 are the same
    inciso as what the sheet declared and 0 are a different one**, so the
    worry about neighbours does not materialise here. The guard below
    keeps it that way if the corpus changes.
    """
    declared = {edge.end for edge in graph.edges
                if edge.kind == "grounded_in" and edge.start in sheets}
    conditioning = {
        other
        for edge in graph.edges if edge.kind == "conditions"
        for near, other in ((edge.start, edge.end), (edge.end, edge.start))
        if near in declared and _same_inciso(near, other)
    }
    return tuple(sorted(declared | conditioning))


def _same_inciso(one: str, other: str) -> bool:
    """Whether two provision ids are the same inciso of the same norm.

    This is the line between the two halves of one licence and the
    neighbouring licence next to it, and both exist as `conditions` edges:

      `ANEXO_II:6:g` -> `ANEXO_II:7:g`   same inciso, the days and the pay
      `ANEXO_II:4:b` -> `ANEXO_II:4:e`   same article, two licences

    Only the first is support. Measured over the 86 sheets, the hop adds
    8 provisions and all 8 are the first kind — but the corpus can change
    and the second kind would cite a licence the ficha is not about.
    """
    here, there = one.split(":"), other.split(":")
    if len(here) < 4 or len(there) < 4:
        return False
    return here[1] == there[1] and here[3] == there[3] and here[2] != there[2]
