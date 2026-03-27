# ============================================================
# config.py — Настройки проекта (читает из .env файла)
# ============================================================
import os
from dotenv import load_dotenv

# Загружаем переменные из файла .env
load_dotenv()

# ---- TELEGRAM ----
TELEGRAM_BOT_TOKEN  = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHANNEL_ID = os.getenv("TELEGRAM_CHANNEL_ID")
TELEGRAM_ADMIN_ID   = int(os.getenv("TELEGRAM_ADMIN_ID", "0"))

# ---- POSTGRESQL ----
DB_HOST     = os.getenv("DB_HOST", "localhost")
DB_PORT     = int(os.getenv("DB_PORT", "5432"))
DB_NAME     = os.getenv("DB_NAME", "hh_vacancies")
DB_USER     = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

# ---- HEADHUNTER API ----
HH_API_BASE   = "https://api.hh.ru"
HH_USER_AGENT = "VacancyParser/1.0 (test_parsing@gmail.com)"  # замените email

# Регионы Казахстана (area_id из hh.ru)
HH_AREAS = {
    "Алматы": 160,
    "Астана": 159,
    "Караганда": 177,
}

# Специализации для поиска
HH_SPECIALIZATIONS = {
    "QA": "(QA OR 'Quality Assurance' OR Tester OR Тестировщик OR 'QA Automation' OR 'QA Manual')",
    "Frontend": "(Frontend OR React OR Vue OR Angular OR JavaScript OR TypeScript OR Фронтенд)",
    "Product Manager": "('Product Manager' OR 'Продакт менеджер' OR 'Product Owner')",
    "Project Manager": "('Project Manager' OR 'Проджект менеджер' OR 'Проектный менеджер' OR 'Руководитель проектов')",
    "UX/UI Designer": "('UX/UI Designer' OR 'Графический Дизайнер' OR 'UX/UI Дизайнер' OR 'Product Designer' OR 'Дизайнер интерфейсов' OR 'Web Designer' OR 'Web Дизайнер')",
}

# ---- ПАРСИНГ ----
HH_PER_PAGE  = 10   # вакансий за один запрос
HH_MAX_PAGES = 2    # максимум страниц на специализацию

# ---- RETRY ----
RETRY_DELAYS = [1, 5, 15]  # секунды между попытками

# ---- TELEGRAM ФОРМАТИРОВАНИЕ ----
MAX_DESCRIPTION_PREVIEW = 500  # символов в превью
DEDUP_KEY_LENGTH         = 200  # символов для ключа дедупликации
