"""Build lease.pdf, the made-up lease used by the demo (needs reportlab: pip install reportlab)."""

from pathlib import Path

from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

SECTIONS = [
    (
        "1. Term",
        "This Lease begins on March 1, 2027 and ends on February 29, 2028. The Premises are Unit 4B "
        "at 1200 Example Avenue and may be used only as a private residence.",
    ),
    (
        "2. Rent",
        "Rent of $1,850.00 is due on the first day of each month. If rent is not received by the end "
        "of the fifth day of the month, the Tenant shall pay a late fee of $75.00.",
    ),
    (
        "3. Utilities",
        "The Tenant pays for electricity, internet and gas. The Landlord pays for water, sewer and "
        "trash collection.",
    ),
    None,
    (
        "4. Security Deposit",
        "The Tenant shall pay a security deposit of $3,700.00 before moving in. The security deposit "
        "will be returned within 21 days after the Tenant moves out, minus the cost of any damage "
        "beyond normal wear and tear.",
    ),
    (
        "5. Pets",
        "Tenant may keep one cat or dog under 25 pounds with the prior written consent of the Landlord "
        "and a pet deposit of $300.00. No other animals are allowed.",
    ),
    (
        "6. Entry by Landlord",
        "The Landlord may enter the Premises to make repairs or show the unit, after giving the Tenant "
        "at least 24 hours of written notice. In an emergency the Landlord may enter without notice.",
    ),
    None,
    (
        "7. Early Termination",
        "The Tenant may terminate this Lease early by giving the Landlord at least 60 days of written "
        "notice and paying an early termination fee equal to one month of rent.",
    ),
    (
        "8. Subletting",
        "The Tenant shall not sublet the Premises or assign this Lease without the written consent of "
        "the Landlord.",
    ),
    (
        "9. Renewal",
        "Unless either party gives written notice 45 days before the end of the term, this Lease "
        "continues month to month on the same terms.",
    ),
]


def main() -> None:
    styles = getSampleStyleSheet()
    target = Path(__file__).with_name("lease.pdf")
    doc = SimpleDocTemplate(str(target), pagesize=LETTER, title="Residential Lease Agreement (example)")
    story = [Paragraph("RESIDENTIAL LEASE AGREEMENT", styles["Title"])]
    story.append(Paragraph("A made-up lease for the citepin demo. Not legal advice.", styles["Italic"]))
    story.append(Spacer(1, 12))
    for section in SECTIONS:
        if section is None:
            story.append(PageBreak())
            continue
        title, body = section
        story.append(Paragraph(title, styles["Heading2"]))
        story.append(Paragraph(body, styles["BodyText"]))
    doc.build(story)
    print(target)


if __name__ == "__main__":
    main()
