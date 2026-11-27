"""Модель запчастини на складі."""

import sqlite3
from dataclasses import dataclass

from config import LOW_STOCK_THRESHOLD


@dataclass
class Part:
    """Запчастина: назва, поточна ціна і залишок на складі."""

    id: int
    name: str
    price: float
    quantity_in_stock: int

    @property
    def is_low(self) -> bool:
        """Залишок 0 або не більший за LOW_STOCK_THRESHOLD — час дозамовити."""
        return self.quantity_in_stock <= LOW_STOCK_THRESHOLD

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Part":
        """Створює запчастину з рядка таблиці parts."""
        return cls(
            id=row["id"],
            name=row["name"],
            price=row["price"],
            quantity_in_stock=row["quantity_in_stock"],
        )


@dataclass
class UsedPart:
    """Запчастина, списана на замовлення, з ціною на момент списання."""

    part_id: int
    name: str
    quantity: int
    price_at_moment: float

    @property
    def total(self) -> float:
        """Сума за рядок: кількість × ціна на момент списання."""
        return self.quantity * self.price_at_moment

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "UsedPart":
        """Створює запис з рядка order_parts (з назвою запчастини з JOIN)."""
        return cls(
            part_id=row["part_id"],
            name=row["name"],
            quantity=row["quantity"],
            price_at_moment=row["price_at_moment"],
        )
