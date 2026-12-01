"""Lo que el recuperador sirve, medido contra el corpus **construido**.

Vivían en `tests/unit/test_hybrid.py` y no son unitarios: `load_corpus()`
levanta sin `data/processed/`, así que en un clon limpio uno era un
`FileNotFoundError` y el otro un salteo escrito a mano. Los dos afirman
cuentas sobre el corpus de verdad —cuántos pasajes sirve cada capa y
cuáles deja afuera la segunda copia—, que es exactamente lo que un test
de integración afirma.

La guarda es de módulo y no un `autouse`: un `autouse` es de función y
pytest construye los de módulo primero, así que llega tarde.
"""

import pytest

from rag.retrievers.hybrid import CORPUS, RETRIEVABLE

pytestmark = [
    pytest.mark.corpus,
    pytest.mark.skipif(
        not all((CORPUS / f"{name}.json").exists() for name in RETRIEVABLE),
        reason="corpus sin parsear — correr `make parse-corpus`",
    ),
]


def test_dropping_the_second_copy_cannot_lose_a_graph_entry(monkeypatch):
    """La propiedad que vuelve el canje defendible: **ninguno de los que
    salen puede ser entrada al grafo**, porque una página cruda no tiene
    artículo. Si alguno tuviera, sacarlo costaría respuestas en vez de
    liberar lugares, y habría que medirlo de nuevo.

    `[!]` **La cuenta depende del interruptor, y los dos lados van.**
    Prendida salen **340**: los 338 más las 2 páginas planas de la `Ley
    2622`, que `ARTICULATED` promovió a artículo — el mismo texto a otra
    granularidad, y ahí el canje es estrictamente mejor porque la copia
    que las reemplaza **sí** puede ser entrada. Apagada salen **350**: los
    338 más las 12 provisiones, que no se sirven.

    Y la propiedad no es la misma de los dos lados, así que se enuncia
    dos veces en vez de forzar una. Prendida: ninguno de los que salen
    tiene artículo. Apagada: los únicos que salen **con** artículo son
    las 12, y por cada una sigue servida la página plana de su norma —
    que es la diferencia entre no servir una representación y perder el
    texto.
    """
    from kg.build import node_of
    from rag.retrievers.hybrid import load_corpus, once

    corpus = load_corpus()

    monkeypatch.setenv("ARTICULATED_LAYER", "1")
    fuera = [r for r in corpus if not once(r)]
    assert len(fuera) == 340, f"prendida salieron {len(fuera)}"
    assert not [r for r in fuera if r.get("article")], (
        "alguno de los que se sacan tiene artículo, así que podría ser entrada"
    )
    # La mitad que entra en lugar de las dos planas sí tiene nombre de
    # nodo, que es la razón por la que la capa existe.
    sustitutas = [r for r in corpus if r["corpus"] == "articuladas"]
    assert sustitutas, "sin la capa articulada esto no afirma nada"
    assert all(once(r) and node_of(r) for r in sustitutas)

    monkeypatch.setenv("ARTICULATED_LAYER", "0")
    fuera = [r for r in corpus if not once(r)]
    assert len(fuera) == 350, f"apagada salieron {len(fuera)}"
    con_articulo = [r for r in fuera if r.get("article")]
    assert {r["corpus"] for r in con_articulo} == {"articuladas"}
    servidas = {r.get("norm") for r in corpus if once(r) and r["corpus"] == "cosechadas"}
    assert {r["norm"] for r in con_articulo} <= servidas, (
        "una norma salió de las dos capas: ahí sí se pierde el texto"
    )


def test_the_retrievable_total_is_the_sum_of_its_layers():
    """`[!]` **La prosa del repo decía 1.667 y son 1.701 sin la capa
    nueva.** Nada lo guardaba, que es exactamente por qué derivó 34
    pasajes sin que nadie lo viera. Esto no fija un número —el corpus
    crece— sino la identidad: el corpus que el recuperador sirve es
    **exactamente** la suma de los archivos de sus capas, sin pasajes
    perdidos ni duplicados.
    """
    import json
    from pathlib import Path

    from rag.retrievers.hybrid import CORPUS, RETRIEVABLE, load_corpus

    por_capa = {
        name: sum(
            1
            for record in json.loads(
                Path(CORPUS / f"{name}.json").read_text(encoding="utf-8")
            )
            if record.get("text")
        )
        for name in RETRIEVABLE
    }
    corpus = load_corpus()
    assert len(corpus) == sum(por_capa.values()), por_capa
    servido = {}
    for record in corpus:
        servido[record["corpus"]] = servido.get(record["corpus"], 0) + 1
    assert servido == por_capa, "una capa sirve otra cantidad que la que tiene"
