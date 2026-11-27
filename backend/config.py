from functools import lru_cache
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

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_fast_model: str = "llama-3.1-8b-instant"

    sandbox_mode: str = "subprocess"
    sandbox_timeout_sec: int = 5
    demo_fallback: bool = True

    @property
    def resolved_database_url(self) -> str:
        if self.database_url.strip():
            return self.database_url.strip()
        import os
        import tempfile
        from pathlib import Path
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
