"""Tests for swimlane diagrams.

The arrows are read by hand, so what the code must get right is finding
the diagram and judging what came back. A procedure with a step pointing
nowhere is worse than no procedure: it reads as complete and sends a
school down a path that stops.
"""

import pytest

from rag.ingestion.swimlanes import Diagram, Step


def diagram(*steps, page=43):
    return Diagram(page=page, steps=tuple(steps))


def step(number, actor="AGENTE", text="…", nxt=()):
    return Step(number=number, actor=actor, text=text, next_steps=tuple(nxt))


def test_a_coherent_procedure_is_usable():
    procedure = diagram(
        step(1, "AGENTE", "Solicitud licencia Form 002", nxt=(2,)),
        step(2, "ESTABLECIMIENTO", "Controla · Avala", nxt=(3,)),
        step(3, "DISTRITO", "Verifica · Carga Sistema", nxt=(4,)),
        step(4, "DGRH", "Controla · Archiva en legajo personal"),
    )
    assert procedure.usable


def test_a_step_leading_nowhere_is_reported():
    """It reads as complete and stops the school halfway."""
    broken = diagram(step(1, nxt=(2,)))
    assert not broken.usable
    assert "leads to 2" in broken.problems[0]


def test_a_number_used_twice_has_to_be_resolved():
    """Page 43 really does print two boxes numbered 4.

    One sits in DGRH and the other in AGENTE, hanging off step 1. The
    original is ambiguous, so the transcription has to decide and say
    so rather than leave it for whoever reads the answer.
    """
    ambiguous = diagram(
        step(1, "AGENTE", nxt=(4,)),
        step(4, "DGRH"),
        step(4, "AGENTE", "Al reintegrarse deberá presentar constancia"),
    )
    assert not ambiguous.usable
    assert "appears more than once" in ambiguous.problems[0]


def test_a_step_without_an_actor_is_reported():
    """The lane is what says who acts; without it the step is half a fact."""
    assert "has no actor" in diagram(step(1, actor=" ")).problems[0]


def test_an_empty_transcription_is_not_a_clean_one():
    """Otherwise a diagram nobody read passes every check."""
    assert not diagram().usable
    assert "no step was transcribed" in diagram().problems[0]


# --- loading what a person transcribed ----------------------------------

def test_a_transcription_is_validated_when_it_is_read(tmp_path):
    """A procedure with a step leading nowhere must not reach the corpus.

    Checked on load because the person who wrote it is the one who can
    fix it — finding out at query time means a school already saw it.
    """
    import json

    from rag.ingestion.swimlanes import load_transcriptions

    path = tmp_path / "t.json"
    path.write_text(json.dumps({
        "Manual:43": {"steps": [{"number": 1, "actor": "AGENTE", "text": "x", "next": [9]}]}
    }), encoding="utf-8")

    with pytest.raises(ValueError, match="leads to 9"):
        load_transcriptions(path)


def test_a_sound_transcription_loads(tmp_path):
    import json

    from rag.ingestion.swimlanes import load_transcriptions

    path = tmp_path / "t.json"
    path.write_text(json.dumps({
        "Manual:43": {
            "crop": "x.png",
            "steps": [
                {"number": 1, "actor": "AGENTE", "text": "Solicitud", "next": [2]},
                {"number": 2, "actor": "DGRH", "text": "Archiva"},
            ],
        }
    }), encoding="utf-8")

    loaded = load_transcriptions(path)
    assert loaded["Manual:43"].page == 43
    assert loaded["Manual:43"].usable


def test_no_transcriptions_yet_is_not_an_error(tmp_path):
    from rag.ingestion.swimlanes import load_transcriptions

    assert load_transcriptions(tmp_path / "missing.json") == {}
