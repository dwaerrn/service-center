"""Друк і збереження в PDF квитанції про прийом (кнопка «Квитанція» в картці замовлення).

Один QTextDocument з HTML-шаблону (ui/receipt_template.py) іде і на принтер, і в PDF —
QPrinter з форматом PdfFormat пише файл без жодних додаткових бібліотек.
"""

import sqlite3
from pathlib import Path

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QPageLayout, QPageSize, QTextDocument
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from services.client_service import get_device
from services.order_service import get_order
from ui.receipt_template import build_receipt_html


def build_document(conn: sqlite3.Connection, order_id: int) -> tuple[QTextDocument, str]:
    """Документ квитанції і номер замовлення (для назви файлу та заголовків)."""
    order = get_order(conn, order_id)
    device = get_device(conn, order.device_id)
    document = QTextDocument()
    document.setHtml(build_receipt_html(order, device))
    return document, order.order_number


def make_printer(output: QPrinter.OutputFormat = QPrinter.NativeFormat) -> QPrinter:
    """Принтер A4; ті самі налаштування і для паперу, і для PDF.

    Поля принтера нульові, бо QTextDocument.print_() сам додає поля 2 см з кожного боку —
    з власними полями принтера вони б склалися (вийшло ~35 мм замість ~20).
    """
    printer = QPrinter(QPrinter.HighResolution)
    printer.setOutputFormat(output)
    printer.setPageSize(QPageSize(QPageSize.A4))
    printer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Millimeter)
    return printer


def write_pdf(document: QTextDocument, path: str) -> None:
    """Записує документ у PDF-файл. Окремо від діалогів — щоб перевіряти без клацань."""
    printer = make_printer(QPrinter.PdfFormat)
    printer.setOutputFileName(path)
    document.print_(printer)


def print_receipt(conn: sqlite3.Connection, order_id: int, parent: QWidget) -> None:
    """Вікно попереднього перегляду: там видно квитанцію, звідти ж її друкують."""
    document, number = build_document(conn, order_id)
    # Окрема змінна обов'язкова: QPrinter — не QObject, діалог ним не володіє, і тимчасовий
    # об'єкт Python знищив би одразу — перегляд падав би з segfault.
    printer = make_printer()
    preview = QPrintPreviewDialog(printer, parent)
    preview.setWindowTitle(f"Квитанція {number}")
    preview.paintRequested.connect(document.print_)
    preview.exec()


def save_receipt_pdf(conn: sqlite3.Connection, order_id: int, parent: QWidget) -> None:
    """Запитує, куди зберегти (назва за замовчуванням — номер замовлення), і пише PDF."""
    document, number = build_document(conn, order_id)
    path, _ = QFileDialog.getSaveFileName(parent, "Зберегти квитанцію в PDF",
                                          str(Path.home() / f"{number}.pdf"), "PDF (*.pdf)")
    if not path:
        return
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    write_pdf(document, path)
    # QPrinter не повідомляє про помилку запису (немає прав, диск зайнятий) — перевіряємо файл.
    if not Path(path).is_file():
        QMessageBox.warning(parent, "Квитанція", "Не вдалося зберегти файл. Оберіть іншу папку.")
        return
    QMessageBox.information(parent, "Квитанція", f"Квитанцію збережено:\n{path}")
