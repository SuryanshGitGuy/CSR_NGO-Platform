from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_UPLOADS_DIR = BACKEND_DIR / "uploads"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = "CSRseVikaas API"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"

    DATABASE_URL: str = (
        "postgresql+psycopg://csrsevikaas:csrsevikaas_dev_pass@localhost:5432/csrsevikaas"
    )

    JWT_SECRET_KEY: str = "dev-change-this-in-production-csrsevikaas-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    STORAGE_LOCAL_DIR: str = str(DEFAULT_UPLOADS_DIR)

    S3_BUCKET_NAME: str = ""
    S3_REGION: str = "ap-south-1"
    S3_ENDPOINT_URL: str | None = None
    S3_ACCESS_KEY_ID: str | None = None
    S3_SECRET_ACCESS_KEY: str | None = None

    # AI Certificate Extraction (Build 2A)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    AI_EXTRACTION_MODE: Literal["auto", "gemini", "mock"] = "auto"

    # Evidence Integrity / dHash Duplicate Detection (Build 2B)
    DHASH_EXACT_THRESHOLD: int = 0
    DHASH_NEAR_THRESHOLD: int = 8

    # Review Anomaly Flagging (Build 2C)
    ANOMALY_TEXT_SIMILARITY_THRESHOLD: float = 0.85
    ANOMALY_SCORE_DEVIATION_THRESHOLD: float = 25.0
    ANOMALY_BURST_HOURS: int = 24
    ANOMALY_BURST_COUNT: int = 3

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
