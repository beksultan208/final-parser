import re

def normalize_text(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"[^\w\s@+.$-]", "", s, flags=re.UNICODE)
    return s

def dedup_key(description: str, contact: str):
    desc200 = normalize_text(description)[:200]
    contact_norm = normalize_text(contact)
    return desc200, contact_norm