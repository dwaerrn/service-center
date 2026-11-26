"""Тести сервісу замовлень (services/order_service.py) на демо-даних.

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

import pytest

import config
from db.database import load_seed
from services.order_service import get_masters, get_order, get_orders, get_status_history


@pytest.fixture
def seeded(conn):
    """БД у пам'яті з демо-даними."""
    load_seed(conn)
    return conn


def numbers(orders) -> list[str]:
    """Номери замовлень зі списку — для коротких перевірок."""
    return [order.order_number for order in orders]


# --- Список замовлень ---

def test_no_filters_returns_all_newest_first(seeded):
    """Без фільтрів → усі 39 замовлень, першим — найновіше SC-2026-0039."""
    orders = get_orders(seeded)
    assert len(orders) == 39
    assert orders[0].order_number == "SC-2026-0039"
    dates = [order.created_at for order in orders]
    assert dates == sorted(dates, reverse=True)


@pytest.mark.parametrize("status, expected", [
    (config.STATUS_ISSUED, 21),
    (config.STATUS_READY, 4),
    (config.STATUS_REFUSED, 1),
    (config.STATUS_ACCEPTED, 2),
])
def test_filter_by_status(seeded, status, expected):
    """Фільтр за статусом → лише замовлення в цьому статусі (кількість як у демо-даних)."""
    orders = get_orders(seeded, status=status)
    assert len(orders) == expected
    assert all(order.status == status for order in orders)


def test_filter_by_master(seeded):
    """master_id=3 (Бондар С. М.) → 19 замовлень, усі призначені йому."""
    orders = get_orders(seeded, master_id=3)
    assert len(orders) == 19
    assert all(order.master_id == 3 for order in orders)


def test_filters_combine(seeded):
    """Майстер 3 + статус «В ремонті» → 2 замовлення (умови поєднуються через AND)."""
    orders = get_orders(seeded, status=config.STATUS_IN_REPAIR, master_id=3)
    assert len(orders) == 2


def test_period_includes_both_boundary_days(seeded):
    """Період 01.10–03.10.2026 → SC-2026-0011 (03.10 о 15:00) і SC-2026-0010 (01.10)."""
    orders = get_orders(seeded, date_from="2026-10-01", date_to="2026-10-03")
    assert numbers(orders) == ["SC-2026-0011", "SC-2026-0010"]


def test_period_one_month(seeded):
    """Період 01.11–30.11.2026 → 19 замовлень листопада."""
    assert len(get_orders(seeded, date_from="2026-11-01", date_to="2026-11-30")) == 19


@pytest.mark.parametrize("query", ["0012", "sc-2026-0012", "  SC-2026-0012 "])
def test_search_by_number(seeded, query):
    """Частина номера, нижній регістр або пробіли по краях → знайдено SC-2026-0012."""
    assert numbers(get_orders(seeded, number=query)) == ["SC-2026-0012"]


def test_search_by_number_not_found(seeded):
    """Неіснуючий номер «SC-2025» → порожній список."""
    assert get_orders(seeded, number="SC-2025") == []


def test_order_without_master_is_listed(seeded):
    """Замовлення без майстра (SC-2026-0038) є у списку, master_name = None."""
    order = next(o for o in get_orders(seeded) if o.order_number == "SC-2026-0038")
    assert order.master_id is None
    assert order.master_name is None


# --- Картка замовлення ---

def test_get_order_with_joined_fields(seeded):
    """id=1 → SC-2026-0001: клієнт Шевченко І. О., Apple iPhone 11, приймальник Ткачук О. П."""
    order = get_order(seeded, 1)
    assert order.order_number == "SC-2026-0001"
    assert order.client_name == "Шевченко Ірина Олександрівна"
    assert order.device_title == "Apple iPhone 11"
    assert order.receiver_name == "Ткачук Оксана Петрівна"
    assert order.master_name == "Бондар Сергій Миколайович"
    assert order.final_cost == 3400.00


def test_get_order_missing_returns_none(seeded):
    """Неіснуючий id=999 → None."""
    assert get_order(seeded, 999) is None


# --- Історія статусів ---

def test_status_history_full_path(seeded):
    """Замовлення 1 → 6 записів від створення (old_status = None) до «Видано»."""
    history = get_status_history(seeded, 1)
    assert [h.new_status for h in history] == [
        config.STATUS_ACCEPTED, config.STATUS_DIAGNOSTICS, config.STATUS_APPROVAL,
        config.STATUS_IN_REPAIR, config.STATUS_READY, config.STATUS_ISSUED,
    ]
    assert history[0].old_status is None
    assert history[0].changed_by_name == "Ткачук Оксана Петрівна"


def test_history_ends_with_current_status(seeded):
    """Для кожного замовлення останній запис історії = поточний статус замовлення."""
    for order in get_orders(seeded):
        assert get_status_history(seeded, order.id)[-1].new_status == order.status


# --- Майстри ---

def test_get_masters_only_active_masters(seeded):
    """Демо-дані → двоє майстрів (Бондар, Кравчук), без адміністратора й приймальника."""
    masters = get_masters(seeded)
    assert [m.full_name for m in masters] == [
        "Бондар Сергій Миколайович", "Кравчук Денис Олегович"]


def test_get_masters_skips_inactive(seeded):
    """Майстра 4 вимкнено (is_active = 0) → у списку лишається лише Бондар."""
    seeded.execute("UPDATE employees SET is_active = 0 WHERE id = 4")
    assert [m.id for m in get_masters(seeded)] == [3]
