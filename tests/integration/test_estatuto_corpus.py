"""The Estatuto parser against the real compilation."""

from pathlib import Path

import pytest

from rag.ingestion.estatuto import parse_estatuto

ESTATUTO = Path("data/raw/Estatuto-del-Docente-Ley-14473.pdf")

#: `[!]` **La guarda es de módulo y antes era un fixture `autouse`.**
#: Un `autouse` es de **función**, y pytest construye los fixtures de
#: módulo primero: el que parsea el PDF levantaba `FileNotFoundError`
#: antes de que la guarda llegara a correr. Medido sobre un clon limpio:
#: **29 errores** en estos cinco archivos, donde el README promete que
#: «se saltean solos si falta el corpus». Un `skipif` de módulo se evalúa
#: al colectar, así que la ausencia del corpus vuelve a ser un salteo.
pytestmark = [
    pytest.mark.corpus,
    pytest.mark.skipif(
        not ESTATUTO.exists(), reason=f"missing {ESTATUTO.name} — run scripts/fetch_corpus.sh"
    ),
]


@pytest.fixture(scope="module")
def articles():
    return parse_estatuto(ESTATUTO)


def test_the_hierarchy_is_complete_and_consecutive(articles):
    """Eight titles and fifty-one chapters, each running without a gap."""
    def roman(values):
        order = [
            "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII",
        ]
        return sorted(values, key=lambda v: order.index(v) if v in order else 99)

    titles = {a.title for a in articles if a.title}
    assert roman(titles) == ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"]
    assert len({a.chapter for a in articles if a.chapter}) == 51


def test_every_article_number_is_accounted_for(articles):
    """None is simply absent: each is under its law, an amending one, or repealed.

    The Estatuto is a compilation, so a number missing from Ley 14.473 is
    normally present under the law that replaced it — and once, under
    none, saying `Derogado`. A number absent from all of them would be a
    provision the corpus lacks with nothing to announce it.
    """
    own = sorted(a.number for a in articles if a.norm == "L. 14.473")
    everything = {a.number for a in articles}
    missing = set(range(1, max(own) + 1)) - set(own)

    assert len(own) == 152
    assert not missing - everything


def test_regulation_is_attached_rather_than_filed_as_its_own_law(articles):
    """`D. 8.188/59` is regulation, so no article may belong to it."""
    assert not [a.citation for a in articles if a.norm.startswith("D.")]
    assert sum(1 for a in articles if a.regulation) == 117


def test_an_amended_article_says_which_law_gives_it_its_text(articles):
    """Quoting Art. 9° as Ley 14.473 would state law that is not in force."""
    ninth = [a for a in articles if a.number == 9 and a.norm != "sin marcador"]
    assert [a.norm for a in ninth] == ["L. 19.464"]
