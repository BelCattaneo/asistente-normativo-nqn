# Recorrido del código, bloque por bloque del diagrama

**Para qué es esto.** `docs/architecture/mapa.html` dibuja seis bloques. Esto dice, para cada
uno, **qué archivo hace qué**, por dónde entra y sale el dato, y cuál es la decisión que ese
bloque toma y los demás no. Pensado para leerse con el diagrama al lado y para que alguien que
nunca vio el repo pueda seguir una consulta de punta a punta.

La regla de lectura: **cada archivo de `src/` lleva su razón escrita en el docstring**, con la
medición que la sostiene. Esto es el mapa; el porqué está allá.

```
una consulta, de punta a punta

  POST /consult ─→ interfaces/api.py ─→ graphs/flow.py
                                            │
                      ┌─────────────────────┼─────────────────────┐
                      ↓                     ↓                     ↓
                  answer.py            agents/verifier.py    policies/gate.py
                      │                     (¿contesta?)       (¿emite, pregunta
             ┌────────┴────────┐                                o se abstiene?)
             ↓                 ↓                                     │
   rag/retrievers/hybrid   kg/query + kg/ficha                       ↓
      (qué pasajes)          (qué dice la hoja)              interfaces/wording.py
                                                                     │
                                                                     ↓
                                                            interfaces/index.html
```

---

## ① Ingesta — `src/rag/ingestion/` · 13 archivos, 5.092 líneas

**Lo que hace**: de PDF escaneado de 1995 a **registros citables**. Es el bloque más grande del
repo y el que decide la calidad de todo lo demás.

| archivo | qué resuelve |
|---|---|
| `cli.py` | la cadena entera por subcomandos: `harvest`, `build`, `graph`, `verify`. Cada etapa deja su archivo en `data/processed/` y se corre sola |
| `sources.py` | la **ficha de procedencia** de cada documento: url, fecha de cosecha, volumen, el número que cada página imprime y —desde hoy— `enacted_by`, la norma que lo pone en vigencia |
| `record.py` | los modelos del dominio: `Source`, `Licence` (las 12 columnas del Manual), `Provision`. Acá viven `LICENCE_FIELDS` y el vocabulario cerrado `SITUACIONES` |
| `columns.py` · `tables.py` | el OCR de dos columnas y de cuadros: encontrar el canalón y la grilla. Lo que convirtió 19,8 s por página en 8 s |
| `regimen.py` · `estatuto.py` · `epcapp.py` | un parser por norma, porque cada una tiene su estructura (anexos e incisos, artículos, capítulos) |
| `index_tematico.py` | el índice del Manual, que es lo que cruza tema ↔ hoja |
| `swimlanes.py` | los diagramas de carriles de los circuitos |
| `verify.py` | los invariantes del corpus: lo que no se pudo ubicar **se reporta**, no se descarta |

**Entra**: `data/raw/`. **Sale**: `data/processed/*.json` — 1.667 pasajes recuperables y 255
registros estructurados.

## ② Grafo — `src/kg/` · 6 archivos, 2.181 líneas

**Lo que hace**: une los registros en **602 nodos y 438 aristas**, y contesta «dado este
artículo, qué lo condiciona, qué hoja lo tramita, qué formulario pide».

| archivo | qué resuelve |
|---|---|
| `vocabulary.py` | los tipos de nodo y de arista, **cerrados**. Una arista que no esté acá no se construye |
| `build.py` | el constructor y sus **guardas de conservación**: si los nodos no cuadran con los registros, lo dice. Acá se decide `held` —si el corpus tiene la norma— y la situación de revista normalizada |
| `norms.py` | leer «Decreto 1.429/73» de una celda de OCR y resolver **precedencia** (jerarquía, después fecha) |
| `query.py` | `closure()`: la clausura BFS desde un nodo de entrada |
| `ficha.py` | `Case` (lo que se pregunta) y `Ficha` (lo que se contesta). **El contrato**: una ficha se niega a construirse si un campo no tiene soporte. Donde las hojas discrepan, la columna queda sin contestar |
| `draw.py` | el grafo dibujado, para mirarlo |

**La decisión que este bloque toma y nadie más**: qué norma **rige** una hoja, y si el corpus la
tiene. De ahí sale la salvedad de vigencia que el directivo lee.

## ③ Recuperación — `src/rag/retrievers/` · 2 archivos, 865 líneas

| archivo | qué resuelve |
|---|---|
| `hybrid.py` | los dos brazos —BM25 y denso `e5-base`—, la fusión **RRF k=60**, el tejido por capas, el reordenador `cross-encoder` y la ventana de 30 que se corta en 5. Y **multi-query**: cada forma de preguntar aporta su ranking y se funden todos |
| `imagined.py` | el lado de la **consulta**: reescribir la pregunta al vocabulario del decreto. Dos interruptores, `MULTIQUERY` prendido y `IMAGINED` apagado, cada uno con su medición al lado |

**Entra**: una pregunta. **Sale**: pasajes ordenados, cada uno con su cita.

## ④ Resolución del caso — `answer.py`, `src/tools/`, `src/agents/`, `src/policies/`, `src/graphs/`

Es el bloque con más piezas y el que decide **qué recibe la persona**.

| archivo | qué resuelve |
|---|---|
| `answer.py` | el orquestador: busca, entra al grafo, arma la ficha y junta la **evidencia** que la política mira. Acá se calculan las brechas de datos (`_gaps`): escalafón y situación de revista |
| `tools/licences.py` · `tools/deadlines.py` | tres tools **deterministas** con property-based tests: qué licencia aplica, qué formulario, qué plazo |
| `agents/verifier.py` | el segundo agente: `gemma2:9b` por ollama, temperatura 0 y semilla fija. Contesta **dos** preguntas distintas: «¿esta ficha contesta lo preguntado?» (`judges`) y «¿cuál de estas hermanas es?» (`chooses`). Y `smuggles` rechaza una entrada que trae los marcadores del protocolo |
| `agents/draft.py` | la redacción, **sin modelo**: determinista por construcción, así que la respuesta no puede alucinar porque no genera |
| `policies/gate.py` | **11 reglas declarativas en orden**, primera que matchea gana, por omisión derivar. Cada regla trae su motivo como plantilla y su salvedad |
| `graphs/flow.py` | el recorrido `Normativo → Verificador → Política`, sin supervisor y con halting acotado. Acá vive `disambiguate` |

**La decisión de este bloque**: emitir, preguntar un dato, o abstenerse y derivar. Y es la única
parte del sistema que puede decir «no sé».

## ⑤ Evaluación — `src/evaluation/` · 8 archivos, 2.321 líneas

| archivo | qué resuelve |
|---|---|
| `metrics.py` | las cuatro métricas IR **copiadas** de `raglib` de la cátedra, más `hit_rate_at_k`, el intervalo de Wilson y el test apareado de **McNemar** |
| `rubric.py` | las cuatro de la lámina 44: Context Recall, Citación correcta, Abstención correcta, Formato/contrato |
| `scoring.py` | qué gana una respuesta: los veredictos de ficha, de conversación y de los casos sin hoja, más `conflicts` (en qué columnas las hojas citadas se contradicen) |
| `objectives.py` | **la regla de decisión**: una restricción dura (respuestas emitidas y mal) y dos niveles en orden. Acepta o rechaza un cambio sin que nadie elija el criterio después de ver el número |
| `cases.py` | el armador del set derivado de 100 y de los 108 casos sin hoja |
| `real_cases.py` | el contrato de los sets escritos a mano, con sus guardas: un caso que se contradice **no carga** |
| `sample.py` · `ranking.py` | las muestras y los objetivos de recuperación |

**Los tres sets, y qué mide cada uno**:

```
cases_handwritten.jsonl   60   contestarle a un directivo     ← el titular del producto
cases_derived.jsonl      100   encontrar una fila dado un fragmento de la fila
cases_from_law.jsonl     108   contestar desde la ley sin inventar ficha   (sin runner)
cases_holdout.jsonl       20   apartadas: se miden una vez y no deciden nada
```

## ⑥ Borde y seguridad — `src/interfaces/` · 5 archivos, 1.268 líneas

| archivo | qué resuelve |
|---|---|
| `api.py` | FastAPI. `POST /consult` toma un `Case` —y desde hoy **rechaza** el campo que no conoce en vez de perderlo—, devuelve `Reply` con la ficha, las citas resueltas, los pasos y el sello |
| `wording.py` | las cuatro ranuras de lo que se dice, por desenlace de la política. La repregunta **nombra el dato** que falta |
| `steps.py` | el recorrido que la página muestra: de dónde salió cada cosa |
| `derivation.py` | la acción final: cuando la política se abstiene, el aviso a Dirección de Personal por webhook. Es el opcional de la consigna |
| `index.html` | el chat. Un solo archivo, sin framework, con el guardia de escapado auditado por un test que recorre todo lo que entra a `innerHTML` |

## Los tres paquetes declarados y vacíos, y dónde vive su función

`src/security/`, `src/audit/` y `src/mcp/` están en el diagrama y **no tienen código**. No es un
olvido y conviene decir dónde está cada cosa:

* **seguridad** → el guardia de inyección es `agents/verifier.smuggles` y el de escapado vive en
  `index.html` con su auditoría; §M34 y §M36 los miden.
* **auditoría** → `interfaces/derivation.py` escribe el registro de lo que cruza el borde. Lo que
  **no** hay es registro de cada consulta (#105, declarado).
* **mcp** → §M30 lo midió y lo descartó: cero superficie de archivo que defender.

---

`[i]` **Cómo seguir una consulta de verdad**: `make run-api`, preguntar «se le murió el marido a
una maestra, cuántos días tiene», y abrir el bloque «De dónde sale» de la respuesta. Ahí están el
pasaje de entrada, la clausura recorrida, la hoja citada con su página y la regla de la política
que decidió — que es este recorrido, pero con los datos puestos.
