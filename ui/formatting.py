"""Перетворення значень з БД у вигляд для відображення в інтерфейсі."""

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


def format_phone(phone: str) -> str:
    """«+380671234501» → «+38 (067) 123-45-01»; інший формат повертається без змін."""
    if len(phone) != 13 or not phone.startswith("+380"):
        return phone
    digits = phone[3:]  # 0671234501
    return f"+38 ({digits[:3]}) {digits[3:6]}-{digits[6:8]}-{digits[8:]}"
