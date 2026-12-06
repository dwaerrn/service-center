"""Діалог додавання / редагування пристрою клієнта."""

import sqlite3

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLineEdit,
                               QMessageBox, QVBoxLayout)

from config import DEVICE_TYPES
from models.device import Device
from models.employee import Employee
from services.client_service import ClientError, add_device, update_device


class DeviceDialog(QDialog):
    """device=None — новий пристрій для client_id; інакше редагування. Результат — у self.device."""

    def __init__(self, conn: sqlite3.Connection, employee: Employee, client_id: int,
                 device: Device | None = None, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee = employee
        self.client_id = client_id
        self.device = device
        self.setWindowTitle("Редагування пристрою" if device else "Новий пристрій")
        self.setMinimumWidth(420)
        self._build_ui()
        if device:
            self._fill_fields(device)

    def _build_ui(self) -> None:
        self.type_combo = QComboBox()
        self.type_combo.addItems(DEVICE_TYPES)
        self.brand_edit = QLineEdit()
        self.brand_edit.setPlaceholderText("Samsung, Apple, Lenovo…")
        self.model_edit = QLineEdit()
        self.serial_edit = QLineEdit()
        self.serial_edit.setPlaceholderText("необов'язково")

        form = QFormLayout()
        form.addRow("Тип", self.type_combo)
        form.addRow("Виробник", self.brand_edit)
        form.addRow("Модель", self.model_edit)
        form.addRow("Серійний номер / IMEI", self.serial_edit)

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

    def _fill_fields(self, device: Device) -> None:
        self.type_combo.setCurrentText(device.type)
        self.brand_edit.setText(device.brand)
        self.model_edit.setText(device.model)
        self.serial_edit.setText(device.serial_number or "")

    def save(self) -> None:
        """Зберігає через сервіс; при помилці валідації діалог лишається відкритим."""
        fields = (self.type_combo.currentText(), self.brand_edit.text(),
                  self.model_edit.text(), self.serial_edit.text())
        try:
            if self.device:
                self.device = update_device(self.conn, self.device.id, *fields, self.employee)
            else:
                self.device = add_device(self.conn, self.client_id, *fields, self.employee)
        except ClientError as error:
            QMessageBox.warning(self, "Перевірте дані", str(error))
            return
        self.accept()
