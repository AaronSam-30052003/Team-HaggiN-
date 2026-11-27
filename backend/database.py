import os
import ssl
from collections.abc import Generator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from backend.config import get_settings


class Base(DeclarativeBase):
    pass


def _prepare_engine_url_and_args(raw_url: str) -> tuple[str, dict]:
    if raw_url.startswith("sqlite"):
        return raw_url, {"connect_args": {"check_same_thread": False}}

    parsed = urlsplit(raw_url)
    host = (parsed.hostname or "").lower()
    is_local = host in ("localhost", "127.0.0.1", "::1", "")
    params = parse_qsl(parsed.query, keep_blank_values=True)

    ssl_off = any(k.lower() == "sslmode" and v.lower() == "disable" for k, v in params)
    ssl_on = any(k.lower() in ("sslmode", "ssl") and v.lower() != "disable" for k, v in params) or not is_local
    clean_params = [
        (k, v)
        for k, v in params
        if k.lower() not in ("sslmode", "channel_binding", "pgbouncer", "supa", "ssl")
    ]
    clean_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(clean_params), parsed.fragment))

    kwargs: dict = {"pool_pre_ping": True}
    if ssl_on and not ssl_off:
        kwargs["connect_args"] = {"ssl_context": ssl.create_default_context()}
    if os.getenv("VERCEL"):
        kwargs["poolclass"] = NullPool
    else:
        kwargs["pool_recycle"] = 300
    return clean_url, kwargs


def build_engine():
    settings = get_settings()
    clean_url, kwargs = _prepare_engine_url_and_args(settings.resolved_database_url)
    return create_engine(clean_url, **kwargs)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db() -> None:
    from backend import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "candidate_sessions" in tables:
            cols = {c["name"] for c in inspector.get_columns("candidate_sessions")}
            if "user_id" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN user_id INTEGER NULL"))
            if "flag_count" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN flag_count INTEGER NOT NULL DEFAULT 0"))
            if "terminated_reason" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN terminated_reason VARCHAR(255) NOT NULL DEFAULT ''"))
            if "coding_seconds" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN coding_seconds INTEGER NOT NULL DEFAULT 0"))
            if "prompting_seconds" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN prompting_seconds INTEGER NOT NULL DEFAULT 0"))
        if "challenges" in tables:
            ch_cols = {c["name"] for c in inspector.get_columns("challenges")}
            if "starter_templates" not in ch_cols:
                conn.execute(text("ALTER TABLE challenges ADD COLUMN starter_templates JSON NULL"))
            if "reference_solutions" not in ch_cols:
                conn.execute(text("ALTER TABLE challenges ADD COLUMN reference_solutions JSON NULL"))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
