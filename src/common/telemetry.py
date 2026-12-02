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

import os
import time
from dataclasses import dataclass

#: Los nanosegundos que ollama reporta, por segundo.
NANOS = 1_000_000_000


#: Dónde corre el modelo. **Una función y no una constante**, para que
#: leer el entorno sea en cada llamada: así un test lo mueve con
#: `monkeypatch.setenv` sin parchear atributos de módulo, que es como se
#: hacía antes y ataba el test a la forma del código en vez de a la
#: variable que el despliegue usa.
#:
#: El valor por omisión es el de siempre, así que una corrida sin la
#: variable se comporta igual que antes de que esto existiera.
#:
#: `[!]` **Mueve el host y no el proveedor.** El cuerpo que se manda y la
#: respuesta que se lee son los de ollama —`prompt_eval_count`,
#: `eval_count`, `response`—, así que esto sirve para apuntar a **otro
#: ollama**, por ejemplo uno en una máquina con GPU, y no a un servicio
#: que hable el formato de OpenAI, que pide otro cuerpo, otro parseo y
#: una credencial. Eso es trabajo aparte y está nombrado como tal.
def endpoint() -> str:
    """La URL del modelo, del entorno, con el local por omisión."""
    return os.environ.get("OLLAMA_URL", "http://localhost:11434/api/generate")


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

    def __str__(self) -> str:
        return (
            f"{self.calls} llamadas al modelo ({self.cached} de caché, {self.broke} caídas, "
            f"{self.silent} sin contadores) · {self.prompt_tokens}+{self.output_tokens} tokens · "
            f"{self.seconds:.1f} s · mediana {self.p50:.2f} s · p95 {self.p95:.2f} s"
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
    )
