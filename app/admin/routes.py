from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import (COOKIE, DUMMY, check_login_limit, record_login_failure, clear_login_failures, csrf_check, current_user, digest,
                      hash_password, issue_session, normalize_login, now, require_admin,
                      require_transport, scoped_organization, session_for, verify_password)
from app.models import AuditLog, AuthSession, Organization, User

router = APIRouter(prefix="/admin")
templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")

def page(request, name, **context):
    response = templates.TemplateResponse(request=request, name=name, context=context)
    response.headers["Cache-Control"] = "no-store"
    return response

def redirect(path):
    return RedirectResponse(path, status_code=303, headers={"Cache-Control": "no-store"})

def commit(db):
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Запись уже существует или содержит недопустимые связи") from None

def audit(db, actor, action, obj, org=None):
    db.add(AuditLog(actor_id=actor.id, action=action, object_id=obj,
                    organization_id=org, created_at=now()))

@router.get("/login")
def login_page(request: Request):
    require_transport(request)
    with Session(request.app.state.engine) as db:
        db.execute(delete(AuthSession).where(AuthSession.expires_at <= now()))
        old = session_for(db, request)
        if old and old.user_id is not None:
            user = db.get(User, old.user_id)
            org = db.get(Organization, user.organization_id) if user and user.role == "responsible" else None
            if user and user.active and (user.role == "admin" or (org and org.active)):
                db.commit()
                return redirect("/admin")
            db.delete(old)
            old = None
        if old:
            response = page(request, "login.html", csrf=old.csrf)
        else:
            response = page(request, "login.html", csrf="")
            s = issue_session(db, response, request)
            # Render with the generated token, preserving the cookie.
            rendered = page(request, "login.html", csrf=s.csrf)
            rendered.headers["set-cookie"] = response.headers["set-cookie"]
            response = rendered
        db.commit()
        return response

@router.post("/login")
def login(request: Request, login: str = Form(), password: str = Form(), csrf: str = Form()):
    require_transport(request)
    with Session(request.app.state.engine) as db:
        s = session_for(db, request)
        csrf_check(s, csrf)
        if s.user_id is not None:
            raise HTTPException(403, "Сеанс уже авторизован")
        ip = request.client.host if request.client else "unknown"
        try:
            name = normalize_login(login)
        except ValueError:
            name = ""
        ip_key = digest("ip:" + ip)
        login_key = digest("login:" + name) if name else None
        # Serialize new sessions with account revocation and password changes.
        db.execute(text("SELECT pg_advisory_xact_lock(732002)"))
        s = session_for(db, request)
        csrf_check(s, csrf)
        if s.user_id is not None:
            raise HTTPException(403, "Сеанс уже авторизован")
        check_login_limit(db, ip_key, login_key)
        user = db.scalar(select(User).where(User.login == name))
        valid = verify_password(user.password_hash if user else DUMMY, password)
        if not user or not valid or not user.active:
            record_login_failure(db, ip_key, login_key)
            raise HTTPException(401, "Неверный логин или пароль")
        if user.role == "responsible":
            org = db.get(Organization, user.organization_id)
            if not org or not org.active:
                record_login_failure(db, ip_key, login_key)
                raise HTTPException(401, "Неверный логин или пароль")
        clear_login_failures(db, login_key)
        db.delete(s)
        response = redirect("/admin")
        issue_session(db, response, request, user.id)
        audit(db, user, "login", user.id, user.organization_id)
        db.commit()
        return response

@router.get("")
@router.get("/")
def dashboard(request: Request):
    with Session(request.app.state.engine) as db:
        try:
            user, s = current_user(db, request)
        except HTTPException as exc:
            if exc.status_code == 401:
                return redirect("/admin/login")
            raise
        if user.role != "admin":
            dest=user.organization_id
            db.commit()
            return redirect(f"/admin/organizations/{dest}/displays")
        from sqlalchemy import func
        from app.models import Display, MisDoctor, SyncState
        orgs=db.scalars(select(Organization).order_by(Organization.name)).all()
        counts=dict(db.execute(select(Display.organization_id,func.count(Display.id)).group_by(Display.organization_id)).all())
        response=page(request,"admin.html",user=user,csrf=s.csrf,orgs=orgs,counts=counts,
            display_count=sum(counts.values()),doctor_count=db.scalar(select(func.count(MisDoctor.source_id)).where(MisDoctor.active.is_(True))),
            state=db.get(SyncState,"schedule"),mode=request.app.state.settings.mode)
        db.commit()
        return response

@router.get("/organizations")
def organizations(request: Request):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        require_admin(user)
        orgs=db.scalars(select(Organization).order_by(Organization.name)).all()
        response=page(request,"organizations.html",user=user,csrf=s.csrf,orgs=orgs)
        db.commit()
        return response

@router.get("/users")
def users_page(request: Request):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        require_admin(user)
        orgs=db.scalars(select(Organization).order_by(Organization.name)).all()
        users=db.scalars(select(User).order_by(User.login)).all()
        response=page(request,"users.html",user=user,csrf=s.csrf,orgs=orgs,users=users)
        db.commit()
        return response

@router.get("/screens")
def screens_index(request: Request):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        if user.role!="admin":
            dest=user.organization_id
            db.commit()
            return redirect(f"/admin/organizations/{dest}/displays")
        orgs=db.scalars(select(Organization).order_by(Organization.name)).all()
        response=page(request,"screens_index.html",user=user,csrf=s.csrf,orgs=orgs,section="screens")
        db.commit()
        return response

@router.get("/templates")
def templates_index(request: Request):
    with Session(request.app.state.engine) as db:
        user,s=current_user(db,request)
        if user.role!="admin":
            dest=user.organization_id
            db.commit()
            return redirect(f"/admin/organizations/{dest}/displays#templates")
        orgs=db.scalars(select(Organization).order_by(Organization.name)).all()
        response=page(request,"screens_index.html",user=user,csrf=s.csrf,orgs=orgs,section="templates")
        db.commit()
        return response


@router.post("/logout")
def logout(request: Request, csrf: str = Form()):
    with Session(request.app.state.engine) as db:
        user, s = current_user(db, request)
        csrf_check(s, csrf)
        db.delete(s)
        db.commit()
    response = redirect("/admin/login")
    response.delete_cookie(COOKIE, path="/", secure=request.url.scheme == "https", httponly=True, samesite="strict")
    return response

@router.get("/organizations/{org_id}")
def organization(request: Request, org_id: int):
    with Session(request.app.state.engine) as db:
        user, s = current_user(db, request)
        org = scoped_organization(db, user, org_id)
        response = page(request, "organization.html", org=org, user=user, csrf=s.csrf)
        db.commit()
        return response

@router.post("/organizations")
def create_org(request: Request, name: str = Form(), csrf: str = Form()):
    with Session(request.app.state.engine) as db:
        actor, s = current_user(db, request)
        require_admin(actor)
        csrf_check(s, csrf)
        name = name.strip()
        if not 1 <= len(name) <= 200:
            raise HTTPException(422, "Некорректное название")
        org = Organization(name=name, active=True)
        db.add(org)
        try:
            db.flush()
        except IntegrityError:
            raise HTTPException(409, "Организация уже существует") from None
        audit(db, actor, "organization.create", org.id, org.id)
        commit(db)
    return redirect("/admin/organizations")

@router.post("/organizations/{org_id}/rename")
def rename_org(request: Request, org_id: int, name: str = Form(), csrf: str = Form()):
    with Session(request.app.state.engine) as db:
        actor, s = current_user(db, request)
        require_admin(actor)
        csrf_check(s, csrf)
        org = scoped_organization(db, actor, org_id)
        name = name.strip()
        if not 1 <= len(name) <= 200:
            raise HTTPException(422, "Некорректное название")
        org.name = name
        audit(db, actor, "organization.rename", org.id, org.id)
        commit(db)
    return redirect("/admin/organizations")


@router.post("/organizations/{org_id}/active")
def set_org_active(request: Request, org_id: int, active: bool = Form(), csrf: str = Form()):
    with Session(request.app.state.engine) as db:
        db.execute(text("SELECT pg_advisory_xact_lock(732002)"))
        actor, s = current_user(db, request)
        require_admin(actor)
        csrf_check(s, csrf)
        org = scoped_organization(db, actor, org_id)
        if org.active != active:
            org.active = active
            if not active:
                db.execute(delete(AuthSession).where(AuthSession.user_id.in_(
                    select(User.id).where(User.organization_id == org.id))))
            audit(db, actor, "organization.enable" if active else "organization.disable", org.id, org.id)
        commit(db)
    return redirect("/admin/organizations")

@router.post("/users")
def create_user(request: Request, login: str = Form(), password: str = Form(),
                role: str = Form(), organization_id: str = Form(""), csrf: str = Form()):
    with Session(request.app.state.engine) as db:
        actor, s = current_user(db, request)
        require_admin(actor)
        csrf_check(s, csrf)
        try:
            name = normalize_login(login)
            encoded = hash_password(password)
            org_id = int(organization_id) if organization_id else None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        if role not in ("admin", "responsible") or (role == "admin") != (org_id is None):
            raise HTTPException(422, "Укажите одну организацию для ответственного")
        if org_id is not None:
            org = scoped_organization(db, actor, org_id)
            if not org.active:
                raise HTTPException(422, "Организация отключена")
        user = User(login=name, password_hash=encoded, role=role, organization_id=org_id, active=True)
        db.add(user)
        try:
            db.flush()
        except IntegrityError:
            raise HTTPException(409, "Пользователь уже существует") from None
        audit(db, actor, "user.create", user.id, org_id)
        commit(db)
    return redirect("/admin/users")


@router.post("/users/{user_id}/organization")
def reassign_user(request: Request, user_id: int, organization_id: int = Form(), csrf: str = Form()):
    with Session(request.app.state.engine) as db:
        db.execute(text("SELECT pg_advisory_xact_lock(732002)"))
        actor, s = current_user(db, request)
        require_admin(actor)
        csrf_check(s, csrf)
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, "Пользователь не найден")
        if user.role != "responsible":
            raise HTTPException(422, "Назначение доступно только ответственным")
        org = scoped_organization(db, actor, organization_id)
        if not org.active:
            raise HTTPException(422, "Организация отключена")
        if user.organization_id != org.id:
            audit(db, actor, "user.organization.from", user.id, user.organization_id)
            user.organization_id = org.id
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
            audit(db, actor, "user.organization.to", user.id, org.id)
        commit(db)
    return redirect("/admin/users")

@router.post("/users/{user_id}/toggle")
def toggle_user(request: Request, user_id: int, csrf: str = Form(), active: bool | None = Form(None)):
    with Session(request.app.state.engine) as db:
        # Serialize account state changes before reading the acting user.
        db.execute(text("SELECT pg_advisory_xact_lock(732002)"))
        actor, s = current_user(db, request)
        require_admin(actor)
        csrf_check(s, csrf)
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, "Пользователь не найден")
        desired = not user.active if active is None else active
        if user.role == "admin" and not desired:
            if user.id == actor.id:
                raise HTTPException(403, "Нельзя отключить собственную учётную запись")
            if user.active and not db.scalar(select(User.id).where(User.role == "admin", User.active.is_(True), User.id != user.id).limit(1)):
                raise HTTPException(409, "Нельзя отключить последнего администратора")
        if user.active != desired:
            user.active = desired
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
            audit(db, actor, "user.enable" if desired else "user.disable", user.id, user.organization_id)
        commit(db)
    return redirect("/admin/users")

@router.post("/users/{user_id}/password")
def reset_password(request: Request, user_id: int, password: str = Form(), csrf: str = Form()):
    with Session(request.app.state.engine) as db:
        db.execute(text("SELECT pg_advisory_xact_lock(732002)"))
        actor, s = current_user(db, request)
        require_admin(actor)
        csrf_check(s, csrf)
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, "Пользователь не найден")
        try:
            user.password_hash = hash_password(password)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
        audit(db, actor, "user.password_reset", user.id, user.organization_id)
        own_password = actor.id == user_id
        commit(db)
    response = redirect("/admin" if own_password else "/admin/users")
    if own_password:
        response.delete_cookie(COOKIE, path="/", secure=request.url.scheme == "https", httponly=True, samesite="strict")
    return response


@router.get("/sync")
def sync_status(request: Request):
    from app.models import SyncRun, SyncState, SystemSetting
    with Session(request.app.state.engine) as db:
        user, s = current_user(db, request)
        state = db.get(SyncState, "schedule")
        runs = db.scalars(select(SyncRun).order_by(SyncRun.id.desc()).limit(30)).all() if user.role == "admin" else []
        from app.retention import settings, LABELS
        response = page(request, "sync.html", user=user, csrf=s.csrf, state=state, runs=runs, retention=settings(db) if user.role=="admin" else {}, retention_labels=LABELS, mode=request.app.state.settings.mode, sync_interval=(db.get(SystemSetting,"sync_interval_seconds").value if db.get(SystemSetting,"sync_interval_seconds") else "60"), mis_check=db.get(SystemSetting,"mis_preflight_status") if user.role=="admin" else None)
        db.commit()
        return response

@router.post("/sync")
def manual_sync(request: Request, csrf: str = Form(), simulate_failure: str = Form("false")):
    from integration.archimed.runtime import sources
    from integration.archimed.sync import run_once
    with Session(request.app.state.engine) as db:
        actor, s = current_user(db, request)
        require_admin(actor)
        csrf_check(s, csrf)
        audit(db, actor, "sync.manual", None)
        db.commit()
    try:
        source,_=sources(request.app.state.settings,simulate_failure=="true")
    except ValueError:
        raise HTTPException(422,"Недопустимый режим синхронизации") from None
    result = run_once(request.app.state.engine, source, trigger="manual")
    if result == "busy":
        raise HTTPException(409, "Синхронизация уже выполняется")
    return redirect("/admin/sync")

@router.post("/sync/interval")
def update_sync_interval(request: Request, csrf: str = Form(), seconds: int = Form()):
    from app.models import SystemSetting
    from sqlalchemy.dialects.postgresql import insert
    with Session(request.app.state.engine) as db:
        actor, s = current_user(db, request)
        require_admin(actor)
        csrf_check(s, csrf)
        if not 15 <= seconds <= 3600:
            raise HTTPException(422, "Интервал: 15–3600 секунд")
        stmt = insert(SystemSetting).values(key="sync_interval_seconds", value=str(seconds))
        db.execute(stmt.on_conflict_do_update(index_elements=["key"], set_={"value": str(seconds)}))
        audit(db, actor, "sync.interval", None)
        db.commit()
    return redirect("/admin/sync")


@router.post("/sync/retention")
def update_retention(request: Request, csrf: str = Form(), sync: int = Form(), errors: int = Form(), audit_days: int = Form(), heartbeat: int = Form()):
    from app.models import SystemSetting
    from sqlalchemy.dialects.postgresql import insert
    with Session(request.app.state.engine) as db:
        actor,s=current_user(db,request)
        require_admin(actor)
        csrf_check(s,csrf)
        values={"sync":sync,"errors":errors,"audit":audit_days,"heartbeat":heartbeat}
        if any(not 1<=days<=3650 for days in values.values()):
            raise HTTPException(422,"Срок хранения: 1–3650 дней")
        for key,days in values.items():
            stmt=insert(SystemSetting).values(key="retention_"+key+"_days",value=str(days))
            db.execute(stmt.on_conflict_do_update(index_elements=["key"],set_={"value":str(days)}))
        audit(db,actor,"retention.update",None)
        db.commit()
    return redirect("/admin/sync")


@router.post("/sync/check-mis")
def check_mis(request:Request,csrf:str=Form()):
    from integration.archimed.connection import MisConnection
    from integration.archimed.preflight import check
    from app.models import SystemSetting
    from sqlalchemy.dialects.postgresql import insert
    with Session(request.app.state.engine) as db:
        actor,s=current_user(db,request)
        require_admin(actor)
        csrf_check(s,csrf)
        if request.app.state.settings.mode!="PRODUCTION":
            raise HTTPException(403,"Проверка МИС в DEMO запрещена")
        audit(db,actor,"mis.check",None)
        db.commit()
    try:
        check(MisConnection.from_env().connect)
        result="Успешно"
    except Exception:
        result="Ошибка подключения или чтения"
    value=now().isoformat()+" · "+result
    with Session(request.app.state.engine) as db:
        stmt=insert(SystemSetting).values(key="mis_preflight_status",value=value)
        db.execute(stmt.on_conflict_do_update(index_elements=["key"],set_={"value":value}))
        db.commit()
    return redirect("/admin/sync")
