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

from agents import verifier
from answer import AFFINITY, facets_on, resolve
from kg.ficha import Case
from kg.graph import Graph
from kg.vocabulary import Edge
from rag.ingestion.record import Facets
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



# ----- las facetas como criterio de entrada, apagadas por omisión -------


def _grafo_dos_hojas() -> Graph:
    """Dos provisiones, cada una fundando una hoja con título distinto.

    `provision:EPCAPP:78:c` funda la del agente varón —masculino— y
    `provision:EPCAPP:73:-` funda la de maternidad —femenino—, que es
    exactamente el par de la captura que pidió esto: «una maestra tuvo un
    bebé» entraba por la primera porque el ranking la pone antes.

    **Las dos llevan `event="maternidad"`, y no dos eventos distintos.**
    Nace un hijo es un solo hecho que el Manual separa en dos hojas por
    el género de quién lo pide — contarlo como dos eventos dejaba que el
    veto por evento descartara la hoja correcta antes de que el género
    pudiera decidir, que es la causa real que medir esto encontró.
    """
    nodes = {
        "provision:EPCAPP:78:c": {"kind": "provision", "escalafon": "General"},
        "provision:EPCAPP:73:-": {"kind": "provision", "escalafon": "General"},
        "sheet:M:65:0": {
            "kind": "sheet", "escalafon": "General",
            "title": "LICENCIA POR NACIMIENTO DE HIJOS DEL AGENTE VARON",
            "event": "maternidad", "subjects": ["hijo"], "gender": "masculino",
            "instrument": "licencia", "purpose": None, "duration": None,
            "days": "Dos (2) días", "paid": "Con sueldo",
        },
        "sheet:M:58:0": {
            "kind": "sheet", "escalafon": "General",
            "title": "LICENCIA POR MATERNIDAD",
            "event": "maternidad", "subjects": [], "gender": "femenino",
            "instrument": "licencia", "purpose": None, "duration": None,
            "days": "Noventa (90) días", "paid": "Con sueldo",
        },
    }
    edges = (
        Edge("grounded_in", "sheet:M:65:0", "provision:EPCAPP:78:c", "t"),
        Edge("grounded_in", "sheet:M:58:0", "provision:EPCAPP:73:-", "t"),
    )
    return Graph(nodes, edges)


def test_with_the_facets_off_the_first_candidate_still_wins(monkeypatch):
    """Con `FACETS=0` no se las mira, y el candidato del agente varón
    gana aunque contradiga lo que se preguntó.

    Es el comportamiento de antes de prenderlas, y sigue teniendo un
    test porque es el brazo contra el que se mide: si `FACETS=0` dejara
    de reproducirlo, el A/B compararía contra otra cosa.
    """
    monkeypatch.setenv("FACETS", "0")
    graph = _grafo_dos_hojas()
    hybrid = Returning([passage(1, node="provision:EPCAPP:78:c"),
                        passage(2, node="provision:EPCAPP:73:-")])
    answer = resolve(Case(asked="una maestra tuvo un bebe"), graph, hybrid)
    assert answer.entry == "provision:EPCAPP:78:c"


def test_with_facets_on_a_contradicting_first_candidate_is_skipped(monkeypatch):
    """Prendida, el candidato cuya única hoja contradice lo preguntado se
    saltea y entra el siguiente, sin llamar al modelo en el test: la
    función que lee la consulta se inyecta."""
    monkeypatch.setenv("FACETS", "1")
    graph = _grafo_dos_hojas()
    hybrid = Returning([passage(1, node="provision:EPCAPP:78:c"),
                        passage(2, node="provision:EPCAPP:73:-")])
    femenino_maternidad = Facets(event="maternidad", subjects=(), gender="femenino",
                                 instrument=None, purpose=None, duration=None)
    answer = resolve(
        Case(asked="una maestra tuvo un bebe"), graph, hybrid,
        facets_for=lambda asked: (femenino_maternidad, None),
    )
    assert answer.entry == "provision:EPCAPP:73:-"


def test_when_every_candidate_contradicts_the_old_behaviour_wins(monkeypatch):
    """Cero no es un valor: si las facetas descartan **todos** los
    candidatos, no hay de dónde elegir y se vuelve al criterio de hoy en
    vez de quedarse sin entrada. Preguntarle algo que ninguna de las dos
    hojas dice —otro evento del todo— tiene que dar esto."""
    monkeypatch.setenv("FACETS", "1")
    graph = _grafo_dos_hojas()
    hybrid = Returning([passage(1, node="provision:EPCAPP:78:c"),
                        passage(2, node="provision:EPCAPP:73:-")])
    otro_evento = Facets(event="matrimonio", subjects=(), gender=None,
                         instrument=None, purpose=None, duration=None)
    answer = resolve(
        Case(asked="x"), graph, hybrid,
        facets_for=lambda asked: (otro_evento, None),
    )
    assert answer.entry == "provision:EPCAPP:78:c", "ninguna sirve, gana el criterio de siempre"
    # `[!]` **Y por el mismo camino de siempre, no por el de emergencia.**
    # Un mutante que pisa `entry` con `None` cuando nada es compatible
    # sobrevivía: la red de `if entry is None: entry = found` más abajo
    # recupera el mismo nombre de nodo, pero agrega `NO_SHEET_REACHED` —
    # que es **falso** acá, porque sí se alcanzó una hoja. Mirar sólo
    # `entry` no distinguía las dos rutas.
    assert answer.notes == (), "la hoja se alcanzó; no corresponde ningún reparo"


def test_the_model_is_not_consulted_when_the_switch_is_off(monkeypatch):
    """Una llamada al modelo por consulta no es gratis, así que apagarla
    tiene que querer decir que no se la mira y no que se la mire y se
    descarte."""
    monkeypatch.setenv("FACETS", "0")
    graph = _grafo_dos_hojas()
    hybrid = Returning([passage(1, node="provision:EPCAPP:78:c")])
    llamado = []
    resolve(
        Case(asked="x"), graph, hybrid,
        facets_for=lambda asked: (Facets(None, (), None, None, None, None), None)
        if llamado.append(asked) is None else None,
    )
    assert not llamado, "el switch está apagado: no hay que leer la consulta"


def _grafo_hermanas() -> Graph:
    """Una provisión que funda dos hojas: una compatible y otra no.

    Es `provision:EPCAPP:73:-` del grafo real, que funda `MATERNIDAD` y
    `ADOPCION` — el par que destapó el defecto.
    """
    nodes = {
        "provision:EPCAPP:73:-": {"kind": "provision", "escalafon": "General"},
        "sheet:M:58:0": {
            "kind": "sheet", "escalafon": "General", "title": "LICENCIA POR MATERNIDAD",
            "event": "maternidad", "subjects": [], "gender": "femenino",
            "instrument": "licencia", "purpose": None, "duration": None,
            "days": "Noventa (90) días", "paid": "Con sueldo",
        },
        "sheet:M:59:0": {
            "kind": "sheet", "escalafon": "General", "title": "LICENCIA POR ADOPCION",
            "event": "adopcion", "subjects": [], "gender": None,
            "instrument": "licencia", "purpose": None, "duration": None,
            "days": "Sesenta (60) días", "paid": "Con sueldo",
        },
    }
    edges = (
        Edge("grounded_in", "sheet:M:58:0", "provision:EPCAPP:73:-", "t"),
        Edge("grounded_in", "sheet:M:59:0", "provision:EPCAPP:73:-", "t"),
    )
    return Graph(nodes, edges)


def test_only_the_compatible_sibling_is_entered_and_not_the_whole_closure(monkeypatch):
    """`[!]` **Elegir la provisión y llenar desde la clausura entera era el
    defecto, y contestaba desde la hermana incompatible.**

    `EPCAPP:73:-` funda maternidad y adopción. Con la regla vieja, una
    consulta de adopción entraba por esa provisión —porque *alguna* de
    sus hojas servía— y `fill` recibía las dos, así que contestaba los
    noventa días de maternidad. Verificado sobre el grafo real antes de
    escribir esto.

    Entrar por la **hoja** es lo que ya hacen `flow.disambiguate` y la
    ruta por título, y `fill` lo soporta: *«asked about one sheet, the
    answer is that sheet»*.
    """
    monkeypatch.setenv("FACETS", "1")
    graph = _grafo_hermanas()
    hybrid = Returning([passage(1, node="provision:EPCAPP:73:-")])
    adopcion = Facets(event="adopcion", subjects=(), gender=None,
                      instrument=None, purpose=None, duration=None)
    answer = resolve(
        Case(asked="una auxiliar está adoptando"), graph, hybrid,
        facets_for=lambda asked: (adopcion, None),
    )
    assert answer.entry == "sheet:M:59:0", "entra por la hoja compatible, no por la provisión"
    assert answer.ficha and answer.ficha.fields["days"].value == "Sesenta (60) días"


def test_when_every_sibling_is_compatible_the_provision_is_kept(monkeypatch):
    """Y no se baja a una hoja: la clausura es la que funde las filas que
    el Manual parte por región, y entrar por una las perdería."""
    monkeypatch.setenv("FACETS", "1")
    graph = _grafo_hermanas()
    hybrid = Returning([passage(1, node="provision:EPCAPP:73:-")])
    nada = Facets(None, (), None, None, None, None)
    answer = resolve(
        Case(asked="x"), graph, hybrid, facets_for=lambda asked: (nada, None),
    )
    assert answer.entry == "provision:EPCAPP:73:-"


def test_the_facets_choice_is_not_reported_as_a_substitution(monkeypatch):
    """`[!]` **`found` quedaba en el primer candidato y la nota mentía.**

    Con la entrada movida por facetas y `found` sin tocar, `entry !=
    found` disparaba `SUBSTITUTED`, cuyo texto dice *«no sheet of the
    Manual is grounded in {found}»* — falso, porque `found` sí fundaba
    una hoja: por eso era la entrada vieja. Y de paso ponía
    `by_elimination=True`, que §M17 midió como la señal más filosa del
    pipeline, para un camino que no es eliminación.
    """
    monkeypatch.setenv("FACETS", "1")
    graph = _grafo_dos_hojas()
    hybrid = Returning([passage(1, node="provision:EPCAPP:78:c"),
                        passage(2, node="provision:EPCAPP:73:-")])
    materna = Facets(event="maternidad", subjects=(), gender="femenino",
                     instrument=None, purpose=None, duration=None)
    answer = resolve(
        Case(asked="una maestra tuvo un bebe"), graph, hybrid,
        facets_for=lambda asked: (materna, None),
    )
    assert not answer.by_elimination, "las facetas eligieron, no sustituyeron"
    assert not [n for n in answer.notes if "is grounded in" in n]
    assert [n for n in answer.notes if "faceta" in n], "pero sí se dice por dónde se entró"


def test_several_compatible_siblings_are_not_disambiguated(monkeypatch):
    """`[!]` **La tercera rama, y estaba sin test.**

    Con dos hojas sólo hay tres casos —0, 1 o las 2 compatibles— así que
    los tests de arriba no alcanzaban a ejercitar «varias pero no todas».
    Y es alcanzable: `provision:ANEXO_II:8:d` funda **3 hojas con 3
    títulos** —dos justificaciones por razones particulares y una
    licencia por incompatibilidad—, así que una consulta de
    `particulares` deja dos compatibles de tres.

    Ahí no se decide: más de una significa que las facetas no
    desambiguaron, y quedarse con la primera sería inventar la decisión
    que no se tomó. Es la misma regla que `flow.disambiguate` aplica a
    sus hermanas.
    """
    monkeypatch.setenv("FACETS", "1")
    nodes = {
        "provision:ANEXO_II:8:d": {"kind": "provision", "escalafon": "Docente"},
        "provision:ANEXO_II:3:-": {"kind": "provision", "escalafon": "Docente"},
        "sheet:M:14:0": {
            "kind": "sheet", "escalafon": "Docente", "title": "JUSTIFICACION CARGOS",
            "event": "particulares", "subjects": [], "gender": None,
            "instrument": "justificacion", "purpose": None, "duration": None,
            "days": "Seis (6)", "paid": "Con sueldo",
        },
        "sheet:M:15:0": {
            "kind": "sheet", "escalafon": "Docente", "title": "JUSTIFICACION HORAS CATEDRA",
            "event": "particulares", "subjects": [], "gender": None,
            "instrument": "justificacion", "purpose": None, "duration": None,
            "days": "Doce (12)", "paid": "Con sueldo",
        },
        "sheet:M:16:0": {
            "kind": "sheet", "escalafon": "Docente", "title": "LICENCIA POR INCOMPATIBILIDAD",
            "event": "cargo", "subjects": [], "gender": None,
            "instrument": "licencia", "purpose": None, "duration": None,
            "days": "Un (1) año", "paid": "Sin sueldo",
        },
        "sheet:M:99:0": {
            "kind": "sheet", "escalafon": "Docente", "title": "LICENCIA ORDINARIA",
            "event": "vacaciones", "subjects": [], "gender": None,
            "instrument": "licencia", "purpose": None, "duration": None,
            "days": "Treinta (30)", "paid": "Con sueldo",
        },
    }
    edges = (
        Edge("grounded_in", "sheet:M:14:0", "provision:ANEXO_II:8:d", "t"),
        Edge("grounded_in", "sheet:M:15:0", "provision:ANEXO_II:8:d", "t"),
        Edge("grounded_in", "sheet:M:16:0", "provision:ANEXO_II:8:d", "t"),
        Edge("grounded_in", "sheet:M:99:0", "provision:ANEXO_II:3:-", "t"),
    )
    graph = Graph(nodes, edges)
    hybrid = Returning([passage(8, "d", node="provision:ANEXO_II:8:d"),
                        passage(3, node="provision:ANEXO_II:3:-")])
    particulares = Facets(event="particulares", subjects=(), gender=None,
                          instrument=None, purpose=None, duration=None)
    answer = resolve(
        Case(asked="x"), graph, hybrid, facets_for=lambda asked: (particulares, None),
    )
    # No decide, así que la entrada queda la de siempre: el primer
    # candidato que alcanza una hoja. Lo que este test fija no es a dónde
    # va sino que **las facetas no se atribuyen la elección** — sin el
    # reparo, nadie podría distinguir «eligieron esto» de «no eligieron».
    assert answer.entry == "provision:ANEXO_II:8:d", "la de siempre"
    assert not [n for n in answer.notes if "faceta" in n], (
        "dos de tres compatibles no es una elección: no se la atribuye"
    )


def test_facets_that_change_nothing_leave_the_substitution_signal_alone(monkeypatch):
    """`[!]` **Pisar `found` sin haber cambiado nada apagaba la señal de
    sustitución en todo el brazo.**

    `_by_facets` devuelve el **mismo** nodo que la entrada de siempre
    cuando las facetas no discriminan — que es el caso común: con el
    modelo caído `asked_facets` devuelve las seis en `None` y entonces
    `contradict` no veta nada, así que el primer candidato con hoja gana
    igual. Como el bloque pisaba `entry, found` sin comparar, en esos
    casos borraba el reparo `SUBSTITUTED` y ponía `by_elimination=False`.

    No es cosmético: `by_elimination` es lo que §M17 midió como la señal
    más filosa del pipeline, y apagarla en **todo** el brazo `FACETS=1`
    hace que cualquier A/B contra la base compare contra un sistema al
    que se le silenció un aviso.
    """
    monkeypatch.setenv("FACETS", "1")
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    hybrid = Returning([passage(3), passage(7, "h")])
    nada = Facets(None, (), None, None, None, None)
    answer = resolve(
        Case(asked="x", escalafon="Docente"), graph, hybrid,
        facets_for=lambda asked: (nada, None),
    )
    assert answer.entry == "provision:ANEXO_II:7:h"
    assert answer.found == "provision:ANEXO_II:3:-", "las facetas no eligieron nada"
    assert answer.by_elimination, "sigue siendo una sustitución y hay que decirlo"
    assert [n for n in answer.notes if "is grounded in" in n]
    assert not [n for n in answer.notes if "faceta" in n], (
        "no se atribuye una elección que no hizo"
    )


def test_the_facets_decide_the_entry_by_default(monkeypatch):
    """`[m]` **Prendida por omisión, y lo decidió la regla de §M52.**

    Sobre las 60, con el código ya revisado dos veces:

        antes   60 casos · emite 28 · C1 4 · O1 39 · O2 5 de 6 · 86%
        ahora   60 casos · emite 31 · C1 4 · O1 41 · O2 5 de 6 · 87%

        acepta: C1 no empeora (4 → 4) y O1 va 39 → 41
        gana 3 · pierde 1 — McNemar exacto p = 0,625

    Los tres que gana son los pares que **ninguna etiqueta del corpus
    separaba**: matrimonio del agente contra el de sus hijos, y el
    temporal que antes emitía `RAZONES PARTICULARES` con regla
    `completa` —o sea afirmado y sin salvedad—. El que pierde es «un
    alumno faltó un mes entero», donde el extractor le saca
    `particulares` a una pregunta que es sobre un alumno y no sobre el
    personal.

    `[!]` **Y la significancia no acompaña**: p = 0,625 con 4
    discordantes. La regla decide sobre estos casos y este sistema; el
    `p` dice que la diferencia todavía no se generaliza. Las 60 son
    además el set con el que se tomaron las decisiones, así que su 68%
    es una estimación optimista.
    """
    monkeypatch.delenv("FACETS", raising=False)
    assert facets_on(), "prendida sin que nadie ponga la variable"


def test_the_facets_can_still_be_turned_off(monkeypatch):
    """`FACETS=0` la apaga, como `MULTIQUERY=0` apaga la suya.

    Un interruptor que no se puede apagar no es un interruptor: medir el
    brazo sin facetas tiene que seguir siendo una variable de entorno y
    no un `git revert`.
    """
    monkeypatch.setenv("FACETS", "0")
    assert not facets_on()


def test_the_model_is_not_asked_when_no_facet_could_discriminate(monkeypatch):
    """`[!]` **La llamada corría también donde no podía cambiar nada.**

    Medido sobre las 60: el cambio movió **3 outcomes** y las otras 57
    consultas pagaron una generación que no podía decidir nada. Son 131
    → 189 llamadas al modelo.

    La compuerta es local y no cuesta: si **todas** las hojas que los
    candidatos alcanzan tienen las mismas facetas, `contradict` no puede
    separarlas. O son todas compatibles con lo que se pregunte —y
    `_by_facets` devuelve el primer candidato, que es la entrada de
    siempre— o ninguna lo es, y devuelve `None`, que deja la entrada
    donde estaba. En los dos casos el resultado es idéntico, así que la
    llamada es gasto puro.

    Acá hay un solo candidato con una sola hoja, que es el caso más
    común del corpus.
    """
    graph = grafo(with_sheet_on="provision:ANEXO_II:7:h")
    hybrid = Returning([passage(3), passage(7, "h")])
    llamado = []
    answer = resolve(
        Case(asked="x", escalafon="Docente"), graph, hybrid,
        facets_for=lambda asked: (Facets(None, (), None, None, None, None), None)
        if llamado.append(asked) is None else None,
    )
    assert answer.entry == "provision:ANEXO_II:7:h"
    assert not llamado, "ninguna faceta podía discriminar: no se pregunta"


def test_the_model_is_asked_when_the_sheets_differ(monkeypatch):
    """El control del de arriba: con hojas que difieren, sí se pregunta.

    Sin esto, una compuerta que nunca dejara pasar apagaría la feature
    entera y la suite seguiría verde.
    """
    graph = _grafo_dos_hojas()
    hybrid = Returning([passage(1, node="provision:EPCAPP:78:c"),
                        passage(2, node="provision:EPCAPP:73:-")])
    llamado = []
    materna = Facets(event="maternidad", subjects=(), gender="femenino",
                     instrument=None, purpose=None, duration=None)
    answer = resolve(
        Case(asked="una maestra tuvo un bebe"), graph, hybrid,
        facets_for=lambda asked: (materna, None) if llamado.append(asked) is None else None,
    )
    assert llamado, "las dos hojas difieren: hay algo que decidir"
    assert answer.entry == "provision:EPCAPP:73:-"


def _grafo_tres(con_hoja_en_el_primero: bool) -> Graph:
    """Tres candidatos: el primero con o sin hoja, el segundo contradice,
    el tercero sirve."""
    def hoja(titulo, event, dias):
        return {"kind": "sheet", "escalafon": "Docente", "title": titulo, "event": event,
                "subjects": [], "gender": None, "instrument": "licencia", "purpose": None,
                "duration": None, "days": dias, "paid": "Con sueldo"}

    nodes = {
        "provision:A": {"kind": "provision", "escalafon": "Docente"},
        "provision:B": {"kind": "provision", "escalafon": "Docente"},
        "provision:C": {"kind": "provision", "escalafon": "Docente"},
        "sheet:B": hoja("LICENCIA POR MATRIMONIO DEL AGENTE", "matrimonio", "Diez (10)"),
        "sheet:C": hoja("LICENCIA POR MATERNIDAD", "maternidad", "Noventa (90)"),
    }
    edges = [
        Edge("grounded_in", "sheet:B", "provision:B", "t"),
        Edge("grounded_in", "sheet:C", "provision:C", "t"),
    ]
    if con_hoja_en_el_primero:
        nodes["sheet:A"] = hoja("LICENCIA POR VACACIONES", "vacaciones", "Treinta (30)")
        edges.append(Edge("grounded_in", "sheet:A", "provision:A", "t"))
    return Graph(nodes, tuple(edges))


def _tres_pasajes():
    return Returning([passage(1, node="provision:A"),
                      passage(2, node="provision:B"),
                      passage(3, node="provision:C")])


_MATERNA = Facets(event="maternidad", subjects=(), gender=None,
                  instrument=None, purpose=None, duration=None)


def test_a_real_substitution_survives_the_facets_choosing(monkeypatch):
    """`[!]` **Tercera vuelta sobre la misma línea, y esta vez es la
    sustitución verdadera la que se borraba.**

    La ronda anterior arregló el **falso positivo**: que las facetas se
    atribuyeran una elección cuando devolvían la entrada de siempre. Pero
    cuando sí la mueven y además el primer candidato **no funda hoja**,
    pisar `found` borra una sustitución que es cierta: el recuperador
    rankeó primero algo desde lo que no se puede caminar, y la respuesta
    sale de otro lado.

    `found` es un hecho de la recuperación —«el primer nodo que el
    recuperador rankeó»— y no una consecuencia de por dónde se entró. Así
    que no se toca.
    """
    monkeypatch.setenv("FACETS", "1")
    graph = _grafo_tres(con_hoja_en_el_primero=False)
    answer = resolve(Case(asked="x"), graph, _tres_pasajes(),
                     facets_for=lambda q: (_MATERNA, None))
    assert answer.entry == "provision:C"
    assert answer.found == "provision:A", "lo que el recuperador rankeó primero"
    assert answer.by_elimination, "A no funda hoja: la sustitución es real"
    assert [n for n in answer.notes if "is grounded in" in n], "y se dice"


def test_the_facets_moving_the_entry_is_not_called_a_substitution(monkeypatch):
    """Y el otro lado: si el primer candidato **sí** fundaba hoja, moverse
    no es sustituir — es elegir, y el reparo que corresponde es el de las
    facetas y no el que dice «ninguna hoja se funda en lo que encontró»,
    que ahí sería falso."""
    monkeypatch.setenv("FACETS", "1")
    graph = _grafo_tres(con_hoja_en_el_primero=True)
    answer = resolve(Case(asked="x"), graph, _tres_pasajes(),
                     facets_for=lambda q: (_MATERNA, None))
    assert answer.entry == "provision:C"
    assert not [n for n in answer.notes if "is grounded in" in n]
    assert [n for n in answer.notes if "faceta" in n]
    assert not answer.by_elimination
    # **Y la política tiene que leer lo mismo que el campo dice.** Son
    # dos lugares y el `Answer` ya estaba cubierto, así que poner
    # `entry != found` de vuelta en la llamada a `_evidence` pasaba
    # verde: la ficha contaba una historia y la regla decidía con otra.
    # §M17 midió `by_elimination` sobre lo que decide, no sobre lo que
    # se muestra.
    assert not answer.verdict.evidence.by_elimination, (
        "la política lee el mismo hecho que la respuesta reporta"
    )


def test_the_vetoed_sibling_does_not_decide_the_policy(monkeypatch):
    """`[!]` **La ficha salía de una hoja y la política decidía con la
    otra.**

    Cuando una provisión funda dos hojas y sólo una sirve, `_by_facets`
    baja a esa hoja y `fill` la respeta. Pero `_evidence` recalculaba sus
    señales desde `closure(entry)`, y la clausura de una hoja **vuelve a
    alcanzar a su hermana** por la provisión que las funda. Verificado:
    la ficha salía de maternidad y `governing` nombraba la norma de
    adopción, que es la que decide si la respuesta lleva la salvedad de
    vigencia.

    Es el mismo arreglo que `flow.disambiguate` ya tenía: quien eligió
    una hermana sabe cuál es y la clausura no.
    """
    monkeypatch.setenv("FACETS", "1")

    def hoja(titulo, event, rige):
        return {"kind": "sheet", "escalafon": "Docente", "title": titulo, "event": event,
                "subjects": [], "gender": None, "instrument": "licencia", "purpose": None,
                "duration": None, "days": "Noventa (90)", "paid": "Con sueldo",
                "ruled_by": rige}

    graph = Graph(
        {
            "provision:P": {"kind": "provision", "escalafon": "Docente"},
            "sheet:MAT": hoja("LICENCIA POR MATERNIDAD", "maternidad", "norm:tenida"),
            "sheet:ADO": hoja("LICENCIA POR ADOPCION", "adopcion", "norm:ausente"),
            "norm:tenida": {"kind": "norm", "held": True, "citation": "Ley 1974",
                            "rank": "ley", "year": 1974},
            "norm:ausente": {"kind": "norm", "held": False, "citation": "Ley 9999",
                             "rank": "ley", "year": 9999},
        },
        (
            Edge("grounded_in", "sheet:MAT", "provision:P", "t"),
            Edge("grounded_in", "sheet:ADO", "provision:P", "t"),
        ),
    )
    answer = resolve(
        Case(asked="una maestra tuvo un bebe"), graph,
        Returning([passage(1, node="provision:P")]),
        facets_for=lambda q: (_MATERNA, None),
    )
    assert answer.entry == "sheet:MAT"
    assert answer.verdict.evidence.governing == "Ley 1974", (
        "la norma de la hoja elegida, no la de la hermana vetada"
    )
    assert answer.verdict.evidence.governing_held


def test_a_down_model_is_not_reported_as_an_injection(monkeypatch):
    """**Dos motivos con el mismo síntoma, y sólo uno se le dice al
    directivo.**

    `asked_facets` devuelve las seis vacías tanto cuando la consulta trae
    un marcador del protocolo —el control de seguridad disparando— como
    cuando el modelo no contestó. El primero sube al reparo porque es lo
    único que deja ver el intento; el segundo no, porque es ruido para
    quien lee y ya está en la telemetría.

    Lo separaba un `"marcador" in motivo` sobre prosa en español, que es
    una guarda que cualquier reescritura del mensaje rompe en silencio.
    Hoy lo separa `verifier.SMUGGLED`, que es la clave que esa ruta
    devuelve.
    """
    monkeypatch.setenv("FACETS", "1")
    graph = _grafo_tres(con_hoja_en_el_primero=True)
    vacias = Facets(None, (), None, None, None, None)

    caido = resolve(Case(asked="x"), graph, _tres_pasajes(),
                    facets_for=lambda q: (vacias, "el clasificador no respondió: timeout"))
    assert not [n for n in caido.notes if "no se leyeron las facetas" in n]

    contrabando = resolve(
        Case(asked="x"), graph, _tres_pasajes(),
        facets_for=lambda q: (vacias, f"{verifier.SMUGGLED}: «evento:»"),
    )
    assert [n for n in contrabando.notes if "no se leyeron las facetas" in n]
