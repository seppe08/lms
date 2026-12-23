from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.templating import Jinja2Templates

from api_client import (
    BackendAPIError,
    get_templates,
    is_htmx_request,
    redirect_to_login,
    render_alert_partial,
    set_auth_cookies,
)
from config import BASE_DIR, settings
from routes.admin import router as admin_router
from routes.auth import router as auth_router
from routes.certificates import router as certificates_router
from routes.courses import router as courses_router
from routes.dashboard import router as dashboard_router
from routes.learning import router as learning_router
from routes.profile import router as profile_router
from routes.quizzes import router as quizzes_router
from routes.studio import router as studio_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(
        base_url=settings.API_BASE_URL.rstrip("/"),
        timeout=settings.HTTP_TIMEOUT_SECONDS,
    ) as client:
        app.state.http_client = client
        yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.state.templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next) -> Response:
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        return response

    @app.middleware("http")
    async def persist_refreshed_auth_cookies(request: Request, call_next) -> Response:
        response: Response = await call_next(request)
        refreshed = getattr(request.state, "refreshed_tokens", None)
        if isinstance(refreshed, dict) and refreshed.get("access_token") and refreshed.get("refresh_token"):
            set_auth_cookies(
                response,
                access_token=str(refreshed["access_token"]),
                refresh_token=str(refreshed["refresh_token"]),
            )
        return response

    @app.exception_handler(BackendAPIError)
    async def backend_api_error_handler(
        request: Request,
        exc: BackendAPIError,
    ) -> Response:
        if exc.status_code == 401:
            return redirect_to_login(request, clear_cookies=True)

        templates = get_templates(request)
        if is_htmx_request(request):
            return render_alert_partial(
                templates,
                request,
                exc.message,
                alert_type="error",
                code=exc.code,
                status_code=exc.status_code,
            )

        return templates.TemplateResponse(
            request=request,
            name="pages/error.html",
            context={
                "status_code": exc.status_code,
                "message": exc.message,
                "code": exc.code,
                "user": None,
            },
            status_code=exc.status_code,
        )

    @app.get("/health", tags=["health"], summary="Frontend health check")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(dashboard_router)
    app.include_router(auth_router)
    app.include_router(profile_router)
    app.include_router(courses_router)
    app.include_router(learning_router)
    app.include_router(quizzes_router)
    app.include_router(certificates_router)
    app.include_router(studio_router)
    app.include_router(admin_router)

    return app


app = create_app()
