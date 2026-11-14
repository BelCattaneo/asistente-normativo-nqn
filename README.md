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
    brew install tesseract-lang        # el paquete `spa`, necesario para re-OCRizar el Manual
    ./scripts/fetch_corpus.sh data/raw

## Cómo está armado el código

La ingesta es una cadena: **PDF → columnas → registros por artículo → validación**. Cada
eslabón es un módulo con su test, y se componen desde una CLI; no hay un script monolítico.

    src/rag/ingestion/columns.py   detecta el canal entre columnas y asigna texto a cada lado
    src/rag/ingestion/cli.py       inspección: cómo quedó el corte en un documento o una página

`columns.py` es compartido porque los dos documentos están maquetados a dos columnas, pero
significan cosas opuestas: en el Régimen hay que **parear** las columnas (norma a la izquierda,
su reglamentación a la derecha) y en el Estatuto hay que **concatenarlas** (es un flujo, la
izquierda sigue en la derecha a mitad de oración). El módulo solo encuentra el canal; qué
significan los dos lados lo decide cada parser.

### Inspeccionar el corte

    PYTHONPATH=src python -m rag.ingestion.cli data/raw/<archivo>.pdf
    PYTHONPATH=src python -m rag.ingestion.cli data/raw/<archivo>.pdf --page 9

La primera forma resume el documento entero —cuántas páginas son de dos columnas, dónde cae el
canal, qué páginas quedaron como columna única—. La segunda muestra las dos columnas de una
página enfrentadas, que es la manera de ver de un vistazo si el corte quedó bien.

## Tests

    uv run pytest                    # todo
    uv run pytest tests/unit         # sin necesidad del corpus
    uv run pytest -m corpus          # solo los que leen los PDF de data/raw
    uv run ruff check src tests

Los de `tests/integration/` necesitan el corpus bajado y se saltean solos si falta.

## Convenciones

Código íntegramente en inglés —identificadores, docstrings y comentarios—. La interfaz de
usuario y la documentación del proyecto, en español.

## Mediciones

`scripts/measurements/` contiene los scripts que sustentan los números del documento de estado:
degradación OCR por documento y por página, y comportamiento del cross-encoder en español.
