"""Unit tests for VLM ONNX backend and scorer hardening (Stage 4 Batch D)."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import urllib.request
from pathlib import Path

import pytest
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = str(REPO_ROOT / "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import vlm_onnx_backend  # noqa: E402
import vlm_scorer  # noqa: E402


def _make_png(path: Path, color: tuple[int, int, int] = (40, 100, 180)) -> Path:
    im = Image.new("RGB", (64, 64), color)
    im.save(path, format="PNG")
    return path


def test_is_allowed_download_url_and_safe_redirect_handler() -> None:
    assert vlm_onnx_backend._is_allowed_download_url(
        "https://huggingface.co/Xenova/siglip/resolve/main/tokenizer.json"
    )
    assert vlm_onnx_backend._is_allowed_download_url(
        "https://cdn-lfs.huggingface.co/repos/abc/file"
    )
    assert vlm_onnx_backend._is_allowed_download_url("https://cas-bridge.xethub.hf.co/x")
    assert not vlm_onnx_backend._is_allowed_download_url(
        "http://huggingface.co/Xenova/siglip/resolve/main/tokenizer.json"
    )
    assert not vlm_onnx_backend._is_allowed_download_url(
        "https://evil.example.com/huggingface.co/model.onnx"
    )
    assert not vlm_onnx_backend._is_allowed_download_url("file:///etc/passwd")

    handler = vlm_onnx_backend._SafeRedirectHandler()
    req = urllib.request.Request(
        "https://huggingface.co/Xenova/siglip/resolve/main/tokenizer.json"
    )
    with pytest.raises(ValueError, match="disallowed redirect target"):
        handler.redirect_request(
            req, None, 302, "Found", {}, "https://evil.example.com/payload.onnx"
        )
    with pytest.raises(ValueError, match="disallowed redirect target"):
        handler.redirect_request(
            req, None, 302, "Found", {}, "http://huggingface.co/downgrade.onnx"
        )
    allowed_req = handler.redirect_request(
        req, None, 302, "Found", {}, "https://cdn-lfs.huggingface.co/blob/123"
    )
    assert allowed_req is not None
    assert allowed_req.full_url == "https://cdn-lfs.huggingface.co/blob/123"


def test_setup_pinned_models_byte_cap_and_tmp_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_dir = tmp_path / "models"
    payload = b"hello-verified-artifact"
    sha = hashlib.sha256(payload).hexdigest()

    monkeypatch.setattr(
        vlm_onnx_backend,
        "PINNED_ARTIFACTS",
        (("tokenizer.json", "https://huggingface.co/org/repo/tokenizer.json", sha),),
    )

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    class _FakeOpener:
        def __init__(self, data: bytes) -> None:
            self._data = data

        def open(self, req, timeout=180):
            return _FakeResp(self._data)

    # 1. Byte cap exceeded -> returns 1 and cleans up .tmp file
    monkeypatch.setattr(vlm_onnx_backend, "MAX_ARTIFACT_BYTES", {"tokenizer.json": 8})
    monkeypatch.setattr(
        urllib.request, "build_opener", lambda *a, **kw: _FakeOpener(payload)
    )
    assert vlm_onnx_backend.setup_pinned_models(model_dir) == 1
    assert list(model_dir.glob("*.tmp.*")) == []
    assert not (model_dir / "tokenizer.json").exists()

    # 2. SHA-256 mismatch -> returns 1 and cleans up .tmp file
    monkeypatch.setattr(
        vlm_onnx_backend, "MAX_ARTIFACT_BYTES", {"tokenizer.json": 1024}
    )
    monkeypatch.setattr(
        urllib.request, "build_opener", lambda *a, **kw: _FakeOpener(b"wrong-bytes")
    )
    assert vlm_onnx_backend.setup_pinned_models(model_dir) == 1
    assert list(model_dir.glob("*.tmp.*")) == []

    # 3. Valid download -> returns 0 and writes verified file
    monkeypatch.setattr(
        urllib.request, "build_opener", lambda *a, **kw: _FakeOpener(payload)
    )
    assert vlm_onnx_backend.setup_pinned_models(model_dir) == 0
    assert (model_dir / "tokenizer.json").read_bytes() == payload
    assert list(model_dir.glob("*.tmp.*")) == []


def test_load_text_cache_rejects_corrupt_entries_and_oversized_or_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rt = vlm_onnx_backend.get_runtime(str(REPO_ROOT))
    good_vec = [0.01] * vlm_onnx_backend.SIGLIP_EMBED_DIM
    cache_file = tmp_path / "text_cache.json"
    cache_file.write_text(
        json.dumps({
            "good": good_vec,
            "wrong_dim": [0.1, 0.2],
            "has_bool": [True] + [0.0] * (vlm_onnx_backend.SIGLIP_EMBED_DIM - 1),
            "not_list": "bad",
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(rt, "_text_cache_path", cache_file)
    loaded = rt._load_text_cache()
    assert list(loaded.keys()) == ["good"]
    assert len(loaded["good"]) == vlm_onnx_backend.SIGLIP_EMBED_DIM

    # Non-finite float rejected
    nan_vec = [math.nan] + [0.0] * (vlm_onnx_backend.SIGLIP_EMBED_DIM - 1)
    cache_file.write_text(json.dumps({"nan_key": nan_vec}), encoding="utf-8")
    assert rt._load_text_cache() == {}

    # Symlink rejected
    sym = tmp_path / "sym_cache.json"
    sym.symlink_to(cache_file)
    monkeypatch.setattr(rt, "_text_cache_path", sym)
    assert rt._load_text_cache() == {}


def test_strict_dot_and_score_embedding_reject_dimension_mismatch() -> None:
    with pytest.raises(ValueError, match="dimension mismatch"):
        vlm_onnx_backend._dot([1.0, 2.0], [1.0])
    with pytest.raises(ValueError, match="dimension mismatch"):
        vlm_onnx_backend.score_embedding_against_prompt(
            [0.1] * 10, "Baghdad skyline", [], repo_root=str(REPO_ROOT)
        )


def test_resolve_model_dir_rejects_symlink_and_escape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_dir = tmp_path / "real_models"
    real_dir.mkdir()
    sym_dir = tmp_path / "sym_models"
    sym_dir.symlink_to(real_dir)

    monkeypatch.setenv("BS_VLM_MODEL_DIR", str(sym_dir))
    with pytest.raises(vlm_onnx_backend.VlmUnavailableError, match="symlink"):
        vlm_onnx_backend.resolve_model_dir(str(tmp_path))

    monkeypatch.setenv("BS_VLM_MODEL_DIR", "../outside_models")
    with pytest.raises(vlm_onnx_backend.VlmUnavailableError, match="escapes"):
        vlm_onnx_backend.resolve_model_dir(str(tmp_path))


def test_run_batch_rejects_non_list_and_non_string_negatives(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    img = _make_png(tmp_path / "p.png")
    for bad_negs in ("cartoon", 123, None, ["cartoon", 42]):
        batch_path = tmp_path / "bad_negs.json"
        batch_path.write_text(
            json.dumps({
                "seed": 20261230,
                "cache_dir": str(tmp_path / "cache"),
                "items": [
                    {
                        "shot_id": "s1",
                        "image": str(img),
                        "prompt": "Baghdad",
                        "negatives": bad_negs,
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
        assert vlm_scorer.run_batch(args) == 1
        assert "'negatives' must be a list of strings" in capsys.readouterr().err


def test_warm_cache_batch_skips_vis_sess_and_reuses_stat_digests_and_single_flush(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    img = _make_png(tmp_path / "warm.png")
    sha = vlm_scorer.compute_file_sha256(str(img))
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    # Pre-populate disk embedding cache (100% cache hit)
    rec = {
        "model_version": vlm_scorer.OFFLINE_MODEL_VERSION,
        "image_sha256": sha,
        "embedding": [1.0 / math.sqrt(768.0)] * 768,
        "stats": {"width": 64, "height": 64, "non_empty_8_bins": 5, "mean_edge": 0.1},
    }
    vlm_scorer._save_cached_record(
        str(cache_dir),
        vlm_scorer.OFFLINE_MODEL_VERSION,
        sha,
        rec,
        repo_root=str(tmp_path),
    )

    st = img.lstat()
    digests_path = tmp_path / "digests.json"
    digests_path.write_text(
        json.dumps({
            "plates": {
                str(img): {
                    "sha256": sha,
                    "st_size": st.st_size,
                    "st_mtime_ns": st.st_mtime_ns,
                    "st_ino": st.st_ino,
                }
            }
        }),
        encoding="utf-8",
    )

    # Reset runtime cache and ensure _vis_sess is NOT initialized on 100% cache hit
    vlm_onnx_backend.reset_runtime_cache()
    rt = vlm_onnx_backend.get_runtime(str(REPO_ROOT))
    assert rt._vis_sess is None

    # Count _save_text_cache flushes and compute_file_sha256 calls
    save_calls: list[int] = []
    real_save = rt._save_text_cache

    def _counting_save() -> None:
        save_calls.append(1)
        real_save()

    monkeypatch.setattr(rt, "_save_text_cache", _counting_save)
    hash_calls: list[str] = []
    monkeypatch.setattr(
        vlm_scorer,
        "compute_file_sha256",
        lambda p: (hash_calls.append(p), sha)[1],
    )

    batch_path = tmp_path / "warm_batch.json"
    batch_path.write_text(
        json.dumps({
            "seed": 20261230,
            "cache_dir": str(cache_dir),
            "plate_digests": str(digests_path),
            "items": [
                {
                    "shot_id": "s1",
                    "image": str(img),
                    "sha256": sha,
                    "prompt": "unique prompt alpha 12345",
                },
                {
                    "shot_id": "s2",
                    "image": str(img),
                    "sha256": sha,
                    "prompt": "unique prompt beta 67890",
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
    assert vlm_scorer.run_batch(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["cache_hits"] == 2
    assert payload["unique_images_encoded"] == 0
    assert rt._vis_sess is None
    assert hash_calls == []
    assert len(save_calls) <= 1

    # Forged sha256_hint must STILL be rejected even with valid plate_digests
    forged_batch = tmp_path / "forged_batch.json"
    forged_batch.write_text(
        json.dumps({
            "seed": 20261230,
            "cache_dir": str(cache_dir),
            "plate_digests": str(digests_path),
            "items": [
                {
                    "shot_id": "s1",
                    "image": str(img),
                    "sha256": "f" * 64,
                    "prompt": "p1",
                },
            ],
        }),
        encoding="utf-8",
    )
    args_forged = argparse.Namespace(
        manifest_batch=str(forged_batch),
        cache_dir="",
        repo_root=str(tmp_path),
        seed=20261230,
        json=True,
    )
    assert vlm_scorer.run_batch(args_forged) == 1
    assert "forged or mismatched sha256_hint" in capsys.readouterr().err
