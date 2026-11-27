"""Шляхи до файлів, довідники предметної області (ролі, типи пристроїв, статуси, переходи)
і реквізити сервісного центру для квитанції.

Рядкові значення ролей і статусів у коді брати лише звідси. Ті самі переліки продубльовано
в CHECK-обмеженнях schema.sql — при зміні оновлювати обидва місця
(розбіжність ловить test_schema_values_match_config).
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

# Порядок = типовий шлях замовлення; у такому порядку статуси йдуть у фільтрах.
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

# Єдине джерело правил зміни статусу (перевіряє order_service). «Видано» — кінцевий.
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

# --- Склад запчастин ---

# Залишок від 1 до цього числа — «мало» (жовтий у вкладці), 0 — «немає» (червоний).
LOW_STOCK_THRESHOLD = 2

# --- Реквізити сервісного центру (шапка квитанції; вигадані) ---

SERVICE_NAME = "ФіксПоінт"
SERVICE_DESCRIPTION = "Сервісний центр ремонту смартфонів, планшетів і ноутбуків"
SERVICE_ADDRESS = "м. Рівне, вул. Студентська, 14"
SERVICE_PHONE = "+38 (067) 067-67-67"
