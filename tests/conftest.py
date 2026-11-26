"""Спільні фікстури для тестів.

Кожен тест отримує нову порожню БД у пам'яті зі створеними таблицями,
тому тести не залежать один від одного і не чіпають робочий файл БД.
"""

import pytest

from db.database import get_connection, init_schema


@pytest.fixture
def conn():
    """Чисте підключення до БД у пам'яті зі створеною схемою."""
    connection = get_connection(":memory:")
    init_schema(connection)
    yield connection
    connection.close()
