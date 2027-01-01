"""ONNX SigLIP visual feature encoding and prompt scoring for vlm_scorer.py."""

from __future__ import annotations

import hashlib
import math
import os
from typing import Any

from PIL import Image
from vlm_onnx_backend import (
    VlmUnavailableError,
    get_runtime,
    score_embedding_against_prompt,
)

Image.MAX_IMAGE_PIXELS = 120_000_000
DEFAULT_MAX_PLATE_BYTES = 104_857_600
DEFAULT_MAX_IMAGE_BYTES = DEFAULT_MAX_PLATE_BYTES
MAX_IMAGE_FILE_BYTES = DEFAULT_MAX_PLATE_BYTES

GRID_W = 64
GRID_H = 36
HEURISTIC_MODEL_VERSIONS = frozenset(
    {
        "bs-local-semantic-v1.0.0",
        "local-semantic-vlm-v1",
        "heuristic",
        "local-heuristic",
    }
)

__all__ = [
    "DEFAULT_MAX_IMAGE_BYTES",
    "DEFAULT_MAX_PLATE_BYTES",
    "GRID_H",
    "GRID_W",
    "HEURISTIC_MODEL_VERSIONS",
    "MAX_IMAGE_FILE_BYTES",
    "VlmUnavailableError",
    "_check_image_file_size",
    "_check_negative_exclusions",
    "_extract_png_text_meta",
    "_l2_normalize",
    "compute_file_sha256",
    "encode_image_visual_features",
    "evaluate_semantic_verification_status",
    "is_real_vlm_record",
    "score_features_against_prompt",
]


def _check_image_file_size(image_path: str) -> None:
    if os.path.islink(image_path):
        raise ValueError(f"symlink not allowed for image: {image_path}")
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"image not found: {image_path}")
    file_size = os.path.getsize(image_path)
    if file_size > MAX_IMAGE_FILE_BYTES:
        raise ValueError(
            f"image file exceeds {MAX_IMAGE_FILE_BYTES} byte cap "
            f"({file_size} bytes): {image_path}"
        )


def compute_file_sha256(path: str) -> str:
    _check_image_file_size(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _l2_normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm <= 1e-12:
        return [0.0 for _ in vec]
    return [round(v / norm, 6) for v in vec]


def _extract_png_text_meta(im: Image.Image) -> str:
    parts: list[str] = []
    info = getattr(im, "info", {}) or {}
    for k, v in info.items():
        if isinstance(v, str) and len(v) <= 512:
            parts.append(f"{k}:{v}")
    return " ".join(parts).lower()


def _compute_basic_pixel_stats(
    rgb: Image.Image,
    orig_w: int,
    orig_h: int,
    png_meta: str,
) -> dict[str, Any]:
    small = rgb.resize((GRID_W, GRID_H), Image.Resampling.BILINEAR)
    get_data = getattr(small, "get_flattened_data", small.getdata)
    pixels = list(get_data())
    n = max(1, len(pixels))
    lum_bins = [0] * 8
    lum_grid = [0.0] * len(pixels)
    min_lum = 1.0
    max_lum = 0.0
    green_cnt = 0
    neon_pink_cnt = 0

    for idx, (r8, g8, b8) in enumerate(pixels):
        r = r8 / 255.0
        g = g8 / 255.0
        b = b8 / 255.0
        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        lum_grid[idx] = lum
        min_lum = min(min_lum, lum)
        max_lum = max(max_lum, lum)
        bi = min(7, max(0, int(lum * 8.0)))
        lum_bins[bi] += 1
        if g > r + 0.12 and g > b + 0.12 and g > 0.35:
            green_cnt += 1
        if r > 0.75 and b > 0.65 and g < 0.35:
            neon_pink_cnt += 1

    total_edge = 0.0
    edge_samples = 0
    for y in range(GRID_H - 1):
        row = y * GRID_W
        next_row = (y + 1) * GRID_W
        for x in range(GRID_W - 1):
            l_cur = lum_grid[row + x]
            dx = abs(l_cur - lum_grid[row + x + 1])
            dy = abs(l_cur - lum_grid[next_row + x])
            total_edge += 0.5 * (dx + dy)
            edge_samples += 1

    return {
        "width": orig_w,
        "height": orig_h,
        "non_empty_8_bins": sum(1 for c in lum_bins if c > 0),
        "dyn_range": round(max(0.0, max_lum - min_lum), 5),
        "mean_edge": round(total_edge / max(1, edge_samples), 5),
        "green_ratio": round(green_cnt / n, 5),
        "neon_pink_ratio": round(neon_pink_cnt / n, 5),
        "png_meta": png_meta,
    }


def encode_image_visual_features(
    image_path: str,
    image_sha256: str,
    model_version: str,
    repo_root: str | None = None,
) -> dict[str, Any]:
    _check_image_file_size(image_path)
    with Image.open(image_path) as raw_im:
        orig_w, orig_h = raw_im.size
        if orig_w <= 0 or orig_h <= 0:
            raise ValueError(f"invalid image dimensions: {orig_w}x{orig_h}")
        if (
            Image.MAX_IMAGE_PIXELS is not None
            and orig_w * orig_h > Image.MAX_IMAGE_PIXELS
        ):
            raise Image.DecompressionBombError(
                f"image size ({orig_w * orig_h} pixels) exceeds limit of "
                f"{Image.MAX_IMAGE_PIXELS} pixels"
            )
        png_meta = _extract_png_text_meta(raw_im)
        rgb = raw_im.convert("RGB")
        stats = _compute_basic_pixel_stats(rgb, orig_w, orig_h, png_meta)
        runtime = get_runtime(repo_root)
        embedding = runtime.encode_image_pil(rgb)

    return {
        "model_version": model_version,
        "image_sha256": image_sha256,
        "embedding": embedding,
        "stats": stats,
    }


def _check_negative_exclusions(
    stats: dict[str, Any],
    image_path: str,
    negatives: list[str],
) -> str:
    basename_l = os.path.basename(image_path).lower()
    meta_l = str(stats.get("png_meta", "")).lower()
    hay = f"{basename_l} {meta_l}"
    norm_negs = [
        (raw_neg.strip(), raw_neg.strip().lower())
        for raw_neg in negatives
        if raw_neg.strip()
    ]

    for orig, neg in norm_negs:
        if neg == "neon_pink" and float(stats.get("neon_pink_ratio", 0.0)) > 0.25:
            return orig
        if (
            neg in ("green_screen", "greenscreen")
            and float(stats.get("green_ratio", 0.0)) > 0.65
        ):
            return orig

    for orig, neg in norm_negs:
        if neg in ("cartoon", "flat_color", "solid_color", "blank") and (
            int(stats.get("non_empty_8_bins", 0)) <= 2
            or float(stats.get("mean_edge", 0.0)) < 0.008
        ):
            return orig
        if len(neg) >= 3 and neg in hay:
            return orig
    return ""


def is_real_vlm_record(rec: dict[str, Any]) -> bool:
    """Return True only when `rec` carries a non-heuristic VLM embedding."""
    if not isinstance(rec, dict):
        return False
    backend = str(rec.get("backend", "")).strip().lower()
    if backend == "heuristic":
        return False
    model_ver = str(rec.get("model_version", "")).strip().lower()
    if (
        not model_ver
        or model_ver in HEURISTIC_MODEL_VERSIONS
        or "heuristic" in model_ver
    ):
        return False
    embedding = rec.get("embedding")
    if not isinstance(embedding, list) or not embedding:
        return False
    norm_sq = 0.0
    for val in embedding:
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            return False
        fv = float(val)
        if not math.isfinite(fv):
            return False
        norm_sq += fv * fv
    return math.sqrt(norm_sq) > 1e-6


def evaluate_semantic_verification_status(
    rec: dict[str, Any],
    similarity: float,
    negative_hit: str,
    *,
    threshold: float = 0.78,
    max_points: int = 30,
) -> dict[str, Any]:
    """Ensure heuristic-only records cannot award 30/30 and report INCOMPLETE."""
    model_ver = str(rec.get("model_version", "")) if isinstance(rec, dict) else ""
    if not is_real_vlm_record(rec):
        return {
            "status": "INCOMPLETE",
            "passed": False,
            "points": 0,
            "max_points": max_points,
            "similarity": 0.0,
            "negative_hit": "vlm_incomplete",
            "model_version": model_ver,
        }
    ok = not negative_hit and float(similarity) >= threshold
    return {
        "status": "PASS" if ok else "FAIL",
        "passed": ok,
        "points": max_points if ok else 0,
        "max_points": max_points,
        "similarity": float(similarity),
        "negative_hit": negative_hit,
        "model_version": model_ver,
    }


def score_features_against_prompt(
    rec: dict[str, Any],
    image_path: str,
    prompt: str,
    negatives: list[str],
    seed: int,
    repo_root: str | None = None,
) -> tuple[float, str]:
    del seed  # ONNX CPU inference is strictly deterministic
    if not is_real_vlm_record(rec):
        raise VlmUnavailableError(
            "vlm_incomplete: heuristic-only or missing VLM embedding "
            "cannot satisfy semantic verification"
        )
    stats = rec["stats"]

    neg_hit = _check_negative_exclusions(stats, image_path, negatives)
    if neg_hit:
        return 0.22, neg_hit

    bins8 = int(stats.get("non_empty_8_bins", 0))
    dyn_range = float(stats.get("dyn_range", 0.0))
    mean_edge = float(stats.get("mean_edge", 0.0))
    neon_pink = float(stats.get("neon_pink_ratio", 0.0))
    green_ratio = float(stats.get("green_ratio", 0.0))

    if neon_pink > 0.25:
        return 0.18, "neon_pink"
    if green_ratio > 0.72:
        return 0.25, "green_screen"
    if bins8 <= 2 or dyn_range < 0.08 or mean_edge < 0.008:
        return 0.32, "flat_or_blank_image"

    embedding = rec["embedding"]
    return score_embedding_against_prompt(
        embedding, prompt, negatives, repo_root=repo_root
    )
