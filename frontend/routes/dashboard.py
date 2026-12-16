from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from api_client import (
    APIClient,
    BackendAPIError,
    fetch_current_user,
    get_access_token,
    get_api_client,
    get_templates,
)

router = APIRouter(tags=["dashboard"])


@router.get("/")
async def dashboard(
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user = await fetch_current_user(request, api)
    token = get_access_token(request)
    if not user or not token:
        return RedirectResponse(url="/courses", status_code=303)

    enrollments_page = await api.get_json(
        "/api/v1/users/me/enrollments",
        token=token,
        params={"status": "active", "page": 1, "per_page": 20},
    )
    enrollments = enrollments_page.get("items", [])

    enrolled_cards = []
    for enrollment in enrollments:
        course = enrollment.get("course") or {}
        course_id = enrollment.get("course_id")
        progress = None
        if course_id:
            try:
                progress = await api.get_json(
                    f"/api/v1/courses/{course_id}/progress",
                    token=token,
                )
            except BackendAPIError:
                progress = None
        enrolled_cards.append(
            {
                "enrollment": enrollment,
                "course": course,
                "progress": progress,
            }
        )

    certificates = await api.get_json("/api/v1/users/me/certificates", token=token)

    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/home.html",
        context={
            "user": user,
            "enrolled_cards": enrolled_cards,
            "certificates_count": len(certificates) if isinstance(certificates, list) else 0,
        },
    )
