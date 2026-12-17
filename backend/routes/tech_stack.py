"""Flask Blueprint for AETHERIS Technology Stack Recommendation Agent (`/api/v1/tech-stack`)."""

from __future__ import annotations

import logging
from flask import Blueprint, jsonify, request, session

from agents.tech_stack_agent import TechStackRecommendationAgent
from services.groq_service import GroqServiceError, get_groq_model_name
from services.mongodb_service import MONGO_CONNECTIVITY_ERRORS
from services.tech_stack_service import TechStackService

logger = logging.getLogger("Aetheris.TechStackRoute")

tech_stack_bp = Blueprint("tech_stack", __name__, url_prefix="/api/v1/tech-stack")


def _auth_uid() -> str | None:
    uid = session.get("user_id")
    return str(uid) if uid else None


@tech_stack_bp.route("/health", methods=["GET"])
def tech_stack_health():
    configured = TechStackRecommendationAgent.is_configured()
    return jsonify({
        "status": "ok" if configured else "unconfigured",
        "agent": TechStackRecommendationAgent.AGENT_NAME,
        "provider": "groq",
        "model": get_groq_model_name(),
        "is_available": configured,
    }), 200


@tech_stack_bp.route("/projects/<project_id>", methods=["GET"])
def get_project_tech_stack(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    try:
        data = TechStackService().get_project_tech_stack_state(project_id, uid)
        return jsonify({"success": True, "data": data}), 200
    except PermissionError as e:
        return jsonify({"success": False, "error": str(e)}), 403
    except FileNotFoundError as e:
        return jsonify({"success": False, "error": str(e)}), 404
    except MONGO_CONNECTIVITY_ERRORS as e:
        return jsonify({"success": False, "error": str(e)}), 503
    except Exception as exc:
        logger.error("Failed to fetch tech stack state: %s", exc, exc_info=True)
        return jsonify({"success": False, "error": "Failed to retrieve technology stack data."}), 500


@tech_stack_bp.route("/projects/<project_id>/recommend", methods=["POST"])
def recommend_project_tech_stack(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    preferences = body.get("preferences")
    if preferences is not None and not isinstance(preferences, dict):
        return jsonify({"success": False, "error": "preferences must be an object."}), 400
    try:
        data = TechStackService().recommend_for_project(project_id, uid, preferences=preferences)
        return jsonify({"success": True, "data": data}), 201
    except PermissionError as e:
        return jsonify({"success": False, "error": str(e)}), 403
    except FileNotFoundError as e:
        return jsonify({"success": False, "error": str(e)}), 404
    except GroqServiceError as e:
        return jsonify({"success": False, "error": e.message}), e.status_code
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except MONGO_CONNECTIVITY_ERRORS as e:
        return jsonify({"success": False, "error": str(e)}), 503
    except Exception as exc:
        logger.error("Tech stack recommendation failed: %s", exc, exc_info=True)
        return jsonify({"success": False, "error": "Technology Stack Recommendation Agent failed."}), 500


@tech_stack_bp.route("/projects/<project_id>/select", methods=["PUT", "PATCH"])
def select_project_tech_stack(project_id: str):
    uid = _auth_uid()
    if not uid:
        return jsonify({"success": False, "error": "Authentication required."}), 401
    body = request.get_json(silent=True) or {}
    technologies = body.get("selected_technologies")
    if technologies is None:
        technologies = body.get("technologies")
    if not isinstance(technologies, list):
        return jsonify({"success": False, "error": "selected_technologies array is required."}), 400
    try:
        data = TechStackService().save_selected_technologies(
            project_id,
            uid,
            technologies,
            assess_tech_risks=bool(body.get("assess_tech_risks", False)),
        )
        return jsonify({"success": True, "data": data}), 200
    except PermissionError as e:
        return jsonify({"success": False, "error": str(e)}), 403
    except FileNotFoundError as e:
        return jsonify({"success": False, "error": str(e)}), 404
    except MONGO_CONNECTIVITY_ERRORS as e:
        return jsonify({"success": False, "error": str(e)}), 503
    except Exception as exc:
        logger.error("Saving tech stack selection failed: %s", exc, exc_info=True)
        return jsonify({"success": False, "error": "Failed to save selected technologies."}), 500
