#!/usr/bin/env python3
"""Pinned offline ONNX Runtime SigLIP v5 backend for scripts/vlm_scorer.py."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

from PIL import Image

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from vlm_onnx_artifacts import (  # noqa: E402
    ALLOWED_DOWNLOAD_HOST_SUFFIXES,
    DEFAULT_MAX_ARTIFACT_BYTES,
    HF_BASE_URL,
    HF_COMMIT,
    MAX_ARTIFACT_BYTES,
    MAX_TEXT_CACHE_BYTES,
    MODEL_SUBDIR,
    PINNED_ARTIFACTS,
    VlmUnavailableError,
    _is_allowed_download_url,
    _open_regular_nofollow,
    _read_verified_artifact_bytes,
    _SafeRedirectHandler,
    _sha256_file,
    _validate_model_dir_path,
    resolve_model_dir,
    setup_pinned_models_with,
    verify_pinned_artifacts,
)

__all__ = [
    "ADVERSARIAL_DISTRACTORS",
    "ALLOWED_DOWNLOAD_HOST_SUFFIXES",
    "DEFAULT_MAX_ARTIFACT_BYTES",
    "HARD_EXCLUSION_PROMPTS",
    "HF_BASE_URL",
    "HF_COMMIT",
    "MAX_ARTIFACT_BYTES",
    "MAX_TEXT_CACHE_BYTES",
    "MODEL_SUBDIR",
    "ONNX_MODEL_VERSION",
    "PINNED_ARTIFACTS",
    "SIGLIP_EMBED_DIM",
    "SIGLIP_EOS_PAD_ID",
    "SIGLIP_IMAGE_SIZE",
    "SIGLIP_MAX_TOKENS",
    "VlmUnavailableError",
    "_SafeRedirectHandler",
    "_dot",
    "_is_allowed_download_url",
    "_open_regular_nofollow",
    "_read_verified_artifact_bytes",
    "_sha256_file",
    "_validate_model_dir_path",
    "calibrate_siglip_score",
    "get_runtime",
    "main",
    "reset_runtime_cache",
    "resolve_model_dir",
    "score_embedding_against_prompt",
    "setup_pinned_models",
    "verify_pinned_artifacts",
]

ONNX_MODEL_VERSION = "bs-vlm-siglip-base-patch16-224-int8-v5"
SIGLIP_IMAGE_SIZE, SIGLIP_MAX_TOKENS = 224, 64
SIGLIP_EOS_PAD_ID, SIGLIP_EMBED_DIM = 1, 768

ADVERSARIAL_DISTRACTORS: tuple[str, ...] = (
    "a retail store shelf displaying mobile phones and price tags",
    "a subway platform, train station, or metro fare card litter",
    "an electronic circuit board pinout schematic diagram with text labels",
    "military soldiers in camouflage uniforms and combat helmets",
    "a vintage black-and-white monochrome archival photograph or engraving print",
    "a European palace hall, castle interior, or carved wooden monastery figurines",
    "a hand-drawn cartoon illustration, comic strip, or ink sketch on paper",
    "a flat close-up scan of an antique or foreign paper currency banknote",
    "a geographic map diagram of crude oil pipelines and refineries",
    "a trade show exhibition booth or tourists standing in a museum hallway",
    "a commercial storefront or office building exterior with large branded signage",
    "a courtroom or assembly interior displaying foreign national flags",
    "an open double wooden barn door seen from inside a rustic stone shed",
    "a daytime construction site with yellow tower cranes and concrete scaffolding",
    "a person outdoors holding a smartphone next to a tripod sensor",
    "a closed wooden street door on a building facade with blue ceramic tiles",
    "a small corner shop storefront with a painted signboard",
    "ornate Islamic mosque domes and minaret exterior under a blue sky",
    "rows of folded one dollar paper bills arranged in a homemade money display",
    "a stack of hardcover legal and insurance textbooks on a library shelf",
)

HARD_EXCLUSION_PROMPTS: tuple[str, ...] = (
    "a railway freight container gantry crane with branded shipping containers",
    "officials in dark suits signing a paper treaty at a banquet table"
    " with national flags",
    "a foreign parliament legislative chamber with tiered red or blue seating",
    "a neoclassical American marble or brick federal courthouse facade with columns",
    "a retro wood-paneled museum office exhibit with vintage furniture",
    "a close-up of a rapid medical antigen diagnostic test kit with printed text",
    "a courtroom or classroom with wooden desks and white walls",
    "soldiers in uniform standing in military formation on a dirt field"
    " in front of a palace",
    "a flat scanned antique or foreign paper currency bill reverse side",
    "a foreign non-Iraqi rupiah rupee or peso currency banknote",
    "a faded vintage 1950s archival film photograph of a desert town",
    "a vintage 1950s black-and-white monochrome archival laboratory photograph",
    "two hanging pendant lamps suspended from a horizontal bar on a ceiling",
    "an indoor grand staircase displaying a foreign national flag in a display case",
    "a small corner shop storefront with a painted signboard",
    "a government official in a suit speaking at a conference desk"
    " with microphone and American flag",
    "a hand holding an Android smartphone showing the Wikipedia mobile app",
    "an antique ornate inkwell and calligraphy pen museum artifact",
    "a ceremonial wooden gavel with an engraved brass plaque in a museum display case",
    "a closed wooden street door framed by blue ceramic wall tiles",
    "a modern European glass skyscraper office tower with a corporate logo",
    "an open double wooden barn door inside a dark rustic stone shed",
    "military officers in dress uniforms signing a document at a ceremony desk",
)

_SKIP_TEXT_NEGS = frozenset({
    "neon_pink", "green_screen", "greenscreen", "flat_color",
    "solid_color", "blank", "low_res", "text_overlay",
})


def _norm_vec(np: Any, out: Any) -> list[float]:
    norm = float(np.linalg.norm(out))
    if norm <= 1e-12:
        return [0.0] * int(out.shape[0])
    return [round(float(v), 6) for v in (out / norm).tolist()]


class _SiglipRuntime:
    def __init__(self, model_dir: Path) -> None:
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise VlmUnavailableError(f"vlm_unavailable: missing dep ({exc})") from exc
        model_dir = _validate_model_dir_path(model_dir)
        verify_pinned_artifacts(
            model_dir,
            pinned_artifacts=PINNED_ARTIFACTS,
            max_artifact_bytes=MAX_ARTIFACT_BYTES,
        )
        self.np, self._ort, self.model_dir = np, ort, model_dir
        self._sha_by_name = {fn: sha for fn, _u, sha in PINNED_ARTIFACTS}
        self._sess_opts = ort.SessionOptions()
        self._sess_opts.inter_op_num_threads = 1
        self._sess_opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        self._vis_sess = self._txt_sess = None
        try:
            tok_b = _read_verified_artifact_bytes(
                model_dir,
                "tokenizer.json",
                self._sha_by_name["tokenizer.json"],
                max_artifact_bytes=MAX_ARTIFACT_BYTES,
            )
            rtok = Tokenizer.from_str(tok_b.decode("utf-8"))
            has_comp = hasattr(rtok, "compile") and not hasattr(rtok, "encode")
            self.tokenizer = rtok.compile() if has_comp else rtok
        except VlmUnavailableError:
            raise
        except Exception as exc:
            raise VlmUnavailableError(f"vlm_unavailable: tokenizer: {exc}") from exc
        self._text_cache_path = model_dir / f".text_emb_cache_{ONNX_MODEL_VERSION}.json"
        self._text_cache: dict[str, list[float]] = self._load_text_cache()
        self._text_cache_dirty = self._defer_text_cache_flush = False
        self._distractor_embs: list[list[float]] | None = None
        self._distractor_mat, self._hard_excl_mat = None, None

    def _load_onnx_session(self, fn: str, label: str):
        try:
            sha = self._sha_by_name[fn]
            data = _read_verified_artifact_bytes(
                self.model_dir, fn, sha, max_artifact_bytes=MAX_ARTIFACT_BYTES
            )
            return self._ort.InferenceSession(
                data, sess_options=self._sess_opts, providers=["CPUExecutionProvider"]
            )
        except VlmUnavailableError:
            raise
        except Exception as exc:
            raise VlmUnavailableError(f"vlm_unavailable: {label}: {exc}") from exc

    def _get_vis_sess(self):
        if self._vis_sess is None:
            self._vis_sess = self._load_onnx_session("vision_model_int8.onnx", "vision")
        return self._vis_sess

    vis_sess = property(_get_vis_sess)

    def _get_txt_sess(self):
        if self._txt_sess is None:
            self._txt_sess = self._load_onnx_session("text_model_int8.onnx", "text")
        return self._txt_sess

    def _load_text_cache(self) -> dict[str, list[float]]:
        p = self._text_cache_path
        if not p.exists() or p.is_symlink():
            return {}
        try:
            raw = json.loads(_open_regular_nofollow(p, MAX_TEXT_CACHE_BYTES).decode())
            if not isinstance(raw, dict):
                return {}
            return {
                k: [float(x) for x in v]
                for k, v in raw.items()
                if isinstance(k, str)
                and isinstance(v, list)
                and len(v) == SIGLIP_EMBED_DIM
                and all(
                    isinstance(x, (int, float))
                    and not isinstance(x, bool)
                    and math.isfinite(float(x))
                    for x in v
                )
            }
        except (OSError, ValueError, VlmUnavailableError):
            return {}

    def _save_text_cache(self) -> None:
        try:
            tmp = self.model_dir / f".text_cache_{ONNX_MODEL_VERSION}.tmp.{os.getpid()}"
            body = json.dumps(self._text_cache, separators=(",", ":"))
            tmp.write_text(body, encoding="utf-8")
            os.replace(tmp, self._text_cache_path)
            self._text_cache_dirty = False
        except OSError:
            pass

    def flush_text_cache(self) -> None:
        if self._text_cache_dirty:
            self._save_text_cache()

    def encode_images_pil(
        self, rgb_images: list[Image.Image], batch_size: int = 8
    ) -> list[list[float]]:
        if not rgb_images:
            return []
        np, sess, res, step = (
            self.np,
            self._get_vis_sess(),
            [],
            max(1, int(batch_size)),
        )
        sz, bicubic = (SIGLIP_IMAGE_SIZE, SIGLIP_IMAGE_SIZE), Image.Resampling.BICUBIC
        for i in range(0, len(rgb_images), step):
            batch = [
                np.transpose(
                    (np.asarray(im.resize(sz, bicubic), dtype=np.float32) / 127.5) - 1,
                    (2, 0, 1),
                )
                for im in rgb_images[i : i + step]
            ]
            pv = np.stack(batch, axis=0)
            outs = sess.run(["pooler_output"], {"pixel_values": pv})[0]
            res.extend(_norm_vec(np, out) for out in outs)
        return res

    def encode_image_pil(self, rgb_im: Image.Image) -> list[float]:
        return self.encode_images_pil([rgb_im], batch_size=1)[0]

    def encode_texts(self, texts: list[str]) -> list[list[float]]:
        keys = [t.lower().strip() for t in texts]
        missing = list(dict.fromkeys(k for k in keys if k not in self._text_cache))
        if missing:
            np, rows = self.np, []
            for k in missing:
                ids = list(self.tokenizer.encode(k).ids[: SIGLIP_MAX_TOKENS - 1])
                if not ids or ids[-1] != SIGLIP_EOS_PAD_ID:
                    ids.append(SIGLIP_EOS_PAD_ID)
                ids.extend([SIGLIP_EOS_PAD_ID] * max(0, SIGLIP_MAX_TOKENS - len(ids)))
                rows.append(ids[:SIGLIP_MAX_TOKENS])
            outs = self._get_txt_sess().run(
                ["pooler_output"], {"input_ids": np.array(rows, dtype=np.int64)}
            )[0]
            for k, out in zip(missing, outs, strict=True):
                self._text_cache[k] = _norm_vec(np, out)
            self._text_cache_dirty = True
            if not self._defer_text_cache_flush:
                self._save_text_cache()
        return [self._text_cache[k] for k in keys]

    def encode_text(self, text: str) -> list[float]:
        return self.encode_texts([text])[0]

    def distractor_embeddings(self) -> list[list[float]]:
        if self._distractor_embs is None:
            self._distractor_embs = self.encode_texts(list(ADVERSARIAL_DISTRACTORS))
        return self._distractor_embs

    def distractor_matrix(self):
        if self._distractor_mat is None:
            embs = self.distractor_embeddings()
            self._distractor_mat = self.np.asarray(embs, dtype=self.np.float32)
        return self._distractor_mat

    def hard_exclusion_matrix(self):
        if self._hard_excl_mat is None:
            embs = self.encode_texts(list(HARD_EXCLUSION_PROMPTS))
            self._hard_excl_mat = self.np.asarray(embs, dtype=self.np.float32)
        return self._hard_excl_mat


_RUNTIME_CACHE: dict[str, _SiglipRuntime] = {}


def get_runtime(repo_root: str | None = None) -> _SiglipRuntime:
    model_dir = resolve_model_dir(repo_root)
    key = str(model_dir.resolve()) if model_dir.exists() else str(model_dir)
    rt = _RUNTIME_CACHE.get(key)
    if rt is None:
        rt = _SiglipRuntime(model_dir)
        _RUNTIME_CACHE[key] = rt
    else:
        for fn, _u, _s in PINNED_ARTIFACTS:
            if not (model_dir / fn).is_file():
                _RUNTIME_CACHE.pop(key, None)
                raise VlmUnavailableError(f"vlm_unavailable: missing {model_dir / fn}")
    return rt


def reset_runtime_cache() -> None:
    _RUNTIME_CACHE.clear()


def _dot(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError(f"embedding dimension mismatch: {len(a)} != {len(b)}")
    return sum(x * y for x, y in zip(a, b, strict=True))


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x)) if x >= 0.0 else (z := math.exp(x)) / (1.0 + z)


def calibrate_siglip_score(pos_cos: float, max_distractor_cos: float) -> float:
    margin = pos_cos - max_distractor_cos
    s1 = _sigmoid(28.0 * (pos_cos - 0.028))
    sim = 0.45 * s1 + 0.55 * _sigmoid(30.0 * (margin - 0.015))
    if pos_cos <= 0.0:
        sim = min(sim, 0.25 * _sigmoid(24.0 * pos_cos))
    elif pos_cos < 0.075:
        sim = min(sim, 0.25 + (pos_cos / 0.075) * 0.49)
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
    negs = [
        n
        for raw in negatives
        if len(n := raw.strip()) >= 3 and n.lower() not in _SKIP_TEXT_NEGS
    ]
    img_vec = rt.np.asarray(image_embedding, dtype=rt.np.float32)
    if img_vec.ndim != 1 or int(img_vec.shape[0]) != SIGLIP_EMBED_DIM:
        raise ValueError(
            f"image embedding dimension mismatch: expected ({SIGLIP_EMBED_DIM},), "
            f"got {img_vec.shape}"
        )
    all_mat = rt.np.asarray(rt.encode_texts(pos_prompts + negs), dtype=rt.np.float32)
    if all_mat.ndim != 2 or int(all_mat.shape[1]) != int(img_vec.shape[0]):
        raise ValueError(f"text shape mismatch: {all_mat.shape} vs {img_vec.shape}")
    dots = (all_mat @ img_vec).tolist()
    pos_cos = max(dots[: len(pos_prompts)])
    for neg, nc in zip(negs, dots[len(pos_prompts) :], strict=True):
        if nc > 0.080 or (nc > 0.070 and nc >= pos_cos - 0.010):
            return 0.22, neg
    excl_dots = (rt.hard_exclusion_matrix() @ img_vec).tolist()
    for excl, ec in zip(HARD_EXCLUSION_PROMPTS, excl_dots, strict=True):
        if ec > 0.078 or (ec > 0.075 and ec >= pos_cos - 0.005):
            return 0.22, excl
    dm = rt.distractor_matrix()
    md = float((dm @ img_vec).max()) if dm.size else -1.0
    return calibrate_siglip_score(pos_cos, md), ""


def setup_pinned_models(model_dir: Path) -> int:
    return setup_pinned_models_with(
        model_dir,
        pinned_artifacts=PINNED_ARTIFACTS,
        max_artifact_bytes=MAX_ARTIFACT_BYTES,
    )


def main() -> int:
    p = argparse.ArgumentParser(description="Pinned ONNX SigLIP VLM setup/verify")
    for fn in ("--setup", "--verify"):
        p.add_argument(fn, action="store_true")
    p.add_argument("--model-dir", default="")
    args = p.parse_args()
    md = Path(args.model_dir) if args.model_dir else resolve_model_dir()
    if args.setup:
        return setup_pinned_models(md)
    if args.verify:
        try:
            verify_pinned_artifacts(
                md,
                pinned_artifacts=PINNED_ARTIFACTS,
                max_artifact_bytes=MAX_ARTIFACT_BYTES,
            )
        except VlmUnavailableError as exc:
            sys.stderr.write(f"{exc}\n")
            return 1
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
