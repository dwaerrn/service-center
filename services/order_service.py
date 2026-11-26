"""Замовлення на ремонт: список з фільтрами, картка, історія статусів.

Обмеження «майстер бачить лише свої замовлення» реалізує вкладка: вона передає
master_id поточного майстра у get_orders(). Сервіс про ролі не знає.
"""

import sqlite3

from config import ROLE_MASTER
from db.database import fetch_all, fetch_one
from models.employee import Employee
from models.order import Order, StatusChange

# Базовий SELECT для списку й картки. Майстра може ще не бути — тому LEFT JOIN.
ORDERS_QUERY = """
    SELECT o.*,
           c.id AS client_id, c.full_name AS client_name, c.phone AS client_phone,
           d.type AS device_type, d.brand || ' ' || d.model AS device_title,
           r.full_name AS receiver_name, m.full_name AS master_name
    FROM orders o
    JOIN devices d ON d.id = o.device_id
    JOIN clients c ON c.id = d.client_id
    JOIN employees r ON r.id = o.receiver_id
    LEFT JOIN employees m ON m.id = o.master_id
"""


def get_orders(conn: sqlite3.Connection, status: str | None = None,
               master_id: int | None = None, date_from: str | None = None,
               date_to: str | None = None, number: str = "") -> list[Order]:
    """Список замовлень, нові зверху. Кожен фільтр зі значенням None/"" не застосовується.

    date_from / date_to — дати 'РРРР-ММ-ДД' включно (за датою прийому). created_at містить
    ще й час, тому верхня межа — «менше за наступний день», а не «<= date_to».
    number — частина номера: «0012» або «sc-2026-0012» (LIKE для латиниці без регістру).
    """
    conditions = []
    params = []
    if status:
        conditions.append("o.status = ?")
        params.append(status)
    if master_id is not None:
        conditions.append("o.master_id = ?")
        params.append(master_id)
    if date_from:
        conditions.append("o.created_at >= ?")
        params.append(date_from)
    if date_to:
        conditions.append("o.created_at < date(?, '+1 day')")
        params.append(date_to)
    number = number.strip()
    if number:
        conditions.append("o.order_number LIKE ?")
        params.append(f"%{number}%")

    sql = ORDERS_QUERY
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY o.created_at DESC, o.id DESC"
    return [Order.from_row(row) for row in fetch_all(conn, sql, tuple(params))]


def get_order(conn: sqlite3.Connection, order_id: int) -> Order | None:
    """Повертає замовлення за id або None, якщо такого немає."""
    row = fetch_one(conn, ORDERS_QUERY + " WHERE o.id = ?", (order_id,))
    return Order.from_row(row) if row else None


def get_status_history(conn: sqlite3.Connection, order_id: int) -> list[StatusChange]:
    """Історія статусів замовлення від прийому до поточного стану.

    id додано до сортування: два записи можуть мати однаковий час (зміна в ту саму секунду).
    """
    rows = fetch_all(conn, """
        SELECT h.*, e.full_name AS changed_by_name
        FROM order_status_history h
        JOIN employees e ON e.id = h.changed_by
        WHERE h.order_id = ?
        ORDER BY h.changed_at, h.id""", (order_id,))
    return [StatusChange.from_row(row) for row in rows]


def get_masters(conn: sqlite3.Connection) -> list[Employee]:
    """Активні майстри за ПІБ — для фільтра в списку й призначення на замовлення."""
    rows = fetch_all(conn, "SELECT * FROM employees WHERE role = ? AND is_active = 1 "
                           "ORDER BY full_name", (ROLE_MASTER,))
    return [Employee.from_row(row) for row in rows]
