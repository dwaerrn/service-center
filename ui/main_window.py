"""Головне вікно: шапка з поточним користувачем і вкладки, доступні його ролі.

Права доступу до розділів — лише в ROLE_TABS. Нереалізовані розділи — заглушки
в _create_tab(); нова вкладка підключається там же.
"""

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QTabWidget, QVBoxLayout, QWidget)

import config
from models.employee import Employee
from ui.clients_tab import ClientsTab
from ui.orders_tab import OrdersTab
from ui.parts_tab import PartsTab
from ui.reports_tab import ReportsTab

TAB_ORDERS = "Замовлення"
TAB_CLIENTS = "Клієнти"
TAB_PARTS = "Запчастини"
TAB_EMPLOYEES = "Працівники"
TAB_REPORTS = "Звіти"

# Доступ до розділів за роллю (порядок = порядок вкладок).
ROLE_TABS = {
    config.ROLE_ADMIN: [TAB_ORDERS, TAB_CLIENTS, TAB_PARTS, TAB_EMPLOYEES, TAB_REPORTS],
    config.ROLE_RECEIVER: [TAB_ORDERS, TAB_CLIENTS],
    config.ROLE_MASTER: [TAB_ORDERS, TAB_PARTS],
}


class MainWindow(QMainWindow):
    """Головне вікно для працівника, який увійшов у програму."""

    def __init__(self, conn: sqlite3.Connection, employee: Employee) -> None:
        super().__init__()
        self.conn = conn
        self.employee = employee
        # Читає main.py: True → показати вхід знову, False → завершити програму.
        self.logged_out = False
        self.setWindowTitle(f"ФіксПоінт — {employee.full_name} ({employee.role})")
        self.resize(1100, 700)
        self._build_ui()

    def _build_ui(self) -> None:
        """Складає вікно з шапки та вкладок."""
        self.tabs = QTabWidget()
        for tab_name in ROLE_TABS[self.employee.role]:
            self.tabs.addTab(self._create_tab(tab_name), tab_name)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())
        content = QVBoxLayout()
        content.setContentsMargins(16, 12, 16, 16)
        content.addWidget(self.tabs)
        layout.addLayout(content)
        self.setCentralWidget(central)

    def _build_header(self) -> QFrame:
        """Шапка: назва сервісу, ПІБ і роль користувача, кнопка «Вийти»."""
        brand = QLabel("ФіксПоінт")
        brand.setObjectName("brand")
        user_name = QLabel(self.employee.full_name)
        user_name.setObjectName("userName")
        user_role = QLabel(self.employee.role)
        user_role.setObjectName("subtitle")
        logout_button = QPushButton("Вийти")
        logout_button.setObjectName("secondaryButton")
        logout_button.clicked.connect(self.logout)

        user_box = QVBoxLayout()
        user_box.setSpacing(0)
        user_box.addWidget(user_name, alignment=Qt.AlignRight)
        user_box.addWidget(user_role, alignment=Qt.AlignRight)

        header = QFrame()
        header.setObjectName("header")
        layout = QHBoxLayout(header)
        layout.setContentsMargins(20, 10, 20, 10)
        layout.addWidget(brand)
        layout.addStretch()
        layout.addLayout(user_box)
        layout.addSpacing(12)
        layout.addWidget(logout_button)
        return header

    def _create_tab(self, tab_name: str) -> QWidget:
        """Повертає віджет вкладки; для ще не реалізованих розділів — заглушку."""
        if tab_name == TAB_ORDERS:
            return OrdersTab(self.conn, self.employee)
        if tab_name == TAB_CLIENTS:
            return ClientsTab(self.conn)
        if tab_name == TAB_PARTS:
            return PartsTab(self.conn, self.employee)
        if tab_name == TAB_REPORTS:
            return ReportsTab(self.conn)
        placeholder = QLabel(f"Розділ «{tab_name}» у розробці")
        placeholder.setObjectName("subtitle")
        placeholder.setAlignment(Qt.AlignCenter)
        return placeholder

    def logout(self) -> None:
        """Закриває вікно з позначкою, що користувач вийшов (а не закрив програму)."""
        self.logged_out = True
        self.close()
