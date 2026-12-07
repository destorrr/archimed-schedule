from contextlib import asynccontextmanager
from pathlib import Path
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import SQLAlchemyError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import Settings
from integration.archimed.connection import warn_tls_mode
from app.auth import COOKIE, IDLE
from app.admin.routes import router as admin_router
from app.admin.directory_routes import router as directory_router
from app.db import build_engine, database_ready, enforce_mode
from app.admin.display_routes import router as display_admin_router
from app.display_routes import router as display_router

ROOT = Path(__file__).resolve().parent


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings or Settings.from_env()
        warn_tls_mode(app.state.settings.mis_tls_mode,demo=app.state.settings.mode=="DEMO")
        app.state.engine = build_engine(app.state.settings)
        try:
            if app.state.settings.mode=="PRODUCTION":
                from integration.archimed.runtime import sources
                sources(app.state.settings)
            enforce_mode(app.state.engine,app.state.settings)
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="Электронное расписание врачей", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo submitted passwords, tokens or arbitrary form values.
        return JSONResponse({"detail":"Некорректные параметры запроса"},status_code=422,
                            headers={"Cache-Control":"no-store"})

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        return JSONResponse({"detail":"База данных временно недоступна"},status_code=503,
                            headers={"Cache-Control":"no-store"})

    # Resolve forwarded headers once, from configured socket peers only.
    # Uvicorn's own proxy middleware is disabled in Docker/Compose.
    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response=await call_next(request)
        if (200 <= response.status_code < 400
                and getattr(request.state, "authenticated_session", False)
                and not any(value.startswith(COOKIE + "=") for value in response.headers.getlist("set-cookie"))):
            response.set_cookie(COOKIE, request.cookies[COOKIE], httponly=True,
                                secure=request.url.scheme == "https", samesite="strict",
                                path="/", max_age=int(IDLE.total_seconds()))
        response.headers["X-Content-Type-Options"]="nosniff"
        response.headers.setdefault("X-Frame-Options","DENY")
        response.headers["Referrer-Policy"]="no-referrer"
        if request.url.path.startswith(("/admin","/api/displays","/display/")):
            response.headers["Cache-Control"]="no-store"
        return response

    app.include_router(admin_router)
    app.include_router(directory_router)
    app.include_router(display_admin_router)
    app.include_router(display_router)
    app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
    templates = Jinja2Templates(directory=ROOT / "templates")

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        return templates.TemplateResponse(request=request, name="index.html",context={"mode":request.app.state.settings.mode})

    @app.get("/health/live")
    def live():
        return {"status": "ok"}

    @app.get("/health/ready")
    def ready(request: Request):
        if not database_ready(request.app.state.engine):
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ok"}

    class TrustedProxyMiddleware:
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            if scope["type"] in ("http", "websocket"):
                trusted = list(scope["app"].state.settings.trusted_proxy_ips)
                await ProxyHeadersMiddleware(self.app, trusted_hosts=trusted)(scope, receive, send)
            else:
                await self.app(scope, receive, send)

    app.add_middleware(TrustedProxyMiddleware)
    return app


app = create_app()
