"""Діалог прийому техніки: клієнт → пристрій → опис несправності → майстер.

Нового клієнта чи пристрій можна додати, не виходячи з діалогу: вони зберігаються
в БД одразу (через ClientDialog / DeviceDialog), навіть якщо замовлення потім скасувати.
"""

import sqlite3

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout)

from models.employee import Employee
from services.client_service import get_client_devices, search_clients
from services.order_service import OrderError, create_order, get_masters
from ui.dialogs.client_dialog import ClientDialog
from ui.dialogs.device_dialog import DeviceDialog
from ui.formatting import format_phone, parse_money

NO_MASTER = "Не призначати зараз"


class NewOrderDialog(QDialog):
    """Створене замовлення після «Прийняти» — у self.order."""

    def __init__(self, conn: sqlite3.Connection, receiver: Employee, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.receiver = receiver
        self.order = None
        self.setWindowTitle("Нове замовлення")
        self.setMinimumWidth(680)
        self._build_ui()
        self.refresh_clients()

    def _build_ui(self) -> None:
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Пошук клієнта за ПІБ або телефоном")
        self.search_edit.setClearButtonEnabled(True)
        # lambda: сигнал передає текст/індекс, який інакше потрапив би в select_id.
        self.search_edit.textChanged.connect(lambda: self.refresh_clients())
        self.client_combo = QComboBox()
        self.client_combo.currentIndexChanged.connect(lambda: self.refresh_devices())
        self.device_combo = QComboBox()
        self.problem_edit = QPlainTextEdit()
        self.problem_edit.setPlaceholderText("Що не працює, за яких умов, зовнішні пошкодження")
        self.problem_edit.setFixedHeight(90)
        self.master_combo = QComboBox()
        self.master_combo.addItem(NO_MASTER, None)
        for master in get_masters(self.conn):
            self.master_combo.addItem(master.full_name, master.id)
        self.cost_edit = QLineEdit()
        self.cost_edit.setPlaceholderText("необов'язково, грн")

        form = QFormLayout()
        form.addRow("Клієнт", self.search_edit)
        form.addRow("", self._with_button(self.client_combo, "Новий клієнт", self.new_client))
        form.addRow("Пристрій", self._with_button(self.device_combo, "Новий пристрій",
                                                  self.new_device))
        form.addRow("Несправність", self.problem_edit)
        form.addRow("Майстер", self.master_combo)
        form.addRow("Орієнтовна вартість", self.cost_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText("Прийняти в ремонт")
        cancel = buttons.button(QDialogButtonBox.Cancel)
        cancel.setText("Скасувати")
        cancel.setObjectName("secondaryButton")
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addSpacing(8)
        layout.addWidget(buttons)

    @staticmethod
    def _with_button(combo: QComboBox, text: str, handler) -> QHBoxLayout:
        """Рядок «список + кнопка додавання» для клієнта й пристрою."""
        button = QPushButton(text)
        button.setObjectName("secondaryButton")
        button.clicked.connect(handler)
        row = QHBoxLayout()
        row.addWidget(combo, stretch=1)
        row.addWidget(button)
        return row

    def refresh_clients(self, select_id: int | None = None) -> None:
        """select_id — виділити цього клієнта (щойно доданого), інакше першого в списку."""
        self.client_combo.clear()
        for client in search_clients(self.conn, self.search_edit.text()):
            self.client_combo.addItem(f"{client.full_name}  ·  {format_phone(client.phone)}",
                                      client.id)
        if select_id is not None:
            self.client_combo.setCurrentIndex(self.client_combo.findData(select_id))

    def refresh_devices(self, select_id: int | None = None) -> None:
        self.device_combo.clear()
        client_id = self.client_combo.currentData()
        if client_id is None:
            return
        for device in get_client_devices(self.conn, client_id):
            self.device_combo.addItem(f"{device.type}: {device.title}", device.id)
        if select_id is not None:
            self.device_combo.setCurrentIndex(self.device_combo.findData(select_id))

    def new_client(self) -> None:
        dialog = ClientDialog(self.conn, self.receiver, parent=self)
        if dialog.exec():
            # Пошук скидаємо, інакше новий клієнт може не потрапити у список.
            self.search_edit.blockSignals(True)
            self.search_edit.clear()
            self.search_edit.blockSignals(False)
            self.refresh_clients(select_id=dialog.client.id)

    def new_device(self) -> None:
        client_id = self.client_combo.currentData()
        if client_id is None:
            QMessageBox.information(self, "Новий пристрій", "Спершу оберіть клієнта.")
            return
        dialog = DeviceDialog(self.conn, self.receiver, client_id, parent=self)
        if dialog.exec():
            self.refresh_devices(select_id=dialog.device.id)

    def save(self) -> None:
        """Створює замовлення через сервіс; при помилці діалог лишається відкритим."""
        try:
            cost = parse_money(self.cost_edit.text())
        except ValueError:
            QMessageBox.warning(self, "Перевірте дані", "Вартість має бути числом, напр. 1200")
            return
        if self.device_combo.currentData() is None:
            QMessageBox.warning(self, "Перевірте дані", "Оберіть клієнта і пристрій")
            return
        try:
            self.order = create_order(self.conn, self.device_combo.currentData(), self.receiver,
                                      self.problem_edit.toPlainText(),
                                      self.master_combo.currentData(), cost)
        except OrderError as error:
            QMessageBox.warning(self, "Перевірте дані", str(error))
            return
        self.accept()
