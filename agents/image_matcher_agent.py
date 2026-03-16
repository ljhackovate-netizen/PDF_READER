"""
Agent 3 — Image Matcher Agent (optimized)
Pre-computes hashes for all assets, uses fast 2-phase matching,
and penalizes repeated asset usage to avoid the same image matching everything.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from PIL import Image
from loguru import logger

from config import settings
from models.agent_state import AgentState
from models.schemas import AssetMatch, JobStatus
from services.image_service import (
    list_asset_images,
    load_pil_image,
    compute_phash,
    compute_ahash,
    compute_ssim,
)


class ImageMatcherAgent:
    """Matches PDF-extracted image slots to user-provided assets (fast, no repeats)."""

    def __init__(self) -> None:
        self.min_score = settings.MIN_IMAGE_MATCH_SCORE

    async def run(self, state: AgentState) -> None:
        state.status = JobStatus.MATCHING_IMAGES
        state.current_step = "Image Matcher Agent"
        state.progress_percent = 50.0
        logger.info("▶ ImageMatcherAgent started")

        asset_paths = list_asset_images(settings.ASSETS_DIR)
        logger.info("Found {} asset images in {}", len(asset_paths), settings.ASSETS_DIR)

        if not asset_paths:
            logger.warning("No asset images found — skipping matching")
            state.progress_percent = 60.0
            return

        # ── Phase 1: Pre-compute hashes for ALL assets (once) ──
        logger.info("Pre-computing asset hashes…")
        asset_data: list[dict] = []
        for ap in asset_paths:
            if ap.suffix.lower() == ".svg":
                continue
            try:
                img = load_pil_image(ap)
                asset_data.append({
                    "path": ap,
                    "img": img,
                    "phash": compute_phash(img),
                    "ahash": compute_ahash(img),
                })
            except Exception as exc:
                logger.debug("Skipping asset {} — {}", ap.name, exc)
        logger.info("Hashed {} raster assets", len(asset_data))

        # Track how many times each asset has been used (penalize repeats)
        usage_count: dict[str, int] = {}
        extracted = state.extracted_images
        total = len(extracted)
        match_report: list[dict] = []

        # ── Phase 2: Match each extracted image ────────────────
        for idx, ext_path in enumerate(extracted):
            slot_id = f"img_{idx + 1:03d}"
            state.progress_percent = 50.0 + (idx / max(total, 1)) * 10.0

            try:
                ext_img = load_pil_image(ext_path)
                ext_phash = compute_phash(ext_img)
                ext_ahash = compute_ahash(ext_img)
            except Exception:
                continue

            # Score every asset by HASH ONLY (fast — no SSIM yet)
            candidates: list[tuple[float, int]] = []
            for ai, ad in enumerate(asset_data):
                phash_dist = ext_phash - ad["phash"]
                ahash_dist = ext_ahash - ad["ahash"]
                phash_score = max(0.0, 1.0 - phash_dist / 64.0)
                ahash_score = max(0.0, 1.0 - ahash_dist / 64.0)
                hash_score = phash_score * 0.55 + ahash_score * 0.45

                # Penalize assets already used (reduce score by 15% per prior use)
                name = ad["path"].name
                penalty = usage_count.get(name, 0) * 0.15
                hash_score = max(0.0, hash_score - penalty)

                candidates.append((hash_score, ai))

            # Sort descending, take top 3 for SSIM refinement
            candidates.sort(key=lambda x: x[0], reverse=True)
            top_n = candidates[:3]

            best_score = 0.0
            best_asset: Optional[Path] = None
            best_detail: dict = {}

            for hash_score, ai in top_n:
                ad = asset_data[ai]
                try:
                    ssim_score = compute_ssim(ext_img, ad["img"])
                except Exception:
                    ssim_score = 0.0

                # Recompute exact distances for the report
                phash_dist = ext_phash - ad["phash"]
                ahash_dist = ext_ahash - ad["ahash"]
                phash_s = max(0.0, 1.0 - phash_dist / 64.0)
                ahash_s = max(0.0, 1.0 - ahash_dist / 64.0)
                final = (phash_s * 0.4) + (ahash_s * 0.3) + (ssim_score * 0.3)

                # Apply repeat penalty
                name = ad["path"].name
                penalty = usage_count.get(name, 0) * 0.15
                final = max(0.0, final - penalty)

                if final > best_score:
                    best_score = final
                    best_asset = ad["path"]
                    best_detail = {
                        "phash_score": round(phash_s, 4),
                        "ahash_score": round(ahash_s, 4),
                        "ssim_score": round(ssim_score, 4),
                        "final_score": round(final, 4),
                    }

            matched = best_score >= self.min_score and best_asset is not None
            asset_match = AssetMatch(
                slot_id=slot_id,
                matched_asset=best_asset.name if matched and best_asset else "",
                score=best_score,
                method="phash+ahash+ssim",
                matched=matched,
            )
            state.asset_matches.append(asset_match)

            if matched and best_asset:
                usage_count[best_asset.name] = usage_count.get(best_asset.name, 0) + 1
                state.asset_map[slot_id] = {
                    "path": f"/assets/{best_asset.name}",
                    "score": best_score,
                    "method": "phash+ahash+ssim",
                    "matched_asset_name": best_asset.name,
                    **best_detail,
                }
                logger.info("  ✓ {} → {} (score {:.3f})", slot_id, best_asset.name, best_score)
            else:
                state.asset_map[slot_id] = {
                    "path": "",
                    "score": best_score,
                    "method": "unmatched",
                    "matched_asset_name": "",
                }
                logger.info("  ✗ {} — no match (best {:.3f})", slot_id, best_score)

            match_report.append({
                "slot_id": slot_id,
                "extracted_image": ext_path.name,
                "matched_asset": best_asset.name if matched and best_asset else None,
                "score": round(best_score, 4),
                "details": best_detail,
            })

        # Blueprint-described slots (name heuristic fallback)
        if state.blueprint:
            for slot_id, slot_info in state.blueprint.image_slots.items():
                if slot_id not in state.asset_map:
                    best = self._name_heuristic(slot_info.description, asset_paths)
                    if best:
                        state.asset_map[slot_id] = {
                            "path": f"/assets/{best.name}",
                            "score": 0.5,
                            "method": "name_heuristic",
                            "matched_asset_name": best.name,
                        }
                    else:
                        state.asset_map[slot_id] = {
                            "path": "", "score": 0.0,
                            "method": "unmatched", "matched_asset_name": "",
                        }

        # Save report
        report_path = settings.OUTPUT_DIR / "match_report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(match_report, indent=2), encoding="utf-8")

        state.progress_percent = 60.0
        logger.info("✓ ImageMatcherAgent complete — {} slots, {} unique assets used",
                     len(state.asset_map), len(usage_count))

    @staticmethod
    def _name_heuristic(description: str, asset_paths: list[Path]) -> Optional[Path]:
        if not description:
            return None
        keywords = description.lower().replace(",", " ").replace(".", " ").split()
        best: Optional[Path] = None
        best_hits = 0
        for ap in asset_paths:
            name = ap.stem.lower().replace("-", " ").replace("_", " ")
            hits = sum(1 for kw in keywords if kw in name)
            if hits > best_hits:
                best_hits = hits
                best = ap
        return best if best_hits > 0 else None
