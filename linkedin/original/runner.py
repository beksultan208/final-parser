import random
import time
from typing import List, Set, Tuple

from playwright.sync_api import sync_playwright

from linkedin.original.config import ROLES, ROLE_KEYWORDS, RETRY_ATTEMPTS, RETRY_DELAYS_SEC, GEO_IDS
from shared.dedup_key import dedup_key
from linkedin.original.browser import create_context_and_page
from linkedin.original.collect import collect_job_links
from linkedin.original.extract import extract_job_from_view
from linkedin.original.urls import build_search_url
from linkedin.original.utils import safe_goto, is_bad_redirect, is_logged_in, sleep_jitter
from linkedin.models import Job
from shared.storage import get_storage, close_storage


def run() -> List[Job]:
    all_jobs: List[Job] = []
    seen_keys: Set[Tuple[str, str]] = set()
    processed_urls: Set[str] = set()

    # Подключаемся к БД в начале, чтобы таблица была создана и соединение открыто
    get_storage()

    with sync_playwright() as p:
        context, page = create_context_and_page(p)

        for city_name, geo_id in GEO_IDS.items():
            print(f"\n==============================")
            print(f"[+] CITY: {city_name}")
            print(f"==============================")

            for current_role in ROLES:
                search_url = build_search_url(current_role, geo_id)

                print(f"\n[+] Role: {current_role}")
                print(f"[+] Open search: {search_url}")

                safe_goto(page, search_url)
                try:
                    print("SEARCH page title:", page.title())
                except Exception:
                    pass

                sleep_jitter()

                if not is_logged_in(page):
                    print("\n[!] LinkedIn просит логин.")
                    print("    Залогинься вручную в открывшемся окне, затем нажми Enter в консоли.")
                    input("Press Enter after login...")
                    safe_goto(page, search_url)
                    sleep_jitter()

                links = collect_job_links(page)
                links = list(dict.fromkeys(links))
                print(f"[+] Collected links: {len(links)} (unique)")

                role_keywords = ROLE_KEYWORDS.get(current_role, [])

                for i, job_url in enumerate(links, start=1):
                    if job_url in processed_urls:
                        continue
                    processed_urls.add(job_url)

                    if i % 5 == 0:
                        print("[+] Cooling pause...")
                        # Чуть сокращаем паузу, но оставляем рандом и «отдых»
                        time.sleep(random.uniform(4, 8))

                    job = None
                    last_err = None

                    for attempt in range(RETRY_ATTEMPTS):
                        try:
                            sleep_jitter()
                            job = extract_job_from_view(page, job_url, city_name)
                            break
                        except Exception as e:
                            last_err = e
                            time.sleep(RETRY_DELAYS_SEC[min(attempt, len(RETRY_DELAYS_SEC) - 1)])

                    if not job:
                        if is_bad_redirect(page.url):
                            print(f"[-] Skip (redirected): {job_url} -> {page.url}")
                        else:
                            print(f"[-] Skip (failed/empty): {job_url} ({last_err})")
                        continue

                    # Role filter (по title + description)
                    text_for_role = job.title.lower()
                    if role_keywords and not any(k in text_for_role for k in role_keywords):
                        print(f"[-] Filtered out by role: {job.title}")
                        continue

                    # Dedup
                    key = dedup_key(job.description, job.hr_email or job.hr_linkedin or job.job_url)
                    if key in seen_keys:
                        print(f"[=] Duplicate: {job.title}")
                        continue

                    seen_keys.add(key)
                    all_jobs.append(job)
                    print(f"[+] Added: {job.title} | {job.location}")

                    # Сохраняем в PostgreSQL
                    try:
                        storage = get_storage()
                        is_new = storage.save_raw(
                            source="LinkedIn",
                            title=job.title,
                            company_name_raw=job.company,
                            location=job.location,
                            url=job.job_url,
                            description=job.description,
                            salary=job.salary,
                            work_format=getattr(job, "work_format", ""),
                            contact=" | ".join([c for c in [job.hr_email, job.hr_linkedin, job.job_url] if c]),
                        )
                        if not is_new:
                            all_jobs.remove(job)
                    except Exception as e:
                        print(f"[-] Ошибка при сохранении в БД: {e}")

        context.close()

    # Финализируем работу с БД (финальный commit и закрытие соединения)

    return all_jobs


