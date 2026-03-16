"""
Minimax code generation service via Together.ai.
Secondary fallback after Groq.
"""
from __future__ import annotations

import json
from openai import AsyncOpenAI
from loguru import logger

from config import settings


class MinimaxService:
    """Fallback HTML/CSS/JS generator using Together's Minimax API."""

    def __init__(self) -> None:
        self.client = AsyncOpenAI(
            api_key=settings.TOGETHER_API_KEY,
            base_url="https://api.together.xyz/v1",
        )
        self.model = settings.TOGETHER_FALLBACK_MODEL

    async def generate_html_css_js(
        self, layout_json: dict, assets_map: dict
    ) -> dict:
        """
        Returns {"html": str, "css": str, "js": str, "confidence_score": float}.
        """
        from services.glm_service import GLMService  # reuse prompt builders
        system_prompt = GLMService._build_system_prompt()
        user_prompt = GLMService._build_user_prompt(layout_json, assets_map)

        try:
            logger.info("MinimaxService generate → {}", self.model)
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=16000,
            )
            raw = response.choices[0].message.content.strip()
            result = GLMService._parse_response(raw)
            if result:
                result["_model_used"] = self.model
                logger.info(
                    "Minimax generation OK — confidence {:.2f}", result["confidence_score"]
                )
                return result
            logger.error("Minimax returned unparseable response")
        except Exception as exc:
            logger.error("Minimax {} error ({}): {}", self.model, type(exc).__name__, exc)
            raise

        return {"html": "", "css": "", "js": "", "confidence_score": 0.0, "_model_used": self.model}
