"""
Backend ReportLab PDF Generation Service for AETHERIS.
Generates clean, paginated, Unicode-safe PDFs directly from saved MongoDB Atlas documents:
  - Feasibility Analysis Report
  - Academic Scope Definition Report
  - Project Synopsis
  - Project Methodology
  - Project Progress Report

Never calls Gemini during PDF generation; reads strictly from already-persisted records
and enforces strict student ownership verification before returning PDF bytes.
"""

import io
import os
import re
from datetime import datetime
from typing import Tuple, Dict, Any, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
)
from xml.sax.saxutils import escape

from repositories.feasibility_repository import FeasibilityRepository
from repositories.scope_repository import ScopeRepository
from repositories.report_repository import ReportRepository
from repositories.user_repository import UserRepository
from repositories.project_repository import ProjectRepository
from services.mongodb_service import get_mongo_db


def sanitize_filename(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", (name or "aetheris_report").strip())
    clean = clean.strip("._") or "aetheris_report"
    if not clean.lower().endswith(".pdf"):
        clean += ".pdf"
    return clean[:120]


def _clean_text(text: Any) -> str:
    """Normalizes tricky Unicode glyphs cleanly for standard PDF fonts & escapes XML."""
    s = str(text if text is not None else "")
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2192": "->",
        "\u2713": "[OK]",
        "\u2715": "[X]",
        "\u2265": ">=",
        "\u2264": "<=",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    # Remove unsupported control characters while keeping readable international Latin/punctuation
    s = "".join(ch if (ord(ch) >= 32 or ch in "\n\r\t") else " " for ch in s)
    return escape(s).replace("\n", "<br/>")


class _NumberedCanvas(canvas.Canvas):
    """Canvas adding consistent header rule and Page X of Y footer."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_footer(num_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, page_count: int):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748B"))
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.line(0.65 * inch, 0.55 * inch, letter[0] - 0.65 * inch, 0.55 * inch)
        self.drawString(0.65 * inch, 0.38 * inch, "AETHERIS Academic Mentorship OS  |  MongoDB Verified Record")
        self.drawRightString(letter[0] - 0.65 * inch, 0.38 * inch, f"Page {self._pageNumber} of {page_count}")
        self.restoreState()


def _styles():
    base = getSampleStyleSheet()
    return {
        "brand": ParagraphStyle(
            "AetherisBrand",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            textColor=colors.HexColor("#0284C7"),
            spaceAfter=2,
        ),
        "title": ParagraphStyle(
            "ReportTitle",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=17,
            leading=21,
            textColor=colors.HexColor("#0F172A"),
            spaceAfter=6,
        ),
        "h2": ParagraphStyle(
            "SectionHeading",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=16,
            textColor=colors.HexColor("#0369A1"),
            spaceBefore=12,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "BodyText",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13.5,
            textColor=colors.HexColor("#1E293B"),
            spaceAfter=5,
        ),
        "bullet": ParagraphStyle(
            "BulletItem",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=9.5,
            leading=13,
            leftIndent=14,
            textColor=colors.HexColor("#1E293B"),
            spaceAfter=3,
        ),
        "meta": ParagraphStyle(
            "MetaText",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=12,
            textColor=colors.HexColor("#334155"),
        ),
    }


def _render_pdf(
    report_title: str,
    project_title: str,
    student_name: str,
    generated_at: str,
    version: Any,
    meta_rows: List[Tuple[str, str]],
    blocks: List[Dict[str, Any]],
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.75 * inch,
        title=report_title,
        author="AETHERIS",
    )
    st = _styles()
    story = [
        Paragraph("AETHERIS  |  AI-POWERED PROJECT MANAGEMENT &amp; MENTORSHIP SYSTEM", st["brand"]),
        Paragraph(_clean_text(report_title), st["title"]),
        HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#0284C7"), spaceAfter=8),
    ]

    header_data = [
        [Paragraph("<b>Project Title</b>", st["meta"]), Paragraph(_clean_text(project_title), st["meta"]),
         Paragraph("<b>Version</b>", st["meta"]), Paragraph(_clean_text(f"v{version}"), st["meta"])],
        [Paragraph("<b>Student Lead</b>", st["meta"]), Paragraph(_clean_text(student_name), st["meta"]),
         Paragraph("<b>Generated On</b>", st["meta"]), Paragraph(_clean_text(str(generated_at)[:19].replace("T", " ")), st["meta"])],
    ]
    for label, val in meta_rows:
        header_data.append([
            Paragraph(f"<b>{_clean_text(label)}</b>", st["meta"]),
            Paragraph(_clean_text(val), st["meta"]),
            Paragraph("", st["meta"]),
            Paragraph("", st["meta"]),
        ])

    meta_table = Table(header_data, colWidths=[1.15 * inch, 3.05 * inch, 1.0 * inch, 2.0 * inch])
    meta_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#CBD5E1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E2E8F0")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 10))

    for blk in blocks:
        kind = blk.get("type", "text")
        heading = blk.get("heading")
        if heading:
            story.append(Paragraph(_clean_text(heading), st["h2"]))

        if kind == "text":
            story.append(Paragraph(_clean_text(blk.get("content") or "Not specified."), st["body"]))
        elif kind == "list":
            items = blk.get("items") or []
            if not items:
                story.append(Paragraph("None recorded.", st["body"]))
            else:
                for it in items:
                    story.append(Paragraph(f"*  {_clean_text(it)}", st["bullet"]))
        elif kind == "table":
            rows = blk.get("rows") or []
            col_widths = blk.get("col_widths")
            if rows:
                formatted_rows = []
                for r_idx, row in enumerate(rows):
                    style_use = st["meta"] if r_idx == 0 else st["body"]
                    formatted_rows.append([
                        Paragraph(f"<b>{_clean_text(c)}</b>" if r_idx == 0 else _clean_text(c), style_use)
                        for c in row
                    ])
                tbl = Table(formatted_rows, colWidths=col_widths, repeatRows=1)
                tbl.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E0F2FE")),
                    ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#94A3B8")),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]))
                story.append(tbl)
                story.append(Spacer(1, 6))

    doc.build(story, canvasmaker=_NumberedCanvas)
    return buf.getvalue()


def build_report_pdf_by_type_and_id(
    report_type: str, report_id: str, student_id: str, db=None
) -> Tuple[bytes, str]:
    """
    Loads an already-persisted report from MongoDB Atlas, verifies ownership by student_id,
    and renders a complete multi-section PDF document using ReportLab.
    """
    database = db if db is not None else get_mongo_db()
    if database is None:
        raise ConnectionError("MongoDB Atlas unavailable.")

    user_doc = UserRepository(db=database).find_by_id(student_id) or {}
    student_name = user_doc.get("name") or "Student Researcher"
    r_type = (report_type or "").strip().lower()

    # 1. Feasibility Analysis PDF
    if r_type == "feasibility":
        doc = FeasibilityRepository(db=database).get_report_by_id(report_id)
        if not doc:
            raise FileNotFoundError("Feasibility report not found.")
        if str(doc.get("student_id")) != str(student_id):
            raise PermissionError("Unauthorized access to feasibility report.")

        rep = doc.get("feasibility_report") or {}
        cat_scores = rep.get("category_scores") or {}
        cat_exps = rep.get("category_explanations") or {}

        rows = [["Evaluation Category", "Score (/10)", "Reasoning"]]
        for key, label in [
            ("technical_feasibility", "Technical Feasibility (30%)"),
            ("skill_alignment", "Skill Alignment (25%)"),
            ("timeline_feasibility", "Timeline Feasibility (25%)"),
            ("resource_availability", "Resource Availability (20%)"),
        ]:
            sc = cat_scores.get(key)
            rows.append([label, str(sc) if sc is not None else "N/A", str(cat_exps.get(key) or "-")])

        blocks = [
            {"heading": "Refined Problem Statement", "type": "text", "content": rep.get("refined_problem_statement")},
            {"heading": "Weighted Feasibility Score Breakdown", "type": "table", "rows": rows, "col_widths": [1.9 * inch, 0.9 * inch, 4.4 * inch]},
            {"heading": "Key Strengths", "type": "list", "items": rep.get("strengths") or []},
            {"heading": "Concerns & Risks", "type": "list", "items": rep.get("concerns") or []},
            {"heading": "Recommended Scope Adjustments", "type": "list", "items": rep.get("suggested_changes") or []},
            {"heading": "Skill Gaps & Learning Requirements", "type": "list", "items": (rep.get("skill_gaps") or []) + (rep.get("learning_requirements") or [])},
            {"heading": "Critical Blockers & Clarifying Questions", "type": "list", "items": (rep.get("critical_blockers") or []) + (rep.get("clarifying_questions") or [])},
        ]
        proj_title = doc.get("project_title") or "Academic Project"
        ver = doc.get("report_version", 1)
        pdf = _render_pdf(
            report_title="Feasibility Analysis Report",
            project_title=proj_title,
            student_name=student_name,
            generated_at=doc.get("created_at", ""),
            version=ver,
            meta_rows=[
                ("Report ID", report_id),
                ("Verdict & Score", f"{doc.get('verdict')} ({doc.get('feasibility_score')}/10)"),
            ],
            blocks=blocks,
        )
        return pdf, sanitize_filename(f"{proj_title}_Feasibility_v{ver}")

    # 2. Scope Definition PDF
    if r_type == "scope":
        doc = ScopeRepository(db=database).get_report_by_id(report_id)
        if not doc:
            raise FileNotFoundError("Scope report not found.")
        if str(doc.get("student_id")) != str(student_id):
            raise PermissionError("Unauthorized access to scope report.")

        gen = doc.get("generated_scope") or {}
        snap = doc.get("input_snapshot") or {}
        proj_title = snap.get("project_title") or "Academic Project"
        ver = doc.get("scope_version", 1)

        mod_rows = [["Module Name", "Effort (Wks)", "Description & Key Features"]]
        for m in (gen.get("core_modules") or []):
            feats = ", ".join(m.get("key_features") or [])
            mod_rows.append([
                m.get("module_name", "Module"),
                str(m.get("estimated_effort_weeks") or "-"),
                f"{m.get('description', '')} | Features: {feats}",
            ])

        blocks = [
            {"heading": "Project Scope Overview", "type": "text", "content": gen.get("project_overview")},
            {"heading": "Scope Classification Reasoning (Teammate Agent)", "type": "text", "content": f"Status: {gen.get('scope_classification_status', 'WITHIN_SCOPE')} | Domain: {gen.get('domain_classification', '-')}\n{gen.get('classification_reasoning', '')}"},
            {"heading": "Project Objectives", "type": "list", "items": gen.get("project_objectives") or []},
            {"heading": "Required Project Concepts (Domain Bounded)", "type": "list", "items": gen.get("required_concepts") or []},
            {"heading": "Core Architectural Modules", "type": "table", "rows": mod_rows, "col_widths": [1.8 * inch, 0.9 * inch, 4.5 * inch]},
            {"heading": "Functional Requirements", "type": "list", "items": gen.get("functional_requirements") or []},
            {"heading": "Non-Functional Requirements", "type": "list", "items": gen.get("non_functional_requirements") or []},
            {"heading": "In-Scope Features", "type": "list", "items": gen.get("in_scope_features") or []},
            {"heading": "Out-of-Scope Guardrails & Excluded Topics", "type": "list", "items": (gen.get("out_of_scope_features") or []) + (gen.get("unrelated_topics_excluded") or [])},
            {"heading": "Project Boundaries, Assumptions & Limitations", "type": "list", "items": (gen.get("project_boundaries") or []) + (gen.get("assumptions") or []) + (gen.get("limitations") or [])},
            {"heading": "Expected Deliverables & Success Criteria", "type": "list", "items": (gen.get("expected_deliverables") or []) + (gen.get("success_criteria") or [])},
        ]
        pdf = _render_pdf(
            report_title="Academic Scope Definition Report",
            project_title=proj_title,
            student_name=student_name,
            generated_at=doc.get("created_at", ""),
            version=ver,
            meta_rows=[
                ("Report ID", report_id),
                ("Domain Classification", str(gen.get("domain_classification") or snap.get("project_domain") or "General")),
            ],
            blocks=blocks,
        )
        return pdf, sanitize_filename(f"{proj_title}_Scope_v{ver}")

    # 3. Milestone Weekly Progress PDF
    if r_type in ("weekly", "weekly_report"):
        from db.mongo import parse_object_id, serialize_doc
        from services.pdf_report_service import build_weekly_report_pdf
        from repositories.project_repository import ProjectRepository

        r_oid = parse_object_id(report_id)
        if not r_oid:
            raise FileNotFoundError("Weekly milestone report not found.")
        doc = database[Config.MONGODB_COLLECTION_WEEKLY_REPORTS].find_one({"_id": r_oid})
        if not doc:
            raise FileNotFoundError("Weekly milestone report not found.")
        doc_pid = doc.get("project_id")
        owned_proj = ProjectRepository(db=database).get_project_by_id(str(doc_pid), student_id=str(student_id))
        if doc.get("student_id") and str(doc.get("student_id")) != str(student_id) and not owned_proj:
            raise PermissionError("Unauthorized access to weekly milestone report.")
        if not doc.get("student_id") and not owned_proj:
            raise PermissionError("Unauthorized access to weekly milestone report.")

        ser = serialize_doc(doc)
        pdf = build_weekly_report_pdf(ser)
        wk_num = doc.get("week_number", 1)
        proj_title = doc.get("project_title") or "Academic Project"
        return pdf, sanitize_filename(f"{proj_title}_Weekly_Week_{wk_num}")

    # 4. Generated Reports (Synopsis / Methodology / Progress)
    doc = ReportRepository(db=database).get_report_by_id(report_id)
    if not doc:
        raise FileNotFoundError("Generated report not found.")
    if str(doc.get("student_id")) != str(student_id):
        raise PermissionError("Unauthorized access to report.")

    sections = doc.get("sections") or {}
    metrics = doc.get("metrics") or {}
    proj_title = doc.get("project_title") or "Academic Project"
    ver = doc.get("version", 1)
    actual_type = (doc.get("report_type") or r_type).lower()

    blocks: List[Dict[str, Any]] = []
    if actual_type == "progress" and metrics:
        m_rows = [
            ["Progress Metric (Verified from MongoDB)", "Value"],
            ["Overall Actual Progress", f"{metrics.get('actual_progress_percentage', 0)}%"],
            ["Total Tasks Tracked", str(metrics.get("total_tasks", 0))],
            ["Completed Tasks", str(metrics.get("completed_tasks_count", 0))],
            ["In-Progress / Review Tasks", str(metrics.get("in_progress_tasks_count", 0))],
            ["Pending (Backlog) Tasks", str(metrics.get("pending_tasks_count", 0))],
            ["Completed Milestones", str(metrics.get("completed_milestones_count", 0))],
            ["Pending Milestones", str(metrics.get("pending_milestones_count", 0))],
        ]
        blocks.append({"heading": "Verified Project Progress Metrics", "type": "table", "rows": m_rows, "col_widths": [3.6 * inch, 3.6 * inch]})

    for sec_key, sec_val in sections.items():
        heading = sec_key.replace("_", " ").title()
        if isinstance(sec_val, list):
            blocks.append({"heading": heading, "type": "list", "items": sec_val})
        else:
            blocks.append({"heading": heading, "type": "text", "content": str(sec_val)})

    pdf = _render_pdf(
        report_title=doc.get("title") or f"{actual_type.title()} Report",
        project_title=proj_title,
        student_name=doc.get("student_name") or student_name,
        generated_at=doc.get("created_at", ""),
        version=ver,
        meta_rows=[("Report ID", report_id), ("Report Type", actual_type.upper())],
        blocks=blocks,
    )
    return pdf, sanitize_filename(f"{proj_title}_{actual_type}_v{ver}")
