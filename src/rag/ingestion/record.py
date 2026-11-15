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

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator

from rag.ingestion.patterns import ALPHABET

Nature = Literal["norma", "reglamentacion"]
RegulationStatus = Literal["regulated", "unregulated", "unpaired"]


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


class Record(BaseModel):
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

    model_config = {"frozen": True}

    source: Source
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
    article: int | None = Field(
        default=None,
        gt=0,
        description="absent in the flat layer, where the citable unit is the page",
    )
    inciso: str | None = None
    nature: Nature
    text: str = Field(min_length=1)
    regulation_status: RegulationStatus
    pdf_page: int = Field(gt=0)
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
    def printed_page(self) -> int | None:
        return self.source.printed_page(self.pdf_page)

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


class Licence(BaseModel):
    """A licence as the Manual tabulates it: one row of the template.

    Not a passage of text but the answer itself, field by field — which
    is the whole point of having recovered the structure. The eleven
    columns the CPE tabulated in 1995 are the shape of the reply, so a
    record that cannot fill the ones a licence always answers does not
    enter the corpus; `Table.problems` holds it back upstream of here.
    """

    model_config = {"frozen": True}

    source: Source
    pdf_page: int = Field(gt=0)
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

    @property
    def printed_page(self) -> int | None:
        return self.source.printed_page(self.pdf_page)

    @property
    def citation(self) -> str:
        page = self.printed_page
        where = f", pág. {page}" if page is not None else ""
        volume = f" {self.source.volume}" if self.source.volume else ""
        return f"{self.source.norm}{volume}{where} — {self.title}"

    @property
    def link(self) -> str:
        return f"{self.source.url}#page={self.pdf_page}"


class Procedure(BaseModel):
    """The swimlane below a licence table, and whether it has been read.

    Carried in the corpus even while `steps` is empty, so that a licence
    whose procedure nobody has transcribed says so instead of looking
    like a licence without one. The table answers what corresponds; this
    answers who does what, and half an answer that reads as whole is the
    failure the project exists to avoid.
    """

    model_config = {"frozen": True}

    source: Source
    pdf_page: int = Field(gt=0)
    crop: str = Field(min_length=1, description="the image a person transcribes from")
    steps: tuple[dict, ...] = ()

    @property
    def transcribed(self) -> bool:
        return bool(self.steps)
