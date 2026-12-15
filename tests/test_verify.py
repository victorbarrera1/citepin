from citepin import pdftext
from citepin.verify import CLOSE, NOT_FOUND, VERIFIED, WRONG_PAGE, check


def verdicts(report):
    return [(r.claim.kind, r.verdict) for r in report.results]


def test_a_faithful_answer_is_fully_verified(lease_pdf):
    answer = (
        'The tenant pays "a monthly rent of $1,500.00 on the first day of each month" (p. 1) '
        'and "No pets are allowed without the written consent of the Landlord" (p. 2).'
    )
    report = check(pdftext.load(lease_pdf), answer)
    assert verdicts(report) == [("quote", VERIFIED), ("quote", VERIFIED)]
    assert report.results[1].pages == [2]
    assert report.results[1].rects
    assert not report.failed(("not_found", "wrong_page", "close"))


def test_wrong_page_close_and_not_found(lease_pdf):
    answer = (
        '- "Either party may terminate this agreement" (p. 3)\n'
        '- "with sixty (90) days of written notice to the other party" (p. 2)\n'
        '- "The Landlord may enter the unit at any time without notice" (p. 2)\n'
    )
    report = check(pdftext.load(lease_pdf), answer)
    assert verdicts(report) == [("quote", WRONG_PAGE), ("quote", CLOSE), ("quote", NOT_FOUND)]
    assert report.results[0].pages == [2]
    assert report.results[1].diff == [("90", "60")]
    assert report.results[2].rects == []
    assert report.failed(("not_found",))
    assert report.count(CLOSE) == 1


def test_ellipsis_quote_needs_every_part(lease_pdf):
    doc = pdftext.load(lease_pdf)
    ok = check(doc, '"The Tenant shall pay a security deposit … before moving in" (p. 1)')
    assert verdicts(ok) == [("quote", VERIFIED)]
    bad = check(doc, '"The Tenant shall pay a security deposit … after moving out of town" (p. 1)')
    assert bad.results[0].verdict in (CLOSE, NOT_FOUND)


def test_numbers_are_checked_on_the_cited_page(lease_pdf):
    doc = pdftext.load(lease_pdf)
    report = check(doc, "Rent is $1,500 (p. 1), the late fee is 5% (p. 3) and notice is 45 days.")
    assert verdicts(report) == [("number", VERIFIED), ("number", WRONG_PAGE), ("number", NOT_FOUND)]
    assert report.results[1].pages == [1]


def test_numbers_can_be_switched_off(lease_pdf):
    report = check(pdftext.load(lease_pdf), "Notice is 45 days.", numbers=False)
    assert report.results == []


def test_page_offset_maps_printed_page_numbers(lease_pdf):
    doc = pdftext.load(lease_pdf)
    answer = '"No pets are allowed without the written consent" (p. 102)'
    assert check(doc, answer, page_offset=100).results[0].verdict == VERIFIED
    assert check(doc, answer).results[0].verdict == WRONG_PAGE


def test_report_as_dict_has_a_summary(lease_pdf):
    report = check(pdftext.load(lease_pdf), '"the heating system, plumbing and roof" (p. 3)')
    data = report.to_dict()
    assert data["pages"] == 3
    assert data["summary"][VERIFIED] == 1
    assert data["claims"][0]["found_pages"] == [3]


def test_a_percentage_must_be_a_percentage_in_the_pdf(pdf_factory):
    doc = pdftext.load(
        pdf_factory([["5. Fees", "The fee is seven percent."], ["Interest: 7 percent a year."]])
    )
    report = check(doc, "The fee is 5%. Interest is 7% (p. 2).")
    assert verdicts(report) == [("number", NOT_FOUND), ("number", VERIFIED)]
