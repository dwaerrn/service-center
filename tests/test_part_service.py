"""Тести сервісу складу запчастин (services/part_service.py) на демо-даних.

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

import pytest

from db.database import fetch_one, load_seed
from models.employee import Employee
from services.part_service import (
    PartError,
    add_part,
    get_part,
    receive_stock,
    search_parts,
    update_part,
)

# id працівників у демо-даних
ADMIN, RECEIVER, MASTER1 = 1, 2, 3


@pytest.fixture
def seeded(conn):
    """БД у пам'яті з демо-даними."""
    load_seed(conn)
    return conn


@pytest.fixture
def admin(seeded):
    """Адміністратор з демо-даних — єдиний, хто змінює склад."""
    return employee(seeded, ADMIN)


def employee(conn, employee_id: int) -> Employee:
    """Працівник з демо-даних за id."""
    return Employee.from_row(fetch_one(conn, "SELECT * FROM employees WHERE id = ?",
                                       (employee_id,)))


def names(parts) -> list[str]:
    """Назви запчастин зі списку — для коротких перевірок."""
    return [part.name for part in parts]


# --- Пошук ---

def test_all_parts_sorted(seeded):
    """Порожній запит → усі 18 запчастин, відсортовані за назвою."""
    result = names(search_parts(seeded))
    assert len(result) == 18
    assert result == sorted(result)


@pytest.mark.parametrize("query", ["акумулятор", "АКУМУЛЯТОР", "  Акумулятор "])
def test_search_ignores_case_and_spaces(seeded, query):
    """«акумулятор» у будь-якому регістрі, з пробілами → 4 акумулятори."""
    result = names(search_parts(seeded, query))
    assert len(result) == 4
    assert all("Акумулятор" in name for name in result)


def test_search_not_found(seeded):
    """Запит «відеокарта» → порожній список."""
    assert search_parts(seeded, "відеокарта") == []


def test_only_low_stock(seeded):
    """only_low=True → 7 позицій із залишком 0–2, серед них усі 3 відсутні."""
    parts = search_parts(seeded, only_low=True)
    assert len(parts) == 7
    assert all(part.is_low for part in parts)
    assert sum(part.quantity_in_stock == 0 for part in parts) == 3


def test_only_low_combines_with_search(seeded):
    """«дисплейний» + лише ті, що закінчуються → iPhone 11 (2 шт.) і Redmi Note 10 (0 шт.)."""
    result = names(search_parts(seeded, "дисплейний", only_low=True))
    assert result == ["Дисплейний модуль Xiaomi Redmi Note 10", "Дисплейний модуль iPhone 11"]


@pytest.mark.parametrize("quantity, expected", [(0, True), (2, True), (3, False)])
def test_is_low_threshold(seeded, quantity, expected):
    """Залишок 0 і 2 → «мало» (поріг 2); 3 → достатньо."""
    part = get_part(seeded, 1)
    part.quantity_in_stock = quantity
    assert part.is_low is expected


def test_get_part_missing(seeded):
    """Неіснуючий id=999 → None."""
    assert get_part(seeded, 999) is None


# --- Додавання ---

def test_add_part(seeded, admin):
    """Адміністратор: «  Шлейф дисплея HP  », 320.5 грн, 4 шт. → збережено без пробілів."""
    part = add_part(seeded, "  Шлейф дисплея HP  ", 320.5, 4, admin)
    assert (part.name, part.price, part.quantity_in_stock) == ("Шлейф дисплея HP", 320.5, 4)
    assert len(search_parts(seeded)) == 19


def test_add_part_with_zero_stock_and_price(seeded, admin):
    """Ціна 0 і залишок 0 допустимі (напр. безкоштовна дрібниця, ще не надійшла)."""
    part = add_part(seeded, "Гвинт кріплення", 0, 0, admin)
    assert (part.price, part.quantity_in_stock) == (0, 0)


@pytest.mark.parametrize("name, price, quantity, message", [
    ("   ", 100, 1, "Вкажіть назву"),
    ("Нова деталь", None, 1, "Вкажіть ціну"),
    ("Нова деталь", -1, 1, "Вкажіть ціну"),
    ("Нова деталь", 100, -1, "не може бути від'ємною"),
    ("термопаста arctic mx-4 (4 г)", 100, 1, "вже є на складі"),
])
def test_add_part_invalid(seeded, admin, name, price, quantity, message):
    """Порожня назва / без ціни / від'ємні значення / наявна назва в іншому регістрі → PartError."""
    with pytest.raises(PartError, match=message):
        add_part(seeded, name, price, quantity, admin)
    assert len(search_parts(seeded)) == 18


@pytest.mark.parametrize("employee_id", [RECEIVER, MASTER1])
def test_only_admin_adds_parts(seeded, employee_id):
    """Приймальник або майстер додає запчастину → PartError «лише адміністратор»."""
    with pytest.raises(PartError, match="лише адміністратор"):
        add_part(seeded, "Нова деталь", 100, 1, employee(seeded, employee_id))


# --- Редагування ---

def test_update_part_keeps_quantity(seeded, admin):
    """Запчастина 1: нова назва й ціна 2500 → змінено, залишок 3 шт. не змінився."""
    part = update_part(seeded, 1, "Дисплей Samsung A52 (OLED)", 2500, admin)
    assert (part.name, part.price, part.quantity_in_stock) == (
        "Дисплей Samsung A52 (OLED)", 2500, 3)


def test_update_part_own_name_allowed(seeded, admin):
    """Зберегти запчастину 15 з її ж назвою, лише нова ціна → без помилки «вже є»."""
    part = update_part(seeded, 15, "Термопаста Arctic MX-4 (4 г)", 270, admin)
    assert part.price == 270


def test_update_price_does_not_change_used_parts(seeded, admin):
    """Ціну запчастини 2 змінено на 3100 → у замовленні 1 лишилась ціна на момент списання 2800."""
    update_part(seeded, 2, "Дисплейний модуль iPhone 11", 3100, admin)
    row = fetch_one(seeded, "SELECT price_at_moment FROM order_parts "
                            "WHERE order_id = 1 AND part_id = 2")
    assert row["price_at_moment"] == 2800


def test_update_part_duplicate_name(seeded, admin):
    """Перейменувати запчастину 1 на назву запчастини 2 → PartError «вже є»."""
    with pytest.raises(PartError, match="вже є на складі"):
        update_part(seeded, 1, "Дисплейний модуль iPhone 11", 2350, admin)


def test_only_admin_updates_parts(seeded):
    """Майстер редагує запчастину → PartError, дані не змінились."""
    with pytest.raises(PartError, match="лише адміністратор"):
        update_part(seeded, 1, "Інша назва", 1, employee(seeded, MASTER1))
    assert get_part(seeded, 1).price == 2350


# --- Надходження ---

def test_receive_stock(seeded, admin):
    """Запчастина 3 (0 шт.) + надходження 5 → залишок 5."""
    assert receive_stock(seeded, 3, 5, admin).quantity_in_stock == 5


def test_receive_stock_adds_to_existing(seeded, admin):
    """Запчастина 7 (12 шт.) + 3 → 15."""
    assert receive_stock(seeded, 7, 3, admin).quantity_in_stock == 15


@pytest.mark.parametrize("quantity", [0, -2])
def test_receive_stock_not_positive(seeded, admin, quantity):
    """Надходження 0 або від'ємне → PartError, залишок без змін."""
    with pytest.raises(PartError, match="більшою за 0"):
        receive_stock(seeded, 7, quantity, admin)
    assert get_part(seeded, 7).quantity_in_stock == 12


def test_receive_stock_missing_part(seeded, admin):
    """Неіснуюча запчастина id=999 → PartError «не знайдено»."""
    with pytest.raises(PartError, match="не знайдено"):
        receive_stock(seeded, 999, 1, admin)


def test_only_admin_receives_stock(seeded):
    """Приймальник оформлює надходження → PartError."""
    with pytest.raises(PartError, match="лише адміністратор"):
        receive_stock(seeded, 7, 1, employee(seeded, RECEIVER))
