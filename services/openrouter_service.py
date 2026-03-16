"""
OpenRouter Service — generates HTML, CSS, JS in separate calls to avoid JSON breakage
"""
from __future__ import annotations
import re
from loguru import logger
from openai import AsyncOpenAI
from config import settings


class OpenRouterService:
    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=settings.OPENROUTER_API_KEY,
            base_url="https://openrouter.ai/api/v1",
            default_headers={
                "HTTP-Referer": "https://localhost:8000",
                "X-Title": "PDF-to-Website-Builder",
            }
        )
        self.model = settings.OPENROUTER_FALLBACK_MODEL

    async def generate_html_css_js(self, layout_json: dict, assets_map: dict) -> dict:
        logger.info("OpenRouterService generate → {} (3-call split mode)", self.model)

        # Build clean asset list
        asset_lines = []
        for slot_id, info in assets_map.items():
            if info.get("path"):
                asset_lines.append(f'{slot_id}: {info["path"]} ({info.get("matched_asset_name","")})')
        assets_str = "\n".join(asset_lines[:30])

        # Extract bp info
        import json
        bp = layout_json
        colors = bp.get("color_palette", {})
        primary = colors.get("primary", "#0d4f5c")
        accent = colors.get("accent", "#e8692c")
        nav_items = bp.get("navigation", {}).get("items", ["HOME","COUPONS","REVIEWS","CONTACT US"])
        hero = bp.get("hero", {})
        headline = hero.get("headline_text", "THE HOUSEHOLD NAME FOR QUALITY & TRUST")

        # ── 3-Call Step ──────────────────────────────────────
        html = await self._generate_html(nav_items, headline, assets_str, primary, accent)
        css = await self._generate_css(primary, accent, assets_str)
        js = await self._generate_js()

        return {
            "html": html,
            "css": css, 
            "js": js,
            "confidence_score": 0.75,
            "_model_used": self.model
        }

    async def _call(self, system: str, user: str, max_tokens: int = 4000) -> str:
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user}
            ],
            max_tokens=max_tokens,
            temperature=0.2,
        )
        return response.choices[0].message.content.strip()

    async def _generate_html(self, nav_items, headline, assets_str, primary, accent) -> str:
        system = "You are a frontend developer. Output ONLY raw HTML code. No markdown. No explanation. Start with <!DOCTYPE html> and end with </html>."
        prompt = f"""Generate a complete HVAC company website HTML file.
Path references:
{assets_str}

PRIMARY COLOR: {primary}
ACCENT COLOR: {accent}
HEADLINE: {headline}

Structure:
1. <header> with phone + orange quote button
2. <nav> with logo /assets/acosta-logo.png and {nav_items}
3. Hero slider (3 slides) with headline "{headline}"
4. 3 badges: /assets/badge1.png /assets/badge2.png /assets/badge3.png
5. 4 service cards: /assets/topserv1.jpg.jpeg /assets/topserv2.jpg.jpeg /assets/topserv3.jpg.jpeg /assets/topserv4.jpg.jpeg
6. About: /assets/sec1-acostabg.jpg.jpeg
7. 4 counters: 50+, 10000+, 24/7, 100%
8. 4 USP cards: /assets/usppic1.jpg.jpeg /assets/usppic2.jpg.jpeg /assets/usppic5.jpg.jpeg /assets/usppic4.jpg.jpeg  
9. Testimonials slider
10. CTA orange section
11. Footer navy

Use <link rel="stylesheet" href="style.css"> and <script src="script.js" defer></script>."""

        raw = await self._call(system, prompt, max_tokens=4000)
        raw = re.sub(r'^```html\s*', '', raw)
        raw = re.sub(r'^```\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        return raw.strip()

    async def _generate_css(self, primary, accent, assets_str) -> str:
        system = "You are a CSS expert. Output ONLY raw CSS code. No markdown. No explanation."
        prompt = f"""Generate complete CSS for a professional HVAC website.
Variables: primary={primary}, accent={accent}.
Include: sticky nav, hero slider (.slide.active), service cards hover, hex-shaped badges, counter animations, mobile responsive rules.
Fonts: Oswald and Open Sans."""

        raw = await self._call(system, prompt, max_tokens=4000)
        raw = re.sub(r'^```css\s*', '', raw)
        raw = re.sub(r'^```\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        return raw.strip()

    async def _generate_js(self) -> str:
        system = "You are a JavaScript expert. Output ONLY raw JS code. No markdown. No explanation."
        prompt = """Generate complete vanilla JS.
Include: sticky nav toggle, hero interval slider (5s), intersection observer for stats counter, intersection observer for animate-on-scroll, mobile menu, testimonial slider."""

        raw = await self._call(system, prompt, max_tokens=3000)
        raw = re.sub(r'^```javascript\s*', '', raw)
        raw = re.sub(r'^```js\s*', '', raw)
        raw = re.sub(r'^```\s*', '', raw)
        raw = re.sub(r'\s*```$', '', raw)
        return raw.strip()
