"""Тести сервісу замовлень (services/order_service.py) на демо-даних.

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

from datetime import datetime

import pytest

import config
from db.database import fetch_one, load_seed
from models.employee import Employee
from services.order_service import (
    InvalidStatusTransition,
    OrderError,
    assign_master,
    available_statuses,
    change_status,
    create_order,
    generate_order_number,
    get_masters,
    get_order,
    get_orders,
    get_status_history,
    update_repair_info,
)

# id працівників у демо-даних
ADMIN, RECEIVER, MASTER1, MASTER2 = 1, 2, 3, 4


@pytest.fixture
def seeded(conn):
    """БД у пам'яті з демо-даними."""
    load_seed(conn)
    return conn


def employee(conn, employee_id: int) -> Employee:
    """Працівник з демо-даних за id."""
    return Employee.from_row(fetch_one(conn, "SELECT * FROM employees WHERE id = ?",
                                       (employee_id,)))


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


# --- Номер замовлення ---

def test_next_number_in_year(seeded):
    """Останній у 2026 — SC-2026-0039 → наступний SC-2026-0040."""
    assert generate_order_number(seeded, 2026) == "SC-2026-0040"


def test_first_number_of_new_year(seeded):
    """У 2027 замовлень ще немає → SC-2027-0001 (нумерація в межах року)."""
    assert generate_order_number(seeded, 2027) == "SC-2027-0001"


def test_first_number_in_empty_db(conn):
    """Порожня БД → SC-2026-0001."""
    assert generate_order_number(conn, 2026) == "SC-2026-0001"


# --- Створення замовлення ---

def test_create_order(seeded):
    """Приймальник, пристрій 1, майстер 3 → «Прийнято», новий номер, 1 запис історії."""
    expected_number = generate_order_number(seeded, datetime.now().year)
    order = create_order(seeded, 1, employee(seeded, RECEIVER), "  Не заряджається  ",
                         master_id=MASTER1, estimated_cost=500)
    assert order.order_number == expected_number
    assert order.status == config.STATUS_ACCEPTED
    assert order.problem_description == "Не заряджається"
    assert order.receiver_id == RECEIVER and order.master_id == MASTER1
    assert order.estimated_cost == 500
    history = get_status_history(seeded, order.id)
    assert [(h.old_status, h.new_status) for h in history] == [(None, config.STATUS_ACCEPTED)]
    assert history[0].changed_at == order.created_at


def test_create_order_without_master(seeded):
    """Майстра не вказано → замовлення створено, master_id = None."""
    order = create_order(seeded, 1, employee(seeded, RECEIVER), "Не вмикається")
    assert order.master_id is None


def test_create_two_orders_get_consecutive_numbers(seeded):
    """Два замовлення поспіль → номери відрізняються на 1."""
    receiver = employee(seeded, RECEIVER)
    first = create_order(seeded, 1, receiver, "Перше")
    second = create_order(seeded, 2, receiver, "Друге")
    assert int(second.order_number[-4:]) == int(first.order_number[-4:]) + 1


@pytest.mark.parametrize("kwargs, message", [
    ({"problem_description": "   "}, "Опишіть несправність"),
    ({"device_id": 999}, "Оберіть пристрій клієнта"),
    ({"master_id": RECEIVER}, "Оберіть майстра зі списку"),
    ({"estimated_cost": -1}, "Орієнтовна вартість не може бути від'ємною"),
])
def test_create_order_invalid_data(seeded, kwargs, message):
    """Порожній опис / неіснуючий пристрій / «майстер» не майстер / від'ємна сума → OrderError."""
    data = {"device_id": 1, "problem_description": "Не вмикається"} | kwargs
    with pytest.raises(OrderError, match=message):
        create_order(seeded, receiver=employee(seeded, RECEIVER), **data)
    assert len(get_orders(seeded)) == 39


def test_master_cannot_create_order(seeded):
    """Майстер створює замовлення → OrderError «Недостатньо прав»."""
    with pytest.raises(OrderError, match="Недостатньо прав"):
        create_order(seeded, 1, employee(seeded, MASTER1), "Не вмикається")


# --- Зміна статусу: правила переходів ---

def test_allowed_transition_writes_history(seeded):
    """Майстер 3, замовлення 39: «Прийнято» → «Діагностика» з коментарем → статус і історія."""
    order = change_status(seeded, 39, config.STATUS_DIAGNOSTICS, employee(seeded, MASTER1),
                          "Почав діагностику")
    assert order.status == config.STATUS_DIAGNOSTICS
    last = get_status_history(seeded, 39)[-1]
    assert (last.old_status, last.new_status) == (config.STATUS_ACCEPTED,
                                                  config.STATUS_DIAGNOSTICS)
    assert last.changed_by_name == "Бондар Сергій Миколайович"
    assert last.comment == "Почав діагностику"


@pytest.mark.parametrize("order_id, new_status", [
    (39, config.STATUS_READY),        # Прийнято → Готово (через етапи не можна перескочити)
    (36, config.STATUS_IN_REPAIR),    # Діагностика → В ремонті (без погодження)
    (1, config.STATUS_DIAGNOSTICS),   # Видано — кінцевий статус
])
def test_forbidden_transition(seeded, order_id, new_status):
    """Перехід поза ALLOWED_TRANSITIONS (навіть адміністратором) → InvalidStatusTransition."""
    old_status = get_order(seeded, order_id).status
    with pytest.raises(InvalidStatusTransition, match="Не можна змінити статус"):
        change_status(seeded, order_id, new_status, employee(seeded, ADMIN))
    assert get_order(seeded, order_id).status == old_status
    assert get_status_history(seeded, order_id)[-1].new_status == old_status


def test_ready_requires_final_cost(seeded):
    """Замовлення 30 «В ремонті» без остаточної вартості → «Готово» заборонено."""
    with pytest.raises(OrderError, match="остаточну вартість"):
        change_status(seeded, 30, config.STATUS_READY, employee(seeded, MASTER1))


def test_ready_sets_completed_at(seeded):
    """Вказано остаточну вартість 1200 → «Готово» дозволено, completed_at заповнено."""
    master = employee(seeded, MASTER1)
    update_repair_info(seeded, 30, "Замінено шлейф", 1200, 1200, master)
    order = change_status(seeded, 30, config.STATUS_READY, master)
    assert order.status == config.STATUS_READY
    assert order.completed_at is not None
    assert order.issued_at is None


def test_refused_sets_completed_at(seeded):
    """Замовлення 34 «Погодження з клієнтом» → «Відмова»: completed_at заповнено."""
    order = change_status(seeded, 34, config.STATUS_REFUSED, employee(seeded, MASTER1))
    assert order.completed_at is not None


def test_issue_sets_issued_at(seeded):
    """Приймальник видає замовлення 22 («Готово») → «Видано», issued_at заповнено."""
    order = change_status(seeded, 22, config.STATUS_ISSUED, employee(seeded, RECEIVER))
    assert order.status == config.STATUS_ISSUED
    assert order.issued_at is not None
    assert order.completed_at == "2026-11-09 09:54:00"


def test_missing_order(seeded):
    """Неіснуючий id=999 → OrderError «Замовлення не знайдено»."""
    with pytest.raises(OrderError, match="не знайдено"):
        change_status(seeded, 999, config.STATUS_DIAGNOSTICS, employee(seeded, ADMIN))


# --- Зміна статусу: права за роллю ---

@pytest.mark.parametrize("employee_id, order_id, new_status", [
    (MASTER2, 39, config.STATUS_DIAGNOSTICS),   # чуже замовлення
    (MASTER1, 38, config.STATUS_DIAGNOSTICS),   # замовлення без майстра
    (MASTER1, 22, config.STATUS_ISSUED),        # видає лише приймальник
    (RECEIVER, 39, config.STATUS_DIAGNOSTICS),  # приймальник не веде ремонт
])
def test_status_change_without_rights(seeded, employee_id, order_id, new_status):
    """Дозволений перехід, але не та роль чи не той майстер → OrderError «Недостатньо прав»."""
    with pytest.raises(OrderError, match="Недостатньо прав"):
        change_status(seeded, order_id, new_status, employee(seeded, employee_id))


@pytest.mark.parametrize("order_id, new_status", [
    (38, config.STATUS_DIAGNOSTICS),
    (22, config.STATUS_ISSUED),
])
def test_admin_can_do_any_allowed_transition(seeded, order_id, new_status):
    """Адміністратор → будь-який дозволений перехід у будь-якому замовленні."""
    assert change_status(seeded, order_id, new_status,
                         employee(seeded, ADMIN)).status == new_status


@pytest.mark.parametrize("employee_id, order_id, expected", [
    (MASTER1, 32, [config.STATUS_READY, config.STATUS_WAITING_PART, config.STATUS_REFUSED]),
    (MASTER2, 32, []),
    (RECEIVER, 32, []),
    (RECEIVER, 31, [config.STATUS_ISSUED]),
    (MASTER2, 31, []),
    (ADMIN, 32, [config.STATUS_READY, config.STATUS_WAITING_PART, config.STATUS_REFUSED]),
    (ADMIN, 1, []),
])
def test_available_statuses(seeded, employee_id, order_id, expected):
    """Кнопки переходів: свій майстер / чужий / приймальник / адмін → очікуваний перелік."""
    order = get_order(seeded, order_id)
    assert available_statuses(employee(seeded, employee_id), order) == expected


# --- Призначення майстра ---

def test_receiver_assigns_master(seeded):
    """Приймальник призначає майстра 4 на замовлення 38 → master_name = Кравчук Д. О."""
    order = assign_master(seeded, 38, MASTER2, employee(seeded, RECEIVER))
    assert order.master_name == "Кравчук Денис Олегович"


def test_reassign_master(seeded):
    """Замовлення 39 майстра 3 передано майстру 4 → тепер воно у списку майстра 4."""
    assign_master(seeded, 39, MASTER2, employee(seeded, ADMIN))
    assert 39 in [order.id for order in get_orders(seeded, master_id=MASTER2)]


@pytest.mark.parametrize("employee_id, order_id, master_id, message", [
    (MASTER1, 38, MASTER1, "Недостатньо прав"),
    (RECEIVER, 1, MASTER2, "вже видано"),
    (RECEIVER, 38, ADMIN, "Оберіть майстра"),
])
def test_assign_master_errors(seeded, employee_id, order_id, master_id, message):
    """Майстер сам себе / видане замовлення / не майстер → OrderError."""
    with pytest.raises(OrderError, match=message):
        assign_master(seeded, order_id, master_id, employee(seeded, employee_id))


# --- Дані ремонту ---

def test_update_repair_info(seeded):
    """Майстер 3, замовлення 36: діагноз і суми → збережено; порожній діагноз → None."""
    master = employee(seeded, MASTER1)
    order = update_repair_info(seeded, 36, " Окислення плати ", 800, None, master)
    assert (order.diagnosis, order.estimated_cost, order.final_cost) == (
        "Окислення плати", 800, None)
    assert update_repair_info(seeded, 36, "  ", 800, None, master).diagnosis is None


@pytest.mark.parametrize("employee_id, order_id, final_cost, message", [
    (MASTER2, 36, None, "Недостатньо прав"),
    (RECEIVER, 36, None, "Недостатньо прав"),
    (ADMIN, 1, None, "вже видано"),
    (MASTER1, 36, -5, "не може бути від'ємною"),
])
def test_update_repair_info_errors(seeded, employee_id, order_id, final_cost, message):
    """Чужий майстер / приймальник / видане замовлення / від'ємна сума → OrderError."""
    with pytest.raises(OrderError, match=message):
        update_repair_info(seeded, order_id, "Діагноз", None, final_cost,
                           employee(seeded, employee_id))
