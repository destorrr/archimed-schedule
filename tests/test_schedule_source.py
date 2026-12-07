from datetime import date
from unittest.mock import Mock
import pytest
from integration.archimed.source import ArchimedSource, DemoSource, EPOCH, Shift, validate, window, SHIFT_SQL

def test_window():
    assert window(date(2026,12,31)) == (date(2026,12,28),date(2027,1,13))

def test_demo_and_invalid():
    start,end=window(date(2026,12,7))
    rows=DemoSource().fetch(start,end)
    validate(rows,start,end)
    assert any(r.day_type==3 for r in rows)
    with pytest.raises(ValueError):
        validate([rows[0],rows[0]],start,end)
    with pytest.raises(ConnectionError):
        DemoSource(True).fetch(start,end)

def test_read_only_adapter():
    start,end=window(date(2026,12,7))
    conn=Mock()
    cursor=conn.cursor.return_value
    cursor.fetchall.return_value=[(1,2,3,(start-EPOCH).days,480,720,None)]
    assert ArchimedSource(lambda:conn).fetch(start,end)==[Shift(1,2,3,start,480,720)]
    cursor.execute.assert_called_once_with(SHIFT_SQL,(start-EPOCH).days,(end-EPOCH).days)
    cursor.close.assert_called_once()
    conn.close.assert_called_once()
    assert SHIFT_SQL.strip().startswith("SELECT")
    assert "SHOWING_SCHEDULE_WEB" not in SHIFT_SQL
