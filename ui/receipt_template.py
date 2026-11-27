"""HTML-шаблон квитанції про прийом техніки в ремонт.

Лише формування тексту: без Qt і без SQL, тому шаблон перевіряється звичайними тестами.
Дані замовлення й пристрою передає викликач (ui/receipt.py бере їх через сервіси).
HTML розрахований на QTextDocument — він розуміє лише частину HTML/CSS (таблиці,
атрибути border/cellpadding, прості inline-стилі), тому верстка — таблицями, без flex і класів.
"""

from html import escape

import config
from models.device import Device
from models.order import Order
from ui.formatting import format_datetime, format_money, format_phone

NOT_SPECIFIED = "не вказано"
COST_AFTER_DIAGNOSTICS = "визначається після діагностики"

TERMS = (
    "Вартість ремонту орієнтовна й уточнюється після діагностики; ремонт виконується "
    "лише після погодження вартості з клієнтом.",
    "Техніка видається при пред'явленні цієї квитанції.",
    "Сервісний центр не відповідає за дані на пристрої — збережіть їх заздалегідь.",
)


def build_receipt_html(order: Order, device: Device) -> str:
    """Повна квитанція для друку чи PDF: шапка, дані замовлення, умови, підписи."""
    return f"""
    <html><body style="font-size: 10pt;">
    {header_html()}
    <h2 align="center">Квитанція про прийом техніки в ремонт<br>
        № {escape(order.order_number)}</h2>
    <p align="center">від {format_datetime(order.created_at)}</p>
    {details_table_html(order, device)}
    {terms_html()}
    {signatures_html(order)}
    </body></html>"""


def header_html() -> str:
    """Реквізити сервісного центру з config.py."""
    return f"""
    <table width="100%" cellpadding="2"><tr>
      <td><span style="font-size: 16pt; font-weight: bold; color: #0f766e;">
          {escape(config.SERVICE_NAME)}</span><br>{escape(config.SERVICE_DESCRIPTION)}</td>
      <td align="right">{escape(config.SERVICE_ADDRESS)}<br>
          тел. {escape(config.SERVICE_PHONE)}</td>
    </tr></table>
    <hr>"""


def receipt_rows(order: Order, device: Device) -> list[tuple[str, str]]:
    """Пари «назва поля — значення» ще без екранування (його робить details_table_html)."""
    if order.estimated_cost is None:
        cost = COST_AFTER_DIAGNOSTICS
    else:
        cost = format_money(order.estimated_cost)
    return [
        ("Клієнт", order.client_name),
        ("Телефон", format_phone(order.client_phone)),
        ("Пристрій", f"{device.type}: {device.title}"),
        ("Серійний номер / IMEI", device.serial_number or NOT_SPECIFIED),
        ("Заявлена несправність", order.problem_description),
        ("Орієнтовна вартість", cost),
        ("Прийняв", order.receiver_name),
    ]


def details_table_html(order: Order, device: Device) -> str:
    """Таблиця даних замовлення. Усе з БД екранується: «<» у описі не зламає верстку."""
    rows = "".join(
        f'<tr><td width="35%" style="background-color: #f3f5f7;"><b>{escape(name)}</b></td>'
        f"<td>{escape(value)}</td></tr>"
        for name, value in receipt_rows(order, device))
    return f'<table width="100%" border="1" cellspacing="0" cellpadding="6">{rows}</table>'


def terms_html() -> str:
    """Умови ремонту — нумерованим списком під таблицею."""
    items = "".join(f"<li>{escape(term)}</li>" for term in TERMS)
    return f'<p><b>Умови ремонту</b></p><ol style="font-size: 9pt;">{items}</ol>'


def signatures_html(order: Order) -> str:
    """Місця для підписів: клієнт здав техніку, приймальник прийняв.

    ПІБ — під лінією, а не поруч: на аркуші A4 «лінія / ПІБ» не вміщується в пів ширини.
    """
    return f"""
    <br><table width="100%" cellpadding="4"><tr>
      <td width="50%">Техніку здав, з умовами згоден:<br><br>
          ____________________________<br>
          <span style="font-size: 8pt;">{escape(order.client_name)}</span></td>
      <td width="50%">Техніку прийняв:<br><br>
          ____________________________<br>
          <span style="font-size: 8pt;">{escape(order.receiver_name)}</span></td>
    </tr></table>"""
