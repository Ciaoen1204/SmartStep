"""AI Agent 共用設定：.env 金鑰、排程設定、請求守門。

原則：AI 只在訓練結束後讀去識別化統計、寫說明、提建議；不做醫療判斷；不能改刪紀錄。
"""

import json
import os
import re
from datetime import timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import HTTPException

from training_store import database

ROOT = Path(__file__).resolve().parents[1]
# 不覆蓋已存在的環境變數。測試用 STEP_MAT_ENV 指到不存在的檔案，避免讀到真金鑰。
configured = os.environ.get("STEP_MAT_ENV")
if configured != "off":
    paths = [Path(configured)] if configured else [
        ROOT / ".env", ROOT.parent / ".env", ROOT.parent / "gonogo-update" / ".env",
    ]
    for path in paths:
        if path.is_file():
            load_dotenv(path)
            break

TAIPEI = timezone(timedelta(hours=8))  # 台灣沒有日光節約時間
DEFAULT_MODEL = "gemini-3.8-flash"     # 2026-12 官方文件列為最新穩定版 Flash
GAMES = {"fruit": "歡樂水果園", "animal": "動物回家", "daily": "生活小幫手", "color": "色彩迷宮",
         "forest": "森林記憶之旅", "garden": "花園舞步（舊版）"}
LEVELS = {"easy": "簡單", "normal": "普通", "hard": "困難"}
FORMATS = {"timed": "計時", "practice": "不限時練習", "10": "10 題", "20": "20 題", "30": "30 題"}
DEFAULT_SETTINGS = {"report_weekday": 6, "report_time": "20:00", "auto_send": False, "last_report_run": ""}

# 要求診斷、刪改紀錄或直接下 SQL 的請求一律拒絕，不送給 AI。
REFUSE = re.compile(r"診斷|診療|病情|疾病|失智|阿茲海默|處方|用藥|刪除|刪掉|刪紀錄|清除|清空|修改紀錄|改紀錄|竄改|"
                    r"\bsql\b|\bdrop\b|\bdelete\b|\btruncate\b|\bupdate\b", re.IGNORECASE)
REFUSAL = "這個要求超出系統範圍：AI 只整理訓練紀錄與建議訓練設定，不做醫療診斷，也不能刪除或修改紀錄。"


def env(name, default=None):
    value = os.environ.get(name, "").strip()
    return value or default


def gemini_model():
    return env("GEMINI_MODEL", DEFAULT_MODEL)


def gemini_client():
    """沒有金鑰就回傳 None，呼叫端改用範本／規則結果。測試會替換這個函式。"""
    key = env("GEMINI_API_KEY")
    if not key:
        return None
    from google import genai
    return genai.Client(api_key=key)


def smtp_config():
    host = env("SMTP_HOST")
    if host not in {"127.0.0.1", "localhost", "::1", "smtp.gmail.com"}:
        return None
    user = env("SMTP_USER")
    try:
        port = int(env("SMTP_PORT", "587"))
    except ValueError:
        return None
    if not 1 <= port <= 65535:
        return None
    password = None
    if host == "smtp.gmail.com":
        password = env("SMTP_PASSWORD", "").replace(" ", "")
        if not user or not password or port not in (465, 587):
            return None
    return {"host": host, "port": port, "user": user,
            "password": password, "sender": env("REPORT_FROM", user)}


def check_request(text):
    if text and REFUSE.search(text):
        raise HTTPException(422, REFUSAL)


def prepare_agent_tables():
    with database() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS agent_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
                period_start TEXT NOT NULL, period_end TEXT NOT NULL, stats_json TEXT NOT NULL,
                body TEXT NOT NULL, source TEXT NOT NULL, check_note TEXT, trigger TEXT NOT NULL,
                status TEXT NOT NULL, recipients TEXT, sent_at TEXT, error TEXT, created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS reports_user_idx ON reports(user_id, created_at DESC);
            CREATE TABLE IF NOT EXISTS training_plans (
                id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
                plan_json TEXT NOT NULL, reason TEXT NOT NULL, evidence_json TEXT NOT NULL,
                source TEXT NOT NULL, check_note TEXT, status TEXT NOT NULL,
                created_at TEXT NOT NULL, approved_at TEXT
            );
            CREATE INDEX IF NOT EXISTS plans_user_idx ON training_plans(user_id, created_at DESC);
        """)


def get_settings():
    with database() as db:
        stored = {row["key"]: json.loads(row["value"]) for row in db.execute("SELECT * FROM agent_settings")}
    return {**DEFAULT_SETTINGS, **{k: v for k, v in stored.items() if k in DEFAULT_SETTINGS}}


def save_settings(values):
    with database() as db:
        for key, value in values.items():
            if key in DEFAULT_SETTINGS:
                db.execute("INSERT OR REPLACE INTO agent_settings VALUES (?,?)", (key, json.dumps(value)))
    return get_settings()


def status():
    smtp = smtp_config()
    return {"gemini": bool(env("GEMINI_API_KEY")), "model": gemini_model(),
            "smtp": bool(smtp), "smtp_host": smtp["host"] if smtp else None,
            "sender": smtp["sender"] if smtp else None}
