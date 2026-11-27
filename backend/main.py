import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from backend.auth import decode_token
from backend.config import get_settings
from backend.database import SessionLocal, engine, init_db
from backend.realtime import live_manager
from backend.routers import admin, auth, evaluator, sessions
from backend.seed import seed_initial_data
from backend.services.ai_router import get_provider_status
from backend.services.sandbox import get_runtime_status

PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"
_init_lock = threading.Lock()
_initialized = False
_last_init_error: str | None = None


def ensure_app_initialized() -> bool:
    global _initialized, _last_init_error
    if _initialized:
        return True
    with _init_lock:
        if _initialized:
            return True
        try:
            init_db()
            db = SessionLocal()
            try:
                seed_initial_data(db)
            finally:
                db.close()
            _initialized = True
            _last_init_error = None
            return True
        except Exception as exc:
            _last_init_error = str(exc)
            return False


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_app_initialized()
    yield


app = FastAPI(title="MavPulse — Hexaware Mavericks Assessment Platform", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _cold_start_init_middleware(request: Request, call_next):
    path = request.url.path
    if path.startswith("/api") and path != "/api/health":
        if not ensure_app_initialized():
            return JSONResponse(
                status_code=503,
                content={
                    "detail": (
                        f"Database initialization failed: {_last_init_error or 'unreachable'}. "
                        "Verify DATABASE_URL or POSTGRES_URL environment variable."
                    )
                },
            )
    return await call_next(request)


app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(sessions.router)
app.include_router(evaluator.router)


@app.get("/api/health")
def health_check():
    settings = get_settings()
    db_ok = False
    db_err = None
    try:
        ensure_app_initialized()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = _initialized
        if not db_ok:
            db_err = _last_init_error
    except Exception as exc:
        db_err = str(exc)

    url = settings.resolved_database_url
    driver = "mysql" if url.startswith("mysql") else ("postgres" if url.startswith("postgresql") else "sqlite")
    return {
        "status": "ok" if db_ok else "degraded",
        "app": settings.app_name,
        "vercel": bool(os.getenv("VERCEL")),
        "database_driver": driver,
        "database_source": settings.database_source,
        "database_ok": db_ok,
        "database_error": db_err,
        "providers": get_provider_status(),
        "runtimes": get_runtime_status(),
    }


@app.websocket("/ws/live")
async def websocket_live(ws: WebSocket, token: str = ""):
    try:
        decode_token(token)
    except Exception:
        await ws.close(code=4401)
        return
    await live_manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        live_manager.disconnect(ws)


static_dir = PUBLIC_DIR / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
def serve_index():
    return FileResponse(str(PUBLIC_DIR / "index.html"))
