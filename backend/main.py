import hmac
import os
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    from secrets_config import EDITOR_PIN, SESSION_SECRET
except ImportError:
    EDITOR_PIN = os.environ.get("CYBERDECK_EDITOR_PIN", "").strip()
    SESSION_SECRET = os.environ.get("CYBERDECK_SESSION_SECRET") or secrets.token_hex(32)
    if len(EDITOR_PIN) != 8 or not EDITOR_PIN.isdigit():
        raise RuntimeError(
            "Missing backend/secrets_config.py (copy backend/secrets_config.example.py "
            "to backend/secrets_config.py) or set an 8-digit CYBERDECK_EDITOR_PIN env var."
        )

app = FastAPI(title="Cyberdeck FastAPI")


@app.middleware("http")
async def disable_static_cache(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "diary.db")
FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "../frontend"))
EDITOR_HTML_PATH = os.path.join(FRONTEND_DIR, "editor.html")
EDITOR_HTML_REALPATH = os.path.realpath(EDITOR_HTML_PATH)
COOKIE_NAME = "cyberdeck_session"
PACIFIC_TZ = ZoneInfo("America/Los_Angeles")
DISPLAY_TS_FORMAT = "%m/%d/%Y %I:%M %p %Z"
SESSION_TTL_SECONDS = 60 * 60 * 12
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 60

ACTIVE_SESSIONS: dict[str, float] = {}
failed_login_attempts = 0
lockout_until = 0.0


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


init_db()


def prune_expired_sessions(now: float) -> None:
    expired = [tok for tok, exp in ACTIVE_SESSIONS.items() if now >= exp]
    for tok in expired:
        ACTIVE_SESSIONS.pop(tok, None)


def create_session_token() -> str:
    """Issue a fresh per-login session token tied to server SESSION_SECRET."""
    now = time.monotonic()
    prune_expired_sessions(now)
    nonce = secrets.token_urlsafe(32)
    token = hmac.new(
        SESSION_SECRET.encode("utf-8"),
        nonce.encode("utf-8"),
        "sha256",
    ).hexdigest()
    ACTIVE_SESSIONS[token] = now + SESSION_TTL_SECONDS
    return token


def is_valid_session(request: Request) -> bool:
    """Validate and check expiry of the active session cookie."""
    token = request.cookies.get(COOKIE_NAME, "")
    if not token:
        return False
    now = time.monotonic()
    prune_expired_sessions(now)
    for active_token, expires_at in ACTIVE_SESSIONS.items():
        if hmac.compare_digest(token, active_token):
            return now < expires_at
    return False


def require_local_cyberdeck(request: Request) -> None:
    """Block any request routed through Cloudflare Tunnel or non-loopback IPs."""
    client_host = request.client.host if request.client else ""
    proxy_headers = (
        "cf-connecting-ip",
        "cf-ray",
        "cf-visitor",
        "forwarded",
        "true-client-ip",
        "via",
        "x-forwarded-for",
        "x-forwarded-host",
        "x-forwarded-proto",
        "x-real-ip",
    )
    has_proxy_header = any(h in request.headers for h in proxy_headers)

    if client_host not in ("127.0.0.1", "::1", "::ffff:127.0.0.1") or has_proxy_header:
        raise HTTPException(
            status_code=403,
            detail="Forbidden: Editor access is restricted to the local Cyberdeck terminal.",
        )


def require_editor_auth(request: Request) -> None:
    """Verify valid active session cookie."""
    if not is_valid_session(request):
        raise HTTPException(status_code=401, detail="Unauthorized: 8-digit PIN required.")


class LoginPayload(BaseModel):
    pin: str = Field(..., min_length=8, max_length=8)


class PostPayload(BaseModel):
    title: str = Field(..., min_length=1, max_length=140)
    body: str = Field(..., min_length=1, max_length=20000)


def format_pacific_timestamp(raw_ts: str) -> str:
    """Convert stored UTC or ISO timestamps into MM/DD/YYYY Pacific Time."""
    for fmt in (DISPLAY_TS_FORMAT, "%Y-%m-%d %H:%M %Z", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(raw_ts, fmt)
            if fmt == DISPLAY_TS_FORMAT:
                return raw_ts
            dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(PACIFIC_TZ).strftime(DISPLAY_TS_FORMAT)
        except ValueError:
            continue
    return raw_ts


@app.get("/api/health")
def health():
    return {"status": "online", "app": "cyberdeck", "port": 8001}


# --- Public Read-Only Endpoint ---
@app.get("/api/posts")
def list_posts():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, title, body, created_at FROM posts ORDER BY id DESC"
        ).fetchall()
    posts = []
    for row in rows:
        item = dict(row)
        item["created_at"] = format_pacific_timestamp(item["created_at"])
        posts.append(item)
    return {"posts": posts}


# --- Cyberdeck-Only Auth & Write Endpoints ---
@app.get("/api/auth/status", dependencies=[Depends(require_local_cyberdeck)])
def auth_status(request: Request):
    return {"authenticated": is_valid_session(request)}


@app.post("/api/auth/login", dependencies=[Depends(require_local_cyberdeck)])
def login(payload: LoginPayload, response: Response):
    global failed_login_attempts, lockout_until

    now = time.monotonic()
    if now < lockout_until:
        raise HTTPException(
            status_code=429,
            detail="Too many failed attempts. Try again shortly.",
        )

    pin = payload.pin.strip()
    if len(pin) != 8 or not pin.isdigit() or not hmac.compare_digest(pin, EDITOR_PIN):
        failed_login_attempts += 1
        if failed_login_attempts >= MAX_FAILED_ATTEMPTS:
            lockout_until = now + LOCKOUT_SECONDS
            failed_login_attempts = 0
        raise HTTPException(status_code=401, detail="Invalid 8-digit passcode.")

    failed_login_attempts = 0
    lockout_until = 0.0
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_session_token(),
        httponly=True,
        samesite="strict",
        max_age=SESSION_TTL_SECONDS,
    )
    return {"status": "unlocked"}


@app.post("/api/auth/logout", dependencies=[Depends(require_local_cyberdeck)])
def logout(request: Request, response: Response):
    token = request.cookies.get(COOKIE_NAME, "")
    if token:
        for active_token in list(ACTIVE_SESSIONS.keys()):
            if hmac.compare_digest(token, active_token):
                ACTIVE_SESSIONS.pop(active_token, None)
    response.delete_cookie(key=COOKIE_NAME, samesite="strict")
    return {"status": "locked"}


@app.post(
    "/api/posts",
    status_code=201,
    dependencies=[Depends(require_local_cyberdeck), Depends(require_editor_auth)],
)
def create_post(payload: PostPayload):
    title = payload.title.strip()
    body = payload.body.strip()
    if not title or not body:
        raise HTTPException(status_code=400, detail="Title and body cannot be blank.")

    created_at = datetime.now(PACIFIC_TZ).strftime(DISPLAY_TS_FORMAT)
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(
            "INSERT INTO posts (title, body, created_at) VALUES (?, ?, ?)",
            (title, body, created_at),
        )
        conn.commit()
        post_id = cursor.lastrowid

    return {"id": post_id, "title": title, "body": body, "created_at": created_at}


@app.delete(
    "/api/posts/{post_id}",
    dependencies=[Depends(require_local_cyberdeck), Depends(require_editor_auth)],
)
def delete_post(post_id: int):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
        conn.commit()
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Entry not found.")
    return {"status": "deleted", "id": post_id}


class PublicStaticFiles(StaticFiles):
    """Serve public frontend assets while blocking direct static access to editor.html."""

    def lookup_path(self, path: str) -> tuple[str, os.stat_result | None]:
        full_path, stat_result = super().lookup_path(path)
        if full_path and os.path.realpath(full_path) == EDITOR_HTML_REALPATH:
            return "", None
        return full_path, stat_result


# --- Protected Local Editor Routes (Blocks Both /editor and /editor.html Publicly) ---
@app.get("/editor", dependencies=[Depends(require_local_cyberdeck)])
@app.get("/editor.html", dependencies=[Depends(require_local_cyberdeck)])
def serve_editor():
    return FileResponse(EDITOR_HTML_PATH)


# --- Public Static Site ---
app.mount("/", PublicStaticFiles(directory=FRONTEND_DIR, html=True), name="static")
