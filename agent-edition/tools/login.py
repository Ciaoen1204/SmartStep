"""Local tester accounts with hashed passwords and expiring opaque sessions."""

import hashlib
import hmac
import secrets
import time
import unicodedata
from sqlite3 import IntegrityError

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

COOKIE = "mat_tester"
SESSION_TTL = 12 * 60 * 60


class Credentials(BaseModel):
    code: str = Field(pattern=r"^[A-Za-z0-9-]{1,12}$")
    password: str = Field(min_length=6, max_length=128)


class NamedCredentials(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=6, max_length=128)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value):
        value = unicodedata.normalize("NFKC", value).strip()
        if not value or len(value) > 32 or any(unicodedata.category(ch).startswith("C") for ch in value):
            raise ValueError("請輸入有效的帳號")
        return value


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def prepare_login(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS tester_credentials (
            user_id INTEGER PRIMARY KEY REFERENCES users(id),
            salt BLOB NOT NULL, password_hash BLOB NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tester_sessions (
            token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
            expires_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS tester_names (
            user_id INTEGER PRIMARY KEY REFERENCES users(id),
            name TEXT NOT NULL,
            login_name TEXT NOT NULL UNIQUE
        );
    """)


def current_tester(db, request, required=True):
    token = request.cookies.get(COOKIE)
    row = None
    if token:
        row = db.execute("""SELECT u.id, u.code, COALESCE(n.name,u.code) AS name
                           FROM tester_sessions s JOIN users u ON u.id=s.user_id
                           LEFT JOIN tester_names n ON n.user_id=u.id
                           WHERE s.token=? AND s.expires_at>? AND u.active=1""",
                         (token_hash(token), int(time.time()))).fetchone()
    if row is None and required:
        raise HTTPException(401, "請先登入測試者帳號")
    return dict(row) if row else None


def register_login(app, database, now):
    def new_session(db, request, response, user):
        previous = request.cookies.get(COOKIE)
        if previous:
            db.execute("DELETE FROM tester_sessions WHERE token=?", (token_hash(previous),))
        stamp = int(time.time())
        db.execute("DELETE FROM tester_sessions WHERE expires_at<=?", (stamp,))
        token = secrets.token_urlsafe(32)
        db.execute("INSERT INTO tester_sessions VALUES (?,?,?)", (token_hash(token), user["id"], stamp+SESSION_TTL))
        response.set_cookie(COOKIE, token, max_age=SESSION_TTL, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https")
        name = db.execute("SELECT name FROM tester_names WHERE user_id=?", (user["id"],)).fetchone()
        return {"id": user["id"], "code": user["code"], "name": name["name"] if name else user["code"]}

    @app.get("/api/login/current")
    def session(request: Request):
        with database() as db:
            return {"user": current_tester(db, request, required=False)}

    @app.post("/api/login/register", status_code=201)
    def register(body: Credentials, request: Request, response: Response):
        code = body.code.upper()
        salt = secrets.token_bytes(16)
        try:
            with database() as db:
                user_id = db.execute("INSERT INTO users (name,code,active,created_at) VALUES (?,?,1,?)",
                                     (code, code, now())).lastrowid
                db.execute("INSERT INTO tester_credentials VALUES (?,?,?)",
                           (user_id, salt, password_hash(body.password, salt)))
                return new_session(db, request, response, {"id": user_id, "code": code})
        except IntegrityError:
            raise HTTPException(409, "代碼已存在。請登入，或請管理者設定此代碼的密碼。")

    @app.post("/api/login")
    def login(body: Credentials, request: Request, response: Response):
        with database() as db:
            user = db.execute("""SELECT u.id,u.code,c.salt,c.password_hash
                                 FROM users u JOIN tester_credentials c ON c.user_id=u.id
                                 WHERE u.code=? AND u.active=1""", (body.code.upper(),)).fetchone()
            derived = password_hash(body.password, user["salt"] if user else bytes(16))
            if user is None or not hmac.compare_digest(derived, user["password_hash"]):
                raise HTTPException(401, "代碼或密碼不正確")
            return new_session(db, request, response, user)

    @app.post("/api/login/name/register", status_code=201)
    def register_name(body: NamedCredentials, request: Request, response: Response):
        name_key = body.name.casefold()
        salt = secrets.token_bytes(16)
        digest = password_hash(body.password, salt)
        try:
            with database() as db:
                if db.execute("SELECT 1 FROM users WHERE code=?", (body.name.upper(),)).fetchone():
                    raise HTTPException(409, "這個帳號已存在，請登入或使用其他帳號。")
                code = "T" + secrets.token_hex(5).upper()
                user_id = db.execute("INSERT INTO users (name,code,active,created_at) VALUES (?,?,1,?)",
                                     (code, code, now())).lastrowid
                db.execute("INSERT INTO tester_names VALUES (?,?,?)", (user_id, body.name, name_key))
                db.execute("INSERT INTO tester_credentials VALUES (?,?,?)", (user_id, salt, digest))
                return new_session(db, request, response, {"id": user_id, "code": code})
        except IntegrityError:
            raise HTTPException(409, "這個帳號已註冊，請登入或使用其他帳號。")

    @app.post("/api/login/name")
    def login_name(body: NamedCredentials, request: Request, response: Response):
        with database() as db:
            user = db.execute("""SELECT u.id,u.code,c.salt,c.password_hash
                                 FROM users u JOIN tester_credentials c ON c.user_id=u.id
                                 LEFT JOIN tester_names n ON n.user_id=u.id
                                 WHERE u.active=1 AND (n.login_name=? OR u.code=?)
                                 ORDER BY n.login_name IS NOT NULL DESC LIMIT 1""",
                              (body.name.casefold(), body.name.upper())).fetchone()
            derived = password_hash(body.password, user["salt"] if user else bytes(16))
            if user is None or not hmac.compare_digest(derived, user["password_hash"]):
                raise HTTPException(401, "帳號或密碼不正確")
            return new_session(db, request, response, user)

    @app.post("/api/logout")
    def logout(request: Request, response: Response):
        if token := request.cookies.get(COOKIE):
            with database() as db:
                db.execute("DELETE FROM tester_sessions WHERE token=?", (token_hash(token),))
        response.delete_cookie(COOKIE, httponly=True, samesite="strict")
        return {"logged_out": True}

    @app.put("/api/users/{user_id}/password")
    def set_password(user_id: int, body: Credentials):
        salt = secrets.token_bytes(16)
        with database() as db:
            row = db.execute("SELECT code FROM users WHERE id=?", (user_id,)).fetchone()
            if row is None or row["code"] != body.code.upper():
                raise HTTPException(404, "找不到相符的使用者")
            db.execute("INSERT OR REPLACE INTO tester_credentials VALUES (?,?,?)",
                       (user_id, salt, password_hash(body.password, salt)))
            db.execute("DELETE FROM tester_sessions WHERE user_id=?", (user_id,))
        return {"saved": True}
