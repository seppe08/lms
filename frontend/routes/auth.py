from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.responses import RedirectResponse

from api_client import (
    APIClient,
    BackendAPIError,
    fetch_current_user,
    get_api_client,
    get_templates,
    is_htmx_request,
    redirect_to_login,
    render_alert_partial,
    set_auth_cookies,
)
from config import settings

router = APIRouter(tags=["auth"])


@router.get("/login")
async def login_page(
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user = await fetch_current_user(request, api)
    if user:
        return RedirectResponse(url="/", status_code=303)

    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/login.html",
        context={"user": None, "email": "", "error": None},
    )


@router.post("/login")
async def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    api: APIClient = Depends(get_api_client),
) -> Response:
    templates = get_templates(request)
    normalized_email = email.strip().lower()

    try:
        tokens = await api.post_json(
            "/api/v1/auth/login",
            json={"email": normalized_email, "password": password},
        )
    except BackendAPIError as exc:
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
            name="pages/login.html",
            context={"user": None, "email": normalized_email, "error": exc.message},
            status_code=exc.status_code,
        )

    if is_htmx_request(request):
        response: Response = Response(status_code=200, headers={"HX-Redirect": "/"})
    else:
        response = RedirectResponse(url="/", status_code=303)

    set_auth_cookies(
        response,
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
    )
    return response


@router.get("/register")
async def register_page(
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user = await fetch_current_user(request, api)
    if user:
        return RedirectResponse(url="/", status_code=303)

    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/register.html",
        context={"user": None, "email": "", "full_name": "", "error": None},
    )


@router.post("/register")
async def register_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(""),
    api: APIClient = Depends(get_api_client),
) -> Response:
    templates = get_templates(request)
    normalized_email = email.strip().lower()
    clean_name = full_name.strip() or None

    try:
        data = await api.post_json(
            "/api/v1/auth/register",
            json={
                "email": normalized_email,
                "full_name": clean_name,
                "password": password,
            },
        )
    except BackendAPIError as exc:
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
            name="pages/register.html",
            context={
                "user": None,
                "email": normalized_email,
                "full_name": full_name.strip(),
                "error": exc.message,
            },
            status_code=exc.status_code,
        )

    tokens = data["tokens"]
    if is_htmx_request(request):
        response: Response = Response(status_code=200, headers={"HX-Redirect": "/"})
    else:
        response = RedirectResponse(url="/", status_code=303)

    set_auth_cookies(
        response,
        access_token=tokens["access_token"],
        refresh_token=tokens["refresh_token"],
    )
    return response


@router.post("/logout")
async def logout(
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    refresh_token = request.cookies.get(settings.REFRESH_TOKEN_COOKIE_NAME)
    if refresh_token:
        try:
            await api.post_json(
                "/api/v1/auth/logout",
                json={"refresh_token": refresh_token},
            )
        except BackendAPIError:
            pass

    return redirect_to_login(request, clear_cookies=True)
