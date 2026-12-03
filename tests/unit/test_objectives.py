"""Que la regla de decisión decida, y que no se la pueda aflojar sin que esto falle.

La regla existe para sacarme a mí del medio: si el criterio se elige
después de ver el número, el criterio es el número. Así que lo que estos
tests cuidan no es aritmética, son las tres propiedades que la hacen una
regla y no una opinión:

* la **restricción dura** manda sobre todo lo demás;
* los niveles se leen **en orden** y no se promedian;
* y comparar dos corridas de sets distintos **rompe**, porque ahí el
  canje no existe.
"""

from __future__ import annotations

import pytest

from evaluation.objectives import (
    ACCEPTED,
    EMITS,
    NEUTRAL,
    REJECTED,
    UNORDERED,
    Scored,
    decides,
    dominates,
    read,
    scored,
)
from evaluation.real_cases import (
    BASE_RUN,
    LICENCIA_EQUIVOCADA,
    NO_PREGUNTA,
    NO_RESPONDE,
    PASA,
    PREGUNTA,
    RESPONDE,
    RUN,
)


def _row(pregunta: str, veredicto: str, outcome: str = "emitir", espera: str = RESPONDE):
    return {"pregunta": pregunta, "veredicto": veredicto, "outcome": outcome, "espera": espera}


# ----- el vector ------------------------------------------------------


def test_what_is_not_emitted_cannot_be_a_wrong_answer():
    """C1 cuenta lo que **llega al directivo**. Una ficha equivocada que
    la política frenó no es un error que alguien vaya a leer, y contarla
    haría que mejorar el Verificador empeorara el número."""
    rows = [
        _row("a", LICENCIA_EQUIVOCADA, outcome="emitir"),
        _row("b", LICENCIA_EQUIVOCADA, outcome="abstener_y_derivar"),
    ]
    got = scored(rows)
    assert (got.emitted, got.wrong) == (1, 1)


def test_the_hard_constraint_counts_answering_instead_of_asking_too():
    """**Las dos clases, y esto es el hallazgo que la regla destapó.**

    Yo venía contando «licencias equivocadas» —3 de 51— y dejaba afuera
    las que **contestan sin preguntar**, que son otra respuesta afirmada
    que el directivo no puede usar: la ficha sale de una de las dos
    licencias, elegida sola (`scoring.ANSWERED_ANYWAY`). Con las dos, C1
    es 5 y no 3. Si alguien restringe C1 a una sola clase, esto muere.
    """
    rows = [
        _row("a", LICENCIA_EQUIVOCADA),
        _row("b", NO_PREGUNTA, espera=PREGUNTA),
        _row("c", PASA),
    ]
    assert scored(rows).wrong == 2


def test_a_conversation_that_was_never_asked_is_not_scored_as_one():
    """O2 va sobre los casos que **esperan** una pregunta, y no sobre los
    que terminaron preguntando: si el denominador fuera lo que el sistema
    hizo, preguntar de más mejoraría la métrica."""
    rows = [
        _row("a", PASA, outcome="pedir_dato", espera=PREGUNTA),
        _row("b", PASA, outcome="pedir_dato", espera=RESPONDE),
    ]
    got = scored(rows)
    assert (got.conversations, got.asked_well) == (1, 1)


def test_precision_of_a_run_that_emits_nothing_is_not_zero():
    """`None` y no 0: no afirmó nada, así que la pregunta «de lo que
    afirma, cuánto está bien» no se puede hacer."""
    assert scored([_row("a", NO_RESPONDE, outcome="abstener_y_derivar")]).precision is None


def test_the_outcome_counts_whether_it_arrives_as_the_enum_or_as_text():
    """El arnés puntúa **en memoria** y el archivo se lee **de disco**.

    En memoria `outcome` es `policies.gate.Outcome`, que hoy es un
    `StrEnum` y por eso compara igual a `"emitir"`; en disco es la cadena
    que `json` dejó. Si alguien lo convierte en un `Enum` común, el
    vector que el arnés imprime se va a **cero emitidas** en silencio
    mientras el de `scripts/decide.py` sigue bien — dos números distintos
    del mismo dato. Esto fija la dependencia en vez de confiar en ella.
    """
    from policies.gate import Outcome

    como_enum = _row("a", PASA, outcome=Outcome.EMIT)
    como_texto = _row("a", PASA, outcome="emitir")
    assert scored([como_enum]).emitted == scored([como_texto]).emitted == 1


# ----- la regla -------------------------------------------------------


def _pair(before: list[dict], after: list[dict]):
    return decides(before, after)


def test_more_wrong_answers_is_rejected_even_when_it_solves_more():
    """La restricción dura **no se compensa**. Es el caso de HyDE: traía
    recall y subía las licencias equivocadas de 5 a 7, y un promedio
    ponderado lo habría aceptado."""
    before = [_row("a", PASA), _row("b", NO_RESPONDE, outcome="abstener_y_derivar")]
    after = [_row("a", PASA), _row("b", LICENCIA_EQUIVOCADA)]
    got = _pair(before, after)
    assert got.verdict == REJECTED
    assert "restricción dura" in got.because


def test_the_same_constraint_and_one_more_solved_is_accepted():
    """El caso de `chooses`: C1 queda igual y O1 sube."""
    before = [_row("a", NO_RESPONDE, outcome="abstener_y_derivar"), _row("b", PASA)]
    after = [_row("a", PASA), _row("b", PASA)]
    got = _pair(before, after)
    assert got.verdict == ACCEPTED
    assert "O1 va 1 → 2" in got.because


def test_fewer_solved_is_rejected_even_with_the_constraint_intact():
    before = [_row("a", PASA), _row("b", PASA)]
    after = [_row("a", PASA), _row("b", NO_RESPONDE, outcome="abstener_y_derivar")]
    assert _pair(before, after).verdict == REJECTED


def test_a_tie_in_the_first_two_levels_is_broken_by_conversations():
    """El tercer nivel se lee **sólo** si los dos primeros empatan.

    `[!]` **Y el primer test que escribí para esto pasaba por el nivel
    de arriba.** Mejoraba una conversación y nada más, pero O2 está
    **dentro** de O1 —una conversación bien resuelta es un caso que
    termina bien— así que O1 también subía y la regla decidía en el
    segundo nivel. El tercero sólo se alcanza con un canje que compensa:
    una conversación que se gana y una respuesta que se pierde. Es
    estrecho a propósito, y había que construirlo para verlo.
    """
    before = [
        _row("a", NO_PREGUNTA, outcome="abstener_y_derivar", espera=PREGUNTA),
        _row("b", PASA),
    ]
    after = [
        _row("a", PASA, outcome="pedir_dato", espera=PREGUNTA),
        _row("b", NO_RESPONDE, outcome="abstener_y_derivar"),
    ]
    got = _pair(before, after)
    assert (got.before.right, got.after.right) == (1, 1)
    assert got.verdict == ACCEPTED
    assert "desempata O2" in got.because


def test_a_change_that_moves_nothing_is_not_accepted():
    """Y no es aceptado: es **sin efecto medible**. Aceptar en silencio lo
    que no mueve nada es cómo se acumula código que nadie puede
    justificar después."""
    rows = [_row("a", PASA), _row("b", NO_RESPONDE, outcome="abstener_y_derivar")]
    got = _pair(rows, [dict(row) for row in rows])
    assert got.verdict == NEUTRAL


def test_comparing_runs_of_different_sets_breaks():
    """Dos sets no son un canje. Es §M50 un nivel más arriba: el número
    movió porque cambió el instrumento y no el sistema."""
    before = [_row("a", PASA)]
    after = [_row("a", PASA), _row("b", PASA)]
    with pytest.raises(ValueError, match="mismo set"):
        _pair(before, after)


def test_the_same_questions_in_another_order_are_another_set():
    """Y el orden cuenta, porque las filas se comparan posición por
    posición cuando el informe muestra el diff caso por caso."""
    before = [_row("a", PASA), _row("b", PASA)]
    with pytest.raises(ValueError, match="mismo set"):
        _pair(before, list(reversed(before)))


# ----- Pareto ---------------------------------------------------------


def _vector(wrong: int, right: int, asked_well: int, unabstained: int = 0) -> Scored:
    return Scored(
        cases=51, emitted=26, wrong=wrong, right=right, conversations=6,
        asked_well=asked_well, unabstained=unabstained,
    )


def test_better_in_everything_dominates():
    assert dominates(_vector(4, 25, 3), _vector(5, 24, 2))


def test_equal_in_everything_does_not_dominate():
    """Dominar pide ser mejor **en algo**: un empate no es una mejora."""
    assert not dominates(_vector(5, 24, 2), _vector(5, 24, 2))


def test_a_real_trade_off_dominates_in_no_direction():
    """El caso que el informe tiene que mostrar en vez de elegir: una
    resuelve más y la otra se equivoca menos."""
    mas_respuestas, menos_errores = _vector(6, 26, 2), _vector(4, 24, 2)
    assert not dominates(mas_respuestas, menos_errores)
    assert not dominates(menos_errores, mas_respuestas)


def test_breaking_an_abstention_is_a_dimension_of_the_front():
    """`[!]` **El frente se calculaba sobre un vector al que le faltaba
    la dimensión que la regla llama más importante.**

    `dominates` leía `wrong`, `right` y `asked_well`, y `decides` trataba
    `unabstained` como restricción dura. Sobre las dos corridas reales de
    §M75 las dos funciones del mismo archivo se contradecían:
    `dominates(ahora, antes)` daba `True` mientras `decides` devolvía
    `RECHAZA`, así que `scripts/decide.py` no imprimía su nota al pie y
    el informe habría mostrado un ganador limpio sobre un cambio que
    rompe una abstención.

    Es §M68 otra vez y del otro lado: allá el criterio correcto estaba en
    el archivo y no decidía; acá decide y el frente no lo ve.
    """
    rompe_y_resuelve = _vector(4, 41, 5, unabstained=1)
    abstiene_y_resuelve_menos = _vector(4, 39, 5, unabstained=0)
    assert not dominates(rompe_y_resuelve, abstiene_y_resuelve_menos)
    assert not dominates(abstiene_y_resuelve_menos, rompe_y_resuelve)


def test_breaking_an_abstention_for_nothing_is_dominated():
    """El control, y lo que mantiene la dimensión con filo: romper una
    abstención **sin** ganar nada sí está ordenado, y para peor."""
    rompe = _vector(4, 39, 5, unabstained=1)
    intacta = _vector(4, 39, 5, unabstained=0)
    assert dominates(intacta, rompe)
    assert not dominates(rompe, intacta)


# ----- y el número del docstring, contra la corrida real ---------------


def test_the_committed_run_scores_what_the_module_documents():
    """El número que el docstring afirma, leído del archivo.

    Es la guarda contra el modo de falla de este repo: una medición
    citada en prosa que el archivo ya no sostiene (§M18 lo pagó). Si la
    corrida se rehace y el vector cambia, esto se pone rojo y el
    docstring se actualiza con él.
    """
    if not RUN.exists():
        pytest.skip("no hay corrida — correr `make check-handwritten`")
    got = scored(read(RUN))
    assert (got.cases, got.emitted, got.wrong, got.right) == (60, 31, 4, 41)
    assert (got.asked_well, got.conversations) == (5, 6)


def test_the_other_side_of_the_front_is_committed_too():
    """`[!]` **La mitad «antes» del canje de §M75 no tenía archivo.**

    `RUN` ata el brazo con facetas y nada ataba el otro, así que el
    vector `28 · C1 4 · O1 39` que §M75 compara salía de una corrida en
    `/tmp` que no quedó. Media comparación verificable es una
    comparación que no se puede verificar: lo que §M52 instauró es que
    el número viva en el archivo, no en la prosa.
    """
    if not BASE_RUN.exists():
        pytest.skip("no hay corrida base — correr `FACETS=0 make check-handwritten`")
    got = scored(read(BASE_RUN))
    assert (got.cases, got.emitted, got.wrong, got.right) == (60, 28, 4, 39)
    assert (got.asked_well, got.conversations) == (5, 6)


def test_the_committed_pair_is_the_trade_that_m75_declares():
    """Y la decisión entera, reproducida de los dos archivos.

    Es la guarda que cierra §M75: que el canje sea **real** —ninguna
    domina— y que la regla diga que no lo ordena. Si alguien cambia la
    regla, el sistema o cualquiera de las dos corridas y el veredicto
    deja de ser ése, la declaración de §M75 pasa a afirmar algo que el
    repositorio no sostiene, y esto se pone rojo.
    """
    if not (RUN.exists() and BASE_RUN.exists()):
        pytest.skip("falta alguna de las dos corridas")
    decision = decides(read(BASE_RUN), read(RUN))
    assert decision.verdict == UNORDERED
    assert (decision.before.unabstained, decision.after.unabstained) == (0, 1)
    assert not dominates(decision.after, decision.before)
    assert not dominates(decision.before, decision.after)


def test_what_the_facets_arm_costs_is_read_from_the_two_files():
    """`[!]` **El costo se citó tres veces distinto y ninguna cifra tenía
    archivo.**

    «Consulta entera» pasó por 4,06 s, 1,20 s y 1,48 s en tres rondas.
    Dos cosas la hacían imposible de fijar: `segundos` **no** es la
    consulta entera —`telemetry.spent` suma el reloj de las llamadas al
    modelo **no cacheadas**, sin recuperación, reordenador ni clausura— y
    el reloj de la consulta entera, que `handwritten.ran` sí mide, no se
    guarda en la fila.

    Lo que no se mueve ni con la máquina ni con la caché son las
    **llamadas**, y están en las dos filas. Así que el costo se cita de
    acá: el brazo agrega 52 sitios de llamada y, con la caché caliente,
    **cero generaciones** — 72 reales contra 71.
    """
    if not (RUN.exists() and BASE_RUN.exists()):
        pytest.skip("falta alguna de las dos corridas")

    def costo(filas: list[dict]) -> tuple[int, int]:
        llamadas = sum(row["llamadas"] for row in filas)
        return llamadas, llamadas - sum(row["cacheadas"] for row in filas)

    assert costo(read(BASE_RUN)) == (131, 72)
    assert costo(read(RUN)) == (183, 71)


# ----- el canje que el proyecto eligió dos veces -----------------------


def _corrida(n: int, emite: int, c1: int, o1: int) -> list[dict]:
    """Filas que dan exactamente ese vector, para poder probar la regla
    sobre los puntos de operación que el repo publica."""
    aciertan_emitiendo = emite - c1
    # Guarda y no comentario: con `o1 < emite - c1` la multiplicación da
    # una lista vacía y el helper devolvía **otro vector** que el pedido,
    # en silencio. La primera versión de estos tests cayó justo ahí y
    # afirmaba un canje de 6 por 6 sobre uno de 6 por 2.
    assert o1 >= aciertan_emitiendo, (
        f"un vector imposible: {o1} aciertos con {aciertan_emitiendo} emitidos y bien"
    )
    filas = (
        [{"outcome": EMITS, "veredicto": "NO"}] * c1
        + [{"outcome": EMITS, "veredicto": PASA}] * aciertan_emitiendo
        + [{"outcome": "REFERS", "veredicto": PASA}] * (o1 - aciertan_emitiendo)
    )
    filas += [{"outcome": "REFERS", "veredicto": "NO"}] * (n - len(filas))
    hecho = [{**f, "pregunta": f"q{i}", "espera": "responde"} for i, f in enumerate(filas)]
    assert (len(hecho), sum(1 for f in hecho if f["outcome"] == EMITS)) == (n, emite)
    return hecho


def test_the_rule_accepts_the_two_operating_points_the_project_chose():
    """`[!]` **Los rechazaba a los dos, y los dos están prendidos.**

    La rama de O1 era `ACCEPTED if now.right > was.right else REJECTED`,
    así que cualquier caída de O1 rechazaba por grande que fuera la mejora
    de C1 — y el motivo impreso se contradecía solo: «C1 no empeora
    (8 → 4)… RECHAZA». Son `verifier: bool = True` (`api.py:303`) y
    `RERANKER_DECIDES = True` (`hybrid.py:122`), el primero descrito en su
    propio archivo como «el mejor canje medido del proyecto».
    """
    verificador = decides(_corrida(100, 37, 8, 29), _corrida(100, 32, 4, 28))
    assert verificador.verdict == ACCEPTED, verificador.because
    reordenador = decides(_corrida(100, 72, 15, 57), _corrida(100, 60, 8, 52))
    assert reordenador.verdict == ACCEPTED, reordenador.because


def test_an_even_trade_is_not_good_enough():
    """La desigualdad es **estricta** porque §M37 rechazó exactamente el
    empate: seis correctas al precio de seis equivocadas. Con `>=` ese
    cambio se habría aceptado y el reordenador estaría opinando."""
    parejo = decides(_corrida(100, 40, 12, 30), _corrida(100, 28, 6, 24))
    assert parejo.verdict == REJECTED, parejo.because
    assert "no alcanza" in parejo.because


def test_lowering_the_hard_constraint_alone_is_accepted_and_not_called_neutral():
    """Un cambio cuyo único efecto es bajar C1 salía «sin efecto medible»,
    que es lo contrario de lo que es: C1 es **la** restricción."""
    solo_c1 = decides(_corrida(100, 37, 8, 29), _corrida(100, 36, 7, 29))
    assert solo_c1.verdict == ACCEPTED, solo_c1.because
    # Y lo dice como lo que es. Sin la rama propia el veredicto sale
    # igual —`evitadas > perdidas` con `perdidas = 0` ya es verdadero—
    # pero el motivo diría «al precio de **−1** correctas», que es un
    # sinsentido impreso en el informe. Lo cazó mutar: sacar la rama no
    # rompía nada hasta que este `assert` miró el texto.
    assert "sin costo" in solo_c1.because
    assert "-1" not in solo_c1.because


# ----- C1 deja de ser un escalar ---------------------------------------


def _fila(veredicto, outcome="emitir", espera="responde"):
    return {"veredicto": veredicto, "outcome": outcome, "espera": espera,
            "pregunta": "x", "licencia": None, "dias": None}


def test_c1_counts_the_broken_abstentions_apart():
    """`[!]` **C1 era un escalar y un canje adentro suyo era invisible.**

    Medido: al prender las facetas, C1 quedó en 4 y sin embargo una
    `LICENCIA EQUIVOCADA` —una pregunta del dominio contestada con la
    hoja que no es— se cambió por un `NO ABSTIENE` —una pregunta **fuera
    de alcance** contestada con una ficha completa—. La regla no podía
    verlo porque los dos suman a `wrong`.

    No son el mismo error para quien lee: la licencia equivocada es sobre
    algo que el Manual cubre y el directivo puede notar; la abstención
    rota es una ficha citada sobre algo que el sistema no debería tocar,
    y no le da ninguna señal. §M53 llama a la abstención «la propiedad de
    seguridad más citada del sistema».
    """
    from evaluation.objectives import scored

    got = scored([
        _fila("LICENCIA EQUIVOCADA"),
        _fila("NO ABSTIENE", espera="abstiene"),
        _fila("pasa"),
    ])
    assert got.wrong == 2, "el total sigue siendo el que era"
    assert got.unabstained == 1
    assert got.misread == 1, "y las dos clases se cuentan aparte"


def test_an_abstention_that_held_is_not_counted_as_broken():
    """El control: una pregunta fuera de alcance que **no** se contesta
    no suma a ninguna de las dos clases."""
    from evaluation.objectives import scored

    got = scored([_fila("pasa", outcome="abstener_y_derivar", espera="abstiene")])
    assert (got.wrong, got.unabstained, got.misread) == (0, 0, 0)


def test_breaking_an_abstention_is_rejected_even_with_c1_flat():
    """La regla nueva: romper una abstención rechaza aunque C1 no suba.

    Es exactamente el canje que las facetas produjeron, y el que la regla
    vieja aceptaba sin verlo.
    """
    from evaluation.objectives import REJECTED, decides

    antes = [_fila("LICENCIA EQUIVOCADA"), _fila("pasa"),
             _fila("pasa", outcome="abstener_y_derivar", espera="abstiene")]
    despues = [_fila("pasa"), _fila("pasa"),
               _fila("NO ABSTIENE", espera="abstiene")]
    decision = decides(antes, despues)
    assert decision.verdict == REJECTED
    assert "abstención" in decision.because or "abstenciones" in decision.because


def test_a_real_trade_against_an_abstention_is_not_called_a_rejection():
    """`[!]` **Una restricción dura que se negocia la primera vez que se
    activa no es una restricción dura: es un objetivo más, sin decirlo.**

    `unabstained` entró como compuerta y disparó por primera vez con las
    facetas, y la respuesta fue prenderlas igual con un argumento en
    prosa. O la garantía es dura —y entonces manda— o es una dimensión
    —y entonces el instrumento tiene que decir que **no ordena**, que es
    lo que Teoría 7 llama frente de Pareto y lo que el docstring de
    `dominates` ya exigía: «el informe tiene que mostrar las dos y
    nombrar la regla que eligió, en vez de presentar un ganador».

    `RECHAZA` confundía dos cosas: «esto es peor» y «esto es un canje
    real que no sé ordenar». Lo segundo no se puede resolver inventando
    el peso: el de C1 contra O1 salió de **cuatro** decisiones medidas
    (`objectives.py`), y de éste hay **una** observación.
    """
    from evaluation.objectives import UNORDERED, decides

    # La forma exacta de §M75: una licencia equivocada se arregla y una
    # abstención se rompe, así que **C1 no se mueve** y O1 sube.
    antes = [_fila("LICENCIA EQUIVOCADA"), _fila("NO RESPONDE", outcome="pedir_dato"),
             _fila("pasa", outcome="abstener_y_derivar", espera="abstiene")]
    despues = [_fila("pasa"), _fila("pasa"),
               _fila("NO ABSTIENE", espera="abstiene")]
    decision = decides(antes, despues)
    assert decision.verdict == UNORDERED
    assert decision.after.unabstained > decision.before.unabstained
    assert decision.after.right > decision.before.right, "y gana algo a cambio"
    assert "ninguna domina" in decision.because, decision.because
    # Y el motivo **nombra lo que gana de un lado y lo que rompe del
    # otro**, porque de eso se trata declarar la elección en vez de
    # calcularla.
    assert "abstención" in decision.because and "O1" in decision.because


def test_a_change_that_touches_no_abstention_decides_as_before():
    """Y donde las abstenciones no se mueven, la regla decide como
    siempre: esto agrega un nivel, no reescribe los que había."""
    from evaluation.objectives import ACCEPTED, decides

    antes = [_fila("LICENCIA EQUIVOCADA"), _fila("NO RESPONDE", outcome="pedir_dato")]
    despues = [_fila("LICENCIA EQUIVOCADA"), _fila("pasa")]
    decision = decides(antes, despues)
    assert decision.verdict == ACCEPTED
