"""CLI, cross-CWD, batch dedup, and subprocess tests for scripts/vlm_scorer.py."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import pytest
from vlm_test_helpers import (
    REPO_ROOT,
    load_vlm_scorer,
    make_solid_image as _make_solid_image,
    make_textured_image as _make_textured_image,
)

vlm_scorer = load_vlm_scorer()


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

    # 2. Batch mode from different CWD (in-process vlm_scorer.main checks)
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

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "vlm_scorer.py",
            "--manifest-batch",
            str(batch_path),
            "--repo-root",
            str(repo_dir),
            "--json",
        ],
    )
    assert vlm_scorer.main() == 0
    batch_payload = json.loads(capsys.readouterr().out)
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


def test_subprocess_manifest_batch_outside_repo_root_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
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
    monkeypatch.chdir(repo_dir)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "vlm_scorer.py", "--manifest-batch", str(outside_batch),
            "--repo-root", str(repo_dir), "--json",
        ],
    )
    assert vlm_scorer.main() == 1
    assert "escapes repo-root" in capsys.readouterr().err


def test_cli_subprocess_smoke(tmp_path: Path) -> None:
    scorer = REPO_ROOT / "scripts" / "vlm_scorer.py"
    res = subprocess.run(  # noqa: S603
        [sys.executable, str(scorer), "--help"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )
    assert res.returncode == 0, res.stderr
    assert "--manifest-batch" in res.stdout
    assert "--repo-root" in res.stdout
