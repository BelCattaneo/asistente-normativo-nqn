# Asistente normativo para equipos directivos — Neuquén

Trabajo final de Procesamiento de Lenguaje Natural III, FIUBA.

Sistema de consulta sobre normativa del Consejo Provincial de Educación del Neuquén.
Dada una situación administrativa concreta, responde qué licencia corresponde, bajo qué
condiciones y con qué fundamento normativo, citando artículo e inciso.

## Los siete ítems de la consigna, y dónde está cada uno

| # | ítem | dónde | estado |
|---|---|---|---|
| 1 | API funcional | `src/interfaces/api.py` — FastAPI, cuatro endpoints; la interfaz en `src/interfaces/index.html` | ✅ |
| 2 | ≥ 2 agentes con comunicación dinámica | `src/agents/verifier.py` juzga lo que resuelve `src/answer.py`; el recorrido en `src/graphs/flow.py` y el mismo con LangGraph en `src/graphs/langgraph_app.py` | ✅ **sin supervisor**, con su medición (§M28) |
| 3 | RAG retriever-ranker con trazabilidad | `src/rag/retrievers/hybrid.py` — BM25 + denso, RRF, tejido por capa, cross-encoder. La trazabilidad es el contrato de `src/kg/ficha.py`: **un campo sin soporte no existe** | ✅ |
| 4 | Seguridad | filtrado de entrada (`smuggles`, `src/agents/verifier.py:243-248`, aplicado en `verifier.py:322` y `verifier.py:353`) y validación de salida contra el protocolo (`verifier.py:362`, `383-389`) (§M34); revisión completa en §M36 | 🟡 **control de acceso no está** — `#50`, declarado |
| 5 | Flujo de datos completo y modular | la cadena pasa por disco: cada etapa deja su archivo y se corre sola desde `src/rag/ingestion/cli.py` | ✅ |
| 6 | Optimización de costos/latencia | §M32: recuperar la estructura vale **la mitad del contexto a igual recall**; el caché de vectores por posición; el corte en 5 pasajes de §M19 | ✅ y el costo del reordenador —~1,5 s— se declara en vez de esconderse |
| 7 | Evaluación y métricas | las siete de la rúbrica: `src/evaluation/metrics.py` y `src/evaluation/rubric.py`, sobre **dos** sets —`make check-handwritten` las 60 en registro real, `make sweep` los 100 derivados— con intervalo de confianza y una **regla de decisión** escrita antes de medir (§M52) | ✅ con **dos resultados negativos declarados** |

**Lo que el sistema contesta hoy** se mide con **dos instrumentos, y la diferencia entre ellos es
el resultado principal del proyecto** (§M50):

| | qué mide | resuelve | precisión |
|---|---|---|---|
| **60 preguntas en registro de directivo** | contestarle a quien pregunta | **39/60 · 65%** [52-76%] | **86%** |
| 100 casos derivados del grafo | encontrar una fila dado un fragmento de la fila | 40/100 · 40% | 82% |

`[!]` **De esos 39, diez son preguntas fuera de alcance que el sistema no contesta**, y cuentan
porque no contestarlas **es** la respuesta correcta —sueldos, jubilación, concursos: el Manual no
los trata—. De las diez, **3 son un rechazo y 7 son una repregunta** (§M64). Si sólo contara el
rechazo, el titular sería **32 de 60 · 53%**. Va acá y no sólo en la fila de la rúbrica porque es el
número que se lee primero.

`[!]` **La fila de abajo es de §M56 y no se volvió a correr, a propósito.** El set derivado se
**construye** a partir de las aristas `grounded_in` (`src/evaluation/cases.py:130`), y §M60 movió
nueve de las 48, así que regenerarlo cambiaría las **preguntas** y no sólo las respuestas: el 40/100
de después no sería comparable con el de antes. Es la misma razón por la que `decides` rompe cuando
las dos corridas no cubren las mismas preguntas. Queda como control fechado.

`[!]` **Y el cambio de §M56 movió los dos números en direcciones opuestas**, que es la confirmación
más limpia de §M50: multi-query sube el set real de 31 a **36** y le baja las respuestas emitidas y
mal de 7 a **4**, y al mismo tiempo baja el derivado de 43 a 40 y su precisión de 86% a **82%**. La
misma técnica, medida con los dos instrumentos, da signo contrario — porque el set derivado premia
el match literal y fundir varias formas de preguntar se aleja de él.

`[!]` **El segundo número no describe la tarea, y eso está medido.** Las 100 «preguntas» del set
derivado son texto de la hoja que es la respuesta —el armador corta una columna de la fila que
después va a buscar— así que mide cuánto se parece un fragmento del Manual al Manual. Es la base de
§M18 a §M49 y se conserva como control; el titular del producto es el primero.

**Las cuatro métricas de la lámina 44, sobre el set que mide la tarea** (§M55), con su intervalo
porque 60 casos no sostienen más precisión que ésta:

| | | |
|---|---|---|
| Context Recall | **100%** [98-100] | 225/225 columnas, de los casos con hoja patrón que aciertan |
| Citación correcta | **68%** [56-78] | 43/63 valores con número hallados en lo que el campo cita |
| Abstención correcta | **31%** [18-49] | 10/32 **no-afirmaciones** caen en una pregunta fuera de alcance — y desde §M64 son **3 rechazos y 7 preguntas**, porque la métrica mide `not emits` y un `ASK` no emite |
| Formato/contrato | **100%** [94-100] | 59/59 fichas que el contrato dejó pasar |

**Y de las 28 respuestas que emite, 15 son completas y 13 llevan la salvedad de vigencia**: el
Manual funda esas hojas en una norma que el corpus no tiene (48 de 86, §M9). Contesta y lo avisa,
que es la diferencia entre una respuesta y una afirmación sin fuente.

El punto de operación que lo produce está decidido y escrito: reordenador prendido y **decidiendo
el orden**, 5 pasajes de entrada, `e5-base` (§M19, §M35, §M37). La configuración alternativa
acierta 5 más y se equivoca 7 más, está implementada y testeada, y se descartó con el número.

**Y uno de los dos opcionales**: la acción final disparada automáticamente, en
`src/interfaces/derivation.py` — un webhook, no SMTP, porque mandar mail pide credenciales y este
repositorio no es lugar para las credenciales de nadie. El modelo CNN/ViT preexistente **queda
afuera**: se evaluó para los diagramas de carriles y la medición lo descartó (ver abajo).

`[!]` **Lo que no se alcanzó, que va como resultado y no como omisión**: la meta de `Recall@20 ≥ 0,85`
quedó en **0,71**; la **abstención correcta no se podía medir con el set derivado**, porque sus 100
casos son contestables por construcción (§M31) —se mide desde §M53 con 10 preguntas fuera de
alcance, y da 22%—; y la **capa procedimiento de las licencias de salud está
superada por el corpus** — el Manual de 1995 manda un formulario en papel donde el CPE hoy pide SISO
y la Resolución 0411/26 (§F riesgo 1). Las tres están medidas y las tres están escritas.

## Documentación

- `docs/architecture/mapa.html` — **el mapa: qué hace cada archivo, en qué orden corren y qué
  escribe cada uno.** Por acá conviene empezar si hace rato que no se mira el proyecto.
- `docs/architecture/un-caso.html` — **una pregunta de punta a punta, con la salida real de cada
  etapa y cómo funciona cada una**: los dos brazos, la fusión, el reordenador, la clausura, la
  desambiguación, el contrato de la ficha, el juez y las once reglas. Por acá conviene empezar si
  lo que querés es entender el mecanismo.
- `docs/architecture/recorrido.html` — **el recorrido del código bloque por bloque del diagrama**:
  qué archivo hace qué, por dónde entra y sale el dato, y cuál es la decisión que cada bloque toma
  y los demás no. Para leer con el mapa al lado.
- `docs/ESTADO.md` — estado del proyecto: corpus, mediciones, decisiones vigentes y riesgos abiertos.
- `docs/plan/TRIAGE.md` — los tickets abiertos triados contra lo que el repo mide hoy: los que ya
  están resueltos con su evidencia, los que avanzaron, los cuatro que valen antes de la entrega,
  y los que se declaran medidos y rechazados.
- `docs/INFORME.md` — guion de armado del informe técnico que pide la consigna: las siete secciones,
  de dónde sale cada una, y qué falta construir antes de poder escribirla. Guarda punteros y no
  números, para que no haya un segundo lugar donde queden viejos.
- `docs/architecture/arquitectura.html` — arquitectura: diagrama, recorrido de un caso real, plan de épicas.
- `docs/architecture/epica-1.html` — qué dejó la épica ①: el corpus, los tres planes que la medición tiró
  abajo, lo que los documentos sabían de sí mismos, y el método que quedó.
- `docs/architecture/epica-2.html` — qué dejó la épica ②: la clausura, el puente entre el decreto y el
  Manual, los 46 de 86 que el grafo dejó a la vista, y las dos correcciones que §M14 y §M15 le
  hicieron a esa página.

## Puesta en marcha

### Qué trae el clon y qué hay que construir

El repositorio **no versiona el corpus**: 104 PDF escaneados son 56 MB y se bajan de la fuente, que
es donde tienen autoridad. Lo que sí viene en git es todo lo que permite **leer los resultados sin
reconstruir nada**:

| viene en el clon | hay que construirlo |
|---|---|
| `data/graph/normativa.json` — el grafo entero, una arista por línea | `data/raw/*.pdf` — los 4 documentos base |
| `data/evaluation/cases_handwritten.jsonl` — las **60 preguntas en registro real**, y `cases_derived.jsonl` los 100 del grafo | `data/raw/rrhh/*.pdf` — las 100 normas cosechadas |
| `data/evaluation/runs/*.jsonl` — las corridas de los cuatro brazos | `data/processed/*.json` — los 1.667 pasajes citables |
| `data/interim/hyde/` — las 168 generaciones de §M12 | `data/interim/` — las dos pasadas de OCR |
| `data/transcriptions/` — lo que una persona leyó de la hoja | |

**El grafo está versionado a propósito y el corpus no** — sus errores son silenciosos y un diff de
git es lo único que convierte una arista perdida en algo que alguien lee.

### La cadena, de cero

    make install-deps                  # uv sync
    brew install tesseract-lang        # el paquete `spa`, necesario para re-OCRizar el Manual
    make fetch-corpus                  # los 4 PDF de la base -> data/raw/
    make harvest-corpus                # las ~100 normas del índice de RRHH -> data/raw/rrhh/
    make ocr-corpus                    # rehace la capa de texto de lo que vino escaneado
    make run-pipeline                  # parse-corpus -> build-graph -> build-eval-set -> verify-corpus
    make run-api                       # la interfaz en http://127.0.0.1:8000

`[!]` **`harvest-corpus` no es opcional y durante un tiempo el README no lo decía.** `fetch-corpus`
baja **cuatro** PDF, y el **EPCAPP** —el estatuto del escalafón General, 160 pasajes— no es uno de
ellos: entra con la cosecha, porque ahí fue donde apareció (`src/rag/ingestion/sources.py:36`).
Saltear la cosecha deja un corpus que parsea, construye grafo y contesta, **con el escalafón General
vacío**. Es exactamente la falla que §M15 encontró y arregló, y volver a provocarla es gratis.

### Sin bajar el corpus

    make run-unit-tests                # los 687 que no necesitan los PDF
    make sweep                         # vuelve a sacar las métricas de las corridas versionadas

Los de `tests/integration/` **se saltean solos** si falta el corpus, así que `make run-tests` sobre un
clon limpio pasa en verde sin haber mirado un PDF. Eso es cómodo y es una trampa: un verde que no
corrió nada se parece a un verde.

### Y el equivalente a mano

`make` solo lista los atajos; cada receta es la línea que habría que escribir a mano.

    uv sync
    brew install tesseract-lang
    ./scripts/fetch_corpus.sh data/raw
    PYTHONPATH=src uv run python -m rag.ingestion.cli harvest
    ./scripts/reocr_manual.sh          # rehace la capa de texto del Manual (24 s, +25% palabras)
    ./scripts/reocr_harvested.sh       # lo mismo para las 38 cosechadas que vienen escaneadas
    PYTHONPATH=src uv run python -m rag.ingestion.cli build
    PYTHONPATH=src uv run python -m rag.ingestion.cli graph
    PYTHONPATH=src uv run uvicorn interfaces.api:serve --factory --port 8000

Los nombres de los atajos son **verbo y después objeto**. Un verbo suelto no alcanza: `build` a secas
parece claro hasta que entra Docker y hay dos cosas que construir. Nombrando el objeto, `build-graph`
y `build-image` conviven y se leen como se dicen.

### Medir

Cada medición del documento de estado tiene su atajo, y **todas dependen del grafo** porque sus
preguntas salen de las aristas `grounded_in`: un grafo viejo da un set viejo sin avisar.

    make measure-retrieval             # qué aporta cada etapa del recuperador (§M11)
    make measure-hyde                  # HyDE y las consultas hipotéticas (§M12) — corre sin ollama
    make measure-both                  # el índice compuesto con el grafo (§M14)
    make measure-escalafon             # el filtro por escalafón (§M16)
    make measure-answer                # de la pregunta a la ficha (§M17)
    make check-handwritten             # las 60 preguntas en registro real: el titular del producto
    make sweep                         # los 100 derivados y las métricas de la rúbrica (§M18, §M31)
    make verify-determinism            # corre un brazo dos veces y exige el mismo byte (#44)

Y la **regla de decisión** sobre dos corridas del mismo set, que es la que acepta o rechaza un
cambio sin que nadie elija el criterio después de ver el número (§M52):

    cp data/evaluation/runs/handwritten.jsonl /tmp/antes.jsonl
    # … el cambio, y `make check-handwritten` otra vez …
    python scripts/decide.py /tmp/antes.jsonl    # «acepta» o «RECHAZA», con su razón

## La interfaz

    make run-api                       # http://127.0.0.1:8000

Es **un chat y no un formulario**: el directivo escribe el caso en prosa —«una docente se casa el mes
que viene, ¿cuántos días le corresponden?»— y si falta un dato el sistema **lo pregunta diciendo qué
cambia sin él**, en una línea, en vez de pedirle que llene un campo. La ficha aparece recién cuando
hay algo fundado que mostrar, con la cita al lado de cada columna.

Dos variables de entorno, y **no están las dos apagadas**:

| variable | qué hace | por omisión |
|---|---|---|
| `MULTIQUERY=0` | **apaga** la búsqueda en varias formas a la vez: la pregunta, la pregunta más el término reescrito, y el término solo, fundiendo los rankings | **prendido** — y lo decidió la regla de §M52: sobre las 60, O1 **31 → 36** y las respuestas emitidas y mal **7 → 4**. Es la cuarta técnica de la lámina 28 y cuesta una generación por consulta, cacheada |
| `TITLES=1` | **prende la ruta por título de hoja**: cuando la recuperación de pasajes no llega a ninguna hoja o llega a la del escalafón contrario, busca entre los 86 títulos y deja que `chooses` elija | **apagado** — y lo decidió la regla de §M70: arregla «una maestra tuvo un bebé» —hoy imposible, porque esa hoja no la funda ninguna norma del corpus— y sube C1 de **4 a 5**. Con la condición de «entrada sustituida» además, C1 va a **9** |
| `LEXICAL=0.25` | **baja el peso del brazo BM25** en la fusión entre brazos; `1.0` es el RRF de la cátedra | **en 1,0** — y lo decidió la regla de §M63 midiendo: el aporte **único** del brazo léxico es **cero** de 33 casos, y bajarlo igual cuesta **O1 38 → 34** y sube C1 de 4 a 5. El denso encuentra el barrio, el léxico elige la palabra |
| `IMAGINED=1` | **prende** la reescritura concatenada a la pregunta —una sola consulta— que es otra cosa que `MULTIQUERY` | **apagado** — medido neutro en aciertos y +2 licencias equivocadas (§M50) |
| `VERIFIER=0` | **apaga** el chequeo del Verificador con `gemma2:9b` por ollama | **prendido** — y §M48 lo midió sobre los 100 casos: frena **34 fichas equivocadas y 2 correctas**, 17 a 1. Dispara donde las preguntas son difíciles: 14 de los 18 casos `nota` y sólo 5 de los 48 que copian el título |
| `DERIVE_TO=<url>` | que la derivación **cruce el borde** con un POST | sin destino: un destino por omisión sería mandar a algún lado sin que nadie lo haya puesto |

`[v]` **Y prenderlo no obliga a tener ollama.** Si el modelo no está, el Verificador devuelve «sin
juicio» —que **no** es «no»— y el sistema contesta exactamente como antes. La degradación se anota en
el recorrido como `verificador(sin juicio)`, así que se ve en «De dónde sale» en vez de suponerse.

`[!]` **Para una medición eso no alcanza, y es distinto.** El mismo «sin juicio» que el producto
maneja bien dejaría al barrido imprimiendo los números del Normativo solo como si fueran los del
producto. Así que `make sweep` **declara** qué hizo el juez en cada caso —juzgó, no había título
que juzgar, o se le preguntó y falló— y si falló en alguno lo dice en el encabezado (§M48). Con
ollama apagado, `VERIFIER=0` es lo correcto: mide el Normativo solo y lo dice.

Sin `DERIVE_TO` la derivación **queda anotada** en `logs/derivaciones.jsonl` y no sale. Esa es la red
de abajo, no la acción que la consigna pide.

`[v]` **Ese registro ya no guarda la consulta** (§M36 riesgo ①, arreglado): el aviso la nombra con
una referencia de ocho caracteres y lleva el motivo, la regla, la normativa consultada y el sello,
que es con lo que Dirección de Personal puede actuar. La referencia **correlaciona y no anonimiza**
—con una lista de preguntas candidatas se confirma una sospecha— y eso va dicho porque es lo que se
puede prometer. Lo mismo se arregló en la caché de reescrituras, que guardaba la consulta como clave
de un JSON **versionado en git** (§M67).

`[!]` **Lo que sigue sin arreglar de ese ítem es el destino**: `ToWebhook` no valida el esquema de
la URL, y `urlopen` acepta `file://`. **No apuntarlo a nada real todavía.**

## Cómo está armado el código

Seis bloques, y la cadena entera pasa por disco: **PDF → registros → los dos almacenes → ficha →
decisión → borde**. Cada eslabón es un módulo con su test y se puede correr solo; no hay un script
monolítico, y cada etapa es auditable por separado porque dejó su archivo.

**La decisión que más pesa no está en el recuperador.** Es una línea de `src/answer.py`: por qué nodo
entrar a la clausura. Entrar por el primer pasaje que resulta ser un nodo contesta desde la hoja
equivocada **11 veces de 38**; entrar por el primero cuya clausura alcanza una hoja, **3** (§M17).
Ninguna etapa del recuperador mueve tanto.

    src/rag/ingestion/columns.py   detecta el canal entre columnas y asigna texto a cada lado
    src/rag/ingestion/patterns.py  las formas con que el decreto nombra sus propias partes
    src/rag/ingestion/regimen.py   un registro por inciso, con su reglamentación pareada
    src/rag/ingestion/estatuto.py  un registro por artículo, con la norma que le da su texto
    src/rag/ingestion/epcapp.py    el estatuto del escalafón general, y el límite de su compilación
    src/rag/ingestion/record.py    el contrato de cita: qué lleva un pasaje recuperado
    src/rag/ingestion/sources.py   de dónde salió cada documento y cómo numera sus páginas
    src/rag/ingestion/tables.py    reconstruye las tablas desde las líneas dibujadas
    src/rag/ingestion/swimlanes.py ubica y recorta los diagramas de carriles
    src/rag/ingestion/harvest.py   cosecha la normativa del CPE y vigila lo que se publica
    src/rag/ingestion/index_tematico.py  el índice temático del tomo II, y en qué hoja cae cada entrada
    src/rag/ingestion/verify.py    invariantes: comprueba que no se haya perdido nada al parsear
    src/rag/ingestion/cli.py       línea de comandos: `show` para inspeccionar, `verify` para comprobar
    src/kg/vocabulary.py           qué puede decir el grafo: tipos de nodo y arista, conjunto cerrado
    src/kg/build.py                une el corpus en relaciones y comprueba que no pierda ninguna
    src/kg/norms.py                cuál de las normas que una hoja nombra trae el texto vigente
    src/kg/query.py                la clausura: qué más aplica, dado un nodo
    src/kg/ficha.py                el contrato de la respuesta: cada campo con lo que lo sostiene
    src/kg/draw.py                 dibuja la forma del grafo y una clausura, en mermaid
    src/answer.py                  junta las dos mitades: recupera, cierra el grafo y llena la ficha
    src/evaluation/cases.py        genera el set de evaluación desde el grafo, con su respuesta esperada
    src/evaluation/sample.py       de dónde sale una muestra y qué cuenta como su objetivo
    src/evaluation/scoring.py      el veredicto de una ficha: acierto, licencia errada, otro escalafón, abstención
    src/rag/retrievers/hybrid.py   el recuperador: léxico y denso, fundidos, después tejidos por capa
    src/policies/gate.py           la política: del estado del caso a una decisión, 11 reglas y sin modelo
    src/agents/verifier.py         el Verificador: juzga el trabajo del Normativo y no se lo cree
    src/tools/licences.py          lo que la norma calcula, calculado y no generado: días y antigüedad
    src/graphs/flow.py             el recorrido del caso: Normativo -> Verificador -> Política, sin supervisor
    src/graphs/langgraph_app.py    el mismo recorrido armado con LangGraph, que es lo que la rúbrica nombra
    src/interfaces/api.py          la API: una consulta entra, una ficha fundada sale
    src/interfaces/derivation.py   lo que sale del sistema cuando el sistema se niega a contestar
    src/interfaces/index.html      la interfaz: un chat, sin un solo campo para elegir
    src/evaluation/metrics.py      Recall@k, nDCG, MRR, Precision@k, y dónde cae el primer acierto
    src/evaluation/rubric.py       las otras cuatro de la lámina 44: cobertura, citación, abstención, contrato
    src/evaluation/ranking.py      cómo se nombra un pasaje y cuáles son los relevantes de un caso

`[!]` **Dos piezas están escritas, medidas y el recorrido no las llama**, y van acá y no arriba
porque la lista de arriba dice qué corre:

| | qué es | por qué no se llama |
|---|---|---|
| `src/agents/draft.py` | la respuesta fundada en prosa breve, **sin modelo** (§M28) | redacta `src/interfaces/wording.py`, que ganó: arma la respuesta en ranuras fijas y es la que la interfaz dibuja. Dos redactores es un `derived()` duplicado en la capa de presentación |
| `src/tools/deadlines.py` | fechas: cuándo vence un plazo y cuándo se vuelve al trabajo | los plazos viven en los pasos de los circuitos, y **7 de 77 están transcriptos** — es la misma ausencia que `expires_in` declara en `kg/vocabulary.py`. La tool está lista para el corpus que todavía no hay |

Es el mismo movimiento que `soonest`, HyDE y la configuración alternativa del reordenador:
**implementadas y medidas, no descartadas**. De `src/tools/licences.py` sí se llama
`resolver_formulario`, que es lo que resuelve el formulario contra el grafo cuando la respuesta
sale (`interfaces/api.py`).

Las tablas del Manual se leen con **las dos pasadas de OCR a la vez**, fundidas celda por celda:
no fallan en las mismas celdas, y el enrejado se detecta sobre el escaneo renderizado —idéntico
bajo los dos modos en las 85 tablas— así que la celda (fila, columna) es la misma caja en ambas.

`columns.py` es compartido porque los dos documentos están maquetados a dos columnas, pero
significan cosas opuestas: en el Régimen hay que **parear** las columnas (norma a la izquierda,
su reglamentación a la derecha) y en el Estatuto hay que **concatenarlas** (es un flujo, la
izquierda sigue en la derecha a mitad de oración). El módulo solo encuentra el canal; qué
significan los dos lados lo decide cada parser.

Cada página vuelve etiquetada con su `layout`, y los tres casos se tratan distinto:

| `layout` | Qué es | Qué puede hacer el parser |
|---|---|---|
| `two-column` | la maqueta esperada | partir y parear o concatenar |
| `single-column` | portadas, títulos de anexo | leer de arriba hacia abajo |
| `grid` | tablas de salarios, índices | **nada**: va a la reconstrucción de tablas |

La distinción entre los dos últimos importa: una columna única se lee en orden, una grilla no.
El módulo parte una página **en dos**, y cuando la página es una tabla lo dice en vez de
adivinar — porque el hueco más ancho de una grilla no es un canal, y partir ahí devuelve dos
mitades de tabla que se leen como prosa y son falsas. Es exactamente el daño que sufrió el
Manual cuando sus páginas de 12 columnas se aplanaron a una dimensión.

### Inspeccionar el corte

    PYTHONPATH=src python -m rag.ingestion.cli show data/raw/<archivo>.pdf
    PYTHONPATH=src python -m rag.ingestion.cli show data/raw/<archivo>.pdf --page 9

La primera forma resume el documento entero —cuántas páginas son de dos columnas, dónde cae el
canal, qué páginas quedaron como columna única—. La segunda muestra las dos columnas de una
página enfrentadas, que es la manera de ver de un vistazo si el corte quedó bien.

### Ver los registros

    PYTHONPATH=src python -m rag.ingestion.cli parse data/raw/Regimen<...>.pdf --article 9

Un registro por **inciso**, no por página ni por ventana de N tokens, porque la unidad de
recuperación tiene que coincidir con la unidad citable: si se recupera media página, la cita
«Art. 3° inciso h)» nombra algo que no existe como tal en el documento.

Cada registro lleva el texto de la norma, el de su reglamentación, y un estado que distingue
tres cosas que no son lo mismo: `regulated` (hay reglamentación), `unregulated` (el decreto
dice expresamente que no la hay) y `unpaired` (no encontramos bloque). Cuando la posición y la
etiqueta de la reglamentación se contradicen, el registro **declara el conflicto** en vez de
elegir una de las dos.

### El contrato de cita

`record.py` es la frontera entre lo que se **leyó** —un OCR sobre un escaneo de 1995, un script
agrupando coordenadas— y lo que el resto del sistema puede tratar como verdad. **Un registro
que no valida no entra al corpus: se reporta, no se arregla.**

Una provisión produce **dos** registros citables cuando está reglamentada, porque la norma y su
reglamentación son textos jurídicos distintos y la cita del segundo lo dice.

Dos campos de página, no uno: el enlace necesita el índice dentro del archivo y la cita
necesita lo impreso en la hoja, y en este corpus **no coinciden** — el Régimen no imprime
números, el Estatuto coincide, y el tomo II del Manual va 65 adelante.

### Construir el corpus

    PYTHONPATH=src python -m rag.ingestion.cli build

Parsea y deja el corpus en `data/processed/`. Hasta que esto corre, los registros existen solo
dentro de un proceso — es el artefacto que consumen el índice, el grafo y la evaluación.

| archivo | qué es |
|---|---|
| `regimen.json` · `estatuto.json` · `epcapp.json` | pasajes citables: norma y reglamentación |
| `licencias.json` | **la ficha misma**, campo por campo — las 12 columnas que el CPE tabuló |
| `procedimientos.json` | los carriles, con su recorte y si ya fueron transcriptos |
| `indice.json` | el índice temático: qué licencia existe, bajo qué escalafón y **en qué hoja** |
| `cosechadas.json` | las ~100 normas del índice, **un pasaje por página** |

Un registro por **fila**, no por página: cuatro páginas tabulan el mismo artículo dos veces, una
por situación de revista, y cada una tiene su reglamentación, sus días y su consecuencia.

Las filas que no pasan la compuerta **no entran**: se listan al final de la corrida con el motivo.
Lo que falta se lee de la hoja y se anota en `data/transcriptions/celdas.json`, con la misma forma
que los carriles — un archivo que una persona llena y el pipeline funde antes de la compuerta:

    { "Manual_de_procedimientos:70:0": { "code": "2000" } }      # documento : página : fila

Un campo en `null` es una persona diciendo que **la hoja deja esa celda vacía**, que es una
respuesta y no una lectura fallida. El archivo se valida al cargarlo —un campo que no es columna
de la plantilla se rechaza en vez de ser ignorado en silencio— y una clave que **ninguna fila
reclama** se informa al final: si alguien leyó la hoja y nada usó lo que leyó, hay que saberlo. Una tabla a la que le faltan reglas se retiene entera: nadie
puede decir a qué columna pertenece su texto, así que ahí la transcripción no corrige la fila, la
**es**.

Las cosechadas entran **planas**: la unidad citable es la página, no el artículo. Parsear cien
documentos hasta el artículo es trabajo que el POC no necesita — las cuatro que gobiernan sus
licencias se leen así de fino, las otras noventa y seis alcanza con que sean encontrables.

### Armar el grafo normativo

    PYTHONPATH=src python -m rag.ingestion.cli graph   # corpus -> data/graph/normativa.json

Une el corpus en relaciones. Separado de `build` a propósito: ése convierte documentos en
registros, éste convierte registros en relaciones, y una falla en uno no tiene que parecerse a
una falla en el otro.

Lo que resuelve es la **clausura**, que es lo que la similitud no puede dar. El `Art. 6° inciso
h)` concede la licencia deportiva y dice *«Sin reglamentación»*; la condición que hace verdadera
la respuesta —solo para justas internacionales, con constancia del Comité Olímpico— está en el
`Art. 7° inciso h)`, otro artículo que casi no comparte palabras. Ningún buscador está obligado
a traer los dos; la arista `conditions` los une **por regla**, y medido cierra 11 de 11.

| arista | qué une | cuántas |
|---|---|---:|
| `conditions` | el derecho con su condición, por la letra | 11 |
| `regulates` | la provisión con el texto que la reglamenta | 38 |
| `processed_by` | la licencia del índice con la hoja que la tramita | 76 |
| `has_procedure` | la hoja con su diagrama de carriles | 78 |
| `supported_by` | la hoja con el formulario que exige | 60 |

**El grafo se versiona, el corpus no.** Sus errores son silenciosos: si falta una arista la
clausura devuelve de menos y el verificador, que chequea contra el grafo, no puede ver la
ausencia. Un archivo en git, ordenado y con una arista por línea, es lo único que convierte una
arista perdida en un diff que alguien lee.

Por lo mismo el comando **informa lo que no pudo construir**. `expires_in` y `governs_for` están
declaradas y vacías, cada una con su motivo, y se comprueba que cada registro del corpus haya
dado su nodo: son identidades, no umbrales. Esa comprobación existe porque la falla ya ocurrió —
se versionó un grafo con 37 `regulates` donde el corpus tenía 38.

### Preguntar qué más aplica

    PYTHONPATH=src python -m rag.ingestion.cli graph --closure provision:ANEXO_II:4:b

Dado un nodo, devuelve su **clausura**: lo que lo condiciona, lo que lo reglamenta, las hojas que
lo tramitan, sus formularios y sus carriles — y **por qué** llegó a cada uno, para que una
respuesta pueda citar la regla en vez de afirmarla.

La propiedad que compra es que **el índice solo tiene que caer cerca**. La clausura entra igual
desde un pasaje, desde una hoja o desde una licencia catalogada, y llega al mismo conjunto.

No todo lo que se toca se arrastra: `supported_by` se camina en un solo sentido, porque desde
`Form. N° 002` volver atrás alcanzaría las treinta hojas que también lo piden y no comparten
nada más. Medido, la clausura tiene **mediana 1 y máximo 14** nodos sobre 369.

### Dibujar el grafo

    PYTHONPATH=src python -m rag.ingestion.cli graph --mermaid                      # la forma
    PYTHONPATH=src python -m rag.ingestion.cli graph --closure <nodo> --mermaid     # un caso

Mermaid y no una librería de imágenes: es texto, así que sale por la terminal, renderiza en
GitHub y en la página de arquitectura, y queda en git como algo que un diff puede mostrar. No
hay nada que instalar — **la materia no trae código de grafos**: Teoría 6 es solo el PDF.

La **forma** contesta qué puede decir el grafo —los tipos de nodo, cómo se conectan y cuántos
hay— y es la que muestra lo que **no** se construyó, en punteado. Un dibujo sin faltantes se lee
como un grafo completo, y el peligro de éste es justamente que una clausura corta se parece a
una entera.

Una **clausura** contesta qué más aplica, y tiene que ser chica para leerse: mediana 1 nodo,
máximo 14. Las flechas van en el sentido en que el grafo **afirma** la relación, no en el que la
clausura la recorrió: `regulates` va de la reglamentación a la norma aunque se llegue al revés.

### Recortar los diagramas de carriles

    PYTHONPATH=src python -m rag.ingestion.cli crops data/interim/<manual>.reocr.pdf

Debajo de la mayoría de las tablas, el Manual dibuja el procedimiento en carriles: uno por
actor, con cajas numeradas unidas por flechas. **El carril dice quién y el número dice cuándo**,
y aplanar eso a texto pierde las dos cosas.

**Las flechas se transcriben a mano, a propósito.** El mejor pipeline publicado para esto
recupera el **54,6% de las aristas** sobre escaneos; catorce modelos de visión llegan a **0,475
de F1 en relaciones** sobre renders limpios; y Reducto declara los diagramas fuera de alcance.
Peor: los errores son **flechas inventadas**, que es la falla que un asistente que cita un
procedimiento no se puede permitir. Setenta y siete diagramas a mano es trabajo acotado y es exacto.

El comando hace todo lo demás: los encuentra, los recorta con sus notas al pie, y después
`Diagram.problems` valida que lo transcripto sea un procedimiento coherente.

### Cosechar la normativa y vigilar novedades

    PYTHONPATH=src python -m rag.ingestion.cli harvest   # ~100 normas -> data/raw/rrhh
    PYTHONPATH=src python -m rag.ingestion.cli watch     # qué se publicó desde la última vez

Los cinco documentos de la base responden **qué** es una licencia; no dicen qué la modificó
desde 1973. El índice de Normativa RRHH del CPE lista **100 archivos más** repartidos en 14
subpáginas temáticas, y traerlos es lo que convierte un corpus congelado en 1995 en uno que
puede declarar su propia fecha de corte. El `robots.txt` del sitio **lo permite**: solo bloquea
`/wp-admin/`.

Pero ese índice **está congelado** —98 de sus 100 archivos se subieron en una sola carga en
octubre de 2022—, así que dice lo que el consejo catalogó, no lo que publicó. Para lo demás
está `watch`, que compara el `lastmod` de las ~4.600 URLs del `sitemap.xml` contra la corrida
anterior. **Informa, no actúa**: una página nueva es candidata a entrar al corpus, no una
incorporación — alguien tiene que mirar si trae normativa.

### Comprobar el parseo

    PYTHONPATH=src python -m rag.ingestion.cli verify data/raw/<archivo>.pdf

No se puede demostrar que el parseo de un decreto escaneado de 1973 sea correcto, pero sí se
puede hacer que falle con ruido. El comando corre los invariantes que los propios documentos
regalan y sale con código distinto de cero si encuentra algo:

- **conservación** — ninguna palabra puede quedar fuera de una columna ni aparecer en dos.
- **secuencia de artículos** — dentro de un mismo ámbito de numeración no puede haber saltos.
  Los anexos transcriben artículos sueltos de otras leyes, así que quedan excluidos.
- **secuencia de incisos** — las letras corren `a) b) c)` desde el principio, sin huecos ni
  repeticiones, y el alfabeto español incluye `ll` y `ñ`. Un hueco es una provisión perdida sin
  nada que lo anuncie.
- **resolución de etiquetas** — cada `Art. N°- inciso x)` de la reglamentación tiene que apuntar
  a un inciso que exista. Es el invariante más fuerte que hay: las dos columnas se tipearon por
  separado en 1973 y coinciden.
- **jerarquía** — los títulos y capítulos del Estatuto corren desde el uno, consecutivos y en
  el orden en que aparecen. Un hueco es un encabezado que el parser no reconoció, y entonces
  cada artículo debajo queda citado bajo el capítulo anterior al suyo.
- **artículos contabilizados** — en una compilación, cada número tiene que aparecer bajo alguna
  de las normas que la componen.

**Un chequeo que no corre se informa, no se calla.** Sobre el Estatuto los dos últimos no
aplican todavía, y el reporte lo dice con `!!! DID NOT RUN`: un informe limpio que no miró nada
es peor que no tener informe.

Lo que los invariantes **no** hacen es establecer verdad. Una reglamentación etiquetada con el
artículo equivocado es internamente consistente —de hecho hay una en el Régimen—, y eso solo
aparece leyendo la página. Por eso siguen haciendo falta una muestra manual por maqueta y la
revisión de los diagramas de carriles, donde no hay invariante posible.

## Tests

    uv run pytest                    # todo
    uv run pytest tests/unit         # sin necesidad del corpus
    uv run pytest -m corpus          # solo los que leen los PDF de data/raw
    uv run ruff check src tests

Los de `tests/integration/` necesitan el corpus bajado y se saltean solos si falta.

## Convenciones

**Idioma.** **Identificadores en inglés, en todas las capas** —Python y el JavaScript de la página—, y los términos del dominio conservan su nombre español: `inciso`, `anexo`, `escalafon`, `ficha`. **La prosa va donde ya está, y eso es una decisión y no un descuido**: medido por marcadores, `kg` y `rag` tienen sus docstrings en inglés (881 y 2.109 contra 88 y 80) y `policies`, `agents` e `interfaces` en castellano (537 contra 20 en `interfaces`). Unificarla es un diff de miles de líneas sobre el razonamiento medido del proyecto, con riesgo de perder matices y cero efecto en lo que el sistema hace. Si alguna vez se unifica, el destino es **inglés** —es el lado chico— y es trabajo de después de la entrega.
usuario y la documentación del proyecto, en español.

## Mediciones

`scripts/measurements/` contiene los scripts que sustentan los números del documento de estado:
degradación OCR por documento y por página, comportamiento del cross-encoder en español, y el
embedder — que en español no degrada sino que **invierte**, poniendo el pasaje irrelevante por
encima del relevante.

`M10` compara cinco embedders sobre dos muestras: cuatro preguntas escritas a mano, difíciles a
propósito, y veinticuatro **derivadas del grafo** sin intervención. Su protocolo y sus amenazas a
la validez —el tokenizador que lisiaba a BM25, las dos oportunidades por pasaje, y que un título
no es una pregunta— están auditadas una por una en `docs/ESTADO.md` §M10.

`M11` mide qué aporta cada etapa del pipeline híbrido sobre esas mismas dos muestras, y es el
`Weighted/RRF gain` que pide la rúbrica de Teoría 1: fusionar los dos brazos suma **+2 casos sobre
BM25 y +5 sobre el denso**, de 24. Deja tres resultados incómodos anotados en `docs/ESTADO.md`
§M11 — el reordenador **no gana un caso en tres corridas** y quedó apagado por omisión; el
lematizado español **costaba** un caso por dilución de IDF y se retiró; y la *diversidad por
documento* que prescribe la rúbrica, implementada como tope, es la peor de las tres variantes en
este corpus. A diferencia de M10, llama al módulo que se entrega y no a una copia: una medición de
una reimplementación mide la reimplementación.

`M14` es la única que ejercita **las dos mitades**: compone el índice con el grafo y mide el criterio
que la arquitectura declara — *«el índice solo tiene que caer cerca»*. **Esa propiedad no está**:
pasar del criterio exacto al de vecindario gana **un caso**, porque la mitad de lo que el recuperador
devuelve no está en el grafo y porque los incisos hermanos de un artículo no están conectados. Lo
que el grafo sí compra es **completitud** —3 de 4 casos no seleccionados dan una clausura que llega
a la hoja, el formulario y los carriles—, así que la precisión del recuperador importa **más** de lo
que la arquitectura decía, no menos.

`M17` es la única que mide **lo que el directivo recibiría**: de la pregunta a la ficha, con el
criterio de si la ficha sale sobre la licencia correcta. **33 de 42**, con **3 fichas
confiadamente equivocadas** y 6 que dicen que no pueden. La decisión que más pesa no es ninguna
del recuperador sino **por qué nodo entrar a la clausura**: entrar por el primer pasaje que resulta
ser un nodo contesta desde la hoja equivocada 11 veces de 38, y entrar por el primero cuya clausura
alcanza una hoja lo hace 3. Es la primera etapa que falla **llena** en vez de ruidosamente.

`M15` sale de ahí: midiendo la composición apareció que **el escalafón general no tenía norma** —0 de
24 hojas fundadas, 0 pasajes recuperables, y un filtro por escalafón que vaciaba el corpus—. Su
estatuto, el **EPCAPP**, estaba en `data/raw/rrhh/` desde la cosecha de las cien normas mientras
`sources.py` seguía diciendo que el corpus no lo tenía. Leído: **17 de 24 hojas fundadas, 160
pasajes recuperables**, y la lección de que ampliar el grafo **compra recuperación y no clausura** —
152 de sus 160 provisiones quedaron sin arista.

La sección de M12 se reescribió una vez: la primera versión definía el objetivo de cada caso por
`(artículo, inciso)` sobre todo el corpus, y el Estatuto tiene sus propios artículos — hasta 17
pasajes ajenos contaban como acierto. Sobreestimaba todas las variantes. La corrección y lo que
movió están en la tabla de amenazas de §M11.

`M12` mide **HyDE**, la técnica que la materia propone (lámina 28) para el agujero que §M11 dejó a
la vista. **Funciona** — las 4 preguntas en registro coloquial pasan de 2/4 a **4/4**, y el brazo
denso solo llega a 4/4 con mediana 1 — pero lo decide **una capacidad del generador que aparece
entre 4B y 9B**: con `gemma2:9b` acierta el término formal (`licencia por matrimonio`), con
`gemma3:4b` contesta `maternidad` y con `qwen2.5:3b` contesta `Vacaciones`. Por debajo del umbral
la etapa **daña**, porque un término adyacente equivocado es peor que ruido.

La sección se escribió dos veces: la primera concluyó lo contrario midiendo con un solo generador
de 3B. El error no fue de cálculo — fue medir una técnica con el componente del que depende puesto
en su peor valor, y la corrección es el hallazgo. Las 168 generaciones de los tres modelos están
versionadas en `data/interim/hyde/`, así que `make measure-hyde` corre sin ollama.

### De §M18 en adelante: el entregable, no el recuperador

Las de arriba miden **etapas**. De §M18 en adelante lo que se mide es **lo que el directivo recibe**,
y ahí casi todos los hallazgos son incómodos. Una línea cada una, el detalle en `docs/ESTADO.md`:

| | |
|---|---|
| §M18 | el set de 100 casos, y lo que el andamio de 42 estaba tapando: **38 de sus 42 preguntas eran de la forma más fácil** |
| §M19 | el punto de operación —reordenador, 5 pasajes, `e5-base`— y tres decisiones que el criterio viejo había torcido |
| §M20 | **el puntaje mismo, que era lo único sin tests.** Aceptaba la hoja del otro escalafón como acierto |
| §M21 | una revisión externa, y qué sobrevivió a verificarla: una de sus críticas **falsificó un número nuestro** |
| §M22 | el entregable medido por primera vez, y una abstención que es una decisión y no una falla |
| §M23 | por qué la ficha salía a medias, y que **no era el recuperador** |
| §M24 | las 42 abstenciones, una por una. **«Sin hoja» nunca significó que el Manual no documente la licencia** |
| §M25 | 108 casos para el 81% del grafo, y **cuánto copia la pregunta medido como variable**: del 33% sin copiar nada al 89% copiando la mitad |
| §M26 | `resolver_circuito()` **no se construye**, y por qué eso vale más que construirla |
| §M27 | la política gobierna, y lo primero que midió fue **contra sí misma** |
| §M28 | el Verificador, y el único lugar donde un LLM gana algo. **Seis cosas que el plan pedía no sobrevivieron** |
| §M29 | el orden de las 11 reglas, y dos señales que **a propósito** no se alimentan |
| §M30 | MCP queda afuera: el ataque del que defiende ya es imposible acá, verificado por AST |
| §M31 | las cuatro métricas de la rúbrica que estaban computadas y **sin nombre** |
| §M32 | **la tesis, medida**: recuperar la estructura vale la mitad del contexto a igual recall |
| §M33 | el set de evaluación estaba viejo, y **la guarda que lo encontró es la de `#44`** |
| §M34 | el guardia de inyección: **el canal era el protocolo, no el corpus** |
| §M35 | el reordenador **pisaba** el orden tejido, y la configuración que teníamos era la peor de las tres |
| §M36 | revisión de seguridad: cinco riesgos, **y el primero ya estaba advertido en §F** |
| §M37 | la decisión del reordenador, y la tabla que faltaba: **precisión sobre cobertura, 87% contra 79%** |
| §M38 | los reparos no salían del sistema, y la señal más filosa medía el eje equivocado |
| §M39 | el Verificador caza lo que §M38 dejó pasar, **y se prende** |
| §M40 | buscar por título de hoja no sirve, y **el 53% que parecía bueno era circular** |
| §M41 | el EPCAPP se leía por artículo y **seis licencias compartían un nodo** |
| §M42 | dieciséis fichas correctas que el directivo no veía, y la regla que las frenaba |
| §M43 | «no saber el escalafón cambia la respuesta» **no estaba implementado** |
| §M44 | el sexo del agente **no es un dato preguntable**, y el corpus lo demuestra |
| §M45 | nombrar la norma volvió el reparo verificable, **y era falso en la mitad** |
| §M46 | un espacio del lado equivocado del punto **borraba una norma sin dejar rastro** |
| §M47 | el titular del informe **no salía de nada que viva en el repo** |
| §M48 | el titular es reproducible —86%— y **toda la diferencia es una regla**: el Verificador |
| §M49 | el 20% del índice no podía ser entrada, y el embudo por **resultado**: entrar en el top 5 da ficha correcta el 100% de las veces |
| §M50 | **el set no medía la tarea**: las 100 «preguntas» son texto de la hoja que es la respuesta, y por eso dos días de arreglos no movían nada |
| §M51 | desambiguar no es preguntar sí o no por cada hermana: **elegir entre todas**, y por número porque una tilde del escaneo rompía la igualdad |
| §M52 | **la regla de decisión**: una restricción dura y dos niveles en orden, escritos antes de medir. Y la restricción era 5 y no 3 |
| §M53 | «Abstención correcta» tenía denominador **1**, y mide **7 de 10** — pero el mecanismo no es un chequeo de alcance |
| §M54 | **doce hojas citaban igual que otra**, y las que comparten cita son una fila por situación de revista |
| §M55 | las cuatro de la lámina 44 sobre el set que mide la tarea, y **la ficha a medias era esa ambigüedad**: 21 de 21 |
| §M56 | la situación de revista y **multi-query**: O1 31 → 36 y C1 7 → 4, con el mismo cambio bajando el set derivado |
| §M57 | veinte preguntas **apartadas**, medidas una vez: 0 de 14, y la causa son las hojas sin provisión y no el sobreajuste |
| §M58 | **el decreto que el corpus tenía sin saberlo** —1853/58 es el EPCAPP— y por qué la salvedad no se movió: la precedencia elige una ley de procedimiento |
| §M59 | **el modelo en el recorrido vale 14 a 0** —`p < 0,001`, el único efecto significativo del proyecto— y mi predicción estaba al revés |
| §M60 | **los días estaban bien y la cita mandaba a otro artículo**: el Manual trae dos columnas y se leía la que reglamenta, no la que concede — 21 → 24 de 34, O1 36 → 38 |
| §M61 | **mi propio arreglo colgó una hoja de un texto de maternidad** —existir en el grafo no es ser correcto— y las 60 no lo vieron porque todas sus preguntas nombran la licencia |
| §M62 | **latencia y tokens: el sistema los tenía y los tiraba** — 131 llamadas, 18.727+1.223 tokens, mediana 1,19 s; y el portón de dominio rechaza una pregunta buena por seis milésimas |
| §M63 | **el brazo léxico no aporta un caso propio y bajarle el peso cuesta cuatro**: el denso encuentra el barrio, el léxico elige la palabra |
| §M64 | **preguntar en vez de derivar vale un caso, no diecinueve** — y deja dos límites escritos de la regla de decisión, más una métrica que cambió de significado |
| §M65 | **elegir la entrada con el término formal**: cuatro veredictos se mueven y se cancelan — revertido, con sus dos modos de falla medidos |
| §M66 | **preguntaba «¿docente o general?» a quien escribió «una maestra»** — el mapa de roles estaba del lado que mide; y el arreglo obvio, que además filtra, da una licencia equivocada afirmada |
| §M67 | **una revisión externa, tres defectos reales**: la caché guardaba las consultas en git, un JSON truncado tiraba toda consulta, y la copia de LangGraph no terminaba ni recorría lo mismo |
| §M68 | **la regla de decisión rechazaba los dos puntos de operación del propio proyecto** — la tasa de canje estaba medida cuatro veces y una sola desigualdad las reproduce |
| §M69 | **el titular baja a 39 porque uno de los 40 contestaba de la mitad equivocada** — los días coincidían y la antigüedad no, y el arnés lo premiaba |
| §M70 | **la ruta por título de hoja, construida y rechazada**: arregla la licencia más preguntada del dominio y cuesta una equivocada de más |

**Once veces una métrica decidió una conclusión en este proyecto**, y están numeradas una por una
—la sexta en §M27, la octava en §M28, la novena en §M31, la undécima en §M35—. No es una anécdota: es
el resultado metodológico que el informe lleva adelante. Y la numeración misma se corrigió una vez:
lo que se había celebrado como *«séptima vez, y la primera a favor»* era **la octava, y en contra**
(`docs/ESTADO.md:1855`).

`[!]` **Y un número de este README puede quedar viejo igual.** Los titulares de §M31 estuvieron cuatro
días desactualizados sin que nada los contradijera a la vista: lo que los delató fue **volver a correr
el barrido**, no releerlos. Para cualquier cifra que importe, la fuente es `docs/ESTADO.md` y el
comando es `make sweep`.

Y volvió a pasar, con la misma forma y peor causa: el titular *«52 aciertos, 8 equivocadas, 87%»*
no sólo estaba viejo —era de un cálculo **a mano**, porque el barrido no guardaba la decisión de la
política y no había cómo recalcularlo (§M47)—. Desde §M48 sale de cada corrida, con el Verificador
adentro y declarando si el juez juzgó. La lección se repitió en el mismo lugar, así que la regla
ahora es más dura: **si una cifra de este archivo no la produce un comando, no va.**
