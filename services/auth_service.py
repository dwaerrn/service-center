"""Автентифікація: хешування паролів і вхід.

Формат employees.password_hash: «сіль$sha256(сіль + пароль)»,
сіль — 16 hex-символів, своя для кожного працівника.
"""

import hashlib
import hmac
import secrets
import sqlite3

from db.database import fetch_one
from models.employee import Employee

MSG_EMPTY_FIELDS = "Введіть логін і пароль"
MSG_WRONG_CREDENTIALS = "Невірний логін або пароль"
MSG_ACCOUNT_DISABLED = "Обліковий запис вимкнено, зверніться до адміністратора"


class AuthenticationError(Exception):
    """Вхід неможливий. Текст винятку можна показати користувачу як є."""


def hash_password(password: str, salt: str | None = None) -> str:
    """Повертає «сіль$хеш». Без salt генерується нова випадкова сіль."""
    if salt is None:
        salt = secrets.token_hex(8)
    digest = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """True, якщо пароль відповідає збереженому «сіль$хеш»; зіпсоване значення → False."""
    salt, separator, _ = stored_hash.partition("$")
    if not separator:
        return False
    # compare_digest — порівняння за постійний час (захист від timing-атак).
    return hmac.compare_digest(hash_password(password, salt), stored_hash)


def authenticate(conn: sqlite3.Connection, login: str, password: str) -> Employee:
    """Повертає Employee або кидає AuthenticationError з текстом для UI.

    Невідомий логін і невірний пароль дають однакове повідомлення, а is_active
    перевіряється лише після правильного пароля — щоб не розкривати, які логіни існують.
    """
    login = login.strip()
    if not login or not password:
        raise AuthenticationError(MSG_EMPTY_FIELDS)

    row = fetch_one(conn, "SELECT * FROM employees WHERE login = ?", (login,))
    if row is None or not verify_password(password, row["password_hash"]):
        raise AuthenticationError(MSG_WRONG_CREDENTIALS)
    if not row["is_active"]:
        raise AuthenticationError(MSG_ACCOUNT_DISABLED)
    return Employee.from_row(row)
