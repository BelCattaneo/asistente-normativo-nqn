"""Que las citas `archivo:línea` de la documentación aterricen donde dicen.

**El modo de falla que esto cierra ya ocurrió cuatro veces, y una la causé
escribiendo el arreglo de otra.** `#96` se cerró con «148 citas, cero
apuntan más allá del fin del archivo», y ese chequeo **no puede fallar**
sobre el error real: los archivos citados tienen 374, 598, 1365 y 472
líneas, así que una cita derivada a la línea 145 cae holgadamente dentro y
pasa. Medido cuando se escribió esto: cinco citas caían en una línea
vacía, un `}` o un `#:` suelto —`verifier.py:145-189` para el guardia de
inyección, que vive en 236-241; `hybrid.py:397-398` para una frase que
está en 500-501— y una de las cinco se derivó **dentro de la misma
sesión**, al agregarle líneas a `verifier.py` después de citarlo.

Lo que esto afirma es lo chequeable sin un juez: que la línea exista y que
**tenga contenido**. Si la prosa describe lo que el código hace es otra
pregunta y no es automatizable; pero una cita que cae en un paréntesis de
cierre ya está mal sin discutir la semántica, y es la forma que tomaron
las cinco.

El ticket decía que la mitad semántica «no es automatizable» y de ahí
concluía que no había nada que automatizar. La parte sintáctica sí, y es
donde estaban los cinco errores.

`[!]` **Y el límite está medido, no supuesto.** Mutando una cita del
README a tres formas distintas: apuntar más allá del fin del archivo
muere, nombrar un archivo que no existe muere, y **correr la cita una
sola línea sobrevive** — `verifier.py:355` contra `354`, que es
`stripped = line.strip()` y tiene contenido. Así que esto caza la forma
que tomaron los cinco errores reales (una línea hueca, un `}`, un `#:`
suelto, o un número fuera del archivo) y **no** caza una deriva de ±1
hacia otra línea de código. Lo que cerraría ese hueco es citar el
símbolo además de la línea y afirmar que cae dentro del rango; queda
nombrado y sin construir.
"""

import re
from pathlib import Path

import pytest

#: Los documentos que el informe cosecha. Son los que importan: un número
#: o una cita que el informe copia de acá se publica.
DOCS = (
    "README.md",
    "docs/ESTADO.md",
    "docs/MEDICIONES.md",
    "docs/INFORME.md",
    "docs/plan/TRIAGE.md",
    *sorted(str(p) for p in Path("docs/architecture").glob("*.html")),
)

#: Una cita como `verifier.py:236` o `kg/build.py:972-1110`, con o sin
#: comillas invertidas alrededor.
CITATION = re.compile(
    r"`?([a-zA-Z_][\w/.-]*\.(?:py|html|json|md|jsonl))[:;](\d{1,5})(?:-(\d{1,5}))?`?"
)

#: Dónde buscar un nombre citado sin su ruta completa.
ROOTS = ("", "src/", "scripts/", "tests/", "data/", "docs/")

#: Las referencias que **no** son de este repo y por eso no se resuelven:
#: el material de la cátedra y una página que se nombra sin su carpeta.
#: Declaradas y no salteadas en silencio — si un nombre nuevo deja de
#: resolver, tiene que elegir entre esta lista o ser un error.
EXTERNAL = ("raglib/", "Teoria", "arquitectura.html", "agent.py")

#: Una línea que no puede ser el ancla de una cita: vacía, o sólo un
#: cierre de bloque, o un marcador de comentario suelto.
#: El grupo es **opcional** para que la línea vacía entre: sin el `?` el
#: patrón exige al menos un cierre y `""` no matchea, que es como el
#: primer intento de esto dejó pasar la forma más común de los cinco.
#:
#: `[!]` **Y una línea que *empieza* con un cierre tampoco sirve, aunque
#: siga con algo.** El patrón pedía que el cierre fuera **todo** lo que la
#: línea tiene, así que `) -> list[int]:` pasaba: tiene contenido y no
#: afirma nada. Pasó de verdad — al mover código, una cita de §M32 se
#: reapuntó ahí y este test la dio por buena. El ancla de una cita es una
#: línea que dice algo, y la cola de una firma no dice.
HOLLOW = re.compile(
    r"^\s*(\)|\]|\}|\"\"\"|'''|#:?)?\s*$"  # la línea entera es un cierre
    r"|^\s*[)\]}]"                          # o empieza con uno
)


def located(name: str) -> Path | None:
    """El archivo que una cita nombra, o `None` si no es de este repo.

    Busca por sufijo además de por raíz porque la documentación cita
    `hybrid.py:741` tanto como `rag/retrievers/hybrid.py:741`, y exigir
    una sola forma marcaría como roto lo que está bien escrito.
    **Ambiguo cuenta como no encontrado**: dos archivos con el mismo
    nombre no dejan saber cuál se citó, y elegir uno sería construir.
    """
    for root in ROOTS:
        candidate = Path(root + name)
        if candidate.is_file():
            return candidate
    found = [
        p
        for folder in ("src", "scripts", "tests")
        for p in Path(folder).rglob("*")
        if p.is_file() and str(p).endswith("/" + name)
    ]
    return found[0] if len(found) == 1 else None


def citations() -> list[tuple[str, int, str, int, int]]:
    """Cada cita de la documentación: dónde está y a dónde apunta."""
    found = []
    for doc in DOCS:
        path = Path(doc)
        if not path.exists():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for name, start, end in CITATION.findall(line):
                found.append((doc, number, name, int(start), int(end or start)))
    return found


def test_the_sweep_finds_the_citations_there_are():
    """Un detector que no detecta nada pasa igual (regla 8). El piso está
    medido —57 resolvían el día que esto se escribió— y es `>=` porque la
    documentación crece."""
    assert len(citations()) >= 55


def test_every_cited_line_exists_and_carries_content():
    """Las dos mitades chequeables: que la línea esté, y que diga algo."""
    roto = []
    for doc, where, name, start, end in citations():
        path = located(name)
        if path is None:
            continue  # lo cubre el test de abajo
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        if end > len(lines):
            roto.append(f"{doc}:{where} cita {name}:{start}-{end} y el archivo tiene {len(lines)}")
        elif path.suffix == ".py" and HOLLOW.match(lines[start - 1]):
            roto.append(f"{doc}:{where} cita {name}:{start}, que es «{lines[start - 1].strip()}»")
    assert not roto, "citas que no aterrizan:\n  " + "\n  ".join(roto)


def test_a_name_that_does_not_resolve_is_declared_external_and_not_assumed():
    """El agujero que esta guarda podría tener. Saltear lo que no resuelve
    convierte un nombre mal escrito en una referencia externa, así que las
    externas se declaran y lo demás falla."""
    ajenas = [
        f"{doc}:{where} nombra «{name}»"
        for doc, where, name, _, _ in citations()
        if located(name) is None and not any(mark in name for mark in EXTERNAL)
    ]
    assert not ajenas, "nombres que no resuelven ni están declarados externos:\n  " + "\n  ".join(
        ajenas
    )


@pytest.mark.parametrize(
    ("line", "hollow"),
    [
        ("", True),
        ("    )", True),
        ("}", True),
        ("#:", True),
        ('    """', True),
        ("GRANTS, CONDITIONS = 6, 7", False),
        ("#: El peso del brazo léxico", False),
        ("    return found", False),
    ],
)
def test_the_hollow_line_detector_sees_what_it_claims(line: str, hollow: bool):
    """Las formas que tomaron los cinco errores reales, y las que **no**
    tienen que marcarse: un comentario con texto es un ancla legítima —la
    documentación cita constantes por su bloque `#:`— y marcarlo haría que
    alguien desactive el test."""
    assert bool(HOLLOW.match(line)) is hollow
