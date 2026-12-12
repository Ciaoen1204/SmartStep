"""AI Agent 介面端對端：使用者頁 → 核准計畫 → 遊戲頁自動帶入 → 報告頁編輯並寄到假 SMTP → 設定頁排程。

  .venv\\Scripts\\python.exe tests\\agent_browser.py [截圖資料夾]
"""

import base64
from datetime import datetime, timedelta
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import uuid

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
TMP = TemporaryDirectory(ignore_cleanup_errors=True)
DB = Path(TMP.name) / "ui.sqlite3"
os.environ.update(STEP_MAT_DATABASE=str(DB), STEP_MAT_ENV="off")
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tests")]

import fake_smtp  # noqa: E402
from browser_smoke import CHROME, Browser, available, load_json, wait  # noqa: E402
from training_store import database  # noqa: E402
from agent_helpers import free_port, post, login_tester  # noqa: E402

TAIPEI = __import__("agent_config").TAIPEI


def seed(base, user_id, days_ago, cookie, nogo_ok=3):
    key = str(uuid.uuid4())
    post(base + "/api/training/start", {"id": key, "game_mode": "fruit", "difficulty": "easy", "input_mode": "hardware",
                                        "limit": 30, "ruleset": "gonogo", "format": "10", "user_id": user_id}, cookie)
    for task in range(1, 11):
        go = task <= 7
        miss = not go and task - 7 > nogo_ok
        post(f"{base}/api/training/session/{key}/event", {"task_id": task, "target_zone": "A",
             "actual_zone": "A" if go or miss else None, "reaction_time": 850 if go or miss else None,
             "trial_type": "go" if go else "nogo"}, cookie)
    post(f"{base}/api/training/session/{key}/finish", {"duration": 60, "status": "completed"}, cookie)
    day = datetime.now(TAIPEI) - timedelta(days=days_ago)
    with database() as db:
        db.execute("UPDATE training_sessions SET started_at=? WHERE id=?",
                   (day.replace(hour=15).astimezone().isoformat(), key))


def main():
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    smtp, smtp_port, inbox = fake_smtp.start(0, Path(TMP.name) / "outbox")
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = {**os.environ, "GEMINI_API_KEY": "", "SMTP_HOST": "127.0.0.1", "SMTP_PORT": str(smtp_port),
           "SMTP_USER": "", "SMTP_PASSWORD": "", "REPORT_FROM": "mat@example.com"}
    processes = [subprocess.Popen([sys.executable, str(ROOT / "tools/dashboard.py"), "--source", "wifi",
                                   "--http-port", str(port)], env=env)]
    try:
        wait(lambda: available(base + "/api/users"))
        profile = Path(TMP.name) / "chrome"
        processes.append(subprocess.Popen([str(CHROME), "--headless=new", "--disable-gpu", "--window-size=1280,1000",
                                           "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank"],
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        wait((profile / "DevToolsActivePort").exists)
        cdp = (profile / "DevToolsActivePort").read_text().splitlines()[0]
        with connect(load_json(f"http://127.0.0.1:{cdp}/json/list")[0]["webSocketDebuggerUrl"], max_size=None) as ws:
            b = Browser(ws)
            b.attach_test_mat()
            shot = lambda name: shots and (shots / name).write_bytes(base64.b64decode(
                b.call("Page.captureScreenshot", captureBeyondViewport=True)["data"]))
            b.call("Page.addScriptToEvaluateOnNewDocument", source="window.confirm = () => true;")

            # 使用者頁：新增代碼、照護者
            b.call("Page.navigate", url=base + "/users.html")
            wait(lambda: b.value("document.querySelectorAll('#user-list .row').length === 1"))
            b.value("const f = byId('user-form'); f.code.value = 'u07'; f.requestSubmit();")
            wait(lambda: "已新增 U07" in b.value("byId('user-tip').textContent"))
            user_id = load_json(base + "/api/users")[1]["id"]
            b.value("""const c = byId('caregiver-form'); c.elements.name.value = '女兒'; c.email.value = 'kid@example.com';
                       c.requestSubmit();""")
            wait(lambda: "kid@example.com" in b.value("byId('caregiver-list').textContent"))
            b.value("byId('user-form').code.value = '陳伯伯'; byId('user-form').requestSubmit();")
            assert not b.value("byId('user-form').checkValidity()")
            assert len(load_json(base + "/api/users")) == 2
            print("使用者頁：新增 U07 與照護者；中文名字被表單擋下", flush=True)

            tester_cookie = login_tester(base, user_id, "U07")
            name, value = tester_cookie.split("=", 1)
            b.call("Network.setCookie", name=name, value=value, url=base)
            for days in (1, 2, 4, 9, 10):
                seed(base, user_id, days, tester_cookie)
            b.call("Page.navigate", url=f"{base}/users.html?user={user_id}")
            wait(lambda: b.value("!byId('detail-body').hidden"))
            b.value("byId('plan-form').requestSubmit()")
            wait(lambda: b.value("!!document.querySelector('.plan-card button[data-act=approve]')"))
            assert "普通" in b.value("document.querySelector('.plan-card h4').textContent")
            shot("users_plan_proposed.png")
            b.value("document.querySelector('.plan-card button[data-act=approve]').click()")
            wait(lambda: "目前計畫" in b.value("byId('current-plan').textContent"))
            print("使用者頁：規則建議升到普通，按核准後成為目前計畫", flush=True)

            # 遊戲頁：選了這位使用者就帶入計畫
            b.call("Page.navigate", url=f"{base}/training.html?game=fruit&user={user_id}")
            wait(lambda: b.value("typeof phase !== 'undefined' && bankReady && !get('plan-note').hidden"))
            assert b.value("get('difficulty').value") == "normal" and b.value("tester.id") == user_id
            assert "依訓練計畫" in b.value("get('plan-note').textContent")
            b.value("get('start').click()")
            wait(lambda: b.value("startSaved === true"))
            b.value("get('stop').click()")
            wait(lambda: b.value("location.pathname === '/result.html'"), 10)
            latest = load_json(f"{base}/api/training/history?user_id={user_id}")[0]
            assert latest["difficulty"] == "normal" and latest["input_mode"] == "hardware"
            b.call("Page.navigate", url=f"{base}/training.html?game=animal")
            wait(lambda: b.value("typeof phase !== 'undefined' && !get('plan-note').hidden"))
            assert "建議玩" in b.value("get('plan-note').textContent") and b.value("tester.id") == user_id
            print("遊戲頁：帶入計畫的難度並存成這位使用者的場次；換遊戲時提示計畫建議的遊戲", flush=True)

            # 報告頁：產生、修改、寄出
            b.call("Page.navigate", url=base + "/reports.html")
            wait(lambda: b.value("location.pathname === '/reports.html' && typeof byId !== 'undefined' && byId('report-user').options.length === 2"))
            assert "使用固定範本" in b.value("byId('agent-status').textContent")
            b.value(f"byId('report-user').value = '{user_id}'; byId('report-form').requestSubmit();")
            wait(lambda: b.value("!byId('report-body').hidden"))
            assert "kid@example.com" in b.value("byId('report-recipients').textContent")
            b.value("byId('report-text').value = byId('report-text').value.replace('謝謝這週的持續參與', '謝謝這週的努力'); byId('save-report').click();")
            wait(lambda: b.value("byId('report-warn').textContent") == "已儲存。")
            shot("report_draft.png")
            b.value("window.confirm = () => true; byId('send-report').click()")
            wait(lambda: len(inbox) == 1, 10)
            wait(lambda: "已於" in b.value("byId('report-meta').textContent"))
            assert b.value("byId('send-report').disabled")
            from email import policy
            from email.parser import BytesParser
            mail = BytesParser(policy=policy.default).parse(inbox[0]["path"].open("rb"))
            assert "謝謝這週的努力" in mail.get_body(("plain",)).get_content() and inbox[0]["to"] == ["kid@example.com"]
            print("報告頁：範本草稿 → 人工修改 → 寄到假 SMTP，狀態變已寄出", flush=True)

            # 設定頁：排程
            b.call("Page.navigate", url=base + "/settings.html")
            wait(lambda: b.value("location.pathname === '/settings.html' && typeof byId !== 'undefined' && byId('agent-settings').time.value === '20:00'"))
            b.value("const f = byId('agent-settings'); f.weekday.value = '5'; f.time.value = '09:30'; f.requestSubmit();")
            wait(lambda: b.value("byId('agent-saved').textContent") == "已儲存。")
            cfg = load_json(base + "/api/agent/settings")
            assert cfg["report_weekday"] == 5 and cfg["report_time"] == "09:30" and cfg["auto_send"] is False
            shot("settings_schedule.png")
            print("設定頁：排程改成星期六 09:30，自動寄出維持關閉", flush=True)

            b.call("Page.navigate", url=base + "/history.html")
            wait(lambda: b.value("location.pathname === '/history.html' && typeof byId !== 'undefined' && byId('user-filter').options.length === 3"))
            print("紀錄頁：可依使用者篩選", flush=True)
    finally:
        for process in reversed(processes):
            process.terminate()
            process.wait(timeout=8)
        smtp.shutdown()
    print("agent_browser 通過")


if __name__ == "__main__":
    main()
