#!/usr/bin/env python3
"""Deterministic local VLM visual-semantic scorer for Bloodshot Studio (bs)."""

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

from vlm_onnx_backend import ONNX_MODEL_VERSION, VlmUnavailableError, get_runtime  # noqa: E402
from vlm_scorer_features import (  # noqa: E402
    DEFAULT_MAX_IMAGE_BYTES, DEFAULT_MAX_PLATE_BYTES, GRID_H, GRID_W,
    MAX_IMAGE_FILE_BYTES, _check_image_file_size, _check_negative_exclusions,
    _compute_basic_pixel_stats, _extract_png_text_meta, _l2_normalize,
    compute_file_sha256, encode_image_visual_features, score_features_against_prompt,
)

__all__ = [
    "DEFAULT_CACHE_DIR", "DEFAULT_MAX_IMAGE_BYTES", "DEFAULT_MAX_PLATE_BYTES",
    "DEFAULT_SEED", "GRID_H", "GRID_W", "MAX_CACHE_RECORD_BYTES",
    "MAX_IMAGE_FILE_BYTES", "MAX_MANIFEST_JSON_BYTES", "OFFLINE_MODEL_VERSION",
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
_SCORER_ERRORS = (
    OSError, ValueError, TypeError, KeyError,
    VlmUnavailableError, Image.DecompressionBombError, UnidentifiedImageError,
)


def _read_bounded_json_file(path: str, max_bytes: int, *, label: str) -> Any:
    st = os.stat(path)
    if not stat.S_ISREG(st.st_mode):
        raise ValueError(f"{label} is not a regular file: {path}")
    if st.st_size > max_bytes:
        raise ValueError(f"{label} ({st.st_size} B) exceeds byte cap ({max_bytes} B)")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _canonical_repo_root(repo_root: str | None) -> tuple[str, str]:
    raw_root = repo_root if repo_root else os.getcwd()
    abs_root = os.path.abspath(raw_root)
    real_root = os.path.realpath(abs_root)
    if not os.path.isdir(real_root):
        raise ValueError(f"repo-root is not an existing directory: {raw_root}")
    return abs_root, real_root


def _resolve_contained_path(raw_path: str, repo_root: str | None, *, label: str) -> str:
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
            raise ValueError(f"{label} traverses symlink or escapes root: {raw_path}")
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
    return os.path.join(
        cache_dir, f"{_safe_key(model_version)}_{_safe_key(image_sha256)}.json"
    )


def _resolve_cache_target(
    cache_dir: str, mv: str, sha: str, repo_root: str | None
) -> tuple[str, str]:
    if repo_root is not None:
        cache_dir = _resolve_contained_path(cache_dir, repo_root, label="cache_dir")
    elif os.path.islink(cache_dir):
        raise ValueError(f"symlink not allowed for cache_dir: {cache_dir}")
    p = _validate_cache_file_path(_cache_path(cache_dir, mv, sha), repo_root)
    return cache_dir, p


def _load_cached_record(
    cache_dir: str, mv: str, sha: str, repo_root: str | None = None
) -> dict[str, Any] | None:
    _, p = _resolve_cache_target(cache_dir, mv, sha, repo_root)
    if not os.path.exists(p):
        return None
    try:
        rec = _read_bounded_json_file(p, MAX_CACHE_RECORD_BYTES, label="cache record")
        if (
            isinstance(rec, dict)
            and rec.get("model_version") == mv
            and rec.get("image_sha256") == sha
            and isinstance(rec.get("embedding"), list)
            and isinstance(rec.get("stats"), dict)
        ):
            return rec
    except (OSError, json.JSONDecodeError, ValueError, TypeError):
        return None
    return None


def _save_cached_record(
    cache_dir: str, mv: str, sha: str, rec: dict[str, Any], repo_root: str | None = None
) -> None:
    cdir, dst = _resolve_cache_target(cache_dir, mv, sha, repo_root)
    tmp = _validate_cache_file_path(f"{dst}.tmp.{os.getpid()}", repo_root)
    try:
        os.makedirs(cdir, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rec, f, separators=(",", ":"), sort_keys=True)
        os.replace(tmp, dst)
    except OSError:
        pass


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _load_preverified_digests(
    digests_path: str | None, repo_root: str | None
) -> dict[str, dict[str, Any]]:
    if not digests_path or not digests_path.strip():
        return {}
    res = _resolve_contained_path(digests_path, repo_root, label="plate_digests")
    raw = _read_bounded_json_file(res, MAX_MANIFEST_JSON_BYTES, label="plate_digests")
    if not isinstance(raw, dict):
        raise ValueError("plate_digests must be a JSON object")
    entries = raw.get("plates", raw)
    if not isinstance(entries, dict):
        raise ValueError("plate_digests 'plates' must be a JSON object")
    out: dict[str, dict[str, Any]] = {}
    for k, v in entries.items():
        if not isinstance(k, str) or not isinstance(v, dict):
            continue
        sha = v.get("sha256", "")
        if not isinstance(sha, str) or len(sha) != 64:
            continue
        if not all(_is_int(v.get(f)) for f in ("st_size", "st_mtime_ns", "st_ino")):
            continue
        try:
            c = _resolve_contained_path(k, repo_root, label="plate_digests entry")
            canon = os.path.realpath(c)
        except ValueError:
            continue
        out[canon] = {
            "sha256": sha.lower(), "st_size": v["st_size"],
            "st_mtime_ns": v["st_mtime_ns"], "st_ino": v["st_ino"],
        }
    return out


def _resolve_image_sha256(
    resolved_image: str,
    sha_cache: dict[str, str] | None = None,
    preverified: dict[str, dict[str, Any]] | None = None,
) -> str:
    ck = os.path.realpath(resolved_image)
    if sha_cache is not None and ck in sha_cache:
        return sha_cache[ck]
    if preverified and ck in preverified:
        _check_image_file_size(resolved_image)
        st, pv = os.lstat(resolved_image), preverified[ck]
        if (
            stat.S_ISREG(st.st_mode)
            and st.st_size == pv["st_size"]
            and st.st_mtime_ns == pv["st_mtime_ns"]
            and st.st_ino == pv["st_ino"]
        ):
            if sha_cache is not None:
                sha_cache[ck] = pv["sha256"]
            return pv["sha256"]
    actual_sha = compute_file_sha256(resolved_image)
    if sha_cache is not None:
        sha_cache[ck] = actual_sha
    return actual_sha


def _encode_uncached_batch(
    uncached: list[tuple[str, str]],
    cache_dir: str,
    mv: str,
    mem_cache: dict[tuple[str, str], dict[str, Any]],
    repo_root: str | None = None,
    batch_size: int = 8,
) -> None:
    if not uncached:
        return
    rt, step = get_runtime(repo_root), max(1, int(batch_size))
    for start in range(0, len(uncached), step):
        chunk, rgbs, stats_list = uncached[start : start + step], [], []
        for img_path, _sha in chunk:
            _check_image_file_size(img_path)
            with Image.open(img_path) as raw_im:
                w, h = raw_im.size
                if w <= 0 or h <= 0:
                    raise ValueError(f"invalid image dimensions: {w}x{h}")
                limit = Image.MAX_IMAGE_PIXELS
                if limit is not None and w * h > limit:
                    raise Image.DecompressionBombError(
                        f"image size ({w * h} px) exceeds {limit}"
                    )
                rgb = raw_im.convert("RGB")
                meta = _extract_png_text_meta(raw_im)
                stats_list.append(_compute_basic_pixel_stats(rgb, w, h, meta))
                rgbs.append(rgb)
        embs = rt.encode_images_pil(rgbs, batch_size=step)
        for (_p, sha), emb, st in zip(chunk, embs, stats_list, strict=True):
            rec = {
                "model_version": mv, "image_sha256": sha,
                "embedding": emb, "stats": st,
            }
            _save_cached_record(cache_dir, mv, sha, rec, repo_root=repo_root)
            mem_cache[(mv, sha)] = rec


def get_or_encode(
    image_path: str,
    sha256_hint: str,
    cache_dir: str,
    model_version: str,
    mem_cache: dict[tuple[str, str], dict[str, Any]],
    repo_root: str | None = None,
    sha_cache: dict[str, str] | None = None,
    preverified: dict[str, dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], bool]:
    if repo_root is not None:
        res_img = _resolve_contained_path(image_path, repo_root, label="image")
        res_cache = _resolve_contained_path(cache_dir, repo_root, label="cache_dir")
    else:
        if os.path.islink(image_path):
            raise ValueError(f"symlink not allowed for image: {image_path}")
        if os.path.islink(cache_dir):
            raise ValueError(f"symlink not allowed for cache_dir: {cache_dir}")
        res_img, res_cache = image_path, cache_dir
    sha = _resolve_image_sha256(res_img, sha_cache=sha_cache, preverified=preverified)
    hint = sha256_hint.strip().lower() if sha256_hint else ""
    if hint and hint != sha:
        raise ValueError(
            f"forged or mismatched sha256_hint for {image_path}: "
            f"hint={hint}, disk={sha}"
        )
    key = (model_version, sha)
    if key in mem_cache:
        return mem_cache[key], True
    disk = _load_cached_record(res_cache, model_version, sha, repo_root=repo_root)
    if disk is not None:
        mem_cache[key] = disk
        return disk, True
    rec = encode_image_visual_features(res_img, sha, model_version, repo_root=repo_root)
    _save_cached_record(res_cache, model_version, sha, rec, repo_root=repo_root)
    mem_cache[key] = rec
    return rec, False


def run_single(args: argparse.Namespace) -> int:
    mv = OFFLINE_MODEL_VERSION
    repo_root = getattr(args, "repo_root", "") or os.getcwd()
    raw_cd = args.cache_dir or os.environ.get("BS_VLM_CACHE_DIR", DEFAULT_CACHE_DIR)
    negatives = [n.strip() for n in (args.negatives or "").split(",") if n.strip()]
    mem_cache: dict[tuple[str, str], dict[str, Any]] = {}
    try:
        cache_dir = _resolve_contained_path(raw_cd, repo_root, label="cache_dir")
        image_path = _resolve_contained_path(args.image, repo_root, label="image")
        rec, _ = get_or_encode(
            image_path, "", cache_dir, mv, mem_cache, repo_root=repo_root
        )
        sim, neg_hit = score_features_against_prompt(
            rec, image_path, args.prompt, negatives, args.seed, repo_root=repo_root
        )
    except _SCORER_ERRORS as exc:
        sys.stderr.write(f"vlm_scorer error: {exc}\n")
        return 1
    out = {"similarity": sim, "negative_hit": neg_hit, "model_version": mv}
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
    return 0


def run_batch(args: argparse.Namespace) -> int:
    mv = OFFLINE_MODEL_VERSION
    repo_root = getattr(args, "repo_root", "") or os.getcwd()
    try:
        mp = _resolve_contained_path(
            args.manifest_batch, repo_root, label="manifest_batch"
        )
        payload = _read_bounded_json_file(
            mp, MAX_MANIFEST_JSON_BYTES, label="manifest_batch"
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        sys.stderr.write(f"vlm_scorer batch read error: {exc}\n")
        return 1
    if not isinstance(payload, dict):
        sys.stderr.write("vlm_scorer batch error: payload must be a JSON object\n")
        return 1
    seed = payload.get("seed", args.seed)
    if not _is_int(seed):
        sys.stderr.write("vlm_scorer batch error: 'seed' must be an integer\n")
        return 1
    raw_pc = payload.get("cache_dir")
    if raw_pc is not None and not isinstance(raw_pc, str):
        sys.stderr.write("vlm_scorer batch error: 'cache_dir' must be a string\n")
        return 1
    raw_cd = raw_pc or args.cache_dir or os.environ.get(
        "BS_VLM_CACHE_DIR", DEFAULT_CACHE_DIR
    )
    items = payload.get("items", [])
    if not isinstance(items, list):
        sys.stderr.write("vlm_scorer batch error: 'items' must be a list\n")
        return 1
    raw_dig = getattr(args, "plate_digests", "") or payload.get("plate_digests", "")
    if raw_dig is not None and not isinstance(raw_dig, str):
        sys.stderr.write("vlm_scorer batch error: 'plate_digests' must be a string\n")
        return 1
    try:
        cache_dir = _resolve_contained_path(raw_cd, repo_root, label="cache_dir")
        preverified = _load_preverified_digests(raw_dig, repo_root)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        sys.stderr.write(f"vlm_scorer batch error: {exc}\n")
        return 1

    mem_cache: dict[tuple[str, str], dict[str, Any]] = {}
    sha_cache: dict[str, str] = {}
    prepared: list[tuple[str, str, str, str, str, list[str], bool]] = []
    uncached_unique: list[tuple[str, str]] = []
    queued_shas: set[str] = set()
    unique_encoded = cache_hits = 0

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            sys.stderr.write(f"vlm_scorer error: item[{idx}] must be a JSON object\n")
            return 1
        sid, raw_img = str(item.get("shot_id", "")), item.get("image", "")
        if not isinstance(raw_img, str) or not raw_img.strip():
            sys.stderr.write(f"vlm_scorer error on '{sid}': invalid 'image'\n")
            return 1
        raw_negs = item.get("negatives", [])
        if not isinstance(raw_negs, list) or any(
            not isinstance(n, str) for n in raw_negs
        ):
            sys.stderr.write(
                f"vlm_scorer error on '{sid}': 'negatives' must be a list of strings\n"
            )
            return 1
        sha_hint, prompt = str(item.get("sha256", "")), str(item.get("prompt", ""))
        try:
            res_img = _resolve_contained_path(raw_img, repo_root, label="image")
            sha = _resolve_image_sha256(
                res_img, sha_cache=sha_cache, preverified=preverified
            )
            hint = sha_hint.strip().lower() if sha_hint else ""
            if hint and hint != sha:
                raise ValueError(
                    f"forged or mismatched sha256_hint for {raw_img}: "
                    f"hint={hint}, disk={sha}"
                )
            key = (mv, sha)
            was_cached = key in mem_cache
            if not was_cached:
                disk = _load_cached_record(cache_dir, mv, sha, repo_root=repo_root)
                if disk is not None:
                    mem_cache[key] = disk
                    was_cached = True
                elif sha not in queued_shas:
                    queued_shas.add(sha)
                    uncached_unique.append((res_img, sha))
                else:
                    was_cached = True
            cache_hits += int(was_cached)
            unique_encoded += int(not was_cached)
            prepared.append(
                (sid, raw_img, res_img, sha, prompt, list(raw_negs), was_cached)
            )
        except _SCORER_ERRORS as exc:
            sys.stderr.write(f"vlm_scorer error on '{sid}' ({raw_img}): {exc}\n")
            return 1

    results: list[dict[str, Any]] = []
    rt, prev_defer = None, False
    try:
        if uncached_unique:
            _encode_uncached_batch(
                uncached_unique, cache_dir, mv, mem_cache, repo_root=repo_root
            )
        if prepared:
            rt = get_runtime(repo_root)
            prev_defer = rt._defer_text_cache_flush
            rt._defer_text_cache_flush = True
        for sid, img_p, res_img, sha, prompt, negs, was_cached in prepared:
            sim, neg_hit = score_features_against_prompt(
                mem_cache[(mv, sha)], res_img, prompt, negs, seed, repo_root=repo_root
            )
            results.append({
                "shot_id": sid, "image": img_p, "similarity": sim,
                "negative_hit": neg_hit, "cached": was_cached,
            })
    except _SCORER_ERRORS as exc:
        sys.stderr.write(f"vlm_scorer batch error: {exc}\n")
        return 1
    finally:
        if rt is not None:
            rt._defer_text_cache_flush = prev_defer
            rt.flush_text_cache()

    out = {
        "model_version": mv, "seed": seed, "unique_images_encoded": unique_encoded,
        "cache_hits": cache_hits, "results": results,
    }
    sys.stdout.write(json.dumps(out, separators=(",", ":")) + "\n")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Deterministic local VLM semantic scorer")
    for flag, h in (
        ("--image", "Single PNG/JPEG image"), ("--prompt", "Expected shot prompt"),
        ("--negatives", "Comma-separated negatives"), ("--cache-dir", "Cache dir"),
        ("--repo-root", "Workspace root"), ("--manifest-batch", "Batch JSON file"),
        ("--plate-digests", "Stat-validated digests JSON"),
    ):
        p.add_argument(flag, default="", help=h)
    p.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Deterministic seed")
    p.add_argument("--json", action="store_true", help="Emit JSON output")
    args = p.parse_args()
    if args.manifest_batch:
        return run_batch(args)
    if args.image:
        return run_single(args)
    sys.stderr.write(
        "Usage: vlm_scorer.py (--image <path> --prompt <text>"
        " | --manifest-batch <json>)\n"
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
