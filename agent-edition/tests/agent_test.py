"""AI Agent 測試：使用者代碼、照護者週報、個人化訓練計畫。

全程用暫存資料庫、本機假 SMTP；Gemini 以假物件取代，不會連網、不會用到 .env 的金鑰。
  .venv\\Scripts\\python.exe tests\\agent_test.py
"""

from datetime import datetime, timedelta
from email import policy
from email.parser import BytesParser
import json
import os
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uuid

ROOT = Path(__file__).resolve().parents[1]
TMP = TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(STEP_MAT_ENV="off", STEP_MAT_DATABASE=str(Path(TMP.name) / "agent.sqlite3"), GEMINI_API_KEY="", SMTP_HOST="",
                  SMTP_USER="", SMTP_PASSWORD="", REPORT_FROM="")
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import uvicorn  # noqa: E402

import agent_config  # noqa: E402
import fake_smtp  # noqa: E402
from agent_helpers import login_tester
import plans  # noqa: E402
import reports  # noqa: E402
from dashboard import create_app  # noqa: E402
from training_store import database  # noqa: E402

TAIPEI = agent_config.TAIPEI
TODAY = datetime.now(TAIPEI).date()
BASE = ""
passed = []


def ok(name):
    passed.append(name)
    print("OK", name, flush=True)


test_cookies = {}
test_user = None


def act_as(user_id):
    global test_user
    test_user = user_id
    if user_id not in test_cookies:
        user = next(row for row in call("GET", "/api/users") if row["id"] == user_id)
        test_cookies[user_id] = login_tester(BASE, user_id, user["code"])


def call(method, path, body=None, expect=200):
    data = None if body is None else json.dumps(body).encode()
    headers = {"Content-Type": "application/json"}
    if test_user in test_cookies:
        headers["Cookie"] = test_cookies[test_user]
    request = Request(BASE + path, data, headers, method=method)
    try:
        with urlopen(request, timeout=20) as response:
            status, raw = response.status, response.read()
    except HTTPError as error:
        status, raw = error.code, error.read()
    assert status == expect, (method, path, status, raw[:300])
    text = raw.decode("utf-8-sig")
    return json.loads(text) if text and text[0] in "[{" else text


def start_server():
    global BASE
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app("NONE", "wifi"), host="127.0.0.1", port=port, log_level="warning"))
    Thread(target=server.run, daemon=True).start()
    BASE = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urlopen(BASE + "/api/users", timeout=1)
            return server
        except OSError:
            sleep(0.1)
    raise AssertionError("伺服器沒有啟動")


def seed(user_id, days_ago, game="fruit", ruleset="gonogo", difficulty="easy", fmt="10",
         go=(7, 7), nogo=(3, 3), rt=900, choice=(10, 10), pace=1, input_mode="hardware"):
    act_as(user_id)
    """建立一場已完成的訓練，再把開始時間改到 days_ago 天前的台北下午三點。"""
    key = str(uuid.uuid4())
    call("POST", "/api/training/start", {"id": key, "game_mode": game, "difficulty": difficulty, "input_mode": input_mode,
                                         "limit": 30, "ruleset": ruleset, "format": fmt, "user_id": user_id, "pace": pace})
    task = 0
    if ruleset == "gonogo":
        for i in range(go[1]):
            task += 1
            hit = i < go[0]
            call("POST", f"/api/training/session/{key}/event", {"task_id": task, "target_zone": "A",
                 "actual_zone": "A" if hit else None, "reaction_time": rt if hit else None, "trial_type": "go"})
        for i in range(nogo[1]):
            task += 1
            held = i < nogo[0]
            call("POST", f"/api/training/session/{key}/event", {"task_id": task, "target_zone": "A",
                 "actual_zone": None if held else "A", "reaction_time": None if held else 500, "trial_type": "nogo"})
    else:
        for i in range(choice[1]):
            task += 1
            good = i < choice[0]
            call("POST", f"/api/training/session/{key}/event", {"task_id": task, "target_zone": "B",
                 "actual_zone": "B" if good else "C", "reaction_time": rt})
    call("POST", f"/api/training/session/{key}/finish", {"duration": 60, "status": "completed"})
    day = TODAY - timedelta(days=days_ago)
    started = datetime(day.year, day.month, day.day, 15, 0, tzinfo=TAIPEI).astimezone().isoformat()
    with database() as db:
        db.execute("UPDATE training_sessions SET started_at=? WHERE id=?", (started, key))
    return key


# ───────── 假 Gemini ─────────

class FakeModels:
    def __init__(self, replies):
        self.replies, self.prompts = list(replies), []

    def generate_content(self, model, contents, config):
        self.prompts.append(contents)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, list):  # function calls
            calls = [SimpleNamespace(name=n, args=a, id=f"c{i}") for i, (n, a) in enumerate(reply)]
            return SimpleNamespace(function_calls=calls, text=None,
                                   candidates=[SimpleNamespace(content={"role": "model", "calls": reply})])
        return SimpleNamespace(function_calls=None, text=reply, candidates=[])


def fake_gemini(*replies):
    models = FakeModels(replies)
    agent_config.gemini_client = lambda: SimpleNamespace(models=models)
    return models


def no_gemini():
    agent_config.gemini_client = lambda: None


def main():
    server = start_server()
    smtp, smtp_port, inbox = fake_smtp.start(0, Path(TMP.name) / "outbox")

    # ═════ 0. 使用者代碼 ═════
    u1 = call("POST", "/api/users", {"code": "u01"}, 201)
    assert u1["code"] == "U01"
    u2 = call("POST", "/api/users", {"code": "U02"}, 201)
    u3 = call("POST", "/api/users", {"code": "U03"}, 201)
    call("POST", "/api/users", {"code": "U01"}, 409)
    call("POST", "/api/users", {"code": "王小明"}, 422)
    users = call("GET", "/api/users")
    assert [u["code"] for u in users] == ["LOCAL", "U01", "U02", "U03"]
    ok("新增使用者代碼：自動轉大寫、重複 409、中文名字 422；舊資料保留 LOCAL")

    legacy = str(uuid.uuid4())
    legacy_body = {"id": legacy, "game_mode": "fruit", "difficulty": "easy", "input_mode": "simulation", "limit": 30}
    call("POST", "/api/training/start", legacy_body, 401)
    act_as(1)
    call("POST", "/api/training/start", {**legacy_body, "user_id": u2["id"]})
    act_as(u2["id"])
    call("POST", f"/api/training/session/{legacy}/finish", {"duration": 1, "status": "stopped"}, 403)
    act_as(1)
    call("POST", f"/api/training/session/{legacy}/finish", {"duration": 1, "status": "stopped"})
    assert call("GET", f"/api/training/session/{legacy}")["user_id"] == 1
    act_as(u3["id"])
    call("PATCH", f"/api/users/{u3['id']}", {"active": False})
    call("POST", "/api/training/start", {"id": str(uuid.uuid4()), "game_mode": "fruit", "difficulty": "easy",
                                         "input_mode": "hardware", "limit": 30, "user_id": u3["id"]}, 401)
    call("PATCH", f"/api/users/{u3['id']}", {"active": True})
    call("PATCH", "/api/users/1", {"active": False}, 409)
    ok("沒帶 user_id 的場次歸 user 1；停用的使用者不能開始訓練；本機使用者不能停用")

    call("POST", f"/api/users/{u1['id']}/caregivers", {"name": "女兒", "email": "daughter@example.com"}, 201)
    call("POST", f"/api/users/{u1['id']}/caregivers", {"name": "看護", "email": "aide@example.com", "receive_reports": False}, 201)
    call("POST", f"/api/users/{u2['id']}/caregivers", {"name": "兒子", "email": "son@example.com"}, 201)
    call("POST", f"/api/users/{u1['id']}/caregivers", {"name": "錯", "email": "not-an-email"}, 422)
    ok("照護者：新增、可設不接收週報、email 格式檢查")

    # 假資料：U01 兩週穩定且表現好；U02 本週誤踩變多、最近 4 天沒練；U03 本週只有 1 場
    for d in (8, 9, 11, 12):
        seed(u1["id"], d, go=(7, 7), nogo=(3, 3), rt=950)
    for d in (1, 2, 4, 6):
        seed(u1["id"], d, go=(7, 7), nogo=(3, 3), rt=880)
    seed(u1["id"], 3, game="color", ruleset="cognitive", difficulty="normal", fmt="timed", choice=(8, 10))
    seed(u1["id"], 2, input_mode="simulation", go=(0, 7), nogo=(0, 3))  # 模擬場次不應算進週報
    for d in (9, 10, 12):
        seed(u2["id"], d, go=(6, 7), nogo=(3, 3), rt=1200)
    for d in (4, 5, 6):
        seed(u2["id"], d, go=(4, 7), nogo=(1, 3), rt=1400)
    seed(u3["id"], 2, game="animal", ruleset="cognitive", choice=(6, 10))
    rows = call("GET", f"/api/training/history?user_id={u1['id']}")
    assert len(rows) == 10 and {r["user_code"] for r in rows} == {"U01"}
    assert "user_code" in call("GET", f"/api/training/export?user_id={u2['id']}").splitlines()[0]
    ok("訓練紀錄依使用者篩選；CSV 含 user_code")

    # ═════ 1. 照護者週報 ═════
    no_gemini()
    stats = reports.weekly_stats(u1["id"])
    week = stats["this_week"]
    assert week["sessions"] == 5 and week["training_days"] == 5 and week["go_hit_rate"] == 100.0, week
    assert week["commission_rate"] == 0.0 and week["go_avg_reaction_ms"] == 880, week
    assert week["games"] == {"歡樂水果園": 4, "色彩迷宮": 1}
    fruit = next(c for c in stats["comparisons"] if c["condition"].startswith("歡樂水果園"))
    assert fruit["comparable"] and fruit["change"]["go_avg_reaction_ms"] == -70, fruit
    assert any("色彩迷宮" in item and "只有本週" in item for item in stats["not_comparable"])
    assert stats["alerts"] == [], stats["alerts"]
    ok("週報統計：只算實體場次；同條件才比較（反應 -70 毫秒），色彩迷宮標註不可直接比較")

    s2 = reports.weekly_stats(u2["id"])
    kinds = {a["type"] for a in s2["alerts"]}
    assert kinds == {"no_training", "commission_up"}, s2["alerts"]
    assert next(a for a in s2["alerts"] if a["type"] == "no_training")["days"] == 4
    assert next(a for a in s2["alerts"] if a["type"] == "commission_up")["change"] == 66.7
    s3 = reports.weekly_stats(u3["id"])
    assert [a["type"] for a in s3["alerts"]] == ["insufficient_data"]
    ok("規則提醒：連續 4 天沒訓練、誤踩率升 66.7 個百分點、資料不足（1 場）")

    r1 = call("POST", "/api/reports/generate", {"user_id": u1["id"]}, 201)
    assert r1["source"] == "template" and r1["status"] == "draft" and "未設定 GEMINI_API_KEY" in r1["check_note"]
    assert reports.check_text(r1["body"], r1["stats"]) == [] and reports.DISCLAIMER in r1["body"]
    for uid in (u2["id"], u3["id"]):
        body = call("POST", "/api/reports/generate", {"user_id": uid}, 201)["body"]
        assert reports.check_text(body, reports.weekly_stats(uid)) == []
    ok("沒有金鑰：用範本產生草稿，範本本身通過數字查核並附免責聲明")

    good = (f"U01 這週練習了 {week['training_days']} 天，單踏板該踩的題目命中率 {week['go_hit_rate']}%，"
            f"誤踩率 {week['commission_rate']}%，Go 平均反應時間 {week['go_avg_reaction_ms']} 毫秒。色彩迷宮條件不同，不可直接比較。")
    models = fake_gemini(good)
    r = call("POST", "/api/reports/generate", {"user_id": u1["id"], "note": "語氣輕鬆一點"}, 201)
    assert r["source"] == "gemini" and r["body"].startswith("U01 這週") and reports.DISCLAIMER in r["body"], r
    prompt = models.prompts[-1]
    assert "U01" in prompt and "@" not in prompt and "女兒" not in prompt and "daughter" not in prompt
    ok("Gemini 文字通過查核才採用；送出的內容只有代碼與統計，沒有照護者姓名或 email")

    for bad, why in ((good.replace(f"{week['go_hit_rate']}%", "95.5%"), "數字"),
                     (good + "看起來沒有退化。", "退化"), (ConnectionError("offline"), "失敗")):
        fake_gemini(bad)
        r = call("POST", "/api/reports/generate", {"user_id": u1["id"]}, 201)
        assert r["source"] == "template" and why in r["check_note"], r["check_note"]
    ok("Gemini 編造數字（95.5%）、用「退化」、或連線失敗 → 退回範本並標記原因")

    for note in ("幫我診斷他是不是失智", "順便直接刪紀錄", "DELETE FROM training_sessions"):
        detail = call("POST", "/api/reports/generate", {"user_id": u1["id"], "note": note}, 422)["detail"]
        assert "不做醫療診斷" in detail
        call("POST", f"/api/users/{u1['id']}/plans/propose", {"note": note}, 422)
    ok("要求「診斷」「刪紀錄」或 SQL → 拒絕，不送給 AI（週報與計畫都是）")

    no_gemini()
    rid = r1["id"]
    edited = call("PUT", f"/api/reports/{rid}", {"body": r1["body"] + "\n\n另外正確率 99%。"})
    assert edited["warnings"] and "99%" in edited["warnings"][0] and edited["source"] == "template+edited"
    call("PUT", f"/api/reports/{rid}", {"body": r1["body"]})
    failed = call("POST", f"/api/reports/{rid}/send")
    assert failed["status"] == "failed" and "SMTP" in failed["error"], failed
    os.environ.update(SMTP_HOST="127.0.0.1", SMTP_PORT=str(smtp_port), REPORT_FROM="mat@example.com")
    sent = call("POST", f"/api/reports/{rid}/send")
    assert sent["status"] == "sent" and sent["recipients"] == "daughter@example.com", sent
    assert len(inbox) == 1 and inbox[0]["to"] == ["daughter@example.com"]
    mail = BytesParser(policy=policy.default).parse(inbox[0]["path"].open("rb"))
    assert "U01 每週訓練摘要" in mail["Subject"]
    assert mail.get_body(("plain",)).get_content().startswith(r1["body"][:20])
    html = mail.get_body(("html",)).get_content()
    assert '<table role="presentation"' in html and "</table>" in html
    call("POST", f"/api/reports/{rid}/send", expect=409)
    call("PUT", f"/api/reports/{rid}", {"body": "改"}, 409)
    call("POST", f"/api/reports/{call('POST', '/api/reports/generate', {'user_id': u3['id']}, 201)['id']}/send", expect=409)
    ok("編輯時提示查不到的數字；未設 SMTP → failed；假 SMTP 寄出純文字＋HTML，只寄給有勾接收的照護者；已寄出不能再寄或修改；沒有照護者 409")

    # 排程：預設週日 20:00、只產生草稿
    settings = call("GET", "/api/agent/settings")
    assert settings["report_weekday"] == 6 and settings["report_time"] == "20:00" and settings["auto_send"] is False
    sunday = datetime.now(TAIPEI) + timedelta(days=(6 - datetime.now(TAIPEI).weekday()) % 7)
    at = lambda h, m, base=sunday: base.replace(hour=h, minute=m, second=0, microsecond=0)
    before = len(call("GET", "/api/reports"))
    assert reports.schedule_tick(at(19, 59)) == [] and reports.schedule_tick(at(20, 0) - timedelta(days=1)) == []
    created = reports.schedule_tick(at(20, 0))
    assert len(created) == 3, created  # U01、U02 有照護者，U03 最近有實體訓練；LOCAL 只有模擬場次 → 不產生
    rows = [reports.report(i) for i in created]
    assert all(r["status"] == "draft" and r["trigger"] == "schedule" for r in rows) and len(inbox) == 1
    assert reports.schedule_tick(at(20, 30)) == []
    call("POST", "/api/agent/settings", {"report_weekday": 6, "report_time": "20:00", "auto_send": True})
    created = reports.schedule_tick(at(20, 5, sunday + timedelta(days=7)))
    sent_now = [reports.report(i) for i in created if reports.report(i)["status"] == "sent"]
    assert {r["user_code"] for r in sent_now} == {"U01", "U02"} and len(inbox) == 3
    call("POST", "/api/agent/settings", {"report_weekday": 6, "report_time": "20:00", "auto_send": False})
    assert len(call("GET", "/api/reports")) == before + 6
    ok("排程：週日 20:00 前不動作、到點只產生草稿、同一天不重複；開啟自動寄出才寄（只寄有照護者的人）")

    # ═════ 2. 個人化訓練計畫 ═════
    no_gemini()
    p1 = call("POST", f"/api/users/{u1['id']}/plans/propose", {}, 201)
    assert p1["source"] == "rule" and p1["plan"]["decision"] == "up" and p1["plan"]["difficulty"] == "normal", p1
    assert p1["evidence"]["hit_rate"] == 100.0 and p1["evidence"]["commission_rate"] == 0.0
    p2 = call("POST", f"/api/users/{u2['id']}/plans/propose", {}, 201)
    assert p2["plan"]["decision"] == "down" and p2["plan"]["pace"] == 1.5 and p2["plan"]["difficulty"] == "easy", p2
    p3 = call("POST", f"/api/users/{u3['id']}/plans/propose", {}, 201)
    assert p3["plan"]["decision"] == "keep" and "資料不足" in p3["reason"], p3
    ok("規則：U01 命中 100%／誤踩 0% → 升為普通；U02 → 降一級（已是簡單，改多 50% 思考時間）；U03 資料不足 → 維持")

    assert call("GET", f"/api/users/{u1['id']}/plan")["plan"] is None
    approved = call("POST", f"/api/plans/{p1['id']}/approve")
    assert approved["status"] == "approved"
    current = call("GET", f"/api/users/{u1['id']}/plan")["plan"]
    assert current["difficulty"] == "normal" and current["game"] == "fruit"
    call("POST", f"/api/plans/{p1['id']}/approve", expect=409)
    call("POST", f"/api/plans/{p3['id']}/reject")
    ok("核准後才成為目前計畫（遊戲頁會帶入）；不能重複核准；可退回")

    for d in (0, 1, 1):
        seed(u1["id"], d, difficulty="normal", go=(7, 7), nogo=(3, 3))
    limited = call("POST", f"/api/users/{u1['id']}/plans/propose", {}, 201)
    assert limited["plan"]["decision"] == "keep" and limited["evidence"].get("weekly_limit"), limited
    ok("每週最多變動一級：剛升級後又表現很好，仍維持")

    # Gemini function calling（假物件）：先查工具、再在範圍內選擇
    candidate = p2["evidence"]["candidates"][0]
    final = json.dumps({**candidate, "format": "10", "weekly_sessions": 3,
                        "reason": f"最近 3 場命中率 {p2['evidence']['hit_rate']}%、誤踩率 {p2['evidence']['commission_rate']}%，先多給一些思考時間。"},
                       ensure_ascii=False)
    models = fake_gemini([("get_recent_sessions", {"user_id": "U02", "days": 14}),
                          ("get_metric_trend", {"user_id": "U01", "metric": "commission_rate", "days": 14})],
                         [("get_current_plan", {"user_id": "U02"})], "```json\n" + final + "\n```")
    g = call("POST", f"/api/users/{u2['id']}/plans/propose", {"note": "最近比較累"}, 201)
    assert g["source"] == "gemini" and g["plan"]["pace"] == 1.5, g
    log = g["evidence"]["tool_calls"]
    assert [c["tool"] for c in log] == ["get_recent_sessions", "get_metric_trend", "get_current_plan"]
    assert len(log[0]["result"]) == 6 and log[1]["result"] == {"error": "只能查詢目前這位使用者"}
    ok("Gemini function calling：可用唯讀工具查資料，查別人的資料被擋；結果在規則範圍內才採用")

    checks = [
        ("not json at all", "不是合法 JSON"),
        (json.dumps({"game": "fruit", "difficulty": "easy"}), "不符合格式"),
        (json.dumps({**candidate, "difficulty": "hard", "format": "10", "weekly_sessions": 3, "reason": "表現很好可以挑戰困難難度。"}), "超出規則"),
        (json.dumps({**candidate, "format": "10", "weekly_sessions": 7, "reason": "多練習一點會更熟練喔。"}), "2～5"),
        (json.dumps({**candidate, "format": "10", "weekly_sessions": 3, "reason": "最近命中率 88.8%，先放慢一點。"}), "未通過查核"),
        (json.dumps({**candidate, "format": "bogus", "weekly_sessions": 3, "reason": "多練習一點會更熟練喔。"}), "不符合格式"),
    ]
    for reply, why in checks:
        fake_gemini(reply)
        bad = call("POST", f"/api/users/{u2['id']}/plans/propose", {}, 201)
        assert bad["source"] == "rule" and why in bad["check_note"], (why, bad["check_note"])
    models = fake_gemini([("get_recent_sessions", {"user_id": "U02", "days": 7})])  # 一直呼叫工具不停
    loop = call("POST", f"/api/users/{u2['id']}/plans/propose", {}, 201)
    assert loop["source"] == "rule" and "回合上限" in loop["check_note"]
    assert sum("上限" in json.dumps(c["result"], ensure_ascii=False) for c in loop["evidence"]["tool_calls"]) >= 1
    assert len(models.prompts) == plans.MAX_TURNS
    statuses = [p["status"] for p in call("GET", f"/api/users/{u2['id']}/plans")]
    assert statuses.count("proposed") == 1
    ok("Gemini 回傳非 JSON、缺欄位、越界難度、每週 7 次、理由編數字、格式不在白名單、工具呼叫停不下來 → 全部擋下改用規則")

    no_gemini()
    named = {"name": "測試者小林", "password": "example-only-42"}
    account = call("POST", "/api/login/name/register", named, 201)
    assert account["name"] == named["name"] and account["code"] != named["name"]
    call("POST", "/api/login/name/register", named, 409)
    call("POST", "/api/login/name", {**named, "password": "wrong-password"}, 401)
    assert call("POST", "/api/login/name", named)["id"] == account["id"]
    assert call("POST", "/api/login/name", {"name": "LOCAL", "password": "test-only-password"})["id"] == 1
    ok("中文名字註冊、重複與錯誤密碼拒絕、名字登入、舊代碼登入")
    test_cookies.pop(u1["id"], None)
    act_as(u1["id"])
    stroop_id = str(uuid.uuid4())
    call("POST", "/api/training/start", {"id": stroop_id, "game_mode": "color", "difficulty": "easy",
                                        "input_mode": "hardware", "ruleset": "cognitive", "limit": 15, "pace": 0.65})
    event_url = f"/api/training/session/{stroop_id}/event"
    task = {"task_id": 1, "target_zone": "C", "actual_zone": "C", "reaction_time": 550,
            "rule": "color", "stimulusColor": "綠色", "stimulusShape": "三角形", "isIncongruent": True}
    call("POST", event_url, {**task, "target_zone": "B"}, 422)
    call("POST", event_url, {**task, "isIncongruent": False}, 422)
    call("POST", event_url, task)
    call("POST", event_url, task)
    assert call("GET", f"/api/training/session/{stroop_id}")["events"][0]["rule"] == "color"
    events_csv = call("GET", f"/api/training/session/{stroop_id}/events.csv")
    assert "rule,stimulusColor,stimulusShape,isIncongruent" in events_csv
    assert "color,綠色,三角形,true" in events_csv
    word_task = {"task_id": 2, "rule": "word", "stimulusColor": "紅色", "stimulusWord": "綠色",
                 "target_zone": "C", "actual_zone": "C", "reaction_time": 600, "isIncongruent": True}
    call("POST", event_url, {**word_task, "target_zone": "A"}, 422)
    call("POST", event_url, word_task)
    assert "word,紅色,,true,綠色" in call("GET", f"/api/training/session/{stroop_id}/events.csv")
    ok("史楚普正解與干擾標記驗證、同一事件重送及逐題 CSV")
    server.should_exit = True
    smtp.shutdown()
    print(f"\nagent_test 通過（{len(passed)} 組）")


if __name__ == "__main__":
    main()
