from uuid import uuid4

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from detectors import analyze_text
from storage import (
    add_audit_entry,
    find_latest_classification,
    get_recent_entries,
    update_content_status,
)


load_dotenv()

app = Flask(__name__)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)


def validation_error(message: str, status_code: int = 400):
    return jsonify({"error": message}), status_code


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("text", "")).strip()
    creator_id = str(payload.get("creator_id", "")).strip()

    if not text:
        return validation_error("Missing required field: text")
    if not creator_id:
        return validation_error("Missing required field: creator_id")

    content_id = str(uuid4())
    analysis = analyze_text(text)

    response = {
        "content_id": content_id,
        "creator_id": creator_id,
        "attribution": analysis["attribution"],
        "confidence": analysis["confidence"],
        "label": analysis["label"],
        "signals": {
            "llm_score": analysis["signals"]["llm_score"],
            "llm_source": analysis["signals"]["llm_source"],
            "stylometric_score": analysis["signals"]["stylometric_score"],
            "stylometric_metrics": analysis["signals"]["stylometric_metrics"],
        },
        "status": "classified",
    }

    add_audit_entry(
        {
            "event_type": "classification",
            "content_id": content_id,
            "creator_id": creator_id,
            "text_excerpt": text[:180],
            "attribution": analysis["attribution"],
            "confidence": analysis["confidence"],
            "llm_score": analysis["signals"]["llm_score"],
            "llm_source": analysis["signals"]["llm_source"],
            "llm_reason": analysis["signals"]["llm_reason"],
            "stylometric_score": analysis["signals"]["stylometric_score"],
            "stylometric_metrics": analysis["signals"]["stylometric_metrics"],
            "signals_used": [
                analysis["signals"]["llm_source"],
                "stylometric_heuristics",
            ],
            "label": analysis["label"],
            "status": "classified",
            "appeal_reasoning": None,
        }
    )

    return jsonify(response), 200


@app.route("/appeal", methods=["POST"])
def appeal():
    payload = request.get_json(silent=True) or {}
    content_id = str(payload.get("content_id", "")).strip()
    creator_reasoning = str(payload.get("creator_reasoning", "")).strip()

    if not content_id:
        return validation_error("Missing required field: content_id")
    if not creator_reasoning:
        return validation_error("Missing required field: creator_reasoning")

    original = find_latest_classification(content_id)
    if original is None:
        return validation_error("No classified content found for that content_id", 404)

    update_content_status(content_id, "under_review", creator_reasoning)

    add_audit_entry(
        {
            "event_type": "appeal",
            "content_id": content_id,
            "creator_id": original.get("creator_id"),
            "original_attribution": original.get("attribution"),
            "original_confidence": original.get("confidence"),
            "creator_reasoning": creator_reasoning,
            "status": "under_review",
        }
    )

    return (
        jsonify(
            {
                "content_id": content_id,
                "status": "under_review",
                "message": "Appeal received and content marked under review.",
            }
        ),
        200,
    )


@app.route("/log", methods=["GET"])
def log():
    limit = request.args.get("limit", default=25, type=int)
    limit = max(1, min(limit, 100))
    return jsonify({"entries": get_recent_entries(limit)})


if __name__ == "__main__":
    app.run(debug=True)
