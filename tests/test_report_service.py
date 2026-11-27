"""Тести сервісу звітів (services/report_service.py) на демо-даних.

Очікувані числа пораховано окремо від SQL — простим перебором рядків демо-даних у Python.
Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

import pytest

import config
from db.database import load_seed
from services.report_service import (
    count_orders_by_status,
    get_avg_repair_days,
    get_period_summary,
    get_revenue,
)


@pytest.fixture
def seeded(conn):
    """БД у пам'яті з демо-даними."""
    load_seed(conn)
    return conn


# --- Кількість замовлень за статусами ---

def test_by_status_has_all_statuses_in_order(seeded):
    """Будь-який період → словник з усіма 8 статусами в порядку config.STATUSES."""
    assert list(count_orders_by_status(seeded, "2026-09-01", "2026-09-30")) == list(
        config.STATUSES)


def test_by_status_november(seeded):
    """Листопад 2026 → 19 замовлень у всіх статусах (2 прийнято … 1 видано)."""
    counts = count_orders_by_status(seeded, "2026-11-01", "2026-11-30")
    assert counts == {
        config.STATUS_ACCEPTED: 2, config.STATUS_DIAGNOSTICS: 3, config.STATUS_APPROVAL: 2,
        config.STATUS_WAITING_PART: 3, config.STATUS_IN_REPAIR: 3, config.STATUS_READY: 4,
        config.STATUS_REFUSED: 1, config.STATUS_ISSUED: 1,
    }


def test_by_status_september_all_issued(seeded):
    """Вересень 2026 → 9 замовлень, усі вже видані; решта статусів — 0."""
    counts = count_orders_by_status(seeded, "2026-09-01", "2026-09-30")
    assert counts[config.STATUS_ISSUED] == 9
    assert sum(counts.values()) == 9


def test_by_status_includes_last_day(seeded):
    """Період 01.10–03.10 → 2 замовлення, зокрема прийняте 03.10 о 15:00."""
    assert sum(count_orders_by_status(seeded, "2026-10-01", "2026-10-03").values()) == 2


# --- Виручка ---

@pytest.mark.parametrize("date_from, date_to, revenue, issued", [
    ("2026-09-01", "2026-09-30", 9420.0, 6),
    ("2026-10-01", "2026-10-31", 14680.0, 8),
    ("2026-11-01", "2026-11-30", 5030.0, 3),
    ("2026-09-01", "2026-11-30", 29130.0, 17),
])
def test_revenue_by_month(seeded, date_from, date_to, revenue, issued):
    """Виручка й кількість оплачених видач за місяць / за весь час — як у ручному підрахунку."""
    assert get_revenue(seeded, date_from, date_to) == (revenue, issued)


def test_revenue_counts_by_issue_date(seeded):
    """Один день 09.09.2026 → 3400 грн: SC-2026-0001 видано того дня о 17:36."""
    assert get_revenue(seeded, "2026-09-09", "2026-09-09") == (3400.0, 1)


def test_revenue_skips_refused_without_cost(seeded):
    """За весь час видано 21 замовлення, але 4 — після відмови без вартості → в обліку 17."""
    _, issued = get_revenue(seeded, "2026-09-01", "2026-11-30")
    assert issued == 17


def test_revenue_skips_ready_not_issued(seeded):
    """Замовлення «Готово» (ще не забрані) у виручку не входять — їхній issued_at порожній."""
    seeded.execute("UPDATE orders SET status = 'Видано', issued_at = '2026-12-05 10:00:00' "
                   "WHERE id = 22")
    assert get_revenue(seeded, "2026-12-01", "2026-12-31") == (1350.0, 1)


def test_revenue_empty_period(seeded):
    """Грудень 2026 (замовлень немає) → 0 грн, 0 видач."""
    assert get_revenue(seeded, "2026-12-01", "2026-12-31") == (0, 0)


# --- Середній час ремонту ---

@pytest.mark.parametrize("date_from, date_to, expected", [
    ("2026-09-01", "2026-09-30", 3.6375),
    ("2026-10-01", "2026-10-31", 3.4857),
    ("2026-11-01", "2026-11-30", 4.7678),
    ("2026-09-01", "2026-11-30", 3.9564),
])
def test_avg_repair_days(seeded, date_from, date_to, expected):
    """Середній час від прийому до «Готово» в днях — як у ручному підрахунку (до 0,0001)."""
    assert get_avg_repair_days(seeded, date_from, date_to) == pytest.approx(expected, abs=1e-4)


def test_avg_repair_days_ignores_refusals(seeded):
    """Відмова (замовлення 31, 23.11) не впливає: лише день 23.11 → немає ремонтів, None."""
    assert get_avg_repair_days(seeded, "2026-11-23", "2026-11-23") is None


def test_avg_repair_days_empty_period(seeded):
    """Грудень 2026 → None (немає завершених ремонтів, ділити нема на що)."""
    assert get_avg_repair_days(seeded, "2026-12-01", "2026-12-31") is None


# --- Підсумок ---

def test_period_summary(seeded):
    """Весь час (вересень–листопад) → 39 замовлень, 29 130 грн, 17 видач, ≈3,96 дн."""
    summary = get_period_summary(seeded, "2026-09-01", "2026-11-30")
    assert summary.orders_total == 39
    assert summary.orders_by_status[config.STATUS_ISSUED] == 21
    assert (summary.revenue, summary.issued_count) == (29130.0, 17)
    assert summary.avg_repair_days == pytest.approx(3.9564, abs=1e-4)


def test_period_summary_empty(seeded):
    """Грудень 2026 → нулі й None, без помилок (вкладка покаже «—»)."""
    summary = get_period_summary(seeded, "2026-12-01", "2026-12-31")
    assert summary.orders_total == 0
    assert (summary.revenue, summary.issued_count, summary.avg_repair_days) == (0, 0, None)
