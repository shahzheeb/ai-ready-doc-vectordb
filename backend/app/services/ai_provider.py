from app.core.config import settings
from app.services.ai_base import BaseAIService
from app.services.bedrock_service import bedrock_service
from app.services.gemini_service import gemini_service


def get_ai_service() -> BaseAIService:
    """Return the active AI provider service configured via AI_PROVIDER."""
    if settings.ai_provider == "gemini":
        return gemini_service
    return bedrock_service
