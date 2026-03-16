"""
GLM-5 code generation service via Together.ai (OpenAI-compatible endpoint).
PRIMARY model for HTML/CSS/JS generation.
"""
from __future__ import annotations
import json
import re
from openai import AsyncOpenAI
from loguru import logger
from config import settings


class GLMService:
    def __init__(self) -> None:
        self.client = AsyncOpenAI(
            api_key=settings.TOGETHER_API_KEY,
            base_url="https://api.together.xyz/v1",
        )
        self.primary_model = settings.GLM_PRIMARY_MODEL
        self.fallback_model = settings.GLM_FALLBACK_MODEL

    async def generate_html_css_js(self, layout_json: dict, assets_map: dict) -> dict:
        logger.info("GLMService generate (3-call split mode)")

        # Build asset reference
        asset_lines = []
        for slot_id, info in assets_map.items():
            if info.get("path"):
                asset_lines.append(f'{slot_id}: {info["path"]} ({info.get("matched_asset_name","")})')
        assets_str = "\n".join(asset_lines[:40])

        bp = layout_json
        colors = bp.get("color_palette", {})
        primary = colors.get("primary", "#0d4f5c")
        accent = colors.get("accent", "#e8692c")
        nav_items = bp.get("navigation", {}).get("items", ["HOME","COUPONS","REVIEWS","CONTACT US"])
        hero = bp.get("hero", {})
        headline = hero.get("headline_text", "THE HOUSEHOLD NAME FOR QUALITY & TRUST")

        # Select model (try primary then fallback)
        model_name = self.primary_model
        
        try:
            # ── 3-Call Strategy ──────────────────────────────────
            html = await self._generate_html(model_name, nav_items, headline, assets_str, primary, accent)
            css = await self._generate_css(model_name, primary, accent, assets_str)
            js = await self._generate_js(model_name)

            return {
                "html": html,
                "css": css, 
                "js": js,
                "confidence_score": 0.85,
                "_model_used": model_name
            }
        except Exception as exc:
            logger.error(f"GLM primary model failed: {exc}. Trying fallback...")
            model_name = self.fallback_model
            # Retry with fallback if primary fails
            html = await self._generate_html(model_name, nav_items, headline, assets_str, primary, accent)
            css = await self._generate_css(model_name, primary, accent, assets_str)
            js = await self._generate_js(model_name)
            return {
                "html": html,
                "css": css,
                "js": js,
                "confidence_score": 0.75,
                "_model_used": model_name
            }

    async def _call(self, model: str, system: str, user: str, max_tokens: int = 4000) -> str:
        response = await self.client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user}
            ],
            max_tokens=max_tokens,
            temperature=0.2,
        )
        return response.choices[0].message.content.strip()

    async def _generate_html(self, model, nav_items, headline, assets_str, primary, accent) -> str:
        system = "You are an elite frontend developer. Output ONLY raw HTML code. No markdown. No explanation."
        prompt = f"""Generate a detailed HVAC website HTML.
Assets found:
{assets_str}

PRIMARY COLOR: {primary}
ACCENT COLOR: {accent}
HEADLINE: {headline}

Structure:
- Sticky header with phone + orange button
- Nav with /assets/acosta-logo.png and {nav_items}
- Hero slider (3 slides) using /assets/acosta-slider-bg.jpg.jpeg, /assets/sec1-acostabg.jpg.jpeg
- Badges: /assets/badge1.png, /assets/badge2.png, /assets/badge3.png
- Services: /assets/topserv1.jpg.jpeg, /assets/topserv2.jpg.jpeg, /assets/topserv3.jpg.jpeg, /assets/topserv4.jpg.jpeg
- USP cards: /assets/usppic1.jpg.jpeg, /assets/usppic2.jpg.jpeg, /assets/usppic5.jpg.jpeg, /assets/usppic4.jpg.jpeg
- Footer dark navy

Link to style.css and script.js."""

        raw = await self._call(model, system, prompt, max_tokens=6000)
        return self._strip_md(raw)

    async def _generate_css(self, model, primary, accent, assets_str) -> str:
        system = "You are a CSS expert. Output ONLY raw CSS. No markdown."
        prompt = f"""Generate complete production CSS for the HVAC site.
Colors: primary={primary}, accent={accent}.
Include: :root variables, sticky nav (with .nav-scrolled class), hero slider (.slide.active), 
service card hover transitions, stats counter styling, mobile responsive breakpoints."""

        raw = await self._call(model, system, prompt, max_tokens=6000)
        return self._strip_md(raw)

    async def _generate_js(self, model) -> str:
        system = "You are a JS expert. Output ONLY raw JS. No markdown."
        prompt = """Generate complete vanilla JS for the HVAC site.
Include: sticky nav toggle on scroll, hero slider autoplay (5s), intersection observer for stats, 
intersection observer for scroll animations, mobile menu toggle, testimonials slider."""

        raw = await self._call(model, system, prompt, max_tokens=4000)
        return self._strip_md(raw)

    @staticmethod
    def _strip_md(text: str) -> str:
        text = re.sub(r'^```(html|css|javascript|js|json)?\s*', '', text, flags=re.IGNORECASE)
        text = re.sub(r'\s*```$', '', text)
        return text.strip()
