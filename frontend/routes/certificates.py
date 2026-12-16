from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import RedirectResponse

from api_client import (
    APIClient,
    BackendAPIError,
    fetch_current_user,
    get_api_client,
    get_templates,
    require_current_user,
)

router = APIRouter(tags=["certificates"])


@router.post("/courses/{course_id}/certificate")
async def claim_certificate(
    course_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_current_user(request, api)
    await api.post_json(f"/api/v1/courses/{course_id}/certificate", token=token)
    return RedirectResponse(url="/certificates", status_code=303)


@router.get("/certificates")
async def list_certificates(
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_current_user(request, api)
    certificates = await api.get_json("/api/v1/users/me/certificates", token=token)
    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/certificates.html",
        context={
            "user": user,
            "certificates": certificates if isinstance(certificates, list) else [],
        },
    )


@router.get("/certificates/verify")
async def verify_certificate_lookup(
    request: Request,
    code: str = Query(default=""),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user = await fetch_current_user(request, api)
    clean_code = code.strip()
    result = None
    error = None

    if clean_code:
        try:
            result = await api.get_json(f"/api/v1/certificates/verify/{clean_code}")
        except BackendAPIError as exc:
            error = exc.message

    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/certificate_verify.html",
        context={
            "user": user,
            "code": clean_code,
            "result": result,
            "error": error,
        },
    )


@router.get("/certificates/verify/{certificate_code}")
async def verify_certificate_by_path(
    certificate_code: str,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user = await fetch_current_user(request, api)
    result = None
    error = None

    try:
        result = await api.get_json(f"/api/v1/certificates/verify/{certificate_code.strip()}")
    except BackendAPIError as exc:
        error = exc.message

    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/certificate_verify.html",
        context={
            "user": user,
            "code": certificate_code.strip(),
            "result": result,
            "error": error,
        },
    )
