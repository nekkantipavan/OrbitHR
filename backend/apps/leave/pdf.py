"""A one-page leave slip: who asked, for what, and what was decided. Drawn from the saved request."""

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.accounts.models import User

from .models import LeaveRequest

INK, SOFT, LINE = colors.HexColor("#0f172a"), colors.HexColor("#64748b"), colors.HexColor("#e6eaf0")


def _day(d) -> str:
    return d.strftime("%d %b %Y")


def leave_slip_pdf(req: LeaveRequest) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=20 * mm, bottomMargin=18 * mm,
        title="Leave slip", author="OrbitHR",
    )  # fmt: skip
    styles = getSampleStyleSheet()
    person = req.person
    decider = ""
    if req.decided_by_id:
        user = User.objects.filter(pk=req.decided_by_id).first()
        decider = user.username if user else ""
    span = _day(req.start_date) if req.start_date == req.end_date else f"{_day(req.start_date)} to {_day(req.end_date)}"
    rows = [
        ["Employee", f"{person.employee_code} {person.full_name}"],
        ["Leave type", req.leave_type.name],
        ["Dates", span + (" (half day)" if req.half_day else "")],
        ["Working days", str(req.days)],
        ["Reason", req.reason or "-"],
        ["Status", req.get_status_display()],
    ]
    if req.decided_at:
        rows.append(["Decided by", f"{decider or '-'} on {_day(req.decided_at)}"])
    if req.decision_note:
        rows.append(["Note", req.decision_note])
    table = Table(rows, colWidths=[40 * mm, 110 * mm])
    table.setStyle(
        TableStyle(
            [
                ("TEXTCOLOR", (0, 0), (0, -1), SOFT),
                ("TEXTCOLOR", (1, 0), (1, -1), INK),
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    doc.build(
        [
            Paragraph("Leave slip", styles["Title"]),
            Spacer(1, 6 * mm),
            table,
            Spacer(1, 14 * mm),
            Paragraph(
                "Employee signature: ____________________ &nbsp;&nbsp;&nbsp; Approved by: ____________________",
                styles["Normal"],
            ),
        ]
    )
    return buffer.getvalue()
