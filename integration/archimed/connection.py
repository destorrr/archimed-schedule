"""Explicit, read-only pilot connection. No connection is opened at import time."""
import os
import logging
from dataclasses import dataclass,field

TLS_MODES = {"off": ("no","no"), "trust": ("yes","yes"), "strict": ("yes","no")}
TLS_WARNINGS = {
    "off": "MIS_TLS_MODE=off: шифрование полного сеанса МИС не запрашивается; данные могут передаваться открыто.",
    "trust": "MIS_TLS_MODE=trust: соединение с МИС шифруется без проверки сертификата сервера.",
}
CONNECTION_ERRORS = {
    "mis_tls_off_conflict": "Ошибка TLS в режиме off: сервер может требовать шифрование (Force Encryption=Yes). Проверьте настройку с DBA; явно выберите MIS_TLS_MODE=trust или strict.",
    "mis_tls_failed": "Ошибка TLS подключения к МИС. Проверьте сертификат, CA, имя сервера и выбранный режим MIS_TLS_MODE.",
    "mis_connect_failed": "Ошибка подключения к МИС. Проверьте доступность, драйвер и параметры подключения.",
}
class MisTlsModeError(ValueError):
    pass

def validate_tls_mode(mode):
    if mode not in TLS_MODES:
        raise MisTlsModeError("MIS_TLS_MODE: допустимы только off, trust, strict")
    return mode

def tls_mode_from_env():
    return validate_tls_mode(os.getenv("MIS_TLS_MODE","off"))

def warn_tls_mode(mode, *, demo=False):
    mode=validate_tls_mode(mode)
    if mode in TLS_WARNINGS:
        logging.getLogger(__name__).warning("%s%s",TLS_WARNINGS[mode]," DEMO: подключение к реальной МИС не выполняется." if demo else "")

class MisConnectionError(RuntimeError):
    """Fixed safe diagnostic; never expose raw ODBC errors."""
    def __init__(self,code):
        self.code=code
        super().__init__(CONNECTION_ERRORS[code])

def connection_error(mode,exc):
    # Inspect diagnostics only for classification. Never log or return their text.
    detail=str(exc).casefold()
    tls_failure=any(word in detail for word in (
        "ssl provider","tls handshake","ssl handshake","certificate verify",
        "certificate chain","self-signed certificate","force encryption",
        "requires encryption","encryption required","encryption is required",
        "certificate validation","certificate has expired","certificate name mismatch"))
    if tls_failure:
        return MisConnectionError("mis_tls_off_conflict" if mode=="off" else "mis_tls_failed")
    return MisConnectionError("mis_connect_failed")

def quote(value):
    return "{"+value.replace("}","}}")+"}"

@dataclass(frozen=True)
class MisConnection:
    server:str=field(repr=False)
    login:str=field(repr=False)
    password:str=field(repr=False)
    database:str="Arch2025"
    driver:str="ODBC Driver 18 for SQL Server"
    connect_timeout:int=10
    query_timeout:int=30
    tls_mode:str="off"

    def __post_init__(self):
        validate_tls_mode(self.tls_mode)
        if not all(v and "\x00" not in v for v in (self.server,self.login,self.password)):
            raise ValueError("Не заполнены параметры подключения МИС")
        if self.database!="Arch2025" or self.driver!="ODBC Driver 18 for SQL Server":
            raise ValueError("Недопустимая база или драйвер МИС")
        if not 1<=self.connect_timeout<=30 or not 1<=self.query_timeout<=60:
            raise ValueError("Недопустимый таймаут МИС")

    @classmethod
    def from_env(cls, *, tls_mode=None):
        mode=tls_mode_from_env() if tls_mode is None else validate_tls_mode(tls_mode)
        if os.getenv("MIS_PREFLIGHT_ENABLED","false")!="true":
            raise ValueError("Предварительная проверка МИС не разрешена")
        return cls(os.getenv("MIS_SERVER",""),os.getenv("MIS_LOGIN",""),os.getenv("MIS_PASSWORD",""),tls_mode=mode)

    def connect(self,connector=None):
        if connector is None:
            import pyodbc
            connector=pyodbc.connect
        encrypt,trust=TLS_MODES[self.tls_mode]
        fields={"DRIVER":self.driver,"SERVER":self.server,"DATABASE":self.database,
                "UID":self.login,"PWD":self.password,"Encrypt":encrypt,
                "TrustServerCertificate":trust,"ApplicationIntent":"ReadOnly","APP":"archimed-schedule-preflight"}
        try:
            connection=connector(";".join(k+"="+quote(v) for k,v in fields.items()),
                                 timeout=self.connect_timeout,autocommit=True,readonly=True)
        except Exception as exc:
            raise connection_error(self.tls_mode,exc) from None
        try:
            connection.timeout=self.query_timeout
            return connection
        except Exception:
            try:
                connection.close()
            except Exception:
                pass
            raise MisConnectionError("mis_connect_failed") from None
