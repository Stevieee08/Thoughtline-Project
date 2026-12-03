import logging

from flask import Flask

from .config import Config
from .errors import register_error_handlers
from .extensions import cors, db, limiter, migrate


def create_app(config_object=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_object)
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is not set. Copy .env.example to backend/.env and configure it.")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    db.init_app(app)
    migrate.init_app(app, db)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    limiter.init_app(app)
    limiter.enabled = app.config.get("RATELIMIT_ENABLED", True)

    from . import models  # noqa: F401  (register tables for migrations)
    from .routes import admin, ai, auth, customers, dashboard, employees, notifications, requests, similarity, sla

    app.register_blueprint(auth.bp, url_prefix="/api/auth")
    app.register_blueprint(dashboard.bp, url_prefix="/api/dashboard")
    app.register_blueprint(requests.bp, url_prefix="/api/requests")
    app.register_blueprint(customers.bp, url_prefix="/api/customers")
    app.register_blueprint(employees.bp, url_prefix="/api")
    app.register_blueprint(ai.bp, url_prefix="/api/ai")
    app.register_blueprint(admin.bp, url_prefix="/api")
    app.register_blueprint(sla.bp, url_prefix="/api")
    app.register_blueprint(similarity.bp, url_prefix="/api")
    app.register_blueprint(notifications.bp, url_prefix="/api")
    register_error_handlers(app)
    _register_cli(app)

    @app.after_request
    def _headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    return app


def _register_cli(app):
    import click

    @app.cli.command("sla-sweep")
    def sla_sweep():
        """Re-assess SLA risk for all open tickets (schedule via cron/Task Scheduler)."""
        from .services import sla_risk

        click.echo(sla_risk.sweep())

    @app.cli.command("embeddings-backfill")
    def embeddings_backfill():
        """Embed tickets that have no embedding yet and run duplicate detection for open tickets."""
        from .services import similarity_service

        click.echo(similarity_service.backfill())
