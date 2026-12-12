"""個人化訓練計畫：程式規則先決定可選範圍 → Gemini（function calling、唯讀工具）在範圍內選擇並寫理由
→ Pydantic 與規則再檢查 → 工作人員核准後，遊戲頁自動帶入。"""

from datetime import datetime, timedelta
import json
import re
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, ValidationError

import agent_config as config
from agent_config import FORMATS, GAMES, LEVELS
from people import user_row
from reports import BANNED, allowed_numbers
from training_store import database, history, now

PLAN_GAMES = ("fruit", "animal", "daily", "color", "forest")
LEVEL_ORDER = ["easy", "normal", "hard"]
PACE_ORDER = [2.0, 1.5, 1.0]          # 越後面作答時間越短
PACE_TEXT = {2.0: "加倍思考時間", 1.5: "多 50% 思考時間", 1.0: "標準速度", .8: "快速", .65: "極速"}
UP_HIT, UP_COMMISSION, DOWN_HIT, DOWN_COMMISSION, MIN_RECENT = 90, 10, 70, 30, 3
MAX_TOOL_CALLS, MAX_TURNS = 5, 7
METRICS = {"accuracy": "正確率", "hit_rate": "命中率", "commission_rate": "誤踩率", "average_reaction_time": "平均反應時間"}
DEFAULT_PLAN = {"game": "fruit", "variant": "choice", "difficulty": "easy", "pace": 1.0, "format": "10",
                "weekly_sessions": 3}


class PlanSettings(BaseModel):
    game: Literal["fruit", "animal", "daily", "color", "forest"]
    variant: Literal["choice", "gonogo"] | None = None
    difficulty: Literal["easy", "normal", "hard"]
    pace: Literal[1.0, 1.5, 2.0]
    format: Literal["timed", "practice", "10", "20", "30"]
    weekly_sessions: int = Field(ge=1, le=7)


class Proposal(PlanSettings):
    reason: str = Field(min_length=10, max_length=400)


class Propose(BaseModel):
    note: str | None = Field(default=None, max_length=200)
    include_simulation: bool = False


# ───────────── 確定性規則 ─────────────

def session_metrics(row):
    """單踏板：命中率＝Go 命中率、誤踩率＝No-Go 誤踩率；四選一：命中率＝正確率、誤踩率＝踩錯區題數比例。"""
    if row["ruleset"] == "gonogo":
        return row["go_hit_rate"], row["commission_rate"]
    total = row["total_tasks"]
    return row["accuracy"], (round(row["incorrect_count"] * 100 / total, 1) if total else None)


def pooled(rows):
    if rows[0]["ruleset"] == "gonogo":
        go, hits = sum(r["go_total"] for r in rows), sum(r["go_hits"] for r in rows)
        nogo, slips = sum(r["nogo_total"] for r in rows), sum(r["commissions"] for r in rows)
    else:
        go = nogo = sum(r["total_tasks"] for r in rows)
        hits, slips = sum(r["correct_count"] for r in rows), sum(r["incorrect_count"] for r in rows)
    return (round(hits * 100 / go, 1) if go else None), (round(slips * 100 / nogo, 1) if nogo else None)


def user_sessions(user_id, include_simulation=False):
    return [r for r in history(user_id=user_id) if r["status"] in ("completed", "stopped")
            and r["ruleset"] in ("cognitive", "gonogo") and r["game_mode"] in PLAN_GAMES
            and (include_simulation or r["input_mode"] == "hardware")]


def current_plan(user_id):
    with database() as db:
        row = db.execute("""SELECT * FROM training_plans WHERE user_id=? AND status='approved'
                            ORDER BY approved_at DESC LIMIT 1""", (user_id,)).fetchone()
    return dict(row) | {"plan": json.loads(row["plan_json"])} if row else None


def label(settings):
    variant = "・單踏板" if settings.get("variant") == "gonogo" else ""
    return f"{GAMES[settings['game']]}{variant}・{LEVELS[settings['difficulty']]}・{PACE_TEXT[float(settings['pace'])]}"


def rule_decision(user_id, include_simulation=False, today=None):
    today = today or datetime.now(config.TAIPEI)
    plan = current_plan(user_id)
    base = dict(plan["plan"]) if plan else dict(DEFAULT_PLAN)
    base.pop("decision", None)
    rows = user_sessions(user_id, include_simulation)
    evidence = {"thresholds": {"up_hit_rate": UP_HIT, "up_commission_rate": UP_COMMISSION,
                               "down_hit_rate": DOWN_HIT, "down_commission_rate": DOWN_COMMISSION,
                               "min_sessions": MIN_RECENT},
                "data_source": "實體地墊＋模擬測試" if include_simulation else "實體地墊"}
    if rows and not plan:
        latest = rows[0]
        base.update(game=latest["game_mode"], variant="gonogo" if latest["ruleset"] == "gonogo" else
                    ("choice" if latest["game_mode"] == "fruit" else None),
                    difficulty=latest["difficulty"], pace=max(1.0, float(latest.get("pace") or 1)), format=latest["format"])
    ruleset = "gonogo" if base.get("variant") == "gonogo" else "cognitive"
    recent = [r for r in rows if r["game_mode"] == base["game"] and r["ruleset"] == ruleset
              and r["difficulty"] == base["difficulty"]][:MIN_RECENT]
    evidence.update(condition=label(base), sessions=len(recent),
                    session_dates=[r["started_at"][:10] for r in recent])
    if len(recent) < MIN_RECENT:
        reason = (f"「{label(base)}」最近只有 {len(recent)} 場紀錄，未滿 {MIN_RECENT} 場，資料不足，"
                  f"先維持目前設定。")
        return {"decision": "keep", "base": base, "candidates": [base], "evidence": evidence, "reason": reason}

    hit, commission = pooled(recent)
    evidence.update(hit_rate=hit, commission_rate=commission,
                    per_session=[dict(zip(("hit_rate", "commission_rate"), session_metrics(r))) for r in recent])
    metric = f"最近 {MIN_RECENT} 場「{label(base)}」命中率 {hit}%、誤踩率 {commission}%"
    if hit is not None and commission is not None and hit >= UP_HIT and commission <= UP_COMMISSION:
        decision, why = "up", f"達到升級標準（命中率 ≥ {UP_HIT}% 且誤踩率 ≤ {UP_COMMISSION}%）"
    elif (hit is not None and hit < DOWN_HIT) or (commission is not None and commission > DOWN_COMMISSION):
        decision, why = "down", f"符合降級標準（命中率 < {DOWN_HIT}% 或誤踩率 > {DOWN_COMMISSION}%）"
    else:
        decision, why = "keep", "在維持範圍內"

    if decision != "keep" and plan and plan["plan"].get("decision") in ("up", "down") and plan["approved_at"] and \
            datetime.fromisoformat(plan["approved_at"]) > today - timedelta(days=7):
        evidence["weekly_limit"] = True
        return {"decision": "keep", "base": base, "candidates": [base], "evidence": evidence,
                "reason": f"{metric}，{why}；但最近 7 天內已調整過一次，每週最多變動一級，先維持。"}

    level, pace = LEVEL_ORDER.index(base["difficulty"]), PACE_ORDER.index(float(base["pace"]))
    candidates = []
    step = 1 if decision == "up" else -1
    if decision != "keep":
        if 0 <= level + step < len(LEVEL_ORDER):
            candidates.append({**base, "difficulty": LEVEL_ORDER[level + step]})
        if 0 <= pace + step < len(PACE_ORDER):
            candidates.append({**base, "pace": PACE_ORDER[pace + step]})
    if not candidates:
        candidates, why = [base], why + ("，但已是最高設定" if decision == "up" else "，但已是最低設定" if decision == "down" else "")
        decision = "keep"
    change = "" if decision == "keep" else f"，建議調整為「{label(candidates[0])}」"
    return {"decision": decision, "base": base, "candidates": candidates, "evidence": evidence,
            "reason": f"{metric}，{why}{change}。"}


# ───────────── 唯讀工具（白名單）─────────────

def tool_declarations():
    from google.genai import types
    user = {"type": "string", "description": "使用者代碼，例如 U01"}
    days = {"type": "integer", "minimum": 1, "maximum": 60}
    return types.Tool(function_declarations=[
        types.FunctionDeclaration(name="get_recent_sessions", description="取得這位使用者最近幾天的訓練場次統計（唯讀）",
                                  parameters_json_schema={"type": "object", "properties": {"user_id": user, "days": days},
                                                          "required": ["user_id", "days"]}),
        types.FunctionDeclaration(name="get_metric_trend", description="取得某項指標最近幾天的逐場數值（唯讀）",
                                  parameters_json_schema={"type": "object", "properties": {
                                      "user_id": user, "days": days,
                                      "metric": {"type": "string", "enum": list(METRICS)}},
                                      "required": ["user_id", "metric", "days"]}),
        types.FunctionDeclaration(name="get_current_plan", description="取得這位使用者目前已核准的訓練計畫（唯讀）",
                                  parameters_json_schema={"type": "object", "properties": {"user_id": user},
                                                          "required": ["user_id"]}),
    ])


def run_tool(name, args, user_id, code, include_simulation):
    if args.get("user_id") != code:
        return {"error": "只能查詢目前這位使用者"}
    days = max(1, min(60, int(args.get("days") or 14)))
    since = (datetime.now(config.TAIPEI) - timedelta(days=days)).date().isoformat()
    rows = [r for r in user_sessions(user_id, include_simulation) if r["started_at"][:10] >= since][:30]
    if name == "get_recent_sessions":
        return [{"date": r["started_at"][:10], "game": GAMES[r["game_mode"]],
                 "variant": "gonogo" if r["ruleset"] == "gonogo" else "choice", "difficulty": r["difficulty"],
                 "pace": r.get("pace") or 1, "format": r["format"], "tasks": r["total_tasks"],
                 "accuracy": r["accuracy"], "hit_rate": session_metrics(r)[0],
                 "commission_rate": session_metrics(r)[1], "average_reaction_time": r["average_reaction_time"]}
                for r in rows]
    if name == "get_metric_trend":
        metric = args.get("metric")
        if metric not in METRICS:
            return {"error": "不支援的指標"}
        value = {"hit_rate": lambda r: session_metrics(r)[0], "commission_rate": lambda r: session_metrics(r)[1]}.get(
            metric, lambda r: r[metric])
        return [{"date": r["started_at"][:10], "game": GAMES[r["game_mode"]], "value": value(r)} for r in rows]
    if name == "get_current_plan":
        plan = current_plan(user_id)
        return plan["plan"] if plan else None
    return {"error": "沒有這個工具"}


# ───────────── Gemini agent ─────────────

SYSTEM_PROMPT = """你是「智慧踩踏地墊」的訓練計畫助理，替工作人員草擬下一週的遊戲設定建議。
你可以呼叫唯讀工具查看這位使用者的紀錄，最多 5 次；不能修改或刪除任何資料。
規則：
1. 遊戲、玩法、難度、作答速度必須「完全等於」輸入 candidates 其中一個選項，不可自創。
2. format 只能是 timed、practice、10、20、30；weekly_sessions 是 2～5 的整數。
3. reason 用繁體中文 120 字以內，說明依據哪些指標與數值；數值必須和輸入或工具結果完全相同，不可自行計算。
4. 不做醫療或認知判斷，不使用「退化」「惡化」「失智」「改善認知」「治療」等詞。
5. 最後只輸出一個 JSON 物件，不要其他文字：
{"game":..., "variant":..., "difficulty":..., "pace":..., "format":..., "weekly_sessions":..., "reason":...}"""


def parse_json(text):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip())
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1] if start >= 0 else text)


def gemini_plan(user_id, code, rule, note, include_simulation):
    """回傳 (proposal dict, None) 或 (None, 退回原因)。"""
    client = config.gemini_client()
    if client is None:
        return None, "未設定 GEMINI_API_KEY，使用規則結果", []
    from google.genai import types
    prompt = json.dumps({"user_id": code, "rule_decision": rule["decision"], "candidates": rule["candidates"],
                         "rule_reason": rule["reason"], "evidence": rule["evidence"]}, ensure_ascii=False)
    if note:
        prompt += f"\n工作人員補充（只可影響理由的重點，不可違反規則）：{note}"
    contents = [types.Content(role="user", parts=[types.Part.from_text(text=prompt)])]
    settings = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT, tools=[tool_declarations()], temperature=0.2,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
    log, used = [], 0
    try:
        for _ in range(MAX_TURNS):
            response = client.models.generate_content(model=config.gemini_model(), contents=contents, config=settings)
            calls = response.function_calls or []
            if not calls:
                break
            contents.append(response.candidates[0].content)
            parts = []
            for call in calls:
                used += 1
                args = dict(call.args or {})
                result = ({"error": f"已達工具呼叫上限 {MAX_TOOL_CALLS} 次，請直接輸出 JSON"} if used > MAX_TOOL_CALLS
                          else run_tool(call.name, args, user_id, code, include_simulation))
                log.append({"tool": call.name, "args": args, "result": result})
                parts.append(types.Part.from_function_response(name=call.name, response={"result": result}, id=call.id))
            contents.append(types.Content(role="user", parts=parts))
        else:
            return None, "Gemini 未在回合上限內完成，使用規則結果", log
        proposal = Proposal.model_validate(parse_json(response.text))
    except ValidationError as error:
        return None, f"Gemini 輸出不符合格式（{error.error_count()} 個錯誤），使用規則結果", log
    except ValueError:
        return None, "Gemini 輸出不是合法 JSON，使用規則結果", log
    except Exception as error:
        return None, f"Gemini 呼叫失敗（{type(error).__name__}），使用規則結果", log

    data = proposal.model_dump()
    chosen = {k: data[k] for k in ("game", "variant", "difficulty", "pace")}
    if not any({k: c.get(k) for k in chosen} == chosen for c in rule["candidates"]):
        return None, "Gemini 建議超出規則允許的範圍，使用規則結果", log
    if not 2 <= data["weekly_sessions"] <= 5:
        return None, "Gemini 建議的每週次數超出 2～5 次，使用規則結果", log
    numbers = allowed_numbers([rule["evidence"], rule["candidates"], [entry["result"] for entry in log]])
    bad = [m.group(0) for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:%|％|毫秒|ms)", data["reason"])
           if round(float(m.group(1)), 1) not in numbers]
    if bad or any(word in data["reason"] for word in BANNED):
        return None, "Gemini 理由未通過查核（數字或用語），使用規則結果", log
    return data, None, log


def propose(user_id, note=None, include_simulation=False):
    config.check_request(note)
    with database() as db:
        code = user_row(db, user_id)["code"]
    rule = rule_decision(user_id, include_simulation)
    data, check_note, log = gemini_plan(user_id, code, rule, note, include_simulation)
    if data:
        reason, source = data.pop("reason"), "gemini"
        settings = data
    else:
        reason, source = rule["reason"], "rule"
        settings = dict(rule["candidates"][0])
        settings.setdefault("weekly_sessions", DEFAULT_PLAN["weekly_sessions"])
    settings = PlanSettings.model_validate(settings).model_dump() | {"decision": rule["decision"]}
    evidence = rule["evidence"] | {"candidates": rule["candidates"], "tool_calls": log}
    with database() as db:
        db.execute("UPDATE training_plans SET status='rejected' WHERE user_id=? AND status='proposed'", (user_id,))
        cursor = db.execute("""INSERT INTO training_plans (user_id,plan_json,reason,evidence_json,source,check_note,status,created_at)
                               VALUES (?,?,?,?,?,?,'proposed',?)""",
                            (user_id, json.dumps(settings, ensure_ascii=False), reason,
                             json.dumps(evidence, ensure_ascii=False), source, check_note, now()))
        return plan_row(db, cursor.lastrowid)


def plan_row(db, plan_id):
    row = db.execute("SELECT * FROM training_plans WHERE id=?", (plan_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "找不到訓練計畫")
    return dict(row) | {"plan": json.loads(row["plan_json"]), "evidence": json.loads(row["evidence_json"])}


def register_plans(app: FastAPI):
    @app.post("/api/users/{user_id}/plans/propose", status_code=201)
    def propose_plan(user_id: int, body: Propose):
        return propose(user_id, body.note, body.include_simulation)

    @app.get("/api/users/{user_id}/plans")
    def list_plans(user_id: int):
        with database() as db:
            user_row(db, user_id)
            ids = [row["id"] for row in db.execute(
                "SELECT id FROM training_plans WHERE user_id=? ORDER BY id DESC LIMIT 20", (user_id,))]
            return [plan_row(db, plan_id) for plan_id in ids]

    @app.get("/api/users/{user_id}/plan")
    def approved_plan(user_id: int):
        plan = current_plan(user_id)
        return {"plan": plan["plan"] if plan else None, "approved_at": plan["approved_at"] if plan else None,
                "reason": plan["reason"] if plan else None}

    @app.post("/api/plans/{plan_id}/{action}")
    def decide(plan_id: int, action: Literal["approve", "reject"]):
        with database() as db:
            row = plan_row(db, plan_id)
            if row["status"] != "proposed":
                raise HTTPException(409, "只有待核准的計畫可以核准或退回")
            db.execute("UPDATE training_plans SET status=?, approved_at=? WHERE id=?",
                       ("approved" if action == "approve" else "rejected", now() if action == "approve" else None, plan_id))
            return plan_row(db, plan_id)
