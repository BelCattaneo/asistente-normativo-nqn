"""La regla con la que se acepta o se rechaza un cambio.

**Por qué existe.** Cada cambio de esta semana se decidió con un criterio
que apareció *junto con* el número:

    chooses       +2 en las 51 · −1 en los 100   «gana el set que mide la tarea»
    HyDE          +23 de R@20 en `nota` · −11 de precisión   «la precisión manda»
    reordenador   peor por posición · mejor por fichas erradas (§M19 lo dio vuelta)

Los tres canjes son reales y las tres decisiones las sigo creyendo. El
problema es el orden: elegir el criterio después de ver el resultado es
la regla 6 del método —*escribir qué esperás antes de correr*— violada un
nivel más arriba, en la decisión en vez de en la medición.

**Lo que la materia prescribe.** Teoría 7, entre las buenas prácticas
para validar políticas: *«define métricas canónicas, normaliza, fija
lexicografía , y usa constraints para garantías duras»*, y distingue
**escalarización** —sumar todo en un número— de **frente de Pareto**, que
es mostrar lo que no se puede ordenar. Un solo número ponderado acá
sería peor que nada: la ponderación la elegiría yo, que es el mismo
problema movido de lugar.

**La regla, escrita una vez.** Un cambio se acepta si la restricción dura
no empeora; entre los que pasan, gana el que más casos resuelve; si
empatan, el que resuelve más conversaciones.

    C1  restricción dura   respuestas **emitidas** que están mal
    O1                     casos que terminan bien
    O2                     conversaciones que terminan bien

**Y una cuarta dimensión adentro de C1**: `unabstained`, las preguntas
fuera de alcance que el sistema contesta igual. Se mira antes que el
total porque un canje adentro de C1 —una licencia equivocada por una
abstención rota— deja el total quieto, y la regla lo aceptaba sin verlo.

`[!]` **Entró como restricción dura y no podía serlo.** La primera vez
que disparó, el cambio que la activó se prendió igual con un argumento
en prosa, y una garantía que se negocia la primera vez que se activa no
es una garantía: es un objetivo más, sin decirlo. Peor: `dominates` no
leía la dimensión, así que sobre ese mismo par de corridas las dos
funciones de este archivo se contradecían —el frente decía que la nueva
**domina** y la regla decía `RECHAZA`—.

Resuelto como Teoría 7 prescribe y no aflojando el umbral: `unabstained`
es una dimensión del frente, y donde ninguna corrida domina la regla
devuelve `UNORDERED` en vez de `RECHAZA`. El canje queda nombrado y la
elección **declarada**, que es lo que `dominates` pedía desde su
docstring. Lo que no se hace es inventarle el peso: el de C1 contra O1
salió de cuatro decisiones medidas, y de éste hay una sola observación.

**O2 está dentro de O1**, así que el tercer nivel se alcanza sólo con un
canje que compensa: una conversación que se gana y una respuesta que se
pierde. Es estrecho a propósito —si gana una conversación y nada más, O1
ya subió y se decide arriba—, y dice qué preferimos cuando el canje
existe: preguntar bien antes que contestar uno más.

`[m]` **El punto de partida, medido sobre `runs/handwritten.jsonl`**:

    60 casos · emite 31 · C1 = 4 · O1 = 41 · O2 = 5 de 6 · precisión 87%

`[m]` **El `O1 = 41` tiene tres pasos**: fundar cada hoja en el artículo que
la concede llevó 36 → 38 (§M60), preguntar en vez de derivar cuando la ficha
es de otra licencia llevó 38 → 39 (§M64) —con `C1` intocable por
construcción, un `ASK` no emite— y las facetas del título llevaron 39 → 41,
con `C1` quieto en 4. Del primero: la regla aceptó +2 con C1 quieto en 4. El test
apareado da gana 3 · pierde 1, **p = 0,625**, que con cuatro discordantes
es lo más que se puede decir —el `p` más chico alcanzable con cuatro es
0,125— así que el cambio se acepta y la generalización queda declarada
como lo que es.

`[!]` **Y C1 creció dos veces, las dos por mirar mejor y no por empeorar
el sistema.** Yo contaba **3**: las licencias equivocadas. Con las que
**contestan sin preguntar** —otra respuesta afirmada que el directivo no
puede usar, y `scoring.ANSWERED_ANYWAY` ya decía por qué— son **5**. Y
cuando el set empezó a preguntar cosas **fuera de alcance**, aparecieron
**3 más** que ningún instrumento anterior podía ver: el sistema contesta
«¿cómo rindo el concurso de director?» con `LICENCIA PARA RENDIR EXAMEN`.
**C1 = 8.** Las tres cifras describen el mismo sistema; la que cambió fue
la pregunta.

`[m]` **Y bajó a 7 con el primer cambio que esta regla aceptó**: pedir la
situación de revista cuando las hojas se parten por ella (§M56). La
predicción escrita antes de correr era O1 30→31 y C1 8→7, y dio eso.

**Lo que esta regla no hace.** No convierte dos sets en uno: comparar una
corrida de 51 contra otra de 60 no significa nada, así que `decides`
**rompe** si las dos corridas no cubren las mismas preguntas. Y no tiene
un cuarto nivel para la completitud de la ficha (Context Recall): el
arnés a mano todavía no la emite, y un nivel declarado sin valor es un
supuesto sin guarda. Entra cuando `rubric.parts_of` esté cableado ahí.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from evaluation.real_cases import ABSTIENE, NO_ABSTIENE, PASA, PREGUNTA

#: El desenlace en que el sistema **afirma algo**. Lo que no emite no
#: puede estar mal para quien pregunta: es el mismo condicionamiento que
#: `scoring.Tally` aplica a la precisión y `rubric` a Context Recall.
EMITS = "emitir"

ACCEPTED = "acepta"
REJECTED = "RECHAZA"
NEUTRAL = "sin efecto medible"

#: El canje es real y la regla **no lo ordena**: ninguna de las dos
#: corridas domina a la otra y no hay tasa medida para pesar la
#: diferencia.
#:
#: `[!]` **Existe porque `RECHAZA` confundía dos cosas.** Decir «esto es
#: peor» y decir «esto es un canje que no sé ordenar» no es lo mismo, y
#: mientras fueron el mismo veredicto la única salida para el segundo era
#: pasar la regla por arriba en prosa. Una restricción dura que se
#: negocia la primera vez que se activa no es una restricción dura: es un
#: objetivo más, sin decirlo.
#:
#: Es lo que Teoría 7 llama **frente de Pareto** —mostrar lo que no se
#: puede ordenar, contra escalarizar— y lo que el docstring de
#: `dominates` ya pedía: «el informe tiene que mostrar las dos y nombrar
#: la regla que eligió, en vez de presentar un ganador».
#:
#: **No es una vía de escape.** Sólo sale donde ninguna domina. Romper
#: una abstención sin ganar nada queda dominado y sigue siendo `RECHAZA`.
UNORDERED = "NO ORDENA"


@dataclass(frozen=True)
class Scored:
    """El vector canónico de una corrida. Tres números y su población."""

    cases: int
    emitted: int
    wrong: int
    right: int
    conversations: int
    asked_well: int
    #: Las dos clases de `wrong`, que suman `wrong` y se miran aparte.
    #:
    #: `[!]` **C1 era un escalar y un canje adentro suyo era invisible.**
    #: Al prender las facetas quedó en 4 y sin embargo una licencia
    #: equivocada se cambió por una abstención rota, que no es el mismo
    #: error: la primera es una pregunta del dominio contestada con la
    #: hoja que no es, y el directivo la puede notar; la segunda es una
    #: ficha completa y citada sobre algo **fuera de alcance**, y no le
    #: da ninguna señal. §M53 llama a la abstención «la propiedad de
    #: seguridad más citada del sistema».
    unabstained: int = 0
    misread: int = 0

    @property
    def precision(self) -> float | None:
        """De lo que afirma, cuánto está bien. `None` si no afirmó nada:
        no es precisión cero, es que la pregunta no se puede hacer."""
        return (self.emitted - self.wrong) / self.emitted if self.emitted else None

    @property
    def solved(self) -> float:
        return self.right / self.cases if self.cases else 0.0

    def __str__(self) -> str:
        precision = f"{self.precision:.0%}" if self.precision is not None else "—"
        return (
            f"{self.cases} casos · emite {self.emitted} · C1 {self.wrong}"
            f" · O1 {self.right} · O2 {self.asked_well} de {self.conversations}"
            f" · precisión {precision}"
        )


def scored(rows: list[dict]) -> Scored:
    """El vector de una corrida del arnés a mano.

    Lee `veredicto` y `outcome`, que son lo que el arnés ya escribe: esto
    no vuelve a puntuar nada —puntuar vive en `real_cases.check`— sino
    que **agrupa** por lo que la regla necesita.
    """
    emitted = [row for row in rows if row["outcome"] == EMITS]
    conversations = [row for row in rows if row["espera"] == PREGUNTA]
    fallidas = [row for row in emitted if row["veredicto"] != PASA]
    rotas = [row for row in fallidas
             if row["veredicto"] == NO_ABSTIENE or row["espera"] == ABSTIENE]
    return Scored(
        cases=len(rows),
        emitted=len(emitted),
        wrong=len(fallidas),
        right=sum(1 for row in rows if row["veredicto"] == PASA),
        conversations=len(conversations),
        asked_well=sum(1 for row in conversations if row["veredicto"] == PASA),
        unabstained=len(rotas),
        misread=len(fallidas) - len(rotas),
    )


def read(path: Path) -> list[dict]:
    """Las filas de una corrida guardada."""
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


@dataclass(frozen=True)
class Decision:
    """Qué dice la regla, y por qué. El `because` va al informe."""

    verdict: str
    because: str
    before: Scored
    after: Scored


def dominates(after: Scored, before: Scored) -> bool:
    """Si `after` es mejor o igual en todo y mejor en algo.

    Es la pregunta de Pareto, y existe para poder **decir que no**: donde
    ninguna de las dos domina, el informe tiene que mostrar las dos y
    nombrar la regla que eligió, en vez de presentar un ganador.

    `[!]` **Le faltaba `unabstained`, que es la dimensión que la regla
    llama más importante.** Medido sobre las dos corridas de §M75, las
    dos funciones de este archivo se contradecían: `dominates(ahora,
    antes)` daba `True` mientras `decides` devolvía `RECHAZA`. O sea que
    el frente se calculaba sobre un vector incompleto y
    `scripts/decide.py` no imprimía su nota al pie, así que el informe
    habría mostrado un ganador limpio sobre un cambio que **rompe una
    abstención**.

    Es §M68 otra vez y espejado: allá el criterio correcto estaba en el
    archivo y no decidía; acá decidía y el frente no lo veía.
    """
    at_least = (
        after.wrong <= before.wrong
        and after.unabstained <= before.unabstained
        and after.right >= before.right
        and after.asked_well >= before.asked_well
    )
    return at_least and (
        after.wrong < before.wrong
        or after.unabstained < before.unabstained
        or after.right > before.right
        or after.asked_well > before.asked_well
    )


def decides(before: list[dict], after: list[dict]) -> Decision:
    """La regla lexicográfica sobre dos corridas del **mismo** set.

    Rompe si las dos no cubren las mismas preguntas: un cambio medido
    contra otro set no es un canje, es dos números sin relación — y es
    justo el error que §M50 encontró un nivel más abajo.
    """
    asked_before = [row["pregunta"] for row in before]
    asked_after = [row["pregunta"] for row in after]
    if asked_before != asked_after:
        raise ValueError(
            f"las dos corridas no cubren el mismo set: {len(asked_before)} preguntas "
            f"contra {len(asked_after)}, y la regla sólo compara dentro de un set"
        )
    was, now = scored(before), scored(after)
    # **Primero las abstenciones, y antes del total.** Un canje adentro de
    # C1 —una licencia equivocada por una abstención rota— deja el total
    # quieto y la regla lo aceptaba sin verlo. Contestar una pregunta
    # fuera de alcance con una ficha completa es peor que errarle a la
    # licencia de una que sí lo está, porque el directivo no tiene de
    # dónde sospechar.
    if now.unabstained > was.unabstained:
        # **Y acá se separa «es peor» de «no lo sé ordenar».** Si la
        # corrida vieja domina —rompe una abstención y no gana nada a
        # cambio— eso está ordenado y se rechaza. Si ninguna domina, el
        # canje es real y la regla **no lo ordena**: decir `RECHAZA` ahí
        # era afirmar un orden que no existe, y la única salida que
        # dejaba era pasarla por arriba en prosa.
        #
        # Lo que **no** se hace es inventar el peso. El de C1 contra O1
        # salió de cuatro decisiones medidas, enumeradas más abajo; de
        # éste hay una sola observación, y una tasa elegida con un punto
        # es la ponderación que me elijo yo — exactamente lo que el
        # encabezado de este archivo dice que sería peor que nada.
        if dominates(was, now):
            return Decision(
                REJECTED,
                f"se rompe una abstención y no se gana nada a cambio: "
                f"{was.unabstained} preguntas fuera de alcance contestadas pasan a "
                f"{now.unabstained}, aunque C1 quede en {now.wrong}",
                was,
                now,
            )
        return Decision(
            UNORDERED,
            f"se rompe una abstención "
            f"({was.unabstained} → {now.unabstained} preguntas fuera de alcance "
            f"contestadas) y a cambio O1 va {was.right} → {now.right} con C1 en "
            f"{now.wrong} — ninguna domina a la otra y no hay tasa medida para "
            f"pesarlas, así que la elección se declara y no se calcula",
            was,
            now,
        )
    if now.wrong > was.wrong:
        return Decision(
            REJECTED,
            f"la restricción dura empeora: {was.wrong} respuestas emitidas y mal "
            f"pasan a {now.wrong}",
            was,
            now,
        )
    # `[!]` **El canje que la regla no podía expresar, y que el proyecto
    # eligió dos veces.** Acá decía `ACCEPTED if now.right > was.right
    # else REJECTED`, o sea que **cualquier** caída de O1 rechazaba por
    # grande que fuera la mejora de C1. Corrida sobre los dos puntos de
    # operación que el repo publica, los rechazaba a los dos:
    #
    #     Verificador apagado → prendido   C1 8 → 4 · O1 29 → 28   RECHAZA
    #     reordenador opina → decide       C1 15 → 8 · O1 57 → 52  RECHAZA
    #
    # y los dos están **prendidos** (`api.py:303`, `hybrid.py:122`), el
    # primero descrito en su propio archivo como «el mejor canje medido
    # del proyecto». El motivo que imprimía se contradecía solo: «C1 no
    # empeora (8 → 4)… RECHAZA».
    #
    # La tasa no hay que inventarla, está medida cuatro veces:
    #
    #     Verificador prendido      −4 equivocadas, −1 correcta   aceptado
    #     reordenador decidiendo    −7 equivocadas, −5 correctas  aceptado
    #     §M37, seis por seis       +6 equivocadas, +6 correctas  rechazado
    #     CONSIDERED top=10         +14 equivocadas, +6 correctas rechazado
    #
    # Una sola desigualdad las reproduce las cuatro: **una respuesta
    # equivocada pesa más que una correcta**, así que un canje se acepta
    # sólo si evita **estrictamente más** equivocadas que las correctas
    # que cuesta. Estricta y no `>=`: el 6 por 6 de §M37 se rechazó, y era
    # exactamente el empate.
    #
    # Por qué así y no subiendo C1 a decisor por encima de O1: eso
    # aceptaría bajar C1 en uno a costa de veinte correctas, que es el
    # mismo defecto espejado. Lo que el proyecto reveló no es que C1 mande
    # sino que **pesa más**, y una desigualdad lo dice y un orden no.
    if now.wrong < was.wrong:
        evitadas, perdidas = was.wrong - now.wrong, was.right - now.right
        if perdidas <= 0:
            # Baja la restricción dura y no cuesta nada: no hay canje que
            # pesar. Salía «sin efecto medible» cuando O1 empataba, que es
            # lo contrario de lo que es — C1 **es** la restricción.
            return Decision(
                ACCEPTED,
                f"la restricción dura mejora sin costo: {was.wrong} → {now.wrong} "
                f"respuestas emitidas y mal, con O1 {was.right} → {now.right}",
                was,
                now,
            )
        acepta = evitadas > perdidas
        return Decision(
            ACCEPTED if acepta else REJECTED,
            f"canje: evita {evitadas} respuestas emitidas y mal al precio de "
            f"{perdidas} correctas — "
            + (
                "una equivocada pesa más que una correcta, así que se acepta"
                if acepta
                else "no alcanza: evita menos de las que cuesta, o empata"
            ),
            was,
            now,
        )
    if now.right != was.right:
        verdict = ACCEPTED if now.right > was.right else REJECTED
        signo = "+" if now.right > was.right else ""
        return Decision(
            verdict,
            f"C1 no empeora ({was.wrong} → {now.wrong}) y O1 va "
            f"{was.right} → {now.right} ({signo}{now.right - was.right})",
            was,
            now,
        )
    if now.asked_well != was.asked_well:
        verdict = ACCEPTED if now.asked_well > was.asked_well else REJECTED
        return Decision(
            verdict,
            f"O1 empata en {was.right} y desempata O2: "
            f"{was.asked_well} → {now.asked_well} conversaciones",
            was,
            now,
        )
    return Decision(
        NEUTRAL,
        f"los tres niveles empatan (C1 {was.wrong} · O1 {was.right} · "
        f"O2 {was.asked_well}): el cambio no se puede justificar con esta corrida",
        was,
        now,
    )
