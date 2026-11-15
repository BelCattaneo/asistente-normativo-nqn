"""Tests for the harvest and the change watch.

Nothing here touches the network: what is worth pinning is the parsing
of the index and the comparison between runs, and both are pure.
"""

from rag.ingestion.harvest import PDF_RE, Document, changes_since, topic_pages

INDEX_PAGE = """
  <div class="entry-content">
    <hr /><ul><li><a href="https://www.neuquen.edu.ar/continuidad/"
      target="_blank" rel="noopener">CONTINUIDAD</a></li></ul>
    <hr /><ul><li><a href="https://www.neuquen.edu.ar/maternidad/"
      target="_blank" rel="noopener">MATERNIDAD</a></li></ul>
  </div>
  <a href="https://www.neuquen.edu.ar/calendario-escolar/">Calendario</a>
"""


def test_the_topic_pages_are_read_from_the_body(monkeypatch):
    """They live at top-level paths, not under the index's own.

    Filtering by the index's URL prefix finds none of them, which is how
    a first attempt came back with two files instead of a hundred.
    """
    monkeypatch.setattr("rag.ingestion.harvest._text", lambda url: INDEX_PAGE)
    assert topic_pages("ignored") == [
        ("CONTINUIDAD", "https://www.neuquen.edu.ar/continuidad/"),
        ("MATERNIDAD", "https://www.neuquen.edu.ar/maternidad/"),
    ]


def test_navigation_outside_the_body_is_not_a_topic(monkeypatch):
    """The page carries a hundred links and fourteen of them are topics."""
    monkeypatch.setattr("rag.ingestion.harvest._text", lambda url: INDEX_PAGE)
    assert not [name for name, _ in topic_pages("ignored") if "Calendario" in name]


def test_a_filename_survives_the_characters_the_council_uses():
    """Three of the hundred are named with a degree sign."""
    document = Document("https://x/wp-content/uploads/Decreto-N°-553-2000.pdf", "GREMIALES")
    assert document.filename == "Decreto-N°-553-2000.pdf"


def test_pdf_links_are_found_regardless_of_case():
    found = PDF_RE.findall('<a href="https://x/a.PDF">x</a><a href="https://x/b.pdf">y</a>')
    assert found == ["https://x/a.PDF", "https://x/b.pdf"]


# --- what changed between two runs --------------------------------------

def test_a_new_page_is_reported():
    changes = changes_since({"a": "2026-01-01"}, {"a": "2026-01-01", "b": "2026-11-15"})
    assert changes["new"] == ["b"]
    assert not changes["changed"]


def test_a_page_that_moved_is_reported():
    changes = changes_since({"a": "2026-01-01"}, {"a": "2026-11-15"})
    assert changes["changed"] == ["a"]


def test_a_page_that_disappeared_is_reported():
    """Normativa that stops being published is also a change of corpus."""
    assert changes_since({"a": "2026-01-01"}, {})["gone"] == ["a"]


def test_an_unchanged_site_reports_nothing():
    same = {"a": "2026-01-01", "b": "2026-02-02"}
    assert changes_since(same, same) == {"new": [], "changed": [], "gone": []}
