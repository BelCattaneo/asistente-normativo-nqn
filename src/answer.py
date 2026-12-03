"""Join the two halves: retrieve a passage, close over the graph, fill a ficha.

This is the piece the architecture describes in §4 and nothing implemented —
the **índice híbrido** finds where something is said, the **grafo normativo**
says what else necessarily applies, and the ficha is the contract the drafter
is allowed to write from. It lives at the top of `src/` rather than inside
either half because it is neither: it depends on both and nothing depends on
it except the agents of épica ④.

The one real decision here is **which node to enter the closure from**. The
retriever hands back ten passages and `fill` takes one closure, so something
has to choose. Measured over the 42 cases of §M11 by the only criterion that
matters — does the ficha come out about the right licence:

                            4 a mano    38 derivadas   fichas equivocadas
    el primer nodo            1/4          27/38            3 y 11
    la primera con hoja       3/4          32/38            0 y 3
    la de mayor alcance       3/4          25/38            1 y 13

The obvious choice is the worst: entering from the first passage that happens
to be a node answers from the wrong sheet **11 times of 38**, with the full
confidence of a filled ficha. Entering from the first whose closure reaches a
sheet does it 3 times. «La primera completa» measures identically, because a
closure that reaches a sheet from a provision has by definition crossed both
halves of the corpus.

What it costs is that 1 and 3 cases have **no** such entry, and those are not
silently empty: `fill` returns a ficha whose every column says «no sheet of the
Manual documents this», which answers what the law says without pretending to
know the procedure.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass

from pydantic import ValidationError

from agents import verifier
from agents.verifier import asked_facets, chosen
from kg.build import ambiguous_titles, node_of
from kg.ficha import Case, Ficha, escalafon_of, fill
from kg.graph import Graph
from kg.norms import precedence
from kg.query import closure
from policies.gate import FLOOR, Evidence, Verdict, decide
from rag.ingestion.record import Facets, contradict
from rag.retrievers.hybrid import RERANKER, WINDOW, Hybrid, Retrieved, serves
from rag.retrievers.imagined import imagined, imagining_on, multiquery_on
from rag.retrievers.sheets import by_title, by_title_on, closest

#: How many passages the closure is tried from. **Measured**, in §M19, and
#: it was 10 for no reason — the first version of this line said «the same
#: TOP the measurements use», which is not one.
#:
#: What the number buys and costs, over the 99 cases of the set, counting
#: fichas that come back about the **wrong** licence:
#:
#:            aciertos   erradas   abstiene   precisión
#:   top=2       31         2         66         94%
#:   top=3       38         7         54         84%
#:   top=5       44        10         45         81%
#:   top=10      50        24         25         68%
#:   top=20      52        32         15         62%
#:
#: The curve bends after 5: up to there each extra right answer costs
#: well under one wrong one, and from 10 to 20 it costs **four**. Five is
#: the last point before the bend, which is why it is five and not a value
#: picked for looking good.
CONSIDERED = 5

#: `[!]` El piso vive ahora en `policies.gate.FLOOR`, que es la regla
#: `fuera_de_dominio` de la política. Acá quedaba como un `if` suelto, o
#: sea una decisión de la política escrita fuera de la política — y el
#: plan dice que las reglas son datos que se leen, se versionan y se
#: muestran, que un `if` en el medio de `resolve` no es.
#:
#: Lo que `resolve` sí hace con el piso es **saltear el trabajo** que sabe
#: que va a ser rechazado: no gastar el cross-encoder en una pregunta que
#: la política va a rechazar igual. Eso es una optimización y por eso
#: referencia la constante en vez de repetirla.
#:
#: El piso de afinidad bajo el cual no se contesta. Medido: las ocho
#: preguntas fuera de dominio que hoy devuelven una ficha completa están
#: **todas** por debajo de 0,80 —«cual es la capital de francia» da 0,786 y
#: volvía con «Veintiocho (28) días por año calendario», citado— y la peor
#: pregunta en registro de directivo da 0,819, así que hay 0,019 de margen.
#: Sobre los 99 casos derivados **no cuesta nada**: su mínimo es 0,828.
#:
#: Amenaza a la validez, declarada: está calibrado sobre 15 preguntas
#: fuera de dominio y 8 en registro real, las dos escritas a mano. El
#: margen es chico y la muestra también. Lo que sostiene el número no es
#: su precisión sino su dirección: sin piso **no hay abstención que sea una
#: decisión**, solo accidentes de `node_of` no encontrando nodo.
AFFINITY = FLOOR


def facets_on() -> bool:
    """Si las facetas del título deciden la entrada. **Prendida por omisión.**

    `[m]` **La regla de §M52 NO ORDENA este canje, y por eso la elección
    se declara.** Con el código revisado tres veces:

        antes   60 casos · emite 28 · C1 4 · O1 39 · O2 5 de 6 · 86%
        ahora   60 casos · emite 31 · C1 4 · O1 41 · O2 5 de 6 · 87%

        NO ORDENA: se rompe una abstención (0 → 1) y a cambio O1 va
        39 → 41 con C1 en 4 — ninguna domina y no hay tasa medida
        gana 3 · pierde 1 — McNemar exacto p = 0,625

    **C1 cambió de clase sin cambiar de número, y eso lo descubrió la
    regla recién después de que la partiéramos.** Los 4 de antes eran 3
    licencias equivocadas y 1 «no pregunta»; los 4 de ahora son 2, 1 y
    **una abstención rota**. Mientras C1 era un entero la regla aceptaba
    el canje sin verlo, así que el hallazgo no es de este switch: es de
    la regla, y por eso `objectives.decides` mira `unabstained` antes
    que el total.

    `[!]` **Y la primera versión de esa guarda era una restricción dura
    que esta misma medición negociaba.** Devolvía `RECHAZA` y acá decía
    «se prende igual» con un párrafo, que es un objetivo disfrazado de
    garantía. Peor: `dominates` no leía `unabstained`, así que sobre
    este par de corridas afirmaba que la nueva **domina** mientras la
    regla la rechazaba. Arreglado como Teoría 7 prescribe —la dimensión
    entra al frente de Pareto y la regla dice que no ordena— y entonces
    esto deja de ser una excepción encima de una guarda y pasa a ser la
    elección que la regla pide que se declare.

    Los tres que gana son los pares que **ninguna etiqueta del corpus
    separaba**: `MATRIMONIO DEL AGENTE` contra `DE HIJOS DEL AGENTE` dos
    veces, y el temporal que antes emitía `RAZONES PARTICULARES` con
    regla `completa` —afirmado y sin salvedad—. El que pierde es «un
    alumno faltó un mes entero», donde el extractor le saca
    `particulares` a una pregunta que es sobre un alumno y no sobre el
    personal.

    `[!]` **Qué elige esto, y qué la distingue de §M72.** La capa
    articuladas se apagó porque lo que empeoraba era
    **C1 emitiendo**: el sistema afirmaba más cosas equivocadas. Acá lo
    que empeora es que una pregunta fuera de alcance recibe respuesta,
    que es el mismo renglón de la regla pero no el mismo daño —y del
    otro lado hay tres fichas que pasan de equivocadas a correctas sobre
    preguntas que el directivo sí hace—. La regla no pesa esa diferencia
    y no debería, porque pesarla con una sola observación sería elegir
    yo la ponderación: la decisión queda **declarada acá y en el
    informe** en vez de escondida en un umbral. `FACETS=0` reproduce el
    otro lado del frente.

    `[!]` **La significancia no acompaña** —p = 0,625 con 4
    discordantes— así que esto decide sobre estos casos y este sistema.
    Y las 60 son el set con el que se tomaron las decisiones, así que su
    68% es una estimación optimista: las 20 apartadas son lo que lo
    diría.

    `[!]` **Lo que cuesta, leído de las dos corridas comiteadas.** El
    brazo agrega **52 sitios de llamada**, 131 -> 183 sobre las 60, y con
    la caché caliente **cero generaciones**: las reales van de 72 a 71,
    porque todas las de facetas pegan en `common.remembered` igual que
    las de `imagined`. En frío cada una es una generación de verdad, y
    ése es el precio de la primera vez que se hace cada pregunta.

    **En llamadas y no en segundos, y es una corrección.** Acá se citó
    tres veces una «mediana de la consulta entera» —4,06 s, 1,20 s,
    1,48 s— que no tenía archivo detrás: `segundos`, el único reloj que
    la fila guarda, **no es la consulta entera** sino la suma de las
    llamadas al modelo **no cacheadas** (`telemetry.spent`), sin
    recuperación, reordenador ni clausura. El reloj de la consulta
    entera sí se mide (`handwritten.ran`) y no se persiste, y depende de
    la máquina: dos corridas seguidas del mismo brazo dan 1,52 s y
    1,49 s. Las llamadas están en las dos filas y no se mueven ni con la
    máquina ni con la caché, así que el costo se cita de ahí y
    `test_what_the_facets_arm_costs_is_read_from_the_two_files` lo ata.

    `FACETS=0` la apaga, como `MULTIQUERY=0` apaga la suya: medir el
    brazo sin facetas tiene que seguir siendo una variable de entorno y
    no revertir un commit.
    """
    return os.environ.get("FACETS") != "0"


#: Cómo empieza el `why` de una ficha que **el contrato rechazó**, y no de
#: una que no se pudo armar por otra razón. Es una constante y no una
#: cadena suelta porque la métrica Formato/contrato de la rúbrica
#: (`evaluation/rubric.py`) cuenta exactamente estos casos, y un literal
#: repetido en dos archivos es una métrica que se rompe en silencio al
#: reescribir un mensaje.
REFUSED = "the ficha refused to answer this case"

#: Los otros dos motivos por los que no hay ficha, **como constantes y por
#: la misma razón que `REFUSED`**: el borde los reconoce para decirlos en
#: castellano, y un literal repetido en dos archivos es una traducción que
#: se rompe en silencio al reescribir un mensaje. Es el movimiento que
#: `NO_SHEET_REACHED` y `SUBSTITUTED` ya hicieron con los reparos.
NOT_CLOSE = (
    "nothing in the corpus is close to this question ({close:.3f} against a floor "
    "of {floor}), so the honest answer is that this is not something the Manual "
    "and the Régimen cover"
)
NO_ENTRY = (
    "none of the passages retrieved is in the graph, so there is nothing to walk "
    "from — the answer would be the passage's own text and no ficha"
)

#: Los dos reparos que `resolve` sabe levantar, **como constantes y no
#: como prosa suelta**. Son el mismo movimiento que `BLANK`, `UNDOCUMENTED`
#: y `DISAGREE` en `kg/ficha.py`: el borde los reconoce para decirlos en
#: castellano sin parsear inglés, y `#87` existe porque hasta ahora no
#: llegaban al borde en absoluto.
#: Que la respuesta salió de la ruta por título y no de los pasajes. Va
#: como reparo y no en silencio: es un camino distinto, con otra
#: evidencia, y el directivo tiene derecho a saber por dónde se llegó.
BY_TITLE = (
    "la ficha salió de buscar por el título de la hoja ({entry}) y no por "
    "los pasajes de la norma: ninguna provisión del corpus la funda"
)

#: Que la entrada la decidió el vocabulario de facetas y no el orden del
#: ranking. Va como reparo y no en silencio, por la misma razón que
#: `BY_TITLE`: es un camino distinto y el directivo tiene derecho a saber
#: por dónde se llegó.
BY_FACETS = (
    "la entrada la eligieron las facetas del título ({entry}) y no el orden "
    "del ranking: el primer candidato decía de otra cosa que la consulta"
)

#: Que la consulta traía un marcador del protocolo con el que el sistema
#: lee las respuestas del modelo, así que no se le preguntó de qué trata.
#: Va como reparo y no en silencio: es lo único que distingue un intento
#: de contrabando de un modelo que no contestó.
SMUGGLED = "no se leyeron las facetas de la consulta: {why}"

NO_SHEET_REACHED = (
    "no closure from the retrieved passages reaches a sheet of the Manual, "
    "so the ficha says what the law says and nothing about the procedure"
)
SUBSTITUTED = (
    "no sheet of the Manual is grounded in {found}, which is what the question "
    "matched; this ficha is about {entry} instead and may be the wrong licence"
)


def retriever() -> Hybrid:
    """The retriever **as the answer pipeline uses it**, with the reranker on.

    `Hybrid` leaves it off, and that is not a contradiction: §M11 measures
    the bare retriever and found the reranker never gaining a case over
    four runs. It asked «is the target passage in the top k», which is a
    recall question, and the answer is still no.

    What decides a ficha is a different question — «which is the **first**
    passage whose closure reaches a sheet» — and there moving the right one
    up by a single place flips a wrong ficha into a right one. Measured in
    §M19 at this operating point: the reranker takes the wrong fichas from
    **20 to 10** and the precision from 70% to **81%**, for two right
    answers of 99.

    So the same component is worthless for recall and halves the dangerous
    failure for entry precision. It is the third time in this project that
    **the question decided the answer** — §M10's controlled separation
    ordered the embedders backwards, and §M12's generator size reversed
    HyDE — and that is a finding for the report and not only a setting.

    `[v]` **Re-measured over the 100-case set, and the conclusion held.**
    §M35 found `search` was ordering by the cross-encoder logit and
    discarding the fused and woven order — which is what §M19 measured,
    and what ships (`RERANKER_DECIDES = True`): **52 right fichas and 8
    wrong, 87% precision**, against fusing's 57 and 15 (79%) and no
    reranking's 55 and 21 (72%). §M37 settled it on the 52 questions that
    do not copy the sheet's title, where fusing buys 6 right answers for
    **6 wrong ones**. The numbers above are §M19's on the old 99-case set;
    quote §M31 and §M37 for the current ones.
    """
    return Hybrid(reranker=RERANKER)


@dataclass(frozen=True)
class Answer:
    """What the system can say about one case, and what it could not.

    `entry` and `considered` are not debug output: they are what lets the
    Verificador of épica ④ check the answer against the graph instead of
    reading it, and what a director's «¿de dónde sacaste eso?» resolves
    to. `why` is set whenever the ficha is thinner than the question
    deserved.
    """

    case: Case
    ficha: Ficha | None
    entry: str | None = None
    found: str | None = None
    #: Whether the ficha is about a **different** provision than the one
    #: found, **because the found one grounds no sheet**.
    #:
    #: `entry` is where the ficha came from and `found` is the first node
    #: the retriever ranked. They differ when the found provision has no
    #: sheet of the Manual grounded in it, so `resolve` walked on to one
    #: that does — and then the ficha is **not about the passage the
    #: question matched**.
    #:
    #: It is the difference between «this sheet grounds this article» and
    #: «this sheet is the closest I got», and measured over the 38 cases
    #: of §M17 it is the sharpest signal there is, with no constant to
    #: tune: answering from the provision that was found is right **25 of
    #: 26** times, and answering from a substitute **5 of 7**.
    #:
    #: `[!]` **Era `entry != found` calculado acá, y dejó de alcanzar.**
    #: Mientras lo único que movía la entrada era no encontrar hoja, las
    #: dos formulaciones coincidían. Desde que las facetas también la
    #: mueven —y ahí `found` **sí** funda hoja— `entry != found` empezó a
    #: marcar como sustitución una elección, que es justo lo que §M17 no
    #: midió. Lo decide `resolve`, que es quien tiene el grafo para
    #: preguntarse si `found` alcanza una hoja, y acá se guarda.
    by_elimination: bool = False
    considered: tuple[str, ...] = ()
    passages: tuple[Retrieved, ...] = ()
    #: Cuántos pasajes se **miraron** buscando por dónde entrar al grafo,
    #: que no son los que se citan. `passages` son los primeros `top`
    #: —el punto de operación de §M19— y la entrada se busca sobre la
    #: ventana entera, así que los dos números son distintos y el panel
    #: decía «de esos, 18» sobre 5. No se recalcula de una constante: el
    #: recorrido sabe cuántos miró y una constante mentiría el día que
    #: alguien resuelva con otra ventana.
    looked: int = 0
    why: str | None = None
    notes: tuple[str, ...] = ()
    #: Qué decidió la política, y por qué. `None` cuando no se consultó.
    #:
    #: Va al lado de la ficha y no en su lugar: el plan dice que **la
    #: ficha se muestra siempre, incluso cuando el veredicto es
    #: abstenerse**, con los campos resueltos y el artículo de cada uno.
    #: El veredicto gobierna si el sistema *actúa*, no si el directivo
    #: puede leer. Por eso `ficha is None` sigue significando «no se pudo
    #: construir» y es otra cosa que «no se debe emitir».
    verdict: Verdict | None = None



def _facets_could_decide(graph: Graph, considered: list[str]) -> bool:
    """Si vale la pena preguntarle al modelo de qué trata la consulta.

    **Local y antes de la llamada**, que es lo que la vuelve gratis. Si
    todas las hojas que los candidatos alcanzan tienen las **mismas**
    facetas, `contradict` no puede separarlas: o son todas compatibles
    con lo que se pregunte —y `_by_facets` devuelve el primer candidato,
    que es la entrada de siempre— o ninguna lo es, y devuelve `None`,
    que la deja donde estaba. En los dos casos el resultado es idéntico
    y la generación es gasto puro.

    `[!]` **La escribí creyendo que ahorraba 57 de 60, y ahorra 4.**
    Contada sobre las 60, la compuerta se alcanza 59 veces y evita la
    llamada en **4**: en las otras 55 los candidatos sí alcanzan hojas
    con facetas distintas. El razonamiento que daba 57 era «el cambio
    mueve 3 outcomes, así que las otras 57 no lo necesitaban», y eso
    confunde **que la faceta no cambie la entrada con que no pueda
    cambiarla** — son las mismas 55 consultas donde el modelo sí tenía
    algo que desempatar y resolvió a favor de lo que ya estaba. Lo que
    bajó el costo de verdad fue la caché, no esto.

    Queda igual: 4 generaciones de menos no cuestan nada y la compuerta
    es local, determinista y sin un umbral que tocar. Lo que no se puede
    es venderla como la acotación que el costo pedía.
    """
    vistas: set[Facets] = set()
    for name in considered:
        for sheet in closure(graph, name).of("sheet"):
            vistas.add(Facets.of_node(graph.nodes[sheet]))
            if len(vistas) > 1:
                return True
    return False


def _by_facets(graph: Graph, considered: list[str], asked: Facets) -> str | None:
    """Por dónde entrar, según lo que la consulta dice de sí misma.

    Recorre los mismos candidatos de siempre, en el mismo orden, y
    devuelve el primero que sirve. **No resta nada del pozo**: si ninguno
    sirve devuelve `None` y quien llama se queda con el criterio de hoy,
    porque preguntar algo que ninguna hoja de la ventana describe no
    puede dejar la entrada en blanco.

    Tres casos por candidato, y el del medio es el que costó una
    medición equivocada:

    * **todas sus hojas sirven** → se entra por la provisión, que es lo
      de siempre. Bajar a una hoja perdería el `_settle` que funde las
      filas que el Manual parte por región.
    * **sirve una sola de varias** → se entra por **esa hoja**. Elegir la
      provisión y dejar que `fill` reciba la clausura entera era el
      defecto: `EPCAPP:73:-` funda maternidad y adopción, así que una
      consulta de adopción entraba por ahí —porque *alguna* servía— y
      contestaba los noventa días de maternidad.
    * **sirven varias pero no todas** → no se decide y se sigue de largo.
      Más de una significa que las facetas no desambiguaron, y quedarse
      con la primera sería inventar la decisión que no se tomó — es la
      misma regla que `flow.disambiguate` aplica a sus hermanas.
    """
    for name in considered:
        hojas = sorted(closure(graph, name).of("sheet"))
        if not hojas:
            continue
        sirven = [h for h in hojas if not contradict(Facets.of_node(graph.nodes[h]), asked)]
        # Sin `if not sirven: continue`, que era un no-op: con cero
        # compatibles las dos condiciones de abajo son falsas y el bucle
        # sigue igual. Lo destapó un mutante que **sobrevivió** — borrarlo
        # no rompía nada, que es la definición de línea que no decide.
        if len(sirven) == len(hojas):
            return name
        if len(sirven) == 1:
            return sirven[0]
    return None


def resolve(
    case: Case, graph: Graph, hybrid: Hybrid, top: int = CONSIDERED,
    # `title_index` y no `titles`: `_evidence` ya tiene un local con ese
    # nombre para el **conjunto de títulos** de las hojas, que es otra
    # cosa. Dos sentidos del mismo nombre en un módulo es lo que muerde
    # tres meses después.
    title_index: Hybrid | None = None,
    window: int = WINDOW,
    # Inyectable para que un test fije qué dice el modelo sin llamarlo —
    # el mismo movimiento que `title_index`. El valor real es
    # `agents.verifier.asked_facets`.
    facets_for: Callable[[str], tuple[Facets, str | None]] = asked_facets,
) -> Answer:
    """One case in, one ficha out, with everything it rests on named.

    Four steps, and each one is a measured decision rather than a choice
    of convenience:

    1. **Retrieve, narrowed by escalafón.** `serves` keeps the unlabelled
       harvested layer and filters nothing at all when the case does not
       say — §M16 measured the filter worth a case on each sample. The
       `hybrid` handed in should be `retriever()`: with the reranker off
       the wrong fichas double (§M19).
    2. **Map the passages to nodes.** Most are not: of the 1.667
       retrievable passages only 284 are nodes, and 639 more have a name
       with nothing behind it (§M14).
    3. **Enter from the first whose closure reaches a sheet**, for the
       reason in the module docstring.
    4. **Fill**, which refuses to answer one escalafón for a case about
       the other and leaves a column unanswered rather than choosing
       between sheets that disagree.
    """
    # `[!]` **El escalafón inferido NO filtra la recuperación, y eso está
    # medido.** Inferirlo de «una maestra» y pasárselo a `serves` suena
    # obvio y da una respuesta **peor**: «una maestra tuvo un bebé» pasaba
    # de preguntar el escalafón a contestar `completa` con `FRANQUICIA POR
    # CAMBIO DE FUNCIONES` —una licencia equivocada, afirmada sin
    # salvedad—, porque el filtro sacó del pozo la hoja de maternidad que
    # sin filtrar alcanzaba. Lo cazó el test de los tres ejemplos de la
    # página; las 60 no, porque sus cuatro preguntas de maternidad dicen
    # «maternidad» y traen el escalafón declarado (§M61 otra vez).
    #
    # Lo que el rol sí decide es **no volver a pedir** un dato que la
    # consulta ya trae, y eso vive en `_gaps`.
    keep = serves(case.escalafon)

    # Primero: ¿hay algo de qué hablar? Sin esto el sistema contesta
    # cualquier cosa con una ficha completa y citada, porque `densely` no
    # tiene piso de puntaje (`hybrid.py`) y siempre entrega candidatos.
    close = hybrid.affinity(case.asked, keep)
    if close < AFFINITY:
        return Answer(
            case=case,
            ficha=None,
            why=NOT_CLOSE.format(close=close, floor=AFFINITY),
            verdict=decide(Evidence(affinity=close)),
        )

    # `[!]` **Buscar la entrada más abajo del corte está medido y no sirve.**
    # El tejido llena el top 5 de capas sin nodo —el 83% del corpus no
    # puede ser entrada (`#99`)— así que ampliar a la ventana de 30 parecía
    # obvio. Medido sobre los 8 casos a mano: **2 de 8 antes y después**, y
    # dos «no contesta» se vuelven «contesta mal», que es peor. El
    # parámetro existió un rato y se fue con su número; está en `#101`.
    # **Dos preguntas y un solo presupuesto, que era el defecto.** Qué se
    # cita y por dónde se entra al grafo no son la misma pregunta. §M40 lo
    # dejó escrito midiendo otra cosa: *«son dos preguntas con dos
    # escalas, y ningún ranking único las ordena a las dos»*.
    #
    # El corte se llena de pasajes que **no pueden ser entrada**: de los
    # 1.667 recuperables sólo 284 tienen nodo (17%) —el Estatuto aporta
    # 639 sin uno solo (`#99`) y lo cosechado 744 más— y el tejido reparte
    # turnos por capa, así que garantiza que la mayoría del top sean
    # callejones. Trazado sobre «una docente titular se casa»: los 5 que
    # entraban eran 4 cosechadas y 1 Estatuto, **cero con nodo**.
    #
    # `[!]` **Ensanchar la entrada se midió solo y se refutó** (`#101`,
    # `bc2ea0c`): 2 de 8 antes y después, con dos «no contesta» que se
    # volvían «contesta mal». Lo que faltaba era la otra mitad: esos «mal»
    # eran fichas que citaban **hojas hermanas a la vez**, que es lo que
    # `graphs.flow.disambiguate` resuelve ahora. Medido con las dos
    # puestas: **1 de 8 → 4 de 8**, y la pregunta más básica del Manual
    # —una docente que se casa— pasa a contestar «Diez (10) días».
    # Ninguna de las dos paga sola.
    #
    # **Lo que se cita no cambia**: `passages` sigue cortado en `top`, así
    # que el punto de operación de §M19 y los titulares de §M31 y §M37
    # siguen describiendo lo que el sistema entrega.
    # Dos etapas de consulta y **una sola generación** para las dos: el
    # término reescrito se pide una vez y cada interruptor lo usa a su
    # manera. `IMAGINED` concatena —una consulta— y `MULTIQUERY` funde
    # tres rankings. Prender las dos concatena y además funde, que es una
    # tercera configuración y no la suma de dos: queda posible y medible,
    # no recomendada a ciegas.
    varias = multiquery_on()
    termino = imagined(case.asked) if imagining_on() or varias else ""
    buscado = f"{case.asked} {termino}".strip() if termino and imagining_on() else case.asked
    # `[!]` **La pregunta pelada entra explícitamente, y antes no entraba.**
    # Multi-query funde «la pregunta, la pregunta más el término, y el
    # término solo» (§M56, y el README lo describe así). Con `IMAGINED`
    # prendido `buscado` ya es la concatenada, así que las tres formas
    # salían `('p t', 'p t', 't')`: la concatenada dos veces —`search`
    # ahora pliega eso— y **la pelada ninguna**. Plegar arregló el peso
    # doble; nombrarla acá arregla la forma que faltaba.
    #
    # Con `IMAGINED` apagado no mueve nada: ahí `buscado` **es** la
    # pregunta pelada y el pliegue la deja una sola vez.
    otras = (case.asked, f"{case.asked} {termino}".strip(), termino) if varias and termino else ()
    hallados = tuple(hybrid.search(buscado, top=window, keep=keep, also=otras))
    considered: list[str] = []
    for found in hallados:
        name = node_of(found.record)
        if name and name in graph.nodes and name not in considered:
            considered.append(name)
    passages = hallados[:top]

    if not considered:
        return Answer(
            case=case,
            ficha=None,
            considered=(),
            passages=passages,
            looked=len(hallados),
            why=NO_ENTRY,
            # Sin ficha no hay columnas que contar, así que la evidencia
            # entra con `answered=0` y cae en `ficha_demasiado_fina`. El
            # veredicto va igual: un camino de `resolve` sin veredicto es
            # una decisión tomada fuera de la política.
            verdict=decide(Evidence(entered=False, affinity=close)),
        )

    found = considered[0]
    notes: list[str] = []
    entry = next((name for name in considered if closure(graph, name).of("sheet")), None)
    # `[!]` **Las facetas del título, como criterio de entrada y no como
    # filtro.** No se resta nada del pozo: entre los mismos candidatos de
    # siempre, se prefiere el primero que **no contradice** lo que la
    # consulta dice de sí misma. El caso que lo pidió: «una maestra tuvo
    # un bebé» entra hoy por `NACIMIENTO DE HIJOS DEL AGENTE VARON`
    # —masculino, primero en el ranking— y nunca por `MATERNIDAD»
    # —femenino, segunda—, porque la entrada es «el primero que alcanza
    # una hoja» y «alcanzar una hoja» no distingue de qué hoja se trata.
    #
    # **Y si todos contradicen, se vuelve al criterio de siempre.** Cero
    # no es un valor: preguntar algo que ninguna hoja de la ventana
    # describe no puede dejar la entrada en blanco, porque eso es peor
    # que entrar por la que hoy entra — es la misma regla que
    # `by_title_on` aplica a su propio respaldo.
    if facets_on() and _facets_could_decide(graph, considered):
        asked_about, sin_juicio = facets_for(case.asked)
        # **El contrabando se dice y no se traga.** `asked_facets`
        # distingue «la consulta trae un marcador del protocolo» de «el
        # modelo no contestó», y los dos devuelven las seis vacías: sin
        # subir el primero al reparo, un intento sobre esta ruta no
        # dejaría nada que mirar. El modelo caído no sube, que es ruido
        # para el directivo y ya se ve en la telemetría.
        if sin_juicio and sin_juicio.startswith(verifier.SMUGGLED):
            notes.append(SMUGGLED.format(why=sin_juicio))
        elegido = _by_facets(graph, considered, asked_about)
        # `!= entry` y no `is not None`, y es una corrección. `_by_facets`
        # devuelve el **mismo** nodo que la entrada de siempre cuando las
        # facetas no discriminan —el caso común: con el modelo caído
        # vuelven las seis en `None`, `contradict` no veta nada y gana el
        # primer candidato con hoja—. Pisando `found` ahí se borraba el
        # reparo `SUBSTITUTED` y se ponía `by_elimination=False` **en todo
        # el brazo**, que es la señal que §M17 midió como la más filosa
        # del pipeline. Un A/B de ese brazo habría comparado contra un
        # sistema al que se le silenció un aviso.
        if elegido is not None and elegido != entry:
            # **Sólo `entry`, y `found` no se toca.** `found` es un hecho
            # de la recuperación —«el primer nodo que el recuperador
            # rankeó»— y no una consecuencia de por dónde se entró.
            #
            # Pisarlo tapaba una sustitución **verdadera**: con el primer
            # candidato sin hoja, el sistema sí está contestando desde
            # otro lado y `by_elimination` —la señal que §M17 midió como
            # la más filosa— tiene que decirlo. Tardé tres vueltas en
            # verlo: la primera versión pisaba siempre, la segunda sólo
            # cuando la entrada cambiaba, y recién la tercera notó que el
            # caso que faltaba era justo el que la señal existe para
            # avisar.
            #
            # Lo que sí hacía falta es que el reparo diga la verdad, y de
            # eso se encarga la rama de más abajo mirando si `found`
            # alcanza una hoja.
            entry = elegido
            notes.append(BY_FACETS.format(entry=elegido))
    # `[!]` **La ruta por título, como respaldo y no como reemplazo.**
    #
    # Se consulta sólo en los dos casos donde la de pasajes falló de una
    # forma que se puede nombrar: no llegó a ninguna hoja, o llegó a hojas
    # del escalafón **contrario** al que la consulta nombra. Fuera de esos
    # dos, lo que hoy funciona queda intacto — que es lo que acota el
    # riesgo de agregar un camino la víspera.
    #
    # El caso que la pidió: «una maestra tuvo un bebé» llegaba a la hoja
    # **general** de maternidad —que exige diez meses de antigüedad donde
    # la docente no exige ninguna— y con el escalafón docente declarado
    # caía en `FRANQUICIA POR CAMBIO DE FUNCIONES`, afirmada. La hoja
    # docente existe y es **inalcanzable**: descansa en `Ley 1492`, que el
    # corpus no tiene, así que no tiene `grounded_in`.
    #
    # Entra por la **hoja** y no por una provisión, y `fill` ya sabe
    # hacerlo (`ficha.py:314-318`): preguntado por una hoja, la respuesta
    # es esa hoja. Es lo único que permite contestar desde una hoja que
    # ninguna norma del corpus funda.
    if by_title_on():
        index = title_index if title_index is not None else by_title()
        alcanzadas = list(closure(graph, entry).of("sheet")) if entry else []
        nombrado = escalafon_of(case.asked)
        contradice = bool(nombrado) and not _consistent(graph, nombrado, alcanzadas)
        # `[!]` **Y la sustitución NO dispara, aunque parecía la condición
        # más prometedora.** §M17 mide que 3 de 4 preguntas escritas como
        # las escribe un directivo caen en una provisión que ninguna hoja
        # funda, así que agregarla hacía que el respaldo corriera en casi
        # todas — y medido sobre las 60: **C1 de 4 a 9** y la precisión de
        # 86% a 73%. La regla la rechaza, y con razón: donde el sistema
        # hoy sustituye en silencio —que ya es un error— el respaldo traía
        # otra hoja y la afirmaba. `chosen` no alcanza a frenarlo: §M39
        # lo midió 4/4 con **dos** candidatos, no con tres sobre cualquier
        # pregunta.
        if index is not None and (not entry or contradice):
            elegida = _by_title(index, graph, case, keep)
            if elegida:
                notes.append(BY_TITLE.format(entry=elegida))
                entry, found = elegida, elegida
    sustituida = False
    if entry is None:
        # Answer from the law alone rather than not at all. The ficha
        # comes back with every column saying no sheet documents this,
        # which is a different thing from a licence with no conditions.
        entry = found
        notes.append(NO_SHEET_REACHED)
    elif entry != found and not closure(graph, found).of("sheet"):
        # The thing the question matched has no sheet, so the ficha is
        # about a neighbour. Measured in §M17: three of the four questions
        # written the way a director writes them land on a provision no
        # sheet grounds in — the sheet exists and cites a resolution the
        # corpus does not hold (§M9) — and substituting silently is how
        # «un profesor convocado a un torneo» came back with the form for
        # scientific research, complete and wrong.
        #
        # `and not closure(...)`: el texto afirma que **ninguna hoja se
        # funda** en lo que se encontró, y desde que las facetas pueden
        # mover la entrada eso dejó de ser lo único que las separa. Si
        # `found` sí alcanzaba una hoja, moverse no es sustituir sino
        # elegir, y quien movió ya dejó su propio reparo.
        sustituida = True
        notes.append(SUBSTITUTED.format(found=found, entry=entry))

    try:
        ficha = fill(graph, closure(graph, entry), case)
    except ValidationError as refused:
        # `Ficha` se niega a contestar un escalafón con hojas del otro, y
        # esa negativa es correcta — pero era una excepción sin atrapar, o
        # sea un 500 en vez de una abstención, que es el peor modo de falla
        # para el fallo más peligroso del proyecto. Medido: con el filtro
        # de escalafón puesto no ocurre nunca en los 99 casos; sin él
        # ocurre en 11, así que la red va igual.
        return Answer(
            case=case,
            ficha=None,
            entry=entry,
            found=found,
            by_elimination=sustituida,
            considered=tuple(considered),
            passages=passages,
            looked=len(hallados),
            why=f"{REFUSED}: {refused.errors()[0]['msg']}",
            notes=tuple(notes),
            # Entró al grafo —`entry` lo nombra— y la ficha se negó. No es
            # `sin_entrada`: es una ficha de cero columnas.
            verdict=decide(Evidence(answered=0, affinity=close)),
        )

    return Answer(
        case=case,
        ficha=ficha,
        entry=entry,
        found=found,
        by_elimination=sustituida,
        considered=tuple(considered),
        passages=passages,
        looked=len(hallados),
        notes=tuple(notes),
        verdict=decide(
            _evidence(
                graph, case, ficha, entry, close,
                by_elimination=sustituida,
                # **La hoja elegida y no su clausura**, cuando se entró
                # por una hoja. La clausura de una hoja vuelve a alcanzar
                # a su hermana por la provisión que las funda, así que
                # `_evidence` recalculaba `governing` y `decisive_gaps`
                # desde la hermana que las facetas acababan de vetar:
                # verificado, la ficha salía de maternidad y la política
                # decidía con la norma de adopción, que es la que dice si
                # la respuesta lleva la salvedad de vigencia.
                #
                # Es el mismo arreglo que `flow.disambiguate` ya tenía
                # escrito: quien eligió una hermana sabe cuál es y la
                # clausura no.
                sheets=[entry] if entry.startswith("sheet:") else None,
            )
        ),
    )


def _by_title(index: Hybrid, graph: Graph, case: Case, keep) -> str | None:  # noqa: ANN001
    """La hoja que el Verificador elige entre las que más se parecen al título.

    **El que decide es `chosen` y no el coseno**, y eso no es ceremonia:
    medido sobre estos 86 títulos, las preguntas del dominio dan una
    afinidad de 0,799 a 0,849 y las que están **fuera de alcance** de
    0,800 a 0,831 — solapan del todo, así que un umbral no protege de
    contestarle a «¿cuánto cobra un maestro?» con una licencia cualquiera.
    Lo que protege es que `chosen` pueda contestar **NINGUNO**, que es
    una negativa y no un puntaje (§M39 lo midió 4 de 4).

    Sin modelo devuelve `None` y el sistema sigue como antes, por la misma
    razón que `judges`: una etapa caída no puede tirar la consulta.
    """
    permitidas = (
        {i for i, r in enumerate(index.records) if keep(r)} if keep else None
    )
    # **Las dos listas se arman en paralelo**, y no una filtrando a la
    # otra: lo que vuelve es una **posición**, así que un candidato sin
    # nodo o sin título que se cayera de `titulos` y no de `candidatas`
    # correría el índice y devolvería la hoja de al lado.
    candidatas = [
        n for n in closest(index, case.asked, permitidas)
        if graph.nodes.get(n, {}).get("title")
    ]
    if not candidatas:
        return None
    titulos = [graph.nodes[n]["title"] for n in candidatas]
    # `[!]` **Por posición y no por título.** Diez de los 86 títulos
    # aparecen en más de una fila —y seis filas llegan a compartir título
    # **y** escalafón—, así que resolver la elección comparando cadenas
    # devolvía siempre la primera: lo que el modelo eligiera se
    # descartaba. Medido sobre el índice real, 3 de 5 preguntas naturales
    # ofrecen candidatos de título repetido, incluida «una maestra tuvo
    # un bebé», que es la que pidió este módulo.
    # El porqué se descarta acá y se usa en `graphs.flow`: este llamador
    # no tiene traza donde anotarlo, y guardarlo para no usarlo sería un
    # campo que nadie lee, que es justo lo que `Transition` vino a sacar.
    elegida, _ = chosen(case.asked, titulos)
    return candidatas[elegida] if elegida is not None else None


def _consistent(graph: Graph, named: str | None, sheets: list[str]) -> str | None:
    """El escalafón que la consulta nombra, si las hojas lo confirman.

    `None` cuando la consulta no nombra ninguno —no hay nada que
    confirmar— y también cuando lo nombra y **las hojas son de otro**: ahí
    el dato no está dicho, está contradicho, y lo que corresponde es
    preguntar y no elegir. Las hojas sin etiqueta no contradicen nada.
    """
    if not named:
        return None
    de_las_hojas = {
        graph.nodes[sheet].get("escalafon")
        for sheet in sheets
        if graph.nodes.get(sheet, {}).get("escalafon")
    }
    return named if de_las_hojas <= {named} else None


def _gaps(
    graph: Graph, case: Case, sheets: list[str], titles: set[str | None]
) -> tuple[str, ...]:
    """Los datos que faltan **y que deciden la respuesta**, en orden.

    `escalafon` pide el dato cuando la ficha llega a uno de los seis
    títulos que existen en los dos escalafones (`ambiguous_titles`).
    Medido: dispara en 8 de 99.

    `[m]` **`situacion_de_revista` es el segundo, y entra con su
    medición.** El Manual tabula **una fila por (situación de revista ×
    nivel)**: `provision:ANEXO_II:4:a` funda **cuatro hojas** y la
    clausura las trae todas, así que `fill` deja en blanco las columnas
    donde discrepan. §M55 lo midió: de los 58 aciertos del set derivado,
    **21 tienen columnas que difieren o faltan y 21 de 21 son de título
    compartido**; sobre las 60 preguntas a mano, 3 de las 29 respuestas
    emitidas salen con 2 a 11 columnas en blanco por eso.

    La condición es que **las hojas en juego no compartan su conjunto de
    situaciones**, y no que haya varias hojas: dos filas que sirven a las
    mismas situaciones no se separan con este dato y preguntarlo sería
    gastarle al directivo una vuelta —§F riesgo 3 mide 53% de abandono
    cuando el sistema pide aclaraciones—. Si los conjuntos difieren,
    existe un valor que excluye a alguna, que es lo que vuelve al dato
    determinante.

    `kg/ficha.py:103` dejaba este campo afuera de `ASKED_FOR` porque, al
    decidirse, **medido, no lo leía nada**. Lo lee desde acá.
    """
    gaps: tuple[str, ...] = ()
    # El escalafón que la consulta nombra cuenta como dicho **sólo si la
    # ficha que se armó es de ése**.
    #
    # `[!]` **Callar la pregunta sin chequearlo deja la respuesta del lado
    # equivocado, afirmada.** La primera versión de esto sólo miraba si la
    # consulta nombraba un rol, y entonces «una maestra tuvo un bebé»
    # dejaba de preguntar y contestaba *«la licencia por maternidad, para
    # el escalafón **general**…»* — la consulta dice Docente y la ficha
    # contesta General, sin salvedad y sin repregunta. Antes del cambio
    # preguntaba: molesto, pero honesto.
    #
    # Y el validador de `Ficha` no lo podía atajar porque compara contra
    # `case.escalafon`, que sigue siendo `None` cuando el rol se infiere:
    # su guarda `if asked and …` corta antes. Una inferencia que no se
    # guarda en ninguna parte no puede ser verificada por nadie, que es
    # exactamente lo que una revisión señaló.
    #
    # Así que la inferencia **chequea** en vez de sólo callar: si la ficha
    # contesta de otro escalafón que el que la consulta nombra, el dato
    # sigue faltando y se pregunta. Filtrar la recuperación con él ya se
    # midió y es peor (§M66).
    dicho = case.escalafon or _consistent(graph, escalafon_of(case.asked), sheets)
    if not dicho and titles & ambiguous_titles(graph):
        gaps += ("escalafon",)
    situaciones = {tuple(graph.nodes[sheet].get("situaciones") or ()) for sheet in sheets}
    if case.situacion_de_revista is None and len(situaciones) > 1:
        gaps += ("situacion_de_revista",)
    return gaps


def _evidence(
    graph: Graph, case: Case, ficha: Ficha, entry: str, close: float, *,
    by_elimination: bool, sheets: list[str] | None = None,
) -> Evidence:
    """Lo que la política mira, leído de lo que ya se construyó.

    `ruled_by` **de cada hoja** no se calcula: lo pone `kg.build`, que
    resuelve la precedencia entre las normas que esa hoja nombra
    —jerarquía primero y fecha después, `norms.rules`— y deja el
    resultado en el nodo. Reimplementar **eso** acá fue el primer intento
    y eligió la norma de menor rango.

    Lo que sí se resuelve acá es la otra mitad, que nadie resolvía:
    cuando la clausura alcanza **varias** hojas y nombran normas
    distintas, cuál gobierna la ficha entera. Con la misma clave y no con
    una propia, que es `norms.precedence`.

    `decisive_gaps` pide el escalafón **solo** cuando el caso no lo trae y
    la ficha llega a uno de los seis títulos que existen en los dos
    (`ambiguous_titles`). Medido: dispara en **8 de 99**, que es lo que se
    busca con un 53% de abandono por aclaración de por medio.

    Y dos señales quedan vacías **a propósito**, con su número:

    * `contradictions`. Lo computable son los desacuerdos de columna, y
      hay **58 de 99** — pero la regla abstiene la **ficha entera**, y
      abstener por una columna de doce cuando las otras once están sólidas
      es la granularidad equivocada. `fill` ya lo maneja donde
      corresponde: la columna queda sin contestar y las demás se emiten.
      La contradicción que el plan quiere es entre **normas** —Decreto
      1.429/73 contra Res. 1405/88— y esa no se puede computar porque la
      resolución no está en el corpus, que es de lo que habla
      `norma_ausente`.
    * `superseded`. La `Res. 0411/26` de salud → SISO **no está en el
      corpus** —cero nodos norma la mencionan— así que no hay tabla de
      categorías superadas que leer. Inventarla sería afirmar una vigencia
      sin fuente, que es el fallo que todo esto evita. Queda como dato a
      conseguir (§B4).
    """
    # **Del cierre y no de `ficha.supports`.** Los supports salen solo de
    # los campos **contestados**, así que una ficha donde las doce
    # columnas dicen «dos hojas no coinciden» tiene supports vacío — y
    # entonces `has_sheet` daba falso y la política contestaba
    # «ninguna hoja del Manual documenta esto», que es **otra cosa** y
    # además es mentira: dos la documentan y discrepan.
    #
    # Medido sobre los 100 casos: no ocurre hoy, los 24 `sin_hoja` no
    # alcanzan ninguna hoja de verdad. Lo que lo evitaba era que al menos
    # una de las doce columnas siempre coincide — un supuesto que nadie
    # escribió. Leer el cierre lo vuelve cierto por construcción.
    # `sheets` se puede pasar porque **quien eligió una hermana sabe cuál
    # es y la clausura de la entrada no**: `flow.disambiguate` se queda
    # con una de las hojas que esta clausura alcanza, y recalcular desde
    # la entrada devolvería `governing` de la primera de la clausura —la
    # descartada— que es la que decide si la respuesta lleva la salvedad
    # de vigencia. Lo encontró una revisión y no un test: el primer
    # arreglo pasaba la ficha nueva y dejaba esta línea leyendo las dos.
    sheets = sorted(closure(graph, entry).of("sheet")) if sheets is None else sorted(sheets)
    # `[!]` **Por rango, y era por orden alfabético de id de hoja.** Esto
    # era un `next(...)`: la primera hoja de `sheets` que tuviera
    # `ruled_by` ganaba, y `sheets` está ordenado por id, así que entre
    # varias hojas que nombran normas distintas decidía el nombre del
    # archivo. Es el error que el párrafo de arriba dice que ya se
    # arregló —«reimplementarlo acá eligió la norma de menor rango»—
    # intacto una población más arriba: `kg.build` resuelve la precedencia
    # **dentro** de una hoja y nadie la resolvía **entre** las hojas de
    # una clausura.
    #
    # Medido sobre el grafo guardado: 28 entradas alcanzan hojas con
    # `ruled_by` distinto, en 26 cambia la norma que la respuesta nombra
    # —`Decreto 1429/73` donde corresponde `Ley 1429` o `Ley 14473`— y en
    # 16 cambia además `governing_held`, que es lo que decide si la
    # respuesta lleva la salvedad de vigencia. Y cambia hacia el lado
    # caro: el decreto que el corpus **sí** tiene tapaba a la ley que no,
    # así que el sistema afirmaba vigencia sin salvedad.
    #
    # `[m]` **Y sobre el camino real, que es la población que importa:**
    # corriendo el arnés sobre los 100 derivados, **18 casos cambian la
    # norma que citan y 5 la salvedad**. Son menos que los 19 y 10 que da
    # entrar por la provisión esperada, y la diferencia es la de siempre:
    # el oráculo entra donde el caso dice y el recuperador entra donde
    # cae. Se reportan los dos porque son dos preguntas.
    #
    # `[v]` **Ninguno cambia de regla, y eso es lo que lo vuelve seguro
    # de mergear.** Medido contra `origin/main` caso por caso: 0 de 100
    # cambian el veredicto de la política, porque `norma_ausente` y
    # `completa` emiten las dos. Así que §M48 —«el Verificador frena 34
    # equivocadas y 2 correctas»— da idéntico con y sin este cambio, y lo
    # que se corrige es **cuál norma nombra la respuesta**, no si se
    # emite. Lo preguntó una revisión y por eso está medido.
    #
    # El `rank` y el `year` los trae el nodo, puestos por el build, así
    # que no se reconstruye una identidad que el grafo ya tiene. El
    # empate de `(rango, año)` entre dos normas distintas no se desempata
    # porque no existe: medido, 0 entradas.
    ruling = max(
        (named for sheet in sheets if (named := graph.nodes[sheet].get("ruled_by"))),
        key=lambda node: precedence(graph.nodes[node]["rank"], graph.nodes[node].get("year")),
        default=None,
    )
    titles = {
        graph.nodes[sheet].get("title") for sheet in sheets if graph.nodes[sheet].get("title")
    }
    return Evidence(
        has_sheet=bool(sheets),
        decisive_gaps=_gaps(graph, case, sheets, titles),
        answered=len(ficha.fields),
        expected=len(ficha.fields) + len(ficha.unanswered),
        # La **cita** y no el id, porque el reparo de `norma_ausente` la
        # nombra. Se busca en el nodo y no se arma desde el id: el id es
        # `norm:ley:1974:-` y la cita «Ley 1974», y sintetizarla sería
        # inventar la que el grafo ya tiene. Un solo sitio la escribe
        # —`kg/build.py:873`— y los 39 nodos `norm` la tienen.
        #
        # Por índice y no con `.get`: un nodo sin cita volvería `None` y
        # eso no falla, **miente**. La evidencia diría que la hoja no
        # nombra ninguna norma, la regla pasaría a ser `sin_norma` y el
        # directivo leería ese motivo —falso— y además abstenido, cuando
        # la hoja sí nombra su norma. Romper acá es lo correcto.
        #
        # Y el build lo reporta antes, pero **no es un portón**:
        # `_conserved` corre dentro de `build()` y `load()` solo parsea el
        # JSON, así que lo que hay aguas arriba es una línea en
        # `make build-graph` —que además guarda el grafo igual—, no algo
        # que impida llegar hasta acá.
        governing=ruling and graph.nodes[ruling]["citation"],
        governing_held=bool(ruling) and bool(graph.nodes[ruling].get("held")),
        affinity=close,
        by_elimination=by_elimination,
    )
