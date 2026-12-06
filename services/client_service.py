"""Клієнти та їхні пристрої: пошук, перегляд, додавання, редагування.

Видалення немає свідомо: на клієнтів і пристрої посилаються замовлення.
"""

import sqlite3

from config import DEVICE_TYPES, ROLE_ADMIN, ROLE_RECEIVER
from db.database import execute, fetch_all, fetch_one
from models.client import Client
from models.device import Device
from models.employee import Employee

MSG_PHONE_FORMAT = "Телефон має бути у форматі +380XXXXXXXXX"
MSG_NO_RIGHTS = "Недостатньо прав для цієї дії"


class ClientError(Exception):
    """Некоректні дані клієнта чи пристрою. Текст можна показати користувачу як є."""

# Базовий SELECT для списків клієнтів; підзапити рахують пристрої й замовлення одним запитом.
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
    """Пошук за частиною ПІБ (без урахування регістру) або цифрами телефону.

    Порожній запит — усі клієнти. З телефону беруться лише цифри: «45 01» знайде +380671234501.
    Сортування за full_name побайтове: імена на Є/І/Ї опиняться перед «А».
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


def get_device(conn: sqlite3.Connection, device_id: int) -> Device | None:
    """Повертає пристрій за id або None, якщо такого немає."""
    row = fetch_one(conn, "SELECT * FROM devices WHERE id = ?", (device_id,))
    return Device.from_row(row) if row else None


# --- Права ---

def can_manage_clients(employee: Employee) -> bool:
    """Клієнтів і пристрої ведуть приймальник та адміністратор."""
    return employee.role in (ROLE_RECEIVER, ROLE_ADMIN)


def check_rights(employee: Employee) -> None:
    """Кидає ClientError, якщо працівник не може змінювати клієнтів і пристрої."""
    if not can_manage_clients(employee):
        raise ClientError(MSG_NO_RIGHTS)


# --- Перевірка введених даних ---

def normalize_phone(text: str) -> str:
    """Нормалізує український номер до +380XXXXXXXXX (приймає 380…, 0…, з пробілами/дужками)."""
    digits = only_digits(text)
    if len(digits) == 10 and digits.startswith("0"):
        digits = "38" + digits
    if len(digits) != 12 or not digits.startswith("380"):
        raise ClientError(MSG_PHONE_FORMAT)
    return "+" + digits


def clean_email(text: str | None) -> str | None:
    """Порожнє → None. Перевірка свідомо мінімальна: x@y.z без пробілів."""
    email = (text or "").strip()
    if not email:
        return None
    name, at, domain = email.partition("@")
    if not at or not name or "." not in domain or " " in email:
        raise ClientError("Некоректна електронна пошта")
    return email


def require_text(text: str | None, message: str) -> str:
    """Повертає текст без пробілів по краях або кидає ClientError, якщо він порожній."""
    value = (text or "").strip()
    if not value:
        raise ClientError(message)
    return value


def check_phone_is_free(conn: sqlite3.Connection, phone: str, client_id: int | None = None) -> None:
    """Телефон зайнятий іншим клієнтом → ClientError.

    client_id передається при редагуванні, щоб не спрацювати на власний номер клієнта.
    """
    row = fetch_one(conn, "SELECT full_name FROM clients WHERE phone = ? AND id IS NOT ?",
                    (phone, client_id))
    if row:
        raise ClientError(f"Клієнт з таким телефоном уже є: {row['full_name']}")


# --- Клієнти ---

def add_client(conn: sqlite3.Connection, full_name: str, phone: str, email: str | None,
               employee: Employee) -> Client:
    """Реєструє нового клієнта і повертає його."""
    check_rights(employee)
    full_name = require_text(full_name, "Вкажіть ПІБ клієнта")
    phone = normalize_phone(phone)
    email = clean_email(email)
    check_phone_is_free(conn, phone)
    with conn:
        client_id = execute(conn, "INSERT INTO clients (full_name, phone, email) VALUES (?, ?, ?)",
                            (full_name, phone, email))
    return get_client(conn, client_id)


def update_client(conn: sqlite3.Connection, client_id: int, full_name: str, phone: str,
                  email: str | None, employee: Employee) -> Client:
    """Змінює дані клієнта і повертає оновленого клієнта."""
    check_rights(employee)
    full_name = require_text(full_name, "Вкажіть ПІБ клієнта")
    phone = normalize_phone(phone)
    email = clean_email(email)
    check_phone_is_free(conn, phone, client_id)
    with conn:
        execute(conn, "UPDATE clients SET full_name = ?, phone = ?, email = ? WHERE id = ?",
                (full_name, phone, email, client_id))
    return get_client(conn, client_id)


# --- Пристрої ---

def check_device_fields(device_type: str, brand: str, model: str,
                        serial_number: str | None) -> tuple[str, str, str, str | None]:
    """Перевіряє поля пристрою і повертає їх очищеними від зайвих пробілів."""
    if device_type not in DEVICE_TYPES:
        raise ClientError("Оберіть тип пристрою зі списку")
    brand = require_text(brand, "Вкажіть виробника пристрою")
    model = require_text(model, "Вкажіть модель пристрою")
    serial_number = (serial_number or "").strip() or None
    return device_type, brand, model, serial_number


def add_device(conn: sqlite3.Connection, client_id: int, device_type: str, brand: str,
               model: str, serial_number: str | None, employee: Employee) -> Device:
    """Додає клієнту новий пристрій і повертає його."""
    check_rights(employee)
    fields = check_device_fields(device_type, brand, model, serial_number)
    with conn:
        device_id = execute(conn, "INSERT INTO devices (client_id, type, brand, model, "
                                  "serial_number) VALUES (?, ?, ?, ?, ?)", (client_id, *fields))
    return get_device(conn, device_id)


def update_device(conn: sqlite3.Connection, device_id: int, device_type: str, brand: str,
                  model: str, serial_number: str | None, employee: Employee) -> Device:
    """Змінює дані пристрою і повертає оновлений пристрій."""
    check_rights(employee)
    fields = check_device_fields(device_type, brand, model, serial_number)
    with conn:
        execute(conn, "UPDATE devices SET type = ?, brand = ?, model = ?, serial_number = ? "
                      "WHERE id = ?", (*fields, device_id))
    return get_device(conn, device_id)
