from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Query, Request, Response
from fastapi.responses import RedirectResponse

from api_client import (
    APIClient,
    BackendAPIError,
    fetch_current_user,
    get_access_token,
    get_api_client,
    get_templates,
    is_htmx_request,
    render_alert_partial,
    require_current_user,
)

router = APIRouter(tags=["courses"])


async def _load_course_reviews_context(
    api: APIClient,
    course_id: int,
    *,
    page: int = 1,
    per_page: int = 10,
) -> dict[str, Any]:
    summary = await api.get_json(f"/api/v1/courses/{course_id}/reviews/summary")
    reviews_page = await api.get_json(
        f"/api/v1/courses/{course_id}/reviews",
        params={"page": page, "per_page": per_page},
    )
    return {
        "rating_summary": summary,
        "reviews": reviews_page.get("items", []),
        "reviews_meta": reviews_page.get("meta"),
    }


async def _is_actively_enrolled(
    api: APIClient,
    token: str,
    course_id: int,
) -> bool:
    try:
        data = await api.get_json(
            "/api/v1/users/me/enrollments",
            token=token,
            params={"status": "active", "page": 1, "per_page": 100},
        )
    except BackendAPIError:
        return False
    return any(item.get("course_id") == course_id for item in data.get("items", []))


@router.get("/courses")
async def catalog_page(
    request: Request,
    search: str = Query(default="", max_length=100),
    page: int = Query(default=1, ge=1),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user = await fetch_current_user(request, api)
    clean_search = search.strip()
    params: dict[str, Any] = {"page": page, "per_page": 12}
    if clean_search:
        params["search"] = clean_search

    catalog = await api.get_json("/api/v1/courses", params=params)
    base_url = "/courses"
    if clean_search:
        base_url = f"/courses?{urlencode({'search': clean_search})}"

    context = {
        "user": user,
        "courses": catalog.get("items", []),
        "meta": catalog.get("meta"),
        "search": clean_search,
        "base_url": base_url,
    }
    templates = get_templates(request)
    if is_htmx_request(request) and request.headers.get("HX-Target") == "course-catalog-results":
        return templates.TemplateResponse(
            request=request,
            name="partials/course_grid.html",
            context=context,
        )
    return templates.TemplateResponse(
        request=request,
        name="pages/courses.html",
        context=context,
    )


@router.get("/courses/{course_id}")
async def course_detail_page(
    course_id: int,
    request: Request,
    reviews_page: int = Query(default=1, ge=1),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user = await fetch_current_user(request, api)
    token = get_access_token(request)

    course = await api.get_json(f"/api/v1/courses/{course_id}", token=token)
    reviews_ctx = await _load_course_reviews_context(api, course_id, page=reviews_page)

    is_enrolled = False
    progress = None
    if user and token:
        is_enrolled = await _is_actively_enrolled(api, token, course_id)
        if is_enrolled:
            try:
                progress = await api.get_json(
                    f"/api/v1/courses/{course_id}/progress",
                    token=token,
                )
            except BackendAPIError:
                progress = None

    total_lessons = sum(len(m.get("lessons", [])) for m in course.get("modules", []))
    user_has_review = bool(
        user and any(r.get("user_id") == user.get("id") for r in reviews_ctx["reviews"])
    )

    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/course_detail.html",
        context={
            "user": user,
            "course": course,
            "total_lessons": total_lessons,
            "is_enrolled": is_enrolled,
            "progress": progress,
            "user_has_review": user_has_review,
            "review_error": None,
            **reviews_ctx,
        },
    )


@router.post("/courses/{course_id}/enroll")
async def enroll_course(
    course_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_current_user(request, api)
    await api.post_json(f"/api/v1/courses/{course_id}/enroll", token=token)
    if is_htmx_request(request):
        return Response(status_code=200, headers={"HX-Redirect": f"/learn/courses/{course_id}"})
    return RedirectResponse(url=f"/learn/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/unenroll")
async def unenroll_course(
    course_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_current_user(request, api)
    await api.delete(f"/api/v1/courses/{course_id}/enroll", token=token)
    if is_htmx_request(request):
        return Response(status_code=200, headers={"HX-Redirect": f"/courses/{course_id}"})
    return RedirectResponse(url=f"/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/reviews")
async def create_review(
    course_id: int,
    request: Request,
    rating: int = Form(...),
    comment: str = Form(""),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_current_user(request, api)
    templates = get_templates(request)
    clean_comment = comment.strip() or None
    review_error: str | None = None

    try:
        await api.post_json(
            f"/api/v1/courses/{course_id}/reviews",
            token=token,
            json={"rating": rating, "comment": clean_comment},
        )
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        review_error = exc.message

    reviews_ctx = await _load_course_reviews_context(api, course_id)
    is_enrolled = await _is_actively_enrolled(api, token, course_id)
    user_has_review = any(r.get("user_id") == user.get("id") for r in reviews_ctx["reviews"])

    if is_htmx_request(request):
        return templates.TemplateResponse(
            request=request,
            name="partials/reviews_section.html",
            context={
                "user": user,
                "course": {"id": course_id},
                "is_enrolled": is_enrolled,
                "user_has_review": user_has_review,
                "review_error": review_error,
                **reviews_ctx,
            },
        )
    return RedirectResponse(url=f"/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/reviews/{review_id}/update")
async def update_review(
    course_id: int,
    review_id: int,
    request: Request,
    rating: int = Form(...),
    comment: str = Form(""),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_current_user(request, api)
    templates = get_templates(request)
    clean_comment = comment.strip() or None
    review_error: str | None = None

    try:
        await api.patch_json(
            f"/api/v1/reviews/{review_id}",
            token=token,
            json={"rating": rating, "comment": clean_comment},
        )
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        if is_htmx_request(request):
            return render_alert_partial(templates, request, exc.message, code=exc.code)
        review_error = exc.message

    reviews_ctx = await _load_course_reviews_context(api, course_id)
    is_enrolled = await _is_actively_enrolled(api, token, course_id)
    user_has_review = any(r.get("user_id") == user.get("id") for r in reviews_ctx["reviews"])

    if is_htmx_request(request):
        return templates.TemplateResponse(
            request=request,
            name="partials/reviews_section.html",
            context={
                "user": user,
                "course": {"id": course_id},
                "is_enrolled": is_enrolled,
                "user_has_review": user_has_review,
                "review_error": review_error,
                **reviews_ctx,
            },
        )
    return RedirectResponse(url=f"/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/reviews/{review_id}/delete")
async def delete_review(
    course_id: int,
    review_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_current_user(request, api)
    await api.delete(f"/api/v1/reviews/{review_id}", token=token)

    reviews_ctx = await _load_course_reviews_context(api, course_id)
    is_enrolled = await _is_actively_enrolled(api, token, course_id)
    user_has_review = any(r.get("user_id") == user.get("id") for r in reviews_ctx["reviews"])

    if is_htmx_request(request):
        templates = get_templates(request)
        return templates.TemplateResponse(
            request=request,
            name="partials/reviews_section.html",
            context={
                "user": user,
                "course": {"id": course_id},
                "is_enrolled": is_enrolled,
                "user_has_review": user_has_review,
                "review_error": None,
                **reviews_ctx,
            },
        )
    return RedirectResponse(url=f"/courses/{course_id}", status_code=303)
