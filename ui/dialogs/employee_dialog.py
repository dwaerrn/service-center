"""Діалоги вкладки «Працівники»: створення / редагування працівника і новий пароль.

Пароль вводиться двічі — збіг перевіряє сам діалог (у сервіс іде вже один пароль),
а довжину й решту правил — сервіс.
"""

import sqlite3

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QMessageBox, QVBoxLayout)

import config
from models.employee import Employee
from services.employee_service import (MIN_PASSWORD_LENGTH, EmployeeError, add_employee,
                                       reset_password, update_employee)

MSG_PASSWORDS_DIFFER = "Паролі не збігаються"


def password_edit(placeholder: str) -> QLineEdit:
    """Поле пароля з прихованими символами."""
    edit = QLineEdit()
    edit.setEchoMode(QLineEdit.Password)
    edit.setPlaceholderText(placeholder)
    return edit


def dialog_buttons(dialog: QDialog) -> QDialogButtonBox:
    """«Зберегти» / «Скасувати» з українськими підписами; Save викликає dialog.save()."""
    buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Save).setText("Зберегти")
    cancel = buttons.button(QDialogButtonBox.Cancel)
    cancel.setText("Скасувати")
    cancel.setObjectName("secondaryButton")
    buttons.accepted.connect(dialog.save)
    buttons.rejected.connect(dialog.reject)
    return buttons


class EmployeeDialog(QDialog):
    """employee=None — новий працівник; інакше редагування ПІБ і ролі. Результат — self.employee.

    Логін при редагуванні лише показується (не змінюється), пароль — окремим діалогом.
    """

    def __init__(self, conn: sqlite3.Connection, current: Employee,
                 employee: Employee | None = None, parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.current = current
        self.employee = employee
        self.setWindowTitle("Редагування працівника" if employee else "Новий працівник")
        self.setMinimumWidth(460)
        self._build_ui()
        if employee:
            self.name_edit.setText(employee.full_name)
            self.role_combo.setCurrentText(employee.role)

    def _build_ui(self) -> None:
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Прізвище Ім'я По батькові")
        self.role_combo = QComboBox()
        self.role_combo.addItems(config.ROLES)

        form = QFormLayout()
        form.addRow("ПІБ", self.name_edit)
        if self.employee:
            form.addRow("Логін", QLabel(self.employee.login))
        else:
            self.login_edit = QLineEdit()
            self.login_edit.setPlaceholderText("Для входу в програму, без пробілів")
            self.password_edit = password_edit(f"Щонайменше {MIN_PASSWORD_LENGTH} символів")
            self.repeat_edit = password_edit("Ще раз той самий пароль")
            form.addRow("Логін", self.login_edit)
        form.addRow("Роль", self.role_combo)
        if not self.employee:
            form.addRow("Пароль", self.password_edit)
            form.addRow("Повтор пароля", self.repeat_edit)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        if self.employee and self.employee.id == self.current.id:
            # Сервіс однаково заборонить; тут — щоб не пропонувати недоступну дію.
            self.role_combo.setEnabled(False)
            hint = QLabel("Власну роль змінити не можна.")
            hint.setObjectName("subtitle")
            layout.addWidget(hint)
        layout.addSpacing(8)
        layout.addWidget(dialog_buttons(self))

    def save(self) -> None:
        """Зберігає через сервіс; при помилці діалог лишається відкритим."""
        role = self.role_combo.currentText()
        try:
            if self.employee:
                self.employee = update_employee(self.conn, self.employee.id,
                                                self.name_edit.text(), role, self.current)
            else:
                if self.password_edit.text() != self.repeat_edit.text():
                    raise EmployeeError(MSG_PASSWORDS_DIFFER)
                self.employee = add_employee(self.conn, self.name_edit.text(),
                                             self.login_edit.text(), role,
                                             self.password_edit.text(), self.current)
        except EmployeeError as error:
            QMessageBox.warning(self, "Перевірте дані", str(error))
            return
        self.accept()


class PasswordDialog(QDialog):
    """Скидання пароля: адміністратор задає новий пароль працівнику (або собі)."""

    def __init__(self, conn: sqlite3.Connection, current: Employee, employee: Employee,
                 parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.current = current
        self.employee = employee
        self.setWindowTitle("Новий пароль")
        self.setMinimumWidth(420)

        self.password_edit = password_edit(f"Щонайменше {MIN_PASSWORD_LENGTH} символів")
        self.repeat_edit = password_edit("Ще раз той самий пароль")
        title = QLabel(f"{employee.full_name} ({employee.login})")
        title.setObjectName("userName")
        form = QFormLayout()
        form.addRow("Новий пароль", self.password_edit)
        form.addRow("Повтор пароля", self.repeat_edit)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addLayout(form)
        layout.addSpacing(8)
        layout.addWidget(dialog_buttons(self))

    def save(self) -> None:
        try:
            if self.password_edit.text() != self.repeat_edit.text():
                raise EmployeeError(MSG_PASSWORDS_DIFFER)
            reset_password(self.conn, self.employee.id, self.password_edit.text(),
                           self.current)
        except EmployeeError as error:
            QMessageBox.warning(self, "Перевірте дані", str(error))
            return
        self.accept()
