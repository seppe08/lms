from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from api_client import (
    APIClient,
    BackendAPIError,
    fetch_current_user,
    get_templates,
    is_htmx_request,
    redirect_to_login,
    render_alert_partial,
)
from config import BASE_DIR, settings
from routes.auth import router as auth_router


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

    app.include_router(auth_router)

    @app.get("/")
    async def home(request: Request) -> Response:
        api = APIClient(request.app.state.http_client)
        user = await fetch_current_user(request, api)
        if not user:
            return RedirectResponse(url="/login", status_code=303)

        templates = get_templates(request)
        return templates.TemplateResponse(
            request=request,
            name="pages/home.html",
            context={"user": user},
        )

    return app


app = create_app()
