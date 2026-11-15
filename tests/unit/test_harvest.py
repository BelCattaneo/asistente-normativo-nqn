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


# --- which norm a harvested file holds ----------------------------------

def test_the_common_forms_are_recognised():
    from rag.ingestion.harvest import norm_identity

    assert norm_identity("r_1405_88.pdf") == "Res. 1405/88"
    assert norm_identity("1-D_0003_1984.pdf") == "Decreto 3/84"
    assert norm_identity("rm_100_07-lic-int-y-supl.pdf") == "Res. Min. 100/07"
    assert norm_identity("LEY-611-TO-2004.pdf") == "Ley 611"
    assert norm_identity("135-10-inc-mtros-especiales.pdf") == "Res. 135/10"


def test_a_file_named_in_prose_keeps_no_identity():
    """A citation to `Res. 0/0` is worse than one that admits it does not know.

    Twenty-three of the hundred are named like `Codigos-de-novedades`,
    and some of those are forms rather than norms.
    """
    from rag.ingestion.harvest import norm_identity

    assert norm_identity("Codigos-de-novedades.pdf") is None
    assert norm_identity("RESERVAS-DE-CARGO.pdf") is None


def test_an_index_prefix_is_not_mistaken_for_the_number():
    """Files are numbered by position on their topic page as well."""
    from rag.ingestion.harvest import norm_identity

    assert norm_identity("3-d_0675_87.pdf") == "Decreto 675/87"


def test_a_norm_states_its_number_on_its_own_first_page():
    """Nine files are named in prose but declare the norm in the heading."""
    from rag.ingestion.harvest import stated_identity

    assert stated_identity("DISPOSICIÓN N°    2642 /20 — caratulas") == "Disp. 2642/20"
    assert stated_identity("LEY N° 14.473") == "Ley 14473"
    assert stated_identity("Decreto 003/84 del Poder Ejecutivo") == "Decreto 3/84"


def test_a_citation_further_in_the_document_is_not_its_identity():
    """Every norm quotes others; only the opening heading names itself."""
    from rag.ingestion.harvest import stated_identity

    body = "x" * 900 + " RESOLUCIÓN N° 999 citada al pasar"
    assert stated_identity(body) is None


def test_a_document_that_names_no_norm_keeps_none():
    from rag.ingestion.harvest import stated_identity

    assert stated_identity("CODIGOS DE NOVEDADES - planilla") is None


def test_the_names_with_words_before_the_norm_are_read():
    """`Decto-4477_90` is one of the four norms that govern the POC."""
    from rag.ingestion.harvest import norm_identity

    assert norm_identity("Decto-4477_90-Int-Supl-c_menos-4-meses1.pdf") == "Decreto 4477/90"
    assert norm_identity("Jefatura-Departamento-D_4218_1997.pdf") == "Decreto 4218/97"
    assert norm_identity("DecretoProvincial1158_00.pdf") == "Decreto 1158/00"
