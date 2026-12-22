import hmac
import secrets

from flask import Flask, abort, current_app, g, jsonify, render_template, request, session

from . import cli, db
from .config import configure_app
from .db import get_db
from .db.queries import QUERIES
from .routes import admin, auth, marketplace, workspace
from project_api import ExchangeAPIError, convert_rub_usd, current_mode, rub_usd_rate
import requests


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    configure_app(app, test_config)
    db.init_app(app)
    cli.init_app(app)

    app.register_blueprint(auth.bp)
    app.register_blueprint(marketplace.bp)
    app.register_blueprint(workspace.bp)
    app.register_blueprint(admin.bp)

    @app.get("/api/v1")
    def api_index():
        return jsonify({
            "name": "Дело рядом API",
            "version": "1.0",
            "endpoints": {
                "health": "/api/v1/health",
                "rub_usd_rate": "/api/v1/exchange/rub-usd",
                "conversion": "/api/v1/exchange/rub-usd?amount=1500&maximum=2500",
            },
        })

    @app.get("/api/v1/health")
    def api_health():
        try:
            row = get_db().execute("SELECT COUNT(*) FROM categories").fetchone()
            return jsonify({
                "status": "ok",
                "database": "connected",
                "backend": current_app.config.get("DATABASE_BACKEND", "access"),
                "categories": int(row[0]),
                "saved_queries": len(QUERIES),
                "api_mode": current_mode(),
            })
        except Exception as exc:
            current_app.logger.exception("Health check failed")
            return jsonify({"status": "error", "database": "unavailable"}), 503

    @app.get("/api/v1/exchange/rub-usd")
    def api_rub_usd():
        amount = request.args.get("amount")
        maximum = request.args.get("maximum")
        if maximum is not None and amount is None:
            return jsonify({"error": "Параметр maximum требует amount."}), 400
        try:
            result = convert_rub_usd(amount, maximum) if amount is not None else rub_usd_rate()
            result = {key: (str(value) if key == "rate" else value) for key, value in result.items()}
            return jsonify(result)
        except (ValueError, TypeError) as exc:
            return jsonify({"error": str(exc)}), 400
        except (requests.RequestException, ExchangeAPIError, KeyError) as exc:
            current_app.logger.warning("Exchange API unavailable: %s", exc)
            return jsonify({"error": "Внешний сервис курса временно недоступен.", "source": "Frankfurter"}), 503

    @app.before_request
    def csrf_protect():
        if request.method == "POST" and app.config.get("CSRF_ENABLED", True):
            token = session.get("csrf_token", "")
            submitted = request.form.get("_csrf", "")
            if not token or not submitted or not hmac.compare_digest(token, submitted):
                abort(400, description="Сессия формы устарела. Обновите страницу и повторите действие.")

    @app.before_request
    def load_logged_in_user():
        user_id = session.get("user_id")
        g.user = None
        if user_id is not None:
            g.user = get_db().execute(
                "SELECT id, email, full_name, phone, city, role, is_active, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            if g.user is None or not g.user["is_active"]:
                session.clear()
                g.user = None

    def specialist_photo_key(headline):
        value = (headline or "").lower()
        rules = (
            (("дизайн", "разработ", "ux", "програм"), "design-dev"),
            (("репет", "обуч", "учител", "математ"), "tutoring"),
            (("уборк", "клининг", "дом"), "cleaning"),
            (("фото", "видео", "съём", "съем"), "photo-video"),
            (("красот", "парикмах", "стилист", "визаж"), "beauty"),
            (("достав", "курьер", "перевоз", "переезд"), "delivery"),
            (("компьют", "ноутбук", "сет", "техник"), "computer-help"),
            (("мастер", "ремонт", "мебел", "сантех", "электрик"), "repair"),
        )
        for words, key in rules:
            if any(word in value for word in words):
                return key
        return "repair"

    def category_photo_key(slug):
        value = (slug or "").strip().lower()
        direct = {
            "remont", "home", "education", "design-dev", "beauty",
            "photo-video", "delivery", "business", "computer-help", "other",
            "repair", "cleaning", "tutoring",
        }
        if value in direct:
            return value
        aliases = {
            "furniture-assembly": "remont",
            "deep-cleaning": "cleaning",
            "exam-prep": "tutoring",
            "web-design": "design-dev",
            "pc-networks": "computer-help",
        }
        return aliases.get(value, "other")

    @app.context_processor
    def inject_globals():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        user = g.get("user")
        unread = 0
        if user:
            unread = get_db().execute(
                "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0", (user["id"],)
            ).fetchone()[0]
        return {
            "csrf_token": session["csrf_token"],
            "current_user": user,
            "unread_notifications": unread,
            "specialist_photo_key": specialist_photo_key,
            "category_photo_key": category_photo_key,
        }

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data: https:; style-src 'self'; script-src 'self'; "
            "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        )
        return response

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(500)
    def handle_error(error):
        code = getattr(error, "code", 500)
        message = getattr(error, "description", "Произошла внутренняя ошибка.")
        if code >= 500:
            current_app.logger.exception("Unhandled application error")
        return render_template("error.html", code=code, message=message), code

    return app
