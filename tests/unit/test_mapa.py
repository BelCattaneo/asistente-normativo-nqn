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

import re
from pathlib import Path

MAPA = Path("docs/architecture/mapa.html")

#: `<code>src/x/</code>…<br>N archivos · M líneas`, con los paquetes que
#: el bloque suma. Un bloque puede nombrar varios y declarar el total.
BLOQUE = re.compile(
    r"((?:<code>src/[a-z/._]+</code>(?:\s*·\s*)?)+)<br>(\d+) archivos? · ([\d.]+) líneas"
)
#: `<code>src/answer.py</code><br>N líneas` — un archivo suelto.
SUELTO = re.compile(r"<code>(src/[a-z_]+\.py)</code><br>([\d.]+) líneas")


def _lineas(paths: list[Path]) -> int:
    return sum(len(p.read_text(encoding="utf-8").splitlines()) for p in paths)


def test_every_block_declares_the_files_and_lines_it_has():
    page = MAPA.read_text(encoding="utf-8")
    bloques = BLOQUE.findall(page)
    assert len(bloques) >= 5, f"se leyeron {len(bloques)} bloques: el patrón dejó de matchear"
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
