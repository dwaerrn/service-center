"""Моделі замовлення на ремонт і запису історії його статусів.

Поля client_name, device_title, master_name тощо — не стовпці orders, а дані з JOIN
в ORDERS_QUERY (order_service): списку й картці потрібні імена, а не id.
"""

import sqlite3
from dataclasses import dataclass


@dataclass
class Order:
    """Замовлення на ремонт пристрою."""

    id: int
    order_number: str
    device_id: int
    receiver_id: int
    master_id: int | None
    problem_description: str
    diagnosis: str | None
    status: str
    estimated_cost: float | None
    final_cost: float | None
    created_at: str
    completed_at: str | None
    issued_at: str | None
    client_id: int = 0
    client_name: str = ""
    client_phone: str = ""
    device_type: str = ""
    device_title: str = ""
    receiver_name: str = ""
    master_name: str | None = None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Order":
        """Поля з JOIN беруться, лише якщо вони є серед стовпців запиту."""
        columns = row.keys()

        def joined(name: str, default):
            return row[name] if name in columns else default

        return cls(
            id=row["id"],
            order_number=row["order_number"],
            device_id=row["device_id"],
            receiver_id=row["receiver_id"],
            master_id=row["master_id"],
            problem_description=row["problem_description"],
            diagnosis=row["diagnosis"],
            status=row["status"],
            estimated_cost=row["estimated_cost"],
            final_cost=row["final_cost"],
            created_at=row["created_at"],
            completed_at=row["completed_at"],
            issued_at=row["issued_at"],
            client_id=joined("client_id", 0),
            client_name=joined("client_name", ""),
            client_phone=joined("client_phone", ""),
            device_type=joined("device_type", ""),
            device_title=joined("device_title", ""),
            receiver_name=joined("receiver_name", ""),
            master_name=joined("master_name", None),
        )


@dataclass
class StatusChange:
    """Один запис історії: хто, коли і з якого статусу в який перевів замовлення."""

    old_status: str | None
    new_status: str
    changed_at: str
    changed_by_name: str
    comment: str | None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "StatusChange":
        """Створює запис з рядка order_status_history (з ПІБ працівника з JOIN)."""
        return cls(
            old_status=row["old_status"],
            new_status=row["new_status"],
            changed_at=row["changed_at"],
            changed_by_name=row["changed_by_name"],
            comment=row["comment"],
        )
