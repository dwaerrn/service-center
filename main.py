"""Точка входу програми «ФіксПоінт».

Запуск:  python main.py             — звичайна робота;
         python main.py --reset-db  — перестворити БД з демо-даними.

Порядок роботи: підготовка БД → вікно входу → головне вікно. Кнопка «Вийти»
повертає до вікна входу; закриття вікна входу або головного вікна завершує програму.
"""

import argparse
import sqlite3
import sys

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from db.database import init_database
from ui.login_window import LoginWindow
from ui.main_window import MainWindow
from ui.styles import apply_style


def parse_args() -> argparse.Namespace:
    """Читає параметри командного рядка."""
    parser = argparse.ArgumentParser(description="ФіксПоінт — облік роботи сервісного центру")
    parser.add_argument("--reset-db", action="store_true",
                        help="видалити БД і створити її наново з демо-даними")
    return parser.parse_args()


def run_sessions(app: QApplication, conn: sqlite3.Connection) -> None:
    """Повторює цикл «вхід → робота» доти, доки користувач не закриє програму."""
    while True:
        login = LoginWindow(conn)
        if login.exec() != QDialog.Accepted:
            return  # вікно входу закрили — виходимо з програми
        window = MainWindow(conn, login.employee)
        window.show()
        app.exec()  # працює, доки головне вікно відкрите
        if not window.logged_out:
            return  # головне вікно закрили хрестиком — виходимо з програми


def main() -> None:
    args = parse_args()
    app = QApplication(sys.argv)
    apply_style(app)
    try:
        conn = init_database(reset=args.reset_db)
    except sqlite3.Error as error:
        QMessageBox.critical(None, "ФіксПоінт",
                             f"Не вдалося відкрити базу даних.\n\nПричина: {error}")
        sys.exit(1)
    run_sessions(app, conn)
    conn.close()


if __name__ == "__main__":
    main()
