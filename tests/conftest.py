"""Shared fixtures: small PDFs drawn with reportlab, so tests need no binary files."""

from __future__ import annotations

from pathlib import Path

import pytest
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

LEASE = [
    [
        "RESIDENTIAL LEASE AGREEMENT",
        "1. Rent. The Tenant shall pay a monthly rent of $1,500.00 on the",
        "first day of each month. A late fee of 5% applies after the fifth day.",
        "2. Deposit. The Tenant shall pay a security deposit equal to two",
        "months of rent before moving in.",
    ],
    [
        "3. Termination. Either party may terminate this agreement with",
        "sixty (60) days of written notice to the other party.",
        "4. Pets. No pets are allowed without the written con-",
        "sent of the Landlord.",
    ],
    [
        "5. Repairs. The Landlord is responsible for repairs to the heating",
        "system, plumbing and roof. The Tenant pays for damage caused by",
        "guests. Información en español: el depósito se devuelve en 30 días.",
    ],
]


def make_pdf(path: Path, pages: list[list[str]]) -> Path:
    pdf = canvas.Canvas(str(path), pagesize=LETTER)
    for lines in pages:
        y = 720
        for line in lines:
            pdf.setFont("Helvetica", 11)
            pdf.drawString(72, y, line)
            y -= 16
        pdf.showPage()
    pdf.save()
    return path


@pytest.fixture
def lease_pdf(tmp_path: Path) -> Path:
    return make_pdf(tmp_path / "lease.pdf", LEASE)


@pytest.fixture
def pdf_factory(tmp_path: Path):
    def factory(pages: list[list[str]], name: str = "doc.pdf") -> Path:
        return make_pdf(tmp_path / name, pages)

    return factory
