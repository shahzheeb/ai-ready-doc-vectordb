from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_PATH = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or root .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", str(ROOT_ENV_PATH)),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/intelligent_doc_vector"
    )

    # AI Provider ("gemini" or "bedrock")
    ai_provider: Literal["gemini", "bedrock"] = "gemini"
    embedding_dimensions: int = 1024
    max_output_tokens: int = 2048

    # Google Gemini / AI Studio
    gemini_api_key: str = ""
    gemini_embedding_model_id: str = "gemini-embedding-001"
    gemini_chat_model_id: str = "gemini-3.5-flash-lite"

    # AWS
    aws_region: str = "us-east-1"
    aws_profile: str = ""
    s3_region: str = ""
    s3_bucket_name: str = ""
    s3_key_prefix: str = "documents/"
    s3_sse_algorithm: str = "AES256"

    # Amazon Bedrock
    bedrock_embedding_model_id: str = "amazon.titan-embed-text-v2:0"
    bedrock_embedding_dimensions: int = 1024
    bedrock_chat_model_id: str = "us.anthropic.claude-sonnet-4-6"
    bedrock_max_tokens: int = 2048

    # App Behavior
    cors_origins: str = "http://localhost:3000"
    max_upload_size_mb: int = 50
    chunk_size: int = 900
    chunk_overlap: int = 150
    embedding_concurrency: int = 6

    @field_validator("embedding_dimensions", "bedrock_embedding_dimensions")
    @classmethod
    def validate_embedding_dimensions(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("Embedding dimensions must be positive")
        return value

    @field_validator("chunk_overlap")
    @classmethod
    def validate_chunk_overlap(cls, value: int, info) -> int:
        chunk_size = info.data.get("chunk_size", 900)
        if value < 0 or value >= chunk_size:
            raise ValueError("CHUNK_OVERLAP must be >= 0 and smaller than CHUNK_SIZE")
        return value

    @property
    def active_embedding_model(self) -> str:
        if self.ai_provider == "gemini":
            return self.gemini_embedding_model_id
        return self.bedrock_embedding_model_id

    @property
    def active_chat_model(self) -> str:
        if self.ai_provider == "gemini":
            return self.gemini_chat_model_id
        return self.bedrock_chat_model_id

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def effective_s3_region(self) -> str:
        return self.s3_region.strip() or self.aws_region

    @property
    def normalized_s3_prefix(self) -> str:
        prefix = self.s3_key_prefix.strip("/")
        return f"{prefix}/" if prefix else ""


settings = Settings()
