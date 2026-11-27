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


def test_the_scan_can_put_the_space_on_the_wrong_side_of_the_dot():
    r"""`Decreto . 1853/58` — y sin esto la mención no se degrada, se cae.

    Las tres notaciones de `1853` que el Manual trae, contadas: 21 hojas
    escriben `Decreto 1853/58`, una `Decreto . 1853/58` y una
    `Decreto 1853/53`, que es el 8 leído como 3 y es otra norma. La del
    medio devolvía **nada**: el `\s*` se comía el espacio, `[°º*?o]?` no
    tomaba el punto y el grupo del número tenía que arrancar en `.`.

    Se caía entera y sin dejar rastro, que es lo que la vuelve grave: la
    hoja de maternidad perdía la reglamentación que las otras 22 tienen
    y nada lo reportaba, porque la que **rige** ahí es la Ley 1974 —de
    rango mayor— y es la única que se chequea.
    """
    assert read("Decreto . 1853/58") == [Identity("decreto", 1853, 1958)]
    assert read("Decreto 1853/58") == [Identity("decreto", 1853, 1958)]
    assert read("Dto . 1429/73") == [Identity("decreto", 1429, 1973)]
    assert read("Res . N* 1405/88") == [Identity("res", 1405, 1988)]
    # La columna real de la hoja, entera: tres normas y las tres leídas.
    assert read("EPCAPP Ley 1974 Decreto . 1853/58 Art. 73 y 74 Ley 1159 Art. 42 |") == [
        Identity("ley", 1974, None),
        Identity("decreto", 1853, 1958),
        Identity("ley", 1159, None),
    ]


def test_tolerating_the_loose_dot_does_not_invent_norms():
    r"""El `\s*` nuevo es antes de un punto **opcional**, así que podría
    agarrar un número que empieza una oración después de la palabra.

    Medido sobre las cuatro fuentes del corpus —licencias, régimen, las
    744 páginas cosechadas y los 194 registros del EPCAPP—: **+1
    mención y −0**. O sea que sobre toda la prosa corrida que hay, el
    único cambio es la hoja de maternidad. Esto fija los casos que
    podrían haber salido mal.
    """
    assert read("según la Ley. 1159 no corresponde") == [Identity("ley", 1159, None)]
    assert read("lo dispuesto por Ley.") == []
    assert read("el Decreto y 42 agentes") == []
    assert read("Art. 12 inciso 2) y Art. 4°") == []


def test_an_article_number_is_not_a_norm():
    """The Manual writes both in the same column.

    What keeps the article out is the kind word in front, not the size
    of the number — a guard on the number would be the wrong one, and
    harmful: the corpus holds a `Circular 2` and a `Decreto 3/84`.
    """
    assert read("Art. 4° a del Régimen de Licencias Dto. 1429/73") == [
        Identity("decreto", 1429, 1973)
    ]
    assert read("Art. 12 inciso 2) y Art. 4°") == []


def test_a_norm_with_a_single_digit_number_is_still_a_norm():
    """`Circular 2`, `Decreto 3/84` and `Disp. 6` are in the corpus."""
    assert read("Circular 2") == [Identity("circular", 2, None)]
    assert read("Decreto 3/84") == [Identity("decreto", 3, 1984)]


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


def test_a_degree_sign_read_as_a_digit_is_recovered_against_the_decree():
    """`Art 70 "k` is `Art. 7° k)`: the decree has 17 articles, so a

    citation naming 70 is the degree sign read as a zero. Three of the
    31 sheets that cite the Regimen need it, and with it all 31 resolve.
    """
    from kg.build import _readings

    assert (7, "k") in _readings(70, "k", last=17)
    assert (8, "e") in _readings(80, "e", last=17)


def test_an_article_that_exists_is_not_second_guessed():
    """`Art. 10` is article 10, not article 1."""
    from kg.build import _readings

    assert _readings(10, "a", last=17) == [(10, "a")]
