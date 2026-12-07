"""Validated configuration, never trust submitted IDs or arbitrary CSS/HTML."""
import re
from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Literal

class Style(BaseModel):
    model_config=ConfigDict(extra="forbid")
    heading: str=Field(default="Расписание врачей",max_length=200)
    background: str="#ffffff"
    foreground: str="#172033"
    accent: str="#dbeafe"
    rows: int=Field(default=9,ge=1,le=30)
    seconds: int=Field(default=15,ge=3,le=300)
    font_size: int=Field(default=28,ge=12,le=72)
    highlight_today: bool=True
    show_clock: bool=True
    show_updated: bool=True
    footer: str=Field(default="",max_length=500)
    empty_message: str=Field(default="На выбранный период приём не запланирован",max_length=300)
    empty_detail: str=Field(default="За дополнительной информацией обратитесь в регистратуру",max_length=300)

    @field_validator("background","foreground","accent")
    @classmethod
    def color(cls,v):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}",v):
            raise ValueError("Expected hex color")
        return v

class Filters(BaseModel):
    model_config=ConfigDict(extra="forbid")
    mode: Literal["today","week","next7"]="week"
    sort: Literal["room","name","specialty","manual"]="room"
    selection: Literal["auto","manual"]="auto"
    buildings: list[int]=Field(default_factory=list,max_length=100)
    rooms: list[int]=Field(default_factory=list,max_length=1000)
    doctors: list[int]=Field(default_factory=list,max_length=3000)
    order: list[int]=Field(default_factory=list,max_length=3000)
    row_order: list[tuple[int,int]]=Field(default_factory=list,max_length=3000)
    days: list[int]=Field(default_factory=lambda:list(range(7)),min_length=1,max_length=7)
    resources: bool=False
    online: bool=False

    @field_validator("buildings","rooms","doctors","order")
    @classmethod
    def ids(cls,v):
        if any(x<=0 or x>9223372036854775807 for x in v) or len(set(v))!=len(v):
            raise ValueError("Invalid IDs")
        return v

    @field_validator("row_order")
    @classmethod
    def pairs(cls,v):
        if len(set(v))!=len(v) or any(not 0<x<=9223372036854775807 for pair in v for x in pair):
            raise ValueError("Invalid row order")
        return v

    @field_validator("days")
    @classmethod
    def weekdays(cls,v):
        if any(x<0 or x>6 for x in v) or len(set(v))!=len(v):
            raise ValueError("Invalid weekdays")
        return sorted(v)

def slug_valid(slug):
    return bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",slug)) and len(slug)<=100

def effective_style(display,template=None):
    base=template.style if template else {}
    return Style.model_validate({**base,**display.style}).model_dump()
