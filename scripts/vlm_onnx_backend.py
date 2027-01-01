#!/usr/bin/env python3
"""Pinned offline ONNX Runtime SigLIP backend for scripts/vlm_scorer.py."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import stat
import sys
from urllib import parse as _urlparse, request as _urlreq
from pathlib import Path
from typing import Any

from PIL import Image

ONNX_MODEL_VERSION = "bs-vlm-siglip-base-patch16-224-int8-v4"
MODEL_SUBDIR = "siglip-base-patch16-224-int8"
HF_COMMIT = "4649052661e53c7000355844105f8a1792088239"
HF_BASE_URL = (
    f"https://huggingface.co/Xenova/siglip-base-patch16-224/resolve/{HF_COMMIT}"
)
PINNED_ARTIFACTS: tuple[tuple[str, str, str], ...] = (
    (
        "vision_model_int8.onnx", f"{HF_BASE_URL}/onnx/vision_model_int8.onnx",
        "6d00762fcb4aef9bdee1b886fcccc7df466f9eae321e180f97d88e24fa13ac72",
    ),
    (
        "text_model_int8.onnx", f"{HF_BASE_URL}/onnx/text_model_int8.onnx",
        "9cb5102160e2a2b90c0a999ed6c2b4090865c9d5aa08f09cd10993ad9b38bd5f",
    ),
    (
        "tokenizer.json", f"{HF_BASE_URL}/tokenizer.json",
        "4a17c975210be5ab4c36b47d8dae4eefb866dbfb1e676e394aad85dc30a3ae08",
    ),
)

SIGLIP_IMAGE_SIZE, SIGLIP_MAX_TOKENS = 224, 64
SIGLIP_EOS_PAD_ID, SIGLIP_EMBED_DIM = 1, 768
MAX_TEXT_CACHE_BYTES, DEFAULT_MAX_ARTIFACT_BYTES = 16 * 1024 * 1024, 150 * 1024 * 1024
MAX_ARTIFACT_BYTES: dict[str, int] = {
    "vision_model_int8.onnx": 150 * 1024 * 1024,
    "text_model_int8.onnx": 150 * 1024 * 1024, "tokenizer.json": 16 * 1024 * 1024,
}
ALLOWED_DOWNLOAD_HOST_SUFFIXES: tuple[str, ...] = ("huggingface.co", "hf.co")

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
    "a brick commercial medical building exterior with large corporate roof signage"
    " and parking lot",
    "a courtroom interior displaying foreign national flags behind a Taiwanese or"
    " American judge",
    "a branded corporate logo sign printed on a white enclosure or prison security"
    " monitor",
    "an open double wooden barn door seen from inside a dark rustic stone shed",
    "a vintage 1950s black-and-white monochrome archival physics laboratory scan",
    "a person outdoors holding a smartphone testing an acoustic military sensor on"
    " a tripod",
    "daytime high-rise building construction site with yellow tower cranes and"
    " concrete scaffolding",
)

HARD_EXCLUSION_PROMPTS: tuple[str, ...] = (
    "a Metrans railway freight container gantry crane with branded shipping containers",
    "two foreign officials in dark suits signing a paper treaty at a banquet table"
    " with flags",
    "a German Bundestag Reichstag parliament hall with blue tiered seating",
    "the United States Supreme Court marble neoclassical pediment with Equal Justice"
    " Under Law",
    "a 1970s East German Stasimuseum Berlin retro wood-paneled office exhibit",
    "a faded vintage 1950s Fortepan archival film photograph of a desert town",
    "a close-up of a German rapid COVID-19 antigen test kit with printed text",
    "an empty Japanese Ritsumeikan university classroom mock courtroom with light"
    " wood desks",
    "a flat scanned vintage Central Bank one dinar paper currency bill",
    "military troops standing in formation on a dirt field in front of a palace",
)

_SCRIPT_REPO_ROOT = Path(__file__).resolve().parents[1]
_SKIP_TEXT_NEGS = frozenset({
    "neon_pink", "green_screen", "greenscreen", "flat_color",
    "solid_color", "blank", "low_res", "text_overlay",
})


class VlmUnavailableError(RuntimeError):
    """Raised when ONNX Runtime or pinned SigLIP artifacts are unavailable."""


def _is_allowed_download_url(url: str) -> bool:
    p = _urlparse.urlparse(url)
    host = (p.hostname or "").lower().rstrip(".")
    return p.scheme.lower() == "https" and bool(host) and any(
        host == s or host.endswith(f".{s}") for s in ALLOWED_DOWNLOAD_HOST_SUFFIXES
    )


class _SafeRedirectHandler(_urlreq.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved = _urlparse.urljoin(req.full_url, newurl)
        if not _is_allowed_download_url(resolved):
            raise ValueError(f"refusing disallowed redirect target: {resolved}")
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def _open_regular_nofollow(path: Path, max_bytes: int) -> bytes:
    try:
        fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        raise VlmUnavailableError(f"vlm_unavailable: open {path}: {exc}") from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise VlmUnavailableError(f"vlm_unavailable: not a regular file: {path}")
        if st.st_size > max_bytes:
            raise VlmUnavailableError(f"vlm_unavailable: {path} exceeds {max_bytes}")
        chunks, total = [], 0
        with os.fdopen(fd, "rb", closefd=False) as f:
            while chunk := f.read(1024 * 1024):
                if (total := total + len(chunk)) > max_bytes:
                    raise VlmUnavailableError(f"vlm_unavailable: {path} exceeded cap")
                chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _read_verified_artifact_bytes(md: Path, fn: str, expected: str) -> bytes:
    p = md / fn
    if p.is_symlink():
        raise VlmUnavailableError(f"vlm_unavailable: symlink not allowed: {p}")
    cap = MAX_ARTIFACT_BYTES.get(fn, DEFAULT_MAX_ARTIFACT_BYTES)
    data = _open_regular_nofollow(p, cap)
    if (actual := hashlib.sha256(data).hexdigest()) != expected:
        raise VlmUnavailableError(
            f"vlm_unavailable: SHA-256 mismatch for {fn}: "
            f"expected={expected}, actual={actual}"
        )
    return data


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _validate_model_dir_path(model_dir: Path, repo_root: str | None = None) -> Path:
    if model_dir.is_symlink():
        raise VlmUnavailableError(f"vlm_unavailable: symlink model dir: {model_dir}")
    if repo_root is not None and not model_dir.is_absolute():
        real_root = Path(repo_root).resolve()
        candidate = (real_root / model_dir).resolve()
        try:
            candidate.relative_to(real_root)
        except ValueError as exc:
            raise VlmUnavailableError(
                f"vlm_unavailable: BS_VLM_MODEL_DIR escapes repo_root: {model_dir}"
            ) from exc
        model_dir = candidate
    for p in (model_dir, *model_dir.parents):
        if p.is_symlink():
            raise VlmUnavailableError(f"vlm_unavailable: symlink in path: {p}")
    return model_dir


def resolve_model_dir(repo_root: str | None = None) -> Path:
    env_dir = os.environ.get("BS_VLM_MODEL_DIR", "").strip()
    if env_dir:
        return _validate_model_dir_path(Path(env_dir), repo_root=repo_root)
    if repo_root:
        cand = Path(repo_root) / ".blood-cache" / "vlm-models" / MODEL_SUBDIR
        if cand.is_dir():
            return _validate_model_dir_path(cand, repo_root=repo_root)
    return _SCRIPT_REPO_ROOT / ".blood-cache" / "vlm-models" / MODEL_SUBDIR


def verify_pinned_artifacts(model_dir: Path) -> None:
    if model_dir.is_symlink() or not model_dir.is_dir():
        raise VlmUnavailableError(f"vlm_unavailable: model dir missing: {model_dir}")
    for filename, _url, expected_sha in PINNED_ARTIFACTS:
        _read_verified_artifact_bytes(model_dir, filename, expected_sha)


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
        verify_pinned_artifacts(model_dir)
        self.np, self._ort, self.model_dir = np, ort, model_dir
        self._sha_by_name = {fn: sha for fn, _u, sha in PINNED_ARTIFACTS}
        self._sess_opts = ort.SessionOptions()
        self._sess_opts.inter_op_num_threads = 1
        self._sess_opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        self._vis_sess = self._txt_sess = None
        try:
            tok_b = _read_verified_artifact_bytes(
                model_dir, "tokenizer.json", self._sha_by_name["tokenizer.json"]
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
            data = _read_verified_artifact_bytes(self.model_dir, fn, sha)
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
                if isinstance(k, str) and isinstance(v, list)
                and len(v) == SIGLIP_EMBED_DIM and all(
                    isinstance(x, (int, float)) and not isinstance(x, bool)
                    and math.isfinite(float(x)) for x in v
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
            self.np, self._get_vis_sess(), [], max(1, int(batch_size))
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
    s1 = _sigmoid(24.0 * (pos_cos - 0.016))
    sim = 0.42 * s1 + 0.58 * _sigmoid(28.0 * (margin - 0.014))
    if pos_cos < 0.058:
        sim = min(sim, 0.45 + max(0.0, pos_cos) * 4.5)
    if margin <= 0.0:
        sim = min(sim, 0.45)
    return round(min(0.995, max(0.0, sim)), 4)


def score_embedding_against_prompt(
    image_embedding: list[float], prompt: str, negatives: list[str],
    repo_root: str | None = None,
) -> tuple[float, str]:
    rt = get_runtime(repo_root)
    if not prompt.strip():
        return 0.0, "empty_prompt"
    pos_prompts = [prompt]
    if not prompt.lower().strip().startswith(("a photo of ", "a photograph of ")):
        pos_prompts.append(f"a photo of {prompt.strip()}")
    negs = [
        n for raw in negatives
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
        if nc > 0.086 or (nc > 0.078 and nc >= pos_cos - 0.008):
            return 0.22, neg
    excl_dots = (rt.hard_exclusion_matrix() @ img_vec).tolist()
    for excl, ec in zip(HARD_EXCLUSION_PROMPTS, excl_dots, strict=True):
        if ec > 0.086 or (ec > 0.082 and ec >= pos_cos):
            return 0.22, excl
    dm = rt.distractor_matrix()
    md = float((dm @ img_vec).max()) if dm.size else -1.0
    return calibrate_siglip_score(pos_cos, md), ""


def setup_pinned_models(model_dir: Path) -> int:
    model_dir.mkdir(parents=True, exist_ok=True)
    opener = _urlreq.build_opener(_SafeRedirectHandler)
    for fn, url, expected_sha in PINNED_ARTIFACTS:
        dst = model_dir / fn
        if dst.is_file() and not dst.is_symlink():
            if _sha256_file(dst) == expected_sha:
                continue
            dst.unlink()
        if not _is_allowed_download_url(url):
            raise ValueError(f"refusing disallowed artifact URL: {url}")
        cap = MAX_ARTIFACT_BYTES.get(fn, DEFAULT_MAX_ARTIFACT_BYTES)
        tmp = model_dir / f".{fn}.tmp.{os.getpid()}"
        req = _urlreq.Request(url, headers={"User-Agent": "BloodshotSetup/1.0"})  # noqa: S310
        hasher, total = hashlib.sha256(), 0
        try:
            with opener.open(req, timeout=180) as resp, open(tmp, "wb") as out_f:
                while chunk := resp.read(1024 * 1024):
                    if (total := total + len(chunk)) > cap:
                        sys.stderr.write(f"ERROR: {fn} exceeded byte cap ({cap})\n")
                        return 1
                    hasher.update(chunk)
                    out_f.write(chunk)
            if (actual := hasher.hexdigest()) != expected_sha:
                sys.stderr.write(f"ERROR: SHA-256 mismatch for {fn}: {actual}\n")
                return 1
            os.replace(tmp, dst)
        finally:
            tmp.unlink(missing_ok=True)
    return 0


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
            verify_pinned_artifacts(md)
        except VlmUnavailableError as exc:
            sys.stderr.write(f"{exc}\n")
            return 1
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
