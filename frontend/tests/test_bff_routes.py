import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import httpx
from fastapi.testclient import TestClient

from main import create_app


@contextmanager
def _make_client(handler: Callable[[httpx.Request], httpx.Response]) -> Iterator[TestClient]:
    app = create_app()
    with TestClient(app) as client:
        app.state.http_client = httpx.AsyncClient(
            base_url="http://backend.test",
            transport=httpx.MockTransport(handler),
        )
        yield client


def test_protected_route_redirects_to_login() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    with _make_client(handler) as client:
        resp = client.get("/profile", follow_redirects=False)
        assert resp.status_code == 303
        assert resp.headers["location"] == "/login"

        htmx_resp = client.get("/profile", headers={"HX-Request": "true"})
        assert htmx_resp.status_code == 200
        assert htmx_resp.headers["hx-redirect"] == "/login"


def test_login_sets_httponly_cookies() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/auth/login":
            return httpx.Response(
                200,
                json={"access_token": "acc-123", "refresh_token": "ref-456", "token_type": "bearer"},
            )
        return httpx.Response(404)

    with _make_client(handler) as client:
        resp = client.post(
            "/login",
            data={"email": "student@example.com", "password": "secret"},
            follow_redirects=False,
        )
        assert resp.status_code == 303
        assert resp.headers["location"] == "/"
        assert "lms_access_token=acc-123" in resp.headers["set-cookie"]
        assert "httponly" in resp.headers["set-cookie"].lower()


def test_public_courses_catalog_and_detail() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/courses":
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": 1,
                            "title": "FastAPI Mastery",
                            "slug": "fastapi-mastery",
                            "description": "Build modern APIs.",
                            "instructor_id": 2,
                            "instructor": {"id": 2, "email": "inst@example.com", "full_name": "Ada", "role": "instructor"},
                            "status": "published",
                            "created_at": "2026-01-01T00:00:00Z",
                            "updated_at": "2026-01-01T00:00:00Z",
                        }
                    ],
                    "meta": {"page": 1, "per_page": 12, "total": 1, "total_pages": 1, "has_next": False, "has_prev": False},
                },
            )
        if request.url.path == "/api/v1/courses/1":
            return httpx.Response(
                200,
                json={
                    "id": 1,
                    "title": "FastAPI Mastery",
                    "slug": "fastapi-mastery",
                    "description": "Build modern APIs.",
                    "instructor_id": 2,
                    "instructor": {"id": 2, "email": "inst@example.com", "full_name": "Ada", "role": "instructor"},
                    "status": "published",
                    "created_at": "2026-01-01T00:00:00Z",
                    "updated_at": "2026-01-01T00:00:00Z",
                    "modules": [],
                },
            )
        if request.url.path == "/api/v1/courses/1/reviews/summary":
            return httpx.Response(200, json={"average_rating": 4.5, "review_count": 2})
        if request.url.path == "/api/v1/courses/1/reviews":
            return httpx.Response(
                200,
                json={
                    "items": [],
                    "meta": {"page": 1, "per_page": 10, "total": 0, "total_pages": 0, "has_next": False, "has_prev": False},
                },
            )
        return httpx.Response(404)

    with _make_client(handler) as client:
        cat_resp = client.get("/courses")
        assert cat_resp.status_code == 200
        assert "FastAPI Mastery" in cat_resp.text

        detail_resp = client.get("/courses/1")
        assert detail_resp.status_code == 200
        assert "FastAPI Mastery" in detail_resp.text
        assert "4.5" in detail_resp.text


def test_role_gating_for_student_on_studio_and_admin() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/users/me":
            return httpx.Response(
                200,
                json={
                    "id": 10,
                    "email": "stud@example.com",
                    "full_name": "Student User",
                    "role": "student",
                    "is_active": True,
                    "created_at": "2026-01-01T00:00:00Z",
                    "updated_at": "2026-01-01T00:00:00Z",
                },
            )
        return httpx.Response(404)

    with _make_client(handler) as client:
        client.cookies.set("lms_access_token", "valid-student-token")
        studio_resp = client.get("/studio")
        assert studio_resp.status_code == 403
        assert "permission" in studio_resp.text.lower()

        admin_htmx = client.get("/admin/users", headers={"HX-Request": "true"})
        assert admin_htmx.status_code == 403
        assert 'role="alert"' in admin_htmx.text


def test_quiz_submission_formats_answers_and_renders_result() -> None:
    captured_payload: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/users/me":
            return httpx.Response(
                200,
                json={
                    "id": 10,
                    "email": "stud@example.com",
                    "full_name": "Student User",
                    "role": "student",
                    "is_active": True,
                    "created_at": "2026-01-01T00:00:00Z",
                    "updated_at": "2026-01-01T00:00:00Z",
                },
            )
        if request.url.path == "/api/v1/quizzes/5":
            return httpx.Response(
                200,
                json={
                    "id": 5,
                    "module_id": 1,
                    "title": "Python Basics",
                    "description": None,
                    "passing_score": 70,
                    "max_attempts": 3,
                    "position": 1,
                    "questions": [
                        {
                            "id": 101,
                            "quiz_id": 5,
                            "question_text": "2+2?",
                            "question_type": "multiple_choice",
                            "points": 1,
                            "position": 1,
                            "options": [
                                {"id": 1001, "option_text": "4", "position": 1},
                                {"id": 1002, "option_text": "5", "position": 2},
                            ],
                        }
                    ],
                },
            )
        if request.url.path == "/api/v1/quizzes/5/submit":
            nonlocal captured_payload
            captured_payload = json.loads(request.content.decode())
            return httpx.Response(
                201,
                json={
                    "id": 99,
                    "quiz_id": 5,
                    "user_id": 10,
                    "score": 100.0,
                    "points_scored": 1,
                    "total_points": 1,
                    "passed": True,
                    "attempt_number": 1,
                    "submitted_at": "2026-01-01T00:00:00Z",
                    "answers": [
                        {
                            "id": 1,
                            "question_id": 101,
                            "selected_option_ids": [1001],
                            "is_correct": True,
                            "points_awarded": 1,
                        }
                    ],
                },
            )
        return httpx.Response(404)

    with _make_client(handler) as client:
        client.cookies.set("lms_access_token", "valid-student-token")
        resp = client.post(
            "/quizzes/5/submit",
            data={"question_101": "1001"},
            headers={"HX-Request": "true"},
        )
        assert resp.status_code == 200
        assert "PASSED" in resp.text
        assert captured_payload == {
            "answers": [{"question_id": 101, "selected_option_ids": [1001]}]
        }


def test_token_refresh_on_401_updates_cookies() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/users/me":
            if request.headers.get("Authorization") == "Bearer expired-token":
                return httpx.Response(401, json={"detail": "Expired"})
            return httpx.Response(
                200,
                json={
                    "id": 10,
                    "email": "stud@example.com",
                    "full_name": "Refreshed User",
                    "role": "student",
                    "is_active": True,
                    "created_at": "2026-01-01T00:00:00Z",
                    "updated_at": "2026-01-01T00:00:00Z",
                },
            )
        if request.url.path == "/api/v1/auth/refresh":
            return httpx.Response(
                200,
                json={"access_token": "fresh-token", "refresh_token": "fresh-refresh", "token_type": "bearer"},
            )
        return httpx.Response(404)

    with _make_client(handler) as client:
        client.cookies.set("lms_access_token", "expired-token")
        client.cookies.set("lms_refresh_token", "valid-refresh")
        resp = client.get("/profile")
        assert resp.status_code == 200
        assert "Refreshed User" in resp.text
        assert "lms_access_token=fresh-token" in resp.headers["set-cookie"]


def test_certificate_verify_public_page() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/certificates/verify/CERT-ABC":
            return httpx.Response(
                200,
                json={
                    "certificate_code": "CERT-ABC",
                    "student_name": "Ada Lovelace",
                    "course_title": "Analytical Engines",
                    "course_slug": "analytical-engines",
                    "instructor_name": "Charles Babbage",
                    "issued_at": "2026-01-01T00:00:00Z",
                    "is_valid": True,
                },
            )
        return httpx.Response(404)

    with _make_client(handler) as client:
        resp = client.get("/certificates/verify/CERT-ABC")
        assert resp.status_code == 200
        assert "Ada Lovelace" in resp.text
        assert "Analytical Engines" in resp.text
