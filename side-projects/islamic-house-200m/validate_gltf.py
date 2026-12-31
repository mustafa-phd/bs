#!/usr/bin/env python3
"""Real binary glTF 2.0 (.glb) parser and architectural validator for Islamic House 200 m²."""

from __future__ import annotations

import json
import math
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

COMPONENT_FORMATS = {
    5120: ("b", 1),
    5121: ("B", 1),
    5122: ("h", 2),
    5123: ("H", 2),
    5125: ("I", 4),
    5126: ("f", 4),
}

TYPE_COUNTS = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT4": 16,
}

REQUIRED_SEMANTIC_GROUPS = [
    "IslamicHouse_200m2",
    "GroundFloor",
    "GF_Structure_Slabs_Walls",
    "GF_OpticalIllusions",
    "GF_Doors",
    "GF_External_Front_Garden_Fountain",
    "GF_External_WC",
    "GF_External_Washbasin",
    "GF_Vestibule",
    "GF_Diwan",
    "GF_Reception_Hall",
    "GF_Internal_WC",
    "GF_Internal_Washbasin",
    "GF_Dining",
    "GF_Kitchen",
    "GF_Prayer_Alcove",
    "GF_Bathroom",
    "GF_Floating_Staircase",
    "GF_Courtyard_Lightwell",
    "GF_Badgir_Waterfall_Shaft",
    "GF_Large_Windows",
    "GF_Mashrabiya_UpperWalls",
    "FirstFloor",
    "FF_Structure_Slabs_Walls",
    "FF_OpticalIllusions",
    "FF_Doors",
    "FF_Large_Windows",
    "FF_Courtyard_Gallery_Mashrabiya",
    "FF_Mashrabiya_UpperWalls",
    "FF_Master_Bedroom",
    "FF_Master_Bathroom",
    "FF_Second_Bedroom",
    "FF_Upper_Bathroom",
    "FF_Work_Studio",
    "Studio_Recessed_Library",
    "Studio_Computer_Workstation",
    "Studio_3D_Printer_Bench",
    "RooftopResort",
    "Roof_Structure_Slab_Parapet",
    "Roof_Access_Pavilion",
    "Roof_Safety_Lock_Door",
    "Roof_Pergola_Mashrabiya",
    "Roof_Garden_Planters",
    "Roof_Resort_Lounge",
    "Roof_Water_Feature",
    "Roof_Lanterns_Bollards",
    "Badgir_Windcatcher_Tower",
    "Islamic_Ornaments_Engravings",
]


def _mat4_identity() -> list[float]:
    return [
        1.0, 0.0, 0.0, 0.0,
        0.0, 1.0, 0.0, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.0, 0.0, 1.0,
    ]


def _mat4_mul(a: list[float], b: list[float]) -> list[float]:
    out = [0.0] * 16
    for row in range(4):
        for col in range(4):
            out[row * 4 + col] = (
                a[row * 4 + 0] * b[0 * 4 + col]
                + a[row * 4 + 1] * b[1 * 4 + col]
                + a[row * 4 + 2] * b[2 * 4 + col]
                + a[row * 4 + 3] * b[3 * 4 + col]
            )
    return out


def _mat4_trs(
    t: list[float] | None,
    q: list[float] | None,
    s: list[float] | None,
) -> list[float]:
    tx, ty, tz = t if t is not None else (0.0, 0.0, 0.0)
    qx, qy, qz, qw = q if q is not None else (0.0, 0.0, 0.0, 1.0)
    sx, sy, sz = s if s is not None else (1.0, 1.0, 1.0)

    x2, y2, z2 = qx + qx, qy + qy, qz + qz
    xx, xy, xz = qx * x2, qx * y2, qx * z2
    yy, yz, zz = qy * y2, qy * z2, qz * z2
    wx, wy, wz = qw * x2, qw * y2, qw * z2

    return [
        (1.0 - (yy + zz)) * sx, (xy - wz) * sy, (xz + wy) * sz, tx,
        (xy + wz) * sx, (1.0 - (xx + zz)) * sy, (yz - wx) * sz, ty,
        (xz - wy) * sx, (yz + wx) * sy, (1.0 - (xx + yy)) * sz, tz,
        0.0, 0.0, 0.0, 1.0,
    ]


def _transform_point(m: list[float], x: float, y: float, z: float) -> tuple[float, float, float]:
    return (
        m[0] * x + m[1] * y + m[2] * z + m[3],
        m[4] * x + m[5] * y + m[6] * z + m[7],
        m[8] * x + m[9] * y + m[10] * z + m[11],
    )


@dataclass
class ValidationReport:
    file_path: Path
    file_bytes: int
    mesh_count: int = 0
    node_count: int = 0
    material_count: int = 0
    unique_vertices: int = 0
    unique_triangles: int = 0
    instanced_triangles: int = 0
    world_bbox_min: tuple[float, float, float] = (0.0, 0.0, 0.0)
    world_bbox_max: tuple[float, float, float] = (0.0, 0.0, 0.0)
    doors: dict[str, tuple[float, float]] = field(default_factory=dict)
    group_triangles: dict[str, int] = field(default_factory=dict)
    node_bboxes: dict[str, tuple[tuple[float, float, float], tuple[float, float, float]]] = field(default_factory=dict)
    wall_alpha: float | None = None
    wall_alpha_mode: str | None = None
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def _read_accessor(
    gltf: dict[str, Any],
    bin_data: bytes,
    acc_idx: int,
    errors: list[str],
) -> list[tuple[float | int, ...]]:
    accessors = gltf.get("accessors", [])
    buffer_views = gltf.get("bufferViews", [])
    if acc_idx < 0 or acc_idx >= len(accessors):
        errors.append(f"Accessor index {acc_idx} out of range")
        return []
    acc = accessors[acc_idx]
    bv_idx = acc.get("bufferView")
    if bv_idx is None or bv_idx < 0 or bv_idx >= len(buffer_views):
        errors.append(f"Accessor {acc_idx} references invalid bufferView {bv_idx}")
        return []
    bv = buffer_views[bv_idx]
    comp_type = acc["componentType"]
    acc_type = acc["type"]
    count = acc["count"]
    fmt_char, comp_size = COMPONENT_FORMATS[comp_type]
    num_comps = TYPE_COUNTS[acc_type]
    elem_bytes = comp_size * num_comps
    stride = bv.get("byteStride", elem_bytes)
    offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    bv_end = bv.get("byteOffset", 0) + bv["byteLength"]

    if bv_end > len(bin_data):
        errors.append(f"bufferView {bv_idx} exceeds BIN chunk length ({bv_end} > {len(bin_data)})")
        return []
    if offset + (count - 1) * stride + elem_bytes > bv_end and count > 0:
        errors.append(f"Accessor {acc_idx} exceeds bufferView {bv_idx} bounds")
        return []

    out: list[tuple[float | int, ...]] = []
    if stride == elem_bytes:
        raw = struct.unpack_from(f"<{count * num_comps}{fmt_char}", bin_data, offset)
        if num_comps == 1:
            out = [(v,) for v in raw]
        else:
            out = [tuple(raw[i : i + num_comps]) for i in range(0, len(raw), num_comps)]
    else:
        fmt = f"<{num_comps}{fmt_char}"
        for i in range(count):
            out.append(struct.unpack_from(fmt, bin_data, offset + i * stride))
    return out


def validate_glb(path: Path) -> ValidationReport:
    """Parse and validate a binary glTF 2.0 (.glb) file against spec and architectural rules."""
    raw = path.read_bytes()
    report = ValidationReport(file_path=path, file_bytes=len(raw))
    errors = report.errors

    # 1. GLB header checks
    if len(raw) < 28:
        errors.append("File too small to be a valid GLB")
        return report
    magic, version, total_len = struct.unpack_from("<3I", raw, 0)
    if magic != 0x46546C67:
        errors.append(f"Invalid GLB magic: 0x{magic:08x}")
    if version != 2:
        errors.append(f"Unsupported glTF version: {version}")
    if total_len != len(raw):
        errors.append(f"GLB header length {total_len} != file size {len(raw)}")
    if len(raw) % 4 != 0:
        errors.append("GLB file size is not 4-byte aligned")
    if len(raw) > 8 * 1024 * 1024:
        errors.append(f"GLB file size {len(raw)} bytes exceeds 8 MB limit")

    # Chunk 0 (JSON)
    c0_len, c0_type = struct.unpack_from("<2I", raw, 12)
    if c0_type != 0x4E4F534A:
        errors.append(f"Chunk 0 is not JSON: 0x{c0_type:08x}")
    if c0_len % 4 != 0:
        errors.append("JSON chunk length is not 4-byte aligned")
    json_start = 20
    json_end = json_start + c0_len
    gltf = json.loads(raw[json_start:json_end].decode("utf-8"))

    # Chunk 1 (BIN)
    if json_end + 8 > len(raw):
        errors.append("Missing BIN chunk")
        return report
    c1_len, c1_type = struct.unpack_from("<2I", raw, json_end)
    if c1_type != 0x004E4942:
        errors.append(f"Chunk 1 is not BIN: 0x{c1_type:08x}")
    if c1_len % 4 != 0:
        errors.append("BIN chunk length is not 4-byte aligned")
    bin_data = raw[json_end + 8 : json_end + 8 + c1_len]

    if gltf.get("asset", {}).get("version") != "2.0":
        errors.append("glTF asset.version is not '2.0'")

    buffers = gltf.get("buffers", [])
    if not buffers or buffers[0].get("byteLength", 0) > len(bin_data):
        errors.append("buffers[0].byteLength exceeds BIN chunk")

    materials = gltf.get("materials", [])
    meshes = gltf.get("meshes", [])
    nodes = gltf.get("nodes", [])
    report.material_count = len(materials)
    report.mesh_count = len(meshes)
    report.node_count = len(nodes)

    # 2. Strict ZERO-MIRROR check on materials, meshes, nodes
    for idx, mat in enumerate(materials):
        mname = mat.get("name", "")
        if "mirror" in mname.lower():
            errors.append(f"Forbidden mirror material found: '{mname}' (index {idx})")
        pbr = mat.get("pbrMetallicRoughness", {})
        metallic = pbr.get("metallicFactor", 1.0)
        roughness = pbr.get("roughnessFactor", 1.0)
        if metallic >= 0.85 and roughness <= 0.15:
            errors.append(
                f"Material '{mname}' has mirror-like reflectance (metallic={metallic}, roughness={roughness})"
            )

    for idx, mesh in enumerate(meshes):
        if "mirror" in mesh.get("name", "").lower():
            errors.append(f"Forbidden mirror mesh found: '{mesh.get('name')}' (index {idx})")
    for idx, node in enumerate(nodes):
        if "mirror" in node.get("name", "").lower():
            errors.append(f"Forbidden mirror node found: '{node.get('name')}' (index {idx})")

    # Verify white floor material exists, is bright white, and opaque
    white_floor_idx = None
    white_wall_idx = None
    clear_glass_idx = None
    for idx, mat in enumerate(materials):
        mname = mat.get("name")
        if mname == "white_floor":
            white_floor_idx = idx
            bc = mat.get("pbrMetallicRoughness", {}).get("baseColorFactor", [0, 0, 0, 1])
            if not (bc[0] >= 0.90 and bc[1] >= 0.90 and bc[2] >= 0.90):
                errors.append(f"white_floor baseColorFactor {bc} is not bright white (>= 0.90)")
            if mat.get("alphaMode", "OPAQUE") != "OPAQUE" or bc[3] < 0.99:
                errors.append(f"white_floor must be opaque, got alphaMode={mat.get('alphaMode')}, alpha={bc[3]}")
        elif mname == "white_wall":
            white_wall_idx = idx
            bc = mat.get("pbrMetallicRoughness", {}).get("baseColorFactor", [0, 0, 0, 1])
            am = mat.get("alphaMode", "OPAQUE")
            report.wall_alpha = float(bc[3])
            report.wall_alpha_mode = am
            if am != "BLEND":
                errors.append(f"white_wall alphaMode must be 'BLEND' for semi-transparent walls, got '{am}'")
            if not (0.20 <= bc[3] <= 0.45):
                errors.append(f"white_wall alpha {bc[3]:.3f} outside semi-transparent range [0.20, 0.45]")
            if not mat.get("doubleSided", False):
                errors.append("white_wall must have doubleSided=True for semi-transparent viewing")
        elif mname == "clear_glass":
            clear_glass_idx = idx
    if white_floor_idx is None:
        errors.append("Missing required 'white_floor' PBR material")
    if white_wall_idx is None:
        errors.append("Missing required 'white_wall' PBR material")

    # 3. Validate every mesh primitive (positions, normals, indices, degenerate tris, accessor min/max)
    mesh_positions: list[list[tuple[float, float, float]]] = []
    mesh_tri_counts: list[int] = []
    mesh_glass_positions: list[list[tuple[float, float, float]]] = []
    white_floor_used = False

    for m_idx, mesh in enumerate(meshes):
        m_pts: list[tuple[float, float, float]] = []
        m_glass_pts: list[tuple[float, float, float]] = []
        m_tris = 0
        for p_idx, prim in enumerate(mesh.get("primitives", [])):
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs or "NORMAL" not in attrs or "indices" not in prim:
                errors.append(f"Mesh {m_idx} prim {p_idx} missing POSITION/NORMAL/indices")
                continue
            mat_i = prim.get("material")
            if mat_i is None or mat_i < 0 or mat_i >= len(materials):
                errors.append(f"Mesh {m_idx} prim {p_idx} has invalid material {mat_i}")
            elif mat_i == white_floor_idx:
                white_floor_used = True

            pos_acc_idx = attrs["POSITION"]
            pos_raw = _read_accessor(gltf, bin_data, pos_acc_idx, errors)
            norm_raw = _read_accessor(gltf, bin_data, attrs["NORMAL"], errors)
            idx_raw = _read_accessor(gltf, bin_data, prim["indices"], errors)

            if len(pos_raw) != len(norm_raw):
                errors.append(f"Mesh {m_idx} prim {p_idx} POSITION/NORMAL count mismatch")
                continue
            if len(idx_raw) % 3 != 0:
                errors.append(f"Mesh {m_idx} prim {p_idx} index count {len(idx_raw)} not multiple of 3")
                continue

            vcount = len(pos_raw)
            report.unique_vertices += vcount

            # Check NaN/Inf and accessor min/max
            xs, ys, zs = [], [], []
            for vx, vy, vz in pos_raw:
                if not (math.isfinite(vx) and math.isfinite(vy) and math.isfinite(vz)):
                    errors.append(f"Mesh {m_idx} prim {p_idx} has NaN/Inf vertex")
                    break
                xs.append(float(vx))
                ys.append(float(vy))
                zs.append(float(vz))
                pt = (float(vx), float(vy), float(vz))
                m_pts.append(pt)
                if clear_glass_idx is not None and mat_i == clear_glass_idx:
                    m_glass_pts.append(pt)

            pos_acc = gltf["accessors"][pos_acc_idx]
            if xs and "min" in pos_acc and "max" in pos_acc:
                actual_min = [min(xs), min(ys), min(zs)]
                actual_max = [max(xs), max(ys), max(zs)]
                for axis_i in range(3):
                    if abs(actual_min[axis_i] - pos_acc["min"][axis_i]) > 1e-3:
                        errors.append(f"Mesh {m_idx} prim {p_idx} POSITION accessor min mismatch")
                        break
                    if abs(actual_max[axis_i] - pos_acc["max"][axis_i]) > 1e-3:
                        errors.append(f"Mesh {m_idx} prim {p_idx} POSITION accessor max mismatch")
                        break

            # Unit-length normals check
            for nx, ny, nz in norm_raw:
                if not (math.isfinite(nx) and math.isfinite(ny) and math.isfinite(nz)):
                    errors.append(f"Mesh {m_idx} prim {p_idx} has NaN/Inf normal")
                    break
                nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
                if abs(nlen - 1.0) > 1e-3:
                    errors.append(f"Mesh {m_idx} prim {p_idx} has non-unit normal length {nlen:.5f}")
                    break

            # Triangle validity & zero degenerate triangles check
            for t in range(0, len(idx_raw), 3):
                i0, i1, i2 = int(idx_raw[t][0]), int(idx_raw[t + 1][0]), int(idx_raw[t + 2][0])
                if not (0 <= i0 < vcount and 0 <= i1 < vcount and 0 <= i2 < vcount):
                    errors.append(f"Mesh {m_idx} prim {p_idx} index out of bounds")
                    break
                if i0 == i1 or i1 == i2 or i0 == i2:
                    errors.append(f"Mesh {m_idx} prim {p_idx} has degenerate repeated-index triangle")
                    break
                p0, p1, p2 = pos_raw[i0], pos_raw[i1], pos_raw[i2]
                e1x, e1y, e1z = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
                e2x, e2y, e2z = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
                cx = e1y * e2z - e1z * e2y
                cy = e1z * e2x - e1x * e2z
                cz = e1x * e2y - e1y * e2x
                if math.sqrt(cx * cx + cy * cy + cz * cz) < 1e-10:
                    errors.append(f"Mesh {m_idx} prim {p_idx} has zero-area degenerate triangle")
                    break

            tri_c = len(idx_raw) // 3
            m_tris += tri_c
            report.unique_triangles += tri_c

        mesh_positions.append(m_pts)
        mesh_glass_positions.append(m_glass_pts)
        mesh_tri_counts.append(m_tris)

    if not white_floor_used:
        errors.append("Material 'white_floor' is never used by any mesh primitive")

    # 4. Traverse scene graph to compute world-space bboxes & per-group triangle counts
    g_min = [math.inf, math.inf, math.inf]
    g_max = [-math.inf, -math.inf, -math.inf]
    node_bboxes: dict[str, tuple[list[float], list[float]]] = {}
    node_tris: dict[str, int] = {}
    boundary_glass_nodes = {"GF_Large_Windows", "FF_Large_Windows", "GF_OpticalIllusions", "FF_OpticalIllusions"}

    def walk(node_idx: int, parent_m: list[float]) -> tuple[int, list[float], list[float]]:
        nd = nodes[node_idx]
        nname = nd.get("name", f"node_{node_idx}")
        local_m = _mat4_trs(nd.get("translation"), nd.get("rotation"), nd.get("scale"))
        world_m = _mat4_mul(parent_m, local_m)
        sub_min = [math.inf, math.inf, math.inf]
        sub_max = [-math.inf, -math.inf, -math.inf]
        sub_tris = 0

        if "mesh" in nd:
            m_idx = nd["mesh"]
            sub_tris += mesh_tri_counts[m_idx]
            for px, py, pz in mesh_positions[m_idx]:
                wx, wy, wz = _transform_point(world_m, px, py, pz)
                sub_min[0] = min(sub_min[0], wx)
                sub_min[1] = min(sub_min[1], wy)
                sub_min[2] = min(sub_min[2], wz)
                sub_max[0] = max(sub_max[0], wx)
                sub_max[1] = max(sub_max[1], wy)
                sub_max[2] = max(sub_max[2], wz)
            # Check that no window/clerestory glazing touches the 3 solid attached party walls (West, East, North)
            if nname in boundary_glass_nodes:
                for px, py, pz in mesh_glass_positions[m_idx]:
                    wx, _wy, wz = _transform_point(world_m, px, py, pz)
                    if wx <= 0.21 or wx >= 9.79 or wz >= 19.79:
                        errors.append(
                            f"Glazing in '{nname}' punches into solid attached party wall at ({wx:.2f}, {wz:.2f})"
                        )
                        break

        for child_idx in nd.get("children", []):
            ct, cmin, cmax = walk(child_idx, world_m)
            sub_tris += ct
            for k in range(3):
                sub_min[k] = min(sub_min[k], cmin[k])
                sub_max[k] = max(sub_max[k], cmax[k])

        node_tris[nname] = sub_tris
        if sub_tris > 0:
            node_bboxes[nname] = (sub_min, sub_max)
            for k in range(3):
                g_min[k] = min(g_min[k], sub_min[k])
                g_max[k] = max(g_max[k], sub_max[k])

        # Strict door dimension check on every individual door mesh node
        if nname.lower().startswith("door_") and "mesh" in nd and sub_tris > 0:
            dx = sub_max[0] - sub_min[0]
            dy = sub_max[1] - sub_min[1]
            dz = sub_max[2] - sub_min[2]
            door_w = max(dx, dz)
            door_h = dy
            report.doors[nname] = (round(door_w, 4), round(door_h, 4))
            if door_w > 1.10 or door_w < 0.75:
                errors.append(f"Door '{nname}' width {door_w:.3f}m violates standard human-scale limits [0.75, 1.10]")
            if door_h > 2.25 or door_h < 2.00:
                errors.append(f"Door '{nname}' height {door_h:.3f}m violates standard human-scale limits [2.00, 2.25]")
            # Doors must not punch through the 3 attached party walls (West, East, North)
            if sub_min[0] <= 0.05 or sub_max[0] >= 9.95 or sub_max[2] >= 19.95:
                errors.append(f"Door '{nname}' punches through a solid attached party wall")

        return sub_tris, sub_min, sub_max

    scenes = gltf.get("scenes", [])
    if not scenes:
        errors.append("No scenes defined in glTF")
        return report

    total_instanced = 0
    for root_idx in scenes[gltf.get("scene", 0)].get("nodes", []):
        rt, _, _ = walk(root_idx, _mat4_identity())
        total_instanced += rt

    report.instanced_triangles = total_instanced
    report.world_bbox_min = (g_min[0], g_min[1], g_min[2])
    report.world_bbox_max = (g_max[0], g_max[1], g_max[2])
    report.group_triangles = {k: node_tris.get(k, 0) for k in REQUIRED_SEMANTIC_GROUPS}
    report.node_bboxes = {
        k: ((v[0][0], v[0][1], v[0][2]), (v[1][0], v[1][1], v[1][2])) for k, v in node_bboxes.items()
    }

    # 5. Architectural dimension verification
    fp_x = g_max[0] - g_min[0]
    fp_z = g_max[2] - g_min[2]
    if abs(g_min[0] - 0.0) > 1e-2 or abs(g_max[0] - 10.0) > 1e-2:
        errors.append(f"Footprint X bounds [{g_min[0]:.3f}, {g_max[0]:.3f}] != [0.0, 10.0]")
    if abs(g_min[2] - 0.0) > 1e-2 or abs(g_max[2] - 20.0) > 1e-2:
        errors.append(f"Footprint Z bounds [{g_min[2]:.3f}, {g_max[2]:.3f}] != [0.0, 20.0]")
    if abs(fp_x * fp_z - 200.0) > 0.2:
        errors.append(f"Footprint area {fp_x * fp_z:.2f} m² != 200.0 m²")

    # Verify GF & FF clear interior wall heights (3.25 m each)
    if "GF_Structure_Slabs_Walls" in node_bboxes:
        _gf_min, gf_max = node_bboxes["GF_Structure_Slabs_Walls"]
        if abs(gf_max[1] - 3.25) > 1e-2:
            errors.append(f"Ground floor wall top Y={gf_max[1]:.3f}m != 3.25m")
    if "FF_Structure_Slabs_Walls" in node_bboxes:
        ff_min, ff_max = node_bboxes["FF_Structure_Slabs_Walls"]
        if abs(ff_min[1] - 3.25) > 1e-2 or abs(ff_max[1] - 6.75) > 1e-2:
            errors.append(f"First floor structure Y=[{ff_min[1]:.3f}, {ff_max[1]:.3f}] != [3.25, 6.75]")
    if "Roof_Structure_Slab_Parapet" in node_bboxes:
        rf_min, _ = node_bboxes["Roof_Structure_Slab_Parapet"]
        if abs(rf_min[1] - 6.75) > 1e-2:
            errors.append(f"Roof slab bottom Y={rf_min[1]:.3f}m != 6.75m")

    # Verify structural wall thickness & v2 attached-wall metadata
    extras = gltf.get("asset", {}).get("extras", {})
    if abs(extras.get("wall_thickness_m", 0.0) - 0.20) > 1e-4:
        errors.append(f"wall_thickness_m metadata {extras.get('wall_thickness_m')} != 0.20")
    if abs(extras.get("floor_clear_height_m", 0.0) - 3.25) > 1e-4:
        errors.append(f"floor_clear_height_m metadata {extras.get('floor_clear_height_m')} != 3.25")
    if extras.get("attached_party_walls") != ["west", "east", "north"]:
        errors.append(f"attached_party_walls metadata {extras.get('attached_party_walls')} != ['west', 'east', 'north']")
    if extras.get("open_facades") != ["south"]:
        errors.append(f"open_facades metadata {extras.get('open_facades')} != ['south']")
    if abs(extras.get("rear_setback_m", -1.0)) > 1e-4:
        errors.append(f"rear_setback_m metadata {extras.get('rear_setback_m')} != 0.0")

    # Verify v2 spatial placement of External Front Garden, Internal Courtyard, and Mashrabiya
    if "GF_External_Front_Garden_Fountain" in node_bboxes:
        _fg_min, fg_max = node_bboxes["GF_External_Front_Garden_Fountain"]
        if fg_max[2] >= 4.50:
            errors.append(f"GF_External_Front_Garden_Fountain max Z={fg_max[2]:.2f}m must be in front setback (< 4.50m)")
    if "GF_Courtyard_Lightwell" in node_bboxes:
        ct_min, ct_max = node_bboxes["GF_Courtyard_Lightwell"]
        if ct_min[2] <= 4.50 or ct_max[2] >= 19.00:
            errors.append(
                f"GF_Courtyard_Lightwell Z=[{ct_min[2]:.2f}, {ct_max[2]:.2f}] must be enclosed inside the house"
            )
    for mash_grp in ("GF_Mashrabiya_UpperWalls", "FF_Mashrabiya_UpperWalls"):
        if mash_grp in node_bboxes:
            m_min, m_max = node_bboxes[mash_grp]
            if m_min[0] <= 0.21 or m_max[0] >= 9.79 or m_max[2] >= 19.79:
                errors.append(f"'{mash_grp}' must not punch through West/East/North attached party walls")

    # Verify required v2 doors: Diwan dual doors + Rooftop safety lock door
    for req_door in ("door_gf_diwan_external", "door_gf_diwan_internal", "door_roof_safety_lock"):
        if req_door not in report.doors:
            errors.append(f"Missing required v2 standard door: '{req_door}'")
    if "door_gf_diwan_external" in node_bboxes and "door_gf_diwan_internal" in node_bboxes:
        ext_z = node_bboxes["door_gf_diwan_external"][0][2]
        int_z = node_bboxes["door_gf_diwan_internal"][0][2]
        if ext_z >= 5.0 or int_z <= 5.0:
            errors.append(
                f"Diwan doors misaligned: external Z={ext_z:.2f}m should be on front facade (<5m), internal Z={int_z:.2f}m (>5m)"
            )

    # Verify doors count
    if len(report.doors) < 10:
        errors.append(f"Expected at least 10 standard doors across v2 house, found {len(report.doors)}")

    # Verify all required semantic groups exist and contain non-empty geometry
    for grp in REQUIRED_SEMANTIC_GROUPS:
        if grp not in node_tris:
            errors.append(f"Missing required semantic node group: '{grp}'")
        elif node_tris[grp] <= 0:
            errors.append(f"Semantic node group '{grp}' has 0 triangles")

    return report


def main() -> int:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "islamic_house_200m.glb"
    rep = validate_glb(target)
    fp_x = rep.world_bbox_max[0] - rep.world_bbox_min[0]
    fp_z = rep.world_bbox_max[2] - rep.world_bbox_min[2]
    total_h = rep.world_bbox_max[1] - rep.world_bbox_min[1]
    print(f"GLB Validation Report: {rep.file_path}")
    print(f"  Size: {rep.file_bytes / (1024 * 1024):.2f} MB ({rep.file_bytes:,} bytes)")
    print(f"  Nodes: {rep.node_count} | Meshes: {rep.mesh_count} | Materials: {rep.material_count}")
    print(f"  Unique Vertices: {rep.unique_vertices:,} | Unique Tris: {rep.unique_triangles:,} | Instanced Tris: {rep.instanced_triangles:,}")
    print(f"  Footprint: {fp_x:.2f} m × {fp_z:.2f} m = {fp_x * fp_z:.2f} m² (Height: {total_h:.2f} m)")
    print(f"  World BBox: min={[round(v, 3) for v in rep.world_bbox_min]}, max={[round(v, 3) for v in rep.world_bbox_max]}")
    print(f"  Doors verified ({len(rep.doors)}): {rep.doors}")
    if rep.ok:
        print("  STATUS: PASS (0 errors)")
        return 0
    print(f"  STATUS: FAIL ({len(rep.errors)} errors)")
    for err in rep.errors:
        print(f"    - {err}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
