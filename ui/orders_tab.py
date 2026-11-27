"""Вкладка «Замовлення»: фільтри (номер, статус, майстер, період), таблиця, нове замовлення.

Майстер бачить лише свої замовлення: фільтр майстра для нього прихований, а в
get_orders() завжди йде його id.
"""

import sqlite3

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import config
from models.employee import Employee
from models.order import Order
from services.order_service import get_masters, get_orders
from ui.dialogs.new_order_dialog import NewOrderDialog
from ui.dialogs.order_dialog import OrderDialog
from ui.formatting import format_date, format_money, short_name
from ui.styles import STATUS_COLORS, TEXT_MUTED

COLUMNS = ["Номер", "Прийнято", "Клієнт", "Пристрій", "Несправність", "Майстер", "Статус",
           "Вартість"]
COLUMN_NUMBER = 0
COLUMN_CLIENT = 2
COLUMN_DEVICE = 3
COLUMN_PROBLEM = 4
COLUMN_MASTER = 5
COLUMN_STATUS = 6
COLUMN_COST = 7

ALL_STATUSES = "Усі статуси"
ALL_MASTERS = "Усі майстри"
NO_MASTER = "не призначено"


class OrdersTab(QWidget):
    def __init__(self, conn: sqlite3.Connection, employee: Employee, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee = employee
        self.is_master = employee.role == config.ROLE_MASTER
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.addLayout(self._build_toolbar())
        layout.addLayout(self._build_filters())
        layout.addWidget(self._build_table())

    def _build_toolbar(self) -> QHBoxLayout:
        """Приймати техніку може приймальник і адміністратор — майстру кнопки не показуємо."""
        toolbar = QHBoxLayout()
        if self.employee.role in (config.ROLE_RECEIVER, config.ROLE_ADMIN):
            new_button = QPushButton("Нове замовлення")
            new_button.clicked.connect(self.new_order)
            toolbar.addWidget(new_button)
        open_button = QPushButton("Відкрити картку")
        open_button.setObjectName("secondaryButton")
        open_button.clicked.connect(self.open_order)
        toolbar.addWidget(open_button)
        toolbar.addStretch()
        self.count_label = QLabel()
        self.count_label.setObjectName("subtitle")
        toolbar.addWidget(self.count_label)
        return toolbar

    def _build_filters(self) -> QHBoxLayout:
        """Будь-яка зміна фільтра одразу перезапитує список."""
        self.number_edit = QLineEdit()
        self.number_edit.setPlaceholderText("Пошук за номером")
        self.number_edit.setClearButtonEnabled(True)
        self.number_edit.textChanged.connect(self.refresh)

        self.status_combo = QComboBox()
        self.status_combo.addItem(ALL_STATUSES, None)
        for status in config.STATUSES:
            self.status_combo.addItem(status, status)
        self.status_combo.currentIndexChanged.connect(self.refresh)

        # Комбобокс створюється й для майстра (refresh() читає його), але не показується.
        self.master_combo = QComboBox()
        self.master_combo.addItem(ALL_MASTERS, None)
        for master in get_masters(self.conn):
            self.master_combo.addItem(master.full_name, master.id)
        self.master_combo.currentIndexChanged.connect(self.refresh)

        filters = QHBoxLayout()
        filters.addWidget(self.number_edit, stretch=1)
        filters.addWidget(self.status_combo)
        if not self.is_master:
            filters.addWidget(self.master_combo)
        filters.addSpacing(12)
        filters.addLayout(self._build_period())
        return filters

    def _build_period(self) -> QHBoxLayout:
        """Період вимкнений за замовчуванням; увімкнений — з 1-го числа місяця по сьогодні."""
        today = QDate.currentDate()
        self.period_check = QCheckBox("Період з")
        self.date_from = self._date_edit(QDate(today.year(), today.month(), 1))
        self.date_to = self._date_edit(today)
        self.date_from.setEnabled(False)
        self.date_to.setEnabled(False)
        self.period_check.toggled.connect(self._on_period_toggled)

        period = QHBoxLayout()
        period.addWidget(self.period_check)
        period.addWidget(self.date_from)
        period.addWidget(QLabel("по"))
        period.addWidget(self.date_to)
        return period

    def _date_edit(self, date: QDate) -> QDateEdit:
        edit = QDateEdit(date)
        edit.setCalendarPopup(True)
        edit.setDisplayFormat("dd.MM.yyyy")
        edit.dateChanged.connect(self.refresh)
        return edit

    def _on_period_toggled(self, checked: bool) -> None:
        self.date_from.setEnabled(checked)
        self.date_to.setEnabled(checked)
        self.refresh()

    def _build_table(self) -> QTableWidget:
        """Лише перегляд: виділення рядком, без редагування в клітинках."""
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setWordWrap(False)
        self.table.doubleClicked.connect(self.open_order)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        # Довгі тексти ділять вільне місце порівну й обрізаються «…» (повністю — у підказці):
        # якби й вони підлаштовувались під вміст, при 1100 px «Статус» і «Вартість» ховались
        # за горизонтальною прокруткою.
        for column in (COLUMN_CLIENT, COLUMN_DEVICE, COLUMN_PROBLEM):
            header.setSectionResizeMode(column, QHeaderView.Stretch)
        # Майстру колонка «Майстер» нічого не дає: у його списку там скрізь він сам.
        self.table.setColumnHidden(COLUMN_MASTER, self.is_master)
        return self.table

    def refresh(self) -> None:
        orders = get_orders(self.conn, **self._filter_values())
        self.table.setRowCount(len(orders))
        for row, order in enumerate(orders):
            self._fill_row(row, order)
        self.count_label.setText(f"Знайдено: {len(orders)}")

    def _filter_values(self) -> dict:
        """Значення фільтрів у вигляді аргументів get_orders()."""
        values = {
            "number": self.number_edit.text(),
            "status": self.status_combo.currentData(),
            "master_id": self.employee.id if self.is_master else self.master_combo.currentData(),
        }
        if self.period_check.isChecked():
            values["date_from"] = self.date_from.date().toString("yyyy-MM-dd")
            values["date_to"] = self.date_to.date().toString("yyyy-MM-dd")
        return values

    def _fill_row(self, row: int, order: Order) -> None:
        """id замовлення зберігається в UserRole першої клітинки рядка."""
        master = short_name(order.master_name) if order.master_name else NO_MASTER
        values = [order.order_number, format_date(order.created_at), order.client_name,
                  order.device_title, order.problem_description,
                  master, order.status, self._cost_text(order)]
        for column, value in enumerate(values):
            self.table.setItem(row, column, QTableWidgetItem(value))
        self.table.item(row, COLUMN_NUMBER).setData(Qt.UserRole, order.id)
        # Підказки — для тексту, який у вузькому вікні обрізається або скорочується.
        self.table.item(row, COLUMN_CLIENT).setToolTip(order.client_name)
        self.table.item(row, COLUMN_DEVICE).setToolTip(order.device_title)
        self.table.item(row, COLUMN_PROBLEM).setToolTip(order.problem_description)
        if order.master_id is None:
            self.table.item(row, COLUMN_MASTER).setForeground(QColor(TEXT_MUTED))
        else:
            self.table.item(row, COLUMN_MASTER).setToolTip(order.master_name)
        self.table.item(row, COLUMN_COST).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        status_item = self.table.item(row, COLUMN_STATUS)
        status_item.setBackground(QColor(STATUS_COLORS[order.status]))
        status_item.setTextAlignment(Qt.AlignCenter)

    @staticmethod
    def _cost_text(order: Order) -> str:
        """Остаточна вартість, а поки її немає — орієнтовна зі знаком «≈».

        Після відмови (і видачі після відмови) орієнтовна сума вже нічого не означає —
        ремонту не було, тож клітинка лишається порожньою.
        """
        if order.final_cost is not None:
            return format_money(order.final_cost)
        if order.status in (config.STATUS_REFUSED, config.STATUS_ISSUED):
            return ""
        if order.estimated_cost is not None:
            return "≈ " + format_money(order.estimated_cost)
        return ""

    def selected_order_id(self) -> int | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        return self.table.item(row, COLUMN_NUMBER).data(Qt.UserRole)

    def select_order(self, order_id: int) -> None:
        """Виділяє рядок замовлення, якщо воно є серед результатів поточних фільтрів."""
        for row in range(self.table.rowCount()):
            if self.table.item(row, COLUMN_NUMBER).data(Qt.UserRole) == order_id:
                self.table.selectRow(row)
                return

    def new_order(self) -> None:
        dialog = NewOrderDialog(self.conn, self.employee, parent=self)
        if dialog.exec():
            self.refresh()
            self.select_order(dialog.order.id)

    def open_order(self) -> None:
        order_id = self.selected_order_id()
        if order_id is None:
            QMessageBox.information(self, "Замовлення", "Оберіть замовлення у списку.")
            return
        OrderDialog(self.conn, order_id, self.employee, parent=self).exec()
        # Картка зберігає кожну дію одразу — список оновлюємо після будь-якого закриття.
        self.refresh()
        self.select_order(order_id)
