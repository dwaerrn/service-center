"""Діалог клієнта: створення / редагування даних і керування його пристроями.

Пристрої пишуться в БД одразу з DeviceDialog, незалежно від кнопки «Зберегти»
цього діалогу, — тому секція пристроїв доступна лише для вже збереженого клієнта.
"""

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from models.client import Client
from models.employee import Employee
from services.client_service import (ClientError, add_client, get_client_devices,
                                     update_client)
from ui.dialogs.device_dialog import DeviceDialog
from ui.formatting import format_phone

DEVICE_COLUMNS = ["Тип", "Пристрій", "Серійний номер"]


class ClientDialog(QDialog):
    """client=None — новий клієнт; інакше редагування. Збережений клієнт — у self.client."""

    def __init__(self, conn: sqlite3.Connection, employee: Employee,
                 client: Client | None = None, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee = employee
        self.client = client
        self.devices = []
        self.setWindowTitle(f"Клієнт: {client.full_name}" if client else "Новий клієнт")
        self.setMinimumWidth(560)
        self._build_ui()
        if client:
            self._fill_fields(client)
            self.refresh_devices()

    def _build_ui(self) -> None:
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Прізвище Ім'я По батькові")
        self.phone_edit = QLineEdit()
        self.phone_edit.setPlaceholderText("+380XXXXXXXXX або 0XXXXXXXXX")
        self.email_edit = QLineEdit()
        self.email_edit.setPlaceholderText("необов'язково")

        form = QFormLayout()
        form.addRow("ПІБ", self.name_edit)
        form.addRow("Телефон", self.phone_edit)
        form.addRow("Email", self.email_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Зберегти")
        cancel = buttons.button(QDialogButtonBox.Cancel)
        cancel.setText("Скасувати")
        cancel.setObjectName("secondaryButton")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addSpacing(12)
        if self.client:
            layout.addLayout(self._build_devices_section())
        else:
            hint = QLabel("Пристрої можна додати після збереження клієнта (кнопка «Редагувати»).")
            hint.setObjectName("subtitle")
            hint.setWordWrap(True)
            layout.addWidget(hint)
        layout.addSpacing(8)
        layout.addWidget(buttons)

    def _build_devices_section(self) -> QVBoxLayout:
        self.devices_table = QTableWidget(0, len(DEVICE_COLUMNS))
        self.devices_table.setHorizontalHeaderLabels(DEVICE_COLUMNS)
        self.devices_table.verticalHeader().hide()
        self.devices_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.devices_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.devices_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.devices_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.devices_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.devices_table.setMinimumHeight(150)
        self.devices_table.doubleClicked.connect(self.edit_device)

        add_button = QPushButton("Додати пристрій")
        add_button.clicked.connect(self.add_device)
        edit_button = QPushButton("Редагувати пристрій")
        edit_button.setObjectName("secondaryButton")
        edit_button.clicked.connect(self.edit_device)

        header = QHBoxLayout()
        title = QLabel("Пристрої")
        title.setObjectName("userName")
        header.addWidget(title)
        header.addStretch()
        header.addWidget(add_button)
        header.addWidget(edit_button)

        section = QVBoxLayout()
        section.addLayout(header)
        section.addWidget(self.devices_table)
        return section

    def _fill_fields(self, client: Client) -> None:
        self.name_edit.setText(client.full_name)
        self.phone_edit.setText(format_phone(client.phone))
        self.email_edit.setText(client.email or "")

    def refresh_devices(self) -> None:
        self.devices = get_client_devices(self.conn, self.client.id)
        self.devices_table.setRowCount(len(self.devices))
        for row, device in enumerate(self.devices):
            for column, value in enumerate([device.type, device.title,
                                            device.serial_number or "—"]):
                self.devices_table.setItem(row, column, QTableWidgetItem(value))

    def add_device(self) -> None:
        if DeviceDialog(self.conn, self.employee, self.client.id, parent=self).exec():
            self.refresh_devices()

    def edit_device(self) -> None:
        row = self.devices_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Пристрої", "Оберіть пристрій у списку.")
            return
        if DeviceDialog(self.conn, self.employee, self.client.id, self.devices[row],
                        parent=self).exec():
            self.refresh_devices()

    def save(self) -> None:
        """Зберігає через сервіс; при помилці валідації діалог лишається відкритим."""
        fields = (self.name_edit.text(), self.phone_edit.text(), self.email_edit.text())
        try:
            if self.client:
                self.client = update_client(self.conn, self.client.id, *fields, self.employee)
            else:
                self.client = add_client(self.conn, *fields, self.employee)
        except ClientError as error:
            QMessageBox.warning(self, "Перевірте дані", str(error))
            return
        self.accept()
