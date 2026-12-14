"""Flask application server and REST API for JourneyGuard AI."""

from __future__ import annotations

import os
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

from backend.config import FRICTION_CATEGORIES, FRICTION_METADATA
from backend.store import JourneyIntelligenceStore


def create_app(num_journeys: int = 140, seed: int = 42) -> Flask:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    static_dir = os.path.join(base_dir, "static")

    app = Flask(__name__, static_folder=static_dir, static_url_path="/static")
    CORS(app)

    store = JourneyIntelligenceStore(num_journeys=num_journeys, seed=seed)
    app.config["STORE"] = store

    @app.route("/")
    def index():
        return send_from_directory(static_dir, "index.html")

    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify({
            "status": "ok",
            "sessions_loaded": len(store.analyzed_sessions),
            "ml_trained": store.ml_engine.is_trained,
        })

    @app.route("/api/taxonomy", methods=["GET"])
    def taxonomy():
        return jsonify({
            "categories": FRICTION_CATEGORIES,
            "metadata": FRICTION_METADATA,
            "products": store.products,
        })

    @app.route("/api/overview", methods=["GET"])
    def overview():
        return jsonify(store.get_overview())

    @app.route("/api/sessions", methods=["GET"])
    def list_sessions():
        friction = request.args.get("friction", "ALL")
        risk_tier = request.args.get("risk_tier", "ALL")
        team = request.args.get("team", "ALL")
        search = request.args.get("search", "")
        limit = min(200, max(1, int(request.args.get("limit", 80))))
        sessions = store.list_sessions(
            friction=friction,
            risk_tier=risk_tier,
            team=team,
            search=search,
            limit=limit,
        )
        return jsonify({"sessions": sessions, "count": len(sessions)})

    @app.route("/api/sessions/<session_id>", methods=["GET"])
    def get_session(session_id: str):
        session = store.get_session(session_id)
        if session is None:
            return jsonify({"error": f"Session {session_id} not found"}), 404
        return jsonify(session)

    @app.route("/api/sessions/<session_id>/trigger", methods=["POST"])
    def trigger_session_workflow(session_id: str):
        session = store.get_session(session_id)
        if session is None:
            return jsonify({"error": f"Session {session_id} not found"}), 404
        body = request.get_json(silent=True) or {}
        rule_id = body.get("rule_id")
        record = store.workflow_engine.execute_trigger(session, rule_id=rule_id, mode="manual")
        return jsonify({"trigger_record": record, "session": session})

    @app.route("/api/workflows", methods=["GET"])
    def get_workflows():
        return jsonify({
            "rules": store.workflow_engine.list_rules(),
            "execution_log": store.workflow_engine.get_logs(limit=60),
        })

    @app.route("/api/workflows/rules/<rule_id>", methods=["PATCH"])
    def update_workflow_rule(rule_id: str):
        body = request.get_json(silent=True) or {}
        updated = store.workflow_engine.update_rule(
            rule_id=rule_id,
            enabled=body.get("enabled"),
            min_risk_score=body.get("min_risk_score"),
        )
        if updated is None:
            return jsonify({"error": f"Rule {rule_id} not found"}), 404
        return jsonify({"rule": updated})

    @app.route("/api/preprocessing/audit", methods=["GET"])
    def preprocessing_audit():
        return jsonify(store.get_preprocessing_sample())

    @app.route("/api/simulate", methods=["POST"])
    def simulate():
        body = request.get_json(silent=True) or {}
        scenario = body.get("scenario", "Payment Failure")
        if scenario not in FRICTION_CATEGORIES:
            return jsonify({"error": f"Invalid scenario '{scenario}'"}), 400
        product_id = body.get("product_id")
        auto_trigger = bool(body.get("auto_trigger", True))
        result = store.simulate_session(
            scenario=scenario,
            product_id=product_id,
            auto_trigger=auto_trigger,
        )
        return jsonify(result), 201

    @app.route("/api/ingest", methods=["POST"])
    def ingest():
        body = request.get_json(silent=True)
        if not body or not isinstance(body, dict):
            return jsonify({"error": "JSON payload required"}), 400
        try:
            auto_trigger = bool(body.get("auto_trigger", True))
            result = store.ingest_custom_payload(body, auto_trigger=auto_trigger)
            return jsonify(result), 201
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    return app


if __name__ == "__main__":
    application = create_app()
    port = int(os.environ.get("PORT", 5050))
    print(f"Relay running at http://127.0.0.1:{port}")
    application.run(host="127.0.0.1", port=port, debug=False)
