"""Робота з базою даних SQLite: підключення, створення таблиць і виконання запитів.

Це єдиний модуль, який напряму звертається до sqlite3. Сервіси (шар бізнес-логіки)
отримують підключення через get_connection() і виконують запити через
execute(), fetch_one() та fetch_all(), передаючи дані лише як параметри «?».

Транзакції: execute() сам не фіксує зміни. Сервіс загортає свої записи
в блок «with conn:» — тоді всі зміни зберігаються разом, а при помилці
скасовуються разом (наприклад, зміна статусу і запис в історію).
"""

import sqlite3
from pathlib import Path

from config import DB_PATH, SCHEMA_PATH


def get_connection(db_path: str | Path = DB_PATH) -> sqlite3.Connection:
    """Відкриває підключення до БД і вмикає потрібні налаштування.

    Для тестів можна передати ":memory:" — тоді БД живе лише в пам'яті.
    """
    conn = sqlite3.connect(db_path)
    # Рядки результату доступні за назвою стовпця: row["full_name"].
    conn.row_factory = sqlite3.Row
    # У SQLite перевірка зовнішніх ключів за замовчуванням вимкнена.
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Створює всі таблиці з файлу schema.sql (якщо їх ще немає)."""
    sql = Path(SCHEMA_PATH).read_text(encoding="utf-8")
    conn.executescript(sql)


def execute(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> int:
    """Виконує INSERT, UPDATE або DELETE і повертає id останнього доданого рядка."""
    cursor = conn.execute(sql, params)
    return cursor.lastrowid


def fetch_one(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> sqlite3.Row | None:
    """Повертає перший рядок результату або None, якщо нічого не знайдено."""
    return conn.execute(sql, params).fetchone()


def fetch_all(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    """Повертає всі рядки результату у вигляді списку."""
    return conn.execute(sql, params).fetchall()
