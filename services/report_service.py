"""Звіти для адміністратора: замовлення за період, виручка, середній час ремонту.

Кожен показник рахується за датою події, яку він описує:
- кількість замовлень — за датою прийому (orders.created_at);
- виручка — за датою видачі (orders.issued_at): клієнт платить, забираючи техніку;
- час ремонту — за моментом переходу в «Готово» (з order_status_history).
Межі періоду — дати 'РРРР-ММ-ДД' включно, як у фільтрі списку замовлень.
"""

import sqlite3
from dataclasses import dataclass

from config import STATUS_ISSUED, STATUS_READY, STATUSES
from db.database import fetch_all, fetch_one

# Умова «момент у періоді» для підстановки назви стовпця. Дати зберігаються з часом,
# тому верхня межа — «раніше за наступний день», а не «<= date_to».
IN_PERIOD = "{column} >= ? AND {column} < date(?, '+1 day')"


@dataclass
class PeriodSummary:
    """Підсумки за період для плиток і таблиці статусів у вкладці «Звіти»."""

    orders_total: int
    orders_by_status: dict[str, int]   # усі статуси з config.STATUSES, у тому ж порядку
    revenue: float
    issued_count: int
    avg_repair_days: float | None      # None — у періоді не завершено жодного ремонту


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


def get_period_summary(conn: sqlite3.Connection, date_from: str,
                       date_to: str) -> PeriodSummary:
    """Усі показники за період одним об'єктом — для вкладки «Звіти»."""
    by_status = count_orders_by_status(conn, date_from, date_to)
    revenue, issued_count = get_revenue(conn, date_from, date_to)
    return PeriodSummary(
        orders_total=sum(by_status.values()),
        orders_by_status=by_status,
        revenue=revenue,
        issued_count=issued_count,
        avg_repair_days=get_avg_repair_days(conn, date_from, date_to),
    )
