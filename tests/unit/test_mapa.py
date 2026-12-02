"""Que los tamaños que el mapa declara sean los que el repo tiene.

`docs/architecture/mapa.html` es lo primero que alguien abre —el README lo
dice— y declara cuántos archivos y cuántas líneas tiene cada bloque. Esos
números **se podrieron en silencio**: al auditarlos, cinco de seis estaban
viejos, hasta por 710 líneas, y uno nombraba un archivo (`hybrid.py`) donde
ya había un paquete de dos.

No es prolijidad: es el documento que sostiene la frase «por acá conviene
empezar si hace rato que no se mira el proyecto». Un mapa con la escala
equivocada manda a buscar al lugar que no es.

Y la tolerancia es **cero a propósito**: el número se saca de la misma
cuenta que el test hace, así que mantenerlo cuesta copiar lo que el error
dice.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

MAPA = Path("docs/architecture/mapa.html")
#: El recorrido declara los mismos tamaños por bloque, así que entra en la
#: misma guarda: dos páginas que dicen cuántas líneas tiene un paquete son
#: dos lugares donde el número se puede podrir.
RECORRIDO = Path("docs/architecture/recorrido.html")

#: `<code>src/x/</code>…<br>N archivos · M líneas`, con los paquetes que
#: el bloque suma. Un bloque puede nombrar varios y declarar el total.
BLOQUE = re.compile(
    r"((?:<code>src/[a-z/._]+</code>(?:\s*·\s*)?)+)<br>(\d+) archivos? · ([\d.]+) líneas"
)
#: `<code>src/answer.py</code><br>N líneas` — un archivo suelto.
SUELTO = re.compile(r"<code>(src/[a-z_]+\.py)</code><br>([\d.]+) líneas")

#: `<tr><td><code>src/x/y.py</code></td><td>N</td>` — una fila de las
#: tablas por archivo, cuya segunda columna se titula «líneas».
#:
#: `[!]` **Esta forma no estaba cubierta y 16 de sus 17 filas habían
#: derivado**, algunas al doble: `api.py` declaraba 352 líneas y tenía
#: 672, `hybrid.py` 558 contra 948, `metrics.py` 68 contra 319. `SUELTO`
#: no las veía porque busca la forma `<br>` y porque su `[a-z_]+` no
#: admite la barra de un subpaquete. Es la misma lección que el total de
#: pasajes: la guarda cubría una forma de escribir el número y el número
#: se escribía de dos.
FILA = re.compile(r"<tr><td><code>(src/[\w/.]+\.py)</code></td><td>([\d.]+)</td>")


def _lineas(paths: list[Path]) -> int:
    return sum(len(p.read_text(encoding="utf-8").splitlines()) for p in paths)


def test_every_block_declares_the_files_and_lines_it_has():
    page = MAPA.read_text(encoding="utf-8") + RECORRIDO.read_text(encoding="utf-8")
    bloques = BLOQUE.findall(page)
    assert len(bloques) >= 10, f"se leyeron {len(bloques)} bloques: el patrón dejó de matchear"
    for crudo, dichos, dichas in bloques:
        paths = [
            path
            for nombre in re.findall(r"<code>(src/[a-z/._]+)</code>", crudo)
            for path in sorted(Path(nombre).glob("*.py"))
        ]
        assert paths, f"{crudo}: ningún .py — ¿el paquete se movió?"
        archivos, lineas = len(paths), _lineas(paths)
        assert archivos == int(dichos), (
            f"{crudo} declara {dichos} archivos y tiene {archivos}"
        )
        assert lineas == int(dichas.replace(".", "")), (
            f"{crudo} declara {dichas} líneas y tiene {lineas:,}".replace(",", ".")
        )


def test_every_single_file_declares_its_own_size():
    page = MAPA.read_text(encoding="utf-8")
    sueltos = SUELTO.findall(page)
    assert sueltos, "ningún archivo suelto: el patrón dejó de matchear"
    for nombre, dichas in sueltos:
        tiene = _lineas([Path(nombre)])
        assert tiene == int(dichas.replace(".", "")), (
            f"{nombre} declara {dichas} líneas y tiene {tiene}"
        )


def test_every_row_of_the_per_file_tables_declares_its_own_size():
    """Lo mismo que arriba para la otra forma de escribir el mismo número.

    Las dos tablas por archivo de `mapa.html` ponen las líneas en una
    celda y no después de un `<br>`, así que `SUELTO` no las alcanzaba.
    Van por página entera y no por tabla: lo que importa es que ninguna
    celda titulada «líneas» mienta, no en qué tabla está.
    """
    filas = FILA.findall(MAPA.read_text(encoding="utf-8") + RECORRIDO.read_text(encoding="utf-8"))
    # `[!]` **El piso era 15 y bajó a 14 al borrar `graphs/langgraph_app.py`.**
    # Se baja con su razón y no en silencio: un piso que se afloja cada vez
    # que falla deja de ser una guarda contra el patrón roto, que es lo único
    # que esta línea cuida.
    assert len(filas) >= 14, f"se leyeron {len(filas)} filas: el patrón dejó de matchear"
    for nombre, dichas in filas:
        tiene = _lineas([Path(nombre)])
        assert tiene == int(dichas.replace(".", "")), (
            f"{nombre} declara {dichas} líneas y tiene {tiene}"
        )


#: `42 archivos de código, 14.029 líneas, 1.019 tests` — la línea de
#: arriba de todo, que es la que alguien cita cuando describe el repo.
TITULO = re.compile(
    r"<b>([\d.]+) archivos de código, ([\d.]+) líneas, ([\d.]+) tests\.</b>"
)


def test_the_headline_counts_the_repo_it_describes():
    """Los tres números de la primera línea del mapa.

    Estaban en **37 archivos, 10.765 líneas y 747 tests** contra 42,
    14.029 y 1.019: la línea que alguien copia para describir el proyecto
    describía el de dos semanas atrás. El de tests se saca de la
    colección de pytest, así que no hay dónde desincronizarlo.
    """
    import subprocess
    import sys

    dicho = TITULO.search(MAPA.read_text(encoding="utf-8"))
    assert dicho, "la línea del titular dejó de matchear"
    archivos = sorted(Path("src").rglob("*.py"))
    assert len(archivos) == int(dicho.group(1).replace(".", "")), (
        f"declara {dicho.group(1)} archivos y hay {len(archivos)}"
    )
    assert _lineas(archivos) == int(dicho.group(2).replace(".", "")), (
        f"declara {dicho.group(2)} líneas y hay {_lineas(archivos)}"
    )
    # `[!]` **Era `["uv", "run", ...]` con un `PATH` escrito a mano que
    # terminaba en `/opt/homebrew/bin`.** Eso es macOS: en el CI, Linux,
    # `uv` no está ahí y el subproceso levanta `FileNotFoundError` antes
    # de llegar al `skip` de abajo, así que el test no se salteaba —
    # **explotaba**. Lo cazó la primera corrida del workflow, que es
    # exactamente para lo que el workflow existe.
    #
    # `sys.executable -m pytest` corre con **este** intérprete, que es el
    # que ya tiene todo instalado, y no pide un gestor de paquetes para
    # colectar tests. El entorno se hereda en vez de construirse.
    salida = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--collect-only"],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": "src"},
    ).stdout
    hallado = re.search(r"(\d+) tests collected", salida)
    if not hallado:
        import pytest as _pytest

        _pytest.skip("no se pudo colectar: pytest anidado no corrió")
    # **Un piso y no una igualdad**, y la asimetría es a propósito: con
    # igualdad, *agregar* un test pone rojo este archivo, y una guarda que
    # se rompe con cada cambio legítimo enseña a ignorarla —es la razón
    # por la que `check-handwritten` informa y no corta—. Lo que el lector
    # necesita saber es que la suite es **al menos** así de grande; que
    # crezca no desmiente nada, que se encoja sí.
    colectados, declarados = int(hallado.group(1)), int(dicho.group(3).replace(".", ""))
    assert colectados >= declarados, (
        f"declara {dicho.group(3)} tests y se colectan {colectados}: "
        "la suite se encogió o el titular quedó alto"
    )
    # `[!]` **Y un piso solo tampoco alcanza, medido con el error que lo
    # mostró.** Un `sed` mío escribió «1.45 tests» donde iban 1.045, y
    # esta guarda pasó: `145` es un piso que 1.056 cumple de sobra. Así
    # que el número declarado puede quedar **atrás** del crecimiento pero
    # no puede estar mutilado — el 10% tolera agregar unos cien tests
    # antes de pedir que se actualice, y rechaza un orden de magnitud.
    assert declarados >= colectados * 0.9, (
        f"declara {dicho.group(3)} y se colectan {colectados}: "
        "no es un titular atrasado, es un número roto"
    )
