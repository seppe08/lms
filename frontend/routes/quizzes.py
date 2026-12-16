from fastapi import APIRouter, Depends, Request, Response

from api_client import (
    APIClient,
    BackendAPIError,
    get_api_client,
    get_templates,
    is_htmx_request,
    render_alert_partial,
    require_current_user,
)

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


@router.get("/{quiz_id}")
async def quiz_page(
    quiz_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_current_user(request, api)
    quiz = await api.get_json(f"/api/v1/quizzes/{quiz_id}", token=token)
    submissions = await api.get_json(f"/api/v1/quizzes/{quiz_id}/submissions", token=token)

    templates = get_templates(request)
    return templates.TemplateResponse(
        request=request,
        name="pages/quiz_take.html",
        context={
            "user": user,
            "quiz": quiz,
            "submissions": submissions if isinstance(submissions, list) else [],
            "submission": None,
            "error": None,
        },
    )


@router.post("/{quiz_id}/submit")
async def submit_quiz(
    quiz_id: int,
    request: Request,
    api: APIClient = Depends(get_api_client),
) -> Response:
    user, token = await require_current_user(request, api)
    templates = get_templates(request)
    quiz = await api.get_json(f"/api/v1/quizzes/{quiz_id}", token=token)
    form_data = await request.form()

    answers = []
    for question in quiz.get("questions", []):
        raw_values = form_data.getlist(f"question_{question['id']}")
        selected_ids = []
        for val in raw_values:
            try:
                selected_ids.append(int(str(val)))
            except ValueError:
                continue
        answers.append(
            {
                "question_id": question["id"],
                "selected_option_ids": selected_ids,
            }
        )

    try:
        submission = await api.post_json(
            f"/api/v1/quizzes/{quiz_id}/submit",
            token=token,
            json={"answers": answers},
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
        submissions = await api.get_json(f"/api/v1/quizzes/{quiz_id}/submissions", token=token)
        return templates.TemplateResponse(
            request=request,
            name="pages/quiz_take.html",
            context={
                "user": user,
                "quiz": quiz,
                "submissions": submissions if isinstance(submissions, list) else [],
                "submission": None,
                "error": exc.message,
            },
            status_code=exc.status_code,
        )

    if is_htmx_request(request):
        return templates.TemplateResponse(
            request=request,
            name="partials/quiz_result.html",
            context={"submission": submission, "quiz": quiz},
        )

    submissions = await api.get_json(f"/api/v1/quizzes/{quiz_id}/submissions", token=token)
    return templates.TemplateResponse(
        request=request,
        name="pages/quiz_take.html",
        context={
            "user": user,
            "quiz": quiz,
            "submissions": submissions if isinstance(submissions, list) else [],
            "submission": submission,
            "error": None,
        },
    )
