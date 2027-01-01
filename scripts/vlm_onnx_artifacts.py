#!/usr/bin/env python3
"""Pinned ONNX SigLIP artifact verification, containment, and safe download helpers."""

from __future__ import annotations

import hashlib
import os
import stat
import sys
from pathlib import Path
from urllib import parse as _urlparse
from urllib import request as _urlreq

MODEL_SUBDIR = "siglip-base-patch16-224-int8"
HF_COMMIT = "4649052661e53c7000355844105f8a1792088239"
HF_BASE_URL = (
    f"https://huggingface.co/Xenova/siglip-base-patch16-224/resolve/{HF_COMMIT}"
)
PINNED_ARTIFACTS: tuple[tuple[str, str, str], ...] = (
    (
        "vision_model_int8.onnx",
        f"{HF_BASE_URL}/onnx/vision_model_int8.onnx",
        "6d00762fcb4aef9bdee1b886fcccc7df466f9eae321e180f97d88e24fa13ac72",
    ),
    (
        "text_model_int8.onnx",
        f"{HF_BASE_URL}/onnx/text_model_int8.onnx",
        "9cb5102160e2a2b90c0a999ed6c2b4090865c9d5aa08f09cd10993ad9b38bd5f",
    ),
    (
        "tokenizer.json",
        f"{HF_BASE_URL}/tokenizer.json",
        "4a17c975210be5ab4c36b47d8dae4eefb866dbfb1e676e394aad85dc30a3ae08",
    ),
)

MAX_TEXT_CACHE_BYTES = 16 * 1024 * 1024
DEFAULT_MAX_ARTIFACT_BYTES = 150 * 1024 * 1024
MAX_ARTIFACT_BYTES: dict[str, int] = {
    "vision_model_int8.onnx": 150 * 1024 * 1024,
    "text_model_int8.onnx": 150 * 1024 * 1024,
    "tokenizer.json": 16 * 1024 * 1024,
}
ALLOWED_DOWNLOAD_HOST_SUFFIXES: tuple[str, ...] = ("huggingface.co", "hf.co")
_SCRIPT_REPO_ROOT = Path(__file__).resolve().parents[1]


class VlmUnavailableError(RuntimeError):
    """Raised when ONNX Runtime or pinned SigLIP artifacts are unavailable."""


def _is_allowed_download_url(url: str) -> bool:
    p = _urlparse.urlparse(url)
    host = (p.hostname or "").lower().rstrip(".")
    return (
        p.scheme.lower() == "https"
        and bool(host)
        and any(
            host == s or host.endswith(f".{s}")
            for s in ALLOWED_DOWNLOAD_HOST_SUFFIXES
        )
    )


class _SafeRedirectHandler(_urlreq.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved = _urlparse.urljoin(req.full_url, newurl)
        if not _is_allowed_download_url(resolved):
            raise ValueError(f"refusing disallowed redirect target: {resolved}")
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def _open_regular_nofollow(path: Path, max_bytes: int) -> bytes:
    try:
        fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        raise VlmUnavailableError(f"vlm_unavailable: open {path}: {exc}") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise VlmUnavailableError(f"vlm_unavailable: not a regular file: {path}")
        if st.st_size > max_bytes:
            raise VlmUnavailableError(f"vlm_unavailable: {path} exceeds {max_bytes}")
        chunks, total = [], 0
        with os.fdopen(fd, "rb", closefd=False) as f:
            while chunk := f.read(1024 * 1024):
                if (total := total + len(chunk)) > max_bytes:
                    raise VlmUnavailableError(f"vlm_unavailable: {path} exceeded cap")
                chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _read_verified_artifact_bytes(
    md: Path,
    fn: str,
    expected: str,
    *,
    max_artifact_bytes: dict[str, int] | None = None,
) -> bytes:
    p = md / fn
    if p.is_symlink():
        raise VlmUnavailableError(f"vlm_unavailable: symlink not allowed: {p}")
    caps = MAX_ARTIFACT_BYTES if max_artifact_bytes is None else max_artifact_bytes
    cap = caps.get(fn, DEFAULT_MAX_ARTIFACT_BYTES)
    data = _open_regular_nofollow(p, cap)
    if (actual := hashlib.sha256(data).hexdigest()) != expected:
        raise VlmUnavailableError(
            f"vlm_unavailable: SHA-256 mismatch for {fn}: "
            f"expected={expected}, actual={actual}"
        )
    return data


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _validate_model_dir_path(model_dir: Path, repo_root: str | None = None) -> Path:
    if model_dir.is_symlink():
        raise VlmUnavailableError(f"vlm_unavailable: symlink model dir: {model_dir}")
    if repo_root is not None and not model_dir.is_absolute():
        real_root = Path(repo_root).resolve()
        candidate = (real_root / model_dir).resolve()
        try:
            candidate.relative_to(real_root)
        except ValueError as exc:
            raise VlmUnavailableError(
                f"vlm_unavailable: BS_VLM_MODEL_DIR escapes repo_root: {model_dir}"
            ) from exc
        model_dir = candidate
    for p in (model_dir, *model_dir.parents):
        if p.is_symlink():
            raise VlmUnavailableError(f"vlm_unavailable: symlink in path: {p}")
    return model_dir


def resolve_model_dir(repo_root: str | None = None) -> Path:
    env_dir = os.environ.get("BS_VLM_MODEL_DIR", "").strip()
    if env_dir:
        return _validate_model_dir_path(Path(env_dir), repo_root=repo_root)
    if repo_root:
        cand = Path(repo_root) / ".blood-cache" / "vlm-models" / MODEL_SUBDIR
        if cand.is_dir():
            return _validate_model_dir_path(cand, repo_root=repo_root)
    return _SCRIPT_REPO_ROOT / ".blood-cache" / "vlm-models" / MODEL_SUBDIR


def verify_pinned_artifacts(
    model_dir: Path,
    *,
    pinned_artifacts: tuple[tuple[str, str, str], ...] = PINNED_ARTIFACTS,
    max_artifact_bytes: dict[str, int] | None = None,
) -> None:
    if model_dir.is_symlink() or not model_dir.is_dir():
        raise VlmUnavailableError(f"vlm_unavailable: model dir missing: {model_dir}")
    for filename, _url, expected_sha in pinned_artifacts:
        _read_verified_artifact_bytes(
            model_dir, filename, expected_sha, max_artifact_bytes=max_artifact_bytes
        )


def setup_pinned_models_with(
    model_dir: Path,
    *,
    pinned_artifacts: tuple[tuple[str, str, str], ...] = PINNED_ARTIFACTS,
    max_artifact_bytes: dict[str, int] | None = None,
) -> int:
    model_dir.mkdir(parents=True, exist_ok=True)
    opener = _urlreq.build_opener(_SafeRedirectHandler)
    caps = MAX_ARTIFACT_BYTES if max_artifact_bytes is None else max_artifact_bytes
    for fn, url, expected_sha in pinned_artifacts:
        dst = model_dir / fn
        if dst.is_file() and not dst.is_symlink():
            if _sha256_file(dst) == expected_sha:
                continue
            dst.unlink()
        if not _is_allowed_download_url(url):
            raise ValueError(f"refusing disallowed artifact URL: {url}")
        cap = caps.get(fn, DEFAULT_MAX_ARTIFACT_BYTES)
        tmp = model_dir / f".{fn}.tmp.{os.getpid()}"
        req = _urlreq.Request(url, headers={"User-Agent": "BloodshotSetup/1.0"})  # noqa: S310
        hasher, total = hashlib.sha256(), 0
        try:
            with opener.open(req, timeout=180) as resp, open(tmp, "wb") as out_f:
                while chunk := resp.read(1024 * 1024):
                    if (total := total + len(chunk)) > cap:
                        sys.stderr.write(f"ERROR: {fn} exceeded byte cap ({cap})\n")
                        return 1
                    hasher.update(chunk)
                    out_f.write(chunk)
            if (actual := hasher.hexdigest()) != expected_sha:
                sys.stderr.write(f"ERROR: SHA-256 mismatch for {fn}: {actual}\n")
                return 1
            os.replace(tmp, dst)
        finally:
            tmp.unlink(missing_ok=True)
    return 0
