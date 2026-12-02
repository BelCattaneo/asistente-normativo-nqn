"""Lo que la suite entera necesita antes de importar nada del sistema.

`[!]` **Existe por una sola razón: que correr los tests no escriba en el
repositorio.** `interfaces.api` anota el recorrido de cada consulta, y
sin esto los tests que pegan en `/ask` dejaban unas cuatrocientas líneas
en `logs/recorrido.log` del directorio de trabajo. Está gitignoreado y
rota, así que no se rompe nada: pero un archivo del repo que crece
solo cada vez que alguien corre `pytest` es un efecto de los tests sobre
el proyecto, y los tests no tienen por qué tenerlo.

`setdefault` y no asignación: quien quiera ver el registro de una
corrida pone `LOG_FILE` y lo ve donde pidió.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

os.environ.setdefault(
    "LOG_FILE", str(Path(tempfile.gettempdir()) / "asistente-tests" / "recorrido.log")
)
