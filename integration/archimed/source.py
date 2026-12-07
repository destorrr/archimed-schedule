"""Schedule sources: synthetic DEMO and a bounded read-only SQL adapter.

The SQL adapter accepts a connection factory; runtime production wiring remains
disabled until permissions, driver and absence semantics are verified.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

EPOCH = date(1899, 12, 30)
CLINIC_TZ = timezone(timedelta(hours=7))
SHIFT_SQL = """
SELECT ds.ID, ds.DOCID, ds.ROOMID, ds.SHIFTDATE,
       ds.BEGINTIMEINT, ds.ENDTIMEINT, ds.DAYTYPE
FROM dbo.DOCTORSSHEDULE ds
LEFT JOIN dbo.DOCTORS d ON d.ID = ds.DOCID
LEFT JOIN dbo.ROOMS r ON r.ID = ds.ROOMID
LEFT JOIN dbo.BUILDINGS b ON b.ID = r.BUILD
WHERE ds.SHIFTDATE BETWEEN ? AND ?
  AND ds.ENABLED = 1 AND ISNULL(ds.HIDEINTALONS, 0) = 0
  AND d.ENABLED = 1 AND r.ENABLED = 1 AND b.ENABLED = 1
"""

def clinic_today():
    return datetime.now(CLINIC_TZ).date()

def window(today):
    return today - timedelta(days=today.weekday()), today + timedelta(days=13)

@dataclass(frozen=True)
class Shift:
    source_id: int
    doctor_id: int
    room_id: int
    shift_date: date
    start_minute: int
    end_minute: int
    day_type: int = 0

def validate(shifts, start, end):
    seen = set()
    for s in shifts:
        if (s.source_id in seen or min(s.source_id, s.doctor_id, s.room_id) <= 0
                or not start <= s.shift_date <= end
                or not 0 <= s.start_minute < s.end_minute <= 1440):
            raise ValueError("Invalid or duplicate shift")
        seen.add(s.source_id)

class DemoSource:
    def __init__(self, fail=False):
        self.fail = fail

    def fetch(self, start, end):
        if self.fail:
            raise ConnectionError("Synthetic failure")
        rows = []
        for offset in range((end-start).days+1):
            day = start + timedelta(days=offset)
            if day.weekday() < 5:
                base = (day-EPOCH).days * 10
                rows.extend([Shift(base+1, 1, 1, day, 480, 720),
                             Shift(base+2, 1, 1, day, 780, 960),
                             Shift(base+3, 2, 2, day, 540, 840),
                             Shift(base+4, 3, 2, day, 900, 1020, 3)])
                extra = (day-EPOCH).days * 100 + 100000000
                for doctor in range(4, 15):
                    room = 3 if doctor <= 9 else 4
                    rows.append(Shift(extra+doctor, doctor, room, day, 480+(doctor%6)*60, 540+(doctor%6)*60))
                rows.append(Shift(extra+20, 4, 3, day, 960, 1020))
            elif day.weekday() == 5:
                rows.append(Shift((day-EPOCH).days*100+100000099, 4, 3, day, 540, 720))
        return rows

class ArchimedSource:
    def __init__(self, connect):
        self.connect = connect

    def fetch(self, start, end):
        if end < start or (end-start).days > 20:
            raise ValueError("Invalid query window")
        conn = self.connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(SHIFT_SQL, (start-EPOCH).days, (end-EPOCH).days)
                rows = cursor.fetchall()
                return [Shift(int(r[0]), int(r[1]), int(r[2]),
                              EPOCH+timedelta(days=int(r[3])),
                              int(r[4]), int(r[5]), int(r[6] or 0)) for r in rows]
            finally:
                cursor.close()
        finally:
            conn.close()
