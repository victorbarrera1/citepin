from citepin import pdftext


def test_fold_lowercases_strips_accents_and_splits_ligatures():
    assert pdftext.fold("Información ﬁnal") == "informacion final"


def test_compact_keeps_only_letters_and_digits():
    assert pdftext.compact("“The Tenant’s  deposit” — $1,500.00!") == "thetenantsdeposit150000"


def test_load_reads_every_page_in_order(lease_pdf):
    doc = pdftext.load(lease_pdf)
    assert doc.page_count == 3
    assert doc.page_texts[0].startswith("RESIDENTIAL LEASE AGREEMENT")
    assert "sixty (60) days" in doc.page_texts[1]
    assert doc.compact.startswith("residentialleaseagreement")


def test_hyphen_at_line_end_is_joined(lease_pdf):
    doc = pdftext.load(lease_pdf)
    assert "writtenconsentofthelandlord" in doc.compact
    words = [doc.token_text(i) for i in range(len(doc.tokens))]
    assert "consent" in words
    assert "con" not in words


def test_rects_merge_characters_into_one_box_per_line(lease_pdf):
    doc = pdftext.load(lease_pdf)
    start = doc.compact.index("writtenconsent")
    end = start + len("writtenconsent")
    rects = doc.rects(start, end)
    assert len(rects) == 2
    assert {r.page for r in rects} == {2}
    assert rects[0].top < rects[1].top
    assert doc.pages_of(start, end) == [2]


def test_words_keep_their_printed_text(lease_pdf):
    doc = pdftext.load(lease_pdf)
    assert any(w.text == "$1,500.00" and w.rect.page == 1 for w in doc.words)


def test_load_is_cached_until_the_file_changes(pdf_factory):
    path = pdf_factory([["first version"]])
    first = pdftext.load(path)
    assert pdftext.load(path) is first
    pdf_factory([["second version of the file"]])
    assert "secondversion" in pdftext.load(path).compact


def test_shown_keeps_case_and_accents(lease_pdf):
    doc = pdftext.load(lease_pdf)
    start = doc.compact.index("informacion")
    assert doc.shown(start, start + len("informacion")) == "Información"
    assert len(doc.display) == len(doc.compact)


def test_spaced_returns_whole_words_with_spaces(lease_pdf):
    doc = pdftext.load(lease_pdf)
    start = doc.compact.index("writtencon")
    assert doc.spaced(start, start + len("writtenconsent")) == "written consent"
    assert doc.spaced(start + 2, start + 9) == "written consent"


def test_printed_keeps_punctuation_and_joins_hyphenated_words(lease_pdf):
    doc = pdftext.load(lease_pdf)
    start = doc.compact.index("writtenconsent")
    assert doc.printed(start, start + len("writtenconsent")) == "written consent"
    rent = doc.compact.index("rentof150000")
    assert doc.printed(rent, rent + len("rentof150000")) == "rent of $1,500.00"
