# test_parse.py — тестовый запуск без БД, сохраняет в JSON
import json
import os
from datetime import datetime

SAVE_HH = True        # True = тестируем HH
SAVE_LINKEDIN = True  # True = тестируем LinkedIn

output_dir = "output"
os.makedirs(output_dir, exist_ok=True)
timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")


# ---- Тест HH ----
if SAVE_HH:
    print(">>> Запускаем HH парсер...")
    from hh.parser_hh import parse_hh
    vacancies = parse_hh()

    path = os.path.join(output_dir, f"hh_{timestamp}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(vacancies, f, ensure_ascii=False, indent=2)

    print(f"\n[+] HH готово. Найдено: {len(vacancies)} вакансий")
    print(f"[+] Сохранено в: {path}")

    # Превью первых 3 вакансий
    print("\n--- Превью ---")
    for v in vacancies[:3]:
        print(f"  Название:  {v.get('title')}")
        print(f"  Компания:  {v.get('contact', '').split(' | ')[0]}")
        print(f"  Зарплата:  {v.get('salary')}")
        print(f"  Город:     {v.get('location')}")
        print(f"  Ссылка:    {v.get('url')}")
        print()


# ---- Тест LinkedIn ----
if SAVE_LINKEDIN:
    print(">>> Запускаем LinkedIn парсер...")
    from linkedin.original.runner import run as run_linkedin
    jobs = run_linkedin()

    # Конвертируем dataclass в словарь
    jobs_list = []
    for job in jobs:
        jobs_list.append({
            "title":       job.title,
            "company":     job.company,
            "description": job.description,
            "salary":      job.salary,
            "location":    job.location,
            "work_format": job.work_format,
            "url":         job.job_url,
            "hr_email":    job.hr_email,
            "hr_linkedin": job.hr_linkedin,
            "source":      job.source,
        })

    path = os.path.join(output_dir, f"linkedin_{timestamp}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(jobs_list, f, ensure_ascii=False, indent=2)

    print(f"\n[+] LinkedIn готово. Найдено: {len(jobs_list)} вакансий")
    print(f"[+] Сохранено в: {path}")

    # Превью первых 3 вакансий
    print("\n--- Превью ---")
    for v in jobs_list[:3]:
        print(f"  Название:  {v.get('title')}")
        print(f"  Компания:  {v.get('company')}")
        print(f"  Зарплата:  {v.get('salary')}")
        print(f"  Город:     {v.get('location')}")
        print(f"  Формат:    {v.get('work_format')}")
        print(f"  Ссылка:    {v.get('url')}")
        print()