"""Create the private schema and copy SQLite in one transaction."""
import sqlite3
import sys
from pathlib import Path
from collections import Counter
from dotenv import load_dotenv
import os
from postgres_store import connect

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
TABLES = "users devices training_sessions training_events sensor_calibrations caregivers agent_settings reports training_plans tester_credentials tester_sessions tester_names".split()


def migrate(verify_only):
    src = sqlite3.connect((ROOT / "data/training.sqlite3").as_uri() + "?mode=ro", uri=True)
    src.execute("BEGIN")
    if src.execute("pragma foreign_key_check").fetchone() or src.execute("pragma integrity_check").fetchall() != [('ok',)]:
        raise ValueError("SQLite integrity")
    if set(TABLES) != {r[0] for r in src.execute("select name from sqlite_master where type='table'")}:
        raise ValueError("Unexpected tables")
    with connect() as db:
        if not verify_only:
            db.execute(Path(__file__).with_name("agent_schema.sql").read_text(encoding="utf8"))
        for table in TABLES:
            cur = src.execute(f"SELECT * FROM {table}")
            cols = [item[0] for item in cur.description]
            rows = cur.fetchall()
            if not verify_only:
                with db.cursor().copy(f"COPY {table} FROM STDIN") as copy:
                    for row in rows:
                        copy.write_row(row)
                if table in ("users","training_events","caregivers","reports","training_plans"):
                    db.execute(f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), COALESCE(MAX(id),1), COUNT(*)>0) FROM {table}")
            result = db.execute(f"SELECT * FROM {table}", binary=True)
            remote = [tuple(r.values()) for r in result]
            if cols != [item.name for item in result.description] or Counter(rows) != Counter(remote):
                print([k for i,k in enumerate(cols) if Counter(r[i] for r in rows) != Counter(r[i] for r in remote)])
                raise ValueError(f"Mismatch: {table}")
            print(table, len(rows), "OK")
    src.close()


if __name__ == "__main__":
    if sys.argv[1:] not in (["copy", os.environ["AGENT_DB_REF"]], ["verify", os.environ["AGENT_DB_REF"]]):
        raise SystemExit("Specify copy or verify and the target project ref")
    migrate(sys.argv[1] == "verify")
