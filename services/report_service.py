"""Звіти для адміністратора: замовлення за період, виручка, час ремонту, завантаженість майстрів.

Кожен показник рахується за датою події, яку він описує:
- кількість замовлень — за датою прийому (orders.created_at);
- виручка — за датою видачі (orders.issued_at): клієнт платить, забираючи техніку;
- час ремонту — за моментом переходу в «Готово» (з order_status_history).
Межі періоду — дати 'РРРР-ММ-ДД' включно, як у фільтрі списку замовлень.
"""

import sqlite3
from dataclasses import dataclass

from config import (ROLE_ADMIN, ROLE_MASTER, STATUS_ACCEPTED, STATUS_APPROVAL, STATUS_DIAGNOSTICS,
                    STATUS_IN_REPAIR, STATUS_ISSUED, STATUS_READY, STATUS_REFUSED,
                    STATUS_WAITING_PART, STATUSES)
from db.database import fetch_all, fetch_one
from models.employee import Employee

# Умова «момент у періоді» для підстановки назви стовпця. Дати зберігаються з часом,
# тому верхня межа — «раніше за наступний день», а не «<= date_to».
IN_PERIOD = "{column} >= ? AND {column} < date(?, '+1 day')"

# «У роботі» — усе до завершення, включно з «Прийнято»: призначене, але ще не розпочате
# замовлення — теж навантаження майстра (і черга для непризначених).
ACTIVE_STATUSES = (STATUS_ACCEPTED, STATUS_DIAGNOSTICS, STATUS_APPROVAL, STATUS_WAITING_PART,
                   STATUS_IN_REPAIR)
UNASSIGNED = "не призначено"


class ReportError(Exception):
    """Немає прав на перегляд звітів."""


def check_admin(employee: Employee) -> None:
    """Звіти бачить лише адміністратор."""
    if employee.role != ROLE_ADMIN:
        raise ReportError("Звіти доступні лише адміністратору")


@dataclass
class PeriodSummary:
    """Підсумки за період для плиток і таблиці статусів у вкладці «Звіти»."""

    orders_total: int
    orders_by_status: dict[str, int]   # усі статуси з config.STATUSES, у тому ж порядку
    revenue: float
    issued_count: int
    avg_repair_days: float | None      # None — у періоді не завершено жодного ремонту


@dataclass
class MasterLoad:
    """Рядок таблиці завантаженості: один майстер (або непризначені замовлення)."""

    master_id: int | None              # None — рядок «не призначено»
    master_name: str
    in_progress: int                   # зараз у роботі, незалежно від періоду
    completed: int                     # перейшли в «Готово» або «Відмова» в періоді
    revenue: float                     # виручка за видані в періоді
    avg_repair_days: float | None


def in_period(column: str) -> str:
    """SQL-умова «column у періоді» з двома параметрами: date_from, date_to."""
    return IN_PERIOD.format(column=column)


def count_orders_by_status(conn: sqlite3.Connection, date_from: str,
                           date_to: str) -> dict[str, int]:
    """Замовлення, прийняті в періоді, за їхнім поточним статусом (з нулями для відсутніх)."""
    rows = fetch_all(conn, f"""
        SELECT status, COUNT(*) AS cnt FROM orders
        WHERE {in_period("created_at")}
        GROUP BY status""", (date_from, date_to))
    counts = {row["status"]: row["cnt"] for row in rows}
    return {status: counts.get(status, 0) for status in STATUSES}


def get_revenue(conn: sqlite3.Connection, date_from: str, date_to: str) -> tuple[float, int]:
    """Виручка й кількість виданих у періоді замовлень з остаточною вартістю.

    Видані після відмови без final_cost у виручку не входять — за них не платили.
    """
    row = fetch_one(conn, f"""
        SELECT COALESCE(SUM(final_cost), 0) AS total, COUNT(*) AS cnt FROM orders
        WHERE status = ? AND final_cost IS NOT NULL AND {in_period("issued_at")}""",
        (STATUS_ISSUED, date_from, date_to))
    return row["total"], row["cnt"]


def get_avg_repair_days(conn: sqlite3.Connection, date_from: str, date_to: str) -> float | None:
    """Середній час від прийому до «Готово» в днях для ремонтів, завершених у періоді.

    Беремо момент з історії, а не completed_at: completed_at ставиться й при «Відмові»,
    а відмови ремонтом не були. julianday() дає різницю дат у днях з дробовою частиною.
    """
    row = fetch_one(conn, f"""
        SELECT AVG(julianday(h.changed_at) - julianday(o.created_at)) AS days
        FROM orders o
        JOIN order_status_history h ON h.order_id = o.id AND h.new_status = ?
        WHERE {in_period("h.changed_at")}""", (STATUS_READY, date_from, date_to))
    return row["days"]


def get_period_summary(conn: sqlite3.Connection, date_from: str, date_to: str,
                       employee: Employee) -> PeriodSummary:
    """Усі показники за період одним об'єктом — для вкладки «Звіти»."""
    check_admin(employee)
    by_status = count_orders_by_status(conn, date_from, date_to)
    revenue, issued_count = get_revenue(conn, date_from, date_to)
    return PeriodSummary(
        orders_total=sum(by_status.values()),
        orders_by_status=by_status,
        revenue=revenue,
        issued_count=issued_count,
        avg_repair_days=get_avg_repair_days(conn, date_from, date_to),
    )


# --- Завантаженість майстрів ---

def grouped_by_master(conn: sqlite3.Connection, sql: str, params: tuple) -> dict:
    """Виконує запит, що повертає (master_id, value), і робить з нього словник."""
    return {row[0]: row[1] for row in fetch_all(conn, sql, params)}


def get_master_workload(conn: sqlite3.Connection, date_from: str, date_to: str,
                        employee: Employee) -> list[MasterLoad]:
    """Показники кожного майстра; рядок «не призначено» — лише якщо в ньому є що показати.

    Замовлення зараховується поточному майстру: якщо його передали іншому, уся історія
    «переїжджає» разом із ним (окремого журналу призначень у БД немає).
    """
    check_admin(employee)
    marks = ", ".join("?" * len(ACTIVE_STATUSES))
    in_progress = grouped_by_master(conn, f"""
        SELECT master_id, COUNT(*) FROM orders WHERE status IN ({marks})
        GROUP BY master_id""", ACTIVE_STATUSES)
    completed = grouped_by_master(conn, f"""
        SELECT o.master_id, COUNT(*) FROM orders o
        JOIN order_status_history h ON h.order_id = o.id AND h.new_status IN (?, ?)
        WHERE {in_period("h.changed_at")} GROUP BY o.master_id""",
        (STATUS_READY, STATUS_REFUSED, date_from, date_to))
    revenue = grouped_by_master(conn, f"""
        SELECT master_id, SUM(final_cost) FROM orders
        WHERE status = ? AND final_cost IS NOT NULL AND {in_period("issued_at")}
        GROUP BY master_id""", (STATUS_ISSUED, date_from, date_to))
    avg_days = grouped_by_master(conn, f"""
        SELECT o.master_id, AVG(julianday(h.changed_at) - julianday(o.created_at)) FROM orders o
        JOIN order_status_history h ON h.order_id = o.id AND h.new_status = ?
        WHERE {in_period("h.changed_at")} GROUP BY o.master_id""",
        (STATUS_READY, date_from, date_to))

    rows = []
    for master_id, name in master_rows(conn):
        load = MasterLoad(master_id, name, in_progress.get(master_id, 0),
                          completed.get(master_id, 0), revenue.get(master_id, 0),
                          avg_days.get(master_id))
        if master_id is not None or load.in_progress or load.completed or load.revenue:
            rows.append(load)
    return rows


def master_rows(conn: sqlite3.Connection) -> list[tuple[int | None, str]]:
    """Майстри за ПІБ (і звільнені — їхні замовлення лишились у звітах) + «не призначено»."""
    rows = fetch_all(conn, "SELECT id, full_name FROM employees WHERE role = ? "
                           "ORDER BY full_name", (ROLE_MASTER,))
    return [(row["id"], row["full_name"]) for row in rows] + [(None, UNASSIGNED)]
