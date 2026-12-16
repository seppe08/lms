from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Query, Request, Response
from fastapi.responses import RedirectResponse

from api_client import (
    APIClient,
    BackendAPIError,
    get_api_client,
    get_templates,
    is_htmx_request,
    require_roles,
)

router = APIRouter(prefix="/admin", tags=["admin"])


async def _load_users_context(
    api: APIClient,
    token: str,
    user: dict[str, Any],
    *,
    role: str = "",
    is_active: str = "",
    search: str = "",
    page: int = 1,
    error: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"page": page, "per_page": 20}
    if role:
        params["role"] = role
    if is_active in ("true", "false"):
        params["is_active"] = is_active == "true"
    if search:
        params["search"] = search

    users_page = await api.get_json("/api/v1/users", token=token, params=params)
    query_dict = {
        k: v
        for k, v in {"role": role, "is_active": is_active, "search": search}.items()
        if v
    }
    base_url = f"/admin/users?{urlencode(query_dict)}" if query_dict else "/admin/users"

    return {
        "user": user,
        "users": users_page.get("items", []),
        "meta": users_page.get("meta"),
        "role_filter": role,
        "is_active_filter": is_active,
        "search": search,
        "base_url": base_url,
        "error": error,
    }


@router.get("/users")
async def admin_users_page(
    request: Request,
    role: str = Query(default=""),
    is_active: str = Query(default=""),
    search: str = Query(default="", max_length=100),
    page: int = Query(default=1, ge=1),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "admin")
    ctx = await _load_users_context(
        api,
        token,
        user,
        role=role.strip(),
        is_active=is_active.strip(),
        search=search.strip(),
        page=page,
    )
    templates = get_templates(request)
    if is_htmx_request(request) and request.headers.get("HX-Target") == "admin-users-table":
        return templates.TemplateResponse(
            request=request,
            name="partials/admin_users_table.html",
            context=ctx,
        )
    return templates.TemplateResponse(
        request=request,
        name="pages/admin_users.html",
        context=ctx,
    )


@router.post("/users/{user_id}/role")
async def admin_update_user_role(
    user_id: int,
    request: Request,
    role: str = Form(...),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "admin")
    error: str | None = None
    try:
        await api.patch_json(
            f"/api/v1/users/{user_id}",
            token=token,
            json={"role": role},
        )
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        error = exc.message

    if is_htmx_request(request):
        ctx = await _load_users_context(api, token, user, error=error)
        return get_templates(request).TemplateResponse(
            request=request,
            name="partials/admin_users_table.html",
            context=ctx,
        )
    return RedirectResponse(url="/admin/users", status_code=303)


@router.post("/users/{user_id}/toggle-active")
async def admin_toggle_user_active(
    user_id: int,
    request: Request,
    action: str = Form(...),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "admin")
    error: str | None = None
    endpoint = "activate" if action == "activate" else "deactivate"
    try:
        await api.post_json(f"/api/v1/users/{user_id}/{endpoint}", token=token)
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        error = exc.message

    if is_htmx_request(request):
        ctx = await _load_users_context(api, token, user, error=error)
        return get_templates(request).TemplateResponse(
            request=request,
            name="partials/admin_users_table.html",
            context=ctx,
        )
    return RedirectResponse(url="/admin/users", status_code=303)


@router.post("/users/{user_id}/delete")
async def admin_delete_user(
    user_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "admin")
    error: str | None = None
    try:
        await api.delete(f"/api/v1/users/{user_id}", token=token)
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        error = exc.message

    if is_htmx_request(request):
        ctx = await _load_users_context(api, token, user, error=error)
        return get_templates(request).TemplateResponse(
            request=request,
            name="partials/admin_users_table.html",
            context=ctx,
        )
    return RedirectResponse(url="/admin/users", status_code=303)
