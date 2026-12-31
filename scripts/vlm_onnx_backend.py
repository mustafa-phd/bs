#!/usr/bin/env python3
"""Pinned local ONNX Runtime SigLIP vision-language backend for scripts/vlm_scorer.py.

Downloads and SHA-256-verifies model artifacts ONLY when explicitly invoked via
`python3 scripts/vlm_onnx_backend.py --setup` (called from `make setup`).
During inference (`make qc`, `make test`), operates 100% offline with zero network
calls and fails closed with `VlmUnavailableError` if ONNX Runtime or any pinned
artifact is missing or fails SHA-256 verification.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import os
import sys
import urllib.request
from pathlib import Path

from PIL import Image

ONNX_MODEL_VERSION = "bs-vlm-siglip-base-patch16-224-int8-v2"
MODEL_SUBDIR = "siglip-base-patch16-224-int8"
HF_COMMIT = "4649052661e53c7000355844105f8a1792088239"
HF_BASE_URL = (
    f"https://huggingface.co/Xenova/siglip-base-patch16-224/resolve/{HF_COMMIT}"
)

PINNED_ARTIFACTS: tuple[tuple[str, str, str], ...] = (
    (
        "vision_model_int8.onnx",
        f"{HF_BASE_URL}/onnx/vision_model_int8.onnx",
        "6d00762fcb4aef9bdee1b886fcccc7df466f9eae321e180f97d88e24fa13ac72",
    ),
    (
        "text_model_int8.onnx",
        f"{HF_BASE_URL}/onnx/text_model_int8.onnx",
        "9cb5102160e2a2b90c0a999ed6c2b4090865c9d5aa08f09cd10993ad9b38bd5f",
    ),
    (
        "tokenizer.json",
        f"{HF_BASE_URL}/tokenizer.json",
        "4a17c975210be5ab4c36b47d8dae4eefb866dbfb1e676e394aad85dc30a3ae08",
    ),
)

SIGLIP_IMAGE_SIZE = 224
SIGLIP_MAX_TOKENS = 64
SIGLIP_EOS_PAD_ID = 1

ADVERSARIAL_DISTRACTORS: tuple[str, ...] = (
    "a bright yellow rubber duck floating in a bubble bath",
    "a penguin standing on Antarctic ice",
    "a pepperoni pizza on a wooden dining table",
    "a red sports car driving on a mountain race track",
    "a golden retriever dog playing on a sunny beach",
    "an acoustic guitar resting on a sofa",
    "a bowl of fresh sushi and chopsticks",
    "a steam locomotive train crossing a snowy bridge",
    "a colorful coral reef with tropical fish underwater",
    "a field of blooming yellow sunflowers",
    "a cat sleeping on a knitted blanket",
    "an astronaut walking on the surface of the moon",
)

_SCRIPT_REPO_ROOT = Path(__file__).resolve().parents[1]


class VlmUnavailableError(RuntimeError):
    """Raised when ONNX Runtime or pinned SigLIP model artifacts are unavailable."""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def resolve_model_dir(repo_root: str | None = None) -> Path:
    env_dir = os.environ.get("BS_VLM_MODEL_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    if repo_root:
        cand = Path(repo_root) / ".blood-cache" / "vlm-models" / MODEL_SUBDIR
        if cand.is_dir():
            return cand
    return _SCRIPT_REPO_ROOT / ".blood-cache" / "vlm-models" / MODEL_SUBDIR


def verify_pinned_artifacts(model_dir: Path) -> None:
    if not model_dir.is_dir():
        raise VlmUnavailableError(
            f"vlm_unavailable: ONNX model directory missing: {model_dir} "
            "(run `make setup` to install pinned SigLIP artifacts)"
        )
    for filename, _url, expected_sha in PINNED_ARTIFACTS:
        p = model_dir / filename
        if not p.is_file() or p.is_symlink():
            raise VlmUnavailableError(
                f"vlm_unavailable: missing or invalid pinned model file: {p}"
            )
        actual_sha = _sha256_file(p)
        if actual_sha != expected_sha:
            raise VlmUnavailableError(
                f"vlm_unavailable: SHA-256 mismatch for {filename}: "
                f"expected={expected_sha}, actual={actual_sha}"
            )


class _SiglipRuntime:
    def __init__(self, model_dir: Path) -> None:
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise VlmUnavailableError(
                f"vlm_unavailable: missing ONNX VLM dependency ({exc}); "
                "run `make setup`"
            ) from exc

        verify_pinned_artifacts(model_dir)
        self.np = np
        self.model_dir = model_dir
        sess_opts = ort.SessionOptions()
        sess_opts.inter_op_num_threads = 1
        sess_opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        try:
            self.vis_sess = ort.InferenceSession(
                str(model_dir / "vision_model_int8.onnx"),
                sess_options=sess_opts,
                providers=["CPUExecutionProvider"],
            )
            self.txt_sess = ort.InferenceSession(
                str(model_dir / "text_model_int8.onnx"),
                sess_options=sess_opts,
                providers=["CPUExecutionProvider"],
            )
            raw_tok = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
            self.tokenizer = (
                raw_tok.compile()
                if hasattr(raw_tok, "compile") and not hasattr(raw_tok, "encode")
                else raw_tok
            )
        except Exception as exc:
            raise VlmUnavailableError(
                f"vlm_unavailable: failed to initialize ONNX SigLIP runtime: {exc}"
            ) from exc

        self._text_cache: dict[str, list[float]] = {}
        self._distractor_embs: list[list[float]] | None = None

    def encode_image_pil(self, rgb_im: Image.Image) -> list[float]:
        np = self.np
        resized = rgb_im.resize(
            (SIGLIP_IMAGE_SIZE, SIGLIP_IMAGE_SIZE), Image.Resampling.BICUBIC
        )
        arr = np.asarray(resized, dtype=np.float32) / 255.0
        arr = (arr - 0.5) / 0.5
        arr = np.transpose(arr, (2, 0, 1))[None, ...]
        out = self.vis_sess.run(["pooler_output"], {"pixel_values": arr})[0][0]
        norm = float(np.linalg.norm(out))
        if norm <= 1e-12:
            return [0.0] * int(out.shape[0])
        vec = out / norm
        return [round(float(v), 6) for v in vec.tolist()]

    def encode_text(self, text: str) -> list[float]:
        key = text.lower().strip()
        cached = self._text_cache.get(key)
        if cached is not None:
            return cached
        np = self.np
        enc = self.tokenizer.encode(key)
        ids = list(enc.ids[: SIGLIP_MAX_TOKENS - 1])
        if not ids or ids[-1] != SIGLIP_EOS_PAD_ID:
            ids.append(SIGLIP_EOS_PAD_ID)
        if len(ids) < SIGLIP_MAX_TOKENS:
            ids.extend([SIGLIP_EOS_PAD_ID] * (SIGLIP_MAX_TOKENS - len(ids)))
        arr = np.array([ids[:SIGLIP_MAX_TOKENS]], dtype=np.int64)
        out = self.txt_sess.run(["pooler_output"], {"input_ids": arr})[0][0]
        norm = float(np.linalg.norm(out))
        if norm <= 1e-12:
            vec_list = [0.0] * int(out.shape[0])
        else:
            vec_list = [round(float(v), 6) for v in (out / norm).tolist()]
        self._text_cache[key] = vec_list
        return vec_list

    def distractor_embeddings(self) -> list[list[float]]:
        if self._distractor_embs is None:
            self._distractor_embs = [
                self.encode_text(d) for d in ADVERSARIAL_DISTRACTORS
            ]
        return self._distractor_embs


_RUNTIME_CACHE: dict[str, _SiglipRuntime] = {}


def get_runtime(repo_root: str | None = None) -> _SiglipRuntime:
    model_dir = resolve_model_dir(repo_root)
    key = str(model_dir.resolve()) if model_dir.exists() else str(model_dir)
    rt = _RUNTIME_CACHE.get(key)
    if rt is None:
        rt = _SiglipRuntime(model_dir)
        _RUNTIME_CACHE[key] = rt
    else:
        # Re-verify files still exist on disk (guards against mid-run deletion)
        for filename, _url, _sha in PINNED_ARTIFACTS:
            if not (model_dir / filename).is_file():
                _RUNTIME_CACHE.pop(key, None)
                raise VlmUnavailableError(
                    f"vlm_unavailable: model file disappeared: {model_dir / filename}"
                )
    return rt


def reset_runtime_cache() -> None:
    _RUNTIME_CACHE.clear()


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=False))


def _sigmoid(x: float) -> float:
    if x >= 0.0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def calibrate_siglip_score(pos_cos: float, max_distractor_cos: float) -> float:
    """Monotonic sigmoid calibration combining cosine similarity and margin."""
    margin = pos_cos - max_distractor_cos
    pos_cal = _sigmoid(32.0 * (pos_cos - 0.002))
    margin_cal = _sigmoid(28.0 * (margin - 0.015))
    sim = 0.55 * pos_cal + 0.45 * margin_cal
    if margin <= 0.0:
        sim = min(sim, 0.45)
    return round(min(0.995, max(0.0, sim)), 4)


def score_embedding_against_prompt(
    image_embedding: list[float],
    prompt: str,
    negatives: list[str],
    repo_root: str | None = None,
) -> tuple[float, str]:
    rt = get_runtime(repo_root)
    if not prompt.strip():
        return 0.0, "empty_prompt"
    pos_emb = rt.encode_text(prompt)
    pos_cos = _dot(image_embedding, pos_emb)
    if not prompt.lower().strip().startswith(("a photo of ", "a photograph of ")):
        tpl_emb = rt.encode_text(f"a photo of {prompt.strip()}")
        pos_cos = max(pos_cos, _dot(image_embedding, tpl_emb))

    # Check visual semantic match against explicit negative prompts
    for raw_neg in negatives:
        neg = raw_neg.strip()
        if not neg or len(neg) < 3:
            continue
        neg_lo = neg.lower()
        if neg_lo in (
            "neon_pink",
            "green_screen",
            "greenscreen",
            "flat_color",
            "solid_color",
            "blank",
            "low_res",
            "text_overlay",
        ):
            continue
        neg_emb = rt.encode_text(neg)
        neg_cos = _dot(image_embedding, neg_emb)
        if neg_cos > 0.055 and neg_cos > pos_cos + 0.020:
            return 0.22, neg

    # Adversarial distractor margin check
    distractor_sims = [_dot(image_embedding, d) for d in rt.distractor_embeddings()]
    max_dist = max(distractor_sims) if distractor_sims else -1.0
    sim = calibrate_siglip_score(pos_cos, max_dist)
    return sim, ""


def setup_pinned_models(model_dir: Path) -> int:
    model_dir.mkdir(parents=True, exist_ok=True)
    for filename, url, expected_sha in PINNED_ARTIFACTS:
        dst = model_dir / filename
        if dst.is_file() and not dst.is_symlink():
            if _sha256_file(dst) == expected_sha:
                print(f"  [OK] {filename} (sha256 verified)")
                continue
            dst.unlink()
        if not url.startswith("https://"):
            raise ValueError(f"refusing non-HTTPS artifact URL: {url}")
        tmp = model_dir / f".{filename}.tmp.{os.getpid()}"
        print(f"  Downloading {filename} ...")
        req = urllib.request.Request(  # noqa: S310
            url, headers={"User-Agent": "BloodshotSetup/1.0"}
        )
        with (
            urllib.request.urlopen(req, timeout=180) as resp,  # noqa: S310
            open(tmp, "wb") as out_f,
        ):
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                out_f.write(chunk)
        actual_sha = _sha256_file(tmp)
        if actual_sha != expected_sha:
            tmp.unlink(missing_ok=True)
            sys.stderr.write(
                f"ERROR: SHA-256 mismatch for {filename}: "
                f"expected={expected_sha}, actual={actual_sha}\n"
            )
            return 1
        os.replace(tmp, dst)
        print(f"  [OK] {filename} (downloaded & sha256 verified)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Pinned ONNX SigLIP VLM setup/verify")
    parser.add_argument(
        "--setup", action="store_true", help="Download and verify pinned ONNX models"
    )
    parser.add_argument(
        "--verify", action="store_true", help="Verify pinned ONNX models offline"
    )
    parser.add_argument("--model-dir", default="", help="Override model directory")
    args = parser.parse_args()
    model_dir = Path(args.model_dir) if args.model_dir else resolve_model_dir()
    if args.setup:
        return setup_pinned_models(model_dir)
    if args.verify:
        try:
            verify_pinned_artifacts(model_dir)
        except VlmUnavailableError as exc:
            sys.stderr.write(f"{exc}\n")
            return 1
        print(f"OK: verified pinned ONNX SigLIP artifacts in {model_dir}")
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
