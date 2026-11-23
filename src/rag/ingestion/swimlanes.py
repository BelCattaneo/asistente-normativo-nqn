"""Swimlane diagrams: locate and crop them, and validate what a human read.

Below most licence tables the Manual draws the procedure as lanes — one
per actor — with numbered boxes joined by arrows. The lane says *who*
and the number says *when*, and flattening that to text loses both. It
is the half of the answer the table does not give: the table says what
corresponds, the diagram says who does what and in what order.

**The arrows are transcribed by hand, on purpose.** The best published
pipeline built for exactly this recovers 54.6% of edges on scans
(FlowExtract, arXiv 2604.06770); fourteen vision-language models reach
0.475 F1 on relations over *clean* BPMN renders (arXiv 2511.22448); and
Reducto declares flowcharts out of scope. Worse, the errors are invented
arrows — the one failure an assistant quoting a procedure cannot afford.
Hand transcription is exact, and the cost has to be stated right: this
docstring said «twenty-seven diagrams by hand is half a day», and the
cropping stage then found **77 distinct circuits** — every one of them
cited by a licence sheet (`has_procedure`: 77 of 77 reached, 76 serving
one sheet and 1 serving two). So the argument for doing it by hand
stands on its numbers, but the bill is about three times the one it
quoted: seven are transcribed today (pages 5, 10, 11, 43, 50, 53 and
58), which is **9% of 77** and not 26% of 27.

So this module does everything except read the arrows: it finds each
diagram, crops it for whoever transcribes it, and then checks that what
came back is a coherent procedure.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from rag.ingestion.tables import RENDER_DPI, _ink, horizontal_rules, render

# A lane border runs much further than a letter stroke. Measured on page
# 43: seven columns carry a stroke this long, and they are the borders of
# the four lanes and their boxes.
MIN_STROKE = 30

# Kept around the crop so the transcriber sees the footnotes above and
# the `Ver Página 44` note below, which are part of the procedure.
CROP_MARGIN = 8


@dataclass(frozen=True)
class Step:
    """One numbered box: who acts, what they do, and what follows."""

    number: int
    actor: str
    text: str
    next_steps: tuple[int, ...] = ()


@dataclass(frozen=True)
class Diagram:
    """A transcribed procedure, and where it was read from."""

    page: int
    steps: tuple[Step, ...]
    crop: str | None = None

    @property
    def problems(self) -> tuple[str, ...]:
        """What would make this procedure unsafe to follow.

        A step pointing at nothing, or a number used twice, means the
        order is not recoverable — and page 43 really does print two
        boxes numbered 4, so this is not hypothetical. The transcriber
        has to decide and say so rather than leave it for a reader.
        """
        found = []
        numbers = [step.number for step in self.steps]
        repeated = sorted({n for n in numbers if numbers.count(n) > 1})
        if repeated:
            found.append(
                f"step {', '.join(map(str, repeated))} appears more than once: "
                "the original numbers two boxes alike and the reading has to choose"
            )
        known = set(numbers)
        for step in self.steps:
            dangling = [n for n in step.next_steps if n not in known]
            if dangling:
                found.append(
                    f"step {step.number} leads to {', '.join(map(str, dangling))}, "
                    "which is not in the diagram"
                )
        if not self.steps:
            found.append("no step was transcribed")
        for step in self.steps:
            if not step.actor.strip():
                found.append(f"step {step.number} has no actor: the lane says who acts")
        return tuple(found)

    @property
    def usable(self) -> bool:
        return not self.problems


def _long_strokes(ink: np.ndarray, minimum: int = MIN_STROKE) -> list[int]:
    """Columns holding an unbroken vertical stroke, which lanes have and prose does not."""
    height = ink.shape[0]
    found = []
    for x in range(ink.shape[1]):
        column = ink[:, x]
        best = run = 0
        for value in column:
            run = run + 1 if value else 0
            best = max(best, run)
        if best >= minimum and best < height:
            found.append(x)
    return found


def find_diagram(
    pdf_path: Path | str, page_number: int, dpi: int = RENDER_DPI
) -> tuple[int, int] | None:
    """The vertical band holding the diagram, in pixels, or None.

    Looked for below the table, because that is where the Manual draws
    it, and found by its vertical strokes: the footnotes that sit between
    the two have none, and that is what separates them.
    """
    image = render(pdf_path, page_number, dpi)
    rules = horizontal_rules(image)
    if len(rules) < 2:
        return None

    below = _ink(image)[rules[-1] + 10 :]
    columns = _long_strokes(below)
    if not columns:
        return None

    rows = np.flatnonzero(below[:, columns].any(axis=1))
    if not rows.size:
        return None
    offset = rules[-1] + 10
    return int(rows.min()) + offset, int(rows.max()) + offset


def crop_diagram(
    pdf_path: Path | str, page_number: int, dpi: int = RENDER_DPI
) -> Image.Image | None:
    """The diagram as an image, for a person to read the arrows off."""
    image = render(pdf_path, page_number, dpi)
    band = find_diagram(pdf_path, page_number, dpi)
    if band is None:
        return None
    top, bottom = band
    return image.crop((0, max(top - CROP_MARGIN, 0), image.width, bottom + CROP_MARGIN))


def load_transcriptions(path: Path) -> dict[str, Diagram]:
    """Read the hand-made transcriptions, keyed by `<document>:<page>`.

    Validated on load rather than on use: a procedure with a step
    leading nowhere must not reach the corpus, and the person who wrote
    it is the one who can fix it.
    """
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    loaded: dict[str, Diagram] = {}
    for key, entry in raw.items():
        diagram = Diagram(
            page=int(key.rsplit(":", 1)[1]),
            steps=tuple(
                Step(
                    number=step["number"],
                    actor=step["actor"],
                    text=step["text"],
                    next_steps=tuple(step.get("next", ())),
                )
                for step in entry["steps"]
            ),
            crop=entry.get("crop"),
        )
        if not diagram.usable:
            raise ValueError(f"{key}: {'; '.join(diagram.problems)}")
        loaded[key] = diagram
    return loaded
