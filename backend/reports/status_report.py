"""Executive program status PDF — generated with ReportLab (pure Python, no
system deps), seeded from the live Cockpit and the most-recent promoted runs.
"""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
)
from sqlalchemy.orm import Session

from cockpit.models import KpiSnapshot, Milestone, PipelineRun, Risk
from seed_loader import get_program_meta

logger = logging.getLogger("neupro.reports.status_report")

# Theme colours — keep close to the app's dark theme but document-friendly.
HEX_PRIMARY = colors.HexColor("#1e3a8a")
HEX_ACCENT = colors.HexColor("#5b8cff")
HEX_OK = colors.HexColor("#2f8f60")
HEX_WARN = colors.HexColor("#c9722a")
HEX_DANGER = colors.HexColor("#c5384c")
HEX_BG_HEAD = colors.HexColor("#1f2937")
HEX_BG_ALT = colors.HexColor("#f3f4f6")
HEX_BORDER = colors.HexColor("#d1d5db")

STATUS_COLOR = {
    "done": HEX_OK,
    "in_progress": HEX_ACCENT,
    "at_risk": HEX_WARN,
    "blocked": HEX_DANGER,
    "not_started": colors.gray,
}


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "Title", parent=base["Title"],
            fontName="Helvetica-Bold", fontSize=22, leading=26,
            textColor=HEX_PRIMARY, spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "SubTitle", parent=base["Normal"],
            fontName="Helvetica", fontSize=10,
            textColor=colors.gray, spaceAfter=18,
        ),
        "h2": ParagraphStyle(
            "H2", parent=base["Heading2"],
            fontName="Helvetica-Bold", fontSize=14,
            textColor=HEX_PRIMARY, spaceBefore=18, spaceAfter=8,
        ),
        "body": ParagraphStyle(
            "Body", parent=base["BodyText"],
            fontName="Helvetica", fontSize=10, leading=14, spaceAfter=8,
        ),
        "ai_body": ParagraphStyle(
            "AIBody", parent=base["BodyText"],
            fontName="Helvetica", fontSize=9.5, leading=13.5,
            textColor=colors.HexColor("#374151"), spaceAfter=4,
        ),
        "small": ParagraphStyle(
            "Small", parent=base["Normal"],
            fontName="Helvetica", fontSize=8.5, leading=11,
            textColor=colors.gray,
        ),
    }


def _kpi_table(kpi: KpiSnapshot | None, summary: dict, styles) -> Table:
    if kpi is None:
        kpi_rows = [["No KPI snapshot available", ""]]
    else:
        kpi_rows = [
            ["Schedule variance", f"{kpi.schedule_variance_pct:.1f}%"],
            ["Milestones done", str(summary["done"])],
            ["Milestones in progress", str(summary["in_progress"])],
            ["Milestones at risk", str(summary["at_risk"])],
            ["Open risks", str(kpi.open_risks)],
            ["High-severity risks", str(kpi.high_severity_risks)],
            ["Verification coverage",
             f"{kpi.verification_coverage_pct:.0f}%" if kpi.verification_coverage_pct is not None else "—"],
            ["Customer satisfaction",
             f"{kpi.customer_sat_score:.1f} / 10" if kpi.customer_sat_score is not None else "—"],
            ["Avg INT8 output fidelity (from runs)",
             f"{kpi.avg_output_fidelity:.3f}" if kpi.avg_output_fidelity is not None else "—"],
            ["Avg modeled NPU utilization (from runs)",
             f"{kpi.avg_npu_utilization * 100:.1f}%" if kpi.avg_npu_utilization is not None else "—"],
        ]
    t = Table(kpi_rows, colWidths=[3.0 * inch, 2.0 * inch])
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9.5),
        ("FONT", (1, 0), (1, -1), "Helvetica-Bold", 10),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#374151")),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, HEX_BG_ALT]),
        ("BOX", (0, 0), (-1, -1), 0.5, HEX_BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, HEX_BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def _milestone_table(milestones: list[Milestone]) -> Table:
    rows = [["#", "Discipline", "Milestone", "Owner", "Status", "%", "End"]]
    for i, m in enumerate(milestones, 1):
        rows.append([
            str(i),
            m.discipline.key if m.discipline else "—",
            m.name[:60],
            (m.owner or "")[:18],
            m.status,
            f"{m.percent_complete}%",
            m.end_date.isoformat(),
        ])
    t = Table(rows, colWidths=[0.3 * inch, 0.85 * inch, 2.6 * inch, 1.0 * inch, 0.85 * inch, 0.45 * inch, 0.85 * inch])
    style = [
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 8),
        ("BACKGROUND", (0, 0), (-1, 0), HEX_BG_HEAD),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.5, HEX_BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, HEX_BORDER),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, HEX_BG_ALT]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for i, m in enumerate(milestones, 1):
        c = STATUS_COLOR.get(m.status, colors.black)
        style.append(("TEXTCOLOR", (4, i), (4, i), c))
        style.append(("FONT", (4, i), (4, i), "Helvetica-Bold", 8))
    t.setStyle(TableStyle(style))
    return t


def _risk_table(risks: list[Risk]) -> Table:
    rows = [["Risk", "Discipline", "L", "I", "Sev", "Status", "Owner"]]
    for r in risks:
        rows.append([
            r.title[:75],
            (r.discipline.key if r.discipline else "—"),
            str(r.likelihood), str(r.impact), str(r.severity),
            r.status,
            (r.owner or "")[:18],
        ])
    t = Table(rows, colWidths=[3.4 * inch, 0.8 * inch, 0.3 * inch, 0.3 * inch, 0.45 * inch, 0.85 * inch, 0.95 * inch])
    style = [
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 8),
        ("BACKGROUND", (0, 0), (-1, 0), HEX_BG_HEAD),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.5, HEX_BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, HEX_BORDER),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, HEX_BG_ALT]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for i, r in enumerate(risks, 1):
        if r.severity >= 16: c = HEX_DANGER
        elif r.severity >= 12: c = HEX_WARN
        elif r.severity >= 8: c = colors.HexColor("#a96a14")
        else: c = HEX_OK
        style.append(("TEXTCOLOR", (4, i), (4, i), c))
        style.append(("FONT", (4, i), (4, i), "Helvetica-Bold", 9))
    t.setStyle(TableStyle(style))
    return t


def _runs_table(runs: list[PipelineRun]) -> Table:
    if not runs:
        return Paragraph(
            "No pipeline runs have been promoted yet — quality KPIs above use the most "
            "recent program snapshot.",
            ParagraphStyle("info", fontName="Helvetica-Oblique", fontSize=9.5,
                           textColor=colors.gray),
        )
    rows = [["Model", "NPU profile", "FP32 µs", "INT8 µs", "Speedup", "Util %", "Cosine sim"]]
    for r in runs:
        rows.append([
            r.model_name,
            r.npu_profile_name,
            f"{r.total_latency_us_fp32:.0f}",
            f"{r.total_latency_us_int8:.0f}",
            f"{r.speedup_int8_vs_fp32:.2f}×",
            f"{r.avg_utilization_int8 * 100:.1f}",
            f"{r.output_cosine_similarity:.3f}",
        ])
    t = Table(rows, colWidths=[1.3*inch, 1.4*inch, 0.7*inch, 0.7*inch, 0.7*inch, 0.6*inch, 0.85*inch])
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5),
        ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), HEX_BG_HEAD),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.5, HEX_BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.25, HEX_BORDER),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, HEX_BG_ALT]),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return t


def _md_to_paragraphs(md: str, style) -> list:
    """Very lightweight markdown -> reportlab paragraphs (handles ## and bullets)."""
    out = []
    for raw_line in md.splitlines():
        line = raw_line.rstrip()
        if not line:
            out.append(Spacer(1, 4))
            continue
        if line.startswith("## "):
            out.append(Paragraph(
                f"<b>{line[3:].strip()}</b>",
                ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=11,
                               textColor=HEX_PRIMARY, spaceBefore=8, spaceAfter=4),
            ))
        elif line.startswith("# "):
            out.append(Paragraph(
                f"<b>{line[2:].strip()}</b>",
                ParagraphStyle("h0", fontName="Helvetica-Bold", fontSize=12,
                               textColor=HEX_PRIMARY, spaceBefore=10, spaceAfter=4),
            ))
        elif line.lstrip().startswith(("- ", "* ")):
            text = line.lstrip()[2:]
            out.append(Paragraph(f"• {text}", style))
        else:
            # bold **x**
            text = line.replace("**", "<b>", 1)
            if "**" in text:
                text = text.replace("**", "</b>", 1)
            out.append(Paragraph(text, style))
    return out


def build_status_report(
    db: Session, output_path: str | Path, ai_narrative: str | None = None,
) -> Path:
    """Build the executive status report PDF and return the path."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    meta = get_program_meta()
    milestones = (
        db.query(Milestone)
        .order_by(Milestone.start_date)
        .all()
    )
    risks = (
        db.query(Risk)
        .filter(Risk.status != "closed")
        .order_by((Risk.likelihood * Risk.impact).desc())
        .all()
    )
    runs = (
        db.query(PipelineRun)
        .filter(PipelineRun.promoted == True)  # noqa: E712
        .order_by(PipelineRun.created_at.desc())
        .limit(5).all()
    )
    kpi = db.query(KpiSnapshot).order_by(KpiSnapshot.snapshot_date.desc()).first()

    summary = {
        "done": sum(1 for m in milestones if m.status == "done"),
        "in_progress": sum(1 for m in milestones if m.status == "in_progress"),
        "at_risk": sum(1 for m in milestones if m.status == "at_risk"),
        "blocked": sum(1 for m in milestones if m.status == "blocked"),
    }

    styles = _styles()
    doc = SimpleDocTemplate(
        str(output_path), pagesize=LETTER,
        leftMargin=0.6 * inch, rightMargin=0.6 * inch,
        topMargin=0.55 * inch, bottomMargin=0.55 * inch,
        title="Executive Program Status Report",
    )

    story: list = []
    story.append(Paragraph(meta["name"], styles["title"]))
    story.append(Paragraph(
        f"Executive Program Status Report &mdash; generated "
        f"{datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')} &middot; "
        f"target {meta['target_date']}",
        styles["subtitle"],
    ))

    story.append(Paragraph("Headline KPIs", styles["h2"]))
    story.append(_kpi_table(kpi, summary, styles))

    story.append(Paragraph("Milestone Status", styles["h2"]))
    story.append(_milestone_table(milestones))

    story.append(PageBreak())
    story.append(Paragraph("Open Risks (severity-sorted)", styles["h2"]))
    story.append(_risk_table(risks))

    story.append(Paragraph("Recent Promoted Pipeline Runs", styles["h2"]))
    story.append(_runs_table(runs))

    if ai_narrative:
        story.append(PageBreak())
        story.append(Paragraph("AI Program Risk Analyst", styles["h2"]))
        story.extend(_md_to_paragraphs(ai_narrative, styles["ai_body"]))

    story.append(Spacer(1, 18))
    story.append(Paragraph(
        "Quality KPIs (output fidelity, NPU utilization) are derived from real Deployment "
        "Lab pipeline runs promoted into the Cockpit. NPU latency / utilization numbers come "
        "from a transparent analytical cost model documented in COST_MODEL.md.",
        styles["small"],
    ))

    doc.build(story)
    logger.info("status report written: %s", output_path)
    return output_path
