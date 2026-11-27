"""Вкладка «Запчастини»: залишки на складі з підсвіткою тих, що закінчуються.

Адміністратор керує складом (нова позиція, редагування, надходження); майстер лише
переглядає залишки — кнопок змін у нього немає, а сервіс однаково перевіряє роль.
"""

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import config
from models.employee import Employee
from models.part import Part
from services.part_service import PartError, get_part, receive_stock, search_parts
from ui.dialogs.part_dialog import PartDialog
from ui.formatting import format_money
from ui.styles import STOCK_EMPTY_COLOR, STOCK_LOW_COLOR

COLUMNS = ["Назва", "Ціна", "Залишок"]
COLUMN_NAME = 0
COLUMN_PRICE = 1
COLUMN_STOCK = 2


class PartsTab(QWidget):
    def __init__(self, conn: sqlite3.Connection, employee: Employee, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee = employee
        self.is_admin = employee.role == config.ROLE_ADMIN
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Пошук за назвою")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.refresh)
        self.low_check = QCheckBox(f"Лише ті, що закінчуються (≤ {config.LOW_STOCK_THRESHOLD} шт.)")
        self.low_check.toggled.connect(self.refresh)
        self.count_label = QLabel()
        self.count_label.setObjectName("subtitle")

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.search_edit, stretch=1)
        toolbar.addWidget(self.low_check)
        toolbar.addSpacing(12)
        toolbar.addWidget(self.count_label)
        if self.is_admin:
            toolbar.addSpacing(12)
            self._add_admin_buttons(toolbar)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addLayout(toolbar)
        layout.addWidget(self._build_table())

    def _add_admin_buttons(self, toolbar: QHBoxLayout) -> None:
        new_button = QPushButton("Нова запчастина")
        new_button.clicked.connect(self.new_part)
        edit_button = QPushButton("Редагувати")
        edit_button.setObjectName("secondaryButton")
        edit_button.clicked.connect(self.edit_part)
        receive_button = QPushButton("Надходження")
        receive_button.setObjectName("secondaryButton")
        receive_button.clicked.connect(self.receive)
        toolbar.addWidget(new_button)
        toolbar.addWidget(edit_button)
        toolbar.addWidget(receive_button)

    def _build_table(self) -> QTableWidget:
        """Лише перегляд; подвійне клацання — редагування (для адміністратора)."""
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        if self.is_admin:
            self.table.doubleClicked.connect(self.edit_part)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COLUMN_NAME, QHeaderView.Stretch)
        return self.table

    def refresh(self) -> None:
        parts = search_parts(self.conn, self.search_edit.text(), self.low_check.isChecked())
        self.table.setRowCount(len(parts))
        for row, part in enumerate(parts):
            self._fill_row(row, part)
        self.count_label.setText(f"Позицій: {len(parts)}")

    def _fill_row(self, row: int, part: Part) -> None:
        """id запчастини зберігається в UserRole першої клітинки рядка."""
        values = [part.name, format_money(part.price), f"{part.quantity_in_stock} шт."]
        for column, value in enumerate(values):
            self.table.setItem(row, column, QTableWidgetItem(value))
        self.table.item(row, COLUMN_NAME).setData(Qt.UserRole, part.id)
        self.table.item(row, COLUMN_PRICE).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        stock_item = self.table.item(row, COLUMN_STOCK)
        stock_item.setTextAlignment(Qt.AlignCenter)
        if part.quantity_in_stock == 0:
            stock_item.setBackground(QColor(STOCK_EMPTY_COLOR))
        elif part.is_low:
            stock_item.setBackground(QColor(STOCK_LOW_COLOR))

    def selected_part_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        return self.table.item(row, COLUMN_NAME).data(Qt.UserRole)

    def select_part(self, part_id: int) -> None:
        """Виділяє рядок запчастини, якщо вона є серед результатів поточного пошуку."""
        for row in range(self.table.rowCount()):
            if self.table.item(row, COLUMN_NAME).data(Qt.UserRole) == part_id:
                self.table.selectRow(row)
                return

    def _require_selection(self) -> int | None:
        part_id = self.selected_part_id()
        if part_id is None:
            QMessageBox.information(self, "Запчастини", "Оберіть запчастину у списку.")
        return part_id

    def new_part(self) -> None:
        dialog = PartDialog(self.conn, self.employee, parent=self)
        if dialog.exec():
            # Скидаємо фільтри, інакше нова позиція може не потрапити у список.
            self.search_edit.clear()
            self.low_check.setChecked(False)
            self.refresh()
            self.select_part(dialog.part.id)

    def edit_part(self) -> None:
        part_id = self._require_selection()
        if part_id is None:
            return
        if PartDialog(self.conn, self.employee, get_part(self.conn, part_id), parent=self).exec():
            self.refresh()
            self.select_part(part_id)

    def receive(self) -> None:
        """Надходження: кількість — через стандартний QInputDialog, окремий діалог не потрібен."""
        part_id = self._require_selection()
        if part_id is None:
            return
        part = get_part(self.conn, part_id)
        quantity, ok = QInputDialog.getInt(
            self, "Надходження", f"{part.name}\nЗараз на складі: {part.quantity_in_stock} шт.\n\n"
                                 "Скільки штук надійшло?", 1, 1, 9999)
        if not ok:
            return
        try:
            receive_stock(self.conn, part_id, quantity, self.employee)
        except PartError as error:
            QMessageBox.warning(self, "Дію не виконано", str(error))
            return
        self.refresh()
        self.select_part(part_id)
