# Створення інформаційної системи для автоматизації роботи сервісного центру

Курсова робота: настільна програма для сервісу ремонту техніки «ФіксПоінт» (Python, PySide6, SQLite).

## Запуск

Потрібен Python 3.11+.

```bash
git clone https://github.com/dwaerrn/service-center.git
cd service-center
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

`python main.py --reset-db` — повернути базу до демо-даних. Тести: `pytest -q`.

Вхід: `admin` / `admin123`, `priyom` / `priyom123`, `master1` / `master123`.
