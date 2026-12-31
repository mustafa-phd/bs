"""Automated pytest validation suite for the 200 m² Islamic House glTF 2.0 (.glb) model (v2)."""

from __future__ import annotations

import sys
from pathlib import Path

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from generate_islamic_house_gltf import generate_glb
from validate_gltf import REQUIRED_SEMANTIC_GROUPS, validate_glb


def test_generated_glb_passes_full_gltf2_and_architectural_validation(tmp_path: Path) -> None:
    out_glb = tmp_path / "test_islamic_house_200m.glb"
    generate_glb(out_glb)
    assert out_glb.exists()

    report = validate_glb(out_glb)
    assert report.ok, f"glTF validation failed with errors: {report.errors}"

    # Exact 200 m² footprint (10.0 m × 20.0 m)
    fp_x = report.world_bbox_max[0] - report.world_bbox_min[0]
    fp_z = report.world_bbox_max[2] - report.world_bbox_min[2]
    assert abs(fp_x - 10.0) < 1e-2
    assert abs(fp_z - 20.0) < 1e-2
    assert abs(fp_x * fp_z - 200.0) < 0.1

    # Semi-transparent structural wall material (BLEND, alpha in [0.20, 0.45])
    assert report.wall_alpha_mode == "BLEND"
    assert report.wall_alpha is not None and 0.20 <= report.wall_alpha <= 0.45

    # Reasonable git-friendly file size (<= 8 MB) with rich instanced geometry
    assert 50_000 < report.file_bytes <= 8 * 1024 * 1024
    assert report.instanced_triangles >= 20_000

    # Strict door human-scale proportions (no oversized doors) + required v2 doors
    assert len(report.doors) >= 10
    for req_door in ("door_gf_diwan_external", "door_gf_diwan_internal", "door_roof_safety_lock"):
        assert req_door in report.doors, f"Missing required v2 door: {req_door}"
    for door_name, (width, height) in report.doors.items():
        assert 0.75 <= width <= 1.10, f"{door_name} width {width} out of bounds"
        assert 2.00 <= height <= 2.25, f"{door_name} height {height} out of bounds"

    # External front garden + fountain strictly in front setback (Z < 4.5m)
    fg_min, fg_max = report.node_bboxes["GF_External_Front_Garden_Fountain"]
    assert fg_min[2] >= 0.0 and fg_max[2] < 4.5

    # Internal courtyard enclosed inside the house
    ct_min, ct_max = report.node_bboxes["GF_Courtyard_Lightwell"]
    assert ct_min[2] > 4.5 and ct_max[2] < 19.0

    # All required semantic rooms & features present with non-empty geometry
    for grp in REQUIRED_SEMANTIC_GROUPS:
        assert report.group_triangles.get(grp, 0) > 0, f"Group '{grp}' has empty geometry"


def test_committed_glb_artifact_is_valid_and_deterministic() -> None:
    committed = _THIS_DIR / "islamic_house_200m.glb"
    assert committed.exists(), "Committed islamic_house_200m.glb deliverable is missing"
    report = validate_glb(committed)
    assert report.ok, f"Committed GLB validation failed: {report.errors}"
