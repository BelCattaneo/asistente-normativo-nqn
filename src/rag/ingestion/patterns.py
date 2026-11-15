"""The shapes the decree uses to name its own parts, and how its text is joined.

Kept apart from both the parser and the checker because they share this
vocabulary, and because every pattern here is a measurement rather than a
guess: each one was widened only after a count showed what it was losing.
"""

import re

# A heading is `Art. 3°-` or `Artículo 1°-`; a citation in running text is
# `Art. 3°, inciso b)`. The dash is what separates them, and a column this
# narrow wraps citations onto the start of a line, so matching on the
# degree sign alone collects citations as if they were headings.
#
# Everything between the number and the dash is optional, because the two
# documents disagree and each disagrees with itself. Measured forms:
# `Art. 3°-` and `Art. 10-` in the Regimen, `Artículo N.-` (307 times,
# no degree sign), `Artículo N°-`, `Artículo N°.-` and `Artículo N-` in
# the Estatuto. Pinning any single form drops articles silently.
ARTICLE_RE = re.compile(r"^\s*Art(?:[íi]culo)?\.?\s*(\d+)\s*°?\s*\.?\s*[-–]")

# The right column names the article and inciso it regulates. 60 of these
# in the Regimen, and all 60 resolve — the two columns were typed
# separately in 1973 and agree.
LABEL_RE = re.compile(r"^Art\.?\s*(\d+)\s*°?-?\s*inciso,?\s+(ll|ch|[a-zñ])\)")

# `ll` and `ñ` are letters of the Spanish alphabet, and the decree uses
# them: Art. 3° runs `... k, l, ll, m, n, ñ` and Art. 5° `... l, ll, m`.
# An `[a-z]` class drops those three incisos, and the sequence check then
# passes because the letters it expects do not include them either —
# the provision is absent and nothing says so.
#
# `ll` must precede the character class so it wins over a bare `l`.
INCISO_RE = re.compile(r"^\s*(ll|ch|[a-zñ])\)\s")

# The decree's own ordering, verified against Art. 3° and Art. 5°: `ll`
# follows `l` and `ñ` follows `n`, while `ch` never appears between `c`
# and `d`. Kept for completeness, since a document that uses `ll` may use
# `ch` too, and an unexpected letter is better reported than dropped.
ALPHABET = ["a", "b", "c", "ch", "d", "e", "f", "g", "h", "i", "j", "k",
            "l", "ll", "m", "n", "ñ", "o", "p", "q", "r", "s", "t",
            "u", "v", "w", "x", "y", "z"]

# The decree is followed by annexes that transcribe *selected* articles of
# other laws, so their numbering jumps by design.
ANNEX_RE = re.compile(r"^\s*A\s*N\s*E\s*X\s*O\b", re.IGNORECASE)

# The Estatuto marks its regulation differently: roman-numbered items
# citing the decree, as `I.- D. 8.188/59- ...`. Same role as the Regimen's
# labels — it says this text is the complete law, not an excerpt of one.
REGULATION_ITEM_RE = re.compile(r"^\s*[IVXLC]+\s*\.-\s*D\.\s*\d")

# A regulation block that says the inciso has none. It is not a missing
# value: the decree states that nothing further applies, which is a
# different answer to give a school than "we could not find it".
UNREGULATED_RE = re.compile(r"\bSin\s+reglamentaci[óo]n\b", re.IGNORECASE)


# The Estatuto is a compilation, not one law: each article says which norm
# it belongs to. `Artículo 1°.- L. 14.473- ...` is the Estatuto's own text,
# `Artículo 9°.- L. 19.464- ...` is the article a later law put in its
# place, and `Artículo 5°.- D. 8.188/59- ...` is regulation. An article
# missing from one norm's sequence is usually present under another, which
# is the whole reason to read the marker instead of assuming.
#
# Everything around the number varies and none of it can be required.
# Measured forms: `L. 14.473-`, `L 14.473-`, `L 14.473 -`, `L. 14.473.-`,
# `L. 14.473/59-`. Demanding the period after the letter loses articles
# 11 and 15; demanding no period after the number loses article 121.
#
# Some articles name two norms — `L. 14.473 y L. 23.171-` — because a
# later law amended the text. The first is captured and the rest is kept
# in `amended_by`: the article belongs to the Estatuto *as amended*, and
# dropping either half misstates which text is in force.
NORM_MARKER_RE = re.compile(
    r"^(L|D)\.?\s*(\d[\d.]*?)\.?\s*(/\s*\d+)?\s*(?:-+|\by\b|$)"
)

# The line that announces an article's regulation follows. Measured forms:
# `Artículo N°.- Reglamentación:` (63), `Artículo N.- Reglamentación:` (11),
# `Artículo N°.- Reglamentación.` (4) and one spelled `Articulo`.
REGULATION_HEADER_RE = re.compile(r"^Reglamentaci[óo]n\s*[:.]?\s*$")

# Items of the regulation, numbered with roman numerals, in sequence.
REGULATION_ENTRY_RE = re.compile(r"^\s*([IVXLC]+)\s*\.-\s*(.*)$")

# The hierarchy. Letter-spaced forms occur — `T I T U L O I I` — so the
# spaces are optional between every letter.
TITLE_RE = re.compile(r"^\s*T\s?[ÍI]\s?T\s?U\s?L\s?O\s+([IVXLC][IVXLC\s]*)$", re.IGNORECASE)
CHAPTER_RE = re.compile(
    r"^\s*C\s?A\s?P\s?[ÍI]\s?T\s?U\s?L\s?O\s+([IVXLC][IVXLC\s]*)$", re.IGNORECASE
)


def squash(parts: str | list[str]) -> str:
    """Join lines into one passage with single spaces.

    A record's text is built from lines that wrap mid-sentence and carry
    the indentation of their column, so the joining is part of reading
    the document rather than a formatting nicety.
    """
    text = parts if isinstance(parts, str) else " ".join(parts)
    return re.sub(r"\s+", " ", text).strip()
