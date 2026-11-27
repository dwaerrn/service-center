"""Блок «Запчастини» в картці замовлення: що списано, на яку суму, списання й повернення.

Винесено з order_dialog.py в окремий віджет, щоб картка не розросталася: блок сам
перечитує свої дані в refresh(order) і з рештою картки не взаємодіє.
"""

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QHeaderView,
                               QLabel, QMessageBox, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from config import STATUS_IN_REPAIR
from models.employee import Employee
from models.order import Order
from services.order_service import can_edit_repair_info
from services.part_service import (PartError, get_order_parts, return_part, search_parts,
                                   use_part)
from ui.formatting import format_money

COLUMNS = ["Запчастина", "К-сть", "Ціна", "Сума"]
COLUMN_NAME = 0


class OrderPartsCard(QFrame):
    def __init__(self, conn: sqlite3.Connection, employee: Employee, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee = employee
        self.order = None
        self.stock_by_part = {}  # id → залишок для запчастин у списку; обмежує кількість
        self.setObjectName("card")
        self._build_ui()

    def _build_ui(self) -> None:
        caption = QLabel("Запчастини")
        caption.setObjectName("userName")
        self.total_label = QLabel()
        header = QHBoxLayout()
        header.addWidget(caption)
        header.addStretch()
        header.addWidget(self.total_label)

        self.hint_label = QLabel(f"Списувати запчастини можна в статусі «{STATUS_IN_REPAIR}».")
        self.hint_label.setObjectName("subtitle")

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addWidget(self._build_table())
        layout.addLayout(self._build_use_row())
        layout.addWidget(self.hint_label)

    def _build_table(self) -> QTableWidget:
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setMaximumHeight(130)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(COLUMN_NAME, QHeaderView.Stretch)
        return self.table

    def _build_use_row(self) -> QHBoxLayout:
        """Рядок списання: запчастина в наявності, кількість, «Списати»; і «Повернути на склад»."""
        self.part_combo = QComboBox()
        # Інакше ширина списку = найдовша назва запчастини, і він стискає ліву колонку картки.
        self.part_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.part_combo.setMinimumContentsLength(20)
        self.part_combo.currentIndexChanged.connect(self._limit_quantity)
        self.quantity_spin = QSpinBox()
        self.quantity_spin.setSuffix(" шт.")
        self.use_button = QPushButton("Списати")
        self.use_button.clicked.connect(self.use_selected)
        self.return_button = QPushButton("Повернути на склад")
        self.return_button.setObjectName("secondaryButton")
        self.return_button.clicked.connect(self.return_selected)
        row = QHBoxLayout()
        row.addWidget(self.part_combo, stretch=1)
        row.addWidget(self.quantity_spin)
        row.addWidget(self.use_button)
        row.addWidget(self.return_button)
        return row

    # --- Заповнення ---

    def refresh(self, order: Order) -> None:
        """Перечитує запчастини замовлення й показує дії, дозволені поточному працівнику."""
        self.order = order
        used = get_order_parts(self.conn, order.id)
        self.table.setRowCount(len(used))
        for row, part in enumerate(used):
            values = [part.name, str(part.quantity), format_money(part.price_at_moment),
                      format_money(part.total)]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column > COLUMN_NAME:
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(row, column, item)
            self.table.item(row, COLUMN_NAME).setData(Qt.UserRole, part.part_id)
        # Без цього після повернення виділеним лишається сусідній рядок — і наступне
        # «Повернути» запропонувало б іншу запчастину, яку ніхто не обирав.
        self.table.setCurrentCell(-1, -1)
        total = sum(part.total for part in used)
        self.total_label.setText(f"Разом: {format_money(total)}" if used else "Не списано")

        # can_edit_repair_info уже враховує «після видачі — ніхто».
        editable = can_edit_repair_info(self.employee, order)
        can_use = editable and order.status == STATUS_IN_REPAIR
        for widget in (self.part_combo, self.quantity_spin, self.use_button):
            widget.setVisible(can_use)
        self.return_button.setVisible(editable and bool(used))
        self.hint_label.setVisible(editable and not can_use)
        if can_use:
            self._fill_part_combo()

    def _fill_part_combo(self) -> None:
        """У списку лише запчастини, які є на складі: списати відсутню однаково не можна."""
        self.part_combo.clear()
        self.stock_by_part = {}
        for part in search_parts(self.conn):
            if part.quantity_in_stock > 0:
                text = (f"{part.name} — {format_money(part.price)} "
                        f"(є {part.quantity_in_stock} шт.)")
                self.part_combo.addItem(text, part.id)
                self.stock_by_part[part.id] = part.quantity_in_stock
        self.part_combo.setCurrentIndex(-1)
        self.part_combo.setPlaceholderText("Оберіть запчастину зі складу")

    def _limit_quantity(self) -> None:
        """Кількість — від 1 до залишку обраної запчастини."""
        part_id = self.part_combo.currentData()
        self.quantity_spin.setRange(1, self.stock_by_part.get(part_id, 1))

    # --- Дії ---

    def use_selected(self) -> None:
        part_id = self.part_combo.currentData()
        if part_id is None:
            QMessageBox.information(self, "Запчастини", "Оберіть запчастину зі складу.")
            return
        self._run(lambda: use_part(self.conn, self.order.id, part_id,
                                   self.quantity_spin.value(), self.employee))

    def return_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Запчастини", "Оберіть запчастину в таблиці.")
            return
        name = self.table.item(row, COLUMN_NAME).text()
        quantity = self.table.item(row, 1).text()
        answer = QMessageBox.question(self, "Повернення на склад",
                                      f"Повернути «{name}» ({quantity} шт.) на склад?")
        if answer == QMessageBox.Yes:
            part_id = self.table.item(row, COLUMN_NAME).data(Qt.UserRole)
            self._run(lambda: return_part(self.conn, self.order.id, part_id, self.employee))

    def _run(self, action) -> None:
        """Виконує дію сервісу: помилку — користувачу, успіх — перечитати блок."""
        try:
            action()
        except PartError as error:
            QMessageBox.warning(self, "Дію не виконано", str(error))
            return
        self.refresh(self.order)
