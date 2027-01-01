"""Shared test helpers for VLM scorer and SigLIP calibration tests."""

from __future__ import annotations

import argparse
import importlib.util
import json
import struct
import sys
import types
import zlib
from pathlib import Path
from typing import Any

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"


def _load_script_module(name: str, filename: str) -> types.ModuleType:
    scripts_str = str(SCRIPTS_DIR)
    if scripts_str not in sys.path:
        sys.path.insert(0, scripts_str)
    existing = sys.modules.get(name)
    if isinstance(existing, types.ModuleType):
        return existing
    module_path = SCRIPTS_DIR / filename
    spec = importlib.util.spec_from_file_location(name, module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_vlm_scorer() -> types.ModuleType:
    return _load_script_module("vlm_scorer", "vlm_scorer.py")


def load_vlm_onnx() -> types.ModuleType:
    return _load_script_module("vlm_onnx_backend", "vlm_onnx_backend.py")


def load_vlm_scorer_features() -> types.ModuleType:
    return _load_script_module("vlm_scorer_features", "vlm_scorer_features.py")


def make_textured_image(path: Path, width: int = 128, height: int = 72) -> Path:
    im = Image.new("RGB", (width, height))
    px = im.load()
    assert px is not None
    for y in range(height):
        for x in range(width):
            r = (x * 7 + y * 3) % 256
            g = (x * 3 + y * 11) % 256
            b = (x * 5 + y * 5 + ((x ^ y) & 63)) % 256
            px[x, y] = (r, g, b)
    im.save(path, format="PNG")
    return path


def make_solid_image(
    path: Path, rgb: tuple[int, int, int], width: int = 64, height: int = 36
) -> Path:
    im = Image.new("RGB", (width, height), color=rgb)
    im.save(path, format="PNG")
    return path


def make_png_with_ihdr_dims(path: Path, width: int, height: int) -> Path:
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\x00\x00\x00")
    payload = sig + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    path.write_bytes(payload)
    return path


def write_batch_json(path: Path, payload: dict[str, Any]) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def make_single_args(
    image: Path | str,
    cache_dir: Path | str,
    repo_root: Path | str,
    *,
    prompt: str = "test",
    negatives: str = "",
    seed: int = 20261230,
    json_out: bool = True,
) -> argparse.Namespace:
    return argparse.Namespace(
        image=str(image),
        prompt=prompt,
        negatives=negatives,
        seed=seed,
        cache_dir=str(cache_dir),
        repo_root=str(repo_root),
        json=json_out,
    )


def make_batch_args(
    batch_file: Path | str,
    cache_dir: Path | str,
    repo_root: Path | str,
    *,
    seed: int = 20261230,
    json_out: bool = True,
) -> argparse.Namespace:
    return argparse.Namespace(
        batch=str(batch_file),
        seed=seed,
        cache_dir=str(cache_dir),
        repo_root=str(repo_root),
        json=json_out,
    )
