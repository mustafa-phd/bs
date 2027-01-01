"""Tests for fail-closed heuristic-only VLM guards in scripts/vlm_scorer_features.py."""

from __future__ import annotations

import pathlib
import sys

import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import vlm_scorer_features as vsf  # noqa: E402


def test_is_real_vlm_record_rejects_heuristic_and_zero_embeddings() -> None:
    assert not vsf.is_real_vlm_record(
        {"model_version": "local-semantic-vlm-v1", "embedding": [1.0, 0.0]}
    )
    assert not vsf.is_real_vlm_record(
        {"model_version": "local-heuristic-v1", "embedding": [1.0, 0.0]}
    )
    assert not vsf.is_real_vlm_record({"model_version": "", "embedding": [1.0, 0.0]})
    assert not vsf.is_real_vlm_record(
        {
            "model_version": "siglip-base-patch16-224-onnx-v1",
            "embedding": [0.0, 0.0, 0.0],
        }
    )
    assert vsf.is_real_vlm_record(
        {
            "model_version": "siglip-base-patch16-224-onnx-v1",
            "embedding": [0.6, 0.8],
        }
    )


def test_evaluate_semantic_verification_status_fails_closed_on_heuristic() -> None:
    incomplete = vsf.evaluate_semantic_verification_status(
        {"model_version": "local-semantic-vlm-v1", "embedding": [1.0, 0.0]},
        similarity=0.95,
        negative_hit="",
    )
    assert incomplete["status"] == "INCOMPLETE"
    assert incomplete["passed"] is False
    assert incomplete["points"] == 0
    assert incomplete["max_points"] == 30

    passed = vsf.evaluate_semantic_verification_status(
        {
            "model_version": "siglip-base-patch16-224-onnx-v1",
            "embedding": [0.6, 0.8],
        },
        similarity=0.88,
        negative_hit="",
    )
    assert passed["status"] == "PASS"
    assert passed["passed"] is True
    assert passed["points"] == 30


def test_score_features_against_prompt_raises_on_heuristic_record() -> None:
    heuristic_rec = {
        "model_version": "local-semantic-vlm-v1",
        "embedding": [0.5, 0.5],
        "stats": {
            "width": 1280,
            "height": 720,
            "contrast_ratio": 12.0,
            "non_dark_ratio": 0.35,
            "text_band_edge_density": 0.12,
        },
    }
    with pytest.raises(vsf.VlmUnavailableError, match="vlm_incomplete"):
        vsf.score_features_against_prompt(
            heuristic_rec,
            "clips/ch01_s01_hook.png",
            "test prompt",
            [],
            42,
        )
