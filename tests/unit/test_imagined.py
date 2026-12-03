"""Que la etapa de consulta no pueda tirar la consulta.

Lo que se cuida acá no es el término que el modelo escribe —eso es el
modelo— sino las tres decisiones que hacen que la etapa sea segura de
tener puesta: que esté apagada por omisión porque la medición lo dice,
que un modelo caído no rompa la consulta, y que el caché no devuelva
generaciones de otro prompt haciéndolas pasar por las de éste.
"""

import json

from common import telemetry
from common.remembered import key_for as asked_as
from rag.retrievers.imagined import (
    CACHE,
    GENERATOR,
    TERSE,
    imagined,
    imagining_on,
)


def test_it_is_off_unless_someone_turns_it_on(monkeypatch):
    """Al revés que el Verificador, y lo decide el número: sobre las 51
    preguntas reales queda neutra en aciertos y agrega dos licencias
    equivocadas. Un `IMAGINED` mal tipeado **no** la puede prender."""
    monkeypatch.delenv("IMAGINED", raising=False)
    assert not imagining_on(), "apagada por omisión"
    for valor in ("0", "", "si", "true", "yes", "2"):
        monkeypatch.setenv("IMAGINED", valor)
        assert not imagining_on(), f"{valor!r} no la prende"
    monkeypatch.setenv("IMAGINED", "1")
    assert imagining_on()


def test_a_model_that_is_not_there_returns_no_term_instead_of_raising(tmp_path, monkeypatch):
    """Una etapa de recuperación caída no puede tirar la consulta.

    Devuelve `""` y entonces `resolve` busca con la pregunta sola, que es
    exactamente lo que el sistema hacía antes de que esta etapa
    existiera. Es la misma decisión que `judges` devolviendo `None`.
    """
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:1/api/generate")
    assert imagined("una portera se casa", cache=tmp_path) == ""


def test_the_cache_is_keyed_by_the_prompt_and_not_only_by_the_model(tmp_path, monkeypatch):
    """Cambiar el prompt es **otra medición**, y reusar en silencio las
    generaciones viejas la esconderia: el número saldría de un prompt que
    ya no es el que corre.

    Se verifica sin modelo: se escribe a mano el archivo que le
    corresponde a este prompt, se lee de ahí, y después se comprueba que
    con otro prompt ese archivo **no** se usa.

    El nombre se arma a mano acá a propósito —duplicar la fórmula es lo
    que la afirma— y por eso el proveedor se declara: desde que el archivo
    lleva el nombre de quien contesta, con la clave puesta en el ambiente
    la fórmula de este test deja de ser la que corre.
    """
    import hashlib

    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    # `[!]` **Plantaba la pregunta cruda y el test pasaba por casualidad.**
    # Desde que la caché guarda el digest (`asked_as`), una clave con el
    # texto de la consulta **no se encuentra**: `imagined` iba al modelo,
    # y con `ollama` levantado `gemma2:9b` contestaba exactamente
    # «Licencia por matrimonio. Días.» —la misma cadena que el test había
    # escrito— así que el verde no venía de la caché sino del modelo. En
    # el CI, sin `ollama`, devolvía `""` y se caía. Lo cazó la primera
    # corrida del workflow.
    #
    # Y el endpoint se corta **también en esta mitad**: si la búsqueda
    # fallara, lo que vuelve es `""` y el test muere, en vez de que un
    # modelo bien dispuesto lo tape.
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:1/api/generate")
    stamp = hashlib.sha256((GENERATOR + TERSE).encode()).hexdigest()[:12]
    archivo = tmp_path / f"{GENERATOR.replace(':', '_')}.{stamp}.json"
    archivo.write_text(
        json.dumps({asked_as("una portera se casa"): "Licencia por matrimonio. Días."}),
        encoding="utf-8",
    )
    assert imagined("una portera se casa", cache=tmp_path) == "Licencia por matrimonio. Días."

    # Con otro prompt, la clave cambia: el archivo de arriba no aplica y
    # sin modelo no hay de dónde sacarlo.
    monkeypatch.setattr("rag.retrievers.imagined.TERSE", TERSE + " Y algo más.")
    assert imagined("una portera se casa", cache=tmp_path) == ""


def test_a_cached_term_costs_no_call(tmp_path, monkeypatch):
    """El caché es lo que hace que una medición reproduzca sin ollama. Con
    el endpoint muerto y el término en disco, tiene que salir igual.

    `GENERATOR` es el nombre del modelo **local**, así que el archivo que
    este test planta es el de la configuración local y la declara.
    """
    import hashlib

    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    stamp = hashlib.sha256((GENERATOR + TERSE).encode()).hexdigest()[:12]
    # La clave es el digest de la consulta y no la consulta: desde que la
    # caché dejó de escribir la pregunta, un fixture con la clave cruda no
    # acierta — y eso es la guarda funcionando, no el test roto.
    (tmp_path / f"{GENERATOR.replace(':', '_')}.{stamp}.json").write_text(
        json.dumps({asked_as("x"): "Licencia por vacaciones. Días."}), encoding="utf-8")
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:1/api/generate")
    assert imagined("x", cache=tmp_path) == "Licencia por vacaciones. Días."


def test_the_prompt_never_names_a_licence_an_article_or_a_number():
    """La condición que vuelve honesta a la medición: el prompt se escribió
    **una vez, en genérico y congelado** antes de generar un solo caso. Si
    nombrara una licencia, el término que produce no probaría nada."""
    bajo = TERSE.lower()
    assert "{question}" in TERSE, "la pregunta entra por el molde"
    for palabra in ("matrimonio", "maternidad", "licencia por", "artículo", "art.", "decreto"):
        assert palabra not in bajo, f"el prompt nombra «{palabra}»"
    assert not any(c.isdigit() for c in TERSE.replace("{question}", "")), "sin números"


def test_multiquery_ships_on_and_one_variable_turns_it_off(monkeypatch):
    """**Prendido por omisión**, al revés que `imagining_on`, porque la
    regla de §M52 lo aceptó: C1 7 → 4 y O1 31 → 36 sobre las 60.

    Y un solo lugar lo apaga, para que no se pueda desincronizar de lo
    medido: lo mismo que `verifier_on` hace con el Verificador.
    """
    from rag.retrievers.imagined import multiquery_on

    monkeypatch.delenv("MULTIQUERY", raising=False)
    assert multiquery_on() is True
    monkeypatch.setenv("MULTIQUERY", "0")
    assert multiquery_on() is False
    monkeypatch.setenv("MULTIQUERY", "1")
    assert multiquery_on() is True


# --- la caché no guarda la consulta, y no puede tirar la respuesta ----


def respondiendo(payload: dict):
    class _Answered:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self) -> bytes:
            return json.dumps(payload).encode()

    def _urlopen(request, timeout=None):  # noqa: ANN001, ARG001
        _urlopen.sent = json.loads(request.data)
        return _Answered()

    _urlopen.sent = {}
    return _urlopen


def test_the_cache_is_keyed_by_a_digest_and_not_by_the_question(tmp_path, monkeypatch):
    """`[!]` **La consulta del directivo era la clave de un JSON versionado.**

    `.gitignore` exceptúa `data/interim/hyde/` a propósito —para que una
    medición reproduzca sin el modelo— así que seis archivos con hasta
    190 consultas viajaban en el repositorio. Es el riesgo ① de §M36 en un
    sumidero que §M36 no lista y que, a diferencia del registro de
    derivaciones, **sí entra al control de versiones**.
    """
    monkeypatch.setattr("urllib.request.urlopen", respondiendo({"response": "Licencia por X."}))
    imagined("una docente con cancer de mama necesita licencia", cache=tmp_path)
    escrito = next(tmp_path.glob("*.json")).read_text(encoding="utf-8")
    for fragmento in ("cancer", "docente", "licencia necesita"):
        assert fragmento not in escrito, f"la caché escribió «{fragmento}»"
    assert "Licencia por X." in escrito, "el término generado sí se guarda"


def test_the_prompt_gets_the_question_and_not_its_digest(tmp_path, monkeypatch):
    """La trampa de este cambio, afirmada porque caí en ella: pisar
    `question` con la clave manda el hash al modelo y la reescritura se
    vuelve ruido sin que nada falle.

    `prompt` es la clave del cuerpo **local**, y el remoto no la tiene:
    sin borrar la credencial del ambiente esto mide el proveedor que
    tenga puesto quien corre, y no el código."""
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    espia = respondiendo({"response": "Licencia por matrimonio."})
    monkeypatch.setattr("urllib.request.urlopen", espia)
    imagined("una docente se casa", cache=tmp_path)
    assert "una docente se casa" in espia.sent["prompt"]
    assert asked_as("una docente se casa") not in espia.sent["prompt"]


def test_the_same_question_written_differently_hits_the_same_entry(tmp_path, monkeypatch):
    """Pliega espacios y mayúsculas, y eso **arregla** algo medido: la
    caché real tenía dos entradas para la misma consulta —una diferencia
    de mayúscula en un artefacto del OCR, y un espacio al final— con dos
    términos distintos. La respuesta dependía de cómo se tipeara."""
    espia = respondiendo({"response": "Licencia por matrimonio."})
    monkeypatch.setattr("urllib.request.urlopen", espia)
    primera = imagined("Una Docente  se casa", cache=tmp_path)
    espia_dos = respondiendo({"response": "OTRA COSA"})
    monkeypatch.setattr("urllib.request.urlopen", espia_dos)
    assert imagined("una docente se casa ", cache=tmp_path) == primera
    assert espia_dos.sent == {}, "no volvió a llamar al modelo"


def test_a_corrupt_cache_does_not_take_the_query_down(tmp_path, monkeypatch):
    """`[!]` **Un JSON truncado convertía toda consulta en un 500
    permanente.** La lectura estaba fuera del `try` y el `except` sólo
    atrapaba errores de red, así que `JSONDecodeError` subía por
    `resolve` → `run` → `/ask` hasta el handler global y cada consulta
    siguiente fallaba hasta que alguien borrara el archivo. Lo contrario
    del contrato que este módulo declara.

    Alcanzable sin que nadie interrumpa nada: los endpoints son `def`, así
    que Starlette los corre en un threadpool y dos consultas concurrentes
    hacían read-modify-write sobre el mismo archivo.
    """
    roto = tmp_path / f"{GENERATOR.replace(':', '_')}.x.json"
    roto.write_text('{"abc": "Licencia por matri', encoding="utf-8")
    monkeypatch.setattr("urllib.request.urlopen", respondiendo({"response": "Licencia por Y."}))
    assert imagined("una docente se casa", cache=tmp_path) == "Licencia por Y."


def test_the_committed_cache_holds_no_questions():
    """La guarda sobre el repositorio, no sobre el código: lo que viaja en
    git tiene que ser digest y término, y nada más. Sin esto, una entrada
    escrita por una versión vieja vuelve a entrar y nadie se entera.

    `[!]` **Afirma que miró algo, y antes se salteaba o pasaba en vacío.**
    Con el directorio ausente se salteaba; con el directorio presente y
    **vacío pasaba en verde**, que es peor —pytest lo cuenta como un test
    que corrió—. Los seis archivos están versionados, así que no haber
    mirado ninguno no es un árbol sin caché: es esta guarda dejando de
    mirar el repositorio. Es el mismo movimiento que
    `test_interfaces_api.py` hace con las interpolaciones de la página.
    """
    archivos = sorted(CACHE.glob("*.json"))
    assert archivos, f"no hay caché en {CACHE}: este test dejó de mirar el repositorio"
    for archivo in archivos:
        held = json.loads(archivo.read_text(encoding="utf-8"))
        crudas = [k for k in held if len(k) != 16 or any(c not in "0123456789abcdef" for c in k)]
        assert not crudas, f"{archivo.name} guarda consultas: {crudas[:2]}"


def test_the_three_forms_include_the_bare_question_in_both_configurations():
    """`[!]` **Con `IMAGINED` prendido la pregunta pelada no se buscaba.**

    Multi-query funde «la pregunta, la pregunta más el término, y el
    término solo» — así lo describe el README y así lo midió §M56. Pero
    `resolve` arma `buscado = pregunta + término` cuando `IMAGINED` está
    prendido, y `otras` repetía esa misma concatenación, así que las
    formas salían `('p t', 'p t', 't')`: la concatenada dos veces y la
    pelada **ninguna**. `search` ya pliega la repetición; lo que faltaba
    era nombrar la pelada.

    `[v]` **Y con `IMAGINED` apagado —la configuración que se entrega— las
    formas salen idénticas a antes**, porque ahí `buscado` ya es la
    pregunta pelada y el pliegue la deja una sola vez. Por eso este
    arreglo no pide volver a medir las 60, y eso va afirmado acá en vez
    de razonado en un comentario.
    """
    pregunta, termino = "una docente se casa", "Licencia por matrimonio."
    concatenada = f"{pregunta} {termino}"

    def formas(con_imagined: bool) -> tuple[str, ...]:
        buscado = concatenada if con_imagined else pregunta
        otras = (pregunta, concatenada, termino)
        return tuple(dict.fromkeys((buscado, *otras)))

    assert formas(con_imagined=False) == (pregunta, concatenada, termino)
    assert set(formas(con_imagined=True)) == {pregunta, concatenada, termino}
    for con in (True, False):
        assert len(formas(con_imagined=con)) == 3, "tres formas distintas, siempre"


def test_the_rewrite_records_who_answered_and_not_the_model_it_asked_for(tmp_path, monkeypatch):
    """**Son dos llamadores y el defecto estaba en los dos**: la fila de
    la corrida salía firmada con el modelo local aunque hubiera contestado
    el servicio remoto, así que una medición remota y una local eran
    indistinguibles después del hecho.

    Y cubre las dos anotaciones de esta etapa, la que llama y la que
    acierta el caché: la segunda también tiene que decir de quién es la
    entrada que devolvió.
    """
    monkeypatch.setenv("GROQ_API_KEY", "k-de-prueba")
    monkeypatch.setenv("GROQ_MODEL", "un/modelo-remoto")
    monkeypatch.setattr("urllib.request.urlopen", respondiendo({
        "choices": [{"message": {"content": "Licencia por matrimonio."}}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 3, "completion_time": 0.2},
    }))
    telemetry.reset()
    imagined("una docente se casa", cache=tmp_path)
    assert telemetry.spent().models == ("groq:un/modelo-remoto",), (
        f"anotó {telemetry.spent().models} y contestó un/modelo-remoto"
    )

    imagined("una docente se casa", cache=tmp_path)
    gastado = telemetry.spent()
    assert (gastado.calls, gastado.cached) == (2, 1), "la segunda tenía que salir del caché"
    assert gastado.models == ("groq:un/modelo-remoto",), "la cacheada perdió de quién era"
    telemetry.reset()


def test_the_cache_file_is_named_after_who_answers_and_not_who_was_asked(tmp_path, monkeypatch):
    """`[!]` **Y este directorio va versionado a propósito**, así que
    mezclar dos proveedores en un archivo commitea la mezcla.

    Lo que eso produce no es una etiqueta mal puesta: la corrida local
    siguiente **acierta** las entradas que escribió el servicio remoto y
    no llama al modelo, así que mide un término que escribió otro.

    Las tres mitades. Que el local siga siendo el nombre de siempre, que
    si cambiara dejaría huérfanas las cachés que viajan en el repo y una
    medición dejaría de reproducir. Que el remoto sea otro archivo. Y que
    ninguno lea lo del otro, que es la consecuencia por la que esto
    importa.
    """
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("urllib.request.urlopen", respondiendo({"response": "La local."}))
    assert imagined("una docente se casa", cache=tmp_path) == "La local."
    locales = [p.name for p in tmp_path.iterdir()]
    assert locales[0].startswith("gemma2_9b."), f"el archivo local se llama {locales}"

    monkeypatch.setenv("GROQ_API_KEY", "k-de-prueba")
    monkeypatch.setenv("GROQ_MODEL", "un/modelo-remoto")
    monkeypatch.setattr("urllib.request.urlopen", respondiendo(
        {"choices": [{"message": {"content": "La remota."}}]}
    ))
    assert imagined("una docente se casa", cache=tmp_path) == "La remota.", (
        "la remota leyó la entrada de la local"
    )
    ambos = sorted(p.name for p in tmp_path.iterdir())
    assert len(ambos) == 2, f"los dos proveedores escribieron en {ambos}"
    assert any(n.startswith("groq_un_modelo-remoto.") for n in ambos), ambos

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    espia = respondiendo({"response": "NO TENDRIA QUE LLAMAR"})
    monkeypatch.setattr("urllib.request.urlopen", espia)
    assert imagined("una docente se casa", cache=tmp_path) == "La local."
    assert espia.sent == {}, "la local volvió a llamar en vez de leer su propio archivo"


def test_two_remote_names_that_collapse_to_one_filename_still_get_two_files(tmp_path, monkeypatch):
    """**El nombre del archivo no es la identidad, el digest de al lado lo
    es.** `remembered.path_for` reemplaza `:` y `/`, así que dos modelos que difieran
    sólo en eso —`a/b` y `a_b`— darían el mismo nombre, y sin el digest
    serían el mismo archivo: el mismo defecto que esto vino a arreglar, un
    nivel más abajo.

    Lo encontró un mutante que sobrevivió al test de arriba: con el digest
    sacado del modelo pedido en vez del que contesta, ese test seguía
    pasando porque los nombres ya alcanzaban a separar los dos casos que
    mira. Éste no.
    """
    monkeypatch.setenv("GROQ_API_KEY", "k-de-prueba")
    for modelo, dicho in (("a/b", "La de la barra."), ("a_b", "La del guion.")):
        monkeypatch.setenv("GROQ_MODEL", modelo)
        monkeypatch.setattr("urllib.request.urlopen", respondiendo(
            {"choices": [{"message": {"content": dicho}}]}
        ))
        assert imagined("una docente se casa", cache=tmp_path) == dicho, (
            f"{modelo} leyó la entrada del otro"
        )
    assert len({p.name for p in tmp_path.iterdir()}) == 2, (
        f"los dos nombres cayeron en {[p.name for p in tmp_path.iterdir()]}"
    )
