"""Облікові записи працівників: перелік, додавання, зміна ПІБ і ролі, вимкнення, скидання пароля.

Усім цим керує лише адміністратор. Видалення немає свідомо: на працівників посилаються
замовлення та історія статусів — звільненого працівника вимикають (is_active = 0).
Логін після створення не змінюється: за ним входять, і так менше перевірок.
"""

import sqlite3

from config import ROLE_ADMIN, ROLE_MASTER, ROLES, STATUS_ISSUED, STATUS_READY, STATUS_REFUSED
from db.database import execute, fetch_all, fetch_one
from models.employee import Employee
from services.auth_service import hash_password

MIN_PASSWORD_LENGTH = 6
MSG_NO_RIGHTS = "Керувати працівниками може лише адміністратор"


class EmployeeError(Exception):
    """Некоректні дані працівника чи заборонена дія. Текст можна показати користувачу як є."""


def can_manage_employees(employee: Employee) -> bool:
    """Додавати, змінювати й вимикати працівників може лише адміністратор."""
    return employee.role == ROLE_ADMIN


def list_employees(conn: sqlite3.Connection) -> list[Employee]:
    """Усі працівники: спершу активні, далі вимкнені; усередині — за ПІБ."""
    rows = fetch_all(conn, "SELECT * FROM employees ORDER BY is_active DESC, full_name")
    return [Employee.from_row(row) for row in rows]


def get_employee(conn: sqlite3.Connection, employee_id: int) -> Employee | None:
    """Повертає працівника за id або None, якщо такого немає."""
    row = fetch_one(conn, "SELECT * FROM employees WHERE id = ?", (employee_id,))
    return Employee.from_row(row) if row else None


def count_open_orders(conn: sqlite3.Connection, master_id: int) -> int:
    """Замовлення майстра, де від нього ще потрібна робота (до «Готово»/«Відмова»).

    Готові й відмовлені чекають лише видачі приймальником — майстер там уже не потрібен.
    """
    row = fetch_one(conn, """
        SELECT COUNT(*) AS n FROM orders
        WHERE master_id = ? AND status NOT IN (?, ?, ?)""",
        (master_id, STATUS_READY, STATUS_REFUSED, STATUS_ISSUED))
    return row["n"]


# --- Перевірка введених даних ---

def check_admin(current: Employee) -> None:
    """Кидає EmployeeError, якщо поточний користувач — не адміністратор."""
    if not can_manage_employees(current):
        raise EmployeeError(MSG_NO_RIGHTS)


def check_full_name(full_name: str) -> str:
    """ПІБ не порожнє; повертає його без пробілів по краях."""
    full_name = (full_name or "").strip()
    if not full_name:
        raise EmployeeError("Вкажіть ПІБ працівника")
    return full_name


def check_role(role: str) -> None:
    """Роль — лише з переліку config.ROLES (той самий CHECK є в schema.sql)."""
    if role not in ROLES:
        raise EmployeeError("Оберіть роль зі списку")


def check_login(conn: sqlite3.Connection, login: str) -> str:
    """Логін без пробілів, унікальний без урахування регістру; повертає його обрізаним.

    UNIQUE у БД розрізняє «Admin» і «admin», а вхід — ні (порівняння точне),
    тож два такі логіни лише плутали б працівників.
    """
    login = (login or "").strip()
    if not login:
        raise EmployeeError("Вкажіть логін")
    if " " in login:
        raise EmployeeError("Логін не може містити пробілів")
    if fetch_one(conn, "SELECT id FROM employees WHERE py_lower(login) = ?", (login.lower(),)):
        raise EmployeeError("Працівник з таким логіном уже є")
    return login


def check_password(password: str) -> None:
    """Єдина вимога до пароля — довжина (погоджено з автором: без інших правил)."""
    if len(password or "") < MIN_PASSWORD_LENGTH:
        raise EmployeeError(f"Пароль має містити щонайменше {MIN_PASSWORD_LENGTH} символів")


def get_other_employee(conn: sqlite3.Connection, employee_id: int,
                       current: Employee) -> Employee:
    """Працівник для зміни ролі чи вимкнення — не сам адміністратор.

    Заборона змінювати власну роль і вимикати себе водночас гарантує, що активний
    адміністратор завжди лишається (поточний користувач і є ним) — окремої перевірки
    «останнього адміністратора» не треба.
    """
    target = get_employee(conn, employee_id)
    if target is None:
        raise EmployeeError("Працівника не знайдено")
    if target.id == current.id:
        raise EmployeeError("Не можна змінити роль чи вимкнути власний обліковий запис")
    return target


def check_no_open_orders(conn: sqlite3.Connection, target: Employee) -> None:
    """Майстра з незавершеними замовленнями не можна вимкнути чи перевести на іншу роль."""
    if target.role != ROLE_MASTER:
        return
    open_count = count_open_orders(conn, target.id)
    if open_count:
        raise EmployeeError(f"У майстра {open_count} незавершених замовлень — "
                            "спершу передайте їх іншому майстру")


# --- Зміни (лише адміністратор) ---

def add_employee(conn: sqlite3.Connection, full_name: str, login: str, role: str,
                 password: str, current: Employee) -> Employee:
    """Створює активного працівника і повертає його."""
    check_admin(current)
    full_name = check_full_name(full_name)
    login = check_login(conn, login)
    check_role(role)
    check_password(password)
    with conn:
        employee_id = execute(conn, """
            INSERT INTO employees (full_name, login, password_hash, role)
            VALUES (?, ?, ?, ?)""", (full_name, login, hash_password(password), role))
    return get_employee(conn, employee_id)


def update_employee(conn: sqlite3.Connection, employee_id: int, full_name: str, role: str,
                    current: Employee) -> Employee:
    """Змінює ПІБ і роль. Власне ПІБ змінити можна, власну роль — ні."""
    check_admin(current)
    full_name = check_full_name(full_name)
    check_role(role)
    target = get_employee(conn, employee_id)
    if target is None:
        raise EmployeeError("Працівника не знайдено")
    if role != target.role:
        target = get_other_employee(conn, employee_id, current)
        check_no_open_orders(conn, target)
    with conn:
        execute(conn, "UPDATE employees SET full_name = ?, role = ? WHERE id = ?",
                (full_name, role, employee_id))
    return get_employee(conn, employee_id)


def set_active(conn: sqlite3.Connection, employee_id: int, active: bool,
               current: Employee) -> Employee:
    """Вмикає або вимикає обліковий запис. Вимкнений не може увійти й не призначається майстром."""
    check_admin(current)
    target = get_other_employee(conn, employee_id, current)
    if not active:
        check_no_open_orders(conn, target)
    with conn:
        execute(conn, "UPDATE employees SET is_active = ? WHERE id = ?",
                (int(active), employee_id))
    return get_employee(conn, employee_id)


def reset_password(conn: sqlite3.Connection, employee_id: int, new_password: str,
                   current: Employee) -> None:
    """Задає новий пароль (і собі теж). Старий не питаємо: скидають, коли його забули."""
    check_admin(current)
    check_password(new_password)
    if get_employee(conn, employee_id) is None:
        raise EmployeeError("Працівника не знайдено")
    with conn:
        execute(conn, "UPDATE employees SET password_hash = ? WHERE id = ?",
                (hash_password(new_password), employee_id))
