"""La consulta, dicha en el vocabulario del documento que se busca.

**El lado de la consulta de la lámina 28**, «RAG - Estrategias de
Recuperación» de `Clase1_PLN3.pdf`, que nombra cuatro: HyDE, query
rewriting, query decomposition y multi-query diversificado. El sistema
tenía siete etapas para **ordenar** candidatos y ninguna para arreglar la
consulta, y ahí es donde se perdía: medido, de los 37 casos que no
terminan bien **los 37 tienen su objetivo en el corpus buscable** y el
recuperador no lo trae (§M49).

La causa está medida dos veces y es la misma: el directivo y el decreto
no usan las mismas palabras. §M25 midió el acierto yendo del **33%**
cuando la pregunta no comparte una palabra con la hoja al **89%** cuando
copia más de la mitad, y §M12 §C midió los tokens de la pregunta con
**16% de precisión léxica** contra el pasaje objetivo.

El mecanismo no es entender mejor la pregunta: es **traducir el
registro**. El modelo escribe cómo nombraría la norma a esa situación y
se busca con eso pegado a la pregunta. Puede equivocarse en los hechos y
servir igual, porque lo único que aporta es vocabulario — no se le pide
que sepa la respuesta, se le pide que sepa cómo se llama.

`[m]` **Y acá vive el prompt que §M12 midió, no una copia.**
`scripts/measurements/M12_hyde.py` lo importa de este módulo. Tenerlo dos
veces es el defecto que este proyecto ya pagó con `derived()`: la
medición y el producto se separan en silencio y entonces el número no
describe lo que corre.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from common import remembered, telemetry

#: `gemma2:9b` y no menos, y **no es un modelo más grande elegido a dedo**.
#: §M12 midió que la capacidad aparece entre 4B y 9B, y que por debajo la
#: etapa es **activamente dañina**: `qwen2.5:3b` contesta «Vacaciones» a
#: una pregunta de matrimonio y `gemma3:4b` contesta «maternidad» por
#: «matrimonio», que es peor que ruido porque es un término real del
#: corpus y matchea fuerte los pasajes equivocados.
#:
#: Es el mismo modelo que el Verificador ya carga, así que la etapa no
#: agrega una dependencia: agrega una llamada.
GENERATOR = "gemma2:9b"

#: **El prompt terso, que es el que ganó.** §M12 midió los dos: pedir un
#: párrafo en estilo de decreto **diluye** —48 tokens al 23% de precisión
#: léxica— porque las provisiones de este decreto son renglones
#: (`g) Matrimonio: - Del agente: diez (10) días laborables.` es el pasaje
#: entero) y un párrafo llega lleno de mobiliario jurídico que matchea
#: mejor otros pasajes.
#:
#: Escrito **una vez, en genérico y congelado** antes de generar un solo
#: caso: no nombra ninguna licencia, ningún artículo y ningún número.
TERSE = "\n".join([
    "Un directivo escolar de Neuquen pregunta:",
    "",
    '"{question}"',
    "",
    "Respondé SOLO con el nombre formal que la normativa laboral le daria a",
    "esa situacion, y la unidad en que se mide el beneficio. Maximo diez",
    "palabras. Sin explicaciones, sin verbos, sin oraciones completas.",
])

#: Las generaciones versionadas, con la clave hecha del modelo **y** del
#: prompt: cambiar cualquiera de los dos es otra medición, y reusar en
#: silencio las viejas la esconderia.
CACHE = Path("data/interim/hyde")


def multiquery_on() -> bool:
    """Si la consulta se busca **en varias formas a la vez**, del entorno.

    `IMAGINED=1` concatena el término reescrito a la pregunta y busca con
    **una** consulta; `MULTIQUERY=1` busca con **tres** —la pregunta, la
    pregunta más el término, y el término solo— y funde los rankings.
    No son la misma cosa y la diferencia es la que §M50 dejó medida: la
    concatenación hace elegir un registro, la fusión no.

    `[m]` **Prendido por omisión, y lo decidió la regla de §M52 sobre la
    corrida de las 60**, con la predicción escrita antes:

        antes   60 casos · emite 28 · C1 7 · O1 31 · O2 3 · precisión 75%
        ahora   60 casos · emite 27 · C1 4 · O1 36 · O2 4 · precisión 85%

        acepta: C1 no empeora (7 → 4) y O1 va 31 → 36 (+5)

    Predije O1 entre +2 y +5 y que **C1 podía subir hasta 2** —más
    candidatos compiten con la hoja correcta, que es como HyDE pasó de 5
    a 7 licencias equivocadas—. Dio el techo del rango en O1 y C1 **bajó**
    de 7 a 4: fundir varias formas no sólo encuentra más, además afirma
    menos de lo equivocado, porque la hoja correcta entra en la ventana en
    casos donde antes competía sola contra ruido.

    `MULTIQUERY=0` lo apaga, al revés que `IMAGINED`, y es el único lugar
    que lo prende. Cuesta **una generación por consulta** —cacheada por
    modelo y prompt— y tres rankings por brazo en vez de uno.
    """
    return os.environ.get("MULTIQUERY") != "0"


def imagining_on() -> bool:
    """Si la consulta se reescribe antes de buscar, leído del entorno.

    `[!]` **Apagado por omisión, al revés que `verifier_on`, y lo decide
    la medición.** Sobre las preguntas en registro de directivo —51
    cuando esto se midió, 60 desde §M53— la etapa queda **neutra en
    aciertos, 21 de 51 con y sin, y agrega dos licencias equivocadas**
    (5 a 7). Sobre el set derivado de 100 parecía
    bajar la precisión de 83% a 72%, que era el instrumento equivocado
    premiando el match literal; medida con el instrumento que mide la
    tarea, no paga.
    
    Queda **implementada y medida, no descartada**, igual que la
    configuración alternativa del reordenador: `IMAGINED=1` la prende, y
    es lo que hay que correr para reproducir §M50.

    Y una función y no dos lecturas de `os.environ`, por lo mismo que en
    `verifier_on` — dos interruptores de la misma cosa se desincronizan.
    """
    return os.environ.get("IMAGINED") == "1"





def imagined(question: str, cache: Path = CACHE, model: str = GENERATOR) -> str:
    """El término formal que la norma usaría, o `""` si no se pudo.

    Cacheado para que una medición reproduzca sin el modelo cargado y una
    re-corrida no cueste nada. **Por el digest de la consulta y no por la
    consulta** — ver `asked_as`.

    Devuelve `""` y no levanta cuando ollama no está, por la misma razón
    que `judges` devuelve `None`: una etapa de recuperación caída no puede
    tirar la consulta. Sin término, se busca con la pregunta sola, que es
    exactamente lo que el sistema hacía antes.

    `[!]` **Y el archivo lo nombra quien contesta, no quien se pidió.** El
    nombre salía del modelo local y nada más, así que una corrida contra
    Groq escribía sus reescrituras en el archivo de `gemma2:9b` —y este
    directorio **va versionado a propósito** (`.gitignore:18`), de modo
    que la mezcla quedaba commiteada—. Lo que eso produce es peor que una
    etiqueta mal puesta: la corrida local siguiente **acierta** esas
    entradas y no llama al modelo, así que mide un término que escribió
    otro proveedor sin que nada lo diga.

    En local `served` devuelve el nombre pelado, así que el archivo es el
    mismo de siempre y las seis cachés que ya están siguen aciertando.
    """
    # Una sola lectura del proveedor por llamada: el archivo, la anotación
    # de la cacheada y la de la llamada son el mismo quién, y tres lecturas
    # eran tres oportunidades de que dijeran cosas distintas.
    quien = telemetry.served(model)
    path = remembered.path_for(cache, quien, TERSE)
    held = remembered.held(path)
    # La clave es el digest y `question` sigue siendo la pregunta: el
    # prompt de abajo la necesita entera, y pisarla mandaría el hash al
    # modelo. El primer intento de esto hacía exactamente eso.
    key = remembered.key_for(question)
    if key in held:
        # Se anota igual, con cero: una corrida de medición acierta la
        # caché en todas, así que sin esta línea el informe diría «0,4 s
        # por consulta» sobre un denominador que no incluye las que no
        # costaron nada. `telemetry.cached` existe para que el número
        # lleve su propia salvedad.
        telemetry.cached(quien)
        return held[key]

    body, cabeceras = telemetry.asked(
        model, TERSE.format(question=question), temperature=0.2, predict=200, seed=7
    )
    started = telemetry.timed()
    try:
        request = urllib.request.Request(telemetry.endpoint(), body, cabeceras)
        with urllib.request.urlopen(request, timeout=120) as answer:
            payload = json.loads(answer.read())
            written = telemetry.answered(payload).strip()
    except (urllib.error.URLError, TimeoutError, KeyError, OSError) as broke:
        telemetry.record(
            telemetry.Call(quien, 0, 0, telemetry.timed() - started, 0.0,
                           broke=type(broke).__name__)
        )
        return ""
    prompt_tokens, output_tokens, generating = telemetry.usage(payload)
    telemetry.record(
        telemetry.Call(quien, prompt_tokens, output_tokens,
                       telemetry.timed() - started, generating)
    )

    remembered.remember(path, held, key, written)
    return written
