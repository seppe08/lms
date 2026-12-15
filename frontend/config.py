from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Configuration for the LMS Backend-for-Frontend (BFF) service."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    FRONTEND_PORT: int = 8001
    API_BASE_URL: str = "http://localhost:8000"
    APP_NAME: str = "LMS Portal"
    ACCESS_TOKEN_COOKIE_NAME: str = "lms_access_token"
    REFRESH_TOKEN_COOKIE_NAME: str = "lms_refresh_token"
    COOKIE_SECURE: bool = False
    HTTP_TIMEOUT_SECONDS: float = 10.0


settings = Settings()
