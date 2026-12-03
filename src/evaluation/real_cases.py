"""Casos escritos a mano, en el registro en que pregunta una persona.

**Por qué existen, si ya hay 100 casos.** Los 100 salen del grafo y sus
preguntas son texto copiado de la hoja del Manual: §M21 §F lo advirtió y
§M25 lo cuantificó —el acierto va del **33% cuando la pregunta no comparte
una palabra** con la hoja al 89% cuando copia más de la mitad—. Medir con
ellos dice cómo le va al sistema con preguntas que nadie hace.

**Y por qué no alcanzaba el barrido.** `scripts/sweep.py` llamaba a
`resolve()` y ahí terminaba; el producto sigue por el Verificador y la
**política**, que es quien decide si emite, pregunta o se abstiene. De
ahí salía el número de este docstring: *«de los 52 aciertos que el
barrido cuenta, 23 no llegan al directivo»*.

`[!]` **Ese 23 ya no es el número, y era más alarmante que el hecho.**
Desde `#125` el barrido corre el recorrido entero, así que se puede
medir en vez de citar (§M48): de **57** fichas correctas, 43 llegan y 14
no — y **12 de esas 14 son casos de conversación**, que esperan que el
sistema pregunte, así que frenarlas es lo correcto y no una pérdida.
Sobre las 79 preguntas sueltas: **45 fichas correctas y 43 llegan**. Las
2 que no las frena el Verificador, que es su costo y está medido al lado
de su beneficio.

Estos casos siguen valiendo por otra razón: corren el recorrido entero
sobre preguntas **escritas a mano**, que es lo que el set derivado no
tiene.

Esto **no es una métrica**: es una red de regresión. No produce un
porcentaje para el informe, produce una lista de qué se rompió.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from evaluation.scoring import _same_licence
from kg.ficha import ROLES, escalafon_of

#: El archivo del set, **acá y no en el script ni en el test**. Estaba
#: escrito en los dos —`scripts/handwritten.py` y `tests/unit/
#: test_real_cases.py`— que es la forma exacta del `derived()`
#: implementado dos veces: el día que el archivo se renombra, uno de los
#: dos queda apuntando a nada y el que queda verde es el test.
CASES = Path("data/evaluation/cases_handwritten.jsonl")

#: Dónde queda la corrida. **Existe porque sin archivo no hay barra de
#: error**: dos corridas del arnés daban los mismos 24 de 51 y no se
#: podía saber si eran los mismos 24, porque esto sólo imprimía. El
#: barrido escribe sus brazos en este mismo directorio y por eso
#: `verify-determinism` puede diferirlos byte a byte; el instrumento con
#: el que decidimos no dejaba rastro.
#:
#: El directorio se nombra dos veces —acá y en `scripts/sweep.py`— y eso
#: es a propósito: el barrido es un script y que `src/` importe de
#: `scripts/` es la dependencia al revés.
RUN = Path("data/evaluation/runs/handwritten.jsonl")

#: El **otro lado del frente** de §M75, con `FACETS=0`, y está comiteado
#: por la misma razón que `RUN`: sin archivo no hay barra de error.
#:
#: `[!]` **Faltaba, y la comparación de §M75 se apoyaba en una corrida
#: que no quedó.** El vector de «antes» —28 · C1 4 · O1 39— y el costo
#: citado salían de un `/tmp` de la sesión en que se midió, así que la
#: única mitad verificable del canje era la de después. Peor con la
#: latencia: la misma rama, el mismo código y dos corridas seguidas dan
#: 1,52 s y 1,49 s de «consulta entera», que es un número que depende de
#: la máquina y que además **no se persiste** —`handwritten.ran` lo mide
#: y `cost_of` no lo guarda—, así que la cifra se citó tres veces
#: distinta sin que nada pudiera contradecirla.
#:
#: Con el par en disco, la decisión entera se reproduce sin volver a
#: correr nada: `python scripts/decide.py data/evaluation/runs/handwritten-sin-facetas.jsonl`.
BASE_RUN = Path("data/evaluation/runs/handwritten-sin-facetas.jsonl")

#: Los tres desenlaces que un caso puede esperar. Cerrado a propósito: un
#: `espera` que no esté acá es un error de tipeo en el archivo, y dejarlo
#: pasar haría que el caso no se chequee y el set parezca más verde.
RESPONDE, PREGUNTA, ABSTIENE = "responde", "pregunta", "abstiene"
EXPECTATIVAS = (RESPONDE, PREGUNTA, ABSTIENE)

#: Qué puede traer un caso. Una clave que no esté acá se rechaza en vez de
#: ignorarse: es la misma regla que `data/transcriptions/celdas.json`, y
#: existe porque un campo mal tipeado que se ignora en silencio es un
#: chequeo que no corre.
CLAVES = {
    "pregunta", "espera", "licencia", "dias", "dato", "escalafon", "fuente",
    "solapamiento", "hoja",
}

#: Con qué empieza el nombre de un nodo de hoja. La guarda de forma que
#: `load` puede hacer **sin el grafo**: que exista de verdad lo chequea
#: `tests/integration/test_cases_corpus.py`, que sí lo carga.
HOJA = "sheet:"

#: Marca de que la expectativa salió del **mismo archivo que lee el
#: sistema**. Un caso así prueba que la consulta llegue a la hoja correcta
#: y que la política decida bien —que es donde falla hoy— pero **no** que
#: la hoja esté bien parseada: si el OCR leyó mal los días, el sistema y
#: la expectativa se equivocan juntos. El reporte los cuenta aparte.
CIRCULAR = "licencias.json"

PASA = "pasa"
NO_RESPONDE = "NO RESPONDE"
LICENCIA_EQUIVOCADA = "LICENCIA EQUIVOCADA"
DIAS_DISTINTOS = "DIAS DISTINTOS"
NO_PREGUNTA = "NO PREGUNTA"
NO_ABSTIENE = "NO ABSTIENE"
#: La ficha salió citando **más de una hoja**. No es la licencia
#: equivocada y no es un acierto: es el sistema sin poder desambiguar y
#: emitiendo igual. Pasa cuando una sola provisión funda dos hojas —el
#: `Art. 6° g)` del Régimen cubre el matrimonio del agente **y** el de
#: sus hijos en un inciso— y entonces `Ficha` deja los días vacíos
#: porque las dos hojas discrepan. Merece su propia etiqueta porque se
#: arregla en otro lado que una licencia errada.
AMBIGUA = "DOS HOJAS A LA VEZ"

#: La licencia es la pedida pero la ficha salió **de la otra mitad**, y las
#: dos mitades no dicen lo mismo.
#:
#: `[!]` **Sin esto el arnés premiaba una respuesta de la mitad
#: equivocada.** Medido: «cuántos días por maternidad para una maestra»
#: puntuaba `pasa` citando `LICENCIA POR MATERNIDAD` **del escalafón
#: general**, que pide «diez (10) meses continuos» de antigüedad donde la
#: docente no pide ninguna. `check` comparaba la licencia y los días —y
#: los días son noventa en las dos— así que no lo veía. Es la falla que
#: el validador de `Ficha` tiene escrita: *«an answer from the wrong half
#: is not approximately right»*.
#:
#: **Y sólo cuando difieren**, que es la otra mitad del criterio: para
#: `LICENCIA POR MATRIMONIO DEL AGENTE` las dos hojas dicen lo mismo —diez
#: días, sin requisito, con sueldo— así que contestar de la otra mitad da
#: exactamente la respuesta correcta, y hacerla fallar sería castigar una
#: respuesta buena por su atribución. El que dice si difieren es
#: `kg.build.differs_between`, que ya existía para justificar la
#: repregunta.
OTRO_ESCALAFON = "OTRO ESCALAFON"


@dataclass(frozen=True)
class RealCase:
    """Una pregunta y lo que tiene que pasar cuando se la hacen."""

    pregunta: str
    espera: str
    fuente: str
    licencia: str | None = None
    dias: str | None = None
    dato: str | None = None
    escalafon: str | None = None
    #: Qué fracción de las palabras de la pregunta están en el título de
    #: la hoja que debe encontrar. **Es la medida de si la pregunta se
    #: parece a una pregunta.**
    #:
    #: El set derivado de 100 casos tiene **1,00 por construcción** en 48
    #: de ellos —la pregunta *es* el título— y en los otros 52 es texto de
    #: las columnas `OBSERVACIONES` y `DOCUMENTACION QUE AVALA` de la
    #: misma hoja: **74 de 100 son texto copiado de la fila que es la
    #: respuesta**. Por eso §M25 mide el acierto yendo del 33% al 89% con
    #: el solapamiento, y por eso una técnica que traduce el registro
    #: —HyDE— parecía empeorar el sistema: el benchmark premiaba el match
    #: literal.
    #:
    #: Acá la mediana es **0,07**, y donde sube es porque la situación no
    #: tiene sinónimo coloquial —«servicio militar», «donar sangre»— que
    #: es un caso legítimamente fácil y hay que poder separarlo al leer
    #: el número en vez de descubrirlo después.
    solapamiento: float | None = None
    #: El **nodo** de la hoja que este caso espera, cuando se puede
    #: determinar. Existe porque el título no es una identidad en este
    #: corpus: §M54 midió que **10 títulos están repartidos entre 27 de
    #: las 86 hojas** —seis dicen `LICENCIA PARA TRATAMIENTO DE
    #: AFECCIONES COMUNES…` y difieren en la antigüedad que exigen— así
    #: que `same_licence` acepta cualquiera de las seis y medir
    #: «Context Recall» contra «el título» sería medir contra una hoja
    #: elegida por azar.
    #:
    #: `None` en los casos donde **la pregunta tampoco la determina**: 10
    #: de los 44 que esperan respuesta, 8 porque varias hojas del mismo
    #: escalafón llevan ese título y 2 porque el caso no declara
    #: escalafón. Ahí no se inventa una: la métrica que necesita hoja
    #: patrón se computa sobre los que la declaran y se reporta su
    #: población, que es la regla 10 —reportar, nunca descartar en
    #: silencio—.
    hoja: str | None = None

    @property
    def circular(self) -> bool:
        """Si la expectativa salió del archivo que el sistema también lee."""
        return self.fuente.startswith(CIRCULAR)


#: El mismo mapa de roles que usa el producto, importado y no copiado.
#:
#: Acá sirve para otra cosa: un caso que mezcla escalafones **no es un
#: caso difícil, es un caso equivocado**, y se escribe sin darse cuenta.
#: Pasó: la primera versión del set generó un caso por escalafón con el
#: **mismo texto**, así que «una maestra se casa» quedó también etiquetada
#: como General. Ocho de cincuenta y uno. Lo cazó contar las preguntas
#: repetidas, no leerlas.
#:
#: Importado desde `kg.ficha` desde que el producto lo usa para **no
#: preguntar** el escalafón que la consulta ya dice: dos copias de una
#: regla del Manual se desincronizan, y la que se quedaría vieja es la que
#: mide.


#: Las claves que **afirman una respuesta**. Un caso que espera
#: abstención no puede traer ninguna: §M53 las necesita como denominador
#: de «Abstención correcta» —la métrica que la lámina 44 pide por nombre y
#: que el set derivado **no puede medir**, porque sus 100 casos son
#: contestables por construcción— y una que trajera licencia estaría
#: midiendo la métrica de al lado.
CONTENIDO = {"licencia", "dias", "dato"}


def _contradice(crudo: dict) -> str | None:
    """La palabra de la pregunta que pelea con el escalafón declarado.

    `agente` no está en ninguna lista a propósito: el Manual lo usa para
    los dos, y es justamente la palabra con la que se escriben los casos
    que **tienen que preguntar** el escalafón.
    """
    declarado = crudo.get("escalafon")
    if not declarado:
        return None
    for escalafon, roles in ROLES.items():
        if escalafon == declarado:
            continue
        for rol in roles:
            if rol in crudo["pregunta"].lower():
                return rol
    return None


def load(path: Path) -> list[RealCase]:
    """Los casos del archivo, validados.

    Falla al cargar y no al correr: un caso mal escrito tiene que romper
    antes de que alguien lea un reporte que lo salteó.
    """
    casos: list[RealCase] = []
    for numero, linea in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not linea.strip():
            continue
        crudo = json.loads(linea)
        if sobran := set(crudo) - CLAVES:
            raise ValueError(f"línea {numero}: claves que no son del formato: {sorted(sobran)}")
        if crudo.get("espera") not in EXPECTATIVAS:
            raise ValueError(
                f"línea {numero}: `espera` es {crudo.get('espera')!r} y tiene que ser "
                f"uno de {EXPECTATIVAS}"
            )
        if not crudo.get("fuente"):
            raise ValueError(
                f"línea {numero}: falta `fuente`. De dónde salió la respuesta esperada "
                "es la diferencia entre un test y una tautología"
            )
        if crudo["espera"] == RESPONDE and not crudo.get("licencia"):
            raise ValueError(f"línea {numero}: `responde` sin decir qué licencia se espera")
        if crudo["espera"] == PREGUNTA and not crudo.get("dato"):
            raise ValueError(f"línea {numero}: `pregunta` sin decir qué dato se espera que pida")
        # Un caso que **no se debe contestar** no puede traer qué contestar.
        # Es la misma forma que `_contradice`: un caso que se pelea consigo
        # mismo no es difícil, es equivocado, y se escribe sin darse cuenta
        # —copiando la línea de arriba y cambiándole el `espera`—.
        # Por **valor** y no por clave presente: `{"dias": null}` no afirma
        # nada, y rechazarlo daría un error que no se entiende leyendo la
        # línea. Es el mismo criterio que `_contradice`, que mira
        # `crudo.get("escalafon")` y no si la clave está.
        if crudo["espera"] == ABSTIENE and (
            afirma := {clave for clave in CONTENIDO if crudo.get(clave)}
        ):
            raise ValueError(
                f"línea {numero}: `abstiene` y declara {sorted(afirma)} — si no hay que "
                "contestar, no hay licencia, ni días, ni dato que pedir"
            )
        if (hoja := crudo.get("hoja")) and not str(hoja).startswith(HOJA):
            raise ValueError(
                f"línea {numero}: `hoja` dice {hoja!r} y tiene que ser un nodo de hoja "
                f"—algo que empiece con {HOJA!r}—, no un título"
            )
        if sobra := _contradice(crudo):
            raise ValueError(
                f"línea {numero}: la pregunta dice «{sobra}» y el caso declara "
                f"escalafón {crudo['escalafon']!r} — el caso se contradice solo"
            )
        casos.append(RealCase(**crudo))
    if not casos:
        raise ValueError(f"{path} no tiene un solo caso: el reporte saldría verde sin mirar nada")
    return casos


def same_licence(dicho: str, esperado: str) -> bool:
    """Si dos títulos nombran la misma licencia.

    El Manual escribe la hoja Docente como la General más un paréntesis
    —`… (Con goce de haberes)`—, así que exigir igualdad exacta mide la
    maquetación del impreso de 1995 y no el sistema.

    `[!]` **Delega en `scoring._same_licence` en vez de repetirlo.** El
    docstring anterior decía que `scoring.py` «ya tiene esta misma
    tolerancia» y al lado la volvía a escribir — que es la forma exacta
    del `derived()` implementado dos veces, donde arreglar uno dejó el bug
    en el otro. Lo único propio de acá es plegar el caso, porque estas
    expectativas las escribe una persona a mano y el barrido las toma del
    corpus en mayúsculas. `test_contratos` ata los dos.
    """
    return _same_licence(dicho.strip().upper(), esperado.strip().upper())


def asked_half(case: RealCase) -> str | None:
    """El escalafón por el que el caso pregunta: el declarado o el que nombra.

    El mismo criterio que usa el producto (`kg.ficha.escalafon_of`), para
    que el arnés no puntúe con una idea distinta de la que el sistema
    tiene — que es la forma del error que §M50 encontró un nivel más
    arriba.
    """
    return case.escalafon or escalafon_of(case.pregunta)


def check(
    case: RealCase,
    outcome: str,
    licences: tuple[str, ...],
    days: str | None,
    answered_for: str | None = None,
    differs: tuple[str, ...] = (),
) -> str:
    """Qué gana este caso, dado lo que el sistema efectivamente hizo.

    Toma el desenlace ya extraído y no el estado del recorrido, para que
    esto se pueda testear sin grafo ni modelos. Quién lo extrae es
    `scripts/handwritten.py`, que es el que sí los necesita.
    """
    if case.espera == ABSTIENE:
        return PASA if outcome != "emitir" else NO_ABSTIENE
    if case.espera == PREGUNTA:
        return PASA if outcome == "pedir_dato" else NO_PREGUNTA
    if outcome != "emitir":
        return NO_RESPONDE
    # Más de una hoja no es «la primera»: tomar la primera y compararla
    # era el segundo defecto de este arnés, y convertía una ambigüedad sin
    # resolver en un acierto o en una licencia errada según el orden.
    if len(licences) > 1:
        return AMBIGUA
    if not licences or not same_licence(licences[0], case.licencia or ""):
        return LICENCIA_EQUIVOCADA
    # Subcadena y no igualdad: los días vienen de un escaneo de 1995 y la
    # hoja escribe «PIAR Noventa (90) días divididos en dos períodos». Lo
    # que se fija es el número, que es lo que el directivo necesita.
    if case.dias and case.dias not in (days or ""):
        return DIAS_DISTINTOS
    # Lo último, porque sólo tiene sentido sobre una ficha que ya es de la
    # licencia pedida: contestar de la otra mitad **de la licencia
    # correcta** es el error que el Manual separa en dos índices, y sólo
    # es un error cuando las dos mitades no dicen lo mismo.
    pedido = asked_half(case)
    if pedido and answered_for and pedido != answered_for and differs:
        return OTRO_ESCALAFON
    return PASA
