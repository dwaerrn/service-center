-- Схема бази даних сервісного центру «ФіксПоінт».
--
-- Сім таблиць: працівники, клієнти, пристрої, замовлення, історія статусів,
-- запчастини та запчастини, використані в замовленнях.
-- Дати зберігаються як текст у форматі 'РРРР-ММ-ДД ГГ:ХХ:СС',
-- суми — як REAL (гривні з копійками).
-- Допустимі значення ролей, типів і статусів мають збігатися з config.py.
-- IF NOT EXISTS дозволяє безпечно виконувати скрипт при кожному запуску.

-- Працівники сервісного центру, які входять у програму.
CREATE TABLE IF NOT EXISTS employees (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT    NOT NULL,
    login         TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,             -- формат 'сіль$хеш'
    role          TEXT    NOT NULL
                  CHECK (role IN ('Адміністратор', 'Приймальник', 'Майстер')),
    is_active     INTEGER NOT NULL DEFAULT 1
                  CHECK (is_active IN (0, 1))   -- 0 — звільнений, вхід заборонено
);

-- Клієнти. Телефон унікальний: за ним клієнта шукають при прийомі.
CREATE TABLE IF NOT EXISTS clients (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name  TEXT NOT NULL,
    phone      TEXT NOT NULL UNIQUE,
    email      TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Пристрої клієнтів. В одного клієнта може бути кілька пристроїв.
CREATE TABLE IF NOT EXISTS devices (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id     INTEGER NOT NULL REFERENCES clients (id),
    type          TEXT    NOT NULL
                  CHECK (type IN ('Смартфон', 'Планшет', 'Ноутбук', 'Інше')),
    brand         TEXT    NOT NULL,
    model         TEXT    NOT NULL,
    serial_number TEXT
);

-- Замовлення на ремонт. Номер має формат SC-РРРР-NNNN.
CREATE TABLE IF NOT EXISTS orders (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    order_number        TEXT    NOT NULL UNIQUE,
    device_id           INTEGER NOT NULL REFERENCES devices (id),
    receiver_id         INTEGER NOT NULL REFERENCES employees (id),
    master_id           INTEGER REFERENCES employees (id),  -- NULL, поки майстра не призначено
    problem_description TEXT    NOT NULL,
    diagnosis           TEXT,
    status              TEXT    NOT NULL DEFAULT 'Прийнято'
                        CHECK (status IN ('Прийнято', 'Діагностика', 'Погодження з клієнтом',
                                          'Очікує запчастину', 'В ремонті', 'Готово',
                                          'Відмова', 'Видано')),
    estimated_cost      REAL    CHECK (estimated_cost >= 0),
    final_cost          REAL    CHECK (final_cost >= 0),
    created_at          TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    completed_at        TEXT,   -- момент переходу в «Готово» або «Відмова»
    issued_at           TEXT    -- момент видачі техніки клієнту
);

-- Історія змін статусу: хто, коли і з якого статусу в який перевів замовлення.
CREATE TABLE IF NOT EXISTS order_status_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id   INTEGER NOT NULL REFERENCES orders (id),
    old_status TEXT,             -- NULL для першого запису (створення замовлення)
    new_status TEXT    NOT NULL,
    changed_by INTEGER NOT NULL REFERENCES employees (id),
    changed_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    comment    TEXT
);

-- Склад запчастин.
CREATE TABLE IF NOT EXISTS parts (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    name              TEXT    NOT NULL UNIQUE,
    price             REAL    NOT NULL CHECK (price >= 0),
    quantity_in_stock INTEGER NOT NULL DEFAULT 0 CHECK (quantity_in_stock >= 0)
);

-- Запчастини, списані на замовлення. Ціна фіксується на момент списання,
-- щоб зміна ціни на складі не змінювала вартість уже виконаних ремонтів.
CREATE TABLE IF NOT EXISTS order_parts (
    order_id        INTEGER NOT NULL REFERENCES orders (id),
    part_id         INTEGER NOT NULL REFERENCES parts (id),
    quantity        INTEGER NOT NULL CHECK (quantity > 0),
    price_at_moment REAL    NOT NULL CHECK (price_at_moment >= 0),
    PRIMARY KEY (order_id, part_id)
);

-- Індекси для частих фільтрів у списку замовлень і звітах.
CREATE INDEX IF NOT EXISTS idx_orders_status     ON orders (status);
CREATE INDEX IF NOT EXISTS idx_orders_master     ON orders (master_id);
CREATE INDEX IF NOT EXISTS idx_orders_created_at ON orders (created_at);
CREATE INDEX IF NOT EXISTS idx_history_order     ON order_status_history (order_id);
