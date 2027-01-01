#!/usr/bin/env python3
"""Deterministic local VLM visual-semantic scorer for Bloodshot Studio (bs).

Supports both the single-image `BS_VLM_SCORER_BIN` CLI contract:
    scripts/vlm_scorer.py --image <path> --prompt <text>
        [--negatives <csv>] [--seed 20261230] [--repo-root <dir>] [--json]
and the batched manifest verification mode:
    scripts/vlm_scorer.py --manifest-batch <batch.json>
        [--cache-dir <dir>] [--repo-root <dir>] [--json]

Caches L2-normalized image feature embeddings under `.blood-cache/vlm-embeddings/`
keyed by `(model_version, image_sha256)` so warm and cold manifest runs encode each
unique plate at most once per SHA-256 hash.

Backend:
  Pinned offline ONNX Runtime SigLIP vision-language encoder
  (`bs-vlm-siglip-base-patch16-224-int8-v2`).
"""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from typing import Any

from PIL import Image, UnidentifiedImageError

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from vlm_onnx_backend import ONNX_MODEL_VERSION, VlmUnavailableError  # noqa: E402
from vlm_scorer_features import (  # noqa: E402
    DEFAULT_MAX_IMAGE_BYTES,
    GRID_H,
    GRID_W,
    MAX_IMAGE_FILE_BYTES,
    _check_image_file_size,
    _check_negative_exclusions,
    _extract_png_text_meta,
    _l2_normalize,
    compute_file_sha256,
    encode_image_visual_features,
    score_features_against_prompt,
)

__all__ = [
    "DEFAULT_CACHE_DIR", "DEFAULT_MAX_IMAGE_BYTES", "DEFAULT_SEED",
    "GRID_H", "GRID_W", "MAX_CACHE_RECORD_BYTES", "MAX_IMAGE_FILE_BYTES",
    "MAX_MANIFEST_JSON_BYTES", "OFFLINE_MODEL_VERSION",
    "_check_image_file_size", "_check_negative_exclusions",
    "_extract_png_text_meta", "_l2_normalize", "compute_file_sha256",
    "encode_image_visual_features", "get_or_encode", "main",
    "run_batch", "run_single", "score_features_against_prompt",
]

DEFAULT_SEED = 20261230
DEFAULT_CACHE_DIR = ".blood-cache/vlm-embeddings"
OFFLINE_MODEL_VERSION = ONNX_MODEL_VERSION
MAX_MANIFEST_JSON_BYTES = 10 * 1024 * 1024
MAX_CACHE_RECORD_BYTES = 10 * 1024 * 1024


def _read_bounded_json_file(path: str, max_bytes: int, *, label: str) -> Any:
    st = os.stat(path)
    if not stat.S_ISREG(st.st_mode):
        raise ValueError(f"{label} is not a regular file: {path}")
    if st.st_size > max_bytes:
        raise ValueError(
            f"{label} size ({st.st_size} bytes) exceeds byte cap ({max_bytes} bytes)"
        )
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _canonical_repo_root(repo_root: str | None) -> tuple[str, str]:
    raw_root = repo_root if repo_root else os.getcwd()
    abs_root = os.path.abspath(raw_root)
    real_root = os.path.realpath(abs_root)
    if not os.path.isdir(real_root):
        raise ValueError(f"repo-root is not an existing directory: {raw_root}")
    return abs_root, real_root


def _resolve_contained_path(
    raw_path: str,
    repo_root: str | None,
    *,
    label: str,
) -> str:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError(f"invalid {label} path")

    abs_root, real_root = _canonical_repo_root(repo_root)
    is_abs = os.path.isabs(raw_path)
    candidate = raw_path if is_abs else os.path.join(real_root, raw_path)
    real_path = os.path.realpath(candidate)

    try:
        common = os.path.commonpath([real_root, real_path])
    except ValueError as exc:
        raise ValueError(f"{label} escapes repo-root: {raw_path}") from exc
    if common != real_root:
        raise ValueError(f"{label} escapes repo-root: {raw_path}")

    if is_abs:
        if candidate == abs_root or candidate.startswith(abs_root + os.sep):
            rel_part = candidate[len(abs_root) :].lstrip(os.sep)
        elif candidate == real_root or candidate.startswith(real_root + os.sep):
            rel_part = candidate[len(real_root) :].lstrip(os.sep)
        else:
            raise ValueError(
                f"{label} traverses symlink or escapes repo-root: {raw_path}"
            )
    else:
        rel_part = raw_path

    cur = real_root
    for part in rel_part.split(os.sep):
        if not part or part == ".":
            continue
        if part == "..":
            cur = os.path.dirname(cur)
            try:
                if os.path.commonpath([real_root, cur]) != real_root:
                    raise ValueError(f"{label} escapes repo-root: {raw_path}")
            except ValueError as exc:
                raise ValueError(f"{label} escapes repo-root: {raw_path}") from exc
            continue
        cur = os.path.join(cur, part)
        if os.path.islink(cur):
            raise ValueError(f"symlink not allowed for {label}: {raw_path}")

    return real_path


def _validate_cache_file_path(path: str, repo_root: str | None) -> str:
    if repo_root is not None:
        return _resolve_contained_path(path, repo_root, label="cache file")
    if os.path.islink(path):
        raise ValueError(f"symlink not allowed for cache file: {path}")
    return path


def _safe_key(s: str) -> str:
    return "".join(c if (c.isalnum() or c in "-_.") else "_" for c in s)


def _cache_path(cache_dir: str, model_version: str, image_sha256: str) -> str:
    fname = f"{_safe_key(model_version)}_{_safe_key(image_sha256)}.json"
    return os.path.join(cache_dir, fname)


def _load_cached_record(
    cache_dir: str,
    model_version: str,
    image_sha256: str,
    repo_root: str | None = None,
) -> dict[str, Any] | None:
    if repo_root is not None:
        cache_dir = _resolve_contained_path(cache_dir, repo_root, label="cache_dir")
    elif os.path.islink(cache_dir):
        raise ValueError(f"symlink not allowed for cache_dir: {cache_dir}")

    p = _cache_path(cache_dir, model_version, image_sha256)
    p = _validate_cache_file_path(p, repo_root)
    if not os.path.exists(p):
        return None
    try:
        rec = _read_bounded_json_file(
            p, MAX_CACHE_RECORD_BYTES, label="cache record"
        )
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


def _save_cached_record(
    cache_dir: str,
    model_version: str,
    image_sha256: str,
    rec: dict[str, Any],
    repo_root: str | None = None,
) -> None:
    if repo_root is not None:
        cache_dir = _resolve_contained_path(cache_dir, repo_root, label="cache_dir")
    elif os.path.islink(cache_dir):
        raise ValueError(f"symlink not allowed for cache_dir: {cache_dir}")

    dst = _validate_cache_file_path(
        _cache_path(cache_dir, model_version, image_sha256),
        repo_root,
    )
    tmp = _validate_cache_file_path(f"{dst}.tmp.{os.getpid()}", repo_root)
    try:
        os.makedirs(cache_dir, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rec, f, separators=(",", ":"), sort_keys=True)
        os.replace(tmp, dst)
    except OSError:
        # Non-fatal if cache directory is read-only
        pass


def get_or_encode(
    image_path: str,
    sha256_hint: str,
    cache_dir: str,
    model_version: str,
    mem_cache: dict[tuple[str, str], dict[str, Any]],
    repo_root: str | None = None,
    sha_cache: dict[str, str] | None = None,
) -> tuple[dict[str, Any], bool]:
    if repo_root is not None:
        resolved_image = _resolve_contained_path(image_path, repo_root, label="image")
        resolved_cache = _resolve_contained_path(
            cache_dir, repo_root, label="cache_dir"
        )
    else:
        if os.path.islink(image_path):
            raise ValueError(f"symlink not allowed for image: {image_path}")
        if os.path.islink(cache_dir):
            raise ValueError(f"symlink not allowed for cache_dir: {cache_dir}")
        resolved_image = image_path
        resolved_cache = cache_dir

    canonical_key = os.path.realpath(resolved_image)
    if sha_cache is not None and canonical_key in sha_cache:
        actual_sha = sha_cache[canonical_key]
    else:
        actual_sha = compute_file_sha256(resolved_image)
        if sha_cache is not None:
            sha_cache[canonical_key] = actual_sha
    hint = sha256_hint.strip().lower() if sha256_hint else ""
    if hint and hint != actual_sha:
        raise ValueError(
            f"forged or mismatched sha256_hint for {image_path}: "
            f"hint={hint}, disk={actual_sha}"
        )
    sha = actual_sha
    key = (model_version, sha)
    if key in mem_cache:
        return mem_cache[key], True
    disk_rec = _load_cached_record(
        resolved_cache, model_version, sha, repo_root=repo_root
    )
    if disk_rec is not None:
        mem_cache[key] = disk_rec
        return disk_rec, True
    rec = encode_image_visual_features(
        resolved_image, sha, model_version, repo_root=repo_root
    )
    _save_cached_record(
        resolved_cache, model_version, sha, rec, repo_root=repo_root
    )
    mem_cache[key] = rec
    return rec, False


def run_single(args: argparse.Namespace) -> int:
    model_version = OFFLINE_MODEL_VERSION
    repo_root = getattr(args, "repo_root", "") or os.getcwd()
    raw_cache_dir = (
        args.cache_dir or os.environ.get("BS_VLM_CACHE_DIR", DEFAULT_CACHE_DIR)
    )
    negatives = [n.strip() for n in (args.negatives or "").split(",") if n.strip()]
    mem_cache: dict[tuple[str, str], dict[str, Any]] = {}
    try:
        cache_dir = _resolve_contained_path(
            raw_cache_dir, repo_root, label="cache_dir"
        )
        image_path = _resolve_contained_path(args.image, repo_root, label="image")
        rec, _ = get_or_encode(
            image_path,
            "",
            cache_dir,
            model_version,
            mem_cache,
            repo_root=repo_root,
        )
        sim, neg_hit = score_features_against_prompt(
            rec, image_path, args.prompt, negatives, args.seed, repo_root=repo_root
        )
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        VlmUnavailableError,
        Image.DecompressionBombError,
        UnidentifiedImageError,
    ) as exc:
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
    model_version = OFFLINE_MODEL_VERSION
    repo_root = getattr(args, "repo_root", "") or os.getcwd()
    try:
        manifest_path = _resolve_contained_path(
            args.manifest_batch, repo_root, label="manifest_batch"
        )
        payload = _read_bounded_json_file(
            manifest_path, MAX_MANIFEST_JSON_BYTES, label="manifest_batch"
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        sys.stderr.write(f"vlm_scorer batch read error: {exc}\n")
        return 1

    if not isinstance(payload, dict):
        sys.stderr.write("vlm_scorer batch error: payload must be a JSON object\n")
        return 1

    raw_seed = payload.get("seed", args.seed)
    if isinstance(raw_seed, bool) or not isinstance(raw_seed, int):
        sys.stderr.write("vlm_scorer batch error: 'seed' must be an integer\n")
        return 1
    seed = raw_seed

    raw_payload_cache = payload.get("cache_dir")
    if raw_payload_cache is not None and not isinstance(raw_payload_cache, str):
        sys.stderr.write("vlm_scorer batch error: 'cache_dir' must be a string\n")
        return 1

    raw_cache_dir = (
        raw_payload_cache
        or args.cache_dir
        or os.environ.get("BS_VLM_CACHE_DIR", DEFAULT_CACHE_DIR)
    )
    try:
        cache_dir = _resolve_contained_path(
            raw_cache_dir, repo_root, label="cache_dir"
        )
    except ValueError as exc:
        sys.stderr.write(f"vlm_scorer batch error: {exc}\n")
        return 1

    items = payload.get("items", [])
    if not isinstance(items, list):
        sys.stderr.write("vlm_scorer batch error: 'items' must be a list\n")
        return 1

    mem_cache: dict[tuple[str, str], dict[str, Any]] = {}
    sha_cache: dict[str, str] = {}
    results: list[dict[str, Any]] = []
    unique_encoded = 0
    cache_hits = 0

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            sys.stderr.write(
                f"vlm_scorer batch error: item[{idx}] must be a JSON object\n"
            )
            return 1
        shot_id = str(item.get("shot_id", ""))
        raw_image = item.get("image", "")
        if not isinstance(raw_image, str) or not raw_image.strip():
            sys.stderr.write(
                f"vlm_scorer batch error on shot '{shot_id}': "
                "'image' must be a non-empty string\n"
            )
            return 1
        image_path = raw_image
        sha_hint = str(item.get("sha256", ""))
        prompt = str(item.get("prompt", ""))
        raw_negs = item.get("negatives", [])
        negatives = (
            [str(n) for n in raw_negs] if isinstance(raw_negs, list) else []
        )
        try:
            resolved_image = _resolve_contained_path(
                image_path, repo_root, label="image"
            )
            rec, was_cached = get_or_encode(
                resolved_image,
                sha_hint,
                cache_dir,
                model_version,
                mem_cache,
                repo_root=repo_root,
                sha_cache=sha_cache,
            )
            if was_cached:
                cache_hits += 1
            else:
                unique_encoded += 1
            sim, neg_hit = score_features_against_prompt(
                rec, resolved_image, prompt, negatives, seed, repo_root=repo_root
            )
            results.append({
                "shot_id": shot_id,
                "image": image_path,
                "similarity": sim,
                "negative_hit": neg_hit,
                "cached": was_cached,
            })
        except (
            OSError,
            ValueError,
            TypeError,
            KeyError,
            VlmUnavailableError,
            Image.DecompressionBombError,
            UnidentifiedImageError,
        ) as exc:
            sys.stderr.write(
                f"vlm_scorer error on shot '{shot_id}' ({image_path}): {exc}\n"
            )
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
    parser = argparse.ArgumentParser(
        description="Deterministic local VLM visual-semantic scorer for bs"
    )
    parser.add_argument(
        "--image", default="", help="Path to single PNG/JPEG image to score"
    )
    parser.add_argument(
        "--prompt", default="", help="Text prompt describing expected shot content"
    )
    parser.add_argument(
        "--negatives", default="", help="Comma-separated negative exclusion terms"
    )
    parser.add_argument(
        "--seed", type=int, default=DEFAULT_SEED, help="Deterministic seed"
    )
    parser.add_argument(
        "--cache-dir", default="", help="Override embedding cache directory"
    )
    parser.add_argument(
        "--repo-root",
        default="",
        help="Workspace root directory for path containment (defaults to cwd)",
    )
    parser.add_argument(
        "--manifest-batch", default="", help="Path to batch JSON request file"
    )
    parser.add_argument(
        "--json", action="store_true", help="Emit JSON output (always JSON)"
    )
    args = parser.parse_args()

    if args.manifest_batch:
        return run_batch(args)
    if args.image:
        return run_single(args)
    sys.stderr.write(
        "Usage: vlm_scorer.py (--image <path> --prompt <text> "
        "| --manifest-batch <json>)\n"
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
