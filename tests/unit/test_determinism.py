"""Que dos corridas del barrido se puedan comparar entre sí.

`#44` lo dice con precisión: *«temperatura cero, semillas fijas y versiones
de modelo pinneadas. Sin esto el sweep no es comparable entre corridas y
los cuatro brazos no significan nada»*. El modo de falla no es un error:
es que §M32 diga que la estructura vale +0,21 de recall cuando lo que
cambió entre las dos corridas fue el orden de iteración de un conjunto.

Lo que no se puede testear acá es la corrida entera —son minutos—, así
que eso va como `make verify-determinism`, que corre un brazo dos veces y
difiere los JSONL. Acá van las tres propiedades de las que depende.
"""

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

from agents.verifier import MODEL, SEED, TEMPERATURE, _asked
from evaluation.ranking import passage_ids
from interfaces import wording
from rag.retrievers.hybrid import DENSE, RERANKER, Hybrid

#: Los módulos por los que pasa un ranking antes de ser un número.
RANKING = (
    "src/rag/retrievers/hybrid.py",
    "src/answer.py",
    "src/kg/query.py",
    "src/evaluation/ranking.py",
)

#: Etiquetas que se mueven bajo los pies. Pinnear `gemma2:9b` no es
#: pinnear un digest, pero `latest` es la diferencia entre «el modelo que
#: midió §M12» y «el que haya hoy».
FLOATING = ("latest", "main", "master", "dev", "nightly")


def indexed(*texts: str) -> Hybrid:
    """Un recuperador sobre textos a mano. No toca el modelo denso."""
    return Hybrid(
        records=[{"text": t, "corpus": "a"} for t in texts],
        cache=None,
    )


# ----- temperatura cero y versiones pinneadas --------------------------


def test_the_only_model_that_judges_runs_at_temperature_zero():
    assert TEMPERATURE == 0.0


def test_temperature_and_seed_travel_in_the_request_and_not_only_in_a_constant(monkeypatch):
    """Que la constante exista no es que llegue al pedido.

    El test de arriba afirma `TEMPERATURE == 0.0`, que es una constante
    comparada consigo misma: sacarla del diccionario de `options` no lo
    pone rojo. Esto intercepta el pedido y mira lo que ollama recibe, así
    que muere si alguien saca cualquiera de las dos claves.

    **Y declara que mira la forma local**, porque desde que hay dos
    proveedores el cuerpo depende del ambiente: con `GROQ_API_KEY` puesta
    `options` no existe y esto se ponía rojo en la máquina de quien usa
    el proveedor remoto, que es justo quien más corre los tests.
    """
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    sent: dict = {}

    class _Answered:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self) -> bytes:
            return json.dumps({"response": "CONTESTA: SI"}).encode()

    def _urlopen(request, timeout=None):  # noqa: ANN001, ARG001
        sent.update(json.loads(request.data))
        return _Answered()

    monkeypatch.setattr("urllib.request.urlopen", _urlopen)
    said, broke = _asked("un prompt cualquiera", MODEL)
    assert (said, broke) == ("CONTESTA: SI", None)
    assert sent["options"]["temperature"] == 0.0
    assert sent["options"]["seed"] == SEED


def test_the_drafting_layer_imports_no_model_at_all():
    """La redacción es determinista por construcción (§M28): no hay
    temperatura que fijar porque no hay modelo. Si alguien mete uno, el
    barrido deja de ser reproducible y esto se pone rojo.

    `[!]` **Miraba `agents/draft.py`, que no redacta.** Ese módulo era un
    duplicado que su propio docstring declaraba —«el recorrido no lo
    llama: redacta `interfaces/wording.py`»— así que la guarda pasaba
    cuidando un archivo muerto mientras el que arma la respuesta de
    verdad quedaba sin cubrir. Se borró el módulo y la guarda quedó.
    """
    source = Path(wording.__file__).read_text(encoding="utf-8")
    for sospechoso in ("ollama", "ChatOllama", "OpenAI", "SentenceTransformer"):
        assert sospechoso not in source, f"{sospechoso} entró a la redacción"


def test_every_model_is_pinned_to_a_name_that_does_not_move():
    for nombre in (DENSE, RERANKER, MODEL):
        assert nombre, "un modelo sin nombre se resuelve a lo que haya"
        for flotante in FLOATING:
            assert not nombre.endswith(flotante), f"{nombre} apunta a una etiqueta móvil"


# ----- el ranking no depende del orden de iteración de un conjunto -----


def iterated_sets(tree: ast.AST) -> list[int]:
    """Las líneas donde un conjunto se consume en un orden.

    Un `set` no tiene orden definido entre procesos cuando sus elementos
    son strings —depende de `PYTHONHASHSEED`—, así que convertirlo a lista
    o recorrerlo con un `for` mete no-determinismo que **no falla**:
    devuelve otro ranking.

    Lo que se busca es sintáctico y por eso chequeable: un conjunto
    construido ahí mismo —literal, comprensión o `set(...)`— y entregado a
    algo que depende del orden. `sorted(...)` no cuenta, que es la forma
    correcta y la que el código usa hoy (`kg/query.py:135`).
    """
    def is_set(node: ast.AST) -> bool:
        if isinstance(node, ast.SetComp | ast.Set):
            return True
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "set"
        )

    found: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.For) and is_set(node.iter):
            found.append(node.lineno)
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in ("list", "tuple")
            and node.args
            and is_set(node.args[0])
        ):
            found.append(node.lineno)
    return found


def test_no_module_in_the_ranking_path_consumes_a_set_in_order():
    for path in RANKING:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        lineas = iterated_sets(tree)
        assert not lineas, f"{path} recorre un conjunto en las líneas {lineas}"


def test_the_detector_sees_the_three_shapes_it_is_looking_for():
    """Un detector que no detecta nada pasa igual (regla 8). Estas son las
    tres formas, y las tres tienen que aparecer."""
    tree = ast.parse(
        "for x in {1, 2}: pass\n"
        "y = list({i for i in z})\n"
        "w = tuple(set(v))\n"
    )
    assert len(iterated_sets(tree)) == 3


def test_sorting_a_set_is_not_flagged():
    """Es la forma correcta, y marcarla haría que el test se desactive."""
    assert iterated_sets(ast.parse("for x in sorted({1, 2}): pass")) == []


# ----- el mismo corpus da el mismo ranking -----------------------------


TEXTOS = (
    "licencia ordinaria para descanso anual",
    "licencia por matrimonio del agente",
    "antigüedad requerida para el beneficio",
    "licencia por razones de estudios",
)


def test_the_same_query_twice_gives_the_same_ranking():
    retriever = indexed(*TEXTOS)
    primera = retriever.lexically("licencia por estudios", top=3, allowed=None)
    assert retriever.lexically("licencia por estudios", top=3, allowed=None) == primera


def test_two_retrievers_over_the_same_corpus_agree():
    """Dos índices construidos por separado sobre el mismo corpus dan el
    mismo ranking: lo que fija es que el índice no dependa de nada que se
    acumule entre una construcción y la otra.

    `[!]` **Y no son «dos procesos», aunque el docstring lo decía.** Los
    dos se construyen acá. La propiedad entre procesos la verifican
    `test_the_names_survive_another_hash_seed` para los nombres y
    `make verify-determinism` para la corrida entera.
    """
    uno = indexed(*TEXTOS).lexically("licencia por estudios", top=3, allowed=None)
    otro = indexed(*TEXTOS).lexically("licencia por estudios", top=3, allowed=None)
    assert uno == otro


def test_the_names_the_metrics_are_counted_on_are_stable():
    """`passage_ids` es el denominador de Recall@k, y esto fija que sea
    **pura dentro de un proceso**: llamarla dos veces no puede devolver
    otra cosa, que es lo que cazaría una versión que mutara su entrada.

    `[!]` **No es la propiedad entre corridas, aunque el docstring lo
    decía.** Dos llamadas en el mismo proceso coinciden **también** para
    una función que varía entre procesos —el orden de iteración de un
    conjunto es fijo dentro de uno—, así que esta forma no puede fallar
    por la razón que la justificaba. Ésa la verifica el test de abajo.
    """
    records = [{"text": t, "corpus": "a"} for t in TEXTOS]
    assert passage_ids(records) == passage_ids(records)


#: Pasajes que **sí** tienen nombre de nodo, que es la condición de la que
#: depende el test de abajo. Con los `TEXTOS` de arriba `node_of` devuelve
#: `None` en los cuatro, así que el conjunto `once` de `passage_ids` queda
#: vacío y no hay orden de iteración que pueda moverse: el test habría
#: pasado sin poder fallar. Cuatro nombres distintos y ninguno repetido,
#: para que los cuatro entren al conjunto.
CON_NODO = [
    {"text": "x", "corpus": "regimen", "annex": "ANEXO II", "article": a, "inciso": i,
     "nature": "norma"}
    for a, i in ((6, "g"), (7, "g"), (3, None), (4, "a"))
]


def _named_under(seed: str) -> str:
    """`passage_ids` sobre el mismo corpus, en un proceso con esa semilla.

    En otro proceso y no con `monkeypatch`: `PYTHONHASHSEED` se lee **al
    arrancar** el intérprete, así que tocarla acá no mueve nada y el test
    quedaría verde sin haber cambiado la condición que dice variar.
    """
    program = (
        "import sys; sys.path.insert(0, 'src');"
        "from evaluation.ranking import passage_ids;"
        f"print(passage_ids({CON_NODO!r}))"
    )
    ran = subprocess.run(
        [sys.executable, "-c", program],
        capture_output=True, text=True, check=True,
        env={**os.environ, "PYTHONHASHSEED": seed},
    )
    return ran.stdout.strip()


def test_the_names_survive_another_hash_seed():
    """Los nombres son los mismos con dos semillas de hash distintas.

    Es la propiedad que el barrido necesita de verdad: `passage_ids`
    construye un conjunto (`once`) y lo que un conjunto puede mover entre
    **procesos** es su orden de iteración. Si los nombres se movieran,
    dos corridas nombrarían lo mismo distinto y §M32 compararía recalls
    que no hablan del mismo denominador.

    Y antes del resultado, las dos señales de instrumento roto: que el
    subproceso no haya impreso nada —ahí los dos lados son vacíos y la
    igualdad se cumple sin haber medido— y que lo que imprimió no traiga
    nombres de nodo, que es la condición que vuelve observable el orden
    del conjunto.
    """
    uno, otro = (_named_under(seed) for seed in ("1", "2"))
    assert uno, "el subproceso no imprimió nada: eso es el instrumento, no la propiedad"
    assert "provision:" in uno, f"sin nombres de nodo el conjunto queda vacío: {uno}"
    assert uno == otro, f"los nombres cambian con la semilla: {uno} contra {otro}"
