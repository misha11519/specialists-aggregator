from functools import wraps
from flask import g, abort, redirect, url_for, flash


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            flash("Для продолжения войдите в аккаунт.", "info")
            return redirect(url_for("auth.login", next=request_path()))
        return view(*args, **kwargs)
    return wrapped


def request_path():
    from flask import request
    return request.full_path if request.query_string else request.path


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if g.user["role"] not in roles:
                abort(403, description="У вашей учётной записи нет доступа к этому разделу.")
            return view(*args, **kwargs)
        return wrapped
    return decorator


def order_participant(order, user_id):
    return order and user_id in (order["customer_id"], order["specialist_id"])
