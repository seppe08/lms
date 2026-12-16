from typing import Any

import httpx
from fastapi import Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from config import settings


class BackendAPIError(Exception):
    """Represents an error returned by the backend REST API or a transport failure."""

    def __init__(
        self,
        status_code: int,
        message: str,
        *,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.code = code
        self.details = details or {}


def _extract_error_info(response: httpx.Response) -> tuple[str, str | None, dict[str, Any]]:
    """Parse the backend's JSON error envelope into (message, code, details)."""
    try:
        payload = response.json()
    except ValueError:
        text = response.text.strip()
        return (text or f"Request failed with status {response.status_code}", None, {})

    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
        err = payload["error"]
        message = str(err.get("message") or f"Request failed with status {response.status_code}")
        code = err.get("code")
        details = err.get("details") if isinstance(err.get("details"), dict) else {}

        fields = details.get("fields")
        if isinstance(fields, list) and fields:
            field_msgs = [
                f"{f.get('field', 'field')}: {f.get('message', 'invalid')}"
                for f in fields
                if isinstance(f, dict)
            ]
            if field_msgs:
                message = f"{message} ({'; '.join(field_msgs)})"
        return (message, str(code) if code else None, details)

    if isinstance(payload, dict) and "detail" in payload:
        return (str(payload["detail"]), None, {})

    return (f"Request failed with status {response.status_code}", None, {})


class APIClient:
    """Async HTTP client wrapper for communicating with the LMS backend REST API."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        json: Any = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        req_headers = dict(headers or {})
        if token:
            req_headers["Authorization"] = f"Bearer {token}"

        try:
            response = await self._client.request(
                method=method,
                url=path,
                json=json,
                params=params,
                headers=req_headers,
            )
        except httpx.RequestError as exc:
            raise BackendAPIError(
                status_code=503,
                message="Unable to reach the LMS backend service. Please try again shortly.",
                code="BACKEND_UNAVAILABLE",
            ) from exc

        if response.status_code >= 400:
            message, code, details = _extract_error_info(response)
            raise BackendAPIError(
                status_code=response.status_code,
                message=message,
                code=code,
                details=details,
            )

        return response

    async def get_json(
        self,
        path: str,
        *,
        token: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        response = await self.request("GET", path, token=token, params=params)
        return response.json()

    async def post_json(
        self,
        path: str,
        *,
        token: str | None = None,
        json: Any = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        response = await self.request("POST", path, token=token, json=json, params=params)
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    async def patch_json(
        self,
        path: str,
        *,
        token: str | None = None,
        json: Any = None,
    ) -> Any:
        response = await self.request("PATCH", path, token=token, json=json)
        return response.json()

    async def put_json(
        self,
        path: str,
        *,
        token: str | None = None,
        json: Any = None,
    ) -> Any:
        response = await self.request("PUT", path, token=token, json=json)
        return response.json()

    async def delete(
        self,
        path: str,
        *,
        token: str | None = None,
    ) -> None:
        await self.request("DELETE", path, token=token)


def get_api_client(request: Request) -> APIClient:
    """FastAPI dependency returning an APIClient backed by the shared AsyncClient."""
    return APIClient(request.app.state.http_client)


def get_templates(request: Request) -> Jinja2Templates:
    """Return the Jinja2Templates instance configured on app state."""
    return request.app.state.templates


def get_access_token(request: Request) -> str | None:
    """Extract the JWT access token from refreshed state or the HttpOnly cookie."""
    refreshed = getattr(request.state, "refreshed_tokens", None)
    if isinstance(refreshed, dict) and refreshed.get("access_token"):
        return str(refreshed["access_token"])
    return request.cookies.get(settings.ACCESS_TOKEN_COOKIE_NAME)


def get_refresh_token(request: Request) -> str | None:
    """Extract the JWT refresh token from refreshed state or the HttpOnly cookie."""
    refreshed = getattr(request.state, "refreshed_tokens", None)
    if isinstance(refreshed, dict) and refreshed.get("refresh_token"):
        return str(refreshed["refresh_token"])
    return request.cookies.get(settings.REFRESH_TOKEN_COOKIE_NAME)


def has_role(user: dict[str, Any] | None, *roles: str) -> bool:
    """Return True when user is present and has one of the specified roles."""
    if not user:
        return False
    return str(user.get("role", "")).lower() in {r.lower() for r in roles}


def is_htmx_request(request: Request) -> bool:
    """Return True when the incoming request was triggered by HTMX."""
    return request.headers.get("HX-Request", "").lower() == "true"


def clear_auth_cookies(response: Response) -> None:
    """Remove access and refresh token cookies from the response."""
    response.delete_cookie(key=settings.ACCESS_TOKEN_COOKIE_NAME, path="/")
    response.delete_cookie(key=settings.REFRESH_TOKEN_COOKIE_NAME, path="/")


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
) -> None:
    """Persist JWT tokens in HttpOnly, SameSite=Lax cookies."""
    response.set_cookie(
        key=settings.ACCESS_TOKEN_COOKIE_NAME,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        path="/",
    )
    response.set_cookie(
        key=settings.REFRESH_TOKEN_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        path="/",
    )


def redirect_to_login(request: Request, *, clear_cookies: bool = True) -> Response:
    """Redirect to /login using HX-Redirect for HTMX or 303 for standard requests."""
    if is_htmx_request(request):
        response: Response = Response(status_code=200, headers={"HX-Redirect": "/login"})
    else:
        response = RedirectResponse(url="/login", status_code=303)

    if clear_cookies:
        clear_auth_cookies(response)
    return response


def render_alert_partial(
    templates: Jinja2Templates,
    request: Request,
    message: str,
    *,
    alert_type: str = "error",
    code: str | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    """Render a DaisyUI alert fragment for HTMX swaps or inline error feedback."""
    return templates.TemplateResponse(
        request=request,
        name="partials/alert.html",
        context={
            "alert_type": alert_type,
            "message": message,
            "code": code,
        },
        status_code=status_code,
    )


async def try_refresh_tokens(request: Request, api: APIClient) -> str | None:
    """Attempt to exchange the refresh token cookie for a fresh token pair."""
    refresh_token = get_refresh_token(request)
    if not refresh_token:
        return None
    try:
        tokens = await api.post_json(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
    except BackendAPIError:
        return None

    if isinstance(tokens, dict) and tokens.get("access_token") and tokens.get("refresh_token"):
        request.state.refreshed_tokens = tokens
        return str(tokens["access_token"])
    return None


async def fetch_current_user(request: Request, api: APIClient) -> dict[str, Any] | None:
    """Fetch the authenticated user profile from backend /api/v1/users/me, refreshing on 401."""
    token = get_access_token(request)
    if not token:
        return None
    try:
        user = await api.get_json("/api/v1/users/me", token=token)
        return user if isinstance(user, dict) else None
    except BackendAPIError as exc:
        if exc.status_code != 401:
            raise
        new_token = await try_refresh_tokens(request, api)
        if not new_token:
            return None
        try:
            user = await api.get_json("/api/v1/users/me", token=new_token)
            return user if isinstance(user, dict) else None
        except BackendAPIError as retry_exc:
            if retry_exc.status_code == 401:
                return None
            raise


async def require_current_user(request: Request, api: APIClient) -> tuple[dict[str, Any], str]:
    """Return (user, access_token) or raise BackendAPIError(401) to trigger login redirect."""
    user = await fetch_current_user(request, api)
    token = get_access_token(request)
    if not user or not token:
        raise BackendAPIError(status_code=401, message="Authentication required.", code="UNAUTHORIZED")
    return user, token


async def require_roles(
    request: Request,
    api: APIClient,
    *roles: str,
) -> tuple[dict[str, Any], str]:
    """Ensure the authenticated user holds one of the allowed roles."""
    user, token = await require_current_user(request, api)
    if not has_role(user, *roles):
        raise BackendAPIError(
            status_code=403,
            message="You do not have permission to access this page.",
            code="FORBIDDEN",
        )
    return user, token
