from integration.archimed.directories import DemoDirectories, normalize, ArchimedDirectories, QUERIES
from unittest.mock import Mock
import pytest

def test_normalization():
    b,r,s,d,l=normalize(DemoDirectories().fetch())
    assert len(b)==2 and len(r)==4 and len(d)==14
    assert r[0]["building_id"]==1 and d[0]["primary_specialty_id"]==1
    assert l[0]["specialty_id"]==2

def test_broken_reference():
    b,r,s,d,l=normalize(([],[(1,99,"1","Test",1)],[],[(1,"DEMO",99,1,1)],[]))
    assert r[0]["building_id"] is None and not r[0]["active"]
    assert d[0]["primary_specialty_id"] is None

def test_duplicate_ids():
    with pytest.raises(ValueError):
        normalize(([(1,"A",1),(1,"B",1)],[],[],[],[]))

def test_sql_read_only():
    conn=Mock()
    cursor=conn.cursor.return_value
    cursor.fetchall.side_effect=DemoDirectories().fetch()
    assert len(ArchimedDirectories(lambda:conn).fetch())==5
    assert [c.args[0] for c in cursor.execute.call_args_list]==list(QUERIES)
    assert all(q.startswith("SELECT ") for q in QUERIES)
    conn.close.assert_called_once()
