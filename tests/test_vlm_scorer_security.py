"""Security, containment, and input validation tests for scripts/vlm_scorer.py."""

from __future__ import annotations

import argparse
import importlib.util
import json
import struct
import sys
import types
import zlib
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_vlm_scorer() -> types.ModuleType:
    module_path = REPO_ROOT / "scripts" / "vlm_scorer.py"
    spec = importlib.util.spec_from_file_location("vlm_scorer", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["vlm_scorer"] = module
    spec.loader.exec_module(module)
    return module


vlm_scorer = _load_vlm_scorer()


def _make_textured_image(path: Path, width: int = 128, height: int = 72) -> Path:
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


def _make_solid_image(
    path: Path, rgb: tuple[int, int, int], width: int = 64, height: int = 36
) -> Path:
    im = Image.new("RGB", (width, height), color=rgb)
    im.save(path, format="PNG")
    return path


def _make_png_with_ihdr_dims(path: Path, width: int, height: int) -> Path:
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\x00\x00\x00")
    payload = sig + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")
    path.write_bytes(payload)
    return path


def test_rejects_oversized_file_and_missing_image(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = str(tmp_path / "does_not_exist.png")
    with pytest.raises(FileNotFoundError):
        vlm_scorer.compute_file_sha256(missing)
    with pytest.raises(FileNotFoundError):
        vlm_scorer.encode_image_visual_features(
            missing, "0" * 64, vlm_scorer.OFFLINE_MODEL_VERSION
        )

    oversized = tmp_path / "oversized.png"
    with open(oversized, "wb") as f:
        f.truncate(vlm_scorer.MAX_IMAGE_FILE_BYTES + 1)

    with pytest.raises(ValueError, match="byte cap"):
        vlm_scorer.compute_file_sha256(str(oversized))
    with pytest.raises(ValueError, match="byte cap"):
        vlm_scorer.encode_image_visual_features(
            str(oversized), "0" * 64, vlm_scorer.OFFLINE_MODEL_VERSION
        )

    args = argparse.Namespace(
        image=str(oversized),
        prompt="test",
        negatives="",
        seed=20261230,
        cache_dir=str(tmp_path / "cache"),
        repo_root=str(tmp_path),
        json=True,
    )
    rc = vlm_scorer.run_single(args)
    assert rc == 1
    assert "byte cap" in capsys.readouterr().err


def test_rejects_forged_sha256_hint_and_prevents_cache_poisoning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    img_good = _make_textured_image(tmp_path / "good.png")
    img_bad = _make_solid_image(tmp_path / "pink.png", (245, 20, 220))
    cache_dir = str(tmp_path / "cache")

    # Warm cache with good image
    good_sha = vlm_scorer.compute_file_sha256(str(img_good))
    rec_good, cached_good = vlm_scorer.get_or_encode(
        str(img_good),
        good_sha,
        cache_dir,
        vlm_scorer.OFFLINE_MODEL_VERSION,
        {},
        repo_root=str(tmp_path),
    )
    assert not cached_good
    assert rec_good["image_sha256"] == good_sha

    # Forged hint pointing img_bad to img_good's cached SHA must be rejected
    with pytest.raises(ValueError, match="forged or mismatched sha256_hint"):
        vlm_scorer.get_or_encode(
            str(img_bad),
            good_sha,
            cache_dir,
            vlm_scorer.OFFLINE_MODEL_VERSION,
            {},
            repo_root=str(tmp_path),
        )

    # Batch mode also rejects forged sha256 hint with exit code 1
    batch_path = tmp_path / "forged_batch.json"
    batch_path.write_text(
        json.dumps({
            "seed": 20261230,
            "cache_dir": cache_dir,
            "items": [
                {
                    "shot_id": "s_forged",
                    "image": str(img_bad),
                    "sha256": good_sha,
                    "prompt": "Baghdad daylight",
                    "negatives": [],
                }
            ],
        }),
        encoding="utf-8",
    )
    args = argparse.Namespace(
        manifest_batch=str(batch_path),
        cache_dir="",
        repo_root=str(tmp_path),
        seed=20261230,
        json=True,
    )
    rc = vlm_scorer.run_batch(args)
    assert rc == 1
    assert "forged or mismatched sha256_hint" in capsys.readouterr().err


def test_rejects_decompression_pixel_bomb(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # 20_000 x 15_000 = 300_000_000 pixels > 2 * MAX_IMAGE_PIXELS -> bomb error
    bomb = _make_png_with_ihdr_dims(tmp_path / "bomb.png", 20_000, 15_000)
    with pytest.raises(Image.DecompressionBombError):
        vlm_scorer.encode_image_visual_features(
            str(bomb),
            vlm_scorer.compute_file_sha256(str(bomb)),
            vlm_scorer.OFFLINE_MODEL_VERSION,
        )

    args = argparse.Namespace(
        image=str(bomb),
        prompt="test",
        negatives="",
        seed=20261230,
        cache_dir=str(tmp_path / "cache"),
        repo_root=str(tmp_path),
        json=True,
    )
    rc = vlm_scorer.run_single(args)
    assert rc == 1
    assert "exceeds limit" in capsys.readouterr().err


def test_rejects_malformed_batch_inputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{ invalid json", encoding="utf-8")
    args_bad = argparse.Namespace(
        manifest_batch=str(bad_json),
        cache_dir="",
        repo_root=str(tmp_path),
        seed=20261230,
        json=True,
    )
    assert vlm_scorer.run_batch(args_bad) == 1
    assert "batch read error" in capsys.readouterr().err

    cases: list[tuple[str, object, str]] = [
        ("non_list.json", {"items": "not-a-list"}, "'items' must be a list"),
        ("array_payload.json", [], "payload must be a JSON object"),
        ("scalar_payload.json", "text", "payload must be a JSON object"),
        ("bad_seed_str.json", {"seed": "bad"}, "'seed' must be an integer"),
        ("bad_seed_bool.json", {"seed": True}, "'seed' must be an integer"),
        ("non_dict_item.json", {"items": [123]}, "item[0] must be a JSON object"),
    ]
    for filename, payload, expected_err in cases:
        batch_file = tmp_path / filename
        batch_file.write_text(json.dumps(payload), encoding="utf-8")
        args = argparse.Namespace(
            manifest_batch=str(batch_file),
            cache_dir="",
            repo_root=str(tmp_path),
            seed=20261230,
            json=True,
        )
        assert vlm_scorer.run_batch(args) == 1
        assert expected_err in capsys.readouterr().err


def test_rejects_path_traversal_and_outside_paths(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    inside_img = _make_textured_image(workspace / "inside.png")
    outside_img = _make_textured_image(outside / "secret.png")
    outside_cache = outside / "escaped_cache"

    # Single mode: ../ traversal on image
    args_trav_img = argparse.Namespace(
        image="../outside/secret.png",
        prompt="test",
        negatives="",
        seed=20261230,
        cache_dir="cache",
        repo_root=str(workspace),
        json=True,
    )
    assert vlm_scorer.run_single(args_trav_img) == 1
    assert "escapes repo-root" in capsys.readouterr().err

    # Single mode: absolute image path outside repo-root
    args_abs_img = argparse.Namespace(
        image=str(outside_img),
        prompt="test",
        negatives="",
        seed=20261230,
        cache_dir="cache",
        repo_root=str(workspace),
        json=True,
    )
    assert vlm_scorer.run_single(args_abs_img) == 1
    assert "escapes repo-root" in capsys.readouterr().err

    # Single mode: ../ traversal and absolute cache_dir outside repo-root
    for bad_cache in ("../outside/escaped_cache", str(outside_cache)):
        args_bad_cache = argparse.Namespace(
            image=str(inside_img),
            prompt="test",
            negatives="",
            seed=20261230,
            cache_dir=bad_cache,
            repo_root=str(workspace),
            json=True,
        )
        assert vlm_scorer.run_single(args_bad_cache) == 1
        assert "escapes repo-root" in capsys.readouterr().err
        assert not outside_cache.exists()

    # Batch mode: ../ traversal and absolute paths on cache_dir and item["image"]
    batch_cases = [
        ("batch_trav_cache.json", "../outside/escaped_cache", str(inside_img)),
        ("batch_abs_cache.json", str(outside_cache), str(inside_img)),
        ("batch_trav_img.json", "cache", "../outside/secret.png"),
        ("batch_abs_img.json", "cache", str(outside_img)),
    ]
    for fname, cache_val, img_val in batch_cases:
        bpath = workspace / fname
        bpath.write_text(
            json.dumps({
                "seed": 20261230,
                "cache_dir": cache_val,
                "items": [{"shot_id": "s1", "image": img_val, "prompt": "test"}],
            }),
            encoding="utf-8",
        )
        args_b = argparse.Namespace(
            manifest_batch=str(bpath),
            cache_dir="",
            repo_root=str(workspace),
            seed=20261230,
            json=True,
        )
        assert vlm_scorer.run_batch(args_b) == 1
        assert "escapes repo-root" in capsys.readouterr().err
        assert not outside_cache.exists()


def test_rejects_symlinks_on_image_cache_dir_and_cache_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    real_img = _make_textured_image(workspace / "real.png")
    img_link = workspace / "link.png"
    img_link.symlink_to(real_img)

    real_cache = workspace / "real_cache"
    real_cache.mkdir()
    cache_link = workspace / "cache_link"
    cache_link.symlink_to(real_cache)

    # 1. Symlinked image path (single and batch)
    args_img_link = argparse.Namespace(
        image=str(img_link),
        prompt="test",
        negatives="",
        seed=20261230,
        cache_dir=str(real_cache),
        repo_root=str(workspace),
        json=True,
    )
    assert vlm_scorer.run_single(args_img_link) == 1
    assert "symlink" in capsys.readouterr().err

    batch_img_link = workspace / "batch_img_link.json"
    batch_img_link.write_text(
        json.dumps({
            "seed": 20261230,
            "cache_dir": str(real_cache),
            "items": [{"shot_id": "s1", "image": str(img_link), "prompt": "test"}],
        }),
        encoding="utf-8",
    )
    args_batch_img = argparse.Namespace(
        manifest_batch=str(batch_img_link),
        cache_dir="",
        repo_root=str(workspace),
        seed=20261230,
        json=True,
    )
    assert vlm_scorer.run_batch(args_batch_img) == 1
    assert "symlink" in capsys.readouterr().err

    # 2. Symlinked cache_dir and symlinked intermediate component
    nested_through_link = cache_link / "nested_should_not_exist"
    for bad_cache in (str(cache_link), str(nested_through_link)):
        args_cache_link = argparse.Namespace(
            image=str(real_img),
            prompt="test",
            negatives="",
            seed=20261230,
            cache_dir=bad_cache,
            repo_root=str(workspace),
            json=True,
        )
        assert vlm_scorer.run_single(args_cache_link) == 1
        assert "symlink" in capsys.readouterr().err
    assert not (real_cache / "nested_should_not_exist").exists()

    # 3. Symlinked cache file target inside valid cache_dir
    img_sha = vlm_scorer.compute_file_sha256(str(real_img))
    decoy = workspace / "decoy.json"
    decoy.write_text("{}", encoding="utf-8")
    cache_file_name = f"{vlm_scorer.OFFLINE_MODEL_VERSION}_{img_sha}.json"
    cache_file_link = real_cache / cache_file_name
    cache_file_link.symlink_to(decoy)

    args_cache_file = argparse.Namespace(
        image=str(real_img),
        prompt="test",
        negatives="",
        seed=20261230,
        cache_dir=str(real_cache),
        repo_root=str(workspace),
        json=True,
    )
    assert vlm_scorer.run_single(args_cache_file) == 1
    assert "symlink" in capsys.readouterr().err

    batch_cache_file = workspace / "batch_cache_file.json"
    batch_cache_file.write_text(
        json.dumps({
            "seed": 20261230,
            "cache_dir": str(real_cache),
            "items": [{"shot_id": "s1", "image": str(real_img), "prompt": "test"}],
        }),
        encoding="utf-8",
    )
    args_batch_cf = argparse.Namespace(
        manifest_batch=str(batch_cache_file),
        cache_dir="",
        repo_root=str(workspace),
        seed=20261230,
        json=True,
    )
    assert vlm_scorer.run_batch(args_batch_cf) == 1
    assert "symlink" in capsys.readouterr().err


def test_rejects_unsafe_manifest_batch_and_oversized_cache_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    outside_batch = outside / "batch.json"
    outside_batch.write_text('{"items":[]}', encoding="utf-8")

    # 1. --manifest-batch traversal and absolute outside path
    for bad_batch in ("../outside/batch.json", str(outside_batch)):
        args = argparse.Namespace(
            manifest_batch=bad_batch, cache_dir="", repo_root=str(workspace),
            seed=20261230, json=True,
        )
        assert vlm_scorer.run_batch(args) == 1
        assert "escapes repo-root" in capsys.readouterr().err

    # 2. --manifest-batch symlink inside workspace
    real_batch = workspace / "real_batch.json"
    real_batch.write_text('{"items":[]}', encoding="utf-8")
    link_batch = workspace / "link_batch.json"
    link_batch.symlink_to(real_batch)
    args_link = argparse.Namespace(
        manifest_batch=str(link_batch), cache_dir="", repo_root=str(workspace),
        seed=20261230, json=True,
    )
    assert vlm_scorer.run_batch(args_link) == 1
    assert "symlink" in capsys.readouterr().err

    # 3. --manifest-batch non-regular file (directory)
    dir_batch = workspace / "batch_dir"
    dir_batch.mkdir()
    args_dir = argparse.Namespace(
        manifest_batch=str(dir_batch), cache_dir="", repo_root=str(workspace),
        seed=20261230, json=True,
    )
    assert vlm_scorer.run_batch(args_dir) == 1
    assert "not a regular file" in capsys.readouterr().err

    # 4. --manifest-batch exceeding MAX_MANIFEST_JSON_BYTES
    big_batch = workspace / "big_batch.json"
    with open(big_batch, "wb") as f:
        f.truncate(vlm_scorer.MAX_MANIFEST_JSON_BYTES + 1)
    args_big = argparse.Namespace(
        manifest_batch=str(big_batch), cache_dir="", repo_root=str(workspace),
        seed=20261230, json=True,
    )
    assert vlm_scorer.run_batch(args_big) == 1
    assert "byte cap" in capsys.readouterr().err

    # 5. Oversized cache record is rejected safely without loading into memory
    cache_dir = workspace / "cache"
    cache_dir.mkdir()
    sha = "a" * 64
    big_cache = cache_dir / f"{vlm_scorer.OFFLINE_MODEL_VERSION}_{sha}.json"
    with open(big_cache, "wb") as f:
        f.truncate(vlm_scorer.MAX_CACHE_RECORD_BYTES + 1)
    assert (
        vlm_scorer._load_cached_record(
            str(cache_dir), vlm_scorer.OFFLINE_MODEL_VERSION, sha,
            repo_root=str(workspace),
        )
        is None
    )
