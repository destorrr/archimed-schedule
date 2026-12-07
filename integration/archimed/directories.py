"""Full directory reads; source identifiers preserved, no local data sent to MIS."""
from datetime import datetime, timezone
from sqlalchemy import select, update, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.models import (MisBuilding, MisRoom, MisSpecialty, MisDoctor, MisDoctorSpecialty, SyncState, SyncRun, SystemSetting)
from integration.archimed.source import clinic_today

# Only documented, explicitly selected fields. No internal descriptions/photos.
QUERIES = (
    "SELECT ID, NAME, ENABLED FROM dbo.BUILDINGS",
    "SELECT ID, BUILD, NUMBER, NAME, ENABLED FROM dbo.ROOMS",
    "SELECT ID, NAME, ENABLED FROM dbo.DOCTORTYPES",
    "SELECT ID, FULLNAME, TYPE, ISRECEPTION, ENABLED FROM dbo.DOCTORS",
    "SELECT DOCID, TYPEID, ISPRIMARY, ENABLED FROM dbo.DOCTORS_EXTTYPES_CONTENT",
)
LOCK_ID = 732001  # same writer lock as shift synchronization

class DemoDirectories:
    def fetch(self):
        return (
            [(1,"DEMO Корпус А",1),(2,"DEMO Корпус Б",1)],
            [(1,1,"101","DEMO Кабинет 101",1),(2,2,"202","DEMO Кабинет 202",1),
             (3,1,"2","DEMO Кабинет 2",1),(4,1,"10","DEMO Кабинет 10",1)],
            [(1,"Терапевт",1),(2,"Кардиолог",1)],
            [(1,"DEMO Врач Первый",1,1,1),(2,"DEMO Врач Второй",2,1,1),(3,"DEMO Врач Третий",2,1,1)] +
            [(i,f"DEMO Врач {i:02d}",1+(i%2),1,1) for i in range(4,15)],
            [(1,2,0,1)],
        )

class ArchimedDirectories:
    def __init__(self, connect):
        self.connect = connect

    def fetch(self):
        conn = self.connect()
        try:
            cursor = conn.cursor()
            try:
                result = []
                for sql in QUERIES:
                    cursor.execute(sql)
                    result.append(list(cursor.fetchall()))
                return tuple(result)
            finally:
                cursor.close()
        finally:
            conn.close()

def flag(value):
    return value == 1

def label(value):
    return str(value or "").strip()

def keyed(rows):
    result = {}
    for row in rows:
        key = int(row[0])
        if key <= 0 or key in result:
            raise ValueError("Invalid directory identifier")
        result[key] = row
    return result

def normalize(data):
    buildings, rooms, specialties, doctors, links = data
    b, r, s, d = map(keyed, (buildings, rooms, specialties, doctors))
    associations = {}
    for doc, spec, primary, active in links:
        if doc in d and spec in s:
            key = (doc,spec)
            old = associations.get(key, {})
            associations[key] = dict(doctor_id=doc, specialty_id=spec,
                active=flag(active) or old.get("active",False),
                is_primary=(flag(active) and flag(primary)) or old.get("is_primary",False))
    return (
        [dict(source_id=k,name=label(v[1]),active=flag(v[2]) and bool(label(v[1]))) for k,v in b.items()],
        [dict(source_id=k,building_id=v[1] if v[1] in b else None,number=label(v[2]),name=label(v[3]),
              active=flag(v[4]) and v[1] in b and flag(b[v[1]][2]) and bool(label(v[2]))) for k,v in r.items()],
        [dict(source_id=k,name=label(v[1]),active=flag(v[2]) and bool(label(v[1]))) for k,v in s.items()],
        [dict(source_id=k,fullname=label(v[1]),primary_specialty_id=v[2] if v[2] in s else None,
              is_reception=flag(v[3]),active=flag(v[4]) and bool(label(v[1]))) for k,v in d.items()],
        list(associations.values()),
    )

def replace_directory(db, model, rows, keys):
    # Mark vanished objects inactive, never delete local settings or assignments.
    db.execute(update(model).values(active=False))
    for row in rows:
        stmt = insert(model).values(**row)
        db.execute(stmt.on_conflict_do_update(index_elements=keys,
            set_={k:v for k,v in row.items() if k not in keys}))

def sync_directories(engine, source, trigger="scheduled"):
    import logging
    from integration.archimed.connection import MisConnectionError
    started = datetime.now(timezone.utc)
    with Session(engine) as db:
        try:
            if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key":LOCK_ID}):
                return "busy"
            data = normalize(source.fetch())
            for model, rows, keys in zip(
                (MisBuilding,MisRoom,MisSpecialty,MisDoctor,MisDoctorSpecialty), data,
                (["source_id"],)*4+(["doctor_id","specialty_id"],)):
                replace_directory(db,model,rows,keys)
            finished = datetime.now(timezone.utc)
            values=dict(key="directories",last_success=finished,start_date=clinic_today(),end_date=clinic_today(),row_count=sum(map(len,data)))
            stmt=insert(SyncState).values(**values)
            db.execute(stmt.on_conflict_do_update(index_elements=["key"],set_={k:v for k,v in values.items() if k!="key"}))
            db.add(SyncRun(started_at=started,finished_at=finished,status="success",trigger="dir_"+trigger,row_count=values["row_count"]))
            db.commit()
            return "success"
        except Exception as exc:
            db.rollback()
            code=exc.code if isinstance(exc,MisConnectionError) else "directory_failed"
            if isinstance(exc,MisConnectionError):
                logging.getLogger(__name__).warning("%s",exc)
            try:
                db.add(SyncRun(started_at=started,finished_at=datetime.now(timezone.utc),status="error",trigger="dir_"+trigger,error_code=code))
                db.commit()
            except Exception:
                db.rollback()
            return "error"

def directory_interval(engine):
    with Session(engine) as db:
        value=db.get(SystemSetting,"directory_interval_seconds")
        try:
            return max(60,min(86400,int(value.value))) if value else 3600
        except ValueError:
            return 3600

def due(engine):
    with Session(engine) as db:
        state=db.get(SyncState,"directories")
        return not state or (datetime.now(timezone.utc)-state.last_success).total_seconds() >= directory_interval(engine)
