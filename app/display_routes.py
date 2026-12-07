from pathlib import Path
from datetime import datetime, timezone, timedelta
import hashlib,json
from fastapi import APIRouter, HTTPException, Request
from fastapi.templating import Jinja2Templates
from fastapi.responses import Response, JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import OperationalError, TimeoutError as DBTimeout
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.models import Display, DisplayTemplate, Organization, DisplayHeartbeat
from app.display_config import effective_style
from app.display_snapshot import snapshot
from integration.archimed.source import clinic_today

router=APIRouter()
templates=Jinja2Templates(directory=Path(__file__).parent/"templates")
HEADERS={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}

def lookup(db,slug):
    d=db.scalar(select(Display).where(Display.slug==slug))
    if not d: raise HTTPException(404,"Экран не найден")
    return d

def payload(db,d):
    org=db.get(Organization,d.organization_id)
    enabled=bool(d.enabled and org and org.active)
    if not enabled:
        body={"enabled":False}
    else:
        t=db.get(DisplayTemplate,d.template_id) if d.template_id else None
        if t and t.organization_id!=d.organization_id: t=None
        today=clinic_today()
        body={"enabled":True,"style":effective_style(d,t),"data":snapshot(db,d,today),
              "logo_url":"/display/"+d.slug+"/logo?v="+hashlib.sha256(d.logo).hexdigest()[:16] if d.logo else None,
              "date":today.isoformat()}
    body["version"]=hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return body

@router.get("/display/{slug}")
def display_page(request:Request,slug:str):
    try:
        with Session(request.app.state.engine) as db:
            body=payload(db,lookup(db,slug))
    except (OperationalError, DBTimeout):
        # Only a transient database failure may use a previously stored snapshot.
        body={"enabled":False,"unavailable":True,"version":"unavailable"}
    response=templates.TemplateResponse(request=request,name="tv.html",context={"initial":body,"slug":slug})
    response.headers.update(HEADERS)
    return response

@router.get("/api/displays/{slug}/snapshot")
def api_snapshot(request:Request,slug:str):
    try:
        with Session(request.app.state.engine) as db:
            return JSONResponse(payload(db,lookup(db,slug)),headers=HEADERS)
    except (OperationalError, DBTimeout):
        return JSONResponse({"detail":"Расписание временно недоступно"},status_code=503,headers=HEADERS)

@router.post("/api/displays/{slug}/heartbeat")
def heartbeat(request:Request,slug:str):
    with Session(request.app.state.engine) as db:
        d=lookup(db,slug)
        if not d.enabled or not db.get(Organization,d.organization_id).active:
            return Response(status_code=204,headers=HEADERS)
        moment=datetime.now(timezone.utc)
        stmt=insert(DisplayHeartbeat).values(display_id=d.id,last_seen=moment)
        db.execute(stmt.on_conflict_do_update(index_elements=["display_id"],set_={"last_seen":moment},
            where=DisplayHeartbeat.last_seen < moment-timedelta(seconds=10)))
        db.commit()
    return Response(status_code=204,headers=HEADERS)

@router.get("/display/{slug}/logo")
def public_logo(request:Request,slug:str):
    with Session(request.app.state.engine) as db:
        d=lookup(db,slug)
        if not d.enabled or not d.logo or not db.get(Organization,d.organization_id).active:
            raise HTTPException(404,"Логотип не найден")
        return Response(d.logo,media_type="image/png",headers=HEADERS)
