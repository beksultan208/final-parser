# ============================================================
# parser_hh.py — Парсер вакансий с HeadHunter API
# ============================================================
import time
import requests
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from hh.config import (
    HH_API_BASE, HH_USER_AGENT, HH_AREAS,
    HH_SPECIALIZATIONS, HH_PER_PAGE, HH_MAX_PAGES, RETRY_DELAYS
)
from hh.last_run import get_last_run_time, save_last_run_time
from hh.logger import get_logger

log = get_logger("parser_hh")


# ---- Вспомогательные функции ----

def request_with_retry(url: str, params: dict = None) -> dict | None:
    """
    GET-запрос с повторными попытками при ошибке.
    Задержки: 1с → 5с → 15с (экспоненциальный backoff).
    """
    headers = {"User-Agent": HH_USER_AGENT}

    for attempt, delay in enumerate(RETRY_DELAYS):
        try:
            log.debug("Запрос (попытка %d): %s params=%s", attempt + 1, url, params)
            response = requests.get(url, params=params, headers=headers, timeout=15)

            if response.status_code == 429:
                log.warning("Rate limit (429). Ждём %d сек...", delay * 3)
                time.sleep(delay * 3)
                continue

            response.raise_for_status()
            return response.json()

        except requests.exceptions.Timeout:
            log.warning("Таймаут (попытка %d). Ждём %d сек...", attempt + 1, delay)
            time.sleep(delay)

        except requests.exceptions.ConnectionError:
            log.warning("Ошибка соединения (попытка %d). Ждём %d сек...", attempt + 1, delay)
            time.sleep(delay)

        except requests.exceptions.HTTPError as e:
            log.error("HTTP ошибка: %s", e)
            time.sleep(delay)

        except Exception as e:
            log.error("Неожиданная ошибка: %s", e)
            time.sleep(delay)

    log.error("Все %d попытки неудачны: %s", len(RETRY_DELAYS), url)
    return None


def html_to_text(html: str) -> str:
    """Конвертирует HTML-описание в чистый текст."""
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    return soup.get_text(separator=" ", strip=True)


def format_salary(salary: dict | None) -> str:
    """
    Форматирует зарплату в строку вида "от X до Y KZT".
    Если зарплата не указана — возвращает "не указана".
    """
    if not salary:
        return "не указана"

    from_val = salary.get("from")
    to_val = salary.get("to")
    currency = salary.get("currency", "KZT")

    # Конвертация валюты в читаемый вид
    currency_map = {"KZT": "KZT", "RUR": "RUB", "USD": "USD", "EUR": "EUR"}
    currency = currency_map.get(currency, currency)

    if from_val and to_val:
        return f"от {from_val:,} до {to_val:,} {currency}".replace(",", " ")
    elif from_val:
        return f"от {from_val:,} {currency}".replace(",", " ")
    elif to_val:
        return f"до {to_val:,} {currency}".replace(",", " ")

    return "не указана"


# ---- Получение детальной информации о вакансии ----

def fetch_vacancy_detail(vacancy_id: str) -> dict | None:
    """Запрашивает полную информацию о вакансии (включая описание)."""
    url = f"{HH_API_BASE}/vacancies/{vacancy_id}"
    return request_with_retry(url)


# ---- Парсинг списка вакансий ----

def fetch_vacancies_page(specialization: str, area_id: int, page: int, date_from: str) -> dict | None:
    """Запрашивает одну страницу вакансий по специализации и региону."""
    params = {
        "text": specialization,
        "area": area_id,
        "per_page": HH_PER_PAGE,
        "page": page,
        "search_field": "name",
        "order_by": "publication_time",
        "date_from": date_from,  # берём только с момента последнего парсинга
    }
    url = f"{HH_API_BASE}/vacancies"
    return request_with_retry(url, params)


def extract_vacancy(raw: dict) -> dict | None:
    """
    Извлекает и нормализует данные из сырого ответа API.
    Возвращает словарь в едином формате или None при ошибке.
    """
    try:
        # Получаем полное описание (в списке оно обрезано)
        detail = fetch_vacancy_detail(raw["id"])
        if not detail:
            log.warning("Не удалось получить детали вакансии id=%s", raw["id"])
            return None

        time.sleep(0.3)  # Небольшая задержка чтобы не превысить rate limit

        description_html = detail.get("description", "")
        description = html_to_text(description_html)

        employer = raw.get("employer", {}) or {}
        employer_name = employer.get("name", "Не указан")

        vacancy = {
            "title": raw.get("name", "Без названия"),
            "description": description,
            "salary": format_salary(raw.get("salary")),
            "location": raw.get("area", {}).get("name", "Казахстан"),
            "contact": f"{employer_name} | {raw.get('alternate_url', '')}",
            "url": raw.get("alternate_url", ""),
            "source": "HeadHunter",
        }

        log.debug("Извлечена вакансия: '%s' в %s", vacancy["title"], vacancy["location"])
        return vacancy

    except Exception as e:
        log.error("Ошибка извлечения вакансии id=%s: %s", raw.get("id"), e)
        return None


# ---- Главная функция парсинга ----

def parse_hh() -> list[dict]:
    """
    Основной парсер. Обходит все специализации и регионы.
    Берёт вакансии опубликованные с момента последнего успешного парсинга.
    Возвращает список вакансий в едином формате.
    """
    all_vacancies = []
    seen_ids = set()

    # Читаем время последнего парсинга ОДИН РАЗ для всего запуска
    date_from = get_last_run_time()

    log.info("=== Начало парсинга HeadHunter ===")
    log.info("Берём вакансии опубликованные с: %s", date_from)
    log.info("Специализаций: %d | Регионов: %d", len(HH_SPECIALIZATIONS), len(HH_AREAS))

    for role_name, query in HH_SPECIALIZATIONS.items():
        for city, area_id in HH_AREAS.items():
            log.info("Ищем: '%s' в '%s' (area_id=%d)", role_name, city, area_id)

            for page in range(HH_MAX_PAGES):
                # Передаём date_from в каждый запрос
                data = fetch_vacancies_page(query, area_id, page, date_from)

                if not data:
                    log.warning("Нет ответа от API для '%s' / '%s' стр.%d", role_name, city, page)
                    break

                items = data.get("items", [])
                total_pages = data.get("pages", 1)

                if not items:
                    log.info("Новых вакансий нет: '%s' / '%s'", role_name, city)
                    break

                log.info("Найдено %d вакансий на стр.%d (всего страниц: %d)", len(items), page, total_pages)

                for raw in items:
                    vacancy_id = raw.get("id")
                    if vacancy_id in seen_ids:
                        continue
                    seen_ids.add(vacancy_id)

                    vacancy = extract_vacancy(raw)
                    if vacancy:
                        all_vacancies.append(vacancy)

                if page >= total_pages - 1:
                    break

                time.sleep(0.5)

    log.info("=== Парсинг завершён. Извлечено: %d вакансий ===", len(all_vacancies))
    save_last_run_time()
    return all_vacancies
