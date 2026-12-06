"""Тести сервісу клієнтів (services/client_service.py) на демо-даних.

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

import re

import pytest

import config
from db.database import fetch_one, load_seed
from models.employee import Employee
from services.client_service import (
    MSG_PHONE_FORMAT,
    ClientError,
    add_client,
    add_device,
    can_manage_clients,
    clean_email,
    get_client,
    get_client_devices,
    normalize_phone,
    only_digits,
    search_clients,
    update_client,
    update_device,
)


# id працівників у демо-даних
ADMIN, RECEIVER, MASTER = 1, 2, 3


@pytest.fixture
def seeded(conn):
    """БД у пам'яті з демо-даними."""
    load_seed(conn)
    return conn


@pytest.fixture
def receiver(seeded):
    """Приймальник з демо-даних."""
    return employee(seeded, RECEIVER)


def employee(conn, employee_id: int) -> Employee:
    """Працівник з демо-даних за id."""
    return Employee.from_row(fetch_one(conn, "SELECT * FROM employees WHERE id = ?",
                                       (employee_id,)))


def names(clients) -> list[str]:
    """ПІБ клієнтів зі списку — для коротких перевірок."""
    return [client.full_name for client in clients]


def test_only_digits():
    """Рядок «+38 (067) 123-45» → «3806712345»."""
    assert only_digits("+38 (067) 123-45") == "3806712345"


@pytest.mark.parametrize("query", ["", "   "])
def test_empty_query_returns_all_clients_sorted(seeded, query):
    """Порожній запит → усі 18 клієнтів, відсортовані за ПІБ."""
    result = names(search_clients(seeded, query))
    assert len(result) == 18
    assert result == sorted(result)


@pytest.mark.parametrize("query", ["шевч", "ШЕВЧ", "Шевченко Ірина"])
def test_search_by_name_ignores_case(seeded, query):
    """Частина прізвища в будь-якому регістрі (кирилиця) → знайдено Шевченко І. О."""
    assert names(search_clients(seeded, query)) == ["Шевченко Ірина Олександрівна"]


def test_search_by_name_part_finds_several(seeded):
    """Запит «олександр» → троє клієнтів (ім'я або по батькові містять цей фрагмент)."""
    assert len(search_clients(seeded, "олександр")) == 3


@pytest.mark.parametrize("query", ["4501", "067 123", "+380671234501", "(067) 123-45-01"])
def test_search_by_phone_uses_digits_only(seeded, query):
    """Частина телефону в довільному записі (пробіли, дужки, дефіси) → Шевченко І. О."""
    assert names(search_clients(seeded, query)) == ["Шевченко Ірина Олександрівна"]


def test_search_without_matches(seeded):
    """Запит «xyz» → порожній список."""
    assert search_clients(seeded, "xyz") == []


def test_get_client_with_counters(seeded):
    """Клієнт id=1 → Шевченко І. О., 2 пристрої, 4 замовлення."""
    client = get_client(seeded, 1)
    assert client.full_name == "Шевченко Ірина Олександрівна"
    assert client.device_count == 2
    assert client.order_count == 4


def test_get_missing_client(seeded):
    """Неіснуючий id=999 → None."""
    assert get_client(seeded, 999) is None


def test_counters_add_up_to_totals(seeded):
    """Сума лічильників по всіх клієнтах → 24 пристрої і 39 замовлень (усі в демо-даних)."""
    clients = search_clients(seeded)
    assert sum(client.device_count for client in clients) == 24
    assert sum(client.order_count for client in clients) == 39


def test_get_client_devices(seeded):
    """Пристрої клієнта id=1 → «Apple iPhone 11» і «Lenovo IdeaPad 3 15ITL6»."""
    titles = [device.title for device in get_client_devices(seeded, 1)]
    assert titles == ["Apple iPhone 11", "Lenovo IdeaPad 3 15ITL6"]


# --- Перевірка введених даних ---

@pytest.mark.parametrize("raw", ["+380501112233", "380501112233", "0501112233",
                                 "050 111 22 33", "+38 (050) 111-22-33"])
def test_normalize_phone_accepts_common_formats(raw):
    """Український номер у типовому записі → «+380501112233»."""
    assert normalize_phone(raw) == "+380501112233"


@pytest.mark.parametrize("raw", ["", "12345", "+1 202 555 0100", "050111223", "телефон"])
def test_normalize_phone_rejects_bad_numbers(raw):
    """Закороткий, іноземний або нецифровий номер → помилка формату телефону."""
    with pytest.raises(ClientError, match=re.escape(MSG_PHONE_FORMAT)):
        normalize_phone(raw)


def test_clean_email():
    """« a@b.ua » → «a@b.ua»; порожнє поле → None."""
    assert clean_email(" a@b.ua ") == "a@b.ua"
    assert clean_email("") is None
    assert clean_email(None) is None


@pytest.mark.parametrize("raw", ["abc", "a@b", "@b.ua", "a b@c.ua"])
def test_clean_email_rejects_bad_values(raw):
    """Пошта без «@», без крапки в домені, без імені чи з пробілом → помилка."""
    with pytest.raises(ClientError):
        clean_email(raw)


# --- Додавання й редагування клієнтів ---

def test_add_client(seeded, receiver):
    """Новий клієнт з телефоном «050 111 22 33» → збережено, телефон «+380501112233»."""
    client = add_client(seeded, "  Нечипорук Олена Вікторівна ", "050 111 22 33", "", receiver)
    assert client.full_name == "Нечипорук Олена Вікторівна"
    assert client.phone == "+380501112233"
    assert client.email is None
    assert len(search_clients(seeded)) == 19


def test_add_client_without_name(seeded, receiver):
    """Порожнє ПІБ → «Вкажіть ПІБ клієнта», клієнта не додано."""
    with pytest.raises(ClientError, match="Вкажіть ПІБ"):
        add_client(seeded, "   ", "0501112233", None, receiver)
    assert len(search_clients(seeded)) == 18


def test_add_client_with_taken_phone(seeded, receiver):
    """Телефон, що вже належить Шевченко І. О. (інший запис) → помилка з її ПІБ."""
    with pytest.raises(ClientError, match="Шевченко Ірина Олександрівна"):
        add_client(seeded, "Новий Клієнт", "067 123 45 01", None, receiver)


def test_update_client_keeps_own_phone(seeded, receiver):
    """Редагування ПІБ клієнта без зміни його телефону → збережено без помилки."""
    client = update_client(seeded, 1, "Шевченко-Коваль Ірина Олександрівна", "+380671234501",
                           "iryna@example.com", receiver)
    assert client.full_name == "Шевченко-Коваль Ірина Олександрівна"
    assert client.email == "iryna@example.com"


def test_update_client_to_taken_phone(seeded, receiver):
    """Зміна телефону клієнта id=1 на телефон клієнта id=2 → помилка з ПІБ клієнта id=2."""
    with pytest.raises(ClientError, match="Коваленко Максим Ігорович"):
        update_client(seeded, 1, "Шевченко Ірина Олександрівна", "+380502345612", None,
                      receiver)


# --- Пристрої ---

def test_add_device(seeded, receiver):
    """Новий ноутбук клієнту id=2, порожній серійний номер → додано, serial_number = None."""
    device = add_device(seeded, 2, config.DEVICE_TYPES[2], " ASUS ", "TUF Gaming F15", "  ",
                        receiver)
    assert device.title == "ASUS TUF Gaming F15"
    assert device.type == "Ноутбук"
    assert device.serial_number is None
    assert len(get_client_devices(seeded, 2)) == 2


@pytest.mark.parametrize("device_type, brand, model, message", [
    ("Телевізор", "LG", "OLED55", "тип пристрою"),
    ("Смартфон", "", "A52", "виробника"),
    ("Смартфон", "Samsung", " ", "модель"),
])
def test_add_device_with_bad_fields(seeded, receiver, device_type, brand, model, message):
    """Невідомий тип, порожній виробник або модель → помилка з поясненням."""
    with pytest.raises(ClientError, match=message):
        add_device(seeded, 2, device_type, brand, model, None, receiver)


def test_update_device(seeded, receiver):
    """Зміна моделі й серійного номера пристрою id=1 → збережено нові значення."""
    device = update_device(seeded, 1, "Смартфон", "Apple", "iPhone 11 Pro", "NEW123", receiver)
    assert device.title == "Apple iPhone 11 Pro"
    assert device.serial_number == "NEW123"


# --- Права ---

@pytest.mark.parametrize("employee_id, allowed", [(ADMIN, True), (RECEIVER, True), (MASTER, False)])
def test_can_manage_clients(seeded, employee_id, allowed):
    """Клієнтів ведуть адміністратор і приймальник, майстер — ні."""
    assert can_manage_clients(employee(seeded, employee_id)) is allowed


def test_admin_can_add_client(seeded):
    """Адміністратор додає клієнта так само, як приймальник."""
    client = add_client(seeded, "Нечипорук Олена Вікторівна", "0501112233", None,
                        employee(seeded, ADMIN))
    assert client.phone == "+380501112233"


@pytest.mark.parametrize("action", [
    lambda conn, master: add_client(conn, "Новий Клієнт", "0501112233", None, master),
    lambda conn, master: update_client(conn, 1, "Інше ПІБ", "+380671234501", None, master),
    lambda conn, master: add_device(conn, 2, "Смартфон", "Samsung", "A52", None, master),
    lambda conn, master: update_device(conn, 1, "Смартфон", "Apple", "iPhone 12", None, master),
], ids=["add_client", "update_client", "add_device", "update_device"])
def test_master_cannot_change_clients(seeded, action):
    """Майстер не може додавати й змінювати клієнтів і пристрої; дані не змінюються."""
    before = (search_clients(seeded), get_client_devices(seeded, 1), get_client_devices(seeded, 2))
    with pytest.raises(ClientError, match="Недостатньо прав"):
        action(seeded, employee(seeded, MASTER))
    after = (search_clients(seeded), get_client_devices(seeded, 1), get_client_devices(seeded, 2))
    assert after == before
