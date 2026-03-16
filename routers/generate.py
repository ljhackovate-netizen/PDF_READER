"""
Generation pipeline endpoints — upload PDF, poll status, get results.
"""
from __future__ import annotations

from fastapi import APIRouter, UploadFile, File, BackgroundTasks, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from loguru import logger

from config import settings
from models.schemas import PDFUploadResponse, GenerationStatus, GenerationResult, JobStatus
from agents.orchestrator import AgentOrchestrator, get_job_state

router = APIRouter(prefix="/generate", tags=["Generate"])
orchestrator = AgentOrchestrator()


# ── POST /generate — kick off the pipeline ───────────────────────────────


@router.post("", response_model=PDFUploadResponse)
async def generate(background_tasks: BackgroundTasks, pdf: UploadFile = File(...)):
    """Upload a PDF and start the generation pipeline."""
    if not pdf.filename or not pdf.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="File must be a PDF.")

    content = await pdf.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.MAX_PDF_SIZE_MB:
        raise HTTPException(
            status_code=400,
            detail=f"PDF too large ({size_mb:.1f} MB). Max is {settings.MAX_PDF_SIZE_MB} MB.",
        )

    # Save to temp
    import uuid
    temp_name = f"{uuid.uuid4().hex[:12]}.pdf"
    temp_path = settings.TEMP_DIR / temp_name
    temp_path.write_bytes(content)
    logger.info("PDF saved: {} ({:.1f} MB)", temp_path.name, size_mb)

    # Run pipeline in background
    async def _run():
        await orchestrator.run(str(temp_path))

    background_tasks.add_task(_run)

    # We need the job_id — it won't exist until run() creates it.
    # Since the background task hasn't started yet, return temp_name as tracking id.
    # The orchestrator also stores the state by job_id internally.
    return PDFUploadResponse(
        job_id=temp_name.replace(".pdf", ""),
        status=JobStatus.PROCESSING,
        message="PDF uploaded — generation pipeline started.",
    )


# ── GET /generate/{job_id}/status ────────────────────────────────────────


@router.get("/{job_id}/status", response_model=GenerationStatus)
async def generation_status(job_id: str):
    """Poll current pipeline progress."""
    state = _find_state(job_id)
    return GenerationStatus(
        job_id=state.job_id,
        status=state.status,
        current_step=state.current_step,
        progress_percent=state.progress_percent,
        message=state.error_message or "",
    )


# ── GET /generate/{job_id}/result ────────────────────────────────────────


@router.get("/{job_id}/result", response_model=GenerationResult)
async def generation_result(job_id: str):
    """Get the final generated output metadata."""
    state = _find_state(job_id)
    if state.status not in (JobStatus.COMPLETED, JobStatus.FAILED):
        raise HTTPException(status_code=202, detail="Pipeline still running.")
    return AgentOrchestrator.build_result(state)


# ── GET /generate/{job_id}/preview ───────────────────────────────────────


@router.get("/{job_id}/preview", response_class=HTMLResponse)
async def generation_preview(job_id: str):
    """Serve the generated index.html for live preview."""
    state = _find_state(job_id)
    if state.status != JobStatus.COMPLETED or not state.html_path or not state.html_path.is_file():
        raise HTTPException(status_code=404, detail="Generated HTML not available yet.")
    html = state.html_path.read_text(encoding="utf-8")
    return HTMLResponse(content=html)


# ── GET /generate/{job_id}/style.css ─────────────────────────────────────


@router.get("/{job_id}/style.css", response_class=FileResponse)
async def generation_css(job_id: str):
    """Serve the generated style.css for live preview."""
    state = _find_state(job_id)
    if state.status != JobStatus.COMPLETED or not state.css_path or not state.css_path.is_file():
        raise HTTPException(status_code=404, detail="Generated CSS not available yet.")
    return FileResponse(state.css_path, media_type="text/css")


# ── GET /generate/{job_id}/script.js ─────────────────────────────────────


@router.get("/{job_id}/script.js", response_class=FileResponse)
async def generation_js(job_id: str):
    """Serve the generated script.js for live preview."""
    state = _find_state(job_id)
    if state.status != JobStatus.COMPLETED or not state.js_path or not state.js_path.is_file():
        raise HTTPException(status_code=404, detail="Generated JS not available yet.")
    return FileResponse(state.js_path, media_type="application/javascript")


# ── Helper ───────────────────────────────────────────────────────────────


def _find_state(job_id: str):
    """Look up job state; try the ID directly and also iterate stored jobs."""
    from agents.orchestrator import _jobs

    state = get_job_state(job_id)
    if state:
        return state

    # The POST returns temp filename stem as job_id, so try matching by pdf path
    for sid, s in _jobs.items():
        if job_id in str(s.pdf_path) or job_id in sid:
            return s

    raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
