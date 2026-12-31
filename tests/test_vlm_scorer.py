"""Unit tests for scripts/vlm_scorer.py."""

from __future__ import annotations

import argparse
import importlib.util
import json
import struct
import subprocess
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


def test_pixel_cap_bounded() -> None:
    assert Image.MAX_IMAGE_PIXELS == 120_000_000
    assert vlm_scorer.DEFAULT_MAX_IMAGE_BYTES == 52_428_800
    assert vlm_scorer.MAX_IMAGE_FILE_BYTES == 52_428_800


def test_deterministic_scoring(tmp_path: Path) -> None:
    img = _make_textured_image(tmp_path / "baghdad_skyline.png")
    cache_dir = str(tmp_path / "cache")

    rec1, cached1 = vlm_scorer.get_or_encode(
        str(img),
        "",
        cache_dir,
        vlm_scorer.OFFLINE_MODEL_VERSION,
        {},
        repo_root=str(tmp_path),
    )
    sim1, neg1 = vlm_scorer.score_features_against_prompt(
        rec1,
        str(img),
        "Baghdad skyline daylight architecture",
        ["neon_pink"],
        20261230,
    )
    rec2, cached2 = vlm_scorer.get_or_encode(
        str(img),
        "",
        cache_dir,
        vlm_scorer.OFFLINE_MODEL_VERSION,
        {},
        repo_root=str(tmp_path),
    )
    sim2, neg2 = vlm_scorer.score_features_against_prompt(
        rec2,
        str(img),
        "Baghdad skyline daylight architecture",
        ["neon_pink"],
        20261230,
    )

    assert not cached1
    assert cached2
    assert rec1["embedding"] == rec2["embedding"]
    assert sim1 == sim2
    assert neg1 == ""
    assert neg2 == ""
    assert 0.5 <= sim1 <= 0.995


def test_embedding_cache_hits_mem_and_disk(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    img = _make_textured_image(tmp_path / "plate_01.png")
    cache_dir = str(tmp_path / "cache")
    mem_cache: dict[tuple[str, str], dict[str, object]] = {}

    _, first_cached = vlm_scorer.get_or_encode(
        str(img),
        "",
        cache_dir,
        vlm_scorer.OFFLINE_MODEL_VERSION,
        mem_cache,
        repo_root=str(tmp_path),
    )
    _, mem_cached = vlm_scorer.get_or_encode(
        str(img),
        "",
        cache_dir,
        vlm_scorer.OFFLINE_MODEL_VERSION,
        mem_cache,
        repo_root=str(tmp_path),
    )
    _, disk_cached = vlm_scorer.get_or_encode(
        str(img),
        "",
        cache_dir,
        vlm_scorer.OFFLINE_MODEL_VERSION,
        {},
        repo_root=str(tmp_path),
    )
    assert not first_cached
    assert mem_cached
    assert disk_cached

    batch_path = tmp_path / "batch.json"
    batch_path.write_text(
        json.dumps({
            "seed": 20261230,
            "cache_dir": cache_dir,
            "items": [
                {
                    "shot_id": "s1",
                    "image": str(img),
                    "prompt": "Baghdad daylight",
                    "negatives": [],
                },
                {
                    "shot_id": "s2",
                    "image": str(img),
                    "prompt": "Tigris river",
                    "negatives": [],
                },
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
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["unique_images_encoded"] == 0
    assert payload["cache_hits"] == 2
    assert len(payload["results"]) == 2
    assert all(r["cached"] for r in payload["results"])


def test_negative_exclusion_matching(tmp_path: Path) -> None:
    pink_img = _make_solid_image(tmp_path / "pink.png", (245, 20, 220))
    pink_rec = vlm_scorer.encode_image_visual_features(
        str(pink_img),
        vlm_scorer.compute_file_sha256(str(pink_img)),
        vlm_scorer.OFFLINE_MODEL_VERSION,
    )
    sim_p, hit_p = vlm_scorer.score_features_against_prompt(
        pink_rec, str(pink_img), "cityscape", ["neon_pink"], 20261230
    )
    assert sim_p == 0.22
    assert hit_p == "neon_pink"

    green_img = _make_solid_image(tmp_path / "chroma.png", (20, 220, 20))
    green_rec = vlm_scorer.encode_image_visual_features(
        str(green_img),
        vlm_scorer.compute_file_sha256(str(green_img)),
        vlm_scorer.OFFLINE_MODEL_VERSION,
    )
    sim_g, hit_g = vlm_scorer.score_features_against_prompt(
        green_rec, str(green_img), "office", ["green_screen"], 20261230
    )
    assert sim_g == 0.22
    assert hit_g == "green_screen"

    flat_img = _make_solid_image(tmp_path / "watermark_sample.png", (128, 128, 128))
    flat_rec = vlm_scorer.encode_image_visual_features(
        str(flat_img),
        vlm_scorer.compute_file_sha256(str(flat_img)),
        vlm_scorer.OFFLINE_MODEL_VERSION,
    )
    sim_f, hit_f = vlm_scorer.score_features_against_prompt(
        flat_rec, str(flat_img), "architecture", ["watermark"], 20261230
    )
    assert sim_f == 0.22
    assert hit_f == "watermark"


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
        bpath = tmp_path / fname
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

    batch_img_link = tmp_path / "batch_img_link.json"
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

    batch_cache_file = tmp_path / "batch_cache_file.json"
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


def test_truthful_model_version_even_with_dummy_onnx(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert not hasattr(vlm_scorer, "_detect_onnx_model_path")
    assert not hasattr(vlm_scorer, "_onnx_available")
    assert not hasattr(vlm_scorer, "ONNX_MODEL_VERSION")

    dummy_onnx = tmp_path / "siglip-visual.onnx"
    dummy_onnx.write_bytes(b"not-real-onnx")
    monkeypatch.setenv("BS_VLM_ONNX_MODEL", str(dummy_onnx))
    monkeypatch.setitem(sys.modules, "numpy", types.ModuleType("numpy"))
    monkeypatch.setitem(sys.modules, "onnxruntime", types.ModuleType("onnxruntime"))

    img = _make_textured_image(tmp_path / "plate.png")
    cache_dir = str(tmp_path / "cache")

    args_single = argparse.Namespace(
        image=str(img),
        prompt="Baghdad daylight",
        negatives="",
        seed=20261230,
        cache_dir=cache_dir,
        repo_root=str(tmp_path),
        json=True,
    )
    assert vlm_scorer.run_single(args_single) == 0
    single_out = json.loads(capsys.readouterr().out)
    assert single_out["model_version"] == "bs-vlm-visual-semantic-v1"

    batch_path = tmp_path / "batch.json"
    batch_path.write_text(
        json.dumps({
            "seed": 20261230,
            "cache_dir": cache_dir,
            "items": [
                {"shot_id": "s1", "image": str(img), "prompt": "Baghdad daylight"}
            ],
        }),
        encoding="utf-8",
    )
    args_batch = argparse.Namespace(
        manifest_batch=str(batch_path),
        cache_dir="",
        repo_root=str(tmp_path),
        seed=20261230,
        json=True,
    )
    assert vlm_scorer.run_batch(args_batch) == 0
    batch_out = json.loads(capsys.readouterr().out)
    assert batch_out["model_version"] == "bs-vlm-visual-semantic-v1"


def test_cli_main_supports_repo_root_flag(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _make_textured_image(tmp_path / "cli_plate.png")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "vlm_scorer.py",
            "--image",
            "cli_plate.png",
            "--prompt",
            "Baghdad daylight",
            "--cache-dir",
            "cache",
            "--repo-root",
            str(tmp_path),
            "--json",
        ],
    )
    rc = vlm_scorer.main()
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["model_version"] == "bs-vlm-visual-semantic-v1"
    assert 0.5 <= out["similarity"] <= 0.995


def test_subprocess_cross_cwd_single_and_batch_require_repo_root(
    tmp_path: Path,
) -> None:
    scorer = REPO_ROOT / "scripts" / "vlm_scorer.py"
    repo_dir = tmp_path / "fake_repo"
    repo_dir.mkdir()
    other_cwd = tmp_path / "other_cwd"
    other_cwd.mkdir()

    img = _make_textured_image(repo_dir / "shot.png")
    cache_dir = repo_dir / ".blood-cache" / "vlm-embeddings"

    # 1. Single-image mode from different CWD: fails without --repo-root, passes with it
    base_single = [
        sys.executable,
        str(scorer),
        "--image",
        str(img),
        "--prompt",
        "Baghdad daylight",
        "--cache-dir",
        str(cache_dir),
        "--json",
    ]
    res_no_root = subprocess.run(  # noqa: S603
        base_single, cwd=other_cwd, capture_output=True, text=True, check=False
    )
    assert res_no_root.returncode == 1
    assert "escapes repo-root" in res_no_root.stderr

    res_with_root = subprocess.run(  # noqa: S603
        [*base_single, "--repo-root", str(repo_dir)],
        cwd=other_cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_with_root.returncode == 0, res_with_root.stderr
    single_payload = json.loads(res_with_root.stdout)
    assert single_payload["model_version"] == "bs-vlm-visual-semantic-v1"

    # 2. Batch mode from different CWD: fails without --repo-root, passes with it
    batch_path = tmp_path / "cross_cwd_batch.json"
    batch_path.write_text(
        json.dumps({
            "seed": 20261230,
            "cache_dir": str(cache_dir),
            "items": [
                {
                    "shot_id": "s1",
                    "image": str(img),
                    "prompt": "Baghdad daylight",
                    "negatives": [],
                }
            ],
        }),
        encoding="utf-8",
    )
    base_batch = [
        sys.executable,
        str(scorer),
        "--manifest-batch",
        str(batch_path),
        "--json",
    ]
    batch_no_root = subprocess.run(  # noqa: S603
        base_batch, cwd=other_cwd, capture_output=True, text=True, check=False
    )
    assert batch_no_root.returncode == 1
    assert "escapes repo-root" in batch_no_root.stderr

    batch_with_root = subprocess.run(  # noqa: S603
        [*base_batch, "--repo-root", str(repo_dir)],
        cwd=other_cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    assert batch_with_root.returncode == 0, batch_with_root.stderr
    batch_payload = json.loads(batch_with_root.stdout)
    assert len(batch_payload["results"]) == 1

