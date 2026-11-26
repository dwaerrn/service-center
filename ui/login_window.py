"""Вікно входу в програму.

Користувач вводить логін і пароль; перевірку виконує auth_service.authenticate().
Якщо вхід успішний, діалог закривається з результатом Accepted, а працівник,
який увійшов, доступний в атрибуті employee. Інакше під полями показується
пояснення помилки, і можна спробувати ще раз.
"""

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFrame, QLabel, QLineEdit, QPushButton, QVBoxLayout

from models.employee import Employee
from services.auth_service import AuthenticationError, authenticate


class LoginWindow(QDialog):
    """Діалог входу: логін, пароль, кнопка «Увійти»."""

    def __init__(self, conn: sqlite3.Connection, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.employee: Employee | None = None
        self.setWindowTitle("ФіксПоінт — вхід")
        self.setFixedWidth(400)
        self._build_ui()

    def _build_ui(self) -> None:
        """Створює віджети вікна: заголовок і картку з полями вводу."""
        title = QLabel("ФіксПоінт")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignCenter)
        subtitle = QLabel("Сервісний центр · вхід у систему")
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 32)
        layout.setSpacing(6)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(16)
        layout.addWidget(self._build_card())

    def _build_card(self) -> QFrame:
        """Картка з полями логіна й пароля, повідомленням про помилку і кнопкою."""
        self.login_edit = QLineEdit()
        self.login_edit.setPlaceholderText("Введіть логін")
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.error_label = QLabel()
        self.error_label.setObjectName("errorLabel")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        login_button = QPushButton("Увійти")
        login_button.setDefault(True)

        # Enter у полі логіна переводить на пароль, Enter у полі пароля — виконує вхід.
        self.login_edit.returnPressed.connect(self.password_edit.setFocus)
        self.password_edit.returnPressed.connect(self.try_login)
        login_button.clicked.connect(self.try_login)

        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(6)
        layout.addWidget(QLabel("Логін"))
        layout.addWidget(self.login_edit)
        layout.addSpacing(8)
        layout.addWidget(QLabel("Пароль"))
        layout.addWidget(self.password_edit)
        layout.addWidget(self.error_label)
        layout.addSpacing(12)
        layout.addWidget(login_button)
        return card

    def try_login(self) -> None:
        """Перевіряє введені дані; при успіху закриває вікно, інакше показує помилку."""
        try:
            self.employee = authenticate(self.conn, self.login_edit.text(),
                                         self.password_edit.text())
        except AuthenticationError as error:
            self.show_error(str(error))
            return
        self.accept()

    def show_error(self, message: str) -> None:
        """Показує повідомлення під полями й очищає пароль для повторного вводу."""
        self.error_label.setText(message)
        self.error_label.show()
        self.password_edit.clear()
        self.password_edit.setFocus()
