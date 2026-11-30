"""La política: una función pura del estado del caso a una decisión.

Sin LLM. El Verificador produce la **evidencia**; la política decide qué
hacer con ella, y esa separación es la que vuelve auditable al sistema:
las reglas se leen, se versionan en git y se testean sin el modelo.

Tres salidas y no dos, porque el tercer camino importa: `EMIT` la ficha,
`ASK` un dato que cambia la respuesta, o `REFER` —abstenerse y derivar—.
Tlaxcala mide que **53,33% de los usuarios abandona** cuando el sistema
pide aclaraciones, así que `ASK` tiene un costo y no se usa de más.

**El orden es parte de la política.** Las reglas de abstención van
primero y gana la primera que matchea, así que es fail-safe por
construcción: ante la duda no emite. Y si ninguna matchea, la salida es
`REFER` y no `EMIT` — el valor por omisión de un portón tiene que ser
cerrado.

Cada veredicto lleva su motivo, y el motivo es lo que va a la respuesta o
a la derivación: la política no solo decide, **explica**.

Abstenerse **no es ocultar la ficha**. La ficha se muestra siempre, con
los campos resueltos y el artículo de cada uno; el veredicto gobierna si
el sistema *actúa*, no si el directivo puede leer. Por eso una regla que
dispara en el 44% de los casos sigue siendo informativa.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, fields
from enum import StrEnum
from string import Formatter


class Outcome(StrEnum):
    """Las tres salidas, y `REFER` es la de omisión."""

    EMIT = "emitir"
    ASK = "pedir_dato"
    REFER = "abstener_y_derivar"


@dataclass(frozen=True)
class Evidence:
    """Lo que el Verificador midió, que es todo lo que la política mira.

    Campos y no una ficha, porque la política tiene que poder testearse
    sin construir una: son los hechos, ya computados.

    El orden de las señales no es casual y lo fija una medición: la
    **confianza va última** porque en español la separación del
    cross-encoder cae a 0,446 (§M4) y §M22 midió que su puntaje **no
    separa** dentro de dominio de fuera —registro real −2,98 a +0,33
    contra −4,32 a +0,79—. Lo que sí separa es el coseno del brazo denso,
    y por eso `affinity` es un coseno y no un logit.
    """

    #: Si la recuperación llegó al grafo. `False` es una falla distinta de
    #: cualquier otra y necesita su propio motivo: §M24 la midió en **22 de
    #: 99 casos** y la causa es que ningún pasaje de los recuperados es un
    #: nodo —14 volvieron cinco páginas cosechadas, 8 trajeron nombres del
    #: Estatuto, que no tiene nodos—. Sin este campo caía en `sin_norma` y
    #: el motivo decía «la hoja no nombra ninguna norma», que es falso: no
    #: hay hoja.
    entered: bool = True
    #: Cuántas de las 12 columnas quedaron contestadas, y cuántas pedía
    #: la hoja. `Ficha.complete` **no sirve** para esto: es verdadero por
    #: construcción, también para la ficha que no contestó nada (§M24 §E).
    answered: int = 0
    expected: int = 12
    #: Si la entrada llegó a una hoja del Manual. `False` es el camino
    #: «contestar desde la ley»: §M24 midió que **231 de las 284
    #: provisiones** no alcanzan ninguna hoja, y la respuesta correcta ahí
    #: es el texto de la norma con el aviso de que del trámite no se sabe
    #: nada — no un reparo sobre vigencia.
    has_sheet: bool = True
    #: La norma de mayor rango que la hoja nombra, y si el corpus la tiene.
    #: Medido: **46 de 86 hojas** se fundan en una que no está.
    #:
    #: Es la **cita** —«Ley 1974»— y no el id del nodo, porque el motivo
    #: de `norma_ausente` la nombra y un reparo que no dice *cuál* norma
    #: falta se lee como si hablara del artículo que acaba de citar. Nadie
    #: necesitaba el id: la política solo pregunta si hay una y si está.
    governing: str | None = None
    governing_held: bool = True
    #: Soportes que se contradicen — el caso Decreto 1.429/73 contra
    #: Res. 1405/88, que §M17 documenta.
    contradictions: tuple[tuple[str, str], ...] = ()
    #: Campos que faltan **y cambian qué artículo aplica**. Medido: el
    #: escalafón solo decide en 6 de 69 títulos (§M16), así que esto casi
    #: nunca debería tener algo.
    decisive_gaps: tuple[str, ...] = ()
    #: Categorías cuyo trámite cambió de régimen y el corpus no lo refleja.
    superseded: str | None = None
    #: El coseno del mejor pasaje. `None` cuando no se midió.
    affinity: float | None = None
    #: Si la ficha contesta lo que se preguntó, según el Verificador.
    #: `None` es **no se midió** y no «no»: un verificador caído no es un
    #: verificador que rechaza.
    #:
    #: Medido sobre los 99 (§M28): en la forma de pregunta que **es** una
    #: pregunta —`titulo`, 46 de los 57 casos que emiten— caza **2 de 4**
    #: fichas equivocadas y rechaza **0 de 42** correctas, y sube la
    #: precisión de 91,3% a 95,5%. En las otras dos formas, que §M24 midió
    #: como no-preguntas, se equivoca en las dos direcciones.
    answers_the_question: bool | None = None
    #: Si la entrada fue por descarte. §M22 lo midió **inútil como
    #: portón** —cuesta 5 aciertos para quitar 1 errada— así que no hay
    #: regla que lo use, y está acá porque el motivo lo puede nombrar.
    by_elimination: bool = False


#: El piso de afinidad de §M22: las ocho preguntas fuera de dominio que
#: devolvían una ficha completa están todas debajo, y sobre los 99 casos
#: no cuesta uno.
FLOOR = 0.80

#: Cuántas columnas hacen a una ficha que valga emitir. §M22 midió la
#: mediana en 5 de 12 con entrada por provisión y §M23 la subió a 7, así
#: que un umbral alto abstendría sobre casi todo. Tres es el mínimo que
#: distingue una ficha de un título suelto, y es **el único número de este
#: archivo que no sale de una medición**: queda declarado como tal.
ENOUGH_COLUMNS = 3


@dataclass(frozen=True)
class Rule:
    """Una regla declarativa: cuándo, qué sale, por qué, y de qué modo.

    `caveat` dice **dónde va el motivo**: en una abstención el motivo
    *es* la respuesta —«no contesto porque…»— y en una emisión que algo
    califica es una salvedad al lado de la respuesta. Es del dato y no
    del borde porque es la política la que sabe cuál de las dos cosas
    acaba de decir; la redacción solo lo dibuja.
    """

    name: str
    when: Callable[[Evidence], bool]
    outcome: Outcome
    because: str
    caveat: bool = False


@dataclass(frozen=True)
class Verdict:
    """La decisión, con la regla que la tomó y su motivo redactado."""

    outcome: Outcome
    rule: str
    because: str
    evidence: Evidence = field(repr=False, default_factory=Evidence)
    #: Si el motivo califica la respuesta en vez de ocupar su lugar.
    #: **Detrás de `evidence`** y no al lado de `because`, que es donde
    #: se lee mejor: tres lugares construyen el veredicto pasando la
    #: evidencia por posición, y meter un campo en medio los habría roto
    #: en silencio —un `Evidence` es verdadero, así que todos habrían
    #: dicho «esto es una salvedad»—.
    caveat: bool = False

    @property
    def emits(self) -> bool:
        return self.outcome is Outcome.EMIT


#: **Las de abstención primero.** Gana la primera que matchea, así que el
#: orden *es* la política: moverlas cambia el comportamiento sin cambiar
#: una línea de código, y por eso van acá y no dentro de un prompt.
#:
#: Y el criterio para ordenarlas es **cuál motivo le sirve más al
#: directivo**, no cuál señal es más barata. Medido sobre los 99, el orden
#: se reacomodó dos veces:
#:
#: * `falta_dato_determinante` y `ficha_demasiado_fina` subieron **por
#:   encima de `norma_ausente`**, que disparaba en 22 casos y los tapaba.
#:   El escalafón cambia **qué licencia** aplica y una ficha de dos
#:   columnas dice que el sistema no encontró la respuesta; la vigencia
#:   sin verificar solo **califica** una respuesta que puede ser correcta.
#:   Resultado: 15 de 99 pasan a un motivo más verdadero y **se emite
#:   exactamente lo mismo**, 27 correctas y 8 erradas.
#: * Y `sin_hoja` tiene que ir **antes** de `ficha_demasiado_fina`: una
#:   ficha sin hoja tiene cero columnas, así que la segunda la atrapaba
#:   primero y perdía los 20 casos del tercer camino. «Ninguna hoja
#:   documenta esto» **explica por qué** está fina; al revés no.
RULES: tuple[Rule, ...] = (
    Rule(
        "fuera_de_dominio",
        when=lambda e: e.affinity is not None and e.affinity < FLOOR,
        outcome=Outcome.REFER,
        because="nada en el corpus se parece a esta pregunta, así que no es algo "
        "que el Manual y el Régimen cubran",
    ),
    Rule(
        "sin_entrada",
        when=lambda e: not e.entered,
        outcome=Outcome.REFER,
        because="ninguno de los pasajes recuperados está en el grafo, así que no "
        "hay de dónde partir para armar la ficha",
    ),
    Rule(
        "soportes_contradictorios",
        when=lambda e: bool(e.contradictions),
        outcome=Outcome.REFER,
        because="hay soportes que dan respuestas distintas para el mismo caso y "
        "cuál gobierna no está resuelto",
    ),
    Rule(
        "categoria_superada",
        when=lambda e: e.superseded is not None,
        outcome=Outcome.REFER,
        because="el trámite de esta categoría se rige hoy por otro régimen",
    ),
    Rule(
        "no_contesta_lo_preguntado",
        when=lambda e: e.answers_the_question is False,
        # `[m]` **ASK y no REFER, y el canje está medido antes de correr.**
        # Era derivar: el Verificador dice que la ficha es de otra licencia
        # y el sistema se abstenía. Pero **no afirmar** y **preguntar** son
        # dos cosas distintas para quien espera del otro lado, y la
        # maquinaria del segundo ya existe —`falta_dato_determinante` ya
        # devuelve `ASK` y el borde ya repregunta—.
        #
        # El efecto sobre las 60, simulado aplicando `check` con el
        # desenlace cambiado (el control reproduce las 60 guardadas):
        #
        #     antes  emite 28 · C1 4 · O1 38 · O2 4 de 6
        #     ahora  emite 28 · C1 4 · O1 39 · O2 5 de 6
        #
        # **Un caso**, y es el de la adopción, que el set declara
        # conversación. No diecinueve: de los 19 que esta regla alcanza,
        # 11 esperan respuesta y `check` puntúa igual un ASK que un REFER
        # —los dos son «no emitió»— y 7 esperan abstención y ya pasaban.
        # El upside de los otros 18 es real y **no es puntuable con este
        # arnés**, que juega un solo turno: medirlo pide decidir qué
        # contesta el directivo simulado, y esa decisión puede halagar al
        # sistema.
        #
        # **C1 no puede empeorar por construcción**, que es la propiedad
        # que lo hace seguro: un ASK no emite, así que no puede sumar a
        # «emitidas y mal».
        outcome=Outcome.ASK,
        because="la ficha encontrada es de otra licencia que la que se preguntó",
    ),
    Rule(
        "falta_dato_determinante",
        when=lambda e: bool(e.decisive_gaps),
        outcome=Outcome.ASK,
        because="sin ese dato no se puede determinar qué artículo aplica",
    ),
    Rule(
        "sin_hoja",
        when=lambda e: not e.has_sheet,
        outcome=Outcome.REFER,
        because="ninguna hoja del Manual documenta esto, así que lo único que se "
        "puede decir es lo que dice la norma y nada del trámite",
    ),
    Rule(
        "ficha_demasiado_fina",
        when=lambda e: e.answered < ENOUGH_COLUMNS,
        outcome=Outcome.REFER,
        because="la ficha quedó con menos columnas de las que distinguen una "
        "respuesta de un título suelto",
    ),
    Rule(
        "sin_norma",
        when=lambda e: e.governing is None,
        outcome=Outcome.REFER,
        because="la hoja no nombra ninguna norma que la funde",
    ),
    Rule(
        # **Penúltima y no novena**: desde que emite, dejarla antes de
        # `sin_norma` pondría una abstención detrás de una emisión y el
        # orden dejaría de leerse como «las de abstención primero». El
        # intercambio no cambia una sola decisión —`sin_norma` pide
        # `governing is None` y ésta `governing is not None`, así que no
        # hay evidencia que matchee las dos—, y lo que conserva es poder
        # leer la política del orden de la lista.
        "norma_ausente",
        # `[!]` **Emite, y hasta §M41 abstenía.** Medido sobre los 100
        # casos: la regla frenaba 20 fichas —**14 correctas** y 6
        # equivocadas— y de las 34 equivocadas que llegan a `completa` el
        # Verificador caza 27 y deja pasar 7. Retener 14 respuestas
        # buenas para evitar 6 que otro filtro ya ataja es el canje al
        # revés, y `build.py:738-745` ya tenía escrito qué corresponde:
        # desde la tabulación del Manual se puede contestar —para eso
        # está el Manual— pero no se puede chequear que la norma siga
        # diciendo lo que el Manual dice, «y una respuesta que no lleva
        # esa distinción afirma más de lo que sabe». Así que la lleva.
        # `governing is not None` y no solo `not governing_held`: la
        # primera versión las confundía y una ficha **sin hoja** —0
        # columnas, soporte vacío— salía con «la hoja se funda en una
        # norma que el corpus no contiene», que es falso dos veces. Lo
        # destapó el texto de la respuesta, no el veredicto: el veredicto
        # solo decía el nombre de la regla.
        when=lambda e: e.governing is not None and not e.governing_held,
        outcome=Outcome.EMIT,
        # `[!]` **Y lo que afirma se achicó, porque nombrarla lo volvió
        # verificable y era falso en la mitad.** «El corpus no contiene
        # esta norma» es más de lo que se sabe: medido, **17 de las 24**
        # hojas que rige la Ley 1974 se fundan en un artículo del EPCAPP
        # que el corpus **sí** tiene, así que esas respuestas citaban
        # `EPCAPP Cap. VI · Art. 52°` y debajo decían que la norma falta.
        # Y si son la misma norma no se puede decidir acá: el EPCAPP del
        # corpus **no se identifica a sí mismo** —0 apariciones de «1974»
        # en sus 194 registros, y su página 1 es el título sin número de
        # ley—, y que las hojas impriman los tres nombres juntos es una
        # lectura nuestra, no un dato. Así que dice lo que sí se sabe: el
        # Manual la nombra y no hay documento **bajo ese nombre**. Es
        # cierto en los 36 casos y deja de contradecir la cita.
        because="el Manual funda esta hoja en una norma —{governing}— que el corpus "
        "no tiene bajo ese nombre, así que su vigencia no se puede verificar",
        caveat=True,
    ),
    Rule(
        "completa",
        when=lambda e: e.answered >= ENOUGH_COLUMNS,
        outcome=Outcome.EMIT,
        because="cada campo resuelto lleva el artículo que lo sostiene",
    ),
)

#: Guarda, no comentario: un motivo de `RULES` solo puede nombrar campos
#: de la evidencia. Un marcador mal escrito no se ve leyendo la tabla y
#: rompería recién cuando esa regla dispara, que puede ser frente al
#: directivo. Una comprensión y no un `for`, que dejaría sus variables
#: como globales del módulo.
#:
#: **Chequea la ortografía del marcador y nada más.** Que el campo
#: nombrado *esté* cuando la regla dispara no lo verifica esto: cuatro
#: campos de `Evidence` son `| None` y `_said` los filtra, así que un
#: motivo que nombre uno sin que su propio `when` lo exija importa sin
#: ruido y rompe recién al disparar. Lo que cierra ese caso es el `when`
#: de cada regla, y lo verifica
#: `test_contratos.test_a_reason_that_names_a_field_cannot_fire_without_it`
#: — un test y no otro `assert` porque `python -O` los borra.
#:
#: `None` como nombre es «este tramo es literal», que es casi todo motivo.
_NAMEABLE = {spec.name for spec in fields(Evidence)}
_UNNAMEABLE = [
    (rule.name, named)
    for rule in RULES
    for _, named, _, _ in Formatter().parse(rule.because)
    if named is not None and named not in _NAMEABLE
]
assert not _UNNAMEABLE, f"motivos que nombran lo que no es evidencia: {_UNNAMEABLE}"


def _said(because: str, evidence: Evidence) -> str:
    """El motivo con los datos de la evidencia puestos.

    Un motivo puede nombrar un campo —«una norma —{governing}— que el
    corpus no tiene bajo ese nombre»— y es un marcador y no un
    `Callable` a propósito: la tabla de reglas se tiene que poder **leer
    como tabla** y mostrar, que es una propiedad testeada, y una función
    ahí imprimiría su `repr`.

    Si el campo no está, el `format_map` rompe fuerte. Es lo que
    corresponde: un reparo que dice «se rige por None» afirma algo falso
    sobre la norma. Para `RULES` es un camino que no se puede recorrer, y
    lo cierra **el `when` de cada regla** y no la guarda de arriba, que
    solo mira cómo está escrito el marcador; para una tabla pasada a mano
    rompe, que es lo que un test fija.

    Los campos se leen de los **declarados** y no de `vars()`: lo
    segundo depende de que `Evidence` no use `slots`, que es un supuesto
    que nadie escribió y que una optimización razonable rompería en
    silencio para todos los veredictos a la vez.
    """
    if "{" not in because:
        return because
    return because.format_map({
        spec.name: value
        for spec in fields(evidence)
        if (value := getattr(evidence, spec.name)) is not None
    })


def decide(evidence: Evidence, rules: tuple[Rule, ...] = RULES) -> Verdict:
    """Qué hacer con esta evidencia: la primera regla que matchea gana.

    Si ninguna matchea la salida es `REFER`, porque el valor por omisión
    de un portón tiene que ser cerrado. No puede pasar con `RULES` —las
    dos últimas se reparten todo el rango de `answered`— y está igual,
    porque una política que se edita como datos puede dejar un hueco y el
    hueco no debe emitir.
    """
    for rule in rules:
        if rule.when(evidence):
            return Verdict(rule.outcome, rule.name, _said(rule.because, evidence),
                           evidence, caveat=rule.caveat)
    return Verdict(
        Outcome.REFER,
        "ninguna_regla",
        "ninguna regla de la política cubre este caso, y la salida por omisión "
        "de un portón es no emitir",
        evidence,
    )
