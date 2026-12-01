"""Cómo se dice una respuesta, en las mismas cuatro ranuras siempre.

El sistema puede contestar de cinco formas —contesta, contesta a medias,
pregunta, no contesta pero sabe algo, no contesta— y hasta acá cada una
se dibujaba distinto en la interfaz. Un formato por forma es un formato
que el lector tiene que aprender cinco veces.

**Las cuatro ranuras, siempre en el mismo orden:**

1. `says` — qué. Una oración completa, siempre. Dice la respuesta o dice
   explícitamente que no la hay.
2. `cites` — de dónde. Las citas del grafo, para mostrar como etiquetas.
   Vacío cuando no hay contenido normativo que citar.
3. `caveats` — bajo qué supuesto vale, o qué no se pudo verificar. Sólo
   cuando existe.
4. `next` — la acción siguiente, una sola.

**Y las reglas que matan la ambigüedad**, cada una con el defecto que
evita, medido en este corpus:

* **Un número nunca viaja solo.** «Diez días» no dice si son hábiles o
  corridos ni si son con sueldo, y las dos cosas cambian la licencia.
* **Lo que falta se dice en palabras.** Las celdas vacías del escaneo del
  95 vuelven como `---`, `=--` o `6%"g`; mostrarlas es afirmar que la
  norma dice eso.
* **Ningún identificador de nodo** (`#103`).
* **Todo supuesto va en el texto**, porque si no el directivo no sabe de
  qué depende la respuesta.

La redacción sigue la *Guía SAIJ de lenguaje claro* —un solo concepto por
oración, sujeto + verbo + complementos, menos de treinta palabras— y su
criterio de que entender tiene que hacer **posible actuar**, que es la
razón de que la cuarta ranura exista.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from kg.ficha import LICENCE_FIELDS, Ficha
from policies.gate import Outcome

#: `Form. N* 003` es el grado que el escaneo se comió. La familia entera
#: está medida en `kg/build.py:522-531`: vuelve como `*`, `%`, `?`, `”` o
#: nada. Se normaliza **sólo** después de `N`, porque tocar el `%` rompe
#: «100%», que es un valor real de la columna de haberes.
_GRADO = re.compile(r"\bN\s*[*”\"]")


def clean(value: str | None) -> str:
    r"""El valor, o vacío si el escaneo no dejó nada legible.

    **Una letra**, y no un carácter de palabra: las celdas vacías del
    escaneo del 95 vuelven como `---`, `=--` o `.-.-` —131 así en
    `licencias.json`— y las cinco columnas que esta redacción lee son de
    prosa, donde un valor sin ninguna letra no es una respuesta.

    No vale para las doce columnas de la ficha: `code` y `article` son un
    número y `21405` es el código que la escuela escribe en el
    formulario. Esa distinción la hace la página, que es la que dibuja
    las doce (`index.html`, `NUMERICAS`).

    Una sola condición: `any(isalpha)` ya implica que haya un carácter de
    palabra, así que el `\w` que estaba antes no podía fallar cuando ésta
    pasaba — dos guardas para un hecho, y ninguna matable.
    """
    text = _GRADO.sub("N°", str(value or "")).strip()
    return text if any(c.isalpha() for c in text) else ""


class Wording(BaseModel):
    """La respuesta en sus cuatro ranuras, lista para dibujar."""

    model_config = {"frozen": True}

    says: str = Field(description="qué: una oración completa, siempre")
    cites: tuple[str, ...] = Field(default=(), description="de dónde, como etiquetas")
    caveats: tuple[str, ...] = Field(default=(), description="bajo qué supuesto, o qué falta")
    needs: tuple[str, ...] = Field(default=(), description="la documentación, si la hay")
    #: El formulario que la licencia pide, **resuelto contra el grafo**
    #: por `tools.licences.resolver_formulario` y no leído del texto de
    #: la fila. Son dos cosas distintas y la diferencia está medida: la
    #: columna `supported_by` de **una** fila la deja el OCR del 95, y
    #: mirar todas las filas de la licencia recupera **siete hojas** cuyo
    #: número se había borrado de la que se consultó. Vacío cuando la
    #: licencia no pide formulario numerado, que son 19 de las 86 y es
    #: una respuesta y no una abstención.
    #:
    #: Va **al lado** de `needs` y no en su lugar: lo que el directivo ya
    #: veía no cambia, y esto agrega lo que el grafo sabe y el texto
    #: había perdido.
    form: str = Field(default="", description="el formulario, resuelto contra el grafo")
    next: str = Field(default="", description="la acción siguiente, una sola")


def _phrase(title: str) -> str:
    """El título del Manual, dicho dentro de una oración.

    Viene en mayúsculas y repite el goce de haberes entre paréntesis, que
    la oración ya dice.
    """
    return re.sub(r"\s*\([^)]*\)\s*$", "", title or "").lower().strip()


def _sentence(reason: str) -> str:
    """El motivo de la política, dicho como oración.

    Las once reglas lo escriben como una cláusula —«la ficha encontrada es
    de otra licencia que la que se preguntó»— porque se leen detrás de un
    «no contesto porque…». Acá es la primera ranura y ocupa el lugar de la
    respuesta, así que lleva mayúscula y punto: la ranura promete una
    oración completa siempre, y media oración donde se espera una
    respuesta se lee como una respuesta cortada.
    """
    text = reason[:1].upper() + reason[1:]
    return text if text.endswith((".", "!", "?")) else f"{text}."


#: Cómo se nombra cada dato que la política puede pedir. **En castellano
#: y con sus valores**, porque el nombre del campo es un identificador:
#: pedirle a un directivo «situacion_de_revista» es pedirle que adivine.
#:
#: `[!]` **La repregunta no decía cuál dato.** Decía «necesito un dato
#: más» y nada más, y la pantalla ponía los botones al lado — así que por
#: la API, que es como entra cualquier otro cliente, el dato era
#: inadivinable. Y preguntar cuesta: §F riesgo 3 mide **53,33% de
#: abandono** cuando el sistema pide aclaraciones, así que una pregunta
#: que no se entiende es el peor de los dos mundos.
DATOS = {
    "escalafon": "de qué escalafón es la persona, docente o general",
    "situacion_de_revista": (
        "en qué situación de revista está: titular, interino, suplente, "
        "permanente o temporario"
    ),
}


def _named(gaps: tuple[str, ...]) -> str:
    """Los datos que faltan, dichos como los diría una persona.

    Un campo que no esté en `DATOS` se nombra igual —entre comillas y con
    su identificador— en vez de desaparecer: es la regla 10, y es lo que
    la pantalla ya hace con un dato que no sabe ofrecer.
    """
    said = [DATOS.get(name) or f"«{name}»" for name in gaps]
    return said[0] if len(said) == 1 else " y ".join((", ".join(said[:-1]), said[-1]))


def wording(
    ficha: Ficha | None,
    outcome: Outcome,
    reason: str,
    licence: str = "",
    cites: tuple[str, ...] = (),
    caveats: tuple[str, ...] = (),
    caveat: bool = False,
    gaps: tuple[str, ...] = (),
    form: str = "",
    escalafon_decide: bool = False,
) -> Wording:
    """Las cuatro ranuras para lo que el sistema haya podido resolver."""
    fields = {name: clean(ficha.fields[name].value)
              for name in LICENCE_FIELDS if ficha and name in ficha.fields}
    days = fields.get("days", "")

    if outcome is Outcome.ASK:
        # `[!]` **Dos preguntas distintas, y el fallback de antes decía la
        # equivocada.** Cuando hay `gaps` lo que falta es un **dato** —la
        # situación de revista, el escalafón— y la oración lo nombra.
        # Cuando no hay, desde que `no_contesta_lo_preguntado` pregunta
        # (§M64) lo que falta es **cuál licencia**, y «necesito un dato
        # más» sería falso: el sistema tiene todos los datos y lo que no
        # tiene es la hoja. Así que dice el motivo, que ya está redactado
        # para el directivo, y pide lo que de verdad le falta.
        if gaps:
            return Wording(
                says=f"Para contestar esto necesito saber {_named(gaps)}.",
                caveats=caveats,
                next="Decime ese dato y lo resuelvo.",
            )
        return Wording(
            says=_sentence(reason) if reason else "No encontré la licencia para esto.",
            caveats=caveats,
            next="Decime de qué licencia se trata y la busco.",
        )

    if outcome is not Outcome.EMIT or not days:
        # Nada que afirmar: o la política no decidió contestar, o no hay
        # número que dar. La oración dice qué pasó y no se disfraza de
        # respuesta — el motivo de la política ya está redactado para el
        # directivo y es lo único que hay.
        #
        # El veredicto manda **por encima de la ficha**, y se midió
        # corriendo la app: «una portera se casa» entra por el inciso del
        # fallecimiento, la ficha sale con sus doce columnas y el
        # Verificador dice que no contesta lo preguntado. Mirando sólo la
        # ficha, esto redactaba «es de dos (2) días hábiles con sueldo»
        # sobre una licencia que el sistema había decidido no afirmar.
        return Wording(
            says=_sentence(reason) if reason else "No puedo contestar esto.",
            cites=cites,
            caveats=caveats,
            next="Conviene derivarlo a Dirección de Personal.",
        )

    sujeto = f"La {_phrase(licence)}" if licence else "Lo que corresponde"
    bajo = []
    # `[!]` **El escalafón se nombra sólo cuando decide, y antes se
    # nombraba siempre.** `answered_for` dice de qué mitad salieron las
    # columnas, y la oración lo imprimía **como un hecho**: a «se le
    # murió el marido a una maestra» contestaba *«para el escalafón
    # general»*. Medido sobre cinco consultas que nombran un rol docente,
    # **tres** decían «general».
    #
    # Y no es el error de §M69 —ahí las dos mitades difieren y la ficha
    # sale de la equivocada—: en éstas la licencia **dice lo mismo en las
    # dos**, que es justo por lo que `ambiguous_titles` con razón no
    # repregunta el dato. O sea que el número está bien y la cláusula
    # está de más: afirma de qué mitad salió un valor que las dos
    # comparten, y puede nombrar la que no es.
    #
    # La regla es la que el proyecto ya tiene escrita para decidir si
    # vale preguntarlo: se dice cuando **cambia la respuesta**. Si no la
    # cambia, no es parte de la respuesta.
    if ficha and ficha.answered_for and escalafon_decide:
        bajo.append(f"para el escalafón {ficha.answered_for.lower()}")
    if seniority := fields.get("seniority"):
        bajo.append("sin requisito de antigüedad" if "sin requisito" in seniority.lower()
                    else f"con una antigüedad de {seniority.lower()}")
    como = " ".join(x.lower() for x in (fields.get("day_kind"), fields.get("paid")) if x)

    # Un solo concepto por oración, sujeto + verbo + complementos.
    says = f"{sujeto}{', ' + ' y '.join(bajo) + ',' if bajo else ''} es de {days.lower()}"
    says = f"{says} {como}." if como else f"{says}."

    # El motivo de la política, cuando **califica** la respuesta en vez
    # de ocupar su lugar: `norma_ausente` emite y dice que la vigencia no
    # se pudo verificar. Va primero entre las salvedades porque es la que
    # alcanza a toda la respuesta y no a una columna.
    desde_la_politica = (_sentence(reason),) if caveat and reason else ()
    faltan = tuple(
        f"El Manual no dice {etiqueta}."
        for name, etiqueta in (("day_kind", "si los días son hábiles o corridos"),
                               ("paid", "si es con o sin sueldo"))
        if not fields.get(name)
    )
    return Wording(
        says=says,
        cites=cites,
        caveats=(*desde_la_politica, *caveats, *faltan),
        needs=tuple(x for x in re.split(r"\s+-\s+|^-\s*", fields.get("supported_by", ""))
                    if x.strip()),
        form=form,
        next="" if not faltan else "Conviene confirmarlo antes de firmar.",
    )
