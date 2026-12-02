"""Which norm rules, among the ones a sheet names.

The naive rule — the newest wins — is wrong here, and the ticket says
why. A resolution does not overwrite a law or a provincial decree;
there is a hierarchy. A resolution can amend one article rather than a
whole regime. And the sports licence does not turn on date at all: the
`Res. 1405/88` rules for the council's own staff against the general
decree because it is **more specific**, not because it is later.

So the order is escalafón, matter, hierarchy, date — and the first two
are already settled before this module is asked anything. The escalafón
is a property of the sheet, read from the section of the Manual it sits
in. The matter is the sheet itself: one sheet documents one licence, and
the `REGLAMENTACION VIGENTE` column is **the council's own answer** to
which norms govern that one. Re-deriving specificity from scratch would
be second-guessing the body that wrote the rules.

What is left to decide is which of the norms **one sheet names** carries
the current text, and there hierarchy and then date do settle it.

The catch, measured on the committed graph: of the 39 norms the sheets
name, **30 are not in the corpus**, and the build reports 46 of the 86
sheets resting on a ruling norm nobody can read. That is not a defect of
this module — it is the vigencia risk, and the only honest thing to do
with it is carry it in the answer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: What outranks what. From the ticket, and no further: a resolution
#: does not overwrite a law or a provincial decree. Anything the scan
#: leaves unrecognised sorts below all of them rather than above.
RANK = {"ley": 3, "decreto": 2, "res": 1, "disp": 1, "circular": 0}

#: How the Manual writes a norm in running text, with what the 1995 scan
#: does to it: `Dto.`, `Dec.`, `Res. N*`, `Ley N°`, and the year after a
#: slash when there is one — a law is identified by number alone.
#:
#: Whitespace **before** the period is the scan too, and it cost a norm:
#: one sheet reads `Decreto . 1853/58`, with the space on the wrong side
#: of the dot. Without it the match did not degrade, it **vanished** —
#: the number group had to start at `.` and failed — so the mention
#: disappeared leaving nothing to report. Measured over every string of
#: the eight files in `data/processed` (24.583 of them): tolerating it
#: reads **one more mention and loses none**. Fixing one notation is
#: what loses content in silence; same lesson as `Dto.`/`Dec.`.
#:
#: It is an **atomic group** and not a plain `\s*\.?,?\s*` because three
#: whitespace quantifiers in a row, separated by optionals, backtrack
#: cubically: measured on `"Ley" + " " * k + "x"`, the plain form takes
#: 1,5 s at k=800 and **11,7 s** at k=1600, while this one is linear —
#: 0,015 ms at k=1600 and 0,25 ms at k=25.600. The tolerance is
#: identical (same +1 and −0 over the same 24.583 strings); what the
#: group removes is only the giving-back that nothing here needs. Not
#: reachable from the pipeline today — measured, the longest run of
#: whitespace after a kind word in the corpus is **one** character,
#: because `columns.py:86` rebuilds the text with `" ".join` — and the
#: cliff would be waiting the day `read()` is handed raw text.
NORM_RE = re.compile(
    r"\b(Ley|Decreto|Dto|Dec|Resoluci[oó]n|Res|Disp\w*|Circular)\b(?>\s*\.?,?\s*)"
    r"N?[°º*?o]?\s*([\d.]*\d)\s*(?:/\s*(\d{2,4}))?",
    re.IGNORECASE,
)

_KINDS = {
    "ley": "ley", "decreto": "decreto", "dto": "decreto", "dec": "decreto",
    "resolución": "res", "resolucion": "res", "res": "res",
    "disp": "disp", "disposición": "disp", "disposicion": "disp",
    "circular": "circular",
}

@dataclass(frozen=True, order=True)
class Identity:
    """A norm as a citation names it: kind, number, and year when given.

    A law carries no year in its identity — `Ley 3002` is the whole
    name — so `year` is None there and that is not a reading failure.

    Two identities are equal when all three agree, which is what the
    frozen dataclass already gives. The year being part of it is the
    load-bearing half: the corpus holds a `Res. 1405/13`, of 2013, and
    the sports licence rests on a `Res. 1405/88`, of 1988. Comparing on
    the number alone would answer that the norm is in hand and quote a
    document twenty-five years away from the one that rules.

    One dated and one not is not equal either, and that is the safe
    direction: an answer that admits it cannot check is worth more than
    one that checks the wrong document.
    """

    kind: str
    number: int
    year: int | None = None

    def __str__(self) -> str:
        label = {"ley": "Ley", "decreto": "Decreto", "res": "Res.",
                 "disp": "Disp.", "circular": "Circular"}.get(self.kind, self.kind)
        return f"{label} {self.number}" + (f"/{self.year % 100:02d}" if self.year else "")

    @property
    def rank(self) -> int:
        return RANK.get(self.kind, 0)


def read(text: str) -> list[Identity]:
    """Every norm named in a piece of text, in the order it names them.

    What keeps an article number out is the kind word, not the size of
    the number: nothing matches without `Ley`, `Decreto`, `Res.` or one
    of their manglings in front, so `Art. 4° a del Régimen … Dto.
    1429/73` yields the decree and not the article. A floor on the
    number would have been the wrong guard and a harmful one — the
    corpus holds a `Circular 2`, a `Circular 5`, a `Decreto 3/84` and a
    `Disp. 6`.

    The order matters and is kept: the Manual lists a decree and then
    the decrees that amended it, oldest first — `Dto. 1429/73 Dto.
    728/81 Dto. 2299/87 Dto. 4587/88` — so the sequence is itself a
    statement about which text is current.
    """
    found: list[Identity] = []
    for kind, number, year in NORM_RE.findall(text or ""):
        name = _KINDS.get(kind.lower().rstrip("."))
        if not name:
            continue
        digits = int(number.replace(".", ""))
        stamped = None
        if year:
            value = int(year)
            stamped = value if value > 100 else (1900 + value if value > 30 else 2000 + value)
        if (found_it := Identity(name, digits, stamped)) not in found:
            found.append(found_it)
    return found


def precedence(rank: int, year: int | None) -> tuple[int, int]:
    """La clave con que se ordenan: jerarquía primero y fecha después.

    Está afuera de `rules` porque hay **dos** lugares que la necesitan y
    sólo uno tiene `Identity`: `rules` resuelve entre las normas que una
    hoja nombra, en el build, y `answer._evidence` resuelve entre las que
    nombran varias hojas de una clausura, donde lo único que hay es el
    nodo del grafo con su `rank` y su `year`. Escribir `(rank, year or
    0)` en los dos es el `derived()` implementado dos veces, y acá se
    pagaría caro: el segundo lugar no ordenaba por rango ninguno, y un
    decreto le ganaba a la ley por orden alfabético de id de hoja.
    """
    return (rank, year or 0)


def rules(named: list[Identity]) -> Identity | None:
    """Which of the norms a sheet names carries the current text.

    Hierarchy first and date second, as the ticket orders them. Not date
    first: a resolution of 1992 does not displace a law of 1978, and
    sorting by year alone would say it does.

    A norm without a readable year sorts below one that has it among
    equals of the same rank, because the one thing that can be said
    about an undated citation is that it cannot be shown to be later.
    """
    return max(named, key=lambda norm: precedence(norm.rank, norm.year), default=None)
