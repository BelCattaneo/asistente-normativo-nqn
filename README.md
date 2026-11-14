# Asistente normativo para equipos directivos — Neuquén

Trabajo final de Procesamiento de Lenguaje Natural III, FIUBA.

Sistema de consulta sobre normativa del Consejo Provincial de Educación del Neuquén.
Dada una situación administrativa concreta, responde qué licencia corresponde, bajo qué
condiciones y con qué fundamento normativo, citando artículo e inciso.

## Documentación

- `docs/ESTADO.md` — estado del proyecto: corpus, mediciones, decisiones vigentes y riesgos abiertos.
- `docs/architecture/arquitectura.html` — arquitectura: diagrama, recorrido de un caso real, plan de épicas.

## Puesta en marcha

    uv sync
    ./scripts/fetch_corpus.sh data/raw

## Convenciones

Código íntegramente en inglés —identificadores, docstrings y comentarios—. La interfaz de
usuario y la documentación del proyecto, en español.

## Mediciones

`scripts/measurements/` contiene los scripts que sustentan los números del documento de estado:
degradación OCR por documento y por página, y comportamiento del cross-encoder en español.
