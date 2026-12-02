"""The evaluation sample held against the real graph and corpus.

The unit tests pin the *logic* on a two-node graph. These pin the
**assumptions about the real data** that the logic rests on, which is the
half nobody can see by reading: `BY_HAND_EXPECTS` was written by hand as
prefixes, and nothing said so until an exact match started failing.
"""

import re
from pathlib import Path

import pytest

from agents.verifier import judges
from answer import retriever
from evaluation.sample import BY_HAND, BY_HAND_EXPECTS, derived, targets, untitled
from evaluation.scoring import escalafon_of
from graphs.flow import run
from kg.ficha import Case
from kg.graph import load
from rag.retrievers.hybrid import load_corpus


@pytest.fixture(scope="module")
def graph():
    try:
        return load()
    except FileNotFoundError:
        pytest.skip("no graph — run `make kg`")


@pytest.fixture(scope="module")
def hybrid():
    """El recuperador **de producción**, con el reordenador prendido.

    Es el único test que lo carga, y por eso es de módulo: el embedder y
    el cross-encoder son el minuto que cuesta, y lo que fija es la puerta
    de entrada del producto. Con `Hybrid(records)` sería más barato y
    estaría midiendo otra configuración.
    """
    try:
        return retriever()
    except (FileNotFoundError, ValueError):
        pytest.skip("no corpus — run scripts/fetch_corpus.sh")


@pytest.fixture(scope="module")
def records():
    try:
        return load_corpus()
    except (FileNotFoundError, ValueError):
        pytest.skip("no corpus — run scripts/fetch_corpus.sh")


def titles(graph) -> set[str]:
    return {
        attrs["title"]
        for attrs in graph.nodes.values()
        if attrs.get("kind") == "sheet" and attrs.get("title")
    }


def test_every_hand_written_case_names_a_node_the_graph_holds(graph):
    for case in BY_HAND:
        assert case.node in graph.nodes, case.node


def test_every_hand_written_expectation_is_an_exact_sheet_title(graph):
    """Written as prefixes once, which is how a Docente case passed on a
    General sheet and how a title the Manual does not hold went unnoticed."""
    for node, expected in BY_HAND_EXPECTS.items():
        assert expected in titles(graph), f"{node}: {expected!r} no es un título exacto"


def test_each_expectation_is_of_the_escalafon_its_node_asks_about(graph):
    """Right licence, wrong escalafón is the failure the ficha guards against.

    An expectation of the other escalafón would score that failure as a
    hit, which is exactly what the prefix form did for `ANEXO_II:6:g`.
    """
    for node, expected in BY_HAND_EXPECTS.items():
        asked = graph.nodes[node].get("escalafon")
        sheet = escalafon_of(graph, expected)
        if asked and sheet:
            assert asked == sheet, f"{node} pregunta por {asked} y espera una hoja {sheet}"


def test_every_hand_written_case_has_an_expectation():
    """A case with no label is not scorable, and §M17 passed three of them."""
    assert {case.node for case in BY_HAND} == set(BY_HAND_EXPECTS)


def test_the_derived_sample_resolves_and_nothing_is_lost_in_silence(graph, records):
    cases = derived(graph)
    assert cases, "la muestra derivada quedó vacía"
    assert untitled(graph) == [], "hay hojas sin título que no se pueden preguntar"
    for case in cases:
        assert targets(records, case.node), f"{case.node} no tiene pasaje recuperable"


# --- los tres ejemplos de la interfaz, que son lo primero que se toca ---


def test_the_examples_of_the_page_do_what_the_page_says(graph, hybrid, monkeypatch):
    """`#75`: los tres anteriores no hacían lo que su propia nota decía.

    Dos de ellos copiaban el título de la hoja —que §M40 midió como la
    forma de pregunta que mide otra cosa— y uno de esos dos caía en
    `norma_ausente` porque `LICENCIA POR MATRIMONIO DEL AGENTE` sin
    paréntesis es la hoja **General**, cuya norma el corpus no tiene.

    Se leen de la página y no se copian acá: un ejemplo que cambia en la
    interfaz y no acá deja el test verde sobre lo que ya no se muestra.

    Y se corren **en la configuración de producción**, con el
    Verificador, porque es la que el directivo toca. La primera versión
    corría sin modelo diciendo que los tres daban la misma regla con él y
    sin él, y §M43 lo desmintió: desde que `MATRIMONIO DE HIJOS DEL
    AGENTE` cuenta como ambigua, el primer ejemplo **sin modelo** se
    queda con las dos hojas que funda el `Art. 6° g)` y pregunta el
    escalafón. Eso queda afirmado abajo, que es lo que el Verificador
    aporta medido en un caso concreto.
    `[!]` **Los tres se movieron con multi-query, y la razón es el
    corpus.** Antes el primero daba `completa` con el modelo; ahora las
    tres formas fundidas alcanzan también la hoja del escalafón
    **general**, cuya norma el corpus no tiene (48 de 86, §M9), así que la
    respuesta sale con la salvedad de vigencia. El ejemplo sigue
    mostrando una salida distinta de la política —que es para lo que
    está— y ninguna de las tres miente: contesta y avisa qué no pudo
    verificar.

    `[m]` **Y el segundo se movió otra vez, ahora hacia contestar.** Daba
    `falta_dato_determinante` porque pedía el escalafón, y «una maestra»
    ya lo dice: desde que `_gaps` lee el rol de la consulta
    (`kg.ficha.escalafon_of`) el dato no falta y la política contesta con
    la hoja de maternidad, con la salvedad de vigencia.

    `[!]` **Y esta línea cazó dos intentos fallidos del mismo cambio.** El
    primero además **filtraba** la recuperación por el escalafón
    inferido, y este ejemplo contestaba `completa` con `FRANQUICIA POR
    CAMBIO DE FUNCIONES` — una licencia equivocada afirmada sin salvedad.
    El segundo sólo **callaba la pregunta**, y entonces contestaba *«la
    licencia por maternidad, para el escalafón **general**…»* a una
    consulta que dice «una maestra»: la mitad equivocada, sin repreguntar.
    El vector de las 60 quedó **idéntico** en los dos: sus cuatro
    preguntas de maternidad dicen «maternidad» y traen el escalafón
    declarado, así que el arnés no tenía con qué verlo.

    `[v]` **Por eso vuelve a `falta_dato_determinante`**, que es donde
    estaba antes de §M66: la consulta nombra Docente, la ficha que se
    armó es General, y un dato contradicho **no es un dato dicho**. El
    rol sirve para no repetir una pregunta ya contestada, no para
    sustituirla.

    `[!]` **Los cuatro de ahora son otros, y los tres anteriores salieron
    por lo que este test mide.** «Una docente titular se casa» contesta
    *«para el escalafón **general**»* —la hoja de matrimonio no difiere
    entre escalafones, así que `ambiguous_titles` con razón no
    repregunta, pero la oración afirma el que no se preguntó—; «cual es
    el regimen disciplinario» cae en `pedir_dato`, que en una pregunta
    fuera de alcance se lee como un sistema roto y no como el «si no lo
    sé, lo digo» del subtítulo; y «una maestra tuvo un bebé» pregunta el
    escalafón y, al contestarle **Docente**, emite `completa` con
    `FRANQUICIA POR CAMBIO DE FUNCIONES`: una licencia equivocada,
    afirmada **sin salvedad**, a dos clics de la pantalla inicial. Es el
    caso que la ruta por título arregla y que §M72 dejó apagado.

    Los cuatro de ahora salen uno por desenlace de la política —emite
    limpio, emite con la salvedad de vigencia, y se abstiene— y los dos
    escalafones están representados, para que no parezca que sólo sabe
    de docentes.

    `[!]` **Y corre con el proveedor local declarado.** Estos desenlaces
    dependen de la reescritura, que sale de la caché versionada, y esa
    caché es la del modelo local: con `GROQ_API_KEY` en el ambiente el
    archivo que se busca es otro, la reescritura sale vacía y el cuarto
    ejemplo cambia de regla. No es un test frágil, es que una corrida
    remota **es** otra configuración.
    """
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    page = (Path(__file__).parents[2] / "src/interfaces/index.html").read_text(encoding="utf-8")
    bloque = page[page.index("const EXAMPLES = ["):page.index("];", page.index("const EXAMPLES"))]
    ejemplos = re.findall(r'"([^"]+)"', bloque)
    assert len(ejemplos) == 4, "la página muestra cuatro"

    sin_modelo = [run(Case(asked=a), graph, hybrid, ask=False).verdict.rule for a in ejemplos]
    assert sin_modelo == [
        "completa",
        "completa",
        "norma_ausente",
        "sin_hoja",
    ], dict(zip(ejemplos, sin_modelo, strict=True))

    if judges("¿contesta esto?", ("LICENCIA POR X",))[0] is None:
        pytest.skip("el Verificador no contesta — levantá `ollama` para fijar los tres ejemplos")
    con_modelo = [run(Case(asked=a), graph, hybrid, ask=True).verdict.rule for a in ejemplos]
    assert con_modelo == [
        "completa",
        "completa",
        "norma_ausente",
        "sin_hoja",
    ], dict(
        zip(ejemplos, con_modelo, strict=True)
    )
