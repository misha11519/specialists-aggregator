import sqlite3
from pathlib import Path

from flask import current_app, g

from .access import connect_access
from .schema import prepare_access


def get_db():
    if "db" not in g:
        backend = current_app.config.get("DATABASE_BACKEND", "access").lower()
        if backend == "sqlite":
            db_path = current_app.config["DATABASE"]
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA busy_timeout = 5000")
            g.db = conn
        elif backend == "access":
            g.db = connect_access(Path(current_app.config["ACCESS_DATABASE"]).resolve())
        else:
            raise RuntimeError(f"Неизвестный тип базы данных: {backend}")
    return g.db


def close_db(_error=None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db() -> None:
    config = current_app.config
    backend = config["DATABASE_BACKEND"].lower()
    if backend == "access":
        prepare_access(Path(config["ACCESS_DATABASE"]), config.get("AUTO_CREATE_ACCESS", True))
    db = get_db()
    if backend == "sqlite":
        schema = Path(__file__).with_name("sqlite.sql").read_text(encoding="utf-8")
        db.executescript(schema)
    seed_categories(db)


def seed_categories(db) -> None:
    categories = [
        ("Ремонт и строительство", "remont", "Мелкий ремонт, отделка и строительные работы", 10),
        ("Уборка и помощь по дому", "home", "Уборка, сборка мебели и бытовая помощь", 20),
        ("Репетиторы и обучение", "education", "Занятия, подготовка к экзаменам и обучение", 30),
        ("Дизайн и разработка", "design-dev", "Сайты, графика, интерфейсы и программирование", 40),
        ("Красота и здоровье", "beauty", "Уход, фитнес и персональные занятия", 50),
        ("Фото и видео", "photo-video", "Съёмка, монтаж и обработка материалов", 60),
        ("Перевозки и доставка", "delivery", "Грузоперевозки, переезды и курьерские услуги", 70),
        ("Юридические и деловые услуги", "business", "Консультации, документы и помощь бизнесу", 80),
        ("Компьютерная помощь", "computer-help", "Настройка техники, сети и программ", 90),
        ("Другое", "other", "Услуги, не вошедшие в остальные категории", 100),
    ]
    existing = {row[0] for row in db.execute("SELECT slug FROM categories").fetchall()}
    missing = [category for category in categories if category[1] not in existing]
    if missing:
        db.executemany("INSERT INTO categories(name, slug, description, sort_order) VALUES (?, ?, ?, ?)", missing)
        db.commit()


def init_app(app) -> None:
    app.teardown_appcontext(close_db)
    if app.config.get("AUTO_INIT_DATABASE", True):
        with app.app_context():
            init_db()
