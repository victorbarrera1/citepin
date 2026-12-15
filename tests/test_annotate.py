from pypdf import PdfReader

from citepin import pdftext
from citepin.annotate import annotate, default_target
from citepin.verify import check


def annotations(path):
    reader = PdfReader(str(path))
    out = []
    for number, page in enumerate(reader.pages, start=1):
        for ref in page.get("/Annots", []) or []:
            annot = ref.get_object()
            out.append((number, str(annot["/Subtype"]), str(annot.get("/Contents", ""))))
    return out


def test_highlights_land_on_the_right_pages(lease_pdf, tmp_path):
    answer = (
        '"a monthly rent of $1,500.00 on the first day" (p. 1). '
        '"No pets are allowed without the written consent of the Landlord" (p. 2). '
        '"The Landlord may enter the unit at any time without notice" (p. 3).'
    )
    report = check(pdftext.load(lease_pdf), answer)
    target = tmp_path / "out.pdf"
    written = annotate(lease_pdf, report, target)
    found = annotations(target)
    assert written == len(found)
    highlights = [(page, kind) for page, kind, _ in found if kind == "/Highlight"]
    assert (1, "/Highlight") in highlights
    assert highlights.count((2, "/Highlight")) == 2  # the quote spans two lines
    notes = [text for page, kind, text in found if kind == "/Text"]
    assert len(notes) == 1
    assert "The Landlord may enter the unit" in notes[0]


def test_highlight_box_covers_the_text(lease_pdf, tmp_path):
    report = check(pdftext.load(lease_pdf), '"RESIDENTIAL LEASE AGREEMENT"', min_words=3)
    target = tmp_path / "box.pdf"
    annotate(lease_pdf, report, target)
    annot = PdfReader(str(target)).pages[0]["/Annots"][0].get_object()
    x0, y0, x1, y1 = (float(v) for v in annot["/Rect"])
    # drawn at x=72, baseline y=720 with an 11 pt font
    assert 70 < x0 < 74
    assert 715 < y0 < 720 < y1 < 732
    assert x1 > x0 + 100


def test_original_pdf_is_left_untouched(lease_pdf, tmp_path):
    before = lease_pdf.read_bytes()
    report = check(pdftext.load(lease_pdf), '"either party may terminate this agreement"')
    annotate(lease_pdf, report, tmp_path / "copy.pdf")
    assert lease_pdf.read_bytes() == before


def test_default_target_sits_next_to_the_source(tmp_path):
    assert default_target(tmp_path / "lease.pdf") == tmp_path / "lease.citepin.pdf"
