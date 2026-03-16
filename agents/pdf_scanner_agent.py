"""
Agent 1 — PDF Scanner Agent
Opens PDF with PyMuPDF, renders pages at 300 DPI, extracts embedded images,
text blocks, and color palettes, then sends each page to Gemini Vision.
"""
from __future__ import annotations

import io
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image
from loguru import logger

from config import settings
from models.agent_state import AgentState
from models.schemas import JobStatus
from services.gemini_service import GeminiService
from services.image_service import extract_dominant_colors


# ── Extraction prompt sent to Gemini for each page ───────────────────────

PAGE_SCAN_PROMPT = """You are an expert UI/UX analyst. Analyze this website template image and
return a JSON object with these exact keys:
{
  "page_type": "landing|about|contact|services|other",
  "sections": [{"name":"","position":"","background_color":"","text_color":"","content_type":""}],
  "navigation": {"items":[], "style":"", "position":""},
  "hero": {"has_hero": true/false, "headline_text":"", "subtext":"", "cta_buttons":[], "background":""},
  "color_palette": {"primary":"","secondary":"","accent":"","background":"","text":""},
  "typography": {"heading_font":"","body_font":"","sizes":{}},
  "layout_grid": {"columns":12,"max_width":"","padding":""},
  "interactive_elements": [{"type":"","label":"","style":"","position":""}],
  "images": [{"description":"","position":"","size_estimate":"","purpose":""}],
  "footer": {"content":"","links":[],"style":""}
}
Be extremely precise about colors (hex codes), sizes (px/rem), and positions.
Return ONLY the JSON object, no markdown fences."""


class PDFScannerAgent:
    """Parses a PDF, renders pages, extracts data, sends to Gemini Vision."""

    def __init__(self) -> None:
        self.gemini = GeminiService()
        self.dpi = settings.PDF_RENDER_DPI
        self.max_pages = settings.MAX_PDF_PAGES_TO_SCAN

    async def run(self, state: AgentState) -> None:
        """Execute the full PDF scanning pipeline and populate state."""
        state.status = JobStatus.SCANNING_PDF
        state.current_step = "PDF Scanner Agent"
        state.progress_percent = 5.0
        logger.info("▶ PDFScannerAgent started — {}", state.pdf_path)

        pdf_path = Path(state.pdf_path)
        if not pdf_path.exists():
            raise FileNotFoundError(f"PDF not found: {pdf_path}")

        doc = fitz.open(str(pdf_path))
        total_pages = min(len(doc), self.max_pages)
        logger.info("PDF has {} pages, scanning up to {}", len(doc), total_pages)

        temp_dir = settings.TEMP_DIR / state.job_id
        temp_dir.mkdir(parents=True, exist_ok=True)

        for page_idx in range(total_pages):
            page = doc[page_idx]
            progress = 5.0 + (page_idx / total_pages) * 20.0
            state.progress_percent = progress
            logger.info("  ┌ Page {}/{}", page_idx + 1, total_pages)

            # ── Render page as high-res PNG ──────────────────
            zoom = self.dpi / 72.0
            mat = fitz.Matrix(zoom, zoom)
            pix = page.get_pixmap(matrix=mat)
            img_bytes = pix.tobytes("png")

            page_img_path = temp_dir / f"page_{page_idx + 1}.png"
            page_img_path.write_bytes(img_bytes)
            state.page_images.append(page_img_path)

            # ── Extract text blocks ──────────────────────────
            text = page.get_text("text")
            state.page_texts.append(text)

            # ── Extract embedded images (skip tiny/junk) ────────
            MIN_DIM = 50  # skip images smaller than 50x50
            MAX_IMAGES = 50  # cap total extracted images
            image_list = page.get_images(full=True)
            for img_info in image_list:
                if len(state.extracted_images) >= MAX_IMAGES:
                    break
                xref = img_info[0]
                try:
                    base_image = doc.extract_image(xref)
                    if base_image and base_image["image"]:
                        w = base_image.get("width", 0)
                        h = base_image.get("height", 0)
                        if w < MIN_DIM or h < MIN_DIM:
                            continue  # skip font glyphs, 1px lines, tiny icons
                        ext = base_image.get("ext", "png")
                        emb_path = temp_dir / f"embedded_p{page_idx + 1}_x{xref}.{ext}"
                        emb_path.write_bytes(base_image["image"])
                        state.extracted_images.append(emb_path)
                except Exception as exc:
                    logger.debug("Could not extract image xref {}: {}", xref, exc)

            # ── Dominant colours from the rendered page ──────
            pil_img = Image.open(io.BytesIO(img_bytes))
            colors = extract_dominant_colors(pil_img, n_colors=8)
            state.dominant_colors.append(colors)

            # ── Send to Gemini Vision ────────────────────────
            try:
                scan_json_text = await self.gemini.scan_page_image(img_bytes, PAGE_SCAN_PROMPT)
                state.page_scan_jsons.append(self._safe_parse(scan_json_text, page_idx))
                logger.info("  └ Page {} scan OK ({} chars)", page_idx + 1, len(scan_json_text))
            except Exception as exc:
                logger.error("  └ Gemini scan failed for page {}: {}", page_idx + 1, exc)
                state.page_scan_jsons.append({})

        doc.close()
        state.progress_percent = 25.0
        logger.info("✓ PDFScannerAgent complete — {} pages scanned", total_pages)

    # ── Helpers ──────────────────────────────────────────────

    @staticmethod
    def _safe_parse(raw: str, page_idx: int) -> dict:
        """Best-effort JSON parse of Gemini's response."""
        import json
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
            logger.warning("Could not parse Gemini JSON for page {}", page_idx + 1)
            return {}
