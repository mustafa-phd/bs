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
import json
import math
import os
import sys
import urllib.request
from pathlib import Path

from PIL import Image

ONNX_MODEL_VERSION = "bs-vlm-siglip-base-patch16-224-int8-v4"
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
    "a supermarket retail store shelf displaying mobile phones and price tags",
    "a New York City subway platform, train station, or metro fare card litter",
    "an electronic circuit board pinout schematic diagram with text labels",
    "military soldiers in camouflage uniforms and combat helmets on patrol",
    "an 18th-century monochrome historical architectural engraving print",
    "a medieval European episcopal palace hall or carved wooden monastery figurines",
    "a hand-drawn ink diagram sketched on a paper napkin with a pen",
    "a flat close-up scan of an antique vintage currency bill reverse side",
    "a geographic map diagram of crude oil pipelines and refineries",
    "a trade show exhibition booth table with banners and demo monitors",
    "a group of tourists standing with a guide inside a museum hallway",
    "a cartoon illustration or comic strip drawing",
    (
        "a brick commercial medical building exterior with large corporate roof "
        "signage and parking lot"
    ),
    (
        "a courtroom interior displaying foreign national flags behind a Taiwanese "
        "or American judge"
    ),
    (
        "a branded corporate logo sign printed on a white enclosure or prison "
        "security monitor"
    ),
    "an open double wooden barn door seen from inside a dark rustic stone shed",
    "a vintage 1950s black-and-white monochrome archival physics laboratory scan",
    (
        "a person outdoors holding a smartphone testing an acoustic military "
        "sensor on a tripod"
    ),
    (
        "daytime high-rise building construction site with yellow tower cranes "
        "and concrete scaffolding"
    ),
)

HARD_EXCLUSION_PROMPTS: tuple[str, ...] = (
    (
        "a Metrans railway freight container gantry crane with branded "
        "shipping containers"
    ),
    (
        "two foreign officials in dark suits signing a paper treaty at a "
        "banquet table with flags"
    ),
    "a German Bundestag Reichstag parliament hall with blue tiered seating",
    (
        "the United States Supreme Court marble neoclassical pediment with Equal "
        "Justice Under Law"
    ),
    "a 1970s East German Stasimuseum Berlin retro wood-paneled office exhibit",
    "a faded vintage 1950s Fortepan archival film photograph of a desert town",
    "a close-up of a German rapid COVID-19 antigen test kit with printed text",
    (
        "an empty Japanese Ritsumeikan university classroom mock courtroom with "
        "light wood desks"
    ),
    "a flat scanned vintage Central Bank one dinar paper currency bill",
    "military troops standing in formation on a dirt field in front of a palace",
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
        self._ort = ort
        self.model_dir = model_dir
        self._sess_opts = ort.SessionOptions()
        self._sess_opts.inter_op_num_threads = 1
        self._sess_opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        try:
            self.vis_sess = ort.InferenceSession(
                str(model_dir / "vision_model_int8.onnx"),
                sess_options=self._sess_opts,
                providers=["CPUExecutionProvider"],
            )
            self._txt_sess = None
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

        self._text_cache_path = model_dir / f".text_emb_cache_{ONNX_MODEL_VERSION}.json"
        self._text_cache: dict[str, list[float]] = self._load_text_cache()
        self._distractor_embs: list[list[float]] | None = None

    def _get_txt_sess(self):
        if self._txt_sess is None:
            try:
                self._txt_sess = self._ort.InferenceSession(
                    str(self.model_dir / "text_model_int8.onnx"),
                    sess_options=self._sess_opts,
                    providers=["CPUExecutionProvider"],
                )
            except Exception as exc:
                raise VlmUnavailableError(
                    "vlm_unavailable: failed to initialize "
                    f"ONNX SigLIP text session: {exc}"
                ) from exc
        return self._txt_sess

    def _load_text_cache(self) -> dict[str, list[float]]:
        try:
            cache_p = self._text_cache_path
            if cache_p.is_file() and not cache_p.is_symlink():
                raw = json.loads(cache_p.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    return {
                        k: v
                        for k, v in raw.items()
                        if isinstance(k, str) and isinstance(v, list)
                    }
        except (OSError, ValueError):
            pass
        return {}

    def _save_text_cache(self) -> None:
        try:
            tmp_name = f".text_emb_cache_{ONNX_MODEL_VERSION}.tmp.{os.getpid()}"
            tmp = self.model_dir / tmp_name
            tmp.write_text(
                json.dumps(self._text_cache, separators=(",", ":")),
                encoding="utf-8",
            )
            os.replace(tmp, self._text_cache_path)
        except OSError:
            pass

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

    def encode_texts(self, texts: list[str]) -> list[list[float]]:
        keys = [t.lower().strip() for t in texts]
        missing: list[str] = []
        seen_missing: set[str] = set()
        for k in keys:
            if k not in self._text_cache and k not in seen_missing:
                missing.append(k)
                seen_missing.add(k)
        if missing:
            np = self.np
            rows: list[list[int]] = []
            for k in missing:
                enc = self.tokenizer.encode(k)
                ids = list(enc.ids[: SIGLIP_MAX_TOKENS - 1])
                if not ids or ids[-1] != SIGLIP_EOS_PAD_ID:
                    ids.append(SIGLIP_EOS_PAD_ID)
                if len(ids) < SIGLIP_MAX_TOKENS:
                    ids.extend([SIGLIP_EOS_PAD_ID] * (SIGLIP_MAX_TOKENS - len(ids)))
                rows.append(ids[:SIGLIP_MAX_TOKENS])
            arr = np.array(rows, dtype=np.int64)
            outs = self._get_txt_sess().run(["pooler_output"], {"input_ids": arr})[0]
            for k, out in zip(missing, outs, strict=True):
                norm = float(np.linalg.norm(out))
                if norm <= 1e-12:
                    vec_list = [0.0] * int(out.shape[0])
                else:
                    vec_list = [round(float(v), 6) for v in (out / norm).tolist()]
                self._text_cache[k] = vec_list
            self._save_text_cache()
        return [self._text_cache[k] for k in keys]

    def encode_text(self, text: str) -> list[float]:
        return self.encode_texts([text])[0]

    def distractor_embeddings(self) -> list[list[float]]:
        if self._distractor_embs is None:
            self._distractor_embs = self.encode_texts(list(ADVERSARIAL_DISTRACTORS))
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
    """Monotonic sigmoid calibration with raw cosine floor and distractor margin."""
    margin = pos_cos - max_distractor_cos
    pos_cal = _sigmoid(24.0 * (pos_cos - 0.016))
    margin_cal = _sigmoid(28.0 * (margin - 0.014))
    sim = 0.42 * pos_cal + 0.58 * margin_cal
    if pos_cos < 0.058:
        sim = min(sim, 0.45 + max(0.0, pos_cos) * 4.5)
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
    pos_prompts = [prompt]
    if not prompt.lower().strip().startswith(("a photo of ", "a photograph of ")):
        pos_prompts.append(f"a photo of {prompt.strip()}")
    filtered_negs: list[str] = []
    for raw_neg in negatives:
        neg = raw_neg.strip()
        if not neg or len(neg) < 3:
            continue
        if neg.lower() in (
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
        filtered_negs.append(neg)
    all_embs = rt.encode_texts(pos_prompts + filtered_negs)
    pos_embs = all_embs[: len(pos_prompts)]
    neg_embs = all_embs[len(pos_prompts) :]
    pos_cos = max(_dot(image_embedding, emb) for emb in pos_embs)

    # Check visual semantic match against explicit negative prompts & hard exclusions
    for neg, neg_emb in zip(filtered_negs, neg_embs, strict=True):
        neg_cos = _dot(image_embedding, neg_emb)
        if neg_cos > 0.086 or (neg_cos > 0.078 and neg_cos >= pos_cos - 0.008):
            return 0.22, neg
    hard_embs = rt.encode_texts(list(HARD_EXCLUSION_PROMPTS))
    for excl, excl_emb in zip(HARD_EXCLUSION_PROMPTS, hard_embs, strict=True):
        excl_cos = _dot(image_embedding, excl_emb)
        if excl_cos > 0.086 or (excl_cos > 0.082 and excl_cos >= pos_cos):
            return 0.22, excl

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
