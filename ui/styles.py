"""Шрифт, палітра і QSS для всього застосунку (застосовується в main.py).

Спеціальне оформлення — через objectName: title, subtitle, errorLabel, secondaryButton,
card, header, brand, userName, tileValue.
"""

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

# Qt бере перший наявний: Segoe UI — Windows, далі Linux-шрифти з кирилицею.
FONT_FAMILIES = ["Segoe UI", "Noto Sans", "DejaVu Sans"]
FONT_SIZE = 10

# --- Кольори ---
PRIMARY = "#0f766e"         # основний колір: кнопки, активна вкладка
PRIMARY_HOVER = "#115e59"
PRIMARY_LIGHT = "#ccfbf1"   # виділений рядок таблиці
BACKGROUND = "#f3f5f7"      # фон вікон
SURFACE = "#ffffff"         # фон полів, таблиць, карток
BORDER = "#d0d7de"
GRID = "#e6eaef"            # лінії сітки в таблицях — світліші за рамки
TEXT ="#1f2328"
TEXT_MUTED = "#57606a"
DANGER = "#b42318"          # повідомлення про помилки

# Фон клітинки статусу в таблиці замовлень: світлі тони, щоб темний текст лишався читабельним.
# Ключі — значення статусів з config.py.
STATUS_COLORS = {
    "Прийнято": "#e0ecff",               # синій — нове, ще ніхто не взявся
    "Діагностика": "#ede4ff",            # фіолетовий — у роботі
    "Погодження з клієнтом": "#fff1c2",  # жовтий — чекаємо на клієнта
    "Очікує запчастину": "#ffe0c2",      # помаранчевий — чекаємо на постачання
    "В ремонті": "#d6f0ff",              # блакитний — у роботі
    "Готово": "#d3f5dc",                 # зелений — можна видавати
    "Відмова": "#fadcdc",                # червоний — без ремонту
    "Видано": "#eceff2",                 # сірий — закрите
}

# Фон клітинки залишку у вкладці «Запчастини» (ті самі тони, що «Відмова» і «Погодження»).
STOCK_EMPTY_COLOR = "#fadcdc"   # 0 шт. — немає на складі
STOCK_LOW_COLOR = "#fff1c2"     # 1..LOW_STOCK_THRESHOLD — час дозамовити

STYLESHEET = f"""
QWidget {{
    color: {TEXT};
}}
QMainWindow, QDialog {{
    background-color: {BACKGROUND};
}}

QFrame#card {{
    background-color: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}

QFrame#header {{
    background-color: {SURFACE};
    border-bottom: 1px solid {BORDER};
}}
QLabel#brand {{
    font-size: 15pt;
    font-weight: 600;
    color: {PRIMARY};
}}
QLabel#userName {{
    font-weight: 600;
}}

QLabel#title {{
    font-size: 20pt;
    font-weight: 600;
    color: {PRIMARY};
}}
QLabel#subtitle {{
    color: {TEXT_MUTED};
}}
QLabel#tileValue {{
    font-size: 18pt;
    font-weight: 600;
    color: {PRIMARY};
}}
QLabel#errorLabel {{
    color: {DANGER};
}}

QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit {{
    background-color: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 8px;
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border: 1px solid {PRIMARY};
}}

QLineEdit[readOnly="true"], QPlainTextEdit[readOnly="true"] {{
    background-color: {BACKGROUND};
    color: {TEXT_MUTED};
}}

QPushButton {{
    background-color: {PRIMARY};
    color: white;
    border: none;
    border-radius: 6px;
    padding: 7px 16px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: {PRIMARY_HOVER};
}}
QPushButton:disabled {{
    background-color: {BORDER};
    color: {TEXT_MUTED};
}}
QPushButton#secondaryButton {{
    background-color: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
}}
QPushButton#secondaryButton:hover {{
    border-color: {PRIMARY};
    color: {PRIMARY};
}}

QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    background-color: {SURFACE};
    top: -1px;
}}
QTabBar::tab {{
    background-color: transparent;
    color: {TEXT_MUTED};
    padding: 8px 18px;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{
    color: {PRIMARY};
    font-weight: 600;
    border-bottom: 2px solid {PRIMARY};
}}
QTabBar::tab:hover {{
    color: {TEXT};
}}

QTableView {{
    background-color: {SURFACE};
    alternate-background-color: {BACKGROUND};
    border: 1px solid {BORDER};
    border-radius: 6px;
    gridline-color: {GRID};
    selection-background-color: {PRIMARY_LIGHT};
    selection-color: {TEXT};
}}
QHeaderView::section {{
    background-color: {BACKGROUND};
    color: {TEXT_MUTED};
    font-weight: 600;
    padding: 6px;
    border: none;
    border-bottom: 1px solid {BORDER};
}}
"""


def apply_style(app: QApplication) -> None:
    """Застосовує шрифт і таблицю стилів до всього застосунку."""
    # Fusion — однаковий вигляд у Windows і Linux (нативні стилі по-різному ламають QSS).
    app.setStyle("Fusion")
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPointSize(FONT_SIZE)
    app.setFont(font)
    app.setStyleSheet(STYLESHEET)
