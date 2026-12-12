"""PostgreSQL backend for the existing training_store queries."""
import os
import re
import sqlite3
from contextlib import contextmanager
from types import SimpleNamespace

import psycopg
from psycopg.rows import dict_row


def connect():
    conn = psycopg.connect(host=os.environ["AGENT_DB_HOST"], port=5432,
        user="postgres." + os.environ["AGENT_DB_REF"], password=os.environ["AGENT_DB_PASSWORD"],
        dbname="postgres", sslmode="require", connect_timeout=12, prepare_threshold=None,
        row_factory=dict_row)
    conn.execute("SET search_path TO agent_edition")
    return conn


UPSERT = {
    "agent_settings": "(key) DO UPDATE SET value=excluded.value",
    "tester_credentials": "(user_id) DO UPDATE SET salt=excluded.salt,password_hash=excluded.password_hash",
    "sensor_calibrations": """(device_id,zone) DO UPDATE SET gpio=excluded.gpio,
        baseline=excluded.baseline,press_threshold=excluded.press_threshold,
        release_threshold=excluded.release_threshold,updated_at=excluded.updated_at""",
}


class Store:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=()):
        sql = sql.strip()
        if sql == "BEGIN IMMEDIATE":
            return self.conn.execute("LOCK TABLE training_events IN SHARE ROW EXCLUSIVE MODE")
        if sql.startswith("INSERT OR IGNORE"):
            sql = sql.replace("INSERT OR IGNORE", "INSERT", 1) + " ON CONFLICT DO NOTHING"
        if sql.startswith("INSERT OR REPLACE"):
            sql = sql.replace("INSERT OR REPLACE", "INSERT", 1)
            sql += " ON CONFLICT " + UPSERT[sql.split()[2]]
        returning = re.match(r"INSERT INTO (users|caregivers|reports|training_plans)\b", sql)
        if returning:
            sql += " RETURNING id"
        sql = re.sub(r'\b(stimulusColor|stimulusShape|stimulusWord|isIncongruent|optionOrder)\b', r'"\1"', sql)
        values = tuple(int(x) if isinstance(x, bool) else x for x in params)
        try:
            cur = self.conn.execute(sql.replace("%", "%%").replace("?", "%s"), values)
        except psycopg.IntegrityError as exc:
            raise sqlite3.IntegrityError("constraint violation") from exc
        if returning:
            return SimpleNamespace(lastrowid=cur.fetchone()["id"])
        return cur


@contextmanager
def postgres_database():
    with connect() as conn:
        yield Store(conn)
