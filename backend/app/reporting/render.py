"""Render the report document as Markdown (text) or PDF (ReportLab)."""
import io
from xml.sax.saxutils import escape


def to_markdown(report: dict) -> str:
    out = [f"# {report['title']}", "", f"_Generated {report['generated_at'][:19].replace('T', ' ')} UTC_", ""]
    for sec in report["sections"]:
        out += [f"## {sec['title']}", ""]
        for kind, content in sec["blocks"]:
            if kind == "p":
                out += [content, ""]
            elif kind == "bullets":
                out += [f"- {b}" for b in content] + [""]
            elif kind == "table":
                head, *rows = content
                out.append("| " + " | ".join(h.replace("|", "/") for h in head) + " |")
                out.append("|" + "---|" * len(head))
                out += ["| " + " | ".join(c.replace("|", "/") for c in r) + " |" for r in rows]
                out.append("")
    return "\n".join(out).rstrip() + "\n"


def to_pdf(report: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9.5, leading=13)
    cell = ParagraphStyle("cell", parent=body, fontSize=8, leading=10)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm,
                            bottomMargin=1.6 * cm, title=report["title"])
    flow = [Paragraph(escape(report["title"]), styles["Title"]),
            Paragraph(escape("Generated " + report["generated_at"][:19].replace("T", " ") + " UTC"), body), Spacer(1, 8)]
    for sec in report["sections"]:
        flow.append(Paragraph(escape(sec["title"]), styles["Heading2"]))
        for kind, content in sec["blocks"]:
            if kind == "p":
                flow.append(Paragraph(escape(content), body))
            elif kind == "bullets":
                flow.append(ListFlowable([ListItem(Paragraph(escape(b), body)) for b in content], bulletType="bullet", leftIndent=14))
            elif kind == "table":
                data = [[Paragraph(escape(c), cell) for c in row] for row in content]
                t = Table(data, repeatRows=1)
                t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E3E7E1")),
                                       ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#9AA39A")),
                                       ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                flow.append(t)
            flow.append(Spacer(1, 5))
    doc.build(flow)
    return buf.getvalue()
