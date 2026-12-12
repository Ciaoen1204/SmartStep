"""SQLite 訓練紀錄。任務以場次與任務 ID 去重。"""

import csv
import io
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from login import current_tester
from fastapi.responses import Response
from pydantic import BaseModel, Field

Game = Literal["fruit", "forest", "garden", "animal", "daily", "color"]
Zone = Literal["A", "B", "C", "D"]
DB = Path(os.environ.get("STEP_MAT_DATABASE") or Path(__file__).resolve().parents[1] / "data" / "training.sqlite3")


class Start(BaseModel):
    id: UUID
    game_mode: Game
    difficulty: Literal["easy", "normal", "hard"]
    input_mode: Literal["hardware", "simulation"]
    limit: Literal[15, 20, 30, 45, 60, 90, 120, 180]
    ruleset: Literal["legacy", "cognitive", "gonogo"] = "legacy"
    format: Literal["timed", "practice", "10", "20", "30"] = "timed"
    assisted: bool = False
    user_id: int = Field(default=1, ge=1)
    pace: Literal[0.65, 0.8, 1, 1.5, 2] = 1


class Task(BaseModel):
    task_id: int = Field(ge=1, le=1000)
    target_zone: Zone
    actual_zone: Zone | None = None
    reaction_time: float | None = Field(default=None, ge=0, le=86400000, allow_inf_nan=False)
    sequence_complete: int = Field(default=0, ge=0, le=7)
    category: str | None = Field(default=None, max_length=40)
    question_id: str | None = Field(default=None, max_length=64)
    hint_used: bool = False
    awarded: bool = True
    trial_type: Literal["go", "nogo"] | None = None
    rule: Literal["color", "shape", "word"] | None = None
    stimulusWord: Literal["紅色", "藍色", "綠色", "黃色"] | None = None
    stimulusColor: Literal["紅色", "藍色", "綠色", "黃色"] | None = None
    stimulusShape: Literal["圓形", "三角形", "方形", "正方形", "星形", "心型"] | None = None
    isIncongruent: bool | None = None
    optionOrder: str | None = Field(default=None, pattern=r"^[ABCD]{4}$")


class Finish(BaseModel):
    duration: float = Field(ge=0, le=86400, allow_inf_nan=False)
    status: Literal["completed", "stopped"]


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def database():
    if use_postgres():
        from postgres_store import postgres_database
        with postgres_database() as db:
            yield db
        return
    with closing(sqlite3.connect(DB)) as connection, connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        yield connection


def use_postgres():
    return bool(os.getenv("AGENT_POSTGRES") == "1" and not os.getenv("STEP_MAT_DATABASE"))


def prepare():
    if use_postgres():
        with database() as db:
            db.execute("UPDATE training_sessions SET status='interrupted', ended_at=? WHERE status='active'", (now(),))
        return
    DB.parent.mkdir(exist_ok=True)
    with database() as db:
        db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY, device_name TEXT NOT NULL, ip_address TEXT,
                firmware_version TEXT, last_seen TEXT, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS training_sessions (
                id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
                device_id TEXT REFERENCES devices(id), game_mode TEXT NOT NULL,
                difficulty TEXT NOT NULL, input_mode TEXT NOT NULL, started_at TEXT NOT NULL,
                ended_at TEXT, duration REAL NOT NULL DEFAULT 0, time_limit INTEGER NOT NULL,
                status TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS training_start_idx ON training_sessions(started_at DESC);
            CREATE TABLE IF NOT EXISTS training_events (
                id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES training_sessions(id),
                task_id INTEGER NOT NULL, target_zone TEXT NOT NULL, actual_zone TEXT,
                event_type TEXT NOT NULL, is_correct INTEGER NOT NULL, reaction_time REAL,
                event_time TEXT NOT NULL, sequence_complete INTEGER NOT NULL DEFAULT 0,
                UNIQUE(session_id, task_id)
            );
            CREATE TABLE IF NOT EXISTS sensor_calibrations (
                device_id TEXT REFERENCES devices(id), zone TEXT, gpio INTEGER NOT NULL,
                baseline INTEGER NOT NULL, press_threshold INTEGER NOT NULL,
                release_threshold INTEGER NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY(device_id, zone)
            );
            CREATE TABLE IF NOT EXISTS caregivers (
                id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
                name TEXT NOT NULL, email TEXT NOT NULL, receive_reports INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );
        """)
        db.execute("INSERT OR IGNORE INTO users (id, name, created_at) VALUES (1, '本機使用者', ?)", (now(),))
        migrations = {
            "users": {"code": "TEXT", "active": "INTEGER NOT NULL DEFAULT 1"},
            "training_sessions": {"ruleset": "TEXT NOT NULL DEFAULT 'legacy'",
                                  "format": "TEXT NOT NULL DEFAULT 'timed'",
                                  "assisted": "INTEGER NOT NULL DEFAULT 0",
                                  "pace": "REAL NOT NULL DEFAULT 1"},
            "training_events": {"category": "TEXT", "question_id": "TEXT",
                                "hint_used": "INTEGER NOT NULL DEFAULT 0",
                                "awarded": "INTEGER NOT NULL DEFAULT 1",
                                "trial_type": "TEXT", "rule": "TEXT", "stimulusColor": "TEXT",
                                "stimulusShape": "TEXT", "stimulusWord": "TEXT", "isIncongruent": "INTEGER",
                                "optionOrder": "TEXT"},
        }
        for table, columns in migrations.items():
            present = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
            for column, declaration in columns.items():
                if column not in present:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {declaration}")
        # 舊場次都屬於 id=1「本機使用者」；其他使用者只存代碼（如 U01），不存真名。
        db.execute("UPDATE users SET code='LOCAL' WHERE id=1 AND code IS NULL")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_code_idx ON users(code)")
        db.execute("CREATE INDEX IF NOT EXISTS training_user_idx ON training_sessions(user_id, started_at)")
        db.execute("UPDATE training_sessions SET status='interrupted', ended_at=? WHERE status='active'", (now(),))


def summary(row, events):
    result = dict(row)
    score = combo = best = 0
    correct = wrong = timeouts = 0
    reactions = []
    zones = dict.fromkeys("ABCD", 0)
    sequences = []
    categories = {}
    hints = 0
    for event in events:
        hints += event["hint_used"]
        category = event["category"]
        if category:
            group = categories.setdefault(category, {"correct": 0, "total": 0})
            group["total"] += 1
            group["correct"] += event["is_correct"]
        zone = event["actual_zone"]
        if zone:
            zones[zone] += 1
        if event["is_correct"]:
            correct += 1
            combo += 1
            best = max(best, combo)
            if row["ruleset"] == "legacy":
                score += 10 + (5 if combo % 3 == 0 else 0)
            else:
                score += (10 if event["awarded"] else 0)
                score += 10 if row["game_mode"] == "fruit" and combo % 5 == 0 else 0
                score += 20 if event["sequence_complete"] else 0
            if event["reaction_time"] is not None:
                reactions.append(event["reaction_time"])
            if event["sequence_complete"]:
                sequences.append(event["sequence_complete"])
        else:
            combo = 0
            wrong += zone is not None
            timeouts += zone is None
    extra = {}
    if row["ruleset"] == "gonogo":
        go = [e for e in events if e["trial_type"] == "go"]
        nogo = [e for e in events if e["trial_type"] == "nogo"]
        hits = sum(e["is_correct"] for e in go)
        rejections = sum(e["is_correct"] for e in nogo)
        rate = lambda part, whole: round(part * 100 / whole, 1) if whole else None
        extra = dict(go_total=len(go), go_hits=hits, omissions=len(go) - hits,
                     nogo_total=len(nogo), correct_rejections=rejections, commissions=len(nogo) - rejections,
                     go_hit_rate=rate(hits, len(go)), omission_rate=rate(len(go) - hits, len(go)),
                     correct_rejection_rate=rate(rejections, len(nogo)),
                     commission_rate=rate(len(nogo) - rejections, len(nogo)))
    return dict(result, **extra, score=score, total_tasks=len(events), correct_count=correct,
                incorrect_count=wrong, timeout_count=timeouts,
                accuracy=round(correct * 100 / len(events), 1) if events else None,
                average_reaction_time=round(sum(reactions) / len(reactions)) if reactions else None,
                fastest_reaction_time=round(min(reactions)) if reactions else None,
                max_combo=best, zones=zones, sequence_count=len(sequences),
                longest_sequence=max(sequences, default=0), categories=categories,
                hint_count=hints, first_accuracy=round(correct * 100 / (correct + wrong), 1) if correct + wrong else None)


def events_for(db, key):
    return db.execute("SELECT * FROM training_events WHERE session_id=? ORDER BY task_id", (key,)).fetchall()


def session_for(db, key):
    row = db.execute("SELECT * FROM training_sessions WHERE id=?", (key,)).fetchone()
    if row is None:
        raise HTTPException(404, "找不到場次")
    return row


def history(game_mode=None, input_mode=None, date=None, difficulty=None, user_id=None):
    query = ("SELECT s.*, u.code AS user_code FROM training_sessions s JOIN users u ON u.id = s.user_id"
             " WHERE s.status <> 'active'")
    params = []
    for column, value in (("game_mode", game_mode), ("input_mode", input_mode), ("difficulty", difficulty),
                          ("user_id", user_id)):
        if value:
            query += f" AND s.{column}=?"
            params.append(value)
    if date:
        if use_postgres():
            query += " AND to_char(s.started_at::timestamptz AT TIME ZONE 'Asia/Taipei','YYYY-MM-DD')=?"
        else:
            query += " AND substr(datetime(s.started_at,'+8 hours'),1,10)=?"
        params.append(date)
    with database() as db:
        return [summary(row, events_for(db, row["id"])) for row in
                db.execute(query + " ORDER BY s.started_at DESC", params)]


def register_training(app: FastAPI):
    @app.post("/api/training/start")
    def start(body: Start, request: Request):
        key = str(body.id)
        with database() as db:
            tester = current_tester(db, request)
            body = body.model_copy(update={"user_id": tester["id"]})
            user = db.execute("SELECT active FROM users WHERE id=?", (body.user_id,)).fetchone()
            if user is None or not user["active"]:
                raise HTTPException(422, "找不到這位使用者或已停用")
            db.execute("""INSERT OR IGNORE INTO training_sessions
                       (id,user_id,game_mode,difficulty,input_mode,started_at,time_limit,status,ruleset,format,assisted,pace)
                       VALUES (?,?,?,?,?,?,?,'active',?,?,?,?)""",
                       (key, body.user_id, body.game_mode, body.difficulty, body.input_mode, now(), body.limit,
                        body.ruleset,body.format,body.assisted,body.pace))
            row = session_for(db, key)
            if (row["game_mode"], row["difficulty"], row["input_mode"], row["time_limit"],row["ruleset"],row["format"],bool(row["assisted"]),row["user_id"]) != (
                    body.game_mode, body.difficulty, body.input_mode, body.limit,body.ruleset,body.format,body.assisted,body.user_id):
                raise HTTPException(409, "場次設定不一致")
        return {"id": key}

    @app.post("/api/training/session/{key}/event")
    def event(key: UUID, body: Task, request: Request):
        key = str(key)
        if (body.actual_zone is None) != (body.reaction_time is None):
            raise HTTPException(422, "只有逾時可省略作答與反應時間")
        if body.trial_type == "nogo":
            correct = body.actual_zone is None
        elif body.trial_type == "go":
            correct = body.actual_zone is not None
        else:
            correct = body.target_zone == body.actual_zone
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            row = session_for(db, key)
            if row["user_id"] != current_tester(db, request)["id"]:
                raise HTTPException(403, "此場訓練屬於其他測試者")
            stimulus = (body.rule, body.stimulusColor, body.stimulusShape, body.stimulusWord, body.isIncongruent, body.optionOrder)
            if any(value is not None for value in stimulus):
                if (row["game_mode"] != "color" or body.rule is None or body.stimulusColor is None
                    or body.isIncongruent is None or (body.stimulusShape is None) == (body.stimulusWord is None)
                    or (body.rule == "word" and body.stimulusWord is None)
                    or (body.rule == "shape" and body.stimulusShape is None)):
                    raise HTTPException(422, "色彩迷宮的規則和刺激資料須完整")
                color_zones = {"紅色":"A", "藍色":"B", "綠色":"C", "黃色":"D"}
                color_zone = color_zones[body.stimulusColor]
                other_zone = (color_zones[body.stimulusWord] if body.stimulusWord else
                              {"圓形":"A", "三角形":"B", "方形":"C", "正方形":"C", "星形":"D", "心型":"D"}[body.stimulusShape])
                expected = color_zone if body.rule == "color" else other_zone
                if body.optionOrder is not None:
                    if set(body.optionOrder) != set("ABCD"):
                        raise HTTPException(422, "踏板選項須各出現一次")
                    expected = "ABCD"[body.optionOrder.index(expected)]
                if body.target_zone != expected or body.isIncongruent != (color_zone != other_zone):
                    raise HTTPException(422, "正解或干擾標記與本題規則不符")
            if body.sequence_complete and (not correct or row["game_mode"] != "forest"):
                raise HTTPException(422, "只有森林尋路的正確作答可完成序列")
            if (row["ruleset"] == "gonogo") != (body.trial_type is not None):
                raise HTTPException(422, "單踏板場次的每題都要標記 go 或 nogo")
            previous = db.execute("SELECT * FROM training_events WHERE session_id=? AND task_id=?",
                                  (key, body.task_id)).fetchone()
            if previous:
                if any(previous[field] != value for field, value in body.model_dump().items()):
                    raise HTTPException(409, "相同任務 ID 已有不同結果")
                return {"saved": True}
            if row["status"] != "active":
                raise HTTPException(409, "場次已結束")
            db.execute("""INSERT INTO training_events
                       (session_id,task_id,target_zone,actual_zone,event_type,is_correct,reaction_time,event_time,sequence_complete,
                        category,question_id,hint_used,awarded,trial_type,rule,stimulusColor,stimulusShape,stimulusWord,isIncongruent,optionOrder)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (key, body.task_id, body.target_zone, body.actual_zone,
                        ("withhold" if body.trial_type == "nogo" else "timeout") if body.actual_zone is None else "press", correct,
                        body.reaction_time, now(), body.sequence_complete,body.category,body.question_id,body.hint_used,body.awarded,
                        body.trial_type, *stimulus))
        return {"saved": True}

    @app.post("/api/training/session/{key}/finish")
    def finish(key: UUID, body: Finish, request: Request):
        key = str(key)
        with database() as db:
            row = session_for(db, key)
            if row["user_id"] != current_tester(db, request)["id"]:
                raise HTTPException(403, "此場訓練屬於其他測試者")
            db.execute("""UPDATE training_sessions SET duration=?,status=?,ended_at=?
                          WHERE id=? AND status='active'""",
                       (min(body.duration, row["time_limit"]) if row["format"]=="timed" else body.duration, body.status, now(), key))
            return summary(session_for(db, key), events_for(db, key))

    @app.get("/api/training/session/{key}")
    def session(key: UUID):
        with database() as db:
            events = events_for(db, str(key))
            row = session_for(db, str(key))
            code = db.execute("SELECT code FROM users WHERE id=?", (row["user_id"],)).fetchone()
            return {**summary(row, events), "user_code": code["code"] if code else None,
                    "events": [dict(event) for event in events]}

    @app.get("/api/training/history")
    def list_history(game_mode: Game | None = None,
                     input_mode: Literal["hardware", "simulation"] | None = None, date: str | None = None,
                     difficulty: Literal["easy", "normal", "hard"] | None = None, user_id: int | None = None):
        return history(game_mode, input_mode, date, difficulty, user_id)

    @app.get("/api/training/session/{key}/events.csv")
    def export_events(key: UUID):
        fields = ("task_id", "target_zone", "actual_zone", "event_type", "is_correct", "reaction_time", "event_time",
                  "rule", "stimulusColor", "stimulusShape", "isIncongruent", "stimulusWord", "optionOrder")
        with database() as db:
            session_for(db, str(key))
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            for event in events_for(db, str(key)):
                values = dict(event)
                if values["isIncongruent"] is not None:
                    values["isIncongruent"] = "true" if values["isIncongruent"] else "false"
                writer.writerow(values)
        return Response("\ufeff" + output.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="training-events.csv"'})

    @app.get("/api/training/statistics")
    def statistics():
        return {"sessions": history()}

    @app.get("/api/training/export")
    def export(game_mode: Game | None = None,
               input_mode: Literal["hardware", "simulation"] | None = None, date: str | None = None,
               difficulty: Literal["easy", "normal", "hard"] | None = None, user_id: int | None = None):
        output = io.StringIO()
        fields = ("user_code", "started_at", "game_mode", "difficulty", "input_mode", "ruleset", "format", "assisted", "status", "duration",
                  "score", "accuracy", "average_reaction_time", "go_hit_rate", "omission_rate",
                  "correct_rejection_rate", "commission_rate")
        writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(history(game_mode, input_mode, date, difficulty, user_id))
        return Response("\ufeff" + output.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="smart-step-mat.csv"'})
