"""Вкладка «Клієнти»: живий пошук, таблиця клієнтів, створення й редагування.

Пошук перезапитує БД на кожну зміну тексту — для сотень клієнтів це миттєво,
debounce не потрібен.
"""

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from models.client import Client
from models.employee import Employee
from services.client_service import get_client, search_clients
from ui.dialogs.client_dialog import ClientDialog
from ui.formatting import format_date, format_phone

COLUMNS = ["ПІБ", "Телефон", "Email", "Пристроїв", "Замовлень", "Зареєстровано"]
COLUMN_NAME = 0
CENTERED_COLUMNS = (3, 4)  # лічильники пристроїв і замовлень


class ClientsTab(QWidget):
    def __init__(self, conn: sqlite3.Connection, employee: Employee, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee = employee
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Пошук за ПІБ або телефоном")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.refresh)
        self.count_label = QLabel()
        self.count_label.setObjectName("subtitle")
        new_button = QPushButton("Новий клієнт")
        new_button.clicked.connect(self.new_client)
        edit_button = QPushButton("Редагувати")
        edit_button.setObjectName("secondaryButton")
        edit_button.clicked.connect(self.edit_client)

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.search_edit, stretch=1)
        toolbar.addWidget(self.count_label)
        toolbar.addSpacing(12)
        toolbar.addWidget(new_button)
        toolbar.addWidget(edit_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addLayout(toolbar)
        layout.addWidget(self._build_table())

    def _build_table(self) -> QTableWidget:
        """Лише перегляд: виділення рядком, без редагування в клітинках."""
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.doubleClicked.connect(self.edit_client)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COLUMN_NAME, QHeaderView.Stretch)
        return self.table

    def refresh(self) -> None:
        clients = search_clients(self.conn, self.search_edit.text())
        self.table.setRowCount(len(clients))
        for row, client in enumerate(clients):
            self._fill_row(row, client)
        self.count_label.setText(f"Знайдено: {len(clients)}")

    def _fill_row(self, row: int, client: Client) -> None:
        """id клієнта зберігається в UserRole першої клітинки рядка."""
        values = [client.full_name, format_phone(client.phone), client.email or "",
                  str(client.device_count), str(client.order_count),
                  format_date(client.created_at)]
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            if column in CENTERED_COLUMNS:
                item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, column, item)
        self.table.item(row, COLUMN_NAME).setData(Qt.UserRole, client.id)

    def selected_client_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        return self.table.item(row, COLUMN_NAME).data(Qt.UserRole)

    def select_client(self, client_id: int) -> None:
        """Виділяє рядок клієнта, якщо він є серед результатів поточного пошуку."""
        for row in range(self.table.rowCount()):
            if self.table.item(row, COLUMN_NAME).data(Qt.UserRole) == client_id:
                self.table.selectRow(row)
                return

    def new_client(self) -> None:
        dialog = ClientDialog(self.conn, self.employee, parent=self)
        if dialog.exec():
            # Скидаємо пошук, інакше новий клієнт може не потрапити у відфільтрований список.
            self.search_edit.clear()
            self.refresh()
            self.select_client(dialog.client.id)

    def edit_client(self) -> None:
        client_id = self.selected_client_id()
        if client_id is None:
            QMessageBox.information(self, "Клієнти", "Оберіть клієнта у списку.")
            return
        ClientDialog(self.conn, self.employee, get_client(self.conn, client_id), parent=self).exec()
        # Оновлюємо навіть після «Скасувати»: пристрої в діалозі зберігаються одразу.
        self.refresh()
        self.select_client(client_id)
