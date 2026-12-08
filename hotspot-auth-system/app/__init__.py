from flask import Flask

from app.icons import icon
from db import init_db
from settings import load_config


def create_app():
    cfg = load_config()
    app = Flask(__name__)
    app.config["SECRET_KEY"] = cfg["flask"]["secret_key"]
    app.config["HOTSPOT_CONFIG"] = cfg
    app.jinja_env.globals["icon"] = icon

    init_db()

    from app.portal.routes import portal_bp
    from app.dashboard.routes import dashboard_bp
    from app.api.routes import api_bp

    app.register_blueprint(portal_bp)
    app.register_blueprint(dashboard_bp, url_prefix="/admin")
    app.register_blueprint(api_bp, url_prefix="/api")

    return app
