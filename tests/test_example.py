"""The demo in examples/lease must keep showing every verdict (it is what the README GIF shows)."""

from pathlib import Path

from citepin import pdftext
from citepin.verify import CLOSE, NOT_FOUND, VERIFIED, WRONG_PAGE, check

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "lease"


def test_lease_example_verdicts():
    doc = pdftext.load(EXAMPLE / "lease.pdf")
    answer = (EXAMPLE / "answer.md").read_text(encoding="utf-8")
    verdicts = [(r.claim.text[:24], r.verdict) for r in check(doc, answer).results]
    assert verdicts == [
        ("Rent of $1,850.00 is due", VERIFIED),
        ("$50", NOT_FOUND),
        ("The security deposit wil", WRONG_PAGE),
        ("Tenant may keep one cat ", VERIFIED),
        ("$300", VERIFIED),
        ("The Landlord may enter t", NOT_FOUND),
        ("The Tenant may terminate", CLOSE),
    ]
