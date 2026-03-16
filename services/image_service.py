"""
Image utilities — extraction, hashing, SSIM comparison, color palette.
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import List, Tuple

import numpy as np
from PIL import Image
import imagehash
from loguru import logger

# scikit-image SSIM
from skimage.metrics import structural_similarity as ssim
from skimage.color import rgb2gray
from skimage.transform import resize as sk_resize


# ── Image loading helpers ────────────────────────────────────────────────


def load_pil_image(path_or_bytes: Path | bytes) -> Image.Image:
    """Load a PIL Image from a file path or raw bytes."""
    if isinstance(path_or_bytes, (str, Path)):
        return Image.open(path_or_bytes).convert("RGB")
    return Image.open(io.BytesIO(path_or_bytes)).convert("RGB")


def pil_to_numpy(img: Image.Image, size: Tuple[int, int] = (256, 256)) -> np.ndarray:
    """Resize a PIL image and convert to float64 numpy array."""
    resized = img.resize(size, Image.LANCZOS)
    return np.asarray(resized, dtype=np.float64) / 255.0


# ── Hashing ──────────────────────────────────────────────────────────────


def compute_phash(img: Image.Image) -> imagehash.ImageHash:
    return imagehash.phash(img)


def compute_ahash(img: Image.Image) -> imagehash.ImageHash:
    return imagehash.average_hash(img)


# ── SSIM ─────────────────────────────────────────────────────────────────


def compute_ssim(img_a: Image.Image, img_b: Image.Image, size: Tuple[int, int] = (256, 256)) -> float:
    """Structural Similarity Index between two images (0-1)."""
    arr_a = pil_to_numpy(img_a, size)
    arr_b = pil_to_numpy(img_b, size)
    # Convert to grayscale for SSIM
    gray_a = rgb2gray(arr_a)
    gray_b = rgb2gray(arr_b)
    score, _ = ssim(gray_a, gray_b, full=True, data_range=1.0)
    return float(score)


# ── Combined similarity score ────────────────────────────────────────────


def combined_similarity(img_a: Image.Image, img_b: Image.Image) -> dict:
    """
    Return a dict with phash_score, ahash_score, ssim_score, final_score.
    Weights: phash 40%, ahash 30%, SSIM 30%.
    """
    phash_a = compute_phash(img_a)
    phash_b = compute_phash(img_b)
    ahash_a = compute_ahash(img_a)
    ahash_b = compute_ahash(img_b)

    phash_dist = phash_a - phash_b
    ahash_dist = ahash_a - ahash_b
    phash_score = max(0.0, 1.0 - phash_dist / 64.0)
    ahash_score = max(0.0, 1.0 - ahash_dist / 64.0)
    ssim_score = compute_ssim(img_a, img_b)

    final = (phash_score * 0.4) + (ahash_score * 0.3) + (ssim_score * 0.3)
    return {
        "phash_score": round(phash_score, 4),
        "ahash_score": round(ahash_score, 4),
        "ssim_score": round(ssim_score, 4),
        "final_score": round(final, 4),
    }


# ── Dominant colour extraction ───────────────────────────────────────────


def extract_dominant_colors(
    img: Image.Image, n_colors: int = 8
) -> List[str]:
    """
    Simple k-means-style dominant colour extraction using Pillow quantize.
    Returns list of hex strings like ['#1a2b3c', …].
    """
    small = img.copy()
    small.thumbnail((150, 150))
    quantized = small.quantize(colors=n_colors, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette()
    if not palette:
        return []
    colors: list[str] = []
    for i in range(n_colors):
        r, g, b = palette[i * 3 : i * 3 + 3]
        colors.append(f"#{r:02x}{g:02x}{b:02x}")
    return colors


# ── Scan assets directory ────────────────────────────────────────────────

SUPPORTED_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".svg", ".gif"}


def list_asset_images(assets_dir: Path) -> List[Path]:
    """Recursively collect all supported image files from assets_dir."""
    images: list[Path] = []
    if not assets_dir.exists():
        return images
    for f in sorted(assets_dir.rglob("*")):
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTS:
            images.append(f)
    return images
