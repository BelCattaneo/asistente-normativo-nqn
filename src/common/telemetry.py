"""Lo que cada generación costó, para poder reportarlo.

El informe pide latencia y tokens, y hasta acá el sistema los **tenía y
los tiraba**: ollama devuelve `prompt_eval_count`, `eval_count` y
`total_duration` en cada respuesta y los dos llamadores leían sólo
`["response"]`. Medir esto no necesitaba instrumentar nada, necesitaba
dejar de descartar.

**Dos llamadores y no uno**, que es la razón por la que esto vive acá y
no en uno de ellos: el Verificador (`agents/verifier.py`) y la
reescritura de la consulta (`rag/retrievers/imagined.py`). Contar sólo el
primero daría un número que subestima, y `evaluation/` no puede ser el
lugar porque entonces el código de producción dependería del de medición.

`[!]` **Y lo que una corrida mide no es lo que un directivo espera.** La
reescritura está cacheada en disco (`imagined.py:140-144`), así que en
una re-corrida acierta y **no llama al modelo**: su costo sale 0. El
número que corresponde reportar son los dos, separados — con caché
caliente y sin ella — y por eso `Call` registra `cached` en vez de
dejarlo afuera del promedio.

**Estado mutable de módulo, a propósito.** La alternativa es pasar un
libro de cuentas por la firma de `_asked`, `judges`, `chooses`, `search`
e `imagined` hasta el borde, que son cinco funciones tocadas para
contabilidad y ninguna de ellas decide nada con el dato. Lo que esto
cuesta es que hay que acordarse de `reset()` entre casos, y eso lo paga
una guarda: `spent()` dice cuántas llamadas suma, así que un arnés que se
olvidó de resetear reporta un número que crece y se ve.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

#: Los nanosegundos que ollama reporta, por segundo.
NANOS = 1_000_000_000


#: El modelo que pide el proveedor remoto. **El catálogo del servicio
#: cambia más rápido que este archivo**: la primera versión de esto fijó
#: `gemma2-9b-it`, que era el nombre que Groq le daba al modelo local, y
#: Groq lo anunció el 2025-08-08 y lo apagó el 2025-10-08. Su reemplazo
#: recomendado, `llama-3.1-8b-instant`, también está apagado.
#:
#: `[!]` **Un id muerto no se ve roto desde el producto.** Cada llamada
#: vuelve 400, `_asked` la atrapa como `HTTPError` y la corrida entera
#: sale «no hubo juicio»: el arnés lo reporta
#: (`evaluation/scoring.py:401-405`), la API no, y quien pregunta ve
#: derivaciones sin motivo. Por eso el valor de acá es un arranque y el
#: contrato es la variable. Lo vigente está publicado en
#: https://console.groq.com/docs/deprecations.
#:
#: Y el id tiene que ser de un modelo que **conteste de una**: el parseo
#: espera el veredicto en 60 tokens (`agents/verifier.py:251`), y uno que
#: razone antes de contestar los gasta razonando.
#:
#: **Correr contra Groq es correr otro sistema**, no el mismo por otro
#: camino: es otra familia y otro tamaño, así que el Verificador que §M48
#: midió no es el que juzga. El proveedor existe para que la entrega se
#: pueda correr sin GPU, no para repetir mediciones.
GROQ_MODEL = "openai/gpt-oss-20b"

#: Dónde atiende el servicio remoto. Se lee del entorno igual que la
#: local, para que apuntar a un intermediario compatible no pida tocar
#: código.
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

#: Dónde atiende el modelo local. `[!]` **Mueve el host y no el
#: proveedor**: el cuerpo que esta variable supone es el de ollama
#: —`prompt_eval_count`, `eval_count`, `response`—, así que sirve para
#: apuntar a **otro ollama**, por ejemplo uno en una máquina con GPU.
#: Quién atiende lo decide `provider()`.
OLLAMA_URL = "http://localhost:11434/api/generate"


def provider() -> str:
    """Cuál habla, decidido por la presencia de la clave.

    Es el patrón `auto` del material de la materia: si hay clave se usa el
    proveedor remoto y si no el local. **Por presencia y no por una
    variable de modo** porque un modo mal escrito elegiría local en
    silencio, y quien puso la clave esperaba lo otro.
    """
    return "groq" if os.environ.get("GROQ_API_KEY") else "ollama"


def endpoint() -> str:
    """La URL del modelo, del entorno, con el local por omisión.

    **Una función y no una constante**, para que leer el entorno sea en
    cada llamada: así un test la mueve con `monkeypatch.setenv` sin
    parchear atributos de módulo, que es como se hacía antes y ataba el
    test a la forma del código en vez de a la variable que el despliegue
    usa.

    El valor por omisión es el de siempre, así que una corrida sin ninguna
    variable se comporta igual que antes de que esto existiera.
    """
    if provider() == "groq":
        return os.environ.get("GROQ_URL", GROQ_URL)
    return os.environ.get("OLLAMA_URL", OLLAMA_URL)


#: El aire que el tope de salida remoto necesita, y **la única cifra en la
#: que los dos proveedores no reciben lo mismo**.
#:
#: `[!]` **Los modelos que el servicio sirve hoy razonan antes de
#: contestar.** `openai/gpt-oss-20b` admite `reasoning_effort` en `low`,
#: `medium` o `high` y **no** en `none`, así que siempre gasta algo
#: pensando; el tope cuenta eso junto con la respuesta. Con los 60 tokens
#: que el Verificador pide en local el veredicto puede no llegar nunca, y
#: lo que `judges` reporta entonces es «formato inesperado»: visible, pero
#: el juicio igual se perdió.
#:
#: Un piso y no un número fijo, así un llamador que pida más —la
#: reescritura pide 200— sigue mandando el suyo. Y no cuesta nada cuando
#: el modelo no razona: el tope es un techo, no un objetivo, y un modelo
#: que contesta en diez tokens para en diez.
#:
#: `reasoning_effort` **no** va en el cuerpo a propósito: sus valores son
#: por modelo —qwen3 admite `none` y no `low`— así que fijarlo acá
#: rompería el pedido del día que alguien ponga otro `GROQ_MODEL`.
ROOM = 512


def served(model: str) -> str:
    """El nombre del que **va a contestar**, no el que el llamador pidió.

    `[!]` **Existía la diferencia y no se anotaba.** Los dos llamadores
    pasan el modelo local a `Call`, así que una corrida contra Groq quedaba
    etiquetada `gemma2:9b` —el artefacto que no contestó— y una fila de
    `handwritten.jsonl` remota era indistinguible de una local. El
    docstring de `GROQ_MODEL` dice que correr remoto es correr otro
    sistema; esto es lo que hace que el dato lo diga también.

    Lleva el proveedor adelante y no sólo el id porque el id no alcanza:
    `gemma2:9b` y `gemma2-9b-it` son dos nombres del mismo modelo servido
    por dos caminos, y lo que no se puede confundir es el camino.

    Local devuelve el nombre pelado, tal cual estaba, así que ninguna
    corrida ya hecha cambia de etiqueta.
    """
    if provider() == "groq":
        return f"groq:{os.environ.get('GROQ_MODEL', GROQ_MODEL)}"
    return model


def asked(model: str, prompt: str, temperature: float, predict: int,
          seed: int) -> tuple[bytes, dict[str, str]]:
    """El cuerpo y las cabeceras del pedido, según quién atienda.

    **Un solo lugar arma las dos formas.** Los dos llamadores mandan lo
    mismo —un prompt, una temperatura, un tope de salida y una semilla— y
    la diferencia entre el formato de `ollama` y el de OpenAI no tiene por
    qué aparecer dos veces en el código del producto.

    `[!]` **La semilla viaja en las dos y no significa lo mismo.** En
    local fija la generación y el barrido reproduce; contra Groq es una
    sugerencia que el servicio puede ignorar. Va igual porque omitirla
    sería peor, pero una corrida remota **no** es reproducible y el
    informe lo dice.
    """
    cabeceras = {"Content-Type": "application/json"}
    if provider() == "groq":
        cabeceras["Authorization"] = f"Bearer {os.environ['GROQ_API_KEY']}"
        cuerpo = {
            "model": os.environ.get("GROQ_MODEL", GROQ_MODEL),
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_completion_tokens": max(predict, ROOM),
            "seed": seed,
        }
    else:
        cuerpo = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": predict, "seed": seed},
        }
    return json.dumps(cuerpo).encode(), cabeceras


def answered(payload: dict) -> str:
    """Lo que el modelo escribió, venga del formato que venga.

    Levanta `KeyError` si no está, que es lo que los dos llamadores ya
    atrapan: una respuesta sin texto es una llamada que no contestó, y
    devolver cadena vacía la haría pasar por contestada.
    """
    if "choices" in payload:
        return str(payload["choices"][0]["message"]["content"])
    return str(payload["response"])


@dataclass(frozen=True)
class Call:
    """Una generación: qué costó y si llegó a ocurrir.

    `seconds` es **reloj de pared** y no el `total_duration` de ollama: el
    segundo excluye la cola del servidor y el viaje, y lo que un directivo
    espera los incluye. Los dos se guardan porque su diferencia es la
    única forma de decir si el tiempo se fue en generar o en esperar.

    Una llamada que falló se registra igual, con sus cero tokens: la
    latencia de un sistema incluye los intentos que no contestaron, y
    dejarlos afuera reportaría un promedio de los casos buenos.
    """

    model: str
    prompt_tokens: int
    output_tokens: int
    seconds: float
    generating: float
    cached: bool = False
    broke: str | None = None


_calls: list[Call] = []


def record(call: Call) -> None:
    """Anota una llamada. Lo único que escribe el estado de módulo."""
    _calls.append(call)
    _bounded(_calls)


def cached(model: str) -> None:
    """Una reescritura que la caché contestó: cero tokens, cero espera.

    Se registra en vez de omitirse porque el denominador importa: «0,4 s
    por consulta» sobre una corrida cacheada es verdadero y engañoso, y
    sólo se puede decir que lo es si las cacheadas están contadas.
    """
    record(Call(model, 0, 0, 0.0, 0.0, cached=True))


#: Lo que tarda una etapa que **no** es una generación. La consigna pide
#: «tiempo de recuperación» y hasta acá la telemetría sólo veía llamadas
#: al modelo, así que la etapa más cara del recorrido no se medía.
#:
#: Por nombre y no por posición: el día que haya dos etapas cronometradas
#: una lista no diría cuál es cuál, y el informe publicaría la mediana de
#: la mezcla.
_stages: dict[str, list[float]] = {}


#: Cuántas observaciones se guardan de cada cosa antes de tirar las más
#: viejas. **Existe porque el borde no resetea.** `reset()` lo llama el
#: arnés entre caso y caso, y `interfaces.api` no usa telemetría, así que
#: en un proceso servido las dos listas crecían por consulta sin tope.
#:
#: El número no afecta ninguna medición: quien las lee es el arnés, que
#: resetea por caso y nunca junta más de un puñado. Es un techo para el
#: proceso largo, no un parámetro de la evaluación.
#:
#: `[!]` **Y se tiran las viejas y no las nuevas.** Al revés, un proceso
#: que ya llegó al techo dejaría de anotar y el resumen describiría las
#: primeras mil consultas de la vida del proceso en vez de las últimas.
KEEP = 10_000


def _bounded(values: list[float] | list[Call]) -> None:
    """Deja la lista en el techo, tirando desde el principio."""
    if len(values) > KEEP:
        del values[: len(values) - KEEP]


def staged(name: str, seconds: float) -> None:
    """Anota lo que tardó una etapa."""
    anotadas = _stages.setdefault(name, [])
    anotadas.append(seconds)
    _bounded(anotadas)


def timings(name: str) -> tuple[float, ...]:
    """Lo anotado para esa etapa desde el último `reset()`."""
    return tuple(_stages.get(name, ()))


def reset() -> None:
    """Empieza a contar de nuevo. El arnés llama a esto por caso."""
    _calls.clear()
    _stages.clear()


def calls() -> tuple[Call, ...]:
    return tuple(_calls)


def timed() -> float:
    """El reloj con el que se mide, en un solo lugar.

    `perf_counter` y no `time()`: el segundo puede retroceder si el reloj
    del sistema se ajusta en el medio de una generación de cinco segundos,
    y una latencia negativa en una tabla del informe es peor que ninguna.
    """
    return time.perf_counter()


def usage(payload: dict) -> tuple[int, int, float]:
    """Los tres números que ollama ya devolvía, con sus nombres.

    `.get` con 0 y no `[...]`: estos campos son del protocolo de ollama y
    no del nuestro, así que una versión que renombre uno tiene que dar un
    cero visible en la tabla y no tirar la respuesta que el modelo sí dio.
    El cero se ve porque `spent()` reporta las llamadas que no trajeron
    tokens.
    """
    if "usage" in payload:
        gasto = payload["usage"]
        return (
            int(gasto.get("prompt_tokens") or 0),
            int(gasto.get("completion_tokens") or 0),
            float(gasto.get("completion_time") or 0),
        )
    return (
        int(payload.get("prompt_eval_count") or 0),
        int(payload.get("eval_count") or 0),
        float(payload.get("total_duration") or 0) / NANOS,
    )


@dataclass(frozen=True)
class Spent:
    """El resumen de lo anotado, con el denominador a la vista."""

    calls: int
    cached: int
    broke: int
    silent: int
    prompt_tokens: int
    output_tokens: int
    seconds: float
    p50: float
    p95: float
    #: Quiénes contestaron, con su proveedor. **En el resumen y no sólo en
    #: cada llamada** porque es lo que separa una corrida local de una
    #: remota cuando alguien lee el número un mes después, y porque en
    #: plural: si la mitad de la corrida la contestó uno y la otra mitad
    #: otro, promediar las latencias no significa nada y acá se ve.
    models: tuple[str, ...] = ()

    def __str__(self) -> str:
        return (
            f"{self.calls} llamadas al modelo ({self.cached} de caché, {self.broke} caídas, "
            f"{self.silent} sin contadores) · {self.prompt_tokens}+{self.output_tokens} tokens · "
            f"{self.seconds:.1f} s · mediana {self.p50:.2f} s · p95 {self.p95:.2f} s"
            f" · {' '.join(self.models) or 'nadie'}"
        )


def rank(values: list[float], share: float) -> float:
    """El percentil por rango más cercano, sin interpolar.

    Sin interpolar porque interpolar entre dos latencias inventa una
    tercera que nadie esperó, y con estas cuentas chicas el valor
    interpolado cae entre dos muestras reales muy separadas. Y conviene
    decirlo cuando se reporta: **con menos de 20 llamadas el p95 es el
    máximo**, así que es el peor caso observado y no una cola estimada.
    """
    if not values:
        return 0.0
    order = sorted(values)
    at = min(len(order) - 1, max(0, round(share * (len(order) - 1))))
    return order[at]


def spent() -> Spent:
    """Lo gastado desde el último `reset()`."""
    return summarize(calls())


def summarize(anotadas: tuple[Call, ...]) -> Spent:
    """El resumen de una lista de llamadas, venga de donde venga.

    Separado de `spent()` porque el arnés necesita las dos vistas: resetea
    por caso para poder anotar el costo **de ese** caso en la corrida, y
    después quiere la mediana y el p95 **de la corrida entera**, que no se
    pueden recomponer sumando los resúmenes por caso —un percentil no es
    aditivo—. Así que el arnés guarda las llamadas y las resume acá, con
    la misma aritmética y los mismos tests.

    Las cacheadas quedan fuera de la mediana y el p95 —una espera de cero
    que nadie esperó correría los percentiles hacia abajo— y **dentro** de
    `calls`, que es el denominador que deja ver que estaban.
    """
    reales = [c.seconds for c in anotadas if not c.cached]
    return Spent(
        calls=len(anotadas),
        cached=sum(1 for c in anotadas if c.cached),
        broke=sum(1 for c in anotadas if c.broke),
        silent=sum(1 for c in anotadas if not c.cached and not c.broke and not c.output_tokens),
        prompt_tokens=sum(c.prompt_tokens for c in anotadas),
        output_tokens=sum(c.output_tokens for c in anotadas),
        seconds=sum(reales),
        p50=rank(reales, 0.50),
        p95=rank(reales, 0.95),
        models=tuple(sorted({c.model for c in anotadas})),
    )
