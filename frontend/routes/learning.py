from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from api_client import (
    APIClient,
    BackendAPIError,
    get_api_client,
    get_templates,
    is_htmx_request,
    require_current_user,
)

router = APIRouter(prefix="/learn", tags=["learning"])


def _flatten_lessons(course: dict[str, Any]) -> list[dict[str, Any]]:
    lessons: list[dict[str, Any]] = []
    for module in course.get("modules", []):
        for lesson in module.get("lessons", []):
            lessons.append(lesson)
    return lessons


@router.get("/courses/{course_id}")
async def learn_course_entry(
    course_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_current_user(request, api)
    course = await api.get_json(f"/api/v1/courses/{course_id}", token=token)
    lessons = _flatten_lessons(course)
    if not lessons:
        return RedirectResponse(url=f"/courses/{course_id}", status_code=303)

    completed_ids: set[int] = set()
    try:
        progress = await api.get_json(f"/api/v1/courses/{course_id}/progress", token=token)
        completed_ids = set(progress.get("completed_lesson_ids", []))
    except BackendAPIError:
        completed_ids = set()

    target_lesson = next((l for l in lessons if l["id"] not in completed_ids), lessons[0])
    return RedirectResponse(
        url=f"/learn/courses/{course_id}/lessons/{target_lesson['id']}",
        status_code=303,
    )


@router.get("/courses/{course_id}/lessons/{lesson_id}")
async def lesson_player_page(
    course_id: int,
    lesson_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_current_user(request, api)
    course = await api.get_json(f"/api/v1/courses/{course_id}", token=token)
    lesson = await api.get_json(f"/api/v1/lessons/{lesson_id}", token=token)

    try:
        progress = await api.get_json(f"/api/v1/courses/{course_id}/progress", token=token)
    except BackendAPIError:
        progress = {
            "course_id": course_id,
            "total_lessons": 0,
            "completed_lessons": 0,
            "completion_percentage": 0.0,
            "completed_lesson_ids": [],
        }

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

    flat_lessons = _flatten_lessons(course)
    prev_lesson = None
    next_lesson = None
    for idx, item in enumerate(flat_lessons):
        if item["id"] == lesson_id:
            if idx > 0:
                prev_lesson = flat_lessons[idx - 1]
            if idx + 1 < len(flat_lessons):
                next_lesson = flat_lessons[idx + 1]
            break

    completed_ids = set(progress.get("completed_lesson_ids", []))
    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/lesson_player.html",
        context={
            "user": user,
            "course": course,
            "lesson": lesson,
            "progress": progress,
            "completed_ids": completed_ids,
            "is_completed": lesson_id in completed_ids,
            "module_quizzes": module_quizzes,
            "prev_lesson": prev_lesson,
            "next_lesson": next_lesson,
        },
    )


@router.post("/courses/{course_id}/lessons/{lesson_id}/complete")
async def complete_lesson(
    course_id: int,
    lesson_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_current_user(request, api)
    result = await api.post_json(f"/api/v1/lessons/{lesson_id}/complete", token=token)
    progress = result.get("course_progress", {})

    if is_htmx_request(request):
        templates = get_templates(request)
        return templates.TemplateResponse(
            request=request,
            name="partials/lesson_completion_control.html",
            context={
                "course_id": course_id,
                "lesson_id": lesson_id,
                "is_completed": True,
                "progress": progress,
            },
        )
    return RedirectResponse(
        url=f"/learn/courses/{course_id}/lessons/{lesson_id}",
        status_code=303,
    )


@router.post("/courses/{course_id}/lessons/{lesson_id}/uncomplete")
async def uncomplete_lesson(
    course_id: int,
    lesson_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    _, token = await require_current_user(request, api)
    await api.delete(f"/api/v1/lessons/{lesson_id}/complete", token=token)
    progress = await api.get_json(f"/api/v1/courses/{course_id}/progress", token=token)

    if is_htmx_request(request):
        templates = get_templates(request)
        return templates.TemplateResponse(
            request=request,
            name="partials/lesson_completion_control.html",
            context={
                "course_id": course_id,
                "lesson_id": lesson_id,
                "is_completed": False,
                "progress": progress,
            },
        )
    return RedirectResponse(
        url=f"/learn/courses/{course_id}/lessons/{lesson_id}",
        status_code=303,
    )
