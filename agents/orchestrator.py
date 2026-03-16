"""
Master Orchestrator — runs all agents in sequence with shared AgentState.
"""
from __future__ import annotations

import uuid

from loguru import logger

from config import settings
from models.agent_state import AgentState
from models.schemas import JobStatus, GenerationResult, AssetMatch
from agents.pdf_scanner_agent import PDFScannerAgent
from agents.layout_analysis_agent import LayoutAnalysisAgent
from agents.image_matcher_agent import ImageMatcherAgent
from agents.code_generator_agent import CodeGeneratorAgent


# ── In-memory job store (simple dict keyed by job_id) ────────────────────
_jobs: dict[str, AgentState] = {}


def get_job_state(job_id: str) -> AgentState | None:
    return _jobs.get(job_id)


class AgentOrchestrator:
    """Runs the 4-agent pipeline end-to-end."""

    def __init__(self) -> None:
        self.scanner = PDFScannerAgent()
        self.layout = LayoutAnalysisAgent()
        self.matcher = ImageMatcherAgent()
        self.codegen = CodeGeneratorAgent()

    async def run(self, pdf_path: str) -> str:
        """
        Execute the full pipeline.
        Returns the job_id so callers can poll status.
        """
        job_id = uuid.uuid4().hex[:12]
        state = AgentState(job_id=job_id, pdf_path=pdf_path)
        _jobs[job_id] = state

        logger.info("═══ Pipeline started — job {} ═══", job_id)

        try:
            # STEP 1 — Scan PDF
            await self.scanner.run(state)

            # STEP 2 — Analyse layout
            await self.layout.run(state)

            # STEP 3 — Match images
            await self.matcher.run(state)

            # STEP 4 — Generate code
            await self.codegen.run(state)

            # STEP 5 — Mark completed
            state.status = JobStatus.COMPLETED
            state.current_step = "Done"
            state.progress_percent = 100.0
            logger.info("═══ Pipeline completed — job {} ═══", job_id)

        except Exception as exc:
            state.status = JobStatus.FAILED
            state.error_message = str(exc)
            state.current_step = f"Failed: {type(exc).__name__}"
            logger.error("═══ Pipeline FAILED — job {} — {} ═══", job_id, exc)

        return job_id

    # ── Result builder ───────────────────────────────────────

    @staticmethod
    def build_result(state: AgentState) -> GenerationResult:
        return GenerationResult(
            job_id=state.job_id,
            status=state.status,
            html_path=str(state.html_path) if state.html_path else "",
            css_path=str(state.css_path) if state.css_path else "",
            js_path=str(state.js_path) if state.js_path else "",
            confidence_score=state.confidence_score,
            model_used=state.model_used,
            pages_scanned=len(state.page_images),
            asset_matches=state.asset_matches,
        )
