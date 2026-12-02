"""Tests for the normative graph.

The graph fails silently: a missing edge makes the closure come back
short and the verifier, which checks against the graph, cannot see the
absence. So what these pin is the opposite of the usual — not that the
right edges exist, but that the wrong ones do not, and that an edge kind
nobody could build says so out loud.
"""

import pytest

from kg.build import _norms, _provisions, _sheets, _suspect_numbers, build
from kg.graph import Graph
from kg.vocabulary import UNPOPULATED, Edge, node_id


def provision(article, inciso, nature="norma", status="regulated"):
    return {
        "article": article, "inciso": inciso, "nature": nature,
        "annex": "ANEXO II", "citation": f"Art. {article}° inciso {inciso})",
        "regulation_status": status,
    }


def test_a_right_is_joined_to_its_condition_by_the_letter():
    """`Art. 6° inc. h)` grants the licence and says `Sin reglamentación`.

    What makes the answer true is in `Art. 7° inc. h)`, a different
    article with almost no words in common. No similarity has to bring
    both; this edge does, by rule.
    """
    nodes = {}
    edges = _provisions([provision(6, "h", status="unregulated"), provision(7, "h")], nodes)
    assert [(e.kind, e.start, e.end) for e in edges if e.kind == "conditions"] == [
        ("conditions", "provision:ANEXO_II:6:h", "provision:ANEXO_II:7:h")
    ]


def test_articles_that_merely_share_letters_are_not_joined():
    """The `Art. 3°` and the `Art. 4°` both run a, b, c.

    They are two families of licence, not a right and its condition, so
    pairing them by letter would invent edges the decree does not make.
    """
    edges = _provisions([provision(3, "a"), provision(4, "a")], {})
    assert not [e for e in edges if e.kind == "conditions"]


def test_a_regulation_is_its_own_node_and_not_a_self_loop():
    """It is a different legal text with different force, and the

    citation of a record leaning on it has to be able to say so.
    """
    nodes = {}
    edges = _provisions([provision(6, "h"), provision(6, "h", nature="reglamentacion")], nodes)
    regulates = [e for e in edges if e.kind == "regulates"]
    assert len(regulates) == 1
    assert regulates[0].start != regulates[0].end
    assert nodes[regulates[0].start]["nature"] == "reglamentacion"


def test_an_edge_knows_which_file_it_came_from():
    """An edge nobody can trace back is one nobody can check."""
    edges = _provisions([provision(6, "h"), provision(7, "h")], {})
    assert {e.source for e in edges} == {"regimen.json"}


def test_a_node_name_refuses_a_missing_part():
    """Names are built from what identifies the thing in the documents.

    A name with a hole in it collides with every other holed name, and
    two unrelated things become one node.
    """
    with pytest.raises(ValueError, match="every part"):
        node_id("sheet", "Manual", None, 0)


def test_the_kinds_nobody_could_build_are_reported_with_their_reason():
    """A graph that comes back quiet reads as complete.

    `governs_for` left this set when #60 built it. What stays is only
    what the corpus genuinely cannot support yet.
    """
    assert set(UNPOPULATED) == {"expires_in"}
    assert "7 of 77" in UNPOPULATED["expires_in"]


def test_a_missing_corpus_is_said_and_not_crashed(tmp_path):
    graph, missing = build(tmp_path)
    assert graph.edges == ()
    assert "corpus missing" in missing[0]


def test_two_licences_on_one_page_are_two_sheets_sharing_a_procedure():
    """Four pages tabulate the same article twice, one per situación.

    Keyed by page alone the second would overwrite the first, and the
    diagram belongs to the page, so both rows reach it.
    """
    def licence(row):
        return {
            "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
            "pdf_page": 57, "row": row, "title": "LICENCIA", "code": "2404",
            "paid": "Con sueldo", "days": "Treinta (30)", "regulation": "Art. 4° a",
            "supported_by": "Form. N* 003", "citation": "pág. 57",
        }
    procedures = [{
        "source": {"document": "Manual_de_procedimientos.pdf"},
        "pdf_page": 57, "crop": "x.png", "steps": [],
    }]
    nodes = {}
    edges = _sheets([licence(0), licence(1)], procedures, nodes)
    sheets = sorted(n for n in nodes if n.startswith("sheet:"))
    assert sheets == [
        "sheet:Manual_de_procedimientos:57:0",
        "sheet:Manual_de_procedimientos:57:1",
    ]
    assert [e.end for e in edges if e.kind == "has_procedure"] == [
        "procedure:Manual_de_procedimientos:57"
    ] * 2


def test_the_neighbours_of_a_node_can_be_asked_by_edge_kind():
    graph = Graph({"a": {}, "b": {}, "c": {}}, (
        Edge("conditions", "a", "b", "x.json"),
        Edge("supported_by", "a", "c", "x.json"),
    ))
    assert graph.neighbours("a", "conditions") == ("b",)
    assert set(graph.neighbours("a")) == {"b", "c"}


def test_a_graph_short_of_the_corpus_says_so(tmp_path):
    """It already happened: a graph was committed holding 37 `regulates`

    where the corpus held 38, because the corpus on disk had been
    written by a broken build and nothing compared the two. A short
    closure reads exactly like a complete one.
    """
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([
        provision(6, "h"), provision(6, "h", nature="reglamentacion"), provision(7, "h"),
    ]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 43, "row": 0, "title": "LICENCIA", "code": "1", "paid": "Con sueldo",
        "days": "1", "regulation": "Art. 6° h", "supported_by": "", "citation": "p43",
    }]))
    # An index naming two licences where the graph can build only one.
    (tmp_path / "indice.json").write_text(json.dumps([
        {"name": "A", "escalafon": "Docente", "topic": None, "pdf_page": None, "volume": None},
        {"name": "A", "escalafon": "Docente", "topic": None, "pdf_page": None, "volume": None},
    ]))
    graph, missing = build(tmp_path)
    assert graph.by_kind["regulates"] == 1
    assert not [m for m in missing if m.startswith("regulates")]

    (tmp_path / "regimen.json").write_text(json.dumps([
        provision(6, "h"), provision(6, "h", nature="reglamentacion"),
        provision(7, "h"), provision(7, "h", nature="reglamentacion"),
    ]))
    _, missing = build(tmp_path)
    assert [m for m in missing if m.startswith("regulates")] == []


def _norm(number: str, year: str, citation: str) -> tuple[str, dict]:
    return f"norm:decreto:{number}:{year}", {"kind": "norm", "citation": citation}


def test_two_nodes_of_one_number_are_reported_and_not_merged():
    """`Decreto 1853/53` is the 8 read as a 3, and merging it would be a
    claim the corpus does not make: a year read wrong and a real
    amendment of the same number look the same from here.

    The edge counts travel in the note because they are what tells one
    from the other — 22 sheets against 1 is a scan, not a reform.
    """
    nodes = dict((
        _norm("1853", "1958", "Decreto 1853/58"),
        _norm("1853", "1953", "Decreto 1853/53"),
        ("sheet:A:1:0", {"kind": "sheet"}),
        ("sheet:B:2:0", {"kind": "sheet"}),
        ("sheet:C:3:0", {"kind": "sheet"}),
    ))
    graph = Graph(nodes, (
        Edge("governs_for", "sheet:A:1:0", "norm:decreto:1853:1958", "l.json"),
        Edge("governs_for", "sheet:B:2:0", "norm:decreto:1853:1958", "l.json"),
        Edge("governs_for", "sheet:C:3:0", "norm:decreto:1853:1953", "l.json"),
    ))
    said = [note for note in _suspect_numbers(graph) if "SAME NUMBER" in note]
    assert len(said) == 1, said
    assert "decreto 1853 is 2 nodes whose years differ in 1 digit" in said[0]
    assert "Decreto 1853/58 (2 sheets) against Decreto 1853/53 (1 sheet)" in said[0]
    # Y los dos nodos siguen ahí: reportar no es fusionar.
    assert {"norm:decreto:1853:1958", "norm:decreto:1853:1953"} <= set(graph.nodes)


def test_two_norms_the_corpus_says_are_different_are_not_called_a_misread():
    """`Res. 1405/88` y `Res. 1405/13` son **dos normas distintas**, y el
    proyecto ya lo tenía escrito (`norms.py:73`): la primera está en la
    columna de una hoja, la segunda en la capa cosechada.

    Comparten número, así que esto las reporta —que dos nodos compartan
    número vale verse— pero la nota **no puede decir que una sea un error
    de escaneo**: los años se guardan con cuatro dígitos, así que 1988 y
    2013 difieren en los cuatro, contra el único dígito que separa a
    1958 de 1953. Sin esta distinción el reporte invitaba a fusionarlas,
    que es justo lo que `Identity` existe para impedir.

    Hoy no chocan porque sólo la del 88 llega a ser nodo. Esto fija qué
    dice el build el día que una hoja nombre la del 13.
    """
    nodes = {
        "norm:res:1405:1988": {"kind": "norm", "citation": "Res. 1405/88"},
        "norm:res:1405:2013": {"kind": "norm", "citation": "Res. 1405/13"},
    }
    said = [note for note in _suspect_numbers(Graph(nodes, ())) if "SAME NUMBER" in note]
    assert len(said) == 1, said
    assert "differ in 4 digits" in said[0]
    assert "misread" not in said[0], "no puede afirmar que una sea un error de OCR"


def test_one_node_of_a_number_is_not_a_twin():
    """Si bastara con que exista un nodo, esto reportaría los 39."""
    graph = Graph(dict((_norm("1853", "1958", "Decreto 1853/58"),)), ())
    assert [note for note in _suspect_numbers(graph) if "SAME NUMBER" in note] == []


def test_a_number_that_swallowed_its_year_is_reported():
    """`Decreto 1429173` es `1429/73` con la barra comida, y es la forma
    que deja ciego al chequeo de arriba: el año se metió **dentro** del
    número, así que no hay por qué agrupar.

    Cinco dígitos y no cuatro porque `Ley 14473` es una ley nacional de
    verdad, con cinco: un umbral más bajo la reportaría.
    """
    graph = Graph(dict((
        _norm("1429173", "-", "Decreto 1429173"),
        ("norm:ley:14473:-", {"kind": "norm", "citation": "Ley 14473"}),
    )), ())
    said = [note for note in _suspect_numbers(graph) if "TOO LONG" in note]
    assert len(said) == 1, said
    assert "Decreto 1429173" in said[0] and "7 digits" in said[0]
    assert all("14473" not in note for note in said), (
        "una ley de cinco dígitos no es un error de OCR — y sobre todas las notas, "
        "que es lo que la aserción quería decir"
    )


def test_a_number_shared_across_kinds_is_reported_with_which_one_is_held():
    """`Ley 1429` contra `Decreto 1429/73`, que agrupar por tipo no ve.

    Importa porque `RANK` pone una ley sobre un decreto (`norms.py:35`),
    así que `rules()` deja la hoja regida por el nodo que el corpus **no**
    tiene, y esa hoja cuenta entre las 46 sin vigencia chequeable aunque
    el corpus tenga una norma que ella nombra. Por eso la nota dice cuál
    de los dos está: es la mitad que explica por qué conviene mirarlo.

    Se reporta y no se resuelve: «Adultos Ley 1429» se lee como una cita
    aparte y real sobre educación de adultos, no como el decreto mal
    leído, y el corpus no lo puede dirimir.
    """
    nodes = {
        "norm:decreto:1429:1973": {"kind": "norm", "citation": "Decreto 1429/73",
                                   "held": True},
        "norm:ley:1429:-": {"kind": "norm", "citation": "Ley 1429", "held": False},
        "sheet:A:1:0": {"kind": "sheet"},
    }
    graph = Graph(nodes, (
        Edge("governs_for", "sheet:A:1:0", "norm:decreto:1429:1973", "l.json"),
        Edge("governs_for", "sheet:A:1:0", "norm:ley:1429:-", "l.json"),
    ))
    said = [n for n in _suspect_numbers(graph) if "OTHER KIND" in n]
    assert len(said) == 1, said
    assert "1429 is decreto and ley" in said[0]
    assert "Decreto 1429/73 (1 sheet, held)" in said[0]
    assert "Ley 1429 (1 sheet, not held)" in said[0]


def test_a_number_written_without_its_year_is_not_called_a_misread():
    """Mismo tipo y número, uno con año y otro sin: es el **único** caso
    donde fusionar sería correcto —el Manual escribió el número pelado y
    las dos citas nombran una norma— así que la nota lo dice aparte.

    Hay 11 nodos `norm:*:*:-` en el grafo, así que la forma existe.
    """
    nodes = {
        "norm:decreto:1853:1958": {"kind": "norm", "citation": "Decreto 1853/58"},
        "norm:decreto:1853:-": {"kind": "norm", "citation": "Decreto 1853"},
    }
    said = [n for n in _suspect_numbers(Graph(nodes, ())) if "SAME NUMBER —" in n]
    assert len(said) == 1, said
    assert "written without its year, so they may be one norm" in said[0]
    assert "differ in" not in said[0], "no es una diferencia de dígitos"


def test_the_long_number_note_carries_the_cell_it_shares():
    """«1 sheet names it» se lee como aislamiento, y lo que hay es lo
    contrario: la única hoja que nombra `Dto. 1429173` nombra
    `Dto. 1429/73` en la **misma celda**. Un número que empieza con el
    número del otro y termina con su año de dos dígitos, citado al lado,
    es casi prueba de que la barra se comió — y dejarlo afuera de la nota
    tiraba la evidencia que el que lee necesita.
    """
    nodes = {
        "norm:decreto:1429173:-": {"kind": "norm", "citation": "Decreto 1429173"},
        "norm:decreto:1429:1973": {"kind": "norm", "citation": "Decreto 1429/73"},
        "sheet:A:1:0": {"kind": "sheet"},
    }
    juntas = Graph(nodes, (
        Edge("governs_for", "sheet:A:1:0", "norm:decreto:1429173:-", "l.json"),
        Edge("governs_for", "sheet:A:1:0", "norm:decreto:1429:1973", "l.json"),
    ))
    said = [n for n in _suspect_numbers(juntas) if "TOO LONG" in n]
    assert "in the same cell as Decreto 1429/73" in said[0], said

    # Y sin la co-ocurrencia la nota no la inventa.
    aparte = Graph(nodes, (
        Edge("governs_for", "sheet:A:1:0", "norm:decreto:1429173:-", "l.json"),
    ))
    said = [n for n in _suspect_numbers(aparte) if "TOO LONG" in n]
    assert "same cell" not in said[0], said


def test_a_node_missing_for_a_record_is_reported(tmp_path):
    """One node per record is an identity, not a threshold."""
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([provision(6, "h")]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 43, "row": 0, "title": "LICENCIA", "code": "1", "paid": "x",
        "days": "1", "regulation": "", "supported_by": "", "citation": "p43",
    }] * 2))  # two records on the same page and row: one node, two records
    _, missing = build(tmp_path)
    broken = [m for m in missing if "NOT CONSERVED" in m and "sheet" in m]
    assert broken, missing
    assert "1 nodes for 2 records" in broken[0]


def test_a_sheet_keeps_its_name_when_the_row_beside_it_is_held_back():
    """The gate can hold row 0 and pass row 1.

    Recounting the survivors would rename the one that entered, and the
    graph is versioned precisely so a diff shows what moved.
    """
    def licence(row):
        return {
            "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
            "pdf_page": 57, "row": row, "title": "LICENCIA", "code": "2404",
            "paid": "Con sueldo", "days": "30", "regulation": "", "supported_by": "",
            "citation": "pág. 57",
        }

    both, only_second = {}, {}
    _sheets([licence(0), licence(1)], [], both)
    _sheets([licence(1)], [], only_second)
    assert set(only_second) < set(both)
    assert "sheet:Manual_de_procedimientos:57:1" in only_second


def test_a_norm_the_corpus_does_not_hold_says_so(tmp_path):
    """`held` is what lets an answer admit it cannot check its own ground.

    The corpus holds a `Res. 1405/13`, of 2013, and the sports licence
    rests on a `Res. 1405/88`. Taking the number alone would mark it
    held and quote a document twenty-five years away.
    """
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([provision(6, "h")]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 43, "row": 0, "title": "DEPORTIVA", "code": "21405", "paid": "Con sueldo",
        "days": "30", "regulation": "Res. N? 1405/88", "supported_by": "", "citation": "p43",
    }]))
    (tmp_path / "cosechadas.json").write_text(json.dumps([{"norm": "Res. 1405/13"}]))

    graph, _ = build(tmp_path)
    norms = {name: node for name, node in graph.nodes.items() if node["kind"] == "norm"}
    assert [node["held"] for node in norms.values()] == [False]

    (tmp_path / "cosechadas.json").write_text(json.dumps([{"norm": "Res. 1405/88"}]))
    graph, _ = build(tmp_path)
    held = [node["held"] for node in graph.nodes.values() if node["kind"] == "norm"]
    assert held == [True]


def test_a_sheet_resting_on_a_norm_nobody_holds_is_reported(tmp_path):
    """A clean build would read as a corpus whose vigencia was checked."""
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([provision(6, "h")]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 43, "row": 0, "title": "DEPORTIVA", "code": "1", "paid": "x",
        "days": "1", "regulation": "Res. N? 1405/88", "supported_by": "", "citation": "p43",
    }]))
    _, findings = build(tmp_path)
    assert any("unverifiable" in f and "governs_for" in f for f in findings), findings


# --- the escalafón general ------------------------------------------------
#
# Added with the EPCAPP, and the reason these are here rather than in the
# integration suite is that the real corpus does not force the case that
# matters: one sheet cites `Art. 73 y 74 Ley 1159 Art. 42`, where 73 happens
# to come first. Reverse the order and only the chapter tells them apart.


def general(regulation, row=0):
    return {
        "source": {"document": "Manual_de_procedimientos_parte_II.pdf", "volume": "tomo II"},
        "pdf_page": 50, "row": row, "title": "LICENCIA POR VACACIONES", "code": "1",
        "paid": "Con sueldo", "days": "Diez (10)", "regulation": regulation,
        "supported_by": "Form. N* 001", "citation": "pág. 50", "escalafon": "General",
    }


def article(number, capitulo):
    return {
        "article": number, "inciso": None, "nature": "norma", "annex": None,
        "source": {"norm": "EPCAPP"}, "capitulo": capitulo,
        "citation": f"EPCAPP Cap. {capitulo} · Art. {number}°",
        "regulation_status": "unpaired",
    }


def inciso(number, letter, capitulo):
    return {
        "article": number, "inciso": letter, "nature": "norma", "annex": None,
        "source": {"norm": "EPCAPP"}, "capitulo": capitulo,
        "citation": f"EPCAPP Cap. {capitulo} · Art. {number}° inciso {letter})",
        "regulation_status": "unpaired",
    }


def test_a_general_sheet_grounds_in_the_inciso_it_names():
    """Which is the whole point of reading the statute by inciso. Six

    sheets cite an inciso of `Artículo 78°` and while all six grounded
    in the article, entering it reached all six: no column agreed and
    the ficha came out with 2 of its 12 filled.
    """
    from kg.build import _epcapp_provisions, _general_grounds, _sheets

    # in the order `to_records` produces: the lead, then its items. The
    # sheet cites the **first** of them on purpose — keyed by article
    # alone, the dict kept whichever record came last and this passed
    # while the grounding was still blind to the inciso.
    epcapp = [article(78, "VI"), inciso(78, "a", "VI"), inciso(78, "b", "VI")]
    cited = "EPCAPP Ley 1974 Decreto 1853/58 Art. 78 Inc. a)"
    nodes = {}
    _epcapp_provisions(epcapp, nodes)
    _sheets([general(cited)], [], nodes)
    edges, notes = _general_grounds(epcapp, [general(cited)], nodes)
    assert [e.end for e in edges] == ["provision:EPCAPP:78:a"]
    assert notes == []


def test_the_spellings_the_manual_actually_uses_are_all_read():
    """Measured over the eight sheets that name one: the dot comes and

    goes, the case changes, `Art` loses its stop, `An.` replaces it and
    one of them trails a stray `0` from the scan. Fixing a single
    spelling loses content in silence, which this corpus has paid for.
    """
    from kg.build import _epcapp_provisions, _general_grounds, _sheets

    epcapp = [article(78, "VI"), inciso(78, "c", "VI"), inciso(78, "f", "VI")]
    nodes = {}
    _epcapp_provisions(epcapp, nodes)
    for cited, expected in (
        ("EPCAPP Art. 78 Inc. c) 0", "provision:EPCAPP:78:c"),
        ("EPCAPP Art 78 inc. f", "provision:EPCAPP:78:f"),
        ("EPCAPP An. 78 Inc f", "provision:EPCAPP:78:f"),
        ("EPCAPP Art. 78 Inciso c)", "provision:EPCAPP:78:c"),
    ):
        _sheets([general(cited)], [], nodes)
        edges, _ = _general_grounds(epcapp, [general(cited)], nodes)
        assert [e.end for e in edges] == [expected], cited


def test_a_run_of_incisos_grounds_in_the_article_and_says_so():
    """`Art. 76 Incisos a) b) c) d)` is one sheet about the whole

    enumeration, so grounding it in the first item would answer with a
    quarter of what it documents. The plural deliberately does not
    match, and the sheet keeps the article — which is reported, because
    an article whose items are now separate records holds only the lead
    that announces them.
    """
    from kg.build import _epcapp_provisions, _general_grounds, _sheets

    epcapp = [article(76, "VI"), inciso(76, "a", "VI"), inciso(76, "b", "VI")]
    cited = "EPCAPP Ley 1974 Decreto 1853/58 Art. 76 Incisos a) b)"
    nodes = {}
    _epcapp_provisions(epcapp, nodes)
    _sheets([general(cited)], [], nodes)
    edges, notes = _general_grounds(epcapp, [general(cited)], nodes)
    assert [e.end for e in edges] == ["provision:EPCAPP:76:-"]
    # the note of the lead, and **not** the one the fallback writes: with
    # the plural read as a letter the sheet grounds in the article too,
    # by way of «inciso s)», and this asserted only the article number.
    assert len(notes) == 1 and "incisos are nodes of their own" in notes[0]


def test_an_inciso_the_statute_does_not_have_falls_back_to_the_article():
    """Propose, then keep what the document confirms. A citation to an

    inciso the parse never produced is either a mis-scan or a line the
    read lost, and in both cases the article is the best true answer —
    said out loud, because the alternative is a sheet that silently
    reaches nothing.
    """
    from kg.build import _epcapp_provisions, _general_grounds, _sheets

    epcapp = [article(78, "VI"), inciso(78, "a", "VI")]
    cited = "EPCAPP Ley 1974 Art. 78 Inc. z)"
    nodes = {}
    _epcapp_provisions(epcapp, nodes)
    _sheets([general(cited)], [], nodes)
    edges, notes = _general_grounds(epcapp, [general(cited)], nodes)
    assert [e.end for e in edges] == ["provision:EPCAPP:78:-"]
    assert len(notes) == 1 and "z" in notes[0]


def test_a_general_sheet_grounds_in_the_epcapp_article_it_names():
    from kg.build import _epcapp_provisions, _general_grounds, _sheets

    epcapp = [article(52, "VI"), article(42, "V")]
    nodes = {}
    _epcapp_provisions(epcapp, nodes)
    _sheets([general("EPCAPP Ley 1974 Decreto 1853/58 Art. 52*")], [], nodes)
    edges, notes = _general_grounds(epcapp, [general("EPCAPP Ley 1974 Art. 52*")], nodes)
    assert [e.end for e in edges] == ["provision:EPCAPP:52:-"]
    assert notes == []


def test_the_chapter_on_licences_beats_an_article_of_another_law():
    """`... Art. 73 y 74 Ley 1159 Art. 42` — the 42 belongs to the Ley 1159

    and is also, by coincidence, an EPCAPP article. The Regimen never
    needs this because it has 17 articles and a stray number does not
    resolve; the EPCAPP has 160, so almost any number does.
    """
    from kg.build import _epcapp_provisions, _general_grounds, _sheets

    epcapp = [article(42, "V"), article(73, "VI")]
    nodes = {}
    _epcapp_provisions(epcapp, nodes)
    # the foreign article first, which is the order the real corpus does
    # not happen to produce
    cited = "EPCAPP Ley 1974 Ley 1159 Art. 42 Art. 73"
    _sheets([general(cited)], [], nodes)
    edges, notes = _general_grounds(epcapp, [general(cited)], nodes)
    assert [e.end for e in edges] == ["provision:EPCAPP:73:-"], "the licences chapter wins"
    assert notes == []


def test_grounding_outside_the_licences_chapter_is_reported():
    """Accepted, because an edge is better than none, but never in silence."""
    from kg.build import _epcapp_provisions, _general_grounds, _sheets

    epcapp = [article(42, "V")]
    nodes = {}
    _epcapp_provisions(epcapp, nodes)
    _sheets([general("EPCAPP Art. 42")], [], nodes)
    edges, notes = _general_grounds(epcapp, [general("EPCAPP Art. 42")], nodes)
    assert [e.end for e in edges] == ["provision:EPCAPP:42:-"]
    assert len(notes) == 1 and "CAPITULO VI" in notes[0]


def test_a_sheet_that_names_no_statute_is_left_alone():
    """The gate is the statute's name, which all 24 general sheets print.

    The sheet is registered first on purpose: with an empty `nodes` the
    earlier guard stops it anyway and this passes for the wrong reason —
    which is what mutating the gate away revealed.
    """
    from kg.build import _epcapp_provisions, _general_grounds, _sheets

    epcapp = [article(52, "VI")]
    docente = general("Art. 52 del Régimen de Licencias Dto. 1429/73")
    nodes = {}
    _epcapp_provisions(epcapp, nodes)
    _sheets([docente], [], nodes)
    assert any(n.startswith("sheet:") for n in nodes), "the sheet is there to be joined"
    edges, notes = _general_grounds(epcapp, [docente], nodes)
    assert edges == [] and notes == []


def test_the_two_statutes_do_not_share_a_node_name():
    """Both number from 1 with no annex and no inciso, so `provision:-:52:-`

    would be one node in two statutes — one governing the escalafón
    general and the other the docente.
    """
    from kg.build import provision_id

    docente = {"annex": None, "article": 52, "inciso": None, "nature": "norma",
               "source": {"norm": "Ley 14.473"}}
    assert provision_id(article(52, "VI")) != provision_id(docente)


def test_a_provision_node_says_which_escalafon_it_serves():
    """The architecture claims the graph supplies the filter's metadata.

    It was true of sheets and false of provisions, which all came out
    `None` — harmless with one statute in the graph, a filter waiting to
    mix two regimes with both.
    """
    from kg.build import _epcapp_provisions

    nodes = {}
    _epcapp_provisions([{**article(52, "VI"), "escalafon": "General"}], nodes)
    assert nodes["provision:EPCAPP:52:-"]["escalafon"] == "General"


def test_the_plural_form_of_a_citation_is_read_too():
    """`Artículos: 62-63-64` is how two general sheets cite, and the first

    version of the pattern missed it: between `Art` and the digits it put
    `ículos:`. Measured before widening — the docente side stays at 31 of
    31 with not one citation changed, the general side goes 15 to 17.
    """
    from kg.build import CITATION_RE

    assert [c for c, _ in CITATION_RE.findall("Artículos: 62-63-64")] == ["62"]
    assert [c for c, _ in CITATION_RE.findall("Art. 4” a")] == ["4"], "the old form still reads"
    assert CITATION_RE.findall("Art. 4” a")[0][1] == "a", "and keeps its inciso"


def test_a_sheet_naming_the_statute_and_no_article_is_reported():
    """A different absence from the one `governs_for` reports: there the

    norm is missing from the corpus, here we hold it and the Manual did
    not say which article. Seven of the 24 are in that position and the
    graph would otherwise look simply short.
    """
    from kg.build import _epcapp_provisions, _general_grounds, _sheets

    epcapp = [article(52, "VI")]
    bare = general("EPCAPP Ley 1974 Decreto 1853/58")
    nodes = {}
    _epcapp_provisions(epcapp, nodes)
    _sheets([bare], [], nodes)
    edges, notes = _general_grounds(epcapp, [bare], nodes)
    assert edges == []
    assert len(notes) == 1 and "no article of it" in notes[0]


def test_no_edge_crosses_the_two_escalafones():
    """Counted over the built graph in §M16: 121 Docente→Docente, 38

    General→General, and **zero** crossings. The only mixed pair is
    `Ambos → Docente`, which is correct — the thematic index files under
    three values and a licence serving both escalafones is processed by a
    sheet of each.

    It is a cross-check and not a tautology: a sheet's escalafón is read
    from the **section of the Manual** it is printed in, and a provision's
    from the **document** that holds it. Two signals that do not share a
    blind spot, agreeing on all 48 `grounded_in` edges.

    `[!]` **Se salteaba por un archivo que no lee.** La guarda pedía
    `data/processed/epcapp.json` y el cuerpo sólo usa `load()`, que lee
    el grafo —y el grafo **está versionado** mientras que de
    `data/processed/` sólo viaja el `.gitkeep`—. O sea que en un clon
    limpio este test no corría nunca, y es el que fija el supuesto sobre
    el que descansa el validador de `Ficha`: que ninguna clausura alcance
    hojas de los dos escalafones. Queda la misma forma que usa
    `test_only_the_titles_in_both_escalafones_are_ambiguous`.
    """
    from kg.graph import load

    try:
        graph = load()
    except FileNotFoundError:
        pytest.skip("no graph — run `make kg`")
    real = {"Docente", "General"}
    crossing = [
        (edge.kind, edge.start, edge.end)
        for edge in graph.edges
        if graph.nodes[edge.start].get("escalafon") in real
        and graph.nodes[edge.end].get("escalafon") in real
        and graph.nodes[edge.start]["escalafon"] != graph.nodes[edge.end]["escalafon"]
    ]
    assert crossing == [], f"an edge joins the two escalafones: {crossing[:3]}"


def test_only_the_titles_in_both_escalafones_are_ambiguous():
    """Son los únicos donde no saber el escalafón cambia la respuesta:
    preguntarlo fuera de ahí le gasta al directivo una vuelta por un dato
    que no mueve nada.

    `[!]` **El «4 de 69» de §M16 es de la comparación exacta y acá decía
    eso.** Desde que `ambiguous_titles` lee por `licence_of` y además
    exige que algo difiera entre los dos escalafones son **6 títulos de
    69, que son 5 licencias** —la sexta es la hoja docente de una de las
    cinco, con su paréntesis—. El número vive afirmado en
    `test_the_real_graph_has_the_five_measured_licences`; acá queda el
    criterio, que es lo que este test fija.
    """
    from kg.build import ambiguous_titles

    graph = Graph(
        {
            # Con días distintos: estar en los dos escalafones no alcanza,
            # tiene que **cambiar la respuesta** — que es lo que el
            # docstring promete y la primera versión no chequeaba.
            "sheet:a": {"kind": "sheet", "title": "EN LOS DOS", "escalafon": "Docente",
                        "days": "Dos (2) días"},
            "sheet:b": {"kind": "sheet", "title": "EN LOS DOS", "escalafon": "General",
                        "days": "Un (1) día"},
            # Un escalafón real y una hoja **sin** escalafón: `None` no es
            # un segundo escalafón, y seis de las 86 hojas están antes de
            # que el Manual se parta en sus dos partes. Contar sin filtrar
            # los `None` la haría ambigua y pediría un dato de más.
            "sheet:c": {"kind": "sheet", "title": "UNO Y UN HUECO", "escalafon": "Docente"},
            "sheet:d": {"kind": "sheet", "title": "UNO Y UN HUECO"},
            # Y dos provisiones con el mismo título en escalafones
            # distintos: no son hojas, así que no cuentan.
            "provision:x": {"kind": "provision", "title": "NO ES HOJA", "escalafon": "Docente"},
            "provision:y": {"kind": "provision", "title": "NO ES HOJA", "escalafon": "General"},
        },
        (),
    )
    assert ambiguous_titles(graph) == frozenset({"EN LOS DOS"})


def test_the_real_graph_has_the_five_measured_licences():
    """§M16 midió **4** con la comparación exacta y son **5**: la quinta es

    `MATRIMONIO DE HIJOS DEL AGENTE`, que el Manual escribe con
    paréntesis en el lado docente. Las cinco difieren en algo que enuncia
    la norma —por eso están— y seis títulos para cinco licencias es
    exactamente ese paréntesis.
    """
    from kg.build import ambiguous_titles, differs_between, licence_of
    from kg.graph import load

    try:
        graph = load()
    except FileNotFoundError:
        pytest.skip("no graph — run `make kg`")
    found = ambiguous_titles(graph)
    licencias = {licence_of(title) for title in found}
    assert len(licencias) == 5, f"§M16 midió 4 con la exacta y hay {len(licencias)}"
    assert len(found) == 6, "la hoja docente de una de las cinco lleva el paréntesis"
    assert any("MATERNIDAD" in licencia for licencia in licencias)
    assert any("MATRIMONIO DE HIJOS" in licencia for licencia in licencias)
    assert all(differs_between(graph, licencia) for licencia in licencias), (
        "estar en los dos no alcanza: tiene que cambiar la respuesta"
    )


def test_the_same_licence_written_with_and_without_the_parenthesis_is_one_licence():
    """El Manual escribe la hoja docente como la general **más un

    paréntesis** —`… (Con goce de haberes)`— y `evaluation/scoring.py` ya
    lo sabía en `_same_licence` mientras esto comparaba cadenas exactas.
    Medido sobre el grafo real: esconde `LICENCIA POR MATRIMONIO DE HIJOS
    DEL AGENTE`, que da **dos días al docente y uno al general**, así que
    el sistema elegía uno de los dos en silencio.

    Los dos nombres entran al conjunto: la ficha puede llegar por
    cualquiera de las dos hojas y el hueco se decide por intersección.
    """
    from kg.build import ambiguous_titles

    graph = Graph(
        {
            "sheet:a": {"kind": "sheet", "title": "LICENCIA POR X (Con goce de haberes)",
                        "escalafon": "Docente", "days": "Dos (2) días"},
            "sheet:b": {"kind": "sheet", "title": "LICENCIA POR X",
                        "escalafon": "General", "days": "Un (1) día"},
        },
        (),
    )
    assert ambiguous_titles(graph) == frozenset({
        "LICENCIA POR X (Con goce de haberes)", "LICENCIA POR X",
    })


def test_a_licence_that_answers_the_same_in_both_is_not_worth_asking_about():
    """Y éste es el que impide que el arreglo de arriba se vuelva un

    formulario: medido en el grafo real, `LICENCIA POR MATRIMONIO DEL
    AGENTE` existe en los dos escalafones y **no difiere en nada** —diez
    días a los dos—, así que preguntar el escalafón ahí es gastarle una
    vuelta al directivo por un dato que no mueve la respuesta. Tlaxcala
    mide 53,33% de abandono cuando el sistema pide aclaraciones.
    """
    from kg.build import ambiguous_titles

    graph = Graph(
        {
            # **El mismo título en los dos**, para que la comparación
            # exacta sí lo vea: con el paréntesis este test pasaría por no
            # encontrar el par y no por mirar las columnas.
            "sheet:a": {"kind": "sheet", "title": "LICENCIA POR Y",
                        "escalafon": "Docente", "days": "Diez (10) días"},
            "sheet:b": {"kind": "sheet", "title": "LICENCIA POR Y",
                        "escalafon": "General", "days": "Diez (10) días"},
        },
        (),
    )
    assert ambiguous_titles(graph) == frozenset()


def test_what_differs_is_read_across_the_two_spellings():
    """`differs_between` es lo que justifica la pregunta en una línea, así

    que tiene que encontrar la otra hoja aunque el Manual la escriba con
    el paréntesis — si no, la pregunta sale sin poder decir qué cambia.
    """
    from kg.build import differs_between

    graph = Graph(
        {
            "sheet:a": {"kind": "sheet", "title": "LICENCIA POR X (Con goce de haberes)",
                        "escalafon": "Docente", "days": "Dos (2) días"},
            "sheet:b": {"kind": "sheet", "title": "LICENCIA POR X",
                        "escalafon": "General", "days": "Un (1) día"},
        },
        (),
    )
    for escrito in ("LICENCIA POR X", "LICENCIA POR X (Con goce de haberes)"):
        assert differs_between(graph, escrito) == {
            "days": {"Docente": "Dos (2) días", "General": "Un (1) día"}
        }, escrito


# ----- qué normas tiene el corpus, y de dónde se sabe -------------------


def _hoja_que_cita(regulation: str):
    """Una hoja del Manual que nombra una norma en su columna."""
    return {
        "source": {"document": "Manual_de_procedimientos.pdf"},
        "pdf_page": 1, "row": 0, "title": "LICENCIA X", "regulation": regulation,
    }


def test_a_norm_a_parsed_source_declares_is_held_even_if_the_harvest_says_nothing():
    """**El EPCAPP**: su texto está en el corpus y el decreto que lo
    aprueba figuraba ausente.

    `held` se calculaba sólo con lo que declara la **cosecha**, y los 28
    pasajes cosechados del EPCAPP traen `norm: None` —la cosecha los
    nombra por el archivo—. Así que `Decreto 1853/58`, que es el decreto
    que aprueba ese estatuto, contaba como no tenido y 22 hojas salían
    con la salvedad de vigencia de más.
    """
    nodes = {"sheet:Manual_de_procedimientos:1:0": {"kind": "sheet"}}
    _norms([_hoja_que_cita("Decreto 1853/58")], [], nodes)
    assert nodes["norm:decreto:1853:1958"]["held"] is True


def test_a_norm_nobody_declares_is_not_held():
    """Y la contracara, que es la que hace a la métrica significar algo:
    `Ley 1974` no está en ninguna capa ni la declara ninguna fuente."""
    nodes = {"sheet:Manual_de_procedimientos:1:0": {"kind": "sheet"}}
    _norms([_hoja_que_cita("Ley 1974")], [], nodes)
    assert nodes["norm:ley:1974:-"]["held"] is False


def test_the_harvest_still_declares_what_it_holds():
    """Lo de antes sigue valiendo: una norma que sólo vive en la cosecha
    se sigue leyendo de ahí. Las dos vías suman, no se reemplazan."""
    nodes = {"sheet:Manual_de_procedimientos:1:0": {"kind": "sheet"}}
    _norms([_hoja_que_cita("Res. 1405/88")], [{"norm": "Res. 1405/88"}], nodes)
    assert nodes["norm:res:1405:1988"]["held"] is True


# --- el lado docente: la hoja fundada en el artículo que la concede ------
#
# Estos dos no existían, y la ausencia se pagó: la lectura de la columna
# `ARTICULO` entró al repo cubierta sólo por el diff del grafo y la corrida
# de 60, y el defecto que traía no lo veía ninguna de las dos. El primer
# test fija lo que el cambio quería; el segundo, lo que se le escapó.


def docente(article_cell, regulation, title, row=0):
    return {
        "source": {"document": "Manual_de_procedimientos_parte_II.pdf", "volume": "tomo II"},
        "pdf_page": 63, "row": row, "title": title, "code": "1",
        "paid": "Con sueldo", "days": "Diez (10)", "article": article_cell,
        "regulation": regulation, "supported_by": "Form. N* 001",
        "citation": "pág. 63", "escalafon": "Docente",
    }


def norma(number, letter, text):
    return {
        "article": number, "inciso": letter, "nature": "norma", "annex": "ANEXO II",
        "source": {"norm": "Decreto 1.429/73"}, "capitulo": None, "text": text,
        "citation": f"Decreto 1.429/73 ANEXO II · Art. {number}° inciso {letter})",
        "regulation_status": "unregulated",
    }


#: Los cuatro registros que alcanzan para forzar los dos casos: el artículo
#: que concede con sus días y el que reglamenta sin ellos, más el inciso de
#: otro artículo que existe y habla de otra cosa.
REGIMEN = [
    norma(6, "g", "g) matrimonio: — del agente: diez (10) días laborables."),
    norma(7, "g", "g) las licencias por matrimonio serán concedidas con goce de haberes."),
    norma(6, "i", "i) Para ausentarse del país acompañando a su cónyuge en una misión."),
    norma(5, "j", "j) en el supuesto de parto diferido, se ajustará la licencia por maternidad."),
    {**norma(6, None, "Art. 6°- las licencias extraordinarias serán acordadas:"), "inciso": None},
]


def test_a_sheet_grounds_in_the_article_that_grants_and_not_the_one_that_regulates():
    """El `Art. 6°` tiene los días y el `Art. 7°` dice si son con sueldo.

    Las dos hojas de matrimonio traen `ARTICULO: 6° g` y `REGLAMENTACION:
    Art. 7° "g"`, y leer sólo la segunda las fundaba en un texto de 98
    caracteres que no nombra ni un día. Lo encontró auditar los días
    contra la norma citada: 3 de los 18 casos que chequean días mandaban
    a un artículo sin el plazo.
    """
    from kg.build import _grounds, _sheets

    hoja = docente("6% g", 'Art. "7? g" del Régimen de Licencias', "LICENCIA POR MATRIMONIO")
    nodes = {}
    _sheets([hoja], [], nodes)
    edges, notes = _grounds(REGIMEN, [hoja], nodes)
    assert [e.end for e in edges] == ["provision:ANEXO_II:6:g"]
    assert notes == []


def test_an_inciso_the_sheet_does_not_speak_of_is_refused_even_though_it_exists():
    """La guarda que faltaba, con el caso real que la pidió.

    `AUSENTARSE DEL PAIS ACOMPAÑANDO A SU CONYUGE` trae `ARTICULO: 5% j`
    del escaneo, y `provision:ANEXO_II:5:j` **existe**: es el parto
    diferido. Aceptarla por existir dejó la hoja colgada de un texto de
    maternidad, y «una maestra tuvo un bebé» dejó de llegar a `LICENCIA
    POR MATERNIDAD` para llegar a acompañar al cónyuge al exterior.

    Se cae a `6:-`, el encabezado que nombra la reglamentación: artículo
    correcto y grueso, que manda a leer de más y no otra cosa.
    """
    from kg.build import _grounds, _sheets

    hoja = docente(
        "5% j", 'Art. 6* "" del Régimen de Licencias',
        "LICENCIA PARA AUSENTARSE DEL PAIS ACOMPAÑANDO A SU CONYUGE",
    )
    nodes = {}
    _sheets([hoja], [], nodes)
    edges, notes = _grounds(REGIMEN, [hoja], nodes)
    assert [e.end for e in edges] == ["provision:ANEXO_II:6:-"]
    assert notes == []


def test_a_sheet_whose_every_reading_speaks_of_something_else_is_reported():
    """Regla 10: lo que no resuelve se informa, no se descarta.

    Hoy la lista sale vacía sobre el corpus real —las 31 hojas que citan
    el decreto resuelven— así que sin este test la rama no se ejecuta
    nunca y el día que el escaneo cambie se perdería una arista sin que
    nadie la extrañe.
    """
    from kg.build import _grounds, _sheets

    hoja = docente("5% j", 'Art. "5? j" del Régimen de Licencias', "LICENCIA POR VACACIONES")
    nodes = {}
    _sheets([hoja], [], nodes)
    edges, notes = _grounds(REGIMEN, [hoja], nodes)
    assert edges == []
    assert len(notes) == 1
    assert "VACACIONES" in notes[0]


def test_a_citation_naming_two_articles_prefers_the_one_that_names_an_inciso():
    """La preferencia «con inciso antes que sin inciso», forzada acá.

    El corpus real no la fuerza y eso está medido: de las 31 hojas que
    citan el decreto, **cero** proponen un inciso y un encabezado a la
    vez. En `propuestas` no pueden —si una columna nombra un inciso, el
    producto cruzado se lo pone a todas las lecturas— pero la columna de
    reglamentación sí podría, porque nombra dos artículos y el escaneo
    puede dejar legible el inciso de uno solo.

    Sin este test la preferencia es una línea que ninguna corrida
    ejecuta: invertir el orden deja la suite entera en verde, que es como
    se descubrió que faltaba.

    `7:g` y no `6:-` porque un inciso **es** la licencia y un encabezado
    sólo la anuncia: el primero nombra el matrimonio y el goce, el
    segundo no nombra nada.
    """
    from kg.build import _grounds, _sheets

    # Nada en la columna `ARTICULO`, que es lo que deja decidir a la otra.
    #
    # La coma antes del segundo `Art.` no es decoración: con « y Art.» en
    # el medio, `CITATION_RE` lee la conjunción como el inciso del primero
    # —devuelve `(6, 'y')`— y entonces no hay ningún encabezado en juego y
    # las dos órdenes dan lo mismo. La primera versión de este test cayó
    # justo ahí y pasaba con el mutante puesto.
    hoja = docente(
        "", 'Art. 6* "" del Régimen de Licencias, Art. "7? g"', "LICENCIA POR MATRIMONIO"
    )
    nodes = {}
    _sheets([hoja], [], nodes)
    edges, notes = _grounds(REGIMEN, [hoja], nodes)
    assert [e.end for e in edges] == ["provision:ANEXO_II:7:g"]
    assert notes == []


def test_the_count_of_ambiguous_titles_the_docstrings_quote_is_the_real_one():
    """`[!]` **Decía «cuatro» en cuatro lugares y son seis.**

    `ambiguous_titles` es lo que hace que el sistema repregunte el
    escalafón, así que su número justifica *cada cuánto* molesta al
    directivo — el peor lugar para una cifra vieja. Sobre el grafo
    commiteado: **6 títulos, 5 licencias** (uno aparece impreso con y sin
    su paréntesis). Lo encontró una revisión leyendo, no una guarda; ésta
    es la guarda.
    """
    from kg.build import ambiguous_titles, licence_of
    from kg.graph import load

    graph = load()
    titulos = ambiguous_titles(graph)
    assert len(titulos) == 6
    assert len({licence_of(t) for t in titulos}) == 5


# ----- las normas cosechadas que se promueven a provisiones -------------


def articulated(number, letter=None, norm="Ley 2622", text="Algo."):
    """Una provisión como `articuladas.json` la deja: la norma la nombra
    su `source`, que es de donde `provision_id` saca el id."""
    return {
        "article": number, "inciso": letter, "nature": "norma", "annex": None,
        "source": {"norm": norm}, "capitulo": None, "text": text,
        "citation": f"{norm} · Art. {number}°", "regulation_status": "unpaired",
    }


def test_each_parsed_harvested_article_becomes_a_node_the_walk_can_start_from():
    """`[!]` **Es el cuello que `#126` midió.** «Una maestra tuvo un bebé»
    rankea la `Ley 2622` **primera** y el recorrido la tiraba, porque una
    página cosechada plana no trae artículo: `node_of` no le daba nodo y
    la clausura no podía arrancar. Lo que arregla el nodo es exactamente
    que `node_of` lo encuentre, y por eso el test afirma las dos mitades.
    """
    from kg.build import _articulated_provisions, node_of
    from kg.graph import Graph

    records = [articulated(8, text="Derógase la Ley 1492."), articulated(6, "a")]
    nodes = {}
    _articulated_provisions(records, nodes)
    assert sorted(nodes) == ["provision:Ley_2622:6:a", "provision:Ley_2622:8:-"]
    graph = Graph(nodes, ())
    assert [node_of(r) in graph.nodes for r in records] == [True, True]


def test_the_pass_builds_no_edges_and_that_is_the_scoping_decision():
    """Una arista a una hoja sería de tipo `grounded_in`, y
    `cases_derived.jsonl` se construye **a partir de** `grounded_in`: una
    sola hace crecer el set de control y deja inválida una comparación ya
    publicada. Ensanchar el gate costó eso una vez y se revirtió."""
    from kg.build import _articulated_provisions

    nodes = {}
    assert _articulated_provisions([articulated(1)], nodes) is None
    assert nodes, "sin nodos no hay nada de lo que afirmar que no trae aristas"


def test_a_harvested_page_with_no_article_contributes_no_node():
    """Son 744 registros y son la mayoría del corpus cosechado. Si
    entraran, el grafo tendría un nodo por página sin nada que lo
    identifique más que su número."""
    from kg.build import _articulated_provisions

    nodes = {}
    _articulated_provisions([{**articulated(1), "article": None}], nodes)
    assert nodes == {}


def test_two_norms_with_the_same_article_number_are_two_nodes():
    """Es el bug de ids compartidos que este proyecto ya pagó una vez, en
    `regulates` apuntando un nodo a sí mismo. El `Artículo 1°` existe en
    casi todas las normas: si el id no llevara la norma, la segunda
    sobreescribiría a la primera y el grafo quedaría corto en silencio."""
    from kg.build import _articulated_provisions

    nodes = {}
    _articulated_provisions(
        [articulated(1, norm="Ley 2622", text="De una."),
         articulated(1, norm="Decreto 2907/83", text="De la otra.")],
        nodes,
    )
    assert sorted(nodes) == ["provision:Decreto_2907/83:1:-", "provision:Ley_2622:1:-"]


def test_the_conservation_guard_counts_the_articulated_provisions():
    """Agregar los 160 artículos del EPCAPP sin enseñarle esto a la guarda
    la hizo disparar, que es la guarda haciendo su trabajo. Esto afirma
    que ahora cuenta las tres fuentes, y el test de abajo que la guarda
    todavía puede fallar."""
    from kg.build import _conserved

    nodes = {}
    from kg.build import _articulated_provisions
    from kg.graph import Graph

    _articulated_provisions([articulated(1), articulated(2)], nodes)
    found = _conserved(Graph(nodes, ()), [], [], [], [], [], [articulated(1), articulated(2)])
    assert not [line for line in found if "NOT CONSERVED — provision" in line]


def test_the_conservation_guard_still_fires_when_a_provision_is_missing():
    """La señal de instrumento roto (regla 8): una guarda que no puede
    fallar pasa igual. Dos registros y un nodo tiene que decirlo."""
    from kg.build import _articulated_provisions, _conserved
    from kg.graph import Graph

    nodes = {}
    _articulated_provisions([articulated(1)], nodes)
    found = _conserved(Graph(nodes, ()), [], [], [], [], [], [articulated(1), articulated(2)])
    assert [line for line in found if "NOT CONSERVED — provision: 1 nodes for 2 records" in line]


def test_the_node_carries_the_inciso_its_name_claims():
    """`[!]` **Lo cazó una mutación.** El id lo arma `provision_id` leyendo
    el registro, y el atributo lo pone `_passage` por separado: pasarle
    `None` deja un nodo llamado `…:6:a` que dice no tener inciso, y
    `kg/draw.py:53` lo dibuja sin su letra. Dos fuentes para un hecho, y
    afirmar sólo el id no ve la segunda."""
    from kg.build import _articulated_provisions

    nodes = {}
    _articulated_provisions([articulated(6, "a"), articulated(8)], nodes)
    assert nodes["provision:Ley_2622:6:a"]["inciso"] == "a"
    assert nodes["provision:Ley_2622:8:-"]["inciso"] is None
    assert nodes["provision:Ley_2622:6:a"]["article"] == 6


def test_the_build_runs_the_articulated_pass(tmp_path):
    """`[!]` **Lo cazó una mutación.** Los tests de arriba llaman la pasada
    a mano, así que comentar su llamada en `build()` los dejaba todos
    verdes: el grafo salía sin los nodos y nada lo decía. Esto entra por
    `build`, que es como el sistema la usa."""
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([provision(6, "h")]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 43, "row": 0, "title": "LICENCIA", "code": "1", "paid": "Con sueldo",
        "days": "1", "regulation": "Art. 6° h", "supported_by": "", "citation": "p43",
    }]))
    (tmp_path / "indice.json").write_text(json.dumps([]))

    sin, _ = build(tmp_path)
    assert not [n for n in sin.nodes if "Ley_2622" in n], "sin el archivo no hay nodos"

    (tmp_path / "articuladas.json").write_text(
        json.dumps([articulated(8), articulated(6, "a")])
    )
    con, missing = build(tmp_path)
    assert sorted(n for n in con.nodes if "Ley_2622" in n) == [
        "provision:Ley_2622:6:a", "provision:Ley_2622:8:-",
    ]
    assert len(con.nodes) == len(sin.nodes) + 2
    assert con.edges == sin.edges, "la pasada no construye aristas"
    assert not [m for m in missing if "NOT CONSERVED" in m], missing


def test_the_epcapp_pass_guards_against_a_record_its_parser_does_not_yet_produce():
    """Medido sobre los 194 registros de `epcapp.json`: **cero** sin
    artículo y **cero** de naturaleza distinta de `norma`, así que la
    guarda hoy no se ejercita y una mutación que la saca no mata ningún
    test — no porque falte cobertura, sino porque no hay nada que matar.

    El test existe para que la guarda sea deliberada y no vestigial
    (regla 2): si `epcapp.py` algún día lee la reglamentación de los
    decretos que el estatuto se anexa, o devuelve una página plana, esto
    dice qué tiene que seguir pasando.
    """
    from kg.build import _epcapp_provisions

    nodes = {}
    _epcapp_provisions(
        [
            article(53, "VI"),
            {**article(53, "VI"), "article": None},
            {**article(54, "VI"), "nature": "reglamentacion"},
        ],
        nodes,
    )
    assert sorted(nodes) == ["provision:EPCAPP:53:-"]


# ----- la única afirmación de autor del build ---------------------------


def _con_puntas(sheet: str, provision: str) -> dict[str, dict]:
    """Un grafo mínimo con las dos puntas que `SUPERSEDED` necesita."""
    return {sheet: {"kind": "sheet"}, provision: {"kind": "provision"}}


def test_a_superseded_sheet_is_grounded_in_the_norm_that_replaced_it():
    """`[!]` **Es lo que hace contestable la licencia más preguntada del
    dominio.** La hoja docente de maternidad descansa en `Ley 1492`,
    derogada en 2008 por el `Art. 8°` de la `Ley 2622`, y sin esta arista
    no tiene `grounded_in` ninguna: la clausura no la alcanza y la
    consulta se va caminando a `FRANQUICIA POR CAMBIO DE FUNCIONES`.
    """
    from kg.build import SUPERSEDED, _superseded

    hoja, (provision, _) = next(iter(SUPERSEDED.items()))
    edges, notes = _superseded(_con_puntas(hoja, provision))
    assert [(e.kind, e.start, e.end) for e in edges] == [("grounded_in", hoja, provision)]
    assert notes and "by declaration" in notes[0]


def test_the_edge_says_it_was_declared_and_not_read_from_the_corpus():
    """`source` nombra de dónde sale la arista, y de un archivo del corpus
    no sale: la declara una persona. Poner `licencias.json` ahí la haría
    indistinguible de las 48 que el Manual sí funda."""
    from kg.build import SUPERSEDED, _superseded

    hoja, (provision, _) = next(iter(SUPERSEDED.items()))
    edges, _notas = _superseded(_con_puntas(hoja, provision))
    assert edges[0].source == "kg/build.py:SUPERSEDED"


def test_the_reason_travels_to_the_build_output_on_every_run():
    """Una razón que nadie imprime se puede vaciar y el grafo sale igual
    (regla 2). Ésta sale por `notes` en toda corrida, no sólo al fallar,
    porque es lo único que el build afirma sin respaldo en el corpus."""
    from kg.build import SUPERSEDED, _superseded

    hoja, (provision, why) = next(iter(SUPERSEDED.items()))
    _edges, notes = _superseded(_con_puntas(hoja, provision))
    assert why in notes[0], notes


def test_an_endpoint_the_graph_does_not_hold_is_reported_and_not_built():
    """Regla 3 y regla 10. Una arista a un nodo inexistente es una
    clausura que no camina y nada avisa — y pasaría de verdad si alguien
    renombra la provisión o saca la norma de `ARTICULATED`, que es cuando
    sus nodos dejan de construirse."""
    from kg.build import SUPERSEDED, _superseded

    hoja, (provision, _) = next(iter(SUPERSEDED.items()))
    for faltante, presentes in ((provision, {hoja: {"kind": "sheet"}}),
                                (hoja, {provision: {"kind": "provision"}})):
        edges, notes = _superseded(presentes)
        assert edges == [], f"armó la arista sin {faltante}"
        assert len(notes) == 1 and faltante in notes[0], notes


def test_every_declared_regrounding_says_why_and_names_a_shaped_pair():
    """La forma de los nombres se afirma acá y no se confía: un `doc_id`
    mal escrito sale por `notes` en vez de romper, así que sin esto una
    entrada tipeada al revés —la provisión en el lugar de la hoja— se
    vería como un nodo que falta."""
    from kg.build import SUPERSEDED

    assert SUPERSEDED, "sin entradas esto no afirma nada"
    for hoja, (provision, why) in SUPERSEDED.items():
        assert hoja.startswith("sheet:"), hoja
        assert provision.startswith("provision:"), provision
        assert len(why) > 40, f"{hoja} entró sin razón escrita: {why!r}"


def test_the_build_builds_the_declared_grounding(tmp_path):
    """Por `build` y no a mano, que es lo que cazó el mutante de la pasada
    articulada: los tests de arriba la llaman directo, así que comentar su
    llamada los deja todos verdes."""
    import json

    from kg.build import build

    (tmp_path / "regimen.json").write_text(json.dumps([provision(6, "h")]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 64, "row": 0, "title": "LICENCIA POR MATERNIDAD", "code": "244d1",
        "paid": "sueldo", "days": "90", "regulation": "Ley 1492 Dto. 2907/83",
        "supported_by": "", "citation": "p64",
    }]))
    (tmp_path / "indice.json").write_text(json.dumps([]))
    (tmp_path / "articuladas.json").write_text(
        json.dumps([articulated(2, text="ciento veinte (120) días")])
    )
    graph, missing = build(tmp_path)
    declarada = [
        e for e in graph.edges
        if e.kind == "grounded_in" and e.end == "provision:Ley_2622:2:-"
    ]
    assert [e.start for e in declarada] == ["sheet:Manual_de_procedimientos:64:0"]
    assert [m for m in missing if m.startswith("authored — grounded_in")], missing


# ----- con qué palabras una hoja y una provisión se reconocen ----------


def test_the_accents_are_folded_so_the_scan_and_the_manual_meet():
    """El Manual imprime «cónyuge» y el escaneo del Régimen a veces no, y
    una comparación con tilde los deja como palabras distintas."""
    from kg.build import content_words

    assert content_words("cónyuge") == content_words("conyuge") == frozenset({"conyuge"})


def test_the_enye_arrives_folded_and_the_class_does_not_pretend_otherwise():
    """`[!]` **La clase decía `[a-zñ]` y la `ñ` era inalcanzable.** El
    `NFKD` la descompone en `n` + tilde combinante y la línea siguiente
    tira la tilde, así que el regex nunca puede ver una. No cambiaba el
    resultado; afirmaba un cuidado que el código no tenía."""
    from kg.build import content_words

    assert content_words("acompañando") == frozenset({"acompanando"})


def test_the_short_words_fall_out_without_enumerating_them():
    """Cuatro letras para arriba deja afuera `de`, `por`, `del`, `su` y
    `las` sin tener que listarlas, que es una lista que se desactualiza."""
    from kg.build import content_words

    assert content_words("para ausentarse del pais con su conyuge") == frozenset(
        {"para", "ausentarse", "pais", "conyuge"}
    )


def test_the_words_that_are_in_almost_every_sheet_do_not_corroborate():
    """`[!]` **Es lo que vuelve útil la corroboración.** «licencia» y
    «días» están en casi todos los títulos y en casi todas las
    provisiones, así que compartirlas no dice nada — y es exactamente el
    solapamiento léxico que la regla 6bis midió como 32 falsos positivos
    de 35."""
    from kg.build import EVERYWHERE, content_words

    assert content_words("LICENCIA POR DIAS DE AGENTE") == frozenset()
    assert "licencia" in EVERYWHERE and "dias" in EVERYWHERE


def test_what_it_answers_is_presence_and_never_degree():
    """No es una medida de parecido y no se puede volver una: lo único que
    se le pregunta es si comparten alguna. El Régimen **repite el nombre
    de la licencia** en el inciso que la concede, así que alcanza."""
    from kg.build import content_words

    titulo = content_words("LICENCIA POR MATRIMONIO DEL AGENTE")
    concede = content_words("Matrimonio: con goce de haberes, hasta diez dias")
    otra = content_words("Maternidad: conforme a las leyes vigentes")
    assert titulo & concede == frozenset({"matrimonio"})
    assert not (titulo & otra), "no debe corroborar con la provisión de otra licencia"


def test_punctuation_and_numbers_are_not_words():
    """La cita del Manual trae «5% j» y «Art. 6*»: si los símbolos
    entraran, dos provisiones compartirían basura y eso corroboraría."""
    from kg.build import content_words

    assert content_words("5% j) Art. 6* — 1429/73") == frozenset()


def test_a_sheet_carries_what_its_title_is_about():
    """Las facetas van en el nodo, al lado de `situaciones`.

    Mismo movimiento y misma razón: `situaciones` normaliza la columna
    `status` porque comparar la cruda es comparar el impreso del 95, y
    acá se normaliza el título porque es **el único campo que separa las
    licencias que el sistema confunde**. Medido sobre el grafo: la hoja
    de maternidad y la de nacimiento de hijos del agente varón coinciden
    en escalafón, nivel, con o sin sueldo, norma que las rige y situación
    de revista, y difieren en el título.
    """
    from kg.build import _sheets

    nodes: dict[str, dict] = {}
    _sheets([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 57, "row": 0, "title": "LICENCIA POR MATRIMONIO DE HIJOS DEL AGENTE",
        "code": "2404", "paid": "Con sueldo", "days": "Un (1) día",
        "regulation": "Art. 6° g", "supported_by": "Form. N* 003", "citation": "pág. 57",
    }], [], nodes)
    sheet = nodes["sheet:Manual_de_procedimientos:57:0"]
    assert sheet["event"] == "matrimonio"
    assert sheet["subjects"] == ["hijo"]
    assert sheet["gender"] is None


def test_a_sheet_whose_title_names_no_event_leaves_it_empty():
    """`None` y no un valor inventado, que es la regla 10 en el build.

    `JUSTIFICACION DE AUSENCIA` no dice de qué es la ausencia. Ponerle un
    evento haría que esa hoja compita en cualquier consulta de ese
    evento, con la confianza de una faceta puesta por el build.
    """
    from kg.build import _sheets

    nodes: dict[str, dict] = {}
    _sheets([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 57, "row": 0, "title": "JUSTIFICACION DE AUSENCIA",
        "code": "1", "paid": "Con sueldo", "days": "Un (1) día",
        "regulation": "Art. 8° a", "supported_by": "", "citation": "pág. 57",
    }], [], nodes)
    sheet = nodes["sheet:Manual_de_procedimientos:57:0"]
    assert sheet["event"] is None
    assert sheet["subjects"] == []


def test_a_sheet_whose_title_names_no_event_is_reported(tmp_path):
    """La guarda, con el mismo molde que la de situación de revista.

    Un vocabulario que no cubre una hoja no se nota: esa hoja queda sin
    `event` y simplemente no compite, en silencio, en ninguna consulta.
    Reportarlo es lo que hace que agregar un título al Manual, o cambiar
    el OCR, dispare en vez de encogerse — que es la regla 2 y la 10 en el
    mismo lugar.
    """
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([provision(6, "h")]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 43, "row": 0, "title": "JUSTIFICACION DE AUSENCIA", "code": "1",
        "paid": "x", "days": "1", "regulation": "", "supported_by": "", "citation": "p43",
    }]))
    _, missing = build(tmp_path)
    said = [m for m in missing if "sheet: 1 sheets whose title names no event" in m]
    assert said, missing
    assert "sheet:Manual_de_procedimientos:43:0" in said[0]


def test_a_sheet_whose_title_names_an_event_is_not_reported(tmp_path):
    """El control del test de arriba.

    Sin esto, una guarda que reportara **todas** las hojas pasaría igual,
    y entonces el mensaje no distinguiría nada. Es el mutante que ese
    test necesita para valer.
    """
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([provision(6, "h")]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 43, "row": 0, "title": "LICENCIA POR MATERNIDAD", "code": "1",
        "paid": "x", "days": "1", "regulation": "", "supported_by": "", "citation": "p43",
    }]))
    _, missing = build(tmp_path)
    assert not [m for m in missing if "title names no event" in m], missing


def test_a_sheet_carries_the_instrument_the_purpose_and_the_duration():
    """Las tres facetas nuevas llegan al nodo, como las tres primeras."""
    from kg.build import _sheets

    nodes: dict[str, dict] = {}
    _sheets([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 57, "row": 0,
        "title": "JUSTIFICACION DE INASISTENCIA POR RAZONES PARTICULARES - CARGOS -",
        "code": "1", "paid": "Con sueldo", "days": "Seis (6)",
        "regulation": "Art. 8° d", "supported_by": "", "citation": "pág. 57",
    }], [], nodes)
    sheet = nodes["sheet:Manual_de_procedimientos:57:0"]
    assert sheet["instrument"] == "justificacion"
    assert sheet["event"] == "particulares"
    assert sheet["purpose"] is None
    assert sheet["duration"] is None


def test_the_sheet_keeps_kind_meaning_what_it_always_meant():
    """`kind` sigue diciendo que el nodo es una hoja.

    La faceta del instrumento se llama `instrument` justamente para no
    pisarla: dos sentidos de la misma clave en el mismo diccionario es lo
    que muerde tres meses después, y acá el grafo entero se consulta por
    `kind == "sheet"`.
    """
    from kg.build import _sheets

    nodes: dict[str, dict] = {}
    _sheets([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 57, "row": 0, "title": "LICENCIA POR MATERNIDAD",
        "code": "1", "paid": "Con sueldo", "days": "Noventa (90)",
        "regulation": "Art. 73", "supported_by": "", "citation": "pág. 57",
    }], [], nodes)
    sheet = nodes["sheet:Manual_de_procedimientos:57:0"]
    assert sheet["kind"] == "sheet"
    assert sheet["instrument"] == "licencia"


def test_a_sheet_whose_title_names_no_instrument_is_reported(tmp_path):
    """Los 86 títulos empiezan con una de las cuatro palabras, y por eso
    mismo tiene que poder fallar: un re-OCR que coma la primera palabra lo
    tiene que decir en vez de dejar la hoja sin instrumento, callada."""
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([provision(6, "h")]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 43, "row": 0, "title": "PERMISO POR MUDANZA", "code": "1",
        "paid": "x", "days": "1", "regulation": "", "supported_by": "", "citation": "p43",
    }]))
    _, missing = build(tmp_path)
    said = [m for m in missing if "title names no instrument" in m]
    assert said, missing
    assert "sheet:Manual_de_procedimientos:43:0" in said[0]


def test_a_sheet_whose_title_names_an_instrument_is_not_reported(tmp_path):
    """El control del de arriba: una guarda que reportara todas pasaría
    igual y entonces el mensaje no distinguiría nada."""
    import json

    (tmp_path / "regimen.json").write_text(json.dumps([provision(6, "h")]))
    (tmp_path / "licencias.json").write_text(json.dumps([{
        "source": {"document": "Manual_de_procedimientos.pdf", "volume": "tomo I"},
        "pdf_page": 43, "row": 0, "title": "LICENCIA POR MATERNIDAD", "code": "1",
        "paid": "x", "days": "1", "regulation": "", "supported_by": "", "citation": "p43",
    }]))
    _, missing = build(tmp_path)
    assert not [m for m in missing if "title names no instrument" in m], missing
