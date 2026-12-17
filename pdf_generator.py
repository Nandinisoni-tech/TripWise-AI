from io import BytesIO
from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


# Theme

SEA_GREEN = colors.HexColor("#009E87")
DARK_TEAL = colors.HexColor("#007C89")
LIGHT_GREEN = colors.HexColor("#E1F5EE")
BORDER = colors.HexColor("#C4E3E4")
TEXT = colors.HexColor("#123047")
MUTED = colors.HexColor("#476579")
RED = colors.HexColor("#DC2626")

PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 18 * mm

EXPENSE_LABELS = {
    "accommodation": "Accommodation",
    "food": "Food",
    "local_transportation": "Local Transportation",
    "sightseeing_and_activities": "Sightseeing and Activities",
}

PERIODS = {
    "morning": "Morning",
    "afternoon": "Afternoon",
    "evening": "Evening",
}


def _inr(amount):
    # Standard PDF fonts do not include the rupee symbol.
    return f"INR {amount:,.2f}"


def _text(value):
    return escape(str(value))


# Page decorations with "Page X of Y"

class _NumberedCanvas(canvas.Canvas):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_pages = []

    def showPage(self):
        self._saved_pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved_pages)
        for page in self._saved_pages:
            self.__dict__.update(page)
            self._draw_decorations(total)
            super().showPage()
        super().save()

    def _draw_decorations(self, total):
        # Header band
        self.setFillColor(SEA_GREEN)
        self.rect(0, PAGE_HEIGHT - 14 * mm, PAGE_WIDTH, 14 * mm, stroke=0, fill=1)
        self.setFillColor(colors.white)
        self.setFont("Helvetica-Bold", 11)
        self.drawString(MARGIN, PAGE_HEIGHT - 9 * mm, "AI Travel Planner")
        self.setFont("Helvetica", 9)
        self.drawRightString(
            PAGE_WIDTH - MARGIN, PAGE_HEIGHT - 9 * mm, "Plan your perfect journey"
        )

        # Footer
        self.setStrokeColor(BORDER)
        self.setLineWidth(0.6)
        self.line(MARGIN, 14 * mm, PAGE_WIDTH - MARGIN, 14 * mm)
        self.setFillColor(MUTED)
        self.setFont("Helvetica", 8)
        self.drawString(
            MARGIN, 9 * mm, f"Generated on {date.today().strftime('%d %b %Y')}"
        )
        self.drawRightString(
            PAGE_WIDTH - MARGIN, 9 * mm, f"Page {self._pageNumber} of {total}"
        )


def _styles():

    base = getSampleStyleSheet()

    return {
        "title": ParagraphStyle(
            "Title", parent=base["Title"], fontName="Helvetica-Bold",
            fontSize=24, leading=30, textColor=DARK_TEAL, alignment=TA_CENTER,
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "Subtitle", parent=base["Normal"], fontSize=11, leading=14,
            textColor=MUTED, alignment=TA_CENTER, spaceAfter=14,
        ),
        "h2": ParagraphStyle(
            "H2", parent=base["Heading2"], fontName="Helvetica-Bold",
            fontSize=15, leading=19, textColor=DARK_TEAL,
            spaceBefore=14, spaceAfter=8,
        ),
        "body": ParagraphStyle(
            "Body", parent=base["Normal"], fontSize=10, leading=15,
            textColor=TEXT,
        ),
        "cell": ParagraphStyle(
            "Cell", parent=base["Normal"], fontSize=9.5, leading=13,
            textColor=TEXT,
        ),
        "cell_bold": ParagraphStyle(
            "CellBold", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=9.5, leading=13, textColor=TEXT,
        ),
        "day": ParagraphStyle(
            "Day", parent=base["Normal"], fontName="Helvetica-Bold",
            fontSize=11.5, leading=15, textColor=colors.white,
        ),
        "small": ParagraphStyle(
            "Small", parent=base["Normal"], fontSize=8.5, leading=12,
            textColor=MUTED,
        ),
    }


def _details_table(travel_plan, days, interests, budget, s):

    rows = [
        ("Destination", travel_plan["destination"]),
        ("Trip Duration", f"{days} Day{'s' if days != 1 else ''}"),
        ("Travelers", "Solo Traveler"),
        ("Travel Interests", ", ".join(interests)),
        ("Total Budget", _inr(budget)),
    ]

    data = [
        [Paragraph(_text(k), s["cell_bold"]), Paragraph(_text(v), s["cell"])]
        for k, v in rows
    ]

    table = Table(data, colWidths=[45 * mm, None])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_GREEN),
        ("BOX", (0, 0), (-1, -1), 0.8, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def _day_block(day, s):

    data = [[
        Paragraph(f"Day {day['day']} - {_text(day['title'])}", s["day"]),
        "",
    ]]

    for period, label in PERIODS.items():
        activities = "<br/><br/>".join(
            f"<b>{_text(a['place'])}</b><br/>{_text(a['description'])}"
            for a in day[period]
        )
        data.append([
            Paragraph(label, s["cell_bold"]),
            Paragraph(activities, s["cell"]),
        ])

    table = Table(data, colWidths=[30 * mm, None])
    table.setStyle(TableStyle([
        ("SPAN", (0, 0), (-1, 0)),
        ("BACKGROUND", (0, 0), (-1, 0), SEA_GREEN),
        ("BACKGROUND", (0, 1), (0, -1), LIGHT_GREEN),
        ("BOX", (0, 0), (-1, -1), 0.8, BORDER),
        ("INNERGRID", (0, 1), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def _budget_tables(travel_plan, summary, s):

    expense_rows = [[
        Paragraph("Expense Category", s["day"]),
        Paragraph("Estimated Cost", s["day"]),
    ]]
    for key, label in EXPENSE_LABELS.items():
        expense_rows.append([
            Paragraph(label, s["cell"]),
            Paragraph(_inr(travel_plan["budget"][key]), s["cell"]),
        ])
    expense_rows.append([
        Paragraph("Total Estimated Expenses", s["cell_bold"]),
        Paragraph(_inr(summary["total_expenses"]), s["cell_bold"]),
    ])

    expenses = Table(expense_rows, colWidths=[None, 55 * mm])
    expenses.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), SEA_GREEN),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, LIGHT_GREEN]),
        ("LINEABOVE", (0, -1), (-1, -1), 1.2, DARK_TEAL),
        ("BOX", (0, 0), (-1, -1), 0.8, BORDER),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))

    within = summary["budget_status"] == "Within Budget"
    status_color = SEA_GREEN if within else RED
    remaining_label = "Remaining Budget" if within else "Over Budget By"

    metrics = [
        ("Total Budget", _inr(summary["total_budget"])),
        ("Estimated Expenses", _inr(summary["total_expenses"])),
        (remaining_label, _inr(abs(summary["remaining_budget"]))),
        ("Budget Utilization", f"{summary['budget_utilization']:.2f}%"),
    ]

    value_style = ParagraphStyle(
        "Metric", parent=s["cell_bold"], fontSize=12, leading=16,
        textColor=DARK_TEAL,
    )

    cards = Table(
        [
            [Paragraph(label, s["small"]) for label, _ in metrics],
            [Paragraph(value, value_style) for _, value in metrics],
        ],
        colWidths=[(PAGE_WIDTH - 2 * MARGIN) / 4] * 4,
    )
    cards.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.white),
        ("LINEABOVE", (0, 0), (-1, 0), 3, SEA_GREEN),
        ("BOX", (0, 0), (-1, -1), 0.8, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("TEXTCOLOR", (0, 1), (-1, 1), status_color),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))

    status = Paragraph(
        f"<font color='{status_color.hexval().replace('0x', '#')}'><b>"
        + (
            "Your estimated expenses are within your budget."
            if within
            else "Your estimated expenses exceed your budget by "
            f"{_inr(abs(summary['remaining_budget']))}."
        )
        + "</b></font>",
        s["body"],
    )

    return cards, status, expenses


def generate_pdf(
    travel_plan,
    budget_summary,
    days,
    interests,
    budget,
    plan_label="Your personalized AI-generated travel plan"
):
    """Build a themed PDF of the travel plan and return it as bytes."""

    buffer = BytesIO()
    s = _styles()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=24 * mm,
        bottomMargin=22 * mm,
        title=f"Travel Plan - {travel_plan['destination']}",
        author="AI Travel Planner",
    )

    story = [
        Paragraph(f"Explore {_text(travel_plan['destination'])}", s["title"]),
        Paragraph(_text(plan_label), s["subtitle"]),
        _details_table(travel_plan, days, interests, budget, s),
        Paragraph("Trip Summary", s["h2"]),
        Paragraph(_text(travel_plan["trip_summary"]), s["body"]),
        Paragraph("Day-wise Itinerary", s["h2"]),
    ]

    for day in travel_plan["itinerary"]:
        story.append(KeepTogether([_day_block(day, s), Spacer(1, 8)]))

    cards, status, expenses = _budget_tables(travel_plan, budget_summary, s)

    story.append(KeepTogether([
        Paragraph("Budget Analysis", s["h2"]),
        cards,
        Spacer(1, 8),
        status,
        Spacer(1, 10),
        expenses,
    ]))

    story += [
        Paragraph("Travel Disclaimer", s["h2"]),
        Paragraph(_text(travel_plan["disclaimer"]), s["small"]),
    ]

    doc.build(story, canvasmaker=_NumberedCanvas)

    return buffer.getvalue()
