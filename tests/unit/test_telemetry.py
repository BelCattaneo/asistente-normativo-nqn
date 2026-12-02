"""Que la latencia y los tokens que el informe reporta sean los que ocurrieron.

Es el código que produce números del informe, así que lleva tests por la
regla 9 — y además tiene estado de módulo, que es la clase de cosa que
pasa todos los tests de a uno y falla cuando corren juntos. De ahí el
`reset` autouse: sin él, el primer test que anota una llamada cambia el
denominador del siguiente.
"""

import json

import pytest

from agents.verifier import MODEL, _asked
from common import telemetry
from common.telemetry import Call, spent


@pytest.fixture(autouse=True)
def limpio():
    telemetry.reset()
    yield
    telemetry.reset()


def respondiendo(payload: dict):
    """El `urlopen` de ollama, falso, devolviendo este cuerpo."""

    class _Answered:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self) -> bytes:
            return json.dumps(payload).encode()

    def _urlopen(request, timeout=None):  # noqa: ANN001, ARG001
        return _Answered()

    return _urlopen


# ----- los tres números que ollama ya mandaba --------------------------


def test_the_three_counters_ollama_sends_are_read():
    """El punto del ítem: no había que instrumentar nada, había que dejar
    de descartar lo que la respuesta ya traía."""
    assert telemetry.usage(
        {"prompt_eval_count": 120, "eval_count": 18, "total_duration": 2_500_000_000}
    ) == (120, 18, 2.5)


def test_a_payload_without_counters_gives_zeros_and_is_reported_as_silent():
    """Son campos del protocolo de ollama y no del nuestro: una versión
    que renombre uno no puede tirar la respuesta que el modelo sí dio.
    Pero el cero tiene que **verse**, y lo que lo hace ver es `silent`."""
    assert telemetry.usage({"response": "algo"}) == (0, 0, 0.0)
    telemetry.record(Call(MODEL, 0, 0, 1.5, 0.0))
    assert spent().silent == 1


# ----- el denominador, que es donde este número puede mentir -----------


def test_a_cached_rewrite_counts_as_a_call_and_not_as_a_latency():
    """La salvedad que el número necesita. Una corrida de medición acierta
    la caché en todas las reescrituras, así que si las cacheadas quedaran
    afuera del denominador el informe diría «tantos segundos por consulta»
    sobre las que costaron algo, y si entraran a los percentiles los
    correría hacia abajo con esperas de cero que nadie esperó."""
    telemetry.cached(MODEL)
    telemetry.record(Call(MODEL, 100, 20, 4.0, 3.8))
    gastado = spent()
    assert (gastado.calls, gastado.cached) == (2, 1)
    assert gastado.seconds == 4.0
    assert gastado.p50 == 4.0


def test_a_call_that_broke_keeps_its_latency_in_the_total():
    """La latencia de un sistema incluye los intentos que no contestaron:
    promediar sólo los que sí reportaría el sistema que no es."""
    telemetry.record(Call(MODEL, 0, 0, 120.0, 0.0, broke="TimeoutError"))
    telemetry.record(Call(MODEL, 100, 20, 2.0, 1.9))
    gastado = spent()
    assert (gastado.broke, gastado.calls) == (1, 2)
    assert gastado.seconds == 122.0
    assert gastado.p95 == 120.0


def test_with_few_calls_the_p95_is_the_worst_observed_and_not_a_tail():
    """Va afirmado porque es la salvedad con la que hay que leerlo: con
    estas cuentas el p95 **es el máximo**, así que es el peor caso visto y
    no una cola estimada. Y no interpola: una latencia interpolada entre
    dos muestras muy separadas es un número que nadie esperó."""
    for segundos in (1.0, 2.0, 9.0):
        telemetry.record(Call(MODEL, 1, 1, segundos, segundos))
    gastado = spent()
    assert gastado.p95 == 9.0
    assert gastado.p50 == 2.0


def test_resetting_starts_the_count_again():
    telemetry.record(Call(MODEL, 1, 1, 1.0, 1.0))
    telemetry.reset()
    assert spent().calls == 0


# ----- y que los dos llamadores reales anoten --------------------------


def test_the_verifier_records_what_its_call_cost(monkeypatch):
    """Sobre `_asked` de verdad y no sobre un doble, porque lo que se está
    afirmando es que **ese** `return` dejó de tirar los contadores."""
    monkeypatch.setattr(
        "urllib.request.urlopen",
        respondiendo({
            "response": "CONTESTA: SI",
            "prompt_eval_count": 310,
            "eval_count": 7,
            "total_duration": 1_200_000_000,
        }),
    )
    said, broke = _asked("un prompt", MODEL)
    assert (said, broke) == ("CONTESTA: SI", None)
    anotadas = telemetry.calls()
    assert len(anotadas) == 1
    assert (anotadas[0].prompt_tokens, anotadas[0].output_tokens) == (310, 7)
    assert anotadas[0].generating == 1.2
    # El reloj de pared es propio y mide esta llamada, que con un
    # `urlopen` falso tarda casi nada: lo que se afirma es que se midió,
    # no cuánto.
    assert anotadas[0].seconds >= 0.0
    assert anotadas[0].broke is None


def test_a_verifier_call_that_fails_is_recorded_too(monkeypatch):
    def _explota(request, timeout=None):  # noqa: ANN001, ARG001
        raise TimeoutError

    monkeypatch.setattr("urllib.request.urlopen", _explota)
    assert _asked("un prompt", MODEL) == (None, "TimeoutError")
    anotadas = telemetry.calls()
    assert len(anotadas) == 1
    assert anotadas[0].broke == "TimeoutError"
    assert anotadas[0].output_tokens == 0


def test_a_cache_hit_in_the_rewrite_is_recorded_as_cached(tmp_path, monkeypatch):
    """La reescritura es el segundo llamador y el que tiene caché, así que
    es el que puede desaparecer de la cuenta sin que nadie lo note."""
    from rag.retrievers.imagined import imagined

    monkeypatch.setattr(
        "urllib.request.urlopen",
        respondiendo({
            "response": "Licencia por matrimonio",
            "prompt_eval_count": 90,
            "eval_count": 5,
            "total_duration": 800_000_000,
        }),
    )
    primera = imagined("se casa una docente", cache=tmp_path)
    telemetry.reset()
    segunda = imagined("se casa una docente", cache=tmp_path)
    assert primera == segunda
    gastado = spent()
    assert (gastado.calls, gastado.cached) == (1, 1)
    assert gastado.output_tokens == 0


def test_with_two_calls_the_median_is_the_lower_one_and_not_their_average():
    """Fija la convención, que es lo que vuelve el número reproducible.

    «Por rango más cercano y sin interpolar» quiere decir que con dos
    muestras la mediana **es una de las dos**, la más baja, y no su
    promedio. Con tres muestras las dos convenciones posibles —rango más
    cercano y `ceil(p·n)`— dan lo mismo, así que este caso es el único que
    las distingue: sin él, cambiar una por la otra deja la suite verde y
    el informe publica un número que depende de cuál se eligió.
    """
    telemetry.record(Call(MODEL, 1, 1, 1.0, 1.0))
    telemetry.record(Call(MODEL, 1, 1, 5.0, 5.0))
    assert spent().p50 == 1.0


def test_the_endpoint_follows_the_environment_and_falls_back_to_the_local_one(monkeypatch):
    """**Para que desplegarlo no pida tocar código.** El modelo puede
    correr en otra máquina —una con GPU, por ejemplo— y hasta acá eso
    exigía editar dos constantes en dos módulos.

    Las dos mitades importan: que la variable mande cuando está, y que
    sin ella el valor sea el de siempre. Sin la segunda, una corrida en
    una máquina sin la variable apuntaría a ningún lado y el sistema
    degradaría en silencio, que es justo lo que `imagined` evita.

    Y la credencial se borra junto con la URL: el valor de siempre es el
    de siempre **sólo si no hay clave**, así que sin esta línea el test
    afirma el local en una máquina configurada para el remoto.
    """
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OLLAMA_URL", raising=False)
    assert telemetry.endpoint() == "http://localhost:11434/api/generate"
    monkeypatch.setenv("OLLAMA_URL", "http://granja:11434/api/generate")
    assert telemetry.endpoint() == "http://granja:11434/api/generate"


def test_a_stage_is_timed_by_name_and_reset_clears_it():
    """**La consigna pide «tiempo de recuperación» y la telemetría sólo
    veía generaciones.** La etapa más cara del recorrido no se medía.

    Por nombre y no por posición: con dos etapas cronometradas, una lista
    no diría cuál es cuál y el informe publicaría la mediana de la mezcla.
    """
    telemetry.reset()
    assert telemetry.timings("recuperacion") == ()
    telemetry.staged("recuperacion", 0.4)
    telemetry.staged("recuperacion", 0.2)
    telemetry.staged("otra", 9.0)
    assert telemetry.timings("recuperacion") == (0.4, 0.2)
    assert telemetry.timings("otra") == (9.0,)
    telemetry.reset()
    assert telemetry.timings("recuperacion") == ()


def test_the_percentile_does_not_interpolate_between_two_waits_nobody_had():
    """Interpolar inventa una latencia que nadie esperó. Con muestras
    chicas el valor cae entre dos reales muy separadas, así que se toma
    la observada más cercana por rango."""
    assert telemetry.rank([], 0.5) == 0.0
    assert telemetry.rank([1.0, 2.0, 30.0], 0.50) == 2.0
    assert telemetry.rank([1.0, 2.0, 30.0], 0.95) == 30.0


def test_neither_list_grows_without_a_ceiling_in_a_served_process():
    """**El borde no resetea.** `reset()` lo llama el arnés entre casos, y
    `interfaces.api` no usa telemetría, así que sin techo las dos listas
    crecían una por consulta mientras el proceso viviera.

    Y se afirma además **cuál** se tira: la más vieja. Al revés, un proceso
    que llegó al techo dejaría de anotar y el resumen describiría sus
    primeras consultas en vez de las últimas, que es lo contrario de lo
    que un percentil de latencia tiene que decir.
    """
    telemetry.reset()
    for i in range(telemetry.KEEP + 50):
        telemetry.staged("recuperacion", float(i))
    anotadas = telemetry.timings("recuperacion")
    assert len(anotadas) == telemetry.KEEP
    assert anotadas[-1] == float(telemetry.KEEP + 49), "no quedó la última"
    assert anotadas[0] == 50.0, "no se tiraron las más viejas"
    telemetry.reset()


def test_the_provider_is_decided_by_the_key_being_there(monkeypatch):
    """**Para que la entrega se pueda correr sin GPU.** Es el patrón `auto`
    del material de la materia: con clave habla el servicio remoto y sin
    ella el local.

    Por presencia de la clave y no por una variable de modo, porque un
    modo mal escrito elegiría local en silencio y quien puso la clave
    esperaba lo contrario.
    """
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OLLAMA_URL", raising=False)
    assert telemetry.provider() == "ollama"
    assert telemetry.endpoint() == telemetry.OLLAMA_URL
    monkeypatch.setenv("GROQ_API_KEY", "k-de-prueba")
    assert telemetry.provider() == "groq"
    assert telemetry.endpoint() == telemetry.GROQ_URL


def test_each_provider_gets_the_body_it_speaks(monkeypatch):
    """Un solo lugar arma las dos formas, así la diferencia entre el
    formato local y el de OpenAI no aparece dos veces en el producto."""
    import json as _json

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    cuerpo, cabeceras = telemetry.asked("gemma2:9b", "hola", 0.2, 200, 7)
    local = _json.loads(cuerpo)
    assert local["prompt"] == "hola" and local["options"]["seed"] == 7
    assert "Authorization" not in cabeceras, "el local no lleva credencial"

    monkeypatch.setenv("GROQ_API_KEY", "k-de-prueba")
    cuerpo, cabeceras = telemetry.asked("gemma2:9b", "hola", 0.2, 200, 7)
    remoto = _json.loads(cuerpo)
    assert remoto["messages"] == [{"role": "user", "content": "hola"}]
    assert remoto["model"] == telemetry.GROQ_MODEL, "el nombre del modelo cambia de proveedor"
    assert cabeceras["Authorization"] == "Bearer k-de-prueba"


def test_the_remote_cap_leaves_room_for_a_model_that_reasons_before_answering(monkeypatch):
    """**El tope es la única cifra en la que los dos no reciben lo mismo**, y
    es por lo que el servicio sirve: sus modelos razonan antes de contestar
    y el tope cuenta el razonamiento junto con la respuesta. Con los 60
    tokens del Verificador el veredicto puede no llegar, y lo que se pierde
    entonces es el juicio.

    Es un piso: quien pide más —la reescritura pide 200— manda el suyo. Y
    el local no se toca, que es lo que mantiene comparable todo lo medido.
    """
    import json as _json

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    local = _json.loads(telemetry.asked("gemma2:9b", "hola", 0.0, 60, 7)[0])
    assert local["options"]["num_predict"] == 60, "el tope local es el que pidió el llamador"

    monkeypatch.setenv("GROQ_API_KEY", "k-de-prueba")
    remoto = _json.loads(telemetry.asked("gemma2:9b", "hola", 0.0, 60, 7)[0])
    assert remoto["max_completion_tokens"] == telemetry.ROOM, "60 no le alcanza para razonar"
    assert "max_tokens" not in remoto, "`max_tokens` está deprecado en el servicio"

    pide_mas = _json.loads(telemetry.asked("gemma2:9b", "hola", 0.2, telemetry.ROOM + 200, 7)[0])
    assert pide_mas["max_completion_tokens"] == telemetry.ROOM + 200, "es un piso, no un techo"


def test_the_answer_and_the_counters_are_read_in_both_shapes():
    """Las dos formas de respuesta, y que falte el texto siga siendo un
    error: una llamada sin texto no contestó, y devolver cadena vacía la
    haría pasar por contestada."""
    assert telemetry.answered({"response": "local"}) == "local"
    remoto = {"choices": [{"message": {"content": "remoto"}}],
              "usage": {"prompt_tokens": 11, "completion_tokens": 3, "completion_time": 0.5}}
    assert telemetry.answered(remoto) == "remoto"
    assert telemetry.usage(remoto) == (11, 3, 0.5)
    assert telemetry.usage({"prompt_eval_count": 9, "eval_count": 2,
                            "total_duration": telemetry.NANOS}) == (9, 2, 1.0)
    with pytest.raises(KeyError):
        telemetry.answered({"nada": 1})


#: Los ids que Groq publicó como apagados, con la fecha en que los apagó.
#: **No es el catálogo del servicio**, que esta guarda no puede conocer: es
#: la lista de los que este repo tuvo puestos o pudo tener. Por eso la
#: guarda es parcial, y el docstring de `GROQ_MODEL` dice por qué no hay
#: una total: lo único que conoce el catálogo es el servicio, y
#: preguntárselo pide credencial y red.
APAGADOS = {
    "gemma2-9b-it": "2025-10-08",
    "llama-3.1-8b-instant": "2026-08-16",
    "llama-3.3-70b-versatile": "2026-08-16",
}


def test_the_default_remote_model_is_not_one_the_service_already_shut_down():
    """**El primer id que se puso acá estaba apagado desde hacía un año.**

    Lo que eso produce no es un error visible: cada llamada vuelve 400, el
    Verificador lo atrapa y toda la corrida sale «no hubo juicio», que
    desde el producto se ve como un sistema que deriva todo.

    Lo que esta guarda puede afirmar es que el valor no sea uno de los que
    ya rompieron. Lo que no puede es que siga vivo mañana, y de eso se
    ocupa que el id se lea del entorno.
    """
    assert "gemma2-9b-it" in APAGADOS, "la lista perdió el caso que la motivó"
    assert telemetry.GROQ_MODEL not in APAGADOS, (
        f"{telemetry.GROQ_MODEL} está apagado desde {APAGADOS.get(telemetry.GROQ_MODEL)}"
    )


def test_the_name_recorded_is_the_one_that_answered_and_not_the_one_asked_for(monkeypatch):
    """**El defecto que esto cierra: la corrida salía etiquetada con el
    modelo que no contestó.** Los dos llamadores le pasan a `Call` el
    modelo local, así que una corrida contra Groq quedaba firmada
    `gemma2:9b` y una fila remota era indistinguible de una local.

    Las dos mitades importan. Sin clave el nombre queda pelado, así que
    ninguna corrida ya hecha cambia de etiqueta. Con clave lleva el
    proveedor adelante, porque el id solo no alcanza: `gemma2:9b` y
    `gemma2-9b-it` son el mismo modelo por dos caminos y lo que no se
    puede confundir es el camino.
    """
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert telemetry.served("gemma2:9b") == "gemma2:9b"

    monkeypatch.setenv("GROQ_API_KEY", "k-de-prueba")
    assert telemetry.served("gemma2:9b") == f"groq:{telemetry.GROQ_MODEL}"
    monkeypatch.setenv("GROQ_MODEL", "otro/modelo")
    assert telemetry.served("gemma2:9b") == "groq:otro/modelo", (
        "el nombre anotado tiene que ser el que viajó en el pedido"
    )


def test_the_caller_records_who_answered_and_the_summary_carries_it(monkeypatch):
    """La misma afirmación pero **en el camino**, que es donde estaba el
    defecto: que `served` exista no es que los llamadores la usen.

    Intercepta el pedido con la forma remota y mira lo que quedó anotado,
    así que muere si alguien devuelve `Call(model, ...)` a cualquiera de
    los dos llamadores.
    """
    monkeypatch.setenv("GROQ_API_KEY", "k-de-prueba")
    monkeypatch.setenv("GROQ_MODEL", "un/modelo-remoto")
    monkeypatch.setattr("urllib.request.urlopen", respondiendo({
        "choices": [{"message": {"content": "CONTESTA: SI"}}],
        "usage": {"prompt_tokens": 7, "completion_tokens": 2, "completion_time": 0.1},
    }))
    said, broke = _asked("un prompt cualquiera", MODEL)
    assert (said, broke) == ("CONTESTA: SI", None)

    gastado = telemetry.spent()
    assert gastado.models == ("groq:un/modelo-remoto",), (
        f"anotó {gastado.models} y contestó un/modelo-remoto"
    )
    assert "groq:un/modelo-remoto" in str(gastado), "el resumen impreso no dice quién contestó"


def test_the_summary_names_every_model_that_answered():
    """**En plural, y por eso una tupla y no un campo.** Media corrida
    contestada por uno y media por otro promedia dos latencias que no se
    pueden promediar, y la única forma de verlo después es que el resumen
    los nombre a los dos."""
    telemetry.record(Call("gemma2:9b", 1, 1, 1.0, 1.0))
    telemetry.record(Call("groq:un/modelo", 1, 1, 9.0, 8.0))
    telemetry.cached("gemma2:9b")
    gastado = telemetry.spent()
    assert gastado.models == ("gemma2:9b", "groq:un/modelo"), "faltó uno o se repitió"
    assert gastado.calls == 3, "el denominador no cambia"
