
from __future__ import annotations

import logging, os, time

import psycopg

from psycopg.rows import dict_row

log = logging.getLogger("db")

def _kwargs() -> dict:

return dict(
        host=os.getenv("DB_HOST", "db"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "feedback"),
        user=os.getenv("POSTGRES_USER", "feedback"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
        connect_timeout=3, row_factory=dict_row,
    )


def connect():
    return psycopg.connect(**_kwargs())


def wait_for_db(attempts: int = 30, delay: float = 2.0) -> None:
    for i in range(1, attempts + 1):
        try:
            with connect() as conn, conn.cursor() as cur:
                cur.execute("SELECT 1")
            log.info("БД доступна: %s:%s (попытка %s)", _kwargs()["host"], _kwargs()["port"], i)
            return
        except Exception as exc:
            log.warning("БД ещё недоступна, попытка %s/%s: %s", i, attempts, exc)
            time.sleep(delay)
    raise RuntimeError("База данных недоступна после всех попыток")


def init_db() -> None:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id         SERIAL PRIMARY KEY,
                text       TEXT        NOT NULL,
                category   TEXT        NOT NULL,
                sentiment  TEXT        NOT NULL,
                priority   TEXT        NOT NULL,
                confidence REAL        NOT NULL,
                keywords   TEXT        NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
    log.info("Таблица feedback готова")


def save_feedback(text: str, result: dict) -> dict:
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO feedback (text, category, sentiment, priority, confidence, keywords)
               VALUES (%s,%s,%s,%s,%s,%s) RETURNING id, created_at""",
            (text, result["category"], result["sentiment"], result["priority"],
             result["confidence"], ", ".join(result["matched_keywords"])),
        )
        return cur.fetchone()


def list_feedback(limit: int = 20) -> list[dict]:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, text, category, sentiment, priority, confidence, created_at
                       FROM feedback ORDER BY id DESC LIMIT %s""", (limit,))
        return cur.fetchall()


def stats() -> dict:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) AS total FROM feedback")
        total = cur.fetchone()["total"]
        cur.execute("SELECT category, count(*) AS n FROM feedback GROUP BY category ORDER BY n DESC")
        by_category = cur.fetchall()
        cur.execute("SELECT sentiment, count(*) AS n FROM feedback GROUP BY sentiment ORDER BY n DESC")
        by_sentiment = cur.fetchall()
    return {"total": total, "by_category": by_category, "by_sentiment": by_sentiment}


def db_info() -> dict:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT version() AS v")
        version = cur.fetchone()["v"].split(",")[0]
        cur.execute("SELECT count(*) AS n FROM feedback")
        rows = cur.fetchone()["n"]
    return {"connection": f"api -> {_kwargs()['host']}:{_kwargs()['port']}",
            "database": _kwargs()["dbname"], "server_version": version, "rows_in_feedback": rows}
