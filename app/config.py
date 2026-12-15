import os
import secrets
from datetime import timedelta
from pathlib import Path


def configure_app(app, overrides=None):
    instance = Path(app.instance_path)
    instance.mkdir(parents=True, exist_ok=True)
    production = os.getenv("FLASK_ENV") == "production"
    testing = (overrides or {}).get("TESTING", False)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY"),
        DATABASE_BACKEND="sqlite" if testing else os.getenv("DATABASE_BACKEND", "access"),
        DATABASE=os.getenv("DATABASE_PATH") or str(instance / "marketplace.sqlite3"),
        ACCESS_DATABASE=os.getenv("ACCESS_DATABASE_PATH") or str(instance / "marketplace.accdb"),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=production,
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        CSRF_ENABLED=True,
    )
    if overrides:
        app.config.update(overrides)
    if app.config["SECRET_KEY"]:
        return
    if production:
        raise RuntimeError("В production необходимо задать переменную SECRET_KEY.")

    path = instance / "secret_key"
    if not path.exists():
        with path.open("x", encoding="utf-8") as file:
            file.write(secrets.token_urlsafe(48))
        path.chmod(0o600)
    app.config["SECRET_KEY"] = path.read_text(encoding="utf-8").strip()
