"""Тести демо-даних (seed.sql) і функції init_database.

Перевіряють, що демо-дані завантажуються без помилок і самі не порушують
правил предметної області: історія кожного замовлення йде лише дозволеними
переходами, а дати й суми узгоджені зі статусом.

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

import pytest

import config
from db.database import execute, fetch_all, fetch_one, init_database, load_seed


@pytest.fixture
def seeded(conn):
    """БД у пам'яті зі схемою і демо-даними."""
    load_seed(conn)
    return conn


def count(conn, table: str) -> int:
    """Кількість рядків у таблиці (назва таблиці — лише з коду тестів)."""
    return fetch_one(conn, f"SELECT COUNT(*) AS n FROM {table}")["n"]


def order_history(conn, order_id: int) -> list:
    """Історія статусів замовлення в хронологічному порядку."""
    return fetch_all(conn, "SELECT * FROM order_status_history WHERE order_id = ? "
                           "ORDER BY changed_at, id", (order_id,))


def test_seed_loads_expected_amounts(seeded):
    """Завантаження seed.sql у чисту БД → 4 працівники, 18 клієнтів, 24 пристрої,
    18 запчастин, 39 замовлень."""
    assert count(seeded, "employees") == 4
    assert count(seeded, "clients") == 18
    assert count(seeded, "devices") == 24
    assert count(seeded, "parts") == 18
    assert count(seeded, "orders") == 39


def test_seed_has_one_employee_per_role(seeded):
    """Демо-працівники → є хоча б один адміністратор, приймальник і майстер."""
    roles = {row["role"] for row in fetch_all(seeded, "SELECT role FROM employees")}
    assert roles == set(config.ROLES)


def test_seed_has_no_broken_links(seeded):
    """Перевірка зовнішніх ключів у демо-даних → порушень немає."""
    assert fetch_all(seeded, "PRAGMA foreign_key_check") == []


def test_seed_history_uses_only_allowed_transitions(seeded):
    """Історія кожного демо-замовлення → починається з «Прийнято»,
    кожен крок дозволений ALLOWED_TRANSITIONS, останній крок = поточний статус."""
    for order in fetch_all(seeded, "SELECT id, order_number, status FROM orders"):
        history = order_history(seeded, order["id"])
        assert history[0]["old_status"] is None, order["order_number"]
        assert history[0]["new_status"] == config.STATUS_ACCEPTED, order["order_number"]
        for previous, current in zip(history, history[1:]):
            assert current["old_status"] == previous["new_status"], order["order_number"]
            allowed = config.ALLOWED_TRANSITIONS[previous["new_status"]]
            assert current["new_status"] in allowed, order["order_number"]
        assert history[-1]["new_status"] == order["status"], order["order_number"]


def test_seed_ready_orders_have_final_cost(seeded):
    """Демо-замовлення, що пройшли через «Готово» → final_cost заповнено."""
    rows = fetch_all(seeded, "SELECT DISTINCT o.order_number, o.final_cost FROM orders o "
                             "JOIN order_status_history h ON h.order_id = o.id "
                             "WHERE h.new_status = ?", (config.STATUS_READY,))
    assert rows, "у демо-даних мають бути замовлення зі статусом «Готово»"
    for row in rows:
        assert row["final_cost"] is not None, row["order_number"]


def test_init_database_creates_file_with_demo_data(tmp_path):
    """Перший запуск без файлу БД → файл створено, демо-дані завантажено."""
    db_file = tmp_path / "test.db"
    conn = init_database(db_file)
    assert db_file.exists()
    assert count(conn, "orders") == 39
    conn.close()


def test_init_database_keeps_existing_data(tmp_path):
    """Повторний запуск з наявним файлом → дані не дублюються і не стираються."""
    db_file = tmp_path / "test.db"
    conn = init_database(db_file)
    with conn:
        execute(conn, "INSERT INTO clients (full_name, phone) VALUES (?, ?)",
                ("Новий Клієнт", "+380500000000"))
    conn.close()
    conn = init_database(db_file)
    assert count(conn, "clients") == 19
    conn.close()


def test_init_database_reset_restores_demo_data(tmp_path):
    """Запуск з reset=True після змін → БД перестворено, лише демо-дані."""
    db_file = tmp_path / "test.db"
    conn = init_database(db_file)
    with conn:
        execute(conn, "INSERT INTO clients (full_name, phone) VALUES (?, ?)",
                ("Новий Клієнт", "+380500000000"))
    conn.close()
    conn = init_database(db_file, reset=True)
    assert count(conn, "clients") == 18
    conn.close()
