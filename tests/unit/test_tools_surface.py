"""Que las tools deterministas no puedan tocar nada fuera de su cuenta.

**Es el principio de privilegios mínimos de la clase 2**, que lo pide por
nombre: *«limitar las herramientas, permisos y recursos disponibles para
cada agente a lo estrictamente necesario»*. Una tool que el sistema
expone para calcular días o resolver un formulario no tiene por qué
abrir un archivo, hablar por red ni lanzar un proceso — y si un día
pudiera, la vía de ataque que la clase llama *«uso de herramientas
externas»* deja de ser teórica: el modelo elige los argumentos.

`[!]` **§M30 ya lo había verificado por AST, y se quedó en medición.**
Una medición dice cómo estaba el código ese día; una guarda dice cómo
tiene que estar cada vez. Es la regla 2 del método —un supuesto que no
es una guarda no existe— aplicada al ítem de seguridad.

Mira el **árbol sintáctico y no el texto**: buscar `"open("` con `grep`
daría falsos positivos en los docstrings, que en este proyecto son
largos, y falsos negativos con `getattr(builtins, "op" + "en")`.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

TOOLS = sorted(Path("src/tools").glob("*.py"))

#: Lo que una tool determinista no puede nombrar. Disco, red, procesos y
#: las dos puertas que convierten una cadena en código.
#:
#: `datetime` y `date` **sí** están permitidos y por eso no figuran: una
#: tool de plazos necesita saber qué día es hoy, y eso no es una
#: capacidad peligrosa sino la aritmética que calcula el vencimiento.
PROHIBIDOS = {
    "open", "exec", "eval", "compile", "__import__", "input",
    "os", "sys", "subprocess", "socket", "shutil", "pathlib", "requests",
    "urllib", "http", "pickle", "importlib", "ctypes", "tempfile",
}


def test_there_are_tools_to_look_at():
    """Si `src/tools/` se vacía o se renombra, lo de abajo pasa sin mirar
    nada. Es el mismo reparo que la guarda del caché versionado."""
    assert TOOLS, "no hay tools: este test dejó de mirar la superficie"


@pytest.mark.parametrize("ruta", TOOLS, ids=lambda p: p.name)
def test_a_tool_opens_no_file_and_speaks_to_no_network(ruta):
    """Ni importa ni llama a nada que salga de su propio cálculo."""
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))

    importados = {
        (nodo.module or "").split(".")[0]
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.ImportFrom)
    } | {
        alias.name.split(".")[0]
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Import)
        for alias in nodo.names
    }
    assert not (importados & PROHIBIDOS), (
        f"{ruta.name} importa {sorted(importados & PROHIBIDOS)}"
    )

    llamados = {
        nodo.func.id
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name)
    }
    assert not (llamados & PROHIBIDOS), (
        f"{ruta.name} llama a {sorted(llamados & PROHIBIDOS)}"
    )

    # Y nada de `builtins.algo` por la puerta de atrás.
    atributos = {
        f"{nodo.value.id}.{nodo.attr}"
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Attribute) and isinstance(nodo.value, ast.Name)
    }
    assert not {a for a in atributos if a.split(".")[0] in PROHIBIDOS}, (
        f"{ruta.name} alcanza {sorted(a for a in atributos if a.split('.')[0] in PROHIBIDOS)}"
    )
