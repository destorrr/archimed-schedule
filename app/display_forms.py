"""Translate ordinary HTML form fields to validated configuration."""
import json
from app.display_config import Style, Filters

STYLE_LABELS = {
    "heading":"Заголовок", "background":"Цвет фона", "foreground":"Цвет текста",
    "accent":"Цвет выделения текущего дня", "header_color":"Цвет шапки и нижней панели",
    "stripe_color":"Цвет чередующихся строк", "accent_heading":"Цвет заголовка текущего дня", "rows":"Строк на странице", "seconds":"Секунд на страницу",
    "font_size":"Размер шрифта", "highlight_today":"Выделять сегодня",
    "show_clock":"Показывать часы", "show_updated":"Показывать время обновления",
    "footer":"Нижняя строка", "empty_message":"Сообщение при пустом расписании",
    "empty_detail":"Дополнительное сообщение",
}

def form_style(form, overrides=False):
    values={}
    for key, default in Style().model_dump().items():
        if overrides and form.get("override_"+key)!="on":
            continue
        if isinstance(default,bool):
            values[key]=form.get("style_"+key)=="on"
        elif "style_"+key in form:
            values[key]=form["style_"+key]
    validated=Style.model_validate(values)
    return {key:getattr(validated,key) for key in values} if overrides else validated.model_dump()

def form_filters(form):
    return Filters.model_validate({
        "mode":form.get("mode","week"),"sort":form.get("sort","room"),
        "selection":form.get("selection","auto"),
        **{key:form.getlist(key) for key in ("buildings","rooms","doctors","days")},
        "order": [part.strip() for part in form.get("order","").split(",") if part.strip()],
        "row_order": [part.split(":") for part in form.get("row_order","").split(",") if part.strip()],
        "resources":form.get("resources")=="on","online":form.get("online")=="on",
    })
