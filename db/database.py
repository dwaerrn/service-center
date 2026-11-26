"""Доступ до SQLite: підключення, ініціалізація, хелпери запитів.

Єдиний модуль, що імпортує sqlite3. execute() не комітить — сервіси загортають
записи в «with conn:», щоб пов'язані зміни (напр. статус + рядок історії)
фіксувались або відкочувались разом.
"""

import sqlite3
from pathlib import Path

from config import DB_PATH, SCHEMA_PATH, SEED_PATH


def get_connection(db_path: str | Path = DB_PATH) -> sqlite3.Connection:
    """Підключення з FK, доступом до стовпців за назвою і py_lower(). ":memory:" — для тестів."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    # FK у SQLite вимкнені за замовчуванням, вмикаються на кожне підключення окремо.
    conn.execute("PRAGMA foreign_keys = ON")
    # LOWER()/LIKE у SQLite регістронезалежні лише для ASCII — для пошуку по кирилиці py_lower().
    conn.create_function("py_lower", 1, to_lower, deterministic=True)
    return conn


def to_lower(value: str | None) -> str | None:
    """Реалізація SQL-функції py_lower()."""
    return value.lower() if value is not None else None


def init_schema(conn: sqlite3.Connection) -> None:
    """Створює всі таблиці з файлу schema.sql (якщо їх ще немає)."""
    run_script(conn, SCHEMA_PATH)


def load_seed(conn: sqlite3.Connection) -> None:
    """Заповнює порожню БД демо-даними з файлу seed.sql."""
    run_script(conn, SEED_PATH)


def run_script(conn: sqlite3.Connection, script_path: str | Path) -> None:
    """Виконує SQL-файл в одній транзакції.

    Без явного BEGIN executescript() комітить кожну команду: на повільному диску seed
    вантажився кілька секунд. Заодно файл не може застосуватися частково.
    """
    sql = Path(script_path).read_text(encoding="utf-8")
    try:
        conn.executescript(f"BEGIN;\n{sql}\nCOMMIT;")
    except sqlite3.Error:
        conn.rollback()
        raise


def init_database(db_path: str | Path = DB_PATH, reset: bool = False) -> sqlite3.Connection:
    """Відкриває БД для роботи. Новий файл створюється із seed-даними.

    reset=True (--reset-db) спершу видаляє файл — БД повертається до чистих демо-даних.
    """
    path = Path(db_path)
    if reset and path.exists():
        path.unlink()
    is_new = not path.exists()
    conn = get_connection(path)
    init_schema(conn)
    if is_new:
        load_seed(conn)
    return conn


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
