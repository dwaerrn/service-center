"""Замовлення на ремонт: список, картка, створення, зміна статусу, призначення майстра.

Хто що може робити із замовленням (ролі) перевіряє цей модуль — UI лише ховає
недоступні кнопки. Видимість «лише свої замовлення» для майстра — фільтр master_id,
який вкладка передає у get_orders().
"""

import sqlite3
from datetime import datetime

from config import (ALLOWED_TRANSITIONS, ROLE_ADMIN, ROLE_MASTER, ROLE_RECEIVER,
                    STATUS_ACCEPTED, STATUS_ISSUED, STATUS_READY, STATUS_REFUSED)
from db.database import execute, fetch_all, fetch_one
from models.employee import Employee
from models.order import Order, StatusChange

MSG_NO_RIGHTS = "Недостатньо прав для цієї дії"


class OrderError(Exception):
    """Дію із замовленням виконати не можна. Текст можна показати користувачу як є."""


class InvalidStatusTransition(OrderError):
    """Перехід між статусами не дозволений правилами ALLOWED_TRANSITIONS."""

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


def now_text() -> str:
    """Поточний момент у форматі зберігання дат у БД."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_active_master(conn: sqlite3.Connection, master_id: int) -> Employee:
    """Повертає майстра за id або кидає OrderError, якщо це не активний майстер."""
    row = fetch_one(conn, "SELECT * FROM employees WHERE id = ? AND role = ? AND is_active = 1",
                    (master_id, ROLE_MASTER))
    if not row:
        raise OrderError("Оберіть майстра зі списку")
    return Employee.from_row(row)


def check_cost(value: float | None, message: str) -> float | None:
    """Сума може бути не вказана (None), але не від'ємна."""
    if value is not None and value < 0:
        raise OrderError(message)
    return value


def get_order_or_error(conn: sqlite3.Connection, order_id: int) -> Order:
    """Як get_order(), але відсутнє замовлення → OrderError (напр. видалене з іншого вікна)."""
    order = get_order(conn, order_id)
    if order is None:
        raise OrderError("Замовлення не знайдено")
    return order


# --- Створення ---

def generate_order_number(conn: sqlite3.Connection, year: int) -> str:
    """Наступний номер року: SC-2026-0039 → SC-2026-0040; перший у році — SC-РРРР-0001.

    MAX по рядку працює, бо NNNN доповнено нулями до 4 цифр (до 9999 замовлень на рік).
    """
    prefix = f"SC-{year}-"
    row = fetch_one(conn, "SELECT MAX(order_number) AS last FROM orders WHERE order_number LIKE ?",
                    (prefix + "%",))
    last_number = int(row["last"][len(prefix):]) if row["last"] else 0
    return f"{prefix}{last_number + 1:04d}"


def create_order(conn: sqlite3.Connection, device_id: int, receiver: Employee,
                 problem_description: str, master_id: int | None = None,
                 estimated_cost: float | None = None) -> Order:
    """Приймає пристрій у ремонт: замовлення «Прийнято» + перший запис історії.

    Номер генерується в тій самій транзакції, що й INSERT, — два однакові номери
    неможливі навіть при двох вікнах програми (UNIQUE підстрахує в будь-якому разі).
    """
    if receiver.role not in (ROLE_RECEIVER, ROLE_ADMIN):
        raise OrderError(MSG_NO_RIGHTS)
    problem_description = (problem_description or "").strip()
    if not problem_description:
        raise OrderError("Опишіть несправність")
    if not fetch_one(conn, "SELECT id FROM devices WHERE id = ?", (device_id,)):
        raise OrderError("Оберіть пристрій клієнта")
    if master_id is not None:
        get_active_master(conn, master_id)
    check_cost(estimated_cost, "Орієнтовна вартість не може бути від'ємною")

    now = now_text()
    with conn:
        number = generate_order_number(conn, datetime.now().year)
        order_id = execute(conn, """
            INSERT INTO orders (order_number, device_id, receiver_id, master_id,
                                problem_description, estimated_cost, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (number, device_id, receiver.id, master_id, problem_description,
             estimated_cost, STATUS_ACCEPTED, now))
        add_history(conn, order_id, None, STATUS_ACCEPTED, receiver.id, now, None)
    return get_order(conn, order_id)


def add_history(conn: sqlite3.Connection, order_id: int, old_status: str | None,
                new_status: str, employee_id: int, changed_at: str, comment: str | None) -> None:
    """Пише рядок історії. Викликати лише всередині «with conn:» разом зі зміною orders."""
    execute(conn, """
        INSERT INTO order_status_history (order_id, old_status, new_status, changed_by,
                                          changed_at, comment)
        VALUES (?, ?, ?, ?, ?, ?)""",
        (order_id, old_status, new_status, employee_id, changed_at, comment))


# --- Зміна статусу ---

def can_change_status(employee: Employee, order: Order, new_status: str) -> bool:
    """Чи має працівник право на такий перехід (без перевірки самого переходу).

    Приймальник лише видає техніку; майстер — усе інше, але тільки у своїх замовленнях;
    адміністратор — усе.
    """
    if employee.role == ROLE_ADMIN:
        return True
    if employee.role == ROLE_RECEIVER:
        return new_status == STATUS_ISSUED
    if employee.role == ROLE_MASTER:
        return order.master_id == employee.id and new_status != STATUS_ISSUED
    return False


def available_statuses(employee: Employee, order: Order) -> list[str]:
    """Статуси, у які працівник може перевести замовлення зараз — для кнопок у картці."""
    return [status for status in ALLOWED_TRANSITIONS[order.status]
            if can_change_status(employee, order, status)]


def check_status_change(employee: Employee, order: Order, new_status: str) -> None:
    """Кидає виняток, якщо перехід заборонений правилами, роллю або даними замовлення."""
    if new_status not in ALLOWED_TRANSITIONS[order.status]:
        raise InvalidStatusTransition(
            f"Не можна змінити статус «{order.status}» на «{new_status}»")
    if not can_change_status(employee, order, new_status):
        raise OrderError(MSG_NO_RIGHTS)
    if new_status == STATUS_READY and order.final_cost is None:
        raise OrderError("Перед статусом «Готово» вкажіть остаточну вартість")


def change_status(conn: sqlite3.Connection, order_id: int, new_status: str,
                  employee: Employee, comment: str | None = None) -> Order:
    """Переводить замовлення в новий статус і записує це в історію (одна транзакція).

    completed_at ставиться при «Готово»/«Відмова», issued_at — при «Видано».
    """
    order = get_order_or_error(conn, order_id)
    check_status_change(employee, order, new_status)
    comment = (comment or "").strip() or None

    now = now_text()
    with conn:
        execute(conn, "UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id))
        if new_status in (STATUS_READY, STATUS_REFUSED):
            execute(conn, "UPDATE orders SET completed_at = ? WHERE id = ?", (now, order_id))
        if new_status == STATUS_ISSUED:
            execute(conn, "UPDATE orders SET issued_at = ? WHERE id = ?", (now, order_id))
        add_history(conn, order_id, order.status, new_status, employee.id, now, comment)
    return get_order(conn, order_id)


# --- Майстер і дані ремонту ---

def can_assign_master(employee: Employee, order: Order) -> bool:
    """Призначає майстра приймальник або адміністратор; після видачі — ніхто."""
    return (employee.role in (ROLE_RECEIVER, ROLE_ADMIN)
            and order.status != STATUS_ISSUED)


def can_edit_repair_info(employee: Employee, order: Order) -> bool:
    """Діагностику й вартість веде майстер цього замовлення або адміністратор; після видачі — ніхто."""
    is_own_master = employee.role == ROLE_MASTER and order.master_id == employee.id
    return (is_own_master or employee.role == ROLE_ADMIN) and order.status != STATUS_ISSUED


def assign_master(conn: sqlite3.Connection, order_id: int, master_id: int,
                  employee: Employee) -> Order:
    """Призначає або змінює майстра (права — can_assign_master)."""
    order = get_order_or_error(conn, order_id)
    if order.status == STATUS_ISSUED:
        raise OrderError("Замовлення вже видано — майстра змінити не можна")
    if not can_assign_master(employee, order):
        raise OrderError(MSG_NO_RIGHTS)
    get_active_master(conn, master_id)
    with conn:
        execute(conn, "UPDATE orders SET master_id = ? WHERE id = ?", (master_id, order_id))
    return get_order(conn, order_id)


def update_repair_info(conn: sqlite3.Connection, order_id: int, diagnosis: str | None,
                       estimated_cost: float | None, final_cost: float | None,
                       employee: Employee) -> Order:
    """Зберігає діагностику й вартість (права — can_edit_repair_info)."""
    order = get_order_or_error(conn, order_id)
    if order.status == STATUS_ISSUED:
        raise OrderError("Замовлення вже видано — дані ремонту змінити не можна")
    if not can_edit_repair_info(employee, order):
        raise OrderError(MSG_NO_RIGHTS)
    diagnosis = (diagnosis or "").strip() or None
    check_cost(estimated_cost, "Орієнтовна вартість не може бути від'ємною")
    check_cost(final_cost, "Остаточна вартість не може бути від'ємною")
    with conn:
        execute(conn, "UPDATE orders SET diagnosis = ?, estimated_cost = ?, final_cost = ? "
                      "WHERE id = ?", (diagnosis, estimated_cost, final_cost, order_id))
    return get_order(conn, order_id)
