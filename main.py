"""
FastAPI application entrypoint.
Mounts static files, includes routers, creates directories on startup.
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from loguru import logger

from config import settings


# ── Lifespan: create dirs on startup ─────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    logger.info("Directories ensured: assets={}, output={}, temp={}",
                settings.ASSETS_DIR, settings.OUTPUT_DIR, settings.TEMP_DIR)
    yield


# ── App ──────────────────────────────────────────────────────────────────

app = FastAPI(
    title="PDF → Website Generator",
    description="Multi-agent system that converts PDF mockups into production websites.",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS (allow all for development)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ──────────────────────────────────────────────────────────────

from routers import health, assets, generate  # noqa: E402

app.include_router(health.router, prefix="/api")
app.include_router(assets.router, prefix="/api")
app.include_router(generate.router, prefix="/api")

# ── Static mounts ────────────────────────────────────────────────────────

frontend_dir = settings.FRONTEND_DIR
output_dir = settings.OUTPUT_DIR
assets_dir = settings.ASSETS_DIR

if frontend_dir.exists():
    app.mount("/frontend", StaticFiles(directory=str(frontend_dir)), name="frontend")

# Serve assets and output for generated sites
app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
app.mount("/output", StaticFiles(directory=str(output_dir)), name="output")

# Serve index.html at root
from fastapi.responses import FileResponse  # noqa: E402


@app.get("/")
async def serve_root():
    index = frontend_dir / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return {"message": "PDF → Website Generator API. Visit /docs for Swagger UI."}
