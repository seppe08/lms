from fastapi import APIRouter, Depends, Form, Request, Response

from api_client import (
    APIClient,
    BackendAPIError,
    get_api_client,
    get_templates,
    is_htmx_request,
    render_alert_partial,
    require_current_user,
)

router = APIRouter(tags=["profile"])


@router.get("/profile")
async def profile_page(
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, _ = await require_current_user(request, api)
    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/profile.html",
        context={"user": user, "success": None, "error": None},
    )


@router.post("/profile")
async def profile_update(
    request: Request,
    full_name: str = Form(...),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_current_user(request, api)
    templates = get_templates(request)
    clean_name = full_name.strip()

    try:
        updated_user = await api.patch_json(
            "/api/v1/users/me",
            token=token,
            json={"full_name": clean_name},
        )
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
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
            name="pages/profile.html",
            context={"user": user, "success": None, "error": exc.message},
            status_code=exc.status_code,
        )

    if is_htmx_request(request):
        return render_alert_partial(
            templates,
            request,
            "Profile updated successfully.",
            alert_type="success",
        )
    return templates.TemplateResponse(
        request=request,
        name="pages/profile.html",
        context={
            "user": updated_user,
            "success": "Profile updated successfully.",
            "error": None,
        },
    )
