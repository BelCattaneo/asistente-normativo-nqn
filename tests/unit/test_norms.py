"""Tests for deciding which norm rules.

The naive rule — the newest wins — is wrong twice over here, and both
ways are pinned: a resolution does not displace a law, and a number
without its year is not an identity.
"""

from kg.norms import Identity, read, rules


def test_a_citation_is_read_with_its_year():
    """`Decreto 1429/73` is of 1973; a law carries no year at all."""
    assert read("Dto. 1429/73") == [Identity("decreto", 1429, 1973)]
    assert read("Ley 14473") == [Identity("ley", 14473, None)]
    assert read("Res. N* 1405/88") == [Identity("res", 1405, 1988)]


def test_the_scan_spells_it_six_ways_and_they_are_one_norm():
    """`Dto.`, `Dec.`, `Decreto`, and the degree sign as `*` or `?`."""
    for text in ("Dto. 1429/73", "Dec. 1429/73", "Decreto N° 1429/73", "Decreto N* 1429/73"):
        assert read(text) == [Identity("decreto", 1429, 1973)], text


def test_an_article_number_is_not_a_norm():
    """The Manual writes both in the same column — `Art. 4° a del

    Régimen … Dto. 1429/73` — and the decree's articles run to 17.
    """
    assert read("Art. 4° a del Régimen de Licencias Dto. 1429/73") == [
        Identity("decreto", 1429, 1973)
    ]


def test_the_chain_of_amendments_keeps_its_order():
    """The Manual lists the decree and then what amended it, oldest first."""
    found = read("Dto. 1429/73 Dto. 728/81 Dto. 2299/87 Dto. 4587/88")
    assert [norm.year for norm in found] == [1973, 1981, 1987, 1988]


def test_the_latest_of_the_chain_carries_the_current_text():
    assert rules(read("Dto. 1429/73 Dto. 728/81 Dto. 4587/88")) == Identity(
        "decreto", 4587, 1988
    )


def test_a_resolution_does_not_displace_a_law_however_late_it_is():
    """Hierarchy before date, as the ticket orders it. Sorting by year

    alone would let a resolution of 1992 overwrite a law of 1978.
    """
    assert rules([Identity("res", 999, 1992), Identity("ley", 1878, 1978)]) == Identity(
        "ley", 1878, 1978
    )


def test_two_norms_sharing_a_number_are_not_the_same_norm():
    """The corpus holds a `Res. 1405/13`, of 2013; the sports licence

    rests on a `Res. 1405/88`. Matching on the number would answer that
    the norm is in hand and quote a document twenty-five years away.
    """
    assert Identity("res", 1405, 1988) != Identity("res", 1405, 2013)
    assert Identity("res", 1405, 1988) == Identity("res", 1405, 1988)
    assert Identity("res", 1405, 1988) not in {Identity("res", 1405, 2013)}


def test_a_dated_citation_does_not_match_an_undated_one():
    """Saying the norm is missing is the safe direction: an answer that

    admits it cannot check beats one that checks the wrong document.
    """
    assert Identity("res", 1405, 1988) != Identity("res", 1405, None)


def test_nothing_named_rules_nothing():
    assert rules([]) is None
    assert read("") == []
