"""Автентифікація працівників: хешування й перевірка паролів, вхід у програму.

Пароль у відкритому вигляді ніде не зберігається. У БД записується рядок
«сіль$хеш», де хеш = sha256(сіль + пароль). Випадкова сіль своя для кожного
працівника, тому однакові паролі мають різні хеші.
"""

import hashlib
import hmac
import secrets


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
