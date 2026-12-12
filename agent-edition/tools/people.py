"""使用者代碼與照護者。使用者只存代碼（如 U01），不存真名；照護者的 email 只用於寄週報，不送給 AI。"""

import re

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

from training_store import database, now

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


class NewUser(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9-]{1,12}$", description="英數代碼，例如 U01；不要用真名")

    @field_validator("code")
    @classmethod
    def upper(cls, value):
        return value.upper()


class UserPatch(BaseModel):
    active: bool


class Caregiver(BaseModel):
    name: str = Field(min_length=1, max_length=30, description="稱呼，例如「女兒」")
    email: str = Field(max_length=120)
    receive_reports: bool = True

    @field_validator("email")
    @classmethod
    def valid_email(cls, value):
        value = value.strip()
        if not EMAIL.match(value):
            raise ValueError("email 格式不正確")
        return value


class CaregiverPatch(BaseModel):
    receive_reports: bool


def user_row(db, user_id):
    row = db.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "找不到使用者")
    return row


def list_users(include_inactive=True):
    with database() as db:
        rows = db.execute("""
            SELECT u.id, u.code, COALESCE(n.name,u.code) AS display_name, u.active, u.created_at,
                   (SELECT COUNT(*) FROM caregivers c WHERE c.user_id = u.id) AS caregiver_count,
                   (SELECT COUNT(*) FROM training_sessions s WHERE s.user_id = u.id AND s.status <> 'active') AS session_count,
                   (SELECT MAX(started_at) FROM training_sessions s WHERE s.user_id = u.id) AS last_session
            FROM users u LEFT JOIN tester_names n ON n.user_id=u.id ORDER BY u.id""").fetchall()
    return [dict(row) | {"active": bool(row["active"])} for row in rows if include_inactive or row["active"]]


def caregivers_for(user_id, only_receiving=False):
    with database() as db:
        query = "SELECT * FROM caregivers WHERE user_id=?" + (" AND receive_reports=1" if only_receiving else "")
        return [dict(row) | {"receive_reports": bool(row["receive_reports"])}
                for row in db.execute(query + " ORDER BY id", (user_id,))]


def register_people(app: FastAPI):
    @app.get("/api/users")
    def users(active_only: bool = False):
        return list_users(not active_only)

    @app.post("/api/users", status_code=201)
    def add_user(body: NewUser):
        with database() as db:
            if db.execute("SELECT 1 FROM users WHERE code=?", (body.code,)).fetchone():
                raise HTTPException(409, "代碼已存在")
            cursor = db.execute("INSERT INTO users (name, code, active, created_at) VALUES (?,?,1,?)",
                                (body.code, body.code, now()))
            return dict(user_row(db, cursor.lastrowid))

    @app.patch("/api/users/{user_id}")
    def patch_user(user_id: int, body: UserPatch):
        if user_id == 1 and not body.active:
            raise HTTPException(409, "預設的本機使用者不能停用")
        with database() as db:
            user_row(db, user_id)
            db.execute("UPDATE users SET active=? WHERE id=?", (body.active, user_id))
        return {"id": user_id, "active": body.active}

    @app.get("/api/users/{user_id}/caregivers")
    def caregivers(user_id: int):
        with database() as db:
            user_row(db, user_id)
        return caregivers_for(user_id)

    @app.post("/api/users/{user_id}/caregivers", status_code=201)
    def add_caregiver(user_id: int, body: Caregiver):
        with database() as db:
            user_row(db, user_id)
            cursor = db.execute("INSERT INTO caregivers (user_id,name,email,receive_reports,created_at) VALUES (?,?,?,?,?)",
                                (user_id, body.name, body.email, body.receive_reports, now()))
            return {"id": cursor.lastrowid, "user_id": user_id, **body.model_dump()}

    @app.patch("/api/caregivers/{caregiver_id}")
    def patch_caregiver(caregiver_id: int, body: CaregiverPatch):
        with database() as db:
            if not db.execute("UPDATE caregivers SET receive_reports=? WHERE id=?",
                              (body.receive_reports, caregiver_id)).rowcount:
                raise HTTPException(404, "找不到照護者")
        return {"id": caregiver_id, **body.model_dump()}

    @app.delete("/api/caregivers/{caregiver_id}")
    def delete_caregiver(caregiver_id: int):
        with database() as db:
            if not db.execute("DELETE FROM caregivers WHERE id=?", (caregiver_id,)).rowcount:
                raise HTTPException(404, "找不到照護者")
        return {"deleted": True}
