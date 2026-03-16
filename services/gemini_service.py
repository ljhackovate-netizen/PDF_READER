"""
Gemini API wrapper — vision scanning + text synthesis.
Uses google-generativeai SDK with automatic fallback.
"""
from __future__ import annotations

import json
import asyncio
import base64
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted
from loguru import logger
from openai import AsyncOpenAI

from config import settings


# ── Configure SDK on import ──────────────────────────────────────────────

genai.configure(api_key=settings.GEMINI_API_KEY)


class GeminiService:
    """Thin async-friendly wrapper around Gemini Vision & text models."""

    def __init__(self) -> None:
        self.primary_model = settings.GEMINI_PRIMARY_MODEL
        self.fallback_model = settings.GEMINI_FALLBACK_MODEL

    # ── Vision: scan a single page image ─────────────────────

    async def scan_page_image(self, image_bytes: bytes, prompt: str) -> str:
        """Send an image + prompt to Gemini Vision; return raw text response."""
        for model_name in (self.primary_model, self.fallback_model):
            for attempt in range(2):
                try:
                    logger.info("Gemini scan_page_image → {} (attempt {})", model_name, attempt + 1)
                    model = genai.GenerativeModel(model_name)
                    image_part = {"mime_type": "image/png", "data": image_bytes}
                    response = model.generate_content([prompt, image_part])
                    text = response.text.strip()
                    logger.debug("Gemini response length: {} chars", len(text))
                    return text
                except Exception as exc:
                    if isinstance(exc, ResourceExhausted) or "429" in str(exc):
                        logger.warning("Gemini 429 Rate limit hit. Falling back to OpenRouter INSTANTLY...")
                        break # Exit loops to trigger OpenRouter
                    logger.warning(
                        "Gemini {} failed ({}): {}", model_name, type(exc).__name__, exc
                    )
                    break
        
        # Fallback to OpenRouter Gemini if native API fails completely
        return await self._fallback_openrouter_vision(image_bytes, prompt)

    # ── Text: synthesise full-PDF description ────────────────

    async def describe_full_pdf(self, page_descriptions: list[str]) -> str:
        """Aggregate individual page JSONs into one holistic site blueprint."""
        aggregation_prompt = (
            "You are a senior front-end architect. You are given JSON descriptions "
            "of individual pages from a website template PDF.\n\n"
            "Synthesize them into ONE comprehensive WebsiteBlueprint JSON with these keys:\n"
            "{\n"
            '  "primary_page": <int, index of the most complex/main page>,\n'
            '  "color_palette": {"primary","secondary","accent","background","text"},\n'
            '  "typography": {"heading_font","body_font","sizes":{}},\n'
            '  "layout_grid": {"columns","max_width","padding"},\n'
            '  "navigation": {"items":[],"style","position"},\n'
            '  "footer": {"content","links":[],"style"},\n'
            '  "component_hierarchy": ["navbar","hero","features",...],\n'
            '  "image_slots": {"img_001":{"description","position","size_estimate","purpose"},...},\n'
            '  "css_variables": {"--color-primary":"#hex",...},\n'
            '  "google_fonts_imports": ["https://fonts.googleapis.com/css2?family=..."]\n'
            "}\n\n"
            "Deduplicate repeated nav/footer across pages. "
            "Be extremely precise about hex colors, font families, and spacing.\n\n"
            "PAGE DESCRIPTIONS:\n"
        )
        for i, desc in enumerate(page_descriptions):
            aggregation_prompt += f"\n--- Page {i + 1} ---\n{desc}\n"

        aggregation_prompt += "\nReturn ONLY the JSON object, no markdown fences."

        for model_name in (self.primary_model, self.fallback_model):
            for attempt in range(2):
                try:
                    logger.info("Gemini describe_full_pdf → {} (attempt {})", model_name, attempt + 1)
                    model = genai.GenerativeModel(model_name)
                    response = model.generate_content(aggregation_prompt)
                    text = response.text.strip()
                    logger.debug("Gemini blueprint response length: {} chars", len(text))
                    return text
                except Exception as exc:
                    if isinstance(exc, ResourceExhausted) or "429" in str(exc):
                        logger.warning("Gemini 429 Rate limit hit. Falling back to OpenRouter INSTANTLY...")
                        break # Exit loops to trigger OpenRouter
                    logger.warning(
                        "Gemini {} failed ({}): {}", model_name, type(exc).__name__, exc
                    )
                    break
                    
        # Fallback to OpenRouter Gemini if native API fails completely
        return await self._fallback_openrouter_text(aggregation_prompt)

    # ── OpenRouter Fallbacks ─────────────────────────────────

    async def _fallback_openrouter_vision(self, image_bytes: bytes, prompt: str) -> str:
        logger.warning("Falling back to OpenRouter google/gemini-2.5-flash for vision...")
        try:
            client = AsyncOpenAI(
                api_key=settings.OPENROUTER_API_KEY,
                base_url="https://openrouter.ai/api/v1",
                default_headers={
                    "HTTP-Referer": "https://localhost:8000",
                    "X-Title": "PDF-to-Website-Builder",
                }
            )
            base64_image = base64.b64encode(image_bytes).decode('utf-8')
            
            response = await client.chat.completions.create(
                model="google/gemini-2.5-flash",
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ],
                max_tokens=8000
            )
            text = response.choices[0].message.content.strip()
            logger.debug("OpenRouter Gemini response length: {} chars", len(text))
            return text
        except Exception as exc:
            logger.error("OpenRouter Gemini vision fallback failed: {}", exc)
            return ""

    async def _fallback_openrouter_text(self, prompt: str) -> str:
        logger.warning("Falling back to OpenRouter google/gemini-2.5-flash for text...")
        try:
            client = AsyncOpenAI(
                api_key=settings.OPENROUTER_API_KEY,
                base_url="https://openrouter.ai/api/v1",
                default_headers={
                    "HTTP-Referer": "https://localhost:8000",
                    "X-Title": "PDF-to-Website-Builder",
                }
            )
            response = await client.chat.completions.create(
                model="google/gemini-2.5-flash",
                messages=[
                    {"role": "user", "content": prompt}
                ],
                max_tokens=12000
            )
            text = response.choices[0].message.content.strip()
            logger.debug("OpenRouter Gemini text response length: {} chars", len(text))
            return text
        except Exception as exc:
            logger.error("OpenRouter Gemini text fallback failed: {}", exc)
            return ""

    # ── Confidence scoring (optional step 7) ─────────────────

    async def score_similarity(
        self, original_image_bytes: bytes, generated_screenshot_bytes: bytes
    ) -> float:
        """Ask Gemini to compare original vs generated and return 0-100 score."""
        prompt = (
            "Compare these two images. The first is the original PDF template design. "
            "The second is a generated website screenshot. "
            "Return ONLY a single integer 0-100 representing visual similarity."
        )
        try:
            model = genai.GenerativeModel(self.primary_model)
            parts = [
                prompt,
                {"mime_type": "image/png", "data": original_image_bytes},
                {"mime_type": "image/png", "data": generated_screenshot_bytes},
            ]
            response = model.generate_content(parts)
            score = int("".join(c for c in response.text if c.isdigit())[:3])
            return min(max(score, 0), 100)
        except Exception as exc:
            logger.error("Gemini similarity scoring failed: {}", exc)
            return 0.0
