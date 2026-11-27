"""Тести сервісу працівників (services/employee_service.py) на демо-даних.

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

import pytest

from config import ROLE_ADMIN, ROLE_MASTER, ROLE_RECEIVER
from db.database import execute, fetch_one, load_seed
from models.employee import Employee
from services.auth_service import AuthenticationError, authenticate
from services.employee_service import (
    EmployeeError,
    add_employee,
    can_manage_employees,
    count_open_orders,
    get_employee,
    list_employees,
    reset_password,
    set_active,
    update_employee,
)
from services.order_service import OrderError, get_active_master

# id працівників у демо-даних
ADMIN, RECEIVER, MASTER1, MASTER2 = 1, 2, 3, 4


@pytest.fixture
def seeded(conn):
    """БД у пам'яті з демо-даними."""
    load_seed(conn)
    return conn


@pytest.fixture
def admin(seeded):
    """Адміністратор з демо-даних — єдиний, хто керує працівниками."""
    return employee(seeded, ADMIN)


def employee(conn, employee_id: int) -> Employee:
    """Працівник з демо-даних за id."""
    return Employee.from_row(fetch_one(conn, "SELECT * FROM employees WHERE id = ?",
                                       (employee_id,)))


def new_master(conn, admin: Employee) -> Employee:
    """Новий майстер без замовлень — для перевірок вимкнення й зміни ролі."""
    return add_employee(conn, "Литвин Роман Ігорович", "master3", ROLE_MASTER,
                        "secret1", admin)


# --- Перегляд і права ---

def test_list_all_employees(seeded):
    """Демо-дані → 4 працівники, усі активні, відсортовані за ПІБ."""
    result = list_employees(seeded)
    assert len(result) == 4
    assert [e.full_name for e in result] == sorted(e.full_name for e in result)


def test_inactive_listed_last(seeded, admin):
    """Вимкнений працівник → у кінці списку, попри ПІБ на «Л» (перед «М», «Т»)."""
    master = new_master(seeded, admin)
    set_active(seeded, master.id, False, admin)
    result = list_employees(seeded)
    assert result[-1].id == master.id
    assert not result[-1].is_active


def test_get_missing_employee(seeded):
    """Неіснуючий id → None."""
    assert get_employee(seeded, 999) is None


@pytest.mark.parametrize("employee_id, expected", [
    (ADMIN, True), (RECEIVER, False), (MASTER1, False),
])
def test_can_manage_employees(seeded, employee_id, expected):
    """Адміністратор → True; приймальник, майстер → False."""
    assert can_manage_employees(employee(seeded, employee_id)) is expected


def test_count_open_orders(seeded):
    """Демо-дані → master1: 7, master2: 5 незавершених; Готово/Відмова/Видано не рахуються."""
    assert count_open_orders(seeded, MASTER1) == 7
    assert count_open_orders(seeded, MASTER2) == 5


@pytest.mark.parametrize("employee_id", [RECEIVER, MASTER1])
def test_not_admin_cannot_change_anything(seeded, employee_id):
    """Не адміністратор → EmployeeError на кожну зміну, БД без змін."""
    user = employee(seeded, employee_id)
    with pytest.raises(EmployeeError, match="лише адміністратор"):
        add_employee(seeded, "Іваненко Іван", "ivan", ROLE_MASTER, "secret1", user)
    with pytest.raises(EmployeeError, match="лише адміністратор"):
        update_employee(seeded, MASTER2, "Нове ПІБ", ROLE_MASTER, user)
    with pytest.raises(EmployeeError, match="лише адміністратор"):
        set_active(seeded, MASTER2, False, user)
    with pytest.raises(EmployeeError, match="лише адміністратор"):
        reset_password(seeded, MASTER2, "newpass", user)
    assert len(list_employees(seeded)) == 4
    assert employee(seeded, MASTER2).full_name == "Кравчук Денис Олегович"


# --- Додавання ---

def test_add_employee(seeded, admin):
    """Коректні дані → активний працівник, ПІБ і логін без пробілів по краях."""
    created = add_employee(seeded, "  Литвин Роман Ігорович ", " master3 ", ROLE_MASTER,
                           "secret1", admin)
    assert created.full_name == "Литвин Роман Ігорович"
    assert created.login == "master3"
    assert created.role == ROLE_MASTER
    assert created.is_active


def test_new_employee_can_log_in(seeded, admin):
    """Новий працівник → входить зі своїм паролем; пароль у БД лише як «сіль$хеш»."""
    created = new_master(seeded, admin)
    assert authenticate(seeded, "master3", "secret1").id == created.id
    stored = fetch_one(seeded, "SELECT password_hash FROM employees WHERE id = ?",
                       (created.id,))["password_hash"]
    assert "secret1" not in stored and "$" in stored


@pytest.mark.parametrize("full_name, login, role, password, message", [
    ("   ", "ivan", ROLE_MASTER, "secret1", "ПІБ"),
    ("Іваненко Іван", "", ROLE_MASTER, "secret1", "логін"),
    ("Іваненко Іван", "iv an", ROLE_MASTER, "secret1", "пробілів"),
    ("Іваненко Іван", "ivan", "Директор", "secret1", "роль"),
    ("Іваненко Іван", "ivan", ROLE_MASTER, "12345", "6 символів"),
    ("Іваненко Іван", "ivan", ROLE_MASTER, "", "6 символів"),
])
def test_add_invalid_data(seeded, admin, full_name, login, role, password, message):
    """Порожні ПІБ/логін, пробіл у логіні, чужа роль, пароль < 6 → EmployeeError."""
    with pytest.raises(EmployeeError, match=message):
        add_employee(seeded, full_name, login, role, password, admin)
    assert len(list_employees(seeded)) == 4


def test_password_of_min_length_accepted(seeded, admin):
    """Пароль рівно з 6 символів → приймається (межа включно)."""
    add_employee(seeded, "Іваненко Іван", "ivan", ROLE_RECEIVER, "123456", admin)
    assert len(list_employees(seeded)) == 5


@pytest.mark.parametrize("login", ["master1", "MASTER1", "Admin"])
def test_add_duplicate_login(seeded, admin, login):
    """Логін, що вже є (і в іншому регістрі), → EmployeeError."""
    with pytest.raises(EmployeeError, match="таким логіном"):
        add_employee(seeded, "Іваненко Іван", login, ROLE_MASTER, "secret1", admin)


# --- Зміна ПІБ і ролі ---

def test_update_full_name(seeded, admin):
    """Нове ПІБ тієї ж ролі → збережено; майстер із замовленнями — можна (роль та сама)."""
    updated = update_employee(seeded, MASTER1, " Бондар Сергій ", ROLE_MASTER, admin)
    assert updated.full_name == "Бондар Сергій"
    assert updated.role == ROLE_MASTER


def test_admin_can_rename_self(seeded, admin):
    """Адміністратор змінює власне ПІБ без зміни ролі → дозволено."""
    assert update_employee(seeded, ADMIN, "Мельник А. В.", ROLE_ADMIN,
                           admin).full_name == "Мельник А. В."


def test_change_role(seeded, admin):
    """Приймальник → майстер: роль змінено."""
    assert update_employee(seeded, RECEIVER, "Ткачук Оксана Петрівна", ROLE_MASTER,
                           admin).role == ROLE_MASTER


def test_cannot_change_own_role(seeded, admin):
    """Адміністратор знімає з себе роль → EmployeeError, роль лишається."""
    with pytest.raises(EmployeeError, match="власний"):
        update_employee(seeded, ADMIN, admin.full_name, ROLE_RECEIVER, admin)
    assert employee(seeded, ADMIN).role == ROLE_ADMIN


def test_master_with_open_orders_keeps_role(seeded, admin):
    """Майстер із 7 незавершеними → зміна ролі заборонена з кількістю в тексті."""
    with pytest.raises(EmployeeError, match="У майстра 7 незавершених"):
        update_employee(seeded, MASTER1, "Бондар Сергій Миколайович", ROLE_RECEIVER, admin)
    assert employee(seeded, MASTER1).role == ROLE_MASTER


def test_master_without_open_orders_changes_role(seeded, admin):
    """Майстер без замовлень → можна зробити приймальником."""
    master = new_master(seeded, admin)
    assert update_employee(seeded, master.id, master.full_name, ROLE_RECEIVER,
                           admin).role == ROLE_RECEIVER


def test_update_missing_or_invalid(seeded, admin):
    """Неіснуючий id, порожнє ПІБ, чужа роль → EmployeeError."""
    with pytest.raises(EmployeeError, match="не знайдено"):
        update_employee(seeded, 999, "Хтось", ROLE_MASTER, admin)
    with pytest.raises(EmployeeError, match="ПІБ"):
        update_employee(seeded, MASTER2, "", ROLE_MASTER, admin)
    with pytest.raises(EmployeeError, match="роль"):
        update_employee(seeded, MASTER2, "Кравчук Денис", "Стажер", admin)


# --- Вимкнення й увімкнення ---

def test_disable_and_enable_employee(seeded, admin):
    """Вимкнення → вхід заборонено; увімкнення → вхід знову працює."""
    master = new_master(seeded, admin)
    assert not set_active(seeded, master.id, False, admin).is_active
    with pytest.raises(AuthenticationError, match="вимкнено"):
        authenticate(seeded, "master3", "secret1")
    assert set_active(seeded, master.id, True, admin).is_active
    assert authenticate(seeded, "master3", "secret1").id == master.id


def test_disabled_master_not_assignable(seeded, admin):
    """Вимкнений майстер → не обирається майстром замовлення (get_active_master)."""
    master = new_master(seeded, admin)
    set_active(seeded, master.id, False, admin)
    with pytest.raises(OrderError):
        get_active_master(seeded, master.id)


def test_disable_receiver(seeded, admin):
    """Приймальник (замовлення не обмежують) → вимикається."""
    assert not set_active(seeded, RECEIVER, False, admin).is_active


def test_cannot_disable_self(seeded, admin):
    """Адміністратор вимикає себе → EmployeeError, лишається активним."""
    with pytest.raises(EmployeeError, match="власний"):
        set_active(seeded, ADMIN, False, admin)
    assert employee(seeded, ADMIN).is_active


@pytest.mark.parametrize("master_id, count", [(MASTER1, 7), (MASTER2, 5)])
def test_cannot_disable_master_with_open_orders(seeded, admin, master_id, count):
    """Майстер з незавершеними замовленнями → вимкнення заборонене."""
    with pytest.raises(EmployeeError, match=f"У майстра {count} незавершених"):
        set_active(seeded, master_id, False, admin)
    assert employee(seeded, master_id).is_active


def test_finished_orders_do_not_block(seeded, admin):
    """Замовлення майстра лише в «Готово» → вимкнення дозволене."""
    master = new_master(seeded, admin)
    execute(seeded, "UPDATE orders SET master_id = ? WHERE status = 'Готово'", (master.id,))
    assert count_open_orders(seeded, master.id) == 0
    assert not set_active(seeded, master.id, False, admin).is_active


def test_set_active_missing(seeded, admin):
    """Неіснуючий id → EmployeeError."""
    with pytest.raises(EmployeeError, match="не знайдено"):
        set_active(seeded, 999, False, admin)


# --- Скидання пароля ---

def test_reset_password(seeded, admin):
    """Новий пароль → вхід з ним працює, зі старим — ні."""
    reset_password(seeded, MASTER2, "newpass", admin)
    assert authenticate(seeded, "master2", "newpass").id == MASTER2
    with pytest.raises(AuthenticationError):
        authenticate(seeded, "master2", "master123")


def test_admin_resets_own_password(seeded, admin):
    """Адміністратор змінює власний пароль → дозволено."""
    reset_password(seeded, ADMIN, "admin456", admin)
    assert authenticate(seeded, "admin", "admin456").id == ADMIN


def test_reset_password_invalid(seeded, admin):
    """Короткий пароль → EmployeeError, старий пароль діє; неіснуючий id → EmployeeError."""
    with pytest.raises(EmployeeError, match="6 символів"):
        reset_password(seeded, MASTER2, "abc", admin)
    assert authenticate(seeded, "master2", "master123").id == MASTER2
    with pytest.raises(EmployeeError, match="не знайдено"):
        reset_password(seeded, 999, "newpass", admin)
