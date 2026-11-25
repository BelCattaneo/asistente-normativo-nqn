"""Cómo se nombra un pasaje y cuáles son los relevantes de un caso.

Vive acá y no en `scripts/sweep.py`, donde estaba, por la regla 9: esto
**decide** el denominador de Recall@k, nDCG y MRR de los cuatro brazos, y
lo que decide una medición lleva tests. Medido antes de moverlo:
`scripts/` tenía 357 líneas y cero tests (`grep -rn "from scripts" tests/`
no devolvía nada), y todos los errores de medición del proyecto vivían
ahí.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from kg.build import node_of


def passage_ids(records: list[dict]) -> list[str]:
    """Un nombre **único** por pasaje, para que los rankings se comparen.

    El nodo del grafo cuando lo identifica sin ambigüedad, y `capa:posición`
    cuando no. Las dos mitades de esa condición hacen falta:

    El nodo, porque el brazo D inyecta nombres de nodo en su ranking y tienen
    que coincidir con el conjunto relevante.

    Y la posición, porque **el nombre de nodo no siempre es único**: medido,
    399 de los 1.667 pasajes comparten uno con otro, todos del Estatuto, y
    `provision:Ley_14.473:168:-:reglamentacion` lo comparten **43** — esa
    reglamentación son 43 ítems numerados y `provision_id` no tiene lugar
    para el ítem.
    """
    names = [node_of(record) for record in records]
    once = {name for name in names if name and names.count(name) == 1}
    return [
        name if name in once else f"{record['corpus']}:{position}"
        for position, (record, name) in enumerate(zip(records, names, strict=True))
    ]


def relevant_for(records: list[dict], names: list[str], provision: str) -> set[str]:
    """Los pasajes que **son** la provisión que el caso espera.

    Hoy no hay colisión en el conjunto relevante —los objetivos del set son
    provisiones del Régimen y del EPCAPP— pero eso es una propiedad de los
    datos de hoy y no del código, y mordería en cuanto el Estatuto entre al
    grafo, que es lo que §F lista como el próximo trabajo. Así que es una
    **guarda que dispara** y no la línea de docstring que era: un pasaje
    relevante nombrado por posición no lo puede nombrar el brazo del grafo,
    y el recall daría cero sin que nada esté mal.

    Un objetivo que **no está en el corpus** no es una colisión: devuelve
    vacío, y el reporte lo cuenta aparte en vez de como un cero (regla 10).
    """
    at = [i for i, record in enumerate(records) if node_of(record) == provision]
    if collided := sorted({names[i] for i in at if names[i] != provision}):
        raise ValueError(
            f"{provision} comparte nombre de nodo con otro pasaje, así que su conjunto "
            f"relevante quedó nombrado por posición ({collided}): el brazo del grafo "
            "nombra nodos y no podría acertarle ninguno, y el recall diría cero"
        )
    return {names[i] for i in at}


# ----- la relevancia por texto, que es la que compara los brazos --------
#
# `relevant_for` nombra el pasaje relevante por su **nodo**, y eso solo
# existe en las capas parseadas. El brazo B recupera páginas crudas, que
# no tienen artículo y por lo tanto no tienen nodo: medirlo con la
# relevancia por nodo le daría cero en todos los casos y la tesis quedaría
# «probada» por construcción.
#
# Y las páginas no se pueden cruzar por número de página: medido, el
# corpus tiene **dos escaneos distintos del mismo decreto bajo el mismo
# nombre de archivo** —`data/raw/` tiene 66 páginas y 400 KB,
# `data/raw/rrhh/` tiene 71 y 684 KB—, idénticos hasta la página 5 y
# repaginados después. El número de página no es una coordenada
# compartida.
#
# Lo que sí lo es: **el texto**. Un ítem es relevante si contiene la
# provisión que el caso espera, y «contiene» se mide en 5-gramas de
# palabra, que sobreviven al reflujo de columnas y no se pueden acertar
# por azar como el solapamiento de palabras sueltas.

#: El largo del n-grama. Cinco palabras seguidas no coinciden por
#: casualidad entre dos textos distintos, y es corto como para sobrevivir
#: a un salto de línea que el escaneo puso en otro lugar.
SHINGLE = 5

#: Cuánto de la provisión tiene que contener un ítem para ser el que la
#: responde. **Medido, y el nivel no está en un borde**: al 50% hay
#: exactamente un ítem relevante por caso en las capas parseadas, los 100
#: de 100; al 60% quedan 15 casos sin ningún ítem relevante; y al 40%
#: empiezan a entrar los vecinos —la provisión y su reglamentación se
#: hacen eco— y 5 casos pasan a tener dos.
#:
#: `[!]` **En la capa cruda no es uno por caso: son 5 los que tienen dos
#: páginas**, porque la provisión cae sobre un salto de página y las dos
#: la contienen a medias. Recall@k entonces le da 0,5 al brazo que
#: recupera una sola, **aunque esa página conteste** — o sea que castiga
#: al brazo crudo en la dirección que favorece la conclusión de §M32.
#: Medido, son 1-2 puntos: `hit@k`, que no penaliza la provisión partida,
#: da 0,51/0,55/0,73 contra 0,49/0,54/0,72 de recall. Los dos se reportan.
#:
#: Además la mejor página le saca al segundo lugar un margen que **nunca
#: baja de 11%** (mediana 69%), así que el máximo no es un empate.
#:
#: `[v]` **Y reproduce la relevancia por nodo en los 100 casos.** Las dos
#: no comparten punto ciego: una sale de los metadatos del parseo y la
#: otra del texto. Coincidir en 100 de 100 es lo que hace creíble usarla
#: donde la otra no llega. Revalidado sobre el set regenerado de §M33: la
#: primera comprobación se hizo sobre el de 99 y no se había rehecho.
ENOUGH = 0.5


def words(text: str) -> list[str]:
    """El texto como lista de palabras, sin el espaciado que el PDF pone."""
    return re.sub(r"\s+", " ", (text or "")).strip().lower().split()


def shingles(text: str, n: int = SHINGLE) -> set[tuple[str, ...]]:
    """Los n-gramas de palabra de un texto, como conjunto."""
    seen = words(text)
    return {tuple(seen[i : i + n]) for i in range(len(seen) - n + 1)}


def containment(target: set[tuple[str, ...]], candidate: set[tuple[str, ...]]) -> float:
    """Qué fracción de `target` está dentro de `candidate`.

    Contención y no Jaccard: una página de 2.000 caracteres que contiene
    una provisión de 450 la contiene **entera**, y Jaccard la castigaría
    por el resto de la página, que es justamente lo que el brazo B tiene
    y el C no.
    """
    return len(target & candidate) / len(target) if target else 0.0


def relevant_by_text(
    records: list[dict],
    names: list[str],
    target: str,
    *,
    allowed: Callable[[dict], bool] | None = None,
    enough: float = ENOUGH,
) -> set[str]:
    """Los ítems que **contienen** la provisión esperada, dentro de un brazo.

    `allowed` es el filtro del brazo, y la relevancia se calcula adentro
    de lo que el brazo podía devolver: un pasaje que el brazo no ve no es
    un relevante que no encontró. Sin eso, Recall@k mediría dos cosas
    distintas en cada brazo y la comparación no significaría nada.
    """
    wanted = shingles(target)
    if not wanted:
        raise ValueError(
            f"el texto objetivo tiene menos de {SHINGLE} palabras, así que no hay "
            "n-grama con el que buscarlo y el conjunto relevante sería vacío"
        )
    return {
        names[i]
        for i, record in enumerate(records)
        if (allowed is None or allowed(record))
        and containment(wanted, shingles(record["text"])) >= enough
    }


def text_of(records: list[dict], node: str) -> str:
    """El texto del pasaje que **es** ese nodo, para buscarlo en otra capa.

    Se busca y no se construye (regla 3): el objetivo de un caso es un
    nombre de nodo, y el texto con el que hay que ir a buscarlo a la capa
    cruda lo tiene el corpus.

    Y lanza en los dos modos de falla, porque los dos son silenciosos. Que
    el nodo no esté daría un conjunto relevante vacío, que lee igual que
    «el brazo no encontró nada». Y que **dos pasajes compartan el nodo con
    textos distintos** —399 de los 1.667 comparten nombre, los 43 ítems de
    `provision:Ley_14.473:168:-:reglamentacion` entre ellos— dejaría que la
    elección de cuál texto usar decida el resultado.
    """
    found = [record["text"] for record in records if node_of(record) == node]
    if not found:
        raise ValueError(f"{node} no está en el corpus: no hay texto con el que buscarlo")
    if len({" ".join(words(text)) for text in found}) > 1:
        raise ValueError(
            f"{node} nombra {len(found)} pasajes con textos distintos, así que cuál se "
            "use para buscar decidiría el conjunto relevante"
        )
    return found[0]


def delivered(records: list[dict], names: list[str]) -> dict[str, int]:
    """Nombre de pasaje → cuántos caracteres entrega.

    Hace falta porque **los brazos no entregan la misma unidad**. Medido
    sobre el corpus: un pasaje parseado son 657 caracteres y una página
    cruda 2.096, así que a igual `k` el brazo crudo devuelve 3,2 veces más
    texto. Recall@20 contra Recall@20 compara un brazo que entrega 42 KB
    con uno que entrega 13 KB y llama empate a lo que no lo es.

    El presupuesto que un generador tiene es de contexto, no de ítems, así
    que la comparación que significa algo es recall **a igual cantidad de
    caracteres**.

    Depende de que `names` no repita, que es lo que `passage_ids`
    garantiza. La primera versión de esto lo daba por hecho con un
    `setdefault` —un pasaje repetido habría quedado con el largo del
    primero y nadie se habría enterado—, y el test que lo cubría pasaba
    por la razón equivocada: con `passage_ids` delante, dos registros del
    mismo nodo ya salen con nombres distintos, así que la rama no se
    ejecutaba nunca. Ahora es una guarda.
    """
    sizes = {
        name: len(record["text"] or "")
        for name, record in zip(names, records, strict=True)
    }
    if len(sizes) != len(names):
        raise ValueError(
            f"{len(names) - len(sizes)} pasajes comparten nombre, así que el contexto "
            "entregado quedaría contado una sola vez y los brazos no serían comparables"
        )
    return sizes
