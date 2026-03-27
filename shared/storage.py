import os
import psycopg2
from dotenv import load_dotenv
from shared.dedup_key import dedup_key

load_dotenv()

DB_HOST     = os.getenv("DB_HOST", "localhost")
DB_PORT     = int(os.getenv("DB_PORT", "5432"))
DB_NAME     = os.getenv("DB_NAME", "hh_vacancies")
DB_USER     = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

RAW_TABLE   = os.getenv("RAW_TABLE", "job_posting_sources")
CLEAN_TABLE = os.getenv("CLEAN_TABLE", "job_postings")


class SharedStorage:
    def __init__(self):
        self.conn = None
        self.cursor = None
        self.batch_size = 10
        self.batch_count = 0

    def connect(self):
        if self.conn is None or self.conn.closed:
            self.conn = psycopg2.connect(
                host=DB_HOST, port=DB_PORT,
                dbname=DB_NAME, user=DB_USER, password=DB_PASSWORD
            )
            self.cursor = self.conn.cursor()
            self._init_tables()
            print(f"[+] Подключено к PostgreSQL")

    def _init_tables(self):
        self.cursor.execute(f"""
            CREATE TABLE IF NOT EXISTS {RAW_TABLE} (
                id               SERIAL PRIMARY KEY,
                source           VARCHAR(64) NOT NULL,
                title            TEXT,
                company_name_raw TEXT,
                location         TEXT,
                url              TEXT,
                description      TEXT,
                salary           TEXT,
                work_format      TEXT,
                contact          TEXT,
                desc200          VARCHAR(200),
                fingerprint      VARCHAR(512) NOT NULL,
                created_at       TIMESTAMPTZ DEFAULT NOW(),
                updated_at       TIMESTAMPTZ DEFAULT NOW(),
                UNIQUE (fingerprint)
            )
        """)

        self.cursor.execute(f"""
            CREATE TABLE IF NOT EXISTS {CLEAN_TABLE} (
                id               SERIAL PRIMARY KEY,
                source           VARCHAR(64) NOT NULL,
                title            TEXT,
                title_norm       TEXT,
                company_name_raw TEXT,
                company_norm     TEXT,
                location         TEXT,
                url              TEXT,
                description      TEXT,
                salary           TEXT,
                work_format      TEXT,
                contact          TEXT,
                contact_norm     VARCHAR(512),
                desc200          VARCHAR(200),
                created_at       TIMESTAMPTZ DEFAULT NOW(),
                updated_at       TIMESTAMPTZ DEFAULT NOW()
            )
        """)
        self.conn.commit()

    def save_raw(self, source, title, company_name_raw, location, url,
                 description, salary, work_format, contact) -> bool:
        self._ensure_connected()
        desc200, contact_norm = dedup_key(description, contact)
        fingerprint = f"{desc200}|{contact_norm}"[:512]
        try:
            self.cursor.execute(f"""
                INSERT INTO {RAW_TABLE}
                    (source, title, company_name_raw, location, url,
                     description, salary, work_format, contact,
                     desc200, fingerprint)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (fingerprint)
                DO UPDATE SET updated_at = NOW()
                RETURNING (xmax = 0)
            """, (source, title, company_name_raw, location, url,
                  description, salary, work_format, contact,
                  desc200, fingerprint))
            row = self.cursor.fetchone()
            is_new = bool(row[0]) if row else False
            self._maybe_commit()
            return is_new
        except psycopg2.Error as e:
            print(f"[-] Ошибка save_raw: {e}")
            self.conn.rollback()
            raise

    def finalize(self):
        if self.conn and not self.conn.closed:
            if self.batch_count > 0:
                self.conn.commit()
            self.cursor.close()
            self.conn.close()
            print("[+] Соединение с PostgreSQL закрыто")

    def _ensure_connected(self):
        if self.conn is None or self.conn.closed:
            self.connect()

    def _maybe_commit(self):
        self.batch_count += 1
        if self.batch_count >= self.batch_size:
            self.conn.commit()
            self.batch_count = 0


_storage = None

def get_storage() -> SharedStorage:
    global _storage
    if _storage is None:
        _storage = SharedStorage()
        _storage.connect()
    return _storage

def close_storage():
    global _storage
    if _storage:
        _storage.finalize()
        _storage = None