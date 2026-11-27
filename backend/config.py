import os
import tempfile
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "MavCode AI"
    app_env: str = "development"
    jwt_secret: str = "hexaware-mavericks-2026-secret-key"
    jwt_expire_minutes: int = 720

    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = "pass@word1"
    mysql_db: str = "mavcode_ai"
    database_url: str = ""
    postgres_url: str = ""
    postgres_url_non_pooling: str = ""
    prisma_database_url: str = ""
    mysql_url: str = ""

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
            self.database_url,
            self.postgres_url,
            self.postgres_url_non_pooling,
            self.mysql_url,
            os.getenv("DATABASE_URL", ""),
            os.getenv("POSTGRES_URL", ""),
            os.getenv("POSTGRES_URL_NON_POOLING", ""),
            os.getenv("MYSQL_URL", ""),
        ):
            val = (raw or "").strip()
            if val:
                return val
        return ""

    @property
    def database_source(self) -> str:
        if self.external_database_url:
            return "cloud_url"
        if os.getenv("VERCEL"):
            return "vercel_tmp_ephemeral"
        return "local_mysql"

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
            if ext.startswith("mysql://"):
                return "mysql+pymysql://" + ext[len("mysql://"):]
            if ext.startswith("mysql+mysqldb://"):
                return "mysql+pymysql://" + ext[len("mysql+mysqldb://"):]
            return ext

        if os.getenv("VERCEL"):
            tmp_db = Path(tempfile.gettempdir()) / "mavpulse.db"
            return f"sqlite:///{tmp_db.as_posix()}"

        user = quote_plus(self.mysql_user)
        pwd = quote_plus(self.mysql_password)
        auth = f"{user}:{pwd}" if self.mysql_password else user
        return f"mysql+pymysql://{auth}@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}?charset=utf8mb4"


@lru_cache
def get_settings() -> Settings:
    return Settings()
