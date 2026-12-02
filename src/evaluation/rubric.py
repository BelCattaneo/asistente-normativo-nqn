"""Las métricas de la rúbrica, con su nombre y su definición.

Cuatro de las siete que la lámina 44 nombra **estaban computadas y sin
nombre**: dispersas en mediciones del cuaderno, imposibles de poner en una
tabla del informe. Este módulo no inventa números nuevos: traduce lo que
la rúbrica pide a lo que acá se computa, y deja la traducción escrita para
que se pueda discutir.

Las otras tres —`Recall@k`, `nDCG`, `MRR`— ya viven en `metrics.py` con el
nombre que la rúbrica usa, copiadas de `raglib`.

| la rúbrica pide | acá es |
|---|---|
| **Context Recall** | de las columnas que la hoja documenta, cuántas resuelve |
| **Citación correcta** | de los valores con número, cuántos lo tienen en lo que citan |
| **Abstención correcta** | de las abstenciones, cuántas caen en un caso no contestable |
| **Formato/contrato** | de las fichas pedidas, cuántas el contrato dejó pasar |

Las cuatro se computan **en el punto de operación** —`CONSIDERED`, que
§M19 fijó— y no con el presupuesto de ranking, y no es un detalle de
prolijidad. Medido sobre el set de 99 casos de §M31, con 20 pasajes el
sistema arma 96 fichas y con 5 arma 77, y las cuatro métricas se mueven
**en direcciones distintas**: Citación correcta sube de 64% a 70%,
Context Recall baja de 63% a 59%, las abstenciones pasan de 64 a 36 y las
fichas que aciertan de 49 a 56. Mezclar los dos cortes no reporta cuatro
métricas del sistema: reporta cuatro números de dos sistemas distintos, y
la elección del corte decide tres de los cuatro titulares.

(Sobre el set de 100 de §M33, el punto de operación da 62% · 67% · 0/63 ·
85 fichas. Las cifras del párrafo de arriba son las que sostienen la
afirmación sobre el corte, y están las dos sobre el mismo set.)
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from answer import REFUSED, Answer
from evaluation.scoring import HIT, Columns, answerable, columns
from kg.build import node_of
from kg.graph import Graph
from policies.gate import Verdict
from rag.ingestion.record import LICENCE_FIELDS, STATED_BY_THE_NORM

#: Dígitos sueltos de un valor. `Veintiocho (28) días` tiene el 28 escrito
#: dos veces, en palabra y en número, y solo la segunda se puede buscar.
DIGITS = re.compile(r"\d+")

#: Las columnas del Manual cuyo número **la norma enuncia**, y por eso las
#: únicas donde «¿está en la provisión que cita?» es una pregunta con
#: sentido. Viven en `rag.ingestion.record`, al lado de `LICENCE_FIELDS`,
#: porque `kg.build.differs_between` las necesita por la misma razón y
#: definirlas dos veces es el `derived()` de nuevo. El porqué de cada
#: exclusión está allá.
#:
#: Sin este corte la métrica daba 34 de 214 (16%) sobre el set de 99, y
#: **175 de esas 214** eran campos cuyo número la norma no tiene por qué
#: contener. Era la métrica decidiendo la conclusión por novena vez.
SUBSTANTIVE = STATED_BY_THE_NORM

# Una columna mal escrita allá no fallaría acá: caería en `administrative`
# y la métrica seguiría dando un número, más chico y sin decir por qué.
if _unknown := set(SUBSTANTIVE) - set(LICENCE_FIELDS):
    raise ValueError(f"SUBSTANTIVE nombra columnas que el Manual no tabula: {_unknown}")


@dataclass(frozen=True)
class Coverage:
    """**Context Recall** de la lámina 44.

    *«Si el soporte necesario está completo en el contexto final»* — el
    modo de falla que `arquitectura.html` llama *bien fundado pero
    incompleto*, y que §M22 midió: la ficha vuelve con la licencia
    correcta y **la mitad de las columnas en blanco**.

    Se mide contra la hoja esperada y no contra las doce del contrato,
    porque una hoja puede documentar nueve: pedirle doce sería castigarla
    por lo que el Manual no escribió. Medido, 80 de las 99 esperadas
    tienen las doce.
    """

    expected: int
    resolved: int

    def __add__(self, other: Coverage) -> Coverage:
        return Coverage(self.expected + other.expected, self.resolved + other.resolved)

    @property
    def rate(self) -> float:
        return self.resolved / self.expected if self.expected else 0.0


@dataclass(frozen=True)
class Cited:
    """**Citación correcta** de la lámina 44.

    *«% de respuestas que citan los pasajes adecuados (no solo cualquier
    doc)»* — que `arquitectura.html` identifica como **el misgrounded de
    Stanford con otro nombre**, y que §C2 mide en 17% (Lexis+) y 33%
    (Westlaw).

    Acá se chequea lo único chequeable sin un juez: **si el valor de una
    columna sustantiva tiene un número, ese número tiene que estar en el
    texto de alguna provisión que el campo cita**. Lo demás se cuenta
    aparte y no entra al denominador: un valor sin dígitos no es
    verificable así, y un valor de `SUBSTANTIVE` afuera tampoco.

    `[!]` **La tasa es un piso, y la diferencia tiene una causa medida.**
    De los 14 campos que no fundan —28 de 42 fundan— uno solo es un
    misgrounded de verdad
    —`'… no inferior a seis (6) meses'` citando `ANEXO_II:3:-`, cuyo texto
    es el encabezado del artículo y no dice seis meses— y los otros cuatro
    valores distintos fallan por la forma y no por el fundamento:

    - La hoja escribe `100%` y `50%` donde la norma dice *«con percepción
      íntegra de haberes»* y *«la mitad de la remuneración»*
      (`EPCAPP:62:-`). Es la misma afirmación en otra notación, y
      salvarla pide una tabla de sinónimos que no es mecánica.
    - La hoja escribe `un (1) año` y la norma *«un año»*. Leer el cardinal
      en palabras **no lo arregla**: medido, rescata **cero** de los 39
      chequeables que había al medirlo, porque «un/una» es el artículo
      indefinido y aceptarlo daría por fundado cualquier texto.
    - `if_exceeded` trae `(Código 246 e1)` adentro de la prosa: un número
      administrativo en una columna sustantiva.

    §M23 lo midió a mano antes de que fuera una métrica, y dio 24 de 34
    (71%) — entre el piso mecánico y lo que una lectura humana ve, que es
    exactamente donde tiene que caer.
    """

    checkable: int
    grounded: int
    administrative: int
    unverifiable: int

    def __add__(self, other: Cited) -> Cited:
        return Cited(
            self.checkable + other.checkable,
            self.grounded + other.grounded,
            self.administrative + other.administrative,
            self.unverifiable + other.unverifiable,
        )

    @property
    def rate(self) -> float:
        return self.grounded / self.checkable if self.checkable else 0.0


@dataclass(frozen=True)
class Abstained:
    """**Abstención correcta** de la lámina 44.

    *«Cuando no hay evidencia, ¿se niega apropiadamente?»*, y estaba en la
    materia desde la clase 1.

    `[!]` **El set derivado no la puede medir, y eso es el hallazgo.**
    §M22 verificó que **99 de 99 casos son contestables** —se construyen
    leyendo las aristas `grounded_in`, así que la hoja esperada cuelga de
    la provisión esperada por construcción— de modo que **toda** abstención
    sobre ese set es un fallo y la tasa correcta es cero de todas. Medirla
    de verdad pide casos que **no** se deban contestar, y los que existen
    son las preguntas fuera de dominio de §M22: ahí la tasa es 8 de 8.
    """

    abstentions: int
    unanswerable: int

    def __add__(self, other: Abstained) -> Abstained:
        return Abstained(
            self.abstentions + other.abstentions, self.unanswerable + other.unanswerable
        )

    @property
    def rate(self) -> float:
        """De lo que se abstuvo, cuánto no era contestable."""
        return self.unanswerable / self.abstentions if self.abstentions else 0.0


@dataclass(frozen=True)
class Contract:
    """**Formato/contrato** de la lámina 44.

    No es una convención de salida: es que `Ficha` **se niegue a
    construirse** cuando la respuesta no cumple. Sus validadores rechazan
    un campo sin soporte, un soporte que no nombra un nodo, una columna
    que no es del Manual, una columna contestada y sin contestar a la vez,
    y una ficha de un escalafón para un caso del otro.

    Así que la tasa no mide formato sino **cuántas veces el contrato
    frenó una respuesta**. Medido en §M28: con el filtro de escalafón
    puesto, 0 de 99; sin él, 11.

    El denominador son las fichas que se **pidieron**: un caso sin entrada
    en el grafo nunca llega a `fill`, y contarlo acá diría que el contrato
    rechazó algo que no vio.
    """

    built: int
    refused: int

    def __add__(self, other: Contract) -> Contract:
        return Contract(self.built + other.built, self.refused + other.refused)

    @property
    def asked(self) -> int:
        return self.built + self.refused

    @property
    def rate(self) -> float:
        return self.built / self.asked if self.asked else 0.0


@dataclass(frozen=True)
class Rubric:
    """Las cuatro, juntas, con el nombre que la lámina 44 les da."""

    coverage: Coverage
    cited: Cited
    abstained: Abstained
    contract: Contract


def folded(text: str) -> str:
    """El texto sin tildes y en minúsculas, para buscar un número en él."""
    stripped = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in stripped if unicodedata.category(c) != "Mn")


def coverage(graph: Graph, answer: Answer, sheet: str) -> Coverage:
    """Context Recall de una respuesta contra la hoja que le correspondía.

    De `resolved` y no de `exact`: la pregunta es si la columna quedó
    resuelta, y `exact` compara carácter por carácter, así que contaba
    como no resuelta la columna que dice lo mismo con otra tilde. Medido,
    43 de 56 diferencias son eso, y el número informado quedaba unos diez
    puntos por debajo de lo que la lámina 44 pide medir. La fidelidad
    carácter por carácter sigue informándose, en la fila de columnas.
    """
    got: Columns = columns(graph, answer, sheet)
    return Coverage(expected=got.expected, resolved=got.resolved)


def cited(answer: Answer, texts: dict[str, str]) -> Cited:
    """Citación correcta: cada número sustantivo, en lo que su campo cita.

    `texts` mapea nodo a su texto, y lo arma el llamador una vez — leer el
    corpus por campo serían miles de pasadas sobre 1.667 pasajes.
    """
    checkable = grounded = administrative = unverifiable = 0
    for name, field in answer.ficha.fields.items() if answer.ficha else ():
        numbers = set(DIGITS.findall(str(field.value)))
        if not numbers:
            unverifiable += 1
        elif name not in SUBSTANTIVE:
            administrative += 1
        else:
            checkable += 1
            said = folded(" ".join(texts.get(node, "") for node in field.support))
            grounded += all(number in said for number in numbers)
    return Cited(checkable, grounded, administrative, unverifiable)


def abstained(
    verdict: Verdict | None,
    graph: Graph,
    provision: str,
    sheet: str,
    *,
    can_be_answered: bool | None = None,
) -> Abstained:
    """Abstención correcta de un caso: si se abstuvo, si no era contestable.

    La abstención la define **la política** y no la ausencia de ficha: el
    plan dice que la ficha se muestra incluso cuando el veredicto es
    abstenerse (`answer.py:134-141`), así que lo que cuenta es
    `verdict.emits`.

    `[m]` **`can_be_answered` existe porque hay sets donde la respuesta no
    se deriva del grafo, y es la única forma de que esta métrica tenga
    denominador.** Caminar la clausura contesta *«¿la hoja esperada cuelga
    de la provisión esperada?»*, y eso **supone que el caso tiene una
    hoja esperada**: sobre el set derivado los 100 la tienen por
    construcción y la tasa es 0 de todas (§M22). Las 10 preguntas fuera de
    alcance de §M53 —sueldos, jubilación, concursos— no tienen hoja ni
    provisión: su no-contestabilidad la **declara el caso**, no el grafo.
    Pasarlas con dos cadenas vacías también daría «no contestable», pero
    por accidente —la clausura de la nada está vacía— y una métrica que
    depende de un accidente es la que se da vuelta cuando el accidente
    cambia.

    `[!]` **Y recibe el veredicto en vez de sacarlo de la `Answer`, porque
    sacarlo de ahí contaba otra cosa.** `flow.policy` recalcula con lo que
    dijo el Verificador y deja el de la `Answer` viejo en el mismo objeto;
    esta función leía ese. Medido sobre los 100: el producto **no emite en
    47 casos** y esto contaba **17** — los 30 de diferencia son los que
    frena la regla del juez. Era el defecto de `#82` sobreviviendo en una
    de las cuatro métricas que la consigna pide por nombre, y el tercer
    lugar donde los dos veredictos se confundieron (los otros dos:
    `scoring.asked_for` y el campo `policy` del barrido).
    """
    held = bool(verdict and not verdict.emits)
    can = (
        answerable(graph, provision, sheet) if can_be_answered is None else can_be_answered
    )
    return Abstained(abstentions=int(held), unanswerable=int(held and not can))


def contract(answer: Answer) -> Contract:
    """Formato/contrato de un caso: si `Ficha` se construyó o se negó."""
    refused = bool(answer.why and answer.why.startswith(REFUSED))
    return Contract(built=int(answer.ficha is not None), refused=int(refused))


def corpus_texts(records: list[dict], graph: Graph) -> dict[str, str]:
    """Nodo → su texto, para `cited`. Una pasada sobre el corpus.

    `[!]` **Concatena los pasajes que comparten nombre de nodo, y eso es
    un falso positivo esperando.** Medido: 59 nombres los comparten, 399
    pasajes en total, y `provision:Ley_14.473:168:-:reglamentacion` lo
    comparten 43. Si uno de esos fuera soporte de una ficha, `cited`
    contaría un número como fundado porque aparece en **otro** ítem que
    casualmente lleva el mismo nombre.

    Hoy no pasa —medido, **0 de los 59 existen en el grafo**, así que
    ninguna ficha puede citarlos— pero eso es una propiedad de los datos y
    no del código, y se vuelve alcanzable en cuanto el Estatuto entre al
    grafo, que es lo que §F lista como el próximo trabajo. Así que va la
    guarda, que es la misma que `ranking.text_of` ya tiene: lo que no se
    puede resolver se reporta, no se promedia en silencio.
    """
    texts: dict[str, str] = {}
    shared: set[str] = set()
    for record in records:
        if name := node_of(record):
            if name in texts:
                shared.add(name)
            texts[name] = texts.get(name, "") + " " + folded(record.get("text") or "")
    if colliding := sorted(shared & set(graph.nodes)):
        raise ValueError(
            f"{len(colliding)} nodos del grafo tienen más de un pasaje con su nombre "
            f"({colliding[:3]}), así que su texto quedaría concatenado y un número de "
            "otro pasaje contaría como fundado"
        )
    return texts


def rubric(rows: list[dict], *, right: str = HIT, key: str = "ficha") -> Rubric:
    """Las cuatro métricas plegadas sobre las filas de una corrida.

    Context Recall va **condicionado al veredicto**: una ficha de la
    licencia equivocada puede tener doce columnas exactas de otra
    licencia, así que promediarla con las correctas no mediría nada. Las
    otras tres van sobre todas las filas, porque su pregunta no depende de
    si la licencia era la buena.

    `key` dice **qué campo de la fila lleva el veredicto**, porque los dos
    arneses lo nombran distinto: el barrido escribe `ficha` con los
    veredictos de `scoring.VERDICTS` y el arnés a mano escribe `veredicto`
    con los de `real_cases`. Son dos taxonomías para el mismo producto
    —está anotado como deuda— y hasta que se unifiquen, forzar un nombre
    acá obligaría a una de las dos a mentir en su propia fila.
    """
    parts = [row["rubric"] for row in rows if "rubric" in row]
    if not parts:
        return Rubric(Coverage(0, 0), Cited(0, 0, 0, 0), Abstained(0, 0), Contract(0, 0))
    hit = [row["rubric"] for row in rows if "rubric" in row and row.get(key) == right]
    return Rubric(
        coverage=sum((Coverage(p["expected"], p["resolved"]) for p in hit), Coverage(0, 0)),
        cited=sum(
            (
                Cited(p["checkable"], p["grounded"], p["administrative"], p["unverifiable"])
                for p in parts
            ),
            Cited(0, 0, 0, 0),
        ),
        abstained=sum(
            (Abstained(p["abstentions"], p["unanswerable"]) for p in parts),
            Abstained(0, 0),
        ),
        contract=sum((Contract(p["built"], p["refused"]) for p in parts), Contract(0, 0)),
    )


def parts_of(
    graph: Graph,
    answer: Answer,
    texts: dict[str, str],
    expects: dict,
    verdict: Verdict | None = None,
    can_be_answered: bool | None = None,
) -> dict[str, int]:
    """Lo que una fila guarda para que `rubric` pueda plegarla.

    Enteros y no dataclases porque la fila se serializa a JSONL, y el
    pliegue reconstruye. Vive acá y no en `scripts/` por la regla 9: lo
    que una medición usa para decidir no vive en un script.

    `verdict` es **el que el producto muestra** —`state.verdict`, después
    del Verificador— y por omisión cae al de la `Answer`, que es el de
    antes. El default existe para los llamadores que no corren el
    recorrido entero; el barrido pasa el bueno y por eso su «Abstención
    correcta» dejó de contar 17 donde el producto se abstiene 47.
    """
    cov = coverage(graph, answer, expects["sheet"])
    cit = cited(answer, texts)
    abs_ = abstained(
        verdict if verdict is not None else answer.verdict,
        graph,
        expects["provision"],
        expects["sheet"],
        can_be_answered=can_be_answered,
    )
    con = contract(answer)
    return {
        "expected": cov.expected,
        "resolved": cov.resolved,
        "checkable": cit.checkable,
        "grounded": cit.grounded,
        "administrative": cit.administrative,
        "unverifiable": cit.unverifiable,
        "abstentions": abs_.abstentions,
        "unanswerable": abs_.unanswerable,
        "built": con.built,
        "refused": con.refused,
    }
