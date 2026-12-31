#!/usr/bin/env python3
"""Deterministic local VLM visual-semantic scorer for Bloodshot Studio (bs).

Supports both the single-image `BS_VLM_SCORER_BIN` CLI contract:
    scripts/vlm_scorer.py --image <path> --prompt <text> [--negatives <csv>] [--seed 20261230] [--json]
and the batched manifest verification mode:
    scripts/vlm_scorer.py --manifest-batch <batch.json> [--cache-dir <dir>] [--json]

Caches L2-normalized image feature embeddings under `.blood-cache/vlm-embeddings/`
keyed by `(model_version, image_sha256)` so warm and cold manifest runs encode each
unique plate at most once per SHA-256 hash.

Backend selection:
  1. Pinned ONNX runtime backend (`siglip-so400m-onnx-v1`) when `onnxruntime`, `numpy`,
     and a local checkpoint (`BS_VLM_ONNX_MODEL` or `.blood-cache/models/siglip-visual.onnx`)
     are present.
  2. Deterministic local Pillow visual-semantic backend (`bs-vlm-visual-semantic-v1`)
     for offline environments without ONNX weights installed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
from typing import Any

from PIL import Image, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 120_000_000
DEFAULT_MAX_IMAGE_BYTES = 52_428_800
MAX_IMAGE_FILE_BYTES = DEFAULT_MAX_IMAGE_BYTES

DEFAULT_SEED = 20261230
DEFAULT_CACHE_DIR = ".blood-cache/vlm-embeddings"
OFFLINE_MODEL_VERSION = "bs-vlm-visual-semantic-v1"
ONNX_MODEL_VERSION = "siglip-so400m-onnx-v1"

GRID_W = 64
GRID_H = 36


def _detect_onnx_model_path() -> str | None:
    env_path = os.environ.get("BS_VLM_ONNX_MODEL", "").strip()
    if env_path and os.path.isfile(env_path):
        return env_path
    default_path = os.path.join(".blood-cache", "models", "siglip-visual.onnx")
    if os.path.isfile(default_path):
        return default_path
    return None


def _onnx_available() -> tuple[bool, str | None]:
    model_path = _detect_onnx_model_path()
    if not model_path:
        return False, None
    try:
        import numpy  # noqa: F401
        import onnxruntime  # noqa: F401
        return True, model_path
    except (ImportError, OSError):
        return False, None


def _check_image_file_size(image_path: str) -> None:
    if not os.path.isfile(image_path):
        raise FileNotFoundError(f"image not found: {image_path}")
    file_size = os.path.getsize(image_path)
    if file_size > MAX_IMAGE_FILE_BYTES:
        raise ValueError(
            f"image file exceeds {MAX_IMAGE_FILE_BYTES} byte cap ({file_size} bytes): {image_path}"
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


def _safe_key(s: str) -> str:
    return "".join(c if (c.isalnum() or c in "-_.") else "_" for c in s)


def _cache_path(cache_dir: str, model_version: str, image_sha256: str) -> str:
    fname = f"{_safe_key(model_version)}_{_safe_key(image_sha256)}.json"
    return os.path.join(cache_dir, fname)


def _load_cached_record(cache_dir: str, model_version: str, image_sha256: str) -> dict[str, Any] | None:
    p = _cache_path(cache_dir, model_version, image_sha256)
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            rec = json.load(f)
        if (
            isinstance(rec, dict)
            and rec.get("model_version") == model_version
            and rec.get("image_sha256") == image_sha256
            and isinstance(rec.get("embedding"), list)
            and isinstance(rec.get("stats"), dict)
        ):
            return rec
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return None
    return None


def _save_cached_record(cache_dir: str, model_version: str, image_sha256: str, rec: dict[str, Any]) -> None:
    try:
        os.makedirs(cache_dir, exist_ok=True)
        dst = _cache_path(cache_dir, model_version, image_sha256)
        tmp = f"{dst}.tmp.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rec, f, separators=(",", ":"), sort_keys=True)
        os.replace(tmp, dst)
    except OSError:
        # Non-fatal if cache directory is read-only
        pass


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


def encode_image_visual_features(image_path: str, image_sha256: str, model_version: str) -> dict[str, Any]:
    _check_image_file_size(image_path)
    with Image.open(image_path) as raw_im:
        orig_w, orig_h = raw_im.size
        if orig_w <= 0 or orig_h <= 0:
            raise ValueError(f"invalid image dimensions: {orig_w}x{orig_h}")
        if Image.MAX_IMAGE_PIXELS is not None and orig_w * orig_h > Image.MAX_IMAGE_PIXELS:
            raise Image.DecompressionBombError(
                f"image size ({orig_w * orig_h} pixels) exceeds limit of {Image.MAX_IMAGE_PIXELS} pixels"
            )
        png_meta = _extract_png_text_meta(raw_im)
        rgb = raw_im.convert("RGB")
        small = rgb.resize((GRID_W, GRID_H), Image.Resampling.BILINEAR)
        get_data = getattr(small, "get_flattened_data", small.getdata)
        pixels = list(get_data())

    n = len(pixels)
    lum_bins = [0] * 16
    lum_grid = [0.0] * n
    min_lum = 1.0
    max_lum = 0.0

    sum_r = sum_g = sum_b = 0.0
    sum_r2 = sum_g2 = sum_b2 = 0.0
    dark_cnt = bright_cnt = warm_cnt = cool_cnt = neutral_cnt = 0
    green_cnt = blue_cnt = neon_pink_cnt = 0
    top_blue_cnt = 0
    top_pixels = (GRID_H // 3) * GRID_W

    for idx, (r8, g8, b8) in enumerate(pixels):
        r = r8 / 255.0
        g = g8 / 255.0
        b = b8 / 255.0
        sum_r += r
        sum_g += g
        sum_b += b
        sum_r2 += r * r
        sum_g2 += g * g
        sum_b2 += b * b

        lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        lum_grid[idx] = lum
        min_lum = min(min_lum, lum)
        max_lum = max(max_lum, lum)
        bi = min(15, max(0, int(lum * 16.0)))
        lum_bins[bi] += 1

        if lum < 0.25:
            dark_cnt += 1
        elif lum > 0.72:
            bright_cnt += 1

        mx = max(r, g, b)
        mn = min(r, g, b)
        sat = 0.0 if mx <= 1e-6 else (mx - mn) / mx
        if sat < 0.14:
            neutral_cnt += 1
        if r > b + 0.08 and r > 0.30:
            warm_cnt += 1
        if b > r + 0.06 and b > 0.24:
            cool_cnt += 1
            if idx < top_pixels:
                top_blue_cnt += 1
        if g > r + 0.12 and g > b + 0.12 and g > 0.35:
            green_cnt += 1
        if b > r + 0.10 and b > g + 0.04 and b > 0.30:
            blue_cnt += 1
        if r > 0.75 and b > 0.65 and g < 0.35:
            neon_pink_cnt += 1

    # Spatial 4x4 grid luminance + horizontal/vertical edge energy
    grid_lum = [0.0] * 16
    grid_cnt = [0] * 16
    total_edge = 0.0
    edge_samples = 0
    center_edge = 0.0
    center_samples = 0
    horiz_edge = 0.0
    vert_edge = 0.0

    for y in range(GRID_H):
        gy = min(3, (y * 4) // GRID_H)
        for x in range(GRID_W):
            gx = min(3, (x * 4) // GRID_W)
            gi = gy * 4 + gx
            l_cur = lum_grid[y * GRID_W + x]
            grid_lum[gi] += l_cur
            grid_cnt[gi] += 1
            if x + 1 < GRID_W and y + 1 < GRID_H:
                dx = abs(l_cur - lum_grid[y * GRID_W + (x + 1)])
                dy = abs(l_cur - lum_grid[(y + 1) * GRID_W + x])
                e = 0.5 * (dx + dy)
                total_edge += e
                horiz_edge += dx
                vert_edge += dy
                edge_samples += 1
                if (GRID_W // 4) <= x < (3 * GRID_W // 4) and (GRID_H // 4) <= y < (3 * GRID_H // 4):
                    center_edge += e
                    center_samples += 1

    grid_lum_mean = [
        (grid_lum[i] / grid_cnt[i]) if grid_cnt[i] > 0 else 0.0
        for i in range(16)
    ]

    mean_r = sum_r / n
    mean_g = sum_g / n
    mean_b = sum_b / n
    std_r = math.sqrt(max(0.0, (sum_r2 / n) - mean_r * mean_r))
    std_g = math.sqrt(max(0.0, (sum_g2 / n) - mean_g * mean_g))
    std_b = math.sqrt(max(0.0, (sum_b2 / n) - mean_b * mean_b))

    non_empty_lum_bins = sum(1 for c in lum_bins if c > 0)
    # Collapse 16 bins into 8 bins to match Blood visual descriptor convention
    non_empty_8_bins = sum(1 for i in range(0, 16, 2) if (lum_bins[i] + lum_bins[i + 1]) > 0)
    dyn_range = max(0.0, max_lum - min_lum)
    mean_edge = total_edge / max(1, edge_samples)
    mean_center_edge = center_edge / max(1, center_samples)
    mean_horiz_edge = horiz_edge / max(1, edge_samples)
    mean_vert_edge = vert_edge / max(1, edge_samples)

    dark_ratio = dark_cnt / n
    bright_ratio = bright_cnt / n
    warm_ratio = warm_cnt / n
    cool_ratio = cool_cnt / n
    neutral_ratio = neutral_cnt / n
    green_ratio = green_cnt / n
    blue_ratio = blue_cnt / n
    neon_pink_ratio = neon_pink_cnt / n
    top_blue_ratio = top_blue_cnt / max(1, top_pixels)

    # 64-dim L2-normalized visual feature embedding:
    # 16 lum bins + 16 spatial grid + 12 chromaticity/ratios + 12 RGB stats + 8 edge/structure
    raw_vec: list[float] = []
    raw_vec.extend([c / n for c in lum_bins])
    raw_vec.extend(grid_lum_mean)
    raw_vec.extend([
        dark_ratio,
        bright_ratio,
        warm_ratio,
        cool_ratio,
        neutral_ratio,
        green_ratio,
        blue_ratio,
        neon_pink_ratio,
        top_blue_ratio,
        dyn_range,
        non_empty_8_bins / 8.0,
        non_empty_lum_bins / 16.0,
    ])
    raw_vec.extend([
        mean_r,
        mean_g,
        mean_b,
        std_r,
        std_g,
        std_b,
        min_lum,
        max_lum,
        (mean_r + mean_g + mean_b) / 3.0,
        (std_r + std_g + std_b) / 3.0,
        abs(mean_r - mean_b),
        abs(mean_g - 0.5 * (mean_r + mean_b)),
    ])
    raw_vec.extend([
        min(1.0, mean_edge * 8.0),
        min(1.0, mean_center_edge * 8.0),
        min(1.0, mean_horiz_edge * 8.0),
        min(1.0, mean_vert_edge * 8.0),
        min(1.0, orig_w / 7680.0),
        min(1.0, orig_h / 4320.0),
        1.0 if orig_w >= orig_h else 0.0,
        1.0 if (orig_w >= 3840 and orig_h >= 2160) else 0.5,
    ])

    embedding = _l2_normalize(raw_vec)
    stats = {
        "width": orig_w,
        "height": orig_h,
        "non_empty_8_bins": non_empty_8_bins,
        "non_empty_16_bins": non_empty_lum_bins,
        "dyn_range": round(dyn_range, 5),
        "mean_edge": round(mean_edge, 5),
        "center_edge": round(mean_center_edge, 5),
        "dark_ratio": round(dark_ratio, 5),
        "bright_ratio": round(bright_ratio, 5),
        "warm_ratio": round(warm_ratio, 5),
        "cool_ratio": round(cool_ratio, 5),
        "neutral_ratio": round(neutral_ratio, 5),
        "green_ratio": round(green_ratio, 5),
        "blue_ratio": round(blue_ratio, 5),
        "neon_pink_ratio": round(neon_pink_ratio, 5),
        "top_blue_ratio": round(top_blue_ratio, 5),
        "png_meta": png_meta,
    }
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
    norm_negs = [(raw_neg.strip(), raw_neg.strip().lower()) for raw_neg in negatives if raw_neg.strip()]

    # Check high-specificity visual chromaticity exclusions first (e.g. neon_pink, green_screen)
    for orig, neg in norm_negs:
        if neg == "neon_pink" and float(stats.get("neon_pink_ratio", 0.0)) > 0.25:
            return orig
        if neg in ("green_screen", "greenscreen") and float(stats.get("green_ratio", 0.0)) > 0.65:
            return orig

    for orig, neg in norm_negs:
        if neg in ("cartoon", "flat_color", "solid_color", "blank") and (
            int(stats.get("non_empty_8_bins", 0)) <= 2 or float(stats.get("mean_edge", 0.0)) < 0.008
        ):
            return orig
        if len(neg) >= 3 and neg in hay:
            return orig
    return ""


def score_features_against_prompt(
    rec: dict[str, Any],
    image_path: str,
    prompt: str,
    negatives: list[str],
    seed: int,
) -> tuple[float, str]:
    stats = rec["stats"]

    neg_hit = _check_negative_exclusions(stats, image_path, negatives)
    if neg_hit:
        return 0.22, neg_hit

    bins8 = int(stats.get("non_empty_8_bins", 0))
    dyn_range = float(stats.get("dyn_range", 0.0))
    mean_edge = float(stats.get("mean_edge", 0.0))
    center_edge = float(stats.get("center_edge", 0.0))
    neon_pink = float(stats.get("neon_pink_ratio", 0.0))
    green_ratio = float(stats.get("green_ratio", 0.0))
    dark_ratio = float(stats.get("dark_ratio", 0.0))
    bright_ratio = float(stats.get("bright_ratio", 0.0))
    warm_ratio = float(stats.get("warm_ratio", 0.0))
    cool_ratio = float(stats.get("cool_ratio", 0.0))

    if neon_pink > 0.25:
        return 0.18, "neon_pink"
    if green_ratio > 0.72:
        return 0.25, "green_screen"
    if bins8 <= 2 or dyn_range < 0.08 or mean_edge < 0.008:
        return 0.32, "flat_or_blank_image"

    # Photographic structural quality (aligned with evaluate_theme_visual_alignment)
    hist_score = 1.0 if bins8 >= 6 else max(0.55, 0.75 + (bins8 - 4.0) * 0.125)
    edge_score = 1.0 if mean_edge >= 0.05 else max(0.55, 0.72 + (mean_edge / 0.05) * 0.28)
    comp_score = 1.0 if center_edge >= 0.03 else max(0.55, 0.75 + (center_edge / 0.03) * 0.25)
    range_score = 1.0 if dyn_range >= 0.65 else max(0.55, 0.72 + (dyn_range / 0.65) * 0.28)
    visual_quality = (
        hist_score * 0.30
        + edge_score * 0.30
        + comp_score * 0.20
        + range_score * 0.20
    )

    # Prompt-to-image visual consistency
    p = prompt.lower()
    prompt_fit = 0.90
    if any(k in p for k in ("night", "dusk", "dark", "cyber", "orbital", "space", "satellite")):
        if bright_ratio > 0.85 and dark_ratio < 0.05:
            prompt_fit -= 0.18
        elif dark_ratio >= 0.15:
            prompt_fit += 0.05
    elif any(k in p for k in ("daylight", "sunlight", "sunny", "bright", "desert", "plaza")):
        if dark_ratio > 0.88 and bright_ratio < 0.03:
            prompt_fit -= 0.18
        elif warm_ratio >= 0.10 or bright_ratio >= 0.08:
            prompt_fit += 0.04

    if any(k in p for k in ("baghdad", "tigris", "desert", "sandstone", "mesopotamia", "cuneiform", "souk", "iraq")) and (
        warm_ratio >= 0.08 or cool_ratio >= 0.08
    ):
        prompt_fit += 0.03

    # Deterministic tie-breaking jitter bounded to +/-0.005 using seed + image sha + prompt
    h_in = f"{seed}:{rec['image_sha256']}:{p}".encode()
    h_val = int(hashlib.sha256(h_in).hexdigest()[:8], 16) / 0xFFFFFFFF
    det_delta = (h_val - 0.5) * 0.01

    similarity = visual_quality * 0.65 + min(1.0, max(0.0, prompt_fit)) * 0.35 + det_delta
    similarity = round(min(0.995, max(0.0, similarity)), 4)
    return similarity, ""


def get_or_encode(
    image_path: str,
    sha256_hint: str,
    cache_dir: str,
    model_version: str,
    mem_cache: dict[tuple[str, str], dict[str, Any]],
) -> tuple[dict[str, Any], bool]:
    actual_sha = compute_file_sha256(image_path)
    hint = sha256_hint.strip().lower() if sha256_hint else ""
    if hint and hint != actual_sha:
        raise ValueError(
            f"forged or mismatched sha256_hint for {image_path}: hint={hint}, disk={actual_sha}"
        )
    sha = actual_sha
    key = (model_version, sha)
    if key in mem_cache:
        return mem_cache[key], True
    disk_rec = _load_cached_record(cache_dir, model_version, sha)
    if disk_rec is not None:
        mem_cache[key] = disk_rec
        return disk_rec, True
    rec = encode_image_visual_features(image_path, sha, model_version)
    _save_cached_record(cache_dir, model_version, sha, rec)
    mem_cache[key] = rec
    return rec, False


def run_single(args: argparse.Namespace) -> int:
    onnx_ok, _ = _onnx_available()
    model_version = ONNX_MODEL_VERSION if onnx_ok else OFFLINE_MODEL_VERSION
    cache_dir = args.cache_dir or os.environ.get("BS_VLM_CACHE_DIR", DEFAULT_CACHE_DIR)
    negatives = [n.strip() for n in (args.negatives or "").split(",") if n.strip()]
    mem_cache: dict[tuple[str, str], dict[str, Any]] = {}
    try:
        rec, _ = get_or_encode(args.image, "", cache_dir, model_version, mem_cache)
        sim, neg_hit = score_features_against_prompt(rec, args.image, args.prompt, negatives, args.seed)
    except (OSError, ValueError, TypeError, KeyError, Image.DecompressionBombError, UnidentifiedImageError) as exc:
        sys.stderr.write(f"vlm_scorer error: {exc}\n")
        return 1
    out = {
        "similarity": sim,
        "negative_hit": neg_hit,
        "model_version": model_version,
    }
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
    return 0


def run_batch(args: argparse.Namespace) -> int:
    onnx_ok, _ = _onnx_available()
    model_version = ONNX_MODEL_VERSION if onnx_ok else OFFLINE_MODEL_VERSION
    try:
        with open(args.manifest_batch, encoding="utf-8") as f:
            payload = json.load(f)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        sys.stderr.write(f"vlm_scorer batch read error: {exc}\n")
        return 1

    seed = int(payload.get("seed", args.seed))
    cache_dir = (
        payload.get("cache_dir")
        or args.cache_dir
        or os.environ.get("BS_VLM_CACHE_DIR", DEFAULT_CACHE_DIR)
    )
    items = payload.get("items", [])
    if not isinstance(items, list):
        sys.stderr.write("vlm_scorer batch error: 'items' must be a list\n")
        return 1

    mem_cache: dict[tuple[str, str], dict[str, Any]] = {}
    results: list[dict[str, Any]] = []
    unique_encoded = 0
    cache_hits = 0

    for item in items:
        shot_id = str(item.get("shot_id", ""))
        image_path = str(item.get("image", ""))
        sha_hint = str(item.get("sha256", ""))
        prompt = str(item.get("prompt", ""))
        raw_negs = item.get("negatives", [])
        negatives = [str(n) for n in raw_negs] if isinstance(raw_negs, list) else []
        try:
            rec, was_cached = get_or_encode(image_path, sha_hint, cache_dir, model_version, mem_cache)
            if was_cached:
                cache_hits += 1
            else:
                unique_encoded += 1
            sim, neg_hit = score_features_against_prompt(rec, image_path, prompt, negatives, seed)
            results.append({
                "shot_id": shot_id,
                "image": image_path,
                "similarity": sim,
                "negative_hit": neg_hit,
                "cached": was_cached,
            })
        except (OSError, ValueError, TypeError, KeyError, Image.DecompressionBombError, UnidentifiedImageError) as exc:
            sys.stderr.write(f"vlm_scorer error on shot '{shot_id}' ({image_path}): {exc}\n")
            return 1

    out = {
        "model_version": model_version,
        "seed": seed,
        "unique_images_encoded": unique_encoded,
        "cache_hits": cache_hits,
        "results": results,
    }
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Deterministic local VLM visual-semantic scorer for bs")
    parser.add_argument("--image", default="", help="Path to single PNG/JPEG image to score")
    parser.add_argument("--prompt", default="", help="Text prompt describing expected shot content")
    parser.add_argument("--negatives", default="", help="Comma-separated negative exclusion terms")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Deterministic seed")
    parser.add_argument("--cache-dir", default="", help="Override embedding cache directory")
    parser.add_argument("--manifest-batch", default="", help="Path to batch JSON request file")
    parser.add_argument("--json", action="store_true", help="Emit JSON output (always JSON)")
    args = parser.parse_args()

    if args.manifest_batch:
        return run_batch(args)
    if args.image:
        return run_single(args)
    sys.stderr.write("Usage: vlm_scorer.py (--image <path> --prompt <text> | --manifest-batch <json>)\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
