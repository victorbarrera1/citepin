from decimal import Decimal

from citepin.claims import extract, number_values


def quotes(answer, **kwargs):
    return [c for c in extract(answer, **kwargs) if c.kind == "quote"]


def numbers(answer):
    return [c for c in extract(answer) if c.kind == "number"]


def test_finds_curly_straight_and_guillemet_quotes():
    answer = (
        "The lease says “the Tenant shall pay a security deposit”. "
        'It also says "either party may terminate this agreement". '
        "En español: «el depósito se devuelve en 30 días»."
    )
    found = [c.text for c in quotes(answer)]
    assert found == [
        "the Tenant shall pay a security deposit",
        "either party may terminate this agreement",
        "el depósito se devuelve en 30 días",
    ]


def test_short_quoted_terms_are_not_claims():
    assert quotes('The word "Tenant" is defined. So is "late fee".') == []
    assert len(quotes('So is "late fee".', min_words=2)) == 1


def test_blockquotes_are_one_quote_and_their_page_is_read():
    answer = (
        "The rule is:\n\n"
        "> No pets are allowed without the written\n"
        "> consent of the Landlord. (p. 2)\n\n"
        "Done."
    )
    [claim] = quotes(answer)
    assert claim.text == "No pets are allowed without the written consent of the Landlord."
    assert claim.pages == (2,)


def test_page_after_the_quote_wins_over_others_in_the_sentence():
    answer = 'Unlike page 9, the lease says "rent is due on the first day" (p. 1).'
    [claim] = quotes(answer)
    assert claim.pages == (1,)
    assert claim.cited == "p.1"


def test_page_formats_in_several_languages():
    for ref, pages in [
        ("(page 3)", (3,)),
        ("[p3]", (3,)),
        ("(pp. 2-3)", (2, 3)),
        ("(pág. 4)", (4,)),
        ("(página 12)", (12,)),
    ]:
        [claim] = quotes(f'It says "one two three four" {ref}.')
        assert claim.pages == pages, ref


def test_quote_without_page_has_no_pages():
    [claim] = quotes('It says "one two three four".')
    assert claim.pages == ()
    assert claim.cited == ""


def test_ellipsis_splits_a_quote_into_segments():
    [claim] = quotes("“The Tenant shall pay … before moving in”")
    assert claim.segments == ("The Tenant shall pay", "before moving in")
    [claim] = quotes('"The Tenant shall pay [...] before moving in"')
    assert claim.segments == ("The Tenant shall pay", "before moving in")


def test_code_is_ignored():
    answer = 'Run `citepin "a b c d"` or\n```\nprint("one two three four")\n```\n'
    assert extract(answer) == []


def test_numbers_with_currency_percent_and_plain():
    answer = "Rent is $1,500.00 per month, the late fee is 5% and notice is 60 days (p. 2)."
    found = numbers(answer)
    assert [c.text for c in found] == ["$1,500.00", "5%", "60"]
    assert found[2].pages == (2,)
    assert Decimal("1500") in found[0].values


def test_single_digits_list_markers_and_page_numbers_are_skipped():
    answer = "1. First point has 3 parts (page 7).\n2) Second point."
    assert numbers(answer) == []


def test_numbers_inside_quotes_are_checked_with_the_quote():
    answer = 'The lease says "a monthly rent of $1,500.00 on the first day".'
    assert numbers(answer) == []


def test_number_values_reads_both_decimal_conventions():
    assert number_values("1,500.00") == {Decimal("1500")}
    assert number_values("1.500,50") == {Decimal("1500.5")}
    assert number_values("1.500") == {Decimal("1500"), Decimal("1.5")}
    assert number_values("2,5") == {Decimal("2.5")}
    assert number_values("1.234.567") == {Decimal("1234567")}
    assert number_values("60") == {Decimal("60")}
