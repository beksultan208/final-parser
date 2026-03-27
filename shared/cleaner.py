import re
import psycopg2
from shared.storage import get_storage, RAW_TABLE, CLEAN_TABLE
from shared.dedup_key import dedup_key

COMPANY_NOISE = [
    "ТОО", "АО", "ОАО", "ЗАО", "ООО",
    "Ltd.", "LLC", "Inc.", "Corp.", "GmbH",
    "КАЗ", "РК",
]


def normalize_title(title):
    if not title:
        return title
    lower = title.strip().lower()

    if any(k in lower for k in [
        "qa", "тестировщ", "тестирован", "quality assurance", "software testing"
    ]):
        return "QA Engineer"

    if any(k in lower for k in [
        "frontend", "front-end", "front end",
        "верстальщик", "разработчик интерфейс"
    ]):
        return "Frontend Developer"

    if any(k in lower for k in [
        "product manager", "product owner", "продакт менеджер",
        "менеджер по продукт", "продуктовый менеджер",
        "владелец продукта", "менеджер продукта",
    ]):
        return "Product Manager"

    if any(k in lower for k in [
        "project manager", "менеджер проект", "руководитель проект",
        "проектный менеджер", "delivery manager", "менеджер по проект",
    ]):
        return "Project Manager"

    if any(k in lower for k in [
        "ux/ui", "ui/ux", "продуктовый дизайнер",
        "product designer", "дизайнер интерфейс",
    ]):
        return "UX/UI Designer"

    return title.strip()


def normalize_company(company):
    if not company:
        return company
    result = company.strip()
    result = re.sub(r"\(.*?\)", "", result).strip()
    result = re.sub(r"«.*?»", "", result).strip()
    for noise in COMPANY_NOISE:
        result = re.sub(
            rf"\b{re.escape(noise)}\b", "", result, flags=re.IGNORECASE
        ).strip()
    result = re.sub(r"[,.\"\s]+$", "", result).strip()
    result = re.sub(r"\s+", " ", result).strip()
    return result


def run_cleaner():
    storage = get_storage()
    conn = storage.conn
    cursor = conn.cursor()
    new_count = 0

    cursor.execute(f"""
        SELECT r.id, r.source, r.title, r.company_name_raw,
               r.location, r.url, r.description, r.salary,
               r.work_format, r.contact, r.desc200
        FROM {RAW_TABLE} r
        WHERE NOT EXISTS (
            SELECT 1 FROM {CLEAN_TABLE} c
            WHERE c.url = r.url AND c.source = r.source
        )
    """)

    rows = cursor.fetchall()
    print(f"[cleaner] Найдено записей для обработки: {len(rows)}")

    for row in rows:
        (rid, source, title, company_name_raw,
         location, url, description, salary,
         work_format, contact, desc200) = row

        title_norm   = normalize_title(title)
        company_norm = normalize_company(company_name_raw)
        _, contact_norm = dedup_key(description or "", contact or "")


        # Уровень 2 — дедуп по title + company_norm + location
        cursor.execute(f"""
            SELECT id FROM {CLEAN_TABLE}
            WHERE title = %s AND company_norm = %s AND location = %s
        """, (title, company_norm, location))

        if cursor.fetchone():
            print(f"[cleaner] Дубликат (название+компания+город): {title} | {company_norm} | {location}")
            continue

        try:
            cursor.execute(f"""
                INSERT INTO {CLEAN_TABLE}
                    (source, title, title_norm, company_name_raw, company_norm,
                     location, url, description, salary, work_format,
                     contact, contact_norm, desc200)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (source, title, title_norm, company_name_raw, company_norm,
                  location, url, description, salary, work_format,
                  contact, contact_norm, desc200))
            new_count += 1

        except psycopg2.Error as e:
            print(f"[-] Ошибка (id={rid}): {e}")
            conn.rollback()
            continue

    conn.commit()
    print(f"[cleaner] Добавлено в чистый пул: {new_count}")
    return new_count