"""Тести сервісу клієнтів (services/client_service.py) на демо-даних."""

import pytest

from db.database import load_seed
from services.client_service import (
    get_client,
    get_client_devices,
    only_digits,
    search_clients,
)


@pytest.fixture
def seeded(conn):
    """БД у пам'яті з демо-даними."""
    load_seed(conn)
    return conn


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
