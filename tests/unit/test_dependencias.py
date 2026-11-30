"""Que lo declarado en `pyproject.toml` sea lo que el código usa.

**El `pyproject` se desalinea solo**, y el repo lo pagó: llegó a declarar
**ocho** dependencias de runtime que nadie importaba —un vector store, un
framework de grafos, medio stack de datos y el SDK de otro proveedor— y
dos de ellas eran justamente las que una decisión documentada había
descartado: `networkx` («a plain structure and not a `networkx` object on
purpose», `kg/build.py`) y el supervisor de langgraph («sin supervisor, y
eso es una corrección al plan», `graphs/flow.py`).

La peor no era el peso: **`langchain-openai` contradecía el argumento del
proyecto**. El modelo es local porque el corpus toca datos de salud, y
tener declarado el SDK de otro proveedor lo desmiente en el primer archivo
que alguien abre para auditarlo.

Esto no mide calidad de código: mide que el archivo que promete reproducir
de cero diga la verdad.
"""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

#: Las que **se corren por línea de comandos** y por eso no aparecen en
#: ningún `import`. Van con el comando que las usa al lado: una entrada
#: nueva acá tiene que poder justificarse igual.
#:
#:     uvicorn   `make run-api` → uvicorn interfaces.api:serve
#:     ocrmypdf  `scripts/reocr_*.sh` → python -m ocrmypdf
POR_COMANDO = {"uvicorn", "ocrmypdf"}

#: Cómo se llama el módulo cuando no es el nombre del paquete.
MODULO = {
    "rank-bm25": "rank_bm25",
    "sentence-transformers": "sentence_transformers",
    "pypdfium2": "pypdfium2",
    "pillow": "PIL",
}

RAICES = ("src", "tests", "scripts")


def _declaradas() -> set[str]:
    datos = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    return {
        dep.split(">")[0].split("=")[0].split("[")[0].strip()
        for dep in datos["project"]["dependencies"]
    }


def _importados() -> set[str]:
    """Los módulos de primer nivel que el repo importa, por AST.

    Por AST y no por `grep`: un `import` dentro de una función —que este
    repo usa para no pagar `numpy` al cargar— no empieza la línea.
    """
    vistos: set[str] = set()
    for raiz in RAICES:
        for path in Path(raiz).rglob("*.py"):
            if "__pycache__" in str(path):
                continue
            for nodo in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(nodo, ast.Import):
                    vistos.update(alias.name.split(".")[0] for alias in nodo.names)
                elif isinstance(nodo, ast.ImportFrom) and nodo.module and not nodo.level:
                    vistos.add(nodo.module.split(".")[0])
    return vistos


def test_every_runtime_dependency_is_imported_or_run_by_command():
    """Una declarada que nadie importe y que no se corra por comando."""
    importados = _importados()
    sobran = sorted(
        dep
        for dep in _declaradas()
        if dep not in POR_COMANDO
        and MODULO.get(dep, dep.replace("-", "_")) not in importados
    )
    assert not sobran, (
        f"{len(sobran)} dependencias declaradas que nadie importa: {sobran}. "
        "Si se corre por línea de comandos, va en POR_COMANDO con su comando escrito"
    )


def test_the_command_line_list_is_not_a_hole_to_hide_things_in():
    """Y la lista de excepciones tiene que seguir siendo chica y nombrada.

    Sin esto, `POR_COMANDO` es el lugar donde cualquier dependencia sin
    usar se esconde: alcanza con agregarla ahí. Dos, y las dos con su
    comando escrito en el docstring de la constante.
    """
    assert {"uvicorn", "ocrmypdf"} == POR_COMANDO


def test_nothing_imported_is_missing_from_the_declaration():
    """La otra dirección: un import de un paquete de terceros que el
    `pyproject` no declara **funciona en esta máquina y no en una
    limpia**, que es el modo de falla que un corrector encuentra."""
    datos = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
    dev = {
        dep.split(">")[0].split("=")[0].strip()
        for grupo in datos.get("dependency-groups", {}).values()
        for dep in grupo
    }
    conocidos = {
        MODULO.get(d, d.replace("-", "_")) for d in _declaradas() | dev
    } | {"fitz", "pydantic_core"}
    propios = {p.name for p in Path("src").iterdir() if p.is_dir()} | {
        "answer", "evaluation", "kg", "rag", "tools", "policies", "agents",
        "graphs", "interfaces", "security", "audit", "mcp",
    }
    import sys

    faltan = sorted(
        mod
        for mod in _importados()
        if mod not in conocidos
        and mod not in propios
        and mod not in sys.stdlib_module_names
        and not mod.startswith("_")
    )
    assert not faltan, f"se importan y no están declaradas: {faltan}"
