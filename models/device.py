"""Модель пристрою, який належить клієнту."""

import sqlite3
from dataclasses import dataclass


@dataclass
class Device:
    """Пристрій клієнта: смартфон, планшет, ноутбук або інше."""

    id: int
    client_id: int
    type: str
    brand: str
    model: str
    serial_number: str | None

    @property
    def title(self) -> str:
        """Коротка назва для списків, наприклад «Apple iPhone 11»."""
        return f"{self.brand} {self.model}"

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Device":
        """Створює пристрій з рядка таблиці devices."""
        return cls(
            id=row["id"],
            client_id=row["client_id"],
            type=row["type"],
            brand=row["brand"],
            model=row["model"],
            serial_number=row["serial_number"],
        )
