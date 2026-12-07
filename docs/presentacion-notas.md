# Notas del orador

Diez láminas y 9:33 de guion, medido a 140 palabras por minuto, así que quedan unos
27 segundos de colchón sobre los 10. Tres de anexo que no se muestran salvo que la
pregunta las pida.

El tiempo de cada lámina está en su título. Si una se va larga, la de abajo la paga.

Las cifras no se dicen de memoria. Están en las láminas y las láminas están
diffeadas contra la corrida versionada por `tests/unit/test_presentacion.py`.

---

## 1 · Portada — 0:15

Buenas. Belén Cattaneo. Mi trabajo es un asistente de consulta de normativa de
licencias para los equipos directivos de las escuelas de Neuquén.

Arranco por qué problema tiene eso, que no es el que parece.

---

## 2 · El problema — 0:55

Un directivo necesita saber qué licencia le corresponde a alguien de su escuela,
cuántos días, con goce o sin goce, y qué papeles pedir. Eso está publicado: un decreto del
73, dos estatutos y un manual del 95.

Y aun así no se puede consultar, por dos razones.

Cómo llegó. Son 104 PDF escaneados, de 1913 a 2022, con la estructura perdida en la
digitalización. El Régimen está impreso a dos columnas, norma y reglamentación, y al extraer
el texto quedan entrelazadas línea por línea.

Y la dispersión: un solo caso te obliga a cruzar los cuatro documentos.

El punto es éste. Este asistente ya existe en Corrientes y en Chaco, ninguno publicó
evaluación, y los papers del área arrancan de un corpus limpio. Lo que mido yo es el
escalón de antes.

---

## 3 · Arquitectura — 1:05

Dos fases, y entre las dos hay disco.

Arriba, lo que corre una sola vez: los 104 PDF se vuelven 1.713 pasajes citables, de los
que el índice sirve 1.363, y un grafo de 614 nodos.

A la izquierda, una consulta de arriba abajo. Entra en prosa, la resuelven dos agentes
siempre en el mismo orden, y sale una de tres cosas: el formulario con sus citas, el
pedido del dato que falta, o la abstención.

A la derecha, lo que ese recorrido consulta, en el orden en que lo consulta. Cada flecha
nace en quien lo usa.

La decisión que quiero marcar es que las etapas pasan por disco, y no es por cómputo. Es
para que cuando la respuesta final esté mal yo pueda decir en qué etapa se rompió, en vez
de mirar un sistema entero.

---

## 4 · Las decisiones — 1:05

Cuatro cosas que lo separan de un RAG con un prompt.

El modelo no redacta la respuesta ni decide qué sale. Lo consulto en cuatro lugares
puntuales y ningún pasaje del corpus le llega nunca. Cada campo viene del grafo con el
artículo que lo sostiene.

Emitir lo deciden once reglas ordenadas que están en una lista, no en un prompt. Gana la
primera que coincide y el default es derivar: si ninguna coincide, no contesta.

Dos agentes y ningún coordinador. Lo tenía planeado con supervisor y lo saqué: con dos pasos
fijos no hay nada que coordinar.

Y un grafo que no devuelve texto: dice qué licencia corresponde, qué hoja la documenta y
en qué norma se funda.

Del recuperador no cuento el pipeline porque es el de la teoría. Valen dos hechos medidos,
que están al pie: los dos brazos no se dominan entre sí, y el embedder en inglés sobre
español no se degrada, se invierte.

---

## 5 · Qué ve el directivo — 1:15

Tres casos de la misma corrida, uno por salida.

Resuelve. «Se casa el hijo de una maestra, cuántos días le dan.» Dos días en 2,3 segundos,
con la cita. Lo que no se ve es que el mismo inciso funda dos hojas, la del matrimonio del
agente y la de sus hijos, con días distintos. El Verificador elige, y de eso depende que
sean dos y no diez.

Se abstiene. «Cuántos días por maternidad para una maestra.» Identifica bien la licencia y
no contesta, porque el Manual la tabula en dos hojas, una por escalafón, y no dicen lo
mismo: la general pide diez meses de antigüedad y la docente ninguno. Contestar le diría a una maestra que
necesita diez meses cuando no necesita ninguno, con la cita al pie, que es la forma de error
más cara acá.

Se equivoca. «Un año sin sueldo por cosas personales.» Contesta estudio y corresponde
particulares. Acertó las palabras y erró la licencia.

Y cuando se abstiene, deriva: aviso automático a Dirección de Personal con el caso, la
regla y el sello de vigencia.

---

## 6 · La traza — 0:50

Tres capas, para tres lectores.

Lo que lee el directivo son los pasos del recorrido con su desenlace, al lado de la
respuesta. Y una decisión de diseño: se derivan del estado final, no se observan mientras
corre. Un generador que fuera cediendo cada paso sería una segunda escritura del recorrido,
y dos escrituras se desincronizan.

El registro por consulta dice por qué nodos pasó, en qué terminó cada uno y con qué regla
decidió la política, más llamadas, tokens y tiempo por etapa. Anota el recorrido y no la consulta,
porque el texto de un caso es un dato de salud.

Y la cita por campo: un campo sin soporte no existe, el formulario se niega a construirse.

Las tres están para poder atribuir una discrepancia a una etapa.

---

## 7 · Cómo se midió y qué dio — 1:25

Esta es la lámina más importante, porque la brecha entre dos de estos conjuntos
es el resultado principal.

El primero son 100 casos derivados del grafo. La etiqueta no la escribe nadie, la deduce el
grafo. Y tiene un sesgo que medí: las preguntas son texto de la hoja que es la respuesta.
El acierto va de 33% cuando no comparten ninguna palabra, a 89% cuando copia más de la
mitad. Ese conjunto mide cuánto se parece un pedazo del Manual al Manual, no la tarea.

Por eso escribí 60 a mano, en el registro en que pregunta un directivo. Algunas omiten el
escalafón a propósito y esperan que el sistema pregunte. Ése da el titular.

Y aparté 20 desde el principio, que no miré nunca mientras decidía.

Resuelve 41 de 60, 68%, intervalo de 56 a 79, y precisión 87%. De los 19 que falla, 15
callan y solo 4 afirman mal.

El apartado da 5 de 20, y no es sobreajuste: de las catorce hojas esperadas, nueve no tienen
ninguna provisión que las funde, que es la relación por la que se entra al grafo. Y ahí hizo
lo que yo quería: emitió una sola y el Verificador detuvo catorce.

---

## 8 · Las métricas — 0:55

A la izquierda, las cuatro de la respuesta sobre las 60, con intervalo de Wilson
porque 60 casos no sostienen más precisión.

Las dos de 100% las cuento con salvedad, porque informan la ausencia de un modo de falla y
no un logro. Y Abstención correcta mide algo distinto de lo que su nombre sugiere: solo
cuenta la que cae en una pregunta fuera de alcance.

A la derecha, el ranking, y la métrica de agentes, que es la que más me importa. De 37
formularios equivocados el Verificador detiene 30. Cuesta 25 correctos abstenidos, así que
la abstención compra precisión pagando cobertura.

No reporto BLEU ni ROUGE: el sistema no redacta, completa campos citados, no hay nada que
comparar contra una referencia.

---

## 9 · Dificultades — 0:50

Las tres que más me costaron fueron del instrumento, no del sistema.

Once veces la elección de la métrica, y no el cambio que evaluaba, decidió la conclusión.
El caso más claro es el reordenador: preguntado como recall no gana un caso en cuatro
corridas, y preguntado como «cuál es el primer pasaje que alcanza una hoja», que es lo que
decide un formulario, baja los equivocados de veinte a diez. Cambió la pregunta, no el instrumento.

Segunda: optimicé un componente contra su propia métrica y degradé el conjunto. Desde ahí
todo lo que mido en una etapa lo repito sobre el recorrido entero.

Y tercera: escribí una regla de decisión antes de medir, y la primera vez que se activó fue
para rechazar el punto de operación de mi propio proyecto. En vez de argumentar la excepción,
declaré el canje por escrito.

---

## 10 · Mejoras y cierre — 0:40

Lo que falta tiene su costo medido. Ampliar el contrato de salida, porque hoy el
formulario tiene columnas de licencia y una consulta sobre traslados no encuentra dónde
aterrizar. Darle nodos al Estatuto del Docente. La maternidad docente, que el sistema sabe
contestar y no contesta. Y dos ausencias de seguridad, declaradas.

Me llevo dos afirmaciones sostenidas por medición. Recuperar la estructura vale la mitad
del contexto a igual recall. Y la abstención es implementable cuando quien decide emitir es
una regla y no un modelo: de 37 formularios equivocados, 30 quedan detenidos.

Gracias.

---

# Si vas corta de tiempo

En este orden, que es de menos a más costo.

1. La lámina 3 en 40 segundos, solo las tres zonas y la frase del disco
2. El tercer caso de la lámina 5, el que se equivoca, se puede resumir en una frase
3. La mitad derecha de la lámina 8, diciendo solo el número del Verificador

No recortes la lámina 7. Es la que contesta «cómo lo midieron», que la docente nombró
explícitamente.

---

# Las preguntas probables, y dónde está la respuesta

| Si pregunta | Anexo | Qué decir |
|---|---|---|
| Por qué entregás una configuración que la regla no ordena | A | Las dos no son comparables en todo, así que la regla informa que no ordena el canje y la elección queda escrita. Las tres consultas que recupera son preguntas que un directivo hace, y la abstención que rompe es sobre la inasistencia de un alumno, que no es materia de licencias |
| Seguridad, inyección de prompt | B | Dos clases de texto ajeno entran por la misma puerta, la consulta y los títulos de las hojas. El canal de ataque resultó ser el protocolo y no la prosa normativa |
| Por qué el apartado da tan poco | C | Nueve de las catorce hojas esperadas no tienen provisión que las funde. El techo lo pone el estado en que llegó la fuente |
| Por qué no usaste un vector store | sin lámina | Son 1.363 pasajes y los vectores entran en memoria, el brazo denso es un producto de matrices. Un servicio aparte sería latencia e instalación sin nada que comprar |
| Por qué no hay supervisor | 4 | Está medido. Con dos pasos fijos no hay nada que coordinar |
| Por qué no exponés las tools por MCP | sin lámina | La indirección que MCP da ya la da la firma de la función, y está verificado por AST que en `src/tools/` no hay superficie de archivo que alcanzar. Defendería un ataque que acá no es posible |
| Vigencia del corpus | 9, al pie | El Manual del 95 manda un formulario en papel donde hoy el CPE pide SISO en 72 horas hábiles. Está declarado y toda respuesta de esa categoría sale con la advertencia |
