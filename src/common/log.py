"""El registro de lo que el sistema hizo, con niveles y en un archivo.

La Clase 1 lo pide por su nombre y en la columna de la derecha de su
tabla de calidad de código: *«Uso de `print()` para debugging»* es lo que
hay que dejar atrás y *«Sistema de logging robusto con niveles (INFO,
ERROR, DEBUG)»* es lo que hay que tener, con *«los logs se guardan en
archivos para referencia posterior»*.

`[!]` **Y el proyecto no importaba `logging` en ningún archivo de
`src/`.** Lo único que escribía era el registro de derivaciones
(`interfaces/derivation.py:234-240`), que es otra cosa: un aviso que
alguien tiene que atender, y sólo existe cuando la política deriva. Las
99 consultas de cada 100 que **no** derivan no dejaban rastro, así que
la pregunta «¿por qué el martes contestó esto?» no se podía contestar.

**Lo que se anota es el recorrido y no la consulta**, y las dos mitades
salen de la misma Clase 2: la lámina de Monitoreo pide *«registrar
llamadas a herramientas, decisiones de agentes, errores y resultados de
los controles de seguridad»*, y la de Protección de registros pide
*«evitar almacenar información sensible innecesaria en prompts, logs y
trazas»*. El `Art. 4°` del Régimen son licencias por enfermedad y
maternidad, así que el texto de una consulta es un dato de salud de una
persona identificable. La consulta se nombra con `derivation.reference`,
que es el mecanismo que §F ya dejó resuelto para el aviso: correlaciona
entre corridas y no escribe lo que dice.

**Este módulo configura y entrega el registro, y nada más.** Qué se
anota y con qué nivel lo decide el borde, que es el que conoce el
recorrido: `interfaces/api.py`. Poner acá la regla «un marcador del
protocolo es un `WARNING`» obligaría a `common` a importar
`agents.verifier` para saber cómo se llama, o sea a que la capa de abajo
dependiera de una de arriba.
"""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

#: Cómo se llama el registro. Uno solo y con nombre propio: `getLogger`
#: devuelve el mismo objeto para el mismo nombre, que es lo que permite
#: que `logger()` se llame por consulta sin acumular handlers.
NAME = "asistente"

#: Cuánto ocupa el archivo antes de rotar, y cuántos se guardan. **Existe
#: por la misma razón que `telemetry.KEEP`**: un proceso servido escribe
#: por consulta y nadie lo apaga, así que sin tope el registro crece
#: hasta llenar el disco de la máquina que atiende.
BYTES, KEEP = 1_000_000, 3

#: El formato, con el nivel adelante para poder filtrarlo con `grep`.
SHAPE = "%(asctime)s %(levelname)s %(message)s"

#: Los handlers que este módulo pone, que son los únicos dos que puede
#: poner. `logger()` pregunta por éstos y no por `handlers` a secas,
#: porque otros enganchan los suyos en el mismo logger.
OURS = (RotatingFileHandler, logging.NullHandler)


def destination() -> Path:
    """Dónde se escribe, leído del entorno en cada llamada.

    Función y no constante por lo mismo que `telemetry.endpoint`: así un
    test lo mueve con `monkeypatch.setenv` sin parchear atributos de
    módulo, que ata el test a la forma del código en vez de a la variable
    que el despliegue usa.

    El valor por omisión es `logs/`, que es donde ya escribe el registro
    de derivaciones y que el `.gitignore` ya excluye: un segundo
    directorio para la segunda cosa que se escribe sería inventar un
    lugar donde nadie va a mirar.
    """
    return Path(os.environ.get("LOG_FILE", "logs/recorrido.log"))


def level() -> str:
    """Con qué nivel, del entorno, con `INFO` por omisión.

    `DEBUG` es el que la Clase 1 nombra para desarrollo y acá no cambia
    qué se anota sino cuánto: el borde manda `INFO` por consulta resuelta
    y `WARNING` por control de seguridad o instrumento caído, así que un
    despliegue que sólo quiera lo segundo pone `WARNING` y no toca código.
    """
    return os.environ.get("LOG_LEVEL", "INFO")


def logger() -> logging.Logger:
    """El registro, configurado la primera vez y devuelto siempre.

    `[!]` **La guarda no es una optimización.** Sin ella, cada consulta
    le agregaría un handler más al mismo logger y la línea número mil se
    escribiría mil veces. Es el modo de falla clásico de `logging` y se
    ve recién cuando el archivo ya es ilegible.

    Y pregunta por **los nuestros** y no por `handlers`, que es la forma
    obvia y está mal: `pytest` engancha sus propios `LogCaptureHandler`
    en este mismo logger, así que «tiene handlers» es verdadero antes de
    que esto haya configurado nada y el archivo nunca se abría. Lo
    encontró un test que pasaba solo y fallaba acompañado.

    `propagate` queda en falso para que esto no salga además por el
    `root`, que es quien imprime en la consola de `uvicorn`: el recorrido
    va al archivo y el traceback de una excepción sigue yendo a la
    consola, que son dos lectores distintos.

    Si el directorio no se puede crear —un disco de sólo lectura, un
    contenedor sin volumen— el registro queda **sin handler de archivo y
    con uno nulo**, y la consulta se contesta igual: no poder anotar lo
    que pasó no es razón para no contestar.
    """
    log = logging.getLogger(NAME)
    if any(isinstance(h, OURS) for h in log.handlers):
        return log
    log.setLevel(level())
    log.propagate = False
    archivo = destination()
    try:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = RotatingFileHandler(
            archivo, maxBytes=BYTES, backupCount=KEEP, encoding="utf-8"
        )
        handler.setFormatter(logging.Formatter(SHAPE))
    except OSError:
        handler = logging.NullHandler()
    log.addHandler(handler)
    return log
