"""Перетворення значень з БД у вигляд для інтерфейсу і назад (суми, введені користувачем)."""

import math
from datetime import datetime

DB_DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def format_date(value: str | None) -> str:
    """«2026-09-02 10:15:00» → «02.09.2026»; порожнє значення → порожній рядок."""
    if not value:
        return ""
    return datetime.strptime(value, DB_DATETIME_FORMAT).strftime("%d.%m.%Y")


def format_money(value: float | None) -> str:
    """3400.0 → «3 400,00 грн»; None → порожній рядок."""
    if value is None:
        return ""
    return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " грн"


def format_datetime(value: str | None) -> str:
    """«2026-09-02 10:15:00» → «02.09.2026 10:15»; порожнє значення → порожній рядок."""
    if not value:
        return ""
    return datetime.strptime(value, DB_DATETIME_FORMAT).strftime("%d.%m.%Y %H:%M")


def money_to_text(value: float | None) -> str:
    """Сума для поля введення: 1200.0 → «1200», 1090.5 → «1090,50»; None → «»."""
    if value is None:
        return ""
    return f"{value:.0f}" if value == int(value) else f"{value:.2f}".replace(".", ",")


def parse_money(text: str) -> float | None:
    """Сума з поля введення: «1 200,50» → 1200.5, порожньо → None, «абв» → ValueError."""
    cleaned = text.replace(" ", "").replace("грн", "").replace(",", ".")
    if not cleaned:
        return None
    value = float(cleaned)
    # float() приймає «nan» та «inf» — у БД такі «суми» потрапити не повинні.
    if not math.isfinite(value):
        raise ValueError(text)
    return value


def format_days(value: float | None) -> str:
    """3.956 → «4,0 дн.»; None (немає даних) → «—»."""
    if value is None:
        return "—"
    return f"{value:.1f}".replace(".", ",") + " дн."


def short_name(full_name: str) -> str:
    """«Бондар Сергій Миколайович» → «Бондар С. М.»; для вузьких колонок."""
    surname, *names = full_name.split()
    return " ".join([surname] + [f"{name[0]}." for name in names])


def format_phone(phone: str) -> str:
    """«+380671234501» → «+38 (067) 123-45-01»; інший формат повертається без змін."""
    if len(phone) != 13 or not phone.startswith("+380"):
        return phone
    digits = phone[3:]  # 0671234501
    return f"+38 ({digits[:3]}) {digits[3:6]}-{digits[6:8]}-{digits[8:]}"
