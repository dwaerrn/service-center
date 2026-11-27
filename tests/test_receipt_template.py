"""Тести HTML-шаблону квитанції про прийом (ui/receipt_template.py) на демо-даних.

Шаблон не використовує Qt, тому перевіряється без запуску графічного інтерфейсу.

Тести розроблено з використанням технологій штучного інтелекту (Claude, Anthropic).
"""

from dataclasses import replace

import pytest

import config
from db.database import load_seed
from services.client_service import get_device
from services.order_service import get_order
from ui.receipt_template import (COST_AFTER_DIAGNOSTICS, NOT_SPECIFIED, TERMS,
                                 build_receipt_html, receipt_rows)


@pytest.fixture
def seeded(conn):
    """БД у пам'яті з демо-даними."""
    load_seed(conn)
    return conn


def order_and_device(conn, order_id: int):
    """Замовлення з демо-даних і його пристрій — те, що передає шаблону ui/receipt.py."""
    order = get_order(conn, order_id)
    return order, get_device(conn, order.device_id)


def test_receipt_contains_order_data(seeded):
    """SC-2026-0001 → номер, дата прийому, клієнт, телефон, пристрій, серійний номер,
    несправність, вартість і приймальник — у форматі інтерфейсу."""
    html = build_receipt_html(*order_and_device(seeded, 1))
    for expected in ["№ SC-2026-0001", "02.09.2026 11:05", "Шевченко Ірина Олександрівна",
                     "+38 (067) 123-45-01", "Смартфон: Apple iPhone 11", "F17ZK4XHN72J",
                     "Розбитий екран після падіння", "3 400,00 грн",
                     "Ткачук Оксана Петрівна"]:
        assert expected in html


def test_receipt_contains_service_details_and_terms(seeded):
    """Будь-яке замовлення → реквізити з config.py, усі умови ремонту, місця для підписів."""
    html = build_receipt_html(*order_and_device(seeded, 2))
    for expected in [config.SERVICE_NAME, config.SERVICE_ADDRESS, config.SERVICE_PHONE]:
        assert expected in html
    # Апостроф у «пред'явленні» екранується як &#x27; — порівнюємо вже екранований текст.
    assert all(term.replace("'", "&#x27;") in html for term in TERMS)
    assert html.count("____________________________") == 2


def test_rows_order_and_labels(seeded):
    """Рядки таблиці → сім полів у сталому порядку (клієнт першим, приймальник останнім)."""
    labels = [label for label, _ in receipt_rows(*order_and_device(seeded, 1))]
    assert labels == ["Клієнт", "Телефон", "Пристрій", "Серійний номер / IMEI",
                      "Заявлена несправність", "Орієнтовна вартість", "Прийняв"]


def test_cost_not_set(seeded):
    """SC-2026-0035 без орієнтовної вартості → «визначається після діагностики»."""
    rows = dict(receipt_rows(*order_and_device(seeded, 35)))
    assert rows["Орієнтовна вартість"] == COST_AFTER_DIAGNOSTICS


def test_serial_not_set(seeded):
    """SC-2026-0019 (колонка без серійного номера) → «не вказано»."""
    rows = dict(receipt_rows(*order_and_device(seeded, 19)))
    assert rows["Серійний номер / IMEI"] == NOT_SPECIFIED


def test_zero_cost_is_shown_as_sum(seeded):
    """Орієнтовна вартість 0 (безкоштовна діагностика) → «0,00 грн», а не «після діагностики»."""
    order, device = order_and_device(seeded, 1)
    rows = dict(receipt_rows(replace(order, estimated_cost=0.0), device))
    assert rows["Орієнтовна вартість"] == "0,00 грн"


def test_html_from_data_is_escaped(seeded):
    """Опис «<b>не вмикається</b> & гріється» → теги показуються як текст, а не застосовуються."""
    order, device = order_and_device(seeded, 1)
    order = replace(order, problem_description="<b>не вмикається</b> & гріється")
    html = build_receipt_html(order, device)
    assert "&lt;b&gt;не вмикається&lt;/b&gt; &amp; гріється" in html
    assert "<b>не вмикається</b>" not in html


@pytest.mark.parametrize("order_id", range(1, 40))
def test_every_seed_order_builds(seeded, order_id):
    """Кожне з 39 демо-замовлень → квитанція формується з його номером без помилок."""
    order, device = order_and_device(seeded, order_id)
    assert order.order_number in build_receipt_html(order, device)
