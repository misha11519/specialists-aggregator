from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, g
from ..db import get_db
from ..security import login_required, roles_required, order_participant

bp = Blueprint("workspace", __name__)


@bp.get("/dashboard")
@login_required
def dashboard():
    db = get_db()
    user_id = g.user["id"]
    if g.user["role"] == "admin":
        return redirect(url_for("admin.index"))
    if g.user["role"] == "specialist":
        proposals = db.execute(
            """SELECT TOP 8 p.*,t.title AS task_title,t.city,t.status AS task_status,u.full_name AS customer_name
               FROM (proposals p INNER JOIN tasks t ON t.id=p.task_id) INNER JOIN users u ON u.id=t.customer_id
               WHERE p.specialist_id=? ORDER BY p.created_at DESC""", (user_id,)
        ).fetchall()
        orders = db.execute(
            """SELECT TOP 5 o.*,t.title AS task_title,u.full_name AS other_name FROM (orders o
               INNER JOIN tasks t ON t.id=o.task_id) INNER JOIN users u ON u.id=o.customer_id
               WHERE o.specialist_id=? ORDER BY o.started_at DESC""", (user_id,)
        ).fetchall()
        stats = {
            "proposals": db.execute("SELECT COUNT(*) FROM proposals WHERE specialist_id=?", (user_id,)).fetchone()[0],
            "active_orders": db.execute("SELECT COUNT(*) FROM orders WHERE specialist_id=? AND status IN ('active','completion_requested')", (user_id,)).fetchone()[0],
            "completed": db.execute("SELECT COUNT(*) FROM orders WHERE specialist_id=? AND status='completed'", (user_id,)).fetchone()[0],
        }
        return render_template("workspace/dashboard_specialist.html", proposals=proposals, orders=orders, stats=stats)
    tasks = db.execute(
        """SELECT TOP 8 t.*,c.name AS category_name,(SELECT COUNT(*) FROM proposals p WHERE p.task_id=t.id) AS proposals_count
           FROM tasks t INNER JOIN categories c ON c.id=t.category_id WHERE t.customer_id=? ORDER BY t.created_at DESC""", (user_id,)
    ).fetchall()
    orders = db.execute(
        """SELECT TOP 5 o.*,t.title AS task_title,u.full_name AS other_name FROM (orders o
           INNER JOIN tasks t ON t.id=o.task_id) INNER JOIN users u ON u.id=o.specialist_id
           WHERE o.customer_id=? ORDER BY o.started_at DESC""", (user_id,)
    ).fetchall()
    stats = {
        "tasks": db.execute("SELECT COUNT(*) FROM tasks WHERE customer_id=?", (user_id,)).fetchone()[0],
        "open_tasks": db.execute("SELECT COUNT(*) FROM tasks WHERE customer_id=? AND status='open'", (user_id,)).fetchone()[0],
        "active_orders": db.execute("SELECT COUNT(*) FROM orders WHERE customer_id=? AND status IN ('active','completion_requested')", (user_id,)).fetchone()[0],
    }
    return render_template("workspace/dashboard_customer.html", tasks=tasks, orders=orders, stats=stats)


@bp.route("/profile", methods=("GET", "POST"))
@login_required
def profile():
    db = get_db()
    specialist = None
    if g.user["role"] == "specialist":
        specialist = db.execute("SELECT * FROM specialist_profiles WHERE user_id=?", (g.user["id"],)).fetchone()
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        city = request.form.get("city", "").strip()
        if not 2 <= len(name) <= 100 or not city or len(city) > 100 or len(phone) > 30:
            flash("Проверьте имя, город и телефон.", "error")
            return render_template("workspace/profile.html", specialist=specialist)
        db.execute("UPDATE users SET full_name=?, phone=?, city=?, updated_at=Now() WHERE id=?", (name, phone or None, city, g.user["id"]))
        if g.user["role"] == "specialist":
            headline = request.form.get("headline", "").strip()[:140]
            about = request.form.get("about", "").strip()[:2000]
            years = request.form.get("experience_years", type=int)
            response_time = request.form.get("response_time", "В течение дня")
            allowed_response_times = ("В течение часа", "В течение дня", "В течение 2 дней", "По договорённости")
            if years is None or not 0 <= years <= 60 or response_time not in allowed_response_times:
                flash("Проверьте стаж и время ответа.", "error")
                db.rollback()
                return render_template("workspace/profile.html", specialist=specialist)
            db.execute(
                "UPDATE specialist_profiles SET headline=?,about=?,experience_years=?,response_time=?,updated_at=Now() WHERE user_id=?",
                (headline, about, years, response_time, g.user["id"]),
            )
        db.commit()
        flash("Профиль обновлён.", "success")
        return redirect(url_for("workspace.profile"))
    return render_template("workspace/profile.html", specialist=specialist)


@bp.route("/profile/services", methods=("GET", "POST"))
@roles_required("specialist")
def services_manage():
    db = get_db()
    categories = db.execute("SELECT id,name FROM categories WHERE is_active=1 ORDER BY sort_order").fetchall()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()[:2000]
        category_id = request.form.get("category_id", type=int)
        price = request.form.get("price_from", type=int)
        unit = request.form.get("price_unit", "за услугу")
        if not 3 <= len(title) <= 140 or price is None or price < 0 or unit not in ("за услугу", "в час", "в день") or not db.execute("SELECT 1 FROM categories WHERE id=?", (category_id,)).fetchone():
            flash("Проверьте название, категорию и стоимость услуги.", "error")
        else:
            db.execute("INSERT INTO services(specialist_id,category_id,title,description,price_from,price_unit) VALUES (?,?,?,?,?,?)", (g.user["id"], category_id, title, description, price, unit))
            db.commit()
            flash("Услуга добавлена в профиль.", "success")
            return redirect(url_for("workspace.services_manage"))
    services = db.execute("SELECT s.*,c.name AS category_name FROM services s INNER JOIN categories c ON c.id=s.category_id WHERE s.specialist_id=? ORDER BY s.created_at DESC", (g.user["id"],)).fetchall()
    return render_template("workspace/services.html", services=services, categories=categories)


@bp.route("/profile/services/<int:service_id>/edit", methods=("GET", "POST"))
@roles_required("specialist")
def edit_service(service_id):
    db = get_db()
    service = db.execute("SELECT * FROM services WHERE id=? AND specialist_id=?", (service_id, g.user["id"])).fetchone()
    if not service:
        abort(404)
    categories = db.execute("SELECT id,name FROM categories WHERE is_active=1 ORDER BY sort_order").fetchall()
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category_id = request.form.get("category_id", type=int)
        price = request.form.get("price_from", type=int)
        unit = request.form.get("price_unit", "за услугу")
        category_exists = db.execute("SELECT 1 FROM categories WHERE id=? AND is_active=1", (category_id,)).fetchone()
        if (not 3 <= len(title) <= 140 or len(description) > 2000 or price is None
                or not 0 <= price <= 1_000_000_000 or unit not in ("за услугу", "в час", "в день")
                or not category_exists):
            flash("Проверьте название, описание, категорию и стоимость услуги.", "error")
            return render_template("workspace/service_edit.html", service=request.form, service_id=service_id, categories=categories)
        db.execute(
            "UPDATE services SET title=?,description=?,category_id=?,price_from=?,price_unit=? WHERE id=? AND specialist_id=?",
            (title, description, category_id, price, unit, service_id, g.user["id"]),
        )
        db.commit()
        flash("Услуга обновлена.", "success")
        return redirect(url_for("workspace.services_manage"))
    return render_template("workspace/service_edit.html", service=service, service_id=service_id, categories=categories)


@bp.post("/profile/services/<int:service_id>/delete")
@roles_required("specialist")
def delete_service(service_id):
    db = get_db()
    db.execute("DELETE FROM services WHERE id=? AND specialist_id=?", (service_id, g.user["id"]))
    db.commit()
    flash("Услуга удалена.", "success")
    return redirect(url_for("workspace.services_manage"))


@bp.post("/specialists/<int:specialist_id>/favorite")
@login_required
def toggle_favorite(specialist_id):
    if g.user["id"] == specialist_id or g.user["role"] == "admin":
        abort(400)
    db = get_db()
    if not db.execute("SELECT 1 FROM specialist_profiles sp INNER JOIN users u ON u.id=sp.user_id WHERE sp.user_id=? AND u.is_active=1", (specialist_id,)).fetchone():
        abort(404)
    exists = db.execute("SELECT 1 FROM favorites WHERE user_id=? AND specialist_id=?", (g.user["id"], specialist_id)).fetchone()
    if exists:
        db.execute("DELETE FROM favorites WHERE user_id=? AND specialist_id=?", (g.user["id"], specialist_id))
        flash("Специалист удалён из избранного.", "info")
    else:
        db.execute("INSERT INTO favorites(user_id,specialist_id) VALUES (?,?)", (g.user["id"], specialist_id))
        flash("Специалист добавлен в избранное.", "success")
    db.commit()
    return redirect(url_for("marketplace.specialist_detail", specialist_id=specialist_id))


@bp.get("/favorites")
@login_required
def favorites():
    rows = get_db().execute(
        """SELECT u.id,u.full_name,u.city,sp.headline,
                  (SELECT Avg(r.rating) FROM reviews AS r WHERE r.reviewee_id=u.id) AS rating,
                  (SELECT COUNT(*) FROM reviews r WHERE r.reviewee_id=u.id) AS reviews_count
           FROM (favorites f INNER JOIN users u ON u.id=f.specialist_id) INNER JOIN specialist_profiles sp ON sp.user_id=u.id
           WHERE f.user_id=? AND u.is_active=1 ORDER BY f.created_at DESC""", (g.user["id"],)
    ).fetchall()
    return render_template("workspace/favorites.html", specialists=rows)


@bp.get("/notifications")
@login_required
def notifications():
    rows = get_db().execute(
        "SELECT TOP 100 * FROM notifications WHERE user_id=? ORDER BY created_at DESC", (g.user["id"],)
    ).fetchall()
    return render_template("workspace/notifications.html", notifications=rows)


@bp.post("/notifications/read")
@login_required
def mark_notifications_read():
    db = get_db()
    notification_id = request.form.get("notification_id", type=int)
    if notification_id:
        db.execute("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", (notification_id, g.user["id"]))
    elif request.form.get("all") == "1":
        db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (g.user["id"],))
    else:
        abort(400, description="Не указано уведомление для отметки прочитанным.")
    db.commit()
    return redirect(url_for("workspace.notifications"))


@bp.get("/orders")
@login_required
def orders():
    db = get_db()
    if g.user["role"] == "admin":
        abort(403)
    field = "customer_id" if g.user["role"] == "customer" else "specialist_id"
    rows = db.execute(
        f"""SELECT o.*,t.title AS task_title,
                   u.full_name AS other_name
            FROM (orders o INNER JOIN tasks t ON t.id=o.task_id)
            INNER JOIN users u ON u.id=o.{ 'specialist_id' if field == 'customer_id' else 'customer_id' }
            WHERE o.{field}=? ORDER BY o.started_at DESC""", (g.user["id"],)
    ).fetchall()
    return render_template("workspace/orders.html", orders=rows)


@bp.get("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    db = get_db()
    order = db.execute(
        """SELECT o.*,t.title AS task_title,t.description,t.city,t.deadline,t.source_service_id,
                  cu.full_name AS customer_name, su.full_name AS specialist_name,
                  p.cover_letter,p.estimated_days
           FROM (((orders o INNER JOIN tasks t ON t.id=o.task_id) INNER JOIN users cu ON cu.id=o.customer_id)
           INNER JOIN users su ON su.id=o.specialist_id) INNER JOIN proposals p ON p.id=o.proposal_id WHERE o.id=?""", (order_id,)
    ).fetchone()
    if not order:
        abort(404)
    if not order_participant(order, g.user["id"]):
        abort(403)
    messages = db.execute(
        "SELECT TOP 300 m.*,u.full_name AS sender_name FROM messages m INNER JOIN users u ON u.id=m.sender_id WHERE m.order_id=? ORDER BY m.created_at ASC", (order_id,)
    ).fetchall()
    db.execute("UPDATE messages SET read_at=Now() WHERE order_id=? AND sender_id<>? AND read_at IS NULL", (order_id, g.user["id"]))
    db.commit()
    my_review = db.execute("SELECT 1 FROM reviews WHERE order_id=? AND reviewer_id=?", (order_id, g.user["id"])).fetchone()
    reviewee_id = order["specialist_id"] if g.user["id"] == order["customer_id"] else order["customer_id"]
    return render_template("workspace/order_detail.html", order=order, messages=messages, my_review=bool(my_review), reviewee_id=reviewee_id)


@bp.post("/orders/<int:order_id>/messages")
@login_required
def send_message(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        abort(404)
    if not order_participant(order, g.user["id"]):
        abort(403)
    body = request.form.get("body", "").strip()
    if not 1 <= len(body) <= 4000:
        flash("Сообщение должно содержать от 1 до 4000 символов.", "error")
    elif order["status"] in ("completed", "cancelled"):
        flash("Переписка по закрытому заказу недоступна.", "error")
    else:
        db.execute("INSERT INTO messages(order_id,sender_id,body) VALUES (?,?,?)", (order_id, g.user["id"], body))
        recipient = order["specialist_id"] if g.user["id"] == order["customer_id"] else order["customer_id"]
        db.execute("INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)", (recipient, "Новое сообщение", f"Новое сообщение по заказу №{order_id}.", url_for("workspace.order_detail", order_id=order_id)))
        db.commit()
    return redirect(url_for("workspace.order_detail", order_id=order_id) + "#messages")


@bp.post("/proposals/<int:proposal_id>/accept")
@roles_required("customer")
def accept_proposal(proposal_id):
    db = get_db()
    proposal = db.execute(
        """SELECT p.*,t.customer_id,t.status AS task_status,t.title FROM proposals p INNER JOIN tasks t ON t.id=p.task_id WHERE p.id=?""", (proposal_id,)
    ).fetchone()
    if not proposal:
        abort(404)
    if proposal["customer_id"] != g.user["id"]:
        abort(403)
    if proposal["task_status"] != "open" or proposal["status"] != "pending":
        flash("Это предложение больше нельзя принять.", "error")
        return redirect(url_for("marketplace.task_detail", task_id=proposal["task_id"]))
    try:
        cursor = db.execute(
            "INSERT INTO orders(task_id,proposal_id,customer_id,specialist_id,agreed_price) VALUES (?,?,?,?,?)",
            (proposal["task_id"], proposal_id, g.user["id"], proposal["specialist_id"], proposal["price"]),
        )
        order_id = cursor.lastrowid
        db.execute("UPDATE proposals SET status=IIF(id=?,'accepted','rejected'), updated_at=Now() WHERE task_id=?", (proposal_id, proposal["task_id"]))
        db.execute("UPDATE tasks SET status='in_progress',updated_at=Now() WHERE id=? AND status='open'", (proposal["task_id"],))
        db.execute("INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)", (proposal["specialist_id"], "Ваш отклик принят", f"Заказчик выбрал вас для задания «{proposal['title']}».", url_for("workspace.order_detail", order_id=order_id)))
        db.commit()
        flash("Исполнитель выбран. Заказ создан.", "success")
        return redirect(url_for("workspace.order_detail", order_id=order_id))
    except Exception:
        db.rollback()
        flash("Не удалось принять предложение. Возможно, заказ уже создан.", "error")
        return redirect(url_for("marketplace.task_detail", task_id=proposal["task_id"]))


@bp.post("/orders/<int:order_id>/request-completion")
@roles_required("specialist")
def request_completion(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        abort(404)
    if order["specialist_id"] != g.user["id"]:
        abort(403)
    if order["status"] != "active":
        flash("Статус этого заказа нельзя изменить таким способом.", "error")
    else:
        db.execute("UPDATE orders SET status='completion_requested' WHERE id=?", (order_id,))
        db.execute("INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)", (order["customer_id"], "Исполнитель завершил работу", f"Подтвердите выполнение заказа №{order_id}.", url_for("workspace.order_detail", order_id=order_id)))
        db.commit()
        flash("Заказ отправлен заказчику на подтверждение.", "success")
    return redirect(url_for("workspace.order_detail", order_id=order_id))


@bp.post("/orders/<int:order_id>/confirm-completion")
@roles_required("customer")
def confirm_completion(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        abort(404)
    if order["customer_id"] != g.user["id"]:
        abort(403)
    if order["status"] != "completion_requested":
        flash("Исполнитель ещё не отправил заказ на подтверждение.", "error")
    else:
        db.execute("UPDATE orders SET status='completed',completed_at=Now() WHERE id=?", (order_id,))
        db.execute("UPDATE tasks SET status='completed',updated_at=Now() WHERE id=?", (order["task_id"],))
        db.execute("INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)", (order["specialist_id"], "Заказ завершён", f"Заказ №{order_id} подтверждён заказчиком.", url_for("workspace.order_detail", order_id=order_id)))
        db.commit()
        flash("Заказ закрыт. Теперь можно оставить отзыв.", "success")
    return redirect(url_for("workspace.order_detail", order_id=order_id))


@bp.post("/orders/<int:order_id>/cancel")
@login_required
def cancel_order(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        abort(404)
    if not order_participant(order, g.user["id"]):
        abort(403)
    if order["status"] not in ("active", "completion_requested"):
        flash("Этот заказ уже закрыт.", "error")
    else:
        recipient = order["specialist_id"] if g.user["id"] == order["customer_id"] else order["customer_id"]
        db.execute("UPDATE orders SET status='cancelled' WHERE id=? AND status IN ('active','completion_requested')", (order_id,))
        db.execute("UPDATE tasks SET status='cancelled',updated_at=Now() WHERE id=?", (order["task_id"],))
        db.execute("INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)",
                   (recipient, "Заказ отменён", f"Участник заказа №{order_id} отменил сотрудничество.", url_for("workspace.order_detail", order_id=order_id)))
        db.commit()
        flash("Заказ отменён. Второй участник получил уведомление.", "info")
    return redirect(url_for("workspace.order_detail", order_id=order_id))


@bp.post("/orders/<int:order_id>/request-revision")
@roles_required("customer")
def request_revision(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        abort(404)
    if order["customer_id"] != g.user["id"]:
        abort(403)
    reason = request.form.get("reason", "").strip()
    if order["status"] != "completion_requested":
        flash("Запросить доработку можно после отправки работы на подтверждение.", "error")
    elif not 10 <= len(reason) <= 1500:
        flash("Опишите, что требуется исправить (от 10 до 1500 символов).", "error")
    else:
        db.execute("UPDATE orders SET status='active' WHERE id=? AND status='completion_requested'", (order_id,))
        db.execute("INSERT INTO messages(order_id,sender_id,body) VALUES (?,?,?)", (order_id, g.user["id"], f"Запрос на доработку: {reason}"))
        db.execute("INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)",
                   (order["specialist_id"], "Запрошена доработка", f"Заказчик запросил исправления по заказу №{order_id}.", url_for("workspace.order_detail", order_id=order_id)))
        db.commit()
        flash("Заказ возвращён в работу. Исполнитель получил комментарий.", "success")
    return redirect(url_for("workspace.order_detail", order_id=order_id))


@bp.post("/orders/<int:order_id>/review")
@login_required
def create_review(order_id):
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not order:
        abort(404)
    if not order_participant(order, g.user["id"]):
        abort(403)
    if order["status"] != "completed":
        abort(400, description="Отзыв можно оставить только после завершения заказа.")
    reviewee = order["specialist_id"] if g.user["id"] == order["customer_id"] else order["customer_id"]
    rating = request.form.get("rating", type=int)
    comment = request.form.get("comment", "").strip()
    if rating is None or not 1 <= rating <= 5 or len(comment) > 1500:
        flash("Укажите оценку от 1 до 5 и комментарий не длиннее 1500 символов.", "error")
    elif db.execute("SELECT 1 FROM reviews WHERE order_id=? AND reviewer_id=?", (order_id, g.user["id"])).fetchone():
        flash("Вы уже оставили отзыв по этому заказу.", "info")
    else:
        db.execute("INSERT INTO reviews(order_id,reviewer_id,reviewee_id,rating,comment) VALUES (?,?,?,?,?)", (order_id, g.user["id"], reviewee, rating, comment))
        db.execute("INSERT INTO notifications(user_id,title,body,url) VALUES (?,?,?,?)", (reviewee, "Новый отзыв", f"Пользователь оставил отзыв по заказу №{order_id}.", url_for("workspace.order_detail", order_id=order_id)))
        db.commit()
        flash("Спасибо за отзыв.", "success")
    return redirect(url_for("workspace.order_detail", order_id=order_id))


@bp.post("/reports")
@login_required
def create_report():
    db = get_db()
    target_user_id = request.form.get("target_user_id", type=int)
    task_id = request.form.get("task_id", type=int)
    reason = request.form.get("reason", "").strip()
    if len(reason) < 10 or len(reason) > 1500 or not (target_user_id or task_id):
        flash("Опишите причину жалобы (от 10 до 1500 символов).", "error")
        return redirect(url_for("marketplace.index"))
    if target_user_id and not db.execute("SELECT 1 FROM users WHERE id=?", (target_user_id,)).fetchone():
        abort(404)
    if task_id and not db.execute("SELECT 1 FROM tasks WHERE id=?", (task_id,)).fetchone():
        abort(404)
    db.execute("INSERT INTO reports(reporter_id,target_user_id,task_id,reason) VALUES (?,?,?,?)", (g.user["id"], target_user_id, task_id, reason))
    db.commit()
    flash("Жалоба отправлена модераторам.", "success")
    if task_id:
        return redirect(url_for("marketplace.task_detail", task_id=task_id))
    if target_user_id:
        return redirect(url_for("marketplace.specialist_detail", specialist_id=target_user_id))
    return redirect(url_for("marketplace.index"))
