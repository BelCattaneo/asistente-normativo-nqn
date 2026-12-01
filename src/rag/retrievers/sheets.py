"""Buscar la hoja por su **título**, cuando buscar por pasajes no alcanza.

`[!]` **La licencia más preguntada del dominio no se podía contestar, y
la causa no era el ranking.** «Una maestra tuvo un bebé» no llegaba nunca
a la hoja docente de maternidad: esa hoja descansa en `Ley 1492 Dto.
2907/83`, que el corpus no tiene parseada, así que no tiene arista
`grounded_in` y la clausura **no puede alcanzarla**. Y el artículo del
Régimen que sí la concede —`Art. 4° inciso d)`— es un puntero de seis
palabras, «Maternidad: conforme a las leyes vigentes», que la
recuperación de pasajes no sube por encima de otros veintinueve.

Medido sobre los 86 títulos, con el brazo denso solo:

    «una maestra tuvo un bebe»   1. LICENCIA POR MATERNIDAD [Docente]
    «se le murió el marido»      1. JUSTIFICACIÓN POR FALLECIMIENTO [Docente]
    «un portero se casa»         1. MATRIMONIO DE HIJOS · 2. MATRIMONIO DEL AGENTE

La hoja docente sale **primera**, por encima de la general. Es la pregunta
que un título contesta —*«¿es ésta la licencia correcta?»*— y que
`hybrid.RETRIEVABLE` ya tenía escrita como «otra pregunta y otra escala»,
con la ruta separada declarada y **sin construir**.

**Sin cross-encoder, y eso está medido**: bajo el reordenador «una portera
se casa» puntúa el pasaje correcto en −0,823, un distractor en −6,284 y el
**título en −8,883**. Un título no contiene ninguna respuesta; el
cross-encoder tiene razón y por eso los títulos no compiten en aquel
ranking. Acá la pregunta es otra.

`[!]` **Y no alcanza con un piso de afinidad, que es lo primero que
probé.** Sobre estos 86 títulos, las preguntas del dominio dan 0,799 a
0,849 y las que están fuera de alcance 0,800 a 0,831: **solapan del
todo**. Es el mismo resultado que la afinidad de pasajes. Así que lo que
protege de contestarle a «¿cuánto cobra un maestro?» con una licencia
cualquiera no es un umbral sino el Verificador: `chosen` puede contestar
**NINGUNO**, y eso es una negativa y no un puntaje.

`[!]` **Lo que esta ruta contesta es una fila, y eso no es lo mismo que
una licencia.** El camino por pasajes entra por una provisión, así que
`fill` recibe la clausura entera y `_settle` y `_serving` hacen lo suyo:
funden las filas que el Manual parte, dejan en blanco la columna donde
discrepan y filtran por situación de revista. Entrar por una **hoja** es
otra cosa — `ficha.fill` lo dice: *«asked about one sheet, the answer is
that sheet»*— y esa justificación se escribió para un llamador que
preguntó por una hoja. Acá nadie preguntó por una: se eligió una fila.

Medido sobre el grafo: **diez de los 86 títulos aparecen en más de una
fila**, y ocho pares (título, escalafón) siguen colisionando después de
separar por escalafón —`LICENCIA PARA TRATAMIENTO DE AFECCIONES COMUNES`
son **seis filas docentes** que difieren en la antigüedad, «Sin
requisito» contra «Cuatro (4) meses»—. Así que en esas licencias la ruta
contesta desde una de las filas y no desde la licencia, y la columna de
antigüedad sale de la fila que haya quedado primera.

Queda **nombrado y sin resolver**, que es distinto de no saberlo: las
tres salidas —entrar por la provisión que funda la hoja elegida, declarar
que la ruta contesta por fila, o pedir la situación de revista cuando las
filas difieren— son decisiones de autor, y §M70 midió lo que hay. Lo que
no puede quedar es la propiedad sin escribir.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from rag.retrievers.hybrid import Hybrid

#: Los 86 títulos, tal como `cli.as_findable` los deja. El archivo existía
#: desde que se escribió esa función y **no lo leía nadie** — su propio
#: docstring lo verificaba.
SHEETS = Path("data/processed/hojas.json")

#: Cuántos títulos se le ofrecen al Verificador para elegir. Tres y no uno
#: porque el primero no siempre es el bueno —«un portero se casa» da
#: `MATRIMONIO DE HIJOS` primero y `MATRIMONIO DEL AGENTE` segundo— y no
#: más, porque §M39 midió `chooses` con dos candidatos y ofrecerle diez es
#: otra pregunta que no está medida.
OFFERED = 3


def by_title_on() -> bool:
    """Si la ruta por título está prendida. **Apagada por omisión.**

    Un interruptor y no una constante, como `MULTIQUERY` y `LEXICAL`: lo
    que decide es una corrida, y hasta que la regla de §M52 la acepte
    esto no cambia lo que el producto contesta.
    """
    return os.environ.get("TITLES") == "1"


def by_title(path: Path = SHEETS) -> Hybrid | None:
    """El índice de títulos, o `None` si el archivo no está.

    **Perezoso y cacheado, en vez de inyectado desde el borde.** El
    recuperador de pasajes se inyecta porque es pesado y se usa siempre;
    éste es un respaldo apagado por omisión que sólo se construye si la
    primera consulta lo necesita — enhebrarlo por `normative`, `run`,
    `Service` y el arnés serían seis firmas tocadas para algo que todavía
    no se decidió prender. Son 86 títulos: construirlo cuesta menos que
    una consulta.

    `None` y no una excepción: es una ruta de respaldo, y un respaldo que
    impide arrancar es peor que no tenerlo. Quien lo llama ya sabe seguir
    sin él, que es exactamente lo que el sistema hace hoy.

    `[!]` **El `lru_cache` estaba acá y cacheaba también el `None`.**
    Verificado: con el archivo ausente devolvía `None` y **seguía
    devolviéndolo después de que el archivo aparecía**, porque el caché
    guarda el resultado y no la pregunta. Una API levantada antes de
    `make parse-corpus` dejaba la ruta muerta para toda la vida del
    proceso — el mismo modo de falla que un servidor viejo sirviendo
    código de hace cuatro días, en chico. Ahora el disco se mira en cada
    llamada —un `exists()` no cuesta nada— y lo cacheado es sólo la
    construcción, que es lo caro.
    """
    if not path.exists():
        return None
    return _built(path)


@lru_cache(maxsize=1)
def _built(path: Path) -> Hybrid:
    """El índice ya construido, una vez por archivo.

    Los tests que necesiten otro archivo pasan `path`; el `lru_cache`
    distingue por argumento.
    """
    return Hybrid(records=json.loads(path.read_text(encoding="utf-8")), cache=None)


def closest(index: Hybrid, question: str, allowed: set[int] | None = None) -> list[str]:
    """Los nodos de hoja cuyos títulos más se parecen a la consulta.

    Sólo el brazo denso: BM25 sobre un título de ocho palabras premia la
    repetición de «licencia», que todos los títulos traen. Lo que separa
    `MATERNIDAD` de `MATRIMONIO` es el significado.
    """
    return [
        index.records[i]["node"]
        for i in index.densely(question, top=OFFERED, allowed=allowed)
        if index.records[i].get("node")
    ]
