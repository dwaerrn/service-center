"""Вкладка «Клієнти»: пошук і список клієнтів сервісного центру.

Список оновлюється під час введення в поле пошуку. Дані бере сервіс
client_service; вкладка лише відображає результат у таблиці.
"""

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from models.client import Client
from services.client_service import search_clients
from ui.formatting import format_date, format_phone

COLUMNS = ["ПІБ", "Телефон", "Email", "Пристроїв", "Замовлень", "Зареєстровано"]
COLUMN_NAME = 0
CENTERED_COLUMNS = (3, 4)  # лічильники пристроїв і замовлень


class ClientsTab(QWidget):
    """Пошук і таблиця клієнтів."""

    def __init__(self, conn: sqlite3.Connection, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        """Створює поле пошуку, лічильник і таблицю."""
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Пошук за ПІБ або телефоном")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.refresh)
        self.count_label = QLabel()
        self.count_label.setObjectName("subtitle")

        self.toolbar = QHBoxLayout()
        self.toolbar.addWidget(self.search_edit, stretch=1)
        self.toolbar.addWidget(self.count_label)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addLayout(self.toolbar)
        layout.addWidget(self._build_table())

    def _build_table(self) -> QTableWidget:
        """Таблиця лише для перегляду: виділяється весь рядок, редагування в клітинках вимкнено."""
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COLUMN_NAME, QHeaderView.Stretch)
        return self.table

    def refresh(self) -> None:
        """Заново виконує пошук за текстом із поля і заповнює таблицю."""
        clients = search_clients(self.conn, self.search_edit.text())
        self.table.setRowCount(len(clients))
        for row, client in enumerate(clients):
            self._fill_row(row, client)
        self.count_label.setText(f"Знайдено: {len(clients)}")

    def _fill_row(self, row: int, client: Client) -> None:
        """Записує дані клієнта в рядок таблиці; id клієнта зберігається в першій клітинці."""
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
        """Повертає id клієнта у виділеному рядку або None, якщо нічого не виділено."""
        row = self.table.currentRow()
        if row < 0:
            return None
        return self.table.item(row, COLUMN_NAME).data(Qt.UserRole)
