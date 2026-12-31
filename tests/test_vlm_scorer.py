"""Unit tests for scripts/vlm_scorer.py."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import vlm_scorer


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


def _make_solid_image(path: Path, rgb: tuple[int, int, int], width: int = 64, height: int = 36) -> Path:
    im = Image.new("RGB", (width, height), color=rgb)
    im.save(path, format="PNG")
    return path


def test_pixel_cap_bounded() -> None:
    assert Image.MAX_IMAGE_PIXELS == 120_000_000
    assert vlm_scorer.MAX_IMAGE_FILE_BYTES == 64 * 1024 * 1024


def test_deterministic_scoring(tmp_path: Path) -> None:
    img = _make_textured_image(tmp_path / "baghdad_skyline.png")
    cache_dir = str(tmp_path / "cache")

    rec1, cached1 = vlm_scorer.get_or_encode(
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, {}
    )
    sim1, neg1 = vlm_scorer.score_features_against_prompt(
        rec1, str(img), "Baghdad skyline daylight architecture", ["neon_pink"], 20261230
    )
    rec2, cached2 = vlm_scorer.get_or_encode(
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, {}
    )
    sim2, neg2 = vlm_scorer.score_features_against_prompt(
        rec2, str(img), "Baghdad skyline daylight architecture", ["neon_pink"], 20261230
    )

    assert not cached1
    assert cached2
    assert rec1["embedding"] == rec2["embedding"]
    assert sim1 == sim2
    assert neg1 == ""
    assert neg2 == ""
    assert 0.5 <= sim1 <= 0.995


def test_embedding_cache_hits_mem_and_disk(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    img = _make_textured_image(tmp_path / "plate_01.png")
    cache_dir = str(tmp_path / "cache")
    mem_cache: dict[tuple[str, str], dict[str, object]] = {}

    _, first_cached = vlm_scorer.get_or_encode(
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, mem_cache
    )
    _, mem_cached = vlm_scorer.get_or_encode(
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, mem_cache
    )
    _, disk_cached = vlm_scorer.get_or_encode(
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, {}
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
                {"shot_id": "s1", "image": str(img), "prompt": "Baghdad daylight", "negatives": []},
                {"shot_id": "s2", "image": str(img), "prompt": "Tigris river", "negatives": []},
            ],
        }),
        encoding="utf-8",
    )
    args = argparse.Namespace(
        manifest_batch=str(batch_path),
        cache_dir="",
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
        str(pink_img), vlm_scorer.compute_file_sha256(str(pink_img)), vlm_scorer.OFFLINE_MODEL_VERSION
    )
    sim_p, hit_p = vlm_scorer.score_features_against_prompt(
        pink_rec, str(pink_img), "cityscape", ["neon_pink"], 20261230
    )
    assert sim_p == 0.22
    assert hit_p == "neon_pink"

    green_img = _make_solid_image(tmp_path / "chroma.png", (20, 220, 20))
    green_rec = vlm_scorer.encode_image_visual_features(
        str(green_img), vlm_scorer.compute_file_sha256(str(green_img)), vlm_scorer.OFFLINE_MODEL_VERSION
    )
    sim_g, hit_g = vlm_scorer.score_features_against_prompt(
        green_rec, str(green_img), "office", ["green_screen"], 20261230
    )
    assert sim_g == 0.22
    assert hit_g == "green_screen"

    flat_img = _make_solid_image(tmp_path / "watermark_sample.png", (128, 128, 128))
    flat_rec = vlm_scorer.encode_image_visual_features(
        str(flat_img), vlm_scorer.compute_file_sha256(str(flat_img)), vlm_scorer.OFFLINE_MODEL_VERSION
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
        vlm_scorer.encode_image_visual_features(missing, "0" * 64, vlm_scorer.OFFLINE_MODEL_VERSION)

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
        json=True,
    )
    rc = vlm_scorer.run_single(args)
    assert rc == 1
    assert "byte cap" in capsys.readouterr().err
