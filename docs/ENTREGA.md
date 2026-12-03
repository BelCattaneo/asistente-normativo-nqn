# Los siete ítems de la consigna, y dónde está cada uno

| # | ítem | dónde | estado |
|---|---|---|---|
| 1 | API funcional | `src/interfaces/api.py` — FastAPI, cuatro endpoints; la interfaz en `src/interfaces/index.html` | ✅ |
| 2 | ≥ 2 agentes con comunicación dinámica | `src/agents/verifier.py` juzga lo que resuelve `src/answer.py`, y el recorrido entre los dos está en `src/graphs/flow.py` | ✅ **sin supervisor**, con su medición (§M28) |
| 3 | RAG retriever-ranker con trazabilidad | `src/rag/retrievers/hybrid.py` — BM25 + denso, RRF, tejido por capa, cross-encoder. La trazabilidad es el contrato de `src/kg/ficha.py`: **un campo sin soporte no existe** | ✅ |
| 4 | Seguridad | [**Seguridad**](#seguridad) mapea el OWASP LLM y el NIST AI RMF de la Clase 2 contra el código: separación instrucción/dato, `smuggles` contra los marcadores del protocolo —**también sobre los títulos del corpus**, que es la inyección indirecta—, validación de salida con Pydantic, el Policy Gateway como paquete propio, privilegios mínimos con guarda por AST, el **registro por consulta** de la lámina de Monitoreo —con el recorrido y sin el texto— y el texto de la consulta que **no se persiste** | 🟡 **dos ausencias declaradas**: control de acceso (`#50`) y límite de frecuencia |
| 5 | Flujo de datos completo y modular | la cadena pasa por disco: cada etapa deja su archivo y se corre sola desde `src/rag/ingestion/cli.py` | ✅ |
| 6 | Optimización de costos/latencia | §M32: recuperar la estructura vale **la mitad del contexto a igual recall**; el caché de vectores por posición; el corte en 5 pasajes de §M19 | ✅ y el costo de cada etapa se declara en vez de esconderse |
| 7 | Evaluación y métricas | las siete de la rúbrica: `src/evaluation/metrics.py` y `src/evaluation/rubric.py`, sobre **dos** sets —`make check-handwritten` las 60 en registro real, `make sweep` los 100 derivados— con intervalo de confianza y una **regla de decisión** escrita antes de medir (§M52) | ✅ con **dos resultados negativos declarados** |

**Lo que el sistema contesta hoy** se mide con **dos instrumentos, y la diferencia entre ellos es
el resultado principal del proyecto** (§M50):

| | qué mide | resuelve | precisión |
|---|---|---|---|
| **60 preguntas en registro de directivo** | contestarle a quien pregunta | **41/60 · 68%** [56-79%] | **87%** |
| 100 casos derivados del grafo | encontrar una fila dado un fragmento de la fila | 40/100 · 40% | 82% |

`[!]` **De esos 41, diez son preguntas fuera de alcance y el sistema contesta una sola**, y cuentan
porque no contestarlas **es** la respuesta correcta —sueldos, jubilación, concursos: el Manual no
los trata—. De las nueve que no contesta, **3 son un rechazo y 6 son una repregunta** (§M64). Si sólo contara
el rechazo, el titular sería **35 de 60 · 58%**. Va acá y no sólo en la fila de la rúbrica porque es el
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
| Context Recall | **100%** [99-100] | 256/256 columnas, de los casos con hoja patrón que aciertan |
| Citación correcta | **68%** [56-78] | 43/63 valores con número hallados en lo que el campo cita |
| Abstención correcta | **31%** [17-49] | 9/29 **no-afirmaciones** caen en una pregunta fuera de alcance — y desde §M64 son **3 rechazos y 7 preguntas**, porque la métrica mide `not emits` y un `ASK` no emite |
| Formato/contrato | **100%** [94-100] | 59/59 fichas que el contrato dejó pasar |

**Y de las 31 respuestas que emite, 16 son completas y 15 llevan la salvedad de vigencia**: el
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
quedó en **0,65**; la **abstención correcta no se podía medir con el set derivado**, porque sus 100
casos son contestables por construcción (§M31) —se mide desde §M53 con 10 preguntas fuera de
alcance, y da 31%—; y la **capa procedimiento de las licencias de salud está
superada por el corpus** — el Manual de 1995 manda un formulario en papel donde el CPE hoy pide SISO
y la Resolución 0411/26 (§F riesgo 1). Las tres están medidas y las tres están escritas.

**Y dos cosas que el plan pedía y no están, porque se decidieron y no porque falte tiempo.** *Exponer
las tools por **MCP***: el argumento del plan es que la indirección impide que una instrucción
inyectada en un documento alcance el sistema de archivos, y es correcto — pero esa indirección **ya
la da la firma de la función**, y está verificado por AST que en `src/tools/` no hay superficie que
alcanzar (§M30). MCP defendería un ataque que acá no es posible, y agregaría un servidor al borde.
Desde ahora lo sostiene una guarda y no una medición: `tests/unit/test_tools_surface.py`. Y un
**vector store**: `chromadb` salió de las dependencias junto con otras siete que no se importaban en
ninguna parte (`pyproject.toml:29-37`). Son 1.713 pasajes en el índice, 1.363 de los que el recuperador sirve, y los vectores entran en memoria —el
brazo denso es un producto de matrices, `src/rag/retrievers/hybrid.py:801`—, así que un servicio
aparte sería latencia e instalación sin nada que comprar.
