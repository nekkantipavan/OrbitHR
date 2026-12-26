"""Payslip PDFs, drawn from a saved payslip (its lines and snapshot), never recalculated.

Helvetica has no rupee sign, so amounts are written "Rs." with Indian digit grouping (12,34,567).
"""

from datetime import date
from decimal import Decimal
from io import BytesIO

from django.db.models import Q
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.people.models import Employment

from .models import Payslip

MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]  # fmt: skip
ONES = (
    "Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen Sixteen "
    "Seventeen Eighteen Nineteen"
).split()
TENS = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()
INK, SOFT, LINE, WASH = (
    colors.HexColor("#0f172a"),
    colors.HexColor("#64748b"),
    colors.HexColor("#e6eaf0"),
    colors.HexColor("#f6f8fb"),
)


def indian(amount) -> str:
    """12345678.5 -> '1,23,45,678.50'. Whole rupees drop the paise."""
    value = Decimal(amount).quantize(Decimal("0.01"))
    whole, paise = divmod(int(value * 100), 100)
    digits = str(whole)
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    text = ",".join([*groups, tail]) if groups else tail
    return f"{text}.{paise:02d}" if paise else text


def _below_hundred(n: int) -> str:
    if n < 20:
        return ONES[n]
    return TENS[n // 10] + (f" {ONES[n % 10]}" if n % 10 else "")


def words(amount) -> str:
    """Whole rupees in words, Indian style: 'Rupees Twelve Thousand Three Hundred Only'."""
    n = int(Decimal(amount).quantize(Decimal("1")))
    if n == 0:
        return "Rupees Zero Only"
    parts = []
    for size, name in ((10_000_000, "Crore"), (100_000, "Lakh"), (1000, "Thousand")):
        if n >= size:
            parts.append(f"{_below_hundred(n // size)} {name}")
            n %= size
    if n >= 100:
        parts.append(f"{ONES[n // 100]} Hundred")
        n %= 100
    if n:
        parts.append(_below_hundred(n))
    return "Rupees " + " ".join(parts) + " Only"


def _job(slip: Payslip):
    year, month = slip.run.year, slip.run.month
    last = date(year + (month == 12), month % 12 + 1, 1)
    return (
        Employment.objects.filter(person=slip.person, valid_from__lt=last)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=date(year, month, 1)))
        .select_related("designation", "org_unit")
        .order_by("-valid_from")
        .first()
    )


def _story(slip: Payslip, styles) -> list:
    run, person = slip.run, slip.person
    job = _job(slip)
    small = ParagraphStyle("small", parent=styles["Normal"], fontSize=8.5, textColor=SOFT, leading=11)
    title = ParagraphStyle("title", parent=styles["Title"], fontSize=17, textColor=INK, alignment=0, spaceAfter=2)

    earnings = [x for x in slip.lines.all() if x.kind == "earning"]
    deductions = [x for x in slip.lines.all() if x.kind == "deduction"]
    out = [
        Paragraph(slip.tenant.name, title),
        Paragraph(f"Payslip for {MONTHS[run.month - 1]} {run.year}, {run.plant.name}", small),
        Spacer(1, 6 * mm),
    ]
    designation = job.designation.name if job else ""
    department = job.org_unit.name if job and job.org_unit else ""
    facts = [
        ["Employee", person.full_name, "Employee code", person.employee_code],
        ["Designation", designation, "Department", department],
        ["Paid days", f"{slip.paid_days:.1f} of {slip.days_in_month}", "Unpaid days", f"{slip.lop_days:.1f}"],
    ]  # fmt: skip
    t = Table(facts, colWidths=[28 * mm, 55 * mm, 32 * mm, 55 * mm])
    t.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("TEXTCOLOR", (0, 0), (0, -1), SOFT),
                ("TEXTCOLOR", (2, 0), (2, -1), SOFT),
                ("TEXTCOLOR", (1, 0), (1, -1), INK),
                ("TEXTCOLOR", (3, 0), (3, -1), INK),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("BOX", (0, 0), (-1, -1), 0.6, LINE),
                ("BACKGROUND", (0, 0), (-1, -1), WASH),
            ]
        )
    )
    out += [t, Spacer(1, 6 * mm)]

    rows = [["Earnings", "Amount (Rs.)", "Deductions", "Amount (Rs.)"]]
    for i in range(max(len(earnings), len(deductions))):
        e = earnings[i] if i < len(earnings) else None
        d = deductions[i] if i < len(deductions) else None
        rows.append(
            [e.name if e else "", indian(e.amount) if e else "", d.name if d else "", indian(d.amount) if d else ""]
        )
    rows.append(["Gross earnings", indian(slip.gross), "Total deductions", indian(slip.deductions)])
    last = len(rows) - 1
    t = Table(rows, colWidths=[52 * mm, 33 * mm, 52 * mm, 33 * mm], repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, last), (-1, last), "Helvetica-Bold"),
                ("BACKGROUND", (0, 0), (-1, 0), WASH),
                ("TEXTCOLOR", (0, 0), (-1, 0), SOFT),
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("ALIGN", (3, 0), (3, -1), "RIGHT"),
                ("LINEBELOW", (0, 0), (-1, -2), 0.4, LINE),
                ("LINEABOVE", (0, last), (-1, last), 0.8, INK),
                ("BOX", (0, 0), (-1, -1), 0.6, LINE),
                ("LINEAFTER", (1, 0), (1, -1), 0.4, LINE),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    out += [t, Spacer(1, 6 * mm)]

    net = Table([[f"Net pay   Rs. {indian(slip.net)}"], [words(slip.net)]], colWidths=[170 * mm])
    net.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (0, 0), 13),
                ("FONTSIZE", (0, 1), (0, 1), 9),
                ("TEXTCOLOR", (0, 1), (0, 1), SOFT),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#e7f6ec")),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    out += [net, Spacer(1, 8 * mm), Paragraph("This is a computer-generated payslip and needs no signature.", small)]
    return out


def payslip_pdf(slips: list[Payslip]) -> bytes:
    """One page per payslip, in the order given."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=18 * mm,
        title="Payslip", author="OrbitHR",
    )  # fmt: skip
    styles = getSampleStyleSheet()
    story: list = []
    for i, slip in enumerate(slips):
        if i:
            story.append(PageBreak())
        story += _story(slip, styles)
    doc.build(story)
    return buffer.getvalue()
