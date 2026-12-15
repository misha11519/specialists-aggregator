from app import create_app


try:
    app = create_app()
except (OSError, RuntimeError) as exc:
    raise SystemExit(f"Не удалось запустить сайт. {exc}") from None

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
