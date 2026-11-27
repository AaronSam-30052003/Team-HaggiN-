import os
import tempfile
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "MavCode AI"
    app_env: str = "development"
    jwt_secret: str = "hexaware-mavericks-2026-secret-key"
    jwt_expire_minutes: int = 720

    supabase_db_url: str = ""
    database_url: str = ""
    postgres_url: str = ""
    postgres_url_non_pooling: str = ""
    postgres_prisma_url: str = ""
    prisma_database_url: str = ""
    supabase_url: str = ""

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_fast_model: str = "llama-3.1-8b-instant"

    sandbox_mode: str = "subprocess"
    sandbox_timeout_sec: int = 5
    demo_fallback: bool = True

    @property
    def external_database_url(self) -> str:
        for raw in (
            self.supabase_db_url,
            self.database_url,
            self.postgres_url,
            self.postgres_url_non_pooling,
            self.postgres_prisma_url,
            self.prisma_database_url,
            os.getenv("SUPABASE_DB_URL", ""),
            os.getenv("DATABASE_URL", ""),
            os.getenv("POSTGRES_URL", ""),
            os.getenv("POSTGRES_URL_NON_POOLING", ""),
            os.getenv("POSTGRES_PRISMA_URL", ""),
            os.getenv("PRISMA_DATABASE_URL", ""),
        ):
            val = (raw or "").strip()
            if val:
                return val
        return ""

    @property
    def database_source(self) -> str:
        if self.external_database_url:
            return "supabase"
        if os.getenv("VERCEL"):
            return "vercel_tmp_ephemeral"
        return "local_sqlite_fallback"

    @property
    def resolved_database_url(self) -> str:
        ext = self.external_database_url
        if ext:
            if ext.startswith("postgres://"):
                return "postgresql+pg8000://" + ext[len("postgres://"):]
            if ext.startswith("postgresql://"):
                return "postgresql+pg8000://" + ext[len("postgresql://"):]
            if ext.startswith("postgresql+psycopg2://"):
                return "postgresql+pg8000://" + ext[len("postgresql+psycopg2://"):]
            if ext.startswith("postgresql+asyncpg://"):
                return "postgresql+pg8000://" + ext[len("postgresql+asyncpg://"):]
            return ext

        if os.getenv("VERCEL"):
            tmp_db = Path(tempfile.gettempdir()) / "mavpulse.db"
            return f"sqlite:///{tmp_db.as_posix()}"

        local_db = Path(__file__).resolve().parent.parent / "mavpulse_local.db"
        return f"sqlite:///{local_db.as_posix()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
