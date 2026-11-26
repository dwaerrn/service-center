"""Тести модуля db/database.py і схеми БД.

Перевіряють, що таблиці створюються, а обмеження схеми (зовнішні ключі,
CHECK, UNIQUE) не дозволяють записати некоректні дані.

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

import sqlite3
from pathlib import Path

import pytest

import config
from db.database import execute, fetch_all, fetch_one, init_schema

EXPECTED_TABLES = {
    "employees", "clients", "devices", "orders",
    "order_status_history", "parts", "order_parts",
}


def add_client(conn: sqlite3.Connection, phone: str = "+380501112233") -> int:
    """Додає тестового клієнта і повертає його id."""
    return execute(conn, "INSERT INTO clients (full_name, phone) VALUES (?, ?)",
                   ("Тестовий Клієнт", phone))


def add_order(conn: sqlite3.Connection) -> int:
    """Додає мінімальне замовлення (з клієнтом, пристроєм і приймальником)."""
    client_id = add_client(conn)
    device_id = execute(conn, "INSERT INTO devices (client_id, type, brand, model) "
                              "VALUES (?, ?, ?, ?)", (client_id, "Смартфон", "Samsung", "A52"))
    receiver_id = execute(conn, "INSERT INTO employees (full_name, login, password_hash, role) "
                                "VALUES (?, ?, ?, ?)",
                          ("Приймальник", "rec", "x$y", config.ROLE_RECEIVER))
    return execute(conn, "INSERT INTO orders (order_number, device_id, receiver_id, "
                         "problem_description) VALUES (?, ?, ?, ?)",
                   ("SC-2026-0001", device_id, receiver_id, "Не вмикається"))


def table_names(conn: sqlite3.Connection) -> set[str]:
    """Повертає назви всіх таблиць, створених у БД."""
    rows = fetch_all(conn, "SELECT name FROM sqlite_master "
                           "WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
    return {row["name"] for row in rows}


def test_schema_creates_all_tables(conn):
    """Порожня БД → після init_schema є всі 7 таблиць."""
    assert table_names(conn) == EXPECTED_TABLES


def test_init_schema_can_run_twice(conn):
    """Повторний запуск init_schema на існуючій БД → без помилок, таблиці ті самі."""
    init_schema(conn)
    assert table_names(conn) == EXPECTED_TABLES


def test_new_order_gets_default_status_and_date(conn):
    """Замовлення без статусу й дати → статус «Прийнято», created_at заповнено."""
    order_id = add_order(conn)
    row = fetch_one(conn, "SELECT status, created_at FROM orders WHERE id = ?", (order_id,))
    assert row["status"] == config.STATUS_ACCEPTED
    assert row["created_at"] is not None


def test_fetch_one_returns_none_when_not_found(conn):
    """Пошук клієнта з неіснуючим id → None."""
    assert fetch_one(conn, "SELECT * FROM clients WHERE id = ?", (999,)) is None


def test_foreign_key_is_enforced(conn):
    """Пристрій для клієнта id=999, якого немає → помилка зовнішнього ключа."""
    with pytest.raises(sqlite3.IntegrityError):
        execute(conn, "INSERT INTO devices (client_id, type, brand, model) VALUES (?, ?, ?, ?)",
                (999, "Смартфон", "Apple", "iPhone 12"))


def test_invalid_status_is_rejected(conn):
    """Статус «Загублено», якого немає у списку → помилка CHECK."""
    order_id = add_order(conn)
    with pytest.raises(sqlite3.IntegrityError):
        execute(conn, "UPDATE orders SET status = ? WHERE id = ?", ("Загублено", order_id))


def test_negative_stock_is_rejected(conn):
    """Запчастина з кількістю на складі -1 → помилка CHECK."""
    with pytest.raises(sqlite3.IntegrityError):
        execute(conn, "INSERT INTO parts (name, price, quantity_in_stock) VALUES (?, ?, ?)",
                ("Дисплей", 1500.0, -1))


def test_duplicate_phone_is_rejected(conn):
    """Другий клієнт з тим самим телефоном → помилка UNIQUE."""
    add_client(conn, "+380671234567")
    with pytest.raises(sqlite3.IntegrityError):
        add_client(conn, "+380671234567")


def test_transaction_rolls_back_all_changes(conn):
    """Два записи в одній транзакції, другий некоректний → не зберігається жоден."""
    with pytest.raises(sqlite3.IntegrityError):
        with conn:
            add_client(conn)
            execute(conn, "INSERT INTO devices (client_id, type, brand, model) VALUES (?, ?, ?, ?)",
                    (999, "Ноутбук", "Lenovo", "IdeaPad"))
    assert fetch_one(conn, "SELECT COUNT(*) AS n FROM clients")["n"] == 0


def test_schema_values_match_config():
    """Ролі, типи пристроїв і статуси з config.py → усі присутні в CHECK у schema.sql."""
    schema = Path(config.SCHEMA_PATH).read_text(encoding="utf-8")
    for value in config.ROLES + config.DEVICE_TYPES + config.STATUSES:
        assert f"'{value}'" in schema, f"Значення «{value}» відсутнє в schema.sql"
