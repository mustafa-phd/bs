"""Unit tests for VLM plate vs clip scoring modes."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import vlm_onnx_backend as backend  # noqa: E402


class _FakeRuntime:
    """Deterministic stub runtime to test plate vs clip scoring semantics."""

    def __init__(self, dot_by_text: dict[str, float]) -> None:
        self.np = np
        self._dot_by_text = {k.lower().strip(): v for k, v in dot_by_text.items()}

    def _vec(self, score: float) -> list[float]:
        v = [0.0] * backend.SIGLIP_EMBED_DIM
        v[0] = float(score)
        return v

    def encode_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(self._dot_by_text.get(t.lower().strip(), 0.0)) for t in texts]

    def hard_exclusion_matrix(self):
        return np.asarray(
            self.encode_texts(list(backend.HARD_EXCLUSION_PROMPTS)), dtype=np.float32
        )

    def distractor_matrix(self):
        return np.asarray(
            self.encode_texts(list(backend.ADVERSARIAL_DISTRACTORS)), dtype=np.float32
        )


def _unit_img_vec() -> list[float]:
    v = [0.0] * backend.SIGLIP_EMBED_DIM
    v[0] = 1.0
    return v


def test_clip_mode_constants_omit_only_cgi_entry() -> None:
    assert backend.CLIP_ADVERSARIAL_DISTRACTORS == backend.ADVERSARIAL_DISTRACTORS[1:]
    assert backend.CLIP_HARD_EXCLUSION_PROMPTS == backend.HARD_EXCLUSION_PROMPTS[1:]
    assert "CGI" in backend.HARD_EXCLUSION_PROMPTS[0]
    assert "CGI" in backend.ADVERSARIAL_DISTRACTORS[0]
    assert all("CGI" not in p for p in backend.CLIP_HARD_EXCLUSION_PROMPTS)


def test_plate_mode_triggers_cgi_exclusion_while_clip_mode_passes() -> None:
    cgi_excl = backend.HARD_EXCLUSION_PROMPTS[0]
    prompt = "cinematic 3D editorial graphic with Arabic title"
    rt = _FakeRuntime({prompt: 0.12, f"a photo of {prompt}": 0.05, cgi_excl: 0.10})
    with mock.patch.object(backend, "get_runtime", return_value=rt):
        plate_sim, plate_neg = backend.score_embedding_against_prompt(
            _unit_img_vec(), prompt, [], scoring_mode="plate"
        )
        clip_sim, clip_neg = backend.score_embedding_against_prompt(
            _unit_img_vec(), prompt, [], scoring_mode="clip"
        )
    assert plate_neg == cgi_excl
    assert plate_sim == 0.22
    assert clip_neg == ""
    assert clip_sim > 0.70


def test_clip_mode_still_enforces_non_cgi_hard_exclusions() -> None:
    foreign_flag_excl = backend.HARD_EXCLUSION_PROMPTS[2]
    prompt = "Baghdad courthouse documentary frame"
    rt = _FakeRuntime({prompt: 0.12, foreign_flag_excl: 0.10})
    with mock.patch.object(backend, "get_runtime", return_value=rt):
        clip_sim, clip_neg = backend.score_embedding_against_prompt(
            _unit_img_vec(), prompt, [], scoring_mode="clip"
        )
    assert clip_neg == foreign_flag_excl
    assert clip_sim == 0.22


def test_clip_mode_does_not_prepend_a_photo_of() -> None:
    prompt = "stylized editorial dashboard"
    seen: list[str] = []

    class _RecordingRuntime(_FakeRuntime):
        def encode_texts(self, texts: list[str]) -> list[list[float]]:
            seen.extend(texts)
            return super().encode_texts(texts)

    rt = _RecordingRuntime({prompt: 0.11})
    with mock.patch.object(backend, "get_runtime", return_value=rt):
        backend.score_embedding_against_prompt(
            _unit_img_vec(), prompt, [], scoring_mode="clip"
        )
    assert prompt in seen
    assert f"a photo of {prompt}" not in seen


def test_invalid_scoring_mode_raises_value_error() -> None:
    with pytest.raises(ValueError, match="unsupported scoring_mode"):
        backend.score_embedding_against_prompt(
            _unit_img_vec(), "baghdad", [], scoring_mode="invalid"
        )


def test_cli_mode_flag_accepted_on_live_clip() -> None:
    clip = REPO_ROOT / "videos/iraq-digital-govt/clips/ch01_s01_hook.png"
    if not clip.is_file():
        pytest.skip("ch01_s01_hook.png not present")
    env = dict(os.environ)
    prompt = (
        "cinematic documentary Baghdad skyline at twilight "
        "with Arabic editorial overlay"
    )
    res = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(SCRIPTS_DIR / "vlm_scorer.py"),
            "--image",
            str(clip),
            "--prompt",
            prompt,
            "--mode",
            "clip",
            "--repo-root",
            str(REPO_ROOT),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert "similarity" in data
    assert data["negative_hit"] == ""
