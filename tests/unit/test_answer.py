"""Tests for the piece that joins the retriever to the graph.

What matters here is the failure mode this stage introduces and no earlier
one has. The stages fail **loudly** — nothing comes back, or something
visibly foreign does. This one fails **full**: twelve columns with their
citation and their support, every one of them from the wrong sheet. So most
of these pin that the entry is chosen the way §M17 measured, and not the
obvious way, which answered from the wrong sheet 11 times of 38.
"""

from dataclasses import dataclass

import pytest

from answer import AFFINITY, resolve
from kg.ficha import Case
from kg.graph import Graph
from kg.vocabulary import Edge
from rag.retrievers.hybrid import Retrieved


@dataclass
class Returning:
    """A stand-in for `Hybrid` that hands back the passages it was given.

    `resolve` calls `search` and `affinity`, and a real `Hybrid` loads a
    1 GB model to answer either. The predicate is kept so a test can check
    the escalafón filter reached the retriever.

    `close` defaults above the floor: these tests are about what happens
    **once** there is something to talk about. The gate itself has its own
    tests, which set it below.
    """

    records: list[dict]
    keep_seen: object = None
    close: float = 0.9

    def affinity(self, question, keep=None):  # noqa: ANN001, ANN201, ARG002
        return self.close

    def search(self, question, top=10, keep=None, also=()):  # noqa: ANN001, ANN201, ARG002
        self.keep_seen = keep
        kept = [r for r in self.records if keep is None or keep(r)]
        return [Retrieved(record=r, rank=i) for i, r in enumerate(kept[:top], start=1)]


def passage(article, inciso=None, nature="norma", **extra):
    return {
        "article": article, "inciso": inciso, "nature": nature, "annex": "ANEXO II",
        "text": f"Art. {article}", "corpus": "regimen", **extra,
    }


def grafo(*, with_sheet_on: str) -> Graph:
    """Two provisions; only `with_sheet_on` has a sheet behind it."""
    nodes = {
        "provision:ANEXO_II:3:-": {"kind": "provision", "escalafon": "Docente"},
        "provision:ANEXO_II:7:h": {"kind": "provision", "escalafon": "Docente"},
        "sheet:M:43:0": {
            "kind": "sheet", "escalafon": "Docente", "title": "LICENCIA DEPORTIVA",
            "days": "Treinta (30)", "paid": "Con sueldo",
        },
    }
    return Graph(nodes, (Edge("grounded_in", "sheet:M:43:0", with_sheet_on, "t"),))


def test_it_enters_from_the_first_passage_whose_closure_reaches_a_sheet():
    """And not from the first that is merely a node, which §M17 measured

    answering from the wrong sheet 11 times of 38 — with a full ficha.
    """
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    hybrid = Returning([passage(3), passage(7, "h")])
    answer = resolve(Case(asked="x", escalafon="Docente"), graph, hybrid)
    assert answer.considered == ("provision:ANEXO_II:3:-", "provision:ANEXO_II:7:h")
    assert answer.entry == "provision:ANEXO_II:7:h", "the second, because the first has no sheet"
    assert answer.ficha and answer.ficha.fields["days"].value == "Treinta (30)"


def test_the_first_node_wins_when_it_is_the_one_with_the_sheet():
    graph = grafo(with_sheet_on="provision:ANEXO_II:3:-")
    hybrid = Returning([passage(3), passage(7, "h")])
    answer = resolve(Case(asked="x", escalafon="Docente"), graph, hybrid)
    assert answer.entry == "provision:ANEXO_II:3:-"


def test_a_passage_the_graph_does_not_hold_is_not_an_entry():
    """Of the 1.667 retrievable passages only 284 are nodes, and 639 more

    have a name with nothing behind it — the Estatuto, which nobody built.
    So membership is checked and not just a non-None name.
    """
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    hybrid = Returning([passage(99, "z"), passage(7, "h")])
    answer = resolve(Case(asked="x", escalafon="Docente"), graph, hybrid)
    assert answer.considered == ("provision:ANEXO_II:7:h",)


def test_nothing_in_the_graph_means_no_ficha_and_a_reason():
    """Rather than an empty ficha, which would read as a licence with no

    conditions. The answer is then the passage's own text, which is the
    caller's business and not a ficha's.
    """
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    answer = resolve(Case(asked="x"), graph, Returning([passage(99, "z")]))
    assert answer.ficha is None
    assert answer.why and "nothing" in answer.why
    assert answer.passages, "what was retrieved is still reported"


def test_no_sheet_anywhere_answers_from_the_law_and_says_so():
    """A ficha whose every column says «no sheet documents this» answers

    what the law says without pretending to know the procedure — which is
    a different thing from a licence with no conditions.
    """
    graph = Graph({"provision:ANEXO_II:3:-": {"kind": "provision"}}, ())
    answer = resolve(Case(asked="x"), graph, Returning([passage(3)]))
    assert answer.entry == "provision:ANEXO_II:3:-"
    assert answer.ficha and not answer.ficha.fields
    assert answer.notes and "reaches a sheet" in answer.notes[0]


def test_the_escalafon_of_the_case_reaches_the_retriever():
    """Because narrowing after the fact spends both candidate budgets on

    passages the case cannot use (§M16).
    """
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    hybrid = Returning([passage(7, "h", escalafon="Docente")])
    resolve(Case(asked="x", escalafon="Docente"), graph, hybrid)
    assert hybrid.keep_seen is not None
    assert hybrid.keep_seen({"escalafon": "Docente"})
    assert not hybrid.keep_seen({"escalafon": "General"})


def test_a_case_with_no_escalafon_narrows_no_escalafon():
    """`Case` says it: when it is missing «the answer is a question, not a

    guess». Narrowing on a default would answer the wrong half of the
    staff without saying so.

    El predicado ya no es `None` desde `#114` —el producto tampoco busca
    la segunda copia de los documentos parseados— así que lo que se
    afirma es lo que importaba: que **ninguno de los dos escalafones
    quede afuera** cuando el dato no está.
    """
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    hybrid = Returning([passage(7, "h")])
    resolve(Case(asked="x"), graph, hybrid)
    assert hybrid.keep_seen is not None
    for escalafon in ("Docente", "General", None):
        assert hybrid.keep_seen({"escalafon": escalafon, "corpus": "regimen"}), (
            f"con el escalafón ausente, {escalafon} tiene que seguir entrando"
        )


def test_the_same_node_is_considered_once():
    """A provision split over two records is one entry, not two tries."""
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    hybrid = Returning([passage(7, "h"), passage(7, "h")])
    answer = resolve(Case(asked="x"), graph, hybrid)
    assert answer.considered == ("provision:ANEXO_II:7:h",)


# --- «funda este artículo» contra «es lo más cerca que llegué» -----------
#
# Medido en §M17 y es la señal más nítida del pipeline, sin constante que
# ajustar: contestando desde la provisión que el recuperador encontró acierta
# **29 de 30**, y desde una sustituta **4 de 7**.


def test_it_says_when_the_ficha_is_about_another_provision():
    """The thing the question matched had no sheet, so the ficha is about a

    neighbour — which is how «un profesor convocado a un torneo» came back
    with the form for scientific research, complete and wrong.
    """
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    hybrid = Returning([passage(3), passage(7, "h")])
    answer = resolve(Case(asked="x"), graph, hybrid)
    assert answer.found == "provision:ANEXO_II:3:-", "what the question matched"
    assert answer.entry == "provision:ANEXO_II:7:h", "what the ficha is about"
    assert answer.by_elimination
    assert answer.notes and "may be the wrong licence" in answer.notes[0]


def test_it_is_not_by_elimination_when_the_match_has_its_own_sheet():
    graph = grafo(with_sheet_on="provision:ANEXO_II:3:-")
    hybrid = Returning([passage(3), passage(7, "h")])
    answer = resolve(Case(asked="x"), graph, hybrid)
    assert answer.found == answer.entry == "provision:ANEXO_II:3:-"
    assert not answer.by_elimination
    assert answer.notes == ()


def test_answering_from_the_law_alone_is_not_by_elimination():
    """There is no substitute: nothing had a sheet, and the note says that

    instead. Conflating the two would report a wrong licence where the
    answer is a licence with no documented procedure.
    """
    graph = Graph({"provision:ANEXO_II:3:-": {"kind": "provision"}}, ())
    answer = resolve(Case(asked="x"), graph, Returning([passage(3)]))
    assert not answer.by_elimination
    assert "reaches a sheet" in answer.notes[0]


# --- el portón: que abstenerse sea una decisión y no un accidente -------

#: Lo mínimo para que `resolve` llegue a una ficha: una provisión con una
#: hoja colgada, de modo que la clausura alcance una hoja.
CON_HOJA = Graph(
    {
        "provision:ANEXO_II:6:g": {"kind": "provision"},
        "sheet:M:63:0": {"kind": "sheet", "days": "Diez (10) días"},
    },
    (Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),),
)


def test_a_question_the_corpus_is_not_about_gets_no_ficha():
    """Sin esto, «cual es la capital de francia» volvía con una ficha de
    doce columnas y «Veintiocho (28) días por año calendario», citada.

    `densely` no tiene piso de puntaje, así que el brazo denso entrega 50
    candidatos para cualquier pregunta y uno de ellos siempre es un nodo.
    """
    hybrid = Returning(records=[passage(6, "g")], close=0.70)
    got = resolve(Case(asked="cual es la capital de francia"), CON_HOJA, hybrid)
    assert got.ficha is None
    assert "nothing in the corpus is close" in got.why
    assert got.passages == ()  # no se gasta el cross-encoder en vano


def test_the_floor_is_the_measured_one_and_a_real_question_passes_it():
    hybrid = Returning(records=[passage(6, "g")], close=AFFINITY)
    assert resolve(Case(asked="me caso"), CON_HOJA, hybrid).ficha is not None
    hybrid = Returning(records=[passage(6, "g")], close=AFFINITY - 0.001)
    assert resolve(Case(asked="me caso"), CON_HOJA, hybrid).ficha is None


def test_a_ficha_that_refuses_the_case_abstains_instead_of_raising():
    """`Ficha` se niega a contestar un escalafón con hojas del otro, y esa

    negativa era una excepción sin atrapar — un 500 en vez de una
    abstención, para el fallo más peligroso del proyecto. Medido: con el
    filtro puesto no pasa en los 99 casos; sin él, en 11.
    """
    graph = Graph(
        {
            "sheet:M:43:0": {"kind": "sheet", "escalafon": "Docente", "days": "Diez (10)"},
            "provision:ANEXO_II:6:g": {"kind": "provision"},
        },
        (Edge("grounded_in", "sheet:M:43:0", "provision:ANEXO_II:6:g", "l.json"),),
    )
    hybrid = Returning(records=[passage(6, "g")])
    got = resolve(Case(asked="x", escalafon="General"), graph, hybrid)
    assert got.ficha is None
    assert "refused" in got.why
    assert got.entry == "provision:ANEXO_II:6:g"  # se informa por dónde entró


# --- el tercer camino: ninguna clausura llega a una hoja ------------------
#
# Medido: 231 de las 284 provisiones del grafo no alcanzan ninguna hoja, y
# todas tienen texto propio. El 81% de las provisiones enruta por acá, y
# este bloque es su primer test.

SIN_FICHA = Graph(
    {
        "provision:ANEXO_II:10:-": {"kind": "provision"},
        "provision:ANEXO_II:11:-": {"kind": "provision"},
    },
    (Edge("conditions", "provision:ANEXO_II:10:-", "provision:ANEXO_II:11:-", "r.json"),),
)


def test_when_no_closure_reaches_a_sheet_it_answers_from_the_law_and_says_so():
    """No deja de contestar: contesta lo que dice la norma y avisa que del
    trámite no sabe nada. Callarse acá perdería el 81% de las provisiones."""
    hybrid = Returning(records=[passage(10, None)])
    got = resolve(Case(asked="x"), SIN_FICHA, hybrid)
    assert got.ficha is not None, "una provisión sin ficha no es una pregunta sin respuesta"
    assert got.entry == "provision:ANEXO_II:10:-"
    assert any("reaches a sheet of the Manual" in note for note in got.notes)
    assert got.ficha.fields == {}


def test_the_text_of_the_law_is_in_the_answer_even_with_no_sheet():
    """Lo que el directivo puede leer está en `passages`, no en la ficha —
    si no, la respuesta es doce blancos y nada más."""
    hybrid = Returning(records=[passage(10, None, text="Art. 10- La agente madre de lactante")])
    got = resolve(Case(asked="x"), SIN_FICHA, hybrid)
    assert got.passages
    assert "madre de lactante" in got.passages[0].text


def test_answering_from_the_law_is_not_the_same_note_as_entering_a_neighbour():
    """Dos avisos distintos para dos cosas distintas: «el Manual no
    documenta esto» contra «esta ficha es de otra licencia»."""
    hybrid = Returning(records=[passage(10, None)])
    desde_la_ley = resolve(Case(asked="x"), SIN_FICHA, hybrid)
    assert not desde_la_ley.by_elimination
    assert all("may be the wrong licence" not in note for note in desde_la_ley.notes)


def test_every_path_of_resolve_goes_through_the_policy():
    """Un camino de `resolve` sin veredicto es una decisión tomada fuera de
    la política, y el plan dice que las reglas son datos que se leen y se
    muestran. Los tres retornos tempranos también deciden."""
    fuera = resolve(Case(asked="x"), SIN_FICHA, Returning(records=[passage(10, None)], close=0.5))
    assert fuera.verdict is not None and fuera.verdict.rule == "fuera_de_dominio"

    sin_nodo = resolve(
        Case(asked="x"), SIN_FICHA, Returning(records=[{"text": "pagina cosechada"}])
    )
    assert sin_nodo.ficha is None
    assert sin_nodo.verdict is not None and sin_nodo.verdict.rule == "sin_entrada"


def test_the_ficha_travels_with_the_verdict_and_not_instead_of_it():
    """«La ficha se muestra siempre, incluso cuando el veredicto es
    abstenerse.» Así que `ficha is None` significa «no se pudo construir»
    y es otra cosa que «no se debe emitir»."""
    graph = Graph(
        {
            "provision:ANEXO_II:6:g": {"kind": "provision"},
            # Una hoja que **no nombra norma**, que desde §M41 es la forma
            # de no emitir con una ficha construida: `norma_ausente` —la
            # que esto usaba— pasó a emitir con su salvedad, porque la
            # vigencia sin verificar califica una respuesta que puede ser
            # correcta en vez de cancelarla. Tres columnas o más, además,
            # porque con menos ganaría `ficha_demasiado_fina`.
            "sheet:M:63:0": {
                "kind": "sheet", "days": "Diez (10) días", "paid": "Con sueldo",
                "code": "21405",
            },
        },
        (Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),),
    )
    got = resolve(Case(asked="x"), graph, Returning(records=[passage(6, "g")]))
    assert got.ficha is not None, "la ficha se construyó"
    assert got.verdict is not None and not got.verdict.emits, "y la política no la emite"
    assert got.verdict.rule == "sin_norma"
    assert "ninguna norma" in got.verdict.because


def test_a_norm_node_without_its_citation_breaks_instead_of_lying():
    """Un nodo `norm` sin cita no puede volver `None` en silencio.

    Si volviera, la evidencia diría que la hoja no nombra ninguna norma
    cuando la nombra, y eso es falso aunque la regla que gane dependa de
    la ficha: con una ficha gruesa el motivo pasa a ser `sin_norma` —«la
    hoja no nombra ninguna norma», leído por el directivo— y con **esta**,
    que tiene una sola columna con dato, gana antes `ficha_demasiado_fina`
    y la falsedad queda en la evidencia sin llegar al texto. Las dos
    salidas están mal por la misma razón: el dato se leyó y se perdió.

    Un nodo así no existe hoy —un solo sitio escribe la cita y el build
    reporta el que no la tenga— y esto fija qué pasa si alguna vez existe.
    """
    graph = Graph(
        {
            "provision:ANEXO_II:6:g": {"kind": "provision"},
            "sheet:M:63:0": {
                "kind": "sheet", "days": "Diez (10) días", "ruled_by": "norm:ley:1878:-",
            },
            "norm:ley:1878:-": {"kind": "norm", "held": False, "rank": 3, "year": None},
        },
        (Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),),
    )
    with pytest.raises(KeyError):
        resolve(Case(asked="x"), graph, Returning(records=[passage(6, "g")]))


def test_a_thin_ficha_is_withheld_and_the_count_comes_from_the_ficha():
    """Con la norma vigente —así `norma_ausente` no la tapa— lo único que
    puede retener esta ficha es su propio grosor. Y el conteo tiene que
    salir de la ficha: fijarlo en doce emitiría cualquier cosa."""
    graph = Graph(
        {
            "provision:ANEXO_II:6:g": {"kind": "provision"},
            "sheet:M:63:0": {
                "kind": "sheet", "days": "Diez (10) días", "ruled_by": "norm:ley:1878:-",
            },
            "norm:ley:1878:-": {"kind": "norm", "held": True, "citation": "Ley 1878",
                                "rank": 3, "year": None},
        },
        (Edge("grounded_in", "sheet:M:63:0", "provision:ANEXO_II:6:g", "l.json"),),
    )
    got = resolve(Case(asked="x"), graph, Returning(records=[passage(6, "g")]))
    assert got.ficha is not None
    assert len(got.ficha.fields) < 3, "la hoja solo tiene una columna con dato"
    assert got.verdict is not None and not got.verdict.emits
    assert got.verdict.rule == "ficha_demasiado_fina"


def dos_hojas_con_normas_distintas() -> Graph:
    """Una licencia partida en dos filas que se fundan en normas distintas.

    El decreto está en el corpus y la ley no, y **la hoja del decreto
    ordena primero por id**, que es lo que hacía ganar al decreto. Las
    columnas dicen lo mismo en las dos filas para que lo único en juego
    sea la norma y no un desacuerdo de `_settle`.
    """
    fila = {
        "kind": "sheet", "escalafon": "Docente", "title": "LICENCIA PARTIDA",
        "days": "Diez (10) días", "paid": "Con sueldo", "day_kind": "Hábiles",
    }
    return Graph(
        {
            "provision:ANEXO_II:6:g": {"kind": "provision", "escalafon": "Docente"},
            "sheet:M:10:0": {**fila, "ruled_by": "norm:decreto:1429:1973"},
            "sheet:M:11:0": {**fila, "ruled_by": "norm:ley:1429:-"},
            "norm:decreto:1429:1973": {
                "kind": "norm", "citation": "Decreto 1429/73",
                "rank": 2, "year": 1973, "held": True,
            },
            "norm:ley:1429:-": {
                "kind": "norm", "citation": "Ley 1429",
                "rank": 3, "year": None, "held": False,
            },
        },
        (
            Edge("grounded_in", "sheet:M:10:0", "provision:ANEXO_II:6:g", "t"),
            Edge("grounded_in", "sheet:M:11:0", "provision:ANEXO_II:6:g", "t"),
        ),
    )


def test_the_norm_that_governs_several_sheets_is_the_one_that_outranks():
    """Entre hojas que nombran normas distintas decidía el id de la hoja.

    `kg.build` resuelve la precedencia **dentro** de una hoja y nadie la
    resolvía **entre** las hojas de una clausura, así que ganaba la
    primera por orden alfabético: medido sobre el grafo guardado, 28
    entradas alcanzan hojas con `ruled_by` distinto y en 26 el decreto le
    ganaba a la ley.
    """
    graph = dos_hojas_con_normas_distintas()
    got = resolve(Case(asked="x", escalafon="Docente"), graph,
                  Returning([passage(6, "g")]))
    assert got.verdict is not None
    assert got.verdict.evidence.governing == "Ley 1429", (
        "la ley supera al decreto, y la hoja del decreto ordena primero"
    )


def test_a_norm_the_corpus_lacks_adds_the_caveat_even_when_a_sibling_holds_one():
    """Y es la mitad que se lee: `governing_held` decide la salvedad.

    La hoja del decreto se funda en algo que el corpus **sí** tiene, así
    que elegirla por id afirmaba vigencia sin salvedad sobre una licencia
    cuya norma de mayor rango falta. Da vuelta en 16 de esas 26 entradas,
    y 10 de los 100 casos derivados entran por una de ellas.
    """
    graph = dos_hojas_con_normas_distintas()
    got = resolve(Case(asked="x", escalafon="Docente"), graph,
                  Returning([passage(6, "g")]))
    assert got.verdict is not None
    assert not got.verdict.evidence.governing_held
    assert got.verdict.rule == "norma_ausente"
    assert got.verdict.caveat, "califica la respuesta, no la cancela"


def test_the_answer_records_how_many_it_looked_at_and_not_how_many_it_cites():
    """Son dos números distintos y el borde los mostraba como uno.

    `passages` son los que se citan —`top`, el punto de operación de
    §M19— y la entrada al grafo se busca sobre la **ventana**, así que
    el panel decía «recuperé 5 pasajes» y «de esos, 18 están en el
    grafo». El recorrido es el único que sabe cuántos miró: leerlo de la
    constante mentiría el día que alguien resuelva con otra ventana.
    """
    graph = grafo(with_sheet_on="provision:ANEXO_II:6:g")
    hybrid = Returning(records=[passage(6, "g"), passage(3), passage(4)])
    got = resolve(Case(asked="x"), graph, hybrid, top=1, window=3)
    assert len(got.passages) == 1, "cita el punto de operación"
    assert got.looked == 3, "y miró la ventana entera"


# ----- el dato que decide, cuando las hojas se parten por él ------------


def _hojas(graph_cls, **situaciones):
    """Un grafo con una provisión y las hojas que funda, cada una con su
    conjunto de situaciones de revista."""
    from kg.build import Edge

    nodes = {"provision:A:4:a": {"kind": "provision", "text": "x"}}
    edges = []
    for name, sits in situaciones.items():
        nodes[f"sheet:M:{name}:0"] = {
            "kind": "sheet", "title": "LICENCIA X", "situaciones": list(sits),
        }
        edges.append(Edge("grounded_in", f"sheet:M:{name}:0", "provision:A:4:a", "test"))
    return graph_cls(nodes, tuple(edges))


def test_sheets_that_split_on_the_situacion_make_it_a_decisive_gap():
    """**El dato entra con su medición**: `provision:ANEXO_II:4:a` funda
    cuatro hojas, una por situación de revista y nivel, y la clausura las
    trae todas — así que `fill` deja en blanco las columnas donde
    discrepan (§M55, 3 de 29 respuestas emitidas)."""
    from answer import _gaps
    from kg.graph import Graph

    graph = _hojas(Graph, uno=("titular", "interino"), dos=("interino",))
    hojas = ["sheet:M:uno:0", "sheet:M:dos:0"]
    assert _gaps(graph, Case(asked="x"), hojas, {"LICENCIA X"}) == ("situacion_de_revista",)


def test_sheets_that_serve_the_same_situaciones_are_not_a_gap():
    """**Varias hojas no alcanzan: tienen que partirse por el dato.** Dos
    filas que sirven a las mismas situaciones no se separan preguntando,
    y gastarle una vuelta al directivo cuesta —§F riesgo 3 mide 53% de
    abandono cuando el sistema pide aclaraciones."""
    from answer import _gaps
    from kg.graph import Graph

    graph = _hojas(Graph, uno=("titular", "interino"), dos=("titular", "interino"))
    hojas = ["sheet:M:uno:0", "sheet:M:dos:0"]
    assert _gaps(graph, Case(asked="x"), hojas, {"LICENCIA X"}) == ()


def test_a_case_that_already_declares_the_situacion_is_not_asked_again():
    """Lo que el caso trae no se pide: `missing` es «no sé **y** algo lo
    lee», no «no está en la consulta»."""
    from answer import _gaps
    from kg.graph import Graph

    graph = _hojas(Graph, uno=("titular",), dos=("suplente",))
    hojas = ["sheet:M:uno:0", "sheet:M:dos:0"]
    case = Case(asked="x", situacion_de_revista="Titular")
    assert _gaps(graph, case, hojas, {"LICENCIA X"}) == ()


# ----- el rol que la consulta nombra, y lo que las hojas dicen de él ---


#: Una licencia que existe en los dos escalafones y **no dice lo mismo**,
#: que es la condición que `ambiguous_titles` exige: sin eso el dato no
#: cambia la respuesta y preguntarlo le gasta una vuelta al directivo.
_TITULO = "LICENCIA POR MATERNIDAD"


def _ambas() -> Graph:
    return Graph(
        {
            "sheet:d": {"kind": "sheet", "title": _TITULO, "escalafon": "Docente",
                        "days": "Noventa (90) días", "seniority": "Sin requisito"},
            "sheet:g": {"kind": "sheet", "title": _TITULO, "escalafon": "General",
                        "days": "Noventa (90) dias", "seniority": "Diez (10) meses"},
            "provision:a": {"kind": "provision"},
            "provision:b": {"kind": "provision"},
        },
        (
            Edge("grounded_in", "sheet:d", "provision:a", "l.json"),
            Edge("grounded_in", "sheet:g", "provision:b", "l.json"),
        ),
    )


def test_a_role_the_sheets_contradict_does_not_silence_the_question():
    """El rol que la consulta nombra **no vale si las hojas lo contradicen**.

    «Una maestra» dice Docente y la recuperación llegó a la hoja General:
    ahí el dato no está dicho, está **contradicho**, y lo que corresponde
    es preguntar. Sin esto el sistema contesta desde la mitad equivocada
    de la licencia correcta —diez meses de antigüedad donde la docente no
    exige ninguna—, que es el error que §M69 encontró y el arnés premiaba.

    `[!]` **Y no estaba fijado.** `_consistent` devolviendo `named` a secas
    —o sea tomando el rol por bueno sin mirar las hojas— pasaba la suite
    unitaria entera.
    """
    from answer import _gaps

    case = Case(asked="una maestra tuvo un bebe, que licencia le toca")
    assert _gaps(_ambas(), case, ["sheet:g"], {_TITULO}) == ("escalafon",)


def test_a_role_the_sheets_confirm_does_silence_the_question():
    """Y cuando las hojas lo confirman, no se vuelve a pedir: es el dato
    que el directivo ya escribió, y repreguntarlo es la vuelta que §F
    riesgo 3 mide en 53% de abandono."""
    from answer import _gaps

    case = Case(asked="una maestra tuvo un bebe, que licencia le toca")
    assert _gaps(_ambas(), case, ["sheet:d"], {_TITULO}) == ()


# ----- la ruta por título, y sobre todo lo que la acota ---------------


class _NuncaElige:
    """Un índice de títulos que registra si lo consultaron.

    No devuelve nada: lo que estos tests fijan no es qué elige la ruta
    sino **cuándo se la consulta**, que es lo medido.
    """

    def __init__(self) -> None:
        self.records: list[dict] = []
        self.consultado = False

    def densely(self, question, top=10, allowed=None):  # noqa: ANN001, ANN201, ARG002
        self.consultado = True
        return []


def test_the_title_route_does_not_run_when_the_passages_already_reached_a_sheet(monkeypatch):
    """`[!]` **Es la condición que la acota, y ensancharla está medido.**

    La ruta por título corre sólo cuando la de pasajes falló de una forma
    que se puede nombrar: no llegó a ninguna hoja, o llegó a hojas del
    escalafón contrario al que la consulta nombra. Correrla también donde
    el sistema sustituye —3 de 4 preguntas escritas como las escribe un
    directivo caen en una provisión que ninguna hoja funda, §M17— lleva
    **C1 de 4 a 9 y la precisión de 86% a 73%**: donde hoy sustituye en
    silencio, el respaldo traía otra hoja y la afirmaba.

    Sin este test, `(not entry or contradice)` se puede ensanchar a `True`
    y la suite sigue en verde.
    """
    monkeypatch.setenv("TITLES", "1")
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    index = _NuncaElige()
    answer = resolve(
        Case(asked="x", escalafon="Docente"), graph, Returning([passage(7, "h")]),
        title_index=index,
    )
    assert answer.entry == "provision:ANEXO_II:7:h"
    assert not index.consultado, "la entrada ya alcanzó una hoja: no hay nada que respaldar"


def test_the_title_route_runs_when_no_closure_reaches_a_sheet(monkeypatch):
    """Y sí corre cuando no hay hoja a la que llegar, que es el caso que
    lo pidió: la hoja docente de maternidad descansa en una ley que el
    corpus no tiene, así que no hay `grounded_in` que caminar."""
    monkeypatch.setenv("TITLES", "1")
    graph = Graph({"provision:ANEXO_II:3:-": {"kind": "provision"}}, ())
    index = _NuncaElige()
    resolve(Case(asked="x"), graph, Returning([passage(3)]), title_index=index)
    assert index.consultado, "sin hoja alcanzada, el respaldo es lo único que queda"


def test_with_the_switch_off_the_route_is_never_consulted(monkeypatch):
    """Apagada por omisión quiere decir que no se la mira, y no que se la
    mire y se descarte: una llamada al modelo por consulta no es gratis."""
    monkeypatch.delenv("TITLES", raising=False)
    graph = Graph({"provision:ANEXO_II:3:-": {"kind": "provision"}}, ())
    index = _NuncaElige()
    resolve(Case(asked="x"), graph, Returning([passage(3)]), title_index=index)
    assert not index.consultado
