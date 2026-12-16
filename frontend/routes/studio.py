from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Query, Request, Response
from fastapi.responses import RedirectResponse

from api_client import (
    APIClient,
    BackendAPIError,
    get_api_client,
    get_templates,
    require_roles,
)

router = APIRouter(prefix="/studio", tags=["studio"])


def _swap_adjacent_id(ids: list[int], target_id: int, direction: str) -> list[int]:
    if target_id not in ids:
        return ids
    idx = ids.index(target_id)
    if direction == "up" and idx > 0:
        ids[idx - 1], ids[idx] = ids[idx], ids[idx - 1]
    elif direction == "down" and idx + 1 < len(ids):
        ids[idx + 1], ids[idx] = ids[idx], ids[idx + 1]
    return ids


async def _load_studio_course_context(
    api: APIClient,
    token: str,
    user: dict[str, Any],
    course_id: int,
    *,
    error: str | None = None,
    success: str | None = None,
) -> dict[str, Any]:
    course = await api.get_json(f"/api/v1/courses/{course_id}", token=token)
    module_quizzes: dict[int, list[dict[str, Any]]] = {}
    for module in course.get("modules", []):
        try:
            quizzes = await api.get_json(
                f"/api/v1/modules/{module['id']}/quizzes",
                token=token,
            )
            module_quizzes[module["id"]] = quizzes if isinstance(quizzes, list) else []
        except BackendAPIError:
            module_quizzes[module["id"]] = []

    return {
        "user": user,
        "course": course,
        "module_quizzes": module_quizzes,
        "error": error,
        "success": success,
    }


@router.get("")
async def studio_dashboard(
    request: Request,
    status: str = Query(default=""),
    search: str = Query(default="", max_length=100),
    page: int = Query(default=1, ge=1),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "instructor", "admin")
    params: dict[str, Any] = {"page": page, "per_page": 20}
    clean_status = status.strip()
    clean_search = search.strip()
    if clean_status:
        params["status"] = clean_status
    if clean_search:
        params["search"] = clean_search

    courses_page = await api.get_json("/api/v1/courses/manage", token=token, params=params)
    query_dict = {k: v for k, v in {"status": clean_status, "search": clean_search}.items() if v}
    base_url = f"/studio?{urlencode(query_dict)}" if query_dict else "/studio"

    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/studio_dashboard.html",
        context={
            "user": user,
            "courses": courses_page.get("items", []),
            "meta": courses_page.get("meta"),
            "status_filter": clean_status,
            "search": clean_search,
            "base_url": base_url,
        },
    )


@router.get("/courses/new")
async def studio_new_course_page(
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, _ = await require_roles(request, api, "instructor", "admin")
    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/studio_course_new.html",
        context={"user": user, "title": "", "slug": "", "description": "", "error": None},
    )


@router.post("/courses")
async def studio_create_course(
    request: Request,
    title: str = Form(...),
    slug: str = Form(""),
    description: str = Form(""),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "instructor", "admin")
    payload: dict[str, Any] = {"title": title.strip()}
    if slug.strip():
        payload["slug"] = slug.strip().lower()
    if description.strip():
        payload["description"] = description.strip()

    try:
        course = await api.post_json("/api/v1/courses", token=token, json=payload)
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        templates = get_templates(request)
        return templates.TemplateResponse(
            request=request,
            name="pages/studio_course_new.html",
            context={
                "user": user,
                "title": title,
                "slug": slug,
                "description": description,
                "error": exc.message,
            },
            status_code=exc.status_code,
        )

    return RedirectResponse(url=f"/studio/courses/{course['id']}", status_code=303)


@router.get("/courses/{course_id}")
async def studio_edit_course_page(
    course_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "instructor", "admin")
    ctx = await _load_studio_course_context(api, token, user, course_id)
    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/studio_course_edit.html",
        context=ctx,
    )


@router.post("/courses/{course_id}/update")
async def studio_update_course(
    course_id: int,
    request: Request,
    title: str = Form(...),
    slug: str = Form(""),
    description: str = Form(""),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "instructor", "admin")
    payload: dict[str, Any] = {
        "title": title.strip(),
        "description": description.strip() or None,
    }
    if slug.strip():
        payload["slug"] = slug.strip().lower()

    try:
        await api.patch_json(f"/api/v1/courses/{course_id}", token=token, json=payload)
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        ctx = await _load_studio_course_context(api, token, user, course_id, error=exc.message)
        return get_templates(request).TemplateResponse(
            request=request,
            name="pages/studio_course_edit.html",
            context=ctx,
            status_code=exc.status_code,
        )

    return RedirectResponse(url=f"/studio/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/status")
async def studio_change_course_status(
    course_id: int,
    request: Request,
    action: str = Form(...),
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    allowed_actions = {"publish", "unpublish", "archive"}
    if action in allowed_actions:
        await api.post_json(f"/api/v1/courses/{course_id}/{action}", token=token)
    return RedirectResponse(url=f"/studio/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/delete")
async def studio_delete_course(
    course_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    await api.delete(f"/api/v1/courses/{course_id}", token=token)
    return RedirectResponse(url="/studio", status_code=303)


@router.post("/courses/{course_id}/modules")
async def studio_create_module(
    course_id: int,
    request: Request,
    title: str = Form(...),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "instructor", "admin")
    try:
        await api.post_json(
            f"/api/v1/courses/{course_id}/modules",
            token=token,
            json={"title": title.strip()},
        )
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        ctx = await _load_studio_course_context(api, token, user, course_id, error=exc.message)
        return get_templates(request).TemplateResponse(
            request=request,
            name="pages/studio_course_edit.html",
            context=ctx,
            status_code=exc.status_code,
        )
    return RedirectResponse(url=f"/studio/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/modules/{module_id}/move")
async def studio_move_module(
    course_id: int,
    module_id: int,
    request: Request,
    direction: str = Form(...),
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    course = await api.get_json(f"/api/v1/courses/{course_id}", token=token)
    ordered_ids = [m["id"] for m in course.get("modules", [])]
    new_order = _swap_adjacent_id(ordered_ids, module_id, direction)
    if new_order:
        await api.put_json(
            f"/api/v1/courses/{course_id}/modules/reorder",
            token=token,
            json={"ordered_ids": new_order},
        )
    return RedirectResponse(url=f"/studio/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/modules/{module_id}/delete")
async def studio_delete_module(
    course_id: int,
    module_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    await api.delete(f"/api/v1/modules/{module_id}", token=token)
    return RedirectResponse(url=f"/studio/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/modules/{module_id}/lessons")
async def studio_create_lesson(
    course_id: int,
    module_id: int,
    request: Request,
    title: str = Form(...),
    content_type: str = Form("text"),
    content: str = Form(""),
    content_url: str = Form(""),
    duration_minutes: str = Form(""),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "instructor", "admin")
    payload: dict[str, Any] = {
        "title": title.strip(),
        "content_type": content_type,
        "content": content.strip() or None,
        "content_url": content_url.strip() or None,
    }
    if duration_minutes.strip().isdigit():
        payload["duration_minutes"] = int(duration_minutes.strip())

    try:
        await api.post_json(
            f"/api/v1/modules/{module_id}/lessons",
            token=token,
            json=payload,
        )
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        ctx = await _load_studio_course_context(api, token, user, course_id, error=exc.message)
        return get_templates(request).TemplateResponse(
            request=request,
            name="pages/studio_course_edit.html",
            context=ctx,
            status_code=exc.status_code,
        )

    return RedirectResponse(url=f"/studio/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/modules/{module_id}/lessons/{lesson_id}/move")
async def studio_move_lesson(
    course_id: int,
    module_id: int,
    lesson_id: int,
    request: Request,
    direction: str = Form(...),
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    course = await api.get_json(f"/api/v1/courses/{course_id}", token=token)
    target_module = next((m for m in course.get("modules", []) if m["id"] == module_id), None)
    if target_module:
        ordered_ids = [l["id"] for l in target_module.get("lessons", [])]
        new_order = _swap_adjacent_id(ordered_ids, lesson_id, direction)
        if new_order:
            await api.put_json(
                f"/api/v1/modules/{module_id}/lessons/reorder",
                token=token,
                json={"ordered_ids": new_order},
            )
    return RedirectResponse(url=f"/studio/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/lessons/{lesson_id}/delete")
async def studio_delete_lesson(
    course_id: int,
    lesson_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    await api.delete(f"/api/v1/lessons/{lesson_id}", token=token)
    return RedirectResponse(url=f"/studio/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/modules/{module_id}/quizzes")
async def studio_create_quiz(
    course_id: int,
    module_id: int,
    request: Request,
    title: str = Form(...),
    passing_score: int = Form(70),
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    quiz = await api.post_json(
        f"/api/v1/modules/{module_id}/quizzes",
        token=token,
        json={
            "title": title.strip(),
            "passing_score": passing_score,
            "is_published": True,
        },
    )
    return RedirectResponse(
        url=f"/studio/courses/{course_id}/quizzes/{quiz['id']}",
        status_code=303,
    )


@router.get("/courses/{course_id}/quizzes/{quiz_id}")
async def studio_edit_quiz_page(
    course_id: int,
    quiz_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "instructor", "admin")
    quiz = await api.get_json(f"/api/v1/quizzes/{quiz_id}", token=token)
    submissions = await api.get_json(f"/api/v1/quizzes/{quiz_id}/submissions", token=token)
    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/studio_quiz_edit.html",
        context={
            "user": user,
            "course_id": course_id,
            "quiz": quiz,
            "submissions": submissions if isinstance(submissions, list) else [],
            "error": None,
        },
    )


@router.post("/courses/{course_id}/quizzes/{quiz_id}/update")
async def studio_update_quiz(
    course_id: int,
    quiz_id: int,
    request: Request,
    title: str = Form(...),
    description: str = Form(""),
    passing_score: int = Form(70),
    max_attempts: str = Form(""),
    is_published: str = Form(""),
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    payload: dict[str, Any] = {
        "title": title.strip(),
        "description": description.strip() or None,
        "passing_score": passing_score,
        "is_published": is_published == "on",
    }
    if max_attempts.strip().isdigit():
        payload["max_attempts"] = int(max_attempts.strip())

    await api.patch_json(f"/api/v1/quizzes/{quiz_id}", token=token, json=payload)
    return RedirectResponse(
        url=f"/studio/courses/{course_id}/quizzes/{quiz_id}",
        status_code=303,
    )


@router.post("/courses/{course_id}/quizzes/{quiz_id}/delete")
async def studio_delete_quiz(
    course_id: int,
    quiz_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    await api.delete(f"/api/v1/quizzes/{quiz_id}", token=token)
    return RedirectResponse(url=f"/studio/courses/{course_id}", status_code=303)


@router.post("/courses/{course_id}/quizzes/{quiz_id}/questions")
async def studio_add_question(
    course_id: int,
    quiz_id: int,
    request: Request,
    question_text: str = Form(...),
    question_type: str = Form("multiple_choice"),
    points: int = Form(1),
    option_1: str = Form(...),
    option_2: str = Form(...),
    option_3: str = Form(""),
    option_4: str = Form(""),
    correct_options: list[str] = Form(...),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "instructor", "admin")
    raw_options = [option_1, option_2, option_3, option_4]
    correct_set = set(correct_options)
    options = []
    for idx, text in enumerate(raw_options, start=1):
        clean_text = text.strip()
        if clean_text:
            options.append(
                {
                    "option_text": clean_text,
                    "is_correct": str(idx) in correct_set,
                    "position": len(options) + 1,
                }
            )

    try:
        await api.post_json(
            f"/api/v1/quizzes/{quiz_id}/questions",
            token=token,
            json={
                "question_text": question_text.strip(),
                "question_type": question_type,
                "points": points,
                "options": options,
            },
        )
    except BackendAPIError as exc:
        if exc.status_code == 401:
            raise
        quiz = await api.get_json(f"/api/v1/quizzes/{quiz_id}", token=token)
        submissions = await api.get_json(f"/api/v1/quizzes/{quiz_id}/submissions", token=token)
        return get_templates(request).TemplateResponse(
            request=request,
            name="pages/studio_quiz_edit.html",
            context={
                "user": user,
                "course_id": course_id,
                "quiz": quiz,
                "submissions": submissions if isinstance(submissions, list) else [],
                "error": exc.message,
            },
            status_code=exc.status_code,
        )

    return RedirectResponse(
        url=f"/studio/courses/{course_id}/quizzes/{quiz_id}",
        status_code=303,
    )


@router.post("/courses/{course_id}/quizzes/{quiz_id}/questions/{question_id}/delete")
async def studio_delete_question(
    course_id: int,
    quiz_id: int,
    question_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_roles(request, api, "instructor", "admin")
    await api.delete(f"/api/v1/quizzes/questions/{question_id}", token=token)
    return RedirectResponse(
        url=f"/studio/courses/{course_id}/quizzes/{quiz_id}",
        status_code=303,
    )


@router.get("/courses/{course_id}/roster")
async def studio_course_roster(
    course_id: int,
    request: Request,
    page: int = Query(default=1, ge=1),
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_roles(request, api, "instructor", "admin")
    course = await api.get_json(f"/api/v1/courses/{course_id}", token=token)
    roster = await api.get_json(
        f"/api/v1/courses/{course_id}/roster",
        token=token,
        params={"page": page, "per_page": 20},
    )
    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/studio_roster.html",
        context={
            "user": user,
            "course": course,
            "roster": roster.get("items", []),
            "meta": roster.get("meta"),
            "base_url": f"/studio/courses/{course_id}/roster",
        },
    )
