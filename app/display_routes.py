from pathlib import Path
from fastapi import APIRouter, HTTPException, Request
from fastapi.templating import Jinja2Templates
from fastapi.responses import Response
from app.display_snapshot import snapshot
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Display, DisplayTemplate, Organization
from app.display_config import effective_style

router=APIRouter()
templates=Jinja2Templates(directory=Path(__file__).parent/"templates")

@router.get("/display/{slug}")
def display_page(request:Request,slug:str):
    with Session(request.app.state.engine) as db:
        d=db.scalar(select(Display).where(Display.slug==slug))
        if not d: raise HTTPException(404,"Экран не найден")
        org=db.get(Organization,d.organization_id)
        t=db.get(DisplayTemplate,d.template_id) if d.template_id else None
        if t and t.organization_id!=d.organization_id: t=None
        response=templates.TemplateResponse(request=request,name="display_preview.html",context={"style":effective_style(d,t),"preview":False,"enabled":d.enabled and org.active,"data":snapshot(db,d) if d.enabled and org.active else None,"logo_url":f"/display/{slug}/logo" if d.logo and d.enabled and org.active else None})
        response.headers["Cache-Control"]="no-store"
        return response


@router.get("/display/{slug}/logo")
def public_logo(request:Request,slug:str):
    with Session(request.app.state.engine) as db:
        d=db.scalar(select(Display).where(Display.slug==slug,Display.enabled.is_(True)))
        if not d or not d.logo or not db.get(Organization,d.organization_id).active:
            raise HTTPException(404,"Логотип не найден")
        return Response(d.logo,media_type="image/png",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
