"""Volver provisiones el texto cosechado que hoy es sólo una página.

`[!]` **El recuperador ya encuentra las normas correctas y el sistema las
tira.** Medido con «una maestra tuvo un bebé», filtrando por escalafón
docente, los cinco primeros pasajes de la ventana son:

    1. Ley 2622          la ley vigente de maternidad docente
    2. Decreto 2048/22   reproducción médicamente asistida
    3. Res. 1728/15      reserva con sueldo por maternidad
    4. Decreto 2907/83   el reglamentario de la ley derogada

El puesto 1 es exactamente lo que había que encontrar. Pero esas cuatro
son **páginas cosechadas sin artículo**, así que `node_of` devuelve `None`
para las cuatro, la clausura no puede arrancar desde ninguna, y el
recorrido las descarta y se va caminando a `FRANQUICIA POR CAMBIO DE
FUNCIONES`. **El cuello no era recuperar: era que 744 registros no pueden
ser nodos.**

`[v]` **Y lo que esa ley dice es el hallazgo del proyecto.** La hoja
docente de maternidad del Manual tabula «PIAR Noventa (90) días» y se
funda en `Ley 1492 Dto. 2907/83`, de 1983. La `Ley 2622`, del 6 de
noviembre de 2008, dice en su **Artículo 8°: «Derógase la Ley 1492»**, y
en el 2° concede **ciento veinte (120) días**. El Manual está superado en
treinta días, y el corpus tenía la prueba desde que se cosechó.

**Por qué una lista declarada y no las 53 normas que tienen artículos.**
Medido sobre `cosechadas.json`: de las **81** normas, **53** traen tres o
más artículos que `ARTICLE_RE` reconoce, y una sola de ellas —`Ley
14473`, el Estatuto del Docente— da **727 coincidencias** sobre 549.344
caracteres. Parsearlas todas son cientos de nodos nuevos de una vez, sin
medir cuál aporta y cuál ensucia. La lista crece de a una, con su
corrida, que es como este proyecto aceptó todo lo demás.

`[!]` **Dos de esos números decían otra cosa y el párrafo empezaba con
«Medido».** Decía 49 donde son 53, y «184 artículos» para la `Ley 14473`,
que es lo que la ley **tiene** y no lo que el detector **encuentra** —son
727, porque el texto cita artículos además de abrirlos—. Los escribí de
memoria debajo de una palabra que promete lo contrario. El 727 además
sostiene mejor el argumento que el 184.
"""

from __future__ import annotations

import re

from rag.ingestion.record import Record

#: Las normas cosechadas que se vuelven provisiones, y por qué cada una.
#: Crece de a una y con su medición — no es una lista de deseos.
ARTICULATED = {
    "Ley 2622": "deroga la Ley 1492, en la que se funda la hoja docente de maternidad",
}

#: Cómo abre un artículo en el texto cosechado. El grado vuelve del
#: escaneo como `°`, `º`, `%`, `*` o nada, igual que en el Régimen, y el
#: número puede llevar punto. **Con `\b` adelante** para no partir
#: «subartículo» ni la palabra dentro de una cita.
ARTICLE_RE = re.compile(r"\bArt[íi]culo\s*(\d{1,3})\s*[°ºo*%.\-]*\s*", re.IGNORECASE)

#: Un inciso dentro del cuerpo de un artículo: `a)`, `b)`, `ll)`. Pide que
#: lo preceda un espacio o un punto para no cortar en `1)` de una
#: enumeración numérica ni dentro de «(2) períodos».
#:
#: `[!]` **Y lo que desambigua `ll)` de `l)` es el paréntesis, no el orden
#: de la alternativa.** Esto decía que `ll` va primero «porque si no, `l`
#: gana», y una corrida de mutación lo desmintió: invertirla a
#: `([a-z]|ll)` no rompe ningún test, porque `[a-z]` casa la primera `l`,
#: el `\)` no encuentra su paréntesis y el motor retrocede a `ll` igual.
#: Medido sobre «k) Uno. ll) Otro. l) Tres.», las dos formas devuelven
#: `['k', 'll', 'l']`. El `ll` se deja adelante porque es más claro de
#: leer, y no porque sostenga nada.
INCISO_RE = re.compile(r"(?:(?<=\s)|(?<=^))(ll|[a-z])\)\s+", re.IGNORECASE)

#: Lo que el pie de página del Diario de Sesiones deja pegado al final del
#: último artículo de cada página. Se saca porque si no entra al texto de
#: una provisión y la cita queda con un mail adentro.
TAIL_RE = re.compile(
    r"\s*(Editado en Direcci[óo]n de Diario de Sesiones.*|"
    r"DADA en la Sala de Sesiones.*|[-\s]{10,}.*)$",
    re.IGNORECASE | re.DOTALL,
)


def stitched(records: list[dict]) -> tuple[str, list[tuple[int, dict]]]:
    """El texto de una norma en orden de página, y dónde empieza cada una.

    Las páginas se unen porque un artículo puede empezar en una y
    terminar en la siguiente — pasa con el `Artículo 6°` de la Ley 2622,
    que cierra con el pie de página en el medio.

    `[!]` **Y las marcas no son decoración: sin ellas la cita apunta a la
    página equivocada.** Medido en la Ley 2622: los artículos 1° a 6°
    están en la página 1 y el 7° al 10° en la **2**, así que estampar a
    los doce la página del primer registro manda el `Artículo 8°` —la
    derogación de la Ley 1492, que es el hallazgo— a `#page=1`, donde no
    está. Un `link` que abre la página equivocada es una cita falsa que
    nada chequea, porque el PDF existe y la página también.
    """
    ordered = sorted(records, key=lambda r: int(r.get("pdf_page") or 0))
    pieces: list[str] = []
    marks: list[tuple[int, dict]] = []
    at = 0
    for record in ordered:
        text = " ".join(str(record.get("text") or "").split())
        if not text:
            continue
        marks.append((at, record))
        pieces.append(text)
        at += len(text) + 1  # el espacio con que se unen
    return " ".join(pieces), marks


def flattened(records: list[dict]) -> str:
    """Sólo el texto de `stitched`, para quien no necesita las marcas."""
    return stitched(records)[0]


def page_at(position: int, marks: list[tuple[int, dict]]) -> dict:
    """El registro cosechado en cuyo texto cae esa posición.

    El último que empieza antes, que es la página donde el artículo
    **abre**. Un artículo que cruza de página se cita por donde empieza:
    es donde el lector lo va a encontrar al abrir el link.
    """
    found = marks[0][1]
    for start, record in marks:
        if start > position:
            break
        found = record
    return found


def _incisos(body: str) -> list[tuple[str | None, str]]:
    """El cuerpo de un artículo partido en sus incisos, o entero si no tiene.

    El encabezado —lo que va antes del primer inciso— se conserva pegado
    al primero y no se tira: en el `Artículo 6°` ese encabezado es «Toda
    madre de lactante tendrá derecho a optar por», que es lo que vuelve
    legibles los tres incisos.
    """
    found = list(INCISO_RE.finditer(body))
    if len(found) < 2:
        return [(None, body.strip())]
    head = body[: found[0].start()].strip()
    pieces: list[tuple[str | None, str]] = []
    for i, match in enumerate(found):
        ends = found[i + 1].start() if i + 1 < len(found) else len(body)
        letter = match.group(1).lower()
        text = body[match.end() : ends].strip()
        whole = f"{head} {letter}) {text}".strip() if i == 0 else f"{letter}) {text}"
        pieces.append((letter, whole))
    return pieces


def provisions_of(records: list[dict]) -> list[Record]:
    """Las provisiones de una norma cosechada, una por artículo o inciso.

    Devuelve `Record` y no diccionarios, que es lo que hacen los otros
    tres parsers (`regimen.to_records`, `epcapp`, `estatuto`): el modelo
    **deriva** la cita, el link y la página impresa de la fuente y el
    número de página, así que armarlos a mano acá sería una cuarta copia
    de dos líneas que ya se desincronizaron una vez. Y valida: un texto
    en blanco o un artículo cero no llegan al disco.

    Devuelve `[]` cuando el texto no tiene artículos reconocibles, que es
    un resultado y no un error: la mayoría de lo cosechado son páginas de
    tabla o de índice y no articulado.

    `[!]` **Un artículo repetido se queda con el primero.** La Ley 2622 no
    los repite, pero el `Decreto 2907/83` sí —su `Artículo 1°` aparece dos
    veces, una como artículo propio y otra como reglamentación del
    artículo 1 de la ley— y quedarse con el último dejaría la provisión
    con el texto equivocado sin que nada avise.
    """
    if not records:
        return []
    source = records[0].get("source") or {}
    norm = str(records[0].get("norm") or source.get("norm") or "")
    whole, marks = stitched(records)
    cuts = list(ARTICLE_RE.finditer(whole))
    if not cuts or not marks:
        return []

    out: list[Record] = []
    seen: set[tuple[int, str | None]] = set()
    for i, cut in enumerate(cuts):
        ends = cuts[i + 1].start() if i + 1 < len(cuts) else len(whole)
        article = int(cut.group(1))
        body = TAIL_RE.sub("", whole[cut.end() : ends]).strip()
        if not body:
            continue
        page = page_at(cut.start(), marks)
        for inciso, text in _incisos(body):
            if (article, inciso) in seen:
                continue
            seen.add((article, inciso))
            out.append(
                Record(
                    source=source,
                    pdf_page=page["pdf_page"],
                    norm=norm,
                    topic=page.get("topic"),
                    escalafon=page.get("escalafon"),
                    article=article,
                    inciso=inciso,
                    nature="norma",
                    text=text,
                    regulation_status="unpaired",
                )
            )
    return out


def parse_harvested(harvested: list[dict]) -> list[Record]:
    """Las provisiones de las normas que `ARTICULATED` declara, y nada más.

    Agrupa por norma y no por documento: una ley puede venir en varias
    páginas cosechadas y un documento puede traer más de una norma.
    """
    by_norm: dict[str, list[dict]] = {}
    for record in harvested:
        norm = str(record.get("norm") or "")
        if norm in ARTICULATED:
            by_norm.setdefault(norm, []).append(record)
    return [
        provision
        for norm in sorted(by_norm)
        for provision in provisions_of(by_norm[norm])
    ]
