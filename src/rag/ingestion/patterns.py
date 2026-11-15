"""The shapes the decree uses to name its own parts.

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
ARTICLE_RE = re.compile(r"^\s*Art(?:ículo)?\.?\s*(\d+)\s*°?\s*\.?\s*[-–]")

# The right column names the article and inciso it regulates. 60 of these
# in the Regimen, and all 60 resolve — the two columns were typed
# separately in 1973 and agree.
LABEL_RE = re.compile(r"^Art\.?\s*(\d+)\s*°?-?\s*inciso\s+([a-z])\)")

INCISO_RE = re.compile(r"^\s*([a-z])\)\s")
ALPHABET = "abcdefghijklmnopqrstuvwxyz"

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
