from collections.abc import Generator
import pymysql
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import get_settings


class Base(DeclarativeBase):
    pass


def ensure_mysql_database() -> None:
    settings = get_settings()
    url = settings.resolved_database_url
    if settings.database_url.strip() or not url.startswith("mysql+pymysql://"):
        return
    conn_kwargs = dict(
        host=settings.mysql_host,
        port=settings.mysql_port,
        user=settings.mysql_user,
        password=settings.mysql_password,
        charset="utf8mb4",
        autocommit=True,
    )
    if settings.mysql_ssl_enabled:
        conn_kwargs["ssl"] = {}
    conn = pymysql.connect(**conn_kwargs)
    try:
        with conn.cursor() as cursor:
            db_name = settings.mysql_db.replace("`", "")
            cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
    except Exception:
        pass
    finally:
        conn.close()


def build_engine():
    settings = get_settings()
    url = settings.resolved_database_url
    kwargs = {"pool_pre_ping": True, "pool_recycle": 1800}
    if url.startswith("mysql+pymysql://") and settings.mysql_ssl_enabled:
        kwargs["connect_args"] = {"ssl": {}}
    return create_engine(url, **kwargs)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db() -> None:
    ensure_mysql_database()
    from backend import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "candidate_sessions" in tables:
            cols = {c["name"] for c in inspector.get_columns("candidate_sessions")}
            if "user_id" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN user_id INT NULL"))
            if "flag_count" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN flag_count INT NOT NULL DEFAULT 0"))
            if "terminated_reason" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN terminated_reason VARCHAR(255) NOT NULL DEFAULT ''"))
            if "coding_seconds" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN coding_seconds INT NOT NULL DEFAULT 0"))
            if "prompting_seconds" not in cols:
                conn.execute(text("ALTER TABLE candidate_sessions ADD COLUMN prompting_seconds INT NOT NULL DEFAULT 0"))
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
