# ============================================================
# last_run.py — Сохранение и чтение времени последнего парсинга
# ============================================================
import json
import os
from datetime import datetime, timedelta
from hh.logger import get_logger

log = get_logger("last_run")

LAST_RUN_FILE = "last_run.json"


def get_last_run_time() -> str:
    """
    Читает время последнего успешного парсинга из файла.
    Если файл не существует (первый запуск) — берём последние 5 часов.
    Возвращает строку в формате ISO: "2024-01-15T10:00:00"
    """
    if os.path.exists(LAST_RUN_FILE):
        with open(LAST_RUN_FILE, "r") as f:
            data = json.load(f)
            last_time = data.get("last_run")
            log.info("Последний парсинг был: %s", last_time)
            return last_time

    # Первый запуск — берём последние 5 часов
    fallback = (datetime.now() - timedelta(hours=12)).strftime("%Y-%m-%dT%H:%M:%S")
    log.info("Файл last_run.json не найден (первый запуск). Берём с: %s", fallback)
    return fallback


def save_last_run_time():
    """
    Сохраняет текущее время как время последнего успешного парсинга.
    Вызывается в конце main.py после успешного завершения.
    """
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    with open(LAST_RUN_FILE, "w") as f:
        json.dump({"last_run": now}, f)
    log.info("Время парсинга сохранено: %s", now)
