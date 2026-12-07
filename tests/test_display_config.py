import pytest
from pydantic import ValidationError
from app.display_config import Filters, Style, slug_valid

def test_defaults():
    assert Style().rows==9 and Style().seconds==15
    assert Filters().mode=="week" and Filters().days==list(range(7))

def test_invalid():
    for kwargs in ({"background":"red;url(test)"},{"rows":0},{"seconds":999}):
        with pytest.raises(ValidationError): Style(**kwargs)
    for kwargs in ({"buildings":[1,1]},{"days":[7]},{"sort":"unknown"}):
        with pytest.raises(ValidationError): Filters(**kwargs)
    assert slug_valid("demo-board-1") and not slug_valid("../admin")
