# Asistente normativo para equipos directivos, Neuquén

Responde consultas sobre licencias del personal de escuelas de la provincia del Neuquén. Recibe el
caso en prosa, determina la licencia aplicable con sus condiciones y la documentación requerida, y
cita el artículo que sostiene cada dato. Cuando la evidencia no alcanza, pide el dato que falta o
se abstiene.

El informe técnico está en [`docs/informe.pdf`](docs/informe.pdf), con su fuente en
[`docs/informe.html`](docs/informe.html), y el mapa de los siete ítems
de la consigna en [`docs/ENTREGA.md`](docs/ENTREGA.md).

## Cómo correr la app

El repositorio no versiona el corpus, así que un clon recién bajado todavía no puede contestar: los
104 PDF escaneados son 56 MB y se bajan de la fuente, que es donde tienen autoridad.

    make install-deps                  # dependencias de Python
    brew install tesseract-lang        # el paquete spa, para re-OCRizar el Manual
    make fetch-corpus                  # los 4 PDF de la base
    make harvest-corpus                # las ~100 normas del índice de RRHH
    make ocr-corpus                    # rehace la capa de texto de lo escaneado
    make run-pipeline                  # parsea, arma el grafo y verifica
    make run-api                       # la interfaz en http://127.0.0.1:8000

`make` solo lista todos los atajos.

`harvest-corpus` no es opcional. `fetch-corpus` baja cuatro PDF y el EPCAPP, que es el estatuto del
escalafón General, no es uno de ellos: entra con la cosecha
(`src/rag/ingestion/sources.py:36`). Saltearla deja un corpus que parsea, construye grafo y
contesta, con el escalafón General vacío.

### El modelo

Por omisión el modelo generativo corre en la máquina, con ollama. Si hay una clave de Groq en el
entorno, el sistema usa ese proveedor y no hace falta GPU local. El proveedor remoto sirve otro
modelo bajo otro nombre, así que habilita correr el sistema pero no reproducir las mediciones.

`VERIFIER=0 make run-api` levanta la interfaz sin modelo: el recorrido funciona y la
desambiguación queda sin resolver, que es lo que el panel informa.

### Una decisión que el proyecto declara en vez de calcular

El sistema se entrega con el **índice de facetas** activo: las hojas del Manual llevan de qué
tratan, derivado de su título, y la consulta se lee en ese mismo vocabulario para elegir por dónde
entrar al grafo. Sin él, «una maestra tuvo un bebé, cuántos días le corresponden» contesta la
licencia del padre.

Lo que hay que saber antes de tocarlo es que **la regla de decisión del proyecto no ordena el
canje**: recupera tres consultas de las sesenta y rompe una abstención, y ninguna de las dos
configuraciones es mejor o igual que la otra en todo. Se entrega prendido por un juicio sobre el
dominio que está escrito en la sección 5.1 del informe, no por un número.

    FACETS=0 make check-handwritten         # la otra configuración

    # y el canje entero, sin volver a medir, porque las dos corridas están versionadas
    python scripts/decide.py data/evaluation/runs/handwritten-sin-facetas.jsonl

Cuesta una llamada al modelo por consulta —183 contra 131 sobre las sesenta— y ninguna generación
nueva, porque todas caen en la caché de `data/interim/facetas/`.

## Qué trae el clon y qué hay que construir

| viene en el clon | hay que construirlo |
|---|---|
| `data/graph/normativa.json`, el grafo entero | `data/raw/*.pdf`, los 4 documentos base |
| `data/evaluation/cases_*.jsonl`, los cuatro conjuntos de evaluación | `data/raw/rrhh/*.pdf`, las normas cosechadas |
| `data/evaluation/runs/*.jsonl`, las corridas de los cuatro brazos | `data/processed/*.json`, los pasajes citables |
| `data/interim/hyde/`, las generaciones de §M12, y `data/interim/facetas/`, las facetas leídas de cada consulta | `data/interim/`, las dos pasadas de OCR |
| `data/transcriptions/`, lo que una persona leyó de la hoja | |

El grafo está versionado y el corpus no, y es a propósito: los errores del grafo son silenciosos, y
un diff de git es lo único que convierte una relación perdida en algo que alguien lee.

## Tests

    make run-tests                     # todos
    make run-unit-tests                # los que no necesitan el corpus bajado
    make lint-code
    make check-all                     # lo que tiene que pasar antes de un commit

Los de `tests/integration/` se saltean solos si falta el corpus, así que `make run-tests` sobre un
clon limpio pasa en verde sin haber mirado un PDF. Eso es cómodo y es una trampa: un verde que no
corrió nada se parece a un verde.

## Medir

Todas dependen del grafo, porque sus preguntas salen de las relaciones que fundan una hoja: un
grafo viejo da un conjunto viejo sin avisar.

    make check-handwritten             # las 60 preguntas en registro real, el titular del producto
    make sweep                         # los 100 derivados y las métricas de la rúbrica
    make check-holdout                 # las 20 apartadas, una sola medición al cierre
    make measure-retrieval             # qué aporta cada etapa del recuperador
    make measure-hyde                  # HyDE y las consultas hipotéticas
    make measure-both                  # el índice compuesto con el grafo
    make measure-escalafon             # el filtro por escalafón
    make measure-answer                # de la pregunta a la ficha
    make verify-determinism            # corre un brazo dos veces y exige el mismo byte

La regla de decisión se aplica sobre dos corridas del mismo conjunto, para que nadie elija el
criterio después de ver el número:

    cp data/evaluation/runs/handwritten.jsonl /tmp/antes.jsonl
    # el cambio, y make check-handwritten otra vez
    python scripts/decide.py /tmp/antes.jsonl    # «acepta» o «RECHAZA», con su razón

Para comprobar el parseo de un PDF suelto, que es lo único sin atajo porque toma un argumento:

    PYTHONPATH=src uv run python -m rag.ingestion.cli verify data/raw/<archivo>.pdf

## Documentación

- [`docs/informe.pdf`](docs/informe.pdf), el informe técnico, y
  [`docs/informe.html`](docs/informe.html) su fuente, que es de donde se imprime.
- [`docs/architecture/mapa.html`](docs/architecture/mapa.html), qué hace cada archivo, en qué orden
  corren y qué escribe cada uno. Por acá conviene empezar si hace rato que no se mira el proyecto.
- [`docs/architecture/un-caso.html`](docs/architecture/un-caso.html), una pregunta de punta a punta
  con la salida real de cada etapa. Por acá conviene empezar para entender el mecanismo.
- [`docs/architecture/recorrido.html`](docs/architecture/recorrido.html), el recorrido del código
  bloque por bloque del diagrama. Para leer con el mapa al lado.
- [`docs/ESTADO.md`](docs/ESTADO.md), la foto del presente: corpus, el índice de las mediciones con
  el veredicto de cada una, decisiones vigentes y riesgos abiertos.
- [`docs/MEDICIONES.md`](docs/MEDICIONES.md), el cuaderno de laboratorio: las mediciones de §M1 a
  §M75, cada una con su protocolo y sus amenazas a la validez.
- [`docs/plan/TRIAGE.md`](docs/plan/TRIAGE.md), los tickets abiertos triados contra lo que el repo
  mide hoy.

## Seguridad

La revisión se encuadra en el OWASP Top 10 para aplicaciones con modelos de lenguaje y en el NIST
AI RMF. El detalle medido vive en `docs/ESTADO.md` §M34, el guardia de inyección, y §M36, la
revisión completa de cinco riesgos.

### LLM01, inyección de prompt

Dos clases de texto ajeno llegan al modelo, la consulta del directivo y los títulos de las hojas
que la recuperación alcanzó, y entran por la misma puerta. Cuatro medidas la cierran.

Los prompts delimitan esa entrada y la declaran dato y no instrucción
(`src/agents/verifier.py:89-91`, `:216-218`, `:507-509`). Antes del modelo, `smuggles` rechaza el
texto que traiga alguno de los marcadores con que el sistema lee la respuesta
(`verifier.py:258-262`, `:264`), y
ése fue el hallazgo de §M34: el canal de ataque es el protocolo y no la prosa normativa. La guarda
se aplica a la pregunta y a los títulos en los tres llamadores (`verifier.py:349-351`,
`:392-394`, `:601`),
que es la inyección indirecta. Y cuando algo se rechaza la llamada devuelve que no hubo juicio en
vez de limpiar el texto, porque una entrada corregida contesta una pregunta que nadie hizo
(`verifier.py:337-339`).

La salida se valida con tipos: la ficha es inmutable y rechaza campos que no corresponden, sin
soporte o de otro escalafón (`src/kg/ficha.py:142`). Y la decisión de emitir no la toma el modelo
sino once reglas ordenadas cuyo valor por omisión es derivar.

### LLM02, divulgación de información sensible

Cada consulta deja un renglón en el registro, con niveles y en archivo, con los pasos que recorrió
y la regla con que decidió la política. Lo que se anota es el recorrido y no la consulta: el
dominio son licencias por enfermedad y maternidad, así que el texto de un caso es un dato de salud
de una persona identificable. La consulta se nombra con un resumen criptográfico de ocho
caracteres, que correlaciona entre corridas y no la vuelve irrecuperable.

### Lo que no está

No hay autorización en la interfaz, de modo que quien alcance el puerto consulta y deriva, y no hay
límite de frecuencia aunque cada consulta cueste un cálculo de embeddings y treinta pares
evaluados por el reordenador. Quedan además sin revisar las vulnerabilidades de las dependencias y
la exposición del servicio que aloja el modelo.

Declarar lo que queda sin cubrir, en vez de retirarlo de la lista, es la parte de gestión que el
NIST AI RMF pide.

## Convenciones

Identificadores en inglés en todas las capas, y los términos del dominio conservan su nombre
español: `inciso`, `anexo`, `escalafon`, `ficha`. Los nombres de los atajos son verbo y después
objeto, porque un verbo suelto deja de alcanzar apenas hay dos cosas que construir. La interfaz de
usuario y la documentación, en español.

## Mediciones

Los números no viven acá. La fuente es `docs/ESTADO.md` y los atajos para volver a producirlos
están arriba.

La regla que lo sostiene se aprendió dos veces, la segunda peor que la primera: un titular estuvo
cuatro días viejo sin que nada lo contradijera a la vista, y lo delató volver a correr el barrido y
no releerlo. Así que si una cifra no la produce un comando, no va.

`scripts/measurements/` tabula y no decide. Lo que una medición usa para elegir vive en
`src/evaluation/` y lleva tests, porque todos los errores de medición del proyecto habían vivido
del otro lado.
