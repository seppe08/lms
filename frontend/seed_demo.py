"""Idempotent demo data seeder for the LMS database.

Run from backend/ using backend's virtualenv so it reads backend/.env:
    cd /home/sahil/Projects/lms/backend && .venv/bin/python ../frontend/seed_demo.py
"""

import asyncio
import sys
from pathlib import Path

# Ensure backend/ is on sys.path when invoked from backend/
BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models.certificate import Certificate  # noqa: E402
from app.models.course import Course, Lesson, Module  # noqa: E402
from app.models.enrollment import Enrollment, LessonProgress  # noqa: E402
from app.models.enums import (  # noqa: E402
    CourseStatus,
    EnrollmentStatus,
    LessonContentType,
    UserRole,
)
from app.models.quiz import (  # noqa: E402
    QuestionOption,
    Quiz,
    QuizAnswer,
    QuizQuestion,
    QuizSubmission,
)
from app.models.review import Review  # noqa: E402
from app.models.user import User  # noqa: E402

DEMO_PASSWORD = "Password123!"


async def get_or_create_user(
    session,
    *,
    email: str,
    full_name: str,
    role: UserRole,
    is_active: bool = True,
) -> User:
    existing = await session.scalar(select(User).where(User.email == email))
    if existing:
        return existing
    user = User(
        email=email,
        full_name=full_name,
        hashed_password=hash_password(DEMO_PASSWORD),
        role=role.value,
        is_active=is_active,
    )
    session.add(user)
    await session.flush()
    return user


async def get_or_create_course(
    session,
    *,
    slug: str,
    title: str,
    description: str,
    instructor_id: int,
    status: CourseStatus,
) -> tuple[Course, bool]:
    existing = await session.scalar(select(Course).where(Course.slug == slug))
    if existing:
        return existing, False
    course = Course(
        slug=slug,
        title=title,
        description=description,
        instructor_id=instructor_id,
        status=status.value,
    )
    session.add(course)
    await session.flush()
    return course, True


async def seed() -> None:
    async with SessionLocal() as session:
        # 1. Users
        await get_or_create_user(
            session,
            email="admin@lms.dev",
            full_name="Elena Vance",
            role=UserRole.ADMIN,
        )
        ada = await get_or_create_user(
            session,
            email="ada@lms.dev",
            full_name="Dr. Ada Lovelace",
            role=UserRole.INSTRUCTOR,
        )
        linus = await get_or_create_user(
            session,
            email="linus@lms.dev",
            full_name="Linus Torvalds",
            role=UserRole.INSTRUCTOR,
        )
        alex = await get_or_create_user(
            session,
            email="student@lms.dev",
            full_name="Alex Rivera",
            role=UserRole.STUDENT,
        )
        maya = await get_or_create_user(
            session,
            email="maya@lms.dev",
            full_name="Maya Lin",
            role=UserRole.STUDENT,
        )
        sam = await get_or_create_user(
            session,
            email="sam@lms.dev",
            full_name="Samir Patel",
            role=UserRole.STUDENT,
        )
        await get_or_create_user(
            session,
            email="inactive@lms.dev",
            full_name="Jordan Inactive",
            role=UserRole.STUDENT,
            is_active=False,
        )

        # 2. Course 1: FastAPI & Async Python Engineering
        c1, c1_new = await get_or_create_course(
            session,
            slug="fastapi-async-python",
            title="FastAPI & Async Python Engineering",
            description=(
                "Master production-grade REST APIs with FastAPI, SQLAlchemy 2.0 async, "
                "JWT authentication, and clean service-layer architecture."
            ),
            instructor_id=ada.id,
            status=CourseStatus.PUBLISHED,
        )
        c1_lessons: list[Lesson] = []
        if c1_new:
            m1 = Module(course_id=c1.id, title="Async Foundations & Project Setup", position=1)
            m2 = Module(course_id=c1.id, title="Data Modeling & Migrations", position=2)
            m3 = Module(course_id=c1.id, title="Auth, Security & Testing", position=3)
            session.add_all([m1, m2, m3])
            await session.flush()

            c1_lessons = [
                Lesson(
                    module_id=m1.id,
                    title="Why Asyncio Matters for I/O-Bound APIs",
                    content_type=LessonContentType.TEXT.value,
                    content=(
                        "Asynchronous I/O lets a single worker handle thousands of concurrent "
                        "database and HTTP calls without blocking the event loop.\n\n"
                        "Key takeaways:\n"
                        "1. Never run CPU-bound loops on the event loop.\n"
                        "2. Always use async drivers (asyncpg, httpx.AsyncClient)."
                    ),
                    position=1,
                    duration_minutes=12,
                ),
                Lesson(
                    module_id=m1.id,
                    title="FastAPI Dependency Injection Walkthrough",
                    content_type=LessonContentType.VIDEO.value,
                    content_url="https://fastapi.tiangolo.com/tutorial/dependencies/",
                    content="Watch the walkthrough and inspect how Depends() caches per-request.",
                    position=2,
                    duration_minutes=18,
                ),
                Lesson(
                    module_id=m1.id,
                    title="Official Pydantic v2 Validation Docs",
                    content_type=LessonContentType.LINK.value,
                    content_url="https://docs.pydantic.dev/latest/",
                    content="Reference guide for field validators and model_validator.",
                    position=3,
                    duration_minutes=10,
                ),
                Lesson(
                    module_id=m2.id,
                    title="SQLAlchemy 2.0 Mapped Columns & Relationships",
                    content_type=LessonContentType.TEXT.value,
                    content=(
                        "Use Mapped[T] and mapped_column() for full static type safety with mypy "
                        "and clean eager loading via selectinload()."
                    ),
                    position=1,
                    duration_minutes=20,
                ),
                Lesson(
                    module_id=m2.id,
                    title="Zero-Downtime Alembic Migrations",
                    content_type=LessonContentType.TEXT.value,
                    content=(
                        "Always review autogenerated migrations before applying them in production. "
                        "Use expand-and-contract patterns for column renames."
                    ),
                    position=2,
                    duration_minutes=15,
                ),
                Lesson(
                    module_id=m3.id,
                    title="JWT Access & Refresh Token Rotation",
                    content_type=LessonContentType.TEXT.value,
                    content=(
                        "Keep access tokens short-lived (15m) and store refresh tokens securely. "
                        "Revoke refresh tokens on logout to prevent replay attacks."
                    ),
                    position=1,
                    duration_minutes=16,
                ),
                Lesson(
                    module_id=m3.id,
                    title="Role-Based & Ownership Authorization",
                    content_type=LessonContentType.TEXT.value,
                    content=(
                        "Combine role checks (student, instructor, admin) with resource ownership "
                        "checks inside the service layer."
                    ),
                    position=2,
                    duration_minutes=14,
                ),
                Lesson(
                    module_id=m3.id,
                    title="Integration Testing with httpx.AsyncClient",
                    content_type=LessonContentType.LINK.value,
                    content_url="https://www.python-httpx.org/async/",
                    content="Write fast, isolated async integration tests against your FastAPI app.",
                    position=3,
                    duration_minutes=15,
                ),
            ]
            session.add_all(c1_lessons)
            await session.flush()

            quiz1 = Quiz(
                module_id=m1.id,
                title="Async & FastAPI Checkpoint",
                description="Verify your understanding of asyncio and FastAPI dependencies.",
                passing_score=70,
                max_attempts=3,
                position=1,
                is_published=True,
            )
            session.add(quiz1)
            await session.flush()

            q1 = QuizQuestion(
                quiz_id=quiz1.id,
                question_text="Which HTTP client is designed for async requests in Python?",
                question_type="multiple_choice",
                points=2,
                position=1,
            )
            q2 = QuizQuestion(
                quiz_id=quiz1.id,
                question_text="Blocking calls like time.sleep() should be avoided in async routes.",
                question_type="true_false",
                points=1,
                position=2,
            )
            q3 = QuizQuestion(
                quiz_id=quiz1.id,
                question_text="Select all valid benefits of FastAPI Depends():",
                question_type="multi_select",
                points=2,
                position=3,
            )
            session.add_all([q1, q2, q3])
            await session.flush()

            o1_a = QuestionOption(question_id=q1.id, option_text="httpx.AsyncClient", is_correct=True, position=1)
            o1_b = QuestionOption(question_id=q1.id, option_text="urllib.request", is_correct=False, position=2)
            o1_c = QuestionOption(question_id=q1.id, option_text="requests.Session", is_correct=False, position=3)

            o2_a = QuestionOption(question_id=q2.id, option_text="True", is_correct=True, position=1)
            o2_b = QuestionOption(question_id=q2.id, option_text="False", is_correct=False, position=2)

            o3_a = QuestionOption(question_id=q3.id, option_text="Automatic OpenAPI documentation", is_correct=True, position=1)
            o3_b = QuestionOption(question_id=q3.id, option_text="Reusable auth & DB session injection", is_correct=True, position=2)
            o3_c = QuestionOption(question_id=q3.id, option_text="Compiles Python to C++", is_correct=False, position=3)
            session.add_all([o1_a, o1_b, o1_c, o2_a, o2_b, o3_a, o3_b, o3_c])
            await session.flush()

            # Enroll Alex, Maya, Sam in Course 1
            session.add_all([
                Enrollment(user_id=alex.id, course_id=c1.id, status=EnrollmentStatus.ACTIVE.value),
                Enrollment(user_id=maya.id, course_id=c1.id, status=EnrollmentStatus.ACTIVE.value),
                Enrollment(user_id=sam.id, course_id=c1.id, status=EnrollmentStatus.ACTIVE.value),
            ])
            # Alex completed 4/8 lessons
            for lesson in c1_lessons[:4]:
                session.add(LessonProgress(user_id=alex.id, lesson_id=lesson.id))
            # Maya completed 6/8 lessons
            for lesson in c1_lessons[:6]:
                session.add(LessonProgress(user_id=maya.id, lesson_id=lesson.id))

            # Reviews for Course 1
            session.add_all([
                Review(
                    course_id=c1.id,
                    user_id=maya.id,
                    rating=5,
                    comment="Crystal clear explanations of SQLAlchemy 2.0 and JWT rotation!",
                ),
                Review(
                    course_id=c1.id,
                    user_id=sam.id,
                    rating=4,
                    comment="Great hands-on examples. Would love even more testing patterns.",
                ),
            ])

            # Quiz submission for Alex
            sub1 = QuizSubmission(
                quiz_id=quiz1.id,
                user_id=alex.id,
                score=100.0,
                points_scored=5,
                total_points=5,
                passed=True,
                attempt_number=1,
            )
            session.add(sub1)
            await session.flush()
            session.add_all([
                QuizAnswer(submission_id=sub1.id, question_id=q1.id, selected_option_ids=[o1_a.id], is_correct=True, points_awarded=2),
                QuizAnswer(submission_id=sub1.id, question_id=q2.id, selected_option_ids=[o2_a.id], is_correct=True, points_awarded=1),
                QuizAnswer(submission_id=sub1.id, question_id=q3.id, selected_option_ids=[o3_a.id, o3_b.id], is_correct=True, points_awarded=2),
            ])

        # 3. Course 2: Modern HTMX & Hypermedia Systems (100% completed by Alex + Certificate)
        c2, c2_new = await get_or_create_course(
            session,
            slug="modern-htmx-hypermedia",
            title="Modern HTMX & Hypermedia Systems",
            description=(
                "Build fast, interactive web applications using server-rendered HTML, "
                "HTMX partial swaps, and DaisyUI without heavy frontend build pipelines."
            ),
            instructor_id=ada.id,
            status=CourseStatus.PUBLISHED,
        )
        if c2_new:
            m_htmx1 = Module(course_id=c2.id, title="Hypermedia Fundamentals", position=1)
            m_htmx2 = Module(course_id=c2.id, title="Partial Swaps & BFF Patterns", position=2)
            session.add_all([m_htmx1, m_htmx2])
            await session.flush()

            c2_lessons = [
                Lesson(
                    module_id=m_htmx1.id,
                    title="HATEOAS & Hypermedia Controls",
                    content_type=LessonContentType.TEXT.value,
                    content="HTML is already a hypermedia format. HTMX extends it so any element can issue HTTP requests.",
                    position=1,
                    duration_minutes=10,
                ),
                Lesson(
                    module_id=m_htmx1.id,
                    title="hx-get, hx-post, and hx-swap",
                    content_type=LessonContentType.LINK.value,
                    content_url="https://htmx.org/docs/",
                    content="Explore HTMX targeting and swapping strategies.",
                    position=2,
                    duration_minutes=12,
                ),
                Lesson(
                    module_id=m_htmx2.id,
                    title="Backend-for-Frontend (BFF) Cookie Auth",
                    content_type=LessonContentType.TEXT.value,
                    content="Store JWTs in HttpOnly cookies on the BFF so browser JS never touches raw tokens.",
                    position=1,
                    duration_minutes=15,
                ),
                Lesson(
                    module_id=m_htmx2.id,
                    title="Handling 401 with HX-Redirect",
                    content_type=LessonContentType.TEXT.value,
                    content="Return HX-Redirect: /login on expired sessions so HTMX navigates cleanly.",
                    position=2,
                    duration_minutes=8,
                ),
            ]
            session.add_all(c2_lessons)
            await session.flush()

            session.add(Enrollment(user_id=alex.id, course_id=c2.id, status=EnrollmentStatus.ACTIVE.value))
            for lesson in c2_lessons:
                session.add(LessonProgress(user_id=alex.id, lesson_id=lesson.id))

            session.add(
                Certificate(
                    certificate_code="CERT-DEMO-HTMX-2026",
                    user_id=alex.id,
                    course_id=c2.id,
                )
            )
            session.add(
                Review(
                    course_id=c2.id,
                    user_id=alex.id,
                    rating=5,
                    comment="Zero-JS BFF architecture with HTMX feels so clean and productive!",
                )
            )

        # 4. Course 3: PostgreSQL Internals & Query Tuning
        c3, c3_new = await get_or_create_course(
            session,
            slug="postgresql-internals-tuning",
            title="PostgreSQL Internals & Query Tuning",
            description=(
                "Deep dive into MVCC, B-Tree & GIN indexes, EXPLAIN ANALYZE, "
                "and connection pooling for high-throughput backends."
            ),
            instructor_id=linus.id,
            status=CourseStatus.PUBLISHED,
        )
        if c3_new:
            m_pg1 = Module(course_id=c3.id, title="Storage, MVCC & Vacuum", position=1)
            m_pg2 = Module(course_id=c3.id, title="Indexing & Query Plans", position=2)
            session.add_all([m_pg1, m_pg2])
            await session.flush()

            c3_lessons = [
                Lesson(
                    module_id=m_pg1.id,
                    title="Tuples, Pages & MVCC Visibility",
                    content_type=LessonContentType.TEXT.value,
                    content="Every row update in PostgreSQL writes a new tuple version and marks the old one expired.",
                    position=1,
                    duration_minutes=18,
                ),
                Lesson(
                    module_id=m_pg1.id,
                    title="Autovacuum Tuning in Production",
                    content_type=LessonContentType.TEXT.value,
                    content="Prevent transaction ID wraparound and table bloat with per-table autovacuum thresholds.",
                    position=2,
                    duration_minutes=14,
                ),
                Lesson(
                    module_id=m_pg2.id,
                    title="Reading EXPLAIN (ANALYZE, BUFFERS)",
                    content_type=LessonContentType.LINK.value,
                    content_url="https://www.postgresql.org/docs/current/using-explain.html",
                    content="Spot sequential scans, bad row estimates, and sort spills.",
                    position=1,
                    duration_minutes=20,
                ),
            ]
            session.add_all(c3_lessons)
            await session.flush()

            session.add(Enrollment(user_id=alex.id, course_id=c3.id, status=EnrollmentStatus.ACTIVE.value))
            session.add(LessonProgress(user_id=alex.id, lesson_id=c3_lessons[0].id))

        # 5. Course 4: Docker & Kubernetes for Backend Devs (Published)
        c4, c4_new = await get_or_create_course(
            session,
            slug="docker-kubernetes-backend",
            title="Docker & Kubernetes for Backend Devs",
            description="Containerize Python services with multi-stage Dockerfiles, health checks, and rolling deployments.",
            instructor_id=linus.id,
            status=CourseStatus.PUBLISHED,
        )
        if c4_new:
            m_dk = Module(course_id=c4.id, title="Multi-Stage Containers", position=1)
            session.add(m_dk)
            await session.flush()
            session.add(
                Lesson(
                    module_id=m_dk.id,
                    title="Minimal uv-based Python Dockerfiles",
                    content_type=LessonContentType.TEXT.value,
                    content="Use uv sync --frozen --no-dev in a multi-stage build for tiny, reproducible images.",
                    position=1,
                    duration_minutes=12,
                )
            )

        # 6. Course 5: Distributed Systems & Consensus (Draft)
        c5, c5_new = await get_or_create_course(
            session,
            slug="distributed-systems-consensus",
            title="Distributed Systems & Consensus",
            description="Understand Raft, Paxos, vector clocks, and idempotent retries.",
            instructor_id=ada.id,
            status=CourseStatus.DRAFT,
        )
        if c5_new:
            m_ds = Module(course_id=c5.id, title="Consensus Algorithms", position=1)
            session.add(m_ds)
            await session.flush()
            session.add(
                Lesson(
                    module_id=m_ds.id,
                    title="Leader Election in Raft",
                    content_type=LessonContentType.TEXT.value,
                    content="Draft notes on randomized election timeouts and split votes.",
                    position=1,
                    duration_minutes=20,
                )
            )

        # 7. Course 6: Legacy Python 2 Migration Guide (Archived)
        await get_or_create_course(
            session,
            slug="legacy-python2-migration",
            title="Legacy Python 2 Migration Guide",
            description="Archived reference for migrating Python 2.7 codebases.",
            instructor_id=linus.id,
            status=CourseStatus.ARCHIVED,
        )

        await session.commit()
        print("Demo data seeded successfully!")


if __name__ == "__main__":
    asyncio.run(seed())
