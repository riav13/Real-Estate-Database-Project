import os
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()


def get_connection():
    return psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "real_estate"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
        sslmode=os.getenv("DB_SSLMODE", "prefer"),
        row_factory=dict_row,
    )


def run_query(sql, params=None):
    try:
        with get_connection() as conn:
            return conn.execute(sql, params).fetchall()
    except Exception as error:
        print("Database error:", error)
        return []


def run_one(sql, params=None):
    rows = run_query(sql, params)
    return rows[0] if rows else None


def run_change(sql, params=None):
    with get_connection() as conn:
        cur = conn.execute(sql, params)
        row = cur.fetchone() if cur.description else None
        conn.commit()
        return row


def run_together(steps):
    with get_connection() as conn:
        with conn.transaction():
            for sql, params in steps:
                conn.execute(sql, params)
