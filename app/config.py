"""Configuration for the local application database (never the MIS)."""
import os
from dataclasses import dataclass, field

from sqlalchemy.engine import URL


@dataclass(frozen=True)
class Settings:
    mode: str = "DEMO"
    db_host: str = "schedule-db"
    db_port: int = 5432
    db_name: str = "schedule"
    db_user: str = "schedule"
    demo_http: bool = False
    db_password: str = field(default="", repr=False)

    def __post_init__(self):
        # Fail closed until the read-only adapter is implemented.
        if self.mode != "DEMO":
            raise ValueError("Пока доступен только DEMO")
        if not self.db_password:
            raise ValueError("POSTGRES_PASSWORD обязателен")
        if not 1 <= self.db_port <= 65535:
            raise ValueError("Некорректный порт PostgreSQL")

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.db_user, password=self.db_password,
            host=self.db_host, port=self.db_port, database=self.db_name,
        )

    @classmethod
    def from_env(cls):
        return cls(
            demo_http=os.getenv("DEMO_HTTP", "false").lower() == "true",
            mode=os.getenv("APP_MODE", "DEMO").upper(),
            db_host=os.getenv("DB_HOST", "schedule-db"),
            db_port=int(os.getenv("DB_PORT", "5432")),
            db_name=os.getenv("POSTGRES_DB", "schedule"),
            db_user=os.getenv("POSTGRES_USER", "schedule"),
            db_password=os.getenv("POSTGRES_PASSWORD", ""),
        )
