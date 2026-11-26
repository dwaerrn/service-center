"""Тести сервісу автентифікації (services/auth_service.py)."""

import pytest

from db.database import fetch_one, load_seed
from services.auth_service import hash_password, verify_password

# Демо-паролі з коментаря на початку db/seed.sql.
DEMO_PASSWORDS = {
    "admin": "admin123",
    "priyom": "priyom123",
    "master1": "master123",
    "master2": "master123",
}


def test_hash_has_salt_and_digest():
    """Пароль «secret» → рядок «сіль$хеш»: сіль 16 символів, хеш sha256 — 64 символи."""
    salt, digest = hash_password("secret").split("$")
    assert len(salt) == 16
    assert len(digest) == 64


def test_same_salt_gives_same_hash():
    """Той самий пароль і та сама сіль → однаковий результат."""
    assert hash_password("secret", "abc123") == hash_password("secret", "abc123")


def test_same_password_gets_different_salts():
    """Той самий пароль, хешований двічі без солі → різні рядки (різна випадкова сіль)."""
    assert hash_password("secret") != hash_password("secret")


def test_correct_password_is_accepted():
    """Хеш пароля «secret» і введений пароль «secret» → True."""
    assert verify_password("secret", hash_password("secret")) is True


@pytest.mark.parametrize("wrong", ["Secret", "secret ", "", "secret123"])
def test_wrong_password_is_rejected(wrong):
    """Хеш пароля «secret» і схожий, але інший пароль (регістр, пробіл, порожній) → False."""
    assert verify_password(wrong, hash_password("secret")) is False


def test_broken_stored_hash_is_rejected():
    """Збережене значення без роздільника «$» → False, без винятку."""
    assert verify_password("secret", "notahash") is False


@pytest.mark.parametrize("login, password", DEMO_PASSWORDS.items())
def test_demo_passwords_match_seed(conn, login, password):
    """Демо-логін і пароль із коментаря в seed.sql → пароль підходить до хешу в БД."""
    load_seed(conn)
    row = fetch_one(conn, "SELECT password_hash FROM employees WHERE login = ?", (login,))
    assert verify_password(password, row["password_hash"]) is True
