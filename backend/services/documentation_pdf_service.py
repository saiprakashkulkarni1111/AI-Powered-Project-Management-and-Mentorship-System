"""
ReportLab PDF Service for the AETHERIS Documentation Generation Agent.

Reuses `_render_pdf` and `sanitize_filename` from `services.pdf_service` without
modifying existing report PDF behavior. Formats Project Synopsis, Methodology,
and Progress Reports strictly from persisted MongoDB records (never calls LLM).
"""

from typing import Any, Dict, List, Tuple

from reportlab.lib.units import inch

from services.pdf_service import _render_pdf, sanitize_filename

_CAPABILITY_LABELS = {
    "synopsis": "Project Synopsis",
    "methodology": "Project Methodology",
    "progress": "Project Progress Report",
}


def _build_synopsis_blocks(sections: Dict[str, Any]) -> List[Dict[str, Any]]:
    ordered = [
        ("project_title", "Project Title", "text"),
        ("abstract", "Abstract", "text"),
        ("introduction", "Introduction", "text"),
        ("problem_statement", "Problem Statement", "text"),
        ("objectives", "Project Objectives", "list"),
        ("proposed_solution", "Proposed Solution", "text"),
        ("project_scope", "Project Scope", "text"),
        ("proposed_methodology", "Proposed Methodology", "text"),
        ("system_requirements", "System Requirements", "list"),
        ("expected_outcomes", "Expected Outcomes", "list"),
        ("limitations", "Limitations", "list"),
        ("conclusion", "Conclusion", "text"),
    ]
    return _map_ordered_blocks(sections, ordered)


def _build_methodology_blocks(sections: Dict[str, Any]) -> List[Dict[str, Any]]:
    ordered = [
        ("proposed_system_approach", "Proposed System Approach", "text"),
        ("development_methodology", "Development Methodology", "text"),
        ("system_architecture_description", "System Architecture Description", "text"),
        ("implementation_phases", "Implementation Phases", "list"),
        ("module_design_breakdown", "Module Design Breakdown", "list"),
        ("data_collection_and_processing", "Data Collection & Input Processing", "text"),
        ("testing_strategy", "Testing Strategy", "list"),
        ("evaluation_methodology", "Evaluation Methodology", "text"),
        ("expected_results", "Expected Results", "list"),
        ("limitations", "Limitations", "list"),
    ]
    return _map_ordered_blocks(sections, ordered)


def _build_progress_blocks(
    sections: Dict[str, Any], verified_metrics: Dict[str, Any] | None
) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []
    vm = sections.get("verified_metrics_summary") or verified_metrics or {}
    if vm:
        rows = [
            ["Verified Progress Metric (MongoDB)", "Value"],
            ["Actual Project Progress", f"{vm.get('actual_progress_percentage', 0)}%"],
            ["Milestone Progress Average", f"{vm.get('milestone_progress_percentage', 0)}%"],
            ["Task Completion Rate", f"{vm.get('task_progress_percentage', 0)}%"],
            [
                "Tasks (Completed / In-Progress / Pending / Delayed)",
                f"{vm.get('completed_tasks_count', 0)} / {vm.get('in_progress_tasks_count', 0)} / "
                f"{vm.get('pending_tasks_count', 0)} / {vm.get('delayed_tasks_count', 0)} "
                f"(Total: {vm.get('total_tasks', 0)})",
            ],
            [
                "Milestones (Completed / In-Progress / Pending / Delayed)",
                f"{vm.get('completed_milestones_count', 0)} / {vm.get('in_progress_milestones_count', 0)} / "
                f"{vm.get('pending_milestones_count', 0)} / {vm.get('delayed_milestones_count', 0)} "
                f"(Total: {vm.get('total_milestones', 0)})",
            ],
        ]
        blocks.append({
            "heading": "Verified Project Progress Metrics",
            "type": "table",
            "rows": rows,
            "col_widths": [3.5 * inch, 3.7 * inch],
        })

    ordered = [
        ("project_overview", "Project Overview", "text"),
        ("reporting_period", "Reporting Period", "text"),
        ("narrative_summary", "Progress Narrative Summary", "text"),
        ("completed_agent_analyses", "Completed Agent Analyses", "list"),
        ("completed_milestones", "Completed Milestones", "list"),
        ("pending_milestones", "Pending & Active Milestones", "list"),
        ("completed_tasks", "Completed Tasks", "list"),
        ("in_progress_tasks", "In-Progress Tasks", "list"),
        ("pending_tasks", "Pending Tasks", "list"),
        ("delayed_tasks", "Delayed Tasks", "list"),
        ("identified_risks_and_mitigations", "Identified Project Risks & Mitigations", "list"),
        ("challenges_and_blockers", "Challenges & Blockers", "list"),
        ("mentor_feedback_summary", "Mentor Feedback Summary", "text"),
        ("next_planned_activities", "Next Planned Activities", "list"),
    ]
    blocks.extend(_map_ordered_blocks(sections, ordered))
    return blocks


def _map_ordered_blocks(
    sections: Dict[str, Any], ordered: List[Tuple[str, str, str]]
) -> List[Dict[str, Any]]:
    blocks: List[Dict[str, Any]] = []
    seen = set()
    for key, heading, default_kind in ordered:
        if key not in sections:
            continue
        seen.add(key)
        val = sections.get(key)
        if isinstance(val, list):
            blocks.append({"heading": heading, "type": "list", "items": val})
        elif default_kind == "list" and val:
            blocks.append({"heading": heading, "type": "list", "items": [str(val)]})
        else:
            blocks.append({"heading": heading, "type": "text", "content": str(val or "")})

    for key, val in sections.items():
        if key in seen or key == "verified_metrics_summary":
            continue
        heading = str(key).replace("_", " ").title()
        if isinstance(val, list):
            blocks.append({"heading": heading, "type": "list", "items": val})
        else:
            blocks.append({"heading": heading, "type": "text", "content": str(val or "")})
    return blocks


def render_documentation_pdf(doc: Dict[str, Any]) -> Tuple[bytes, str]:
    """
    Renders a formatted academic ReportLab PDF from a persisted `documentation_reports` record.
    Returns `(pdf_bytes, sanitized_filename)`.
    """
    capability = str(doc.get("capability") or "synopsis").strip().lower()
    sections = doc.get("sections") or {}
    proj_title = doc.get("project_title") or "Academic Project"
    student_name = doc.get("student_name") or "Student Researcher"
    version = doc.get("version") or 1
    doc_id = doc.get("doc_id") or "docgen"
    created_at = str(doc.get("created_at") or "")
    llm = doc.get("llm_metadata") or {}
    user_inputs = doc.get("user_inputs") or {}

    if capability == "synopsis":
        blocks = _build_synopsis_blocks(sections)
    elif capability == "methodology":
        blocks = _build_methodology_blocks(sections)
    elif capability == "progress":
        blocks = _build_progress_blocks(sections, doc.get("verified_metrics"))
    else:
        blocks = _map_ordered_blocks(sections, [])

    failed_sections = doc.get("failed_sections") or []
    if doc.get("status") == "incomplete" or failed_sections:
        blocks.insert(0, {
            "heading": "Partial Generation Notice",
            "type": "text",
            "content": (
                f"Document status: Incomplete. Sections pending retry: "
                f"{', '.join(str(s) for s in failed_sections) or 'unspecified'}."
            ),
        })

    meta_rows = [
        ("Document ID", str(doc_id)),
        ("Capability", _CAPABILITY_LABELS.get(capability, capability.title())),
        ("Document Status", str(doc.get("status") or "generated").replace("_", " ").title()),
    ]
    if user_inputs.get("academic_style"):
        meta_rows.append(("Academic Style", str(user_inputs["academic_style"])))
    if llm.get("model"):
        meta_rows.append(("Generated Model", str(llm["model"])))

    report_title = doc.get("title") or f"{_CAPABILITY_LABELS.get(capability, 'Documentation')}: {proj_title}"
    pdf_bytes = _render_pdf(
        report_title=report_title,
        project_title=proj_title,
        student_name=student_name,
        generated_at=created_at,
        version=version,
        meta_rows=meta_rows,
        blocks=blocks,
    )
    filename = sanitize_filename(f"{proj_title}_{capability}_v{version}")
    return pdf_bytes, filename
