from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, g
from ..db import get_db
from ..security import login_required, roles_required

bp = Blueprint("marketplace", __name__)


@bp.get("/")
def index():
    db = get_db()
    categories = db.execute("SELECT * FROM categories WHERE is_active = 1 ORDER BY sort_order LIMIT 8").fetchall()
    tasks = db.execute(
        """SELECT t.*, c.name AS category_name, c.slug AS category_slug, u.full_name AS customer_name,
                  (SELECT COUNT(*) FROM proposals p WHERE p.task_id = t.id AND p.status = 'pending') AS proposals_count
           FROM (tasks t INNER JOIN categories c ON c.id=t.category_id) INNER JOIN users u ON u.id=t.customer_id
           WHERE t.status='open' ORDER BY t.created_at DESC LIMIT 6"""
    ).fetchall()
    specialists = db.execute(
        """SELECT * FROM (
               SELECT u.id, u.full_name, u.city, sp.headline, sp.experience_years,
                      (SELECT ROUND(AVG(r.rating),1) FROM reviews r WHERE r.reviewee_id=u.id) AS rating,
                      (SELECT COUNT(*) FROM reviews r WHERE r.reviewee_id=u.id) AS reviews_count,
                      (SELECT COUNT(*) FROM services s WHERE s.specialist_id=u.id AND s.is_active=1) AS services_count
               FROM users u INNER JOIN specialist_profiles sp ON sp.user_id=u.id
               WHERE u.is_active=1
           ) AS sub ORDER BY rating DESC, reviews_count DESC LIMIT 4"""
    ).fetchall()
    stats = {
        "tasks": db.execute("SELECT COUNT(*) FROM tasks WHERE status='open'").fetchone()[0],
        "specialists": db.execute("SELECT COUNT(*) FROM specialist_profiles sp INNER JOIN users u ON u.id=sp.user_id WHERE u.is_active=1").fetchone()[0],
        "orders": db.execute("SELECT COUNT(*) FROM orders WHERE status='completed'").fetchone()[0],
    }
    return render_template("marketplace/home.html", categories=categories, tasks=tasks, specialists=specialists, stats=stats)


@bp.get("/tasks")
def tasks():
    db = get_db()
    q = request.args.get("q", "").strip()[:100]
    city = request.args.get("city", "").strip()[:100]
    category_id = request.args.get("category", type=int)
    params = []
    where = ["t.status='open'"]
    if q:
        where.append("(t.title LIKE ? OR t.description LIKE ?)")
        params += [f"%{q}%", f"%{q}%"]
    if city:
        where.append("t.city LIKE ?")
        params.append(f"%{city}%")
    if category_id:
        where.append("t.category_id = ?")
        params.append(category_id)
    sql = f"""SELECT t.*, c.name AS category_name, c.slug AS category_slug, u.full_name AS customer_name,
                     (SELECT COUNT(*) FROM proposals p WHERE p.task_id=t.id AND p.status='pending') AS proposals_count
              FROM (tasks t INNER JOIN categories c ON c.id=t.category_id) INNER JOIN users u ON u.id=t.customer_id
              WHERE {' AND '.join(where)} ORDER BY t.created_at DESC"""
    rows = db.execute(sql, params).fetchall()
    categories = db.execute("SELECT id, name FROM categories WHERE is_active=1 ORDER BY sort_order").fetchall()
    return render_template("marketplace/tasks.html", tasks=rows, categories=categories, q=q, city=city, category_id=category_id)


@bp.route("/tasks/new", methods=("GET", "POST"))
@roles_required("customer")
def new_task():
    db = get_db()
    categories = db.execute("SELECT id, name FROM categories WHERE is_active=1 ORDER BY sort_order").fetchall()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        city = request.form.get("city", "").strip()
        category_id = request.form.get("category_id", type=int)
        min_raw = request.form.get("budget_min", "").strip()
        max_raw = request.form.get("budget_max", "").strip()
        deadline = request.form.get("deadline", "").strip() or None
        errors = []
        if not 5 <= len(title) <= 160:
            errors.append("Заголовок должен содержать от 5 до 160 символов.")
        if not 20 <= len(description) <= 5000:
            errors.append("Описание должно содержать от 20 до 5000 символов.")
        if not city or len(city) > 100:
            errors.append("Укажите город.")
        if not db.execute("SELECT 1 FROM categories WHERE id=? AND is_active=1", (category_id,)).fetchone():
            errors.append("Выберите категорию.")
        try:
            budget_min = int(min_raw) if min_raw else None
            budget_max = int(max_raw) if max_raw else None
            if any(value is not None and value < 0 for value in (budget_min, budget_max)):
                raise ValueError
            if budget_min is not None and budget_max is not None and budget_min > budget_max:
                errors.append("Минимальный бюджет не может быть больше максимального.")
        except ValueError:
            budget_min = budget_max = None
            errors.append("Бюджет должен быть целым неотрицательным числом.")
        if deadline:
            import datetime
            try:
                datetime.date.fromisoformat(deadline)
            except ValueError:
                errors.append("Некорректная дата срока выполнения.")
        if errors:
            for error in errors:
                flash(error, "error")
            return render_template("marketplace/task_form.html", categories=categories, form=request.form)
        cursor = db.execute(
            """INSERT INTO tasks(customer_id, category_id, title, description, city, budget_min, budget_max, deadline)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (g.user["id"], category_id, title, description, city, budget_min, budget_max, deadline),
        )
        db.commit()
        flash("Задание опубликовано. Специалисты смогут отправлять отклики.", "success")
        return redirect(url_for("marketplace.task_detail", task_id=cursor.lastrowid))
    return render_template("marketplace/task_form.html", categories=categories, form={})


@bp.get("/tasks/<int:task_id>")
def task_detail(task_id):
    db = get_db()
    task = db.execute(
        """SELECT t.*, c.name AS category_name, c.slug AS category_slug, u.full_name AS customer_name, u.id AS customer_user_id
           FROM (tasks t INNER JOIN categories c ON c.id=t.category_id) INNER JOIN users u ON u.id=t.customer_id WHERE t.id=?""",
        (task_id,),
    ).fetchone()
    if not task:
        abort(404)
    proposals = []
    my_proposal = None
    if g.get("user") and g.user["id"] == task["customer_id"]:
        proposals = db.execute(
            """SELECT p.*, u.full_name AS specialist_name, u.city AS specialist_city,
                      sp.headline, (SELECT ROUND(AVG(r.rating),1) FROM reviews r WHERE r.reviewee_id=u.id) AS rating
               FROM (proposals p INNER JOIN users u ON u.id=p.specialist_id)
               INNER JOIN specialist_profiles sp ON sp.user_id=u.id WHERE p.task_id=? ORDER BY p.created_at DESC""",
            (task_id,),
        ).fetchall()
    elif g.get("user") and g.user["role"] == "specialist":
        my_proposal = db.execute("SELECT * FROM proposals WHERE task_id=? AND specialist_id=?", (task_id, g.user["id"])).fetchone()
    return render_template("marketplace/task_detail.html", task=task, proposals=proposals, my_proposal=my_proposal)


@bp.post("/tasks/<int:task_id>/proposals")
@login_required
def create_proposal(task_id):
    if g.user["role"] != "specialist":
        abort(403, description="Отклики доступны только аккаунтам специалистов.")
    db = get_db()
    task = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if not task:
        abort(404)
    if task["customer_id"] == g.user["id"]:
        abort(403, description="Нельзя откликнуться на собственное задание.")
    if task["status"] != "open":
        flash("Это задание уже недоступно для откликов.", "error")
        return redirect(url_for("marketplace.task_detail", task_id=task_id))
    cover = request.form.get("cover_letter", "").strip()
    price = request.form.get("price", type=int)
    days = request.form.get("estimated_days", type=int)
    if not 10 <= len(cover) <= 2000 or price is None or price < 0 or days is None or not 1 <= days <= 365:
        flash("Проверьте текст предложения, стоимость и срок выполнения.", "error")
        return redirect(url_for("marketplace.task_detail", task_id=task_id))
    try:
        cursor = db.execute(
            "INSERT INTO proposals(task_id, specialist_id, cover_letter, price, estimated_days) VALUES (?, ?, ?, ?, ?)",
            (task_id, g.user["id"], cover, price, days),
        )
        db.execute(
            "INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)",
            (task["customer_id"], "Новый отклик на задание", f"На задание «{task['title']}» поступило предложение.", url_for("marketplace.task_detail", task_id=task_id)),
        )
        db.commit()
        flash("Отклик отправлен заказчику.", "success")
    except Exception:
        db.rollback()
        flash("Вы уже откликались на это задание или произошла ошибка.", "error")
    return redirect(url_for("marketplace.task_detail", task_id=task_id))


@bp.get("/specialists")
def specialists():
    db = get_db()
    q = request.args.get("q", "").strip()[:100]
    city = request.args.get("city", "").strip()[:100]
    params = []
    where = ["u.role='specialist'", "u.is_active=1"]
    if q:
        where.append("(u.full_name LIKE ? OR sp.headline LIKE ? OR sp.about LIKE ? OR EXISTS (SELECT 1 FROM services s WHERE s.specialist_id=u.id AND s.title LIKE ?))")
        params.extend([f"%{q}%"] * 4)
    if city:
        where.append("u.city LIKE ?")
        params.append(f"%{city}%")
    rows = db.execute(
        f"""SELECT * FROM (
                SELECT u.id,u.full_name,u.city,sp.headline,sp.experience_years,u.created_at,
                       (SELECT ROUND(AVG(r.rating),1) FROM reviews r WHERE r.reviewee_id=u.id) AS rating,
                       (SELECT COUNT(*) FROM reviews r WHERE r.reviewee_id=u.id) AS reviews_count,
                       (SELECT MIN(s.price_from) FROM services s WHERE s.specialist_id=u.id AND s.is_active=1) AS min_price
                FROM users u INNER JOIN specialist_profiles sp ON sp.user_id=u.id WHERE {' AND '.join(where)}
            ) AS sub ORDER BY rating DESC, reviews_count DESC, created_at DESC""",
        params,
    ).fetchall()
    return render_template("marketplace/specialists.html", specialists=rows, q=q, city=city)


@bp.get("/specialists/<int:specialist_id>")
def specialist_detail(specialist_id):
    db = get_db()
    person = db.execute(
        """SELECT u.id,u.full_name,u.city,u.phone,u.created_at,sp.headline,sp.about,sp.experience_years,sp.response_time,
                  (SELECT ROUND(AVG(r.rating),1) FROM reviews r WHERE r.reviewee_id=u.id) AS rating,
                  (SELECT COUNT(*) FROM reviews r WHERE r.reviewee_id=u.id) AS reviews_count
           FROM users u INNER JOIN specialist_profiles sp ON sp.user_id=u.id WHERE u.id=? AND u.is_active=1""",
        (specialist_id,),
    ).fetchone()
    if not person:
        abort(404)
    services = db.execute("SELECT s.*, c.name AS category_name FROM services s INNER JOIN categories c ON c.id=s.category_id WHERE s.specialist_id=? AND s.is_active=1 ORDER BY s.created_at DESC", (specialist_id,)).fetchall()
    reviews = db.execute("SELECT r.*, u.full_name AS reviewer_name FROM reviews r INNER JOIN users u ON u.id=r.reviewer_id WHERE r.reviewee_id=? ORDER BY r.created_at DESC LIMIT 10", (specialist_id,)).fetchall()
    favorite = False
    if g.get("user"):
        favorite = bool(db.execute("SELECT 1 FROM favorites WHERE user_id=? AND specialist_id=?", (g.user["id"], specialist_id)).fetchone())
    return render_template("marketplace/specialist_detail.html", person=person, services=services, reviews=reviews, favorite=favorite)
