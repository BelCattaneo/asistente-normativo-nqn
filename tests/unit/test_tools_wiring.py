"""Que una tool sin llamador esté declarada, y que una declarada no tenga llamador.

**El informe descubrió que las tools no estaban cableadas, y nada lo
había dicho.** El manifiesto del README prometía «lo que la norma
calcula, calculado y no generado: días y antigüedad» mientras ninguna
ficha traía un día calculado por una tool. La promesa y el código
derivaron sin que nada disparara, que es la regla 2 del método: un
supuesto que no es una guarda no existe.

Esto lo convierte en un rojo por los dos lados, y el segundo importa
más que el primero. Una función sin llamador tiene que estar en
`SIN_LLAMADOR` con su razón, y una que está ahí **no puede tener
llamador**: el día que alguien la cablee, este test falla y obliga a
sacarla de la lista. Sin ese recíproco la lista se vuelve prosa vieja,
que es el defecto que vino a cerrar.

`[!]` **Mide alcanzabilidad desde el producto y no «se menciona en
algún lado».** El producto son dos puntos de entrada, el borde y el
recorrido, y desde ahí se camina el grafo de importaciones. Sin eso
`src/evaluation/` contaría como cableado, y una tool que solo usa el
arnés de medición no llega a ninguna respuesta que un directivo lea.

`[!]` **Y propaga hacia adentro de `src/tools/`.** `rows_of`,
`documents_of` y `required_documents` no los llama nadie de afuera: los
llama `requirements_for`, que sí entra desde `interfaces.api`. Sin
propagar, los tres saldrían muertos y la lista de abajo tendría tres
razones inventadas para funciones que corren en cada consulta.

Por AST y no por `grep`, por lo mismo que `test_tools_surface.py`: los
docstrings de este proyecto son largos y nombran funciones todo el
tiempo, así que buscar el texto daría falsos positivos en la prosa.
"""

from __future__ import annotations

import ast
from pathlib import Path

#: Por dónde entra una consulta de verdad. El borde que sirve `uvicorn` y
#: el recorrido que ese borde corre.
#:
#: `graphs.langgraph_app` **no** está acá a propósito: es la misma máquina
#: escrita con LangGraph, existe porque la rúbrica la nombra, y no es lo
#: que `serve()` llama. Ponerla cambiaría la pregunta de «qué alcanza una
#: consulta» a «qué alcanza algún recorrido», que es otra cosa.
ENTRADAS = ("interfaces.api", "graphs.flow")

#: Las tools públicas que ningún módulo de `src/` llama, con su razón.
#:
#: La razón es una y está verificada: **las cinco de licencias piden la
#: fecha de alta**, que una pregunta de directivo nunca trae. Es el mismo
#: hecho que `kg/ficha.py` escribe en el campo `assumption` de la columna
#: de días, *«sin la fecha de ingreso no hay un número, así que se dan los
#: tramos que fija la norma»*, y por eso lo que sí se cablea es
#: `seniority_table` y no `ordinary_leave_days`.
#: `[!]` **Está vacío, y eso es el resultado y no un pendiente.** Las diez
#: que vivían acá se borraron: las cinco de licencias pedían la fecha de
#: alta, que la pregunta de un directivo no trae, y las cinco de plazos
#: necesitaban los circuitos transcriptos, de los que hay 7 de 77. Ninguna
#: de las dos razones se arregla escribiendo código, así que el código
#: sobraba. Lo que queda es la guarda: si alguien suma una tool que nadie
#: llama, el test de abajo falla y obliga a declararla acá con su razón.
SIN_LLAMADOR: dict[str, tuple[str, ...]] = {}

DECLARADAS = {nombre: razon for razon, nombres in SIN_LLAMADOR.items() for nombre in nombres}


def _modulos() -> dict[str, ast.Module]:
    """Cada módulo de `src/` por su nombre de importación."""
    return {
        str(ruta.with_suffix("")).removeprefix("src/").replace("/", "."): ast.parse(
            ruta.read_text(encoding="utf-8")
        )
        for ruta in sorted(Path("src").rglob("*.py"))
    }


def _importados(arbol: ast.Module, conocidos: set[str]) -> set[str]:
    """Los módulos de `src/` que éste importa.

    `from common import telemetry` nombra el paquete en `module` y el
    módulo de verdad en `names`, así que hay que probar las dos formas.
    Verificado: sin la segunda, `common.telemetry` salía inalcanzable
    aunque `agents.verifier` lo usa en cada llamada al modelo.
    """
    encontrados: set[str] = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ImportFrom) and nodo.module:
            encontrados.add(nodo.module)
            encontrados |= {f"{nodo.module}.{alias.name}" for alias in nodo.names}
        elif isinstance(nodo, ast.Import):
            encontrados |= {alias.name for alias in nodo.names}
    return encontrados & conocidos


def _alcanzables(modulos: dict[str, ast.Module]) -> set[str]:
    """Los módulos a los que una consulta puede llegar desde `ENTRADAS`."""
    vistos: set[str] = set()
    pendientes = [nombre for nombre in ENTRADAS]
    while pendientes:
        nombre = pendientes.pop()
        if nombre in vistos or nombre not in modulos:
            continue
        vistos.add(nombre)
        pendientes.extend(_importados(modulos[nombre], set(modulos)))
    return vistos


def _llamadas(arbol: ast.AST, candidatas: set[str]) -> set[str]:
    """Los nombres de `candidatas` que este árbol llama.

    Las dos formas: `requirements_for(...)` después de un
    `from tools.licences import`, y `licences.requirements_for(...)`
    después de un `from tools import licences`. La segunda hoy no corre y
    va igual, porque una guarda que solo cubre la forma de hoy no cubre la
    refactorización de mañana.
    """
    nombres: set[str] = set()
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Call):
            if isinstance(nodo.func, ast.Name):
                nombres.add(nodo.func.id)
            elif isinstance(nodo.func, ast.Attribute):
                nombres.add(nodo.func.attr)
    return nombres & candidatas


def _publicas(modulos: dict[str, ast.Module]) -> dict[str, str]:
    """Las funciones públicas de `src/tools/`, por el módulo que las define."""
    return {
        nodo.name: nombre
        for nombre, arbol in modulos.items()
        if nombre.startswith("tools.")
        for nodo in arbol.body
        if isinstance(nodo, ast.FunctionDef) and not nodo.name.startswith("_")
    }


def _cableadas(modulos: dict[str, ast.Module]) -> set[str]:
    """Las tools que una consulta alcanza, directo o por otra tool."""
    publicas = _publicas(modulos)
    alcanzables = _alcanzables(modulos)

    semilla: set[str] = set()
    for nombre, arbol in modulos.items():
        if nombre.startswith("tools.") or nombre not in alcanzables:
            continue
        semilla |= _llamadas(arbol, set(publicas))

    # Y de ahí hacia adentro: lo que una tool alcanzada llama.
    adentro = {
        nodo.name: _llamadas(nodo, set(publicas))
        for arbol in (modulos[m] for m in publicas.values())
        for nodo in arbol.body
        if isinstance(nodo, ast.FunctionDef) and not nodo.name.startswith("_")
    }
    vistas: set[str] = set()
    pendientes = list(semilla)
    while pendientes:
        funcion = pendientes.pop()
        if funcion in vistas:
            continue
        vistas.add(funcion)
        pendientes.extend(adentro.get(funcion, set()))
    return vistas


def test_the_product_can_reach_the_tools_at_all():
    """Si esto falla, lo de abajo mide otra cosa.

    Es la misma guarda contra el vacío que `test_tools_surface.py`: con
    los puntos de entrada renombrados el conjunto alcanzable se vacía,
    **todas** las tools saldrían muertas y el test siguiente fallaría por
    el motivo equivocado. Mejor que lo diga esta línea.
    """
    modulos = _modulos()
    assert set(ENTRADAS) <= set(modulos), (
        f"los puntos de entrada del producto no existen: {sorted(set(ENTRADAS) - set(modulos))}"
    )
    publicas = _publicas(modulos)
    assert publicas, "no hay funciones públicas en src/tools/: este test dejó de mirar"
    assert "tools.licences" in _alcanzables(modulos), (
        "ninguna tool es alcanzable desde el producto, que es justo lo que el "
        "informe reportó como defecto"
    )


def test_every_tool_without_a_caller_is_declared():
    """Una tool muerta y sin declarar es la promesa que derivó."""
    modulos = _modulos()
    huerfanas = set(_publicas(modulos)) - _cableadas(modulos)
    assert huerfanas <= set(DECLARADAS), (
        f"estas tools no las llama nadie y no están declaradas en SIN_LLAMADOR: "
        f"{sorted(huerfanas - set(DECLARADAS))}"
    )


def test_no_declared_absence_is_actually_wired():
    """**El recíproco, que es el que mantiene la lista viva.**

    Sin esto `SIN_LLAMADOR` envejece igual que la línea del README:
    alguien cablea una tool, la lista sigue diciendo que nadie la llama, y
    el documento vuelve a describir un sistema que no es.
    """
    modulos = _modulos()
    mienten = set(DECLARADAS) & _cableadas(modulos)
    assert not mienten, (
        f"SIN_LLAMADOR dice que nadie las llama y el producto las alcanza: "
        f"{sorted(mienten)}. Sacalas de la lista"
    )


def test_a_declared_absence_carries_a_reason():
    """Un nombre sin razón es una lista de pendientes, no una declaración."""
    for nombre, razon in DECLARADAS.items():
        assert razon and len(razon) > 20, f"{nombre} está declarada sin razón"
