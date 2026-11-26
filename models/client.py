"""Модель клієнта.

device_count і order_count — не стовпці таблиці, а агрегати з CLIENTS_QUERY
(client_service); якщо запит їх не повертає, лишаються 0.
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
        """Лічильники беруться, лише якщо вони є серед стовпців запиту."""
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
