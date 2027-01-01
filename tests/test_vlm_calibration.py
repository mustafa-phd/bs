"""Offline ONNX SigLIP v4 calibration and audited off-topic plate regression tests."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import types
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_vlm_onnx() -> types.ModuleType:
    existing = sys.modules.get("vlm_onnx_backend")
    if isinstance(existing, types.ModuleType):
        return existing
    module_path = REPO_ROOT / "scripts" / "vlm_onnx_backend.py"
    spec = importlib.util.spec_from_file_location("vlm_onnx_backend", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["vlm_onnx_backend"] = module
    spec.loader.exec_module(module)
    return module


vlm_onnx = _load_vlm_onnx()
AUDIT_FIXTURE_PATH = REPO_ROOT / "tests" / "fixtures" / "siglip_audit_embeddings.json"
MANIFEST_PATH = REPO_ROOT / "videos" / "iraq-digital-govt" / "media_manifest.json"
THEMES_PATH = REPO_ROOT / "videos" / "iraq-digital-govt" / "media_themes.json"
SEMANTIC_VERIFIER_PATH = REPO_ROOT / "tools" / "shot_qc" / "semantic_verifier.blood"


def _load_default_vlm_negatives() -> list[str]:
    text = SEMANTIC_VERIFIER_PATH.read_text(encoding="utf-8")
    match = re.search(r"pub fn default_vlm_negative_terms\(\).*?\}", text, re.S)
    assert match is not None, "default_vlm_negative_terms not found"
    return re.findall(r'"([^"]+)"', match.group(0))


def test_siglip_v4_model_version_and_hard_distractors() -> None:
    assert vlm_onnx.ONNX_MODEL_VERSION == "bs-vlm-siglip-base-patch16-224-int8-v4"
    assert len(vlm_onnx.ADVERSARIAL_DISTRACTORS) >= 19
    assert len(vlm_onnx.HARD_EXCLUSION_PROMPTS) >= 10
    joined = " ".join(vlm_onnx.ADVERSARIAL_DISTRACTORS).lower()
    for expected in (
        "supermarket",
        "subway",
        "circuit board pinout",
        "military soldiers",
        "historical architectural engraving",
        "monastery",
        "napkin",
        "pipeline",
        "roof signage",
        "foreign national flags",
        "corporate logo",
        "wooden barn",
        "monochrome archival",
        "acoustic military sensor",
        "tower cranes",
    ):
        assert expected in joined, f"missing domain-plausible distractor: {expected}"


def test_calibrate_siglip_score_rejects_weak_cosines_and_negative_margin() -> None:
    for weak_cos in (0.041, 0.045, 0.050):
        score = vlm_onnx.calibrate_siglip_score(weak_cos, -0.020)
        assert score < 0.72, f"weak cosine {weak_cos} scored too high: {score}"
    assert vlm_onnx.calibrate_siglip_score(0.085, 0.090) <= 0.45
    assert vlm_onnx.calibrate_siglip_score(0.110, 0.020) >= 0.78


def test_all_34_audited_off_topic_plates_rejected_under_v4() -> None:
    rows = json.loads(AUDIT_FIXTURE_PATH.read_text(encoding="utf-8"))
    assert len(rows) == 34
    negatives = _load_default_vlm_negatives()

    subway_checked = False
    for row in rows:
        sim, neg_hit = vlm_onnx.score_embedding_against_prompt(
            row["embedding"], row["query"], negatives, repo_root=str(REPO_ROOT)
        )
        assert sim < 0.78, (
            f"audited off-topic plate {row['plate']} ({row['label']}) "
            f"leaked above 0.78: sim={sim}, neg_hit={neg_hit!r}"
        )
        if row["plate"] == "wikimedia_commons_f6a3985c3ba2.png":
            subway_checked = True
            assert neg_hit != "", (
                "NY subway litter plate must fail via negative-prompt exclusion"
            )
    assert subway_checked, "NY subway plate missing from audit fixture"


def test_verified_on_topic_episode_plates_pass_under_v4() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    themes = json.loads(THEMES_PATH.read_text(encoding="utf-8"))
    by_id = {m["shot_id"]: m for m in manifest["mappings"]}
    negatives = _load_default_vlm_negatives()
    rt = vlm_onnx.get_runtime(str(REPO_ROOT))

    sample_shots = (
        "baghdad_skyline",
        "servers_cern",
        "cuneiform",
        "gavel",
    )
    cache_dir = REPO_ROOT / ".blood-cache" / "vlm-embeddings"
    embs_by_shot: dict[str, list[float]] = {}
    uncached: list[tuple[str, Path]] = []
    for shot_id in sample_shots:
        m = by_id[shot_id]
        asset_path = REPO_ROOT / m["asset_path"]
        assert asset_path.is_file(), f"missing verified plate: {asset_path}"
        cache_p = cache_dir / f"{vlm_onnx.ONNX_MODEL_VERSION}_{m['sha256']}.json"
        if cache_p.is_file():
            rec = json.loads(cache_p.read_text(encoding="utf-8"))
            if isinstance(rec, dict) and isinstance(rec.get("embedding"), list):
                embs_by_shot[shot_id] = rec["embedding"]
                continue
        uncached.append((shot_id, asset_path))
    if uncached:
        rgbs = []
        for _sid, ap in uncached:
            with Image.open(ap) as im:
                rgbs.append(im.convert("RGB"))
        for (sid, _ap), emb in zip(
            uncached, rt.encode_images_pil(rgbs), strict=True
        ):
            embs_by_shot[sid] = emb
    for shot_id in sample_shots:
        emb = embs_by_shot[shot_id]
        prompt = themes[shot_id]["query"]
        sim, neg_hit = vlm_onnx.score_embedding_against_prompt(
            emb, prompt, negatives, repo_root=str(REPO_ROOT)
        )
        assert neg_hit == "", f"on-topic plate {shot_id} hit negative {neg_hit!r}"
        assert sim >= 0.78, f"on-topic plate {shot_id} scored below 0.78: {sim}"
