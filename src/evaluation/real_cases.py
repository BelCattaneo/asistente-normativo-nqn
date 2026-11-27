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

#: Los tres desenlaces que un caso puede esperar. Cerrado a propósito: un
#: `espera` que no esté acá es un error de tipeo en el archivo, y dejarlo
#: pasar haría que el caso no se chequee y el set parezca más verde.
RESPONDE, PREGUNTA, ABSTIENE = "responde", "pregunta", "abstiene"
EXPECTATIVAS = (RESPONDE, PREGUNTA, ABSTIENE)

#: Qué puede traer un caso. Una clave que no esté acá se rechaza en vez de
#: ignorarse: es la misma regla que `data/transcriptions/celdas.json`, y
#: existe porque un campo mal tipeado que se ignora en silencio es un
#: chequeo que no corre.
CLAVES = {"pregunta", "espera", "licencia", "dias", "dato", "escalafon", "fuente"}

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

    @property
    def circular(self) -> bool:
        """Si la expectativa salió del archivo que el sistema también lee."""
        return self.fuente.startswith(CIRCULAR)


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


def check(case: RealCase, outcome: str, licences: tuple[str, ...], days: str | None) -> str:
    """Qué gana este caso, dado lo que el sistema efectivamente hizo.

    Toma el desenlace ya extraído y no el estado del recorrido, para que
    esto se pueda testear sin grafo ni modelos. Quién lo extrae es
    `scripts/casos_reales.py`, que es el que sí los necesita.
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
    return PASA
