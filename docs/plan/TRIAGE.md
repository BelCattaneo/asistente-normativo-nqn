# Los 59 tickets abiertos, triados contra lo que el repo mide hoy

**Para qué es esto.** Quedan tres días y 59 tickets abiertos. Lo que decide qué se toca no
puede ser el orden del tracker: acá van los cuatro grupos, y el primero es el que más vale
porque son tickets que **el trabajo de esta semana ya resolvió y nadie cerró**.

Cada línea lleva su evidencia o dice que es inferida. Lo que no verifiqué no está marcado
como resuelto.

---

## A · Ya resueltos, con evidencia — cerrar con el número puesto

| # | por qué se cierra |
|---|---|
| **119** `ALTO` el titular está dominado por la forma que copia el título | **§M50 lo midió y el informe cambió de titular.** Las 100 «preguntas» del set derivado son texto de la hoja que es la respuesta; el README y `INFORME.md` abren ahora con los **dos** instrumentos y la brecha explicada: 39/60 · 65% en registro real contra 40/100 · 40% derivado |
| **103** la respuesta cita identificadores internos | **Implementado y verificado hoy**: `Reply.citations` resuelve cada nodo del soporte (`interfaces/api.py:200-208`) y la página las muestra (`index.html:383`). §M54 lo mejoró además: la cita ahora dice **qué fila** de la página es |
| **114** el corpus busca los dos brazos del experimento a la vez | **§M49**: los 338 pasajes que eran segunda copia de tres documentos parseados salieron del índice recuperable, y el canje quedó medido |
| **75** los tres ejemplos de la interfaz no hacen lo que el código dice | El test de integración los lee **de la página** y afirma lo medido, actualizado hoy con multi-query: `norma_ausente`, `falta_dato_determinante`, `no_contesta_lo_preguntado` — tres salidas distintas de la política, que es para lo que están |
| **73** `ALTO` «LICENCIA POR MATERNIDAD» no llega a su hoja | **3 de 4** casos de maternidad del set a mano pasan hoy. El que falla es otro ticket: la repregunta pide el escalafón aunque la consulta diga «maestra» (**#76**) |
| **94** `app/main.py` es un endpoint de plantilla que nadie sirve | el directorio `app/` **no existe** |
| **108** treinta y ocho directorios vacíos | **cerrado borrándolos: eran 36, y con ellos los 49 `.gitkeep`.** La medición que el reapertura definió —directorios bajo `src/` **sin ningún `.py` en el subárbol**, excluyendo `__pycache__`— pasó de **29 a 0**. No fue una limpieza cosmética: `src/security/` y `src/audit/` llevaban **los nombres exactos del ítem 4 de la consigna** y cero código, o sea que prometían donde no había nada —el ítem vive repartido y medido, y el README lo mapea entero en [Seguridad](../../README.md#seguridad) contra el OWASP LLM y el NIST AI RMF—; `src/mcp/` y `src/vectorstore/chroma/` contradecían dos decisiones ya medidas (§M30 y la auditoría de dependencias); y `src/common/telemetry/` **era un peligro**, no un vacío: verificado aparte, un `__init__.py` ahí adentro tapa a `telemetry.py` y `common.telemetry.record` desaparece. Los `.gitkeep` se fueron todos porque **ninguno era necesario** —todo escritor hace su propio `mkdir` (`cli.py:144`, `hybrid.py:723`, `remembered.py:119`, `derivation.py:237`, `fetch_corpus.sh:5`, `reocr_manual.sh:20`)—, verificado sobre un clon limpio: **1.169 pasan, 64 se saltean, 0 errores** |
| **106** código sin uso | medido hoy sobre 563 símbolos de módulo: **uno** sin referencias (`LAW_VERDICTS`), y queda **atado** por un test que lee los `return` de `verdict_from_law`. Los otros 16 «sólo los usan tests o scripts» son la **API de medición**, que por la regla 9 es donde tiene que estar |
| **92** `Case` descarta en silencio los campos que no conoce | **arreglado hoy**: `extra="forbid"`. `{"escalafón": "Docente"}` —con tilde— devolvía 200 y perdía el dato; ahora sale 422 nombrando el campo |
| **90** `affinity` devuelve 0.0 cuando el filtro no deja nada | **arreglado hoy**: levanta como `search`. `0.0` es la afinidad más baja, así que la política leía «fuera de dominio» y le contestaba «esto no es de licencias» a una pregunta que podía serlo |

## B · Avanzados y medidos, no cerrados — van al informe como resultado

| # | dónde quedó |
|---|---|
| **118** `ALTO` las hojas sin norma | **Decreto 1853/58 pasó a `held`**: es el decreto que aprueba el EPCAPP, cuyo texto el corpus tiene desde el principio, y `held` ahora se calcula sobre **todas** las capas y no sólo la cosechada. El número visible **no se movió** (46 de 86) porque para esas 24 hojas la norma que **rige** es `Ley 1974` —jerarquía: una ley le gana a un decreto— y de esa no tenemos el texto. Y eso destapa una pregunta buena: la precedencia elige una ley de **procedimiento** por encima del decreto que tabula la licencia |
| **102** Recall@k cuenta callejones como aciertos | §M49 midió que el 20% del índice no podía ser entrada y lo sacó; la lectura de la métrica quedó documentada. Falta la parte que el ticket pide de fondo: separar «entra en la ventana» de «puede ser entrada» en el reporte |
| **96** las citas `archivo.py:línea` apuntan a otro lado | `[!]` **el chequeo con el que se cerró no podía fallar sobre el error real**, y es la misma forma que `#108`: «148 citas, cero apuntan más allá del fin del archivo» pasa siempre que el archivo sea largo, y los archivos citados tienen 374, 598, 1365 y 472 líneas, así que una cita derivada a la línea 145 cae holgadamente dentro. **Ahora hay guarda** (`tests/unit/test_citas.py`): cada cita tiene que aterrizar en una línea que exista y **tenga contenido**, y los nombres que no resuelven se declaran externos en vez de saltearse. Encontró **ocho citas derivadas** —cinco de entrada y tres causadas por ediciones de la misma sesión— y mata tres mutantes. Su límite está medido: correr una cita **una sola línea** sobrevive, porque la línea de al lado también tiene contenido; cerrarlo pide citar el símbolo y afirmar que cae en el rango, y eso queda nombrado y sin construir |
| **120** siete de doce mutantes sobreviven en `evaluation/` | **cerrado con la pasada hecha.** 20 mutaciones dirigidas a la aritmética que produce los números publicados —las cuatro tasas de la rúbrica, el vector de §M52, Wilson, McNemar, el veredicto de cada caso, la precisión del barrido, el puesto que es base de MRR y la contención del brazo B—: **19 mueren y 1 sobrevive, y es el control** (una firma que no cambia nada, que tiene que sobrevivir para probar que el driver no reporta «muere» a ciegas). Dos sobrevivientes reales aparecieron y los dos eran cifras publicadas sin guarda: **la dirección de «Abstención correcta»** —dar vuelta la división pasaba la suite, y el 31% habría dicho 320%— y **el término `z²/4n²` de Wilson**, cuya ausencia estrecha el intervalo de `9/10` de 0,386 a 0,269, subestimando 12 puntos justo en las celdas flacas. Un tercero, `hit@k` con `any` → `all`, vivía porque el test sólo probaba `k=1`, donde las dos cuantificaciones coinciden — y §M32 publica `hit@k` para sostener su conclusión. Los tres tienen test |
| **76** la repregunta no entiende lo escrito en lenguaje natural | medible y acotado: **1 caso** del set a mano —«por maternidad para una maestra» pide el escalafón teniéndolo en la pregunta— y §M48 lo contaba sobre 21 casos del set derivado |

## C · Lo que yo tocaría antes de la entrega, en este orden

1. **#95 — las dependencias declaradas que nadie importa.** Es media hora y una de ellas es
   `langchain-openai`: tener el SDK de otro proveedor declarado contradice el argumento del
   modelo **local** por datos de salud, en el primer archivo que un corrector abre. Las otras
   doce son peso muerto de reproducción.
2. **#55 y #57 — el informe y el README de reproducción.** El README ya abre con los dos
   instrumentos; falta la pasada final y la sección de evaluación del informe, que es donde
   §M50 a §M57 tienen que entrar como resultado y no como anexo.
3. **#56 — la presentación de quince minutos.** No está empezada.
4. **#120 — la pasada de mutación sobre `evaluation/`**, porque es el paquete que produce los
   números del informe y el ticket dice que siete sobreviven.

Y **nada más**. Todo lo que sigue tiene su razón escrita para quedar afuera.

## D · Medidos y rechazados — se declaran, no se hacen

| # | el número que lo rechaza |
|---|---|
| **110** `ALTO` varios candidatos y un evaluador externo | el prototipo gana **1 de 100** y rompe 0, con cuatro llamadas más al modelo por consulta. Quinta refutación de esa familia |
| **112** resúmenes de comunidad | es una **capacidad nueva**, no un arreglo. §M40 midió el grafo como fuente de recuperación en 6-12% en registro real |
| **104** las tools calculan los días y la ficha los copia del OCR | el OCR del 95 **es** la fuente del Manual: la tool calcula desde la norma y la hoja tabula lo aplicable. Son dos respuestas distintas y la ficha informa la del Manual a propósito |
| **109** `docs/decisions` vacío | **el directorio se borró** (§#108), y las ocho decisiones **están** documentadas en §M con su medición, que es más fuerte que una plantilla ADR. Si se escriben, es trabajo de después de la entrega |

## E · Fuera del alcance de la entrega, con su razón

* **Épica 8 completa** (#61-65, el Tramitador y el Acta): es el alcance condicional declarado
  desde el principio.
* **#50 autorización en el recuperador** y **#51 event-sourcing**: deuda declarada en la
  sección 6 del informe, no huecos.
* **#53/#54 Docker y configs por entorno**, **#97 CI**, **#107 paquete instalable**: nada de
  eso cambia lo que el sistema contesta ni lo que el informe puede afirmar.
* **La interfaz** (#78-#88, #98, #105): mejoras reales y ninguna bloqueante. La única que
  dudaría es **#98 accesibilidad** —cero `aria`, ningún `label`— que es barata y es la clase
  de cosa que un corrector nota.
* **#121/#122/#113/#115/#116** (corpus y pipeline): son los que más valor tendrían **después**
  de la entrega, porque el techo medido es el corpus. Hoy cambiarlos obliga a remedir todo.

---

`[i]` **Lo que este triage no hace**: cerrar los tickets. Las líneas del grupo A están
verificadas y listas para cerrarse con su comentario, pero eso es acción sobre el tracker y
la decido con vos.
