"""One verdict for a ficha, in one place.

This lived twice. `sweep` scored three outcomes and `M17` five, and the
two disagreed on both halves of the question:

* **What counts as a hit.** Both matched the expected title by *prefix*,
  which looks harmless and is not: of the 99 cases, six expect a title
  that is a proper prefix of another sheet's, and in all six the other
  sheet belongs to **the other escalafón**. `LICENCIA POR MATRIMONIO DEL
  AGENTE` is the General sheet and `LICENCIA POR MATRIMONIO DEL AGENTE
  (Con goce de haberes)` is the Docente one, so a prefix match forgives
  exactly the error `Ficha.answered_for` exists to prevent. All 99
  expected titles are **exact** graph titles, so the tolerance bought
  nothing and cost that.

* **What counts as an abstention.** `sweep` collapsed «the retriever
  found no graph entry» and «the entry reaches no sheet» into one `sin
  ficha`. They are different failures: the first is retrieval, the second
  is a licence the Manual does not document. Counting them together hides
  which half to work on.

An empty expected title is **not scorable**, and saying so is the point:
`"".startswith` is true of every title, so the first version of §M17's
scoring passed 3 of 4 hand-written cases by accepting any sheet at all.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from agents.verifier import Checked
from answer import Answer
from kg.graph import Graph
from policies.gate import Outcome, Verdict
from rag.ingestion.record import LICENCE_FIELDS

#: Right licence, wrong escalafón — its own verdict and not a plain miss.
#: A ficha of the Docente sheet for a General case is the dangerous
#: failure: every field is supported, the citation resolves, and the
#: answer does not hold for the person asking.
OTHER_ESCALAFON = "FICHA DE OTRO ESCALAFON"

HIT = "acierta"
WRONG = "FICHA EQUIVOCADA"
NO_SHEET = "sin hoja — contesta desde la ley"
NO_ENTRY = "sin entrada en el grafo"
UNSCORABLE = "SIN ETIQUETA — no puntuable"

#: Every verdict, in the order a report should read them.
VERDICTS = (HIT, WRONG, OTHER_ESCALAFON, NO_SHEET, UNSCORABLE, NO_ENTRY)


def folded(text: str) -> str:
    """El texto comparable: sin tildes, sin puntuación y en minúsculas.

    Existe para `conflicts`: el escaneo del 95 dejó «días» y «dias» en dos
    filas de la misma licencia, y compararlas crudas da un conflicto que
    la norma no tiene. Mismo criterio que `rubric.folded`, que normaliza
    para buscar un número — allá se repite porque `rubric` no importa de
    acá y atarlos sería una dependencia al revés.
    """
    bare = unicodedata.normalize("NFD", (text or "").lower())
    kept = "".join(c for c in bare if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", kept).split())


def sheets_of(graph: Graph, supports: Sequence[str]) -> dict[str, str | None]:
    """The sheets a ficha cites, as title -> escalafón.

    Only nodes the graph actually holds and only those of kind `sheet`:
    `supports` carries provisions and forms too.
    """
    found: dict[str, str | None] = {}
    for node in supports:
        attrs = graph.nodes.get(node)
        if attrs and attrs.get("kind") == "sheet" and attrs.get("title"):
            found[attrs["title"]] = attrs.get("escalafon")
    return found


def escalafon_of(graph: Graph, title: str) -> str | None:
    """Which escalafón a sheet title belongs to, or `None` if they differ."""
    seen = {
        attrs.get("escalafon")
        for attrs in graph.nodes.values()
        if attrs.get("kind") == "sheet" and attrs.get("title") == title
    }
    return seen.pop() if len(seen) == 1 else None


def verdict(graph: Graph, answer: Answer, expected: str | None) -> str:
    """Which of `VERDICTS` this answer earns for a case expecting `expected`.

    Exact title match. A ficha that cites the same licence of the other
    escalafón gets `OTHER_ESCALAFON`, because grouping it with
    `FICHA EQUIVOCADA` loses the one distinction the escalafón filter and
    `Ficha.answered_for` were built around.
    """
    if answer.ficha is None:
        return NO_ENTRY
    cited = sheets_of(graph, answer.ficha.supports)
    if not cited:
        return NO_SHEET
    if not expected:
        # Nothing to compare against is not a pass, and this is the guard
        # for it: `"".startswith` is true of everything.
        return UNSCORABLE
    if expected in cited:
        return HIT
    wanted = escalafon_of(graph, expected)
    if wanted and any(
        title != expected
        and escalafon != wanted
        and _same_licence(title, expected)
        for title, escalafon in cited.items()
    ):
        return OTHER_ESCALAFON
    return WRONG


def _same_licence(title: str, expected: str) -> bool:
    """Whether two sheet titles name the same licence for two escalafones.

    The Manual writes the Docente sheet as the General one plus a
    parenthesis — `... (Con goce de haberes)`. That shared stem is what
    made prefix matching look right; here it is used to *name* the
    failure rather than forgive it.
    """
    return title.startswith(expected) or expected.startswith(title)


# ----- la ficha misma, columna por columna ------------------------------
#
# `verdict` contesta una sola pregunta: ¿la ficha cita la hoja correcta?
# Así una ficha con el título bien y **doce columnas en blanco** puntúa
# `acierta` igual que una completa, y medido sobre los 99 casos eso no es
# una hipótesis: la mediana es de 5 de 12 columnas, y la distribución es
# binaria — 24 fichas vacías contra 23 completas. El entregable del
# proyecto son las 12 columnas, y hasta acá no tenían número.
#
# El patrón oro no hay que escribirlo: **la hoja del Manual es la ficha de
# referencia**. Sus propias columnas son la respuesta correcta, y medido,
# 80 de los 99 casos tienen las 12 con dato.


@dataclass(frozen=True)
class Columns:
    """Cómo se compara una ficha con la hoja que debería haber producido.

    `exact` es duro a propósito: el valor tiene que ser el de la hoja,
    carácter por carácter salvo espacios. Un parecido no sirve para un
    directivo que transcribe días a una resolución.

    `[!]` **Y `resolved` es la otra pregunta, que no es un `exact` más
    blando: es la que la lámina 44 hace.** Context Recall pregunta *«si
    el soporte necesario está completo en el contexto final»*, o sea si
    la columna **quedó resuelta**, y contestarla con `exact` la vuelve
    una medición de fidelidad con otro nombre — castiga la grafía del
    escáner del 95. Y lo que decide cuál de las dos grafías contesta la
    ficha es `_settle`, o sea que el sistema elegía una entre dos que
    acuerdan y la medición después se la cobraba.

    `[m]` **Medido corriendo el arnés entero** —`flow.run` con el
    Verificador, que es la población que `rubric` puntúa— sobre los 100
    casos derivados: de las 63 fichas que aciertan, **22 columnas de 727
    pasan de no resueltas a resueltas**, y Context Recall va de **71,1% a
    74,1%**. Tres puntos.

    `[!]` **Y la primera versión de este párrafo decía diez, porque medía
    otra población.** Entrando por `closure(provision_esperada)` en vez de
    por la recuperación real dan 43 de 56, que es un número de otra cosa:
    ahí se puntúan las doce columnas de cada caso con la entrada regalada,
    y el arnés sólo puntúa las de las fichas que **el recuperador** acertó.
    Mezclar los dos caminos es cómo se afirma una mejora de diez puntos
    que la corrida no muestra. Lo encontró una revisión.

    Las dos se informan y ninguna reemplaza a la otra: `exact` es lo que
    un directivo puede transcribir sin leer la hoja, `resolved` es lo que
    la rúbrica llama recall de contexto. Pliega con `folded`, que es el
    mismo criterio que `conflicts` usa unas líneas más abajo y por la
    misma razón.
    """

    expected: int
    answered: int
    exact: int
    #: Las que coinciden al plegar tildes y puntuación: el denominador de
    #: Context Recall, no una versión indulgente de `exact`.
    resolved: int
    differs: int
    missing: int
    spurious: int

    @property
    def fidelity(self) -> float:
        """De lo que contestó, cuánto coincide con la hoja."""
        return self.exact / self.answered if self.answered else 0.0

    @property
    def coverage(self) -> float:
        """De lo que la hoja tiene, cuánto resolvió.

        De `resolved` y no de `exact`, porque la palabra que nombra esta
        razón es la de la rúbrica y la rúbrica pregunta por lo resuelto.
        """
        return self.resolved / self.expected if self.expected else 0.0


def columns(graph: Graph, answer: Answer, sheet: str) -> Columns:
    """Las 12 columnas de la ficha contra las de la hoja esperada.

    Se lee junto con `verdict` y no en su lugar: una ficha de la licencia
    equivocada puede tener doce columnas exactas **de otra licencia**, así
    que esto solo significa algo donde el veredicto es `HIT`. El reporte
    las informa juntas.
    """
    gold = {
        field: str(value).strip()
        for field, value in (graph.nodes.get(sheet) or {}).items()
        if field in LICENCE_FIELDS and value not in (None, "")
    }
    got = {
        field: str(supported.value).strip()
        for field, supported in (answer.ficha.fields if answer.ficha else {}).items()
    }
    return Columns(
        expected=len(gold),
        answered=len(got),
        exact=sum(1 for f, v in got.items() if f in gold and v == gold[f]),
        resolved=sum(1 for f, v in got.items() if f in gold and folded(v) == folded(gold[f])),
        differs=sum(1 for f, v in got.items() if f in gold and v != gold[f]),
        missing=sum(1 for f in gold if f not in got),
        spurious=sum(1 for f in got if f not in gold),
    )


def conflicts(graph: Graph, sheets: Sequence[str]) -> tuple[str, ...]:
    """Las columnas en que las hojas citadas **no dicen lo mismo**.

    `columns` compara la ficha contra la hoja esperada y necesita un
    patrón; esto no necesita ninguno: pregunta si lo que el sistema citó
    se contradice entre sí. Hace falta porque los casos donde la ficha
    sale fina son justamente los que **no tienen hoja patrón declarada**
    —varias hojas comparten el título (§M54)— así que Context Recall los
    excluye del denominador y la incompletitud no aparece en ningún
    número.

    `[m]` **Medido sobre las 60 preguntas a mano: de las 29 respuestas que
    el producto emite, 25 citan una sola hoja y 4 citan varias — y las 4
    tienen columnas en conflicto**, de 2 a 12. Tres de esas cuatro el
    arnés las cuenta como acierto, porque `check` mira la licencia y los
    días y las columnas vacías no son ninguno de los dos.

    `Ficha` deja esas columnas sin contestar, que es lo correcto: con dos
    valores distintos, afirmar uno sería elegir por el directivo (§M55).
    Lo que falta no es arreglar `fill` — es **preguntar el dato que parte
    esas filas**, la situación de revista.

    Compara el texto plegado y no la cadena cruda: «Treinta (30) días» y
    «Treinta (30) dias» son la misma norma leída dos veces por el escáner,
    y contarlas como conflicto inventaría desacuerdos del papel.

    `[!]` **Sin guarda para «una sola hoja», y eso lo decidió un mutante
    que sobrevivió.** La primera versión abría con `if len(rows) < 2:
    return ()`, y romperla no ponía rojo ningún test — porque con una
    hoja el conjunto de cada columna tiene un elemento y `> 1` ya es
    falso. No era un test que faltaba: era código muerto. Lo mismo con la
    lista vacía.
    """
    rows = [graph.nodes[sheet] for sheet in sheets if sheet in graph.nodes]
    return tuple(
        column
        for column in LICENCE_FIELDS
        if len({folded(str(row.get(column) or "")) for row in rows}) > 1
    )


def answerable(graph: Graph, provision: str, sheet: str) -> bool:
    """Si el caso merece respuesta: su hoja se alcanza desde su provisión.

    Es la etiqueta que falta para leer una abstención. Sin ella «85% de
    precisión» es la precisión de lo que sobrevivió al filtro, y no se
    sabe cuántas de las 46 abstenciones estuvieron bien.

    Medido sobre el set derivado: **99 de 99 son contestables**, porque el
    set se construye leyendo las aristas `grounded_in` y por construcción
    la hoja esperada cuelga de la provisión esperada. Así que en **este**
    set toda abstención es un fallo y la abstención correcta **no se puede
    medir** — hace falta un muestreo con casos fuera de alcance, que es lo
    que esta función va a poder etiquetar cuando exista.
    """
    from kg.query import closure

    return sheet in closure(graph, provision).of("sheet")


# ----- las provisiones sin ficha, que son el 81% del grafo --------------
#
# `verdict` pregunta si la ficha cita la hoja correcta, y para una
# provisión que **no tiene hoja** eso no se puede preguntar. Son 231 de
# las 284 del grafo (§M24 §C), y el camino que las atiende —contestar lo
# que dice la norma y avisar que del trámite no se sabe nada— no tenía
# forma de puntuarse, porque los 99 casos derivados de `grounded_in`
# tienen hoja por construcción: cero de 99.
#
# Acá la pregunta correcta es otra: ¿entró a la provisión que la pregunta
# pedía, y contestó desde la ley en vez de inventar una ficha?

FROM_LAW = "acierta desde la ley"
INVENTED = "FICHA INVENTADA"
OTHER_PROVISION = "otra provision"

#: Los veredictos de un caso sin hoja, en el orden en que se leen.
LAW_VERDICTS = (FROM_LAW, INVENTED, OTHER_PROVISION, NO_ENTRY)


def verdict_from_law(graph: Graph, answer: Answer, provision: str) -> str:
    """Qué gana una respuesta a un caso cuya provisión no tiene ficha.

    Tres formas de fallar y están separadas porque se arreglan en lugares
    distintos: `OTHER_PROVISION` es el recuperador entrando al vecino,
    `NO_ENTRY` es el recuperador no llegando al grafo, y `INVENTED` es la
    ficha contestando columnas que ninguna hoja sostiene — el único de los
    tres que sería un fallo de `fill` y no de la recuperación.

    `INVENTED` no puede ocurrir hoy: si la clausura no alcanza una hoja,
    `fill` devuelve las doce columnas sin contestar. Está igual porque es
    lo que un portón de la épica ④ tendría que no poder romper, y porque
    un veredicto que no puede dispararse hay que poder distinguirlo de uno
    que no disparó — la lección de `OTHER_ESCALAFON` en §M21.
    """
    if answer.ficha is None:
        return NO_ENTRY
    if answer.entry != provision:
        return OTHER_PROVISION
    if sheets_of(graph, answer.ficha.supports):
        return INVENTED
    return FROM_LAW


# ----- los casos que esperan una pregunta ------------------------------
#
# 21 de los 100 casos no esperan una respuesta: esperan que el sistema
# **pregunte**. Son los cuatro títulos que los dos escalafones documentan
# —§M16 los midió, y en los cuatro difieren los días y la antigüedad—, y
# el set se los manda **sin el escalafón** a propósito.
#
# Hasta acá se los puntuaba por su ficha, que es puntuar otra cosa: una
# ficha correcta sobre un caso que había que repreguntar es una ficha de
# una de las dos licencias, elegida sin saber cuál. El barrido lo decía
# —«mide bien una pregunta que el caso nunca hizo»— y lo difería a que la
# épica ④ pudiera preguntar. Ya puede.

#: Preguntó, y por el dato que faltaba.
ASKED = "pregunta lo que falta"
#: Preguntó por otra cosa. Peor que no preguntar: manda al directivo a
#: buscar un dato que no cambia la respuesta.
ASKED_WRONG = "PREGUNTA OTRA COSA"
#: **El peligroso.** Emitió una ficha en un caso donde el escalafón
#: decide, sin saberlo. §M16: en los cuatro títulos difieren los días y
#: la antigüedad, así que contestar sin preguntar es acertar por azar —
#: y la ficha que sale es de una de las dos licencias, elegida sola.
ANSWERED_ANYWAY = "CONTESTA SIN PREGUNTAR"
#: Ni preguntó ni contestó: se abstuvo. No es peligroso, es inútil — y
#: **no es lo mismo** que contestar sin preguntar, que es lo que una sola
#: etiqueta para los dos decía. El veredicto sale impreso en el reporte,
#: así que una etiqueta que miente es un número mal leído.
DID_NOT_ASK = "no pregunta — se abstiene"

ASK_VERDICTS = (ASKED, ASKED_WRONG, ANSWERED_ANYWAY, DID_NOT_ASK, NO_ENTRY)


def asked_for(verdict: Verdict | None, entry: str | None, datum: str) -> str:
    """Si se pidió ese dato, leído del veredicto y no de una `Answer`.

    El cuerpo que `verdict_asking` tenía, extraído para que el barrido
    pueda puntuar **el veredicto del producto**: `flow.policy` recalcula
    el veredicto con lo que el Verificador dijo y lo deja en
    `state.verdict`, y **no** actualiza el de la `Answer`, que queda
    viejo ahí mismo. Puntuar por el de la `Answer` mediría la decisión
    anterior al juez, que es el defecto que `#82` le encontró al barrido
    un nivel más arriba.
    """
    if verdict is None or entry is None:
        return NO_ENTRY
    if verdict.outcome is Outcome.EMIT:
        return ANSWERED_ANYWAY
    if verdict.outcome is not Outcome.ASK:
        return DID_NOT_ASK
    return ASKED if datum in verdict.evidence.decisive_gaps else ASKED_WRONG


def verdict_asking(answer: Answer, datum: str) -> str:
    """Si el sistema pidió el dato que el caso esperaba que pidiera.

    Lee **el veredicto de la política** y no la ficha: preguntar es una
    decisión, y la ficha que se muestre al lado no la cambia. El plan lo
    fija —«la ficha se muestra siempre, incluso cuando el veredicto es
    abstenerse»— así que puntuar por la ficha mediría la otra mitad.

    `[!]` **Emitir sin preguntar y abstenerse sin preguntar son dos
    cosas.** La primera versión las juntaba bajo una etiqueta que decía
    «contesta igual», lo cual es falso para la mitad de los casos que
    caían ahí. Emitir es peligroso —la ficha sale de una de las dos
    licencias, elegida sola— y abstenerse es solo inútil.
    """
    return asked_for(answer.verdict, answer.entry, datum)


#: Qué hizo el Verificador en un caso. **Tres y no dos**, porque
#: `Checked.answers` vale `None` por tres razones distintas y sólo una es
#: un problema: no había ficha ni entrada (`verifier.py:119`), no había
#: título que juzgar (`:133`), o se le preguntó y falló (`:136`, que
#: devuelve `None` cuando ollama no está).
#:
#: Las dos primeras son casos legítimos del set. La tercera es el
#: **instrumento roto**, y una medición que las cuenta juntas no puede
#: distinguir «no había nada que juzgar» de «el juez no estaba» — que es
#: la regla 6 del método: qué vería si el instrumento estuviera roto.
JUDGED = "juzgó"
JUDGE_FAILED = "falló"
NOTHING_TO_JUDGE = "nada que juzgar"
NOT_CHECKED = "sin chequeo"


def judgement(checked: Checked | None) -> str:
    """Cuál de los tres estados, leído de lo que el Verificador devolvió.

    `because` es lo que separa el instrumento roto de los otros dos:
    `judges` sólo lo escribe cuando se le preguntó y algo salió mal
    —modelo caído, formato inesperado, o dos veredictos en una
    respuesta—, y `check` lo deja en `None` cuando no llegó a preguntar.
    """
    if checked is None:
        return NOT_CHECKED
    if checked.answers is not None:
        return JUDGED
    return JUDGE_FAILED if checked.because else NOTHING_TO_JUDGE


#: La forma de pregunta que **copia el título de la hoja**, y por eso no
#: puede promediarse con las otras dos: §M25 midió que el acierto va del
#: **33%** cuando la pregunta no comparte una palabra con la hoja al
#: **89%** cuando copia más de la mitad, y §M40 midió que una pregunta
#: que copia el título mide otra cosa. Declarada acá y no en el script
#: porque es lo que decide a qué población corresponde cada número.
COPIES_THE_TITLE = "titulo"


@dataclass(frozen=True)
class Tally:
    """Qué hizo una población de casos, condicionado a lo que se emite.

    **Condicionado, porque «precisión» sólo puede contar lo que el
    sistema afirma**: una ficha equivocada que la política frenó no es un
    error que alguien vaya a leer. Es el mismo argumento que `columns` ya
    aplicaba un nivel más abajo —doce columnas exactas *de otra
    licencia* no significan nada— una población más arriba.

    `emitted` sale de la decisión de la política y no del veredicto de la
    ficha: son dos cosas distintas y confundirlas es cómo se escribió un
    titular que no describía a ninguna forma de pregunta.
    """

    label: str
    cases: int
    emitted: int
    right: int

    @property
    def wrong(self) -> int:
        return self.emitted - self.right

    @property
    def precision(self) -> float | None:
        """`None` y no 0 cuando no se emitió nada: no es precisión cero,
        es que la pregunta no se puede hacer."""
        return self.right / self.emitted if self.emitted else None

    @property
    def solved(self) -> float:
        """De los casos, los que salieron bien. **No se llama
        «cobertura»**: esa palabra ya nombra Context Recall, y la misma
        palabra para dos números es cómo se escribió el titular."""
        return self.right / self.cases if self.cases else 0.0


def by_form(rows: list[dict], *, right: str = HIT) -> list[Tally]:
    """Una fila por forma de pregunta, más el total y las realistas.

    Las tres poblaciones que un informe necesita a la vez: cada forma por
    separado, el promedio —que es el que no describe a ninguna— y las que
    **no copian el título**, que es la pregunta que alguien que lea el
    set hace primero.

    Toma `rows` tal como las escribe el barrido, así que lo que decide
    qué población es cuál vive acá y con tests, y el script sólo tabula.
    """
    def tally(label: str, group: list[dict]) -> Tally:
        emitted = [r for r in group if (r.get("policy") or {}).get("emits")]
        return Tally(
            label=label,
            cases=len(group),
            emitted=len(emitted),
            right=sum(1 for r in emitted if r.get("ficha") == right),
        )

    forms = sorted({r["form"] for r in rows})
    found = [tally(form, [r for r in rows if r["form"] == form]) for form in forms]
    found.append(tally("TOTAL", rows))
    if COPIES_THE_TITLE in forms and len(forms) > 1:
        found.append(
            tally(
                "sin copiar el título",
                [r for r in rows if r["form"] != COPIES_THE_TITLE],
            )
        )
    return found


@dataclass(frozen=True)
class Judging:
    """Cuántos casos juzgó el Verificador, y en cuántos se cayó.

    `[!]` **`failed` es la señal de instrumento roto y por eso va
    primero** (regla 6). `judges` devuelve `None` cuando ollama no
    responde (`agents/verifier.py:205-207`), que es fail-safe para el
    producto y **silencioso** para una medición: sin esta cuenta, un juez
    caído imprime los números del Normativo solo y el encabezado dice que
    son los del producto. Ya pasó una vez, con una cadena fija que
    afirmaba «sin Verificador» después de que el barrido pasara a correr
    el camino del producto.

    Se calculaba dentro de `scripts/sweep.py`. Acá se puede testear, que
    es lo único que vuelve creíble una señal de instrumento roto.
    """

    judged: int
    failed: int
    nothing: int
    unchecked: int

    @property
    def broken(self) -> bool:
        """Si algún caso se midió con el juez caído."""
        return self.failed > 0

    @property
    def asked(self) -> bool:
        """Si al Verificador se le preguntó alguna vez."""
        return self.judged > 0


def judging(rows: list[dict]) -> Judging:
    """El recuento de lo que el Verificador hizo sobre estas filas.

    Lee `policy.judged`, que es la etiqueta que `judged_by` ya decide:
    recontarla acá sería un segundo lugar donde decidir un hecho, que es
    el `derived()` duplicado de nuevo.
    """
    tally = Counter(
        (row["policy"] or {}).get("judged") for row in rows if row.get("policy")
    )
    return Judging(
        judged=tally[JUDGED],
        failed=tally[JUDGE_FAILED],
        nothing=tally[NOTHING_TO_JUDGE],
        unchecked=tally[NOT_CHECKED],
    )


@dataclass(frozen=True)
class Turns:
    """Las dos mitades de una conversación puntuada, y las que no se pudo.

    Un caso que espera `pedir_dato` prueba **si el sistema pregunta**, y
    puntuarlo por la ficha que se muestre al lado mide una pregunta que
    el caso nunca hizo. Así que se reportan separadas: si pidió el dato
    (`asked`), y si con el dato dicho contesta lo correcto (`right` sobre
    `emitted`).

    `[!]` **`unnamed` es la conservación y es el punto de este tipo.**
    `ASK_VERDICTS` fija qué se imprime, así que una etiqueta nueva que no
    esté en esa tupla **desaparecería del reporte sin dejar rastro**.
    Contarla acá es lo que la vuelve visible, y vivía como una resta
    dentro de `scripts/sweep.py`.

    `[!]` **Y cuenta dos cosas, no una.** La resta heredada era
    `len(rows) - sum(conocidas)`, así que una fila **sin** campo `asking`
    —una que el brazo no puntuó— salía reportada como «etiqueta que esta
    línea no sabe nombrar», que es otra cosa. Hoy no se nota: medido
    sobre la corrida del brazo D, las 21 filas de conversación traen la
    etiqueta y `unnamed` da 0. Se separan igual, porque el día que una
    falte las dos causas piden acciones distintas — una es un nombre que
    agregar a `ASK_VERDICTS` y la otra es un brazo que dejó de puntuar.
    """

    cases: int
    asked: dict[str, int]
    #: Etiquetas que `ASK_VERDICTS` no sabe nombrar.
    unnamed: int
    #: Filas que no traen etiqueta: el brazo no las puntuó.
    unscored: int
    played: int
    emitted: int
    right: int

    @property
    def wrong(self) -> int:
        return self.emitted - self.right

    @property
    def precision(self) -> float | None:
        """`None` y no cero cuando no emitió nada: no es 0% de precisión,
        es que no hay nada cuya precisión medir."""
        return self.right / self.emitted if self.emitted else None

    @property
    def plays(self) -> bool:
        """Si este brazo juega los turnos. Un brazo que puntúa fichas y no
        los juega se dice, en vez de imprimir la lista vacía."""
        return bool(self.asked)


def turns(rows: list[dict]) -> Turns:
    """Los turnos jugados sobre las filas de conversación.

    Recibe **sólo** las de conversación: separarlas de las sueltas es una
    decisión de población que quien llama ya tomó, y rehacerla acá sería
    un segundo lugar donde decidirla.
    """
    asked = Counter(row["asking"] for row in rows if row.get("asking"))
    played = [row["after"] for row in rows if row.get("after")]
    emitted = [a for a in played if a["emits"]]
    return Turns(
        cases=len(rows),
        asked={v: asked[v] for v in ASK_VERDICTS if asked[v]},
        unnamed=sum(n for label, n in asked.items() if label not in ASK_VERDICTS),
        unscored=sum(1 for row in rows if not row.get("asking")),
        played=len(played),
        emitted=len(emitted),
        right=sum(1 for a in emitted if a["ficha"] == HIT),
    )


@dataclass(frozen=True)
class Labelled:
    """Un recuento por etiqueta, **con lo que la lista no sabe nombrar**.

    `[!]` **La conservación es la razón de que esto sea un tipo y no un
    `Counter`.** Las líneas del reporte imprimen `for v in VERDICTS if
    tally[v]`, así que un veredicto nuevo que nadie agregue a esa tupla
    **desaparece del informe sin dejar rastro** — y el total impreso al
    lado es lo único que lo vuelve visible. Ya se pagó una vez con las
    etiquetas de conversación, donde la resta vivía dentro de
    `scripts/sweep.py` y no se podía testear.

    Y no se llama `Tally` porque ese nombre ya es de otro tipo de este
    módulo: ruff lo cazó al escribirlo, que es el `derived()` duplicado
    frenado antes de existir.
    """

    named: dict[str, int]
    unnamed: int

    @property
    def counted(self) -> int:
        return sum(self.named.values()) + self.unnamed

    def as_text(self) -> str:
        """La línea del reporte, con la cola de lo innombrado si la hay."""
        said = " · ".join(f"{label} {n}" for label, n in self.named.items())
        if not self.unnamed:
            return said
        falta = f"{self.unnamed} sin etiqueta que esta línea sepa nombrar"
        return f"{said} · {falta}" if said else falta


def labelled(values: Iterable[str | None], labels: Sequence[str]) -> Labelled:
    """Los valores contados en el orden de `labels`, y el resto aparte.

    En el orden declarado y no alfabético: `acierta` y las dos formas de
    equivocarse van primero porque son lo que se lee. Un `None` no cuenta
    —es la fila que no tiene el campo— y una etiqueta fuera de `labels`
    cuenta en `unnamed`, que es la propiedad que este tipo existe para
    tener.
    """
    counted = Counter(value for value in values if value is not None)
    return Labelled(
        named={label: counted[label] for label in labels if counted[label]},
        unnamed=sum(n for label, n in counted.items() if label not in labels),
    )
