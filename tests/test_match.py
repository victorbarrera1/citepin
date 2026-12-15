from citepin import pdftext
from citepin.match import find_exact, find_fuzzy, locate, text_words


def test_exact_ignores_case_quotes_spacing_and_line_breaks(lease_pdf):
    doc = pdftext.load(lease_pdf)
    hits = find_exact(doc, "the tenant SHALL pay a security deposit equal to two months of rent")
    assert len(hits) == 1
    assert doc.pages_of(hits[0].start, hits[0].end) == [1]


def test_exact_crosses_hyphenated_line_breaks(lease_pdf):
    doc = pdftext.load(lease_pdf)
    assert find_exact(doc, "without the written consent of the Landlord")


def test_exact_matches_accents_either_way(lease_pdf):
    doc = pdftext.load(lease_pdf)
    assert find_exact(doc, "el deposito se devuelve en 30 dias")


def test_fuzzy_scores_a_changed_number_and_shows_the_difference(lease_pdf):
    doc = pdftext.load(lease_pdf)
    hit = find_fuzzy(doc, "sixty (90) days of written notice to the other party")
    assert hit is not None
    assert 0.8 < hit.score < 1.0
    assert hit.diff == [("90", "60")]


def test_fuzzy_reports_a_dropped_word(lease_pdf):
    doc = pdftext.load(lease_pdf)
    hit = find_fuzzy(doc, "pets are allowed without the written consent of the Landlord")
    assert hit.score == 1.0  # every word is there, in order
    hit = find_fuzzy(doc, "No pets are allowed with the written consent of the Landlord")
    assert ("with", "without") in hit.diff


def test_fuzzy_on_invented_text_scores_low(lease_pdf):
    doc = pdftext.load(lease_pdf)
    hit = find_fuzzy(doc, "the landlord may enter the unit at any time without notice")
    assert hit is None or hit.score < 0.6


def test_fuzzy_returns_none_when_no_word_is_in_the_pdf(lease_pdf):
    doc = pdftext.load(lease_pdf)
    assert find_fuzzy(doc, "zebra quantum xylophone") is None


def test_locate_prefers_the_cited_page(pdf_factory):
    path = pdf_factory([["the same sentence appears here"], ["the same sentence appears here"]])
    doc = pdftext.load(path)
    hit = locate(doc, "the same sentence appears here", prefer_pages=(2,))
    assert doc.pages_of(hit.start, hit.end) == [2]


def test_text_words_keeps_original_spelling():
    assert text_words("“Información”, $1,500!") == ["Información", "1", "500"]


def test_fuzzy_counts_a_changed_first_word(lease_pdf):
    doc = pdftext.load(lease_pdf)
    hit = find_fuzzy(doc, "ninety days of written notice to the other party")
    assert hit.diff == [("ninety", "60")]
    assert doc.spaced(hit.start, hit.end) == "60 days of written notice to the other party"
