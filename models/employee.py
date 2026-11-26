"""Модель працівника; після входу — поточний користувач сеансу.

password_hash навмисно не включено: потрібен лише в authenticate(),
а об'єкт живе весь сеанс і ходить між вікнами.
"""

import sqlite3
from dataclasses import dataclass


@dataclass
class Employee:
    """Працівник сервісного центру."""

    id: int
    full_name: str
    login: str
    role: str
    is_active: bool

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Employee":
        """Створює працівника з рядка таблиці employees."""
        return cls(
            id=row["id"],
            full_name=row["full_name"],
            login=row["login"],
            role=row["role"],
            is_active=bool(row["is_active"]),
        )
