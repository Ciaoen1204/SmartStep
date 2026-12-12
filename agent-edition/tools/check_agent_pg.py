"""Pre-cutover FastAPI smoke test (requires httpx)."""
import os
import secrets
import uuid
import sys
from fastapi.testclient import TestClient
from dashboard import create_app
from training_store import database, use_postgres
from migrate_agent import migrate

if sys.argv[1:] != [os.environ["AGENT_DB_REF"]]:
    raise SystemExit("Specify target project ref")
os.environ["AGENT_POSTGRES"] = "1"
if not use_postgres():
    raise SystemExit("Unexpected SQLite override")
client = TestClient(create_app(None, "wifi"), client=("127.0.0.1", 50000))
key = str(uuid.uuid4())
path = "/api/training/session/" + key
creds = dict(code="Q"+secrets.token_hex(5).upper(), password=secrets.token_urlsafe(18))


def post(url, data):
    response = client.post(url, json=data)
    response.raise_for_status()
    return response.json()


uid = post("/api/login/register", creds)["id"]
try:
    client.cookies.clear()
    assert client.post("/api/login", json={**creds, "password":"wrong123"}).status_code == 401
    assert post("/api/login", creds)["id"] == uid
    assert client.get("/api/login/current").json()["user"]["id"] == uid
    print("login OK")
    post("/api/training/start", dict(id=key, user_id=uid, game_mode="fruit", difficulty="easy",
        input_mode="simulation", limit=30, ruleset="gonogo", format="10", pace=1))
    post(path+"/event", dict(task_id=1, target_zone="A", actual_zone="A", reaction_time=900, trial_type="go"))
    post(path+"/finish", dict(duration=12, status="completed"))
    row = client.get(path).json()
    assert row["user_id"] == uid and row["status"] == "completed"
    assert len(row["events"]) == 1 and row["events"][0]["reaction_time"] == 900
    print("training save and reload OK")
finally:
    with database() as db:
        db.execute("DELETE FROM training_events WHERE session_id=?", (key,))
        db.execute("DELETE FROM training_sessions WHERE id=? AND user_id=?", (key, uid))
        for table in ("tester_credentials","tester_sessions"):
            db.execute(f"DELETE FROM {table} WHERE user_id=?", (uid,))
        db.execute("DELETE FROM users WHERE id=? AND code=?", (uid, creds["code"]))
migrate(True)
