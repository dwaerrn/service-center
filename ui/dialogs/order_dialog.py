"""Картка замовлення: дані, майстер, діагностика й вартість, переходи, запчастини, історія.

Кожна дія (призначити майстра, зберегти дані ремонту, змінити статус) зберігається
одразу, після неї картка перечитує замовлення з БД. Доступність кнопок — за правилами
order_service (can_*/available_statuses); сервіс усе одно перевіряє права ще раз.
"""

import sqlite3

from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFormLayout, QFrame,
                               QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from config import STATUS_ISSUED
from models.employee import Employee
from services.order_service import (OrderError, assign_master, available_statuses,
                                    can_assign_master, can_edit_repair_info, change_status,
                                    get_masters, get_order, get_status_history,
                                    update_repair_info)
from ui.dialogs.order_parts_card import OrderPartsCard
from ui.formatting import (format_datetime, format_phone, money_to_text, parse_money,
                           short_name)
from ui.receipt import print_receipt, save_receipt_pdf
from ui.styles import STATUS_COLORS

# Лише новий статус: попередній видно в рядку вище, а «X → Y» не вміщується в ширину.
HISTORY_COLUMNS = ["Коли", "Статус", "Хто", "Коментар"]


class OrderDialog(QDialog):
    def __init__(self, conn: sqlite3.Connection, order_id: int, employee: Employee,
                 parent=None) -> None:
        super().__init__(parent)
        self.conn = conn
        self.order_id = order_id
        self.employee = employee
        self.setMinimumSize(1060, 700)
        self._build_ui()
        self.refresh()

    # --- Побудова ---

    def _build_ui(self) -> None:
        self.title_label = QLabel()
        self.title_label.setObjectName("title")
        self.status_label = QLabel()
        header = QHBoxLayout()
        header.addWidget(self.title_label)
        header.addSpacing(12)
        header.addWidget(self.status_label)
        header.addStretch()
        header.addWidget(self._build_receipt_button())
        close_button = QPushButton("Закрити")
        close_button.setObjectName("secondaryButton")
        close_button.clicked.connect(self.accept)
        header.addWidget(close_button)

        columns = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(self._build_info_card())
        left.addWidget(self._build_repair_card())
        columns.addLayout(left, stretch=5)
        right = QVBoxLayout()
        right.addWidget(self._build_actions_card())
        self.parts_card = OrderPartsCard(self.conn, self.employee)
        right.addWidget(self.parts_card)
        right.addWidget(self._build_history_card(), stretch=1)
        columns.addLayout(right, stretch=7)

        layout = QVBoxLayout(self)
        layout.addLayout(header)
        layout.addLayout(columns)

    def _build_receipt_button(self) -> QPushButton:
        """«Квитанція» з меню: друк або PDF. У будь-якому статусі — щоб передрукувати загублену."""
        menu = QMenu(self)
        menu.addAction("Друк…", lambda: print_receipt(self.conn, self.order_id, self))
        menu.addAction("Зберегти PDF…", lambda: save_receipt_pdf(self.conn, self.order_id, self))
        button = QPushButton("Квитанція")
        button.setObjectName("secondaryButton")
        button.setMenu(menu)
        return button

    @staticmethod
    def _card(title: str) -> tuple[QFrame, QVBoxLayout]:
        """Біла картка із заголовком; повертає її та layout для вмісту."""
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        caption = QLabel(title)
        caption.setObjectName("userName")
        layout.addWidget(caption)
        return card, layout

    def _build_info_card(self) -> QFrame:
        card, layout = self._card("Замовлення")
        self.info_labels = {}
        grid = QGridLayout()
        for row, (key, caption) in enumerate([
                ("client", "Клієнт"), ("phone", "Телефон"), ("device", "Пристрій"),
                ("created", "Прийнято"), ("problem", "Несправність"),
                ("completed", "Завершено"), ("issued", "Видано")]):
            name = QLabel(caption)
            name.setObjectName("subtitle")
            value = QLabel()
            value.setWordWrap(True)
            grid.addWidget(name, row, 0)
            grid.addWidget(value, row, 1)
            self.info_labels[key] = value
        grid.setColumnStretch(1, 1)
        layout.addLayout(grid)
        layout.addLayout(self._build_master_row())
        return card

    def _build_master_row(self) -> QHBoxLayout:
        """Майстер: список із кнопкою для приймальника/адміна, інакше — лише текст."""
        caption = QLabel("Майстер")
        caption.setObjectName("subtitle")
        self.master_label = QLabel()
        self.master_combo = QComboBox()
        for master in get_masters(self.conn):
            self.master_combo.addItem(master.full_name, master.id)
        self.assign_button = QPushButton("Призначити")
        self.assign_button.setObjectName("secondaryButton")
        self.assign_button.clicked.connect(self.assign)
        row = QHBoxLayout()
        row.addWidget(caption)
        row.addWidget(self.master_label, stretch=1)
        row.addWidget(self.master_combo, stretch=1)
        row.addWidget(self.assign_button)
        return row

    def _build_repair_card(self) -> QFrame:
        card, layout = self._card("Ремонт")
        self.diagnosis_edit = QPlainTextEdit()
        self.diagnosis_edit.setPlaceholderText("Результат діагностики, що зроблено")
        self.diagnosis_edit.setFixedHeight(80)
        self.estimated_edit = QLineEdit()
        self.estimated_edit.setPlaceholderText("грн")
        self.final_edit = QLineEdit()
        self.final_edit.setPlaceholderText("потрібна перед «Готово»")
        form = QFormLayout()
        form.addRow("Діагностика", self.diagnosis_edit)
        form.addRow("Орієнтовна вартість", self.estimated_edit)
        form.addRow("Остаточна вартість", self.final_edit)
        layout.addLayout(form)
        self.save_repair_button = QPushButton("Зберегти дані ремонту")
        self.save_repair_button.clicked.connect(self.save_repair_info)
        layout.addWidget(self.save_repair_button)
        return card

    def _build_actions_card(self) -> QFrame:
        """Кнопки переходів перебудовуються в refresh() під поточний статус."""
        card, layout = self._card("Змінити статус")
        self.actions_row = QHBoxLayout()
        holder = QWidget()
        holder.setLayout(self.actions_row)
        layout.addWidget(holder)
        self.no_actions_label = QLabel()
        self.no_actions_label.setObjectName("subtitle")
        layout.addWidget(self.no_actions_label)
        return card

    def _build_history_card(self) -> QFrame:
        card, layout = self._card("Історія статусів")
        self.history_table = QTableWidget(0, len(HISTORY_COLUMNS))
        self.history_table.setHorizontalHeaderLabels(HISTORY_COLUMNS)
        self.history_table.verticalHeader().hide()
        self.history_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.history_table.setSelectionMode(QAbstractItemView.NoSelection)
        self.history_table.setWordWrap(True)
        header = self.history_table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.Stretch)
        layout.addWidget(self.history_table)
        return card

    # --- Заповнення ---

    def refresh(self) -> None:
        """Перечитує замовлення з БД і оновлює всі частини картки."""
        self.order = get_order(self.conn, self.order_id)
        order = self.order
        self.setWindowTitle(f"Замовлення {order.order_number}")
        self.title_label.setText(order.order_number)
        # Колір плашки той самий, що в таблиці замовлень; стиль лише для цього QLabel.
        self.status_label.setText(order.status)
        self.status_label.setStyleSheet(
            f"background-color: {STATUS_COLORS[order.status]}; border-radius: 6px;"
            "padding: 4px 12px; font-weight: 600;")
        self._fill_info()
        self._fill_repair()
        self._fill_actions()
        self.parts_card.refresh(order)
        self._fill_history()

    def _fill_info(self) -> None:
        order = self.order
        values = {
            "client": order.client_name,
            "phone": format_phone(order.client_phone),
            "device": f"{order.device_type}: {order.device_title}",
            "created": f"{format_datetime(order.created_at)}, прийняв(-ла) {order.receiver_name}",
            "problem": order.problem_description,
            "completed": format_datetime(order.completed_at) or "—",
            "issued": format_datetime(order.issued_at) or "—",
        }
        for key, value in values.items():
            self.info_labels[key].setText(value)

        can_assign = can_assign_master(self.employee, order)
        self.master_label.setText(order.master_name or "не призначено")
        self.master_label.setVisible(not can_assign)
        self.master_combo.setVisible(can_assign)
        self.assign_button.setVisible(can_assign)
        if order.master_id is None:
            self.master_combo.setCurrentIndex(-1)
            self.master_combo.setPlaceholderText("Оберіть майстра")
        else:
            self.master_combo.setCurrentIndex(self.master_combo.findData(order.master_id))

    def _fill_repair(self) -> None:
        order = self.order
        self.diagnosis_edit.setPlainText(order.diagnosis or "")
        self.estimated_edit.setText(money_to_text(order.estimated_cost))
        self.final_edit.setText(money_to_text(order.final_cost))
        editable = can_edit_repair_info(self.employee, order)
        for widget in (self.diagnosis_edit, self.estimated_edit, self.final_edit):
            widget.setReadOnly(not editable)
        self.save_repair_button.setVisible(editable)

    def _fill_actions(self) -> None:
        while self.actions_row.count():
            item = self.actions_row.takeAt(0)
            # У ряду є ще stretch без віджета. setParent(None) прибирає кнопку одразу,
            # deleteLater() лишав би її видимою до наступного проходу циклу подій.
            if item.widget():
                item.widget().setParent(None)
        statuses = available_statuses(self.employee, self.order)
        for status in statuses:
            button = QPushButton(f"→ {status}")
            button.clicked.connect(lambda checked=False, s=status: self.move_to(s))
            self.actions_row.addWidget(button)
        self.actions_row.addStretch()
        self.no_actions_label.setVisible(not statuses)
        self.no_actions_label.setText(self._no_actions_reason())

    def _no_actions_reason(self) -> str:
        """Пояснення, чому кнопок немає, — щоб порожня картка не виглядала як помилка."""
        if self.order.status == STATUS_ISSUED:
            return "Замовлення закрито: техніку видано клієнту."
        return "Для вашої ролі зараз немає доступних переходів."

    def _fill_history(self) -> None:
        history = get_status_history(self.conn, self.order_id)
        self.history_table.setRowCount(len(history))
        for row, change in enumerate(history):
            values = [format_datetime(change.changed_at), change.new_status,
                      short_name(change.changed_by_name), change.comment or ""]
            for column, value in enumerate(values):
                self.history_table.setItem(row, column, QTableWidgetItem(value))
        self.history_table.resizeRowsToContents()

    # --- Дії ---

    def assign(self) -> None:
        master_id = self.master_combo.currentData()
        if master_id is None:
            QMessageBox.information(self, "Майстер", "Оберіть майстра у списку.")
            return
        self._run(lambda: assign_master(self.conn, self.order_id, master_id, self.employee))

    def save_repair_info(self) -> None:
        try:
            estimated = parse_money(self.estimated_edit.text())
            final = parse_money(self.final_edit.text())
        except ValueError:
            QMessageBox.warning(self, "Перевірте дані", "Вартість має бути числом, напр. 1200")
            return
        self._run(lambda: update_repair_info(self.conn, self.order_id,
                                             self.diagnosis_edit.toPlainText(),
                                             estimated, final, self.employee))

    def repair_info_changed(self) -> bool:
        """Чи є в полях ремонту незбережені зміни."""
        return (self.diagnosis_edit.toPlainText().strip() != (self.order.diagnosis or "")
                or self.estimated_edit.text().strip() != money_to_text(self.order.estimated_cost)
                or self.final_edit.text().strip() != money_to_text(self.order.final_cost))

    def move_to(self, new_status: str) -> None:
        """Перехід з необов'язковим коментарем; «Скасувати» у запиті — перехід не виконується."""
        # Інакше майстер впише вартість, натисне «Готово» і отримає «вкажіть вартість».
        if can_edit_repair_info(self.employee, self.order) and self.repair_info_changed():
            QMessageBox.information(self, "Незбережені дані", "Спершу збережіть дані ремонту "
                                    "(кнопка «Зберегти дані ремонту»).")
            return
        comment, ok = QInputDialog.getText(self, f"Статус «{new_status}»",
                                           "Коментар (необов'язково):")
        if ok:
            self._run(lambda: change_status(self.conn, self.order_id, new_status,
                                            self.employee, comment))

    def _run(self, action) -> None:
        """Виконує дію сервісу: помилку — користувачу, успіх — перечитати картку."""
        try:
            action()
        except OrderError as error:
            QMessageBox.warning(self, "Дію не виконано", str(error))
            return
        self.refresh()
