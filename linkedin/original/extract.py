import re
import random
import time
from typing import List, Tuple, Optional

from playwright.sync_api import Page

from linkedin.original.utils import safe_goto, is_bad_redirect, sleep_jitter
from linkedin.text import clean_description, extract_email
from linkedin.models import Job

from linkedin.original.patterns import _HYBRID_PATTERNS, _REMOTE_PATTERNS, _OFFICE_PATTERNS

def normalize_spaces(text: str) -> str:
    """Нормализует пробелы и переносы строк."""
    return re.sub(r"\s+", " ", (text or "")).strip()


def normalize_profile_url(url: str) -> str:
    """Приводит ссылку на профиль LinkedIn к единому виду."""
    url = (url or "").strip()
    if not url:
        return ""

    # Отбрасываем параметры и фрагменты
    for sep in ("?", "#"):
        if sep in url:
            url = url.split(sep, 1)[0]

    # Добавляем протокол/домен при необходимости
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("/"):
        url = "https://www.linkedin.com" + url
    elif not url.startswith("http"):
        url = "https://" + url

    # Нормализуем хвост /in/
    if "/in/" in url and not url.endswith("/"):
        url += "/"

    return url


def human_scroll(page, steps=6, px=800, delay_ms=450):
    for _ in range(steps):
        page.mouse.wheel(0, px)
        page.wait_for_timeout(delay_ms)


def click_expandable_text_button(page) -> bool:
    btn = page.locator('button[data-testid="expandable-text-button"]').first
    if btn.count() == 0:
        return False

    try:
        btn.scroll_into_view_if_needed(timeout=5000)
    except Exception:
        pass

    inner = btn.locator('span[style*="pointer-events: auto"]').first
    if inner.count() > 0:
        try:
            inner.click(timeout=3000)
            page.wait_for_timeout(800)
            return True
        except Exception:
            pass

    try:
        handle = btn.element_handle()
        if handle:
            page.evaluate(
                """(b) => {
                    b.removeAttribute('aria-hidden');
                    b.style.pointerEvents = 'auto';
                    const s = b.querySelector('span[style*="pointer-events: auto"]') || b.querySelector('span');
                    if (s) s.click();
                    else b.click();
                }""",
                handle
            )
            page.wait_for_timeout(800)
            return True
    except Exception:
        pass

    return False


def extract_between(text: str, start_markers: List[str], end_markers: List[str]) -> str:
    if not text:
        return ""

    start_pos = -1
    for sm in start_markers:
        i = text.find(sm)
        if i != -1:
            start_pos = i + len(sm)
            break
    if start_pos == -1:
        return ""

    tail = text[start_pos:]

    end_pos = None
    for em in end_markers:
        j = tail.find(em)
        if j != -1:
            end_pos = j
            break

    chunk = tail if end_pos is None else tail[:end_pos]
    return normalize_spaces(chunk)


def parse_email(text: str) -> str:
    return extract_email(text)


def scrape_job_description(page) -> str:
    page.wait_for_timeout(900)
    human_scroll(page, steps=3, px=700, delay_ms=300)
    click_expandable_text_button(page)

    main_txt = ""
    try:
        main_txt = page.locator("main").first.inner_text(timeout=4000)
    except Exception:
        try:
            main_txt = page.locator("body").inner_text(timeout=4000)
        except Exception:
            return ""

    main_txt = normalize_spaces(main_txt)

    # Попытка 1 — вырезаем между маркерами начала и конца
    desc = extract_between(
        main_txt,
        start_markers=["Об этой вакансии", "About this job"],
        end_markers=[
            "О компании", "About the company",
            "© LinkedIn", "Похожие вакансии", "Similar jobs",
            "Отправлять оповещения", "Send me alerts",
            "Выполняйте поиск вакансий",
            "Попробовать Premium", "Откл.",
        ]
    )

    # Попытка 2 — только маркеры конца
    if not desc:
        desc = extract_between(
            main_txt,
            start_markers=["Об этой вакансии", "About this job"],
            end_markers=[
                "Отправлять оповещения", "Send me alerts",
                "© LinkedIn", "Выполняйте поиск вакансий",
                "Попробовать Premium", "Откл.",
            ]
        )

    # Попытка 3 — маркеры не найдены вообще, берём весь текст
    if not desc:
        desc = main_txt
    
    # Финальная очистка мусора во всех случаях
    trash_patterns = [
        r"Откл\.\s*Выполняйте.*",
        r"Отправлять\s+оповещения\s+о\s+похожих\s+вакансиях.*",
        r"Выполняйте\s+поиск\s+вакансий\s+быстрее.*",
        r"Попробовать\s+Premium.*",
        r"Sultana\s+и\s+миллионы.*",
        r"Бесплатная\s+пробная\s+подписка.*",
        r"©\s*LinkedIn.*",
        r"Send\s+me\s+alerts.*",
        r"Мы\s+отправим\s+вам\s+напоминание.*",
        r"Получите\s+доступ\s+к\s+статистике.*",
        r"Отменить\s+подписку\s+можно.*",
    ]
    for pattern in trash_patterns:
        desc = re.sub(pattern, "", desc, flags=re.IGNORECASE).strip()

    return desc
    



def scrape_recruiter(page) -> Tuple[str, str]:
    # Немного уменьшаем количество и длительность скроллов
    human_scroll(page, steps=5, px=850, delay_ms=350)

    recruiter_profile = ""
    recruiter_name = ""

    links = page.locator('a[href*="/in/"], a[href*="linkedin.com/in/"]')
    for i in range(min(links.count(), 60)):
        href = links.nth(i).get_attribute("href") or ""
        if "/in/" in href:
            recruiter_profile = normalize_profile_url(href)
            try:
                recruiter_name = normalize_spaces(links.nth(i).inner_text(timeout=1500))
            except Exception:
                recruiter_name = ""
            break

    return recruiter_name, recruiter_profile


def try_contact_info_via_overlay(page, recruiter_profile: str) -> Optional[dict]:
    overlay_url = recruiter_profile.rstrip("/") + "/overlay/contact-info/"
    safe_goto(page, overlay_url)
    page.wait_for_timeout(800)

    cur = (page.url or "").lower()
    if "login" in cur or "checkpoint" in cur or "authwall" in cur:
        return None

    try:
        page.wait_for_selector("section.pv-contact-info", timeout=8000)
    except Exception:
        return None

    section = page.locator("section.pv-contact-info").first
    try:
        raw = section.inner_text(timeout=4000)
    except Exception:
        raw = ""

    raw = normalize_spaces(raw)
    if not raw:
        return None

    return {
        "public_profile_url": recruiter_profile,
        "email": parse_email(raw),
        "raw": raw,
    }


def click_contact_info_and_read_modal(page, recruiter_profile: str) -> Optional[dict]:
    safe_goto(page, recruiter_profile)
    page.wait_for_timeout(1000)

    page.mouse.wheel(0, 500)
    page.wait_for_timeout(400)

    selectors = [
        'a#top-card-text-details-contact-info',
        'a[data-control-name="topcard_contact_info"]',
        'a:has-text("Контактные сведения")',
        'a:has-text("Contact info")',
        'button:has-text("Контактные сведения")',
        'button:has-text("Contact info")',
    ]

    clicked = False
    for sel in selectors:
        loc = page.locator(sel).first
        if loc.count() == 0:
            continue
        try:
            loc.click(timeout=3500)
            clicked = True
            break
        except Exception:
            continue

    if not clicked:
        return None

    try:
        page.wait_for_selector("section.pv-contact-info", timeout=8000)
    except Exception:
        return None

    section = page.locator("section.pv-contact-info").first
    try:
        raw = section.inner_text(timeout=4000)
    except Exception:
        raw = ""

    raw = normalize_spaces(raw)
    if not raw:
        return None

    info = {
        "public_profile_url": recruiter_profile,
        "email": parse_email(raw),
        "raw": raw,
    }

    for close_sel in ['button[aria-label="Dismiss"]', 'button[aria-label="Закрыть"]']:
        try:
            page.locator(close_sel).first.click(timeout=1500)
            break
        except Exception:
            pass

    return info


def scrape_contact_info(page, recruiter_profile: str) -> dict:
    info = try_contact_info_via_overlay(page, recruiter_profile)
    if info:
        return info

    info = click_contact_info_and_read_modal(page, recruiter_profile)
    if info:
        return info

    return {"public_profile_url": recruiter_profile, "email": "", "raw": ""}

def extract_work_format(description: str) -> str:
    text = description.lower()
    
    # Идем строго по приоритетам
    for pattern in _HYBRID_PATTERNS:
        if pattern.search(text):
            return "hybrid"

    for pattern in _REMOTE_PATTERNS:
        if pattern.search(text):
            return "remote"

    for pattern in _OFFICE_PATTERNS:
        if pattern.search(text):
            return "office"

    return ""

# =========================
# MAIN EXTRACTOR (replaced)
# =========================

def extract_job_from_view(page, job_url: str, city: str) -> Optional[Job]:
    safe_goto(page, job_url)
    # Короткая пауза после перехода к вакансии — дальше полагаемся на scroll/життер
    page.wait_for_timeout(800)

    # LinkedIn anti-bot
    if is_bad_redirect(page.url):
        print(f"[!] Redirected: {page.url} — cooling down...")
        time.sleep(random.uniform(8, 15))
        return None

    if "/jobs/view/" not in (page.url or ""):
        return None

    sleep_jitter()

    # Title
    title = ""
    try:
        h1 = page.locator("h1").first
        title = ((h1.text_content() or "").strip())
    except Exception:
        pass


    if not title:
        try:
            pt = (page.title() or "").strip()
            if pt:
                title = pt.split("|")[0].strip()
        except Exception:
            pass

    if (title or "").strip().lower() in ["управляйте своими уведомлениями", "manage your notifications"]:
        return None
    
    # Company
    company = ""

    # Способ 1 — через селекторы CSS
    try:
        for selector in [
            '.job-details-jobs-unified-top-card__company-name a',
            '.topcard__org-name-link',
            '.job-details-jobs-unified-top-card__primary-description-without-tagline a',
            'a[data-tracking-control-name="public_jobs_topcard-org-name"]',
            '.jobs-unified-top-card__company-name a',
            'div.job-details-jobs-unified-top-card__primary-description a',
        ]:
            el = page.locator(selector).first
            if el.count() > 0:
                text = (el.text_content() or "").strip()
                if text:
                    company = text
                    break
    except Exception:
        pass

    # Способ 2 — из заголовка вкладки браузера
    # Формат заголовка LinkedIn: "Название вакансии | Компания | LinkedIn"
    if not company:
        try:
            page_title = (page.title() or "").strip()
            parts = page_title.split("|")
            if len(parts) >= 2:
                company = parts[1].strip()
                # Убираем "LinkedIn" если вдруг попало
                if company.lower() == "linkedin":
                    company = parts[2].strip() if len(parts) >= 3 else ""
        except Exception:
                pass

    # Способ 3 — из текста страницы после заголовка h1
    if not company:
        try:
            els = page.locator('h1 + * a, h1 ~ div a').all()
            for el in els[:5]:
                text = (el.text_content() or "").strip()
                if text and len(text) > 2 and "linkedin" not in text.lower():
                    company = text
                    break
        except Exception:
            pass


    # Better description
    description = scrape_job_description(page)
    description = clean_description(description)

    if not title or not description or len(description) < 40:
        return None
    
    # Work format
    work_format = extract_work_format(description)

    # Recruiter + contact info
    recruiter_name, recruiter_profile = scrape_recruiter(page)
    contact_info = {"public_profile_url": "", "email": "", "raw": ""}

    if recruiter_profile:
        contact_info = scrape_contact_info(page, recruiter_profile)

    # email HR
    hr_email = (contact_info.get("email") or "").strip()
    if not hr_email:
        hr_email = extract_email(description)

    # linkedin HR
    hr_linkedin = recruiter_profile or ""

    return Job(
        job_url=job_url,
        title=title,
        company=company,
        description=description,
        salary="не указана",
        location=city,
        work_format=work_format,
        hr_email=hr_email,
        hr_linkedin=hr_linkedin,
        source="LinkedIn",
    )
