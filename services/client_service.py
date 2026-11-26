"""Робота з клієнтами та їхніми пристроями: пошук, перегляд, додавання, редагування.

Клієнтів і пристрої не видаляють: на них посилаються замовлення, а історія
ремонтів має зберігатися.
"""

import sqlite3

from db.database import fetch_all, fetch_one
from models.client import Client
from models.device import Device

# Список клієнтів разом із кількістю їхніх пристроїв і замовлень.
CLIENTS_QUERY = """
    SELECT c.*,
           (SELECT COUNT(*) FROM devices d WHERE d.client_id = c.id) AS device_count,
           (SELECT COUNT(*) FROM orders o JOIN devices d ON d.id = o.device_id
             WHERE d.client_id = c.id) AS order_count
    FROM clients c
"""


def only_digits(text: str) -> str:
    """Залишає в рядку лише цифри: «067 123-45» → «06712345»."""
    return "".join(char for char in text if char.isdigit())


def search_clients(conn: sqlite3.Connection, text: str = "") -> list[Client]:
    """Шукає клієнтів за частиною ПІБ або номера телефону; порожній запит — усі клієнти.

    ПІБ порівнюється без урахування регістру. У телефоні враховуються лише цифри,
    тому «45 01» знайде номер +380671234501.
    """
    text = text.strip()
    if not text:
        rows = fetch_all(conn, CLIENTS_QUERY + " ORDER BY c.full_name")
        return [Client.from_row(row) for row in rows]

    name_pattern = f"%{text.lower()}%"
    digits = only_digits(text)
    phone_pattern = f"%{digits}%" if digits else None
    rows = fetch_all(
        conn,
        CLIENTS_QUERY + """
        WHERE py_lower(c.full_name) LIKE ?
           OR (? IS NOT NULL AND c.phone LIKE ?)
        ORDER BY c.full_name""",
        (name_pattern, phone_pattern, phone_pattern),
    )
    return [Client.from_row(row) for row in rows]


def get_client(conn: sqlite3.Connection, client_id: int) -> Client | None:
    """Повертає клієнта за id або None, якщо такого немає."""
    row = fetch_one(conn, CLIENTS_QUERY + " WHERE c.id = ?", (client_id,))
    return Client.from_row(row) if row else None


def get_client_devices(conn: sqlite3.Connection, client_id: int) -> list[Device]:
    """Повертає пристрої клієнта в порядку додавання."""
    rows = fetch_all(conn, "SELECT * FROM devices WHERE client_id = ? ORDER BY id", (client_id,))
    return [Device.from_row(row) for row in rows]
