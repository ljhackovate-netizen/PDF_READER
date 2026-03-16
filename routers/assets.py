"""
Asset management endpoints — upload, list, delete images in /assets.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException
from loguru import logger

from config import settings

router = APIRouter(prefix="/assets", tags=["Assets"])


@router.get("/list")
async def list_assets():
    """Return metadata for all images in the assets folder."""
    supported = {".jpg", ".jpeg", ".png", ".webp", ".svg", ".gif"}
    assets: list[dict] = []
    assets_dir = settings.ASSETS_DIR
    if assets_dir.exists():
        for f in sorted(assets_dir.iterdir()):
            if f.is_file() and f.suffix.lower() in supported:
                assets.append({
                    "name": f.name,
                    "size_bytes": f.stat().st_size,
                    "extension": f.suffix.lower(),
                })
    return {"assets": assets, "total": len(assets)}


@router.post("/upload")
async def upload_assets(files: list[UploadFile] = File(...)):
    """Accept multiple image uploads and save them to /assets."""
    saved: list[str] = []
    for upload in files:
        if not upload.filename:
            continue
        dest = settings.ASSETS_DIR / upload.filename
        content = await upload.read()
        dest.write_bytes(content)
        saved.append(upload.filename)
        logger.info("Asset uploaded: {}", upload.filename)
    return {"uploaded": saved, "total": len(saved)}


@router.delete("/{filename}")
async def delete_asset(filename: str):
    """Remove an asset image."""
    target = settings.ASSETS_DIR / filename
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"Asset '{filename}' not found")
    target.unlink()
    logger.info("Asset deleted: {}", filename)
    return {"deleted": filename}
