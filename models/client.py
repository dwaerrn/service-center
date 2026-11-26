"""Модель клієнта сервісного центру.

Крім полів таблиці clients, модель має два лічильники — кількість пристроїв
і замовлень клієнта. Вони обчислюються запитом списку клієнтів і показуються
у вкладці «Клієнти»; у самій таблиці БД цих полів немає.
"""

import sqlite3
from dataclasses import dataclass


@dataclass
class Client:
    """Клієнт, який здає техніку в ремонт."""

    id: int
    full_name: str
    phone: str
    email: str | None
    created_at: str
    device_count: int = 0
    order_count: int = 0

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Client":
        """Створює клієнта з рядка результату запиту (лічильники — якщо вони є в запиті)."""
        columns = row.keys()
        return cls(
            id=row["id"],
            full_name=row["full_name"],
            phone=row["phone"],
            email=row["email"],
            created_at=row["created_at"],
            device_count=row["device_count"] if "device_count" in columns else 0,
            order_count=row["order_count"] if "order_count" in columns else 0,
        )
