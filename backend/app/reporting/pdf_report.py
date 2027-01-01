from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from app.reporting.plain_language import beginner_details

RULE_EXPLANATIONS = {
    "image-alt": "Some images do not have text descriptions. Screen reader users may miss what those images communicate.",
    "label": "A form field does not have a programmatic label. Screen readers may not tell users what to enter.",
    "select-name": "A dropdown does not have an accessible name, so assistive technology may not explain what it controls.",
    "button-name": "A button has no accessible name. Assistive technology may announce it without saying what it does.",
    "link-name": "A link has no accessible name, so assistive technology may not explain where it goes.",
    "aria-roles": "An element uses an invalid ARIA role, which can make assistive technology interpret it incorrectly.",
    "heading-order": "The heading levels skip a step, making the page structure harder to follow with a screen reader.",
    "color-contrast": "Some text may not stand out enough from its background to read comfortably.",
    "region": "Some content is outside a named page section, making it harder to navigate by landmarks.",
    "page-has-heading-one": "The page has no level-one heading to identify its main topic.",
}

SEVERITY_COLORS = {"critical": colors.HexColor("#9D2B25"), "high": colors.HexColor("#C34C32"), "medium": colors.HexColor("#A46A11"), "low": colors.HexColor("#496A9D")}


def _p(value: object, style: ParagraphStyle) -> Paragraph:
    text = escape(str(value or "")).replace("\n", "<br/>")
    return Paragraph(text, style)


def _plain_explanation(bug) -> str:
    return beginner_details(bug)["explanation"]


def _steps(bug) -> list[str]:
    steps = [f"Open {bug.page_url}."]
    has_marked_nodes = any(isinstance(log, dict) and log.get("source") == "axe-core" and log.get("nodes") for log in (bug.logs or []))
    if has_marked_nodes:
        steps.append("Check the affected item shown in the attached screenshot.")
    elif bug.screenshot_path:
        steps.append("Compare the attached screenshot with the page to see what Scout observed.")
    else:
        steps.append("Review the details below; Scout could not capture a screenshot for this finding.")
    return steps


def _small_jpeg(path: Path) -> BytesIO:
    from PIL import Image as PILImage
    output = BytesIO()
    with PILImage.open(path) as image:
        image.thumbnail((1500, 1500), PILImage.Resampling.LANCZOS)
        if image.mode != "RGB":
            image = image.convert("RGB")
        image.save(output, format="JPEG", quality=76, optimize=True, progressive=True)
    output.seek(0)
    return output


def generate_pdf(session, bugs: list) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, rightMargin=0.62*inch, leftMargin=0.62*inch, topMargin=0.62*inch, bottomMargin=0.62*inch, title="Website testing report", author="Scout")
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=23, leading=28, textColor=colors.HexColor("#14251F"), alignment=TA_LEFT, spaceAfter=5))
    styles.add(ParagraphStyle(name="Lead", parent=styles["Normal"], fontSize=10, leading=15, textColor=colors.HexColor("#58665F"), spaceAfter=12))
    styles.add(ParagraphStyle(name="Section", parent=styles["Heading2"], fontSize=14, leading=18, textColor=colors.HexColor("#173B30"), spaceBefore=11, spaceAfter=7))
    styles.add(ParagraphStyle(name="Issue", parent=styles["Heading3"], fontSize=12, leading=16, textColor=colors.HexColor("#1B2923"), spaceAfter=5))
    styles.add(ParagraphStyle(name="BodySmall", parent=styles["BodyText"], fontSize=9, leading=13, textColor=colors.HexColor("#2F3934"), spaceAfter=4))
    styles.add(ParagraphStyle(name="Label", parent=styles["BodyText"], fontName="Helvetica-Bold", fontSize=8, leading=11, textColor=colors.HexColor("#4A5B52"), spaceBefore=4, spaceAfter=2))
    styles.add(ParagraphStyle(name="Small", parent=styles["BodyText"], fontSize=8, leading=11, textColor=colors.HexColor("#59645E")))
    story = [_p("Simple website test report", styles["ReportTitle"]), _p("A straightforward summary of what Scout checked and what you can do next.", styles["Lead"])]
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    pages = session.pages or []
    summary = Table([
        ["Website", session.target_url], ["Session status", session.status.title()], ["Pages visited", str(len(pages))], ["Actions performed", str(session.actions_count)], ["Issues recorded", str(len(bugs))], ["Report generated", generated]
    ], colWidths=[1.35*inch, 5.35*inch], hAlign="LEFT")
    summary.setStyle(TableStyle([("BACKGROUND", (0,0), (0,-1), colors.HexColor("#EEF4F0")), ("TEXTCOLOR", (0,0), (0,-1), colors.HexColor("#294B3D")), ("FONTNAME", (0,0), (0,-1), "Helvetica-Bold"), ("FONTNAME", (1,0), (1,-1), "Helvetica"), ("FONTSIZE", (0,0), (-1,-1), 8), ("LEADING", (0,0), (-1,-1), 12), ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#D5E0D9")), ("VALIGN", (0,0), (-1,-1), "TOP"), ("LEFTPADDING", (0,0), (-1,-1), 8), ("RIGHTPADDING", (0,0), (-1,-1), 8), ("TOPPADDING", (0,0), (-1,-1), 6), ("BOTTOMPADDING", (0,0), (-1,-1), 6)]))
    story += [_p("Run summary", styles["Section"]), summary, Spacer(1, 8), _p("Severity is a guide to what to review first. Accessibility findings come from automated checks and should be reviewed in context. Potential issues need a person to confirm them.", styles["Small"]), _p("Findings at a glance", styles["Section"])]
    if bugs:
        overview = Table([[_p("WHAT SCOUT FOUND", styles["Label"]), _p("PRIORITY", styles["Label"])]] + [[_p(f"{i}. {beginner_details(bug)['title']}", styles["Small"]), _p(beginner_details(bug)["priority"], styles["Small"])] for i, bug in enumerate(bugs, 1)], colWidths=[5.8*inch, 0.9*inch], repeatRows=1)
        overview.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), colors.HexColor("#EEF4F0")), ("GRID", (0,0), (-1,-1), 0.35, colors.HexColor("#D5E0D9")), ("VALIGN", (0,0), (-1,-1), "TOP"), ("LEFTPADDING", (0,0), (-1,-1), 6), ("RIGHTPADDING", (0,0), (-1,-1), 6), ("TOPPADDING", (0,0), (-1,-1), 4), ("BOTTOMPADDING", (0,0), (-1,-1), 4)]))
        story.append(overview)
    else:
        story.append(_p("No issues were recorded in this session.", styles["BodySmall"]))
    story.append(_p("Finding details", styles["Section"]))
    for index, bug in enumerate(bugs, 1):
        color = SEVERITY_COLORS.get(bug.severity, colors.HexColor("#496A9D"))
        details = beginner_details(bug)
        heading = Table([[_p(f"{index}. {details['title']}", styles["Issue"]), _p(details["priority"].upper(), ParagraphStyle(name=f"sev{index}", parent=styles["Small"], textColor=color, fontName="Helvetica-Bold", alignment=2))]], colWidths=[5.7*inch, 1.0*inch])
        heading.setStyle(TableStyle([("VALIGN", (0,0), (-1,-1), "TOP"), ("LEFTPADDING", (0,0), (-1,-1), 0), ("RIGHTPADDING", (0,0), (-1,-1), 0), ("BOTTOMPADDING", (0,0), (-1,-1), 2)]))
        block = [heading, _p("What this means", styles["Label"]), _p(_plain_explanation(bug), styles["BodySmall"]), _p("Page checked", styles["Label"]), _p(bug.page_url, styles["Small"]), _p("How to see it", styles["Label"])]
        block += [_p(f"{step_no}. {step}", styles["BodySmall"]) for step_no, step in enumerate(_steps(bug), 1)]
        block += [_p("What to do next", styles["Label"]), _p(details["fix"], styles["BodySmall"])]
        image_path = Path(bug.screenshot_path).resolve() if bug.screenshot_path else None
        root = Path("artifacts").resolve()
        if image_path and root in image_path.parents and image_path.is_file():
            block += [_p("Screenshot", styles["Label"]), Image(_small_jpeg(image_path), width=6.55*inch, height=3.15*inch, kind="proportional")]
        else:
            block.append(_p("Screenshot was not available for this finding.", styles["Small"]))
        story.append(KeepTogether(block))
        if index < len(bugs):
            story.append(Spacer(1, 13))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(colors.HexColor("#D6E0DA")); canvas.line(0.62*inch, 0.45*inch, 7.88*inch, 0.45*inch)
        canvas.setFont("Helvetica", 8); canvas.setFillColor(colors.HexColor("#65746B"))
        canvas.drawString(0.62*inch, 0.28*inch, "Scout | Simple website test report")
        canvas.drawRightString(7.88*inch, 0.28*inch, f"Page {document.page}")
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
