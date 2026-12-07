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


def test_row_order_pairs():
    assert Filters(row_order=[[1,2],[1,3]]).row_order==[(1,2),(1,3)]
    for value in ([[1,2],[1,2]], [[0,2]], [[1]], [[1,2,3]]):
        with pytest.raises(ValidationError): Filters(row_order=value)


def test_theme_palettes_and_legacy_overrides():
    from types import SimpleNamespace
    from app.display_config import THEMES, effective_style
    assert len(THEMES)==4
    for theme in THEMES.values():
        Style.model_validate(theme)
    saved=SimpleNamespace(style={"foreground":"#123456","rows":7})
    template=SimpleNamespace(style=THEMES["dark"])
    result=effective_style(saved,template)
    assert result["foreground"]=="#123456" and result["rows"]==7
    assert result["background"]=="#142330"
    assert effective_style(saved)["header_color"]=="#164b63"
    with pytest.raises(ValidationError):
        Style(header_color="url(test)")
