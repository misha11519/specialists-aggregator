from __future__ import annotations

import os
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

import requests

MODE = os.getenv("API_MODE", "live").strip().lower()
RATE_URL = "https://api.frankfurter.dev/v2/rate/rub/usd"
SOURCE_URL = "https://frankfurter.dev/"
DEMO_RATE = {"rate": "0.012", "date": "2025-01-15", "base": "RUB", "quote": "USD"}
REQUEST_TIMEOUT = 5


class ExchangeAPIError(RuntimeError):
    pass

def current_mode() -> str:
    mode = MODE.strip().lower()
    if mode not in {"live", "demo", "offline"}:
        raise ValueError("API_MODE должен быть live, demo или offline")
    return mode


def get_json(url: str, params: dict[str, Any] | None = None, sample: Any = None) -> Any:
    mode = current_mode()
    if mode == "demo":
        return sample
    if mode == "offline":
        raise requests.Timeout("Отключённый режим API")

    response = requests.get(url, params=params or {}, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    try:
        return response.json(parse_float=Decimal)
    except ValueError as exc:
        raise ExchangeAPIError("Внешний сервис вернул некорректный JSON") from exc


def _amount(value: Any) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("Некорректная сумма") from exc
    if not amount.is_finite() or not Decimal("0") <= amount <= Decimal("1000000000000"):
        raise ValueError("Сумма должна быть от 0 до 1 000 000 000 000")
    return amount


def _format_money(value: Decimal) -> str:
    return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def rub_usd_rate() -> dict[str, Any]:

    data = get_json(RATE_URL, {}, DEMO_RATE)
    if not isinstance(data, dict):
        raise ExchangeAPIError("Ответ сервиса имеет неверный формат")

    try:
        rate = Decimal(str(data["rate"]))
        stamp = date.fromisoformat(str(data["date"])).isoformat()
    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
        raise ExchangeAPIError("В ответе сервиса отсутствуют корректные курс или дата") from exc

    base = str(data.get("base", "")).upper()
    quote = str(data.get("quote", "")).upper()
    if base != "RUB" or quote != "USD":
        raise ExchangeAPIError("Сервис вернул другую валютную пару")
    if isinstance(data.get("rate"), bool) or not rate.is_finite() or not Decimal("0") < rate < Decimal("1000"):
        raise ExchangeAPIError("Сервис вернул некорректный курс")

    return {
        "base": "RUB",
        "quote": "USD",
        "rate": rate,
        "date": stamp,
        "source": "Frankfurter",
        "url": SOURCE_URL,
        "demo": current_mode() == "demo",
    }


def convert_rub_usd(amount: Any, maximum: Any | None = None) -> dict[str, Any]:
    low = _amount(amount)
    high = _amount(maximum) if maximum is not None else None
    if high is not None and low > high:
        raise ValueError("Минимальная сумма не может превышать максимальную")

    info = rub_usd_rate()
    rate: Decimal = info["rate"]
    result = {
        **info,
        "amount_rub": _format_money(low),
        "amount_usd": _format_money(low * rate),
    }
    if high is not None:
        result["maximum_rub"] = _format_money(high)
        result["maximum_usd"] = _format_money(high * rate)
    return result


def price_usd(price_rub: Any, maximum: Any | None = None):

    data = convert_rub_usd(price_rub, maximum)
    converted = data["amount_usd"]
    if maximum is not None:
        converted = f"{converted}–{data['maximum_usd']}"
    return f"≈ {converted} USD ({data['date']})", data["source"], data["url"]


def load_extra(provider, *args):

    try:
        text, source, url = provider(*args)
        return {
            "text": text,
            "source": source,
            "url": url,
            "demo": current_mode() == "demo",
            "error": None,
        }
    except requests.Timeout:
        message = "Время ожидания истекло. Повторите позже."
    except requests.RequestException:
        message = "Нет связи с внешним сервисом."
    except (ExchangeAPIError, KeyError, ValueError, TypeError, InvalidOperation):
        message = "Дополнительные данные недоступны."
    return {"error": message}
