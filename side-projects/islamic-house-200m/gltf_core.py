"""Pure-Python binary glTF 2.0 (.glb) geometry engine for architectural modeling.

Coordinate system: Y-up, right-handed, meters (1 unit = 1 meter).
Zero external dependencies (Python standard library only).
"""

from __future__ import annotations

import json
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

Vec3 = tuple[float, float, float]


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm(v: Vec3) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _normalize(v: Vec3) -> Vec3:
    n = _norm(v)
    if n < 1e-12:
        return (0.0, 1.0, 0.0)
    return (v[0] / n, v[1] / n, v[2] / n)


def _quat_from_y_angle(radians: float) -> list[float]:
    half = radians * 0.5
    return [0.0, math.sin(half), 0.0, math.cos(half)]


@dataclass
class MaterialDef:
    name: str
    base_color: tuple[float, float, float, float]
    metallic: float = 0.0
    roughness: float = 0.65
    emissive: tuple[float, float, float] | None = None
    alpha_mode: str = "OPAQUE"
    double_sided: bool = False

    def to_gltf(self) -> dict[str, Any]:
        mat: dict[str, Any] = {
            "name": self.name,
            "pbrMetallicRoughness": {
                "baseColorFactor": [round(c, 4) for c in self.base_color],
                "metallicFactor": round(self.metallic, 4),
                "roughnessFactor": round(self.roughness, 4),
            },
        }
        if self.emissive is not None:
            mat["emissiveFactor"] = [round(c, 4) for c in self.emissive]
        if self.alpha_mode != "OPAQUE":
            mat["alphaMode"] = self.alpha_mode
        if self.double_sided:
            mat["doubleSided"] = True
        return mat


def build_architectural_materials() -> list[MaterialDef]:
    """Curated architectural PBR palette. Strictly ZERO mirror materials."""
    return [
        # 0: Unified white architectural floor (bright satin/matte white)
        MaterialDef("white_floor", (0.95, 0.95, 0.94, 1.0), metallic=0.0, roughness=0.38),
        # 1: Unified warm-white semi-transparent structural plaster walls (v2: interior clearly visible)
        MaterialDef(
            "white_wall",
            (0.95, 0.95, 0.94, 0.32),
            metallic=0.0,
            roughness=0.68,
            alpha_mode="BLEND",
            double_sided=True,
        ),
        # 2: Architectural ceiling matte white
        MaterialDef("white_ceiling", (0.97, 0.97, 0.96, 1.0), metallic=0.0, roughness=0.82),
        # 3: Travertine / carved limestone (courtyard, fountain, Badgir, planters)
        MaterialDef("travertine_stone", (0.86, 0.82, 0.74, 1.0), metallic=0.0, roughness=0.68),
        # 4: Warm sand stone / Badgir masonry
        MaterialDef("sandstone_masonry", (0.82, 0.75, 0.63, 1.0), metallic=0.0, roughness=0.76),
        # 5: Carved walnut wood (Mashrabiya, doors, pergola, desk, shelves)
        MaterialDef("walnut_wood", (0.36, 0.23, 0.14, 1.0), metallic=0.0, roughness=0.52),
        # 6: Light oak wood (stair treads, cabinetry accents, furniture frames)
        MaterialDef("light_oak", (0.68, 0.54, 0.38, 1.0), metallic=0.0, roughness=0.48),
        # 7: Brushed warm brass (linear sightline inlays, hardware, accents)
        MaterialDef("brushed_brass", (0.76, 0.62, 0.34, 1.0), metallic=0.72, roughness=0.32),
        # 8: Matte charcoal aluminum (3D printer frame, monitor stands, window frames)
        MaterialDef("charcoal_metal", (0.16, 0.17, 0.19, 1.0), metallic=0.65, roughness=0.42),
        # 9: Brushed silver aluminum (3D printer rails, sink, PC accents)
        MaterialDef("brushed_aluminum", (0.74, 0.76, 0.79, 1.0), metallic=0.70, roughness=0.36),
        # 10: Architectural clear glass (clerestory, shower, PC side panel)
        MaterialDef(
            "clear_glass",
            (0.84, 0.92, 0.96, 0.32),
            metallic=0.0,
            roughness=0.12,
            alpha_mode="BLEND",
            double_sided=True,
        ),
        # 11: Flowing translucent water (Badgir waterfall, salsabil rill, fountain)
        MaterialDef(
            "flowing_water",
            (0.28, 0.68, 0.78, 0.62),
            metallic=0.0,
            roughness=0.14,
            alpha_mode="BLEND",
            double_sided=True,
        ),
        # 12: Deep turquoise ceramic cascade tile (waterfall wall & fountain interior)
        MaterialDef("ceramic_turquoise", (0.14, 0.44, 0.48, 1.0), metallic=0.0, roughness=0.28),
        # 13: Warm indirect LED cove / lantern glow
        MaterialDef(
            "warm_led_glow",
            (1.0, 0.93, 0.78, 1.0),
            metallic=0.0,
            roughness=0.25,
            emissive=(0.95, 0.82, 0.56),
        ),
        # 14: Linen / bouclé upholstery (Majlis sofa, beds, resort cushions)
        MaterialDef("linen_cream", (0.90, 0.87, 0.81, 1.0), metallic=0.0, roughness=0.88),
        # 15: Sage green accent fabric / cushions / books
        MaterialDef("sage_fabric", (0.42, 0.52, 0.44, 1.0), metallic=0.0, roughness=0.86),
        # 16: Terracotta accent fabric / pottery / books
        MaterialDef("terracotta_accent", (0.68, 0.36, 0.25, 1.0), metallic=0.0, roughness=0.74),
        # 17: Deep navy accent (books, rugs, pillows)
        MaterialDef("navy_accent", (0.16, 0.24, 0.36, 1.0), metallic=0.0, roughness=0.80),
        # 18: Foliage deep olive/emerald green
        MaterialDef("foliage_deep", (0.18, 0.38, 0.20, 1.0), metallic=0.0, roughness=0.78),
        # 19: Foliage sunlit palm/citrus green
        MaterialDef("foliage_bright", (0.28, 0.52, 0.24, 1.0), metallic=0.0, roughness=0.74),
        # 20: Garden soil / mulch
        MaterialDef("garden_soil", (0.24, 0.17, 0.12, 1.0), metallic=0.0, roughness=0.95),
        # 21: Tree bark
        MaterialDef("tree_bark", (0.34, 0.25, 0.18, 1.0), metallic=0.0, roughness=0.90),
        # 22: Flowering bougainvillea / botanical blossoms
        MaterialDef("flower_blossom", (0.78, 0.24, 0.42, 1.0), metallic=0.0, roughness=0.72),
        # 23: Matte obsidian / dark graphite (desk pad, keyboard, chair, speakers)
        MaterialDef("matte_graphite", (0.12, 0.13, 0.15, 1.0), metallic=0.05, roughness=0.68),
        # 24: Monitor / workstation screen subtle glow
        MaterialDef(
            "screen_display",
            (0.10, 0.18, 0.26, 1.0),
            metallic=0.0,
            roughness=0.22,
            emissive=(0.14, 0.34, 0.48),
        ),
        # 25: PC / 3D printer status accent glow (cyan/amber subtle)
        MaterialDef(
            "tech_accent_glow",
            (0.18, 0.72, 0.85, 1.0),
            metallic=0.0,
            roughness=0.25,
            emissive=(0.18, 0.65, 0.82),
        ),
        # 26: Kitchen countertop / marble
        MaterialDef("marble_white", (0.93, 0.92, 0.90, 1.0), metallic=0.0, roughness=0.30),
        # 27: Dark shadow-gap reveal (baseboard & ceiling recess shadow)
        MaterialDef("shadow_gap", (0.18, 0.18, 0.18, 1.0), metallic=0.0, roughness=0.92),
        # 28: PCB green / dark motherboard inside PC
        MaterialDef("pcb_dark", (0.10, 0.26, 0.18, 1.0), metallic=0.20, roughness=0.50),
        # 29: 3D printer copper/brass nozzle & filament orange
        MaterialDef("filament_orange", (0.88, 0.42, 0.14, 1.0), metallic=0.0, roughness=0.45),
        # 30: Ceramic white sanitaryware (toilets, sinks, bathtub)
        MaterialDef("ceramic_white", (0.96, 0.96, 0.97, 1.0), metallic=0.0, roughness=0.22),
        # 31: Opaque matte white cabinetry / pillows / interior fixtures (non-structural)
        MaterialDef("white_cabinet", (0.96, 0.96, 0.95, 1.0), metallic=0.0, roughness=0.62),
    ]


@dataclass
class _PrimitiveBuffer:
    positions: list[float] = field(default_factory=list)
    normals: list[float] = field(default_factory=list)
    indices: list[int] = field(default_factory=list)

    @property
    def vertex_count(self) -> int:
        return len(self.positions) // 3


class MeshBuilder:
    """Accumulates geometry grouped by material name for a single glTF mesh."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._prims: dict[str, _PrimitiveBuffer] = {}

    def _buf(self, mat: str) -> _PrimitiveBuffer:
        buf = self._prims.get(mat)
        if buf is None:
            buf = _PrimitiveBuffer()
            self._prims[mat] = buf
        return buf

    def is_empty(self) -> bool:
        return all(len(p.indices) == 0 for p in self._prims.values())

    def add_triangle(self, p0: Vec3, p1: Vec3, p2: Vec3, mat: str, normal: Vec3 | None = None) -> None:
        e1 = _sub(p1, p0)
        e2 = _sub(p2, p0)
        cr = _cross(e1, e2)
        area2 = _norm(cr)
        if area2 < 1e-10:
            return
        if normal is None:
            n = (cr[0] / area2, cr[1] / area2, cr[2] / area2)
        else:
            n = _normalize(normal)
            # Ensure triangle winding aligns with provided outward normal
            if cr[0] * n[0] + cr[1] * n[1] + cr[2] * n[2] < 0.0:
                p1, p2 = p2, p1
        buf = self._buf(mat)
        base = buf.vertex_count
        for p in (p0, p1, p2):
            buf.positions.extend((float(p[0]), float(p[1]), float(p[2])))
            buf.normals.extend((float(n[0]), float(n[1]), float(n[2])))
        buf.indices.extend((base, base + 1, base + 2))

    def add_quad(self, p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3, mat: str, normal: Vec3 | None = None) -> None:
        self.add_triangle(p0, p1, p2, mat, normal)
        self.add_triangle(p0, p2, p3, mat, normal)

    def add_box(
        self,
        x0: float,
        y0: float,
        z0: float,
        x1: float,
        y1: float,
        z1: float,
        mat: str,
    ) -> None:
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        if z1 < z0:
            z0, z1 = z1, z0
        if (x1 - x0) < 1e-6 or (y1 - y0) < 1e-6 or (z1 - z0) < 1e-6:
            return
        # 6 faces with outward normals (CCW when viewed from outside)
        # +Y (top)
        self.add_quad((x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0), mat, (0.0, 1.0, 0.0))
        # -Y (bottom)
        self.add_quad((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1), mat, (0.0, -1.0, 0.0))
        # +X (east)
        self.add_quad((x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1), mat, (1.0, 0.0, 0.0))
        # -X (west)
        self.add_quad((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0), mat, (-1.0, 0.0, 0.0))
        # +Z (north)
        self.add_quad((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), mat, (0.0, 0.0, 1.0))
        # -Z (south)
        self.add_quad((x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0), mat, (0.0, 0.0, -1.0))

    def add_oriented_box(
        self,
        cx: float,
        cy: float,
        cz: float,
        sx: float,
        sy: float,
        sz: float,
        rot_y: float,
        mat: str,
    ) -> None:
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        if hx < 1e-6 or hy < 1e-6 or hz < 1e-6:
            return
        c, s = math.cos(rot_y), math.sin(rot_y)

        def tx(lx: float, ly: float, lz: float) -> Vec3:
            return (cx + lx * c + lz * s, cy + ly, cz - lx * s + lz * c)

        def tn(nx: float, ny: float, nz: float) -> Vec3:
            return (nx * c + nz * s, ny, -nx * s + nz * c)

        # +Y
        self.add_quad(
            tx(-hx, hy, hz), tx(hx, hy, hz), tx(hx, hy, -hz), tx(-hx, hy, -hz), mat, tn(0, 1, 0)
        )
        # -Y
        self.add_quad(
            tx(-hx, -hy, -hz), tx(hx, -hy, -hz), tx(hx, -hy, hz), tx(-hx, -hy, hz), mat, tn(0, -1, 0)
        )
        # +X
        self.add_quad(
            tx(hx, -hy, hz), tx(hx, -hy, -hz), tx(hx, hy, -hz), tx(hx, hy, hz), mat, tn(1, 0, 0)
        )
        # -X
        self.add_quad(
            tx(-hx, -hy, -hz), tx(-hx, -hy, hz), tx(-hx, hy, hz), tx(-hx, hy, -hz), mat, tn(-1, 0, 0)
        )
        # +Z
        self.add_quad(
            tx(-hx, -hy, hz), tx(hx, -hy, hz), tx(hx, hy, hz), tx(-hx, hy, hz), mat, tn(0, 0, 1)
        )
        # -Z
        self.add_quad(
            tx(hx, -hy, -hz), tx(-hx, -hy, -hz), tx(-hx, hy, -hz), tx(hx, hy, -hz), mat, tn(0, 0, -1)
        )

    def add_cylinder(
        self,
        cx: float,
        y0: float,
        cz: float,
        r_bottom: float,
        r_top: float,
        height: float,
        segments: int,
        mat: str,
        cap_bottom: bool = True,
        cap_top: bool = True,
    ) -> None:
        if height < 1e-6 or segments < 3:
            return
        y1 = y0 + height
        ring0: list[Vec3] = []
        ring1: list[Vec3] = []
        for i in range(segments):
            ang = 2.0 * math.pi * i / segments
            ca, sa = math.cos(ang), math.sin(ang)
            ring0.append((cx + r_bottom * ca, y0, cz + r_bottom * sa))
            ring1.append((cx + r_top * ca, y1, cz + r_top * sa))
        for i in range(segments):
            j = (i + 1) % segments
            # Side quad (outward facing)
            self.add_quad(ring0[j], ring0[i], ring1[i], ring1[j], mat)
        if cap_top and r_top > 1e-6:
            top_c = (cx, y1, cz)
            for i in range(segments):
                j = (i + 1) % segments
                self.add_triangle(top_c, ring1[j], ring1[i], mat, (0.0, 1.0, 0.0))
        if cap_bottom and r_bottom > 1e-6:
            bot_c = (cx, y0, cz)
            for i in range(segments):
                j = (i + 1) % segments
                self.add_triangle(bot_c, ring0[i], ring0[j], mat, (0.0, -1.0, 0.0))

    def add_tube(
        self,
        p0: Vec3,
        p1: Vec3,
        radius: float,
        segments: int,
        mat: str,
    ) -> None:
        """Cylinder connecting arbitrary 3D points p0 -> p1."""
        axis = _sub(p1, p0)
        length = _norm(axis)
        if length < 1e-6 or radius < 1e-6:
            return
        u = (axis[0] / length, axis[1] / length, axis[2] / length)
        ref = (0.0, 1.0, 0.0) if abs(u[1]) < 0.9 else (1.0, 0.0, 0.0)
        v = _normalize(_cross(u, ref))
        w = _normalize(_cross(u, v))
        r0: list[Vec3] = []
        r1: list[Vec3] = []
        for i in range(segments):
            ang = 2.0 * math.pi * i / segments
            ca, sa = math.cos(ang) * radius, math.sin(ang) * radius
            dx = v[0] * ca + w[0] * sa
            dy = v[1] * ca + w[1] * sa
            dz = v[2] * ca + w[2] * sa
            r0.append((p0[0] + dx, p0[1] + dy, p0[2] + dz))
            r1.append((p1[0] + dx, p1[1] + dy, p1[2] + dz))
        for i in range(segments):
            j = (i + 1) % segments
            self.add_quad(r0[i], r0[j], r1[j], r1[i], mat)
        for i in range(segments):
            j = (i + 1) % segments
            self.add_triangle(p1, r1[i], r1[j], mat, u)
            self.add_triangle(p0, r0[j], r0[i], mat, (-u[0], -u[1], -u[2]))

    def add_ellipsoid(
        self,
        cx: float,
        cy: float,
        cz: float,
        rx: float,
        ry: float,
        rz: float,
        mat: str,
        rings: int = 5,
        sectors: int = 8,
    ) -> None:
        """Compact UV-sphere/ellipsoid for organic foliage clusters and globes."""
        pts: list[list[Vec3]] = []
        for r in range(rings + 1):
            phi = math.pi * r / rings
            sp, cp = math.sin(phi), math.cos(phi)
            ring: list[Vec3] = []
            for s in range(sectors):
                theta = 2.0 * math.pi * s / sectors
                ring.append(
                    (
                        cx + rx * sp * math.cos(theta),
                        cy + ry * cp,
                        cz + rz * sp * math.sin(theta),
                    )
                )
            pts.append(ring)
        for r in range(rings):
            for s in range(sectors):
                ns = (s + 1) % sectors
                p00 = pts[r][s]
                p01 = pts[r][ns]
                p10 = pts[r + 1][s]
                p11 = pts[r + 1][ns]
                if r == 0:
                    self.add_triangle(p00, p11, p10, mat)
                elif r == rings - 1:
                    self.add_triangle(p00, p01, p10, mat)
                else:
                    self.add_quad(p00, p01, p11, p10, mat)

    def add_octagonal_ring(
        self,
        cx: float,
        y0: float,
        cz: float,
        r_inner: float,
        r_outer: float,
        height: float,
        mat: str,
    ) -> None:
        """Hollow octagonal wall/basin rim."""
        y1 = y0 + height
        n = 8
        out0, out1, in0, in1 = [], [], [], []
        for i in range(n):
            ang = math.pi / 8.0 + 2.0 * math.pi * i / n
            ca, sa = math.cos(ang), math.sin(ang)
            out0.append((cx + r_outer * ca, y0, cz + r_outer * sa))
            out1.append((cx + r_outer * ca, y1, cz + r_outer * sa))
            in0.append((cx + r_inner * ca, y0, cz + r_inner * sa))
            in1.append((cx + r_inner * ca, y1, cz + r_inner * sa))
        for i in range(n):
            j = (i + 1) % n
            # Outer wall
            self.add_quad(out0[j], out0[i], out1[i], out1[j], mat)
            # Inner wall
            self.add_quad(in0[i], in0[j], in1[j], in1[i], mat)
            # Top rim
            self.add_quad(in1[i], in1[j], out1[j], out1[i], mat, (0.0, 1.0, 0.0))
            # Bottom rim
            self.add_quad(out0[i], out0[j], in0[j], in0[i], mat, (0.0, -1.0, 0.0))

    def add_wall_with_openings(
        self,
        axis: str,
        fixed_min: float,
        fixed_max: float,
        span_min: float,
        span_max: float,
        y_min: float,
        y_max: float,
        openings: list[tuple[float, float, float, float]],
        mat: str,
    ) -> None:
        """Build an axis-aligned wall with clean rectangular openings (s0, s1, oy0, oy1).

        axis='x' means wall runs along X (span_min..span_max in X, fixed_min..fixed_max in Z).
        axis='z' means wall runs along Z (span_min..span_max in Z, fixed_min..fixed_max in X).
        """
        sorted_ops = sorted(openings, key=lambda o: o[0])
        cursor = span_min

        def emit_box(s0: float, s1: float, yy0: float, yy1: float) -> None:
            if s1 - s0 < 1e-4 or yy1 - yy0 < 1e-4:
                return
            if axis == "x":
                self.add_box(s0, yy0, fixed_min, s1, yy1, fixed_max, mat)
            else:
                self.add_box(fixed_min, yy0, s0, fixed_max, yy1, s1, mat)

        for o_s0, o_s1, o_y0, o_y1 in sorted_ops:
            o_s0 = max(o_s0, span_min)
            o_s1 = min(o_s1, span_max)
            o_y0 = max(o_y0, y_min)
            o_y1 = min(o_y1, y_max)
            if o_s1 <= o_s0:
                continue
            if o_s0 > cursor + 1e-4:
                emit_box(cursor, o_s0, y_min, y_max)
            # Below opening (sill)
            if o_y0 > y_min + 1e-4:
                emit_box(o_s0, o_s1, y_min, o_y0)
            # Above opening (lintel)
            if y_max > o_y1 + 1e-4:
                emit_box(o_s0, o_s1, o_y1, y_max)
            cursor = max(cursor, o_s1)

        if span_max > cursor + 1e-4:
            emit_box(cursor, span_max, y_min, y_max)

    def add_pointed_arch_bay(
        self,
        axis: str,
        fixed_min: float,
        fixed_max: float,
        span_min: float,
        span_max: float,
        y_base: float,
        y_spring: float,
        y_top: float,
        mat: str,
        segments: int = 10,
    ) -> None:
        """Build an authentic two-centered Islamic pointed arch spandrel."""
        width = span_max - span_min
        half_w = width * 0.5
        mid_s = span_min + half_w
        arch_rise = min(y_top - y_spring - 0.14, half_w * 0.72)
        if arch_rise < 0.15:
            return
        # Sample left and right pointed arch curves from spring to apex
        left_pts: list[tuple[float, float]] = []
        right_pts: list[tuple[float, float]] = []
        for i in range(segments + 1):
            t = i / segments
            # Pointed ogive profile
            s_off = half_w * (1.0 - math.pow(1.0 - t, 1.35))
            y_off = arch_rise * math.sin(t * math.pi * 0.5)
            left_pts.append((span_min + s_off, y_spring + y_off))
            right_pts.append((span_max - s_off, y_spring + y_off))

        def pt(s: float, y: float, f: float) -> Vec3:
            return (s, y, f) if axis == "x" else (f, y, s)

        def add_spandrel_strip(p_list: list[tuple[float, float]], flip: bool) -> None:
            for i in range(len(p_list) - 1):
                s0, y0 = p_list[i]
                s1, y1 = p_list[i + 1]
                # Front face (fixed_min)
                a0 = pt(s0, y0, fixed_min)
                a1 = pt(s1, y1, fixed_min)
                t1 = pt(s1, y_top, fixed_min)
                t0 = pt(s0, y_top, fixed_min)
                # Back face (fixed_max)
                b0 = pt(s0, y0, fixed_max)
                b1 = pt(s1, y1, fixed_max)
                u1 = pt(s1, y_top, fixed_max)
                u0 = pt(s0, y_top, fixed_max)
                if not flip:
                    self.add_quad(a0, a1, t1, t0, mat)
                    self.add_quad(b1, b0, u0, u1, mat)
                    # Intrados soffit
                    self.add_quad(b0, b1, a1, a0, mat)
                    # Top edge
                    self.add_quad(t0, t1, u1, u0, mat, (0.0, 1.0, 0.0))
                else:
                    self.add_quad(a1, a0, t0, t1, mat)
                    self.add_quad(b0, b1, u1, u0, mat)
                    self.add_quad(a0, a1, b1, b0, mat)
                    self.add_quad(t1, t0, u0, u1, mat, (0.0, 1.0, 0.0))

        add_spandrel_strip(left_pts, flip=False)
        add_spandrel_strip(right_pts, flip=True)
        # Small keystone cap above apex
        apex_y = y_spring + arch_rise
        if y_top > apex_y + 0.01:
            if axis == "x":
                self.add_box(mid_s - 0.04, apex_y, fixed_min, mid_s + 0.04, y_top, fixed_max, mat)
            else:
                self.add_box(fixed_min, apex_y, mid_s - 0.04, fixed_max, y_top, mid_s + 0.04, mat)
        # Side piers from y_base to y_spring
        pier_w = 0.14
        if axis == "x":
            self.add_box(span_min - pier_w, y_base, fixed_min, span_min, y_top, fixed_max, mat)
            self.add_box(span_max, y_base, fixed_min, span_max + pier_w, y_top, fixed_max, mat)
        else:
            self.add_box(fixed_min, y_base, span_min - pier_w, fixed_max, y_top, span_min, mat)
            self.add_box(fixed_min, y_base, span_max, fixed_max, y_top, span_max + pier_w, mat)

    def add_mashrabiya_tile_3d(
        self,
        width: float,
        height: float,
        depth: float,
        mat_frame: str,
        mat_lattice: str,
    ) -> None:
        """Build a centered 3D geometric Islamic 8-pointed star (Khatam) & octagonal Mashrabiya tile.

        Local space: X in [-width/2, width/2], Y in [-height/2, height/2], Z in [-depth/2, depth/2].
        True 3D fretwork with real thickness — NOT a flat plane.
        """
        hw, hh, hd = width * 0.5, height * 0.5, depth * 0.5
        fw = min(width, height) * 0.075
        bar_t = min(width, height) * 0.042
        bar_d = depth * 0.72

        # Outer 3D mitered frame
        self.add_box(-hw, hh - fw, -hd, hw, hh, hd, mat_frame)
        self.add_box(-hw, -hh, -hd, hw, -hh + fw, hd, mat_frame)
        self.add_box(-hw, -hh + fw, -hd, -hw + fw, hh - fw, hd, mat_frame)
        self.add_box(hw - fw, -hh + fw, -hd, hw, hh - fw, hd, mat_frame)

        # Inner octagon + 8-pointed star (two rotated squares) + radial bars
        r_star = min(hw - fw, hh - fw) * 0.88
        r_inner = r_star * 0.44

        def add_bar_2d(ax: float, ay: float, bx: float, by: float, thickness: float) -> None:
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy)
            if length < 1e-5:
                return
            nx, ny = -dy / length * thickness * 0.5, dx / length * thickness * 0.5
            z0, z1 = -bar_d * 0.5, bar_d * 0.5
            p0 = (ax + nx, ay + ny)
            p1 = (bx + nx, by + ny)
            p2 = (bx - nx, by - ny)
            p3 = (ax - nx, ay - ny)
            # Front (+Z) and Back (-Z)
            self.add_quad((p0[0], p0[1], z1), (p1[0], p1[1], z1), (p2[0], p2[1], z1), (p3[0], p3[1], z1), mat_lattice, (0, 0, 1))
            self.add_quad((p3[0], p3[1], z0), (p2[0], p2[1], z0), (p1[0], p1[1], z0), (p0[0], p0[1], z0), mat_lattice, (0, 0, -1))
            # 4 sides
            self.add_quad((p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1), mat_lattice)
            self.add_quad((p2[0], p2[1], z0), (p3[0], p3[1], z0), (p3[0], p3[1], z1), (p2[0], p2[1], z1), mat_lattice)
            self.add_quad((p1[0], p1[1], z0), (p2[0], p2[1], z0), (p2[0], p2[1], z1), (p1[0], p1[1], z1), mat_lattice)
            self.add_quad((p3[0], p3[1], z0), (p0[0], p0[1], z0), (p0[0], p0[1], z1), (p3[0], p3[1], z1), mat_lattice)

        # Square 1 (axis-aligned)
        s1 = r_star * 0.72
        sq1 = [(-s1, -s1), (s1, -s1), (s1, s1), (-s1, s1)]
        for i in range(4):
            a, b = sq1[i], sq1[(i + 1) % 4]
            add_bar_2d(a[0], a[1], b[0], b[1], bar_t)

        # Square 2 (rotated 45 deg -> 8-pointed Khatam star)
        sq2 = [(0.0, -r_star), (r_star, 0.0), (0.0, r_star), (-r_star, 0.0)]
        for i in range(4):
            a, b = sq2[i], sq2[(i + 1) % 4]
            add_bar_2d(a[0], a[1], b[0], b[1], bar_t)

        # Inner central octagon rosette
        oct_pts = [
            (r_inner * math.cos(math.pi / 8.0 + i * math.pi / 4.0), r_inner * math.sin(math.pi / 8.0 + i * math.pi / 4.0))
            for i in range(8)
        ]
        for i in range(8):
            a, b = oct_pts[i], oct_pts[(i + 1) % 8]
            add_bar_2d(a[0], a[1], b[0], b[1], bar_t * 0.85)

        # Connecting mullions from star tips to outer frame
        add_bar_2d(0.0, r_star, 0.0, hh - fw, bar_t * 0.9)
        add_bar_2d(0.0, -r_star, 0.0, -hh + fw, bar_t * 0.9)
        add_bar_2d(r_star, 0.0, hw - fw, 0.0, bar_t * 0.9)
        add_bar_2d(-r_star, 0.0, -hw + fw, 0.0, bar_t * 0.9)
        add_bar_2d(s1, s1, hw - fw, hh - fw, bar_t * 0.8)
        add_bar_2d(-s1, s1, -hw + fw, hh - fw, bar_t * 0.8)
        add_bar_2d(s1, -s1, hw - fw, -hh + fw, bar_t * 0.8)
        add_bar_2d(-s1, -s1, -hw + fw, -hh + fw, bar_t * 0.8)

    def add_islamic_star_medallion(
        self,
        radius: float,
        depth: float,
        mat_stone: str = "travertine_stone",
        mat_accent: str = "brushed_brass",
    ) -> None:
        """Build a centered 3D carved 8-pointed Islamic star (Khatam) medallion relief.

        Local space: X/Y in [-radius, radius], Z in [0, depth] protruding along +Z.
        """
        r_out = radius
        r_sq = radius * 0.72
        r_in = radius * 0.34
        d1 = depth * 0.55
        d2 = depth

        # Base carved octagonal backing plaque
        n = 8
        pts_b0: list[Vec3] = []
        pts_b1: list[Vec3] = []
        for i in range(n):
            ang = math.pi / 8.0 + 2.0 * math.pi * i / n
            ca, sa = math.cos(ang), math.sin(ang)
            pts_b0.append((r_out * ca, r_out * sa, 0.0))
            pts_b1.append((r_out * ca, r_out * sa, d1))
        for i in range(n):
            j = (i + 1) % n
            self.add_triangle((0.0, 0.0, d1), pts_b1[i], pts_b1[j], mat_stone, (0.0, 0.0, 1.0))
            self.add_triangle((0.0, 0.0, 0.0), pts_b0[j], pts_b0[i], mat_stone, (0.0, 0.0, -1.0))
            self.add_quad(pts_b0[i], pts_b0[j], pts_b1[j], pts_b1[i], mat_stone)

        # Raised 8-pointed star (2 overlapping rotated squares)
        self.add_box(-r_sq, -r_sq, d1, r_sq, r_sq, d2 * 0.88, mat_accent)
        # Rotated 45-degree square extruded along Z
        sq_r0 = [(0.0, -r_out * 0.94, d1), (r_out * 0.94, 0.0, d1), (0.0, r_out * 0.94, d1), (-r_out * 0.94, 0.0, d1)]
        sq_r1 = [(p[0], p[1], d2 * 0.92) for p in sq_r0]
        self.add_quad(sq_r1[0], sq_r1[1], sq_r1[2], sq_r1[3], mat_accent, (0.0, 0.0, 1.0))
        self.add_quad(sq_r0[3], sq_r0[2], sq_r0[1], sq_r0[0], mat_accent, (0.0, 0.0, -1.0))
        for i in range(4):
            j = (i + 1) % 4
            self.add_quad(sq_r0[i], sq_r0[j], sq_r1[j], sq_r1[i], mat_accent)

        # Central carved rosette boss
        self.add_box(-r_in, -r_in, d2 * 0.85, r_in, r_in, d2, mat_stone)

    def add_islamic_frieze_band(
        self,
        axis: str,
        fixed_pos: float,
        protrude_dir: float,
        span_min: float,
        span_max: float,
        y0: float,
        height: float,
        depth: float = 0.045,
        mat_base: str = "travertine_stone",
        mat_accent: str = "brushed_brass",
    ) -> None:
        """Build a 3D carved geometric Islamic interlocking frieze band along a wall or cornice."""
        d0 = fixed_pos
        d1 = fixed_pos + protrude_dir * depth
        f_min, f_max = (min(d0, d1), max(d0, d1))
        m_min = min(fixed_pos, fixed_pos + protrude_dir * (depth * 0.55))
        m_max = max(fixed_pos, fixed_pos + protrude_dir * (depth * 0.55))

        def emit(s0: float, s1: float, yy0: float, yy1: float, a: float, b: float, mat: str) -> None:
            if axis == "x":
                self.add_box(s0, yy0, a, s1, yy1, b, mat)
            else:
                self.add_box(a, yy0, s0, b, yy1, s1, mat)

        # Upper and lower carved stone stringcourse moldings
        mold_h = height * 0.18
        emit(span_min, span_max, y0, y0 + mold_h, f_min, f_max, mat_base)
        emit(span_min, span_max, y0 + height - mold_h, y0 + height, f_min, f_max, mat_base)
        # Backing band
        emit(span_min, span_max, y0 + mold_h, y0 + height - mold_h, m_min, m_max, mat_base)

        # Repeating 3D stepped geometric diamond/merlon relief units
        pitch = max(height * 1.15, 0.28)
        count = max(1, int((span_max - span_min) / pitch))
        actual_pitch = (span_max - span_min) / count
        ym = y0 + height * 0.5
        inner_h = height - 2.0 * mold_h
        for i in range(count):
            sc = span_min + (i + 0.5) * actual_pitch
            hw = actual_pitch * 0.32
            hh = inner_h * 0.36
            # Outer stepped stone frame + inner brass geometric jewel
            emit(sc - hw, sc + hw, ym - hh, ym + hh, m_min, f_max, mat_base)
            emit(sc - hw * 0.52, sc + hw * 0.52, ym - hh * 0.55, ym + hh * 0.55, f_min, f_max, mat_accent)
            # Connecting horizontal geometric bar
            emit(sc - actual_pitch * 0.46, sc + actual_pitch * 0.46, ym - 0.014, ym + 0.014, m_min, f_max, mat_accent)

    def add_muqarnas_portal_crown(
        self,
        axis: str,
        fixed_pos: float,
        protrude_dir: float,
        span_min: float,
        span_max: float,
        y_head: float,
        mat_stone: str = "travertine_stone",
        mat_accent: str = "brushed_brass",
    ) -> None:
        """Build a stepped Islamic muqarnas-inspired corbelled crown & pilasters framing a doorway."""
        def emit(s0: float, s1: float, yy0: float, yy1: float, depth: float, mat: str) -> None:
            d0 = fixed_pos
            d1 = fixed_pos + protrude_dir * depth
            a, b = min(d0, d1), max(d0, d1)
            if axis == "x":
                self.add_box(s0, yy0, a, s1, yy1, b, mat)
            else:
                self.add_box(a, yy0, s0, b, yy1, s1, mat)

        # Side carved pilasters flanking portal
        pw = 0.10
        emit(span_min - pw, span_min, y_head - 2.15, y_head + 0.10, 0.045, mat_stone)
        emit(span_max, span_max + pw, y_head - 2.15, y_head + 0.10, 0.045, mat_stone)
        # 3 stepped muqarnas corbelled tiers above head
        for tier in range(3):
            ty0 = y_head + 0.06 + tier * 0.11
            ty1 = ty0 + 0.10
            pad = pw + tier * 0.06
            depth = 0.045 + tier * 0.025
            emit(span_min - pad, span_max + pad, ty0, ty1, depth, mat_stone)
            # Brass geometric inlay rib between tiers
            emit(span_min - pad * 0.85, span_max + pad * 0.85, ty1 - 0.018, ty1, depth + 0.008, mat_accent)

    def add_large_architectural_window(
        self,
        axis: str,
        wall_min: float,
        wall_max: float,
        span_min: float,
        span_max: float,
        y0: float,
        y1: float,
        mat_frame: str = "charcoal_metal",
        mat_glass: str = "clear_glass",
        mat_sill: str = "travertine_stone",
        mat_accent: str = "brushed_brass",
    ) -> None:
        """Build a large panoramic Islamic architectural window with slim mullions & geometric transom."""
        w = span_max - span_min
        h = y1 - y0
        if w < 0.40 or h < 0.40:
            return
        mid_f = (wall_min + wall_max) * 0.5
        ft = 0.055  # outer frame thickness
        fd = (wall_max - wall_min) * 0.55

        def emit(s0: float, s1: float, yy0: float, yy1: float, f0: float, f1: float, mat: str) -> None:
            if axis == "x":
                self.add_box(s0, yy0, f0, s1, yy1, f1, mat)
            else:
                self.add_box(f0, yy0, s0, f1, yy1, s1, mat)

        # Travertine sill ledge (flush within wall envelope + subtle interior/exterior lip)
        emit(span_min - 0.04, span_max + 0.04, y0 - 0.04, y0 + 0.02, wall_min - 0.02, wall_max + 0.02, mat_sill)

        # Outer dark bronze/charcoal frame
        f0, f1 = mid_f - fd * 0.5, mid_f + fd * 0.5
        emit(span_min, span_max, y0 + 0.02, y0 + 0.02 + ft, f0, f1, mat_frame)
        emit(span_min, span_max, y1 - ft, y1, f0, f1, mat_frame)
        emit(span_min, span_min + ft, y0 + 0.02, y1, f0, f1, mat_frame)
        emit(span_max - ft, span_max, y0 + 0.02, y1, f0, f1, mat_frame)

        # Horizontal transom bar separating main panoramic glass from upper geometric transom
        transom_y = y1 - min(0.42, h * 0.22)
        emit(span_min + ft, span_max - ft, transom_y - 0.022, transom_y + 0.022, f0, f1, mat_frame)

        # Slim vertical mullions dividing wide span into balanced architectural panes
        num_panes = 3 if w >= 2.00 else 2
        pane_w = (w - 2.0 * ft) / num_panes
        for i in range(1, num_panes):
            ms = span_min + ft + i * pane_w
            emit(ms - 0.018, ms + 0.018, y0 + 0.02 + ft, y1 - ft, f0 + 0.01, f1 - 0.01, mat_frame)

        # Geometric brass Islamic diamond accents inside upper transom band
        tc_y = (transom_y + 0.022 + y1 - ft) * 0.5
        for i in range(num_panes):
            ps0 = span_min + ft + i * pane_w + 0.05
            ps1 = span_min + ft + (i + 1) * pane_w - 0.05
            pc = (ps0 + ps1) * 0.5
            emit(ps0, ps1, tc_y - 0.010, tc_y + 0.010, mid_f - 0.018, mid_f + 0.018, mat_accent)
            emit(pc - 0.045, pc + 0.045, tc_y - 0.055, tc_y + 0.055, mid_f - 0.020, mid_f + 0.020, mat_accent)

        # Clear architectural glazing pane
        emit(span_min + ft, span_max - ft, y0 + 0.02 + ft, y1 - ft, mid_f - 0.008, mid_f + 0.008, mat_glass)


@dataclass
class _NodeEntry:
    name: str
    mesh_index: int | None = None
    translation: list[float] | None = None
    rotation: list[float] | None = None
    scale: list[float] | None = None
    children: list[int] = field(default_factory=list)
    extras: dict[str, Any] | None = None


class GLTFScene:
    """Assembles materials, shared meshes, and semantic node hierarchy into a valid GLB."""

    def __init__(self, materials: list[MaterialDef], asset_extras: dict[str, Any] | None = None) -> None:
        self.materials = materials
        self.mat_index = {m.name: i for i, m in enumerate(materials)}
        self.asset_extras = asset_extras or {}
        self.meshes: list[MeshBuilder] = []
        self.nodes: list[_NodeEntry] = []
        self.root_nodes: list[int] = []

    def register_mesh(self, builder: MeshBuilder) -> int:
        idx = len(self.meshes)
        self.meshes.append(builder)
        return idx

    def add_node(
        self,
        name: str,
        parent: int | None = None,
        mesh_index: int | None = None,
        translation: tuple[float, float, float] | None = None,
        rot_y: float | None = None,
        rotation: list[float] | None = None,
        scale: tuple[float, float, float] | None = None,
        extras: dict[str, Any] | None = None,
    ) -> int:
        quat = rotation
        if quat is None and rot_y is not None and abs(rot_y) > 1e-6:
            quat = _quat_from_y_angle(rot_y)
        node = _NodeEntry(
            name=name,
            mesh_index=mesh_index,
            translation=[round(v, 6) for v in translation] if translation is not None else None,
            rotation=[round(v, 6) for v in quat] if quat is not None else None,
            scale=[round(v, 6) for v in scale] if scale is not None else None,
            extras=extras,
        )
        idx = len(self.nodes)
        self.nodes.append(node)
        if parent is None:
            self.root_nodes.append(idx)
        else:
            self.nodes[parent].children.append(idx)
        return idx

    def add_mesh_node(
        self,
        name: str,
        builder: MeshBuilder,
        parent: int | None = None,
        translation: tuple[float, float, float] | None = None,
        rot_y: float | None = None,
        extras: dict[str, Any] | None = None,
    ) -> int:
        if builder.is_empty():
            return self.add_node(name, parent=parent, translation=translation, rot_y=rot_y, extras=extras)
        mesh_idx = self.register_mesh(builder)
        return self.add_node(
            name,
            parent=parent,
            mesh_index=mesh_idx,
            translation=translation,
            rot_y=rot_y,
            extras=extras,
        )

    def build_glb_bytes(self) -> bytes:
        bin_chunks: list[bytes] = []
        bin_offset = 0
        buffer_views: list[dict[str, Any]] = []
        accessors: list[dict[str, Any]] = []
        gltf_meshes: list[dict[str, Any]] = []

        def append_buffer(raw: bytes, target: int | None) -> int:
            nonlocal bin_offset
            pad = (-bin_offset) % 4
            if pad:
                bin_chunks.append(b"\x00" * pad)
                bin_offset += pad
            bv_idx = len(buffer_views)
            bv: dict[str, Any] = {
                "buffer": 0,
                "byteOffset": bin_offset,
                "byteLength": len(raw),
            }
            if target is not None:
                bv["target"] = target
            buffer_views.append(bv)
            bin_chunks.append(raw)
            bin_offset += len(raw)
            return bv_idx

        for mb in self.meshes:
            primitives: list[dict[str, Any]] = []
            for mat_name, pbuf in mb._prims.items():
                if not pbuf.indices:
                    continue
                if mat_name not in self.mat_index:
                    raise ValueError(f"Unknown material '{mat_name}' in mesh '{mb.name}'")

                vcount = pbuf.vertex_count
                # Pack positions (FLOAT32 VEC3)
                pos_bytes = struct.pack(f"<{len(pbuf.positions)}f", *pbuf.positions)
                xs = pbuf.positions[0::3]
                ys = pbuf.positions[1::3]
                zs = pbuf.positions[2::3]
                pos_min = [float(min(xs)), float(min(ys)), float(min(zs))]
                pos_max = [float(max(xs)), float(max(ys)), float(max(zs))]

                bv_pos = append_buffer(pos_bytes, 34962)  # ARRAY_BUFFER
                acc_pos = len(accessors)
                accessors.append(
                    {
                        "bufferView": bv_pos,
                        "componentType": 5126,  # FLOAT
                        "count": vcount,
                        "type": "VEC3",
                        "min": pos_min,
                        "max": pos_max,
                    }
                )

                # Pack normals (FLOAT32 VEC3)
                norm_bytes = struct.pack(f"<{len(pbuf.normals)}f", *pbuf.normals)
                bv_norm = append_buffer(norm_bytes, 34962)
                acc_norm = len(accessors)
                accessors.append(
                    {
                        "bufferView": bv_norm,
                        "componentType": 5126,  # FLOAT
                        "count": vcount,
                        "type": "VEC3",
                    }
                )

                # Pack indices (UNSIGNED_SHORT if <= 65535 else UNSIGNED_INT)
                max_idx = max(pbuf.indices)
                if max_idx <= 65535:
                    idx_bytes = struct.pack(f"<{len(pbuf.indices)}H", *pbuf.indices)
                    comp_type = 5123  # UNSIGNED_SHORT
                else:
                    idx_bytes = struct.pack(f"<{len(pbuf.indices)}I", *pbuf.indices)
                    comp_type = 5125  # UNSIGNED_INT
                bv_idx = append_buffer(idx_bytes, 34963)  # ELEMENT_ARRAY_BUFFER
                acc_idx = len(accessors)
                accessors.append(
                    {
                        "bufferView": bv_idx,
                        "componentType": comp_type,
                        "count": len(pbuf.indices),
                        "type": "SCALAR",
                        "min": [int(min(pbuf.indices))],
                        "max": [int(max_idx)],
                    }
                )

                primitives.append(
                    {
                        "attributes": {
                            "POSITION": acc_pos,
                            "NORMAL": acc_norm,
                        },
                        "indices": acc_idx,
                        "material": self.mat_index[mat_name],
                        "mode": 4,  # TRIANGLES
                    }
                )
            gltf_meshes.append({"name": mb.name, "primitives": primitives})

        # Pad BIN buffer to 4-byte boundary
        bin_pad = (-bin_offset) % 4
        if bin_pad:
            bin_chunks.append(b"\x00" * bin_pad)
            bin_offset += bin_pad
        bin_data = b"".join(bin_chunks)

        gltf_nodes: list[dict[str, Any]] = []
        for n in self.nodes:
            nd: dict[str, Any] = {"name": n.name}
            if n.mesh_index is not None:
                nd["mesh"] = n.mesh_index
            if n.translation is not None:
                nd["translation"] = n.translation
            if n.rotation is not None:
                nd["rotation"] = n.rotation
            if n.scale is not None:
                nd["scale"] = n.scale
            if n.children:
                nd["children"] = n.children
            if n.extras:
                nd["extras"] = n.extras
            gltf_nodes.append(nd)

        gltf_json: dict[str, Any] = {
            "asset": {
                "version": "2.0",
                "generator": "islamic-house-200m procedural glTF 2.0 architectural generator",
                "extras": self.asset_extras,
            },
            "scene": 0,
            "scenes": [{"name": "IslamicHouse_200m2_Scene", "nodes": self.root_nodes}],
            "nodes": gltf_nodes,
            "meshes": gltf_meshes,
            "materials": [m.to_gltf() for m in self.materials],
            "buffers": [{"byteLength": len(bin_data)}],
            "bufferViews": buffer_views,
            "accessors": accessors,
        }

        json_bytes = json.dumps(gltf_json, separators=(",", ":")).encode("utf-8")
        json_pad = (-len(json_bytes)) % 4
        if json_pad:
            json_bytes += b" " * json_pad

        total_length = 12 + 8 + len(json_bytes) + 8 + len(bin_data)
        header = struct.pack("<3I", 0x46546C67, 2, total_length)
        chunk0 = struct.pack("<2I", len(json_bytes), 0x4E4F534A) + json_bytes
        chunk1 = struct.pack("<2I", len(bin_data), 0x004E4942) + bin_data
        return header + chunk0 + chunk1

    def write_glb(self, path: Path) -> int:
        data = self.build_glb_bytes()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return len(data)
