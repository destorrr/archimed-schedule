"""Shared schedule projection; always recheck current organization ownership."""
from datetime import timedelta
import re
from sqlalchemy import select
from app.models import (MisSchedule,MisRoom,MisBuilding,MisDoctor,MisSpecialty,
    OrganizationBuilding,RoomSetting,BuildingSetting,DoctorSetting,OrganizationDoctorSetting,SyncState)
from app.display_config import Filters
from integration.archimed.source import clinic_today

def natural(value):
    return tuple((1,int(p)) if p.isdigit() else (0,p.casefold()) for p in re.split(r"(\d+)",value))

def hm(value):
    return f"{value//60:02d}:{value%60:02d}"

def snapshot(db,display,today=None,*,include_row_ids=False):
    today=today or clinic_today()
    f=Filters.model_validate(display.filters)
    first=today-timedelta(days=today.weekday()) if f.mode=="week" else today
    days=[first+timedelta(days=i) for i in range(1 if f.mode=="today" else 7)]
    days=[d for d in days if d.weekday() in f.days]
    state=db.get(SyncState,"schedule")
    result={"days":[{"label":d.strftime("%d.%m"),"weekday":("Пн","Вт","Ср","Чт","Пт","Сб","Вс")[d.weekday()],"today":d==today,"covered":bool(state and state.start_date<=d<=state.end_date)} for d in days],
        "rows":[],"status":"pending" if not state else "empty","updated":state.last_success.isoformat() if state else None}
    if state and not all(d["covered"] for d in result["days"]): result["status"]="partial"
    if not state or not days or not f.buildings: return result
    query=(select(MisSchedule,MisDoctor,MisRoom,MisBuilding,MisSpecialty,RoomSetting,BuildingSetting,DoctorSetting,OrganizationDoctorSetting)
        .join(MisDoctor,MisDoctor.source_id==MisSchedule.doctor_id)
        .join(MisRoom,MisRoom.source_id==MisSchedule.room_id)
        .join(MisBuilding,MisBuilding.source_id==MisRoom.building_id)
        .join(OrganizationBuilding,OrganizationBuilding.building_id==MisBuilding.source_id)
        .outerjoin(MisSpecialty,MisSpecialty.source_id==MisDoctor.primary_specialty_id)
        .outerjoin(RoomSetting,RoomSetting.room_id==MisRoom.source_id)
        .outerjoin(BuildingSetting,BuildingSetting.building_id==MisBuilding.source_id)
        .outerjoin(DoctorSetting,DoctorSetting.doctor_id==MisDoctor.source_id)
        .outerjoin(OrganizationDoctorSetting,(OrganizationDoctorSetting.doctor_id==MisDoctor.source_id)&(OrganizationDoctorSetting.organization_id==display.organization_id))
        .where(OrganizationBuilding.organization_id==display.organization_id,
            MisBuilding.source_id.in_(f.buildings),MisBuilding.active.is_(True),
            MisRoom.active.is_(True),MisDoctor.active.is_(True),
            MisSchedule.shift_date.in_(days),MisSchedule.shift_date>=state.start_date,MisSchedule.shift_date<=state.end_date))
    if f.rooms: query=query.where(MisRoom.source_id.in_(f.rooms))
    if not f.resources: query=query.where(MisDoctor.is_reception.is_(True))
    if not f.online: query=query.where(MisSchedule.day_type!=3)
    if f.selection=="manual": query=query.where(MisDoctor.source_id.in_(f.doctors))
    elif f.doctors: query=query.where(MisDoctor.source_id.not_in(f.doctors))
    grouped={}
    for shift,doctor,room,building,spec,rs,bs,ds,local in db.execute(query.order_by(MisSchedule.start_minute,MisSchedule.end_minute)):
        key=(doctor.source_id,room.source_id)
        if key not in grouped:
            grouped[key]={"doctor":doctor.fullname,"room":rs.public_name if rs else room.number,
                "building":bs.public_name if bs else building.name,
                "specialty":(local.description if local and local.description is not None else ds.description if ds and ds.description is not None else spec.name if spec else ""),
                "degree":(local.degree if local and local.degree is not None else ds.degree if ds and ds.degree is not None else ""),
                "cells":[[] for _ in days],"doctor_id":doctor.source_id,"room_id":room.source_id}
        grouped[key]["cells"][days.index(shift.shift_date)].append(hm(shift.start_minute)+"–"+hm(shift.end_minute))
    order={v:i for i,v in enumerate(f.order)}
    row_order={v:i for i,v in enumerate(f.row_order)}
    def sort_key(r):
        common=(natural(r["building"]),natural(r["room"]),r["doctor"].casefold(),r["doctor_id"],r["room_id"])
        return (r["doctor"].casefold(),common) if f.sort=="name" else (r["specialty"].casefold(),common) if f.sort=="specialty" else ((row_order.get((r["doctor_id"],r["room_id"]),len(row_order)) if row_order else order.get(r["doctor_id"],len(order))),common) if f.sort=="manual" else common
    result["rows"]=sorted(grouped.values(),key=sort_key)
    if not include_row_ids:
        for row in result["rows"]:
            row.pop("doctor_id")
            row.pop("room_id")
    result["status"]="ready" if result["rows"] else "empty"
    if not all(d["covered"] for d in result["days"]): result["status"]="partial"
    return result
