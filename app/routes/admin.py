from __future__ import annotations

import csv
import io
import re
from pathlib import Path

from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    url_for,
)
from werkzeug.security import generate_password_hash

from ..db import get_db
from ..db.queries import (
    DEFAULT_QUERY_NAME,
    QUERIES,
    QUERY_INFO,
    REPORTS_QUERY_NAME,
    install_access_queries,
)
from ..security import roles_required

bp = Blueprint("admin", __name__, url_prefix="/admin")

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,79}$")
ALLOWED_ROLES = ("customer", "specialist", "admin")
ALLOWED_UNITS = ("за услугу", "в час", "в день")
ALLOWED_TASK_STATUSES = ("open", "in_progress", "completed", "cancelled")
ALLOWED_PROPOSAL_STATUSES = ("pending", "accepted", "rejected", "withdrawn")
ALLOWED_ORDER_STATUSES = ("active", "completion_requested", "completed", "cancelled")
ALLOWED_REPORT_STATUSES = ("new", "reviewing", "resolved", "rejected")
ALLOWED_RESPONSE_TIMES = ("В течение часа", "В течение дня", "В течение 2 дней", "По договорённости")

TABLE_META = (
    ("users", "Пользователи"),
    ("categories", "Категории"),
    ("specialist_profiles", "Профили специалистов"),
    ("services", "Услуги"),
    ("tasks", "Задания"),
    ("proposals", "Отклики"),
    ("orders", "Заказы"),
    ("messages", "Сообщения"),
    ("reviews", "Отзывы"),
    ("favorites", "Избранное"),
    ("notifications", "Уведомления"),
    ("reports", "Жалобы"),
    ("admin_actions", "Журнал администратора"),
)


def _log_action(db, action: str, target_type: str, target_id: int, details: str = "") -> None:
    db.execute(
        "INSERT INTO admin_actions(admin_id,[action],target_type,target_id,details) VALUES (?,?,?,?,?)",
        (g.user["id"], action[:80], target_type[:50], int(target_id), details[:1500]),
    )


def _format_cell(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".")
    if hasattr(value, "isoformat"):
        return value.isoformat(sep=" ") if hasattr(value, "hour") else value.isoformat()
    return str(value)


@bp.get("/")
@roles_required("admin")
def index():
    db = get_db()
    stats = {
        "users": db.execute("SELECT Count(*) FROM users").fetchone()[0],
        "specialists": db.execute("SELECT Count(*) FROM users WHERE role='specialist'").fetchone()[0],
        "categories": db.execute("SELECT Count(*) FROM categories").fetchone()[0],
        "services": db.execute("SELECT Count(*) FROM services").fetchone()[0],
        "tasks": db.execute("SELECT Count(*) FROM tasks").fetchone()[0],
        "proposals": db.execute("SELECT Count(*) FROM proposals").fetchone()[0],
        "active_orders": db.execute(
            "SELECT Count(*) FROM orders WHERE status IN ('active','completion_requested')"
        ).fetchone()[0],
        "completed_orders": db.execute("SELECT Count(*) FROM orders WHERE status='completed'").fetchone()[0],
        "reviews": db.execute("SELECT Count(*) FROM reviews").fetchone()[0],
        "new_reports": db.execute("SELECT Count(*) FROM reports WHERE status IN ('new','reviewing')").fetchone()[0],
        "unread_notifications": db.execute("SELECT Count(*) FROM notifications WHERE is_read=0").fetchone()[0],
        "queries": len(QUERIES),
    }
    users = db.execute(
        "SELECT TOP 10 id,full_name,email,city,role,is_active,created_at FROM users ORDER BY created_at DESC"
    ).fetchall()
    reports = db.execute(f"SELECT TOP 8 * FROM [{REPORTS_QUERY_NAME}]").fetchall()
    actions = db.execute(
        "SELECT TOP 8 a.id,a.[action] AS action_name,a.target_type,a.target_id,a.details,a.created_at,"
        "u.full_name AS admin_name "
        "FROM admin_actions AS a INNER JOIN users AS u ON a.admin_id=u.id "
        "ORDER BY a.created_at DESC"
    ).fetchall()
    return render_template("admin/index.html", stats=stats, users=users, reports=reports, actions=actions)


@bp.get("/users")
@roles_required("admin")
def users():
    db = get_db()
    q = request.args.get("q", "").strip()[:100]
    role = request.args.get("role", "").strip()
    status = request.args.get("status", "").strip()
    where = ["1=1"]
    params = []
    if q:
        where.append("(u.full_name LIKE ? OR u.email LIKE ? OR u.city LIKE ?)")
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    if role in ALLOWED_ROLES:
        where.append("u.role = ?")
        params.append(role)
    if status == "active":
        where.append("u.is_active = 1")
    elif status == "blocked":
        where.append("u.is_active = 0")

    rows = db.execute(
        f"""SELECT u.id,u.email,u.full_name,u.phone,u.city,u.role,u.is_active,u.created_at,
                   sp.headline,sp.experience_years
            FROM users AS u LEFT JOIN specialist_profiles AS sp ON u.id=sp.user_id
            WHERE {' AND '.join(where)}
            ORDER BY u.created_at DESC""",
        params,
    ).fetchall()
    return render_template("admin/users.html", users=rows, q=q, role=role, status=status)


@bp.post("/users/create")
@roles_required("admin")
def create_user():
    db = get_db()
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()[:40] or None
    city = request.form.get("city", "").strip()[:100]
    role = request.form.get("role", "customer").strip()
    password = request.form.get("password", "")
    headline = request.form.get("headline", "").strip()[:180]

    if not 2 <= len(full_name) <= 100 or not EMAIL_RE.match(email) or len(email) > 254:
        flash("Проверьте ФИО и корректность email.", "error")
        return redirect(url_for("admin.users"))
    if role not in ALLOWED_ROLES:
        flash("Указана недопустимая роль.", "error")
        return redirect(url_for("admin.users"))
    if len(password) < 8:
        flash("Пароль должен содержать не менее 8 символов.", "error")
        return redirect(url_for("admin.users"))
    if db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
        flash("Пользователь с таким email уже существует.", "error")
        return redirect(url_for("admin.users"))

    try:
        cur = db.execute(
            "INSERT INTO users(email,password_hash,full_name,phone,city,role) VALUES (?,?,?,?,?,?)",
            (email, generate_password_hash(password), full_name, phone, city, role),
        )
        new_id = cur.lastrowid
        if role == "specialist":
            db.execute(
                "INSERT INTO specialist_profiles(user_id,headline) VALUES (?,?)",
                (new_id, headline or "Специалист сервиса"),
            )
        _log_action(db, "create_user", "user", new_id, f"{email} ({role})")
        db.commit()
        flash("Пользователь создан.", "success")
    except Exception:
        db.rollback()
        flash("Не удалось создать пользователя.", "error")
    return redirect(url_for("admin.users"))


@bp.route("/users/<int:user_id>/edit", methods=("GET", "POST"))
@roles_required("admin")
def edit_user(user_id):
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        abort(404)
    profile = db.execute("SELECT * FROM specialist_profiles WHERE user_id=?", (user_id,)).fetchone()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()[:40] or None
        city = request.form.get("city", "").strip()[:100]
        role = request.form.get("role", user["role"]).strip()
        is_active = 1 if request.form.get("is_active") == "1" else 0
        new_password = request.form.get("new_password", "").strip()

        if user_id == g.user["id"] and (not is_active or role != "admin"):
            flash("Нельзя заблокировать собственный аккаунт или снять с себя роль администратора.", "error")
            return redirect(url_for("admin.edit_user", user_id=user_id))
        if not 2 <= len(full_name) <= 100 or not EMAIL_RE.match(email) or role not in ALLOWED_ROLES:
            flash("Проверьте корректность имени, email и роли.", "error")
            return render_template("admin/user_edit.html", user=user, profile=profile)
        conflict = db.execute("SELECT id FROM users WHERE email=? AND id<>?", (email, user_id)).fetchone()
        if conflict:
            flash("Этот email уже занят другим пользователем.", "error")
            return render_template("admin/user_edit.html", user=user, profile=profile)
        if new_password and len(new_password) < 8:
            flash("Новый пароль должен содержать не менее 8 символов.", "error")
            return render_template("admin/user_edit.html", user=user, profile=profile)

        try:
            db.execute(
                "UPDATE users SET full_name=?,email=?,phone=?,city=?,role=?,is_active=?,updated_at=Now() WHERE id=?",
                (full_name, email, phone, city, role, is_active, user_id),
            )
            if new_password:
                db.execute(
                    "UPDATE users SET password_hash=?,updated_at=Now() WHERE id=?",
                    (generate_password_hash(new_password), user_id),
                )
            if role == "specialist":
                headline = request.form.get("headline", "").strip()[:180]
                about = request.form.get("about", "").strip()[:2000]
                years = request.form.get("experience_years", type=int)
                if years is None or not 0 <= years <= 60:
                    years = 0
                response_time = request.form.get("response_time", "В течение дня")
                if response_time not in ALLOWED_RESPONSE_TIMES:
                    response_time = "В течение дня"
                if profile:
                    db.execute(
                        "UPDATE specialist_profiles SET headline=?,about=?,experience_years=?,response_time=?,updated_at=Now() WHERE user_id=?",
                        (headline, about, years, response_time, user_id),
                    )
                else:
                    db.execute(
                        "INSERT INTO specialist_profiles(user_id,headline,about,experience_years,response_time) VALUES (?,?,?,?,?)",
                        (user_id, headline, about, years, response_time),
                    )
            _log_action(db, "update_user", "user", user_id, f"{email} ({role}, active={is_active})")
            db.commit()
            flash("Данные пользователя сохранены.", "success")
            return redirect(url_for("admin.users"))
        except Exception:
            db.rollback()
            flash("Не удалось сохранить изменения пользователя.", "error")

    return render_template("admin/user_edit.html", user=user, profile=profile)


@bp.post("/users/<int:user_id>/toggle")
@roles_required("admin")
def toggle_user(user_id):
    if user_id == g.user["id"]:
        flash("Нельзя заблокировать собственную учётную запись.", "error")
        return redirect(request.referrer or url_for("admin.users"))
    db = get_db()
    user = db.execute("SELECT id,is_active,role FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        abort(404)
    active = 0 if user["is_active"] else 1
    db.execute("UPDATE users SET is_active=?,updated_at=Now() WHERE id=?", (active, user_id))
    _log_action(db, "activate" if active else "deactivate", "user", user_id, "Изменение статуса пользователя")
    db.commit()
    flash("Статус пользователя обновлён.", "success")
    return redirect(request.referrer or url_for("admin.users"))


@bp.post("/users/<int:user_id>/delete")
@roles_required("admin")
def delete_user(user_id):
    if user_id == g.user["id"]:
        flash("Нельзя удалить собственную учётную запись.", "error")
        return redirect(url_for("admin.users"))
    db = get_db()
    user = db.execute("SELECT id,email FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        abort(404)
    blockers = []
    for table, col, label in (
        ("tasks", "customer_id", "задания"),
        ("orders", "customer_id", "заказы (заказчик)"),
        ("orders", "specialist_id", "заказы (исполнитель)"),
        ("messages", "sender_id", "сообщения"),
        ("reviews", "reviewer_id", "оставленные отзывы"),
        ("reviews", "reviewee_id", "полученные отзывы"),
        ("reports", "reporter_id", "жалобы"),
        ("admin_actions", "admin_id", "записи журнала"),
    ):
        cnt = db.execute(f"SELECT Count(*) FROM {table} WHERE {col}=?", (user_id,)).fetchone()[0]
        if cnt:
            blockers.append(f"{label} ({cnt})")
    if blockers:
        flash(
            "Нельзя удалить пользователя: есть связанные записи — "
            + ", ".join(blockers)
            + ". Используйте блокировку.",
            "error",
        )
        return redirect(url_for("admin.users"))
    try:
        db.execute("DELETE FROM users WHERE id=?", (user_id,))
        _log_action(db, "delete_user", "user", user_id, user["email"])
        db.commit()
        flash("Пользователь удалён.", "success")
    except Exception:
        db.rollback()
        flash("Не удалось удалить пользователя из-за связей в базе данных.", "error")
    return redirect(url_for("admin.users"))


@bp.get("/categories")
@roles_required("admin")
def categories():
    db = get_db()
    rows = db.execute(
        """SELECT c.id,c.parent_id,c.name,c.slug,c.description,c.sort_order,c.is_active,
                  p.name AS parent_name,
                  (SELECT Count(*) FROM services AS s WHERE s.category_id=c.id) AS services_count,
                  (SELECT Count(*) FROM tasks AS t WHERE t.category_id=c.id) AS tasks_count
           FROM categories AS c LEFT JOIN categories AS p ON c.parent_id=p.id
           ORDER BY c.sort_order ASC, c.name ASC"""
    ).fetchall()
    return render_template("admin/categories.html", categories=rows)


@bp.post("/categories/create")
@roles_required("admin")
def create_category():
    db = get_db()
    name = request.form.get("name", "").strip()[:120]
    slug = request.form.get("slug", "").strip().lower()[:80]
    description = request.form.get("description", "").strip()[:1500]
    sort_order = request.form.get("sort_order", type=int)
    if sort_order is None:
        sort_order = 100
    parent_id = request.form.get("parent_id", type=int) or None

    if len(name) < 2 or not SLUG_RE.match(slug):
        flash("Укажите название (от 2 символов) и латинский slug (например, plumbing-work).", "error")
        return redirect(url_for("admin.categories"))
    if db.execute("SELECT 1 FROM categories WHERE name=? OR slug=?", (name, slug)).fetchone():
        flash("Категория с таким названием или slug уже существует.", "error")
        return redirect(url_for("admin.categories"))
    if parent_id and not db.execute("SELECT 1 FROM categories WHERE id=?", (parent_id,)).fetchone():
        parent_id = None

    try:
        cur = db.execute(
            "INSERT INTO categories(parent_id,name,slug,description,sort_order,is_active) VALUES (?,?,?,?,?,1)",
            (parent_id, name, slug, description, sort_order),
        )
        _log_action(db, "create_category", "category", cur.lastrowid, f"{name} ({slug})")
        db.commit()
        flash("Категория добавлена.", "success")
    except Exception:
        db.rollback()
        flash("Не удалось создать категорию.", "error")
    return redirect(url_for("admin.categories"))


@bp.route("/categories/<int:category_id>/edit", methods=("GET", "POST"))
@roles_required("admin")
def edit_category(category_id):
    db = get_db()
    category = db.execute("SELECT * FROM categories WHERE id=?", (category_id,)).fetchone()
    if not category:
        abort(404)
    parents = db.execute(
        "SELECT id,name FROM categories WHERE id<>? ORDER BY sort_order,name", (category_id,)
    ).fetchall()

    if request.method == "POST":
        name = request.form.get("name", "").strip()[:120]
        slug = request.form.get("slug", "").strip().lower()[:80]
        description = request.form.get("description", "").strip()[:1500]
        sort_order = request.form.get("sort_order", type=int)
        if sort_order is None:
            sort_order = 0
        parent_id = request.form.get("parent_id", type=int) or None
        is_active = 1 if request.form.get("is_active") == "1" else 0
        if parent_id == category_id:
            parent_id = None

        if len(name) < 2 or not SLUG_RE.match(slug):
            flash("Проверьте название и slug категории.", "error")
            return render_template("admin/category_edit.html", category=category, parents=parents)
        conflict = db.execute(
            "SELECT id FROM categories WHERE (name=? OR slug=?) AND id<>?", (name, slug, category_id)
        ).fetchone()
        if conflict:
            flash("Другая категория уже использует это название или slug.", "error")
            return render_template("admin/category_edit.html", category=category, parents=parents)
        try:
            db.execute(
                "UPDATE categories SET parent_id=?,name=?,slug=?,description=?,sort_order=?,is_active=? WHERE id=?",
                (parent_id, name, slug, description, sort_order, is_active, category_id),
            )
            _log_action(db, "update_category", "category", category_id, f"{name} ({slug})")
            db.commit()
            flash("Категория обновлена.", "success")
            return redirect(url_for("admin.categories"))
        except Exception:
            db.rollback()
            flash("Не удалось обновить категорию.", "error")

    return render_template("admin/category_edit.html", category=category, parents=parents)


@bp.post("/categories/<int:category_id>/toggle")
@roles_required("admin")
def toggle_category(category_id):
    db = get_db()
    cat = db.execute("SELECT id,name,is_active FROM categories WHERE id=?", (category_id,)).fetchone()
    if not cat:
        abort(404)
    new_val = 0 if cat["is_active"] else 1
    db.execute("UPDATE categories SET is_active=? WHERE id=?", (new_val, category_id))
    _log_action(db, "toggle_category", "category", category_id, f"{cat['name']} -> {new_val}")
    db.commit()
    flash("Статус категории обновлён.", "success")
    return redirect(url_for("admin.categories"))


@bp.post("/categories/<int:category_id>/delete")
@roles_required("admin")
def delete_category(category_id):
    db = get_db()
    cat = db.execute("SELECT id,name FROM categories WHERE id=?", (category_id,)).fetchone()
    if not cat:
        abort(404)
    srv = db.execute("SELECT Count(*) FROM services WHERE category_id=?", (category_id,)).fetchone()[0]
    tsk = db.execute("SELECT Count(*) FROM tasks WHERE category_id=?", (category_id,)).fetchone()[0]
    if srv or tsk:
        flash(
            f"Нельзя удалить категорию «{cat['name']}»: к ней привязано услуг — {srv}, заданий — {tsk}. "
            "Её можно скрыть.",
            "error",
        )
        return redirect(url_for("admin.categories"))
    db.execute("DELETE FROM categories WHERE id=?", (category_id,))
    _log_action(db, "delete_category", "category", category_id, cat["name"])
    db.commit()
    flash("Категория удалена.", "success")
    return redirect(url_for("admin.categories"))


@bp.get("/services")
@roles_required("admin")
def services():
    db = get_db()
    q = request.args.get("q", "").strip()[:100]
    category_id = request.args.get("category", type=int)
    where = ["1=1"]
    params = []
    if q:
        where.append("(s.title LIKE ? OR u.full_name LIKE ?)")
        params.extend([f"%{q}%", f"%{q}%"])
    if category_id:
        where.append("s.category_id = ?")
        params.append(category_id)

    rows = db.execute(
        f"""SELECT s.id,s.title,s.description,s.price_from,s.price_unit,s.is_active,s.created_at,
                   u.full_name AS specialist_name,c.name AS category_name
            FROM (services AS s INNER JOIN users AS u ON s.specialist_id=u.id)
            INNER JOIN categories AS c ON s.category_id=c.id
            WHERE {' AND '.join(where)}
            ORDER BY s.created_at DESC""",
        params,
    ).fetchall()
    all_categories = db.execute("SELECT id,name FROM categories ORDER BY sort_order,name").fetchall()
    specialists = db.execute(
        "SELECT u.id,u.full_name FROM specialist_profiles AS sp "
        "INNER JOIN users AS u ON sp.user_id=u.id ORDER BY u.full_name"
    ).fetchall()
    return render_template(
        "admin/services.html",
        services=rows,
        categories=all_categories,
        specialists=specialists,
        q=q,
        category_id=category_id,
    )


@bp.post("/services/create")
@roles_required("admin")
def create_service():
    db = get_db()
    specialist_id = request.form.get("specialist_id", type=int)
    category_id = request.form.get("category_id", type=int)
    title = request.form.get("title", "").strip()[:140]
    description = request.form.get("description", "").strip()[:2000]
    price_from = request.form.get("price_from", type=int)
    price_unit = request.form.get("price_unit", "за услугу")

    if (
        not specialist_id
        or not category_id
        or len(title) < 3
        or price_from is None
        or price_from < 0
        or price_unit not in ALLOWED_UNITS
        or not db.execute("SELECT 1 FROM specialist_profiles WHERE user_id=?", (specialist_id,)).fetchone()
        or not db.execute("SELECT 1 FROM categories WHERE id=?", (category_id,)).fetchone()
    ):
        flash("Проверьте специалиста, категорию, название и цену услуги.", "error")
        return redirect(url_for("admin.services"))

    cur = db.execute(
        "INSERT INTO services(specialist_id,category_id,title,description,price_from,price_unit,is_active) "
        "VALUES (?,?,?,?,?,?,1)",
        (specialist_id, category_id, title, description, price_from, price_unit),
    )
    _log_action(db, "create_service", "service", cur.lastrowid, title)
    db.commit()
    flash("Услуга добавлена.", "success")
    return redirect(url_for("admin.services"))


@bp.route("/services/<int:service_id>/edit", methods=("GET", "POST"))
@roles_required("admin")
def edit_service(service_id):
    db = get_db()
    service = db.execute("SELECT * FROM services WHERE id=?", (service_id,)).fetchone()
    if not service:
        abort(404)
    all_categories = db.execute("SELECT id,name FROM categories ORDER BY sort_order,name").fetchall()
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:140]
        description = request.form.get("description", "").strip()[:2000]
        category_id = request.form.get("category_id", type=int)
        price_from = request.form.get("price_from", type=int)
        price_unit = request.form.get("price_unit", "за услугу")
        is_active = 1 if request.form.get("is_active") == "1" else 0
        if (
            len(title) < 3
            or price_from is None
            or price_from < 0
            or price_unit not in ALLOWED_UNITS
            or not db.execute("SELECT 1 FROM categories WHERE id=?", (category_id,)).fetchone()
        ):
            flash("Проверьте поля услуги.", "error")
            return render_template("admin/service_edit.html", service=service, categories=all_categories)
        db.execute(
            "UPDATE services SET title=?,description=?,category_id=?,price_from=?,price_unit=?,is_active=? WHERE id=?",
            (title, description, category_id, price_from, price_unit, is_active, service_id),
        )
        _log_action(db, "update_service", "service", service_id, title)
        db.commit()
        flash("Услуга обновлена.", "success")
        return redirect(url_for("admin.services"))
    return render_template("admin/service_edit.html", service=service, categories=all_categories)


@bp.post("/services/<int:service_id>/toggle")
@roles_required("admin")
def toggle_service(service_id):
    db = get_db()
    srv = db.execute("SELECT id,title,is_active FROM services WHERE id=?", (service_id,)).fetchone()
    if not srv:
        abort(404)
    new_val = 0 if srv["is_active"] else 1
    db.execute("UPDATE services SET is_active=? WHERE id=?", (new_val, service_id))
    _log_action(db, "toggle_service", "service", service_id, f"{srv['title']} -> {new_val}")
    db.commit()
    flash("Видимость услуги изменена.", "success")
    return redirect(url_for("admin.services"))


@bp.post("/services/<int:service_id>/delete")
@roles_required("admin")
def delete_service(service_id):
    db = get_db()
    srv = db.execute("SELECT id,title FROM services WHERE id=?", (service_id,)).fetchone()
    if not srv:
        abort(404)
    db.execute("DELETE FROM services WHERE id=?", (service_id,))
    _log_action(db, "delete_service", "service", service_id, srv["title"])
    db.commit()
    flash("Услуга удалена.", "success")
    return redirect(url_for("admin.services"))


@bp.get("/tasks")
@roles_required("admin")
def tasks():
    db = get_db()
    q = request.args.get("q", "").strip()[:100]
    status = request.args.get("status", "").strip()
    category_id = request.args.get("category", type=int)
    where = ["1=1"]
    params = []
    if q:
        where.append("(t.title LIKE ? OR t.city LIKE ? OR u.full_name LIKE ?)")
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    if status in ALLOWED_TASK_STATUSES:
        where.append("t.status = ?")
        params.append(status)
    if category_id:
        where.append("t.category_id = ?")
        params.append(category_id)

    rows = db.execute(
        f"""SELECT t.id,t.title,t.city,t.budget_min,t.budget_max,t.deadline,t.status,t.created_at,
                   u.full_name AS customer_name,c.name AS category_name,
                   (SELECT Count(*) FROM proposals AS p WHERE p.task_id=t.id) AS proposals_count
            FROM (tasks AS t INNER JOIN users AS u ON t.customer_id=u.id)
            INNER JOIN categories AS c ON t.category_id=c.id
            WHERE {' AND '.join(where)}
            ORDER BY t.created_at DESC""",
        params,
    ).fetchall()
    all_categories = db.execute("SELECT id,name FROM categories ORDER BY sort_order,name").fetchall()
    customers = db.execute("SELECT id,full_name,email FROM users WHERE role='customer' ORDER BY full_name").fetchall()
    return render_template(
        "admin/tasks.html",
        tasks=rows,
        categories=all_categories,
        customers=customers,
        q=q,
        status=status,
        category_id=category_id,
    )


@bp.post("/tasks/create")
@roles_required("admin")
def create_task():
    db = get_db()
    customer_id = request.form.get("customer_id", type=int)
    category_id = request.form.get("category_id", type=int)
    title = request.form.get("title", "").strip()[:160]
    description = request.form.get("description", "").strip()[:5000]
    city = request.form.get("city", "").strip()[:100]
    budget_min = request.form.get("budget_min", type=int)
    budget_max = request.form.get("budget_max", type=int)
    deadline = request.form.get("deadline", "").strip()[:10] or None

    if (
        not customer_id
        or not category_id
        or len(title) < 5
        or len(description) < 10
        or not city
        or not db.execute("SELECT 1 FROM users WHERE id=?", (customer_id,)).fetchone()
        or not db.execute("SELECT 1 FROM categories WHERE id=?", (category_id,)).fetchone()
    ):
        flash("Проверьте заказчика, категорию, название, город и описание задания.", "error")
        return redirect(url_for("admin.tasks"))
    if budget_min is not None and budget_max is not None and budget_min > budget_max:
        flash("Минимальный бюджет не может быть больше максимального.", "error")
        return redirect(url_for("admin.tasks"))

    cur = db.execute(
        "INSERT INTO tasks(customer_id,category_id,title,description,city,budget_min,budget_max,deadline,status) "
        "VALUES (?,?,?,?,?,?,?,?,'open')",
        (customer_id, category_id, title, description, city, budget_min, budget_max, deadline),
    )
    _log_action(db, "create_task", "task", cur.lastrowid, title)
    db.commit()
    flash("Задание создано.", "success")
    return redirect(url_for("admin.tasks"))


@bp.route("/tasks/<int:task_id>/edit", methods=("GET", "POST"))
@roles_required("admin")
def edit_task(task_id):
    db = get_db()
    task = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not task:
        abort(404)
    all_categories = db.execute("SELECT id,name FROM categories ORDER BY sort_order,name").fetchall()
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:160]
        description = request.form.get("description", "").strip()[:5000]
        city = request.form.get("city", "").strip()[:100]
        category_id = request.form.get("category_id", type=int)
        budget_min = request.form.get("budget_min", type=int)
        budget_max = request.form.get("budget_max", type=int)
        deadline = request.form.get("deadline", "").strip()[:10] or None
        status = request.form.get("status", task["status"]).strip()
        if (
            len(title) < 5
            or len(description) < 10
            or not city
            or status not in ALLOWED_TASK_STATUSES
            or not db.execute("SELECT 1 FROM categories WHERE id=?", (category_id,)).fetchone()
        ):
            flash("Проверьте поля задания.", "error")
            return render_template("admin/task_edit.html", task=task, categories=all_categories)
        if budget_min is not None and budget_max is not None and budget_min > budget_max:
            flash("Минимальный бюджет не может быть больше максимального.", "error")
            return render_template("admin/task_edit.html", task=task, categories=all_categories)
        db.execute(
            "UPDATE tasks SET title=?,description=?,city=?,category_id=?,budget_min=?,budget_max=?,"
            "deadline=?,status=?,updated_at=Now() WHERE id=?",
            (title, description, city, category_id, budget_min, budget_max, deadline, status, task_id),
        )
        _log_action(db, "update_task", "task", task_id, f"{title} ({status})")
        db.commit()
        flash("Задание обновлено.", "success")
        return redirect(url_for("admin.tasks"))
    return render_template("admin/task_edit.html", task=task, categories=all_categories)


@bp.post("/tasks/<int:task_id>/delete")
@roles_required("admin")
def delete_task(task_id):
    db = get_db()
    task = db.execute("SELECT id,title FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not task:
        abort(404)
    if db.execute("SELECT 1 FROM orders WHERE task_id=?", (task_id,)).fetchone():
        flash("Нельзя удалить задание, по которому уже оформлен заказ. Измените его статус.", "error")
        return redirect(url_for("admin.tasks"))
    db.execute("DELETE FROM tasks WHERE id=?", (task_id,))
    _log_action(db, "delete_task", "task", task_id, task["title"])
    db.commit()
    flash("Задание удалено.", "success")
    return redirect(url_for("admin.tasks"))


@bp.get("/proposals")
@roles_required("admin")
def proposals():
    db = get_db()
    status = request.args.get("status", "").strip()
    where = ["1=1"]
    params = []
    if status in ALLOWED_PROPOSAL_STATUSES:
        where.append("p.status = ?")
        params.append(status)
    rows = db.execute(
        f"""SELECT p.id,p.task_id,p.price,p.estimated_days,p.status,p.cover_letter,p.created_at,
                   t.title AS task_title,u.full_name AS specialist_name
            FROM (proposals AS p INNER JOIN tasks AS t ON p.task_id=t.id)
            INNER JOIN users AS u ON p.specialist_id=u.id
            WHERE {' AND '.join(where)}
            ORDER BY p.created_at DESC""",
        params,
    ).fetchall()
    return render_template("admin/proposals.html", proposals=rows, status=status)


@bp.post("/proposals/<int:proposal_id>/status")
@roles_required("admin")
def update_proposal_status(proposal_id):
    db = get_db()
    status = request.form.get("status", "").strip()
    if status not in ALLOWED_PROPOSAL_STATUSES:
        abort(400)
    prop = db.execute("SELECT id FROM proposals WHERE id=?", (proposal_id,)).fetchone()
    if not prop:
        abort(404)
    db.execute("UPDATE proposals SET status=?,updated_at=Now() WHERE id=?", (status, proposal_id))
    _log_action(db, "update_proposal", "proposal", proposal_id, f"status={status}")
    db.commit()
    flash("Статус отклика обновлён.", "success")
    return redirect(url_for("admin.proposals"))


@bp.post("/proposals/<int:proposal_id>/delete")
@roles_required("admin")
def delete_proposal(proposal_id):
    db = get_db()
    if not db.execute("SELECT 1 FROM proposals WHERE id=?", (proposal_id,)).fetchone():
        abort(404)
    if db.execute("SELECT 1 FROM orders WHERE proposal_id=?", (proposal_id,)).fetchone():
        flash("Нельзя удалить отклик, на основании которого создан заказ.", "error")
        return redirect(url_for("admin.proposals"))
    db.execute("DELETE FROM proposals WHERE id=?", (proposal_id,))
    _log_action(db, "delete_proposal", "proposal", proposal_id, "Удаление отклика")
    db.commit()
    flash("Отклик удалён.", "success")
    return redirect(url_for("admin.proposals"))


@bp.get("/orders")
@roles_required("admin")
def orders():
    db = get_db()
    status = request.args.get("status", "").strip()
    where = ["1=1"]
    params = []
    if status in ALLOWED_ORDER_STATUSES:
        where.append("o.status = ?")
        params.append(status)
    rows = db.execute(
        f"""SELECT o.id,o.status,o.agreed_price,o.started_at,o.completed_at,
                   t.title AS task_title,cu.full_name AS customer_name,su.full_name AS specialist_name,
                   (SELECT Count(*) FROM messages AS m WHERE m.order_id=o.id) AS messages_count
            FROM ((orders AS o INNER JOIN tasks AS t ON o.task_id=t.id)
            INNER JOIN users AS cu ON o.customer_id=cu.id)
            INNER JOIN users AS su ON o.specialist_id=su.id
            WHERE {' AND '.join(where)}
            ORDER BY o.started_at DESC""",
        params,
    ).fetchall()
    return render_template("admin/orders.html", orders=rows, status=status)


@bp.get("/orders/<int:order_id>")
@roles_required("admin")
def order_detail(order_id):
    db = get_db()
    order = db.execute(
        """SELECT o.*,t.title AS task_title,t.description AS task_description,t.city,
                  cu.full_name AS customer_name,cu.email AS customer_email,
                  su.full_name AS specialist_name,su.email AS specialist_email,
                  p.estimated_days
           FROM (((orders AS o INNER JOIN tasks AS t ON o.task_id=t.id)
           INNER JOIN users AS cu ON o.customer_id=cu.id)
           INNER JOIN users AS su ON o.specialist_id=su.id)
           INNER JOIN proposals AS p ON o.proposal_id=p.id
           WHERE o.id=?""",
        (order_id,),
    ).fetchone()
    if not order:
        abort(404)
    messages = db.execute(
        "SELECT m.*,u.full_name AS sender_name,u.role AS sender_role "
        "FROM messages AS m INNER JOIN users AS u ON m.sender_id=u.id "
        "WHERE m.order_id=? ORDER BY m.created_at ASC",
        (order_id,),
    ).fetchall()
    reviews = db.execute(
        "SELECT r.*,u1.full_name AS reviewer_name,u2.full_name AS reviewee_name "
        "FROM (reviews AS r INNER JOIN users AS u1 ON r.reviewer_id=u1.id) "
        "INNER JOIN users AS u2 ON r.reviewee_id=u2.id "
        "WHERE r.order_id=? ORDER BY r.created_at DESC",
        (order_id,),
    ).fetchall()
    return render_template("admin/order_detail.html", order=order, messages=messages, reviews=reviews)


@bp.post("/orders/<int:order_id>/status")
@roles_required("admin")
def update_order_status(order_id):
    db = get_db()
    status = request.form.get("status", "").strip()
    agreed_price = request.form.get("agreed_price", type=int)
    if status not in ALLOWED_ORDER_STATUSES:
        abort(400)
    order = db.execute("SELECT id,task_id,agreed_price FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        abort(404)
    price = order["agreed_price"] if (agreed_price is None or agreed_price < 0) else agreed_price
    if status == "completed":
        db.execute("UPDATE orders SET status=?,agreed_price=?,completed_at=Now() WHERE id=?", (status, price, order_id))
        db.execute("UPDATE tasks SET status='completed',updated_at=Now() WHERE id=?", (order["task_id"],))
    elif status == "cancelled":
        db.execute("UPDATE orders SET status=?,agreed_price=?,completed_at=Null WHERE id=?", (status, price, order_id))
        db.execute("UPDATE tasks SET status='cancelled',updated_at=Now() WHERE id=?", (order["task_id"],))
    else:
        db.execute("UPDATE orders SET status=?,agreed_price=?,completed_at=Null WHERE id=?", (status, price, order_id))
        db.execute("UPDATE tasks SET status='in_progress',updated_at=Now() WHERE id=?", (order["task_id"],))
    _log_action(db, "update_order", "order", order_id, f"status={status}, price={price}")
    db.commit()
    flash("Заказ обновлён.", "success")
    return redirect(url_for("admin.order_detail", order_id=order_id))


@bp.post("/orders/<int:order_id>/messages")
@roles_required("admin")
def post_order_message(order_id):
    db = get_db()
    order = db.execute("SELECT id,customer_id,specialist_id FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        abort(404)
    body = request.form.get("body", "").strip()
    if not 1 <= len(body) <= 4000:
        flash("Введите текст сообщения (от 1 до 4000 символов).", "error")
        return redirect(url_for("admin.order_detail", order_id=order_id))
    db.execute(
        "INSERT INTO messages(order_id,sender_id,body) VALUES (?,?,?)",
        (order_id, g.user["id"], f"[Администратор] {body}"),
    )
    for uid in (order["customer_id"], order["specialist_id"]):
        db.execute(
            "INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)",
            (uid, "Комментарий администратора", f"Администратор добавил сообщение в заказ №{order_id}.", url_for("workspace.order_detail", order_id=order_id)),
        )
    _log_action(db, "admin_message", "order", order_id, body[:200])
    db.commit()
    flash("Сообщение отправлено в переписку заказа.", "success")
    return redirect(url_for("admin.order_detail", order_id=order_id))


@bp.post("/messages/<int:message_id>/delete")
@roles_required("admin")
def delete_message(message_id):
    db = get_db()
    msg = db.execute("SELECT id,order_id FROM messages WHERE id=?", (message_id,)).fetchone()
    if not msg:
        abort(404)
    db.execute("DELETE FROM messages WHERE id=?", (message_id,))
    _log_action(db, "delete_message", "message", message_id, f"order_id={msg['order_id']}")
    db.commit()
    flash("Сообщение удалено.", "success")
    return redirect(url_for("admin.order_detail", order_id=msg["order_id"]))


@bp.get("/reviews")
@roles_required("admin")
def reviews():
    db = get_db()
    rows = db.execute(
        """SELECT r.id,r.order_id,r.rating,r.comment,r.created_at,
                  u1.full_name AS reviewer_name,u2.full_name AS reviewee_name
           FROM (reviews AS r INNER JOIN users AS u1 ON r.reviewer_id=u1.id)
           INNER JOIN users AS u2 ON r.reviewee_id=u2.id
           ORDER BY r.created_at DESC"""
    ).fetchall()
    return render_template("admin/reviews.html", reviews=rows)


@bp.post("/reviews/<int:review_id>/edit")
@roles_required("admin")
def edit_review(review_id):
    db = get_db()
    rating = request.form.get("rating", type=int)
    comment = request.form.get("comment", "").strip()[:1500]
    if rating is None or not 1 <= rating <= 5:
        flash("Оценка должна быть от 1 до 5.", "error")
        return redirect(url_for("admin.reviews"))
    if not db.execute("SELECT 1 FROM reviews WHERE id=?", (review_id,)).fetchone():
        abort(404)
    db.execute("UPDATE reviews SET rating=?,comment=? WHERE id=?", (rating, comment, review_id))
    _log_action(db, "update_review", "review", review_id, f"rating={rating}")
    db.commit()
    flash("Отзыв обновлён.", "success")
    return redirect(url_for("admin.reviews"))


@bp.post("/reviews/<int:review_id>/delete")
@roles_required("admin")
def delete_review(review_id):
    db = get_db()
    if not db.execute("SELECT 1 FROM reviews WHERE id=?", (review_id,)).fetchone():
        abort(404)
    db.execute("DELETE FROM reviews WHERE id=?", (review_id,))
    _log_action(db, "delete_review", "review", review_id, "Удаление отзыва")
    db.commit()
    flash("Отзыв удалён.", "success")
    return redirect(url_for("admin.reviews"))


@bp.get("/reports")
@roles_required("admin")
def reports():
    db = get_db()
    status = request.args.get("status", "").strip()
    where = ["1=1"]
    params = []
    if status in ALLOWED_REPORT_STATUSES:
        where.append("r.status = ?")
        params.append(status)
    rows = db.execute(
        f"""SELECT r.id,r.reporter_id,r.target_user_id,r.task_id,r.reason,r.status,
                   r.admin_comment,r.created_at,r.updated_at,
                   reporter.full_name AS reporter_name,target.full_name AS target_name,t.title AS task_title
            FROM ((reports AS r LEFT JOIN users AS reporter ON r.reporter_id=reporter.id)
            LEFT JOIN users AS target ON r.target_user_id=target.id)
            LEFT JOIN tasks AS t ON r.task_id=t.id
            WHERE {' AND '.join(where)}
            ORDER BY IIf(r.status='new',0,IIf(r.status='reviewing',1,2)), r.created_at DESC""",
        params,
    ).fetchall()
    return render_template("admin/reports.html", reports=rows, status=status)


@bp.post("/reports/<int:report_id>")
@roles_required("admin")
def update_report(report_id):
    status = request.form.get("status", "")
    comment = request.form.get("admin_comment", "").strip()[:1500]
    if status not in ALLOWED_REPORT_STATUSES:
        abort(400)
    db = get_db()
    report = db.execute("SELECT id FROM reports WHERE id=?", (report_id,)).fetchone()
    if not report:
        abort(404)
    db.execute("UPDATE reports SET status=?,admin_comment=?,updated_at=Now() WHERE id=?", (status, comment, report_id))
    _log_action(db, "update_report", "report", report_id, f"{status}: {comment[:120]}")
    db.commit()
    flash("Жалоба обновлена.", "success")
    return redirect(url_for("admin.reports"))


@bp.post("/reports/<int:report_id>/delete")
@roles_required("admin")
def delete_report(report_id):
    db = get_db()
    if not db.execute("SELECT 1 FROM reports WHERE id=?", (report_id,)).fetchone():
        abort(404)
    db.execute("DELETE FROM reports WHERE id=?", (report_id,))
    _log_action(db, "delete_report", "report", report_id, "Удаление жалобы")
    db.commit()
    flash("Жалоба удалена.", "success")
    return redirect(url_for("admin.reports"))


@bp.get("/notifications")
@roles_required("admin")
def notifications():
    db = get_db()
    rows = db.execute(
        "SELECT TOP 100 n.id,n.user_id,n.title,n.body,n.url,n.is_read,n.created_at,u.full_name AS user_name "
        "FROM notifications AS n INNER JOIN users AS u ON n.user_id=u.id "
        "ORDER BY n.created_at DESC"
    ).fetchall()
    all_users = db.execute("SELECT id,full_name,role FROM users WHERE is_active=1 ORDER BY full_name").fetchall()
    return render_template("admin/notifications.html", notifications=rows, users=all_users)


@bp.post("/notifications/send")
@roles_required("admin")
def send_notification():
    db = get_db()
    target = request.form.get("target", "all").strip()
    title = request.form.get("title", "").strip()[:160]
    body = request.form.get("body", "").strip()[:1500]
    link = request.form.get("url", "").strip()[:255] or None
    if len(title) < 2 or len(body) < 2:
        flash("Заполните заголовок и текст уведомления.", "error")
        return redirect(url_for("admin.notifications"))
    if link and not link.startswith("/"):
        link = None

    if target == "all":
        recipients = [r["id"] for r in db.execute("SELECT id FROM users WHERE is_active=1").fetchall()]
    elif target in ALLOWED_ROLES:
        recipients = [r["id"] for r in db.execute("SELECT id FROM users WHERE role=? AND is_active=1", (target,)).fetchall()]
    else:
        try:
            uid = int(target)
            row = db.execute("SELECT id FROM users WHERE id=?", (uid,)).fetchone()
            recipients = [row["id"]] if row else []
        except ValueError:
            recipients = []

    if not recipients:
        flash("Не найдено получателей для уведомления.", "error")
        return redirect(url_for("admin.notifications"))

    for uid in recipients:
        db.execute(
            "INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)",
            (uid, title, body, link),
        )
    _log_action(db, "send_notification", "notification", recipients[0], f"{title} (получателей: {len(recipients)})")
    db.commit()
    flash(f"Уведомление отправлено (получателей: {len(recipients)}).", "success")
    return redirect(url_for("admin.notifications"))


@bp.post("/notifications/<int:notification_id>/delete")
@roles_required("admin")
def delete_notification(notification_id):
    db = get_db()
    if not db.execute("SELECT 1 FROM notifications WHERE id=?", (notification_id,)).fetchone():
        abort(404)
    db.execute("DELETE FROM notifications WHERE id=?", (notification_id,))
    _log_action(db, "delete_notification", "notification", notification_id, "Удаление уведомления")
    db.commit()
    flash("Уведомление удалено.", "success")
    return redirect(url_for("admin.notifications"))


@bp.get("/queries")
@roles_required("admin")
def queries():
    db = get_db()
    selected = request.args.get("query", DEFAULT_QUERY_NAME)
    if selected not in QUERIES:
        abort(404, description="Такого запроса нет в каталоге.")

    cursor = db.execute(f"SELECT TOP 101 * FROM [{selected}]")
    columns = [str(column[0]) for column in (cursor.description or [])]
    raw_rows = cursor.fetchall()
    truncated = len(raw_rows) > 100
    raw_rows = raw_rows[:100]
    rows = [[_format_cell(value) for value in row] for row in raw_rows]

    group_order = {"Каталог": 0, "Заказы": 1, "Аналитика": 2, "Служебные данные": 3, "Модерация": 4}
    catalog = [{"name": name, **QUERY_INFO[name]} for name in QUERIES]
    catalog.sort(key=lambda item: (group_order.get(item["group"], 99), item["order"]))
    return render_template(
        "admin/queries.html",
        catalog=catalog,
        selected=selected,
        selected_info=QUERY_INFO[selected],
        sql=QUERIES[selected],
        columns=columns,
        rows=rows,
        row_count=len(rows),
        truncated=truncated,
    )


@bp.get("/queries/export")
@roles_required("admin")
def export_query_csv():
    db = get_db()
    selected = request.args.get("query", DEFAULT_QUERY_NAME)
    if selected not in QUERIES:
        abort(404, description="Такого запроса нет в каталоге.")

    cursor = db.execute(f"SELECT * FROM [{selected}]")
    columns = [str(column[0]) for column in (cursor.description or [])]
    raw_rows = cursor.fetchall()

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(columns)
    for row in raw_rows:
        writer.writerow(["" if v is None else _format_cell(v) for v in row])

    payload = "\ufeff" + buffer.getvalue()
    safe_name = re.sub(r"[^0-9A-Za-zА-Яа-яЁё_-]+", "_", selected).strip("_") or "query"
    return Response(
        payload.encode("utf-8"),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.csv"'},
    )


@bp.post("/queries/reinstall")
@roles_required("admin")
def reinstall_queries():
    access_path = Path(current_app.config["ACCESS_DATABASE"]).resolve()
    try:
        count = install_access_queries(access_path)
        db = get_db()
        _log_action(db, "reinstall_queries", "database", 0, f"Обновлено и проверено запросов: {count}")
        db.commit()
        flash(f"Все сохранённые запросы Microsoft Access ({count} шт.) обновлены и проверены.", "success")
    except Exception as exc:
        flash(f"Ошибка переустановки запросов Access: {exc}", "error")
    return redirect(url_for("admin.queries"))


@bp.get("/audit")
@roles_required("admin")
def audit():
    db = get_db()
    tables = []
    for table_name, label in TABLE_META:
        count = db.execute(f"SELECT Count(*) FROM [{table_name}]").fetchone()[0]
        tables.append({"name": table_name, "label": label, "count": int(count)})
    actions = db.execute(
        "SELECT TOP 150 a.id,a.[action] AS action_name,a.target_type,a.target_id,a.details,a.created_at,"
        "u.full_name AS admin_name "
        "FROM admin_actions AS a INNER JOIN users AS u ON a.admin_id=u.id "
        "ORDER BY a.created_at DESC"
    ).fetchall()
    db_path = str(Path(current_app.config["ACCESS_DATABASE"]).resolve())
    return render_template("admin/audit.html", tables=tables, actions=actions, db_path=db_path, queries_count=len(QUERIES))
