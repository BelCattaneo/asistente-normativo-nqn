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
| falta | **el diagrama tiene el pipeline de recuperación al día pero el de agentes describe un diseño todavía no construido.** Hay que marcar en el informe qué capas están implementadas y cuáles son diseño |

### 3 · Implementación técnica: herramientas y módulos principales

| | |
|---|---|
| herramientas | `arquitectura.html` §12, 19 librerías con el por qué de cada una, y §11 qué se dockeriza y qué no |
| módulos | `README.md` §«Cómo está armado el código» — el mapa de `src/` archivo por archivo |
| lo que se decidió no usar | `ESTADO.md` §E: sin fine-tuning (lo manda la consigna) y sin modelo de visión documental, con la medición que lo justifica |
| falta | nada de redacción. El mapa de `README.md` está al día, `src/evaluation/` incluido |

### 4 · Evaluación: métricas de modelos, agentes y RAG

La sección más fuerte y la más incompleta a la vez.

| | |
|---|---|
| **RAG** | `ESTADO.md` §D, mediciones **M1 a M20**. Cada una con su método, su resultado y **su tabla de amenazas a la validez auditada una por una**. Las que conviene nombrar: §M14 compone las dos mitades; §M15 descubrió que el escalafón general no tenía norma; **§M19 fija el punto de operación** (25 fichas erradas → 8 de 99, 85% de precisión, sin agregar una línea de modelo); y **§M20 es la auditoría del instrumento**, que encontró el puntaje aceptando la hoja del otro escalafón |
| **modelos** | §M3, §M4, §M5 (los dos cross-encoders) y §M10 (los cinco embedders). **Citar §M10 junto con §M19**: §M10 ordenó los embedders por separación controlada y §M19 los remidió contra lo que el sistema produce, dándolos vuelta. Las dos juntas **son** el hallazgo metodológico; §M10 sola afirma lo contrario de lo que el código hace |
| **lo que la rúbrica pide por nombre** | lámina 43: `per_doc_cap`, citas `[source, p. X]`, Precision@k, Recall@k, nDCG, MRR. Lámina 44: la lista completa en seis familias, incluido `Weighted/RRF gain`, que §M11 reporta |
| **agentes** | **épica ④ cerrada.** Tres tools deterministas con property-based tests (`src/tools/`), la política como 11 reglas declarativas con su orden medido (`src/policies/gate.py`, §M29), el grafo `Normativo → Verificador → Política` sin supervisor y con halting acotado (`src/graphs/`, §M28), y la respuesta fundada **sin modelo**. Dos ítems quedaron afuera con su número: `resolver_circuito` (§M26, 7 de 77 circuitos) y MCP (§M30, cero superficie de archivo que defender). **Lo que más vale contar: seis cosas que el plan pedía no sobrevivieron a medirlas** |
| **la respuesta del LLM** | **vacío.** Faithfulness/Attribution, Hallucination rate, Abstención correcta y Citación correcta son de la lámina 44 y salen de #36 y #43 |
| falta | las dos filas vacías, y el set de 70-80 preguntas de #36 del que salen |

Lo que conviene destacar de esta sección, porque es lo que no se ve en un informe corriente: **hay hallazgos que contradicen decisiones propias anteriores y están documentados como tales** — el lematizado que se retiró, el reordenador que no gana un caso en tres corridas, y el objetivo de medición mal definido que sobreestimaba todas las variantes (§M11).

### 5 · Resultados y ejemplos

| | |
|---|---|
| qué dejó cada etapa | `docs/architecture/epica-1.html` (el corpus: 1.670 registros, 86 licencias) y `epica-2.html` (el grafo: qué une y qué deja a la vista) |
| el resultado que más vale | `epica-2.html` §3: cuántas hojas descansan en una norma que el corpus no tiene — se puede contar por primera vez |
| el ejemplo punta a punta | **ya existe**: `src/answer.py` con `make measure-answer` devuelve la ficha completa con el pasaje por el que entró y lo que la clausura alcanzó (§M17). Para la presentación conviene uno que **acierta** y uno que **abstiene**, porque abstenerse bien es un resultado y no una falla |

### 6 · Conclusiones y posibles mejoras futuras

| | |
|---|---|
| material | `ESTADO.md` §F: riesgos, preguntas sin responder, recorte de alcance y **mediciones pendientes** |
| mejoras futuras concretas | §F «Mediciones pendientes»: HyDE y las estrategias de consulta de la lámina 28, la expansión por grafo, las métricas de agentes. Y en §E, el barrido de cinco embedders que se recortó y el tercer agente (Tramitador, épica ⑧) |
| falta | **escribirla.** Es la única sección que es puramente de redacción, y conviene al final |

### 7 · Planificación del equipo

| | |
|---|---|
| material | `arquitectura.html` §13 «Plan: épicas y tareas», más los issues del repo con su estado |
| falta | solo aplica si la entrega es grupal |

## Para la presentación de 15 minutos

Pide otra cosa que el informe: *«los resultados más relevantes»* y *«cómo la solución podría aplicarse en un contexto real»*. Candidatos, por fuerza del argumento y no por orden del índice:

1. **El caso testigo entero** — «un profesor fue convocado a un torneo»: el `Art. 6° h)` dice que la licencia existe y `Sin reglamentación`; el `Art. 7° h)` dice que es solo para justas internacionales. Una respuesta parada en el primero es correcta y administrativamente falsa. `epica-2.html` §1.
2. **La vigencia como hecho verificado y no como riesgo** — el Manual de 1995 manda un formulario en papel por cuadruplicado para lo que hoy se tramita por SISO en 72 horas hábiles (§F riesgo 1). Es el argumento de aplicabilidad real que pide la consigna, y es medible.
3. **Que la métrica controlada ordena los modelos al revés** (§M10) — elegir por la prueba controlada habría tomado el peor de los cinco. Es el hallazgo metodológico transferible.
4. **Las tres cosas que se midieron y no se quedaron, y la que casi se descartó por error** (§M11, §M12) — el lematizado, el tope de la rúbrica y el reordenador se retiraron con el número que lo justifica. HyDE **también se había descartado**, con un generador de 3B, y remedido con el modelo que la literatura señala para español resultó que **cierra el agujero de las preguntas difíciles**. Es la diapositiva más honesta del mazo: muestra el método funcionando *y* fallando, y qué lo corrigió.
5. **El documento que estuvo en el corpus sin leerse** (§M15) — `sources.py` decía que el corpus no tenía el estatuto del escalafón general; la cosecha de las cien normas lo había traído y nadie reconcilió las dos cosas. El costo medido: **0 de 24 hojas generales fundadas** y un filtro por escalafón que vaciaba el corpus. Es el argumento de por qué las mediciones van con su fecha y su corpus escritos al lado.

## Lo que hay que haber hecho antes de escribirlo

En orden de dependencia, no de esfuerzo:

1. **#26 y #27** — el filtro por escalafón y la expansión por grafo. Sin eso no hay ejemplo punta a punta (sección 5) ni medición del grafo (sección 4).
2. **#36** — el set de 70-80 preguntas con etiqueta derivable. Es de donde salen todos los números definitivos de la sección 4.
3. **Épica ④** — los agentes, sin los cuales media sección 4 queda vacía y el ítem 2 de la lámina 5 no está cumplido.
4. **#43** — las nueve métricas de la lámina 44.

