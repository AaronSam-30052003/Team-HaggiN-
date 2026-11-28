import os
from functools import lru_cache
from urllib.parse import parse_qsl, quote_plus, urlencode, urlsplit, urlunsplit
from pydantic_settings import BaseSettings, SettingsConfigDict


def _normalize_db_url(raw: str, strip_mysql_ssl_params: bool = True) -> str:
    url = raw.strip()
    if url.startswith("mysql://"):
        url = "mysql+pymysql://" + url[len("mysql://"):]
    elif url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]

    if url.startswith("mysql+pymysql://") and strip_mysql_ssl_params:
        parts = urlsplit(url)
        q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in ("ssl-mode", "sslmode", "ssl", "sslaccept")]
        if not any(k.lower() == "charset" for k, _ in q):
            q.append(("charset", "utf8mb4"))
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))
    elif url.startswith("postgresql+psycopg2://"):
        parts = urlsplit(url)
        q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() != "supa"]
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))
    return url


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
    mysql_ssl: bool = False
    database_url: str = ""
    postgres_url_non_pooling: str = ""
    postgres_url: str = ""

    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_fast_model: str = "llama-3.1-8b-instant"

    sandbox_mode: str = "subprocess"
    sandbox_timeout_sec: int = 5
    demo_fallback: bool = True

    @property
    def mysql_ssl_enabled(self) -> bool:
        if self.mysql_ssl:
            return True
        raw = self.database_url.strip().lower()
        return raw.startswith("mysql") and any(
            flag in raw for flag in ("ssl-mode=required", "sslmode=require", "ssl=true", "sslaccept=strict")
        )

    @property
    def resolved_database_url(self) -> str:
        raw = self.database_url.strip()
        if raw:
            return _normalize_db_url(raw)
        if os.getenv("VERCEL") and self.mysql_host in ("localhost", "127.0.0.1", ""):
            pg = (self.postgres_url_non_pooling or self.postgres_url).strip()
            if pg:
                return _normalize_db_url(pg)
        user = quote_plus(self.mysql_user)
        pwd = quote_plus(self.mysql_password)
        auth = f"{user}:{pwd}" if self.mysql_password else user
        return f"mysql+pymysql://{auth}@{self.mysql_host}:{self.mysql_port}/{self.mysql_db}?charset=utf8mb4"


@lru_cache
def get_settings() -> Settings:
    return Settings()
