"""Тести сервісу автентифікації (services/auth_service.py).

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

import pytest

import config
from db.database import execute, fetch_one, load_seed
from services.auth_service import (
    MSG_ACCOUNT_DISABLED,
    MSG_EMPTY_FIELDS,
    MSG_WRONG_CREDENTIALS,
    AuthenticationError,
    authenticate,
    hash_password,
    verify_password,
)

@pytest.fixture
def seeded(conn):
    """БД у пам'яті з демо-працівниками."""
    load_seed(conn)
    return conn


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
def test_demo_passwords_match_seed(seeded, login, password):
    """Демо-логін і пароль із коментаря в seed.sql → пароль підходить до хешу в БД."""
    row = fetch_one(seeded, "SELECT password_hash FROM employees WHERE login = ?", (login,))
    assert verify_password(password, row["password_hash"]) is True


def test_authenticate_returns_employee(seeded):
    """Логін «master1», пароль «master123» → працівник Бондар С. М. з роллю «Майстер»."""
    employee = authenticate(seeded, "master1", "master123")
    assert employee.login == "master1"
    assert employee.full_name == "Бондар Сергій Миколайович"
    assert employee.role == config.ROLE_MASTER


def test_authenticate_ignores_spaces_around_login(seeded):
    """Логін « admin » з пробілами, правильний пароль → вхід успішний."""
    assert authenticate(seeded, "  admin ", "admin123").role == config.ROLE_ADMIN


def test_authenticate_wrong_password(seeded):
    """Існуючий логін «admin», невірний пароль → «Невірний логін або пароль»."""
    with pytest.raises(AuthenticationError, match=MSG_WRONG_CREDENTIALS):
        authenticate(seeded, "admin", "wrong")


def test_authenticate_unknown_login(seeded):
    """Неіснуючий логін «nobody» → те саме повідомлення «Невірний логін або пароль»."""
    with pytest.raises(AuthenticationError, match=MSG_WRONG_CREDENTIALS):
        authenticate(seeded, "nobody", "admin123")


@pytest.mark.parametrize("login, password", [("", "admin123"), ("admin", ""), ("   ", "")])
def test_authenticate_empty_fields(seeded, login, password):
    """Порожній логін або пароль → «Введіть логін і пароль»."""
    with pytest.raises(AuthenticationError, match=MSG_EMPTY_FIELDS):
        authenticate(seeded, login, password)


def test_authenticate_inactive_employee(seeded):
    """Працівник «master2» вимкнений (is_active = 0), правильний пароль →
    «Обліковий запис вимкнено…»."""
    execute(seeded, "UPDATE employees SET is_active = 0 WHERE login = ?", ("master2",))
    with pytest.raises(AuthenticationError, match=MSG_ACCOUNT_DISABLED):
        authenticate(seeded, "master2", "master123")


def test_authenticate_inactive_employee_wrong_password(seeded):
    """Вимкнений працівник, невірний пароль → «Невірний логін або пароль»
    (статус облікового запису не розкривається)."""
    execute(seeded, "UPDATE employees SET is_active = 0 WHERE login = ?", ("master2",))
    with pytest.raises(AuthenticationError, match=MSG_WRONG_CREDENTIALS):
        authenticate(seeded, "master2", "wrong")
