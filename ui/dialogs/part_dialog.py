"""Діалог додавання / редагування запчастини (лише для адміністратора).

Початкова кількість вводиться тільки для нової позиції: далі залишок змінюється
надходженням і списанням на замовлення (див. part_service).
"""

import sqlite3

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLineEdit, QMessageBox,
                               QSpinBox, QVBoxLayout)

from models.employee import Employee
from models.part import Part
from services.part_service import PartError, add_part, update_part
from ui.formatting import money_to_text, parse_money


class PartDialog(QDialog):
    """part=None — нова запчастина; інакше редагування. Результат — у self.part."""

    def __init__(self, conn: sqlite3.Connection, employee: Employee, part: Part | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee = employee
        self.part = part
        self.setWindowTitle("Редагування запчастини" if part else "Нова запчастина")
        self.setMinimumWidth(460)
        self._build_ui()
        if part:
            self.name_edit.setText(part.name)
            self.price_edit.setText(money_to_text(part.price))

    def _build_ui(self) -> None:
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Напр. «Акумулятор iPhone 12»")
        self.price_edit = QLineEdit()
        self.price_edit.setPlaceholderText("грн")
        self.quantity_spin = QSpinBox()
        self.quantity_spin.setRange(0, 9999)
        self.quantity_spin.setSuffix(" шт.")

        form = QFormLayout()
        form.addRow("Назва", self.name_edit)
        form.addRow("Ціна", self.price_edit)
        if not self.part:
            form.addRow("Початковий залишок", self.quantity_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Зберегти")
        cancel = buttons.button(QDialogButtonBox.Cancel)
        cancel.setText("Скасувати")
        cancel.setObjectName("secondaryButton")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addSpacing(8)
        layout.addWidget(buttons)

    def save(self) -> None:
        """Зберігає через сервіс; при помилці діалог лишається відкритим."""
        try:
            price = parse_money(self.price_edit.text())
        except ValueError:
            QMessageBox.warning(self, "Перевірте дані", "Ціна має бути числом, напр. 850")
            return
        try:
            if self.part:
                self.part = update_part(self.conn, self.part.id, self.name_edit.text(), price,
                                        self.employee)
            else:
                self.part = add_part(self.conn, self.name_edit.text(), price,
                                     self.quantity_spin.value(), self.employee)
        except PartError as error:
            QMessageBox.warning(self, "Перевірте дані", str(error))
            return
        self.accept()
