"""Спільні фікстури pytest: кожен тест отримує свіжу БД у пам'яті зі схемою.

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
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
