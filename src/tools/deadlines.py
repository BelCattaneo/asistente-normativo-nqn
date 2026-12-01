"""Fechas: cuándo vence un plazo y cuándo se vuelve al trabajo.

Dos trabajos, y el segundo es el que al directivo se le pregunta todos
los días.

**Los plazos de presentación.** El plan de la épica ④ especificaba
«Manual y Régimen · 24 h, 3 días, 5 días, 30 días según el trámite». Se
contaron los plazos de todo el corpus: 87 en el Estatuto del Docente, 17
en el EPCAPP, y **3 en el alcance del POC** —licencias y justificaciones—.
Los «3 días» y «5 días» del plan **no existen** ahí: el de 5 está en el
capítulo disciplinario del EPCAPP, que §M26 dejó fuera de alcance. Tres
constantes no son una tool, así que van como datos y lo que calcula la
tool es la fecha.

**Y el término de la licencia en fecha de reintegro**, que es donde la
diferencia entre escalafones muerde: `calcular_dias` devuelve «25 días
laborales» para el General y «35 días corridos» para el Docente, y
veinticinco laborales desde un lunes no terminan donde terminan
veinticinco corridos. Un directivo que firma necesita la fecha.

`[!]` **Nada la llama todavía, y la razón es el corpus y no el código.**
Los plazos de un trámite viven en los pasos de los circuitos, y de los
77 circuitos **7 están transcriptos**: es la misma ausencia que
`kg/vocabulary.py` declara al dejar `expires_in` sin poblar —medido, 1
plazo en 37 pasos—. La tool está escrita y testeada contra el corpus que
todavía no hay, que es distinto de estar escrita por las dudas.

Lo que sí se llama de `tools/` es `licences.resolver_formulario`, desde
el borde: resuelve el formulario contra la arista `supported_by` del
grafo cuando la respuesta sale.
"""

from __future__ import annotations

from collections.abc import Container
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum


class Unit(StrEnum):
    """Las tres unidades que el corpus usa, y no son intercambiables."""

    HOURS = "horas"
    CORRIDOS = "corridos"
    LABORALES = "laborales"


#: Sábado y domingo. Lo que además no es laborable son los días de asueto,
#: y esos **no se inventan**: el `Art. 53°` del EPCAPP dice «Se considera
#: como no laborables los días de asueto total para la administración,
#: **dispuesto por la autoridad competente**», así que son un dato que
#: entra de afuera. Por omisión está vacío y eso queda declarado: una
#: cuenta de días laborales sin el calendario de asuetos es exacta sobre
#: los fines de semana y optimista sobre los feriados.
WEEKEND = frozenset({5, 6})


@dataclass(frozen=True)
class Deadline:
    """Un plazo del corpus, con lo que lo dispara y de dónde sale."""

    name: str
    amount: int
    unit: Unit
    counted_from: str
    what: str
    provision: str
    article: str

    @property
    def citation(self) -> str:
        return f"{self.article} — {self.amount} {self.unit}"


#: Los tres plazos que el alcance del POC tiene, leídos uno por uno.
#: Datos y no código: se leen, se versionan en git y se pueden mostrar, que
#: es lo mismo que el plan pide para las reglas de la política.
DEADLINES: tuple[Deadline, ...] = (
    Deadline(
        name="denuncia_policial_accidente",
        amount=24,
        unit=Unit.HOURS,
        counted_from="el accidente",
        what="denunciar el accidente ante autoridad policial",
        provision="provision:ANEXO_II:5:f",
        article="Régimen de Licencias, Anexo II, Art. 5° inc. f)",
    ),
    Deadline(
        name="certificado_medico",
        amount=72,
        unit=Unit.HOURS,
        counted_from="el aviso de enfermedad al establecimiento",
        what="presentar certificado médico con solicitud de licencia",
        provision="procedure:Manual_de_procedimientos_parte_II:115",
        article="Manual de Procedimientos tomo II, pág. 115 — circuito, paso 1",
    ),
    Deadline(
        name="reintegro_cargo_electivo",
        amount=30,
        unit=Unit.CORRIDOS,
        counted_from="el término de las funciones",
        what="reintegrarse al cargo",
        provision="sheet:Manual_de_procedimientos_parte_II:62:0",
        article="Manual de Procedimientos tomo II — licencia para cargos electivos",
    ),
)

BY_NAME = {deadline.name: deadline for deadline in DEADLINES}

#: Y uno que el mismo inciso fija sin número: «La denuncia del accidente
#: de trabajo deberá efectuarse ante la autoridad administrativa del
#: organismo en que se desempeña el agente, **inmediatamente de ocurrido**
#: aquél». No tiene fecha que calcular y por eso no está en `DEADLINES` —
#: pero existe, y omitirlo haría ver un solo plazo donde el inciso pone
#: dos.
IMMEDIATE = "ante la autoridad administrativa del organismo, inmediatamente de ocurrido"


def is_working(day: date, asueto: Container[date] = frozenset()) -> bool:
    """Si es día laborable: ni fin de semana ni asueto."""
    return day.weekday() not in WEEKEND and day not in asueto


def next_working(day: date, asueto: Container[date] = frozenset()) -> date:
    """El primer día laborable desde `day`, incluido.

    `Art. 3° inciso a)` de la reglamentación: «En todos los casos el
    periodo de licencia **comenzará en día laborable**». Así que una
    licencia pedida para un sábado empieza el lunes, y el término se
    cuenta desde ahí.
    """
    while not is_working(day, asueto):
        day += timedelta(days=1)
    return day


def ends_on(
    start: date, amount: int, unit: Unit, asueto: Container[date] = frozenset()
) -> date:
    """El último día de un término de `amount` días desde `start`.

    Inclusivo del primer día: un término de un día empieza y termina el
    mismo día. Contar exclusivo daría un día más de licencia que el que
    la norma concede.

    `CORRIDOS` cuenta todos los días —«se computarán por días corridos
    para todos los agentes, aún para aquéllos cuya prestación de
    servicios se realice por horas»— y `LABORALES` saltea fines de semana
    y asuetos, que es cómo el `Art. 53°` del EPCAPP cuenta los suyos.
    """
    if amount < 1:
        raise ValueError(f"un término de {amount} días no tiene último día")
    if unit is Unit.HOURS:
        raise ValueError("un término en horas no tiene último día: usá `deadline`")
    if unit is Unit.CORRIDOS:
        return start + timedelta(days=amount - 1)

    day, counted = start, 0
    while True:
        if is_working(day, asueto):
            counted += 1
            if counted == amount:
                return day
        day += timedelta(days=1)


def returns_on(
    start: date, amount: int, unit: Unit, asueto: Container[date] = frozenset()
) -> date:
    """El día en que el agente se reincorpora: el laborable siguiente al término."""
    return next_working(ends_on(start, amount, unit, asueto) + timedelta(days=1), asueto)


def deadline(
    start: datetime, limit: Deadline | str, asueto: Container[date] = frozenset()
) -> datetime:
    """Cuándo vence un plazo de presentación.

    Las horas se cuentan **de reloj** y no de días hábiles: «dentro de
    las veinticuatro (24) horas de producido» no dice nada de días
    laborables, y leerlo así le daría al agente hasta el martes para
    denunciar un accidente del viernes. Si la norma hubiera querido
    hábiles lo habría escrito, como lo escribe para los términos.
    """
    rule = BY_NAME[limit] if isinstance(limit, str) else limit
    if rule.unit is Unit.HOURS:
        return start + timedelta(hours=rule.amount)
    last = ends_on(start.date(), rule.amount, rule.unit, asueto)
    return datetime.combine(last, start.time(), tzinfo=start.tzinfo)
