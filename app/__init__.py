from __future__ import annotations

import warnings
import os
from pathlib import Path
from secrets import token_urlsafe

import click
from email_validator import EmailNotValidError, validate_email
from flask import Flask, jsonify
from flask_wtf.csrf import generate_csrf
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from app.extensions import csrf, db, limiter, login_manager, migrate


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    if str(os.getenv("TRUST_PROXY", "false")).lower() in {"1", "true", "yes"}:
        # Trust exactly the single Caddy hop used by the bundled Compose deployment.
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=0, x_port=0, x_prefix=0)

    app.config.setdefault("SECRET_KEY", None)
    if not app.config.get("SECRET_KEY"):
        if app.config.get("APP_ENV") == "production":
            raise RuntimeError("SECRET_KEY is required when APP_ENV=production. Generate a long random value and store it privately.")
        app.config["SECRET_KEY"] = token_urlsafe(48)
        warnings.warn("No SECRET_KEY configured; a new local-only key was generated. Set SECRET_KEY in .env for stable development sessions.", RuntimeWarning)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    login_manager.init_app(app)
    setattr(login_manager, "login_view", "site.login")
    login_manager.login_message = "Please sign in to continue."
    login_manager.login_message_category = "info"
    csrf.init_app(app)
    limiter.init_app(app)
    migrate.init_app(app, db)

    from app.models import Reservation, User

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        if not user_id.isdigit():
            return None
        return db.session.get(User, int(user_id))

    from app.routes import site
    from app.services import format_phone_display, format_time_12h
    app.jinja_env.filters["time12"] = format_time_12h
    app.jinja_env.filters["phone_fmt"] = format_phone_display
    app.register_blueprint(site)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(), microphone=(self)")
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'self'; object-src 'none'; form-action 'self'; "
            "img-src 'self' data:; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "font-src 'self'; upgrade-insecure-requests" if app.config.get("APP_ENV") == "production"
            else "default-src 'self'; base-uri 'self'; object-src 'none'; form-action 'self'; img-src 'self' data:; script-src 'self'; style-src 'self'; connect-src 'self'; font-src 'self'",
        )
        if app.config.get("APP_ENV") == "production":
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if response.mimetype in {"text/html", "application/json"}:
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.get("/healthz")
    def healthz():
        return jsonify(status="ok", service="dinesphere"), 200

    @app.get("/manus-routes.json")
    def route_manifest():
        return jsonify(routes=[
            {"path": "/", "title": "DineSphere — Intelligent Restaurant Reservations"},
            {"path": "/signup", "title": "Create account"},
            {"path": "/login", "title": "Sign in"},
            {"path": "/dashboard", "title": "Your reservations"},
            {"path": "/reserve", "title": "Reserve a table"},
            {"path": "/admin", "title": "Restaurant analytics"},
        ])

    @app.cli.command("init-db")
    def init_db_command() -> None:
        """Create local development tables. Production deployments use `flask db upgrade`."""
        db.create_all()
        click.echo("Database tables are ready.")

    @app.cli.command("create-admin")
    @click.option("--email", default=None, help="The administrator email address.")
    def create_admin(email: str | None) -> None:
        """Create or explicitly promote a user to administrator (run from a trusted shell)."""
        from app.models import User
        email = email or click.prompt("Administrator email")
        password = click.prompt("Administrator passphrase", hide_input=True, confirmation_prompt=True)
        if len(password) < 12 or len(password) > 128:
            raise click.ClickException("Use a passphrase between 12 and 128 characters.")
        try:
            address = validate_email(email.strip(), check_deliverability=False).normalized.lower()
        except EmailNotValidError as exc:
            raise click.ClickException(f"Please enter a valid email address: {exc}") from exc
        user = User.query.filter_by(email=address).first()
        if user is None:
            user = User(email=address, role="admin")
            user.set_password(password)
            db.session.add(user)
        else:
            if not click.confirm(f"Promote the existing account {address} to admin?"):
                raise click.Abort()
            user.role = "admin"
            user.set_password(password)
        db.session.commit()
        click.echo(f"Administrator account ready for {address}.")

    @app.errorhandler(404)
    def not_found(_error):
        return "<h1>Page not found</h1><p><a href='/'>Return to DineSphere</a></p>", 404

    @app.errorhandler(500)
    def internal_error(_error):
        db.session.rollback()
        app.logger.exception("An internal application error occurred.")
        return "<h1>Something went wrong</h1><p>Your request was not completed. Please try again.</p>", 500

    @app.context_processor
    def inject_site_context():
        return {"restaurant_name": app.config["RESTAURANT_NAME"], "csrf_token": generate_csrf}

    return app
