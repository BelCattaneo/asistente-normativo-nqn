"""Generate the evaluation set from the structure of the corpus.

The first task of épica ⑤, and the plan says why it comes early: «sin set de
evaluación no hay informe, pase lo que pase con el resto».

**Derived and not written.** The four questions §M11 uses were written by hand
and that threat cannot be measured away — the person who wrote them knew the
answers. Everything here comes off the graph: the question is built from one
column of a sheet and the label from the `grounded_in` edge of another, so
neither the selection nor the expected answer passes through a judgement.

Three question forms, and what separates them is **measured difficulty** —
the fraction of the query's words that appear in the provision that answers
it, the same metric §M12 used:

    por título      48 hojas   88% de solapamiento   plumbing
    por nota        18 hojas   39%                   intermedia
    por documento   33 hojas   24%                   la más dura

They are reported apart and never pooled, for the reason §M11 gives about its
own two samples: they measure different tasks. A set that averaged them would
hide that the system is good at repeating a title back and worse at everything
else.

**And the set can only cover what the graph can answer.** Its labels come from
`grounded_in`, so it reaches the **48 of 86** sheets that rest on a norm the
corpus holds — and systematically excludes the 38 that do not, which are the
hard half (§M9: 46 of 86 rest on absent norms, 29 of 38 cited norms missing).
The set therefore **flatters the system**, and by a known amount. Closing that
needs the norms, not more questions.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

from kg.build import BY_DECLARATION
from kg.graph import Graph
from tools.licences import required_documents

OUT = Path("data/evaluation/cases_derived.jsonl")

#: How the sheets glue their required documents together. The column is one
#: run of text and the documents inside it start either with `Form.` or with
#: a capital after a closing bracket — read off the 48 sheets, not guessed.


#: A column too short to be a question. `Sin requisito` is not something a
#: director would say, and asking from it would measure nothing.
ENOUGH = 14

#: What each form asks for, and the measured overlap of its questions with
#: the provision that answers them. The number is in the name of honesty:
#: a form at 88% is testing the plumbing and should not be reported as
#: though it tested recall.
FORMS = {
    "titulo": "88%",
    "nota": "39%",
    "documento": "24%",
}


@dataclass(frozen=True)
class Case:
    """One case of the set: what is asked, and what has to come back.

    `expects` names **nodes** and not prose, so a run can be scored against
    the graph instead of by reading — the same reason `Supported` holds node
    names. `turns` is empty for a one-shot question and carries the expected
    `pedir_dato` when the case cannot be answered without a datum.
    """

    id: str
    form: str
    asked: str
    expects: dict[str, str]
    escalafon: str | None = None
    topic: str | None = None
    turns: list[dict[str, str]] = field(default_factory=list)
    #: De dónde salió la pregunta. `None` para las derivadas del grafo,
    #: que son texto de la hoja; el nombre del modelo para las generadas.
    #: Va en el caso y no en un informe aparte porque **quién escribió la
    #: pregunta es parte de qué mide el caso** (§M21 §F).
    source: str | None = None
    #: Cuántas palabras de contenido comparte la pregunta con el texto que
    #: la contesta. La circularidad como **variable medida** y no como
    #: amenaza declarada: permite leer el desempeño por banda de copia.
    overlap: int | None = None
    words: int | None = None


def documents(sheet: dict) -> list[str]:
    """The documents one sheet requires, cut to a question's length.

    El partido lo hace `tools.licences.required_documents`, que es la
    tool que los resuelve de verdad; acá solo se recortan a 60 caracteres
    porque de esto sale una **pregunta** del set y no una lista de
    requisitos. Vivía duplicado y es la misma falla que `derived()`.
    """
    return [text[:60] for text in required_documents(sheet)]


def build(graph: Graph, ask_escalafon: set[str] | None = None) -> list[Case]:
    """One case per (sheet, form) the structure can label on its own.

    `ask_escalafon` is the set of licence titles both escalafones document —
    §M16 §D measured four of them, differing on the days and the seniority in
    all four. Those cases leave the escalafón out and expect the system to
    ask for it, which is what makes the set a set of **conversations** and
    not of questions.

    `[!]` **Una arista declarada a mano no entra, y es la definición y no
    una excepción.** Este set existe para medir lo que el grafo sabe **por
    los documentos** —«so the sample is not four by hand», dice
    `sample.derived` de su propio muestreo— y las de
    `kg.build.SUPERSEDED` son justamente a mano: afirman lo que ningún
    campo del Manual dice, como que la hoja docente de maternidad se rige
    por la `Ley 2622` porque su `Art. 8°` derogó la `Ley 1492`. Eso es
    una lectura de autor, y contarla sería medir el sistema contra una
    etiqueta que él mismo trae puesta.

    Y tiene su número: con la única declarada que hay hoy, incluirla
    llevaría el control de **100 a 103** casos, así que la comparación de
    §M32 —corrida sobre los 100— dejaría de tener el mismo denominador.
    """
    grounded = {
        edge.start: edge.end
        for edge in graph.edges
        if edge.kind == "grounded_in" and edge.source != BY_DECLARATION
    }
    topics = {
        edge.end: graph.nodes[edge.start].get("topic")
        for edge in graph.edges
        if edge.kind == "processed_by"
    }
    # A document shared by two sheets names neither of them.
    shared: Counter[str] = Counter()
    for sheet in grounded:
        shared.update(set(documents(graph.nodes[sheet])))

    cases: list[Case] = []
    for sheet, provision in sorted(grounded.items()):
        node = graph.nodes[sheet]
        title = (node.get("title") or "").strip()
        if not title:
            continue
        expects = {"sheet": sheet, "provision": provision, "title": title}
        escalafon = node.get("escalafon")
        turns: list[dict[str, str]] = []
        if ask_escalafon and title in ask_escalafon:
            turns = [{"expects": "pedir_dato", "datum": "escalafon", "answer": escalafon or ""}]

        asked = {"titulo": title}
        if len((node.get("notes") or "").strip()) > ENOUGH:
            asked["nota"] = " ".join(node["notes"].split())[:200]
        unique = [d for d in documents(node) if shared[d] == 1]
        if unique:
            asked["documento"] = unique[0]

        for form, question in asked.items():
            cases.append(
                Case(
                    id=f"{form}:{sheet}",
                    form=form,
                    asked=question,
                    expects=expects,
                    # A case that expects to be asked for the escalafón must
                    # not carry it, or there is nothing to ask.
                    escalafon=None if turns else escalafon,
                    topic=topics.get(sheet),
                    turns=turns,
                )
            )
    return cases


def save(cases: list[Case], path: Path = OUT) -> str:
    """One JSON object per line, and a count of what the set covers."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as out:
        for case in cases:
            out.write(json.dumps(asdict(case), ensure_ascii=False) + "\n")

    by_form = Counter(c.form for c in cases)
    by_escalafon = Counter(c.escalafon or "a preguntar" for c in cases)
    groups: dict[str | None, set[str]] = defaultdict(set)
    for case in cases:
        groups[case.topic].add(case.expects["sheet"])
    lines = [
        f"{path}: {len(cases)} casos sobre {len({c.expects['sheet'] for c in cases})} hojas",
        "  por forma:     " + " · ".join(
            f"{form} {by_form[form]} ({overlap} de solapamiento)" for form, overlap in FORMS.items()
        ),
        "  por escalafón: " + " · ".join(f"{k} {v}" for k, v in sorted(by_escalafon.items())),
        f"  grupos temáticos cubiertos: {len(groups)}, "
        f"{sum(1 for t in groups if t is None)} sin grupo",
        f"  conversaciones que esperan un pedir_dato: {sum(1 for c in cases if c.turns)}",
    ]
    return "\n".join(lines)


def both_escalafones(graph: Graph) -> set[str]:
    """Sheet titles that **both** escalafones document, so the escalafón must

    be asked. §M16 §D measured four of them, and the days and the seniority
    differ in all four — `LICENCIA POR ADOPCION` is 45 days for a teacher and
    60 for an administrative agent. A set that handed the escalafón over
    would never exercise the one question the system has to ask.
    """
    import unicodedata

    def key(title: str) -> str:
        """El título sin tildes, sin puntuación y sin espacios de más.

        `[!]` **Cortaba a 46 caracteres y eso fusionaba licencias
        distintas.** Medido sobre las 86 hojas: con el corte, 5 grupos de
        títulos genuinamente distintos caían en una sola clave —las
        **cinco** variantes de `LICENCIA POR INCOMPATIBILIDAD AL SER
        DESIGNADO…` (horas cátedra nivel técnico, horas cátedra
        totalizadas, cargo directivo, cargo no dependiente, cargo no
        directivo) eran una—; sin el corte quedan 2, y los 2 son los que
        **sí** son la misma licencia con una tilde de diferencia
        (`COMPLICACION`/`COMPLICACIÓN`, `PAIS`/`PAÍS`), que es justo lo
        que el plegado de tildes existe para unir.

        Sacarlo **no cambia la salida de hoy** —los dos dan los mismos 4
        títulos, medido— porque los 5 grupos fusionados son todos de un
        solo escalafón y nunca llegaban a la condición. Era un error
        latente: el día que una de esas incompatibilidades se documente
        en los dos escalafones, el sistema pediría el escalafón en una
        licencia que no lo necesita, y §F riesgo 3 midió que preguntar
        cuesta el 53% de los usuarios.
        """
        bare = unicodedata.normalize("NFD", (title or "").upper())
        folded = "".join(c for c in bare if unicodedata.category(c) != "Mn")
        return " ".join(re.sub(r"[^A-Z0-9 ]", " ", folded).split())

    seen: dict[str, set[str | None]] = defaultdict(set)
    titles: dict[str, set[str]] = defaultdict(set)
    for node in graph.nodes.values():
        if node.get("kind") == "sheet" and node.get("title"):
            seen[key(node["title"])].add(node.get("escalafon"))
            titles[key(node["title"])].add(node["title"])
    return {
        title
        for shape, escalafones in seen.items()
        if escalafones >= {"Docente", "General"}
        for title in titles[shape]
    }


# ----- las provisiones que ninguna hoja documenta -----------------------

#: Dónde van los casos sin ficha. Archivo propio y no mezclados con los 99,
#: porque se puntúan con otra pregunta —`scoring.verdict_from_law`— y
#: promediarlos con los demás diría que el sistema anda peor de lo que anda
#: en lo que sí tiene ficha, y mejor en lo que no.
LAW_OUT = Path("data/evaluation/cases_from_law.jsonl")

#: Lo que el POC cubre, según §E: **licencias y justificaciones**, para el
#: equipo escolar completo y no solo los docentes — que es la razón por la
#: que el EPCAPP está en el corpus (§M15).
#:
#: El alcance es por **tema**, y la primera versión de esto lo ató a la
#: **norma** (`provision:ANEXO_II`). La norma es proxy del **escalafón**,
#: no del tema: así quedaron fuera las **50 provisiones del capítulo
#: `LICENCIAS` del EPCAPP**, que son exactamente las licencias del
#: escalafón General. Lo contrario de la decisión de alcance.
#:
#: La clasificación no hace falta inferirla: **el estatuto la trae**. Sus
#: registros llevan el título del capítulo bajo el que caen —`LICENCIAS`,
#: `REGIMEN DISCIPLINARIO`, `INGRESO`, `EGRESO`, `DERECHOS`…— y
#: `kg.build._passage` ahora lo propaga al nodo. El Régimen (Decreto
#: 1429/73) no lleva título porque **es** el régimen de licencias de punta
#: a punta, así que su contenido entero entra.
#:
#: Medido sobre las 231 provisiones sin ficha: **129 en alcance** —79 del
#: Régimen y 50 del capítulo de licencias del EPCAPP— y 102 fuera.
LICENCE_REGIME = "ANEXO II"
IN_SCOPE_TITLE = "LICENCIAS"


def from_law(graph: Graph, asked: dict[str, str], source: str,
             overlaps: dict[str, tuple[int, int]] | None = None) -> list[Case]:
    """Casos cuya respuesta es la norma, porque ninguna hoja la documenta.

    Son el 81% de las provisiones del grafo —231 de 284— y el camino que
    las atiende no tenía un solo caso: los 99 derivados salen de las
    aristas `grounded_in`, que por construcción solo dan provisiones
    **con** hoja (§M24 §C).

    La pregunta no se puede derivar del texto como en `build`: copiarla
    sería medir si el recuperador encuentra un texto dentro de sí mismo.
    Acá llegan de afuera —generadas por un modelo local, y `source` dice
    cuál— con su solapamiento léxico medido, para que la circularidad sea
    una columna del informe y no una advertencia.

    Levanta si la provisión no está en el grafo o **sí** tiene hoja: un
    caso de los dos tipos a la vez no se puede puntuar con ninguno de los
    dos criterios, y mezclarlos en silencio es cómo una muestra reporta un
    tamaño que no tiene.
    """
    from kg.query import closure

    cases: list[Case] = []
    for node, question in sorted(asked.items()):
        if node not in graph.nodes:
            raise ValueError(f"{node} no está en el grafo")
        if graph.nodes[node].get("kind") != "provision":
            raise ValueError(f"{node} no es una provisión")
        if closure(graph, node).of("sheet"):
            raise ValueError(f"{node} sí tiene hoja: va al set de `build`, no acá")
        if not question.strip():
            continue  # informado por `without_question`, nunca descartado en silencio
        shared, total = (overlaps or {}).get(node, (None, None))
        cases.append(
            Case(
                id=f"ley:{node}",
                form="ley",
                asked=question.strip(),
                expects={"provision": node},
                escalafon=graph.nodes[node].get("escalafon"),
                topic=_scope(graph.nodes[node]),
                source=source,
                overlap=shared,
                words=total,
            )
        )
    return cases


def _scope(attrs: dict) -> str:
    """Si la provisión cae dentro del alcance del POC, por tema.

    El Régimen entero entra —es el régimen de licencias— y del resto solo
    el capítulo que su propio estatuto titula `LICENCIAS`. Nada se infiere
    del texto: la etiqueta la puso la fuente.
    """
    if attrs.get("annex") == LICENCE_REGIME:
        return "licencias"
    return "licencias" if attrs.get("titulo") == IN_SCOPE_TITLE else "estatuto-general"


def without_question(asked: dict[str, str]) -> list[str]:
    """Las provisiones para las que no se generó pregunta, a reportar."""
    return sorted(node for node, question in asked.items() if not question.strip())


def save_from_law(cases: list[Case], path: Path = LAW_OUT) -> str:
    """Una línea por caso, y qué cubre el set — con la copia medida."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as out:
        for case in cases:
            out.write(json.dumps(asdict(case), ensure_ascii=False) + "\n")

    by_scope = Counter(case.topic for case in cases)
    copied = [c.overlap / c.words for c in cases if c.overlap is not None and c.words]
    lines = [
        f"{path}: {len(cases)} casos sobre {len({c.expects['provision'] for c in cases})} "
        "provisiones que ninguna hoja documenta",
        "  por alcance:   " + " · ".join(f"{k} {v}" for k, v in sorted(by_scope.items())),
        "  por escalafón: " + " · ".join(
            f"{k} {v}" for k, v in sorted(Counter(c.escalafon or "sin dato" for c in cases).items())
        ),
        f"  preguntas de: {', '.join(sorted({c.source or 'sin dato' for c in cases}))}",
    ]
    if copied:
        copied.sort()
        lines.append(
            f"  copia del texto que contestan: mediana {copied[len(copied) // 2]:.0%} de las "
            f"palabras de contenido · ninguna en {sum(1 for c in copied if c == 0)} casos · "
            f"más de la mitad en {sum(1 for c in copied if c > 0.5)}"
        )
    return "\n".join(lines)
