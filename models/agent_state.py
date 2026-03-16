"""
Shared mutable state passed between agents throughout the pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from pathlib import Path as _Path

from models.schemas import JobStatus, WebsiteBlueprint, AssetMatch


@dataclass
class AgentState:
    """Mutable container threaded through the entire agent pipeline."""

    # ── Identity ───────────────────────────────────────────────
    job_id: str = ""
    pdf_path: Path = Path()

    # ── Status tracking ────────────────────────────────────────
    status: JobStatus = JobStatus.PENDING
    current_step: str = ""
    progress_percent: float = 0.0
    error_message: str = ""

    # ── PDF scan outputs ───────────────────────────────────────
    page_images: list[Path] = field(default_factory=list)
    extracted_images: list[Path] = field(default_factory=list)
    page_texts: list[str] = field(default_factory=list)
    page_scan_jsons: list[dict[str, Any]] = field(default_factory=list)
    dominant_colors: list[list[str]] = field(default_factory=list)

    # ── Layout analysis output ─────────────────────────────────
    blueprint: Optional[WebsiteBlueprint] = None

    # ── Image matching output ──────────────────────────────────
    asset_matches: list[AssetMatch] = field(default_factory=list)
    asset_map: dict[str, dict[str, Any]] = field(default_factory=dict)

    # ── Code generation output ─────────────────────────────────
    generated_html: str = ""
    generated_css: str = ""
    generated_js: str = ""
    confidence_score: float = 0.0
    model_used: str = ""

    # ── Output paths ───────────────────────────────────────────
    output_dir: Optional[Path] = None
    html_path: Optional[Path] = None
    css_path: Optional[Path] = None
    js_path: Optional[Path] = None
