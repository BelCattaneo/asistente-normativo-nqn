"""Tests de la ruta por título, que era el único módulo de `src/` sin uno.

Lo que esta ruta aporta es contestar desde una hoja que **ninguna norma
del corpus funda** —la hoja docente de maternidad descansa en una ley que
no está parseada, así que no tiene `grounded_in` y la clausura no puede
alcanzarla—. Y lo que hay que cuidar es lo que la acota: corre sólo
cuando la recuperación de pasajes falló de una forma que se puede
nombrar, porque ensancharla está medido en **C1 de 4 a 9 y la precisión
de 86% a 73%** (§M70).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from rag.retrievers.sheets import OFFERED, by_title, by_title_on, closest


def _archivo(path, *nodos):
    path.write_text(
        json.dumps([
            {"node": n, "text": t, "corpus": "hojas"} for n, t in nodos
        ]),
        encoding="utf-8",
    )
    return path


# ----- el índice, y el respaldo que no puede impedir arrancar ---------


def test_without_the_file_the_route_is_absent_and_does_not_raise(tmp_path):
    """`None` y no una excepción: es un respaldo, y un respaldo que impide
    arrancar es peor que no tenerlo. Quien lo llama ya sabe seguir sin él."""
    assert by_title(tmp_path / "no-esta.json") is None


def test_a_file_that_appears_later_is_picked_up(tmp_path):
    """`[!]` **El `lru_cache` cacheaba también el `None`.**

    Con el archivo ausente devolvía `None` y seguía devolviéndolo después
    de que el archivo aparecía, así que una API levantada antes de
    `make parse-corpus` dejaba la ruta muerta para toda la vida del
    proceso. Ahora el disco se mira en cada llamada y lo cacheado es sólo
    la construcción.
    """
    path = tmp_path / "hojas.json"
    assert by_title(path) is None
    _archivo(path, ("sheet:M:1:0", "LICENCIA POR MATERNIDAD"))
    index = by_title(path)
    assert index is not None
    assert len(index.records) == 1


def test_the_built_index_is_not_rebuilt_for_the_same_file(tmp_path):
    """Lo caro se construye una vez: son 86 títulos, pero la propiedad es
    que el respaldo no cueste una construcción por consulta."""
    path = _archivo(tmp_path / "hojas.json", ("sheet:M:1:0", "LICENCIA X"))
    assert by_title(path) is by_title(path)


def test_the_switch_is_off_unless_it_is_written(monkeypatch):
    """Apagada por omisión: lo que la prenda tiene que ser una corrida que
    la regla de §M52 acepte, y hasta entonces no cambia lo que se entrega."""
    monkeypatch.delenv("TITLES", raising=False)
    assert by_title_on() is False
    monkeypatch.setenv("TITLES", "0")
    assert by_title_on() is False
    monkeypatch.setenv("TITLES", "1")
    assert by_title_on() is True


# ----- qué títulos se ofrecen -----------------------------------------


@dataclass
class Denso:
    """Un índice de juguete: `closest` sólo le pide `records` y `densely`.

    Con el `Hybrid` real haría falta bajar un modelo de 1 GB para ordenar
    tres cadenas, y lo que se fija acá no es el orden sino qué sale y
    cuánto.
    """

    records: list[dict]
    vistos: list[tuple] = field(default_factory=list)

    def densely(self, question, top=10, allowed=None):  # noqa: ANN001, ANN201
        self.vistos.append((question, top, allowed))
        orden = range(len(self.records)) if allowed is None else sorted(allowed)
        return list(orden)[:top]


def test_what_comes_back_are_graph_nodes_and_not_rows():
    """La ruta entra al grafo por una hoja, así que lo que devuelve tiene
    que ser el nombre del nodo y no el texto del título."""
    index = Denso([{"node": "sheet:M:1:0", "text": "LICENCIA X"}])
    assert closest(index, "x") == ["sheet:M:1:0"]


def test_a_row_without_a_node_is_left_out_and_not_named_empty():
    """Regla 10: lo que no se puede ubicar no entra como una cadena vacía
    que después nadie puede buscar en el grafo."""
    index = Denso([
        {"node": "sheet:M:1:0", "text": "LICENCIA X"},
        {"text": "UNA FILA SIN NODO"},
    ])
    assert closest(index, "x") == ["sheet:M:1:0"]


def test_only_so_many_titles_are_offered_to_the_verifier():
    """`OFFERED` y no más: §M39 midió `chooses` con **dos** candidatos, y
    ofrecerle diez es otra pregunta que no está medida."""
    index = Denso([{"node": f"sheet:M:{i}:0", "text": f"LICENCIA {i}"} for i in range(10)])
    assert len(closest(index, "x")) == OFFERED
    assert index.vistos[0][1] == OFFERED


def test_the_predicate_narrows_inside_the_index_and_not_after():
    """Igual que en el recuperador de pasajes: filtrar después gasta el
    presupuesto de candidatos en filas que el caso no puede usar."""
    index = Denso([{"node": f"sheet:M:{i}:0", "text": f"LICENCIA {i}"} for i in range(5)])
    assert closest(index, "x", {3, 4}) == ["sheet:M:3:0", "sheet:M:4:0"]
    assert index.vistos[0][2] == {3, 4}
