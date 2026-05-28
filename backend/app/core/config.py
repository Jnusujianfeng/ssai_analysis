"""Application configuration via environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    app_name: str = "SSAI Analysis Platform"
    app_version: str = "0.1.0"
    debug: bool = False

    # Database — set dev_mode=true to use SQLite (no MySQL needed)
    dev_mode: bool = True
    db_host: str = "localhost"
    db_port: int = 3306
    db_user: str = "root"
    db_password: str = ""
    db_database: str = "ssai_analysis"

    # Redis (Celery broker) — disabled in dev mode
    redis_url: str = "redis://localhost:6379/0"

    # File storage
    data_dir: str = "./data"
    export_dir: str = "./reports/exports"

    @property
    def database_url(self) -> str:
        if self.dev_mode:
            return "sqlite+aiosqlite:///./ssai_dev.db"
        return f"mysql+aiomysql://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_database}"

    @property
    def database_url_sync(self) -> str:
        if self.dev_mode:
            return "sqlite:///./ssai_dev.db"
        return f"mysql+pymysql://{self.db_user}:{self.db_password}@{self.db_host}:{self.db_port}/{self.db_database}"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
