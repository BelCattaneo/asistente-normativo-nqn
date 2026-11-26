"""Tests for the title index: what it proposes and what it refuses to decide.

No model: `encode` is handed in, which is the reason it is a parameter.
"""

import json
from dataclasses import FrozenInstanceError
from pathlib import Path

import numpy as np
import pytest

from rag.retrievers.hybrid import ASK, SAY
from rag.retrievers.titles import Candidate, Titles, load_titles

#: Three directions, so cosine order is predictable without a model.
WORDS = {"maternidad": [1.0, 0.0, 0.0], "matrimonio": [0.0, 1.0, 0.0],
         "duelo": [0.0, 0.0, 1.0]}

SHEETS = [
    {"node": "sheet:M:1:0", "text": "LICENCIA POR MATERNIDAD", "escalafon": "Docente"},
    {"node": "sheet:M:2:0", "text": "LICENCIA POR MATERNIDAD", "escalafon": "General"},
    {"node": "sheet:M:3:0", "text": "LICENCIA POR MATRIMONIO", "escalafon": "Docente"},
    {"node": "sheet:M:4:0", "text": "JUSTIFICACION POR DUELO", "escalafon": None},
]


class Spy:
    """An encoder that records what it was asked to encode."""

    def __init__(self):
        self.seen: list[str] = []

    def __call__(self, texts):
        self.seen.extend(texts)
        rows = []
        for text in texts:
            low = text.lower()
            found = next((v for word, v in WORDS.items() if word in low), [0.0, 0.0, 0.0])
            rows.append(found)
        return np.array(rows)


def index(records=None) -> Titles:
    return Titles(Spy(), records if records is not None else SHEETS)


def test_the_closest_title_is_the_candidate():
    found = index().best("cuantos dias por maternidad")
    assert found.title == "LICENCIA POR MATERNIDAD"
    assert found.affinity == pytest.approx(1.0)


def test_a_title_two_sheets_carry_comes_back_with_both():
    """The 17 titles of the corpus that two escalafones tabulate.

    Returning one of them when the case does not say which escalafón
    applies would answer one half of the staff in silence, which is what
    `Ficha.answered_for` and `gate.decisive_gaps` exist to prevent.
    """
    found = index().best("maternidad")
    assert found.nodes == ("sheet:M:1:0", "sheet:M:2:0")


def test_the_escalafon_narrows_the_sheets_and_not_the_title():
    found = index().best("maternidad", "Docente")
    assert found.title == "LICENCIA POR MATERNIDAD"
    assert found.nodes == ("sheet:M:1:0",), "the General sheet is not for this case"


def test_an_unlabelled_sheet_serves_both_escalafones():
    """`serves` keeps what the corpus does not label, and so does this."""
    for escalafon in ("Docente", "General"):
        assert index().best("duelo", escalafon).nodes == ("sheet:M:4:0",)


def test_no_candidate_rather_than_one_the_escalafon_forbids():
    """A corpus that cannot serve the case is not a question with no answer."""
    only_general = [SHEETS[1]]
    assert index(only_general).best("maternidad", "Docente") is None


def test_the_question_and_the_titles_are_encoded_in_their_own_spaces():
    """`ASK` for the question and `SAY` for the titles.

    The same model with and without its prefix produces two different
    spaces, so swapping them compares a question against questions.
    """
    spy = Spy()
    Titles(spy, SHEETS).best("maternidad")
    assert any(text.startswith(SAY) for text in spy.seen), "titles go in as passages"
    assert any(text.startswith(ASK) for text in spy.seen), "the question goes in as a query"
    assert not any(text.startswith(SAY + ASK) for text in spy.seen)


def test_the_titles_are_encoded_once_and_not_per_question():
    spy = Spy()
    titles = Titles(spy, SHEETS)
    titles.best("maternidad")
    titles.best("matrimonio")
    assert sum(text.startswith(SAY) for text in spy.seen) == len(SHEETS)


def test_a_missing_file_is_loud():
    with pytest.raises(FileNotFoundError, match="parse-corpus"):
        load_titles(Path("data/processed/no-existe.json"))


def test_a_sheet_with_no_node_or_no_title_is_refused(tmp_path):
    """Rule 3: a record that cannot say which node it is does not get one made up."""
    path = tmp_path / "hojas.json"
    path.write_text(json.dumps([{"node": "", "text": "X"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="no node or no title"):
        load_titles(path)


def test_the_candidate_is_frozen():
    found = index().best("maternidad")
    assert isinstance(found, Candidate)
    with pytest.raises(FrozenInstanceError):
        found.title = "otra"
