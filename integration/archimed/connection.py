"""Explicit, read-only pilot connection. No connection is opened at import time."""
import os
from dataclasses import dataclass,field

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

    def __post_init__(self):
        if not all(v and "\x00" not in v for v in (self.server,self.login,self.password)):
            raise ValueError("Не заполнены параметры подключения МИС")
        if self.database!="Arch2025" or self.driver!="ODBC Driver 18 for SQL Server":
            raise ValueError("Недопустимая база или драйвер МИС")
        if not 1<=self.connect_timeout<=30 or not 1<=self.query_timeout<=60:
            raise ValueError("Недопустимый таймаут МИС")

    @classmethod
    def from_env(cls):
        if os.getenv("MIS_PREFLIGHT_ENABLED","false")!="true":
            raise ValueError("Предварительная проверка МИС не разрешена")
        return cls(os.getenv("MIS_SERVER",""),os.getenv("MIS_LOGIN",""),os.getenv("MIS_PASSWORD",""))

    def connect(self,connector=None):
        if connector is None:
            import pyodbc
            connector=pyodbc.connect
        fields={"DRIVER":self.driver,"SERVER":self.server,"DATABASE":self.database,
                "UID":self.login,"PWD":self.password,"Encrypt":"yes",
                "TrustServerCertificate":"no","ApplicationIntent":"ReadOnly","APP":"archimed-schedule-preflight"}
        connection=connector(";".join(k+"="+quote(v) for k,v in fields.items()),
                             timeout=self.connect_timeout,autocommit=True,readonly=True)
        try:
            connection.timeout=self.query_timeout
            return connection
        except Exception:
            connection.close()
            raise
