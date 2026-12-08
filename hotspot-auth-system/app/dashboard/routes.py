from functools import wraps

from flask import Blueprint, redirect, render_template, request, session, url_for

from app.auth import service as auth_service
from app.session.manager import session_manager
from logging_ import metrics_logger

dashboard_bp = Blueprint("dashboard", __name__)


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_user_id"):
            return redirect(url_for("dashboard.login"))
        return view(*args, **kwargs)

    return wrapped


@dashboard_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("admin/login.html", error=None)

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    user = auth_service.verify_user(username, password)

    if user is None or not user["is_admin"]:
        metrics_logger.log_login_failure(f"admin:{username}", request.remote_addr)
        return render_template("admin/login.html", error="Invalid admin credentials."), 401

    session["admin_user_id"] = user["id"]
    session["admin_username"] = user["username"]
    return redirect(url_for("dashboard.home"))


@dashboard_bp.route("/logout", methods=["POST"])
def logout():
    session.pop("admin_user_id", None)
    session.pop("admin_username", None)
    return redirect(url_for("dashboard.login"))


@dashboard_bp.route("/", methods=["GET"])
@admin_required
def home():
    stats = metrics_logger.summary_stats()
    active_sessions = session_manager.list_active()
    return render_template("admin/dashboard.html", stats=stats, sessions=active_sessions)


@dashboard_bp.route("/sessions/<int:session_id>/revoke", methods=["POST"])
@admin_required
def revoke_session(session_id):
    target = session_manager.get_by_id(session_id)
    if target and target["active"]:
        session_manager.end_session(target["ip_address"], "admin_revoked")
    return redirect(url_for("dashboard.home"))


@dashboard_bp.route("/users", methods=["GET"])
@admin_required
def users():
    return render_template("admin/users.html", users=auth_service.list_users(), error=None)


@dashboard_bp.route("/users/create", methods=["POST"])
@admin_required
def create_user():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    is_admin = request.form.get("is_admin") == "on"
    try:
        auth_service.create_user(username, password, is_admin=is_admin)
    except auth_service.AuthError as exc:
        return render_template("admin/users.html", users=auth_service.list_users(), error=str(exc)), 400
    return redirect(url_for("dashboard.users"))


@dashboard_bp.route("/users/<int:user_id>/toggle", methods=["POST"])
@admin_required
def toggle_user(user_id):
    user = auth_service.get_user(user_id)
    if user:
        auth_service.set_disabled(user_id, not user["disabled"])
    return redirect(url_for("dashboard.users"))


@dashboard_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    if user_id != session.get("admin_user_id"):
        auth_service.delete_user(user_id)
    return redirect(url_for("dashboard.users"))


@dashboard_bp.route("/logs", methods=["GET"])
@admin_required
def logs():
    return render_template(
        "admin/logs.html",
        events=metrics_logger.recent_events(),
        history=metrics_logger.session_history(),
    )


@dashboard_bp.route("/analytics", methods=["GET"])
@admin_required
def analytics():
    days = request.args.get("days", default=14, type=int)
    days = max(7, min(days, 90))
    return render_template(
        "admin/analytics.html",
        analytics=metrics_logger.analytics_overview(days),
        selected_days=days,
    )
