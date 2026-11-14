# Asistente normativo para equipos directivos — Neuquén

Trabajo final de Procesamiento de Lenguaje Natural III, FIUBA.

Sistema de consulta sobre normativa del Consejo Provincial de Educación del Neuquén.
Dada una situación administrativa concreta, responde qué licencia corresponde, bajo qué
condiciones y con qué fundamento normativo, citando artículo e inciso.

## Documentación

- `docs/ESTADO.md` — estado del proyecto: corpus, mediciones, decisiones vigentes y riesgos abiertos.
- `docs/architecture/arquitectura.html` — arquitectura: diagrama, recorrido de un caso real, plan de épicas.

## Puesta en marcha

    uv venv && source .venv/bin/activate
    uv pip install -r requirements.txt
    ./scripts/fuentes.sh data/raw

## Mediciones

`scripts/mediciones/` contiene los scripts que sustentan los números del documento de estado:
degradación OCR por documento y por página, y comportamiento del cross-encoder en español.
