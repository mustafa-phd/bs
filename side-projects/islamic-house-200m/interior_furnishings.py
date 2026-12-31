"""High-precision architectural furniture, Islamic water/garden features, and Work Studio.

All elements use Y-up right-handed meters and strictly obey:
- ZERO mirrors anywhere (no mirror geometry, nodes, or materials).
- Standard human-scale doors only (width 0.85-1.00 m, height 2.10-2.20 m).
- Low-profile floating furniture revealing continuous white floor underneath.
"""

from __future__ import annotations

import math

from gltf_core import GLTFScene, MeshBuilder


def build_standard_door_mesh(
    name: str,
    width: float,
    height: float,
    wall_thickness: float = 0.20,
    axis: str = "x",
) -> MeshBuilder:
    """Build a standard human-scale architectural door centered at local X/Z=0, Y in [0, height].

    axis='x' means door spans along X (wall runs along X, thickness along Z).
    axis='z' means door spans along Z (wall runs along Z, thickness along X).
    """
    if not (0.78 <= width <= 1.02):
        raise ValueError(f"Door '{name}' width {width}m outside human-scale range [0.78, 1.02]")
    if not (2.05 <= height <= 2.22):
        raise ValueError(f"Door '{name}' height {height}m outside human-scale range [2.05, 2.22]")

    mb = MeshBuilder(name)
    hw = width * 0.5
    ft = 0.045  # jamb/head frame thickness
    hd = wall_thickness * 0.5
    leaf_t = 0.044

    def box(s0: float, y0: float, d0: float, s1: float, y1: float, d1: float, mat: str) -> None:
        if axis == "x":
            mb.add_box(s0, y0, d0, s1, y1, d1, mat)
        else:
            mb.add_box(d0, y0, s0, d1, y1, s1, mat)

    # Outer jambs and head frame (walnut wood)
    box(-hw, 0.0, -hd, -hw + ft, height, hd, "walnut_wood")
    box(hw - ft, 0.0, -hd, hw, height, hd, "walnut_wood")
    box(-hw + ft, height - ft, -hd, hw - ft, height, hd, "walnut_wood")

    # Door leaf (recessed cleanly inside frame, 0.01m floor undercut)
    ls0, ls1 = -hw + ft + 0.004, hw - ft - 0.004
    ly0, ly1 = 0.01, height - ft - 0.004
    box(ls0, ly0, -leaf_t * 0.5, ls1, ly1, leaf_t * 0.5, "light_oak")

    # Subtle vertical architectural inlay groove on leaf
    inlay_s = ls1 - 0.14
    box(inlay_s - 0.008, ly0 + 0.08, -leaf_t * 0.5 - 0.004, inlay_s + 0.008, ly1 - 0.08, leaf_t * 0.5 + 0.004, "brushed_brass")

    # Lever handles on both sides at ergonomic height Y=1.02m
    h_s = ls1 - 0.08
    for sign in (-1.0, 1.0):
        d_base = sign * (leaf_t * 0.5)
        d_tip = sign * (leaf_t * 0.5 + 0.055)
        box(h_s - 0.018, 0.99, min(d_base, d_tip), h_s + 0.018, 1.05, max(d_base, d_tip), "brushed_brass")
        box(h_s - 0.11, 1.012, d_tip - 0.012 * sign, h_s + 0.01, 1.032, d_tip, "brushed_brass")

    return mb


def build_safety_lock_door_mesh(
    name: str,
    width: float = 0.90,
    height: float = 2.15,
    wall_thickness: float = 0.20,
    axis: str = "z",
) -> MeshBuilder:
    """Build a reinforced lockable rooftop safety door (standard human-scale 0.90 x 2.15 m).

    Features reinforced charcoal-steel & walnut frame, heavy lock escutcheon plate,
    visible deadbolt/key cylinder, horizontal safety slide-bolt/latch bar, and lever handle.
    """
    if not (0.78 <= width <= 1.02):
        raise ValueError(f"Safety door '{name}' width {width}m outside human-scale range [0.78, 1.02]")
    if not (2.05 <= height <= 2.22):
        raise ValueError(f"Safety door '{name}' height {height}m outside human-scale range [2.05, 2.22]")

    mb = MeshBuilder(name)
    hw = width * 0.5
    ft = 0.055  # reinforced steel frame thickness
    hd = wall_thickness * 0.5
    leaf_t = 0.054

    def box(s0: float, y0: float, d0: float, s1: float, y1: float, d1: float, mat: str) -> None:
        if axis == "x":
            mb.add_box(s0, y0, d0, s1, y1, d1, mat)
        else:
            mb.add_box(d0, y0, s0, d1, y1, s1, mat)

    # Reinforced charcoal-steel outer jambs, head frame, and threshold sill
    box(-hw, 0.0, -hd, -hw + ft, height, hd, "charcoal_metal")
    box(hw - ft, 0.0, -hd, hw, height, hd, "charcoal_metal")
    box(-hw + ft, height - ft, -hd, hw - ft, height, hd, "charcoal_metal")
    box(-hw + ft, 0.0, -hd * 0.6, hw - ft, 0.025, hd * 0.6, "brushed_aluminum")

    # Heavy reinforced steel-clad walnut door leaf
    ls0, ls1 = -hw + ft + 0.004, hw - ft - 0.004
    ly0, ly1 = 0.025, height - ft - 0.004
    box(ls0, ly0, -leaf_t * 0.5, ls1, ly1, leaf_t * 0.5, "walnut_wood")
    # Perimeter steel armor edge bands & horizontal security stiffening ribs
    box(ls0, ly0, -leaf_t * 0.5 - 0.004, ls0 + 0.04, ly1, leaf_t * 0.5 + 0.004, "charcoal_metal")
    box(ls1 - 0.04, ly0, -leaf_t * 0.5 - 0.004, ls1, ly1, leaf_t * 0.5 + 0.004, "charcoal_metal")
    for ry in (0.45, 1.05, 1.65):
        box(ls0 + 0.04, ry - 0.015, -leaf_t * 0.5 - 0.005, ls1 - 0.04, ry + 0.015, leaf_t * 0.5 + 0.005, "charcoal_metal")

    # Heavy lock escutcheon plate + deadbolt/key cylinder + lever handle on both sides
    h_s = ls1 - 0.09
    for sign in (-1.0, 1.0):
        d0 = sign * (leaf_t * 0.5)
        d_esc = sign * (leaf_t * 0.5 + 0.016)
        # Heavy metallic escutcheon backplate (Y = 0.88 .. 1.24)
        box(h_s - 0.042, 0.88, min(d0, d_esc), h_s + 0.042, 1.24, max(d0, d_esc), "charcoal_metal")
        # Visible brass deadbolt cylinder & keyhole boss at Y = 1.16
        d_cyl = sign * (leaf_t * 0.5 + 0.036)
        box(h_s - 0.022, 1.13, min(d_esc, d_cyl), h_s + 0.022, 1.19, max(d_esc, d_cyl), "brushed_brass")
        # Ergonomic heavy-duty lever handle at Y = 1.00
        d_tip = sign * (leaf_t * 0.5 + 0.068)
        box(h_s - 0.018, 0.975, min(d_esc, d_tip), h_s + 0.018, 1.025, max(d_esc, d_tip), "brushed_brass")
        box(h_s - 0.125, 0.99, d_tip - 0.014 * sign, h_s + 0.012, 1.015, d_tip, "brushed_brass")

    # Visible interior/exterior horizontal safety slide-bolt / latch bar at Y = 1.38
    for sign in (-1.0, 1.0):
        d0 = sign * (leaf_t * 0.5)
        d_bar0 = sign * (leaf_t * 0.5 + 0.012)
        d_bar1 = sign * (leaf_t * 0.5 + 0.034)
        # Mounting plate + guide brackets + heavy steel slide-bolt bar engaging the jamb
        box(ls1 - 0.24, 1.33, min(d0, d_bar0), ls1 + 0.03, 1.43, max(d0, d_bar0), "charcoal_metal")
        box(ls1 - 0.22, 1.365, min(d_bar0, d_bar1), ls1 + 0.04, 1.395, max(d_bar0, d_bar1), "brushed_aluminum")
        # Bolt knob
        d_knob = sign * (leaf_t * 0.5 + 0.056)
        box(ls1 - 0.18, 1.355, min(d_bar1, d_knob), ls1 - 0.14, 1.405, max(d_bar1, d_knob), "brushed_brass")

    return mb


def build_shared_tree_mesh(name: str, trunk_h: float, canopy_r: float, palm: bool = False) -> MeshBuilder:
    """Multi-part botanical tree mesh (trunk, branches, layered foliage) centered at local (0,0,0)."""
    mb = MeshBuilder(name)
    if palm:
        # Segmented gently curved palm trunk
        segs = 6
        px, pz = 0.0, 0.0
        for i in range(segs):
            y0 = trunk_h * i / segs
            y1 = trunk_h * (i + 1) / segs
            nx = 0.08 * math.sin((i + 1) * 0.45)
            nz = 0.04 * math.cos((i + 1) * 0.45)
            r0 = 0.11 * (1.0 - 0.35 * i / segs)
            mb.add_tube((px, y0, pz), (nx, y1, nz), r0, 7, "tree_bark")
            px, pz = nx, nz
        # Arching palm fronds (8 fronds)
        for i in range(8):
            ang = 2.0 * math.pi * i / 8.0
            ca, sa = math.cos(ang), math.sin(ang)
            mid = (px + ca * canopy_r * 0.55, trunk_h + 0.28, pz + sa * canopy_r * 0.55)
            tip = (px + ca * canopy_r, trunk_h - 0.08, pz + sa * canopy_r)
            mb.add_tube((px, trunk_h, pz), mid, 0.025, 5, "foliage_deep")
            mb.add_tube(mid, tip, 0.018, 5, "foliage_bright")
            mb.add_ellipsoid(mid[0], mid[1], mid[2], canopy_r * 0.28, 0.09, canopy_r * 0.28, "foliage_bright", 3, 6)
            mb.add_ellipsoid(tip[0], tip[1] + 0.04, tip[2], canopy_r * 0.20, 0.07, canopy_r * 0.20, "foliage_deep", 3, 6)
    else:
        # Olive / citrus architectural courtyard tree
        mb.add_cylinder(0.0, 0.0, 0.0, 0.09, 0.065, trunk_h * 0.65, 8, "tree_bark")
        fork_y = trunk_h * 0.62
        branches = [
            (0.26, trunk_h * 0.96, 0.16),
            (-0.24, trunk_h * 0.98, 0.18),
            (0.06, trunk_h * 1.02, -0.26),
            (-0.18, trunk_h * 0.92, -0.18),
        ]
        for bx, by, bz in branches:
            mb.add_tube((0.0, fork_y, 0.0), (bx, by, bz), 0.032, 6, "tree_bark")
            mb.add_ellipsoid(bx, by + 0.12, bz, canopy_r * 0.58, canopy_r * 0.42, canopy_r * 0.58, "foliage_deep", 4, 7)
        mb.add_ellipsoid(0.0, trunk_h + 0.20, 0.0, canopy_r * 0.68, canopy_r * 0.48, canopy_r * 0.68, "foliage_bright", 4, 8)
    return mb


def build_shared_shrub_mesh(name: str, radius: float, with_flowers: bool = False) -> MeshBuilder:
    """Multi-lobe ornamental shrub mesh centered at local (0,0,0)."""
    mb = MeshBuilder(name)
    mb.add_ellipsoid(0.0, radius * 0.65, 0.0, radius, radius * 0.68, radius, "foliage_deep", 4, 7)
    mb.add_ellipsoid(radius * 0.45, radius * 0.52, radius * 0.25, radius * 0.62, radius * 0.48, radius * 0.62, "foliage_bright", 3, 6)
    mb.add_ellipsoid(-radius * 0.42, radius * 0.48, -radius * 0.28, radius * 0.58, radius * 0.45, radius * 0.58, "foliage_bright", 3, 6)
    if with_flowers:
        for i in range(5):
            ang = 2.0 * math.pi * i / 5.0
            fx = math.cos(ang) * radius * 0.62
            fz = math.sin(ang) * radius * 0.62
            mb.add_ellipsoid(fx, radius * 0.92, fz, radius * 0.18, radius * 0.14, radius * 0.18, "flower_blossom", 3, 5)
    return mb


def build_shared_dining_chair_mesh(name: str) -> MeshBuilder:
    """Minimalist floating-profile walnut & linen dining chair centered at (0,0,0), facing +Z."""
    mb = MeshBuilder(name)
    # 4 slim tapered legs
    for sx in (-0.20, 0.20):
        for sz in (-0.20, 0.20):
            mb.add_cylinder(sx, 0.0, sz, 0.014, 0.018, 0.45, 6, "walnut_wood")
    # Seat cushion
    mb.add_box(-0.22, 0.43, -0.22, 0.22, 0.49, 0.22, "linen_cream")
    # Backrest uprights + curved slatted panel
    mb.add_box(-0.21, 0.45, -0.22, -0.18, 0.84, -0.19, "walnut_wood")
    mb.add_box(0.18, 0.45, -0.22, 0.21, 0.84, -0.19, "walnut_wood")
    mb.add_box(-0.21, 0.64, -0.22, 0.21, 0.82, -0.18, "walnut_wood")
    return mb


def build_shared_lantern_mesh(name: str, height: float = 0.68) -> MeshBuilder:
    """Warm architectural Islamic geometric bollard lantern centered at (0,0,0)."""
    mb = MeshBuilder(name)
    mb.add_box(-0.09, 0.0, -0.09, 0.09, 0.08, 0.09, "charcoal_metal")
    mb.add_box(-0.065, 0.08, -0.065, 0.065, height - 0.16, 0.065, "charcoal_metal")
    # Glowing lantern core + 4 corner mullions
    mb.add_box(-0.048, height - 0.16, -0.048, 0.048, height - 0.04, 0.048, "warm_led_glow")
    for sx in (-0.062, 0.048):
        for sz in (-0.062, 0.048):
            mb.add_box(sx, height - 0.16, sz, sx + 0.014, height - 0.03, sz + 0.014, "charcoal_metal")
    mb.add_box(-0.085, height - 0.04, -0.085, 0.085, height, 0.085, "brushed_brass")
    return mb


def build_octagonal_fountain(mb: MeshBuilder, cx: float, y0: float, cz: float) -> None:
    """Small authentic octagonal Islamic courtyard fountain with tiered basin and water jet."""
    # Stepped octagonal travertine plinth
    mb.add_cylinder(cx, y0, cz, 0.96, 0.94, 0.12, 8, "travertine_stone")
    # Hollow octagonal basin rim
    mb.add_octagonal_ring(cx, y0 + 0.12, cz, 0.72, 0.88, 0.34, "travertine_stone")
    # Turquoise ceramic tiled basin floor
    mb.add_cylinder(cx, y0 + 0.12, cz, 0.73, 0.73, 0.06, 8, "ceramic_turquoise")
    # Translucent water surface inside basin
    mb.add_cylinder(cx, y0 + 0.38, cz, 0.72, 0.72, 0.03, 8, "flowing_water")
    # Central sculpted pedestal & upper water bowl
    mb.add_cylinder(cx, y0 + 0.18, cz, 0.16, 0.11, 0.44, 8, "travertine_stone")
    mb.add_octagonal_ring(cx, y0 + 0.62, cz, 0.22, 0.32, 0.12, "travertine_stone")
    mb.add_cylinder(cx, y0 + 0.62, cz, 0.24, 0.24, 0.04, 8, "ceramic_turquoise")
    mb.add_cylinder(cx, y0 + 0.70, cz, 0.23, 0.23, 0.02, 8, "flowing_water")
    # Brass finial spout + vertical flowing water jet + gentle water veil
    mb.add_cylinder(cx, y0 + 0.66, cz, 0.035, 0.02, 0.18, 8, "brushed_brass")
    mb.add_cylinder(cx, y0 + 0.84, cz, 0.018, 0.008, 0.32, 8, "flowing_water")
    mb.add_cylinder(cx, y0 + 0.41, cz, 0.26, 0.20, 0.29, 8, "flowing_water", cap_bottom=False, cap_top=False)


def build_badgir_wall_waterfall(
    mb: MeshBuilder,
    x_wall: float,
    z_min: float,
    z_max: float,
    y_floor: float,
) -> None:
    """Sculpted stepped stone/ceramic waterfall cascade inside the Badgir shaft wall + catch basin.

    Mounted against the East interior wall of the Badgir shaft (at x_wall), flowing West into catch basin
    and connected via a narrow salsabil rill to the courtyard octagonal fountain.
    """
    zc = (z_min + z_max) * 0.5
    cascade_half_w = 0.68
    z0, z1 = zc - cascade_half_w, zc + cascade_half_w

    # Carved turquoise ceramic recessed waterfall backplate
    mb.add_box(x_wall - 0.10, y_floor + 0.24, z0 - 0.08, x_wall, y_floor + 2.82, z1 + 0.08, "ceramic_turquoise")
    # Travertine side pilasters framing the waterfall niche
    mb.add_box(x_wall - 0.24, y_floor + 0.24, z0 - 0.16, x_wall, y_floor + 2.88, z0 - 0.06, "travertine_stone")
    mb.add_box(x_wall - 0.24, y_floor + 0.24, z1 + 0.06, x_wall, y_floor + 2.88, z1 + 0.16, "travertine_stone")
    # Top water weir / spillway spout header
    mb.add_box(x_wall - 0.30, y_floor + 2.74, z0 - 0.14, x_wall, y_floor + 2.90, z1 + 0.14, "travertine_stone")
    mb.add_box(x_wall - 0.32, y_floor + 2.72, z0 + 0.04, x_wall - 0.10, y_floor + 2.76, z1 - 0.04, "brushed_brass")

    # 9 sculpted stepped salsabil cascade ledges + flowing translucent water curtains
    num_steps = 9
    y_top = y_floor + 2.70
    y_bot = y_floor + 0.32
    step_h = (y_top - y_bot) / num_steps
    for i in range(num_steps):
        sy1 = y_top - i * step_h
        sy0 = sy1 - step_h
        # Progressive projection downward for organic stepped waterfall geometry
        proj = 0.16 + 0.024 * i
        mb.add_box(x_wall - proj, sy1 - 0.055, z0, x_wall - 0.08, sy1, z1, "travertine_stone")
        # Rippled chevron stone ridges along each ledge
        for r in range(4):
            rz = z0 + 0.14 + r * ((z1 - z0 - 0.28) / 3.0)
            mb.add_box(x_wall - proj - 0.02, sy1 - 0.04, rz - 0.04, x_wall - proj, sy1 + 0.01, rz + 0.04, "ceramic_turquoise")
        # Translucent flowing water sheet spilling over ledge down to next step
        mb.add_box(x_wall - proj - 0.032, sy0, z0 + 0.04, x_wall - proj - 0.008, sy1 + 0.015, z1 - 0.04, "flowing_water")

    # Catch basin at base of Badgir shaft
    basin_x0 = x_wall - 0.92
    mb.add_box(basin_x0, y_floor, z0 - 0.18, x_wall, y_floor + 0.08, z1 + 0.18, "ceramic_turquoise")
    # Basin walls (South, North, West lip)
    mb.add_box(basin_x0, y_floor, z0 - 0.18, x_wall, y_floor + 0.30, z0 - 0.06, "travertine_stone")
    mb.add_box(basin_x0, y_floor, z1 + 0.06, x_wall, y_floor + 0.30, z1 + 0.18, "travertine_stone")
    mb.add_box(basin_x0, y_floor, z0 - 0.06, basin_x0 + 0.12, y_floor + 0.30, zc - 0.14, "travertine_stone")
    mb.add_box(basin_x0, y_floor, zc + 0.14, basin_x0 + 0.12, y_floor + 0.30, z1 + 0.06, "travertine_stone")
    # Translucent water surface in catch basin
    mb.add_box(basin_x0 + 0.10, y_floor + 0.22, z0 - 0.06, x_wall - 0.06, y_floor + 0.26, z1 + 0.06, "flowing_water")

    # Warm recessed LED uplight bar grazing the waterfall cascade
    mb.add_box(x_wall - 0.38, y_floor + 0.27, z0 + 0.06, x_wall - 0.33, y_floor + 0.30, z1 - 0.06, "warm_led_glow")


def build_salsabil_rill(mb: MeshBuilder, x_fountain_edge: float, x_basin: float, z_center: float, y_floor: float) -> None:
    """Narrow stone-lined water rill (salsabil) linking the Badgir waterfall basin to the courtyard fountain."""
    mb.add_box(x_fountain_edge, y_floor, z_center - 0.18, x_basin, y_floor + 0.08, z_center - 0.11, "travertine_stone")
    mb.add_box(x_fountain_edge, y_floor, z_center + 0.11, x_basin, y_floor + 0.08, z_center + 0.18, "travertine_stone")
    mb.add_box(x_fountain_edge, y_floor, z_center - 0.11, x_basin, y_floor + 0.02, z_center + 0.11, "ceramic_turquoise")
    mb.add_box(x_fountain_edge, y_floor + 0.03, z_center - 0.10, x_basin, y_floor + 0.065, z_center + 0.10, "flowing_water")


def build_bathroom_fixtures(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y_floor: float,
    with_tub: bool = False,
) -> None:
    """Build mirror-free architectural bathroom (floating vanity, backlit stone niche, toilet, shower, optional tub).

    STRICTLY ZERO MIRRORS: uses a recessed backlit travertine & turquoise geometric niche above the vanity.
    """
    # Wall-hung floating vanity along West wall (x0) showing continuous white floor underneath (Y=0.32..0.82)
    vz0 = z0 + 0.25
    vz1 = min(z0 + 1.55, z1 - 0.25)
    vanity_len = vz1 - vz0
    mb.add_box(x0, y_floor + 0.34, vz0, x0 + 0.48, y_floor + 0.78, vz1, "light_oak")
    mb.add_box(x0, y_floor + 0.78, vz0 - 0.01, x0 + 0.50, y_floor + 0.82, vz1 + 0.01, "marble_white")
    # Vessel basin(s) + brass faucet(s)
    num_sinks = 2 if vanity_len >= 1.20 else 1
    for i in range(num_sinks):
        sz = vz0 + vanity_len * (i + 0.5) / num_sinks
        mb.add_cylinder(x0 + 0.28, y_floor + 0.82, sz, 0.17, 0.19, 0.13, 12, "ceramic_white")
        mb.add_cylinder(x0 + 0.10, y_floor + 0.82, sz, 0.016, 0.014, 0.22, 8, "brushed_brass")
        mb.add_tube((x0 + 0.10, y_floor + 1.02, sz), (x0 + 0.24, y_floor + 1.00, sz), 0.012, 6, "brushed_brass")

    # Recessed backlit stone architectural niche above vanity (EXPLICITLY NO MIRROR!)
    mb.add_box(x0, y_floor + 1.22, vz0 + 0.06, x0 + 0.05, y_floor + 1.98, vz1 - 0.06, "travertine_stone")
    mb.add_box(x0 + 0.01, y_floor + 1.26, vz0 + 0.10, x0 + 0.06, y_floor + 1.94, vz1 - 0.10, "ceramic_turquoise")
    mb.add_box(x0 + 0.02, y_floor + 1.92, vz0 + 0.12, x0 + 0.06, y_floor + 1.95, vz1 - 0.12, "warm_led_glow")

    # Wall-hung ceramic toilet along North wall (z1)
    tx = (x0 + x1) * 0.52
    mb.add_box(tx - 0.22, y_floor + 0.30, z1 - 0.14, tx + 0.22, y_floor + 0.96, z1, "white_cabinet")
    mb.add_box(tx - 0.18, y_floor + 0.34, z1 - 0.58, tx + 0.18, y_floor + 0.44, z1 - 0.14, "ceramic_white")
    mb.add_cylinder(tx, y_floor + 0.24, z1 - 0.40, 0.15, 0.18, 0.18, 10, "ceramic_white")

    # Walk-in shower on East side (x1) with clear glass screen & brass rain showerhead
    sx0 = max(x1 - 0.95, x0 + 0.95)
    mb.add_box(sx0, y_floor, z0 + 0.05, x1, y_floor + 0.04, z0 + 1.05, "travertine_stone")
    mb.add_box(sx0, y_floor + 0.04, z0 + 1.03, x1 - 0.04, y_floor + 2.15, z0 + 1.05, "clear_glass")
    mb.add_cylinder(x1 - 0.35, y_floor + 2.22, z0 + 0.52, 0.12, 0.12, 0.025, 12, "brushed_brass")
    mb.add_tube((x1, y_floor + 2.24, z0 + 0.52), (x1 - 0.35, y_floor + 2.24, z0 + 0.52), 0.014, 6, "brushed_brass")

    if with_tub and (z1 - z0) >= 3.2:
        # Freestanding sculptural soaking tub
        tub_z0 = z0 + 1.70
        tub_z1 = z0 + 3.30
        mb.add_box(x1 - 0.88, y_floor, tub_z0, x1 - 0.12, y_floor + 0.56, tub_z1, "ceramic_white")
        mb.add_box(x1 - 0.80, y_floor + 0.54, tub_z0 + 0.08, x1 - 0.20, y_floor + 0.57, tub_z1 - 0.08, "flowing_water")
        mb.add_cylinder(x1 - 0.14, y_floor, (tub_z0 + tub_z1) * 0.5, 0.022, 0.018, 0.72, 8, "brushed_brass")


def build_wc_fixture(
    mb: MeshBuilder,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    y_floor: float,
) -> None:
    """Build a dedicated mirror-free WC/toilet enclosure interior (wall-hung toilet + flush cistern + niche)."""
    cx = (x0 + x1) * 0.5
    # Concealed flush cistern box + dual-flush brass plate along West wall (x0)
    mb.add_box(x0, y_floor + 0.24, z0 + 0.25, x0 + 0.16, y_floor + 1.04, z1 - 0.25, "white_cabinet")
    mb.add_box(x0 + 0.16, y_floor + 0.84, (z0 + z1) * 0.5 - 0.10, x0 + 0.175, y_floor + 0.96, (z0 + z1) * 0.5 + 0.10, "brushed_brass")
    # Wall-hung ceramic toilet bowl
    zc = (z0 + z1) * 0.5
    mb.add_box(x0 + 0.16, y_floor + 0.34, zc - 0.18, x0 + 0.62, y_floor + 0.44, zc + 0.18, "ceramic_white")
    mb.add_cylinder(x0 + 0.42, y_floor + 0.24, zc, 0.15, 0.18, 0.18, 10, "ceramic_white")
    # Brass hand-bidet sprayer (shattaf) & holder
    mb.add_cylinder(x0 + 0.18, y_floor + 0.52, zc + 0.32, 0.016, 0.016, 0.14, 6, "brushed_brass")
    # Subtle backlit travertine accent niche above cistern (STRICTLY NO MIRROR!)
    mb.add_box(x0, y_floor + 1.24, zc - 0.28, x0 + 0.05, y_floor + 1.80, zc + 0.28, "travertine_stone")
    mb.add_box(x0 + 0.02, y_floor + 1.75, zc - 0.24, x0 + 0.06, y_floor + 1.78, zc + 0.24, "warm_led_glow")
    # Small travertine floor threshold tile
    mb.add_box(cx - 0.35, y_floor + 0.002, zc - 0.35, cx + 0.35, y_floor + 0.012, zc + 0.35, "travertine_stone")


def build_washbasin_station(
    mb: MeshBuilder,
    x_wall: float,
    z0: float,
    z1: float,
    y_floor: float,
    outdoor_stone: bool = False,
) -> None:
    """Build a dedicated mirror-free washbasin/handwash station (internal or external).

    STRICTLY ZERO MIRRORS: uses a backlit travertine & turquoise carved niche above the basin.
    """
    zc = (z0 + z1) * 0.5
    counter_mat = "travertine_stone" if outdoor_stone else "light_oak"
    top_mat = "travertine_stone" if outdoor_stone else "marble_white"

    # Floating vanity/stone counter against West wall (x_wall)
    mb.add_box(x_wall, y_floor + 0.38, z0 + 0.06, x_wall + 0.48, y_floor + 0.78, z1 - 0.06, counter_mat)
    mb.add_box(x_wall, y_floor + 0.78, z0 + 0.04, x_wall + 0.52, y_floor + 0.83, z1 - 0.04, top_mat)
    # Ceramic vessel basin + brushed brass gooseneck faucet
    mb.add_cylinder(x_wall + 0.28, y_floor + 0.83, zc, 0.17, 0.20, 0.14, 12, "ceramic_white")
    mb.add_cylinder(x_wall + 0.10, y_floor + 0.83, zc, 0.016, 0.014, 0.24, 8, "brushed_brass")
    mb.add_tube((x_wall + 0.10, y_floor + 1.05, zc), (x_wall + 0.24, y_floor + 1.02, zc), 0.012, 6, "brushed_brass")
    # Recessed backlit stone & turquoise ceramic decorative niche above sink (NO MIRROR!)
    mb.add_box(x_wall, y_floor + 1.20, z0 + 0.12, x_wall + 0.05, y_floor + 1.96, z1 - 0.12, "travertine_stone")
    mb.add_box(x_wall + 0.01, y_floor + 1.24, z0 + 0.16, x_wall + 0.06, y_floor + 1.92, z1 - 0.16, "ceramic_turquoise")
    mb.add_box(x_wall + 0.02, y_floor + 1.89, z0 + 0.18, x_wall + 0.06, y_floor + 1.93, z1 - 0.18, "warm_led_glow")


def build_floating_staircase(mb: MeshBuilder, x_wall: float, z_start: float, y_bottom: float, y_top: float) -> None:
    """Cantilevered floating open-riser staircase anchored into the West structural wall."""
    steps = 17
    rise = (y_top - y_bottom) / steps
    run = 0.275
    tread_w = 1.15
    tread_t = 0.068
    for i in range(steps):
        ty = y_bottom + (i + 1) * rise
        tz0 = z_start + i * run
        tz1 = tz0 + run + 0.03
        # Floating light-oak tread cantilevered directly from wall (no risers, no heavy stringer)
        mb.add_box(x_wall, ty - tread_t, tz0, x_wall + tread_w, ty, tz1, "light_oak")
        # Subtle recessed warm LED strip under every 2nd tread for floating optical illusion
        if i % 2 == 0:
            mb.add_box(x_wall + 0.08, ty - tread_t - 0.012, tz0 + 0.04, x_wall + tread_w - 0.08, ty - tread_t, tz0 + 0.06, "warm_led_glow")

    # Minimalist clear glass balustrade & slim brushed brass handrail on inner side
    gx = x_wall + tread_w - 0.02
    z_end = z_start + steps * run
    p_bot = (gx, y_bottom + 0.96, z_start)
    p_top = (gx, y_top + 0.96, z_end)
    mb.add_tube(p_bot, p_top, 0.022, 8, "brushed_brass")
    for i in range(0, steps + 1, 3):
        py = y_bottom + i * rise
        pz = z_start + i * run
        mb.add_cylinder(gx, py, pz, 0.012, 0.012, 0.96, 6, "brushed_brass")
    # Sloped glass panel along the balustrade
    mb.add_quad(
        (gx, y_bottom + 0.12, z_start),
        (gx, y_top + 0.12, z_end),
        (gx, y_top + 0.94, z_end),
        (gx, y_bottom + 0.94, z_start),
        "clear_glass",
    )


def build_work_studio(
    scene: GLTFScene,
    parent_node: int,
    y_floor: float,
) -> None:
    """Build the First-Floor Dedicated Work / Studio Room (X: 4.90..9.80, Z: 15.20..19.80).

    Includes:
    1. Recessed full-height library / bookshelves with individually modeled books, binders & architectural scale models.
    2. High-precision computer workstation (wide ergonomic desk, dual/ultrawide thin-bezel monitors on articulated mount,
       detailed PC tower with glass side panel & internal motherboard/GPU/CPU cooler/RAM/fans, mechanical keyboard with
       sculpted keycap clusters, mouse + desk pad, studio monitor speakers, architectural desk lamp, pen display tablet,
       ergonomic mesh chair).
    3. CoreXY enclosed 3D printer on dedicated fabrication bench (aluminum extrusion frame, linear rails, gantry,
       extruder head, heated build plate with in-progress miniature architectural print, spool holder + filament spool,
       control screen, filament rack, precision tools).
    """
    studio_root = scene.add_node("FF_Work_Studio", parent=parent_node)

    # ------------------------------------------------------------------
    # 1. RECESSED LIBRARY / BOOKSHELVES (flush into East wall X = 9.36..9.80, Z = 15.50..19.40)
    # ------------------------------------------------------------------
    lib_mb = MeshBuilder("Studio_Recessed_Library_Mesh")
    x_back = 9.78
    x_front = 9.36
    z0_lib, z1_lib = 15.50, 19.40
    # Flush walnut casing + back panel
    lib_mb.add_box(x_back - 0.03, y_floor, z0_lib, x_back, y_floor + 3.05, z1_lib, "walnut_wood")
    lib_mb.add_box(x_front, y_floor, z0_lib, x_back, y_floor + 3.05, z0_lib + 0.04, "walnut_wood")
    lib_mb.add_box(x_front, y_floor, z1_lib - 0.04, x_back, y_floor + 3.05, z1_lib, "walnut_wood")
    # Vertical bay dividers (4 bays)
    bay_count = 4
    bay_len = (z1_lib - z0_lib - 0.08) / bay_count
    for b in range(1, bay_count):
        bz = z0_lib + 0.04 + b * bay_len
        lib_mb.add_box(x_front, y_floor, bz - 0.015, x_back, y_floor + 3.05, bz + 0.015, "walnut_wood")
    # 6 horizontal shelves with subtle warm recessed LED shelf-underlighting
    shelf_ys = [y_floor + 0.42, y_floor + 0.90, y_floor + 1.38, y_floor + 1.86, y_floor + 2.34, y_floor + 2.82]
    for sy in shelf_ys:
        lib_mb.add_box(x_front, sy - 0.03, z0_lib + 0.04, x_back, sy, z1_lib - 0.04, "walnut_wood")
        lib_mb.add_box(x_front + 0.04, sy - 0.038, z0_lib + 0.08, x_front + 0.06, sy - 0.03, z1_lib - 0.08, "warm_led_glow")

    # Lower flush concealed cabinet doors on bottom tier (y_floor .. y_floor+0.39)
    lib_mb.add_box(x_front, y_floor + 0.02, z0_lib + 0.05, x_front + 0.03, y_floor + 0.38, z1_lib - 0.05, "light_oak")

    # Populate shelves with individually modeled multi-height/color books, binders, and scale models
    book_mats = ["navy_accent", "terracotta_accent", "sage_fabric", "linen_cream", "walnut_wood", "matte_graphite"]
    for b in range(bay_count):
        bz0 = z0_lib + 0.06 + b * bay_len
        bz1 = bz0 + bay_len - 0.06
        for s_idx, sy in enumerate(shelf_ys[:-1]):
            if b == 1 and s_idx == 2:
                # Architectural scale model: miniature Islamic dome pavilion on walnut plinth
                mz = (bz0 + bz1) * 0.5
                lib_mb.add_box(x_front + 0.06, sy, mz - 0.24, x_back - 0.06, sy + 0.03, mz + 0.24, "travertine_stone")
                lib_mb.add_box(x_front + 0.11, sy + 0.03, mz - 0.16, x_back - 0.11, sy + 0.20, mz + 0.16, "white_cabinet")
                lib_mb.add_ellipsoid((x_front + x_back) * 0.5, sy + 0.22, mz, 0.11, 0.12, 0.11, "brushed_brass", 4, 8)
                continue
            if b == 2 and s_idx == 2:
                # Architectural scale model: miniature Badgir windcatcher tower
                mz = (bz0 + bz1) * 0.5
                lib_mb.add_box(x_front + 0.08, sy, mz - 0.18, x_back - 0.08, sy + 0.03, mz + 0.18, "travertine_stone")
                lib_mb.add_box(x_front + 0.14, sy + 0.03, mz - 0.09, x_back - 0.14, sy + 0.34, mz + 0.09, "sandstone_masonry")
                lib_mb.add_box(x_front + 0.12, sy + 0.34, mz - 0.11, x_back - 0.12, sy + 0.37, mz + 0.11, "walnut_wood")
                continue
            # Row of individually varied books + thick architectural binders
            cz = bz0 + 0.03
            book_i = 0
            while cz < bz1 - 0.10:
                seed = (b * 17 + s_idx * 31 + book_i * 7) % 13
                thick = 0.024 + (seed % 4) * 0.010
                bh = 0.22 + (seed % 5) * 0.032
                bd = 0.20 + (seed % 3) * 0.03
                mat = book_mats[(b + s_idx + book_i) % len(book_mats)]
                if cz + thick > bz1 - 0.03:
                    break
                lib_mb.add_box(x_back - 0.05 - bd, sy, cz, x_back - 0.05, sy + bh, cz + thick, mat)
                cz += thick + 0.005
                book_i += 1
                if book_i % 9 == 0:
                    # Leave breathing space & brass bookend
                    lib_mb.add_box(x_back - 0.22, sy, cz, x_back - 0.08, sy + 0.16, cz + 0.015, "brushed_brass")
                    cz += 0.10

    scene.add_mesh_node("Studio_Recessed_Library", lib_mb, parent=studio_root)

    # ------------------------------------------------------------------
    # 2. HIGH-PRECISION COMPUTER WORKSTATION (X: 5.50..7.85, Z: 18.45..19.35)
    # ------------------------------------------------------------------
    pc_mb = MeshBuilder("Studio_Computer_Workstation_Mesh")
    dx0, dx1 = 5.55, 7.85
    dz0, dz1 = 18.45, 19.35
    desk_y = y_floor + 0.75
    desk_cx = (dx0 + dx1) * 0.5

    # Wide ergonomic desk: sculpted walnut top, steel frame legs, under-desk cable tray
    pc_mb.add_box(dx0, desk_y - 0.038, dz0, dx1, desk_y, dz1, "walnut_wood")
    for lx in (dx0 + 0.08, dx1 - 0.14):
        pc_mb.add_box(lx, y_floor, dz0 + 0.08, lx + 0.06, desk_y - 0.038, dz0 + 0.14, "charcoal_metal")
        pc_mb.add_box(lx, y_floor, dz1 - 0.14, lx + 0.06, desk_y - 0.038, dz1 - 0.08, "charcoal_metal")
        pc_mb.add_box(lx, y_floor, dz0 + 0.08, lx + 0.06, y_floor + 0.04, dz1 - 0.08, "charcoal_metal")
    pc_mb.add_box(dx0 + 0.16, desk_y - 0.14, dz1 - 0.18, dx1 - 0.16, desk_y - 0.06, dz1 - 0.08, "charcoal_metal")

    # Wide matte graphite desk pad
    pc_mb.add_box(desk_cx - 0.52, desk_y, dz0 + 0.08, desk_cx + 0.42, desk_y + 0.005, dz0 + 0.48, "matte_graphite")

    # Articulated dual-arm monitor mount clamped to rear desk edge
    mount_x, mount_z = desk_cx - 0.05, dz1 - 0.07
    pc_mb.add_box(mount_x - 0.05, desk_y - 0.04, mount_z - 0.04, mount_x + 0.05, desk_y + 0.03, mount_z + 0.06, "charcoal_metal")
    pc_mb.add_cylinder(mount_x, desk_y, mount_z, 0.022, 0.022, 0.44, 8, "charcoal_metal")
    # Primary 34" ultrawide thin-bezel monitor (0.82m x 0.37m)
    uw_x = desk_cx - 0.06
    uw_y = desk_y + 0.36
    uw_z = dz1 - 0.24
    pc_mb.add_tube((mount_x, desk_y + 0.34, mount_z), (uw_x, uw_y, uw_z + 0.03), 0.016, 6, "charcoal_metal")
    pc_mb.add_box(uw_x - 0.41, uw_y - 0.185, uw_z, uw_x + 0.41, uw_y + 0.185, uw_z + 0.024, "charcoal_metal")
    pc_mb.add_box(uw_x - 0.398, uw_y - 0.172, uw_z - 0.003, uw_x + 0.398, uw_y + 0.172, uw_z + 0.002, "screen_display")
    # Secondary vertical 27" portrait code/CAD monitor angled slightly on left
    sec_x = uw_x - 0.62
    sec_y = desk_y + 0.42
    sec_z = uw_z - 0.08
    pc_mb.add_tube((mount_x, desk_y + 0.36, mount_z), (sec_x, sec_y, sec_z + 0.03), 0.015, 6, "charcoal_metal")
    pc_mb.add_oriented_box(sec_x, sec_y, sec_z, 0.35, 0.58, 0.024, 0.28, "charcoal_metal")
    pc_mb.add_oriented_box(sec_x + 0.004, sec_y, sec_z - 0.012, 0.33, 0.56, 0.004, 0.28, "screen_display")

    # Detailed Architectural PC Tower on right side of desk with tempered glass panel & internal hardware
    pc_x0, pc_x1 = dx1 - 0.30, dx1 - 0.06
    pc_z0, pc_z1 = dz0 + 0.28, dz1 - 0.10
    pc_y0, pc_y1 = desk_y + 0.015, desk_y + 0.495
    # Rubber feet
    for fx in (pc_x0 + 0.03, pc_x1 - 0.03):
        for fz in (pc_z0 + 0.04, pc_z1 - 0.04):
            pc_mb.add_cylinder(fx, desk_y, fz, 0.016, 0.016, 0.015, 6, "matte_graphite")
    # Chassis shell (top, bottom, right metal side, rear, front mesh bezel)
    pc_mb.add_box(pc_x0, pc_y0, pc_z0, pc_x1, pc_y0 + 0.018, pc_z1, "charcoal_metal")
    pc_mb.add_box(pc_x0, pc_y1 - 0.018, pc_z0, pc_x1, pc_y1, pc_z1, "charcoal_metal")
    pc_mb.add_box(pc_x1 - 0.018, pc_y0, pc_z0, pc_x1, pc_y1, pc_z1, "charcoal_metal")
    pc_mb.add_box(pc_x0, pc_y0, pc_z1 - 0.018, pc_x1, pc_y1, pc_z1, "charcoal_metal")
    pc_mb.add_box(pc_x0, pc_y0, pc_z0, pc_x1, pc_y1, pc_z0 + 0.022, "matte_graphite")
    # Tempered glass left side panel (facing workstation user so internals are visible!)
    pc_mb.add_box(pc_x0, pc_y0 + 0.02, pc_z0 + 0.025, pc_x0 + 0.008, pc_y1 - 0.02, pc_z1 - 0.02, "clear_glass")
    # Internal PC components:
    # PSU shroud
    pc_mb.add_box(pc_x0 + 0.015, pc_y0 + 0.018, pc_z0 + 0.025, pc_x1 - 0.02, pc_y0 + 0.11, pc_z1 - 0.02, "matte_graphite")
    # ATX Motherboard
    pc_mb.add_box(pc_x1 - 0.042, pc_y0 + 0.12, pc_z0 + 0.12, pc_x1 - 0.022, pc_y1 - 0.04, pc_z1 - 0.03, "pcb_dark")
    # CPU cooler tower + copper/aluminum heatsink fins
    pc_mb.add_box(pc_x0 + 0.07, pc_y0 + 0.30, pc_z1 - 0.22, pc_x1 - 0.045, pc_y0 + 0.41, pc_z1 - 0.12, "brushed_aluminum")
    # 4 RAM sticks
    for r in range(4):
        rz = pc_z1 - 0.26 - r * 0.014
        pc_mb.add_box(pc_x1 - 0.08, pc_y0 + 0.29, rz, pc_x1 - 0.044, pc_y0 + 0.40, rz + 0.007, "brushed_brass")
    # Dual-fan Workstation GPU with heatsink, backplate & subtle cyan accent strip
    pc_mb.add_box(pc_x0 + 0.045, pc_y0 + 0.18, pc_z0 + 0.10, pc_x1 - 0.044, pc_y0 + 0.235, pc_z1 - 0.03, "charcoal_metal")
    pc_mb.add_box(pc_x0 + 0.040, pc_y0 + 0.20, pc_z0 + 0.11, pc_x0 + 0.048, pc_y0 + 0.215, pc_z1 - 0.05, "tech_accent_glow")
    # 3 front intake fans with glowing rings
    for fi in range(3):
        fy = pc_y0 + 0.09 + fi * 0.13
        pc_mb.add_box(pc_x0 + 0.03, fy - 0.05, pc_z0 + 0.024, pc_x1 - 0.03, fy + 0.05, pc_z0 + 0.050, "matte_graphite")
        pc_mb.add_box(pc_x0 + 0.04, fy - 0.04, pc_z0 + 0.018, pc_x1 - 0.04, fy + 0.04, pc_z0 + 0.026, "tech_accent_glow")

    # Mechanical Keyboard with sculpted keycap clusters
    kb_x0, kb_x1 = desk_cx - 0.34, desk_cx + 0.10
    kb_z0, kb_z1 = dz0 + 0.14, dz0 + 0.30
    pc_mb.add_box(kb_x0, desk_y + 0.005, kb_z0, kb_x1, desk_y + 0.024, kb_z1, "charcoal_metal")
    # Function row, main alpha cluster, arrow cluster, numpad
    pc_mb.add_box(kb_x0 + 0.012, desk_y + 0.024, kb_z1 - 0.028, kb_x1 - 0.012, desk_y + 0.034, kb_z1 - 0.010, "matte_graphite")
    for row in range(4):
        rz0 = kb_z0 + 0.012 + row * 0.028
        pc_mb.add_box(kb_x0 + 0.012, desk_y + 0.024, rz0, kb_x0 + 0.29, desk_y + 0.035, rz0 + 0.021, "linen_cream")
        pc_mb.add_box(kb_x0 + 0.35, desk_y + 0.024, rz0, kb_x1 - 0.012, desk_y + 0.035, rz0 + 0.021, "matte_graphite")
    # Ergonomic mouse
    pc_mb.add_ellipsoid(desk_cx + 0.24, desk_y + 0.022, dz0 + 0.22, 0.036, 0.020, 0.058, "matte_graphite", 4, 7)

    # Pen display / drawing tablet on angled stand to left of keyboard
    tab_x, tab_z = desk_cx - 0.56, dz0 + 0.26
    pc_mb.add_oriented_box(tab_x, desk_y + 0.035, tab_z, 0.32, 0.016, 0.21, -0.18, "charcoal_metal")
    pc_mb.add_oriented_box(tab_x, desk_y + 0.044, tab_z, 0.29, 0.004, 0.18, -0.18, "screen_display")
    pc_mb.add_tube((tab_x + 0.14, desk_y + 0.015, tab_z - 0.08), (tab_x + 0.19, desk_y + 0.015, tab_z + 0.06), 0.006, 6, "brushed_brass")

    # Pair of angled Studio Monitor Speakers (woofer + tweeter cones) on isolation stands
    for sx, rot in ((dx0 + 0.16, 0.22), (dx1 - 0.44, -0.22)):
        sz = dz1 - 0.22
        pc_mb.add_oriented_box(sx, desk_y + 0.04, sz, 0.17, 0.08, 0.19, rot, "charcoal_metal")
        pc_mb.add_oriented_box(sx, desk_y + 0.21, sz, 0.17, 0.26, 0.20, rot, "matte_graphite")
        pc_mb.add_ellipsoid(sx, desk_y + 0.16, sz - 0.095, 0.052, 0.052, 0.018, "brushed_brass", 3, 7)
        pc_mb.add_ellipsoid(sx, desk_y + 0.27, sz - 0.095, 0.024, 0.024, 0.012, "brushed_aluminum", 3, 6)

    # Articulated architectural desk lamp on left corner
    lamp_x, lamp_z = dx0 + 0.14, dz0 + 0.18
    pc_mb.add_cylinder(lamp_x, desk_y, lamp_z, 0.08, 0.075, 0.022, 10, "charcoal_metal")
    j1 = (lamp_x - 0.06, desk_y + 0.34, lamp_z + 0.04)
    j2 = (lamp_x + 0.16, desk_y + 0.56, lamp_z + 0.12)
    pc_mb.add_tube((lamp_x, desk_y + 0.02, lamp_z), j1, 0.011, 6, "brushed_brass")
    pc_mb.add_tube(j1, j2, 0.010, 6, "brushed_brass")
    pc_mb.add_box(j2[0] - 0.03, j2[1] - 0.02, j2[2] - 0.04, j2[0] + 0.14, j2[1] + 0.015, j2[2] + 0.04, "charcoal_metal")
    pc_mb.add_box(j2[0] - 0.02, j2[1] - 0.026, j2[2] - 0.03, j2[0] + 0.13, j2[1] - 0.018, j2[2] + 0.03, "warm_led_glow")

    # Ergonomic Mesh Office Chair (5-star base, cylinder, seat, mesh back, armrests, headrest)
    ch_x, ch_z = desk_cx - 0.04, dz0 - 0.42
    pc_mb.add_cylinder(ch_x, y_floor + 0.06, ch_z, 0.032, 0.028, 0.38, 8, "charcoal_metal")
    for i in range(5):
        ang = 2.0 * math.pi * i / 5.0
        tx, tz = ch_x + math.cos(ang) * 0.30, ch_z + math.sin(ang) * 0.30
        pc_mb.add_tube((ch_x, y_floor + 0.08, ch_z), (tx, y_floor + 0.05, tz), 0.016, 6, "charcoal_metal")
        pc_mb.add_cylinder(tx, y_floor, tz, 0.024, 0.024, 0.05, 6, "matte_graphite")
    # Contoured seat + armrests
    pc_mb.add_box(ch_x - 0.25, y_floor + 0.44, ch_z - 0.24, ch_x + 0.25, y_floor + 0.50, ch_z + 0.24, "matte_graphite")
    for sx in (-0.28, 0.28):
        pc_mb.add_box(ch_x + sx - 0.018, y_floor + 0.46, ch_z - 0.04, ch_x + sx + 0.018, y_floor + 0.68, ch_z + 0.04, "charcoal_metal")
        pc_mb.add_box(ch_x + sx - 0.035, y_floor + 0.68, ch_z - 0.14, ch_x + sx + 0.035, y_floor + 0.71, ch_z + 0.14, "matte_graphite")
    # Curved mesh backrest + headrest
    pc_mb.add_box(ch_x - 0.24, y_floor + 0.50, ch_z - 0.26, ch_x + 0.24, y_floor + 1.04, ch_z - 0.22, "matte_graphite")
    pc_mb.add_box(ch_x - 0.14, y_floor + 1.06, ch_z - 0.25, ch_x + 0.14, y_floor + 1.20, ch_z - 0.20, "matte_graphite")

    scene.add_mesh_node("Studio_Computer_Workstation", pc_mb, parent=studio_root)

    # ------------------------------------------------------------------
    # 3. 3D PRINTER ON DEDICATED FABRICATION BENCH (X: 5.20..7.15, Z: 15.40..16.20)
    # ------------------------------------------------------------------
    pr_mb = MeshBuilder("Studio_3D_Printer_Bench_Mesh")
    bx0, bx1 = 5.25, 7.15
    bz0, bz1 = 15.40, 16.20
    bench_y = y_floor + 0.84

    # Sturdy fabrication workbench with lower storage shelf
    pr_mb.add_box(bx0, bench_y - 0.045, bz0, bx1, bench_y, bz1, "light_oak")
    pr_mb.add_box(bx0 + 0.05, y_floor + 0.22, bz0 + 0.05, bx1 - 0.05, y_floor + 0.25, bz1 - 0.05, "light_oak")
    for lx in (bx0 + 0.04, bx1 - 0.09):
        for lz in (bz0 + 0.04, bz1 - 0.09):
            pr_mb.add_box(lx, y_floor, lz, lx + 0.05, bench_y - 0.045, lz + 0.05, "charcoal_metal")

    # CoreXY Enclosed 3D Printer (centered at X=5.85, Z=15.80, size 0.48 x 0.56 x 0.48 m)
    px0, px1 = 5.60, 6.08
    pz0, pz1 = 15.55, 16.03
    py0, py1 = bench_y, bench_y + 0.56
    ext = 0.024  # 2020 aluminum extrusion profile

    # 12 structural aluminum extrusions forming the CoreXY cube frame
    for ex in (px0, px1 - ext):
        for ez in (pz0, pz1 - ext):
            pr_mb.add_box(ex, py0, ez, ex + ext, py1, ez + ext, "charcoal_metal")
    for ey in (py0, py1 - ext):
        for ez in (pz0, pz1 - ext):
            pr_mb.add_box(px0, ey, ez, px1, ey + ext, ez + ext, "charcoal_metal")
        for ex in (px0, px1 - ext):
            pr_mb.add_box(ex, ey, pz0, ex + ext, ey + ext, pz1, "charcoal_metal")

    # Electronics base deck + translucent enclosure panels
    pr_mb.add_box(px0 + ext, py0, pz0 + ext, px1 - ext, py0 + 0.06, pz1 - ext, "matte_graphite")
    pr_mb.add_box(px0 + ext, py0 + 0.06, pz1 - 0.008, px1 - ext, py1 - ext, pz1, "clear_glass")
    pr_mb.add_box(px0, py0 + 0.06, pz0 + ext, px0 + 0.008, py1 - ext, pz1 - ext, "clear_glass")
    pr_mb.add_box(px1 - 0.008, py0 + 0.06, pz0 + ext, px1, py1 - ext, pz1 - ext, "clear_glass")

    # Z-axis leadscrews & linear rods
    for rx in (px0 + 0.06, px1 - 0.06):
        pr_mb.add_cylinder(rx, py0 + 0.06, pz0 + 0.06, 0.006, 0.006, 0.46, 6, "brushed_aluminum")
        pr_mb.add_cylinder(rx, py0 + 0.06, pz1 - 0.06, 0.006, 0.006, 0.46, 6, "brushed_aluminum")

    # Heated build plate (textured PEI bed) at mid-height
    bed_y = py0 + 0.20
    pr_mb.add_box(px0 + 0.07, bed_y - 0.015, pz0 + 0.07, px1 - 0.07, bed_y, pz1 - 0.07, "charcoal_metal")
    pr_mb.add_box(px0 + 0.08, bed_y, pz0 + 0.08, px1 - 0.08, bed_y + 0.006, pz1 - 0.08, "brushed_brass")

    # In-progress miniature architectural print sitting on the heated build plate!
    pcx, pcz = (px0 + px1) * 0.5, (pz0 + pz1) * 0.5
    pr_mb.add_box(pcx - 0.07, bed_y + 0.006, pcz - 0.07, pcx + 0.07, bed_y + 0.018, pcz + 0.07, "filament_orange")
    pr_mb.add_box(pcx - 0.055, bed_y + 0.018, pcz - 0.055, pcx + 0.055, bed_y + 0.065, pcz - 0.035, "filament_orange")
    pr_mb.add_box(pcx - 0.055, bed_y + 0.018, pcz + 0.035, pcx + 0.055, bed_y + 0.065, pcz + 0.055, "filament_orange")
    pr_mb.add_box(pcx - 0.055, bed_y + 0.018, pcz - 0.035, pcx - 0.035, bed_y + 0.065, pcz + 0.035, "filament_orange")
    pr_mb.add_box(pcx + 0.035, bed_y + 0.018, pcz - 0.035, pcx + 0.055, bed_y + 0.065, pcz + 0.035, "filament_orange")
    pr_mb.add_ellipsoid(pcx, bed_y + 0.068, pcz, 0.036, 0.028, 0.036, "filament_orange", 3, 6)

    # CoreXY XY linear rail gantry + extruder toolhead + brass nozzle
    gy = bed_y + 0.14
    pr_mb.add_box(px0 + ext, gy, pcz - 0.012, px1 - ext, gy + 0.022, pcz + 0.012, "brushed_aluminum")
    pr_mb.add_box(pcx - 0.038, gy - 0.045, pcz - 0.038, pcx + 0.038, gy + 0.045, pcz + 0.038, "matte_graphite")
    pr_mb.add_cylinder(pcx, gy - 0.068, pcz, 0.004, 0.012, 0.024, 6, "brushed_brass")

    # Side spool holder + active orange filament spool + PTFE tube
    sp_x, sp_y, sp_z = px1 + 0.055, py0 + 0.34, pcz
    pr_mb.add_tube((px1, sp_y, sp_z), (sp_x + 0.04, sp_y, sp_z), 0.010, 6, "charcoal_metal")
    pr_mb.add_box(sp_x - 0.03, sp_y - 0.095, sp_z - 0.095, sp_x + 0.03, sp_y + 0.095, sp_z + 0.095, "filament_orange")
    pr_mb.add_tube((sp_x, sp_y + 0.08, sp_z), (pcx, py1 - 0.02, pcz), 0.005, 5, "linen_cream")

    # Angled LCD touch control screen on front bezel
    pr_mb.add_box(px0 + 0.05, py0 + 0.01, pz1 - 0.01, px0 + 0.19, py0 + 0.08, pz1 + 0.035, "charcoal_metal")
    pr_mb.add_box(px0 + 0.06, py0 + 0.02, pz1 + 0.032, px0 + 0.18, py0 + 0.072, pz1 + 0.038, "tech_accent_glow")

    # Dedicated Filament Spool Rack (4 spools) & Precision Tool Caddy on right half of bench
    rx0, rx1 = 6.32, 6.86
    pr_mb.add_box(rx0, bench_y, bz0 + 0.14, rx0 + 0.025, bench_y + 0.34, bz0 + 0.36, "charcoal_metal")
    pr_mb.add_box(rx1 - 0.025, bench_y, bz0 + 0.14, rx1, bench_y + 0.34, bz0 + 0.36, "charcoal_metal")
    pr_mb.add_tube((rx0, bench_y + 0.20, bz0 + 0.25), (rx1, bench_y + 0.20, bz0 + 0.25), 0.012, 6, "brushed_aluminum")
    spool_mats = ["filament_orange", "ceramic_turquoise", "linen_cream", "matte_graphite"]
    for i, smat in enumerate(spool_mats):
        sx = rx0 + 0.08 + i * 0.12
        pr_mb.add_box(sx - 0.035, bench_y + 0.11, bz0 + 0.16, sx + 0.035, bench_y + 0.29, bz0 + 0.34, smat)

    # Precision tool caddy + calipers + scraper
    pr_mb.add_box(6.92, bench_y, bz0 + 0.14, 7.10, bench_y + 0.14, bz0 + 0.34, "walnut_wood")
    pr_mb.add_box(6.95, bench_y + 0.08, bz0 + 0.18, 6.97, bench_y + 0.24, bz0 + 0.20, "brushed_aluminum")
    pr_mb.add_box(7.01, bench_y + 0.08, bz0 + 0.24, 7.05, bench_y + 0.21, bz0 + 0.26, "brushed_brass")

    scene.add_mesh_node("Studio_3D_Printer_Bench", pr_mb, parent=studio_root)
