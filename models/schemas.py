"""
Pydantic v2 models for request/response schemas.
"""
from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Optional, Any
from enum import Enum


# ── Enums ─────────────────────────────────────────────────────────────────


class JobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    SCANNING_PDF = "scanning_pdf"
    ANALYZING_LAYOUT = "analyzing_layout"
    MATCHING_IMAGES = "matching_images"
    GENERATING_CODE = "generating_code"
    COMPLETED = "completed"
    FAILED = "failed"


# ── Request / Response ────────────────────────────────────────────────────


class PDFUploadResponse(BaseModel):
    job_id: str
    status: JobStatus = JobStatus.PROCESSING
    message: str = "PDF uploaded — generation pipeline started."


class GenerationStatus(BaseModel):
    job_id: str
    status: JobStatus
    current_step: str = ""
    progress_percent: float = 0.0
    message: str = ""


class AssetMatch(BaseModel):
    slot_id: str
    matched_asset: str = ""
    score: float = 0.0
    method: str = ""
    matched: bool = False


class GenerationResult(BaseModel):
    job_id: str
    status: JobStatus
    html_path: str = ""
    css_path: str = ""
    js_path: str = ""
    confidence_score: float = 0.0
    model_used: str = ""
    pages_scanned: int = 0
    asset_matches: list[AssetMatch] = Field(default_factory=list)


class HealthCheck(BaseModel):
    status: str = "ok"
    gemini_key_set: bool = False
    together_key_set: bool = False
    groq_key_set: bool = False


# ── Blueprint sub-models (used internally by agents) ─────────────────────


class SectionInfo(BaseModel):
    name: str = ""
    position: Any = ""
    background_color: Any = ""
    text_color: Any = ""
    content_type: str = ""


class NavigationInfo(BaseModel):
    items: list[Any] = Field(default_factory=list)
    style: Any = ""
    position: Any = ""


class HeroInfo(BaseModel):
    has_hero: bool = False
    headline_text: str = ""
    subtext: str = ""
    cta_buttons: list[Any] = Field(default_factory=list)
    background: Any = ""


class ColorPalette(BaseModel):
    primary: str = ""
    secondary: str = ""
    accent: str = ""
    background: str = ""
    text: str = ""


class Typography(BaseModel):
    heading_font: str = ""
    body_font: str = ""
    sizes: dict[str, str] = Field(default_factory=dict)


class LayoutGrid(BaseModel):
    columns: Any = 12
    max_width: Any = "1200px"
    padding: Any = "16px"


class ImageSlot(BaseModel):
    description: str = ""
    position: Any = ""
    size_estimate: Any = ""
    purpose: str = ""


class InteractiveElement(BaseModel):
    type: str = ""
    label: str = ""
    style: Any = ""
    position: Any = ""


class FooterInfo(BaseModel):
    content: str = ""
    links: list[Any] = Field(default_factory=list)
    style: Any = ""


class PageScan(BaseModel):
    page_number: int = 0
    page_type: str = ""
    sections: list[SectionInfo] = Field(default_factory=list)
    navigation: NavigationInfo = Field(default_factory=NavigationInfo)
    hero: HeroInfo = Field(default_factory=HeroInfo)
    color_palette: ColorPalette = Field(default_factory=ColorPalette)
    typography: Typography = Field(default_factory=Typography)
    layout_grid: LayoutGrid = Field(default_factory=LayoutGrid)
    interactive_elements: list[InteractiveElement] = Field(default_factory=list)
    images: list[ImageSlot] = Field(default_factory=list)
    footer: FooterInfo = Field(default_factory=FooterInfo)
    raw_text: str = ""


class WebsiteBlueprint(BaseModel):
    """Synthesized blueprint produced by the LayoutAnalysisAgent."""
    primary_page: int = 0
    page_scans: list[PageScan] = Field(default_factory=list)
    color_palette: ColorPalette = Field(default_factory=ColorPalette)
    typography: Typography = Field(default_factory=Typography)
    layout_grid: LayoutGrid = Field(default_factory=LayoutGrid)
    navigation: NavigationInfo = Field(default_factory=NavigationInfo)
    footer: FooterInfo = Field(default_factory=FooterInfo)
    component_hierarchy: list[str] = Field(default_factory=list)
    image_slots: dict[str, ImageSlot] = Field(default_factory=dict)
    css_variables: dict[str, str] = Field(default_factory=dict)
    google_fonts_imports: list[str] = Field(default_factory=list)
