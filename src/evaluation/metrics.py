"""The IR metrics of the Teoría 1 rubric, as the cátedra computes them.

`precision_at_k`, `recall_at_k`, `ndcg_at_k` and `mrr` are **copied from**
`Teoria1/Codigo/RAG/raglib/metrics.py` rather than reimplemented, and that is
a decision §M11 paid for: it kept its own BM25 and the tokeniser handicap
stayed hidden for a week, because a measurement of a reimplementation
measures the reimplementation. Here it matters more — these four numbers are
what the rubric asks for by name, so they have to be the rubric's own
arithmetic and not ours.

`hit_rate_at_k` is not in that file. Lámina 44 names it separately —
«Hit rate@k: % de queries con ≥1 pasaje válido en top-k» — and with a
single relevant passage per case it coincides with recall; with more than
one it does not, which is why both are reported.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass


def precision_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return 0.0 if k == 0 else sum(d in relevant for d in ranked[:k]) / k


def recall_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    return 0.0 if not relevant else sum(d in relevant for d in ranked[:k]) / len(relevant)


def ndcg_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    gain = sum(
        (1.0 if d in relevant else 0.0) / math.log2(i + 2) for i, d in enumerate(ranked[:k])
    )
    ideal = sum(1.0 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return 0.0 if ideal == 0 else gain / ideal


def mrr(ranked: list[str], relevant: set[str]) -> float:
    for position, found in enumerate(ranked, start=1):
        if found in relevant:
            return 1.0 / position
    return 0.0


def hit_rate_at_k(ranked: list[str], relevant: set[str], k: int) -> float:
    """Whether **any** relevant passage made the top k. Lámina 44's own."""
    return float(bool(relevant) and any(d in relevant for d in ranked[:k]))


def interval(hits: int, cases: int, z: float = 1.96) -> tuple[float, float]:
    """El intervalo de confianza del 95% de una proporción, de Wilson.

    **Nuestro, no de `raglib`**, y está acá porque es lo que convierte un
    número en una medición: `30 de 60` es `50%` y también `[38%, 62%]`, y
    sin el intervalo el informe afirma una precisión que el tamaño del set
    no sostiene.

    `[m]` **Y dice dónde el set a mano es chico de verdad.** Sobre sus 60
    casos una tasa del 50% lleva ±12 puntos; las celdas que importan son
    peores: las 6 conversaciones dan ±30 y las 10 preguntas fuera de
    alcance ±25. Ahí el número no se puede leer como número — se reporta
    la lista— y es la razón por la que crecer esas dos celdas vale más que
    crecer el total: para bajar el total a ±6 puntos harían falta 240
    casos y cada decisión costaría 50 minutos de corrida en vez de 12.
    De Wilson y no la normal simple, que con estas cuentas chicas se
    rompe: `9 de 10` le da un límite superior de **1,086**, una
    probabilidad mayor que uno.

    **Lo que este intervalo no cubre**: las preguntas las escribimos
    nosotros, así que esto acota el error de muestreo y **no** el sesgo de
    selección. El campo `solapamiento` mide una parte de ese sesgo —que la
    pregunta no copie el título— y nada mide si las situaciones elegidas
    son las que un directivo pregunta.

    **Y no se aplica a comparar dos corridas del mismo set**: ahí las
    preguntas son las mismas y el sistema es determinista (§M51 lo midió
    byte a byte), así que un +2 es un +2 y este intervalo no lo toca. Es
    la diferencia entre «¿mejoró el sistema?» y «¿cuánto contesta bien?».
    """
    if cases <= 0:
        return (0.0, 0.0)
    rate = hits / cases
    spread = 1 + z * z / cases
    middle = (rate + z * z / (2 * cases)) / spread
    half = z * math.sqrt(rate * (1 - rate) / cases + z * z / (4 * cases * cases)) / spread
    return (max(0.0, middle - half), min(1.0, middle + half))


def paired(before: list[bool], after: list[bool]) -> tuple[int, int, float]:
    """Gana, pierde, y el `p` exacto de McNemar sobre los **mismos** casos.

    **Es la convención que un paper usa para comparar dos sistemas sobre
    las mismas consultas**, y la que a este proyecto le faltaba: `+5 de
    60` es una diferencia de punto, no una afirmación sobre la población.
    Lo que importa son los **pares discordantes** —los casos donde los dos
    sistemas no coinciden— porque los 53 que coinciden no informan nada
    sobre cuál es mejor.

    `[m]` **Y el primer número que produjo es incómodo, así que va
    escrito**: multi-query (§M56) gana 6 y pierde 1, siete discordantes,
    **p = 0,125**. Por la convención de 0,05 **la mejora no es
    significativa**, y con 60 casos no podía serlo salvo barriendo: con
    siete discordantes el `p` más chico alcanzable es 0,016, y hace falta
    7-0 para llegar.

    **Eso no invalida la decisión, y conviene no confundir las dos
    preguntas.** La regla de §M52 decide *«acepto este cambio en este
    sistema»* sobre casos fijos y un sistema determinista (§M51 lo midió
    byte a byte); el `p` contesta *«esta diferencia se generaliza a las
    preguntas que un directivo haría»*, y para eso 60 casos alcanzan para
    ±12 puntos y no más (`interval`). Las dos se reportan juntas: el
    cambio se acepta y la generalización queda declarada como lo que es.

    Exacto y no la aproximación chi-cuadrado: con siete discordantes la
    corrección de continuidad es más supuesto que cuenta.
    """
    if len(before) != len(after):
        raise ValueError(
            f"{len(before)} casos contra {len(after)}: un test apareado pide los mismos"
        )
    wins = sum(1 for was, now in zip(before, after, strict=True) if now and not was)
    losses = sum(1 for was, now in zip(before, after, strict=True) if was and not now)
    discordant = wins + losses
    if not discordant:
        return (0, 0, 1.0)
    tail = sum(math.comb(discordant, k) for k in range(min(wins, losses) + 1))
    return (wins, losses, min(1.0, 2 * tail / 2**discordant))


def said(hits: int, cases: int) -> str:
    """`30/60 50% [38-62%]`, que es la forma en que un número se reporta."""
    if cases <= 0:
        return f"{hits}/{cases} —"
    low, high = interval(hits, cases)
    return f"{hits}/{cases} {hits / cases:.0%} [{low * 100:.0f}-{high:.0%}]"


#: El corte al que reportan las mediciones §M: cuántos casos caen en los
#: primeros diez. **No es el punto de operación** — eso es
#: `answer.CONSIDERED`, que §M19 fijó en 5 midiendo fichas equivocadas y
#: no posiciones. Son dos preguntas distintas y confundirlas es el error
#: que §M19 encontró: un corte de reporte sobre el ranking no dice cuál
#: pasaje entra primero a la clausura.
REPORTED_AT = 10


def place(order: list[int], wanted: set[int]) -> int | None:
    """Dónde cae el primer pasaje que contesta, en base 1, o `None`.

    La base de MRR —que es `1 / place`— y lo que las §M reportan como
    «dentro de los diez». Vivía en `M11` y la importaban tres scripts más.
    """
    for position, i in enumerate(order, start=1):
        if i in wanted:
            return position
    return None


@dataclass(frozen=True)
class Means:
    """Los promedios de una forma de pregunta, con su población.

    `cases` no es decorativo: con seis conversaciones un promedio lleva
    ±30 puntos (`interval`), así que la fila sin su `n` no se puede leer.
    """

    form: str
    cases: int
    recall: tuple[float, ...]
    ndcg: tuple[float, ...]
    mrr: float


#: Cómo se llama la fila que junta todas las formas. Una constante porque
#: la tabla la imprime y los tests la buscan, y un literal en dos lugares
#: es una fila que desaparece del informe al renombrarla en uno solo.
EVERY = "TOTAL"


def means_by_form(rows: list[dict], cuts: Sequence[int]) -> list[Means]:
    """Cada forma de pregunta promediada, y el total al final.

    **Vivía dentro de `scripts/sweep.py`**, que es el archivo que arma los
    titulares del informe y que `grep -rn "from scripts" tests/` mostraba
    sin un solo test. La regla 9 lo dice al revés de como estaba: lo que
    una medición usa para decidir vive en `src/evaluation/` y lleva
    tests; `scripts/` llama y tabula.

    Separado **por forma** porque §M11 midió que las muestras fáciles y
    las difíciles miden tareas distintas, y el set lo heredó: la forma
    «por título» comparte el 88% de sus palabras con la respuesta y la
    «por documento» el 24%. Un promedio solo las taparía — y por eso la
    fila `TOTAL` va **además** de las otras y no en su lugar.

    Una forma sin casos no sale: una fila de ceros se lee como un
    resultado y es una ausencia.
    """
    formas = sorted({row["form"] for row in rows})
    salida: list[Means] = []
    for form in [*formas, EVERY]:
        group = rows if form == EVERY else [r for r in rows if r["form"] == form]
        if not group:
            continue
        salida.append(
            Means(
                form=form,
                cases=len(group),
                recall=tuple(statistics.mean(r[f"recall@{k}"] for r in group) for k in cuts),
                ndcg=tuple(statistics.mean(r[f"ndcg@{k}"] for r in group) for k in cuts),
                mrr=statistics.mean(r["mrr"] for r in group),
            )
        )
    return salida


@dataclass(frozen=True)
class Context:
    """Cuánto contexto entrega un brazo por consulta, y en qué unidades.

    `[!]` **Esta es la cuenta del titular de §M32** —«la mitad del
    contexto a igual recall»— y se calculaba con un `statistics.mean`
    dentro de `scripts/sweep.py`, el archivo sin un solo test. Es
    exactamente la regla 9 al revés: lo que decide vive en `src/` y lleva
    tests.

    **Y no se llama `delivered`**, aunque es lo que hace: ese nombre ya
    es de `evaluation.ranking.delivered`, que mapea pasaje → caracteres y
    es *la fuente* de esta cuenta. Dos cosas distintas con un nombre es el
    `derived()` duplicado, y acá se habría visto como un import que
    sombrea al otro en `scripts/sweep.py`, que importa los dos.

    `nodes` va aparte de `chars` y no sumado: un nodo del grafo no es un
    pasaje del corpus y su contenido no son caracteres, así que meterlo
    en la misma cuenta compararía cosas distintas a igual `k`. El script
    lo imprimía en dos líneas por esa razón y la distinción se conserva
    acá, donde se puede testear.
    """

    chars: tuple[float, ...]
    nodes: int


def context_delivered(rows: list[dict], cuts: Sequence[int]) -> Context | None:
    """El contexto medio por consulta a cada corte, o `None` si no se midió.

    `None` y no ceros: un brazo que no instrumentó `chars@k` no entregó
    cero caracteres, no se sabe cuántos entregó. Una tupla de ceros se
    lee como «entrega nada», que es un resultado, y es una ausencia —
    el mismo criterio con que `means_by_form` omite la forma sin casos.

    Las filas a las que les falta el corte **no promedian con cero**: se
    promedia sobre las que lo tienen y eso cambia el denominador, así que
    se exige que el corte esté en todas o en ninguna. Media medición es
    el modo de falla que §M32 no podría ver.
    """
    if not rows or not any(f"chars@{k}" in row for k in cuts for row in rows):
        return None
    chars: list[float] = []
    for k in cuts:
        tienen = [row for row in rows if f"chars@{k}" in row]
        if not tienen:
            return None
        if len(tienen) != len(rows):
            raise ValueError(
                f"chars@{k} está en {len(tienen)} de {len(rows)} filas: "
                "promediar sobre las que lo tienen mide otro denominador"
            )
        chars.append(statistics.mean(row[f"chars@{k}"] for row in tienen))
    return Context(
        chars=tuple(chars),
        nodes=sum(row.get(f"nodes@{max(cuts)}", 0) for row in rows),
    )


@dataclass(frozen=True)
class Exactness:
    """Las columnas de una ficha contra la hoja patrón, sobre una población.

    `rate` es `None` y no cero cuando no se esperaba ninguna columna:
    cero sobre cero no es 0% de acierto, es que no hubo nada que acertar.
    Imprimir 0% ahí fue lo que el script hacía —`if esperado else 0`— y
    se lee como un fracaso que no ocurrió.
    """

    cases: int
    exact: int
    #: Las que coinciden al plegar: el numerador de Context Recall. Va al
    #: lado de `exact` y no en su lugar, porque la brecha entre las dos
    #: **es** cuánto de lo que difiere es la grafía del escáner del 95.
    resolved: int
    expected: int
    answered: int
    differs: int
    missing: int
    blank: int

    @property
    def rate(self) -> float | None:
        return self.exact / self.expected if self.expected else None


def exactness(rows: list[dict]) -> Exactness:
    """Las columnas sumadas sobre las filas que las traen.

    Se llama una vez por población —las que aciertan y todas—, y el
    condicionamiento lo decide quien llama: una ficha de la licencia
    equivocada puede tener doce columnas exactas **de otra licencia**,
    así que el promedio sobre todas no significa lo mismo que sobre las
    que aciertan. Las dos se reportan y ninguna reemplaza a la otra.
    """
    cols = [row["columns"] for row in rows if "columns" in row]
    return Exactness(
        cases=len(cols),
        exact=sum(c["exact"] for c in cols),
        # `.get` y no `[...]`: las corridas guardadas antes de que este
        # campo existiera no lo traen, y leerlas tiene que seguir siendo
        # posible. Cero es la verdad ahí: no se midió lo resuelto.
        resolved=sum(c.get("resolved", 0) for c in cols),
        expected=sum(c["expected"] for c in cols),
        answered=sum(c["answered"] for c in cols),
        differs=sum(c["differs"] for c in cols),
        missing=sum(c["missing"] for c in cols),
        blank=sum(1 for c in cols if c["answered"] == 0),
    )
