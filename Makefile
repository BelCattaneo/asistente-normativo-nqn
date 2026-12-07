# Atajos para lo que se corre seguido. `make` solo lista lo que hay.
#
# No esconde nada: cada receta es la línea que habría que escribir a mano,
# y está en el README igual. Existe porque `PYTHONPATH=src uv run python -m
# rag.ingestion.cli` tipeado veinte veces por día se escribe mal una de
# cada veinte, y porque el orden importa — el grafo se arma del corpus, y
# el corpus de los PDF re-OCRizados.
#
# Los nombres son **verbo y después objeto**: `parse-corpus`, `build-graph`,
# `fetch-corpus`. Un verbo suelto no alcanza —`build` a secas parece claro
# hasta que entra Docker y hay dos cosas que construir—, y nombrar el
# objeto despeja eso sin tener que adivinar: `build-graph` y `build-image`
# conviven y se leen como se dicen.

PY := PYTHONPATH=src uv run python -m rag.ingestion.cli

.DEFAULT_GOAL := help
.PHONY: help install-deps fetch-corpus harvest-corpus ocr-corpus parse-corpus build-graph build-eval-set verify-corpus \
        run-pipeline measure-retrieval measure-hyde measure-both measure-escalafon measure-answer sweep verify-determinism check-handwritten check-holdout run-api run-tests run-unit-tests lint-code check-all

help:  ## Lista estos atajos
	@grep -hE '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# --- puesta en marcha ---------------------------------------------------

install-deps:  ## Instala dependencias de Python (tesseract-lang se instala aparte, con brew)
	uv sync

fetch-corpus:  ## Baja los cuatro PDF de la base a data/raw/
	./scripts/fetch_corpus.sh data/raw

# Separado de `fetch-corpus` porque son dos fuentes distintas: cuatro URL
# fijas contra un índice de 14 subpáginas que se recorre. Pero **no es
# opcional**: el EPCAPP, que es el estatuto del escalafón General, llega
# acá y no en los cuatro de la base (`sources.py:36`). Saltearlo deja un
# corpus que contesta con el escalafón General vacío.
harvest-corpus:  ## ~100 normas del índice de RRHH -> data/raw/rrhh/
	$(PY) harvest

ocr-corpus:  ## Rehace la capa de texto del Manual y de lo cosechado que viene escaneado
	./scripts/reocr_manual.sh
	./scripts/reocr_harvested.sh

# --- la cadena, en orden ------------------------------------------------

parse-corpus:  ## PDF -> registros citables en data/processed/
	$(PY) build

build-graph:  ## registros -> data/graph/normativa.json, y dice qué no pudo unir
	$(PY) graph

# Después del grafo y no antes: las etiquetas del set salen de las aristas
# `grounded_in`, así que un grafo viejo da un set viejo sin avisar.
build-eval-set: build-graph  ## grafo -> data/evaluation/cases_derived.jsonl, el set de la épica 5
	$(PY) eval-set

# Informa y no corta. `cli verify` sale distinto de cero ante cualquier
# hallazgo, y el Régimen tiene uno permanente: la reglamentación mal
# rotulada en el impreso de 1973. Un objetivo que nunca puede pasar
# enseña a ignorarlo. La regresión la agarra el test de integración, que
# fija el número esperado de hallazgos.
verify-corpus:  ## Muestra los invariantes de cada documento (informa, no corta)
	@for pdf in data/raw/*.pdf; do \
		echo "=== $$(basename $$pdf)"; $(PY) verify "$$pdf" || true; \
	done

run-pipeline: parse-corpus build-graph build-eval-set verify-corpus  ## La cadena entera, de los PDF a los invariantes

# --- medir --------------------------------------------------------------

# Las dos muestras de §M10 y §M11. Va después de la cadena y no antes: las
# 24 preguntas derivadas salen de las aristas `grounded_in` del grafo, así
# que sin grafo la medición corre sobre 4 casos y no lo dice.
measure-retrieval: build-graph  ## Mide qué aporta cada etapa del recuperador (§M11)
	PYTHONPATH=src uv run python scripts/measurements/M11_hybrid_pipeline.py

# Los 28 pasajes hipotéticos están versionados en data/interim/hyde/, así que
# esto corre sin ollama. Solo hace falta el generador si se cambia el prompt:
# la clave del caché lo incluye, y un prompt nuevo no reusa generaciones viejas.
measure-hyde: build-graph  ## Mide HyDE y las consultas hipotéticas (§M12)
	PYTHONPATH=src uv run python scripts/measurements/M12_hyde.py

# La única que ejercita las DOS mitades. Las demás miden el índice o el grafo
# por separado, y ésta los compone — que es lo que la arquitectura promete.
measure-both: build-graph  ## Mide el índice compuesto con el grafo (§M14)
	PYTHONPATH=src uv run python scripts/measurements/M14_index_and_graph.py

measure-escalafon: build-graph  ## Mide el filtro por escalafón de #26 (§M16)
	PYTHONPATH=src uv run python scripts/measurements/M16_escalafon_filter.py

measure-answer: build-graph  ## Mide el pipeline entero, de la pregunta a la ficha (§M17)
	PYTHONPATH=src uv run python scripts/measurements/M17_end_to_end.py

# Corre el set entero por los brazos que existen. Es el arnés de la épica ⑤:
# los números del informe salen de acá y no de los andamios de §M11 a §M17.
#
# **El brazo D pide ollama**, porque desde `#125` corre el camino del
# producto —normativo, desambiguación, Verificador y política— y no
# `resolve()` solo: un barrido sin el juez informaba un piso llamándolo
# precisión (§M47, §M48). Son ~115 llamadas a `gemma2:9b` a 1,2 s, así que
# el brazo pasa de 51 s a **3:50** y los cinco de 2:39 a ~6 min. Sin
# ollama, `VERIFIER=0 make sweep` mide el Normativo solo **y lo declara en
# el encabezado**, que es la diferencia entre medir otra cosa y medir otra
# cosa sin saberlo.
sweep: build-eval-set  ## Los 100 casos y las métricas (§M18, §M31, §M48) · el brazo D pide ollama
	PYTHONPATH=src PYTHONHASHSEED=0 uv run python scripts/sweep.py

verify-determinism: build-eval-set  ## Corre un brazo dos veces y exige que salga igual (#44)
	@# La semilla de hash fija cierra el único no-determinismo que Python
	@# mete por su cuenta: el orden de un conjunto de strings entre
	@# procesos. Los tests de `test_determinism.py` verifican que la ruta
	@# de ranking no dependa de eso; esto lo verifica de punta a punta.
	@#
	@# Sobre `C3` y no sobre `D` **a propósito**: desde `#125` el brazo D
	@# tiene el modelo en el recorrido, así que su determinismo ya no es
	@# una propiedad de este código. `TEMPERATURE = 0.0`
	@# (`agents/verifier.py:47`) lo vuelve estable en la práctica —dos
	@# corridas seguidas dieron los mismos 86%, 12/2/7 y 8 de 11— pero eso
	@# es una propiedad del modelo y no algo que este target pueda exigir.
	@# `C3` no llama al juez, así que acá se sigue verificando lo que este
	@# repo controla.
	@PYTHONPATH=src PYTHONHASHSEED=0 uv run python scripts/sweep.py C3-parseadas >/dev/null
	@cp data/evaluation/runs/C3-parseadas.jsonl /tmp/determinismo-1.jsonl
	@PYTHONPATH=src PYTHONHASHSEED=0 uv run python scripts/sweep.py C3-parseadas >/dev/null
	@diff -q /tmp/determinismo-1.jsonl data/evaluation/runs/C3-parseadas.jsonl \
		&& echo "determinista: dos corridas, el mismo byte" \
		|| (echo "NO DETERMINISTA: las dos corridas difieren"; exit 1)
	@rm -f /tmp/determinismo-1.jsonl

# Los casos escritos a mano, en el registro en que pregunta una persona.
# No es una métrica: es la red de regresión. Informa y no corta, como
# `verify-corpus`, porque hoy casi todos fallan y un objetivo que nunca
# puede pasar enseña a ignorarlo.
# Las 20 apartadas. **Se corren una vez y no deciden nada**: existen para
# ponerle número al sesgo de haber tomado las tres decisiones de esta
# semana sobre el mismo set de 60. Si alguien usa este resultado para
# elegir un cambio, dejan de valer y hay que escribir otras.
check-holdout: build-graph  ## Las 20 preguntas apartadas — una sola medición, al cierre
	PYTHONPATH=src uv run python scripts/handwritten.py data/evaluation/cases_holdout.jsonl

check-handwritten: build-graph  ## Corre los casos a mano contra el recorrido entero
	PYTHONPATH=src uv run python scripts/handwritten.py

# --- entregables --------------------------------------------------------

# El informe y el mazo se entregan en PDF y se escriben en HTML, así que
# imprimirlos es un paso y los pasos a mano se saltean. Chrome y no otro:
# las dos páginas declaran `@page` y `print-color-adjust`, que es lo que
# hace que los fondos de las figuras salgan impresos en vez de en blanco.
#
# Reproduce el contenido y no los bytes: Chrome randomiza el ID del
# documento, así que reimprimir sin haber tocado el HTML igual deja el PDF
# como modificado. Antes de commitear uno, comprobar que el texto cambió
# —`pdftotext` sobre las dos versiones— y si no, descartarlo.
CHROME ?= /Applications/Google Chrome.app/Contents/MacOS/Google Chrome

build-pdf:  ## Imprime el informe, el mazo y las notas a PDF (CHROME=<ruta> si no esta donde se espera)
	@test -x "$(CHROME)" || { echo "no hay Chrome en $(CHROME) — pasar CHROME=<ruta>"; exit 1; }
	@for doc in informe presentacion presentacion-notas; do \
		"$(CHROME)" --headless --disable-gpu --no-pdf-header-footer \
			--print-to-pdf=docs/$$doc.pdf "file://$(CURDIR)/docs/$$doc.html" 2>/dev/null; \
		echo "docs/$$doc.pdf"; \
	done

# --- comprobar ----------------------------------------------------------

run-api:  ## Levanta la API (VERIFIER=0 apaga el modelo · DERIVE_TO=<url> cruza el borde)
	PYTHONPATH=src uv run uvicorn interfaces.api:serve --factory --host 127.0.0.1 --port 8000

run-tests:  ## Todos los tests (los de corpus se saltean solos si faltan los PDF)
	uv run pytest -q

run-unit-tests:  ## Solo los que no necesitan el corpus bajado
	uv run pytest tests/unit -q

lint-code:  ## ruff sobre código y tests
	uv run ruff check src tests scripts

check-all: lint-code run-tests  ## Lo que tiene que pasar antes de un commit
