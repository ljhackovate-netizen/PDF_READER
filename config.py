"""
Application configuration — loads .env via pydantic-settings.
"""
from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    """All tuneable knobs for the PDF-to-Website pipeline."""

    # ── API Keys ──────────────────────────────────────────────
    GEMINI_API_KEY: str = ""
    TOGETHER_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    DEEPINFRA_API_KEY: str = ""

    # ── Model names ───────────────────────────────────────────
    GEMINI_PRIMARY_MODEL: str = "gemini-2.5-flash"
    GEMINI_FALLBACK_MODEL: str = "gemini-2.5-flash"
    GLM_PRIMARY_MODEL: str = "zai-org/GLM-5"
    GLM_FALLBACK_MODEL: str = "zai-org/GLM-4.7"
    GROQ_FALLBACK_MODEL: str = "llama-3.3-70b-versatile"
    TOGETHER_FALLBACK_MODEL: str = "minimax/minimax-01"
    OPENROUTER_FALLBACK_MODEL: str = "google/gemini-2.5-flash"

    # ── Pipeline thresholds ───────────────────────────────────
    GROQ_MAX_TOKENS: int = 8000
    MIN_CONFIDENCE_SCORE: float = 0.5
    MIN_IMAGE_MATCH_SCORE: float = 0.25
    PDF_RENDER_DPI: int = 150
    MAX_PDF_PAGES_TO_SCAN: int = 10
    MAX_PDF_SIZE_MB: int = 200

    # ── Paths (resolved relative to project root) ────────────
    PROJECT_ROOT: Path = Path(__file__).resolve().parent
    ASSETS_DIR: Path = PROJECT_ROOT.parent / "assets"
    OUTPUT_DIR: Path = PROJECT_ROOT / "output"
    TEMP_DIR: Path = PROJECT_ROOT / "temp"
    FRONTEND_DIR: Path = PROJECT_ROOT / "frontend"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    def ensure_dirs(self) -> None:
        """Create working directories if they don't exist."""
        for d in (self.ASSETS_DIR, self.OUTPUT_DIR, self.TEMP_DIR):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
