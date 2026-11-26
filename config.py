"""Конфігурація програми: шляхи до файлів і довідникові константи.

Тут зібрано все, що описує предметну область «ФіксПоінт» і не змінюється
під час роботи: ролі працівників, типи пристроїв, статуси замовлення
та дозволені переходи між ними. Решта модулів беруть ці значення звідси,
щоб назви статусів і ролей не були розкидані по коду.
"""

from pathlib import Path

# --- Шляхи до файлів ---

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "service_center.db"
SCHEMA_PATH = BASE_DIR / "db" / "schema.sql"
SEED_PATH = BASE_DIR / "db" / "seed.sql"

# --- Ролі працівників ---

ROLE_ADMIN = "Адміністратор"
ROLE_RECEIVER = "Приймальник"
ROLE_MASTER = "Майстер"

ROLES = (ROLE_ADMIN, ROLE_RECEIVER, ROLE_MASTER)

# --- Типи пристроїв ---

DEVICE_TYPES = ("Смартфон", "Планшет", "Ноутбук", "Інше")

# --- Статуси замовлення ---

STATUS_ACCEPTED = "Прийнято"
STATUS_DIAGNOSTICS = "Діагностика"
STATUS_APPROVAL = "Погодження з клієнтом"
STATUS_WAITING_PART = "Очікує запчастину"
STATUS_IN_REPAIR = "В ремонті"
STATUS_READY = "Готово"
STATUS_REFUSED = "Відмова"
STATUS_ISSUED = "Видано"

# Порядок відповідає типовому шляху замовлення — так статуси показуються у фільтрах.
STATUSES = (
    STATUS_ACCEPTED,
    STATUS_DIAGNOSTICS,
    STATUS_APPROVAL,
    STATUS_WAITING_PART,
    STATUS_IN_REPAIR,
    STATUS_READY,
    STATUS_REFUSED,
    STATUS_ISSUED,
)

# Для кожного статусу — статуси, у які з нього можна перейти.
# «Видано» — кінцевий статус, з нього переходів немає.
ALLOWED_TRANSITIONS = {
    STATUS_ACCEPTED: (STATUS_DIAGNOSTICS,),
    STATUS_DIAGNOSTICS: (STATUS_APPROVAL, STATUS_WAITING_PART),
    STATUS_APPROVAL: (STATUS_IN_REPAIR, STATUS_REFUSED),
    STATUS_WAITING_PART: (STATUS_IN_REPAIR,),
    STATUS_IN_REPAIR: (STATUS_READY, STATUS_WAITING_PART, STATUS_REFUSED),
    STATUS_READY: (STATUS_ISSUED,),
    STATUS_REFUSED: (STATUS_ISSUED,),
    STATUS_ISSUED: (),
}
