"""
Agent 4 — Code Generator Agent
Takes WebsiteBlueprint + AssetMap and generates HTML/CSS/JS.
Uses GLMService (primary) with automatic GroqService fallback.
"""
from __future__ import annotations

import re
from pathlib import Path

from loguru import logger

from config import settings
from models.agent_state import AgentState
from models.schemas import JobStatus
from services.glm_service import GLMService
from services.groq_service import GroqService
from services.openrouter_service import OpenRouterService


class CodeGeneratorAgent:
    """Generates production-ready HTML, CSS, and JS from a blueprint."""

    def __init__(self) -> None:
        self.glm = GLMService()
        self.groq = GroqService()
        self.openrouter = OpenRouterService()
        self.min_confidence = settings.MIN_CONFIDENCE_SCORE

    async def run(self, state: AgentState) -> None:
        state.status = JobStatus.GENERATING_CODE
        state.current_step = "Code Generator Agent"
        state.progress_percent = 65.0
        logger.info("▶ CodeGeneratorAgent started")

        if not state.blueprint:
            raise ValueError("No blueprint available — run LayoutAnalysisAgent first")

        layout_json = state.blueprint.model_dump()
        assets_map = state.asset_map

        # ── Step 4: Add Hardcoded Asset Map Fallback ──────────
        KNOWN_ASSETS = {
            "logo": "/assets/acosta-logo.png",
            "hero_bg_1": "/assets/acosta-slider-bg.jpg.jpeg",
            "hero_bg_2": "/assets/sec1-acostabg.jpg.jpeg", 
            "hero_bg_3": "/assets/usp-accentbg.jpg.jpeg",
            "badge_1": "/assets/badge1.png",
            "badge_2": "/assets/badge2.png",
            "badge_3": "/assets/badge3.png",
            "service_1": "/assets/topserv1.jpg.jpeg",
            "service_2": "/assets/topserv2.jpg.jpeg",
            "service_3": "/assets/topserv3.jpg.jpeg",
            "service_4": "/assets/topserv4.jpg.jpeg",
            "usp_1": "/assets/usppic1.jpg.jpeg",
            "usp_2": "/assets/usppic2.jpg.jpeg",
            "usp_3": "/assets/usppic4.jpg.jpeg", # Fallback to 4 if 3 is missing
            "usp_4": "/assets/usppic4.jpg.jpeg",
            "about_img": "/assets/sec1-acostabg.jpg.jpeg",
            "van": "/assets/new-lennox-acosta-coup.jpg.jpeg",
            "tech": "/assets/usppic8.jpg.jpeg",
        }
        for key, path in KNOWN_ASSETS.items():
            if key not in assets_map or not assets_map[key].get("path"):
                assets_map[key] = {
                    "path": path, 
                    "score": 1.0, 
                    "method": "hardcoded", 
                    "matched_asset_name": path.split("/")[-1]
                }

        result: dict = {}
        model_used = ""

        # ── Try GLM-5 (primary) ──────────────────────────────
        try:
            result = await self.glm.generate_html_css_js(layout_json, assets_map)
            model_used = result.get("_model_used", "GLM-5")
            confidence = result.get("confidence_score", 0.0)

            if confidence < self.min_confidence:
                logger.warning(
                    "GLM confidence too low ({:.2f} < {:.2f}), falling back to Groq",
                    confidence, self.min_confidence,
                )
                result = {}  # trigger fallback
        except Exception as exc:
            logger.warning("GLM generation failed ({}): {}, falling back to OpenRouter", type(exc).__name__, exc)

        # ── Fallback 1: OpenRouter ───────────────────────────
        if not result or not result.get("html"):
            try:
                logger.warning("Falling back to OpenRouter...")
                result = await self.openrouter.generate_html_css_js(layout_json, assets_map)
                model_used = result.get("_model_used", f"OR-{self.openrouter.model}")
            except Exception as exc:
                logger.error("OpenRouter fallback also failed: {}", exc)
                result = {}

        # ── Fallback 2: Groq ─────────────────────────────────
        if not result or not result.get("html"):
            try:
                logger.warning("Falling back to Groq...")
                result = await self.groq.generate_html_css_js(layout_json, assets_map)
                model_used = result.get("_model_used", "Groq-Llama-3.3-70B")
            except Exception as exc:
                logger.error("Groq fallback also failed: {}", exc)
                state.error_message = f"All code models failed (GLM, OpenRouter, Groq). Last error: {exc}"
                state.status = JobStatus.FAILED
                return

        # ── Post-process ─────────────────────────────────────
        html = result.get("html", "")
        css = result.get("css", "")
        js = result.get("js", "")

        if len(html) < 5000:
            logger.warning("HTML too short ({} chars), likely incomplete", len(html))

        html = self._post_process_html(html, assets_map, state)
        css = self._post_process_css(css, state)

        state.generated_html = html
        state.generated_css = css
        state.generated_js = js
        state.confidence_score = result.get("confidence_score", 0.0)
        state.model_used = model_used

        # ── Save output files ────────────────────────────────
        out_dir = settings.OUTPUT_DIR / state.job_id
        out_dir.mkdir(parents=True, exist_ok=True)

        html_path = out_dir / "index.html"
        css_path = out_dir / "style.css"
        js_path = out_dir / "script.js"

        html_path.write_text(html, encoding="utf-8")
        css_path.write_text(css, encoding="utf-8")
        js_path.write_text(js, encoding="utf-8")

        state.output_dir = out_dir
        state.html_path = html_path
        state.css_path = css_path
        state.js_path = js_path

        state.progress_percent = 90.0
        logger.info("✓ CodeGeneratorAgent complete — model={}, confidence={:.2f}",
                     model_used, state.confidence_score)

    # ── Post-processors ──────────────────────────────────────

    @staticmethod
    def _post_process_html(html: str, assets_map: dict, state: AgentState) -> str:
        """Inject header comment, replace image placeholders, ensure CSS/JS links."""
        header = "<!-- GENERATED BY PDF-TO-WEBSITE v1 -->\n"
        if not html.startswith("<!--"):
            html = header + html

        # Replace placeholder image sources with matched asset paths
        for slot_id, info in assets_map.items():
            asset_path = info.get("path", "")
            if not asset_path:
                continue

            # 1. Replace explicit placeholders
            html = html.replace(f"{{{{ {slot_id} }}}}", asset_path)
            html = html.replace(f"{{{slot_id}}}", asset_path)
            html = html.replace(f"placeholder_{slot_id}", asset_path)
            
            # 2. Smart replacement: Only replace slot_id if it's NOT already part of a path string.
            # We look for the ID wrapped in quotes or as a standalone word that is NOT preceded by /assets/
            # and is NOT adjacent to other alphanumeric characters (to avoid 'logo' matching 'acosta-logo').
            
            # Simple check: If the ID is clearly already resolved in the HTML, skip it.
            if asset_path in html:
                continue

            # Replacement pattern: find 'slot_id' but NOT if it has /assets/ before it 
            # and NOT if it has alphanumeric chars around it (except for the ID itself)
            pattern = r'(?<!/assets/)\b' + re.escape(slot_id) + r'\b'
            html = re.sub(pattern, asset_path, html)

        # Ensure CSS link
        if "style.css" not in html and "<head" in html:
            html = html.replace(
                "</head>",
                '  <link rel="stylesheet" href="style.css">\n</head>',
            )

        # Ensure JS script
        if "script.js" not in html and "</body>" in html:
            html = html.replace(
                "</body>",
                '  <script src="script.js"></script>\n</body>',
            )

        return html

    @staticmethod
    def _post_process_css(css: str, state: AgentState) -> str:
        """Ensure CSS custom properties are present at :root."""
        if state.blueprint and state.blueprint.css_variables:
            vars_block = ":root {\n"
            for var_name, var_val in state.blueprint.css_variables.items():
                vars_block += f"  {var_name}: {var_val};\n"
            vars_block += "}\n\n"
            if ":root" not in css:
                css = vars_block + css
        return css
