"""Organization-scoped display management."""
import json
from fastapi import APIRouter, Form, HTTPException, Request, UploadFile, File
from fastapi.responses import Response
from app.display_forms import form_style, form_filters, STYLE_LABELS
from app.display_logo import sanitize_logo, MAX_BYTES
from app.display_snapshot import snapshot
from sqlalchemy import select
from sqlalchemy.orm import Session
from pydantic import ValidationError
from app.admin.routes import page, redirect, audit, commit
from app.auth import current_user, csrf_check, scoped_organization
from app.admin.directory_routes import doctors_in_org
from app.models import Display, DisplayTemplate, DisplayHeartbeat, MisBuilding, MisRoom, MisDoctor, OrganizationBuilding, Organization
from app.display_config import Style, Filters, slug_valid, effective_style, THEMES, THEME_LABELS

router=APIRouter(prefix="/admin")

def get_display(db,user,display_id):
    display=db.get(Display,display_id)
    if not display:
        raise HTTPException(404,"Экран не найден")
    scoped_organization(db,user,display.organization_id)
    return display

def get_template(db,org_id,template_id):
    if template_id is None:
        return None
    t=db.get(DisplayTemplate,template_id)
    if not t or t.organization_id!=org_id:
        raise HTTPException(403,"Недоступный шаблон")
    return t

def choices(db,org_id):
    buildings=db.scalars(select(MisBuilding).join(OrganizationBuilding,OrganizationBuilding.building_id==MisBuilding.source_id).where(OrganizationBuilding.organization_id==org_id,MisBuilding.active.is_(True)).order_by(MisBuilding.name)).all()
    rooms=db.scalars(select(MisRoom).where(MisRoom.building_id.in_([b.source_id for b in buildings]),MisRoom.active.is_(True)).order_by(MisRoom.number)).all()
    doctors=db.scalars(select(MisDoctor).where(MisDoctor.source_id.in_(doctors_in_org(org_id)),MisDoctor.active.is_(True)).order_by(MisDoctor.fullname)).all()
    templates=db.scalars(select(DisplayTemplate).where(DisplayTemplate.organization_id==org_id).order_by(DisplayTemplate.name)).all()
    return buildings,rooms,doctors,templates

def validate_filters(db,org_id,filters,previous=None):
    buildings,rooms,doctors,_=choices(db,org_id)
    if not set(filters.buildings)<= {b.source_id for b in buildings}:
        raise HTTPException(403,"Недоступный корпус")
    if not set(filters.rooms)<= {r.source_id for r in rooms if r.building_id in filters.buildings}:
        raise HTTPException(403,"Недоступный кабинет")
    ids={d.source_id for d in doctors}
    if not set(filters.doctors+filters.order)<=ids:
        raise HTTPException(403,"Недоступный врач")
    # Existing order entries are local preferences, not grants of access.
    # Keep temporarily missing pairs; validate only newly submitted pairs.
    previous_pairs=set(previous.row_order) if previous else set()
    new_pairs=set(filters.row_order)-previous_pairs
    if new_pairs:
        room_ids={r.source_id for r in rooms if r.building_id in filters.buildings and (not filters.rooms or r.source_id in filters.rooms)}
        if any(doc not in ids or room not in room_ids for doc,room in new_pairs):
            raise HTTPException(403,"Недоступная строка расписания")
        from app.models import MisSchedule
        pairs=set(db.execute(select(MisSchedule.doctor_id,MisSchedule.room_id).where(
            MisSchedule.room_id.in_(room_ids),MisSchedule.doctor_id.in_(ids)).distinct()).tuples())
        if not new_pairs<=pairs:
            raise HTTPException(403,"Недоступная строка расписания")

def parse_config(style_json,filters_json):
    try:
        raw=json.loads(style_json)
        if not isinstance(raw,dict): raise ValueError()
        Style.model_validate(raw)
        filters=Filters.model_validate_json(filters_json)
        return raw,filters
    except (ValueError,TypeError):
        raise HTTPException(422,"Некорректные настройки") from None

def screen_list(request,db,user,s,orgs,org=None):
    from datetime import datetime,timezone,timedelta
    org_ids=[o.id for o in orgs]
    displays=db.scalars(select(Display).where(Display.organization_id.in_(org_ids)).order_by(Display.name)).all()
    templates={t.id:t for t in db.scalars(select(DisplayTemplate).where(DisplayTemplate.organization_id.in_(org_ids)))}
    active_orgs={o.id for o in orgs if o.active}
    active_ids=set(db.scalars(select(DisplayHeartbeat.display_id).where(
        DisplayHeartbeat.display_id.in_([d.id for d in displays if d.enabled and d.organization_id in active_orgs]),
        DisplayHeartbeat.last_seen>=datetime.now(timezone.utc)-timedelta(seconds=45))))
    styles={d.id:effective_style(d,templates.get(d.template_id) if d.template_id in templates and templates[d.template_id].organization_id==d.organization_id else None) for d in displays}
    return page(request,"displays.html",user=user,org=org,orgs=orgs,org_names={o.id:o.name for o in orgs},
                displays=displays,active_ids=active_ids,styles=styles,csrf=s.csrf)

@router.get("/screens")
def all_screens(request:Request):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        if user.role!="admin":
            dest=user.organization_id
            db.commit()
            return redirect(f"/admin/organizations/{dest}/displays")
        orgs=db.scalars(select(Organization).order_by(Organization.name)).all()
        response=screen_list(request,db,user,s,orgs)
        db.commit()
        return response

@router.get("/organizations/{org_id}/displays")
def listing(request:Request,org_id:int):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        org=scoped_organization(db,user,org_id)
        response=screen_list(request,db,user,s,[org],org)
        db.commit()
        return response

@router.get("/organizations/{org_id}/templates")
def template_listing(request:Request,org_id:int):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        org=scoped_organization(db,user,org_id)
        templates=db.scalars(select(DisplayTemplate).where(DisplayTemplate.organization_id==org_id).order_by(DisplayTemplate.name)).all()
        response=page(request,"templates.html",user=user,org=org,templates=templates,csrf=s.csrf,
            style_defaults=Style().model_dump(),style_labels=STYLE_LABELS,themes=THEMES,theme_labels=THEME_LABELS)
        db.commit()
        return response

@router.post("/organizations/{org_id}/displays")
def create(request:Request,org_id:int,csrf:str=Form(),name:str=Form(),slug:str=Form()):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        org=scoped_organization(db,user,org_id)
        csrf_check(s,csrf)
        if not org.active or not 1<=len(name.strip())<=200 or not slug_valid(slug):
            raise HTTPException(422,"Некорректное название или ссылка")
        d=Display(organization_id=org_id,name=name.strip(),slug=slug,enabled=False,style={},filters=Filters().model_dump())
        db.add(d)
        from sqlalchemy.exc import IntegrityError
        try: db.flush()
        except IntegrityError: raise HTTPException(409,"Ссылка уже занята") from None
        audit(db,user,"display.create",d.id,org_id)
        dest=d.id
        commit(db)
    return redirect(f"/admin/displays/{dest}")

@router.get("/displays/{display_id}")
def edit(request:Request,display_id:int):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        d=get_display(db,user,display_id)
        response=editor_page(request,db,user,s,d)
        db.commit()
        return response

def editor_page(request,db,user,s,d,wizard=False):
    buildings,rooms,doctors,templates=choices(db,d.organization_id)
    # The editor always shows the saved manual ordering, even if another
    # sort mode is currently selected.
    from types import SimpleNamespace
    order_display=SimpleNamespace(organization_id=d.organization_id,filters={**d.filters,"sort":"manual"})
    order_rows=snapshot(db,order_display,include_row_ids=True)["rows"]
    from app.models import MisSpecialty
    specialties=dict(db.execute(select(MisSpecialty.source_id,MisSpecialty.name)).all())
    from app.models import MisSchedule
    doctor_rooms={}
    for doctor_id,room_id in db.execute(select(MisSchedule.doctor_id,MisSchedule.room_id).where(
        MisSchedule.room_id.in_([r.source_id for r in rooms]),
        MisSchedule.doctor_id.in_([d.source_id for d in doctors])).distinct()):
        doctor_rooms.setdefault(doctor_id,[]).append(str(room_id))
    template_styles={"":Style().model_dump(),**{str(t.id):Style.model_validate(t.style).model_dump() for t in templates}}
    response=page(request,"display_edit.html",wizard=wizard,doctor_rooms=doctor_rooms,template_styles=template_styles,specialties=specialties,user=user,order_rows=order_rows,d=d,csrf=s.csrf,buildings=buildings,rooms=rooms,doctors=doctors,templates=templates,style=d.style,style_values=effective_style(d,get_template(db,d.organization_id,d.template_id)),style_labels=STYLE_LABELS,themes=THEMES,theme_labels=THEME_LABELS,filters=Filters.model_validate(d.filters).model_dump())
    return response

@router.get("/organizations/{org_id}/displays/new")
def new_display(request:Request,org_id:int):
    from types import SimpleNamespace
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        org=scoped_organization(db,user,org_id)
        if not org.active:
            raise HTTPException(422,"Организация отключена")
        d=SimpleNamespace(organization_id=org_id,id=None,name="",slug="",enabled=False,style={},filters=Filters().model_dump(),template_id=None,logo=None)
        response=editor_page(request,db,user,s,d,wizard=True)
        db.commit()
        return response

@router.get("/organizations/{org_id}/displays/new/preview")
def new_preview(request:Request,org_id:int):
    from types import SimpleNamespace
    from integration.archimed.source import clinic_today
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        scoped_organization(db,user,org_id)
        draft=SimpleNamespace(organization_id=org_id,filters=Filters().model_dump())
        today=clinic_today()
        initial={"enabled":True,"version":"draft","date":today.isoformat(),"style":Style().model_dump(),
                 "data":snapshot(db,draft,today),"logo_url":None}
        response=page(request,"tv.html",initial=initial,slug="draft",preview=True,embedded=True)
        response.headers["X-Frame-Options"]="SAMEORIGIN"
        db.commit()
        return response

@router.post("/organizations/{org_id}/displays/new/preview-draft")
async def new_preview_draft(request:Request,org_id:int):
    from types import SimpleNamespace
    from integration.archimed.source import clinic_today
    from fastapi.responses import JSONResponse
    import base64
    async with request.form(max_fields=5000) as form:
        with Session(request.app.state.engine) as db:
            user,s=current_user(db,request)
            org=scoped_organization(db,user,org_id)
            csrf_check(s,str(form.get("csrf","")))
            if not org.active:
                raise HTTPException(422,"Организация отключена")
            style,filters,template=wizard_config(db,org_id,form)
            changed,logo=await draft_logo(form)
            today=clinic_today()
            draft=SimpleNamespace(organization_id=org_id,filters=filters.model_dump(),style=style)
            result={"enabled":True,"version":"draft","date":today.isoformat(),
                    "style":effective_style(draft,template),"data":snapshot(db,draft,today),
                    "logo_url":"data:image/png;base64,"+base64.b64encode(logo).decode("ascii") if logo else None}
            db.commit()
            return JSONResponse(result,headers={"Cache-Control":"no-store"})

def wizard_config(db,org_id,form):
    try:
        style=form_style(form,overrides=True)
        filters=form_filters(form)
        tid=int(form["template_id"]) if form.get("template_id") else None
    except (ValueError,TypeError):
        raise HTTPException(422,"Некорректные настройки") from None
    template=get_template(db,org_id,tid)
    validate_filters(db,org_id,filters)
    return style,filters,template

@router.post("/organizations/{org_id}/displays/new/form")
async def create_wizard(request:Request,org_id:int):
    from sqlalchemy.exc import IntegrityError
    async with request.form(max_fields=5000) as form:
        with Session(request.app.state.engine) as db:
            user,s=current_user(db,request)
            org=scoped_organization(db,user,org_id)
            csrf_check(s,str(form.get("csrf","")))
            name,slug=str(form.get("name","")).strip(),str(form.get("slug",""))
            if not org.active or not 1<=len(name)<=200 or not slug_valid(slug):
                raise HTTPException(422,"Некорректное название или ссылка")
            style,filters,template=wizard_config(db,org_id,form)
            changed,logo=await draft_logo(form)
            d=Display(organization_id=org_id,name=name,slug=slug,enabled=False,style=style,
                      filters=filters.model_dump(),template_id=template.id if template else None,logo=logo)
            db.add(d)
            try: db.flush()
            except IntegrityError: raise HTTPException(409,"Ссылка уже занята") from None
            audit(db,user,"display.create",d.id,org_id)
            dest=d.id
            commit(db)
        return redirect(f"/admin/displays/{dest}")


@router.post("/displays/{display_id}")
def save(request:Request,display_id:int,csrf:str=Form(),name:str=Form(),slug:str=Form(),style_json:str=Form("{}"),filters_json:str=Form(),template_id:str=Form("")):
    return save_configuration(request,display_id,csrf,name,slug,style_json,filters_json,template_id)

def save_configuration(request,display_id,csrf,name,slug,style_json,filters_json,template_id,*,logo_change=False,logo=None):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        d=get_display(db,user,display_id)
        csrf_check(s,csrf)
        if not 1<=len(name.strip())<=200 or not slug_valid(slug):
            raise HTTPException(422,"Некорректное название или ссылка")
        try: tid=int(template_id) if template_id else None
        except ValueError: raise HTTPException(422,"Некорректный шаблон") from None
        t=get_template(db,d.organization_id,tid)
        style,filters=parse_config(style_json,filters_json)
        validate_filters(db,d.organization_id,filters,Filters.model_validate(d.filters))
        d.name,d.slug,d.template_id=name.strip(),slug,tid
        d.style,d.filters=style,filters.model_dump()
        if logo_change:
            d.logo=logo
        effective_style(d,t)
        audit(db,user,"display.update",d.id,d.organization_id)
        commit(db)
    return redirect(f"/admin/displays/{display_id}")

@router.post("/displays/{display_id}/toggle")
def toggle(request:Request,display_id:int,csrf:str=Form()):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        d=get_display(db,user,display_id)
        csrf_check(s,csrf)
        if not d.enabled:
            validate_filters(db,d.organization_id,Filters.model_validate(d.filters),Filters.model_validate(d.filters))
        d.enabled=not d.enabled
        audit(db,user,"display.toggle",d.id,d.organization_id)
        commit(db)
    return redirect(f"/admin/displays/{display_id}")

@router.post("/displays/{display_id}/copy")
def copy_display(request:Request,display_id:int,csrf:str=Form(),slug:str=Form()):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        d=get_display(db,user,display_id)
        csrf_check(s,csrf)
        if not slug_valid(slug): raise HTTPException(422,"Некорректная ссылка")
        validate_filters(db,d.organization_id,Filters.model_validate(d.filters),Filters.model_validate(d.filters))
        get_template(db,d.organization_id,d.template_id)
        new=Display(organization_id=d.organization_id,name=(d.name+" — копия")[:200],slug=slug,enabled=False,style=dict(d.style),filters=dict(d.filters),template_id=d.template_id,logo=d.logo)
        db.add(new)
        from sqlalchemy.exc import IntegrityError
        try: db.flush()
        except IntegrityError: raise HTTPException(409,"Ссылка уже занята") from None
        dest=new.id
        audit(db,user,"display.copy",dest,d.organization_id)
        commit(db)
    return redirect(f"/admin/displays/{dest}")

@router.post("/organizations/{org_id}/templates")
def create_template(request:Request,org_id:int,csrf:str=Form(),name:str=Form(),style_json:str=Form("{}")):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        scoped_organization(db,user,org_id)
        csrf_check(s,csrf)
        if not 1<=len(name.strip())<=200: raise HTTPException(422,"Некорректное название")
        try: style=Style.model_validate_json(style_json).model_dump()
        except ValidationError: raise HTTPException(422,"Некорректное оформление") from None
        t=DisplayTemplate(organization_id=org_id,name=name.strip(),style=style)
        db.add(t)
        db.flush()
        audit(db,user,"template.create",t.id,org_id)
        commit(db)
    return redirect(f"/admin/organizations/{org_id}/templates")

@router.post("/templates/{template_id}")
def update_template(request:Request,template_id:int,csrf:str=Form(),name:str=Form(),style_json:str=Form()):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        t=db.get(DisplayTemplate,template_id)
        if not t: raise HTTPException(404,"Шаблон не найден")
        scoped_organization(db,user,t.organization_id)
        csrf_check(s,csrf)
        if not 1<=len(name.strip())<=200: raise HTTPException(422,"Некорректное название")
        try: t.style=Style.model_validate_json(style_json).model_dump()
        except ValidationError: raise HTTPException(422,"Некорректное оформление") from None
        t.name=name.strip()
        org_id=t.organization_id
        audit(db,user,"template.update",t.id,org_id)
        commit(db)
    return redirect(f"/admin/organizations/{org_id}/templates")

@router.get("/displays/{display_id}/preview")
def preview(request:Request,display_id:int,embedded:bool=False):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        d=get_display(db,user,display_id)
        style=effective_style(d,get_template(db,d.organization_id,d.template_id))
        from integration.archimed.source import clinic_today
        today=clinic_today()
        initial={"enabled":True,"version":"preview","date":today.isoformat(),
                 "style":style,"data":snapshot(db,d,today),
                 "logo_url":f"/admin/displays/{d.id}/logo" if d.logo else None}
        response=page(request,"tv.html",initial=initial,slug=d.slug,preview=True,embedded=embedded,display_id=d.id)
        if embedded:
            response.headers["X-Frame-Options"]="SAMEORIGIN"
        db.commit()
        return response


async def draft_logo(form):
    file=form.get("draft_logo")
    if getattr(file,"filename",""):
        try:
            return True,sanitize_logo(await file.read(MAX_BYTES+1))
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from None
    return form.get("remove_logo")=="on",None

@router.post("/displays/{display_id}/preview-draft")
async def preview_draft(request:Request,display_id:int):
    from types import SimpleNamespace
    from integration.archimed.source import clinic_today
    from fastapi.responses import JSONResponse
    async with request.form(max_fields=5000) as form:
        with Session(request.app.state.engine) as db:
            user,s=current_user(db,request)
            d=get_display(db,user,display_id)
            csrf_check(s,str(form.get("csrf","")))
            try:
                style=form_style(form,overrides=True)
                filters=form_filters(form)
                tid=int(form["template_id"]) if form.get("template_id") else None
            except (ValueError,TypeError):
                raise HTTPException(422,"Некорректные настройки") from None
            template=get_template(db,d.organization_id,tid)
            validate_filters(db,d.organization_id,filters,Filters.model_validate(d.filters))
            draft=SimpleNamespace(organization_id=d.organization_id,style=style,filters=filters.model_dump())
            today=clinic_today()
            import base64
            changed,logo=await draft_logo(form)
            logo_url=("data:image/png;base64,"+base64.b64encode(logo).decode("ascii") if logo else None) if changed else (f"/admin/displays/{d.id}/logo" if d.logo else None)
            result={"enabled":True,"version":"draft","date":today.isoformat(),
                    "style":effective_style(draft,template),"data":snapshot(db,draft,today),
                    "logo_url":logo_url}
            db.commit()
            return JSONResponse(result,headers={"Cache-Control":"no-store"})

@router.post("/displays/{display_id}/form")
async def save_form(request:Request,display_id:int):
    async with request.form(max_fields=5000) as form:
        with Session(request.app.state.engine) as db:
            user,s=current_user(db,request)
            get_display(db,user,display_id)
            csrf_check(s,str(form.get("csrf","")))
        try:
            style=form_style(form,overrides=True)
            filters=form_filters(form)
        except (ValueError,TypeError):
            raise HTTPException(422,"Некорректные настройки") from None
        changed,logo=await draft_logo(form)
        return save_configuration(request,display_id,str(form.get("csrf","")),str(form.get("name","")),str(form.get("slug","")),json.dumps(style),filters.model_dump_json(),str(form.get("template_id","")),logo_change=changed,logo=logo)

@router.post("/organizations/{org_id}/templates/form")
async def create_template_form(request:Request,org_id:int):
    async with request.form() as form:
        try: style=form_style(form)
        except (ValueError,TypeError): raise HTTPException(422,"Некорректное оформление") from None
        return create_template(request,org_id,str(form.get("csrf","")),str(form.get("name","")),json.dumps(style))

@router.post("/templates/{template_id}/form")
async def update_template_form(request:Request,template_id:int):
    async with request.form() as form:
        try: style=form_style(form)
        except (ValueError,TypeError): raise HTTPException(422,"Некорректное оформление") from None
        return update_template(request,template_id,str(form.get("csrf","")),str(form.get("name","")),json.dumps(style))

@router.post("/displays/{display_id}/logo")
def upload_logo(request:Request,display_id:int,csrf:str=Form(),file:UploadFile=File()):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        d=get_display(db,user,display_id)
        csrf_check(s,csrf)
        try: d.logo=sanitize_logo(file.file.read(MAX_BYTES+1))
        except ValueError as exc: raise HTTPException(422,str(exc)) from None
        audit(db,user,"display.logo",d.id,d.organization_id)
        commit(db)
    return redirect(f"/admin/displays/{display_id}")

@router.post("/displays/{display_id}/logo/remove")
def remove_logo(request:Request,display_id:int,csrf:str=Form()):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        d=get_display(db,user,display_id)
        csrf_check(s,csrf)
        d.logo=None
        audit(db,user,"display.logo.remove",d.id,d.organization_id)
        commit(db)
    return redirect(f"/admin/displays/{display_id}")

@router.get("/displays/{display_id}/logo")
def admin_logo(request:Request,display_id:int):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        d=get_display(db,user,display_id)
        if not d.logo: raise HTTPException(404,"Логотип не найден")
        response = Response(d.logo,media_type="image/png",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
        db.commit()
        return response
