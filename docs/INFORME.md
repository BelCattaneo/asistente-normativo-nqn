# Informe técnico — guion de armado

Esto **no es el informe**: es el índice que pide la consigna, con el lugar exacto de donde sale cada sección y lo que todavía falta. Existe para que escribir el informe sea ensamblar y no buscar.

**Regla de este archivo: guarda punteros, no números.** Toda cifra vive en un solo lugar —`ESTADO.md` o el docstring del módulo que la mide— y acá solo se dice dónde. Duplicar números crea un segundo sitio donde quedan viejos, que es la falla que §M10 y §M11 ya pagaron: §M10 afirmaba que el lematizado mejoraba BM25 y §M11 midió lo contrario sobre un corpus tres veces más grande.

## Qué pide la consigna, literal

`PLN3/Teoria1/Clase1_PLN3.pdf`, lámina 4:

> El repositorio deberá contener: **Código funcional y modular, con nivel de preproducción.** **Informe técnico en PDF**, que incluya: Objetivo del proyecto · Arquitectura general: diagrama de flujo y descripción de los componentes · Implementación técnica: herramientas utilizadas y módulos principales · Evaluación: métricas de desempeño de modelos, agentes y RAG · Resultados y ejemplos · Conclusiones y posibles mejoras futuras · Planificación del equipo, en caso de trabajo grupal: tabla con tareas, responsables y estado.
>
> Además, **presentación final de 15 minutos**, en la que se expongan los resultados más relevantes y se muestre cómo la solución podría aplicarse en un contexto real.
>
> El código y el informe deberán entregarse **a más tardar el día correspondiente a la Teoría 7**. Las entregas fuera de término tendrán una **penalización de 2 puntos**.

Entrega por mail a ambos docentes, con el acceso al repositorio. Hay además un test de opción múltiple, y la nota global es Proyecto + Test + Encuesta del grupo.

## Las siete secciones, y de dónde sale cada una

### 1 · Objetivo del proyecto

| | |
|---|---|
| sale de | `ESTADO.md` §A2 «Qué es el proyecto», y §A1 para el encuadre contra la consigna |
| el diagnóstico que lo motiva | `ESTADO.md` §C3 «El hueco» — qué hacen los sistemas desplegados de Tlaxcala y España y qué escalón no atraviesan |
| falta | nada |

La tesis del informe conviene que sea la de §C3 y no «hicimos un asistente»: lo que el proyecto mide es **el escalón previo** —normativa en documentos cuya estructura se destruyó en la digitalización— y hay dos demostraciones independientes de que el cuello de botella es el corpus y no el recuperador (§F riesgo 1).

### 2 · Arquitectura general: diagrama de flujo y descripción de componentes

| | |
|---|---|
| diagrama | `docs/architecture/arquitectura.html` §2, en SVG — las siete capas y el flujo entre ellas |
| descripción | el mismo archivo, §3 a §9, una sección por capa |
| alcance | §1 del mismo archivo: qué normativa entra, cuál se cosecha, cuál queda afuera |
| lo que la página corrige de sí misma | **§6 y §7 llevan nota marcada**: el supervisor y MCP eran plan y la medición los descartó (§M28, §M30). El informe tiene que describir **lo construido** —dos agentes, tres nodos, ninguno coordinador— y puede usar el plan descartado como evidencia de método |
| falta | nada de redacción. Las siete capas están construidas; la única que no cierra entera es la de seguridad, por el control de acceso (`#50`) |

### 3 · Implementación técnica: herramientas y módulos principales

| | |
|---|---|
| herramientas | `arquitectura.html` §12, 19 librerías con el por qué de cada una, y §11 qué se dockeriza y qué no |
| módulos | `README.md` §«Cómo está armado el código» — el mapa de `src/` archivo por archivo |
| lo que se decidió no usar | `ESTADO.md` §E: sin fine-tuning (lo manda la consigna) y sin modelo de visión documental, con la medición que lo justifica |
| falta | nada de redacción. El mapa de `README.md` está al día, `src/evaluation/` incluido |

### 4 · Evaluación: métricas de modelos, agentes y RAG

La sección más fuerte, y ya no la más incompleta: las siete métricas de la rúbrica corren y **tres de ellas informan un resultado negativo**, que es lo que hay que animarse a escribir.

| | |
|---|---|
| **RAG** | `ESTADO.md` §D, mediciones **M1 a M48**. Cada una con su método, su resultado y **su tabla de amenazas a la validez auditada una por una**. Las que conviene nombrar: §M14 compone las dos mitades; §M15 descubrió que el escalafón general no tenía norma; **§M19 fija el punto de operación** y **§M35 lo vuelve a abrir** —el reordenador pisaba el orden tejido, y las tres configuraciones dan tres informes distintos—; y **§M20 es la auditoría del instrumento**, que encontró el puntaje aceptando la hoja del otro escalafón |
| **la tesis del proyecto, medida** | **§M32**: recuperar la estructura vale *la mitad del contexto a igual recall*, con el brazo crudo como control. Es lo que convierte «parseamos bien los PDF» en un resultado y no en una tarea |
| **modelos** | §M3, §M4, §M5 (los dos cross-encoders) y §M10 (los cinco embedders). **Citar §M10 junto con §M19**: §M10 ordenó los embedders por separación controlada y §M19 los remidió contra lo que el sistema produce, dándolos vuelta. Las dos juntas **son** el hallazgo metodológico; §M10 sola afirma lo contrario de lo que el código hace |
| **lo que la rúbrica pide por nombre** | lámina 43: `per_doc_cap`, citas `[source, p. X]`, Precision@k, Recall@k, nDCG, MRR. Lámina 44: la lista completa en seis familias, incluido `Weighted/RRF gain`, que §M11 reporta |
| **agentes** | **épica ④ cerrada.** Tres tools deterministas con property-based tests (`src/tools/`), la política como 11 reglas declarativas con su orden medido (`src/policies/gate.py`, §M29), el grafo `Normativo → Verificador → Política` sin supervisor y con halting acotado (`src/graphs/`, §M28), y la respuesta fundada **sin modelo**. Dos ítems quedaron afuera con su número: `resolver_circuito` (§M26, 7 de 77 circuitos) y MCP (§M30, cero superficie de archivo que defender). **Lo que más vale contar: seis cosas que el plan pedía no sobrevivieron a medirlas** |
| **la respuesta del LLM** | **las cuatro están nombradas y corriendo** (§M31, `src/evaluation/rubric.py`): Context Recall, Citación correcta, Abstención correcta y Formato/contrato. Dos de ellas informan un resultado incómodo y hay que contarlo como tal: **Formato/contrato = 100% porque `Ficha` se niega a construirse**, no porque el formato esté bien escrito; y **Context Recall = 100% porque `fill` transcribe la hoja**, así que lo que informa es la ausencia de dos modos de falla y no un logro (§M55). `[!]` **Abstención correcta ya no es 0 y ésa es la corrección más grande de esta sección**: era 0 de 47 porque el set derivado no la puede medir —sus 100 casos salen de aristas `grounded_in` y son contestables por construcción (§M22)— y desde §M53 se mide con **10 preguntas fuera de alcance**: **7 de 32, 22%**. Lo que el número dice es que de lo que el sistema se niega a contestar, sólo una parte es legítimamente incontestable; el resto son casos que debía contestar. Las cifras exactas salen de cada corrida (§M48) y no se copian acá, que es la regla de este archivo |
| **seguridad — el ítem 4** | §M34 (el guardia de inyección, con su control) y §M36 (la revisión entera: cinco riesgos, tres sin arreglar). **No tiene sección propia en el índice de la consigna**: va en Implementación técnica o en Arquitectura, y conviene decidirlo antes de escribir para que no quede repartido en las dos |
| `[v]` **el punto de operación** | **decidido** (§M37): el reordenador **decide** el orden, y los cuatro titulares de §M31 son los que rigen. **Las cifras van en §M31 y §M47 y no acá** — este renglón llevaba cinco inline contra la regla de arriba, y quedaron viejas: eran de un cálculo a mano anterior a §M42, que cambió cuántos casos emiten, y §M48 las volvió reproducibles. La configuración alternativa queda en el informe como el canje que se evaluó y se rechazó, con su tabla |
| `[v]` **con qué número abre la Evaluación** | **decidido, y la medición lo decidió por nosotros.** Abre con **los dos instrumentos y la brecha**, porque la brecha *es* el hallazgo: §M50 midió que las 100 «preguntas» del set derivado son texto de la hoja que es la respuesta, así que ese set mide «encontrar una fila dado un fragmento de la fila» y no la tarea. El titular es **38 de 60 en registro de directivo, 63% [51-74], precisión 86%** (§M60), con el set derivado al lado como control (40% y 82%, medido en §M56) y la explicación de por qué difieren. Las tres opciones que este renglón ofrecía —promedio, realistas, las dos— eran las **tres del set equivocado**; elegir entre ellas era elegir cómo presentar un número que no describía el producto |
| **el Verificador, como resultado y no como etapa** | §M48 lo midió sobre los 100: frena **34 fichas equivocadas y 2 correctas** —17 a 1— y dispara **donde las preguntas son difíciles**: 14 de los 18 casos `nota` y sólo 5 de los 48 que copian el título. Es el mejor número del informe para defender que el segundo agente no es decorativo, y la forma de contarlo es junto a §M25: la pregunta fácil casi no lo necesita |
| **la conversación, medida por primera vez** | §M48. Los 21 casos que esperan una repregunta se puntuaban por una ficha que medía una pregunta que el caso nunca hizo (`#82`). Ahora se juega el turno declarado: **12 de 21 piden el dato correcto**, 2 contestan sin preguntar —eligen una de dos licencias solos— y **con el dato dicho acierta 8 de 11**, o sea que la repregunta desbloquea. Es el ejemplo concreto del HITL que la consigna pide mostrar |
| falta | **nada.** Esta sección se puede escribir |

Lo que conviene destacar de esta sección, porque es lo que no se ve en un informe corriente: **hay hallazgos que contradicen decisiones propias anteriores y están documentados como tales** — el lematizado que se retiró, el reordenador que no gana un caso en tres corridas, y el objetivo de medición mal definido que sobreestimaba todas las variantes (§M11).

### 5 · Resultados y ejemplos

| | |
|---|---|
| qué dejó cada etapa | `docs/architecture/epica-1.html` (el corpus: 1.667 pasajes citables, 86 licencias) y `epica-2.html` (el grafo: qué une y qué deja a la vista) |
| el resultado que más vale | `epica-2.html` §3: cuántas hojas descansan en una norma que el corpus no tiene — se puede contar por primera vez |
| el ejemplo punta a punta | **ya existe**: `src/answer.py` con `make measure-answer` devuelve la ficha completa con el pasaje por el que entró y lo que la clausura alcanzó (§M17). Para la presentación conviene uno que **acierta** y uno que **abstiene**, porque abstenerse bien es un resultado y no una falla |
| el producto, que ahora se puede mostrar | `make run-api` y la interfaz: un chat donde el directivo escribe el caso en prosa y **el sistema pregunta lo que falta diciendo qué cambia sin ese dato**. Es la diferencia entre un pipeline y algo que un equipo directivo usa, y no estaba en este guion porque no existía |
| el recorrido de un caso, paso por paso | `docs/architecture/mapa.html` — un caso real con el puesto del pasaje correcto en cada una de las ocho etapas. Es el mejor material para la sección, porque muestra el sistema **fallando** y explica por qué |
| la abstención que cruza el borde | `src/interfaces/derivation.py`: cuando la política se abstiene, el aviso a Dirección de Personal con el caso, la regla y **el sello de vigencia**. Es el opcional de la consigna y es la respuesta a «¿y si no sabe?» |

### 6 · Conclusiones y posibles mejoras futuras

| | |
|---|---|
| material | `ESTADO.md` §F: riesgos, preguntas sin responder, recorte de alcance y **mediciones pendientes** |
| mejoras futuras concretas | §F «Mediciones pendientes»: query rewriting y decomposition (las otras dos de la lámina 28), darle nodos al Estatuto del Docente, y **Freshness**, que es la métrica del problema de vigencia y sigue sin medir. En §E, el barrido de cinco embedders que se recortó y el Tramitador (épica ⑧) |
| mejoras futuras que son deuda y no idea | **`#50` control de acceso** —autorización durante la recuperación y no solo en el borde— y **`#51` event-sourcing con replay**, los dos de la épica ⑥ y los dos sin hacer. Y **los tres refuerzos de seguridad que §M36 deja diseñados y sin escribir**: lista blanca de esquema en el webhook, no persistir el texto de la consulta, redactar identificadores. Van acá con su razón, no omitidos |
| **contestar desde la ley** | la mejora futura más grande y la menos visible: **231 de las 284 provisiones del grafo no tienen hoja**, así que el sistema las encuentra y las declina. §M24 dejó los casos y el scoring; falta el camino de respuesta. Es lo que haría que la herramienta sirva para la normativa de personal entera y no solo para lo que el Manual tabula |
| falta | **escribirla.** Es la única sección puramente de redacción, y conviene al final |

### 7 · Planificación del equipo

| | |
|---|---|
| material | `arquitectura.html` §13 «Plan: épicas y tareas», y el estado real en `ESTADO.md` §«Las épicas ①–⑤ quedan cerradas» más la tabla de la épica ⑥ |
| el tracker | 57 issues cerrados **con su evidencia escrita** y 14 abiertos: 5 del alcance condicional (épica ⑧), 5 de la entrega (épica ⑦) y 2 de deuda declarada (`#50`, `#51`) |
| falta | solo aplica si la entrega es grupal. Si no lo es, el material igual sirve: la tabla de épicas con qué cerró cada una **es** la planificación ejecutada |

## Para la presentación de 15 minutos

Pide otra cosa que el informe: *«los resultados más relevantes»* y *«cómo la solución podría aplicarse en un contexto real»*. Candidatos, por fuerza del argumento y no por orden del índice:

1. **El caso testigo entero** — «un profesor fue convocado a un torneo»: el `Art. 6° h)` dice que la licencia existe y `Sin reglamentación`; el `Art. 7° h)` dice que es solo para justas internacionales. Una respuesta parada en el primero es correcta y administrativamente falsa. `epica-2.html` §1.
2. **La vigencia como hecho verificado y no como riesgo** — el Manual de 1995 manda un formulario en papel por cuadruplicado para lo que hoy se tramita por SISO en 72 horas hábiles (§F riesgo 1). Es el argumento de aplicabilidad real que pide la consigna, y es medible.
3. **Que la métrica controlada ordena los modelos al revés** (§M10) — elegir por la prueba controlada habría tomado el peor de los cinco. Es el hallazgo metodológico transferible.
4. **Las tres cosas que se midieron y no se quedaron, y la que casi se descartó por error** (§M11, §M12) — el lematizado, el tope de la rúbrica y el reordenador se retiraron con el número que lo justifica. HyDE **también se había descartado**, con un generador de 3B, y remedido con el modelo que la literatura señala para español resultó que **cierra el agujero de las preguntas difíciles**. Es la diapositiva más honesta del mazo: muestra el método funcionando *y* fallando, y qué lo corrigió.
5. **El documento que estuvo en el corpus sin leerse** (§M15) — `sources.py` decía que el corpus no tenía el estatuto del escalafón general; la cosecha de las cien normas lo había traído y nadie reconcilió las dos cosas. El costo medido: **0 de 24 hojas generales fundadas** y un filtro por escalafón que vaciaba el corpus. Es el argumento de por qué las mediciones van con su fecha y su corpus escritos al lado.

## Lo que hay que haber hecho antes de escribirlo

`[v]` **Los cuatro prerrequisitos de la versión anterior de esta lista están cerrados**: `#26` el filtro por escalafón, `#27` la expansión por grafo, `#36` el set derivado del corpus y `#43` las métricas de la rúbrica. Lo que queda no es construcción.

1. ~~**Decidir el punto de operación del reordenador**~~ — **hecho** (§M37). El reordenador decide el orden, y el titular vive en §M31 con su corrección en §M47. La tabla por forma de pregunta es lo que resolvió el punto de operación, y **conviene que vaya al informe**: es el mejor ejemplo de una decisión de producto tomada con un número — y §M47 la volvió parte de cada corrida del barrido en vez de un cálculo a mano.
2. **Decidir dónde va la seguridad** en el índice de siete secciones que pide la consigna, porque el ítem 4 no tiene sección propia y partirlo entre Arquitectura e Implementación lo deja contado a medias.
3. **Cerrar `#50` y `#51` como mejora futura con su razón escrita**, para que la sección 6 los nombre como deuda declarada y no aparezcan como huecos.

Y una regla para escribirlo, que sale de haber corregido §M31 hoy: **todo número del informe se toma de `ESTADO.md` en el momento de escribirlo, no de memoria.** Los titulares de §M31 estaban cuatro días viejos y seguían pareciendo correctos porque nada los contradecía a la vista; lo que los delató fue volver a correr el barrido, no leerlos.

## Lo que este guion no cubre y el informe sí necesita

- **El producto.** Las siete secciones de la consigna no tienen un lugar obvio para «esto es lo que ve un directivo», y es lo que vuelve el trabajo aplicable. Va en Resultados, con capturas de la interfaz: el caso en prosa, la pregunta de un solo dato, la ficha con sus citas, y la derivación.
- **El corpus como resultado y no como insumo.** 104 PDF escaneados de 1973 a 2026 convertidos en 1.667 pasajes citables es la mitad del trabajo del proyecto y en el índice de la consigna no tiene renglón. §M32 le da el número que lo vuelve un resultado: **la mitad del contexto a igual recall**.
- **Que el alcance no es «licencias».** El corpus cubre derechos, deberes, régimen disciplinario, ingreso, estabilidad y egreso, los dos escalafones y 100 normas de RRHH. Lo que hoy se **tabula** son las licencias, porque es lo que el Manual tabula; lo que el sistema **encuentra** es mucho más, y 231 de las 284 provisiones del grafo son normativa sin hoja que hoy se encuentra y se declina (§M24).

