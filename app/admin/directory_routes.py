"""Scoped directory administration; no writes to imported records."""
from fastapi import APIRouter, Form, HTTPException, Request
from sqlalchemy import select, delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.admin.routes import page, redirect, audit
from app.auth import current_user, csrf_check, require_admin, scoped_organization
from app.models import (Organization, MisBuilding, MisRoom, MisDoctor, MisSpecialty, MisSchedule, OrganizationBuilding, BuildingSetting, RoomSetting, DoctorSetting, OrganizationDoctorSetting, SyncState, SystemSetting)
from integration.archimed.directories import DemoDirectories, sync_directories

router = APIRouter(prefix="/admin")

def check_text(value, limit):
    value=value.strip()
    if len(value)>limit:
        raise HTTPException(422,"Слишком длинное значение")
    return value

def upsert(db, model, keys, values):
    stmt=insert(model).values(**keys,**values)
    db.execute(stmt.on_conflict_do_update(index_elements=list(keys),set_=values))

def building_scope(db,user,building_id):
    building=db.get(MisBuilding,building_id)
    if not building:
        raise HTTPException(404,"Корпус не найден")
    assignment=db.get(OrganizationBuilding,building_id)
    if user.role!="admin" and (not assignment or assignment.organization_id!=user.organization_id):
        raise HTTPException(403,"Недостаточно прав")
    return building, assignment

def doctors_in_org(org_id):
    return (select(MisSchedule.doctor_id).join(MisRoom,MisRoom.source_id==MisSchedule.room_id)
        .join(OrganizationBuilding,OrganizationBuilding.building_id==MisRoom.building_id)
        .where(OrganizationBuilding.organization_id==org_id).distinct())

@router.get("/directories")
def directories(request: Request, tab: str = "buildings"):
    if tab not in ("buildings","rooms","doctors"):
        tab="buildings"
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        buildings_q=select(MisBuilding,OrganizationBuilding,BuildingSetting).outerjoin(OrganizationBuilding,OrganizationBuilding.building_id==MisBuilding.source_id).outerjoin(BuildingSetting,BuildingSetting.building_id==MisBuilding.source_id)
        if user.role!="admin":
            buildings_q=buildings_q.where(OrganizationBuilding.organization_id==user.organization_id)
        buildings=db.execute(buildings_q.order_by(MisBuilding.name)).all()
        ids=[b.source_id for b,_,_ in buildings]
        rooms=db.execute(select(MisRoom,RoomSetting).outerjoin(RoomSetting,RoomSetting.room_id==MisRoom.source_id).where(MisRoom.building_id.in_(ids)).order_by(MisRoom.number)).all()
        orgs=db.scalars(select(Organization).where(Organization.active.is_(True)).order_by(Organization.name)).all() if user.role=="admin" else [db.get(Organization,user.organization_id)]
        docq=select(MisDoctor,MisSpecialty,DoctorSetting).outerjoin(MisSpecialty,MisSpecialty.source_id==MisDoctor.primary_specialty_id).outerjoin(DoctorSetting,DoctorSetting.doctor_id==MisDoctor.source_id)
        if user.role!="admin":
            docq=docq.where(MisDoctor.source_id.in_(doctors_in_org(user.organization_id)))
        doctors=db.execute(docq.order_by(MisDoctor.fullname)).all()
        overrides={}
        for org in orgs:
            allowed=set(db.scalars(doctors_in_org(org.id)))
            for doc_id in allowed:
                overrides[(org.id,doc_id)]=db.get(OrganizationDoctorSetting,(org.id,doc_id))
        state=db.get(SyncState,"directories")
        interval=db.get(SystemSetting,"directory_interval_seconds")
        response=page(request,"directories.html",tab=tab,user=user,csrf=s.csrf,buildings=buildings,rooms=rooms,orgs=orgs,doctors=doctors,overrides=overrides,state=state,interval=interval.value if interval else "3600",mode=request.app.state.settings.mode)
        db.commit()
        return response

@router.post("/directories/buildings/{building_id}/assign")
def assign_building(request: Request,building_id:int,csrf:str=Form(),organization_id:str=Form("")):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        require_admin(user)
        csrf_check(s,csrf)
        building,old=building_scope(db,user,building_id)
        if organization_id:
            try: org_id=int(organization_id)
            except ValueError: raise HTTPException(422,"Некорректная организация") from None
            org=scoped_organization(db,user,org_id)
            if not org.active or not building.active:
                raise HTTPException(422,"Объект неактивен")
            upsert(db,OrganizationBuilding,{"building_id":building_id},{"organization_id":org_id})
        else:
            org_id=old.organization_id if old else None
            db.execute(delete(OrganizationBuilding).where(OrganizationBuilding.building_id==building_id))
        audit(db,user,"building.assign",building_id,org_id)
        db.commit()
    return redirect("/admin/directories")

@router.post("/directories/buildings/{building_id}/name")
def building_name(request:Request,building_id:int,csrf:str=Form(),name:str=Form("")):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        require_admin(user)
        csrf_check(s,csrf)
        building,assignment=building_scope(db,user,building_id)
        name=check_text(name,200)
        if name: upsert(db,BuildingSetting,{"building_id":building_id},{"public_name":name})
        else: db.execute(delete(BuildingSetting).where(BuildingSetting.building_id==building_id))
        audit(db,user,"building.name",building_id,assignment.organization_id if assignment else None)
        db.commit()
    return redirect("/admin/directories")

@router.post("/directories/rooms/{room_id}/name")
def room_name(request:Request,room_id:int,csrf:str=Form(),name:str=Form("")):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        csrf_check(s,csrf)
        room=db.get(MisRoom,room_id)
        if not room or room.building_id is None:
            raise HTTPException(404,"Кабинет не найден")
        _,assignment=building_scope(db,user,room.building_id)
        name=check_text(name,200)
        if name: upsert(db,RoomSetting,{"room_id":room_id},{"public_name":name})
        else: db.execute(delete(RoomSetting).where(RoomSetting.room_id==room_id))
        audit(db,user,"room.name",room_id,assignment.organization_id if assignment else None)
        db.commit()
    return redirect("/admin/directories?tab=rooms")

@router.post("/directories/doctors/{doctor_id}/description")
def doctor_description(request:Request,doctor_id:int,csrf:str=Form(),organization_id:str=Form(""),description:str=Form(""),degree:str=Form("")):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        csrf_check(s,csrf)
        if not db.get(MisDoctor,doctor_id):
            raise HTTPException(404,"Врач не найден")
        if organization_id:
            try: org_id=int(organization_id)
            except ValueError: raise HTTPException(422,"Некорректная организация") from None
            scoped_organization(db,user,org_id)
            if doctor_id not in set(db.scalars(doctors_in_org(org_id))):
                raise HTTPException(403,"Врач не относится к организации")
            model=OrganizationDoctorSetting
            keys={"doctor_id":doctor_id,"organization_id":org_id}
        else:
            require_admin(user)
            org_id=None
            model=DoctorSetting
            keys={"doctor_id":doctor_id}
        upsert(db,model,keys,{"description":check_text(description,300) or None,"degree":check_text(degree,100) or None})
        audit(db,user,"doctor.description",doctor_id,org_id)
        db.commit()
    return redirect("/admin/directories?tab=doctors")

@router.post("/directories/refresh")
def refresh(request:Request,csrf:str=Form()):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        require_admin(user)
        csrf_check(s,csrf)
        audit(db,user,"directories.refresh",None)
        db.commit()
    from integration.archimed.runtime import sources
    _,source=sources(request.app.state.settings)
    result=sync_directories(request.app.state.engine,source,"manual")
    if result!="success":
        raise HTTPException(409 if result=="busy" else 503,"Обновление справочников не выполнено")
    return redirect("/admin/directories")

@router.post("/directories/interval")
def update_interval(request:Request,csrf:str=Form(),seconds:int=Form()):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        require_admin(user)
        csrf_check(s,csrf)
        if not 60<=seconds<=86400: raise HTTPException(422,"Интервал: 60–86400 секунд")
        upsert(db,SystemSetting,{"key":"directory_interval_seconds"},{"value":str(seconds)})
        audit(db,user,"directories.interval",None)
        db.commit()
    return redirect("/admin/directories")
