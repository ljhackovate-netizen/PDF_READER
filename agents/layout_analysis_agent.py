"""
Agent 2 — Layout Analysis Agent
Takes PDFScannerAgent output and synthesizes a normalized WebsiteBlueprint.
"""
from __future__ import annotations

import json
from loguru import logger

from models.agent_state import AgentState
from models.schemas import (
    JobStatus,
    WebsiteBlueprint,
    PageScan,
    ColorPalette,
    Typography,
    LayoutGrid,
    NavigationInfo,
    FooterInfo,
    ImageSlot,
)
from services.gemini_service import GeminiService


class LayoutAnalysisAgent:
    """Synthesizes all page scans into one WebsiteBlueprint via Gemini."""

    def __init__(self) -> None:
        self.gemini = GeminiService()

    async def run(self, state: AgentState) -> None:
        state.status = JobStatus.ANALYZING_LAYOUT
        state.current_step = "Layout Analysis Agent"
        state.progress_percent = 30.0
        logger.info("▶ LayoutAnalysisAgent started")

        # Collect per-page JSON descriptions (stringified)
        page_descriptions: list[str] = []
        for idx, scan_json in enumerate(state.page_scan_jsons):
            # Augment with dominant colours extracted by scanner
            if idx < len(state.dominant_colors):
                scan_json["_extracted_dominant_colors"] = state.dominant_colors[idx]
            page_descriptions.append(json.dumps(scan_json, indent=2))

        # Ask Gemini to synthesize
        try:
            raw = await self.gemini.describe_full_pdf(page_descriptions)
            blueprint_dict = self._safe_parse(raw)
        except Exception as exc:
            logger.error("Gemini synthesis failed: {}", exc)
            blueprint_dict = {}

        # Build WebsiteBlueprint from the dict
        blueprint = self._build_blueprint(blueprint_dict, state)
        state.blueprint = blueprint
        state.progress_percent = 45.0
        logger.info("✓ LayoutAnalysisAgent complete — {} components, {} image slots",
                     len(blueprint.component_hierarchy), len(blueprint.image_slots))

    # ── Blueprint builder ────────────────────────────────────

    def _build_blueprint(self, data: dict, state: AgentState) -> WebsiteBlueprint:
        """Map Gemini's free-form output into our typed WebsiteBlueprint."""
        bp = WebsiteBlueprint()

        bp.primary_page = data.get("primary_page", 0)

        # Page scans already stored in state
        for idx, pj in enumerate(state.page_scan_jsons):
            bp.page_scans.append(PageScan(page_number=idx, **self._safe_pagescan(pj)))

        # Colour palette
        cp = data.get("color_palette", {})
        bp.color_palette = ColorPalette(**{k: cp.get(k, "") for k in ColorPalette.model_fields})

        # Typography
        tp = data.get("typography", {})
        bp.typography = Typography(
            heading_font=tp.get("heading_font", ""),
            body_font=tp.get("body_font", ""),
            sizes=tp.get("sizes", {}),
        )

        # Layout grid
        lg = data.get("layout_grid", {})
        bp.layout_grid = LayoutGrid(
            columns=lg.get("columns", 12),
            max_width=lg.get("max_width", "1200px"),
            padding=lg.get("padding", "16px"),
        )

        # Navigation
        nav = data.get("navigation", {})
        bp.navigation = NavigationInfo(
            items=nav.get("items", []),
            style=nav.get("style", ""),
            position=nav.get("position", ""),
        )

        # Footer
        ft = data.get("footer", {})
        bp.footer = FooterInfo(
            content=ft.get("content", ""),
            links=ft.get("links", []),
            style=ft.get("style", ""),
        )

        # Component hierarchy
        bp.component_hierarchy = data.get("component_hierarchy", [
            "navbar", "hero", "features", "testimonials", "cta", "footer"
        ])

        # Image slots
        slots = data.get("image_slots", {})
        for slot_id, slot_data in slots.items():
            if isinstance(slot_data, dict):
                bp.image_slots[slot_id] = ImageSlot(**{
                    k: slot_data.get(k, "") for k in ImageSlot.model_fields
                })

        # CSS variables
        bp.css_variables = data.get("css_variables", {})
        # Ensure palette colours are in variables
        if bp.color_palette.primary and "--color-primary" not in bp.css_variables:
            bp.css_variables["--color-primary"] = bp.color_palette.primary
        if bp.color_palette.secondary and "--color-secondary" not in bp.css_variables:
            bp.css_variables["--color-secondary"] = bp.color_palette.secondary
        if bp.color_palette.accent and "--color-accent" not in bp.css_variables:
            bp.css_variables["--color-accent"] = bp.color_palette.accent
        if bp.color_palette.background and "--color-background" not in bp.css_variables:
            bp.css_variables["--color-background"] = bp.color_palette.background
        if bp.color_palette.text and "--color-text" not in bp.css_variables:
            bp.css_variables["--color-text"] = bp.color_palette.text

        # Google Fonts
        bp.google_fonts_imports = data.get("google_fonts_imports", [])

        return bp

    # ── Helpers ──────────────────────────────────────────────

    @staticmethod
    def _safe_parse(raw: str) -> dict:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[-1]
        if cleaned.endswith("```"):
            cleaned = cleaned.rsplit("```", 1)[0]
        cleaned = cleaned.strip()
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start != -1 and end > start:
                try:
                    return json.loads(raw[start:end])
                except json.JSONDecodeError:
                    pass
            logger.warning("Could not parse Gemini synthesis JSON")
            return {}

    @staticmethod
    def _safe_pagescan(pj: dict) -> dict:
        """Extract only the fields that PageScan expects, ignoring extras."""
        valid = set(PageScan.model_fields.keys())
        return {k: v for k, v in pj.items() if k in valid}
