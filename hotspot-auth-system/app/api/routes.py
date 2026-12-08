from functools import wraps

from flask import Blueprint, current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from app.auth import service as auth_service
from app.session.manager import session_manager
from logging_ import metrics_logger

api_bp = Blueprint("api", __name__)

TOKEN_SALT = "hotspot-api-auth"
TOKEN_MAX_AGE_SECONDS = 60 * 60 * 12


def _serializer():
    return URLSafeTimedSerializer(current_app.secret_key, salt=TOKEN_SALT)


def issue_token(user):
    return _serializer().dumps({"user_id": user["id"]})


def _current_admin_from_token():
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header[len("Bearer "):]
    try:
        data = _serializer().loads(token, max_age=TOKEN_MAX_AGE_SECONDS)
    except (BadSignature, SignatureExpired):
        return None
    user = auth_service.get_user(data.get("user_id"))
    if not user or user["disabled"] or not user["is_admin"]:
        return None
    return user


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = _current_admin_from_token()
        if user is None:
            return jsonify({"error": "unauthorized"}), 401
        g.current_admin = user
        return view(*args, **kwargs)

    return wrapped


@api_bp.after_request
def add_cors_headers(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
    return response


@api_bp.route("/<path:_any>", methods=["OPTIONS"])
def cors_preflight(_any):
    return "", 204


def _user_json(u):
    return {
        "id": u["id"],
        "username": u["username"],
        "isAdmin": bool(u["is_admin"]),
        "disabled": bool(u["disabled"]),
        "createdAt": u["created_at"],
    }


def _session_json(s):
    return {
        "id": s["id"],
        "username": s["username"],
        "ipAddress": s["ip_address"],
        "macAddress": s["mac_address"],
        "sessionStart": s["session_start"],
        "lastSeen": s["last_seen"],
        "sessionEnd": s["session_end"],
        "active": bool(s["active"]),
        "endReason": s["end_reason"],
    }


def _event_json(e):
    return {
        "id": e["id"],
        "eventType": e["event_type"],
        "message": e["message"],
        "ipAddress": e["ip_address"],
        "createdAt": e["created_at"],
    }


@api_bp.route("/login", methods=["POST"])
def login():
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip()
    password = payload.get("password") or ""

    user = auth_service.verify_user(username, password)
    if user is None or not user["is_admin"]:
        metrics_logger.log_login_failure(f"api:{username}", request.remote_addr)
        return jsonify({"error": "invalid_credentials"}), 401

    return jsonify({"token": issue_token(user), "user": _user_json(user)})


@api_bp.route("/me", methods=["GET"])
@admin_required
def me():
    return jsonify(_user_json(g.current_admin))


@api_bp.route("/stats", methods=["GET"])
@admin_required
def stats():
    return jsonify(metrics_logger.summary_stats())


@api_bp.route("/sessions", methods=["GET"])
@admin_required
def list_sessions():
    return jsonify([_session_json(s) for s in session_manager.list_active()])


@api_bp.route("/sessions/<int:session_id>/revoke", methods=["POST"])
@admin_required
def revoke_session(session_id):
    target = session_manager.get_by_id(session_id)
    if not target or not target["active"]:
        return jsonify({"error": "not_found"}), 404
    session_manager.end_session(target["ip_address"], "admin_revoked")
    return jsonify({"ok": True})


@api_bp.route("/users", methods=["GET"])
@admin_required
def list_users():
    return jsonify([_user_json(u) for u in auth_service.list_users()])


@api_bp.route("/users", methods=["POST"])
@admin_required
def create_user():
    payload = request.get_json(silent=True) or {}
    username = (payload.get("username") or "").strip()
    password = payload.get("password") or ""
    is_admin = bool(payload.get("isAdmin", False))
    try:
        user_id = auth_service.create_user(username, password, is_admin=is_admin)
    except auth_service.AuthError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(_user_json(auth_service.get_user(user_id))), 201


@api_bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id):
    user = auth_service.get_user(user_id)
    if not user:
        return jsonify({"error": "not_found"}), 404
    auth_service.set_disabled(user_id, not user["disabled"])
    return jsonify(_user_json(auth_service.get_user(user_id)))


@api_bp.route("/users/<int:user_id>", methods=["DELETE"])
@admin_required
def delete_user(user_id):
    if user_id == g.current_admin["id"]:
        return jsonify({"error": "cannot_delete_self"}), 400
    auth_service.delete_user(user_id)
    return jsonify({"ok": True})


@api_bp.route("/logs", methods=["GET"])
@admin_required
def logs():
    return jsonify(
        {
            "events": [_event_json(e) for e in metrics_logger.recent_events()],
            "sessions": [_session_json(s) for s in metrics_logger.session_history()],
        }
    )


@api_bp.route("/analytics", methods=["GET"])
@admin_required
def analytics():
    days = request.args.get("days", default=14, type=int)
    days = max(7, min(days, 90))
    return jsonify(metrics_logger.analytics_overview(days))
