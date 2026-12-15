import re
import secrets
from flask import Blueprint, current_app, render_template, request, redirect, url_for, flash, session, g
from werkzeug.security import generate_password_hash, check_password_hash
from ..db import get_db

bp = Blueprint("auth", __name__)
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


@bp.route("/register", methods=("GET", "POST"))
def register():
    if g.get("user"):
        return redirect(url_for("marketplace.index"))
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        city = request.form.get("city", "").strip()
        role = request.form.get("role", "customer")
        password = request.form.get("password", "")
        password2 = request.form.get("password_confirm", "")
        errors = []
        if len(name) < 2 or len(name) > 100:
            errors.append("Укажите имя длиной от 2 до 100 символов.")
        if not EMAIL_RE.match(email) or len(email) > 254:
            errors.append("Укажите корректный email.")
        if role not in ("customer", "specialist"):
            errors.append("Выберите корректный тип аккаунта.")
        if len(password) < 10:
            errors.append("Пароль должен содержать не менее 10 символов.")
        if password != password2:
            errors.append("Пароли не совпадают.")
        if not city or len(city) > 100:
            errors.append("Укажите город.")
        db = get_db()
        if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            errors.append("Аккаунт с таким email уже существует.")
        if errors:
            for error in errors:
                flash(error, "error")
            return render_template("auth/register.html", form=request.form)
        try:
            cursor = db.execute(
                "INSERT INTO users(email, password_hash, full_name, city, role) VALUES (?, ?, ?, ?, ?)",
                (email, generate_password_hash(password), name, city, role),
            )
            user_id = cursor.lastrowid
            if role == "specialist":
                db.execute("INSERT INTO specialist_profiles(user_id) VALUES (?)", (user_id,))
            db.commit()
        except Exception:
            db.rollback()
            flash("Не удалось создать аккаунт. Проверьте введённые данные.", "error")
            return render_template("auth/register.html", form=request.form)
        session.clear()
        session["user_id"] = user_id
        session["csrf_token"] = secrets.token_urlsafe(32)
        session.permanent = True
        flash("Аккаунт создан. Добро пожаловать!", "success")
        return redirect(url_for("workspace.dashboard"))
    return render_template("auth/register.html", form={})


@bp.route("/login", methods=("GET", "POST"))
def login():
    if g.get("user"):
        return redirect(url_for("marketplace.index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password) or not user["is_active"]:
            flash("Неверный email или пароль.", "error")
            return render_template("auth/login.html", email=email), 401
        session.clear()
        session["user_id"] = user["id"]
        session["csrf_token"] = secrets.token_urlsafe(32)
        session.permanent = True
        flash("Вы вошли в аккаунт.", "success")
        target = request.args.get("next", "")
        if target.startswith("/") and not target.startswith("//"):
            return redirect(target)
        return redirect(url_for("workspace.dashboard"))
    return render_template("auth/login.html", email="")


@bp.post("/logout")
def logout():
    session.clear()
    flash("Вы вышли из аккаунта.", "info")
    return redirect(url_for("marketplace.index"))
