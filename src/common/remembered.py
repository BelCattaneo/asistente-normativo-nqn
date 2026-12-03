"""La caché de lo que el modelo contestó, compartida por quien la use.

**Existe para no escribirla dos veces**, que es la lección de `derived()`
implementado por duplicado: `imagined` la tenía entera y privada, y
`agents.verifier` necesitaba la misma —clave por digest, lectura
tolerante, escritura atómica, un archivo por proveedor y prompt— para la
llamada que lee las facetas de la consulta. Copiarla habría sido dos
lugares con la misma regla separándose en silencio el día que una se
corrige.

Cada decisión de acá ya costó algo y está escrita en la función que la
toma. En resumen: la clave es el **digest** y no la consulta, porque
`data/interim/` va versionado a propósito; la lectura **tolera un
archivo roto**, porque un JSON truncado se volvía un 500 permanente; la
escritura es **atómica**, porque dos pedidos concurrentes la dejaban a
medias; y el archivo lo nombra **quién contesta y con qué prompt**,
porque mezclarlos hace que una corrida mida lo que escribió otro.

Lo que **no** hace es decidir cuándo llamar ni qué guardar: eso es de
quien la usa, y por eso acá no hay ni modelo ni telemetría.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def key_for(question: str) -> str:
    """La clave con que una consulta entra a la caché: su digest, no ella.

    `[!]` **La caché guardaba la pregunta del directivo como clave de un
    JSON versionado en git.** `.gitignore` exceptúa `data/interim/hyde/`
    a propósito —para que una medición reproduzca sin el modelo— así que
    los archivos **viajan en el repositorio**. Es el riesgo ① de §M36 —el
    `Art. 4°` son licencias de salud, así que el texto de un caso real es
    un dato de salud de una persona identificable— en un sumidero que
    §M36 no lista y que, a diferencia del registro de derivaciones, **sí
    entra al control de versiones**.

    Con el digest la caché hace exactamente lo mismo —la misma consulta
    da la misma clave, así que una re-corrida sigue sin costar— y lo que
    queda escrito es lo **generado**. Sigue sin ser anonimato: con una
    lista de consultas candidatas se confirma una sospecha, igual que en
    `derivation.reference`. Lo que sí garantiza es que el contenido del
    caso no quede escrito.

    Pliega espacios y mayúsculas para que la misma consulta escrita
    distinto acierte la misma entrada.
    """
    plain = " ".join(question.split()).lower()
    return hashlib.sha256(plain.encode("utf-8")).hexdigest()[:16]


def path_for(directory: Path, quien: str, prompt: str) -> Path:
    """El archivo de esta caché, nombrado por quién contesta y con qué.

    `[!]` **Por el prompt, porque cambiarlo es otra medición** y reusar
    en silencio las generaciones viejas la escondería.

    `[!]` **Y por quién contesta, porque mezclarlos ya costó una.** El
    nombre salía del modelo local y nada más, así que una corrida contra
    el proveedor remoto escribía en el archivo de `gemma2:9b` —y este
    directorio va versionado a propósito, de modo que la mezcla quedaba
    commiteada—. Lo que eso produce es peor que una etiqueta mal puesta:
    la corrida local siguiente **acierta** esas entradas y no llama al
    modelo, así que mide un término que escribió otro proveedor sin que
    nada lo diga.

    El nombre lleva los dos: el de quien contesta servible como nombre de
    archivo —`gemma2:9b` trae `:` y `groq:openai/gpt-oss-20b` una barra—
    para que se lea al abrir el directorio, y el digest del par entero,
    que es la identidad. Así dos proveedores que colapsaran al mismo
    nombre siguen teniendo dos archivos.
    """
    legible = quien.replace(":", "_").replace("/", "_")
    stamp = hashlib.sha256((quien + prompt).encode()).hexdigest()[:12]
    return directory / f"{legible}.{stamp}.json"


def held(path: Path) -> dict[str, Any]:
    """Lo que la caché tiene, o nada si el archivo no se puede leer.

    `[!]` **Leer esto sin guarda convertía una consulta en un 500
    permanente.** Un JSON truncado —lo que deja una corrida interrumpida,
    o dos pedidos pisándose, porque los endpoints son `def` y Starlette
    los corre en un threadpool— hacía levantar `JSONDecodeError` acá, y
    subía hasta el handler global. Cada consulta siguiente devolvía 500
    hasta que alguien borrara el archivo a mano, que es justo lo
    contrario del contrato que estas etapas declaran: una etapa caída no
    puede tirar la consulta.

    Una caché ilegible es una caché vacía: se pierde la velocidad, no la
    respuesta. Y se reescribe entera en el próximo acierto, así que el
    archivo roto se repara solo.
    """
    if not path.exists():
        return {}
    try:
        read = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        return {}
    return read if isinstance(read, dict) else {}


def remember(path: Path, known: dict[str, Any], key: str, value: Any) -> None:
    """Guarda una entrada más, sin dejar el archivo a medias.

    Escritura atómica: dos pedidos concurrentes —los endpoints son `def`,
    así que Starlette los corre en un threadpool— hacían
    read-modify-write sobre el mismo archivo y podían dejarlo partido. Un
    `replace` sobre el mismo sistema de archivos no deja un archivo
    parcial: o está el viejo entero o el nuevo entero.
    """
    known[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    medio = path.with_suffix(f".{os.getpid()}.tmp")
    medio.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
    medio.replace(path)
