"""Bounded configurable retention; never delete the last successful snapshot."""
from datetime import datetime, timezone, timedelta
from sqlalchemy import delete, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.models import SystemSetting, SyncRun, AuditLog, DisplayHeartbeat, AuthSession, LoginThrottle

DEFAULTS={"sync":30,"errors":90,"audit":365,"heartbeat":7}
LABELS={"sync":"Успешные синхронизации","errors":"Ошибки синхронизации","audit":"Аудит","heartbeat":"Heartbeat"}
LOCK=732002

def settings(db):
    result={}
    for key,default in DEFAULTS.items():
        row=db.get(SystemSetting,"retention_"+key+"_days")
        try:
            days=int(row.value) if row else default
            result[key]=days if 1<=days<=3650 else default
        except (ValueError,TypeError):
            result[key]=default
    return result

def cleanup(engine,now=None,force=False):
    now=now or datetime.now(timezone.utc)
    with Session(engine) as db:
        if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"),{"key":LOCK}):
            return False
        state=db.get(SystemSetting,"retention_last_cleanup")
        if state and not force:
            try:
                if now-datetime.fromisoformat(state.value)<timedelta(days=1): return False
            except (TypeError,ValueError): pass
        days=settings(db)
        cutoff=lambda key:now-timedelta(days=days[key])
        db.execute(delete(SyncRun).where(SyncRun.status=="success",SyncRun.finished_at<cutoff("sync")))
        db.execute(delete(SyncRun).where(SyncRun.status!="success",SyncRun.finished_at<cutoff("errors")))
        db.execute(delete(AuditLog).where(AuditLog.created_at<cutoff("audit")))
        db.execute(delete(DisplayHeartbeat).where(DisplayHeartbeat.last_seen<cutoff("heartbeat")))
        db.execute(delete(AuthSession).where(AuthSession.expires_at<=now))
        db.execute(delete(LoginThrottle).where(LoginThrottle.expires_at<=now))
        stmt=insert(SystemSetting).values(key="retention_last_cleanup",value=now.isoformat())
        db.execute(stmt.on_conflict_do_update(index_elements=["key"],set_={"value":now.isoformat()}))
        db.commit()
        return True
