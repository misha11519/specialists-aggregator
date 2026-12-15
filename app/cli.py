import click
from flask import current_app
from werkzeug.security import generate_password_hash

from .db import get_db, init_db


def init_app(app):
    @app.cli.command("init-db")
    def init_database():
        if not current_app.config.get("AUTO_INIT_DATABASE", True):
            init_db()
        click.echo("База данных проверена и заполнена категориями.")

    @app.cli.command("create-admin", help="Создать учётную запись администратора.")
    def create_admin():
        email = click.prompt("Email администратора").strip().lower()
        full_name = click.prompt("Имя администратора").strip()
        password = click.prompt("Пароль (не менее 12 символов)", hide_input=True, confirmation_prompt=True)
        if len(password) < 12:
            raise click.ClickException("Пароль должен содержать не менее 12 символов.")
        db = get_db()
        try:
            db.execute(
                "INSERT INTO users(email, password_hash, full_name, role) VALUES (?, ?, ?, 'admin')",
                (email, generate_password_hash(password), full_name),
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            raise click.ClickException(f"Не удалось создать администратора. {exc}") from exc
        click.echo("Администратор создан.")
