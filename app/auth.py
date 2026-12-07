"""Server-side sessions and password authentication."""
from ipaddress import ip_address, ip_network
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import HTTPException, Request
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.models import AuthSession, LoginThrottle, Organization, User

COOKIE = "schedule_session"
IDLE = timedelta(minutes=30)
WINDOW = timedelta(minutes=15)
LIMIT = 5
IP_LIMIT = 30
hasher = PasswordHasher()
DUMMY = hasher.hash(secrets.token_hex(32))

def now():
    return datetime.now(timezone.utc)

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def normalize_login(value):
    value = value.strip().casefold()
    if not 3 <= len(value) <= 100 or not all(c.isalnum() or c in "._-" for c in value):
        raise ValueError("Логин: 3–100 букв, цифр или ._-")
    return value

def hash_password(value):
    if not 4 <= len(value) <= 256:
        raise ValueError("Пароль должен содержать 4–256 символов")
    return hasher.hash(value)

def verify_password(encoded, value):
    if len(value) > 256:
        return False
    try:
        return hasher.verify(encoded, value)
    except VerificationError:
        return False

def secure_request(request):
    settings = request.app.state.settings
    if request.url.scheme == "https":
        return True
    if request.url.scheme != "http" or request.client is None:
        return False
    if settings.demo_http:
        return request.client.host in settings.demo_http_allowed_ips
    if settings.mode == "PRODUCTION" and settings.production_http:
        try:
            peer = ip_address(request.client.host)
        except ValueError:
            return False
        return any(peer in ip_network(network) for network in settings.production_http_allowed_networks)
    return False

def require_transport(request):
    if not secure_request(request):
        raise HTTPException(403, "Для администрирования требуется HTTPS или разрешённая HTTP-сеть")

def issue_session(db, response, request, user_id=None):
    raw = secrets.token_urlsafe(32)
    session = AuthSession(token_hash=digest(raw), csrf=secrets.token_hex(32),
                          user_id=user_id, expires_at=now() + IDLE)
    db.add(session)
    response.set_cookie(COOKIE, raw, httponly=True, secure=request.url.scheme == "https",
                        samesite="strict", path="/", max_age=int(IDLE.total_seconds()))
    return session

def session_for(db, request, authenticated=False):
    raw = request.cookies.get(COOKIE, "")
    if not raw or len(raw) > 128:
        return None
    s = db.get(AuthSession, digest(raw), populate_existing=True)
    if not s or s.expires_at <= now() or (authenticated and s.user_id is None):
        return None
    return s

def csrf_check(session, supplied):
    if not session or not isinstance(supplied,str) or not supplied.isascii() or not secrets.compare_digest(session.csrf, supplied):
        raise HTTPException(403, "Недействительный защитный токен")

def current_user(db, request):
    require_transport(request)
    session = session_for(db, request, True)
    user = db.get(User, session.user_id) if session else None
    if not user or not user.active:
        raise HTTPException(401, "Войдите в систему")
    if user.role == "responsible":
        org = db.get(Organization, user.organization_id)
        if not org or not org.active:
            raise HTTPException(401, "Войдите в систему")
    session.expires_at = now() + IDLE
    request.state.authenticated_session = True
    return user, session

def require_admin(user):
    if user.role != "admin":
        raise HTTPException(403, "Недостаточно прав")

def scoped_organization(db, user, org_id):
    if user.role != "admin" and user.organization_id != org_id:
        raise HTTPException(403, "Недостаточно прав")
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(404, "Организация не найдена")
    return org

def check_login_limit(db, ip_key, login_key):
    """Check failed attempts under the existing account transaction lock."""
    moment = now()
    db.execute(delete(LoginThrottle).where(LoginThrottle.expires_at <= moment))
    for key, limit in ((ip_key, IP_LIMIT), (login_key, LIMIT)):
        if key:
            row = db.get(LoginThrottle, key)
            if row and row.attempts >= limit:
                raise HTTPException(429, "Слишком много попыток. Повторите позже.")


def record_login_failure(db, ip_key, login_key):
    for key in (ip_key, login_key):
        if key:
            stmt = insert(LoginThrottle).values(key=key, attempts=1, expires_at=now() + WINDOW)
            db.execute(stmt.on_conflict_do_update(
                index_elements=[LoginThrottle.key],
                set_={"attempts": LoginThrottle.attempts + 1},
            ))
    db.commit()


def clear_login_failures(db, login_key):
    if login_key:
        db.execute(delete(LoginThrottle).where(LoginThrottle.key == login_key))
