from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, g
from ..db import get_db
from ..security import roles_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.get("/")
@roles_required("admin")
def index():
    db = get_db()
    stats = {
        "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "specialists": db.execute("SELECT COUNT(*) FROM users WHERE role='specialist'").fetchone()[0],
        "tasks": db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0],
        "active_orders": db.execute("SELECT COUNT(*) FROM orders WHERE status IN ('active','completion_requested')").fetchone()[0],
        "new_reports": db.execute("SELECT COUNT(*) FROM reports WHERE status='new'").fetchone()[0],
    }
    users = db.execute("SELECT id,full_name,email,role,is_active,created_at FROM users ORDER BY created_at DESC LIMIT 12").fetchall()
    reports = db.execute("""SELECT r.*,u.full_name AS reporter_name,tu.full_name AS target_name,t.title AS task_title
                           FROM ((reports r INNER JOIN users u ON u.id=r.reporter_id)
                           LEFT JOIN users tu ON tu.id=r.target_user_id) LEFT JOIN tasks t ON t.id=r.task_id
                           ORDER BY IIF(r.status='new',0,1),r.created_at DESC LIMIT 8""").fetchall()
    return render_template("admin/index.html", stats=stats, users=users, reports=reports)


@bp.post("/users/<int:user_id>/toggle")
@roles_required("admin")
def toggle_user(user_id):
    if user_id == g.user["id"]:
        flash("Нельзя заблокировать собственную учётную запись.", "error")
        return redirect(url_for("admin.index"))
    db = get_db()
    user = db.execute("SELECT id,is_active,role FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        abort(404)
    active = 0 if user["is_active"] else 1
    db.execute("UPDATE users SET is_active=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (active, user_id))
    db.execute("INSERT INTO admin_actions(admin_id,action,target_type,target_id,details) VALUES (?,?,?,?,?)", (g.user["id"], "activate" if active else "deactivate", "user", user_id, "Изменение статуса пользователя"))
    db.commit()
    flash("Статус пользователя обновлён.", "success")
    return redirect(url_for("admin.index"))


@bp.get("/reports")
@roles_required("admin")
def reports():
    rows = get_db().execute(
        """SELECT r.*,u.full_name AS reporter_name,tu.full_name AS target_name,t.title AS task_title
           FROM ((reports r INNER JOIN users u ON u.id=r.reporter_id)
           LEFT JOIN users tu ON tu.id=r.target_user_id) LEFT JOIN tasks t ON t.id=r.task_id
           ORDER BY IIF(r.status='new',0,IIF(r.status='reviewing',1,2)),r.created_at DESC"""
    ).fetchall()
    return render_template("admin/reports.html", reports=rows)


@bp.post("/reports/<int:report_id>")
@roles_required("admin")
def update_report(report_id):
    status = request.form.get("status", "")
    comment = request.form.get("admin_comment", "").strip()[:1500]
    if status not in ("new", "reviewing", "resolved", "rejected"):
        abort(400)
    db = get_db()
    report = db.execute("SELECT id FROM reports WHERE id=?", (report_id,)).fetchone()
    if not report:
        abort(404)
    db.execute("UPDATE reports SET status=?,admin_comment=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (status, comment, report_id))
    db.execute("INSERT INTO admin_actions(admin_id,action,target_type,target_id,details) VALUES (?,?,?,?,?)", (g.user["id"], "update_report", "report", report_id, status))
    db.commit()
    flash("Жалоба обновлена.", "success")
    return redirect(url_for("admin.reports"))
