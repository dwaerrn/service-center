"""Склад запчастин: пошук, додавання й редагування позицій, надходження, списання на замовлення.

Залишок змінюється лише надходженням (receive_stock) і списанням на замовлення —
у редагуванні його немає, щоб кількість не можна було «підправити» без причини.
Видалення немає свідомо: на запчастини посилаються виконані замовлення (order_parts).
"""

import sqlite3

from config import LOW_STOCK_THRESHOLD, ROLE_ADMIN, STATUS_IN_REPAIR, STATUS_ISSUED
from db.database import execute, fetch_all, fetch_one
from models.employee import Employee
from models.order import Order
from models.part import Part, UsedPart
from services.order_service import can_edit_repair_info, get_order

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


# --- Запчастини в замовленні ---

def get_order_parts(conn: sqlite3.Connection, order_id: int) -> list[UsedPart]:
    """Запчастини, списані на замовлення, у порядку назв."""
    rows = fetch_all(conn, """
        SELECT op.*, p.name
        FROM order_parts op
        JOIN parts p ON p.id = op.part_id
        WHERE op.order_id = ?
        ORDER BY p.name""", (order_id,))
    return [UsedPart.from_row(row) for row in rows]


def get_order_for_parts(conn: sqlite3.Connection, order_id: int,
                        employee: Employee) -> Order:
    """Замовлення, із запчастинами якого працівник має право працювати, або PartError.

    Права ті самі, що на діагностику й вартість: майстер замовлення або адміністратор.
    """
    order = get_order(conn, order_id)
    if order is None:
        raise PartError("Замовлення не знайдено")
    if order.status == STATUS_ISSUED:
        raise PartError("Замовлення вже видано — запчастини змінити не можна")
    if not can_edit_repair_info(employee, order):
        raise PartError("Списувати запчастини може майстер замовлення або адміністратор")
    return order


def use_part(conn: sqlite3.Connection, order_id: int, part_id: int, quantity: int,
             employee: Employee) -> list[UsedPart]:
    """Списує quantity штук на замовлення «В ремонті»; повертає оновлений перелік запчастин.

    Повторне списання тієї самої запчастини додає кількість до наявного рядка, ціна
    лишається першою: у order_parts один рядок на пару (замовлення, запчастина).
    """
    order = get_order_for_parts(conn, order_id, employee)
    if order.status != STATUS_IN_REPAIR:
        raise PartError(f"Списати запчастину можна лише в статусі «{STATUS_IN_REPAIR}»")
    if quantity <= 0:
        raise PartError("Кількість має бути більшою за 0")
    part = get_part(conn, part_id)
    if part is None:
        raise PartError("Оберіть запчастину зі списку")
    if part.quantity_in_stock < quantity:
        raise PartError(f"На складі лише {part.quantity_in_stock} шт. «{part.name}»")
    with conn:
        execute(conn, "UPDATE parts SET quantity_in_stock = quantity_in_stock - ? WHERE id = ?",
                (quantity, part_id))
        execute(conn, """
            INSERT INTO order_parts (order_id, part_id, quantity, price_at_moment)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (order_id, part_id)
                DO UPDATE SET quantity = quantity + excluded.quantity""",
            (order_id, part_id, quantity, part.price))
    return get_order_parts(conn, order_id)


def return_part(conn: sqlite3.Connection, order_id: int, part_id: int,
                employee: Employee) -> list[UsedPart]:
    """Повертає на склад увесь рядок (помилкове списання або відмова); до видачі техніки."""
    get_order_for_parts(conn, order_id, employee)
    row = fetch_one(conn, "SELECT quantity FROM order_parts WHERE order_id = ? AND part_id = ?",
                    (order_id, part_id))
    if row is None:
        raise PartError("Цієї запчастини немає в замовленні")
    with conn:
        execute(conn, "UPDATE parts SET quantity_in_stock = quantity_in_stock + ? WHERE id = ?",
                (row["quantity"], part_id))
        execute(conn, "DELETE FROM order_parts WHERE order_id = ? AND part_id = ?",
                (order_id, part_id))
    return get_order_parts(conn, order_id)
