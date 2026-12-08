from flask import Blueprint, redirect, render_template, request, url_for

from app.auth import service as auth_service
from app.session.manager import session_manager
from logging_ import metrics_logger

portal_bp = Blueprint("portal", __name__)


@portal_bp.route("/", methods=["GET"])
def index():
    ip_address = request.remote_addr
    active = session_manager.get_active_session(ip_address)
    if active:
        session_manager.touch(ip_address)
        return render_template("connected.html", session=active)
    return render_template("login.html", error=None)


@portal_bp.route("/login", methods=["POST"])
def login():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    ip_address = request.remote_addr

    user = auth_service.verify_user(username, password)
    if user is None:
        metrics_logger.log_login_failure(username, ip_address)
        return render_template("login.html", error="Incorrect username or password."), 401

    session_manager.start_session(user, ip_address)
    return redirect(url_for("portal.index"))


@portal_bp.route("/logout", methods=["POST"])
def logout():
    ip_address = request.remote_addr
    session_manager.end_session(ip_address, "user_logout")
    return redirect(url_for("portal.index"))
