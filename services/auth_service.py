"""Автентифікація працівників: хешування й перевірка паролів, вхід у програму.

Пароль у відкритому вигляді ніде не зберігається. У БД записується рядок
«сіль$хеш», де хеш = sha256(сіль + пароль). Випадкова сіль своя для кожного
працівника, тому однакові паролі мають різні хеші.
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
    """Повертає рядок «сіль$хеш» для збереження в БД.

    Якщо сіль не передано, генерується нова випадкова (16 шістнадцяткових символів).
    """
    if salt is None:
        salt = secrets.token_hex(8)
    digest = hashlib.sha256((salt + password).encode("utf-8")).hexdigest()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Перевіряє, чи відповідає введений пароль збереженому рядку «сіль$хеш»."""
    salt, separator, _ = stored_hash.partition("$")
    if not separator:
        return False
    # compare_digest порівнює за однаковий час незалежно від того, де рядки
    # розходяться, тож за часом відповіді не можна підбирати хеш посимвольно.
    return hmac.compare_digest(hash_password(password, salt), stored_hash)


def authenticate(conn: sqlite3.Connection, login: str, password: str) -> Employee:
    """Перевіряє логін і пароль і повертає працівника, який входить у програму.

    Якщо вхід неможливий, кидає AuthenticationError із поясненням для користувача.
    Для неіснуючого логіна й невірного пароля повідомлення однакове, щоб за ним
    не можна було дізнатися, які логіни існують. Активність перевіряється лише
    після правильного пароля — з тієї ж причини.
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
