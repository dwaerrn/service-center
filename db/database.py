"""Робота з базою даних SQLite: підключення, створення таблиць, демо-дані і запити.

Це єдиний модуль, який напряму звертається до sqlite3. Сервіси (шар бізнес-логіки)
отримують підключення через get_connection() і виконують запити через
execute(), fetch_one() та fetch_all(), передаючи дані лише як параметри «?».

Транзакції: execute() сам не фіксує зміни. Сервіс загортає свої записи
в блок «with conn:» — тоді всі зміни зберігаються разом, а при помилці
скасовуються разом (наприклад, зміна статусу і запис в історію).
"""

import sqlite3
from pathlib import Path

from config import DB_PATH, SCHEMA_PATH, SEED_PATH


def get_connection(db_path: str | Path = DB_PATH) -> sqlite3.Connection:
    """Відкриває підключення до БД і вмикає потрібні налаштування.

    Для тестів можна передати ":memory:" — тоді БД живе лише в пам'яті.
    """
    conn = sqlite3.connect(db_path)
    # Рядки результату доступні за назвою стовпця: row["full_name"].
    conn.row_factory = sqlite3.Row
    # У SQLite перевірка зовнішніх ключів за замовчуванням вимкнена.
    conn.execute("PRAGMA foreign_keys = ON")
    # Вбудовані LOWER() і LIKE в SQLite не враховують регістр лише для латиниці,
    # тому для пошуку за ПІБ реєструємо власну функцію py_lower() на основі str.lower().
    conn.create_function("py_lower", 1, to_lower, deterministic=True)
    return conn


def to_lower(value: str | None) -> str | None:
    """Переводить текст у нижній регістр (з кирилицею); для SQL-функції py_lower()."""
    return value.lower() if value is not None else None


def init_schema(conn: sqlite3.Connection) -> None:
    """Створює всі таблиці з файлу schema.sql (якщо їх ще немає)."""
    run_script(conn, SCHEMA_PATH)


def load_seed(conn: sqlite3.Connection) -> None:
    """Заповнює порожню БД демо-даними з файлу seed.sql."""
    run_script(conn, SEED_PATH)


def run_script(conn: sqlite3.Connection, script_path: str | Path) -> None:
    """Виконує SQL-файл цілком в одній транзакції.

    Без BEGIN/COMMIT SQLite зберігав би на диск кожну команду окремо — це повільно.
    В одній транзакції файл виконується швидко і або повністю, або (при помилці) ніяк.
    """
    sql = Path(script_path).read_text(encoding="utf-8")
    try:
        conn.executescript(f"BEGIN;\n{sql}\nCOMMIT;")
    except sqlite3.Error:
        conn.rollback()
        raise


def init_database(db_path: str | Path = DB_PATH, reset: bool = False) -> sqlite3.Connection:
    """Готує БД до роботи і повертає підключення до неї.

    Якщо файлу БД ще немає, він створюється і заповнюється демо-даними.
    reset=True (параметр запуску --reset-db) спочатку видаляє старий файл,
    тобто БД перестворюється з чистими демо-даними.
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
