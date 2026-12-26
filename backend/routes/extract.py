from flask import Blueprint, request, jsonify
from config import Config

bp = Blueprint("extract", __name__)


@bp.post("/api/extract")
def extract():
    if Config.APP_MODE == "hosted_demo":
        return jsonify({"error": "Arbitrary text extraction is disabled in the public sandbox", "code": "FEATURE_RESTRICTED"}), 403
    from extractors.pipeline import run_pipeline
    body = request.get_json(silent=True)
    if body is None:
        body = {}
    if not isinstance(body, dict):
        return jsonify({"error": "request body must be a JSON object", "code": "INVALID_INPUT"}), 400
    raw_text = body.get("text", "")
    if not isinstance(raw_text, str):
        return jsonify({"error": "text must be a string", "code": "INVALID_INPUT"}), 400
    text = raw_text.strip()
    if not text:
        return jsonify({"error": "text is required", "code": "MISSING_TEXT"}), 400
    result = run_pipeline(text)
    return jsonify(result)
