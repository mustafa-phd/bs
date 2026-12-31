#!/usr/bin/env python3
"""Procedural architectural glTF 2.0 (.glb) generator for a 200 m² Islamic House.

Specifications:
- Footprint: 200.0 m² (10.0 m × 20.0 m, X in [0.0, 10.0], Z in [0.0, 20.0])
- Levels:
    - Ground Floor: floor top Y = 0.00 m, clear wall height = 3.25 m (Y = 0.00..3.25 m)
    - Intermediate Slab: 0.25 m (Y = 3.25..3.50 m)
    - First Floor: floor top Y = 3.50 m, clear wall height = 3.25 m (Y = 3.50..6.75 m)
    - Roof Slab: 0.25 m (Y = 6.75..7.00 m) + Rooftop Resort + Badgir Windcatcher Tower
- Structural wall thickness: 0.20 m (20 cm)
- White architectural floor unifying floor and walls
- Strictly ZERO mirrors and ZERO oversized doors
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
    sys.path.insert(0, str(_THIS_DIR))

from gltf_core import GLTFScene, MeshBuilder, build_architectural_materials
from interior_furnishings import (
    build_badgir_wall_waterfall,
    build_bathroom_fixtures,
    build_floating_staircase,
    build_octagonal_fountain,
    build_salsabil_rill,
    build_shared_dining_chair_mesh,
    build_shared_lantern_mesh,
    build_shared_shrub_mesh,
    build_shared_tree_mesh,
    build_standard_door_mesh,
    build_work_studio,
)

# Exact Architectural Constants (meters)
FOOTPRINT_X = 10.0
FOOTPRINT_Z = 20.0
WALL_T = 0.20
SLAB_T = 0.25
FLOOR_CLEAR_H = 3.25

GF_Y0 = 0.00
GF_Y1 = GF_Y0 + FLOOR_CLEAR_H  # 3.25
FF_Y0 = GF_Y1 + SLAB_T  # 3.50
FF_Y1 = FF_Y0 + FLOOR_CLEAR_H  # 6.75
ROOF_Y0 = FF_Y1 + SLAB_T  # 7.00

# Central Courtyard / Lightwell opening (open to sky across FF and Roof)
COURT_X0, COURT_X1 = 3.20, 8.40
COURT_Z0, COURT_Z1 = 7.80, 12.80

# Badgir Windcatcher Shaft footprint (East edge of courtyard, inside exterior wall X=9.80)
BADGIR_X0, BADGIR_X1 = 8.40, 9.80
BADGIR_Z0, BADGIR_Z1 = 9.00, 11.60


def _add_slab_with_cutouts(
    mb: MeshBuilder,
    y0: float,
    y1: float,
    mat_top: str,
    mat_body: str,
    cut_courtyard: bool,
    cut_stair: bool,
) -> None:
    """Build 10x20m structural slab with clean courtyard lightwell & stair openings."""
    # Split Z into 3 primary strips around courtyard: [0, 7.80], [7.80, 12.80], [12.80, 20.0]
    rects: list[tuple[float, float, float, float]] = []
    if not cut_courtyard and not cut_stair:
        rects.append((0.0, 0.0, FOOTPRINT_X, FOOTPRINT_Z))
    else:
        # South full strip (Z: 0.0 .. 5.20)
        rects.append((0.0, 0.0, FOOTPRINT_X, 5.20))
        # Stair zone South-Middle (Z: 5.20 .. 7.80)
        if cut_stair:
            rects.append((0.0, 5.20, 0.20, 7.80))
            rects.append((1.45, 5.20, FOOTPRINT_X, 7.80))
        else:
            rects.append((0.0, 5.20, FOOTPRINT_X, 7.80))
        # Courtyard band (Z: 7.80 .. 12.80)
        if cut_stair:
            rects.append((0.0, 7.80, 0.20, 10.00))
            rects.append((1.45, 7.80, COURT_X0, 10.00))
            rects.append((0.0, 10.00, COURT_X0, 12.80))
        else:
            rects.append((0.0, 7.80, COURT_X0, 12.80))
        # East edge beside courtyard (excluding Badgir shaft Z=9.0..11.6)
        rects.append((COURT_X1, 7.80, FOOTPRINT_X, BADGIR_Z0))
        rects.append((COURT_X1, BADGIR_Z1, FOOTPRINT_X, 12.80))
        rects.append((BADGIR_X1, BADGIR_Z0, FOOTPRINT_X, BADGIR_Z1))
        # North full strip (Z: 12.80 .. 20.0)
        rects.append((0.0, 12.80, FOOTPRINT_X, FOOTPRINT_Z))

    for x0, z0, x1, z1 in rects:
        if x1 - x0 < 1e-4 or z1 - z0 < 1e-4:
            continue
        # Main structural slab body + 0.02m finished white floor top
        mb.add_box(x0, y0, z0, x1, y1 - 0.02, z1, mat_body)
        mb.add_box(x0, y1 - 0.02, z0, x1, y1, z1, mat_top)


def _add_optical_illusion_layer(
    mb: MeshBuilder,
    y_floor: float,
    y_ceil: float,
    is_ground: bool,
) -> None:
    """Build genuine architectural optical-illusion spatial expansion elements (ZERO mirrors)."""
    # 1. Shadow-gap recessed baseboards along main longitudinal interior walls (floating-wall illusion)
    sg_h = 0.04
    mb.add_box(0.20, y_floor, 0.20, 0.225, y_floor + sg_h, 19.80, "shadow_gap")
    mb.add_box(9.775, y_floor, 0.20, 9.80, y_floor + sg_h, 8.95, "shadow_gap")
    mb.add_box(9.775, y_floor, 11.65, 9.80, y_floor + sg_h, 19.80, "shadow_gap")

    # 2. Recessed perimeter ceiling coves with warm indirect LED strips (floating ceiling illusion)
    cove_y0 = y_ceil - 0.09
    cove_y1 = y_ceil - 0.02
    # South & North living/dining/studio coves
    for z0, z1 in ((0.35, 7.15), (13.65, 19.65)):
        mb.add_box(0.35, cove_y0, z0, 9.65, cove_y1, z0 + 0.05, "warm_led_glow")
        mb.add_box(0.35, cove_y0, z1 - 0.05, 9.65, cove_y1, z1, "warm_led_glow")
        mb.add_box(0.35, cove_y0, z0, 0.40, cove_y1, z1, "warm_led_glow")
        mb.add_box(9.60, cove_y0, z0, 9.65, cove_y1, z1, "warm_led_glow")

    # 3. Continuous linear floor & ceiling brass sightline inlays along the 20m longitudinal axis
    if is_ground:
        for ix in (4.55, 7.25):
            mb.add_box(ix - 0.014, y_floor + 0.001, 0.40, ix + 0.014, y_floor + 0.006, 19.60, "brushed_brass")
            mb.add_box(ix - 0.016, y_ceil - 0.022, 0.40, ix + 0.016, y_ceil - 0.004, 7.35, "brushed_brass")
            mb.add_box(ix - 0.016, y_ceil - 0.022, 13.25, ix + 0.016, y_ceil - 0.004, 19.60, "brushed_brass")
    else:
        mb.add_box(2.85, y_floor + 0.001, 6.90, 2.88, y_floor + 0.006, 13.50, "brushed_brass")

    # 4. Frameless upper clerestory / transom borrowed-daylight glass slits
    cl_y0, cl_y1 = y_ceil - 0.44, y_ceil - 0.14
    mb.add_box(0.08, cl_y0, 0.80, 0.12, cl_y1, 2.60, "clear_glass")
    mb.add_box(0.08, cl_y0, 14.20, 0.12, cl_y1, 18.80, "clear_glass")
    mb.add_box(9.88, cl_y0, 1.20, 9.92, cl_y1, 6.40, "clear_glass")
    mb.add_box(9.88, cl_y0, 14.20, 9.92, cl_y1, 18.80, "clear_glass")

    # 5. Recessed wall niches & flush built-in architectural alcoves (zero room protrusion)
    if is_ground:
        # Majlis East wall recessed illuminated display niches (Z: 2.20..6.00)
        for nz in (2.50, 4.10, 5.50):
            mb.add_box(9.62, y_floor + 0.85, nz - 0.48, 9.80, y_floor + 2.35, nz + 0.48, "travertine_stone")
            for sy in (1.28, 1.72, 2.12):
                mb.add_box(9.62, y_floor + sy, nz - 0.44, 9.79, y_floor + sy + 0.028, nz + 0.44, "walnut_wood")
            mb.add_box(9.64, y_floor + 2.31, nz - 0.42, 9.72, y_floor + 2.34, nz + 0.42, "warm_led_glow")
        # Vestibule recessed welcome niche on baffle wall (Z=2.80)
        mb.add_box(0.75, y_floor + 0.90, 2.74, 1.65, y_floor + 2.20, 2.82, "travertine_stone")
        mb.add_box(0.80, y_floor + 2.16, 2.75, 1.60, y_floor + 2.19, 2.81, "warm_led_glow")
    else:
        # Master bedroom flush recessed wardrobe built into East wall (Z: 1.00..4.60)
        mb.add_box(9.38, y_floor, 1.00, 9.80, y_floor + 3.05, 4.60, "white_wall")
        for wz in (1.02, 1.92, 2.82, 3.72):
            mb.add_box(9.35, y_floor + 0.03, wz, 9.38, y_floor + 3.00, wz + 0.86, "light_oak")
            mb.add_box(9.335, y_floor + 1.05, wz + 0.78, 9.35, y_floor + 1.48, wz + 0.80, "brushed_brass")
        # Second bedroom flush recessed wardrobe along West wall (Z: 15.20..18.20)
        mb.add_box(0.20, y_floor, 15.20, 0.62, y_floor + 3.05, 18.20, "white_wall")
        for wz in (15.22, 16.22, 17.22):
            mb.add_box(0.62, y_floor + 0.03, wz, 0.65, y_floor + 3.00, wz + 0.96, "light_oak")


def build_islamic_house_scene() -> GLTFScene:
    """Assemble the complete 200 m² Islamic house scene with clean semantic node hierarchy."""
    materials = build_architectural_materials()
    asset_extras = {
        "project": "Islamic House 200 m²",
        "footprint_m": [FOOTPRINT_X, FOOTPRINT_Z],
        "footprint_area_m2": FOOTPRINT_X * FOOTPRINT_Z,
        "floor_clear_height_m": FLOOR_CLEAR_H,
        "wall_thickness_m": WALL_T,
        "slab_thickness_m": SLAB_T,
        "mirrors_count": 0,
        "door_scale_policy": "human_scale_only_0.85_to_1.00m_x_2.10_to_2.20m",
        "optical_illusions": [
            "open_axial_sightlines_without_partitions",
            "unified_white_floor_and_wall_continuity",
            "recessed_wall_niches_shelves_and_flush_cabinets",
            "shadow_gap_baseboards_and_indirect_ceiling_coves",
            "continuous_linear_floor_and_ceiling_sightline_inlays",
            "frameless_upper_clerestory_light_slits",
            "cantilevered_floating_open_riser_staircase_and_floating_furniture",
        ],
    }
    scene = GLTFScene(materials, asset_extras=asset_extras)
    root = scene.add_node("IslamicHouse_200m2")

    # ------------------------------------------------------------------
    # Register shared reusable meshes (glTF instancing for high detail & compact size)
    # ------------------------------------------------------------------
    mash_tile_06 = MeshBuilder("Shared_Mashrabiya_3D_Tile_060")
    mash_tile_06.add_mashrabiya_tile_3d(0.60, 0.60, 0.06, "walnut_wood", "walnut_wood")
    mash_tile_06_idx = scene.register_mesh(mash_tile_06)

    mash_tile_pergola = MeshBuilder("Shared_Mashrabiya_3D_Pergola_110")
    mash_tile_pergola.add_mashrabiya_tile_3d(1.10, 1.10, 0.07, "walnut_wood", "light_oak")
    mash_tile_pergola_idx = scene.register_mesh(mash_tile_pergola)

    tree_olive_idx = scene.register_mesh(build_shared_tree_mesh("Shared_Olive_Tree", 2.05, 0.72, palm=False))
    tree_palm_idx = scene.register_mesh(build_shared_tree_mesh("Shared_Palm_Tree", 2.30, 0.85, palm=True))
    shrub_green_idx = scene.register_mesh(build_shared_shrub_mesh("Shared_Shrub_Green", 0.38, with_flowers=False))
    shrub_flower_idx = scene.register_mesh(build_shared_shrub_mesh("Shared_Shrub_Flowering", 0.42, with_flowers=True))
    dining_chair_idx = scene.register_mesh(build_shared_dining_chair_mesh("Shared_Dining_Chair"))
    lantern_idx = scene.register_mesh(build_shared_lantern_mesh("Shared_Architectural_Lantern", 0.68))

    # Standard human-scale doors (strictly 0.85..0.95m wide x 2.15m high)
    door_entry_x_idx = scene.register_mesh(build_standard_door_mesh("Door_Main_Entry_095x215", 0.95, 2.15, WALL_T, "x"))
    door_room_x_idx = scene.register_mesh(build_standard_door_mesh("Door_Room_090x215_X", 0.90, 2.15, WALL_T, "x"))
    door_room_z_idx = scene.register_mesh(build_standard_door_mesh("Door_Room_090x215_Z", 0.90, 2.15, WALL_T, "z"))
    door_bath_z_idx = scene.register_mesh(build_standard_door_mesh("Door_Bath_085x215_Z", 0.85, 2.15, WALL_T, "z"))

    # ==================================================================
    # 1. GROUND FLOOR (Y = 0.00 .. 3.25 m)
    # ==================================================================
    gf_node = scene.add_node("GroundFloor", parent=root)

    gf_struct = MeshBuilder("GF_Structure_Slabs_Walls_Mesh")
    # Ground slab (Y = -0.25 .. 0.00, top is unified white floor at Y = 0.00)
    _add_slab_with_cutouts(gf_struct, -SLAB_T, GF_Y0, "white_floor", "travertine_stone", False, False)

    # Exterior 0.20m Structural Walls (Y = 0.00 .. 3.25)
    # South wall (Z = 0.00..0.20): Main entry door (X=1.00..1.95, Y=0..2.15) + upper Mashrabiya openings
    gf_struct.add_wall_with_openings(
        "x",
        0.00,
        WALL_T,
        0.00,
        FOOTPRINT_X,
        GF_Y0,
        GF_Y1,
        openings=[
            (1.00, 1.95, GF_Y0, 2.15),  # Main entry door (0.95 x 2.15)
            (3.40, 4.60, 2.50, 3.10),  # Upper Mashrabiya screen
            (5.40, 6.60, 2.50, 3.10),  # Upper Mashrabiya screen
            (7.40, 8.60, 2.50, 3.10),  # Upper Mashrabiya screen
        ],
        mat="white_wall",
    )
    # North wall (Z = 19.80..20.00): Upper Mashrabiya & clerestory openings
    gf_struct.add_wall_with_openings(
        "x",
        FOOTPRINT_Z - WALL_T,
        FOOTPRINT_Z,
        0.00,
        FOOTPRINT_X,
        GF_Y0,
        GF_Y1,
        openings=[
            (3.40, 4.60, 2.50, 3.10),
            (6.40, 7.60, 2.50, 3.10),
        ],
        mat="white_wall",
    )
    # West wall (X = 0.00..0.20)
    gf_struct.add_wall_with_openings(
        "z",
        0.00,
        WALL_T,
        WALL_T,
        FOOTPRINT_Z - WALL_T,
        GF_Y0,
        GF_Y1,
        openings=[
            (0.80, 2.60, 2.81, 3.11),  # Clerestory slit
            (14.20, 18.80, 2.81, 3.11),  # Clerestory slit
        ],
        mat="white_wall",
    )
    # East wall (X = 9.80..10.00)
    gf_struct.add_wall_with_openings(
        "z",
        FOOTPRINT_X - WALL_T,
        FOOTPRINT_X,
        WALL_T,
        FOOTPRINT_Z - WALL_T,
        GF_Y0,
        GF_Y1,
        openings=[
            (1.20, 6.40, 2.81, 3.11),  # Clerestory slit
            (14.20, 18.80, 2.81, 3.11),  # Clerestory slit
        ],
        mat="white_wall",
    )

    # Interior 0.20m Structural Walls (preserving open longitudinal sightlines!)
    # Bent-entry vestibule privacy baffle wall (Z = 2.80..3.00, X = 0.20..2.20)
    gf_struct.add_box(WALL_T, GF_Y0, 2.80, 2.20, GF_Y1, 3.00, "white_wall")
    # Guest Bathroom enclosure (X = 0.20..2.60, Z = 3.00..5.20)
    gf_struct.add_wall_with_openings(
        "z",
        2.40,
        2.60,
        3.00,
        5.20,
        GF_Y0,
        GF_Y1,
        openings=[(3.65, 4.50, GF_Y0, 2.15)],  # Guest bath door (0.85 x 2.15)
        mat="white_wall",
    )
    gf_struct.add_box(WALL_T, GF_Y0, 5.00, 2.60, GF_Y1, 5.20, "white_wall")
    # Prayer / Quiet Alcove subtle partial wall on North-West (X = 2.40..2.60, Z = 16.50..19.80)
    gf_struct.add_box(2.40, GF_Y0, 16.50, 2.60, GF_Y1, 19.80, "white_wall")

    scene.add_mesh_node("GF_Structure_Slabs_Walls", gf_struct, parent=gf_node)

    # Ground Floor Optical Illusions
    gf_opt = MeshBuilder("GF_OpticalIllusions_Mesh")
    _add_optical_illusion_layer(gf_opt, GF_Y0, GF_Y1, is_ground=True)
    scene.add_mesh_node("GF_OpticalIllusions", gf_opt, parent=gf_node)

    # Ground Floor Standard Doors
    gf_doors = scene.add_node("GF_Doors", parent=gf_node)
    scene.add_node("door_gf_main_entry", parent=gf_doors, mesh_index=door_entry_x_idx, translation=(1.475, GF_Y0, 0.10))
    scene.add_node("door_gf_guest_bathroom", parent=gf_doors, mesh_index=door_bath_z_idx, translation=(2.50, GF_Y0, 4.075))

    # Ground Floor Upper Wall 3D Mashrabiya Screens (أعلى الجدار)
    gf_mash_upper = scene.add_node("GF_Mashrabiya_UpperWalls", parent=gf_node)
    for idx, (mx, mz) in enumerate(
        [
            (3.70, 0.10), (4.30, 0.10),
            (5.70, 0.10), (6.30, 0.10),
            (7.70, 0.10), (8.30, 0.10),
            (3.70, 19.90), (4.30, 19.90),
            (6.70, 19.90), (7.30, 19.90),
        ]
    ):
        scene.add_node(
            f"gf_upper_mashrabiya_{idx}",
            parent=gf_mash_upper,
            mesh_index=mash_tile_06_idx,
            translation=(mx, 2.80, mz),
        )

    # Bent-Entry Vestibule
    vest_mb = MeshBuilder("GF_Vestibule_Mesh")
    # Floating walnut entry console against baffle wall (Z=2.40..2.78)
    vest_mb.add_box(0.55, 0.72, 2.42, 1.85, 0.80, 2.78, "walnut_wood")
    vest_mb.add_box(0.65, 0.69, 2.46, 1.75, 0.72, 2.52, "warm_led_glow")
    # Decorative ceramic vase on console
    vest_mb.add_cylinder(1.20, 0.80, 2.60, 0.08, 0.05, 0.28, 10, "ceramic_turquoise")
    scene.add_mesh_node("GF_Vestibule", vest_mb, parent=gf_node)

    # Open-Plan Majlis / Living Lounge (X: 3.0..9.6, Z: 0.4..7.2)
    maj_mb = MeshBuilder("GF_Majlis_Living_Mesh")
    # Hand-woven geometric cream & sage area rug
    maj_mb.add_box(4.20, 0.002, 1.80, 8.20, 0.014, 5.80, "linen_cream")
    maj_mb.add_box(4.35, 0.014, 1.95, 8.05, 0.018, 5.65, "sage_fabric")
    # Low-profile floating L-shaped modular sofa (showing white floor underneath via inset legs!)
    # South sofa segment (Z: 1.40..2.35, X: 4.40..8.10)
    for lx in (4.55, 6.25, 7.95):
        for lz in (1.55, 2.20):
            maj_mb.add_cylinder(lx, 0.0, lz, 0.022, 0.022, 0.16, 6, "walnut_wood")
    maj_mb.add_box(4.40, 0.16, 1.40, 8.10, 0.24, 2.35, "walnut_wood")
    maj_mb.add_box(4.42, 0.24, 1.48, 8.08, 0.44, 2.35, "linen_cream")
    maj_mb.add_box(4.40, 0.24, 1.38, 8.10, 0.78, 1.56, "linen_cream")
    # East sofa return (X: 7.20..8.15, Z: 2.35..5.60)
    for lz in (3.10, 4.30, 5.45):
        for lx in (7.35, 8.00):
            maj_mb.add_cylinder(lx, 0.0, lz, 0.022, 0.022, 0.16, 6, "walnut_wood")
    maj_mb.add_box(7.20, 0.16, 2.35, 8.15, 0.24, 5.60, "walnut_wood")
    maj_mb.add_box(7.20, 0.24, 2.35, 8.06, 0.44, 5.58, "linen_cream")
    maj_mb.add_box(7.96, 0.24, 2.35, 8.16, 0.78, 5.60, "linen_cream")
    # Accent throw pillows
    for px, pz in ((4.85, 1.66), (6.20, 1.66), (7.82, 3.20), (7.82, 4.65)):
        maj_mb.add_box(px - 0.20, 0.44, pz - 0.10, px + 0.20, 0.72, pz + 0.10, "terracotta_accent")
    # Sculpted low travertine coffee table
    maj_mb.add_box(5.25, 0.02, 3.25, 6.65, 0.34, 4.55, "travertine_stone")
    maj_mb.add_box(5.40, 0.34, 3.40, 6.50, 0.37, 4.40, "marble_white")
    # Two minimalist floating accent armchairs on West side of rug (preserving open axial view!)
    for az in (3.10, 4.75):
        maj_mb.add_box(3.55, 0.18, az - 0.36, 4.25, 0.42, az + 0.36, "sage_fabric")
        maj_mb.add_box(3.50, 0.42, az - 0.36, 3.68, 0.78, az + 0.36, "sage_fabric")
        for lx in (3.60, 4.20):
            for lz in (az - 0.30, az + 0.30):
                maj_mb.add_cylinder(lx, 0.0, lz, 0.018, 0.018, 0.18, 6, "walnut_wood")
    scene.add_mesh_node("GF_Majlis_Living", maj_mb, parent=gf_node)

    # Open Dining Area (X: 2.8..6.0, Z: 14.0..19.2)
    din_node = scene.add_node("GF_Dining", parent=gf_node)
    din_mb = MeshBuilder("GF_Dining_Table_Mesh")
    # Slim architectural walnut dining table (2.40m x 1.00m)
    din_mb.add_box(3.30, 0.72, 15.10, 5.70, 0.77, 16.10, "walnut_wood")
    for lx in (3.50, 5.50):
        for lz in (15.25, 15.95):
            din_mb.add_cylinder(lx, 0.0, lz, 0.028, 0.032, 0.72, 8, "charcoal_metal")
    # Linear architectural pendant brass chandelier above dining table
    din_mb.add_box(3.60, 2.32, 15.56, 5.40, 2.38, 15.64, "brushed_brass")
    din_mb.add_box(3.65, 2.30, 15.57, 5.35, 2.32, 15.63, "warm_led_glow")
    din_mb.add_cylinder(3.85, 2.38, 15.60, 0.006, 0.006, 0.87, 6, "brushed_brass")
    din_mb.add_cylinder(5.15, 2.38, 15.60, 0.006, 0.006, 0.87, 6, "brushed_brass")
    scene.add_mesh_node("GF_Dining_Table", din_mb, parent=din_node)
    # 6 instanced minimalist dining chairs
    for ci, cx in enumerate((3.80, 4.50, 5.20)):
        scene.add_node(f"dining_chair_south_{ci}", parent=din_node, mesh_index=dining_chair_idx, translation=(cx, 0.0, 14.88), rot_y=0.0)
        scene.add_node(f"dining_chair_north_{ci}", parent=din_node, mesh_index=dining_chair_idx, translation=(cx, 0.0, 16.32), rot_y=math.pi)

    # Modern Integrated Kitchen (X: 6.20..9.80, Z: 13.80..19.80)
    kit_mb = MeshBuilder("GF_Kitchen_Mesh")
    # Flush full-height cabinetry wall along North (Z: 19.16..19.80, X: 6.20..9.80)
    kit_mb.add_box(6.20, 0.0, 19.16, 9.80, 3.15, 19.80, "white_wall")
    # Integrated fridge panel + built-in oven tower
    kit_mb.add_box(6.24, 0.04, 19.12, 7.10, 2.40, 19.18, "light_oak")
    kit_mb.add_box(7.16, 0.85, 19.12, 7.82, 1.48, 19.18, "charcoal_metal")
    kit_mb.add_box(7.22, 0.94, 19.10, 7.76, 1.38, 19.13, "clear_glass")
    # East wall counter + recessed upper cabinets + backlit stone backsplash (X: 9.16..9.80, Z: 14.20..19.16)
    kit_mb.add_box(9.16, 0.0, 14.20, 9.80, 0.88, 19.16, "light_oak")
    kit_mb.add_box(9.14, 0.88, 14.20, 9.80, 0.92, 19.16, "marble_white")
    kit_mb.add_box(9.74, 0.92, 14.20, 9.80, 1.62, 19.16, "travertine_stone")
    kit_mb.add_box(9.40, 1.62, 14.20, 9.80, 3.10, 19.16, "white_wall")
    kit_mb.add_box(9.44, 1.60, 14.30, 9.48, 1.62, 19.05, "warm_led_glow")
    # Central architectural kitchen island (X: 6.80..7.78, Z: 14.90..17.50)
    kit_mb.add_box(6.82, 0.0, 14.92, 7.76, 0.88, 17.48, "walnut_wood")
    kit_mb.add_box(6.76, 0.88, 14.88, 7.82, 0.93, 17.52, "marble_white")
    # Undermount stainless sink + brass gooseneck faucet + induction cooktop
    kit_mb.add_box(7.02, 0.91, 15.25, 7.56, 0.935, 15.95, "brushed_aluminum")
    kit_mb.add_cylinder(7.62, 0.93, 15.60, 0.016, 0.014, 0.34, 8, "brushed_brass")
    kit_mb.add_tube((7.62, 1.26, 15.60), (7.40, 1.22, 15.60), 0.013, 6, "brushed_brass")
    kit_mb.add_box(6.98, 0.93, 16.45, 7.60, 0.945, 17.20, "matte_graphite")
    # 3 slim bar stools on West side of island
    for sz in (15.40, 16.20, 17.00):
        kit_mb.add_cylinder(6.48, 0.0, sz, 0.02, 0.02, 0.64, 8, "charcoal_metal")
        kit_mb.add_cylinder(6.48, 0.64, sz, 0.17, 0.17, 0.05, 12, "linen_cream")
    scene.add_mesh_node("GF_Kitchen", kit_mb, parent=gf_node)

    # Prayer / Quiet Alcove (Musalla) + Flush Concealed Utility Storage (X: 0.20..2.40, Z: 13.50..19.80)
    pray_mb = MeshBuilder("GF_Prayer_Alcove_Mesh")
    # Recessed Mihrab pointed-arch niche on West/South wall + woven prayer mat
    pray_mb.add_box(0.20, 0.0, 14.20, 0.28, 2.45, 15.60, "travertine_stone")
    pray_mb.add_box(0.26, 2.40, 14.30, 0.30, 2.44, 15.50, "warm_led_glow")
    pray_mb.add_box(0.55, 0.002, 14.35, 1.75, 0.012, 15.45, "sage_fabric")
    # Flush concealed pantry/utility cabinetry in North-West bay (Z: 16.80..19.80)
    pray_mb.add_box(0.20, 0.0, 19.16, 2.40, 3.15, 19.80, "light_oak")
    scene.add_mesh_node("GF_Prayer_Alcove", pray_mb, parent=gf_node)

    # Guest Bathroom (NO MIRROR!)
    gb_mb = MeshBuilder("GF_Guest_Bathroom_Mesh")
    build_bathroom_fixtures(gb_mb, 0.20, 3.00, 2.40, 5.00, GF_Y0, with_tub=False)
    scene.add_mesh_node("GF_Guest_Bathroom", gb_mb, parent=gf_node)

    # Cantilevered Floating Open-Riser Staircase (West wall, Z = 5.30..10.00)
    st_mb = MeshBuilder("GF_Floating_Staircase_Mesh")
    build_floating_staircase(st_mb, 0.20, 5.30, GF_Y0, FF_Y0)
    scene.add_mesh_node("GF_Floating_Staircase", st_mb, parent=gf_node)

    # Central Courtyard / Lightwell (فناء داخلي / منور) + Pointed-Arch Iwan + Garden + Small Fountain
    court_node = scene.add_node("GF_Courtyard_Lightwell", parent=gf_node)
    court_mb = MeshBuilder("GF_Courtyard_Iwan_Fountain_Garden_Mesh")

    # Pointed-Arch Iwan / Arcades framing South (Z=7.40..7.60) and North (Z=13.00..13.20) courtyard edges
    for z_arc in (7.40, 13.00):
        # 3 graceful pointed-arch bays spanning X = 3.20..8.40
        for b in range(3):
            bx0 = 3.34 + b * 1.66
            bx1 = bx0 + 1.52
            court_mb.add_pointed_arch_bay("x", z_arc, z_arc + 0.20, bx0, bx1, GF_Y0, 2.25, GF_Y1, "white_wall")

    # Small Octagonal Islamic Fountain centered at (X=5.80, Z=10.30)
    build_octagonal_fountain(court_mb, 5.80, GF_Y0, 10.30)

    # Narrow Salsabil water rill linking Badgir catch basin (X=8.68) directly to courtyard fountain (X=6.72)
    build_salsabil_rill(court_mb, 6.72, 8.68, 10.30, GF_Y0)

    # Courtyard Garden Planting Beds (حديقة) along West & corner margins of courtyard
    planters = [
        (3.30, 8.00, 4.35, 9.75),
        (3.30, 10.85, 4.35, 12.60),
        (7.10, 8.00, 8.25, 8.95),
        (7.10, 11.65, 8.25, 12.60),
    ]
    for px0, pz0, px1, pz1 in planters:
        court_mb.add_box(px0, GF_Y0, pz0, px1, GF_Y0 + 0.36, pz1, "travertine_stone")
        court_mb.add_box(px0 + 0.08, GF_Y0 + 0.30, pz0 + 0.08, px1 - 0.08, GF_Y0 + 0.38, pz1 - 0.08, "garden_soil")

    scene.add_mesh_node("GF_Courtyard_Iwan_Fountain_Garden", court_mb, parent=court_node)

    # Courtyard Trees & Flowering Shrubs (instanced multi-part botanical meshes)
    scene.add_node("courtyard_olive_tree_sw", parent=court_node, mesh_index=tree_olive_idx, translation=(3.82, 0.36, 8.85))
    scene.add_node("courtyard_olive_tree_nw", parent=court_node, mesh_index=tree_olive_idx, translation=(3.82, 0.36, 11.75), rot_y=1.4)
    scene.add_node("courtyard_shrub_se", parent=court_node, mesh_index=shrub_flower_idx, translation=(7.65, 0.36, 8.48))
    scene.add_node("courtyard_shrub_ne", parent=court_node, mesh_index=shrub_flower_idx, translation=(7.65, 0.36, 12.12), rot_y=0.9)
    scene.add_node("courtyard_shrub_w1", parent=court_node, mesh_index=shrub_green_idx, translation=(3.82, 0.36, 8.32))
    scene.add_node("courtyard_shrub_w2", parent=court_node, mesh_index=shrub_green_idx, translation=(3.82, 0.36, 12.28))

    # Badgir Base Shaft & Wall Waterfall (ماء جاري - شلال في حائط بادجير)
    wf_mb = MeshBuilder("GF_Badgir_Waterfall_Shaft_Mesh")
    # Pointed arch opening facing West into the courtyard at X = BADGIR_X0 (8.40)
    wf_mb.add_pointed_arch_bay("z", BADGIR_X0, BADGIR_X0 + 0.20, BADGIR_Z0 + 0.14, BADGIR_Z1 - 0.14, GF_Y0, 2.25, GF_Y1, "sandstone_masonry")
    # Sculpted waterfall cascade along the interior East wall of the Badgir shaft (X = 9.60)
    build_badgir_wall_waterfall(wf_mb, BADGIR_X1 - 0.20, BADGIR_Z0, BADGIR_Z1, GF_Y0)
    scene.add_mesh_node("GF_Badgir_Waterfall_Shaft", wf_mb, parent=gf_node)

    # ==================================================================
    # 2. FIRST FLOOR (Y = 3.50 .. 6.75 m, intermediate slab Y = 3.25 .. 3.50 m)
    # ==================================================================
    ff_node = scene.add_node("FirstFloor", parent=root)

    ff_struct = MeshBuilder("FF_Structure_Slabs_Walls_Mesh")
    # Intermediate structural slab (0.25 m thick, Y = 3.25..3.50) with courtyard & stair voids
    _add_slab_with_cutouts(ff_struct, GF_Y1, FF_Y0, "white_floor", "white_ceiling", True, True)

    # First Floor Exterior 0.20m Structural Walls (Y = 3.50 .. 6.75)
    ff_struct.add_wall_with_openings(
        "x",
        0.00,
        WALL_T,
        0.00,
        FOOTPRINT_X,
        FF_Y0,
        FF_Y1,
        openings=[
            (4.20, 5.40, FF_Y0 + 2.50, FF_Y0 + 3.10),  # Upper Mashrabiya
            (6.80, 8.00, FF_Y0 + 2.50, FF_Y0 + 3.10),  # Upper Mashrabiya
        ],
        mat="white_wall",
    )
    ff_struct.add_wall_with_openings(
        "x",
        FOOTPRINT_Z - WALL_T,
        FOOTPRINT_Z,
        0.00,
        FOOTPRINT_X,
        FF_Y0,
        FF_Y1,
        openings=[
            (1.40, 2.60, FF_Y0 + 2.50, FF_Y0 + 3.10),
            (5.60, 6.80, FF_Y0 + 2.50, FF_Y0 + 3.10),
            (7.60, 8.80, FF_Y0 + 2.50, FF_Y0 + 3.10),
        ],
        mat="white_wall",
    )
    ff_struct.add_wall_with_openings(
        "z",
        0.00,
        WALL_T,
        WALL_T,
        FOOTPRINT_Z - WALL_T,
        FF_Y0,
        FF_Y1,
        openings=[
            (0.80, 2.60, FF_Y1 - 0.44, FF_Y1 - 0.14),
            (14.20, 18.80, FF_Y1 - 0.44, FF_Y1 - 0.14),
        ],
        mat="white_wall",
    )
    ff_struct.add_wall_with_openings(
        "z",
        FOOTPRINT_X - WALL_T,
        FOOTPRINT_X,
        WALL_T,
        FOOTPRINT_Z - WALL_T,
        FF_Y0,
        FF_Y1,
        openings=[
            (1.20, 6.40, FF_Y1 - 0.44, FF_Y1 - 0.14),
            (14.20, 18.80, FF_Y1 - 0.44, FF_Y1 - 0.14),
        ],
        mat="white_wall",
    )

    # First Floor Interior 0.20m Structural Walls
    # South Gallery wall separating Master Bedroom (Z=0.20..6.80) from Courtyard Gallery (Z=6.80..7.80)
    ff_struct.add_wall_with_openings(
        "x",
        6.60,
        6.80,
        2.60,
        FOOTPRINT_X - WALL_T,
        FF_Y0,
        FF_Y1,
        openings=[(3.80, 4.70, FF_Y0, FF_Y0 + 2.15)],  # Master bedroom door (0.90 x 2.15)
        mat="white_wall",
    )
    # Master En-Suite Bathroom wall (X=3.40..3.60, Z=0.20..4.40) + South separator (Z=4.40..4.60, X=0.20..3.60)
    ff_struct.add_wall_with_openings(
        "z",
        3.40,
        3.60,
        WALL_T,
        4.40,
        FF_Y0,
        FF_Y1,
        openings=[(2.80, 3.65, FF_Y0, FF_Y0 + 2.15)],  # Master bath door (0.85 x 2.15)
        mat="white_wall",
    )
    ff_struct.add_box(WALL_T, FF_Y0, 4.40, 3.60, FF_Y1, 4.60, "white_wall")
    # Upper Common Bathroom (X=0.20..2.60, Z=4.60..6.80)
    ff_struct.add_wall_with_openings(
        "z",
        2.40,
        2.60,
        4.60,
        6.80,
        FF_Y0,
        FF_Y1,
        openings=[(5.35, 6.20, FF_Y0, FF_Y0 + 2.15)],  # Upper bath door (0.85 x 2.15)
        mat="white_wall",
    )
    ff_struct.add_box(WALL_T, FF_Y0, 6.60, 2.60, FF_Y1, 6.80, "white_wall")

    # North Gallery wall separating Second Bedroom (X=0.20..4.80) & Work Studio (X=4.80..9.80) from Gallery
    ff_struct.add_wall_with_openings(
        "x",
        13.40,
        13.60,
        WALL_T,
        FOOTPRINT_X - WALL_T,
        FF_Y0,
        FF_Y1,
        openings=[
            (3.10, 4.00, FF_Y0, FF_Y0 + 2.15),  # Second bedroom door (0.90 x 2.15)
            (5.40, 6.30, FF_Y0, FF_Y0 + 2.15),  # Work studio door (0.90 x 2.15)
            (7.10, 8.30, FF_Y0 + 1.15, FF_Y0 + 2.35),  # Work studio Mashrabiya courtyard overlook window
        ],
        mat="white_wall",
    )
    # Divider wall between Second Bedroom and Work Studio (X=4.70..4.90, Z=13.60..19.80)
    ff_struct.add_box(4.70, FF_Y0, 13.60, 4.90, FF_Y1, FOOTPRINT_Z - WALL_T, "white_wall")

    scene.add_mesh_node("FF_Structure_Slabs_Walls", ff_struct, parent=ff_node)

    # First Floor Optical Illusions
    ff_opt = MeshBuilder("FF_OpticalIllusions_Mesh")
    _add_optical_illusion_layer(ff_opt, FF_Y0, FF_Y1, is_ground=False)
    scene.add_mesh_node("FF_OpticalIllusions", ff_opt, parent=ff_node)

    # First Floor Standard Doors
    ff_doors = scene.add_node("FF_Doors", parent=ff_node)
    scene.add_node("door_ff_master_bedroom", parent=ff_doors, mesh_index=door_room_x_idx, translation=(4.25, FF_Y0, 6.70))
    scene.add_node("door_ff_master_bathroom", parent=ff_doors, mesh_index=door_bath_z_idx, translation=(3.50, FF_Y0, 3.225))
    scene.add_node("door_ff_upper_bathroom", parent=ff_doors, mesh_index=door_bath_z_idx, translation=(2.50, FF_Y0, 5.775))
    scene.add_node("door_ff_second_bedroom", parent=ff_doors, mesh_index=door_room_x_idx, translation=(3.55, FF_Y0, 13.50))
    scene.add_node("door_ff_work_studio", parent=ff_doors, mesh_index=door_room_x_idx, translation=(5.85, FF_Y0, 13.50))

    # First Floor Courtyard Overlook Gallery + 3D Mashrabiya Lightwell Facades (بالمنور)
    ff_mash_court = scene.add_node("FF_Courtyard_Gallery_Mashrabiya", parent=ff_node)
    gal_mb = MeshBuilder("FF_Gallery_Balustrade_Mesh")
    # Minimalist walnut & brass gallery parapet curb around courtyard void
    gal_mb.add_box(COURT_X0 - 0.12, FF_Y0, COURT_Z0, COURT_X0, FF_Y0 + 1.05, COURT_Z1, "walnut_wood")
    gal_mb.add_box(COURT_X0, FF_Y0, COURT_Z0 - 0.12, COURT_X1, FF_Y0 + 1.05, COURT_Z0, "walnut_wood")
    gal_mb.add_box(COURT_X0, FF_Y0, COURT_Z1, COURT_X1, FF_Y0 + 1.05, COURT_Z1 + 0.12, "walnut_wood")
    # Floating upper staircase flight from First Floor up to Rooftop Resort (West wall)
    build_floating_staircase(gal_mb, 0.20, 5.30, FF_Y0, ROOF_Y0)
    scene.add_mesh_node("FF_Gallery_Balustrade_And_Stair", gal_mb, parent=ff_mash_court)

    # 3D Mashrabiya lattice screens lining the courtyard lightwell (South, North, West faces + Studio overlook)
    tile_idx = 0
    for row_y in (FF_Y0 + 1.38, FF_Y0 + 2.00, FF_Y0 + 2.62):
        # South courtyard facade (Z = COURT_Z0)
        for mx in (3.65, 4.30, 4.95, 5.60, 6.25, 6.90, 7.55):
            scene.add_node(
                f"ff_lightwell_mashrabiya_s_{tile_idx}",
                parent=ff_mash_court,
                mesh_index=mash_tile_06_idx,
                translation=(mx, row_y, COURT_Z0 - 0.05),
            )
            tile_idx += 1
        # North courtyard facade (Z = COURT_Z1)
        for mx in (3.65, 4.30, 4.95, 5.60, 6.25, 6.90, 7.55):
            scene.add_node(
                f"ff_lightwell_mashrabiya_n_{tile_idx}",
                parent=ff_mash_court,
                mesh_index=mash_tile_06_idx,
                translation=(mx, row_y, COURT_Z1 + 0.05),
            )
            tile_idx += 1
        # West courtyard facade (X = COURT_X0)
        for mz in (8.30, 9.00, 9.70, 10.40, 11.10, 11.80, 12.40):
            scene.add_node(
                f"ff_lightwell_mashrabiya_w_{tile_idx}",
                parent=ff_mash_court,
                mesh_index=mash_tile_06_idx,
                translation=(COURT_X0 - 0.05, row_y, mz),
                rot_y=math.pi * 0.5,
            )
            tile_idx += 1
    # Work Studio interior Mashrabiya courtyard window (X=7.10..8.30, Z=13.50)
    for wy in (FF_Y0 + 1.45, FF_Y0 + 2.05):
        for wx in (7.40, 8.00):
            scene.add_node(
                f"ff_studio_mashrabiya_win_{tile_idx}",
                parent=ff_mash_court,
                mesh_index=mash_tile_06_idx,
                translation=(wx, wy, 13.50),
            )
            tile_idx += 1

    # First Floor Upper Wall 3D Mashrabiya Screens (أعلى الجدار)
    ff_mash_upper = scene.add_node("FF_Mashrabiya_UpperWalls", parent=ff_node)
    for idx, (mx, mz) in enumerate(
        [
            (4.50, 0.10), (5.10, 0.10),
            (7.10, 0.10), (7.70, 0.10),
            (1.70, 19.90), (2.30, 19.90),
            (5.90, 19.90), (6.50, 19.90),
            (7.90, 19.90), (8.50, 19.90),
        ]
    ):
        scene.add_node(
            f"ff_upper_mashrabiya_{idx}",
            parent=ff_mash_upper,
            mesh_index=mash_tile_06_idx,
            translation=(mx, FF_Y0 + 2.80, mz),
        )

    # Master Bedroom (X: 3.60..9.80, Z: 0.20..6.60)
    mb_bed = MeshBuilder("FF_Master_Bedroom_Mesh")
    # Floating king platform bed against South wall (Z: 0.35..2.55, X: 5.50..7.50)
    mb_bed.add_box(5.70, FF_Y0, 0.55, 7.30, FF_Y0 + 0.16, 2.35, "walnut_wood")
    mb_bed.add_box(5.50, FF_Y0 + 0.16, 0.35, 7.50, FF_Y0 + 0.30, 2.55, "walnut_wood")
    mb_bed.add_box(5.56, FF_Y0 + 0.30, 0.42, 7.44, FF_Y0 + 0.54, 2.50, "linen_cream")
    mb_bed.add_box(5.40, FF_Y0 + 0.28, 0.22, 7.60, FF_Y0 + 1.28, 0.36, "sage_fabric")
    mb_bed.add_box(5.45, FF_Y0 + 1.26, 0.24, 7.55, FF_Y0 + 1.30, 0.30, "warm_led_glow")
    # Pillows & throw
    mb_bed.add_box(5.68, FF_Y0 + 0.54, 0.46, 6.42, FF_Y0 + 0.72, 0.88, "white_wall")
    mb_bed.add_box(6.58, FF_Y0 + 0.54, 0.46, 7.32, FF_Y0 + 0.72, 0.88, "white_wall")
    mb_bed.add_box(5.54, FF_Y0 + 0.54, 1.80, 7.46, FF_Y0 + 0.58, 2.48, "terracotta_accent")
    # Floating nightstands
    for nx0 in (4.85, 7.62):
        mb_bed.add_box(nx0, FF_Y0 + 0.36, 0.24, nx0 + 0.52, FF_Y0 + 0.54, 0.68, "walnut_wood")
        mb_bed.add_cylinder(nx0 + 0.26, FF_Y0 + 0.54, 0.46, 0.08, 0.06, 0.26, 8, "warm_led_glow")
    scene.add_mesh_node("FF_Master_Bedroom", mb_bed, parent=ff_node)

    # Master En-Suite Bathroom (NO MIRROR!)
    m_bath = MeshBuilder("FF_Master_Bathroom_Mesh")
    build_bathroom_fixtures(m_bath, 0.20, 0.20, 3.40, 4.40, FF_Y0, with_tub=True)
    scene.add_mesh_node("FF_Master_Bathroom", m_bath, parent=ff_node)

    # Upper Common Bathroom (NO MIRROR!)
    u_bath = MeshBuilder("FF_Upper_Bathroom_Mesh")
    build_bathroom_fixtures(u_bath, 0.20, 4.60, 2.40, 6.60, FF_Y0, with_tub=False)
    scene.add_mesh_node("FF_Upper_Bathroom", u_bath, parent=ff_node)

    # Second Bedroom (X: 0.20..4.70, Z: 13.60..19.80)
    b2_mb = MeshBuilder("FF_Second_Bedroom_Mesh")
    b2_mb.add_box(2.15, FF_Y0, 17.55, 3.55, FF_Y0 + 0.16, 19.35, "walnut_wood")
    b2_mb.add_box(2.00, FF_Y0 + 0.16, 17.40, 3.70, FF_Y0 + 0.28, 19.55, "walnut_wood")
    b2_mb.add_box(2.06, FF_Y0 + 0.28, 17.45, 3.64, FF_Y0 + 0.50, 19.50, "linen_cream")
    b2_mb.add_box(1.95, FF_Y0 + 0.28, 19.55, 3.75, FF_Y0 + 1.18, 19.72, "navy_accent")
    b2_mb.add_box(2.20, FF_Y0 + 0.50, 19.10, 3.50, FF_Y0 + 0.66, 19.48, "white_wall")
    # Floating study nook desk
    b2_mb.add_box(0.75, FF_Y0 + 0.72, 13.70, 2.15, FF_Y0 + 0.76, 14.32, "light_oak")
    scene.add_mesh_node("FF_Second_Bedroom", b2_mb, parent=ff_node)

    # Dedicated First-Floor Work / Studio / Study Room (غرفة عمل)
    build_work_studio(scene, ff_node, FF_Y0)

    # ==================================================================
    # 3. ROOFTOP RESORT (Y = 7.00 m+, Roof slab Y = 6.75 .. 7.00 m)
    # ==================================================================
    roof_node = scene.add_node("RooftopResort", parent=root)

    roof_struct = MeshBuilder("Roof_Structure_Slab_Parapet_Mesh")
    # Roof slab (0.25 m thick, Y = 6.75..7.00) with courtyard skylight void & stair void
    _add_slab_with_cutouts(roof_struct, FF_Y1, ROOF_Y0, "white_floor", "white_ceiling", True, True)

    # Perimeter 0.20m parapet wall (Y = 7.00..8.10) with travertine coping & recessed LED glow
    par_h = ROOF_Y0 + 1.10
    roof_struct.add_box(0.00, ROOF_Y0, 0.00, FOOTPRINT_X, par_h, WALL_T, "white_wall")
    roof_struct.add_box(0.00, ROOF_Y0, FOOTPRINT_Z - WALL_T, FOOTPRINT_X, par_h, FOOTPRINT_Z, "white_wall")
    roof_struct.add_box(0.00, ROOF_Y0, WALL_T, WALL_T, par_h, FOOTPRINT_Z - WALL_T, "white_wall")
    roof_struct.add_box(FOOTPRINT_X - WALL_T, ROOF_Y0, WALL_T, FOOTPRINT_X, par_h, FOOTPRINT_Z - WALL_T, "white_wall")
    # Coping cap
    roof_struct.add_box(0.00, par_h, 0.00, FOOTPRINT_X, par_h + 0.06, WALL_T, "travertine_stone")
    roof_struct.add_box(0.00, par_h, FOOTPRINT_Z - WALL_T, FOOTPRINT_X, par_h + 0.06, FOOTPRINT_Z, "travertine_stone")
    roof_struct.add_box(0.00, par_h, WALL_T, WALL_T, par_h + 0.06, FOOTPRINT_Z - WALL_T, "travertine_stone")
    roof_struct.add_box(FOOTPRINT_X - WALL_T, par_h, WALL_T, FOOTPRINT_X, par_h + 0.06, FOOTPRINT_Z - WALL_T, "travertine_stone")
    # Courtyard skylight safety balustrade on roof (clear glass + travertine curb)
    roof_struct.add_box(COURT_X0 - 0.14, ROOF_Y0, COURT_Z0 - 0.14, COURT_X1 + 0.04, ROOF_Y0 + 0.30, COURT_Z0, "travertine_stone")
    roof_struct.add_box(COURT_X0 - 0.14, ROOF_Y0, COURT_Z1, COURT_X1 + 0.04, ROOF_Y0 + 0.30, COURT_Z1 + 0.14, "travertine_stone")
    roof_struct.add_box(COURT_X0 - 0.14, ROOF_Y0, COURT_Z0, COURT_X0, ROOF_Y0 + 0.30, COURT_Z1, "travertine_stone")
    roof_struct.add_box(COURT_X0 - 0.08, ROOF_Y0 + 0.30, COURT_Z0 - 0.08, COURT_X1, ROOF_Y0 + 1.08, COURT_Z0 - 0.05, "clear_glass")
    roof_struct.add_box(COURT_X0 - 0.08, ROOF_Y0 + 0.30, COURT_Z1 + 0.05, COURT_X1, ROOF_Y0 + 1.08, COURT_Z1 + 0.08, "clear_glass")
    roof_struct.add_box(COURT_X0 - 0.08, ROOF_Y0 + 0.30, COURT_Z0, COURT_X0 - 0.05, ROOF_Y0 + 1.08, COURT_Z1, "clear_glass")

    scene.add_mesh_node("Roof_Structure_Slab_Parapet", roof_struct, parent=roof_node)

    # Rooftop Stair Access Pavilion with standard human-scale door (0.90 x 2.15)
    pav_node = scene.add_node("Roof_Access_Pavilion", parent=roof_node)
    pav_mb = MeshBuilder("Roof_Access_Pavilion_Mesh")
    pav_top = ROOF_Y0 + 2.55
    pav_mb.add_box(0.20, ROOF_Y0, 5.10, 2.30, pav_top, 5.30, "white_wall")
    pav_mb.add_box(0.20, ROOF_Y0, 10.10, 2.30, pav_top, 10.30, "white_wall")
    pav_mb.add_box(0.00, ROOF_Y0, 5.10, 0.20, pav_top, 10.30, "white_wall")
    pav_mb.add_wall_with_openings(
        "z",
        2.10,
        2.30,
        5.30,
        10.10,
        ROOF_Y0,
        pav_top,
        openings=[(8.60, 9.50, ROOF_Y0, ROOF_Y0 + 2.15)],  # Roof access door (0.90 x 2.15)
        mat="white_wall",
    )
    pav_mb.add_box(0.00, pav_top, 5.10, 2.35, pav_top + 0.18, 10.30, "travertine_stone")
    scene.add_mesh_node("Roof_Access_Pavilion_Shell", pav_mb, parent=pav_node)
    scene.add_node("door_roof_access", parent=pav_node, mesh_index=door_room_z_idx, translation=(2.20, ROOF_Y0, 9.05))

    # Shaded Islamic Geometric Pergola / Mashrabiya Canopy (South Resort Terrace X=2.20..8.60, Z=1.70..6.70)
    perg_node = scene.add_node("Roof_Pergola_Mashrabiya", parent=roof_node)
    perg_mb = MeshBuilder("Roof_Pergola_Frame_Mesh")
    perg_h = ROOF_Y0 + 2.65
    # 6 architectural walnut-clad steel columns
    for px in (2.30, 8.50):
        for pz in (1.80, 4.25, 6.60):
            perg_mb.add_box(px - 0.08, ROOF_Y0, pz - 0.08, px + 0.08, perg_h, pz + 0.08, "walnut_wood")
    # Overhead primary & cross beams
    for px in (2.30, 8.50):
        perg_mb.add_box(px - 0.09, perg_h - 0.14, 1.72, px + 0.09, perg_h + 0.04, 6.68, "walnut_wood")
    for pz in (1.80, 3.00, 4.25, 5.45, 6.60):
        perg_mb.add_box(2.22, perg_h - 0.12, pz - 0.07, 8.58, perg_h + 0.04, pz + 0.07, "walnut_wood")
    scene.add_mesh_node("Roof_Pergola_Structure", perg_mb, parent=perg_node)

    # Overhead 3D Mashrabiya shade panels (rotated horizontal on X axis: quat [sin(pi/4), 0, 0, cos(pi/4)])
    q_horiz = [math.sin(math.pi * 0.25), 0.0, 0.0, math.cos(math.pi * 0.25)]
    p_idx = 0
    for px in (3.00, 4.20, 5.40, 6.60, 7.80):
        for pz in (2.40, 3.62, 4.85, 6.02):
            scene.add_node(
                f"roof_pergola_mashrabiya_{p_idx}",
                parent=perg_node,
                mesh_index=mash_tile_pergola_idx,
                translation=(px, perg_h + 0.02, pz),
                rotation=q_horiz,
            )
            p_idx += 1

    # Lush Planted Perimeter & Raised Garden Beds (السطح فيه زرع وجمال كأنه منتجع)
    gard_node = scene.add_node("Roof_Garden_Planters", parent=roof_node)
    gard_mb = MeshBuilder("Roof_Raised_Planters_Mesh")
    roof_planters = [
        (0.25, 0.25, 9.75, 1.35),  # South panoramic planter
        (0.25, 18.65, 9.75, 19.75),  # North panoramic planter
        (8.75, 1.45, 9.75, 7.60),  # East lounge planter
        (8.75, 13.00, 9.75, 18.55),  # East north terrace planter
        (0.25, 1.45, 1.35, 4.95),  # West south planter
        (0.25, 10.45, 1.35, 18.55),  # West north planter
    ]
    for px0, pz0, px1, pz1 in roof_planters:
        gard_mb.add_box(px0, ROOF_Y0, pz0, px1, ROOF_Y0 + 0.48, pz1, "travertine_stone")
        gard_mb.add_box(px0 + 0.08, ROOF_Y0 + 0.42, pz0 + 0.08, px1 - 0.08, ROOF_Y0 + 0.50, pz1 - 0.08, "garden_soil")
    scene.add_mesh_node("Roof_Raised_Planters", gard_mb, parent=gard_node)

    # Populate Rooftop Resort with Palms, Olive/Citrus Trees & Flowering Shrubs (strictly within X in [0..10], Z in [0..20])
    palm_spots = [(1.30, 1.25), (8.70, 1.25), (1.30, 18.75), (8.70, 18.75)]
    for i, (tx, tz) in enumerate(palm_spots):
        scene.add_node(f"roof_palm_{i}", parent=gard_node, mesh_index=tree_palm_idx, translation=(tx, ROOF_Y0 + 0.48, tz), rot_y=i * 0.8)

    olive_spots = [(5.00, 1.05), (5.00, 18.95), (9.05, 4.20), (9.05, 15.80), (0.95, 14.50)]
    for i, (tx, tz) in enumerate(olive_spots):
        scene.add_node(f"roof_olive_{i}", parent=gard_node, mesh_index=tree_olive_idx, translation=(tx, ROOF_Y0 + 0.48, tz), rot_y=i * 1.1)

    shrub_spots = [
        (2.80, 0.80, True), (7.20, 0.80, True),
        (2.80, 19.20, True), (7.20, 19.20, True),
        (9.25, 2.40, False), (9.25, 6.20, True),
        (9.25, 13.90, True), (9.25, 17.50, False),
        (0.80, 2.60, True), (0.80, 3.90, False),
        (0.80, 11.60, True), (0.80, 16.90, True),
    ]
    for i, (sx, sz, flowering) in enumerate(shrub_spots):
        m_idx = shrub_flower_idx if flowering else shrub_green_idx
        scene.add_node(f"roof_shrub_{i}", parent=gard_node, mesh_index=m_idx, translation=(sx, ROOF_Y0 + 0.48, sz), rot_y=i * 0.6)

    # Rooftop Resort Lounge Seating, Coffee Table & Sun Loungers
    lounge_mb = MeshBuilder("Roof_Resort_Lounge_Mesh")
    # Shaded resort U-lounge under pergola (X: 3.10..7.70, Z: 2.30..5.90)
    lounge_mb.add_box(3.30, ROOF_Y0, 2.35, 7.50, ROOF_Y0 + 0.24, 3.25, "light_oak")
    lounge_mb.add_box(3.34, ROOF_Y0 + 0.24, 2.42, 7.46, ROOF_Y0 + 0.44, 3.22, "linen_cream")
    lounge_mb.add_box(3.30, ROOF_Y0 + 0.24, 2.32, 7.50, ROOF_Y0 + 0.78, 2.48, "linen_cream")
    lounge_mb.add_box(6.60, ROOF_Y0, 3.25, 7.50, ROOF_Y0 + 0.24, 5.75, "light_oak")
    lounge_mb.add_box(6.62, ROOF_Y0 + 0.24, 3.25, 7.42, ROOF_Y0 + 0.44, 5.72, "linen_cream")
    lounge_mb.add_box(7.36, ROOF_Y0 + 0.24, 3.25, 7.52, ROOF_Y0 + 0.78, 5.75, "linen_cream")
    # Resort travertine coffee table
    lounge_mb.add_box(4.45, ROOF_Y0, 3.95, 5.95, ROOF_Y0 + 0.34, 5.05, "travertine_stone")
    # North Resort Sun Deck Daybeds / Loungers (Z: 14.80..17.20)
    for lx in (2.50, 4.10, 5.70):
        lounge_mb.add_box(lx, ROOF_Y0, 14.90, lx + 0.85, ROOF_Y0 + 0.28, 16.95, "light_oak")
        lounge_mb.add_box(lx + 0.04, ROOF_Y0 + 0.28, 14.96, lx + 0.81, ROOF_Y0 + 0.40, 16.90, "linen_cream")
        lounge_mb.add_box(lx + 0.04, ROOF_Y0 + 0.40, 16.45, lx + 0.81, ROOF_Y0 + 0.68, 16.90, "sage_fabric")
    scene.add_mesh_node("Roof_Resort_Lounge", lounge_mb, parent=roof_node)

    # Subtle Rooftop Water Feature (North-East reflecting basin with stepped spillway)
    rwf_mb = MeshBuilder("Roof_Water_Feature_Mesh")
    rwf_mb.add_box(7.00, ROOF_Y0, 14.50, 8.45, ROOF_Y0 + 0.40, 17.40, "travertine_stone")
    rwf_mb.add_box(7.14, ROOF_Y0 + 0.26, 14.64, 8.31, ROOF_Y0 + 0.34, 17.26, "ceramic_turquoise")
    rwf_mb.add_box(7.14, ROOF_Y0 + 0.34, 14.64, 8.31, ROOF_Y0 + 0.39, 17.26, "flowing_water")
    rwf_mb.add_box(8.18, ROOF_Y0 + 0.38, 15.40, 8.42, ROOF_Y0 + 0.85, 16.50, "travertine_stone")
    rwf_mb.add_box(8.14, ROOF_Y0 + 0.38, 15.52, 8.18, ROOF_Y0 + 0.78, 16.38, "flowing_water")
    scene.add_mesh_node("Roof_Water_Feature", rwf_mb, parent=roof_node)

    # Warm Architectural Lanterns & Pathway Bollards across Rooftop Resort
    lant_node = scene.add_node("Roof_Lanterns_Bollards", parent=roof_node)
    lantern_spots = [
        (2.10, 1.80), (8.40, 1.80),
        (2.10, 6.80), (8.40, 6.80),
        (2.10, 13.80), (8.40, 13.80),
        (2.10, 18.10), (8.40, 18.10),
    ]
    for i, (lx, lz) in enumerate(lantern_spots):
        scene.add_node(f"roof_lantern_{i}", parent=lant_node, mesh_index=lantern_idx, translation=(lx, ROOF_Y0, lz))

    # ==================================================================
    # 4. BADGIR WINDCATCHER TOWER (بادجير — full vertical multi-flue tower)
    # ==================================================================
    badgir_mb = MeshBuilder("Badgir_Windcatcher_Tower_Mesh")
    bx0, bx1 = BADGIR_X0, BADGIR_X1  # 8.40 .. 9.80
    bz0, bz1 = BADGIR_Z0, BADGIR_Z1  # 9.00 .. 11.60
    bt = 0.20  # 20 cm wall thickness
    tower_top = 11.20
    intake_y0 = 9.00
    intake_y1 = 10.65

    # Vertical shaft enclosure from Y=0.00 to Y=9.00 (West face open at GF for courtyard cooling arch)
    # South wall of shaft (Z = bz0 .. bz0+bt)
    badgir_mb.add_box(bx0, GF_Y0, bz0, bx1, intake_y0, bz0 + bt, "sandstone_masonry")
    # North wall of shaft (Z = bz1-bt .. bz1)
    badgir_mb.add_box(bx0, GF_Y0, bz1 - bt, bx1, intake_y0, bz1, "sandstone_masonry")
    # East wall of shaft (inside exterior wall X = bx1-bt .. bx1)
    badgir_mb.add_box(bx1 - bt, GF_Y0, bz0 + bt, bx1, intake_y0, bz1 - bt, "sandstone_masonry")
    # West wall of shaft above GF cooling arch (Y = GF_Y1 .. intake_y0)
    badgir_mb.add_box(bx0, GF_Y1, bz0 + bt, bx0 + bt, intake_y0, bz1 - bt, "sandstone_masonry")

    # Internal multi-flue dividing baffles (X-partition dividing tower into 4 aerodynamic wind flues!)
    bmx = (bx0 + bx1) * 0.5
    bmz = (bz0 + bz1) * 0.5
    badgir_mb.add_box(bmx - 0.05, GF_Y1, bz0 + bt, bmx + 0.05, intake_y1, bz1 - bt, "travertine_stone")
    badgir_mb.add_box(bx0 + bt, GF_Y1, bmz - 0.05, bx1 - bt, intake_y1, bmz + 0.05, "travertine_stone")

    # Rooftop Windcatcher Intake Zone (Y = 9.00 .. 10.65): 4 corner piers + angled walnut louvers on all 4 sides
    for cx0 in (bx0, bx1 - bt):
        for cz0 in (bz0, bz1 - bt):
            badgir_mb.add_box(cx0, intake_y0, cz0, cx0 + bt, intake_y1, cz0 + bt, "sandstone_masonry")
    # Intermediate mullions on West & East long faces
    badgir_mb.add_box(bx0, intake_y0, bmz - 0.07, bx0 + bt, intake_y1, bmz + 0.07, "sandstone_masonry")
    badgir_mb.add_box(bx1 - bt, intake_y0, bmz - 0.07, bx1, intake_y1, bmz + 0.07, "sandstone_masonry")

    # Horizontal louvered wind-intake slats on all 4 faces
    num_louvers = 7
    for i in range(num_louvers):
        ly = intake_y0 + 0.16 + i * ((intake_y1 - intake_y0 - 0.32) / (num_louvers - 1))
        # West & East louvers
        badgir_mb.add_box(bx0 + 0.03, ly, bz0 + bt, bx0 + bt - 0.03, ly + 0.045, bz1 - bt, "walnut_wood")
        badgir_mb.add_box(bx1 - bt + 0.03, ly, bz0 + bt, bx1 - 0.03, ly + 0.045, bz1 - bt, "walnut_wood")
        # South & North louvers
        badgir_mb.add_box(bx0 + bt, ly, bz0 + 0.03, bx1 - bt, ly + 0.045, bz0 + bt - 0.03, "walnut_wood")
        badgir_mb.add_box(bx0 + bt, ly, bz1 - bt + 0.03, bx1 - bt, ly + 0.045, bz1 - 0.03, "walnut_wood")

    # Stepped Islamic Cornice & Crown Cap (Y = 10.65 .. 11.20, kept strictly <= X=10.0!)
    badgir_mb.add_box(bx0 - 0.08, intake_y1, bz0 - 0.08, min(bx1 + 0.08, FOOTPRINT_X), intake_y1 + 0.22, bz1 + 0.08, "sandstone_masonry")
    badgir_mb.add_box(bx0 - 0.14, intake_y1 + 0.22, bz0 - 0.14, min(bx1 + 0.14, FOOTPRINT_X), intake_y1 + 0.38, bz1 + 0.14, "travertine_stone")
    badgir_mb.add_box(bx0 - 0.04, intake_y1 + 0.38, bz0 - 0.04, min(bx1 + 0.04, FOOTPRINT_X), tower_top, bz1 + 0.04, "walnut_wood")

    scene.add_mesh_node("Badgir_Windcatcher_Tower", badgir_mb, parent=root)

    return scene


def generate_glb(output_path: Path | None = None) -> Path:
    """Generate the binary glTF 2.0 (.glb) file and return its path."""
    target = output_path or (_THIS_DIR / "islamic_house_200m.glb")
    scene = build_islamic_house_scene()
    byte_count = scene.write_glb(target)
    print(f"Generated {target} ({byte_count / (1024 * 1024):.2f} MB, {byte_count:,} bytes)")
    return target


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    generate_glb(out)
