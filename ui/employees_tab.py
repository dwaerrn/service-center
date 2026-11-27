"""Вкладка «Працівники» (лише адміністратор): облікові записи, ролі, вимкнення, паролі.

Вимкнені працівники лишаються в списку (сірим, унизу): на них посилаються замовлення,
а адміністратор може увімкнути запис знову.
"""

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import config
from models.employee import Employee
from services.employee_service import (EmployeeError, count_open_orders, get_employee,
                                       list_employees, set_active)
from ui.dialogs.employee_dialog import EmployeeDialog, PasswordDialog
from ui.styles import TEXT_MUTED

COLUMNS = ["ПІБ", "Логін", "Роль", "Стан", "Незавершених замовлень"]
COLUMN_NAME = 0
COLUMN_STATE = 3
COLUMN_OPEN = 4

TEXT_DISABLE = "Вимкнути"
TEXT_ENABLE = "Увімкнути"


class EmployeesTab(QWidget):
    def __init__(self, conn: sqlite3.Connection, employee: Employee, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee = employee
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        self.count_label = QLabel()
        self.count_label.setObjectName("subtitle")
        new_button = QPushButton("Новий працівник")
        new_button.clicked.connect(self.new_employee)
        edit_button = QPushButton("Редагувати")
        edit_button.setObjectName("secondaryButton")
        edit_button.clicked.connect(self.edit_employee)
        password_button = QPushButton("Скинути пароль")
        password_button.setObjectName("secondaryButton")
        password_button.clicked.connect(self.change_password)
        self.active_button = QPushButton(TEXT_DISABLE)
        self.active_button.setObjectName("secondaryButton")
        self.active_button.clicked.connect(self.toggle_active)

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.count_label)
        toolbar.addStretch()
        for button in (new_button, edit_button, password_button, self.active_button):
            toolbar.addWidget(button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addLayout(toolbar)
        layout.addWidget(self._build_table())

    def _build_table(self) -> QTableWidget:
        """Лише перегляд; подвійне клацання — редагування."""
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.doubleClicked.connect(self.edit_employee)
        self.table.itemSelectionChanged.connect(self._update_active_button)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COLUMN_NAME, QHeaderView.Stretch)
        return self.table

    def refresh(self) -> None:
        employees = list_employees(self.conn)
        self.table.setRowCount(len(employees))
        for row, employee in enumerate(employees):
            self._fill_row(row, employee)
        active = sum(employee.is_active for employee in employees)
        self.count_label.setText(f"Активних: {active} з {len(employees)}")
        self._update_active_button()

    def _fill_row(self, row: int, employee: Employee) -> None:
        """id працівника — в UserRole першої клітинки; вимкнені — сірим текстом."""
        if employee.role == config.ROLE_MASTER:
            open_orders = str(count_open_orders(self.conn, employee.id))
        else:
            open_orders = "—"
        state = "Активний" if employee.is_active else "Вимкнено"
        values = [employee.full_name, employee.login, employee.role, state, open_orders]
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            if not employee.is_active:
                item.setForeground(QColor(TEXT_MUTED))
            self.table.setItem(row, column, item)
        self.table.item(row, COLUMN_NAME).setData(Qt.UserRole, employee.id)
        self.table.item(row, COLUMN_STATE).setTextAlignment(Qt.AlignCenter)
        self.table.item(row, COLUMN_OPEN).setTextAlignment(Qt.AlignCenter)

    def selected_employee(self) -> Employee | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        return get_employee(self.conn, self.table.item(row, COLUMN_NAME).data(Qt.UserRole))

    def select_employee(self, employee_id: int) -> None:
        for row in range(self.table.rowCount()):
            if self.table.item(row, COLUMN_NAME).data(Qt.UserRole) == employee_id:
                self.table.selectRow(row)
                return

    def _require_selection(self) -> Employee | None:
        employee = self.selected_employee()
        if employee is None:
            QMessageBox.information(self, "Працівники", "Оберіть працівника у списку.")
        return employee

    def _update_active_button(self) -> None:
        """Одна кнопка на обидві дії: підпис залежить від стану виділеного працівника."""
        employee = self.selected_employee()
        is_inactive = employee is not None and not employee.is_active
        self.active_button.setText(TEXT_ENABLE if is_inactive else TEXT_DISABLE)

    def new_employee(self) -> None:
        dialog = EmployeeDialog(self.conn, self.employee, parent=self)
        if dialog.exec():
            self.refresh()
            self.select_employee(dialog.employee.id)

    def edit_employee(self) -> None:
        employee = self._require_selection()
        if employee and EmployeeDialog(self.conn, self.employee, employee, parent=self).exec():
            self.refresh()
            self.select_employee(employee.id)

    def change_password(self) -> None:
        employee = self._require_selection()
        if employee and PasswordDialog(self.conn, self.employee, employee, parent=self).exec():
            QMessageBox.information(self, "Працівники",
                                    f"Пароль для «{employee.login}» змінено.")

    def toggle_active(self) -> None:
        """Вимкнення — з підтвердженням; увімкнення — одразу (дію легко скасувати)."""
        employee = self._require_selection()
        if employee is None:
            return
        if employee.is_active:
            answer = QMessageBox.question(
                self, "Вимкнути працівника",
                f"Вимкнути обліковий запис «{employee.full_name}»?\n"
                "Працівник не зможе увійти в програму, доки запис не увімкнуть знову.")
            if answer != QMessageBox.Yes:
                return
        try:
            set_active(self.conn, employee.id, not employee.is_active, self.employee)
        except EmployeeError as error:
            QMessageBox.warning(self, "Дію не виконано", str(error))
            return
        self.refresh()
        self.select_employee(employee.id)
