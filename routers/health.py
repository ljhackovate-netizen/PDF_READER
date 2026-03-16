"""
Health check router.
"""
from fastapi import APIRouter
from models.schemas import HealthCheck
from config import settings

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthCheck)
async def health():
    return HealthCheck(
        status="ok",
        gemini_key_set=bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY != "your_google_ai_studio_key"),
        together_key_set=bool(settings.TOGETHER_API_KEY and settings.TOGETHER_API_KEY != "your_together_ai_key"),
        groq_key_set=bool(settings.GROQ_API_KEY and settings.GROQ_API_KEY != "your_groq_key"),
    )
