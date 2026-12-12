"""照護者週報：Python 先算確定性統計 → Gemini（或範本）寫成短文 → 草稿 → 工作人員確認後以 Email 寄出。"""

import asyncio
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from html import escape
import json
import re
import smtplib
import ssl

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

import agent_config as config
from agent_config import GAMES, FORMATS, LEVELS, TAIPEI
from people import caregivers_for, user_row
from training_store import database, events_for, now

DISCLAIMER = "這份摘要只是訓練紀錄整理，不能取代專業評估。"
BANNED = ("退化", "惡化", "失智", "改善認知", "認知改善", "治療", "確診", "診斷為", "病情")
COMMISSION_ALERT = 15  # 誤踩率比前週升高幾個百分點以上要提醒
IDLE_ALERT_DAYS = 3
MIN_SESSIONS = 2
NUMBER = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|％|個?百分點|毫秒|ms)")

SYSTEM_PROMPT = f"""你是「智慧踩踏地墊」的報告助理，替長者的家屬撰寫每週訓練摘要。讀者是忙碌的家屬，不懂專有名詞，
最想知道兩件事：這週練得怎麼樣、下週我可以幫什麼忙。輸入只有使用者代碼與統計 JSON。

寫法（約 180～300 字，純文字，段落之間空一行，不要 Markdown）：
第 1 段：兩句以內，這週練了幾天、幾場、幾題，整體正確率。
第 2 段：從 by_condition 挑 2～3 個項目具體說明練了什麼、結果如何。有 comparisons 時說明和前週相同條件相比的變化。
第 3 段：以「下週可以這樣做：」開頭，接著每行一點，用「1.」「2.」編號，內容只能取自 suggestions，可以改寫得更親切，不可新增其他建議。
最後一行固定寫：「{DISCLAIMER}」

用詞：
- go_hit_rate 說成「該踩的有踩到的比例」，commission_rate 說成「不該踩卻踩了的比例」，go_avg_reaction_ms 說成「平均反應時間」。
  不要寫出 Go、No-Go、comparable 等英文詞。計算單位用「場」和「題」。
- 每句話都要有具體資訊，不要寫「積極參與」「持續努力」這類空泛的稱讚，整篇最多一句鼓勵。

限制：
- 只能使用輸入 JSON 裡的數字。每個百分比、百分點與毫秒數都必須和輸入完全相同，不可自行計算、換算、四捨五入或推估。
- 不同遊戲、難度或形式的結果不可互相比高低；沒有 comparisons 時說「還沒有相同條件的前週紀錄可以比較」。
- alerts 中有 insufficient_data 時，要明確說「本週資料不足，無法判定變化」。其他提醒用平和語氣轉述。
- 不做任何醫療或認知判斷，不推測原因，不使用「退化」「惡化」「失智」「改善認知」「治療」等詞。
- 只用使用者代碼稱呼，不要猜測姓名、性別或身分。"""


class Generate(BaseModel):
    user_id: int = Field(ge=1)
    end_date: date | None = None
    include_simulation: bool = False
    note: str | None = Field(default=None, max_length=200, description="工作人員補充（只影響語氣與重點）")


class Edit(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class Settings(BaseModel):
    report_weekday: int = Field(ge=0, le=6)
    report_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    auto_send: bool


# ───────────── 確定性統計 ─────────────

def local_date(iso):
    return datetime.fromisoformat(iso).astimezone(TAIPEI).date()


def rate(part, whole):
    return round(part * 100 / whole, 1) if whole else None


def condition(row):
    parts = [GAMES.get(row["game_mode"], row["game_mode"]), "單踏板" if row["ruleset"] == "gonogo" else None,
             LEVELS.get(row["difficulty"]), FORMATS.get(row["format"], row["format"])]
    return "・".join(p for p in parts if p)


def aggregate(sessions):
    """sessions：[(場次 row, 逐題 events)]。各比率以所有題目合併計算。"""
    tasks = correct = go_total = go_hits = nogo_total = rejections = 0
    go_rts, games, days = [], {}, set()
    for row, events in sessions:
        days.add(local_date(row["started_at"]).isoformat())
        title = GAMES.get(row["game_mode"], row["game_mode"])
        games[title] = games.get(title, 0) + 1
        for event in events:
            tasks += 1
            correct += event["is_correct"]
            if event["trial_type"] == "go":
                go_total += 1
                if event["is_correct"]:
                    go_hits += 1
                    if event["reaction_time"] is not None:
                        go_rts.append(event["reaction_time"])
            elif event["trial_type"] == "nogo":
                nogo_total += 1
                rejections += event["is_correct"]
    return {"sessions": len(sessions), "training_days": len(days), "total_tasks": tasks,
            "accuracy": rate(correct, tasks), "go_trials": go_total, "go_hit_rate": rate(go_hits, go_total),
            "nogo_trials": nogo_total, "correct_rejection_rate": rate(rejections, nogo_total),
            "commission_rate": rate(nogo_total - rejections, nogo_total),
            "go_avg_reaction_ms": round(sum(go_rts) / len(go_rts)) if go_rts else None, "games": games}


def sessions_for(user_id, include_simulation, since=None):
    query = "SELECT * FROM training_sessions WHERE user_id=? AND status IN ('completed','stopped')"
    params = [user_id]
    if not include_simulation:
        query += " AND input_mode='hardware'"
    with database() as db:
        rows = db.execute(query + " ORDER BY started_at", params).fetchall()
        return [(row, events_for(db, row["id"])) for row in rows
                if since is None or local_date(row["started_at"]) >= since]


def weekly_stats(user_id, end_date=None, include_simulation=False):
    end = end_date or datetime.now(TAIPEI).date()
    start, prev_start, prev_end = end - timedelta(days=6), end - timedelta(days=13), end - timedelta(days=7)
    with database() as db:
        code = user_row(db, user_id)["code"]
    everything = [s for s in sessions_for(user_id, include_simulation) if local_date(s[0]["started_at"]) <= end]
    current = [s for s in everything if start <= local_date(s[0]["started_at"]) <= end]
    previous = [s for s in everything if prev_start <= local_date(s[0]["started_at"]) <= prev_end]

    groups = {}
    for week, items in (("this", current), ("last", previous)):
        for item in items:
            row = item[0]
            key = (row["game_mode"], row["ruleset"], row["difficulty"], row["format"])
            groups.setdefault(key, {"label": condition(row), "this": [], "last": []})[week].append(item)
    comparisons, not_comparable, alerts = [], [], []
    for group in groups.values():
        if group["this"] and group["last"]:
            this, last = aggregate(group["this"]), aggregate(group["last"])
            change = {}
            for metric in ("accuracy", "go_hit_rate", "commission_rate", "go_avg_reaction_ms"):
                if this[metric] is not None and last[metric] is not None:
                    change[metric] = round(this[metric] - last[metric], 1 if metric != "go_avg_reaction_ms" else None)
            pick = lambda a: {k: a[k] for k in ("sessions", "accuracy", "go_hit_rate", "commission_rate", "go_avg_reaction_ms")}
            comparisons.append({"condition": group["label"], "comparable": True, "this_week": pick(this),
                                "last_week": pick(last), "change": change})
            if change.get("commission_rate") is not None and change["commission_rate"] >= COMMISSION_ALERT:
                alerts.append({"type": "commission_up", "condition": group["label"],
                               "threshold": COMMISSION_ALERT, "change": change["commission_rate"],
                               "message": f"{group['label']}的誤踩率比前週升高 {change['commission_rate']} 個百分點"})
        else:
            not_comparable.append(f"{group['label']}（只有{'本週' if group['this'] else '前週'}）")

    last_day = max((local_date(s[0]["started_at"]) for s in everything), default=None)
    idle = (end - last_day).days if last_day else None
    if idle is not None and idle >= IDLE_ALERT_DAYS:
        alerts.insert(0, {"type": "no_training", "days": idle, "threshold": IDLE_ALERT_DAYS,
                          "message": f"已連續 {idle} 天沒有訓練紀錄"})
    if len(current) < MIN_SESSIONS:
        alerts.append({"type": "insufficient_data", "sessions": len(current), "threshold": MIN_SESSIONS,
                       "message": f"本週只有 {len(current)} 場訓練，資料不足，無法判定變化"})
    by_condition = []
    for group in groups.values():
        if group["this"]:
            a = aggregate(group["this"])
            by_condition.append({"condition": group["label"]} | {k: a[k] for k in (
                "sessions", "total_tasks", "accuracy", "go_hit_rate", "commission_rate", "go_avg_reaction_ms")})
    week = aggregate(current)
    return {"user_code": code, "period": {"start": start.isoformat(), "end": end.isoformat()},
            "previous_period": {"start": prev_start.isoformat(), "end": prev_end.isoformat()},
            "data_source": "實體地墊＋模擬測試" if include_simulation else "實體地墊",
            "this_week": week, "by_condition": by_condition,
            "daily": [{"date": day.isoformat(), "sessions": sum(local_date(s[0]["started_at"]) == day for s in current)}
                      for day in (start + timedelta(days=i) for i in range(7))],
            "suggestions": suggestions(week, by_condition), "last_week": aggregate(previous),
            "comparisons": comparisons, "not_comparable": not_comparable, "alerts": alerts}


# ───────────── 建議（規則決定，AI 只負責改寫）─────────────

def suggestions(week, by_condition):
    """回傳最多 3 則給家屬的行動建議。不放百分比或毫秒數，避免影響數字查核。"""
    tips = []
    if week["training_days"] < 3:
        tips.append("下週試著約好固定的 3 天練習，每次一場就好，例如固定在早餐後。")
    if week["nogo_trials"] >= 5 and week["commission_rate"] > 30:
        tips.append("不該踩的題目常常踩下去：開始前請長者自己說一次規則，提醒看清楚再踩，不用搶快。")
    if week["go_trials"] >= 5 and week["go_hit_rate"] < 70:
        tips.append("該踩的題目常常來不及：可以請工作人員把作答時間調長。")
    weak = next((c for c in by_condition if c["total_tasks"] >= 10 and c["accuracy"] < 70), None)
    if weak:
        tips.append(f"「{weak['condition']}」答對的題目比較少：下次玩之前先陪長者看一次玩法，用練習模式試幾題。")
    if not tips and week["total_tasks"] >= 20 and week["accuracy"] >= 90:
        tips.append("這週答得很穩：可以請工作人員評估是否調高一級難度。")
    if week["training_days"] >= 3:
        tips.append("維持目前的練習頻率就很好。")
    tips = tips[:2]
    tips.append("練完後問問長者哪個遊戲最喜歡、腳或身體有沒有不舒服，有的話先休息並告訴工作人員。")
    return tips


# ───────────── 文字：範本與 Gemini ─────────────

def pct(value):
    return "—" if value is None else f"{value}%"


def template_text(stats):
    week, code = stats["this_week"], stats["user_code"]
    p = stats["period"]
    lines = [f"{code} 在 {p['start']} 至 {p['end']} 共訓練 {week['training_days']} 天、{week['sessions']} 場，"
             f"完成 {week['total_tasks']} 題" + (f"，整體正確率 {pct(week['accuracy'])}。" if week["total_tasks"] else "。")]
    if week["go_trials"]:
        rt = f"，Go 平均反應時間 {week['go_avg_reaction_ms']} 毫秒" if week["go_avg_reaction_ms"] is not None else ""
        lines.append(f"單踏板練習中，該踩的題目命中率 {pct(week['go_hit_rate'])}{rt}；"
                     f"不該踩的題目忍住率 {pct(week['correct_rejection_rate'])}，誤踩率 {pct(week['commission_rate'])}。")
    if week["games"]:
        lines.append("本週玩過：" + "、".join(f"{g} {n} 場" for g, n in week["games"].items()) + "。")
    for item in stats["comparisons"]:
        c = item["change"]
        parts = []
        if "accuracy" in c:
            parts.append(f"正確率 {pct(item['last_week']['accuracy'])} → {pct(item['this_week']['accuracy'])}")
        if "commission_rate" in c:
            parts.append(f"誤踩率 {pct(item['last_week']['commission_rate'])} → {pct(item['this_week']['commission_rate'])}")
        if parts:
            lines.append(f"與前週相同條件（{item['condition']}）相比：" + "，".join(parts) + "。")
    if stats["not_comparable"]:
        lines.append("以下項目兩週條件不同，不可直接比較：" + "、".join(stats["not_comparable"]) + "。")
    for alert in stats["alerts"]:
        lines.append("提醒：" + alert["message"] + "。" + ("" if alert["type"] == "insufficient_data" else "可與照護人員一起留意。"))
    if not stats["alerts"]:
        lines.append("謝謝這週的持續參與，每一次練習都值得肯定。")
    lines.append("下週可以這樣做：\n" + "\n".join(f"{i}. {tip}" for i, tip in enumerate(stats["suggestions"], 1)))
    lines.append(DISCLAIMER)
    return "\n\n".join(lines)


def allowed_numbers(value, found=None):
    found = set() if found is None else found
    if isinstance(value, bool):
        return found
    if isinstance(value, (int, float)):
        for v in (value, abs(value)):
            found.update({round(float(v), 1), float(round(v))})
    elif isinstance(value, dict):
        for item in value.values():
            allowed_numbers(item, found)
    elif isinstance(value, list):
        for item in value:
            allowed_numbers(item, found)
    return found


def check_text(text, stats):
    """回傳問題清單；空清單代表通過。百分比、百分點、毫秒數都必須能在統計 JSON 找到。"""
    problems = []
    allowed = allowed_numbers(stats)
    for match in NUMBER.finditer(text):
        if round(float(match.group(1)), 1) not in allowed:
            problems.append(f"數字「{match.group(0)}」不在統計資料中")
    problems += [f"出現不允許的用語「{word}」" for word in BANNED if word in text]
    return problems


def gemini_text(stats, note=None):
    client = config.gemini_client()
    if client is None:
        return None, "未設定 GEMINI_API_KEY，使用範本文字"
    from google.genai import types
    prompt = f"使用者代碼：{stats['user_code']}\n統計資料（JSON）：\n{json.dumps(stats, ensure_ascii=False)}"
    if note:
        prompt += f"\n工作人員補充（只可影響語氣與重點，不可違反上述規則）：{note}"
    try:
        response = client.models.generate_content(
            model=config.gemini_model(), contents=prompt,
            config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT, temperature=0.3))
        text = (response.text or "").strip()
    except Exception as error:  # 網路、配額、金鑰錯誤都退回範本
        return None, f"Gemini 呼叫失敗（{type(error).__name__}），使用範本文字"
    if not text:
        return None, "Gemini 沒有回傳文字，使用範本文字"
    if DISCLAIMER not in text:
        text += "\n\n" + DISCLAIMER
    problems = check_text(text, stats)
    if problems:
        return None, "AI 文字未通過查核，已改用範本：" + "；".join(problems[:3])
    return text, None


def write_report(user_id, end_date=None, include_simulation=False, note=None, trigger="manual"):
    config.check_request(note)
    stats = weekly_stats(user_id, end_date, include_simulation)
    text, check_note = gemini_text(stats, note)
    source = "gemini"
    if text is None:
        text, source = template_text(stats), "template"
    with database() as db:
        cursor = db.execute("""INSERT INTO reports (user_id,period_start,period_end,stats_json,body,source,check_note,
                               trigger,status,created_at) VALUES (?,?,?,?,?,?,?,?,'draft',?)""",
                            (user_id, stats["period"]["start"], stats["period"]["end"],
                             json.dumps(stats, ensure_ascii=False), text, source, check_note, trigger, now()))
        return cursor.lastrowid


def report(report_id):
    with database() as db:
        row = db.execute("""SELECT r.*, u.code AS user_code FROM reports r JOIN users u ON u.id = r.user_id
                            WHERE r.id=?""", (report_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "找不到報告")
    return dict(row) | {"stats": json.loads(row["stats_json"])}


# ───────────── 圖形化版面（網頁預覽與 Email 共用）─────────────
# Gmail 只支援行內樣式，排版用 table、長條圖用有底色的 div。

NAVY, BLUE, GRAY = "#182654", "#1d46c4", "#6b7488"
WEEKLY_GOAL = 3  # 每週建議練習天數（與 suggestions() 相同）


def split_body(body):
    """把內文分成（一般段落, 建議清單）。免責聲明固定放頁尾，不重複顯示。"""
    paragraphs, tips, current, in_tips = [], [], [], False

    def flush():
        if current:
            paragraphs.append("\n".join(current))
            current.clear()

    for line in body.replace("\r", "").split("\n"):
        line = line.replace(DISCLAIMER, "").strip()
        numbered = re.match(r"(?:\d+\s*[.、)）]|[-•・])\s*(.+)", line)
        if line.startswith("下週可以這樣做"):
            flush()
            in_tips = True
            rest = line[len("下週可以這樣做"):].lstrip("：: ")
            if rest:
                tips.append(rest)
        elif not line:
            flush()
        elif in_tips and numbered:
            tips.append(numbered.group(1))
        else:
            in_tips = False
            current.append(line)
    flush()
    return paragraphs, tips


def card(title, content):
    return (f'<div style="background:#ffffff;border:1px solid #e1e6ef;border-radius:12px;padding:20px 24px;margin-top:14px">'
            f'<div style="font-size:18px;font-weight:bold;color:{NAVY};margin-bottom:8px">{title}</div>{content}</div>')


def text(content, color="#48526a", size=15):
    return f'<p style="margin:8px 0 0;font-size:{size}px;color:{color}">{content}</p>'


def table(rows):
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}</table>'


def line(label, note, value, percent=None):
    """一列資料；percent 有值時在下方畫細長條。"""
    bar = "" if percent is None else (
        f'<div style="background:#e8ecf4;height:4px;margin-top:6px">'
        f'<div style="background:{BLUE};height:4px;width:{max(0, min(100, percent))}%"></div></div>')
    note = f'<div style="font-size:12px;color:{GRAY}">{escape(note)}</div>' if note else ""
    head = table(f'<tr><td style="font-size:15px;color:#333d52">{escape(label)}{note}</td>'
                 f'<td align="right" valign="top" style="font-size:15px;font-weight:bold;color:{NAVY};white-space:nowrap">{value}</td></tr>')
    return f'<tr><td style="padding:10px 0;border-top:1px solid #edf0f5">{head}{bar}</td></tr>'


def versus(now_value, last_value, unit):
    diff = now_value - last_value
    return "與上週相同" if not diff else f"比上週{'多' if diff > 0 else '少'} {abs(diff)} {unit}"


def report_html(item):
    stats = item["stats"]
    week, last = stats["this_week"], stats.get("last_week") or {}
    paragraphs, tips = split_body(item["body"])
    cards = []

    if paragraphs:
        cards.append(card("本週摘要", "".join(text(escape(p).replace(chr(10), "<br>")) for p in paragraphs)))

    has_last = bool(last.get("sessions"))
    trained = [date.fromisoformat(d["date"]) for d in stats.get("daily", []) if d["sessions"]]
    rows = line("練習天數", "、".join(f"{d.month}/{d.day}（{'一二三四五六日'[d.weekday()]}）" for d in trained),
                f"{week['training_days']} 天（目標 {WEEKLY_GOAL} 天）")
    rows += line("練習場次", versus(week["sessions"], last["sessions"], "場") if has_last else "", f"{week['sessions']} 場")
    rows += line("完成題數", versus(week["total_tasks"], last["total_tasks"], "題") if has_last else "", f"{week['total_tasks']} 題")
    # 正確率跨遊戲、難度不可直接比較，所以不和上週比
    rows += line("整體正確率", "", pct(week["accuracy"]))
    cards.append(card("練習紀錄", table(rows)))

    rows = ""
    for c in sorted(stats.get("by_condition", []), key=lambda c: -c["total_tasks"]):
        name, _, detail = c["condition"].partition("・")
        rows += line(name, f"{detail}　{c['sessions']} 場、{c['total_tasks']} 題", pct(c["accuracy"]), c["accuracy"] or 0)
    if week["go_trials"]:
        rows += line("該踩的有踩到", "單踏板練習，越高越好", pct(week["go_hit_rate"]), week["go_hit_rate"] or 0)
    if week["nogo_trials"]:
        rows += line("不該踩卻踩了", "單踏板練習，越低越好", pct(week["commission_rate"]), week["commission_rate"] or 0)
    if rows:
        cards.append(card("各項目表現", table(rows) + text("不同遊戲與難度之間不能互相比較。", GRAY, 12)))

    if tips:
        cards.append(card("下週可以這樣做", '<ol style="margin:0;padding-left:20px;font-size:15px;color:#48526a">'
                          + "".join(f'<li style="margin-top:8px">{escape(tip)}</li>' for tip in tips) + "</ol>"))

    period = f"{stats['period']['start']}～{stats['period']['end']}"
    return f"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body style="margin:0;background:#eef1f7;font-family:'Noto Sans TC','Microsoft JhengHei',sans-serif;line-height:1.7">
<div style="max-width:600px;margin:0 auto;padding:14px">
<div style="background:{NAVY};border-radius:12px;padding:22px 24px;color:#ffffff">
<div style="font-size:13px;color:#c5cfee">{period}</div>
<div style="font-size:24px;font-weight:bold">{escape(item['user_code'])} 每週訓練摘要</div></div>
{"".join(cards)}
<p style="text-align:center;color:{GRAY};font-size:12px;margin:16px 0 4px">{DISCLAIMER}<br>智慧踩踏地墊．本信由訓練工作人員確認後寄出</p>
</div></body></html>"""


# ───────────── Email ─────────────

def email_message(item, recipient, sender):
    stats = item["stats"]
    period = f"{stats['period']['start']}～{stats['period']['end']}"
    message = EmailMessage()
    message["Subject"] = f"【智慧踩踏地墊】{item['user_code']} 每週訓練摘要（{period}）"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(item["body"] + "\n\n— 智慧踩踏地墊（本信由訓練工作人員確認後寄出）")
    message.add_alternative(report_html(item), subtype="html")
    return message


def smtp_send(messages):
    smtp = config.smtp_config()
    if smtp is None:
        raise RuntimeError("尚未設定 SMTP（請在 .env 填 SMTP_HOST 等設定）")
    if smtp["port"] == 465:
        connection = smtplib.SMTP_SSL(smtp["host"], 465, timeout=20, context=ssl.create_default_context())
    else:
        connection = smtplib.SMTP(smtp["host"], smtp["port"], timeout=20)
    with connection:
        if smtp["port"] == 587:
            connection.starttls(context=ssl.create_default_context())
        if smtp["user"] and smtp["password"]:
            connection.login(smtp["user"], smtp["password"])
        for message in messages:
            connection.send_message(message)


def send_report(report_id):
    item = report(report_id)
    if item["status"] == "sent":
        raise HTTPException(409, "這份報告已寄出")
    recipients = [c["email"] for c in caregivers_for(item["user_id"], only_receiving=True)]
    if not recipients:
        raise HTTPException(409, "這位使用者沒有設定接收週報的照護者")
    smtp = config.smtp_config()
    sender = (smtp or {}).get("sender") or "smart-step-mat@localhost"
    try:
        smtp_send([email_message(item, r, sender) for r in recipients])
        status, error, sent_at = "sent", None, now()
    except smtplib.SMTPAuthenticationError:
        status, error, sent_at = "failed", "Gmail 登入失敗，請檢查 SMTP_USER 和應用程式密碼。", None
    except (OSError, smtplib.SMTPException, RuntimeError) as exc:
        status, error, sent_at = "failed", f"{type(exc).__name__}: {exc}", None
    with database() as db:
        db.execute("UPDATE reports SET status=?, error=?, sent_at=?, recipients=? WHERE id=?",
                   (status, error, sent_at, ", ".join(recipients), report_id))
    return report(report_id)


# ───────────── 排程（伺服器開著才會執行）─────────────

def eligible_users(today):
    since = (today - timedelta(days=14)).isoformat()
    with database() as db:
        return [row["id"] for row in db.execute("""
            SELECT u.id FROM users u WHERE u.active = 1 AND (
              EXISTS (SELECT 1 FROM caregivers c WHERE c.user_id = u.id AND c.receive_reports = 1)
              OR EXISTS (SELECT 1 FROM training_sessions s WHERE s.user_id = u.id AND s.started_at >= ?
                         AND s.input_mode = 'hardware' AND s.status IN ('completed','stopped')))
            ORDER BY u.id""", (since,))]


def schedule_tick(moment=None):
    """每分鐘呼叫一次。到了設定的星期與時間、且今天還沒跑過，就為每位使用者產生草稿。"""
    moment = (moment or datetime.now(TAIPEI)).astimezone(TAIPEI)
    settings = config.get_settings()
    hour, minute = map(int, settings["report_time"].split(":"))
    today = moment.date().isoformat()
    if (moment.weekday() != settings["report_weekday"] or (moment.hour, moment.minute) < (hour, minute)
            or settings["last_report_run"] == today):
        return []
    config.save_settings({"last_report_run": today})
    created = [write_report(user_id, moment.date(), trigger="schedule") for user_id in eligible_users(moment.date())]
    if settings["auto_send"]:
        for report_id in created:
            if caregivers_for(report(report_id)["user_id"], only_receiving=True):
                try:
                    send_report(report_id)
                except HTTPException:
                    pass
    return created


async def scheduler(stop):
    while not stop.is_set():
        try:
            await asyncio.to_thread(schedule_tick)
        except Exception as error:  # 排程失敗不能拖垮伺服器
            print("週報排程錯誤：", error, flush=True)
        try:
            await asyncio.wait_for(stop.wait(), timeout=60)
        except asyncio.TimeoutError:
            pass


# ───────────── API ─────────────

def register_reports(app: FastAPI):
    @app.get("/api/agent/status")
    def agent_status():
        return config.status()

    @app.get("/api/agent/settings")
    def agent_settings():
        return config.get_settings()

    @app.post("/api/agent/settings")
    def set_agent_settings(body: Settings):
        return config.save_settings(body.model_dump())

    @app.get("/api/reports")
    def list_reports(user_id: int | None = None):
        query = "SELECT r.*, u.code AS user_code FROM reports r JOIN users u ON u.id = r.user_id"
        with database() as db:
            rows = db.execute(query + (" WHERE r.user_id=?" if user_id else "") + " ORDER BY r.id DESC LIMIT 100",
                              (user_id,) if user_id else ()).fetchall()
        return [{k: row[k] for k in row.keys() if k != "stats_json"} for row in rows]

    @app.get("/api/reports/{report_id}")
    def get_report(report_id: int):
        return report(report_id)

    @app.get("/api/reports/{report_id}/preview", response_class=HTMLResponse)
    def preview(report_id: int):
        return report_html(report(report_id))

    @app.post("/api/reports/generate", status_code=201)
    def generate(body: Generate):
        with database() as db:
            user_row(db, body.user_id)
        return report(write_report(body.user_id, body.end_date, body.include_simulation, body.note))

    @app.put("/api/reports/{report_id}")
    def edit(report_id: int, body: Edit):
        item = report(report_id)
        if item["status"] == "sent":
            raise HTTPException(409, "已寄出的報告不能修改")
        with database() as db:
            db.execute("UPDATE reports SET body=?, source=CASE WHEN source LIKE '%edited' THEN source ELSE source || '+edited' END WHERE id=?",
                       (body.body, report_id))
        return report(report_id) | {"warnings": check_text(body.body, item["stats"])}

    @app.post("/api/reports/{report_id}/send")
    def send(report_id: int):
        return send_report(report_id)
