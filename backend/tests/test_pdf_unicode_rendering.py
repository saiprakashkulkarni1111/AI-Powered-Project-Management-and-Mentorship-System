"""
Regression tests for Unicode TrueType PDF rendering across AETHERIS PDF generators:
- Packaged DejaVu Sans (`AetherisSans`) TrueType font embedding (zero Helvetica/ZapfDingbats fallback)
- Non-breaking hyphens, Unicode hyphens, en/em dashes, smart quotes, math symbols, bullets, spaces
- Removal of accidental internal prompt markers (`<USER_PARAMETERS>`, etc.) preserving user text
- Legacy cached GridFS PDFs re-rendered dynamically with 0 Groq calls & 0 version bumps
- Covers Synopsis, Methodology, Progress Report, Weekly Milestone Report, Feasibility, Scope, and Document Library
"""

import base64
import json
import os
import re
import sys
import uuid
import zlib

import mongomock
import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import app as flask_app  # noqa: E402
from config import Config  # noqa: E402
from db.mongo import set_db_override  # noqa: E402
from repositories.documentation_repository import DocumentationRepository  # noqa: E402
from repositories.document_repository import DocumentRepository  # noqa: E402
from repositories.feasibility_repository import FeasibilityRepository  # noqa: E402
from repositories.scope_repository import ScopeRepository  # noqa: E402
from services.documentation_pdf_service import render_documentation_pdf  # noqa: E402
from services.mongodb_service import init_mongo_indexes, set_custom_mongo_db  # noqa: E402
from services.pdf_font_service import (  # noqa: E402
    PDF_RENDERER_VERSION,
    get_active_font_source,
    normalize_pdf_text,
    register_aetheris_fonts,
    strip_internal_prompt_markers,
)
from services.pdf_report_service import build_weekly_report_pdf  # noqa: E402
from services.pdf_service import build_report_pdf_by_type_and_id  # noqa: E402


class _MockGridOut:
    def __init__(self, data: bytes):
        self._data = data

    def read(self) -> bytes:
        return self._data


class _MockGridFS:
    def __init__(self, db):
        self._col = db["_mock_gridfs_files"]

    def put(self, data: bytes, **kwargs):
        fid = uuid.uuid4().hex[:24]
        self._col.insert_one({"_id": fid, "data": data, **kwargs})
        return fid

    def exists(self, file_id) -> bool:
        return self._col.find_one({"_id": str(file_id)}) is not None

    def get(self, file_id):
        doc = self._col.find_one({"_id": str(file_id)})
        if not doc:
            raise FileNotFoundError(str(file_id))
        return _MockGridOut(doc["data"])

    def delete(self, file_id):
        self._col.delete_one({"_id": str(file_id)})


def _decompress_pdf_stream(obj_body: bytes) -> bytes:
    m = re.search(rb"stream\r?\n(.*?)endstream", obj_body, re.DOTALL)
    if not m:
        return b""
    raw = m.group(1)
    if raw.endswith(b"\r\n"):
        raw = raw[:-2]
    elif raw.endswith(b"\n") or raw.endswith(b"\r"):
        raw = raw[:-1]
    if b"ASCII85Decode" in obj_body:
        raw = base64.a85decode(raw.strip(), adobe=True)
    if b"FlateDecode" in obj_body:
        raw = zlib.decompress(raw)
    return raw


def _extract_pdf_metadata_and_streams(pdf_bytes: bytes) -> tuple[list[str], str]:
    """Extracts embedded /BaseFont names and decoded stream payloads from raw ReportLab PDF bytes."""
    fonts = re.findall(rb"/BaseFont\s+/([A-Za-z0-9_+.-]+)", pdf_bytes)
    font_names = [f.decode("latin1") for f in fonts]

    decoded_chunks = []
    for _, body in re.findall(rb"(\d+)\s+0\s+obj\b(.*?)\bendobj", pdf_bytes, re.DOTALL):
        if b"stream" in body:
            try:
                decoded_chunks.append(_decompress_pdf_stream(body).decode("latin1", errors="replace"))
            except Exception:
                pass
    return font_names, "\n".join(decoded_chunks)


def _unescape_pdf_literal(raw_bytes: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(raw_bytes)
    while i < n:
        b = raw_bytes[i]
        if b != 92:  # '\\'
            out.append(b)
            i += 1
            continue
        i += 1
        if i >= n:
            break
        esc = raw_bytes[i]
        if esc in (ord("n"), ord("r"), ord("t"), ord("b"), ord("f")):
            out.append({ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}[esc])
            i += 1
        elif esc in (40, 41, 92):  # '(', ')', '\\'
            out.append(esc)
            i += 1
        elif 48 <= esc <= 55:  # octal \ddd
            oct_digits = bytes([esc])
            j = 1
            while j < 3 and i + j < n and 48 <= raw_bytes[i + j] <= 55:
                oct_digits += bytes([raw_bytes[i + j]])
                j += 1
            out.append(int(oct_digits, 8) & 0xFF)
            i += j
        else:
            out.append(esc)
            i += 1
    return bytes(out)


def _decode_pdf_tounicode_text(pdf_bytes: bytes) -> str:
    """Reconstructs rendered text per-font from ReportLab embedded TrueType /ToUnicode CMaps."""
    objs = dict(re.findall(rb"(\d+)\s+0\s+obj\b(.*?)\bendobj", pdf_bytes, re.DOTALL))

    # Build font_obj_id -> {byte_val: unicode_char} map
    font_cmaps: dict[bytes, dict[int, str]] = {}
    for oid, body in objs.items():
        m_tu = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", body)
        if not m_tu:
            continue
        tu_oid = m_tu.group(1)
        tu_text = _decompress_pdf_stream(objs.get(tu_oid, b"")).decode("latin1", errors="replace")
        cmap: dict[int, str] = {}
        for block in re.findall(r"beginbfchar\s*(.*?)\s*endbfchar", tu_text, re.DOTALL):
            for code_hex, uni_hex in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
                try:
                    uval = int(uni_hex, 16)
                    if uval > 0:
                        cmap[int(code_hex, 16)] = chr(uval)
                except Exception:
                    pass
        font_cmaps[oid] = cmap

    # Map resource font names (/F1+0 -> oid)
    res_to_cmap: dict[str, dict[int, str]] = {}
    for _, body in objs.items():
        for fname, foid in re.findall(rb"/([A-Za-z0-9_+.-]+)\s+(\d+)\s+0\s+R", body):
            if foid in font_cmaps:
                res_to_cmap[fname.decode("latin1")] = font_cmaps[foid]

    # Walk content streams (skip ToUnicode & font streams) tracking active font + literal Tj strings
    rendered_parts = []
    for _, body in objs.items():
        if b"stream" not in body:
            continue
        if b"ASCII85Decode" not in body:
            continue
        try:
            content = _decompress_pdf_stream(body)
        except Exception:
            continue
        active_font = None
        # Tokenize /FontName ... Tf and (...) Tj in order
        pos = 0
        pattern = re.compile(
            rb"/([A-Za-z0-9_+.-]+)\s+[0-9.]+\s+Tf|\((?:\\.|[^\\)])*\)\s*Tj",
            re.DOTALL,
        )
        for m in pattern.finditer(content, pos):
            if m.group(1) is not None:
                active_font = m.group(1).decode("latin1")
            else:
                tok = m.group(0)
                lit = tok[1 : tok.rfind(b")")]
                raw_codes = _unescape_pdf_literal(lit)
                cmap = res_to_cmap.get(active_font or "", {})
                rendered_parts.append("".join(cmap.get(b, chr(b)) for b in raw_codes))

    return " ".join(rendered_parts)


@pytest.fixture()
def mock_db(monkeypatch):
    client = mongomock.MongoClient()
    db = client["academic_mentor_integration"]
    set_custom_mongo_db(db)
    set_db_override(db)
    assert init_mongo_indexes(db) is True
    monkeypatch.setattr("repositories.document_repository.get_gridfs", lambda d=None: _MockGridFS(d or db))
    monkeypatch.setattr("services.documentation_service.get_gridfs", lambda d=None: _MockGridFS(d or db))
    yield db
    set_db_override(None)
    set_custom_mongo_db(None)
    client.close()


def test_packaged_dejavu_fonts_and_normalization_rules():
    fonts = register_aetheris_fonts()
    assert fonts == (
        "AetherisSans",
        "AetherisSans-Bold",
        "AetherisSans-Italic",
        "AetherisSans-BoldItalic",
    )
    assert get_active_font_source() == "DejaVuSans"

    sample = (
        "<USER_PARAMETERS>Build a web\u2011based, fine\u2011tuned, front\u2011end platform "
        "in 12\u2011week end\u2011to\u2011end sprints (Weeks 1\u20132 \u2014 phase note). "
        "Metrics: F1 \u2265 0.92, latency \u2264 300\u00a0ms, delta \u00b1 1.5%, error \u2260 0, "
        "loss \u2248 0.04, matrix 2\u00d74 \u2192 verified. \u201cSmart quotes\u201d & \u2018single\u2019.\u200b\u00ad</USER_PARAMETERS>"
    )
    stripped = strip_internal_prompt_markers(sample)
    assert "<USER_PARAMETERS>" not in stripped
    assert "</USER_PARAMETERS>" not in stripped
    assert "Metrics: F1" in stripped

    normalized = normalize_pdf_text(sample)
    assert "web-based" in normalized
    assert "fine-tuned" in normalized
    assert "front-end" in normalized
    assert "12-week" in normalized
    assert "end-to-end" in normalized
    assert "Weeks 1\u20132" in normalized
    assert "\u2265" in normalized and "\u2264" in normalized and "\u00b1" in normalized
    assert "\u2260" in normalized and "\u2248" in normalized and "\u00d7" in normalized
    assert "\u2192" in normalized
    assert '"Smart quotes"' in normalized and "'single'" in normalized
    assert "\u2011" not in normalized
    assert "\u200b" not in normalized and "\u00ad" not in normalized


def test_documentation_and_weekly_pdfs_embed_unicode_ttf_without_helvetica():
    tricky_text = (
        "<USER_PARAMETERS>Academic web\u2011based architecture using fine\u2011tuned models "
        "and front\u2011end telemetry across a 12\u2011week end\u2011to\u2011end schedule "
        "(Weeks 1\u20132 \u2014 Phase Alpha). Target: F1 \u2265 0.92, p95 \u2264 250\u202fms, "
        "\u00b1 2.0% variance, 3\u00d73 grid \u2192 approved. \u201cVerified\u201d \U0001F680</USER_PARAMETERS>"
    )

    for capability in ("synopsis", "methodology", "progress"):
        if capability == "synopsis":
            sections = {
                "project_title": "Web\u2011Based Phishing Detection",
                "abstract": tricky_text,
                "introduction": "Intro with \u2018single\u2019 & \u201cdouble\u201d smart quotes.",
                "problem_statement": "Detect web\u2011based threats in Weeks 1\u20132.",
                "objectives": ["Deliver end\u2011to\u2011end fine\u2011tuned classifier (F1 \u2265 0.92)"],
                "proposed_solution": "Front\u2011end dashboard + Flask inference.",
                "project_scope": "12\u2011week capstone scope.",
                "proposed_methodology": "Stratified validation (\u2248 5 folds).",
                "system_requirements": ["Python 3.12 \u2014 MongoDB Atlas"],
                "expected_outcomes": ["Latency \u2264 250 ms"],
                "limitations": ["Static HTML only"],
                "conclusion": "Complete.",
            }
        elif capability == "methodology":
            sections = {
                "proposed_system_approach": tricky_text,
                "development_methodology": "12\u2011week agile sprints (Weeks 1\u20132 foundation).",
                "system_architecture_description": "Front\u2011end React \u2192 Flask \u2192 MongoDB.",
                "implementation_phases": ["Weeks 1\u20132: Fine\u2011tuned feature extraction"],
                "module_design_breakdown": ["Web\u2011based Scanner \u2014 lexical scoring"],
                "data_collection_and_processing": "Normalized URLs (\u2260 duplicate).",
                "testing_strategy": ["Benchmark \u00b1 1% precision check"],
                "evaluation_methodology": "Confusion matrix 2\u00d72 validation.",
                "expected_results": ["F1 \u2265 0.90"],
                "limitations": ["No headless DOM"],
            }
        else:
            sections = {
                "project_overview": tricky_text,
                "reporting_period": "Weeks 1\u20132",
                "narrative_summary": "End\u2011to\u2011end pipeline progressed cleanly.",
                "challenges_and_blockers": ["Fine\u2011tuned calibration variance \u00b1 1.2%"],
                "mentor_feedback_summary": "Keep front\u2011end latency \u2264 250 ms.",
                "next_planned_activities": ["Complete Weeks 3\u20134 evaluation"],
            }

        pdf_bytes, filename = render_documentation_pdf({
            "doc_id": f"doc_{capability}_1",
            "project_title": "Web\u2011Based Mentor Platform",
            "student_name": "Alice Researcher",
            "capability": capability,
            "version": 1,
            "created_at": "2026-12-17T00:00:00Z",
            "sections": sections,
            "verified_metrics": {"actual_progress_percentage": 50} if capability == "progress" else None,
        })
        assert pdf_bytes.startswith(b"%PDF-")
        assert filename.endswith(".pdf")

        fonts, _ = _extract_pdf_metadata_and_streams(pdf_bytes)
        assert any("DejaVuSans" in f or "AetherisSans" in f for f in fonts), f"Expected DejaVuSans TTFont in {fonts}"
        assert not any("Helvetica" in f or "ZapfDingbats" in f for f in fonts), f"Legacy font leaked: {fonts}"

        decoded_text = _decode_pdf_tounicode_text(pdf_bytes)
        for forbidden in ("■", "\ufffd", "\u2011", "<USER_PARAMETERS>", "</USER_PARAMETERS>"):
            assert forbidden not in decoded_text, f"Forbidden token {forbidden!r} found in {capability} PDF"
        for expected in ("web-based", "fine-tuned", "front-end", "12-week", "end-to-end", "Weeks 1\u20132"):
            assert expected in decoded_text, f"Expected {expected!r} in decoded {capability} PDF text: {decoded_text[:400]}"
        assert "\u2265" in decoded_text and "\u2264" in decoded_text and "\u00b1" in decoded_text

    # Also test Weekly Milestone Progress Report PDF generator
    weekly_pdf = build_weekly_report_pdf({
        "week_label": "Weeks 1\u20132",
        "project_title": "Web\u2011Based Capstone & <USER_PARAMETERS>Team Audit</USER_PARAMETERS>",
        "week_start": "2026-12-01",
        "week_end": "2026-12-14",
        "generated_by_name": "Bob Lead",
        "generated_at": "2026-12-17T01:00:00Z",
        "summary": {"overall_completion_pct": 60, "total_tasks_assigned": 5, "tasks_completed": 3},
        "milestones_achieved": [{"title": "Front\u2011end & End\u2011to\u2011End MVP (Weeks 1\u20132)", "priority": "High", "deadline": "2026-12-14"}],
        "team_member_contributions": [{"name": "Alice \u201cML\u201d Lead", "total_assigned": 3, "completed": 2, "in_progress": 1, "pending": 0, "delayed": 0, "completion_pct": 67}],
        "delayed_items": [{"title": "Fine\u2011tuned threshold check (F1 \u2265 0.90)", "assigned_to_name": "Alice", "due_date": "2026-12-10"}],
        "upcoming_week_activities": {
            "next_week_number": 3,
            "tasks": [{"title": "12\u2011week latency \u2264 200\u202fms benchmark", "assigned_to_name": "Bob", "due_date": "2026-12-20", "priority": "High"}],
            "milestones": [{"title": "Web\u2011based Release", "deadline": "2026-12-21"}],
        },
    })
    assert weekly_pdf.startswith(b"%PDF-")
    w_fonts, _ = _extract_pdf_metadata_and_streams(weekly_pdf)
    assert any("DejaVuSans" in f or "AetherisSans" in f for f in w_fonts), f"Expected DejaVuSans TTFont in {w_fonts}"
    assert not any("Helvetica" in f or "ZapfDingbats" in f for f in w_fonts)
    w_text = _decode_pdf_tounicode_text(weekly_pdf)
    assert "Web-Based Capstone & Team Audit" in w_text
    assert "Front-end & End-to-End MVP (Weeks 1\u20132)" in w_text
    assert "Fine-tuned threshold check (F1 \u2265 0.90)" in w_text


def test_feasibility_and_scope_pdfs_and_legacy_gridfs_re_render_without_groq(mock_db, monkeypatch):
    flask_app.config["TESTING"] = True
    # Ensure Groq is never called anywhere during PDF rendering of saved documents
    monkeypatch.setattr(
        "services.documentation_llm_service.generate_structured_completion_with_usage",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("Groq must NOT be invoked when rendering PDFs")),
    )

    with flask_app.test_client() as client:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Alice Unicode",
                "email": "alice_pdf_unicode@example.com",
                "password": "StrongPass123!",
                "academic_level": "Undergraduate",
                "skills": ["Python"],
            },
        )
        assert reg.status_code == 201
        uid = reg.get_json()["user"]["id"]
        from services.mongodb_service import get_mongo_db
        mdb = get_mongo_db()
        if mdb is not None:
            mdb[Config.MONGODB_COLLECTION_USERS].update_one(
                {"id": str(uid)},
                {"$set": {"onboarding_completed": True, "onboarding_status": "completed"}},
            )

        proj = client.post(
            "/api/projects",
            json={
                "project_title": "Web\u2011Based Mentor AI",
                "problem_statement": "Build an end\u2011to\u2011end fine\u2011tuned platform in 12\u2011week cycles.",
                "domain": "AI",
                "academic_level": "Undergraduate",
            },
        )
        assert proj.status_code == 201
        pid = proj.get_json()["data"]["project_id"]

        # Seed Feasibility + Scope reports with Unicode hyphens & dashes
        feas_id = f"feas_{uuid.uuid4().hex[:8]}"
        FeasibilityRepository(db=mock_db).insert_report({
            "report_id": feas_id,
            "project_id": pid,
            "student_id": uid,
            "project_title": "Web\u2011Based Mentor AI",
            "report_version": 1,
            "verdict": "feasible",
            "feasibility_score": 8.9,
            "created_at": "2026-12-17T00:00:00Z",
            "feasibility_report": {
                "refined_problem_statement": "12\u2011week front\u2011end + fine\u2011tuned backend (Weeks 1\u20132).",
                "category_scores": {"technical_feasibility": 9},
                "category_explanations": {"technical_feasibility": "Precision \u2265 92% \u00b1 1%"},
                "strengths": ["End\u2011to\u2011end architecture \u2192 feasible"],
            },
        })
        feas_pdf, _ = build_report_pdf_by_type_and_id("feasibility", feas_id, uid, db=mock_db)
        feas_fonts, _ = _extract_pdf_metadata_and_streams(feas_pdf)
        assert any("DejaVuSans" in f or "AetherisSans" in f for f in feas_fonts), f"Expected DejaVuSans in {feas_fonts}"
        assert not any("Helvetica" in f or "ZapfDingbats" in f for f in feas_fonts)
        assert "12-week front-end + fine-tuned backend (Weeks 1\u20132)" in _decode_pdf_tounicode_text(feas_pdf)

        scope_id = f"scope_{uuid.uuid4().hex[:8]}"
        ScopeRepository(db=mock_db).insert_report({
            "scope_report_id": scope_id,
            "project_id": pid,
            "student_id": uid,
            "scope_version": 1,
            "generated_scope": {
                "project_overview": "Web\u2011based fine\u2011tuned system over Weeks 1\u20132.",
                "core_modules": [{"module_name": "Front\u2011end UI", "estimated_effort_weeks": 2, "description": "End\u2011to\u2011end portal", "key_features": ["F1 \u2265 0.90"]}],
            },
            "input_snapshot": {"project_title": "Web\u2011Based Mentor AI"},
            "created_at": "2026-12-17T00:00:00Z",
        })
        scope_pdf, _ = build_report_pdf_by_type_and_id("scope", scope_id, uid, db=mock_db)
        scope_fonts, _ = _extract_pdf_metadata_and_streams(scope_pdf)
        assert not any("Helvetica" in f for f in scope_fonts)
        assert "Web-based fine-tuned system over Weeks 1\u20132" in _decode_pdf_tounicode_text(scope_pdf)

        # Seed a LEGACY Documentation report whose cached GridFS blob used old Helvetica font
        from services.documentation_service import get_gridfs

        stale_gridfs_id = get_gridfs(mock_db).put(
            b"%PDF-1.4\n1 0 obj << /BaseFont /Helvetica >> endobj\nweb\xe2\x80\x91based\n%%EOF",
            filename="stale.pdf",
        )
        legacy_doc_id = f"docgen_syno_{uuid.uuid4().hex[:8]}"
        lib_doc_id = f"doc_{legacy_doc_id}"

        DocumentationRepository(db=mock_db).insert_document({
            "doc_id": legacy_doc_id,
            "project_id": pid,
            "student_id": uid,
            "student_name": "Alice Unicode",
            "project_title": "Web\u2011Based Mentor AI",
            "capability": "synopsis",
            "title": "Legacy Synopsis v1",
            "version": 1,
            "status": "generated",
            "library_document_id": lib_doc_id,
            "gridfs_file_id": str(stale_gridfs_id),
            # Notice: pdf_renderer_version absent -> simulates pre-fix document in MongoDB!
            "sections": {
                "project_title": "Web\u2011Based Mentor AI",
                "abstract": "<USER_PARAMETERS>Legacy saved web\u2011based fine\u2011tuned synopsis for Weeks 1\u20132.</USER_PARAMETERS>",
                "introduction": "Front\u2011end + 12\u2011week end\u2011to\u2011end summary.",
                "problem_statement": "Ensure \u2265 95% accuracy.",
                "objectives": ["Render cleanly without black boxes"],
                "proposed_solution": "Unicode TTFont rendering",
                "project_scope": "Weeks 1\u20132 scope",
                "proposed_methodology": "Agile sprints",
                "system_requirements": ["Python"],
                "expected_outcomes": ["Clean PDF"],
                "limitations": ["None"],
                "conclusion": "Ready.",
            },
        })
        DocumentRepository.create_document({
            "id": lib_doc_id,
            "document_id": lib_doc_id,
            "project_id": pid,
            "student_id": uid,
            "name": "legacy.pdf",
            "title": "Legacy Synopsis v1 (v1)",
            "category": "Project Synopsis",
            "document_source": "generated",
            "document_type": "documentation_agent",
            "capability": "synopsis",
            "documentation_doc_id": legacy_doc_id,
            "gridfs_file_id": str(stale_gridfs_id),
            "mime_type": "application/pdf",
        }, db=mock_db)

        # Download via Documentation PDF route AND Document Library download route
        for url in (
            f"/api/v1/documentation/{legacy_doc_id}/pdf",
            f"/api/documents/{lib_doc_id}/download",
        ):
            res = client.get(url)
            assert res.status_code == 200
            fonts, _ = _extract_pdf_metadata_and_streams(res.data)
            assert any("DejaVuSans" in f or "AetherisSans" in f for f in fonts), f"Stale GridFS PDF returned for {url}: {fonts}"
            assert not any("Helvetica" in f for f in fonts)
            decoded = _decode_pdf_tounicode_text(res.data)
            assert "Legacy saved web-based fine-tuned synopsis for Weeks 1\u20132" in decoded
            assert "<USER_PARAMETERS>" not in decoded
            assert "■" not in decoded

        # Version history was NOT bumped when re-rendering existing document
        docs_in_db = DocumentationRepository(db=mock_db).get_documents_by_project(pid, student_id=uid)
        assert len(docs_in_db) == 1
        assert docs_in_db[0]["version"] == 1
        assert PDF_RENDERER_VERSION == "unicode_ttf_v2"
