"""The contract a retrieved passage has to honour.

This is the boundary between what was *read* — an OCR over a 1995 scan,
a script grouping coordinates, a regular expression over a decree that
disagrees with itself about its own notation — and what the rest of the
system is allowed to treat as true. A record that does not validate does
not enter the corpus; it is reported, not repaired.

Everything here is what a school director needs to check an answer
against the document itself. That is why the two page numbers are
separate fields and not one: the link needs the index inside the file and
the citation needs what is printed on the sheet, and on this corpus those
differ.

`inciso`, `escalafón` and `anexo` keep their Spanish names. They are
terms of the domain with no faithful English equivalent, and renaming
them would make the records harder to check against the decree.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Literal, NamedTuple

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator

from rag.ingestion.patterns import ALPHABET

Nature = Literal["norma", "reglamentacion"]
RegulationStatus = Literal["regulated", "unregulated", "unpaired"]

#: The two parallel sets of rules, spelled once. A free string here is a
#: filter that drops the right answer without a word: `escalafon ==
#: "Docente"` matches nothing when the record says `docente`, and
#: nothing in the pipeline would say so.
Escalafon = Literal["Docente", "General"]

#: The index also files a licence under both, which the records cannot:
#: a passage belongs to one regime or to neither, and `Ambos` there
#: would be a third value no filter asks for.
Catalogued_Escalafon = Literal["Docente", "General", "Ambos"]


class Source(BaseModel):
    """What is true of a whole document, so a record need not repeat it.

    `printed_pages` holds what each sheet prints on itself, which is what
    a citation must use. `printed_page_offset` is the fallback for sheets
    whose number the scan lost: the Estatuto and the Manual's first
    volume agree with the file, the Manual's second runs about 65 ahead,
    and the Regimen prints no numbers at all, which is what `None` means.
    """

    model_config = {"frozen": True}

    norm: str = Field(min_length=1, description="Decreto 1.429/73, Res. 1405/88, Ley 14.473")
    document: str = Field(min_length=1, description="file name as fetched")
    url: HttpUrl
    harvested_on: date
    volume: str | None = None
    printed_page_offset: int | None = 0
    page_count: int | None = Field(default=None, gt=0)
    printed_pages: dict[int, int] = Field(
        default_factory=dict,
        description="the number each sheet prints on itself, where it could be read",
    )
    #: La norma que **pone en vigencia** este documento, cuando no es el
    #: documento mismo. Separada de `norm` a propósito: `norm` es el
    #: nombre con el que se cita y con el que se arman los ids de los
    #: nodos (`provision:EPCAPP:62:-`), así que meter la identidad ahí
    #: **renombra 160 nodos** y rompe el set derivado, las §M y cualquier
    #: cita escrita. Medido: el primer intento hizo exactamente eso.
    #:
    #: Hoy la usa una sola cosa, y es la que importa: `kg.build._norms`
    #: decide con ella si el corpus **tiene** una norma. El EPCAPP es el
    #: caso: su texto está en el corpus y el decreto que lo aprueba
    #: —`Decreto 1853/58`, 27 de febrero de 1958— figuraba como ausente
    #: porque el PDF arranca en el estatuto, sin el encabezado.
    enacted_by: str | None = Field(
        default=None, description="Decreto 1853/58 — la norma que aprueba este documento"
    )

    def printed_page(self, pdf_page: int) -> int | None:
        """What the sheet calls itself: read from it, not computed.

        The Manual's second volume does not keep a constant distance from
        the file — measured, its offset drifts from 65 down to 60 — so
        arithmetic on it sends a director to the wrong sheet. The offset
        remains as a fallback for pages whose own number the scan lost.
        """
        if printed := self.printed_pages.get(pdf_page):
            return printed
        if self.printed_page_offset is None:
            return None
        return pdf_page + self.printed_page_offset


class Cited(BaseModel):
    """Anything a director can be sent to: a document and a page in it.

    Shared and not repeated on each model because the citation is the
    one thing every record owes, and four copies of two lines is four
    places for them to drift. They already did: when the index turned
    out to be printed in one volume and to catalogue sheets of the
    other, only its own copy was fixed and the rest were right by luck.

    The two page numbers stay separate for the reason the module
    docstring gives — the link needs the index inside the file and the
    citation needs what the sheet prints on itself, and here they differ.
    """

    model_config = {"frozen": True}

    source: Source
    pdf_page: int = Field(gt=0)

    @property
    def printed_page(self) -> int | None:
        return self.source.printed_page(self.pdf_page) if self.pdf_page else None

    @property
    def link(self) -> str | None:
        """Where to open it, or None when it points at no page.

        A page is optional only for the index, whose entries can promise
        a sheet the Manual does not keep. Those link nowhere on purpose:
        sending a director to the index would be sending them to the
        page that made the promise, not to one that keeps it.
        """
        return f"{self.source.url}#page={self.pdf_page}" if self.pdf_page else None


class Record(Cited):
    """One citable passage: a single text, of a single nature.

    The unit is the article and inciso where the document was parsed to
    that depth, and the page where it was not. The hundred harvested
    norms arrive as a flat layer — citable as `Res. 1405/88, pág. 3` —
    because parsing a hundred documents to the article is work the POC
    does not need: only the four that govern its licences are read that
    closely, and those are the ones where a precise citation matters.

    A provision of the Regimen produces two of these — the decree text
    and the text of its regulation — because they are different legal
    texts with different force, and an answer leaning on the second must
    be able to say so. The graph edge `reglamenta` is what keeps them
    together.
    """

    norm: str | None = Field(
        default=None,
        description="when the document is a compilation and this article is not its main norm",
    )
    norm_declared: bool = Field(
        default=True,
        description="False when a compilation leaves the article's norm unstated",
    )
    annex: str | None = Field(default=None, description="ANEXO II — the Regimen's own")
    titulo: str | None = None
    capitulo: str | None = None
    topic: str | None = Field(
        default=None,
        description="the thematic group the council's index files this under",
    )
    escalafon: Escalafon | None = Field(
        default=None,
        description="None when the document does not settle it — never guessed",
    )
    article: int | None = Field(
        default=None,
        gt=0,
        description="absent in the flat layer, where the citable unit is the page",
    )
    inciso: str | None = None
    nature: Nature
    text: str = Field(min_length=1)
    regulation_status: RegulationStatus
    conflict: str | None = Field(
        default=None,
        description="a contradiction in the source, not an absence — see `norm_declared`",
    )

    @field_validator("text")
    @classmethod
    def _text_is_not_blank(cls, value: str) -> str:
        """Whitespace is not a passage.

        `min_length` counts spaces, so a record holding only blanks
        validates and is then retrieved as a citation to nothing.
        """
        stripped = value.strip()
        if not stripped:
            raise ValueError("a record needs text, not whitespace")
        return stripped

    @field_validator("inciso")
    @classmethod
    def _inciso_is_a_letter(cls, value: str | None) -> str | None:
        """Of the Spanish alphabet: the decree uses `ll` and `ñ`."""
        if value is not None and value not in ALPHABET:
            raise ValueError(f"{value!r} is not a letter of the alphabet the decree uses")
        return value

    @model_validator(mode="after")
    def _page_is_inside_the_document(self) -> Record:
        """A page past the end means the record points at nothing."""
        count = self.source.page_count
        if count is not None and self.pdf_page > count:
            raise ValueError(f"page {self.pdf_page} is past the end of {self.source.document}")
        return self

    @model_validator(mode="after")
    def _regulation_text_matches_its_status(self) -> Record:
        """`unregulated` is a statement, not an empty field.

        The decree saying an inciso has no regulation is an answer to
        give a school. Carrying that as regulation text would quote the
        absence as if it were law.
        """
        if self.nature == "reglamentacion" and self.regulation_status != "regulated":
            raise ValueError("a regulation record needs regulation text")
        return self

    @property
    def citation(self) -> str:
        """What the director reads, with the page as the sheet numbers it.

        The norm is the article's own, not the document's. The Estatuto
        is a compilation: its article 9° is governed by `L. 19.464`, and
        citing it as Ley 14.473 states law that is not in force.
        """
        inciso = f" inciso {self.inciso})" if self.inciso else ""
        unit = f" · Art. {self.article}°{inciso}" if self.article else ""
        place = self.annex or (f"Cap. {self.capitulo}" if self.capitulo else "")
        page = self.printed_page
        where = f", pág. {page}" if page is not None else ""
        kind = "" if self.nature == "norma" else " (reglamentación)"
        norm = self.norm or self.source.norm
        if not self.norm_declared:
            norm += " (norma no declarada)"
        if place:
            norm += f" {place}"
        return f"{norm}{unit}{kind}{where}"

    @property
    def link(self) -> str:
        """The file, opened at the page that holds this text."""
        return f"{self.source.url}#page={self.pdf_page}"


class Licence(Cited):
    """A licence as the Manual tabulates it: one row of the template.

    Not a passage of text but the answer itself, field by field — which
    is the whole point of having recovered the structure. The twelve
    columns the CPE tabulated in 1995 are the shape of the reply, so a
    record that cannot fill the ones a licence always answers does not
    enter the corpus; `Table.problems` holds it back upstream of here.

    `row` is carried and not left to be counted later. A page can
    tabulate two licences, one per situación de revista, and when the
    gate holds one of them back the other is still the row the sheet
    prints it as. Recounting the survivors renames it, and anything that
    identifies a sheet by position then moves under its own feet.
    """

    escalafon: Escalafon | None = Field(
        default=None,
        description="which of the two parallel sets of rules this sheet documents",
    )
    topic: str | None = Field(
        default=None,
        description="the thematic group the index files this licence under",
    )
    row: int = Field(
        default=0, ge=0, description="which row of the page's table — a page can hold two"
    )
    title: str = Field(min_length=1, description="what the page calls this licence")
    article: str | None = Field(default=None, description="ARTICULO")
    code: str | None = Field(default=None, description="CODIGO A INFORMAR")
    level: str | None = Field(default=None, description="NIVEL Y/O MODALIDAD")
    status: str | None = Field(default=None, description="SITUACION DE REVISTA")
    regulation: str | None = Field(default=None, description="REGLAMENTACION VIGENTE")
    days: str | None = Field(default=None, description="CANTIDAD DE DIAS")
    day_kind: str | None = Field(default=None, description="DIAS HABILES O CORRIDOS")
    seniority: str | None = Field(default=None, description="ANTIGÜEDAD REQUERIDA")
    if_exceeded: str | None = Field(default=None, description="QUE PASA SI SUPERA LOS DIAS")
    supported_by: str | None = Field(default=None, description="DOCUMENTACION QUE AVALA")
    paid: str | None = Field(default=None, description="CON O SIN SUELDO")
    notes: str | None = Field(default=None, description="OBSERVACIONES")

    @field_validator("title")
    @classmethod
    def _title_is_not_blank(cls, value: str) -> str:
        """Espacios no son un título.

        `[!]` **Es la misma guarda que `Record.text` ya tiene, en el campo
        hermano, y acá faltaba.** `min_length` cuenta espacios, así que una
        hoja con el título en blanco valida — y después es un nodo del
        grafo sin nombre, una fila de `as_findable` cuyo texto no se puede
        buscar, y un `licence_of` que devuelve la cadena vacía. Ninguno de
        los tres levanta.

        Medido al ponerla: **0 de las 86 hojas** tiene el título en
        blanco, así que esto no arregla un dato de hoy — cierra la puerta
        por la que el OCR del 95 ya metió celdas vacías en otras columnas.
        """
        stripped = value.strip()
        if not stripped:
            raise ValueError("a licence needs a title, not whitespace")
        return value

    @property
    def citation(self) -> str:
        """Dónde está la hoja, con el detalle que la identifica.

        `[m]` **La fila entra en la cita porque sin ella dos hojas
        distintas producen la misma cadena.** Medido sobre las 86: **6
        citas las comparten 12 hojas**, y no son copias — las seis hojas
        de `AFECCIONES COMUNES` dicen los mismos treinta días y
        antigüedades distintas, «Sin requisito» en dos y «cuatro meses»
        en cuatro. Una cita que no distingue cuál es manda al directivo a
        una página donde hay dos filas y le deja elegir la que no es.

        `row` ya se cargaba para esto y su propio docstring lo decía —*«a
        page can tabulate two licences, one per situación de revista»*—;
        lo que faltaba era leerlo acá.

        No arregla el caso en que **dos páginas declaran el mismo número
        impreso**: `pdf 54` y `pdf 55` imprimen las dos «54» según el
        escaneo, y eso es un número leído del papel (`sources.printed_pages`
        busca en los primeros 500 caracteres), no algo que esta propiedad
        pueda decidir. Queda medido aparte.
        """
        page = self.printed_page
        where = f", pág. {page}" if page is not None else ""
        which = f", {self.row + 1}ª hoja" if self.row else ""
        volume = f" {self.source.volume}" if self.source.volume else ""
        return f"{self.source.norm}{volume}{where}{which} — {self.title}"


class Findable(Cited):
    """Un nodo del grafo puesto a disposición del **buscador**.

    La clase 6 cierra su tratamiento de GraphRAG diciendo que los dos se
    integran — *«el retriever = KG + VectorRAG»*— y el grafo es sólo
    expansión río abajo: se busca sobre los pasajes de texto y recién
    después se camina la clausura. Los 86 títulos de hoja, que son los
    **nombres de las licencias** y lo que una persona escribe, no están en
    el índice.

    `[!]` **Y siguen sin estarlo, porque medirlo lo refutó.** Esta capa se
    escribe y **ningún módulo la lee**: §M40 midió que buscar por título
    acierta 6% en la forma `nota` y 12% en `documento` —peor que el
    pipeline— y que el 53% global lo cargaba entero el 48% de casos cuya
    pregunta **es** el título. Queda escrita como la evidencia de esa
    medición, igual que la configuración descartada del reordenador.

    Es un modelo y no un diccionario por lo que `write_json` tiene
    escrito: *«an export that cannot be re-validated is a copy of the
    data with the contract stripped off»*. Un registro que no valida no
    entra al corpus, y esta capa no es la excepción.

    **`node` se guarda, no se recompone.** `node_of` arma el id de una
    provisión desde sus campos y por eso fabrica 639 que el grafo no
    tiene (`#100`); una hoja sabe cuál es el suyo porque el build se lo
    puso. Es la regla 3 aplicada donde se podía aplicar.
    """

    corpus: Literal["hojas"] = "hojas"
    node: str = Field(min_length=1, description="el nodo del grafo que este registro es")
    text: str = Field(min_length=1, description="lo que se indexa: el título de la hoja")
    escalafon: Escalafon | None = Field(
        default=None, description="para que el filtro de #26 lo pueda excluir"
    )


class Catalogued(Cited):
    """One licence as the Manual's own index catalogues it, and where it landed.

    The index of volume II is the only inventory the corpus gives itself:
    the CPE tabulated which licences exist, under which escalafón and on
    which sheet. That makes it the seed of the graph — this record is the
    `processed_by` edge, from the licence the index names to the sheet
    that says how it is processed.

    Two pages, and they are not the same claim. `claimed_page` is the
    number the index prints beside the licence — named apart from the
    `printed_page` of every other record, which is the number a sheet
    prints on *itself*; here it is a third party's claim about where the
    sheet is. `pdf_page` is where the sheet that carries this title
    actually turned out to be, found by matching the name. They are kept apart because
    the index is a 1995 scan of a typed table and it is wrong often
    enough to matter — and because the distance between the two is not a
    constant to subtract: measured over volume II it drifts from 65 to
    60.

    `pdf_page` is None when no page claims this entry. That is not a
    parsing failure to hide: 15 of the 76 entries are sanctions, which
    the Manual documents in a section outside the scope of licences.
    """

    pdf_page: int | None = Field(default=None, gt=0, description="where that sheet really is")

    name: str = Field(min_length=1, description="what the index calls this licence")
    escalafon: Catalogued_Escalafon = Field(description="the index files under three")
    topic: str | None = Field(default=None, description="one of the eight thematic groups")
    claimed_page: int | None = Field(default=None, gt=0, description="the sheet the index claims")
    volume: str | None = Field(default=None, description="which volume the sheet is in")
    disagreement: str | None = Field(default=None, description="what the two readings disputed")

    @model_validator(mode="after")
    def _volume_comes_with_a_page(self) -> Catalogued:
        """A volume without a page names nowhere, and a page without a volume is ambiguous.

        Checked after the whole model and not on the field: `volume` is
        declared before `pdf_page`, so a field validator would be asked
        the question before the answer existed.
        """
        if (self.volume is None) != (self.pdf_page is None):
            raise ValueError("volume and pdf_page are given together or not at all")
        return self

    @property
    def located(self) -> bool:
        """Whether a sheet in the Manual claims this entry."""
        return self.pdf_page is not None

    @property
    def citation(self) -> str:
        where = f"{self.volume}, pág. {self.pdf_page}" if self.located else "sin hoja"
        return f"{self.name} ({self.escalafon}) — {where}"




#: Las situaciones de revista que el Manual reparte, como conjunto
#: **cerrado**. Tres del escalafón docente, dos del general, y `todos`
#: para las hojas que no distinguen.
#:
#: `[m]` **Existen como vocabulario porque la columna que las escribe está
#: ilegible de a poco**: `status` trae **35 valores distintos en 86 hojas**
#: para estos seis conceptos, con el escaneo del 95 encima —`Titutar`,
#: `Permante o Temporario`, `Permanente lo) Temporario`, `Escatfón
#: Docente: Titulares Interinos`—. Comparar esa columna como cadena es
#: comparar el estado del papel.
#:
#: `[!]` **Y no es una columna decorativa, que es lo que una medición
#: anterior supuso.** §M54 midió que **27 de las 86 hojas comparten su
#: título con otra**, y §M55 que ahí es donde la ficha sale a medias —21
#: de 21 aciertos incompletos—. Lo que separa esas filas es justamente
#: esto: el Manual tabula **una fila por (situación de revista × nivel)**,
#: y la antigüedad que cada una exige depende de eso. `kg/ficha.py:74`
#: declara el campo para preguntarlo y `ASKED_FOR` lo deja afuera porque
#: cuando se decidió, medido, no lo leía nada.
SITUACIONES = ("titular", "interino", "suplente", "permanente", "temporario", "todos")

#: La raíz con la que se reconoce cada una. **Raíz y no la palabra
#: entera**: `titu` caza `Titular`, `Titutar` y `Titulares`; `perman`
#: caza `Permanente` y `Permante`. Es el mismo criterio que el plegado de
#: tildes del brazo léxico —tolerar el escaneo sin inventar— y se verifica
#: contra las 86: ninguna queda sin mapear.
_ROOTS = {
    "titular": "titu",
    "interino": "interin",
    "suplente": "suplent",
    "permanente": "perman",
    "temporario": "temporari",
    "todos": "tod",
}


def situaciones(raw: str | None) -> tuple[str, ...]:
    """Las situaciones de revista que una celda nombra, normalizadas.

    Devuelve una **tupla ordenada** y no un conjunto, porque esto termina
    en un nodo del grafo que se serializa y se difiere entre corridas: un
    `set` sale en el orden en que Python quiera y rompería
    `verify-determinism`.

    Una celda puede nombrar varias —`«Titular Interino»` son las dos— y
    las cinco hojas que cubren los dos escalafones nombran cuatro. Vacía
    cuando no reconoce ninguna, que es un hallazgo y no un cero: el
    llamador lo reporta en vez de tratarlo como «todas».
    """
    text = _folded(raw)
    return tuple(name for name in SITUACIONES if _ROOTS[name] in text)


#: De qué trata una licencia, como conjunto cerrado.
#:
#: **Los nueve primeros son del Manual y los ocho últimos no, y la
#: diferencia va escrita porque es la regla 3.** El índice del Manual ya
#: agrupa sus licencias: los 76 nodos `licence` traen `topic` con catorce
#: valores, y de ahí salen `maternidad`, `matrimonio`, `enfermedad`,
#: `estudio`, `fallecimiento`, `cargo`, `politica`, `gremial` y
#: `vacaciones`. Eso es buscar.
#:
#: Los otros ocho **no los nombra el índice** y salen de leer los 69
#: títulos distintos. Eso es construir, y por eso están declarados acá y
#: no escondidos en un `if`: lo que el Manual no clasifica, lo clasifica
#: este archivo y se puede discutir leyendo esta lista.
#:
#: `[!]` **Y el índice está un nivel arriba de donde duele.** Medido sobre
#: el grafo: `LICENCIAS POR MATRIMONIO` cubre la del agente y la de sus
#: hijos, y `LICENCIAS POR ESTUDIO` cubre rendir examen y realizar
#: investigaciones. Las confusiones del sistema son **dentro** del tema,
#: así que el tema solo no alcanza y por eso existe `subject`.
#:
#: `[m]` **«Nacimiento de hijos del agente varón» no es un evento aparte
#: de `maternidad`, y era el primer intento.** Nace un hijo es un solo
#: hecho; el Manual lo tabula en dos hojas por **el género de quién lo
#: pide**, no por dos hechos distintos — es la misma idea que ya tenía
#: escrita el docstring de `GENDERS`, dos párrafos más abajo, sin
#: aplicarla acá. Separarlos en dos valores de `EVENTS` hacía que
#: `contradict` descartara la hoja correcta **por evento**, antes de que
#: el género tuviera oportunidad de decidir: «una maestra tuvo un bebé»
#: entraba por la hoja del agente varón —masculino, primera en el
#: ranking— y nunca por la de maternidad, porque el evento solo ya las
#: separaba. Medido sobre el caso que lo encontró: unido, el género
#: decide y la entrada pasa a la hoja correcta; separado, nunca llega.
EVENTS = (
    # Los que el `topic` del índice del Manual nombra.
    "maternidad", "matrimonio", "enfermedad", "estudio", "fallecimiento",
    "cargo", "politica", "gremial", "vacaciones",
    # Los que no, leídos de los títulos.
    "adopcion", "accidente", "militar", "deportiva",
    "donacion", "fuerza_mayor", "traslado_conyuge", "particulares",
)

#: A quién le ocurre el hecho que la licencia cubre. **No es quién la
#: pide**: la pide siempre el agente. Es de quién es el matrimonio, el
#: fallecimiento o la enfermedad, que es lo que el Manual tabula en hojas
#: distintas bajo el mismo tema.
#:
#: `[!]` **Un título puede nombrar varios, y guardar sólo el primero
#: elegía al revés.** `FALLECIMIENTO DEL CONYUGE O PARIENTES` nombra los
#: dos y paga cinco días; su hermana `DE PARIENTES AFINES` paga dos.
#: Quedándose con `conyuge`, una consulta por el padre de alguien extrae
#: `familiar`, **veta la hoja de cinco días** y se queda con la de dos.
#: Por eso `facets` devuelve una tupla de todos los que caza, igual que
#: `situaciones` con la columna de al lado y por la misma razón.
SUBJECTS = ("agente", "hijo", "conyuge", "familiar")

#: El género, **de la norma y no de la persona**. El Manual escribe dos
#: hojas por el mismo hecho —nace un hijo— porque las normas que las
#: conceden son distintas, y las separa ahí. Fuera de ese par el título no
#: lo dice y la faceta no lo inventa.
GENDERS = ("femenino", "masculino")

#: Cómo se reconoce cada evento en el título. El orden importa: el primero
#: que caza gana, y por eso `accidente` va antes que `enfermedad` —
#: `LICENCIA POR ENFERMEDAD PROFESIONAL O ACCIDENTE DE TRABAJO` es un
#: accidente de trabajo y contiene la palabra «enfermedad».
#:
#: `maternidad` caza también «nacimiento de hijos»: es el mismo hecho que
#: el Manual separa por género y no dos eventos, por la razón que
#: `EVENTS` ya tiene escrita.
_EVENT_PATTERNS = (
    ("maternidad", "maternidad|embarazo|lactancia|nacimiento de hijos"),
    ("adopcion", "adopcion"),
    ("matrimonio", "matrimonio"),
    ("fallecimiento", "fallecimiento"),
    ("accidente", "accidente de trabajo|enfermedad profesional"),
    ("enfermedad",
     "afecciones|tratamiento de salud|enfermedad|familiar enfermo|cambio de funciones"),
    ("militar", "servicio militar|fuerzas armadas|ffaa|reservista"),
    ("estudio",
     "rendir examen|estudios|razones de estudio|actividad cultural|perfeccionamiento"
     "|investigaciones"),
    ("vacaciones", "descanso anual|vacaciones"),
    ("gremial", "gremial"),
    ("politica", "cargos electivos|representacion politica|junta electoral|municipios"),
    ("deportiva", "deportiva"),
    ("donacion", "donacion de sangre"),
    ("fuerza_mayor", "fuerza mayor|meteorolog|razones atendibles"),
    ("traslado_conyuge", "acompanando a su conyuge"),
    ("cargo",
     "ocupar cargo|designa|incompatibilidad|ascenso|cubrir un cargo|integrar la junta"
     "|desempenar"),
    ("particulares", "razones particulares|asuntos particulares"),
)

#: Cómo se reconoce el sujeto. `hijo` antes que `familiar` porque
#: `MATRIMONIO DE HIJOS DEL AGENTE` no es un pariente cualquiera, y
#: `conyuge` antes también: `FALLECIMIENTO DEL CONYUGE O PARIENTES` nombra
#: a los dos y la hoja es la del cónyuge.
#: `[!]` **`del agente` lleva un «no precedido por hijos», y lo pidió el
#: multi-match.** Mientras se guardaba sólo el primero que cazaba, el
#: orden tapaba el problema: `MATRIMONIO DE HIJOS DEL AGENTE` daba `hijo`
#: y nadie miraba más. Cazando todos, el `del agente` de adentro de «de
#: hijos **del agente**» —que es un posesivo de «hijos», no otro sujeto—
#: sumaba `agente` y la hoja pasaba a servir a las dos consultas.
#:
#: Y `agente varon` sale de acá: eso es el **género** y ya lo lee
#: `facets`; tenerlo en los dos lados hacía que la hoja del padre
#: declarara sujeto `agente` además de `hijo`.
_SUBJECT_PATTERNS = (
    ("hijo", "hijos del agente"),
    ("conyuge", "del conyuge|su conyuge"),
    ("familiar", "parientes|grupo familiar|familiar enfermo"),
    ("agente", "(?<!hijos )del agente"),
)

#: Los eventos donde el sujeto **separa dos licencias** y no es decoración.
#: En nacimiento y maternidad el hijo es el objeto del hecho y la licencia
#: es siempre del agente, así que «de hijos» no nombra otro sujeto: lo que
#: separa esas dos hojas es el género. Es la misma forma que la literatura
#: de slot filling le da a la relación entre intención y slots — la
#: intención decide qué slots son válidos — y acá salió de leer los
#: títulos y no de la literatura.
SUBJECT_SEPARATES = frozenset({"matrimonio", "fallecimiento", "enfermedad"})


#: Qué instrumento es, que el Manual ya clasifica en la **primera palabra**
#: de cada título. Verificado contra los 86: 72 licencias, 9
#: justificaciones, 3 franquicias y 2 no cómputos, ninguna suelta.
#:
#: No es un matiz: pedir una `LICENCIA POR RAZONES PARTICULARES` es un año
#: sin sueldo y pedir una `JUSTIFICACION DE INASISTENCIA POR RAZONES
#: PARTICULARES` son unas horas. Las dos tienen el mismo evento y el mismo
#: sujeto, y el sistema las confunde en dos de los casos del set a mano.
INSTRUMENTS = ("licencia", "justificacion", "franquicia", "no_computo")

#: Para qué, dentro de `estudio`. Siete hojas con siete títulos y el
#: Manual escribe la diferencia: rendir examen no es realizar
#: investigaciones. «Una preceptora tiene que rendir una materia» contesta
#: hoy la de investigaciones científicas.
PURPOSES = ("examen", "investigacion", "perfeccionamiento", "estudio")

#: Cuánto dura, dentro de `enfermedad`, que es el grupo más grande con 18
#: hojas.
#:
#: `[!]` **Que `AFECCIONES COMUNES` sea `corta` es un juicio y no una
#: lectura.** `LARGO TRATAMIENTO` y `CORTO TRATAMIENTO` están escritos;
#: `AFECCIONES COMUNES` lo dice por oposición al primero. Va declarado acá
#: por la misma razón que los nueve eventos que el índice no nombra: lo
#: que no sale del documento tiene que poder discutirse leyendo esta
#: línea.
DURATIONS = ("corta", "larga")

_INSTRUMENT_PATTERNS = (
    ("licencia", "^licencia"),
    ("justificacion", "^justificacion"),
    ("franquicia", "^franquicia"),
    ("no_computo", "^no comput"),
)

#: `[m]` **El orden de estos cuatro no sostiene nada, y va dicho.** Un
#: mutante que puso `investigacion` antes que `examen` **sobrevivió**, y
#: la causa está medida: ninguno de los 86 títulos matchea los dos a la
#: vez. Así que a diferencia de `_EVENT_PATTERNS` —donde `accidente` tiene
#: que ir antes que `enfermedad` y hay un test que lo mata— acá el orden
#: es una convención y no una decisión. Escrito para que nadie lea estas
#: cuatro líneas suponiendo que los tests lo cubren.
_PURPOSE_PATTERNS = (
    ("examen", "rendir examen"),
    ("perfeccionamiento", "perfeccionamiento"),
    ("investigacion", "investigaciones|actividad cultural|estudios o"),
    ("estudio", "razones de estudio"),
)

_DURATION_PATTERNS = (
    ("larga", "largo tratamiento"),
    ("corta", "corto tratamiento|afecciones comunes"),
)


class Facets(NamedTuple):
    """De qué trata una hoja, leído de su título.

    Campos fijos y no un diccionario porque esto termina en un nodo del
    grafo que se serializa y se difiere: seis claves que están siempre se
    leen en el diff, y un diccionario que a veces trae dos y a veces seis
    no.

    Cada campo es `None` —o la tupla vacía, en `subjects`— cuando el
    título no lo dice, y eso es un hallazgo y no un valor por omisión.
    Rellenar `subjects` con «agente» haría que una hoja que no nombra a
    nadie pase cualquier chequeo de sujeto, que es el mismo modo de falla
    que tratar una situación de revista ilegible como «todas».
    """

    event: str | None
    #: Tupla y no un valor: un título puede nombrar varios (ver `SUBJECTS`).
    subjects: tuple[str, ...]
    gender: str | None
    instrument: str | None
    purpose: str | None
    duration: str | None

    @classmethod
    def of_node(cls, node: dict) -> Facets:
        """Las seis facetas que `_sheets` ya puso en un nodo del grafo.

        **Leídas y no recalculadas.** `_sheets` ya corrió `facets(title)`
        al construir el grafo; volver a correrla acá sobre el mismo
        título sería la lección de `derived()` otra vez — dos lugares que
        pueden terminar diciendo cosas distintas el día que uno se
        corrige y el otro no se toca.

        `.get` y no `[...]`: un nodo que no pasó por esta tanda —o uno
        armado a mano en un test— no tiene las seis claves, y eso es
        «no se sabe» y no un `KeyError` que tira abajo la consulta.
        """
        leido = {f: node.get(f) for f in cls._fields}
        # El nodo va a JSON y vuelve, así que la tupla de sujetos regresa
        # como lista: se normaliza acá y no en el llamador, porque
        # `contradict` compara tuplas y una lista rompería la igualdad.
        leido["subjects"] = tuple(leido.get("subjects") or ())
        return cls(**leido)


def _folded(raw: str | None) -> str:
    """Minúsculas y sin tildes, que es como se compara contra un escaneo."""
    folded = unicodedata.normalize("NFKD", (raw or "").lower())
    return "".join(c for c in folded if not unicodedata.combining(c))


def _first(patterns: tuple[tuple[str, str], ...], text: str) -> str | None:
    return next((name for name, pattern in patterns if re.search(pattern, text)), None)


def facets(title: str | None) -> Facets:
    """De qué trata la licencia que ese título nombra.

    El mismo movimiento que `situaciones` sobre otra columna: normalizar
    lo que el impreso del 95 escribe a un conjunto cerrado, al lado de la
    cadena cruda. Ahí son 35 formas de seis conceptos; acá son 69 títulos
    distintos de los que el sistema solo sabe comparar cadenas.

    `[!]` **Y no es una columna decorativa.** Medido sobre las 60
    preguntas a mano, las licencias que el sistema confunde difieren en el
    título y **coinciden** en escalafón, nivel, con o sin sueldo, norma
    que las rige y situación de revista. El título es el único campo que
    las separa, y compararlo como cadena es comparar el impreso.
    """
    text = _folded(title)
    event = _first(_EVENT_PATTERNS, text)
    subjects = tuple(n for n, pattern in _SUBJECT_PATTERNS if re.search(pattern, text))
    if re.search("agente varon", text):
        gender = "masculino"
    elif event == "maternidad":
        gender = "femenino"
    else:
        gender = None
    return Facets(
        event=event,
        subjects=subjects,
        gender=gender,
        instrument=_first(_INSTRUMENT_PATTERNS, text),
        purpose=_first(_PURPOSE_PATTERNS, text),
        duration=_first(_DURATION_PATTERNS, text),
    )



#: Las facetas que vetan una hoja. `subjects` no está porque su regla es
#: condicional (`SUBJECT_SEPARATES`).
#:
#: Constante y no un literal adentro de `contradict`: cuál faceta puede
#: descartar una hoja es **la** decisión de esta regla, y medir una
#: variante tiene que ser cambiar esta línea y correr las 60, no editar un
#: `if`.
#:
#: `[!]` **`instrument` no veta, y eso es una corrección.** «Licencia» es
#: la palabra genérica con la que un directivo pide cualquier permiso, así
#: que `asked.instrument == "licencia"` descartaría las **14 hojas de 86**
#: que no lo son —9 justificaciones, 3 franquicias, 2 no cómputos— cada
#: vez que alguien usa la palabra común. Y el respaldo de «si todas
#: contradicen, gana la de siempre» no lo ataja: siempre queda alguna
#: licencia compatible, aunque sea la equivocada. Queda en el nodo para
#: decir qué se encontró, no para descartar.
VETOING = ("event", "gender")

#: Las facetas que **sólo valen adentro de su evento**, y el evento donde
#: valen. `PURPOSES` ya decía «dentro de estudio» y `DURATIONS` «dentro de
#: enfermedad», pero los dos vetaban sin condicionar.
#:
#: `[!]` **Medido, hoy es inofensivo y nada lo sostenía**: cero hojas con
#: `purpose` fuera de `estudio` y cero con `duration` fuera de
#: `enfermedad`. Pero un título nuevo con «perfeccionamiento» bajo
#: `cargo`, o un re-OCR, prendía un veto cruzado en silencio. Es el mismo
#: tratamiento que `SUBJECT_SEPARATES` ya le daba al sujeto.
SCOPED = {"purpose": "estudio", "duration": "enfermedad"}


def contradict(sheet: Facets, asked: Facets) -> bool:
    """Si la hoja y la consulta dicen cosas distintas sobre lo mismo.

    **Contradecir y no coincidir**, que es toda la diferencia: `None` es
    desconocido y no un valor, así que una hoja que no nombra sujeto no
    contradice a una consulta que sí. Es lo que sostiene la regla entera:
    71 de las 86 hojas no nombran sujeto y 79 no nombran género, y si lo
    desconocido contradijera se descartaría casi todo el Manual en cada
    consulta.

    El sujeto veta **sólo donde separa dos licencias**. En nacimiento el
    hijo es el objeto del hecho y la licencia es del agente igual, así que
    un sujeto distinto ahí no dice nada; en matrimonio el del agente y el
    de sus hijos son dos hojas. Es la misma forma que la literatura de
    slot filling le da a la relación entre intención y slots.
    """
    for field in VETOING:
        mine, theirs = getattr(sheet, field), getattr(asked, field)
        if mine and theirs and mine != theirs:
            return True
    for field, dentro_de in SCOPED.items():
        if dentro_de not in (sheet.event, asked.event):
            continue
        mine, theirs = getattr(sheet, field), getattr(asked, field)
        if mine and theirs and mine != theirs:
            return True
    separa = sheet.event in SUBJECT_SEPARATES or asked.event in SUBJECT_SEPARATES
    # **Intersección y no igualdad.** La hoja que cubre cónyuge *y*
    # parientes sirve a una consulta por cualquiera de los dos; exigir que
    # los conjuntos coincidan la descartaría en las dos.
    return bool(
        separa
        and sheet.subjects
        and asked.subjects
        and not (set(sheet.subjects) & set(asked.subjects))
    )

#: The template's columns, in order, as the fields of `Licence`. Kept
#: beside the model and not in whatever builds it: the mapping from the
#: sheet's columns to the record's fields is a fact of the domain, and
#: the graph and the tools both read it.
LICENCE_FIELDS = (
    "article", "code", "level", "status", "regulation", "days",
    "day_kind", "seniority", "if_exceeded", "supported_by", "paid", "notes",
)

#: Las columnas que **enuncian una regla de la norma**, y no administración
#: del Manual ni un puntero a ella. Sus encabezados lo dicen: CANTIDAD DE
#: DIAS, ANTIGÜEDAD REQUERIDA, QUE PASA SI SUPERA LOS DIAS, CON O SIN
#: SUELDO — cada una nombra algo que el decreto escribe.
#:
#: Viven acá, al lado de `LICENCE_FIELDS`, porque **dos lugares las
#: necesitan y por la misma razón**: `evaluation.rubric` para no contar
#: como mal citado un número que la norma no tiene por qué contener, y
#: `kg.build.differs_between` para justificar en una línea por qué hace
#: falta el escalafón. Definirlas dos veces es el `derived()` de nuevo.
#:
#: Las otras ocho quedan afuera por medición, no por gusto: `code` es el
#: código del CPE, `level` tiene «Ley 1429» como único dígito,
#: `supported_by` son formularios del Manual, `article` y `regulation` son
#: punteros —y la arista `grounded_in` se construye parseando
#: `regulation`, así que chequearlos sería circular—, `notes` es una
#: columna de comentario, y `status` y `day_kind` no traen dígitos nunca.
STATED_BY_THE_NORM = ("days", "seniority", "if_exceeded", "paid")


class Procedure(Cited):
    """The swimlane below a licence table, and whether it has been read.

    Carried in the corpus even while `steps` is empty, so that a licence
    whose procedure nobody has transcribed says so instead of looking
    like a licence without one. The table answers what corresponds; this
    answers who does what, and half an answer that reads as whole is the
    failure the project exists to avoid.
    """

    crop: str = Field(min_length=1, description="the image a person transcribes from")
    steps: tuple[dict, ...] = ()

    @property
    def transcribed(self) -> bool:
        return bool(self.steps)

    @property
    def citation(self) -> str:
        """Where the circuit is drawn, so an answer can send someone to it.

        A procedure without a citation is an answer a director has to
        take on faith — and this half of the answer, who does what, is
        the one they will be asked to justify in writing.
        """
        page = self.printed_page
        where = f", pág. {page}" if page is not None else ""
        volume = f" {self.source.volume}" if self.source.volume else ""
        read = f"{len(self.steps)} pasos" if self.steps else "sin transcribir"
        return f"{self.source.norm}{volume}{where} — circuito ({read})"
