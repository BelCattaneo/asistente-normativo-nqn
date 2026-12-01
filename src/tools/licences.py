"""What the norm computes, computed and not generated.

The rubric asks for deterministic tools, and the reason is the one §C2
measures: a model that *writes* «veinticinco días» is right until it is
not, and nothing in the answer says which time it is. A function that
reads the tiers off the article is either right or raises.

**Y la licencia ordinaria se rige por dos normas distintas, no una.** El
plan de la épica ④ especificaba una sola tool —«`calcular_dias_licencia()`
· Art. 3° inc. a) · 20/25/30/35 días corridos según antigüedad»— que es la
regla del escalafón **Docente**. El escalafón **General** se rige por el
`Art. 53°` del EPCAPP, y difiere en todo lo que importa:

                      Docente (Anexo II 3°a)   General (EPCAPP 53°)
    tramos            4                        5
    días              20 · 25 · 30 · 35        10 · 15 · 20 · 25 · 30
    unidad            **corridos**             **laborales**
    elegibilidad      año calendario siguiente  más de 6 meses

Diez días laborales no son diez corridos, así que una tool que devuelva un
número sin su unidad y sin su escalafón es la falla que §M16 y
`Ficha.answered_for` existen para impedir, cometida en la capa que la
rúbrica pide que sea determinista. Por eso el escalafón **no tiene valor
por omisión**: no se puede llamar sin decir cuál.

Las dos hojas del Manual para esta licencia dicen `'Los que correspondan
de acuerdo a la antiguedad'` — **delegan en el artículo**, que es el hueco
que esta tool llena.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from kg.graph import Graph

#: La fecha en que se mide la antigüedad, y no es la del pedido.
#:
#: El Anexo II lo dice explícito: «la antigüedad que registre el agente
#: **al 31 de diciembre del año al que corresponde el beneficio**». Así
#: que preguntar en marzo por la licencia de este año cuenta la antigüedad
#: que el agente *tendrá* en diciembre.
#:
#: El EPCAPP **nunca escribe esa fecha** —se buscó en sus 160 artículos y
#: no aparece— pero su `Art. 57°` llega al mismo lugar: «En caso de que
#: dentro del año calendario, el agente cumpliera una antigüedad que diera
#: derecho a un término mayor de licencia anual, **se computará el término
#: mayor**». El término mayor del año calendario es el del 31 de
#: diciembre. Así que la constante vale para los dos regímenes, por dos
#: razones distintas, y conviene que eso esté escrito: la primera versión
#: de este módulo la atribuía solo al Anexo II y la aplicaba al General
#: sin decirlo, que es la confusión de escalafones en la capa que la
#: rúbrica pide determinista.
REFERENCE = (12, 31)


@dataclass(frozen=True)
class Regime:
    """Los tramos de una norma, como la norma los escribe.

    `tiers` es `(techo en años, días)` y se lee de arriba hacia abajo con
    **la primera regla que matchea**, que es el mismo motor que la épica ④
    usa para la política. Los dos artículos cierran su techo igual —«hasta
    cinco (5) años» y «no exceda de cinco (5) años»— así que la
    comparación es `<=` en los dos y la diferencia está en la tabla.
    """

    escalafon: str
    provision: str
    article: str
    tiers: tuple[tuple[int, int], ...]
    beyond: int
    kind: str
    #: Meses de antigüedad mínimos, o `None` si la norma pide otra cosa.
    minimum_months: int | None = None


#: `Art. 3° inciso a)` del Anexo II, verbatim: «Será fijada de conformidad
#: con la antigüedad que registre el agente al 31 de diciembre del año al
#: que corresponde el beneficio. El término de esta licencia será de: 1-
#: Hasta cinco (5) años de antigüedad: veinte (20) días corridos.- 2-
#: Hasta diez (10) años: veinticinco (25) días corridos. 3- Hasta quince
#: (15) años: treinta (30) días corridos. 4– Más de quince (15) años:
#: treinta y cinco (35) días corridos.»
#:
#: `hasta` es inclusivo, así que cinco años son veinte días y no
#: veinticinco. Es la única lectura que la redacción permite y es donde un
#: off-by-one costaría cinco días.
DOCENTE = Regime(
    escalafon="Docente",
    provision="provision:ANEXO_II:3:a",
    article="Régimen de Licencias, Anexo II, Art. 3° inc. a)",
    tiers=((5, 20), (10, 25), (15, 30)),
    beyond=35,
    kind="corridos",
)

#: `Art. 53°` del EPCAPP, verbatim: «a) De diez (10) días laborales,
#: cuando la antigüedad del agente sea mayor de seis (6) meses y no exceda
#: de cinco (5) años; b) De quince (15) días laborales, mayor de cinco (5)
#: y no exceda de diez (10); c) De veinte (20) días laborales, mayor de
#: diez (10) y no exceda de quince (15); d) De veinticinco (25) días
#: laborales, mayor de quince (15) y no exceda de veinte (20); e) De
#: treinta (30) días laborales, mayor de veinte (20) años. Se considera
#: como no laborables los días de asueto total para la administración.»
#:
#: El mínimo de seis meses lo fija el `Art. 52°` —«se acordará a partir de
#: los seis (6) meses de antigüedad»— y lo repite el tramo a).
GENERAL = Regime(
    escalafon="General",
    provision="provision:EPCAPP:53:-",
    article="EPCAPP, Art. 53°",
    tiers=((5, 10), (10, 15), (15, 20), (20, 25)),
    beyond=30,
    kind="laborales",
    minimum_months=6,
)

REGIMES = {regime.escalafon: regime for regime in (DOCENTE, GENERAL)}


@dataclass(frozen=True)
class Leave:
    """Días de licencia ordinaria, con su unidad, su escalafón y su cita.

    La unidad viaja con el número porque **diez laborales no son diez
    corridos**, y el escalafón porque es el supuesto bajo el que el número
    vale — lo mismo que declara `Ficha.answered_for`.
    """

    days: int
    kind: str
    escalafon: str
    seniority: int
    counted_on: date
    provision: str
    article: str

    @property
    def citation(self) -> str:
        return f"{self.article} — {self.days} días {self.kind}"


def regime_for(escalafon: str | None) -> Regime:
    """La norma que rige a ese escalafón, o levanta.

    Sin valor por omisión a propósito. §M16 midió que el escalafón decide
    la respuesta, y el proyecto ya envió una vez un filtro que aceptaba
    cualquier cadena: elegir uno por omisión acá contestaría a la mitad
    del personal con la norma de la otra mitad, en días de otra unidad.
    """
    if escalafon not in REGIMES:
        raise ValueError(
            f"escalafón {escalafon!r}: la licencia ordinaria se rige por el Anexo II "
            f"para Docente y por el EPCAPP para General, y hay que decir cuál"
        )
    return REGIMES[escalafon]


def seniority_at(hired: date, year: int) -> int:
    """Años de antigüedad al 31 de diciembre de `year`.

    Levanta si el año precede al alta: una antigüedad negativa no es un
    tramo, es una pregunta sobre un año que el agente no trabajó, y
    devolver cero la contestaría con el primer tramo.
    """
    counted = date(year, *REFERENCE)
    if counted < hired:
        raise ValueError(
            f"hired {hired} and asked about {year}: there is no seniority to count"
        )
    # La resta de años **es** la antigüedad completa, y solo porque la
    # fecha de referencia es el 31 de diciembre: ningún día de alta cae
    # después del último del año, así que el aniversario ya pasó siempre.
    # Un ajuste de «años completos» acá sería código que no puede
    # ejecutarse —lo encontró un mutante que ningún test mató—, y un
    # chequeo que no dispara es peor que no tenerlo: parece una guarda.
    return counted.year - hired.year


def months_at(hired: date, on: date) -> int:
    """Meses completos de antigüedad a una fecha, para el mínimo del EPCAPP."""
    if on < hired:
        raise ValueError(f"hired {hired} and asked about {on}")
    months = (on.year - hired.year) * 12 + (on.month - hired.month)
    return months - 1 if on.day < hired.day else months


def ordinary_leave_days(seniority: int, escalafon: str | None) -> int:
    """Los días que fija la norma de ese escalafón para esa antigüedad.

    Levanta con antigüedad negativa en vez de recortarla: los tramos
    arrancan en cero y un número negativo significa que lo calculó el
    llamador, así que el error pertenece a donde se cometió.
    """
    if seniority < 0:
        raise ValueError(f"seniority cannot be negative: {seniority}")
    regime = regime_for(escalafon)
    for ceiling, days in regime.tiers:
        if seniority <= ceiling:
            return days
    return regime.beyond


def ordinary_leave(hired: date, year: int, escalafon: str | None) -> Leave:
    """La licencia ordinaria de un agente para un año, con su cita.

    No decide **si** le corresponde: eso es `eligible_for`, y son dos
    preguntas distintas. Juntarlas devolvería cero días, que es una
    respuesta distinta de «todavía no».
    """
    regime = regime_for(escalafon)
    seniority = seniority_at(hired, year)
    return Leave(
        days=ordinary_leave_days(seniority, escalafon),
        kind=regime.kind,
        escalafon=regime.escalafon,
        seniority=seniority,
        counted_on=date(year, *REFERENCE),
        provision=regime.provision,
        article=regime.article,
    )


def eligible_for(hired: date, year: int, escalafon: str | None) -> bool:
    """Si puede usar la licencia ordinaria ese año, que cada norma fija distinto.

    Docente, `Art. 3° inciso e)`: «El personal podrá hacer uso de la
    licencia a partir del año calendario siguiente al de su ingreso».

    General, `Art. 52°`: «se acordará a partir de los seis (6) meses de
    antigüedad», y el tramo a) del `Art. 53°` lo repite — «mayor de seis
    (6) meses»—, así que debajo de ese mínimo no hay tramo que aplicar y
    no es que correspondan cero días.
    """
    regime = regime_for(escalafon)
    if regime.minimum_months is None:
        return year > hired.year
    return months_at(hired, date(year, *REFERENCE)) > regime.minimum_months


# ----- qué hay que adjuntar, que sale del grafo y del Manual ------------

#: Cómo la columna `supported_by` pega los requisitos. Vivía en
#: `evaluation.cases`, que es un módulo de evaluación, y truncaba a 60
#: caracteres: sirve para armar una pregunta y no para una lista que un
#: directivo tiene que juntar. Acá devuelve el texto entero y `cases`
#: importa de acá — no al revés.
DOCUMENT_SPLIT = re.compile(r"(?=Form\.)|(?<=\))\s+(?=[A-ZÁÉÍÓÚ])|\s{2,}")

#: Más corto que esto no es un requisito. Descarta `Sin requisito`, `---`
#: y `=--`, y además —medido— **las 15 menciones sueltas de formulario**
#: (`Form. N* 003` son 12 caracteres), que no son algo que el directivo
#: tenga que juntar: el número ya viene de la arista del grafo.
ENOUGH = 14

#: Y cuando la mención del formulario queda **pegada** al requisito que
#: le sigue, se le saca. Medido: pasaba en **46 requisitos** —el separador
#: corta antes de `Form.` y nada corta después del número, así que el
#: siguiente se le engancha— y dejaba `'Form. N* 003 Certificado Médico'`
#: donde el directivo necesita leer `'Certificado Médico'`.
LEADING_FORM = re.compile(r"^[-\s]*Form(?:ulario)?\.?\s*N[°º*]?\s*\d+\s*[-·]?\s*", re.I)


@dataclass(frozen=True)
class Requirements:
    """Lo que hay que presentar para una licencia.

    `form` puede ser `None` y **eso es una respuesta**, no una
    abstención: medido, **19 de las 86 hojas** no piden formulario
    numerado sino otra cosa —`Certificado Médico`, `Constancia
    designación`, `Declaración Jurada de Cargos`—. Devolver un formulario
    ahí sería inventar el trámite.

    Diecinueve y no veintiséis: resolver el formulario mirando **todas**
    las filas de la licencia recuperó siete hojas cuyo OCR lo había
    borrado de la fila consultada.
    """

    form: str | None
    form_node: str | None
    documents: tuple[str, ...]
    sheet: str

    @property
    def citation(self) -> str:
        what = f"Form. N° {self.form}" if self.form else "sin formulario numerado"
        return f"Manual de procedimientos, {self.sheet} — {what}"


def required_documents(sheet: dict) -> tuple[str, ...]:
    """Los documentos que una hoja pide, partidos como la columna los pega."""
    found = []
    for part in DOCUMENT_SPLIT.split(sheet.get("supported_by") or ""):
        text = LEADING_FORM.sub("", " ".join(part.split()))
        if len(text) > ENOUGH:
            found.append(text)
    return tuple(found)


def rows_of(graph: Graph, sheet: str) -> tuple[str, ...]:
    """Las filas del Manual que documentan la misma licencia que ésta.

    Mismo título y mismo escalafón, que es cómo §M23 definió «una
    licencia partida en filas». Incluye a `sheet`.
    """
    attrs = graph.nodes.get(sheet, {})
    title, escalafon = attrs.get("title"), attrs.get("escalafon")
    if not title:
        return (sheet,)
    return tuple(
        sorted(
            name
            for name, other in graph.nodes.items()
            if other.get("kind") == "sheet"
            and other.get("title") == title
            and other.get("escalafon") == escalafon
        )
    )


def documents_of(rows: list[dict]) -> tuple[str, ...]:
    """Los requisitos de una licencia, tomados de su fila menos dañada.

    Medido: **6 de las 8 licencias partidas en filas difieren en sus
    documentos**, y las diferencias son OCR. Leer la fila que el llamador
    pasó devuelve una lista incompleta mientras su formulario **sí** se
    recupera de las hermanas, y esa asimetría es una inconsistencia dentro
    de la misma respuesta.

    **La fila con más requisitos gana**, y a igualdad la más larga: es la
    menos dañada. Es el principio que el proyecto ya aplica dos veces —la
    plantilla de tablas, donde las páginas enteras le prestan las
    fronteras a las dañadas, y la fusión de las dos pasadas de OCR celda
    por celda— y no necesita ninguna constante que ajustar.

    `[!]` **Y no es una unión, que es lo que se intentó primero.** Unir
    deduplicando con `kg.ficha.folded` falla por dos razones medidas:
    `'Certificado * Médico'` le gana a `'Certificado Médico'` por ser más
    larga, y el asterisco es **OCR agregando** ruido donde la regla
    suponía que solo borra; y `'Solicitud ficencia'` no se dedupe con
    `'Solicitud de licencia'` porque `folded` compara conjuntos de
    palabras y el daño está **dentro** de la palabra. Repararlo pedía un
    umbral de distancia de edición, o sea una constante sin medición
    detrás. Tomar una fila entera no inventa nada: es lo que el Manual
    imprime en esa fila.
    """
    listas = [required_documents(row) for row in rows]
    return max(
        listas,
        key=lambda docs: (len(docs), sum(len(d) for d in docs)),
        default=(),
    )


def resolver_formulario(
    graph: Graph, sheet: str, rows: dict[str, dict] | None = None
) -> Requirements:
    """Qué formulario corresponde a una licencia, leído del grafo.

    Del **grafo** y no del texto: la arista `supported_by` es el vínculo
    que `kg.build` ya resolvió y verificó, y volver a buscar `Form. N° 2`
    con una expresión regular sería reimplementar el parseo en la capa que
    la rúbrica pide determinista — el error que §M11 documenta como
    «a measurement of a reimplementation measures the reimplementation».

    **Mira todas las filas de la licencia y no solo la que se le pasa.**
    Medido: de las 8 licencias que el Manual parte en varias filas, **5
    tienen una fila que nombra el formulario y otra que no**, porque el
    OCR borró «Solicitud de licencia Form. N° 003» y dejó «Certificado
    Médico». Una fila que no lo nombra tiene **menos información**, no una
    afirmación contraria, así que basta que una lo nombre — a diferencia
    del desacuerdo de columnas de §M23, que sí se resuelve por mayoría.
    Y la justificación es medida y no supuesta: **ninguna licencia nombra
    dos formularios distintos**, 0 de 8.

    Ese cero es la guarda de abajo. Si el corpus cambia y aparece, levanta:
    elegir uno sería elegir el trámite.

    `rows` mapea nodo hoja a su registro, y de ahí salen los documentos
    —unidos entre las filas por la misma razón que el formulario—. Sin él
    se devuelve el formulario solo.
    """
    if graph.nodes.get(sheet, {}).get("kind") != "sheet":
        raise ValueError(f"{sheet} no es una hoja del Manual")

    family = rows_of(graph, sheet)
    forms = sorted(
        {
            edge.end
            for edge in graph.edges
            if edge.kind == "supported_by" and edge.start in family
        }
    )
    if len(forms) > 1:
        raise ValueError(
            f"las {len(family)} filas de esta licencia nombran {len(forms)} formularios "
            f"distintos ({', '.join(forms)}): elegir uno sería elegir el trámite"
        )
    node = forms[0] if forms else None
    return Requirements(
        form=graph.nodes[node]["number"] if node else None,
        form_node=node,
        documents=documents_of([rows[n] for n in family if n in rows]) if rows else (),
        sheet=sheet,
    )


#: Lo que la columna `CANTIDAD DE DIAS` dice cuando la hoja **no tiene el
#: número** y apunta a la norma. Verbatim de las dos hojas, sin tilde en
#: «antiguedad» porque así lo dejó el escaneo del 95.
DEFERS_TO_SENIORITY = "los que correspondan de acuerdo ala antiguedad"


def defers_to_seniority(value: str | None) -> bool:
    """Si la hoja, en vez de dar los días, remite a la antigüedad.

    `[!]` **Es la única columna del Manual que no contesta.** Las 86 hojas
    tabulan un número o un plazo —«Treinta (30) días por año calendario»—
    y las dos de licencia ordinaria dicen «Los que correspondan de acuerdo
    ala antiguedad», que es un puntero a una tabla que el Manual no trae.
    Medido sobre los 60 casos a mano: las dos preguntas por esa licencia
    **fallan las dos**, y las dos llegan a la hoja correcta, así que lo que
    falta no es recuperación.

    Compara en minúsculas y sobre espacios normalizados, porque el
    escaneo pegó «ala» y porque las dos hojas la escriben distinto.

    `[!]` **Sin plegar tildes, y la primera versión las plegaba.** La
    subcadena que busca —«correspondan de acuerdo»— no tiene ninguna
    vocal acentuada, así que normalizar y quitar diacríticos no podía
    cambiar el resultado: una mutación que sacaba el plegado no mataba
    ningún test, porque no había nada que matar. Lo que sí hace falta es
    bajar a minúsculas, que la hoja escribe la frase en versales.
    """
    if not value:
        return False
    return "correspondan de acuerdo" in " ".join(value.lower().split())


def seniority_table(escalafon: str | None) -> str:
    """La tabla de días por antigüedad de ese escalafón, en una línea.

    **Contesta lo que la norma contesta, y nada más.** Sin fecha de
    ingreso no se puede dar un número, y dárselo igual sería inventar el
    dato que el directivo no dijo. Lo que sí se puede es decir los tramos,
    que es exactamente lo que el artículo dice.

    La unidad va en la frase porque **no es la misma en los dos
    escalafones**: el Régimen cuenta días corridos y el EPCAPP laborales,
    y veinte corridos desde un lunes no terminan donde terminan veinte
    laborales. Una tabla sin su unidad hace comparar números que no son
    comparables.
    """
    regime = regime_for(escalafon)
    tramos = [f"hasta {techo} años, {dias}" for techo, dias in regime.tiers]
    ultimo = regime.tiers[-1][0]
    tramos.append(f"más de {ultimo} años, {regime.beyond}")
    return f"Según antigüedad, en días {regime.kind}: " + " · ".join(tramos)
