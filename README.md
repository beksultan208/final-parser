# HH + LinkedIn Parser

Парсер вакансий с HeadHunter и LinkedIn с сохранением в PostgreSQL.

## Установка

1. Клонируй репозиторий
2. Создай виртуальное окружение:
   python -m venv venv
   venv\Scripts\activate

3. Установи зависимости:
   pip install -r requirements.txt
   playwright install chromium

4. Скопируй .env.example в .env и заполни своими данными:
   copy .env.example .env

## Запуск

python main.py

## Тестовый запуск (без БД, сохраняет в JSON)

python test_parse.py