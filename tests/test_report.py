import json

from citepin import pdftext, report
from citepin.verify import check

ANSWER = (
    '- "a monthly rent of $1,500.00 on the first day" (p. 1)\n'
    '- "Either party may terminate this agreement" (p. 3)\n'
    '- "with sixty (90) days of written notice to the other party" (p. 2)\n'
    '- "The Landlord may enter the unit at any time without notice" (p. 2)\n'
    "- The late fee is 5%.\n"
)


def make(lease_pdf):
    return check(pdftext.load(lease_pdf), ANSWER)


def test_text_lists_every_claim_with_symbol_and_page(lease_pdf):
    out = report.text(make(lease_pdf))
    lines = out.splitlines()
    assert lines[0] == "citepin  lease.pdf · 3 pages · 5 claims"
    assert "✓ verified    p.1" in out
    assert "↷ wrong page  p.2" in out and "(answer cites p.3)" in out
    assert "≈ close 91%" in out
    assert "answer: 90   pdf: 60" in out
    assert "✗ not found" in out
    assert lines[-1].strip() == "2 verified · 1 close · 1 wrong page · 1 not found"
    assert "\033[" not in out


def test_text_can_be_colored(lease_pdf):
    out = report.text(make(lease_pdf), color=True)
    assert "\033[32m✓ verified" in out
    assert "\033[31m✗ not found" in out


def test_text_says_when_there_is_nothing_to_check(lease_pdf):
    out = report.text(check(pdftext.load(lease_pdf), "Looks fine to me."))
    assert "No quotes or numbers to check" in out


def test_long_quotes_are_shortened():
    assert report._short("word " * 40).endswith("…")
    assert len(report._short("word " * 40)) == report.WIDTH


def test_markdown_table(lease_pdf):
    out = report.markdown(make(lease_pdf))
    assert out.startswith("### citepin: `lease.pdf`")
    assert "| ≈ close |" in out
    assert "answer `90` → PDF `60`" in out
    assert out.count("\n| ") == 6  # header + 5 claims


def test_json_round_trips(lease_pdf):
    data = json.loads(report.as_json(make(lease_pdf)))
    assert data["summary"] == {"verified": 2, "close": 1, "wrong_page": 1, "not_found": 1}
    assert data["claims"][2]["differences"] == [{"answer": "90", "pdf": "60"}]


def test_header_uses_singular_for_one(pdf_factory):
    doc = pdftext.load(pdf_factory([["only one page with one quote in it"]]))
    out = report.text(check(doc, '"one page with one quote"'))
    assert out.splitlines()[0] == "citepin  doc.pdf · 1 page · 1 claim"
