"""Core scoring, caching, exclusion, and CLI unit tests for scripts/vlm_scorer.py."""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import types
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
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, {},
        repo_root=str(tmp_path),
    )
    sim1, neg1 = vlm_scorer.score_features_against_prompt(
        rec1, str(img), "Baghdad skyline daylight architecture",
        ["neon_pink"], 20261230,
    )
    rec2, cached2 = vlm_scorer.get_or_encode(
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, {},
        repo_root=str(tmp_path),
    )
    sim2, neg2 = vlm_scorer.score_features_against_prompt(
        rec2, str(img), "Baghdad skyline daylight architecture",
        ["neon_pink"], 20261230,
    )

    assert not cached1
    assert cached2
    assert rec1["embedding"] == rec2["embedding"]
    assert len(rec1["embedding"]) == 768
    assert sim1 == sim2
    assert neg1 == ""
    assert neg2 == ""
    assert 0.0 <= sim1 <= 0.995


def test_embedding_cache_hits_mem_and_disk(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    img = _make_textured_image(tmp_path / "plate_01.png")
    cache_dir = str(tmp_path / "cache")
    mem_cache: dict[tuple[str, str], dict[str, object]] = {}

    _, first_cached = vlm_scorer.get_or_encode(
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, mem_cache,
        repo_root=str(tmp_path),
    )
    _, mem_cached = vlm_scorer.get_or_encode(
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, mem_cache,
        repo_root=str(tmp_path),
    )
    _, disk_cached = vlm_scorer.get_or_encode(
        str(img), "", cache_dir, vlm_scorer.OFFLINE_MODEL_VERSION, {},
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


def test_missing_or_corrupted_onnx_weights_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import vlm_onnx_backend

    vlm_onnx_backend.reset_runtime_cache()
    missing_dir = tmp_path / "no_models_here"
    monkeypatch.setenv("BS_VLM_MODEL_DIR", str(missing_dir))

    img = _make_textured_image(tmp_path / "plate.png")
    cache_dir = str(tmp_path / "cache")

    args_single = argparse.Namespace(
        image=str(img), prompt="Baghdad daylight", negatives="", seed=20261230,
        cache_dir=cache_dir, repo_root=str(tmp_path), json=True,
    )
    assert vlm_scorer.run_single(args_single) == 1
    assert "vlm_unavailable" in capsys.readouterr().err

    # Corrupted ONNX file with wrong SHA-256 must also fail closed
    corrupt_dir = tmp_path / "corrupt_models"
    corrupt_dir.mkdir()
    for fname, _url, _sha in vlm_onnx_backend.PINNED_ARTIFACTS:
        (corrupt_dir / fname).write_bytes(b"corrupted-not-valid-onnx")
    vlm_onnx_backend.reset_runtime_cache()
    monkeypatch.setenv("BS_VLM_MODEL_DIR", str(corrupt_dir))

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
        manifest_batch=str(batch_path), cache_dir="", repo_root=str(tmp_path),
        seed=20261230, json=True,
    )
    assert vlm_scorer.run_batch(args_batch) == 1
    err = capsys.readouterr().err
    assert "vlm_unavailable" in err
    assert "SHA-256 mismatch" in err
    vlm_onnx_backend.reset_runtime_cache()


def test_adversarial_rubber_duck_prompt_fails_all_unique_plates(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    manifest_path = REPO_ROOT / "videos" / "iraq-digital-govt" / "media_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    plate_shas: dict[str, str] = {}
    for m in manifest["mappings"]:
        if m["asset_path"].endswith(".png"):
            plate_shas[m["asset_path"]] = m["sha256"]
    unique_plates = sorted(plate_shas)
    assert len(unique_plates) >= 10

    batch_dir = REPO_ROOT / ".blood-cache"
    batch_dir.mkdir(parents=True, exist_ok=True)
    batch_path = batch_dir / f"pytest_adv_duck_{tmp_path.name}.json"
    digests_path = batch_dir / f"pytest_adv_digests_{tmp_path.name}.json"
    try:
        digests_map = {
            plate: {
                "sha256": plate_shas[plate],
                "st_size": (st := (REPO_ROOT / plate).lstat()).st_size,
                "st_mtime_ns": st.st_mtime_ns,
                "st_ino": st.st_ino,
            }
            for plate in unique_plates
        }
        digests_path.write_text(json.dumps({"plates": digests_map}), encoding="utf-8")
        adv_prompt = "a bright yellow rubber duck floating in a bubble bath"
        batch_path.write_text(
            json.dumps({
                "seed": 20261230,
                "cache_dir": str(REPO_ROOT / ".blood-cache" / "vlm-embeddings"),
                "plate_digests": str(digests_path),
                "items": [
                    {
                        "shot_id": f"adv_{idx}", "image": plate,
                        "prompt": adv_prompt, "negatives": [],
                    }
                    for idx, plate in enumerate(unique_plates)
                ],
            }),
            encoding="utf-8",
        )
        args = argparse.Namespace(
            manifest_batch=str(batch_path), cache_dir="",
            repo_root=str(REPO_ROOT), seed=20261230, json=True,
        )
        rc = vlm_scorer.run_batch(args)
        assert rc == 0, capsys.readouterr().err
        payload = json.loads(capsys.readouterr().out)
        assert payload["model_version"] == vlm_scorer.OFFLINE_MODEL_VERSION
        assert len(payload["results"]) == len(unique_plates)
        for item in payload["results"]:
            assert item["similarity"] < 0.78, (
                f"adversarial rubber-duck prompt unexpectedly passed on "
                f"{item['image']}: sim={item['similarity']}"
            )
    finally:
        batch_path.unlink(missing_ok=True)
        digests_path.unlink(missing_ok=True)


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
    assert out["model_version"] == vlm_scorer.OFFLINE_MODEL_VERSION
    assert 0.0 <= out["similarity"] <= 0.995


def test_subprocess_cross_cwd_single_and_batch_require_repo_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    scorer = REPO_ROOT / "scripts" / "vlm_scorer.py"
    repo_dir = tmp_path / "fake_repo"
    repo_dir.mkdir()
    other_cwd = tmp_path / "other_cwd"
    other_cwd.mkdir()

    img = _make_textured_image(repo_dir / "shot.png")
    cache_dir = repo_dir / ".blood-cache" / "vlm-embeddings"

    # 1. Single-image mode from different CWD (in-process monkeypatch.chdir)
    base_single = [
        "vlm_scorer.py",
        "--image",
        str(img),
        "--prompt",
        "Baghdad daylight",
        "--cache-dir",
        str(cache_dir),
        "--json",
    ]
    monkeypatch.chdir(other_cwd)
    monkeypatch.setattr(sys, "argv", base_single)
    assert vlm_scorer.main() == 1
    assert "escapes repo-root" in capsys.readouterr().err

    monkeypatch.setattr(sys, "argv", [*base_single, "--repo-root", str(repo_dir)])
    assert vlm_scorer.main() == 0
    single_payload = json.loads(capsys.readouterr().out)
    assert single_payload["model_version"] == vlm_scorer.OFFLINE_MODEL_VERSION

    # 2. Batch mode from different CWD: in-process fail + 1 smoke subprocess pass
    batch_path = repo_dir / "cross_cwd_batch.json"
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
    monkeypatch.setattr(
        sys, "argv", ["vlm_scorer.py", "--manifest-batch", str(batch_path), "--json"]
    )
    assert vlm_scorer.main() == 1
    assert "escapes repo-root" in capsys.readouterr().err

    batch_with_root = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(scorer),
            "--manifest-batch",
            str(batch_path),
            "--repo-root",
            str(repo_dir),
            "--json",
        ],
        cwd=other_cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    assert batch_with_root.returncode == 0, batch_with_root.stderr
    batch_payload = json.loads(batch_with_root.stdout)
    assert len(batch_payload["results"]) == 1


def test_run_batch_hashes_each_unique_plate_once_and_rejects_forged_hint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    img_a = _make_textured_image(tmp_path / "plate_a.png")
    img_b = _make_solid_image(tmp_path / "plate_b.png", (40, 80, 120))
    sha_a = vlm_scorer.compute_file_sha256(str(img_a))
    sha_b = vlm_scorer.compute_file_sha256(str(img_b))
    cache_dir = str(tmp_path / "cache")

    hash_calls: list[str] = []
    real_compute = vlm_scorer.compute_file_sha256

    def counting_compute(path: str) -> str:
        hash_calls.append(path)
        return real_compute(path)

    monkeypatch.setattr(vlm_scorer, "compute_file_sha256", counting_compute)

    batch_path = tmp_path / "dedup_batch.json"
    batch_path.write_text(
        json.dumps({
            "seed": 20261230, "cache_dir": cache_dir,
            "items": [
                {"shot_id": "s1", "image": str(img_a), "sha256": sha_a, "prompt": "p1"},
                {"shot_id": "s2", "image": str(img_a), "sha256": sha_a, "prompt": "p2"},
                {"shot_id": "s3", "image": str(img_b), "sha256": sha_b, "prompt": "p3"},
                {"shot_id": "s4", "image": str(img_a), "sha256": "", "prompt": "p4"},
            ],
        }),
        encoding="utf-8",
    )
    args = argparse.Namespace(
        manifest_batch=str(batch_path), cache_dir="",
        repo_root=str(tmp_path), seed=20261230, json=True,
    )
    assert vlm_scorer.run_batch(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload["results"]) == 4
    assert len(hash_calls) == 2

    # Forged sha256_hint on a repeated path must still be rejected
    z = "0" * 64
    forged_batch = tmp_path / "forged_batch.json"
    forged_batch.write_text(
        json.dumps({
            "seed": 20261230, "cache_dir": cache_dir,
            "items": [
                {"shot_id": "s1", "image": str(img_a), "sha256": sha_a, "prompt": "p1"},
                {"shot_id": "s2", "image": str(img_a), "sha256": z, "prompt": "p2"},
            ],
        }),
        encoding="utf-8",
    )
    forged_args = argparse.Namespace(
        manifest_batch=str(forged_batch), cache_dir="",
        repo_root=str(tmp_path), seed=20261230, json=True,
    )
    assert vlm_scorer.run_batch(forged_args) == 1
    assert "forged or mismatched sha256_hint" in capsys.readouterr().err


def test_subprocess_manifest_batch_outside_repo_root_rejected(tmp_path: Path) -> None:
    scorer = REPO_ROOT / "scripts" / "vlm_scorer.py"
    repo_dir = tmp_path / "fake_repo"
    repo_dir.mkdir()
    img = _make_textured_image(repo_dir / "shot.png")
    cache_dir = repo_dir / ".blood-cache" / "vlm-embeddings"
    outside_batch = tmp_path / "outside_batch.json"
    outside_batch.write_text(
        json.dumps({
            "seed": 20261230, "cache_dir": str(cache_dir),
            "items": [{"shot_id": "s1", "image": str(img), "prompt": "Baghdad"}],
        }),
        encoding="utf-8",
    )
    res = subprocess.run(  # noqa: S603
        [
            sys.executable, str(scorer), "--manifest-batch", str(outside_batch),
            "--repo-root", str(repo_dir), "--json",
        ],
        cwd=repo_dir, capture_output=True, text=True, check=False,
    )
    assert res.returncode == 1
    assert "escapes repo-root" in res.stderr
