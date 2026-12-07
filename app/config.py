"""Configuration for the local application database (never the MIS)."""
import os
from ipaddress import ip_address, ip_network
from dataclasses import dataclass, field

from sqlalchemy.engine import URL
from integration.archimed.connection import tls_mode_from_env, validate_tls_mode


@dataclass(frozen=True)
class Settings:
    mode: str = "DEMO"
    mis_tls_mode: str = "off"
    db_host: str = "schedule-db"
    db_port: int = 5432
    db_name: str = "schedule"
    db_user: str = "schedule"
    demo_http: bool = False
    demo_http_allowed_ips: tuple[str, ...] = ("127.0.0.1", "::1")
    production_http: bool = False
    production_http_allowed_networks: tuple[str, ...] = ()
    app_bind: str = "127.0.0.1"
    trusted_proxy_ips: tuple[str, ...] = ("127.0.0.1", "::1")
    production_approved: bool = False
    db_password: str = field(default="", repr=False)

    def __post_init__(self):
        validate_tls_mode(self.mis_tls_mode)
        if self.mode not in ("DEMO","PRODUCTION"):
            raise ValueError("Допустимы DEMO и PRODUCTION")
        if self.mode=="PRODUCTION" and (not self.production_approved or self.demo_http or self.db_name!="schedule_production"):
            raise ValueError("PRODUCTION требует явного допуска, отдельной БД schedule_production и DEMO_HTTP=false") 
        if self.mode=="DEMO" and self.db_name=="schedule_production":
            raise ValueError("DEMO не может использовать production БД")
        if self.production_http:
            if self.mode != "PRODUCTION" or not self.production_http_allowed_networks:
                raise ValueError("PRODUCTION_HTTP требует PRODUCTION и список доверенных сетей")
            bind = ip_address(self.app_bind)
            if bind.is_unspecified or bind.is_multicast:
                raise ValueError("PRODUCTION_HTTP требует конкретный локальный APP_BIND")
            for value in self.production_http_allowed_networks:
                network = ip_network(value, strict=True)
                if network.prefixlen == 0 or network.is_multicast:
                    raise ValueError("PRODUCTION_HTTP_ALLOWED_NETWORKS: запрещены все адреса и multicast")
        for value in self.trusted_proxy_ips:
            network = ip_network(value, strict=True)
            if network.prefixlen == 0:
                raise ValueError("TRUSTED_PROXY_IPS: запрещено доверять всем адресам")
        if self.demo_http:
            if not ip_address(self.app_bind).is_loopback:
                raise ValueError("DEMO_HTTP требует APP_BIND на loopback")
            for address in self.demo_http_allowed_ips:
                if ip_address(address).is_unspecified or ip_address(address).is_multicast:
                    raise ValueError("DEMO_HTTP_ALLOWED_IPS: только конкретные IP")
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
            mis_tls_mode=tls_mode_from_env(),
            production_approved=os.getenv("MIS_PRODUCTION_APPROVED","false")=="true",
            demo_http=os.getenv("DEMO_HTTP", "false").lower() == "true",
            demo_http_allowed_ips=tuple(x.strip() for x in os.getenv("DEMO_HTTP_ALLOWED_IPS", "127.0.0.1,::1").split(",") if x.strip()),
            production_http=os.getenv("PRODUCTION_HTTP","false").lower()=="true",
            production_http_allowed_networks=tuple(x.strip() for x in os.getenv("PRODUCTION_HTTP_ALLOWED_NETWORKS","").split(",") if x.strip()),
            app_bind=os.getenv("APP_BIND", "127.0.0.1"),
            trusted_proxy_ips=tuple(x.strip() for x in os.getenv("TRUSTED_PROXY_IPS", "127.0.0.1,::1").split(",") if x.strip()),
            mode=os.getenv("APP_MODE", "DEMO").upper(),
            db_host=os.getenv("DB_HOST", "schedule-db"),
            db_port=int(os.getenv("DB_PORT", "5432")),
            db_name=os.getenv("POSTGRES_DB", "schedule"),
            db_user=os.getenv("POSTGRES_USER", "schedule"),
            db_password=os.getenv("POSTGRES_PASSWORD", ""),
        )
