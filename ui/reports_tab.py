"""Вкладка «Звіти» (лише адміністратор): період, плитки підсумків, статуси, майстри.

Усі числа рахує report_service; вкладка лише вибирає період і показує результат.
"""

import sqlite3

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDateEdit, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from models.employee import Employee
from services.report_service import get_master_workload, get_period_summary
from ui.formatting import format_days, format_money
from ui.styles import STATUS_COLORS

PERIOD_THIS_MONTH = "Цей місяць"
PERIOD_LAST_MONTH = "Минулий місяць"
PERIOD_THIS_YEAR = "Цей рік"
PERIOD_CUSTOM = "Довільний період"

STATUS_COLUMNS = ["Статус", "Замовлень", "Частка"]
MASTER_COLUMNS = ["Майстер", "У роботі", "Завершено", "Виручка", "Сер. час ремонту"]


class ReportsTab(QWidget):
    def __init__(self, conn: sqlite3.Connection, employee: Employee, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee = employee
        self._build_ui()
        self.apply_preset()

    # --- Побудова ---

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)
        layout.addLayout(self._build_period_row())
        layout.addLayout(self._build_tiles())
        tables = QHBoxLayout()
        self.status_table = self._table(STATUS_COLUMNS)
        self.master_table = self._table(MASTER_COLUMNS)
        tables.addWidget(self._titled("Замовлення за статусами (прийняті в періоді)",
                                      self.status_table), stretch=2)
        tables.addWidget(self._titled("Завантаженість майстрів", self.master_table), stretch=3)
        layout.addLayout(tables, stretch=1)

    def _build_period_row(self) -> QHBoxLayout:
        """Готовий період заповнює дати; вручну дати змінюються лише в «Довільний період»."""
        self.preset_combo = QComboBox()
        self.preset_combo.addItems([PERIOD_THIS_MONTH, PERIOD_LAST_MONTH, PERIOD_THIS_YEAR,
                                    PERIOD_CUSTOM])
        self.preset_combo.currentIndexChanged.connect(self.apply_preset)
        self.date_from = self._date_edit()
        self.date_to = self._date_edit()
        row = QHBoxLayout()
        row.addWidget(QLabel("Період"))
        row.addWidget(self.preset_combo)
        row.addSpacing(12)
        row.addWidget(QLabel("з"))
        row.addWidget(self.date_from)
        row.addWidget(QLabel("по"))
        row.addWidget(self.date_to)
        row.addStretch()
        return row

    def _date_edit(self) -> QDateEdit:
        edit = QDateEdit()
        edit.setCalendarPopup(True)
        edit.setDisplayFormat("dd.MM.yyyy")
        edit.dateChanged.connect(self.refresh)
        return edit

    def _build_tiles(self) -> QHBoxLayout:
        """Чотири плитки з головними числами — те, що видно на скриншоті першим."""
        self.tiles = {}
        row = QHBoxLayout()
        for key, caption in [("orders", "Прийнято замовлень"), ("revenue", "Виручка"),
                             ("avg", "Середній час ремонту"), ("active", "Зараз у роботі")]:
            tile = QFrame()
            tile.setObjectName("card")
            tile_layout = QVBoxLayout(tile)
            value = QLabel()
            value.setObjectName("tileValue")
            note = QLabel()
            note.setObjectName("subtitle")
            tile_layout.addWidget(QLabel(caption))
            tile_layout.addWidget(value)
            tile_layout.addWidget(note)
            self.tiles[key] = (value, note)
            row.addWidget(tile)
        return row

    @staticmethod
    def _table(columns: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(columns))
        table.setHorizontalHeaderLabels(columns)
        table.verticalHeader().hide()
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        header = table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        return table

    @staticmethod
    def _titled(title: str, table: QTableWidget) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        caption = QLabel(title)
        caption.setObjectName("userName")
        layout.addWidget(caption)
        layout.addWidget(table)
        return card

    # --- Період ---

    def apply_preset(self) -> None:
        """Заповнює дати за вибраним готовим періодом; для довільного — лише вмикає поля."""
        preset = self.preset_combo.currentText()
        custom = preset == PERIOD_CUSTOM
        self.date_from.setEnabled(custom)
        self.date_to.setEnabled(custom)
        if not custom:
            date_from, date_to = preset_dates(preset, QDate.currentDate())
            # Дві зміни дат дали б два зайві перерахунки — блокуємо сигнали й рахуємо раз.
            for edit, date in ((self.date_from, date_from), (self.date_to, date_to)):
                edit.blockSignals(True)
                edit.setDate(date)
                edit.blockSignals(False)
        self.refresh()

    # --- Заповнення ---

    def refresh(self) -> None:
        date_from = self.date_from.date().toString("yyyy-MM-dd")
        date_to = self.date_to.date().toString("yyyy-MM-dd")
        summary = get_period_summary(self.conn, date_from, date_to, self.employee)
        workload = get_master_workload(self.conn, date_from, date_to, self.employee)
        self._fill_tiles(summary, workload)
        self._fill_statuses(summary)
        self._fill_masters(workload)

    def _fill_tiles(self, summary, workload) -> None:
        values = {
            "orders": (str(summary.orders_total), "за датою прийому"),
            "revenue": (format_money(summary.revenue),
                        f"видано й оплачено: {summary.issued_count}"),
            "avg": (format_days(summary.avg_repair_days), "від прийому до «Готово»"),
            "active": (str(sum(row.in_progress for row in workload)), "незалежно від періоду"),
        }
        for key, (value, note) in values.items():
            self.tiles[key][0].setText(value)
            self.tiles[key][1].setText(note)

    def _fill_statuses(self, summary) -> None:
        self.status_table.setRowCount(len(summary.orders_by_status))
        for row, (status, count) in enumerate(summary.orders_by_status.items()):
            share = f"{count / summary.orders_total:.0%}" if summary.orders_total else "—"
            items = [QTableWidgetItem(status), QTableWidgetItem(str(count)),
                     QTableWidgetItem(share)]
            items[0].setBackground(QColor(STATUS_COLORS[status]))
            for column, item in enumerate(items):
                if column:
                    item.setTextAlignment(Qt.AlignCenter)
                self.status_table.setItem(row, column, item)

    def _fill_masters(self, workload) -> None:
        self.master_table.setRowCount(len(workload))
        for row, load in enumerate(workload):
            values = [load.master_name, str(load.in_progress), str(load.completed),
                      format_money(load.revenue), format_days(load.avg_repair_days)]
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column:
                    item.setTextAlignment(Qt.AlignCenter)
                self.master_table.setItem(row, column, item)


def preset_dates(preset: str, today: QDate) -> tuple[QDate, QDate]:
    """Межі готового періоду відносно сьогодні; «цей місяць / рік» — по сьогодні включно."""
    if preset == PERIOD_LAST_MONTH:
        first = QDate(today.year(), today.month(), 1).addMonths(-1)
        return first, first.addDays(first.daysInMonth() - 1)
    if preset == PERIOD_THIS_YEAR:
        return QDate(today.year(), 1, 1), today
    return QDate(today.year(), today.month(), 1), today
