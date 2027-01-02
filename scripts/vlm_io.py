#!/usr/bin/env python3
"""Leaf stdlib-only IO, containment, SHA-256, and L2 helpers for VLM scripts."""

from __future__ import annotations

import contextlib
import errno
import hashlib
import json
import math
import os
import stat
import tempfile
from collections.abc import Iterable, Iterator
from typing import IO, Any

CHUNK_SIZE_BYTES = 1024 * 1024


@contextlib.contextmanager
def open_regular_nofollow_reader(
    path: str | os.PathLike[str],
    max_bytes: int,
    *,
    label: str = "file",
) -> Iterator[IO[bytes]]:
    """Open a regular file once via O_NOFOLLOW|O_NONBLOCK and os.fstat byte cap."""
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        fd = os.open(os.fspath(path), flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValueError(f"symlink not allowed for {label}: {path}") from exc
        raise
    fp: IO[bytes] | None = None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"{label} is not a regular file: {path}")
        if st.st_size > max_bytes:
            raise ValueError(
                f"{label} ({st.st_size} B) exceeds byte cap ({max_bytes} B): {path}"
            )
        fp = os.fdopen(fd, "rb")
    except BaseException:
        if fp is None:
            os.close(fd)
        else:
            fp.close()
        raise
    try:
        yield fp
    finally:
        fp.close()


def open_regular_nofollow_bytes(
    path: str | os.PathLike[str],
    max_bytes: int,
    *,
    label: str = "file",
) -> bytes:
    """Read a regular file via O_NOFOLLOW|O_NONBLOCK, os.fstat, and bounded chunks."""
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        fd = os.open(os.fspath(path), flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValueError(f"symlink not allowed for {label}: {path}") from exc
        raise
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"{label} is not a regular file: {path}")
        if st.st_size > max_bytes:
            raise ValueError(
                f"{label} ({st.st_size} B) exceeds byte cap ({max_bytes} B)"
            )
        chunks: list[bytes] = []
        total = 0
        with os.fdopen(fd, "rb", closefd=False) as f:
            while chunk := f.read(CHUNK_SIZE_BYTES):
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError(
                        f"{label} exceeded byte cap ({max_bytes} B): {path}"
                    )
                chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def read_bounded_json_file(
    path: str | os.PathLike[str],
    max_bytes: int,
    *,
    label: str = "file",
) -> Any:
    """Read and parse a UTF-8 JSON file using O_NOFOLLOW and bounded chunked IO."""
    raw = open_regular_nofollow_bytes(path, max_bytes, label=label)
    return json.loads(raw.decode("utf-8"))


def canonical_repo_root(repo_root: str | None) -> tuple[str, str]:
    """Return (abspath, realpath) for repo_root after checking it is a directory."""
    raw_root = repo_root if repo_root else os.getcwd()
    abs_root = os.path.abspath(raw_root)
    real_root = os.path.realpath(abs_root)
    if not os.path.isdir(real_root):
        raise ValueError(f"repo-root is not an existing directory: {raw_root}")
    return abs_root, real_root


def resolve_contained_path(
    raw_path: str,
    repo_root: str | None,
    *,
    label: str = "path",
) -> str:
    """Resolve raw_path strictly within repo_root, rejecting escapes and symlinks."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError(f"invalid {label} path")
    abs_root, real_root = canonical_repo_root(repo_root)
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


def validate_cache_file_path(path: str, repo_root: str | None) -> str:
    """Validate a cache file path against repo_root containment and symlinks."""
    if repo_root is not None:
        return resolve_contained_path(path, repo_root, label="cache file")
    if os.path.islink(path):
        raise ValueError(f"symlink not allowed for cache file: {path}")
    return path


def sha256_file_chunked(
    path: str | os.PathLike[str],
    *,
    chunk_size: int = CHUNK_SIZE_BYTES,
    max_bytes: int | None = None,
    label: str = "file",
) -> str:
    """Compute lowercase hex SHA-256 of a regular file via O_NOFOLLOW|O_NONBLOCK."""
    flags = (
        os.O_RDONLY
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    try:
        fd = os.open(os.fspath(path), flags)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise ValueError(f"symlink not allowed for {label}: {path}") from exc
        raise
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(f"{label} is not a regular file: {path}")
        if max_bytes is not None and st.st_size > max_bytes:
            raise ValueError(
                f"{label} ({st.st_size} B) exceeds byte cap ({max_bytes} B): {path}"
            )
        hasher = hashlib.sha256()
        total = 0
        with os.fdopen(fd, "rb", closefd=False) as f:
            while chunk := f.read(chunk_size):
                total += len(chunk)
                if max_bytes is not None and total > max_bytes:
                    raise ValueError(
                        f"{label} exceeded byte cap ({max_bytes} B): {path}"
                    )
                hasher.update(chunk)
        return hasher.hexdigest()
    finally:
        os.close(fd)


@contextlib.contextmanager
def open_atomic_temp_writer(
    dst: str | os.PathLike[str],
    *,
    prefix: str = ".atomic_",
) -> Iterator[tuple[IO[bytes], str]]:
    """Open an unpredictable temp file in dst's dir and unlink it on exit if unused."""
    dst_path = os.fspath(dst)
    parent = os.path.dirname(dst_path) or "."
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=parent, prefix=prefix, delete=False
        ) as tmp_f:
            tmp_path = tmp_f.name
            yield tmp_f, tmp_path
    finally:
        if tmp_path:
            with contextlib.suppress(FileNotFoundError):
                os.unlink(tmp_path)


def atomic_write_bytes(
    dst: str | os.PathLike[str],
    data: bytes,
    *,
    prefix: str = ".atomic_",
) -> None:
    """Atomically write bytes to dst using an unpredictable temporary file."""
    dst_path = os.fspath(dst)
    with open_atomic_temp_writer(dst_path, prefix=prefix) as (tmp_f, tmp_path):
        tmp_f.write(data)
        tmp_f.flush()
        os.replace(tmp_path, dst_path)


def atomic_write_text(
    dst: str | os.PathLike[str],
    text: str,
    *,
    encoding: str = "utf-8",
    prefix: str = ".atomic_",
) -> None:
    """Atomically write UTF-8 text to dst using an unpredictable temporary file."""
    atomic_write_bytes(dst, text.encode(encoding), prefix=prefix)


def l2_normalize(vec: Iterable[float]) -> list[float]:
    """L2-normalize a vector with 1e-12 zero-guard and 6-decimal rounding."""
    vals = [float(v) for v in vec]
    norm = math.sqrt(sum(v * v for v in vals))
    if norm <= 1e-12:
        return [0.0] * len(vals)
    return [round(v / norm, 6) for v in vals]
