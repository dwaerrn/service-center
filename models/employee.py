"""Модель працівника — дані про користувача програми.

Об'єкт Employee створюється після успішного входу і передається в головне вікно:
за полем role визначається, які вкладки бачить користувач.
Хеш пароля в модель навмисно не входить — після перевірки пароля він більше
ніде в програмі не потрібен.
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
