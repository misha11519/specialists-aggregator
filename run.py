from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import logging
import os
import subprocess
import sys
from getpass import getpass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:5000"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Дело рядом")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--check", action="store_true")
    actions.add_argument("--create-admin", action="store_true")
    return parser.parse_args(argv)


def _ensure_deps() -> None:
    required = ("flask", "requests", "dotenv", "pyodbc", "win32com")
    if all(importlib.util.find_spec(m) is not None for m in required):
        return
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "-q", "-r", str(ROOT / "requirements.txt")],
        cwd=ROOT,
        check=True,
    )


def _check_db(app) -> None:
    from app.db import get_db
    from app.db.queries import QUERIES

    with app.app_context():
        db = get_db()
        for name in QUERIES:
            db.execute(f"SELECT TOP 1 * FROM [{name}]").fetchall()
    print(f"OK ({len(QUERIES)}/{len(QUERIES)})")


def _create_admin(app) -> None:
    from werkzeug.security import generate_password_hash
    from app.db import get_db

    email = input("Email: ").strip().lower()
    full_name = input("Имя: ").strip()
    password = getpass("Пароль (мин. 12 символов): ")
    if not email or "@" not in email or not full_name or len(password) < 12 or password != getpass("Повторите пароль: "):
        raise RuntimeError("Проверьте email, имя и пароль.")
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO users(email, password_hash, full_name, role) VALUES (?, ?, ?, 'admin')",
            (email, generate_password_hash(password), full_name),
        )
        db.commit()
    print("Администратор создан.")


def main(argv: list[str] | None = None) -> int:
    options = _parse_args(sys.argv[1:] if argv is None else argv)
    try:
        os.chdir(ROOT)
        _ensure_deps()
        os.environ.setdefault("ACCESS_DATABASE_PATH", str(ROOT / "marketplace.accdb"))
        os.environ.setdefault("API_MODE", "live")

        import flask.cli
        from app import create_app
        from app.db.seed import seed_demo

        app = create_app()

        if options.check:
            _check_db(app)
            return 0
        if options.create_admin:
            _create_admin(app)
            return 0

        with app.app_context(), contextlib.redirect_stdout(io.StringIO()):
            seed_demo("DemoPass123!")

        flask.cli.show_server_banner = lambda *_, **__: None
        logging.getLogger("werkzeug").setLevel(logging.ERROR)

        print(f"Запущено: {URL}", flush=True)
        app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
