# main.py — запускает оба парсера последовательно
from shared.storage import get_storage, close_storage

def main():
    print("=" * 50)
    print("ЗАПУСК ОБЪЕДИНЁННОГО ПАРСЕРА")
    print("=" * 50)

    get_storage()

    total_new = 0

    # ---- 1. HH парсер ----
    try:
        from hh.parser_hh import parse_hh
        print("\n>>> Запускаем HH парсер...")
        hh_vacancies = parse_hh()

        storage = get_storage()
        for v in hh_vacancies:
            contact = v.get("contact", "")
            is_new = storage.save_raw(
                source="HeadHunter",
                title=v.get("title", ""),
                company_name_raw=v.get("contact", "").split(" | ")[0],
                location=v.get("location", ""),
                url=v.get("url", ""),
                description=v.get("description", ""),
                salary=v.get("salary", ""),
                work_format="",
                contact=contact,
            )
            if is_new:
                total_new += 1

        print(f"[+] HH завершён")

    except Exception as e:
        print(f"[-] Ошибка HH парсера: {e}")

    # ---- 2. LinkedIn парсер ----
    try:
        from linkedin.original.runner import run as run_linkedin

        print("\n>>> Запускаем LinkedIn парсер...")
        jobs = run_linkedin()
        total_new += len(jobs)
        print(f"[+] LinkedIn завершён")

    except Exception as e:
        print(f"[-] Ошибка LinkedIn парсера: {e}")

    # ---- 3. Cleaner — грязный → чистый пул ----
    try:
        from shared.cleaner import run_cleaner
        print("\n>>> Запускаем очистку данных...")
        new_clean = run_cleaner()
        print(f"[+] Очистка завершена. В чистый пул добавлено: {new_clean}")

    except Exception as e:
        print(f"[-] Ошибка cleaner: {e}")

    # ---- Финал ----
    close_storage()
    print("\n" + "=" * 50)
    print(f"ГОТОВО. Всего новых вакансий: {total_new}")
    print("=" * 50)


if __name__ == "__main__":
    main()