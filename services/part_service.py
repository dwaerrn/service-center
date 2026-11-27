"""Склад запчастин: пошук, додавання й редагування позицій, надходження на склад.

Залишок змінюється лише надходженням (receive_stock) і списанням на замовлення —
у редагуванні його немає, щоб кількість не можна було «підправити» без причини.
Видалення немає свідомо: на запчастини посилаються виконані замовлення (order_parts).
"""

import sqlite3

from config import LOW_STOCK_THRESHOLD, ROLE_ADMIN
from db.database import execute, fetch_all, fetch_one
from models.employee import Employee
from models.part import Part

MSG_NO_RIGHTS = "Керувати складом може лише адміністратор"


class PartError(Exception):
    """Некоректні дані запчастини чи дія зі складом. Текст можна показати користувачу як є."""


def search_parts(conn: sqlite3.Connection, text: str = "", only_low: bool = False) -> list[Part]:
    """Пошук за частиною назви без урахування регістру; only_low — лише ті, що закінчуються.

    Сортування за назвою побайтове (як у клієнтів): назви на Є/І/Ї — перед «А».
    """
    rows = fetch_all(conn, """
        SELECT * FROM parts
        WHERE py_lower(name) LIKE ?
          AND (? = 0 OR quantity_in_stock <= ?)
        ORDER BY name""",
        (f"%{text.strip().lower()}%", int(only_low), LOW_STOCK_THRESHOLD))
    return [Part.from_row(row) for row in rows]


def get_part(conn: sqlite3.Connection, part_id: int) -> Part | None:
    """Повертає запчастину за id або None, якщо такої немає."""
    row = fetch_one(conn, "SELECT * FROM parts WHERE id = ?", (part_id,))
    return Part.from_row(row) if row else None


# --- Перевірка введених даних ---

def check_admin(employee: Employee) -> None:
    """Змінювати склад може лише адміністратор (майстер лише переглядає залишки)."""
    if employee.role != ROLE_ADMIN:
        raise PartError(MSG_NO_RIGHTS)


def check_part_fields(conn: sqlite3.Connection, name: str, price: float | None,
                      part_id: int | None = None) -> str:
    """Перевіряє назву й ціну; повертає назву без пробілів по краях.

    Назва унікальна без урахування регістру — UNIQUE у БД розрізняє «Термопаста»
    і «термопаста», а для складу це одна позиція. part_id — щоб при редагуванні
    не спрацювати на власну назву.
    """
    name = (name or "").strip()
    if not name:
        raise PartError("Вкажіть назву запчастини")
    if price is None or price < 0:
        raise PartError("Вкажіть ціну (0 або більше)")
    row = fetch_one(conn, "SELECT id FROM parts WHERE py_lower(name) = ? AND id IS NOT ?",
                    (name.lower(), part_id))
    if row:
        raise PartError("Запчастина з такою назвою вже є на складі")
    return name


# --- Зміни складу (лише адміністратор) ---

def add_part(conn: sqlite3.Connection, name: str, price: float | None, quantity: int,
             employee: Employee) -> Part:
    """Додає нову позицію на склад з початковим залишком і повертає її."""
    check_admin(employee)
    name = check_part_fields(conn, name, price)
    if quantity < 0:
        raise PartError("Кількість не може бути від'ємною")
    with conn:
        part_id = execute(conn, "INSERT INTO parts (name, price, quantity_in_stock) "
                                "VALUES (?, ?, ?)", (name, price, quantity))
    return get_part(conn, part_id)


def update_part(conn: sqlite3.Connection, part_id: int, name: str, price: float | None,
                employee: Employee) -> Part:
    """Змінює назву й ціну. Ціна в уже виконаних замовленнях не зміниться (price_at_moment)."""
    check_admin(employee)
    name = check_part_fields(conn, name, price, part_id)
    with conn:
        execute(conn, "UPDATE parts SET name = ?, price = ? WHERE id = ?",
                (name, price, part_id))
    return get_part(conn, part_id)


def receive_stock(conn: sqlite3.Connection, part_id: int, quantity: int,
                  employee: Employee) -> Part:
    """Надходження: збільшує залишок на quantity штук (лише додатне число)."""
    check_admin(employee)
    if quantity <= 0:
        raise PartError("Кількість надходження має бути більшою за 0")
    if get_part(conn, part_id) is None:
        raise PartError("Запчастину не знайдено")
    with conn:
        execute(conn, "UPDATE parts SET quantity_in_stock = quantity_in_stock + ? WHERE id = ?",
                (quantity, part_id))
    return get_part(conn, part_id)
