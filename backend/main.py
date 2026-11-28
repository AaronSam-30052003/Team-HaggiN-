import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.auth import decode_token
from backend.config import get_settings
from backend.database import SessionLocal, init_db
from backend.realtime import live_manager
from backend.routers import admin, auth, evaluator, sessions
from backend.seed import seed_initial_data
from backend.services.ai_router import get_provider_status
from backend.services.sandbox import get_runtime_status

PUBLIC_DIR = Path(__file__).resolve().parent.parent / "public"
_init_lock = threading.Lock()
_initialized = False


def ensure_app_initialized() -> None:
    global _initialized
    if _initialized:
        return
    with _init_lock:
        if _initialized:
            return
        init_db()
        db = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()
        _initialized = True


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
    if request.url.path.startswith("/api"):
        ensure_app_initialized()
    return await call_next(request)


app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(sessions.router)
app.include_router(evaluator.router)


@app.get("/api/health")
def health_check():
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "vercel": bool(os.getenv("VERCEL")),
        "database_driver": "mysql" if settings.resolved_database_url.startswith("mysql") else "postgresql",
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
