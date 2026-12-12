# Asistente normativo para equipos directivos — Neuquén

**Trabajo final · Procesamiento de Lenguaje Natural III · FIUBA**
Vista del estado actual del proyecto. No es bitácora: describe cómo están las cosas hoy.

Cada afirmación lleva su estado epistémico:

| | |
|---|---|
| `[v]` | verificado, con la evidencia citada en el mismo lugar |
| `[m]` | medido por nosotros, con script reproducible |
| `[i]` | inferido, **no** verificado |

---

# A. Encuadre

## A1. Qué pide la consigna

Fuente: `Clase1_PLN3.pdf`, slides 4 y 5. Docentes: Mg. Oksana Bokhonok y Esp. Abraham Rodriguez (slide 1).

**Entrega** `[v]` — Repositorio enviado por correo a **ambos** docentes. Admite forma **individual** ("de forma grupal o individual"). Vence *"a más tardar el día correspondiente a la Teoría 7"* `[v]`; fuera de término, **−2 puntos** `[v]`. `[i]` Esa fecha es el **2 de diciembre de 2026** — dato aportado por Bel, **no** verificable en el material: ninguna de las siete clases contiene fecha de calendario. La nota global es Proyecto + Test de opción múltiple (la encuesta de grupo no aplica en modalidad individual).

**Restricción de tiempo** — Al 13 de noviembre quedan **19 días corridos / 13 hábiles**, en modalidad individual. El alcance está limitado por esto más que por capacidad técnica. El recorte correspondiente **está decidido**: ver §F.

**El repositorio debe contener** `[v]`:
- Código funcional y modular, con nivel de preproducción.
- Informe técnico en PDF con secciones fijas: objetivo · arquitectura general (diagrama de flujo y descripción de componentes) · implementación técnica (herramientas y módulos) · evaluación (métricas de modelos, agentes y RAG) · resultados y ejemplos · conclusiones y mejoras futuras.
- Además: presentación final de **15 minutos**.

**Los 7 ítems obligatorios** `[v]`:

| # | Ítem | Exigencia textual |
|---|---|---|
| 1 | API funcional | FastAPI (preferido por escalabilidad) o Streamlit |
| 2 | ≥ 2 agentes con comunicación dinámica | roles diferenciados, prompts estructurados, mensajes reflexivos o cadenas de razonamiento; autoevaluación o retroalimentación |
| 3 | RAG | modelos tipo retriever-ranker; relevancia del contenido y **trazabilidad de fuentes** |
| 4 | Seguridad | control de acceso, filtrado de inputs, validación de outputs, auditoría continua |
| 5 | Flujo de datos completo y modular | componentes desacoplables y monitoreables |
| 6 | Optimización de costos/latencia | al menos una acción |
| 7 | Evaluación y métricas | tres familias: modelo (latencia, tokens, BLEU/ROUGE/similitud semántica), agentes (coherencia, calidad del diálogo, redundancia evitada, latencia), RAG (recall, precisión@k, tiempo de recuperación, cobertura de contexto útil) |

**Los 2 opcionales** `[v]`: modelo CNN/ViT preexistente para inferencia · acción final disparada automáticamente (Gmail/SMTP, log externo, webhook, Slack, Notion).

**Dos cláusulas que condicionan el alcance** `[v]`:
- *"La entrega es de un POC funcional (a priori, **sin un ajuste fino**)"* → no se espera fine-tuning de ningún modelo.
- *"Se puede proponer proyectos diferenciales, con carga/complejidad equivalente. Los proyectos diferenciales deben ser aprobados por la cátedra."*

## A2. Qué es el proyecto

Asistente de consulta normativa para equipos directivos y docentes de escuelas de la provincia del Neuquén. Entrada: una pregunta en lenguaje natural sobre un caso administrativo real ("un profesor pide licencia para un evento deportivo"). Salida: qué licencia corresponde, bajo qué condiciones, qué documentación la avala, qué formulario, qué plazos corren y a quién se remite — todo con cita de artículo e inciso.

**La contribución no es el asistente.** Eso ya existe desplegado en dos provincias (§C1). La contribución es medir el escalón previo que ninguno de los dos atraviesa: **la normativa de referencia está en documentos degradados cuya estructura se destruyó en la digitalización, y sin recuperarla las técnicas publicadas de RAG legal no son aplicables.**

El POC mide, sobre preguntas reales de directivos, cuánto mejora recuperar esa estructura, contra dos líneas de base.

---

# B. Corpus

## B1. Inventario

Todos verificados por descarga directa (HTTP 200) y medición del PDF `[m]`:

| Documento | URL | Págs | Producer | Tokens corruptos | Estado |
|---|---|---|---|---|---|
| **Régimen de Licencias, Justificaciones y Franquicias** (Decreto 1.429/73) | `neuquen.edu.ar/wp-content/uploads/2022/07/RegimenLicenciasJustificacionesFranquicias.pdf` | 66 | Microsoft Word 2010 | 90/16.548 = **0,5%** | limpio, nativo digital |
| **Manual de Procedimientos — Parte I** | `neuquen.edu.ar/wp-content/uploads/2022/10/Manual_de_procedimientos.pdf` | 72 | **Readiris Build 4787** | 1.614/14.816 = **10,9%** | escaneo OCR degradado |
| **Manual de Procedimientos — Parte II** | `neuquen.edu.ar/wp-content/uploads/2017/10/Manual_de_procedimientos_parte_II.pdf` | 84 | **Readiris Build 4787** | 1.891/15.535 = **12,2%** | escaneo OCR degradado |
| **Estatuto del Docente** (Ley 14.473 y normas reglamentarias) | `neuquen.edu.ar/wp-content/uploads/2020/03/Estatuto-del-Docente-Ley-14473.pdf` | 240 | Microsoft Word 2010 | 1.010/80.255 = **1,3%** | limpio |
| Estatuto del Docente (copia 2022/10) | `neuquen.edu.ar/wp-content/uploads/2022/10/Doc-LEY-N-14473-Estatuto-del-Docente-1.pdf` | 240 | Microsoft Word 2010 | idéntico | duplicado del anterior |
| Estatuto Docente — Título I | `neuquen.edu.ar/wp-content/uploads/2022/07/Estatuto_Docente.pdf` | 29 | 5D PDF Creator | 6/504 = 1,2% | parcial, solo Título I |

**Total operable**: 378 páginas en los tres documentos principales (Régimen + Manual I/II + Estatuto son 462 contando la Parte II).

### El índice de Normativa RRHH — se cosecha

`neuquen.edu.ar/normativas-resoluciones-disposiciones/normativa-rrhh-personal-docente/` es el catálogo oficial del CPE. **Medido: catorce subpáginas temáticas con 100 PDF distintos** `[m]`, lo que lleva el corpus de 4 documentos a ~100.

| Subpágina | PDF | Subpágina | PDF |
|---|---|---|---|
| acumulación de cargos | 21 | sumarios | 5 |
| enseñanza media | 13 | designación de interinos | 5 |
| maternidad | 8 | continuidad | 4 |
| planilla de novedades | 8 | enseñanza privada | 4 |
| enseñanza primaria | 8 | estatutos | 4 |
| despapelización | 7 | estudio y capacitación | 4 |
| licencias | 5 | gremiales | 4 |

**La cosecha está permitida** `[v]`: el `robots.txt` del sitio solo bloquea `/wp-admin/`. Es la diferencia con CEDIE, que la prohíbe.

**Normas que aparecen ahí y no teníamos** `[v]`: `Decreto 4477/90` (interinos y suplentes), `Res. Ministerial 100/07` (licencias de interinos y suplentes) y su complementaria `2101/07`, y la `Ley 611` en texto ordenado.

**Tres advertencias** `[m]`:

1. **El índice está curado pero estancado**: 98 de los 100 se subieron en una sola carga, en octubre de 2022. Hay material posterior que no figura.
2. **Lo nuevo también viene escaneado**: la `Res. 1980/2025`, de 47 páginas, trae `Readiris Build 5644`. El problema de OCR no es solo del material viejo.
3. **No hay texto consolidado ni indicación de qué deroga a qué.** La red de citas es densa: esa sola resolución referencia a otras doce.

**Mecanismo para detectar lo nuevo** `[v]`: el `sitemap.xml` del sitio tiene 8 sub-sitemaps con `lastmod` **por URL**. Comparar contra la corrida anterior dice qué cambió sin volver a bajar todo. Es la base del chequeo mensual.

**Otras fuentes identificadas, no incorporadas aún** `[v]`:

- **Formularios oficiales** — `neuquen.edu.ar/informacion-general-y-formularios/jubilaciones/`. Los formularios numerados están publicados sueltos.
- **InfoLeg provincial** — `infoleg.neuquen.gov.ar`. Sistema de información legal de la provincia; es la vía seria para resolver vigencia.
- **Boletín Oficial** — `boficial.neuquen.gov.ar`.
- **Biblioteca CEDIE (Koha)** — `bibliotecacedie.neuquen.edu.ar`. **41.229 registros bibliográficos** según su propio sitemap (`lastmod` 2024-09-19) `[m]`. Su sector Legislación da acceso a leyes, decretos, resoluciones y circulares del ámbito educativo `[v]`. **Dos restricciones**: (a) un catálogo Koha guarda fichas bibliográficas, no necesariamente texto completo — los 41k son el acervo entero de la biblioteca, no 41k normativas `[v]`; (b) su `robots.txt` contiene `User-agent: * / Disallow: /`, o sea que prohíbe la cosecha automatizada `[v]`. La vía correcta es pedir export o acceso a la API REST/OAI-PMH de Koha: `cedie@neuquen.gov.ar`, 299-5113559.

**No existe versión en mejor estado del Manual** `[v]`. Las copias en Scribd y Studocu son re-subidas del mismo PDF. Ese archivo es la fuente.

## B2. Estructura explotable

El corpus tiene estructura regular y determinista. Esto es lo que habilita todo lo demás.

**El join por inciso** `[v]` — El `Art. 6°` enumera los tipos de licencia por inciso; el `Art. 7°` da las condiciones **de las mismas letras**; la columna derecha de cada página trae la reglamentación; el Manual tiene el trámite. Es un join determinista, no semántico.

Taxonomía completa verificada:

- **`Art. 3°`** — licencia anual ordinaria. El inciso a) es una tabla pura:
  ```
  Hasta  5 años de antigüedad → 20 días corridos
  Hasta 10 años               → 25 días
  Hasta 15 años               → 30 días
  Más de 15 años              → 35 días
       (antigüedad computada al 31 de diciembre del año del beneficio)
  ```
- **`Art. 4°`** — salud: a) afecciones comunes · b) afecciones o lesiones de largo tratamiento · c) hasta dos años con goce íntegro · d) maternidad · e) atención de miembro del grupo familiar.
- **`Art. 6°`** — especiales: a) representación política · b) representación gremial · c) rendir exámenes, hasta 28 días laborables · d) razones particulares, hasta 1 año por decenio · e) razones de estudios, hasta 1 año prorrogable · f) estudios o investigaciones científicas · g) matrimonio · h) actividades deportivas no rentadas · i) acompañar al cónyuge al exterior · j) incorporación a FFAA · k) reservista.
- **`Art. 7°`** — las condiciones de cada inciso del `Art. 6°`.
- **`Art. 8°`** — justificaciones: a) nacimiento, 2 días laborables · b) fallecimiento · c) fenómenos meteorológicos y fuerza mayor.

**Caso testigo del multi-hop** `[v]` — "¿qué licencia corresponde a un docente que va a un evento deportivo?" no se responde con un solo artículo:
- `Art. 6° inc. h)`: *"Actividades deportivas no rentadas, ya sean integrando delegaciones representativas o para participar de selecciones previas."* Reglamentación: *"Sin reglamentación."*
- `Art. 7° inc. h)`: *"se acordará con goce de sueldo, **cuando sea para justas internacionales**, a requerimiento expreso del agente designado miembro integrante de delegación o participante de selección previa, quien deberá acompañar la constancia respectiva, expedida por el **Comité Olímpico Argentino, Confederación Argentina de Deportes o Unión Argentina de Rugby**"*. Más: *"no requiere una antigüedad determinada."*
- El trámite está en el Manual.

Recuperar solo el `Art. 6°` produce una respuesta **correctamente fundada y administrativamente equivocada**.

**El esquema tabular del Manual** `[v]` — Cada trámite está tabulado con **12 columnas** bajo 11 encabezados impresos —el de `SITUACION DE REVISTA SEGUN NIVEL Y/O MODALIDAD` abarca dos— (verificado sobre la página 36, "RENUNCIA POR ACOGERSE A LA JUBILACION"):

`ARTICULO` · `CODIGO A INFORMAR` · `NIVEL Y/O MODALIDAD` · `SITUACION DE REVISTA` · `REGLAMENTACION VIGENTE` · `CANTIDAD DE DIAS` · `DIAS HABILES O CORRIDOS` · `ANTIGÜEDAD REQUERIDA` · `QUE PASA SI SUPERA LOS DIAS PERMITIDOS` · `DOCUMENTACION QUE AVALA` · `CON O SIN SUELDO` · `OBSERVACIONES`

Esas columnas ya son el esquema de datos de un sistema de soporte a la decisión. No hay que inferirlas: el CPE las tabuló.

**El circuito administrativo** `[v]` — Debajo de cada tabla hay un diagrama de carriles con los actores `ISSN · DGRH · AGENTE · ESTABLECIMIENTO · DISTRITO` y pasos numerados 1→6 encadenados. Secuencia textual de la página 36: *"Informa al agente sobre su jubilación / Comunica al Departamento Jubilaciones DGRH / Remite al agente Formulario N° 009 / Recibe Formulario / Verifica situación del agente / Tramita Norma Legal / Produce cesación de servicio / Remite Norma Legal al establecimiento"*.

**Las dos columnas significan cosas opuestas en cada documento** `[v]` — Verificado sobre las imágenes renderizadas y con el detector de `src/rag/ingestion/columns.py`:

| | Régimen | Estatuto |
|---|---|---|
| Maqueta | **lado a lado** | **flujo tipo diario** |
| Izquierda | la norma (incisos del Decreto) | el texto, primera mitad |
| Derecha | la reglamentación del inciso de al lado | el mismo texto, continuación |
| Qué hay que hacer | **parear** las columnas | **concatenar** izquierda y después derecha |

La prueba del flujo en el Estatuto, pág. 22: la izquierda termina en *"…Lobería, Necochea, Patagones, Pellegrini, Puán, Saavedra,"* y la derecha arranca con *"Salliqueló, San Cayetano, Tandil…"* — **es la misma oración**. Aplicar el pareo del Régimen al Estatuto junta mitades no relacionadas de una misma lista.

`[m]` **El canal está en el mismo lugar en los dos: `x ≈ 420`** sobre un ancho de página de 842 pt. Ancho del canal: 16 pt en el Régimen, 42-61 pt en el Estatuto. Medido como la franja vertical más ancha que ninguna palabra cruza.

`[m]` **El Estatuto trae su reglamentación interleaveada en el flujo**, no en columna: 339 ocurrencias de `D. 8.188/59` numeradas con romanos bajo cada artículo, más 58 "Sin reglamentación". O sea que en el Estatuto la separación norma/reglamentación es **secuencial**, no espacial.

**El carril de la pág. 43, verificado sobre la imagen** `[v]` — Es la licencia deportiva, el caso que recorre todo el proyecto. Cuatro carriles, no cinco: `AGENTE` ① *Solicitud licencia Form 002 · Constancia designación* → `ESTABLECIMIENTO` ② *Controla · Avala · Remite Planilla Novedades* → `DISTRITO` ③ *Verifica · Carga Sistema · Remite document. a DGRH* → `DGRH` ④ *Controla · Archiva en legajo personal*. **El número de carriles y de pasos varía por licencia**, así que el reconstructor no puede asumir una plantilla fija.

`[v]` **Hay dos cajas numeradas 4** en esa página: una en `DGRH` y otra en `AGENTE` —*"Al reintegrarse deberá presentar constancia expedida por autoridad organizadora…"*—, colgada con una línea vertical desde la ①. Está así en el impreso de 1995; **no es artefacto de OCR**. Quien reconstruya el circuito tiene que decidir qué hace con esa ambigüedad: o son dos pasos paralelos, o la numeración del original está mal.

`[m]` **La corrupción del OCR se concentra en los datos operativos.** En esa misma página: `deponista` por *deportista*, `Res.W` por *Res. N°*, `por ar'lo` por *por año*, `Formo W002` por **Form. N° 002**, `elCPE`, `laque`, `Rem~e`, `di as`, `reinlegrarse`. El número de formulario es justo lo que el directivo necesita para tramitar, y es lo que se rompe — coincide con los 37 casos de `0→O/o` concentrados en números de formulario (§B3).

**Documentos de salida: qué produce el establecimiento** `[m]` — Medido sobre los dos tomos. La mayoría de las "actas" del Manual son **entradas**, no salidas: Acta de Matrimonio, de Nacimiento, de Defunción son partidas del registro civil que aporta el agente y caen en la columna `DOCUMENTACION QUE AVALA`. Lo mismo con constancia (81 menciones), certificado (76) y declaración jurada (19).

Lo que el establecimiento sí produce:

| Salida | Frecuencia | Quién |
|---|---|---|
| Notificación al agente/docente de una Norma Legal | 27 | establecimiento |
| Planilla de Novedades | 23 | establecimiento |
| Elevación / remisión de documentación | 11 | establecimiento |
| Comunicación al distrito / a establecimientos | 12 | DGRH ↔ establecimiento |
| **Acta de Denuncia de accidente de trabajo** | — | **establecimiento (la redacta)** |
| Norma Legal (46) · Disposición (46) · Resolución (27) | — | DGRH y CPE, **no** el establecimiento |

**El Acta de Denuncia de Accidente de Trabajo** `[v]` — Única pieza con texto redactado propio por el establecimiento. Verificado sobre las páginas 62 y 63 del tomo I (imagen, no solo texto).

Rúbrica, textual: *"Confeccionará el Acta de denuncia **por cuadruplicado** en todos sus rubros, a saber: 1. Lugar y fecha · 2. Denunciante · 3. Accidentado · 4. Datos del accidente · 5. Testigos · 6. De las firmas · 8. Datos del Establecimiento · 9. Certificado Médico"*. **El rubro 7 no existe en el impreso original** — verificado en la imagen, no es pérdida de OCR.

Procedimiento: (1) comunicación **telefónica** al Departamento de Salud Ocupacional *"previo a todo trámite"* · (2) confección del acta por cuadruplicado · (3) el Responsable concurre con los formularios *"al profesional médico que brinde la primera atención para que complete los datos solicitados en el rubro 9"* · (4) remisión de los cuatro formularios a Salud Ocupacional.

**Plazos legales**: el trabajador damnificado o sus familiares, **30 días** de ocurrido; **los empleadores, 3 días** de haber tomado conocimiento (Ley 1625 y Dto. Reglamentario 4454/86 — vigencia no verificada, texto de 1995).

Ruteo de copias: ORIGINAL y CUADRUPLICADO → Dirección General de Recursos Humanos, de forma inmediata · DUPLICADO → seguimiento del paciente y cobertura asistencial ante la delegación del ISSN · TRIPLICADO → Subsecretaría de Trabajo, que *"establecerá las Juntas Médicas tendientes a determinar el grado de incapacidad y la relación causal"*.

**Ramifica por jurisdicción**: pág. 62 *"Para Neuquén Capital - Plottier y Centenario"*, pág. 63 *"Para el Interior de la Provincia"*. La Parte II repite la hoja de capital en su pág. 56.

**Los dos tomos NO son duplicados: se reparten los trámites** `[m]` — De 64 títulos en el tomo I y 91 en el tomo II, **solo 4 procedimientos aparecen en ambos** (accidentes de trabajo, largo tratamiento, adopción, marco normativo). El resto se divide:

| Tomo I (72 págs, vertical) | Tomo II (84 págs, apaisado) |
|---|---|
| **Licencia especial deportiva** (p43-44) | Rendir examen · Razones particulares |
| Ordinaria para descanso anual (p53) | Vacaciones (ordinaria) · Corto tratamiento de salud |
| Accidente de trabajo (p60-61) · Maternidad (p64) | Maternidad · Matrimonio (agente e hijos) · Nacimiento |
| Largo tratamiento (p59) · Representación política (p72) | Enfermedad de familiar · Franquicia por lactancia |
| Cambio de funciones por embarazo (p68) | Servicio militar · Junta de Clasificación · Junta Electoral · EMETA |
| Renuncias (p36-37) · Escalafón · Ascensos | **Régimen disciplinario · prevención sumarial · abandono de cargo** |
| Tabla de códigos de cargos (p16-33) | **Índice temático (p78)** |

Consecuencia: **el POC necesita los dos tomos**. Recortar el II perdería maternidad, matrimonio, nacimiento, enfermedad de familiar, corto tratamiento y vacaciones, que son las licencias de uso más frecuente.

**El índice temático es el inventario maestro** `[m]` — Tomo II, páginas 78 a 82. **76 entradas catalogadas** con tres columnas: nombre de la licencia · escalafón · página de su hoja de trámite. Es la semilla del grafo normativo, ya tabulada por el CPE:

- **Dos escalafones paralelos**: `Docente` (Estatuto del Docente) y `General` (EPCAPP, Estatuto del Personal Civil de la Administración Pública Provincial), con licencias equivalentes pero **artículos y trámites distintos**; algunas figuran como `Ambos`. Las hojas de trámite docentes están en páginas 36-110 y las generales en 114-137, con numeración continua entre tomos (tomo I ≈ 1-72, tomo II ≈ 73-156).
- **Ocho grupos temáticos**: licencia ordinaria para descanso anual · licencias por enfermedad · licencias por maternidad · licencias por designaciones en cargos directivos · otras licencias · justificaciones · franquicias · régimen disciplinario.
- El grupo disciplinario cataloga las ocho sanciones del `Art. 54°` del Estatuto del Docente, de amonestación a exoneración (páginas 102-109), más el `Art. 109°` del EPCAPP para el escalafón general.

`[m]` **Depurado.** El primer recuento dio 86 porque incluía líneas de continuación que el OCR parte y vuelve a pegar mal. Cruzando las dos lecturas del tomo II quedan **76 entradas reales**, y los fragmentos que sobreviven se **reportan** en vez de entrar callados: **6 nombres** llevan dos filas soldadas —reconocibles porque el escalafón de una queda pegado al encabezado de la siguiente— y no reclaman hoja, porque un nombre que son dos licencias no puede decir cuál se tramita dónde.

**Consecuencia de alcance:** el dominio son **~80 casos catalogados sobre dos estatutos**, no ~20 tipos sobre uno. Esto redimensiona el set de evaluación y descarta poblar el grafo enteramente a mano: el camino es parsear el índice temático, que ya es una tabla.

**El Decreto no es la norma aplicable para el personal del CPE en varios casos** `[v]` — Hallazgo del recorrido del caso deportivo. La hoja *Licencia Especial Deportiva* del Manual (tomo I, **pág. 43**) no remite al `Art. 7°` del Decreto 1429/73 sino a la **`Resolución N° 1405/88`** del CPE (código a informar `21405`), y su alcance es **más amplio** que el del Decreto:

> *"Esta licencia se otorgará a todo deportista que sea designado por autoridad competente para representar a organismos deportivos oficiales. A los dirigentes, entrenadores, directores técnicos, jueces, árbitros…"*

Aplica *"en todos los niveles, modalidades o áreas que integran el CPE"*, a **Escalafón Docente** (Titular, Interino) y **Escalafón General** (Permanente, Temporario). **No exige justas internacionales ni constancia del Comité Olímpico Argentino** — que es lo que sí exige el `Art. 7° inc. h)` del Decreto.

Requisitos según el Manual: *"el agente deberá presentar constancia respectiva"*; al reintegrarse, *"constancia expedida por autoridad organizadora la que contendrá período de participación [y] función"*; y si supera los **treinta (30) días**, el circuito de la pág. 44, con **Formulario 002**, constancia de designación y nota solicitando extensión.

**Consecuencia grave para el proyecto:** un RAG que recupere el `Art. 6° inc. h)` del Decreto y se detenga ahí —o que lo complete con el `Art. 7°`— **da una respuesta más restrictiva que la norma que realmente rige**. Es el mismo modo de falla "bien fundado y administrativamente equivocado", pero con una vuelta de tuerca: no es que falte el artículo condicionante, es que **el cuerpo normativo correcto es otro**. Esto refuerza que el grafo tiene que modelar `rige_para(escalafón, organismo)` y no solo `condiciona`.

`[v]` **Y abre un hueco de corpus**: la `Res. 1405/88` **se cita pero no está en el corpus**. `grep` sobre los tres documentos la encuentra únicamente en la pág. 43 del Manual. Sin su texto, el sistema no puede fundar la respuesta correcta — solo saber que existe y derivar.

**La recuperación de estructura se hace sin modelo de visión** `[m]` — Medido sobre la página 36 del tomo I: el texto embebido (Readiris) recupera 11 de 25 encabezados de tabla; re-renderizar a 300 dpi y re-OCRizar con tesseract recupera **16 de 25**; y agrupar las palabras por su coordenada `left` del TSV reconstruye **7 columnas** con un script de veinte líneas sin afinar. Como la tabla tiene líneas dibujadas, detectarlas con visión clásica es más robusto que clusterizar huecos de texto, y es determinista. `[m]` El preprocesado agresivo (binarizado + despeckle) **empeoró** el resultado: 14 encabezados contra 16 del render simple. `[i]` Para los diagramas de carriles el mismo enfoque geométrico debería servir, porque también son cajas con bordes dibujados — **no medido**, y es el riesgo abierto de §F. Nota: las pruebas corrieron con tesseract en inglés; falta instalar el paquete de español.

`[i]` **ISSN** aparece como carril y como destino del duplicado; el Manual no expande la sigla en el texto extraído. Por contexto —informa al agente cuándo está en condiciones de jubilarse y da cobertura asistencial por delegaciones— sería el Instituto de Seguridad Social del Neuquén. No verificado.

**Los carriles cambian según el trámite** `[v]` — Jubilación: `ISSN · DGRH · AGENTE · ESTABLECIMIENTO · DISTRITO`. Accidente: `ESTABLECIMIENTO · SALUD OCUPACIONAL · DGRH · SUBSECRETARÍA DE TRABAJO`.

**Otros elementos estructurados** `[m]`:
- **Formularios numerados**: 001, 002, 003, 006, 007, 009, 011.
- **Códigos de trámite confirmados**: 1101 (jubilación ordinaria), 1108 (edad avanzada), 1102 (invalidez). Hay más, pero un inventario limpio depende del re-OCR: los números de 4 cifras se confunden con años y números de decreto.
- **Plazos procesales**: 24 horas · 3 días · 5 días · 30 días.
- **58 expresiones de cantidad** (días/meses/años) solo en el Régimen.
- **Actores por frecuencia en el Manual**: Director (38), Vicedirector (8), CPE (7), Junta de Clasificación (5), DGRH, Departamento de Administración, Supervisor.
- **Cobertura temática del Manual**: licencias (125 menciones), renuncias (16), justificaciones (17), franquicias (15), jubilaciones (10), traslados (6), Junta de Clasificación (5), cambio de funciones (3), acumulación, concurso.
- **Estatuto del Docente**: ~50 capítulos en 8 títulos (concursos, titularización, calificaciones, escalafón, puntaje, incompatibilidades).

## B3. Problemas conocidos

**El Manual es un impreso de enero de 1995** `[v]` — Al pie de cada página: `1ra. Edición - Enero 1995` (22 apariciones). Tiene 31 años. Los encabezados dicen "SECRETARIA DE ESTADO DE EDUCACION / DIRECCION GENERAL DE RECURSOS HUMANOS", nomenclatura anterior a la estructura actual.

**La causa de la degradación no son los typos: es dimensional** `[v]` — La información del Manual es bidimensional (12 columnas + 5 carriles) y el OCR la aplana a una secuencia de texto. Cada celda pierde su columna y cada acción pierde su actor. **Aunque el OCR hubiera leído cada carácter perfecto, el documento seguiría siendo inservible**, porque la estructura no está en las letras.

**Inventario de daño** `[m]`:
- 213 casos de basura proveniente de líneas y flechas del diagrama leídas como caracteres (`~`, `\`, `:;`, `|--`). Es la fuente dominante.
- 37 casos de `0→O/o`, concentrados justo en los números de formulario: `NO009`, `n° o11`.
- Confusiones de trazo vertical en encabezados sobre trama gris: `SlTUACloN DI RE\IISTA`, `c:;oDIGO`, `\llGENTE`, `D~ECaONGENERALDERECURSOSHUMANOS`, `Tramila`, `siluación`.
- **20 de 62 páginas con texto real (≥50 tokens) superan 15% de basura.** Las páginas sucias promedian 140 tokens contra 296 de las limpias — baja densidad textual, firma de página-tabla.

**El Régimen tiene tres maquetas, no una** `[m]` — Medido con el detector sobre las 66 páginas: **38 verticales (595×842) y 28 apaisadas (842×595)**; 44 páginas con dos columnas y 22 de columna única. Y las dos columnas no siempre son norma/reglamentación: las **págs. 49-50 llevan referencias al margen** (`Ref.: Ley N° 9.688`) en una columna derecha angosta, con el canal en **0,65 del ancho** en vez de 0,50. Un parser que asuma una sola maqueta falla en las tres.

**Hay cuatro notaciones de encabezado de artículo** `[m]` — Medidas sobre los dos documentos:

| Forma | Dónde | Casos |
|---|---|---|
| `Art. 3°-` | Régimen, dominante | — |
| `Art. 10-` *(sin grado)* | Régimen | 2 de 42 |
| `Artículo N.-` *(sin grado, punto antes del guion)* | **Estatuto, dominante** | 307 |
| `Artículo N°-` · `Artículo N°.-` · `Artículo N-` | Estatuto | 13 · 16 · 9 |

Fijar cualquiera de ellas pierde artículos en silencio. Detectado por el invariante de secuencia —los números saltaban 9→11 y 12→14—, no a ojo: una regex que exigía `°` perdía dos artículos del Régimen, y una que exigía `°-` encontraba 13 de 407 en el Estatuto.

**Lo que separa un encabezado de una cita es el guion** `[v]` — `Art. 3°-` es encabezado; `Art. 3°, inciso b)` es una cita dentro de una oración. Importa porque la columna es angosta y las citas se parten al principio de línea: aceptar `°` suelto recogía 4 citas como si fueran artículos.

**Las 100 normas cosechadas, medidas** `[m]` — Bajadas y contadas el 15/11/2026: **100 documentos, 808 páginas, 47 MB**. El `robots.txt` del sitio lo permite y se verificó ese día.

| | |
|---|---|
| Sin capa de texto utilizable | **38** (37 sin nada de texto) |
| Producidos por Readiris | **25** — el mismo OCR que dejó ilegible el Manual |
| Word 2010 · Ghostscript | 15 · 15 |

⚠️ **Readiris Build 5644 aparece en archivos subidos en 2025**, así que el problema de OCR degradado **no es solo del material viejo**: lo que el CPE publica hoy también llega escaneado y mal leído.

**Las subpáginas del índice viven en URLs de primer nivel** `[v]` — `/maternidad/`, `/continuidad/`, no bajo `/normativas-resoluciones-disposiciones/`. Filtrar por el prefijo del índice devuelve **2 archivos en vez de 100**.

**El desfasaje de numeración del Manual tomo II NO es constante** `[m]` ⚠️ — Corrige una afirmación anterior de este documento. Donde el número impreso se lee en la página, el desfasaje es **+65** (PDF 2 a 35, impresas 67 a 100) y se verifica con `LICENCIA POR VACACIONES (ORDINARIA)`, impresa 114 = PDF 49. Pero `LICENCIA POR MATERNIDAD` está en el PDF 58 y el índice la cita en la impresa 119, que daría **+61**. La numeración deriva en algún punto del tomo.

**Consecuencia:** el número de página **no sirve como clave** para contrastar el índice contra las páginas; la aritmética produce discrepancias que son culpa del mapeo y no del corpus. El contraste se hace **por nombre de licencia**, que es lo que el índice realmente identifica y lo que cada página imprime como título.

**El índice temático, leído dos veces** `[m]` — Se lee del escaneo original **y** del re-OCRizado, porque **fallan distinto**: el re-OCR lee mejor las palabras (`LICENCL4S POR ENFEmfEDAD` → `LICENCIAS POR ENFERMEDAD`) y **peor los dígitos** (`53`→`33`, `91`→`9]`, `54/5`→`SY5`). Se toma el nombre del re-OCR y la página del original, y los **9 desacuerdos quedan marcados**. A diferencia del caso del alfabeto ASCII, acá el cruce sí es validación: las dos lecturas fallan por razones distintas.

**Resultado del contraste** `[m]`: **76 entradas de índice, 60 caen en una página que las documenta.** Las 15 restantes son **sanciones** (`Inciso a) Amonestación`, `Abandono de cargo`), que son otra sección del Manual y están fuera del alcance de licencias. 14 grupos temáticos.

**El Estatuto tiene ocho páginas de grilla** `[m]` — Las págs. **64, 107, 137, 138, 179, 201, 204 y 228** son tablas de salarios por cargo e índices, de 4 a 9 columnas. Medido sobre los dos documentos: una página tiene **0, 1, 2, 4, 5 o 9** franjas verticales que parten texto, y **nunca 3**. Una o dos son una maqueta; cuatro o más son una grilla. El Régimen no tiene ninguna.

Importa porque el detector parte en **dos**: en una grilla el hueco más ancho no es un canal, y partir ahí devuelve dos mitades de tabla que se leen como prosa y son falsas — el mismo daño que sufrió el Manual. Esas páginas se marcan `layout="grid"` y quedan para la reconstrucción de tablas. Al excluirlas, un «artículo» detectado se cayó: era basura de una tabla aplanada.

**El Régimen son cinco anexos y solo uno es normativo** `[v]` — Marcas `ANEXO` en las págs. **2, 4, 33, 42 y 47**. El **ANEXO I es la `RESOLUCIÓN N° 396`** del 9 de marzo de 1973, que aprueba el régimen; el **ANEXO II es el Régimen propiamente dicho** y su primera página lo rotula sin ambigüedad: *"RÉGIMEN DE LICENCIAS, JUSTIFICACIONES Y FRANQUICIAS (Decreto N° 1.429/73) Y SU REGLAMENTACION"*, con los encabezados de columna `R E G I M E N` | `R E G L A M E N T A C I Ó N`. Las etiquetas de reglamentación viven en las págs. 6-29.

Los anexos III, 4 y 5 **transcriben artículos sueltos de otras leyes**, así que su numeración salta por diseño (21 de los 38 artículos detectados caen ahí) y el chequeo de secuencia no aplica. La p49 no es articulado sino una lista de normas referenciadas, y los **anexos 4 y 5 son los formularios en blanco** (`SOLICITUD DE LICENCIA` y siguientes).

**Los incisos del Régimen son 69, y tres se escriben con letras del alfabeto español** `[m]` — Extraídos del ANEXO II:

| | Art. 1° | Art. 3° | Art. 4° | Art. 5° | Art. 6° | Art. 7° | Art. 8° | Art. 9° |
|---|---|---|---|---|---|---|---|---|
| Incisos | 2 | **16** | 5 | **14** | 11 | 11 | 7 | 3 |

El Art. 3° corre `a … k, l, ll, m, n, ñ` y el Art. 5° `a … l, ll, m`. **`ll` y `ñ` son letras**, y una expresión regular `[a-z]` descarta esos tres incisos sin decir nada: el chequeo de secuencia tampoco los extraña, porque el alfabeto contra el que compara tampoco los tiene. El alfabeto del decreto es `a b c d e f g h i j k l ll m n ñ …` — usa `ll` y `ñ` pero **no** `ch`.

⚠️ `[v]` **Y esto invalida una verificación cruzada que dábamos por buena.** Un conteo manual previo había dado 14 para el Art. 3° y 13 para el Art. 5°, y el parser dio lo mismo. Pareció confirmación y no lo era: **los dos contaron con el mismo alfabeto ASCII y los dos perdieron los mismos tres incisos**. Dos métodos que comparten un supuesto coinciden sobre el supuesto, no sobre el documento.

**El Régimen tiene al menos una reglamentación mal etiquetada** `[v]` — En la pág. 9, al lado del **inciso i) del `Art. 3°`**, la reglamentación está rotulada **`Art. 4°- inciso i)`**. Por contenido —habla de cómo las licencias del `Art. 4°` afectan a la ordinaria del `Art. 3°`— parece un error de tipeo del impreso. Verificado sobre la imagen, no es pérdida de OCR: el documento es nativo digital (Word 2010, 0,5% de corrupción).

**Consecuencia de diseño:** el pareo de columnas **no puede hacerse por etiqueta**. Va por solapamiento vertical de los bloques, con la etiqueta como verificación cruzada; cuando las dos no coinciden, el registro se marca como conflictivo y se declara, en vez de elegir una en silencio. `[i]` Probablemente haya más casos: hay 62 etiquetas y solo se auditó la pág. 9.

`[m]` **Las etiquetas de reglamentación resuelven todas** a un artículo detectado en la columna izquierda, y ningún bloque queda sin parear. Es el invariante más fuerte que tiene el documento, porque las dos columnas fueron tipeadas por separado y coinciden.

`[m]` **El Régimen tiene 64 etiquetas de reglamentación de inciso: 38 con texto y 26 que dicen "Sin reglamentación".** El documento contiene además 36 apariciones de esa frase en total, pero las otras son etiquetas de artículo entero (`Art. N°- Sin reglamentación`, sin inciso) y casos en los anexos — conflacionar los dos conteos era un error de una versión anterior de esta nota.

**El re-OCR con `ocrmypdf --force-ocr -l spa` resuelve la capa de texto** `[m]` — Medido sobre el tomo I: **24 segundos** para las 72 páginas con 4 jobs, y **+3.415 palabras recuperadas (13.827 → 17.242, +25%)**. Corrige los seis errores de referencia de la pág. 43: `deponista→deportista`, `Res.W→Res. N°`, `ar'lo→año`, `Formo W002→Form. N° 002`, `elCPE→el CPE`, `laque→la que`. **Conserva las coordenadas** porque devuelve un PDF, no markdown — condición necesaria para que lo consuman `columns.py` y el bucketeo de tablas. `--redo-ocr` **no** sirve: no toca la capa de Readiris; hace falta `--force-ocr`.

**El Manual no tiene una sola línea vectorial** `[m]` — `pdfplumber` devuelve `lines=0, rects=0, curves=0, images=1` en todas las páginas: cada página es **una sola imagen**. Las líneas de las tablas y de los carriles son píxeles. Cualquier plan que dependa de leer las líneas dibujadas desde la capa de texto es inviable.

**Pero las líneas se detectan en la imagen, y exactas** `[m]` — Un barrido de píxeles sobre la pág. 43 renderizada a 150 dpi encuentra **13 líneas verticales** en `x = [154, 235, 324, 430, 536, 666, 780, 878, 1000, 1130, 1260, 1366, 1540]`, o sea las fronteras de sus **12 columnas** — 11 encabezados, porque el de situación de revista abarca dos. Quince líneas de código, determinista, por página — que es necesario porque las posiciones **varían ~10pt entre páginas** y un juego fijo de coordenadas no transfiere.

`[m]` **Lo que no funciona: clusterizar huecos de texto en las tablas densas.** Restringir el detector de franjas a la banda de la tabla funciona en algunas páginas (p39: 13 franjas, p40: 12) pero da **cero** en la pág. 43: el texto envuelto de las celdas, sumado entre filas, tapa todos los huecos. Por eso la vía es la imagen, no el texto.

`[m]` **El detector de grillas solo ve tablas de página completa.** La pág. 43 vuelve como `single-column` porque la prosa de arriba y las notas al pie cruzan todo el ancho. Las tablas embebidas en una página con prosa necesitan acotar la banda primero.

**El escaneo en sí está limpio y es legible** `[v]` — verificado visualmente sobre las páginas 16, 35, 36 y 47. El problema es la herramienta de conversión, no la imagen. `[m]` Re-OCRizar el escaneo limpio a 300 dpi recupera 16 de 25 encabezados contra 11 del texto embebido, y las coordenadas del TSV reconstruyen 7 columnas. No hace falta un modelo generativo.

**El Régimen tiene maqueta a dos columnas** `[v]` — norma a la izquierda, reglamentación a la derecha. `pdftotext` las intercala en la misma línea. El chunker de ventana deslizante de la cátedra (`raglib/documents.py`) mezclaría norma con reglamentación de otro inciso.

**Vigencia: el riesgo principal y no resuelto** `[v]` — El Decreto es de 1973 y el Manual de 1995. La columna del Manual dice `REGLAMENTACION VIGENTE` — vigente en 1995. Existe evidencia de modificaciones recientes al régimen de licencias médicas. La cadena de resoluciones modificatorias **no está verificada**.

**Dos hojas comparten un título truncado** `[m]` — `sheet:Manual_de_procedimientos:65:0` y `:66:0` devuelven las dos `LICENCIA PARA ATENCION DE UN FAMILIAR ENFERMO O ACCIDENTADO QUE REQUIERA ATENC`: el título sigue y viene cortado en la fuente. **Son indistinguibles por título**, así que ninguna métrica que identifique una hoja por su nombre puede separarlas, y una expectativa escrita a mano contra ese título acepta cualquiera de las dos. Apareció al pasar el puntaje de ficha a cruce exacto (§M20): el prefijo lo tapaba. No afecta los 99 casos del set —ninguno espera esas hojas— pero sí a `BY_HAND_EXPECTS`.

**Un encabezado del Régimen declara otro artículo** `[m]` — El registro que el parser ubica en `Art. 3°, inciso i)` por su columna tiene un texto que arranca *«Art. 4°- inciso i) Cuando las licencias por el Art. 4°, incisos a), b), c) y d), abarquen el receso funcional…»*. **El parser tiene razón y la fuente se equivocó**: el `Art. 4°` del decreto no tiene inciso `i` —sus incisos son `a` a `e`— y el `Art. 3°` sí, y el contenido (licencia ordinaria absorbida por el receso) es materia del 3°. Es **1 de 124** registros y apareció leyendo las preguntas de §M25 una por una, no con un chequeo.

## B4. Lo que falta conseguir

1. La cadena de resoluciones que modificaron el Decreto 1.429/73 desde 1973. **Parcialmente resuelto**: el índice de RRHH aporta 100 normas y se cosecha (§B1). Lo que queda es lo que el CPE no publicó ahí; vía: InfoLeg provincial y Boletín Oficial.
2. Si existe una edición del Manual posterior a 1995.
3. Si el sector Legislación de CEDIE tiene texto completo o solo fichas catalográficas.
4. Si el CPE de Neuquén ya tiene algún asistente normativo interno no indexado en la web.
5. **El texto de la `Resolución N° 1405/88`** (licencia especial deportiva), citada por el Manual pero ausente del corpus. `[i]` Probablemente haya más resoluciones en la misma situación: el Manual cita normas que no incluye. Hay que auditar sistemáticamente qué normas cita cada hoja de trámite y cuáles de ésas faltan — ahora contra el índice cosechado, que es donde pueden estar.
6. **Cuál norma rige cuando hay varias sobre la misma materia.** La cosecha agrava el problema en vez de resolverlo: trae modificatorias sin decir qué deroga a qué. «La más nueva gana» no alcanza —ver §E.

---

# C. Estado del arte

## C1. Sistemas desplegados

**Chat Normativo — CGE, Corrientes** `[v]` — `consejo.mec.gob.ar/chatbot`. Asistente sobre normativa educativa provincial (Estatuto del Docente, Reglamento Escolar). **Construido sobre Google NotebookLM.** Responde en lenguaje natural con referencias numeradas; al pasar el mouse se ve el fragmento original. Descargos explícitos: las respuestas son *"orientativas"*, pueden contener imprecisiones, y *"toda consulta o decisión administrativa deberá basarse exclusivamente en la normativa original vigente"*. **Sin evaluación publicada.**

**NEXO IA — MECCyT, Chaco** `[v]` — `nexoia-chaco.netlify.app`. Piloto lanzado en septiembre de 2026. **Cinco agentes**: LEX (legal), DATA, REDACTA, ALERTA, CONVIVE. Cubre Ley 26.206, Ley 647-E (Estatuto del Docente de Chaco), resoluciones del CFE y decretos provinciales. LEX cita artículos específicos. Entre sus flujos publicados figura **"cálculo de licencias (3 minutos)"**. Usuarios: docentes, directivos, personal ministerial. **Sin evaluación publicada.**

**Governed Sovereign RAG — Tlaxcala, México** `[v]` — arXiv 2610.36561. El referente metodológico. Desplegado en el portal oficial del estado: 1.143 trámites, 924 oficinas. Tres pilares: (a) **ruteo epistémico tripartito** — responder / pedir aclaración guiada por facetas / **abstenerse**; (b) **verificador numérico determinista** con invalidación SHA-256, todo monto o plazo debe pertenecer al registro oficial recuperado; (c) plantillas deterministas para tráfico repetitivo.
Evaluación: **380 trazas de producción en 8 semanas + benchmark estratificado de 200 consultas con 5-fold CV**. Resultados: 86,41% ± 7,50%; **89,47% del tráfico resuelto sin generación libre**; **cero alucinaciones en montos fiscales** en 40 casos; 86,50% de exactitud estricta (+10 pts sobre baseline de gate binario). Números incómodos y útiles: **53,33% de abandono de usuarios durante las aclaraciones** (resolución efectiva 70,87%) y p95 de 30,4 s bajo cola de CPU.

**gov.pt — Portugal** `[v]` — Asistente virtual con RAG sobre 2.300+ servicios públicos, abierto al público desde enero 2025, gratuito y sin autenticación.

**España** `[v]` — 25 chatbots desplegados en administración pública (5 nacionales, 4 regionales, 14 locales). La literatura observa que **la evaluación rigurosa de sistemas en producción, en lugar de prototipos, sigue siendo rara**.

**Neuquén** `[v]` — Hay actividad en IA educativa pero **no se encontró evidencia de un asistente de normativa para directivos**: existe un chatbot de WhatsApp del CPE para novedades a familias y estudiantes (+54 299 4766441), ~9.000 docentes capacitados en IA vía Escuela Digital Neuquina, y un chatbot provincial de Defensa del Consumidor (otro dominio). Esto es ausencia de evidencia, no evidencia de ausencia.

## C2. Literatura

**Cuánto fallan estos sistemas**

| Hallazgo | Fuente | Número |
|---|---|---|
| Herramientas legales comerciales vendidas como "hallucination-free" por usar RAG | Magesh et al., Stanford RegLab — arXiv 2405.20362, *J. Empirical Legal Studies* 2025 | Lexis+ AI **17%**, Westlaw AI-AR **33%** de alucinación |
| QA sobre normativa estatutaria (no jurisprudencia) | LaborBench, Yale 2026 | F1 **< 70%** incluso con RAG |
| Benchmark de retrieval legal anotado por expertos | LegalBench-RAG — arXiv 2408.10343 | 6.858 pares, 79M caracteres |
| Statutes con soporte etiquetado | Housing Statute QA, RegLab — arXiv 2505.03970 | 6.853 pares QA |

**Taxonomía de errores de Stanford** `[v]`, la más útil para diseñar la evaluación: ***incorrect*** (describe mal la norma) vs ***misgrounded*** (describe bien la norma pero cita algo que no la sostiene). El segundo es el peligroso porque parece correcto.

**Trabajo relacionado sobre groundedness y citas** `[v]`: *Measuring the Groundedness of Legal QA Systems* (arXiv 2410.08764) · *LegalCiteBench* (arXiv 2605.10186) · *Knowing the Form, Not the Function: Auditing Answer–Authority Decoupling in Legal Benchmarks* (arXiv 2608.02621).

**El antecedente más cercano en método y lengua no inglesa** `[v]`: *Evaluating RAG for French immigration law: a benchmark and baseline study* (arXiv 2607.24449) — derecho administrativo, lengua no inglesa, benchmark + baseline. Es el formato de informe a imitar.

**Técnicas que atacan los problemas concretos de este corpus** `[v]`:

| Problema del corpus | Técnica publicada |
|---|---|
| Maqueta a dos columnas, estructura de artículos | *StrucChunk: Structure-Aware Retrieval for Legal Document RAG* — arXiv 2610.26313 |
| Respuesta incompleta por recuperar un solo artículo | *Enhancing Legal IR Through Metadata-Driven Multi-Hop RAG* — COMPSAC 2026. Descomposición de consulta + extracción de metadatos guiada por LLM + retrieval híbrido sparse-dense + reranking con cross-encoder de dominio. La literatura es explícita: *"las consultas legal-administrativas son inherentemente multi-hop"* |
| Vigencia de un decreto de 1973 | *Graph RAG for Legal Norms* — arXiv 2505.00039. Recuperación *point-in-time*, eventos legislativos como nodos. El RAG plano *"es ciego a la estructura jerárquica, diacrónica y causal del derecho"* |
| Cuándo no responder | *Building Legal Reward Models for Grounding and Abstention* — arXiv 2609.14739; conformal abstention con garantías de faithfulness |
| Arquitectura multiagente para compliance | *RAGulating Compliance* — arXiv 2508.09893 (multiagente + grafo de tripletas regulatorias); *A Multi-Agent RAG Framework for Regulatory Compliance Checking* — TOSEM 2025, `doi/10.1145/3785472` |

**RAG en español — los dos baselines publicados** `[v]`:

*Evaluación Experimental de Estrategias de Retrieval en Arquitecturas RAG Aplicadas al Dominio Judicial* — Julio César Bossero, **UNLaM**, 55 JAIIO (2026). `55jaiio.sadio.org.ar/wp-content/uploads/2026/07/25.pdf`. Corpus de **2.592 fallos judiciales argentinos, 46.382 fragmentos**. Pipeline local: Recursive Character Text Splitter + ChromaDB + `all-mpnet-base-v2` + LLM local. Sin reranker.

| Métrica | Promedio | Desvío |
|---|---|---|
| Precision@5 | **0,200** | 0,094 |
| MRR | 0,541 | 0,349 |
| Similitud coseno | 0,758 | **0,021** |

Dos cosas decisivas: **usa un modelo de embeddings en inglés** (`all-mpnet-base-v2`) sobre texto en español; y **la similitud coseno no contiene información sobre relevancia** — se mantiene entre 0,71 y 0,77 mientras la precisión varía de 0,00 a 0,40. Una consulta obtiene Precision@5 = 0,00 y MRR = 0,00 con similitud 0,773. El autor lo reconoce: el modelo *"logra agrupar los fragmentos en una región semántica coherente, incluso cuando la precisión de la respuesta relevante es baja"*. Su trabajo futuro declarado: *"embeddings jurídicos especializados, técnicas de re-ranking con cross-encoders y optimización del esquema de chunking"*.

*Terminology Enhanced Retrieval Augmented Generation for Spanish Legal Corpora* — Martín-Chozas, Calleja, Rodríguez Limón (UPM), LDK 2025, ACL Anthology `2025.ldk-1.16`. Corpus: **Estatuto de los Trabajadores español**, estructuralmente lo más cercano al Estatuto del Docente. Compara Mistral / LLaMA3.2 / Granite3-dense con **RoBERTalex** y **roberta-base-bne**, más expansión de consulta con sinónimos de terminología controlada. Mejor combinación Mistral + RoBERTalex: ROUGE-1 0,35 · ROUGE-L 0,23 · F1 0,19 · BERTScore 0,95. La expansión de consulta sube F1 de **0,19 → 0,21** y SAS de 0,59 → 0,60. El paper califica al español como ***"low-resource language"*** para el dominio legal.

**Modelos de embeddings para español** `[v]` — Marco de referencia: MMTEB (arXiv 2502.13595, ICLR 2025), 500+ tareas y 250+ idiomas; `github.com/jina-ai/mteb-es` para datasets en español. Números que circulan para retrieval en español (nDCG@10): jina-embeddings-v3 = 52,12 · bge-m3 = 47,75 · multilingual-e5-large = 44,55, con `bilingual-embedding-large` y `jina-embeddings-v3` punteros. **Salvedad**: esas cifras provienen del material de Jina — conflicto de interés; conviene confirmar en el leaderboard de MTEB.
Específicos de dominio legal español, del Plan-TL del BSC: **RoBERTalex** (preentrenado sobre 8,9 GB de corpus legal español) y `roberta-base-bne`; además *MEL: Legal Spanish Language Model* (arXiv 2501.16011).
`[i]` RoBERTalex es un modelo enmascarado tipo RoBERTa, no un *sentence-embedding* entrenado con objetivo contrastivo para recuperación; usarlo directo como bi-encoder podría rendir por debajo de un multilingüe entrenado para retrieval, aunque sepa más derecho español. **No verificado** — no se encontró comparación contra e5/bge multilingüe.

## C3. El hueco

Se deriva de C1 y C2, no se afirma suelto:

1. **Todos los sistemas y papers asumen un corpus limpio.** Tlaxcala partió de una base estructurada de 1.143 trámites. Corrientes entregó PDFs a NotebookLM. LegalBench-RAG, Housing Statute QA y LexRAG trabajan sobre texto legal nativo digital. StrucChunk hace chunking consciente de estructura *sobre documentos cuya estructura todavía existe*. Graph RAG construye el grafo asumiendo que la jerarquía es parseable. **Ninguno aborda la recuperación de estructura como paso previo medible.**
2. **Ninguno de los dos sistemas provinciales argentinos publicó evaluación.** Y la literatura señala que, en general, la evaluación de sistemas en producción es rara.
3. **No existe benchmark de QA sobre normativa administrativa argentina en español con el artículo de soporte etiquetado.** El equivalente más cercano, Housing Statute QA, tiene 6.853 pares etiquetados — de derecho habitacional de EE.UU.
4. **Nadie comparó embedders sobre normativa administrativa en español.** Los dos papers en español lo nombran explícitamente como trabajo futuro y ninguno lo hizo.

---

# D. Mediciones propias

Las 75 mediciones viven en [`MEDICIONES.md`](MEDICIONES.md), cada una con su método,
su resultado y su tabla de amenazas a la validez. Acá queda el índice, porque el
título de cada medición **es** su veredicto. Las que llevan `[!]` tienen la
conclusión corregida en otra, y la decisión que rige se lee en §E.

- **§M1** — Degradación OCR por documento
- **§M2** — Degradación por página
- **§M3** — Cross-encoder de la cátedra sobre consulta en español
- **§M4** — Test controlado español vs inglés
- **§M5** — Reranker multilingüe
- **§M6** — Recuperación determinista de estructura
- **§M7** — Viabilidad de la cosecha
- **§M8** — Qué recupera leer cada tabla dos veces
- **§M9** — Qué deja a la vista el grafo normativo
- **§M10** — El embedder en español · `[!]` su conclusión está corregida más adelante
- **§M11** — Qué aporta cada etapa del pipeline híbrido · `[!]` su conclusión está corregida más adelante
- **§M12** — HyDE: funciona, y lo decide una capacidad del generador que aparece entre 4B y 9B
- **§M13** — El brazo léxico: por qué BM25Okapi, y qué pasa al tocarlo
- **§M14** — Componer el índice con el grafo, y descubrir que la propiedad que el diseño vendía era otra
- **§M15** — El escalafón general no existía, y su estatuto estaba en el corpus
- **§M16** — El filtro por escalafón: qué gana, y qué no prueba el control
- **§M17** — El sistema entero, de la pregunta a la ficha · `[!]` su conclusión está corregida más adelante
- **§M18** — El set de 99 casos, y lo que el andamio de 42 estaba tapando
- **§M19** — El punto de operación, y tres decisiones que el criterio viejo había torcido
- **§M20** — El puntaje mismo, que era lo único sin tests
- **§M21** — Una revisión externa, y qué sobrevivió a verificarla
- **§M22** — El entregable, medido por primera vez, y una abstención que es una decisión
- **§M23** — Por qué la ficha salía a medias, y que no era el recuperador
- **§M24** — Las 42 abstenciones, una por una
- **§M25** — 108 casos para el 81% del grafo, y la copia medida como variable
- **§M26** — `resolver_circuito()` no se construye, y por qué eso vale más que construirla
- **§M27** — La política gobierna, y lo primero que midió fue contra sí misma
- **§M28** — El Verificador, el grafo, y el único lugar donde un LLM gana algo
- **§M29** — El orden de las reglas, y dos señales que no se alimentan a propósito
- **§M30** — MCP queda afuera: el ataque que defiende ya es imposible acá
- **§M31** — Las cuatro métricas sin nombre, y la novena vez que la métrica decidió la conclusión
- **§M32** — El brazo B, y la tesis medida: la estructura vale la mitad del contexto
- **§M33** — El set de evaluación estaba viejo, y la guarda que lo encontró es la de `#44`
- **§M35** — El reordenador pisaba el orden tejido, y la configuración que teníamos era la peor de las tres
- **§M34** — El guardia de inyección: el canal era el protocolo, no el corpus
- **§M36** — Revisión de seguridad: cinco riesgos, y el primero ya estaba advertido acá
- **§M37** — La decisión del reordenador, y la tabla que faltaba la vuelve fácil
- **§M38** — Los reparos no salían del sistema, y la señal más filosa mide el eje equivocado
- **§M39** — El Verificador sí caza lo que §M38 dejó pasar, y se prende
- **§M40** — Buscar por título de hoja no sirve, y el 53% que parecía bueno era circular
- **§M41** — El EPCAPP se leía por artículo y seis licencias compartían un nodo
- **§M42** — Dieciséis fichas correctas que el directivo no veía, y la regla que las frenaba
- **§M43** — «No saber el escalafón cambia la respuesta» no estaba implementado
- **§M44** — El sexo del agente no es un dato preguntable, y el corpus lo demuestra
- **§M45** — Nombrar la norma volvió el reparo verificable, y era falso en la mitad
- **§M46** — Un espacio del lado equivocado del punto borra una norma sin dejar rastro
- **§M47** — El titular del informe no salía de nada que viva en el repo
- **§M48** — El titular es reproducible, y toda la diferencia es una regla
- **§M49** — El 20% del índice no podía ser entrada, y sacarlo es un canje
- **§M50** — El set no medía la tarea, y por eso nada de lo que mejorábamos mejoraba
- **§M51** — Desambiguar no es preguntar sí o no por cada hermana
- **§M52** — La regla de decisión, escrita antes de medir y no después
- **§M53** — «Abstención correcta» tenía denominador 1, y mide 7 de 10
- **§M54** — Doce hojas citaban igual que otra, y las que comparten cita no dicen lo mismo
- **§M55** — Las cuatro de la lámina 44 sobre el set que mide la tarea, y por fin la causa de §M22
- **§M56** — Dos cambios aceptados por la regla, y el primero que mueve el número de verdad
- **§M57** — Veinte preguntas apartadas, medidas una vez: 0 de 14, y no es sobreajuste
- **§M58** — El decreto que el corpus tenía sin saberlo, y la auditoría que lo rodeó
- **§M59** — El modelo en el recorrido vale 14 a 0, y mi predicción estaba al revés
- **§M60** — Los días estaban bien y la cita mandaba a otro artículo
- **§M61** — Mi propio arreglo colgó una hoja de un texto de maternidad, y las 60 no lo vieron
- **§M62** — Latencia y tokens: el sistema los tenía y los tiraba
- **§M63** — El brazo léxico no aporta un caso propio, y bajarle el peso cuesta cuatro
- **§M64** — Preguntar en vez de derivar vale un caso, no diecinueve
- **§M65** — Elegir la entrada con el término formal: cuatro veredictos se mueven y el saldo es cero
- **§M66** — El sistema preguntaba «¿docente o general?» a quien escribió «una maestra»
- **§M67** — Una revisión externa encontró cuatro cosas, y tres eran defectos reales
- **§M68** — La regla de decisión rechazaba el punto de operación del proyecto
- **§M69** — El titular bajó a 39 porque uno de los 40 contestaba de la mitad equivocada
- **§M70** — La ruta por título: la pregunta que un título contesta, construida y rechazada
- **§M71** — Parsear el articulado cosechado: el cuello era real, el canje no
- **§M72** — La licencia más preguntada del dominio pasa a contestarse, y la regla igual rechaza
- **§M73** — Cien casos más dieron menos evidencia, y la razón es el hallazgo
- **§M74** — La primera tool que llama un agente, y lo que la medición corrigió del diagnóstico
- **§M75** — Seis facetas sacadas del título separan las licencias que ninguna etiqueta separaba, y la regla igual rechaza

## Las épicas ①–⑤ quedan cerradas

Al 25 de noviembre de 2026, con el tracker puesto al día: **57 issues cerrados, 14 abiertos** — y de esos 14, **5 son el alcance condicional de la épica ⑧** y 5 son la entrega. El trabajo de construcción abierto son **dos issues**, los dos de la épica ⑥.

`[!]` **Ese conteo quedó corrido el mismo día y hay que leerlo con esto al lado.** Al 27 de
noviembre son **64 cerrados y 61 abiertos**, y la cuenta se explica por fecha de apertura: los
**14** de arriba son el backlog del 14 de noviembre, y **50 los abrió la revisión de código del
25**. O sea que el número no se movió porque el trabajo se atrasara, sino porque leer el código
encontró 50 cosas — y de ésas, las que se cerraron desde entonces son las que estas mediciones
documentan: `#74` (§M44), `#85`, `#83`, `#123` (§M46), `#119` en su mitad medible (§M47), y `#125`
con `#82` (§M48).

```
abiertos por épica   ① 6 · ② 2 · ③ 7 · ④ 6 · ⑤ 3 · ⑥ 17 · ⑦ 13 · ⑧ 5 · sin épica 2
```

**Y «las épicas ①–⑤ quedan cerradas» sigue siendo cierto, pero de otra cosa.** Lo que cerró es su
alcance: el entregable existe y está medido, y eso es lo que dice la tabla de abajo. Los **26**
issues abiertos contra ①–⑤ son defectos y mejoras que la revisión encontró **después** de
declararlas cerradas, y triagearlos es el plan de la última semana (#124). Una épica cerrada no es
una épica sin defectos conocidos, y escribirlo al revés fue lo que hizo sonar el número a atraso.

| épica | estado | lo que la cierra |
|---|---|---|
| ① Corpus estructurado | ✅ | 15 issues · §M1–§M9 · 1.667 pasajes citables de 4 documentos base más 100 cosechados |
| ② Grafo normativo | ✅ | 9 issues · §M8, §M15 · `data/graph/normativa.json` versionado, los dos escalafones separados |
| ③ Recuperación | ✅ | 8 issues · §M10–§M19, §M32 · híbrido con tejido, filtro de escalafón, expansión por grafo |
| ④ Resolución del caso | ✅ | 9 issues · §M25–§M30 · dos agentes, política de 11 reglas, dos tools; **MCP y supervisor afuera con su número** |
| ⑤ Evaluación | ✅ | 11 issues · §M18–§M33 · set de 100 casos del grafo, cuatro brazos, las siete métricas de la rúbrica; **brazo A afuera** |
| ⑥ Borde y seguridad | 🟡 **6 de 8** | §M34, §M36 · API, interfaz de chat, compuerta HITL, derivación con sello, guardia de inyección medido; **quedan `#50` y `#51`** |
| ⑦ Entrega | 🔴 **0 de 5** | informe, presentación, README, Docker, configs |
| ⑧ Tramitador y acta | ⊘ condicional | declarado como mejora futura si no entra |

**Lo que las cinco cerradas dejan afuera a propósito, cada cosa con su medición**: el brazo A de NotebookLM (§M32 demuestra lo mismo mejor y la consigna no lo pide), MCP (§M30, cero superficie de archivos verificada por AST), el supervisor (§M28, dos nodos fijos), `resolver_circuito` (§M25, 7 de 77 circuitos), el reintento (§M28, 3 correctas por 14 erradas), y el modelo redactando (§M28, no hay nada que redactar).

**Y lo que dejan como deuda declarada**: la meta de `Recall@20 ≥ 0,85` no se alcanza (0,71), la abstención correcta no se puede medir con **este** set —`[!]` desde §M53 se mide con las 10 preguntas fuera de alcance del set a mano, y da **7 de 32**—, y la capa procedimiento de licencias de salud está superada por el corpus (§F riesgo 1) — las tres van al informe como resultado y no como omisión.

---

## La épica ④ queda cerrada

| ítem | estado |
|---|---|
| `calcular_dias()` | ✅ los dos escalafones, y el plan especificaba uno (§M25) |
| `calcular_plazos()` | ✅ los 3 plazos del alcance y la aritmética de fechas |
| `requirements_for()` | ✅ resolviendo entre las filas de la licencia |
| `resolver_circuito()` | ⊘ **no se construye** — §M26, 7 de 77 circuitos |
| MCP | ⊘ **queda afuera** — §M30 |
| property-based tests | ✅ Hypothesis en las tres tools |
| grafo Normativo + Verificador | ✅ sin supervisor (§M28) |
| dos aristas condicionales con halting | ✅ y `RETRIES = 0` medido (§M28) |
| política como datos versionados | ✅ 11 reglas, orden medido (§M29) |
| motor primera-regla-gana, fail-safe | ✅ omisión cerrada |
| respuesta fundada primero | ✅ **sin modelo** (§M28) |

**Tres de los once ítems cambiaron por medición y dos quedaron afuera con su número.** Lo que el plan pedía y no sobrevivió: una tool de días (son dos normas), un supervisor (ceremonia sobre dos nodos fijos), un reintento (3 correctas por 14 erradas), el Verificador por completitud (caza 0 de 8), el modelo redactando (no hay nada que redactar), y MCP.

---

## La épica ⑥, ítem por ítem

| ítem | estado |
|---|---|
| `#45` endpoints de la API | ✅ cuatro, `src/interfaces/api.py:458,457,511,560` — la interfaz, la salud, resolver, derivar |
| `#46` interfaz mínima | ✅ un chat, `src/interfaces/index.html` — sin un solo campo para elegir |
| `#47` human-in-the-loop | ✅ nada sale sin que el directivo lo pida: el aviso se arma al resolver y se entrega en un segundo acto |
| `#48` la acción que sale del sistema | ✅ `ToWebhook` **cruza el borde**, con el sello de vigencia y registro previo al POST |
| `#49` guardia de inyección | ✅ §M34 — entrada delimitada y declarada como dato, marcadores del protocolo rechazados (`smuggles`, `agents/verifier.py:258-266`, aplicado en `verifier.py:349`, `verifier.py:392` y `verifier.py:601`) |
| `#52` medir el detector en español | ✅ §M34, y lo que midió fue que **el canal era el protocolo y no el corpus** |
| `#50` autenticación y autorización | 🔴 **abierto** |
| `#51` event-sourcing con replay | 🔴 **abierto** |

**Los seis cerrados tienen 78 tests** —46 de la API, 19 del Verificador, 13 de la derivación— y la épica dejó
dos hallazgos que no estaban en el plan: que `#52` **cambiaba de superficie** al construir la API (§M34), y los
**cinco riesgos de seguridad** que la revisión encontró después (§M36), tres de ellos sin arreglar.

`[!]` **`#50` y `#51` no son chicos y no están hechos.** `#50` es autorización **durante la recuperación** y no
solo en el borde, que es rehacer el filtro de escalafón con un sujeto; `#51` pide prompts versionados para que
el replay sea fiel. Lo honesto es declararlos mejora futura en el informe, no dejarlos abiertos como si fueran a
entrar en los días que quedan.

---

# E. Decisiones vigentes

**El proyecto no es "diferencial".** Cubre los 7 ítems obligatorios sin forzar nada, más 1 de los 2 opcionales. Encuadrarlo bajo la cláusula de proyecto diferencial activaría una revisión de equivalencia de carga que no hace falta pasar.

**Alcance del POC: licencias y justificaciones.** El propio Manual lo justifica: licencias (125 menciones), justificaciones (17) y franquicias (15) dominan el documento. Renuncias, jubilaciones, traslados, Junta de Clasificación y concursos quedan fuera del POC.

**Modelo de visión documental: no se usa — medimos que no hace falta.** No reclamamos el ítem opcional de CNN/ViT. La recuperación de estructura se hace **determinista**: re-render a 300 dpi, re-OCR con tesseract, y reconstrucción de columnas agrupando palabras por su coordenada `left` del TSV (medición M6). Tres razones: (1) nuestra propia medición muestra que la vía determinista gana en tablas —16 de 25 encabezados contra 11 del texto embebido, y 7 columnas reconstruidas con veinte líneas sin afinar—; (2) **es más coherente con la tesis**: si el argumento del proyecto es que el LLM no decide, recuperar la estructura con código en vez de con un modelo generativo refuerza ese argumento en lugar de contradecirlo; (3) con el calendario que hay hasta la entrega, saca una dependencia que no hay margen para depurar. Los diagramas de carriles también son cajas con bordes dibujados, así que el mismo enfoque geométrico aplica. **El proyecto entrega 7 obligatorios + 1 opcional** (la acción automática), y la consigna no exige los dos.

**Sin fine-tuning.** Lo manda la consigna. Hay tres modelos y ninguno se entrena: embeddings, cross-encoder y generador. BM25 no es un modelo (es estadística en runtime) y la recuperación de estructura tampoco usa ninguno. Lo que se construye es el grafo normativo, los agentes, la lógica determinista y la evaluación.

**Punto de operación del pipeline de respuesta** (M19): **reordenador prendido, 5 pasajes de entrada, `e5-base`**. Las tres cosas se midieron contra lo que el sistema produce —cuántas fichas vuelven de otra licencia— y no contra la ventana del reordenador, que era el criterio de §M10 y §M11. El resultado: de **25 fichas equivocadas a 8** sobre 99 casos, 85% de precisión contra 66%, sin agregar una línea de modelo. El precio son 21 abstenciones más, y §F riesgo 3 dice que preguntar cuesta.

**Y cómo entra la opinión del reordenador** (M35, M37): **decidiendo el orden**, `RERANKER_DECIDES = True`. Es la cuarta cosa del punto de operación y estuvo implícita hasta que §M35 encontró que `search` ordenaba por el logit del cross-encoder descartando el orden fundido y tejido. Eso contradice lo que `fuse` tiene escrito —las escalas no tienen unidades comunes— y **se elige igual**, con el número: decidir deja **8 fichas equivocadas** y opinar **15**, y sobre las 52 preguntas que no copian el título de la hoja opinar compra 6 correctas por 6 equivocadas. La contradicción queda elegida y escrita en vez de accidental, y la otra conducta queda implementada y testeada para que volver atrás sea cambiar una constante.

**Cambio de embedder y reranker a multilingües.** Es selección de modelo, no ajuste fino, así que queda dentro de la consigna. Es obligatorio por partida doble: con 0,446 de separación el cross-encoder vuelve la abstención inimplementable (M4/M5), y el embedder de la cátedra **está invertido** en español —separación −0,031, el irrelevante por encima del relevante (M10)—. `[!]` **Esta decisión quedó corregida por §M19 y el texto anterior decía lo contrario.** §M10 eligió `e5-large` y §M11 dejó el reordenador apagado, las dos veces por **cuántos casos caen dentro de la ventana de 30**. §M19 remidió ambas contra lo que el sistema produce —cuántas fichas vuelven de otra licencia— y las dos se dieron vuelta. Lo que manda el código hoy: **`intfloat/multilingual-e5-base`** para el brazo denso (`rag/retrievers/hybrid.py:69`) y el **reordenador prendido** en el pipeline de respuesta (`answer.py:266`), `mmarco-mMiniLMv2-L12-H384-v1`. `Hybrid` lo sigue trayendo apagado por omisión (`hybrid.py:329`), que es lo correcto: quien use el recuperador solo no paga el cross-encoder, y quien arma una ficha sí. El valor de la etapa no es reordenar sino **elegir k de entre muchos**: con `window=5, top=5` reordena 5 y devuelve 5, y da exactamente la precisión de no tenerlo (66%). Por eso §M11 no lo vio — medía si el objetivo entraba en la ventana, que es justo lo que el reordenador no hace. **Y el lematizado español se retiró del brazo léxico** por la misma vía: costaba un caso de 24 por dilución de IDF, y §M10 lo había dado por bueno sin separarlo del plegado.

**El corpus base pasa de cuatro documentos a cinco** (M15). El quinto es el **EPCAPP**, el estatuto del escalafón general, que estuvo en `data/raw/rrhh/` desde la cosecha de #58 mientras `sources.py` seguía diciendo que el corpus no lo tenía. Se lee por artículo —160, capítulo VI el de licencias— y es lo que le da al escalafón general provisiones recuperables y 17 de sus 24 hojas fundadas. Los tres decretos de 1958-1960 anexados a su archivo son su reglamentación y **no se leen**, declarado en cada corrida.

**HyDE queda disponible y sin adoptar todavía** (M12). Medido, cierra las 4 preguntas en registro coloquial —2/4 a 4/4— y cuesta un caso de las 24 derivadas, con el prompt corto y `gemma2:9b`. No se adopta por omisión **porque arrastra una dependencia que el proyecto hoy no tiene**: un LLM de 5,4 GB corriendo antes de cada recuperación, y la medición muestra que por debajo de 9B la etapa **daña** en vez de ayudar. La decisión se toma junto con la del redactor final (épica ④), porque si ese modelo ya va a estar cargado el costo marginal de HyDE es una llamada corta y no un modelo más.

**Los números no los calcula el LLM.** La tabla de antigüedad del `Art. 3°` y las otras 57 cantidades se computan en código; el LLM redacta alrededor del número ya calculado. Es el *deterministic numeric verifier* de Tlaxcala, al que atribuyen cero alucinaciones en montos. `[i]` **Es un supuesto, no una medición.** Que los números se computen aparte no garantiza que el redactor los transcriba sin alterarlos, y ninguna de las siete métricas de la rúbrica lo atrapa — la más cercana, *Formato/contrato*, verifica la forma y no el contenido. La **fidelidad de la redacción** mide justamente eso. La rúbrica ya la pide —*Faithfulness/Attribution* y *Hallucination rate*, lámina 43— y lo que agregamos es **calcularla contra la ficha tipada, sin modelo juez**, igual que `label_resolution` resuelve una etiqueta contra el corpus.

**Dos agentes comprometidos bajo un supervisor, y un tercero condicional.** El POC son Normativo y Verificador. El **Tramitador** queda del otro lado de la línea de alcance (§F): si entra, se abre por acción explícita del directivo sobre una respuesta ya emitida y **no por ruteo del supervisor**, así el modelo sigue eligiendo entre dos en la entrada —que es el modo de falla que importa con un modelo local chico—. Su dominio es más chico de lo que suena: medido sobre los dos tomos, la única pieza con texto redactado propio por el establecimiento es el **Acta de Denuncia de Accidente de Trabajo** (§B2); el resto de las actas son entradas, y los formularios son impresos físicos.

**El multi-hop se resuelve con grafo explícito, no con retrieval.** El join `Art. 6° inc. X → Art. 7° inc. X → reglamentación → trámite` es determinista. Construirlo como grafo convierte el caso multi-hop en un lookup.

**La abstención deriva a una persona, no corta.** Cuando el sistema se abstiene, arma el resumen del caso y lo rutea a Dirección de Personal o al supervisor. Razón: Tlaxcala reporta 53,33% de abandono durante las aclaraciones.

**Los campos del caso se extraen literales; la generalización va solo en la query.** El LLM convierte texto libre en campos una sola vez, al entrar, y **no devuelve el tipo de licencia** — eso es la respuesta y sale del corpus. El campo `hecho` se guarda tal como lo dijo el directivo ("competencia de escalada", no "evento deportivo"): generalizar es un juicio normativo encubierto, borra lo que la norma necesita —la `Res. 1405/88` pregunta por designación de autoridad competente, que depende de si la competencia es federada o privada— y rompe la correspondencia entre la auditoría y el caso real. La expansión con sinónimos se aplica a la **query de recuperación**, que es descartable, no al campo, que alimenta ficha, auditoría y derivación. Técnica con antecedente: *Terminology Enhanced RAG for Spanish Legal Corpora* (UPM, LDK 2025) reporta F1 0,19 → 0,21 con expansión de consulta sobre terminología controlada.

**Un solo rol de usuario: el equipo directivo.** No hay vista para docentes. La consigna pide *"definir políticas de control de acceso… según corresponda"* (ítem 4) pero **no pide roles de usuario**: la palabra "rol" aparece una sola vez en todo el enunciado, en el ítem 2, referida a los roles de los *agentes*. Las vistas diferenciadas eran invención nuestra y quedan en mejoras futuras.

El control de acceso se mantiene, con una justificación más fuerte que los roles: el `Art. 4°` son licencias por salud, así que hay **datos de salud de docentes identificables**. Eso exige autenticar y exige que **el retriever no devuelva contenido de casos ajenos** — vale con un solo rol. Y según T2 lámina 28, la autorización va *"también durante la recuperación RAG"*, no solo en la API; es la mitigación que la clase asigna a **OWASP LLM02 · Divulgación de información sensible**.

**No se scrapea CEDIE.** Su `robots.txt` lo prohíbe. La vía es pedir export o acceso a la API.

**Diseño de la evaluación: tres brazos sobre el mismo set de preguntas reales.**

| Brazo | Qué es | Qué representa |
|---|---|---|
| A | NotebookLM con los PDFs crudos | el sistema de Corrientes, literalmente reproducible |
| B | Pipeline híbrido de la cátedra (BM25 + denso + RRF + cross-encoder) sobre los PDFs crudos | el estado del arte "normal" |
| C | El mismo pipeline sobre los campos recuperados con visión | la contribución |

La pregunta que responde: **¿cuánto del fracaso en normativa administrativa es del retriever y cuánto de que el documento llegó roto?** Si el delta es grande, hay resultado fuerte; si es chico, hay resultado negativo publicable. La consigna pide métricas, no pide ganar.

**Ablación secundaria de selección de modelo: dos embedders.** `all-MiniLM-L6-v2` como control negativo (es el de M4, separación 0,446) contra **un** multilingüe. Rerankers: `mmarco-mMiniLMv2-L12-H384-v1` contra `bge-reranker-v2-m3`. Del barrido de cinco embedders, **§M19 ya midió tres contra el pipeline real** —`e5-base` 85%, `e5-large` 81%, `mpnet` 80% de precisión de ficha—; `bge-m3`, `jina-embeddings-v3` y `RoBERTalex` quedan como trabajo futuro. La pregunta que importa sigue siendo cuánto del fracaso es del idioma, y eso lo contesta el contraste de familias y no el ranking fino entre multilingües: los tres medidos caen dentro de 5 puntos, que es menos que lo que movió **la métrica** al cambiar de pregunta.

`[i]` Los números comparativos que circulan (jina 52,12 · bge-m3 47,75 · e5 44,55) **vienen del material de Jina, que es parte interesada**. Si se elige el multilingüe por esa tabla, hay que confirmarlo antes en el leaderboard de MTEB.

**El producto no es un bot de preguntas y respuestas: es un resolutor de casos.** La entrada no es una pregunta sino un caso ("Pérez, 12 años de antigüedad, titular, pide 5 días para un torneo provincial de hockey"). La salida no es prosa con citas sino una **ficha de trámite resuelta**, campo por campo, con cada campo trazado a su artículo.

**El esquema de salida es el esquema recuperado.** Las 12 columnas que el CPE tabuló en 1995 (§B2) son el formato de la respuesta. No es una feature agregada encima del proyecto: es la consecuencia directa de haber recuperado la estructura. Cuatro propiedades que lo distinguen de un chatbot:

1. **Puede responder que no, y fundarlo.** Un retriever semántico matchea "deportivo" → `Art. 6° inc. h)` → "sí corresponde". Con el join al `Art. 7°`, el sistema dice *no corresponde con goce de sueldo* y nombra la condición que falla (torneo provincial ≠ justas internacionales).
2. **El verificador controla completitud, no solo fundamentación.** No pregunta "¿está citado?" sino "¿están todos los artículos que condicionan esta respuesta?". Se niega a emitir veredicto si tiene el artículo del tipo pero no el de las condiciones.
3. **Responde consecuencias**, no solo requisitos: hay una columna llamada `QUE PASA SI SUPERA LOS DIAS PERMITIDOS`.
4. **Los números salen de código**, no del modelo.

Además, la salida estructurada **abarata la evaluación**: comparar fichas campo contra campo es *exact match* (¿acertó el artículo? ¿los días? ¿la documentación? ¿el veredicto?), mucho más barato y defendible que medir prosa con ROUGE o BERTScore — que es lo que hizo el paper de la UPM y por eso reporta F1 0,19.

**Ítem opcional de acción automática: el envío, colgado de la derivación.** Lo que sale del sistema es el **mail de derivación a Dirección de Personal** cuando el sistema se abstiene: caso resumido, norma aplicada y motivo de la abstención, bajo el portón HITL. Eso no depende del Tramitador y por lo tanto **no se difiere con él**. Si la épica ⑧ entra, el mismo canal lleva además el acta adjunta.

**Lo que sí depende del Tramitador: asistencia a la confección del Acta de Denuncia de accidente.** Es el único documento que el establecimiento redacta (§B2). El sistema releva los 9 rubros iterando con el usuario, advierte el plazo de **3 días** que corre para el empleador, indica la rama según jurisdicción y el ruteo de las cuatro copias. **No reemplaza el formulario oficial** —que es un impreso físico por cuadruplicado—: asiste su confección y genera el contenido. **Pero eso solo no califica como acción automática**, porque no sale del sistema: el ítem lo cubre el envío, descrito arriba, que ya existe sin esta pieza. La generación del contenido es el insumo; el envío es el ítem.

Razón para elegir este caso: Tlaxcala reporta 53,33% de abandono durante las aclaraciones, porque el usuario quería una respuesta rápida y terminó contestando preguntas. Acá el incentivo está invertido — **el usuario quiere el documento**, así que contestar "¿quiénes fueron los testigos?" no es un peaje previo a la respuesta, es llenar el acta que igual tenía que llenar. Misma mecánica de clarificación por facetas, incentivo alineado.

**Honestidad sobre la novedad**: Chaco publica "cálculo de licencias (3 minutos)" entre los flujos de NEXO IA, así que la calculadora no es nueva, y no hay forma de inspeccionar si lo suyo es determinista o un flujo de LLM. Lo sostenible con evidencia es otra cosa: cada campo trazable a un artículo, los números computados en código, el veredicto negativo fundado, y todo medido contra dos líneas de base.

**Fuera de alcance**: generación de contenido pedagógico (espacio ocupado por Docente.com.ar, EdubotAI, Apollo y el propio NEXO IA) y convivencia escolar con estudiantes (involucra menores y datos sensibles; eleva demasiado la vara de privacidad para un POC).

---

# F. Abiertos

**Riesgos**

1. **Vigencia — ya no es un riesgo, es un hecho verificado** `[v]`. El corpus base está **superado para los procedimientos**, y hay prueba documental. El instructivo *MEDICINA LABORAL* del CPE (mayo 2026, `neuquen.edu.ar/wp-content/uploads/2026/05/`) dice que las licencias médicas se rigen hoy por **Decreto 2793/04**, **Resolución 0783/21** y **Resolución 0411/26**, y que el trámite es: aviso por **SISO** (Sistema Integral de Salud Ocupacional) dentro de **72 horas hábiles** → auditoría en otras 72 → respuesta por mail vía **PORTAL ÚNICO**, con cuatro desenlaces (justificar todo · rechazar el certificado · **justificar menos días que los indicados por el médico** · citar a junta médica), más ocho requisitos formales del certificado.

   El Manual de 1995 manda, para lo mismo, llenar un formulario en papel por cuadruplicado y entregarlo a mano. **Un sistema construido solo sobre el corpus publicado le daría al directivo un procedimiento que ya no existe.**

   Hay además un **nomenclador con topes de días por patología** aprobado por resolución del CPE y resistido por ATEN (bronquitis 5 días; mastitis, mastalgia, extracciones dentales y ojo rojo 3 días; conjuntivitis e infecciones dentales 5 días; a los 90 días acumulados de salud mental, evaluación psiquiátrica obligatoria por profesional distinto del tratante; más de un año, psicodiagnóstico laboral completo). Nada de eso puede estar en un decreto de 1973.

   **Estado de la fuente de resoluciones**: medido y cosechable — 14 subpáginas, 100 PDF, `robots.txt` permisivo, `sitemap.xml` con `lastmod` por URL (§B1 y M7). Se publican como PDF sueltos bajo `/wp-content/uploads/<año>/<mes>/`, con nomenclatura `r_<nnnn>_<año>`, **sin texto consolidado y sin indicación de qué norma modifica o deroga a cuál**. El InfoLeg provincial (`infoleg.neuquen.gov.ar`) no se pudo verificar — falla la cadena de certificados TLS `[v]`.

   **Decisión de alcance:** el POC cubre la **capa norma** (qué licencia corresponde, condiciones, documentación que avala, días), que se apoya en el Decreto 1429/73 y el Estatuto, relativamente estables, **más las ~100 normas cosechadas del índice de RRHH**. **No cubre la capa procedimiento para licencias de salud**, y lo declara explícitamente: toda respuesta de esa categoría emite una advertencia nombrando SISO y la Resolución 0411/26. El **sello de vigencia** —norma aplicada, fuente, y fecha de cosecha del corpus— deja de ser un adorno y pasa a ser obligatorio.

   **Y esto refuerza la tesis en vez de debilitarla:** es la segunda demostración independiente de que el cuello de botella es el corpus y no el recuperador. La primera fue estructura destruida (OCR); ésta es contenido superado. Sobre preguntas de procedimiento de licencias médicas, **NotebookLM, el RAG híbrido y nuestro sistema fallan idénticamente**, porque los tres leen el mismo PDF obsoleto. Eso es un resultado medible y es el argumento más fuerte del informe.
2. **Datos de salud.** El `Art. 4°` son licencias por enfermedad, largo tratamiento, maternidad y atención de familiar. Loguear casos reales implica guardar datos de salud de docentes identificables. O no se persiste el contenido de los casos, o se anonimiza antes de escribir. Esto **es** el ítem de seguridad, no un detalle suyo.

   `[v]` **Y pasó exactamente eso.** §M36 lo verificó corriendo el sistema: el registro de derivaciones escribe la consulta **tal como el directivo la tipeó**, con el diagnóstico y el documento adentro. Que el archivo esté gitignoreado no es protección. Esta nota es de antes de que existiera el registro, así que el riesgo estaba escrito y se construyó igual. `[v]` **Arreglado**: el aviso nombra la consulta con una referencia y no la escribe, y la caché de reescrituras —que la guardaba como clave de un JSON versionado, un sumidero que esta nota no listaba— ahora guarda el digest (§M67). De los tres refuerzos que §M36 deja diseñados queda el de la lista blanca de esquema en el webhook.
3. **Abandono en las aclaraciones.** 53,33% en Tlaxcala. Para directivos apurados, el sistema epistémicamente correcto que pregunta antes de responder pierde la mitad de los usuarios.
4. **La recuperación geométrica puede no alcanzar en los diagramas de carriles.** `[m]` Sobre tablas está medido y funciona (7 columnas con clustering ingenuo). `[i]` Sobre los carriles —donde la estructura son flechas entre cajas, no una grilla— **no está medido**, y al soltar el VLM **no queda fallback generativo**. Mitigación si falla: transcribir a mano los circuitos de las licencias del POC, que son acotados, y declararlo en el informe.

**Mediciones pendientes, con lo que ya se sabe de cada una**

1. ~~**HyDE y las estrategias de consulta de la lámina 28**~~ — **medido en §M12, y funciona.** `[m]` Cierra el agujero de las preguntas en registro coloquial: 1/4 a **4/4** en el top-10 con el brazo denso solo, 3/4 con el pipeline completo. Pero con tres condiciones duras: **solo con el prompt corto** (el párrafo diluye, 48 tokens al 23% de precisión léxica), **solo con un generador que sepa el término formal** —la capacidad aparece entre 4B y 9B, y por debajo es activamente dañina porque inyecta un término adyacente equivocado (`maternidad` por `matrimonio`)—, y **cuesta un caso** donde la pregunta ya trae el vocabulario. **Queda pendiente** query rewriting y query decomposition, las otras dos de la lámina 28.

   **Y queda una hipótesis con hueco medido**: el desacuerdo entre los dos brazos separaba las 28 preguntas sin un error (0-2 contra 8-28), es gratis porque `search()` ya lo calcula, y daría lo mejor de las dos muestras usando HyDE en 1 de cada 7 consultas. No se puede validar con estas muestras porque **difieren por construcción**, y el hueco no se volvió a medir con el corpus de 1.667 — va contra las 70-80 de #36.

2. ~~**La expansión por grafo**~~ — **medida en §M14.** `[m]` Compone el índice con el grafo y rinde **1/4 y 33/38**: una ganancia de **un caso** sobre el índice solo. La propiedad que la arquitectura vendía —«el índice solo tiene que caer cerca»— **no está**; lo que el grafo compra es **completitud y no tolerancia al error**. Queda por medir cuánto de la ficha se llena bien, que es `fill()` corrido sobre estas clausuras contra una ficha de referencia: eso sí es #27 más #36.

3. **Darle nodos al Estatuto del Docente** `[m]` — la obra que §M14 cuantificó y §M15 ya hizo para el otro estatuto. De los 10 pasajes que el recuperador devuelve, **2 tienen nombre de nodo y no nodo**, y los 639 son todos del Estatuto. Pero §M15 enseña a esperar poco: sus 160 provisiones nuevas rindieron 17 aristas sobre 8 artículos distintos, así que **152 quedaron sin arista**. Lo que ampliar el grafo compra es recuperación, no clausura — y el Estatuto **ya es recuperable**, así que la ganancia sería menor que la del EPCAPP.

4. ~~**Métricas de agentes** — no existen porque los agentes no existen~~ `[!]` **Desactualizado: la épica ④ está cerrada y las cuatro de la lámina 44 están nombradas y corriendo (§M31).** Lo que sigue faltando es lo de la lámina 5 —«coherencia de decisiones, calidad del diálogo entre agentes, redundancia evitada, latencia»—, que mide el diálogo entre agentes y no la respuesta: con un solo Verificador y una política determinista, tres de esas cuatro no tienen sobre qué medirse. **Freshness** sigue sin medir y es la métrica del problema de vigencia.

**Preguntas sin responder**

- ¿El acceso a los directivos es directo o a través del equipo de capacitación? Condiciona qué se promete sobre el set de evaluación.
- ¿Corrientes o Chaco publicaron alguna evaluación? No se encontró, pero no se agotó la búsqueda — faltan actas de congresos argentinos de informática educativa y repositorios institucionales.
- ~~¿El modo de falla *grounded but incomplete* está sin nombrar?~~ **Resuelto: sí está nombrado, y en la propia materia.** `Clase1_PLN3.pdf`, láminas 43-44, lo llama **Context Recall (Coverage)** — *"si el soporte necesario está completo en el contexto final"*. No es un aporte conceptual nuestro. La misma rúbrica nombra **Abstención correcta**, **Citación correcta** (el *misgrounded* de Stanford) y **Freshness** — *"lag medio entre cambio en fuente e índice actualizado"*—, que es la métrica del problema de vigencia. El plan de evaluación debe anclarse en esa rúbrica.

**Recorte de alcance**

Las siete **están decididas** y son las que rigen; donde §E describa algo más amplio, manda esta tabla.

| | |
|---|---|
| Ablación de embedders | **DECIDIDO: dos modelos.** `all-MiniLM-L6-v2` como control negativo —es el que mide 0,446 de separación en M4— y **un** multilingüe. El barrido de cinco pasa a trabajo futuro. Razón: con dos ya se contesta la pregunta que importa (¿cuánto del fracaso es del idioma?), y M5 muestra que el salto grande está en el cambio de familia, no entre multilingües |
| Cantidad de agentes | **DECIDIDO: dos comprometidos y un tercero condicional.** Normativo (resuelve el caso) y Verificador (abstención y completitud) son el POC. El **Tramitador** —entrevista los campos faltantes y redacta— es **épica ⑧, se construye solo si sobra tiempo** y si no se declara como mejora futura. Es separable porque el ítem 2 pide «≥ 2 agentes» (§A1) y porque el opcional de acción automática cuelga de la derivación por abstención, no del acta. Cuando se construya va como agente aparte y no como rama del Normativo: es otro flujo de control —el Normativo responde una vez, el Tramitador itera hasta que el esquema valida— con estado propio, mecanizable con `state_schema` de `create_react_agent` (`Teoria3/Codigo/src/agent/agent.py:105`), y los prompts se pelean si se fusionan («respondé y terminá» contra «no respondas, seguí preguntando»). **No decide nada**: formulario, días, circuito y artículo salen del grafo y de las tools. **No se justifica por HITL** — en `Teoria2/.../hitl.py:18-24` el `interrupt_on` se declara por herramienta, no por agente |
| Manual de Procedimientos | **DECIDIDO: los dos tomos** — ver abajo: no son duplicados, las licencias están repartidas. `[m]` Y el alcance de **dos escalafones** quedó con evidencia en §M15: el general no tenía norma —0 de 24 hojas fundadas, 0 pasajes recuperables— hasta que se leyó el EPCAPP, que estaba cosechado y sin parsear. Ahora 17 de 24 y 160 pasajes. Un equipo directivo gestiona licencias de porteros y administrativos igual que de docentes |
| Vigencia | **DECIDIDO: se cosecha y se declara.** El índice de Normativa RRHH del CPE tiene **100 PDF** y su `robots.txt` permite la cosecha `[m]`, así que el corpus pasa de 4 a ~100 documentos e incorpora modificatorias que no teníamos (Decreto 4477/90, Res. Ministerial 100/07, Res. 2101/07). La detección de novedades va por `sitemap.xml`, que trae fecha de modificación por URL — el índice temático está congelado desde octubre de 2022. **Igual se mantiene la limitación declarada**: tener 100 documentos no prueba tenerlos todos. El sello pasa a decir *"corpus cosechado de neuquen.edu.ar al \<fecha\>, N normas"*, y la continuidad del trabajo es el chequeo mensual por `sitemap.xml` |
| CEDIE | **DECIDIDO:** se pide, no se depende |
| Grafo normativo | **DECIDIDO:** poblado parseando el índice temático (tomo II, p.78-82), no a mano ni con extractor general sobre todo el corpus |
| Acción automática | **DECIDIDO:** una sola, pero **tiene que salir del sistema**: mail (Gmail API/SMTP), webhook o log externo. Un formulario precargado no califica — la consigna enumera *"enviar un email… registrar eventos en un log externo, o integrar con servicios de terceros (Webhook, Slack, Notion)"* |

Se mantiene sin recorte: recuperación **determinista** de estructura en las páginas degradadas, los brazos de evaluación, la abstención con derivación, FastAPI, las tres familias de métricas.

**Set de evaluación: construcción independiente de terceros**

Para no quedar bloqueados esperando a los directivos, el set base se deriva de la estructura del corpus. El universo real son las **86 entradas del índice temático** (§B2 — algo menos de licencias distintas, falta depurar las líneas de continuación del OCR) sobre dos escalafones, lo que a 3 formas de pregunta daría ~240 ítems: más de lo que entra en el calendario.

Muestreo propuesto: **una entrada por grupo temático y por escalafón** (8 grupos × 2 escalafones ≈ 16 casos núcleo), más las de mayor frecuencia de uso en escuela (ordinaria, corto tratamiento, maternidad, matrimonio, nacimiento, fallecimiento, enfermedad de familiar), por 3 formas de pregunta —qué licencia corresponde · con o sin goce de haberes · qué documentación la avala· cuántos días— ≈ **70-80 preguntas con etiqueta derivable mecánicamente**, con cobertura de los ocho grupos y de los dos estatutos. Las preguntas reales de directivos pasan a ser chequeo de validez externa sobre un subconjunto, no dependencia crítica.

`[i]` El `Art. 3°` del Régimen (14 incisos), el `Art. 5°` (13) y el `Art. 7°` (11) **no son tipos de licencia**: son condiciones y reglamentación de los tipos definidos en los artículos 3°, 4° y 6°. Confundirlos infla el conteo. Los tipos propiamente dichos en el Decreto 1429/73 son: anual ordinaria (1) + `Art. 4°` salud (5) + `Art. 6°` especiales (11) + `Art. 8°` justificaciones (7) + `Art. 9°` franquicias (3) = **27**. El Manual cataloga más porque suma las del Estatuto del Docente, que el Decreto no contempla.

**Próximos pasos**

1. **Mail a los docentes** con la propuesta y la lista de ítems de implementación. Es lo único urgente: cada día sin enviarlo reduce el margen de respuesta.
2. Pedir a CEDIE export o acceso a la API; preguntar por edición posterior del Manual y por el texto completo del sector Legislación.
3. Relevar preguntas reales con el equipo de capacitación y construir el set etiquetado (meta: **70–80 preguntas** con artículo e inciso de soporte, por el muestreo de arriba).
4. **Cosechar las 100 normas del índice de RRHH y montar el chequeo mensual por `sitemap.xml`** (issues #58 y #59). Lo que quede sin resolver de la cadena de vigencia del Decreto 1.429/73 va por InfoLeg provincial.
5. Implementar y medir la recuperación determinista de estructura (tesseract TSV + agrupación por coordenada, y detección de líneas si hace falta) sobre las páginas degradadas de ambos tomos.
