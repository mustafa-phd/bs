#!/usr/bin/env python3
"""Procedural architectural glTF 2.0 (.glb) generator for a 200 m² Islamic House (v2).

Specifications (v2 Attached-Wall Arab/Iraqi Plot):
- Footprint: 200.0 m² (10.0 m × 20.0 m, X in [0.0, 10.0], Z in [0.0, 20.0])
- Attached-wall plot: West (X=0.0..0.20), East (X=9.80..10.0), and North/Rear (Z=19.80..20.0)
  are SOLID attached party walls with ZERO exterior windows/openings and ZERO rear setback.
- Single open facade: South/Front (Z=0.0) with External Front Garden setback (Z=0.0..4.20 m),
  octagonal Islamic fountain, External WC & External Washbasin.
- Enclosed house massing: Z=4.20..20.00 m around a central open-to-sky Internal Arab Courtyard.
- Levels:
    - Ground Floor: floor top Y = 0.00 m, clear wall height = 3.25 m (Y = 0.00..3.25 m)
    - Intermediate Slab: 0.25 m (Y = 3.25..3.50 m)
    - First Floor: floor top Y = 3.50 m, clear wall height = 3.25 m (Y = 3.50..6.75 m)
    - Roof Slab: 0.25 m (Y = 6.75..7.00 m) + Rooftop Resort + Badgir Windcatcher Tower
- Structural wall thickness: 0.20 m (20 cm), semi-transparent white_wall (BLEND, alpha=0.32)
- Unified opaque white architectural floor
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
    build_safety_lock_door_mesh,
    build_salsabil_rill,
    build_shared_dining_chair_mesh,
    build_shared_lantern_mesh,
    build_shared_shrub_mesh,
    build_shared_tree_mesh,
    build_standard_door_mesh,
    build_washbasin_station,
    build_wc_fixture,
    build_work_studio,
)

# Exact Architectural Constants (meters)
FOOTPRINT_X = 10.0
FOOTPRINT_Z = 20.0
FRONT_GARDEN_Z = 4.20  # Open-to-sky front setback Z in [0.00, 4.20]
WALL_T = 0.20
SLAB_T = 0.25
FLOOR_CLEAR_H = 3.25

GF_Y0 = 0.00
GF_Y1 = GF_Y0 + FLOOR_CLEAR_H  # 3.25
FF_Y0 = GF_Y1 + SLAB_T  # 3.50
FF_Y1 = FF_Y0 + FLOOR_CLEAR_H  # 6.75
ROOF_Y0 = FF_Y1 + SLAB_T  # 7.00

# Central Internal Arab Courtyard / Lightwell opening (open to sky across GF, FF, and Roof)
COURT_X0, COURT_X1 = 3.20, 8.40
COURT_Z0, COURT_Z1 = 9.60, 14.60

# Badgir Windcatcher Shaft footprint (East edge of courtyard, inside solid East party wall X=9.80)
BADGIR_X0, BADGIR_X1 = 8.40, 9.80
BADGIR_Z0, BADGIR_Z1 = 10.80, 13.40


def _add_slab_with_cutouts(
    mb: MeshBuilder,
    y0: float,
    y1: float,
    mat_top: str,
    mat_body: str,
    z_start: float,
    cut_courtyard: bool,
    cut_stair: bool,
) -> None:
    """Build structural slab spanning X=[0,10], Z=[z_start,20] with courtyard & stair voids."""
    rects: list[tuple[float, float, float, float]] = []
    if not cut_courtyard and not cut_stair:
        rects.append((0.0, z_start, FOOTPRINT_X, FOOTPRINT_Z))
    else:
        # Front house strip (Z: z_start .. 9.30)
        rects.append((0.0, z_start, FOOTPRINT_X, 9.30))
        # Narrow band before courtyard (Z: 9.30 .. 9.60) with stair void on West (X: 0.20..1.45)
        if cut_stair:
            rects.append((0.0, 9.30, 0.20, COURT_Z0))
            rects.append((1.45, 9.30, FOOTPRINT_X, COURT_Z0))
        else:
            rects.append((0.0, 9.30, FOOTPRINT_X, COURT_Z0))
        # Courtyard band (Z: 9.60 .. 14.60)
        if cut_stair:
            rects.append((0.0, COURT_Z0, 0.20, 14.15))
            rects.append((1.45, COURT_Z0, COURT_X0, 14.15))
            rects.append((0.0, 14.15, COURT_X0, COURT_Z1))
        else:
            rects.append((0.0, COURT_Z0, COURT_X0, COURT_Z1))
        # East strip beside courtyard (excluding Badgir shaft Z=10.80..13.40)
        rects.append((COURT_X1, COURT_Z0, FOOTPRINT_X, BADGIR_Z0))
        rects.append((COURT_X1, BADGIR_Z1, FOOTPRINT_X, COURT_Z1))
        rects.append((BADGIR_X1, BADGIR_Z0, FOOTPRINT_X, BADGIR_Z1))
        # Rear/North full strip (Z: 14.60 .. 20.00)
        rects.append((0.0, COURT_Z1, FOOTPRINT_X, FOOTPRINT_Z))

    for x0, z0, x1, z1 in rects:
        if x1 - x0 < 1e-4 or z1 - z0 < 1e-4:
            continue
        mb.add_box(x0, y0, z0, x1, y1 - 0.02, z1, mat_body)
        mb.add_box(x0, y1 - 0.02, z0, x1, y1, z1, mat_top)


def _add_optical_illusion_layer(
    mb: MeshBuilder,
    y_floor: float,
    y_ceil: float,
    is_ground: bool,
) -> None:
    """Build genuine architectural optical-illusion spatial expansion elements (ZERO mirrors).

    All clerestory/transom slits are placed strictly on the South open facade or internal
    courtyard walls (NEVER on the 3 solid attached party walls West/East/North).
    """
    # 1. Shadow-gap recessed baseboards along main longitudinal interior walls (floating-wall illusion)
    sg_h = 0.04
    mb.add_box(0.20, y_floor, 4.40, 0.225, y_floor + sg_h, 19.80, "shadow_gap")
    mb.add_box(9.775, y_floor, 4.40, 9.80, y_floor + sg_h, BADGIR_Z0 - 0.05, "shadow_gap")
    mb.add_box(9.775, y_floor, BADGIR_Z1 + 0.05, 9.80, y_floor + sg_h, 19.80, "shadow_gap")

    # 2. Recessed perimeter ceiling coves with warm indirect LED strips (floating ceiling illusion)
    cove_y0 = y_ceil - 0.09
    cove_y1 = y_ceil - 0.02
    for z0, z1 in ((4.55, 9.25), (14.95, 19.65)):
        mb.add_box(0.35, cove_y0, z0, 9.65, cove_y1, z0 + 0.05, "warm_led_glow")
        mb.add_box(0.35, cove_y0, z1 - 0.05, 9.65, cove_y1, z1, "warm_led_glow")
        mb.add_box(0.35, cove_y0, z0, 0.40, cove_y1, z1, "warm_led_glow")
        mb.add_box(9.60, cove_y0, z0, 9.65, cove_y1, z1, "warm_led_glow")

    # 3. Continuous linear floor & ceiling brass sightline inlays along the longitudinal axis
    if is_ground:
        for ix in (3.65, 5.15):
            mb.add_box(ix - 0.014, y_floor + 0.001, 4.50, ix + 0.014, y_floor + 0.006, 19.50, "brushed_brass")
            mb.add_box(ix - 0.016, y_ceil - 0.022, 4.50, ix + 0.016, y_ceil - 0.004, 9.35, "brushed_brass")
            mb.add_box(ix - 0.016, y_ceil - 0.022, 14.85, ix + 0.016, y_ceil - 0.004, 19.50, "brushed_brass")
    else:
        mb.add_box(2.85, y_floor + 0.001, 9.00, 2.88, y_floor + 0.006, 15.00, "brushed_brass")

    # 4. Frameless upper clerestory / transom borrowed-daylight slits (ONLY on South open facade & courtyard walls!)
    cl_y0, cl_y1 = y_ceil - 0.34, y_ceil - 0.10
    if is_ground:
        # South open facade clerestory ribbon above windows
        mb.add_box(2.25, cl_y0, FRONT_GARDEN_Z + 0.08, 4.25, cl_y1, FRONT_GARDEN_Z + 0.12, "clear_glass")
        mb.add_box(6.70, cl_y0, FRONT_GARDEN_Z + 0.08, 9.10, cl_y1, FRONT_GARDEN_Z + 0.12, "clear_glass")
        # Internal courtyard clerestory transom above Diwan & Kitchen courtyard walls
        mb.add_box(5.40, cl_y0, 9.48, 7.80, cl_y1, 9.52, "clear_glass")
        mb.add_box(6.40, cl_y0, 14.68, 8.20, cl_y1, 14.72, "clear_glass")
    else:
        # First floor South facade & internal courtyard clerestory slits
        mb.add_box(4.10, cl_y0, FRONT_GARDEN_Z + 0.08, 6.30, cl_y1, FRONT_GARDEN_Z + 0.12, "clear_glass")
        mb.add_box(7.00, cl_y0, FRONT_GARDEN_Z + 0.08, 9.20, cl_y1, FRONT_GARDEN_Z + 0.12, "clear_glass")
        mb.add_box(5.60, cl_y0, 8.88, 7.80, cl_y1, 8.92, "clear_glass")
        mb.add_box(6.90, cl_y0, 15.08, 9.10, cl_y1, 15.12, "clear_glass")

    # 5. Recessed wall niches & flush built-in architectural alcoves (zero room protrusion)
    if is_ground:
        # Diwan East party wall recessed illuminated display niches (Z: 5.20..8.60)
        for nz in (5.65, 6.95, 8.25):
            mb.add_box(9.62, y_floor + 0.85, nz - 0.44, 9.79, y_floor + 2.35, nz + 0.44, "travertine_stone")
            for sy in (1.28, 1.72, 2.12):
                mb.add_box(9.62, y_floor + sy, nz - 0.40, 9.78, y_floor + sy + 0.028, nz + 0.40, "walnut_wood")
            mb.add_box(9.64, y_floor + 2.31, nz - 0.38, 9.72, y_floor + 2.34, nz + 0.38, "warm_led_glow")
    else:
        # Master bedroom flush recessed wardrobe built along East party wall (Z: 5.00..8.40)
        mb.add_box(9.38, y_floor, 5.00, 9.79, y_floor + 3.05, 8.40, "white_cabinet")
        for wz in (5.04, 5.88, 6.72, 7.56):
            mb.add_box(9.35, y_floor + 0.03, wz, 9.38, y_floor + 3.00, wz + 0.80, "light_oak")
            mb.add_box(9.335, y_floor + 1.05, wz + 0.72, 9.35, y_floor + 1.48, wz + 0.74, "brushed_brass")
        # Second bedroom flush recessed wardrobe along West party wall (Z: 16.00..19.00)
        mb.add_box(0.21, y_floor, 16.00, 0.62, y_floor + 3.05, 19.00, "white_cabinet")
        for wz in (16.04, 17.04, 18.04):
            mb.add_box(0.62, y_floor + 0.03, wz, 0.65, y_floor + 3.00, wz + 0.92, "light_oak")


def build_islamic_house_scene() -> GLTFScene:
    """Assemble the complete v2 200 m² attached-wall Islamic house scene."""
    materials = build_architectural_materials()
    asset_extras = {
        "project": "Islamic House 200 m² (v2 Attached-Wall Arab Residence)",
        "version": "2.0",
        "footprint_m": [FOOTPRINT_X, FOOTPRINT_Z],
        "footprint_area_m2": FOOTPRINT_X * FOOTPRINT_Z,
        "floor_clear_height_m": FLOOR_CLEAR_H,
        "wall_thickness_m": WALL_T,
        "slab_thickness_m": SLAB_T,
        "front_garden_setback_z_m": FRONT_GARDEN_Z,
        "attached_party_walls": ["west", "east", "north"],
        "open_facades": ["south"],
        "rear_setback_m": 0.0,
        "wall_transparency_alpha": 0.32,
        "mirrors_count": 0,
        "door_scale_policy": "human_scale_only_0.85_to_1.00m_x_2.10_to_2.20m",
        "optical_illusions": [
            "open_axial_sightlines_without_partitions",
            "unified_white_floor_and_wall_continuity",
            "recessed_wall_niches_shelves_and_flush_cabinets",
            "shadow_gap_baseboards_and_indirect_ceiling_coves",
            "continuous_linear_floor_and_ceiling_sightline_inlays",
            "frameless_upper_clerestory_light_slits_south_and_courtyard",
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

    star_medallion_sm = MeshBuilder("Shared_Islamic_Star_Medallion_Sm")
    star_medallion_sm.add_islamic_star_medallion(0.24, 0.04, "travertine_stone", "brushed_brass")
    star_medallion_sm_idx = scene.register_mesh(star_medallion_sm)

    star_medallion_lg = MeshBuilder("Shared_Islamic_Star_Medallion_Lg")
    star_medallion_lg.add_islamic_star_medallion(0.42, 0.05, "travertine_stone", "brushed_brass")
    star_medallion_lg_idx = scene.register_mesh(star_medallion_lg)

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
    door_roof_safety_idx = scene.register_mesh(
        build_safety_lock_door_mesh("Door_Roof_Safety_Lock_090x215", 0.90, 2.15, WALL_T, "z")
    )

    # ==================================================================
    # 1. GROUND FLOOR (Y = 0.00 .. 3.25 m)
    # ==================================================================
    gf_node = scene.add_node("GroundFloor", parent=root)

    gf_struct = MeshBuilder("GF_Structure_Slabs_Walls_Mesh")
    # Ground plot slab (Y = -0.25 .. 0.00, full 10x20m plot, top is unified white floor at Y = 0.00)
    _add_slab_with_cutouts(gf_struct, -SLAB_T, GF_Y0, "white_floor", "travertine_stone", 0.0, False, False)

    # --- A. External Front Garden Perimeter Privacy Walls (Z = 0.00 .. 4.20) ---
    garden_wall_h = 2.20
    # South front street boundary wall (Z = 0.00..0.20) with standard entry gate (X=2.10..3.05)
    gf_struct.add_wall_with_openings(
        "x",
        0.00,
        WALL_T,
        0.00,
        FOOTPRINT_X,
        GF_Y0,
        garden_wall_h,
        openings=[(2.10, 3.05, GF_Y0, 2.15)],  # Front garden gate (0.95 x 2.15)
        mat="white_wall",
    )
    gf_struct.add_box(0.00, garden_wall_h, 0.00, FOOTPRINT_X, garden_wall_h + 0.06, WALL_T, "travertine_stone")
    # West & East front garden boundary party walls (SOLID, Z = 0.20..4.20)
    gf_struct.add_box(0.00, GF_Y0, WALL_T, WALL_T, garden_wall_h, FRONT_GARDEN_Z, "white_wall")
    gf_struct.add_box(0.00, garden_wall_h, WALL_T, WALL_T, garden_wall_h + 0.06, FRONT_GARDEN_Z, "travertine_stone")
    gf_struct.add_box(FOOTPRINT_X - WALL_T, GF_Y0, WALL_T, FOOTPRINT_X, garden_wall_h, FRONT_GARDEN_Z, "white_wall")
    gf_struct.add_box(
        FOOTPRINT_X - WALL_T, garden_wall_h, WALL_T, FOOTPRINT_X, garden_wall_h + 0.06, FRONT_GARDEN_Z, "travertine_stone"
    )

    # --- B. Main House Exterior 0.20m Structural Walls (Z = 4.20 .. 20.00, Y = 0.00 .. 3.25) ---
    # 1. SOLID ATTACHED PARTY WALLS (ZERO openings/windows/clerestory!)
    # West party wall (X = 0.00..0.20, Z = 4.20..20.00)
    gf_struct.add_box(0.00, GF_Y0, FRONT_GARDEN_Z, WALL_T, GF_Y1, FOOTPRINT_Z, "white_wall")
    # East party wall (X = 9.80..10.00, Z = 4.20..20.00)
    gf_struct.add_box(FOOTPRINT_X - WALL_T, GF_Y0, FRONT_GARDEN_Z, FOOTPRINT_X, GF_Y1, FOOTPRINT_Z, "white_wall")
    # North/Rear party wall (Z = 19.80..20.00, X = 0.20..9.80) — ZERO rear setback!
    gf_struct.add_box(WALL_T, GF_Y0, FOOTPRINT_Z - WALL_T, FOOTPRINT_X - WALL_T, GF_Y1, FOOTPRINT_Z, "white_wall")

    # 2. ONLY OPEN FACADE: South Front Facade (Z = 4.20..4.40, X = 0.20..9.80)
    gf_struct.add_wall_with_openings(
        "x",
        FRONT_GARDEN_Z,
        FRONT_GARDEN_Z + WALL_T,
        WALL_T,
        FOOTPRINT_X - WALL_T,
        GF_Y0,
        GF_Y1,
        openings=[
            (0.90, 1.85, GF_Y0, 2.15),  # Main house entrance door (0.95 x 2.15)
            (0.80, 2.00, 2.50, 3.10),  # Upper Mashrabiya screen above main entry
            (2.25, 4.25, 0.55, 2.65),  # Large panoramic Reception Hall front window (2.00 x 2.10)
            (2.25, 4.25, 2.91, 3.15),  # Clerestory daylight ribbon
            (5.05, 6.00, GF_Y0, 2.15),  # Diwan external door from front garden (0.95 x 2.15)
            (4.95, 6.15, 2.50, 3.10),  # Upper Mashrabiya screen above Diwan external entry
            (6.70, 9.10, 0.55, 2.65),  # Large panoramic Diwan front window (2.40 x 2.10)
            (6.70, 9.10, 2.91, 3.15),  # Clerestory daylight ribbon
        ],
        mat="white_wall",
    )

    # --- C. Ground Floor Interior 0.20m Structural Walls ---
    # Diwan West wall separating Diwan (X=4.80..9.80) from Reception Hall (X=0.20..4.60)
    gf_struct.add_wall_with_openings(
        "z",
        4.60,
        4.80,
        FRONT_GARDEN_Z + WALL_T,
        9.40,
        GF_Y0,
        GF_Y1,
        openings=[(7.70, 8.60, GF_Y0, 2.15)],  # Diwan internal door into Reception Hall (0.90 x 2.15)
        mat="white_wall",
    )
    # Diwan North wall facing Internal Courtyard (Z = 9.40..9.60, X = 4.60..9.80) with large courtyard window
    gf_struct.add_wall_with_openings(
        "x",
        9.40,
        9.60,
        4.60,
        FOOTPRINT_X - WALL_T,
        GF_Y0,
        GF_Y1,
        openings=[
            (5.40, 7.80, 0.55, 2.65),  # Large Diwan courtyard window (2.40 x 2.10)
            (5.40, 7.80, 2.91, 3.15),  # Clerestory slit
        ],
        mat="white_wall",
    )
    # Kitchen South wall facing Internal Courtyard (Z = 14.60..14.80, X = 6.10..9.80) with large courtyard window
    gf_struct.add_wall_with_openings(
        "x",
        14.60,
        14.80,
        6.10,
        FOOTPRINT_X - WALL_T,
        GF_Y0,
        GF_Y1,
        openings=[
            (6.40, 8.20, 0.90, 2.75),  # Large Kitchen courtyard window (1.80 x 1.85)
            (6.40, 8.20, 2.91, 3.15),  # Clerestory slit
        ],
        mat="white_wall",
    )
    # Internal WC enclosure (X = 0.20..1.85, Z = 15.80..17.50)
    gf_struct.add_box(WALL_T, GF_Y0, 15.80, 1.85, GF_Y1, 16.00, "white_wall")
    gf_struct.add_box(WALL_T, GF_Y0, 17.30, 2.70, GF_Y1, 17.50, "white_wall")
    gf_struct.add_wall_with_openings(
        "z",
        1.65,
        1.85,
        16.00,
        17.30,
        GF_Y0,
        GF_Y1,
        openings=[(16.15, 17.00, GF_Y0, 2.15)],  # Internal WC door (0.85 x 2.15)
        mat="white_wall",
    )
    # Ground Floor Bathroom enclosure (X = 0.20..2.70, Z = 17.50..19.80)
    gf_struct.add_wall_with_openings(
        "z",
        2.50,
        2.70,
        17.50,
        FOOTPRINT_Z - WALL_T,
        GF_Y0,
        GF_Y1,
        openings=[(18.10, 18.95, GF_Y0, 2.15)],  # GF Bathroom door (0.85 x 2.15)
        mat="white_wall",
    )

    scene.add_mesh_node("GF_Structure_Slabs_Walls", gf_struct, parent=gf_node)

    # Ground Floor Optical Illusions
    gf_opt = MeshBuilder("GF_OpticalIllusions_Mesh")
    _add_optical_illusion_layer(gf_opt, GF_Y0, GF_Y1, is_ground=True)
    scene.add_mesh_node("GF_OpticalIllusions", gf_opt, parent=gf_node)

    # Ground Floor Large Architectural Windows (ONLY on South front facade & internal courtyard!)
    gf_win_mb = MeshBuilder("GF_Large_Windows_Mesh")
    gf_win_mb.add_large_architectural_window("x", FRONT_GARDEN_Z, FRONT_GARDEN_Z + WALL_T, 2.25, 4.25, 0.55, 2.65)
    gf_win_mb.add_large_architectural_window("x", FRONT_GARDEN_Z, FRONT_GARDEN_Z + WALL_T, 6.70, 9.10, 0.55, 2.65)
    gf_win_mb.add_large_architectural_window("x", 9.40, 9.60, 5.40, 7.80, 0.55, 2.65)
    gf_win_mb.add_large_architectural_window("x", 14.60, 14.80, 6.40, 8.20, 0.90, 2.75)
    scene.add_mesh_node("GF_Large_Windows", gf_win_mb, parent=gf_node)

    # Ground Floor Standard Human-Scale Doors (all 0.85..0.95m x 2.15m)
    gf_doors = scene.add_node("GF_Doors", parent=gf_node)
    scene.add_node("door_gf_front_garden_gate", parent=gf_doors, mesh_index=door_entry_x_idx, translation=(2.575, GF_Y0, 0.10))
    scene.add_node("door_gf_external_wc", parent=gf_doors, mesh_index=door_bath_z_idx, translation=(1.60, GF_Y0, 1.00))
    scene.add_node("door_gf_main_entry", parent=gf_doors, mesh_index=door_entry_x_idx, translation=(1.375, GF_Y0, FRONT_GARDEN_Z + 0.10))
    scene.add_node("door_gf_diwan_external", parent=gf_doors, mesh_index=door_entry_x_idx, translation=(5.525, GF_Y0, FRONT_GARDEN_Z + 0.10))
    scene.add_node("door_gf_diwan_internal", parent=gf_doors, mesh_index=door_room_z_idx, translation=(4.70, GF_Y0, 8.15))
    scene.add_node("door_gf_internal_wc", parent=gf_doors, mesh_index=door_bath_z_idx, translation=(1.75, GF_Y0, 16.575))
    scene.add_node("door_gf_bathroom", parent=gf_doors, mesh_index=door_bath_z_idx, translation=(2.60, GF_Y0, 18.525))

    # Ground Floor Upper Wall 3D Mashrabiya Screens (ONLY on South open front facade!)
    gf_mash_upper = scene.add_node("GF_Mashrabiya_UpperWalls", parent=gf_node)
    for idx, (mx, mz) in enumerate(
        [
            (1.10, FRONT_GARDEN_Z + 0.10), (1.70, FRONT_GARDEN_Z + 0.10),
            (5.25, FRONT_GARDEN_Z + 0.10), (5.85, FRONT_GARDEN_Z + 0.10),
        ]
    ):
        scene.add_node(
            f"gf_upper_mashrabiya_{idx}",
            parent=gf_mash_upper,
            mesh_index=mash_tile_06_idx,
            translation=(mx, 2.80, mz),
        )

    # --- D. External Front Garden + Octagonal Islamic Fountain (Z = 0.20 .. 4.20) ---
    fg_node = scene.add_node("GF_External_Front_Garden_Fountain", parent=gf_node)
    fg_mb = MeshBuilder("GF_External_Front_Garden_Fountain_Mesh")

    # Prominent Small Octagonal Islamic Fountain in the external front garden
    build_octagonal_fountain(fg_mb, 5.45, GF_Y0, 2.20)

    # Natural travertine garden walkways linking gate -> main entry -> Diwan external door -> External WC/Washbasin
    fg_mb.add_box(2.05, 0.002, 0.22, 3.15, 0.024, 3.70, "travertine_stone")
    fg_mb.add_box(0.85, 0.002, 3.25, 6.25, 0.024, 4.18, "travertine_stone")
    fg_mb.add_box(1.75, 0.002, 0.65, 2.15, 0.024, 1.45, "travertine_stone")
    fg_mb.add_box(0.85, 0.002, 2.00, 2.15, 0.024, 3.25, "travertine_stone")

    # Raised stone garden planting beds framing the fountain and walkways
    fg_planters = [
        (3.45, 0.28, 8.20, 1.05),  # South-center front garden bed
        (8.45, 0.28, 9.75, 4.05),  # East lush garden border
        (6.85, 3.30, 8.35, 4.05),  # Diwan window garden planter
    ]
    for px0, pz0, px1, pz1 in fg_planters:
        fg_mb.add_box(px0, GF_Y0, pz0, px1, GF_Y0 + 0.34, pz1, "travertine_stone")
        fg_mb.add_box(px0 + 0.08, GF_Y0 + 0.28, pz0 + 0.08, px1 - 0.08, GF_Y0 + 0.36, pz1 - 0.08, "garden_soil")

    scene.add_mesh_node("GF_Front_Garden_Fountain_Hardscape", fg_mb, parent=fg_node)

    # Front garden trees, flowering shrubs, and warm lanterns (all strictly inside Z=[0.20, 4.20], X=[0.20, 9.80])
    scene.add_node("front_garden_olive_e1", parent=fg_node, mesh_index=tree_olive_idx, translation=(8.95, 0.34, 1.25))
    scene.add_node("front_garden_olive_e2", parent=fg_node, mesh_index=tree_olive_idx, translation=(8.95, 0.34, 3.15), rot_y=1.2)
    scene.add_node("front_garden_shrub_s1", parent=fg_node, mesh_index=shrub_flower_idx, translation=(4.10, 0.34, 0.66))
    scene.add_node("front_garden_shrub_s2", parent=fg_node, mesh_index=shrub_green_idx, translation=(5.45, 0.34, 0.66))
    scene.add_node("front_garden_shrub_s3", parent=fg_node, mesh_index=shrub_flower_idx, translation=(7.15, 0.34, 0.66), rot_y=0.7)
    scene.add_node("front_garden_shrub_diwan", parent=fg_node, mesh_index=shrub_flower_idx, translation=(7.60, 0.34, 3.68), rot_y=1.5)
    scene.add_node("front_garden_lantern_gate", parent=fg_node, mesh_index=lantern_idx, translation=(3.28, GF_Y0, 0.48))
    scene.add_node("front_garden_lantern_fountain", parent=fg_node, mesh_index=lantern_idx, translation=(3.85, GF_Y0, 2.20))
    scene.add_node("front_garden_lantern_diwan", parent=fg_node, mesh_index=lantern_idx, translation=(6.40, GF_Y0, 3.85))

    # --- E. External WC/Toilet (مرافق خارجي) & External Washbasin (مغسلة خارجية) ---
    ext_wc_mb = MeshBuilder("GF_External_WC_Mesh")
    # Compact enclosed structure in South-West corner of front garden (X=0.20..1.70, Z=0.20..1.85)
    ext_wc_h = 2.45
    ext_wc_mb.add_box(WALL_T, GF_Y0, 1.65, 1.70, ext_wc_h, 1.85, "white_wall")
    ext_wc_mb.add_wall_with_openings(
        "z",
        1.50,
        1.70,
        WALL_T,
        1.65,
        GF_Y0,
        ext_wc_h,
        openings=[(0.575, 1.425, GF_Y0, 2.15)],  # door_gf_external_wc (0.85 x 2.15)
        mat="white_wall",
    )
    ext_wc_mb.add_box(WALL_T, ext_wc_h, WALL_T, 1.72, ext_wc_h + 0.14, 1.87, "travertine_stone")
    build_wc_fixture(ext_wc_mb, WALL_T, WALL_T, 1.50, 1.65, GF_Y0)
    scene.add_mesh_node("GF_External_WC", ext_wc_mb, parent=gf_node)

    ext_wb_mb = MeshBuilder("GF_External_Washbasin_Mesh")
    build_washbasin_station(ext_wb_mb, WALL_T, 2.00, 3.15, GF_Y0, outdoor_stone=True)
    scene.add_mesh_node("GF_External_Washbasin", ext_wb_mb, parent=gf_node)

    # --- F. Vestibule & Reception Hall (استقبال / هول, X=0.20..4.60, Z=4.40..9.60) ---
    vest_mb = MeshBuilder("GF_Vestibule_Mesh")
    # Floating walnut welcome console along West party wall just inside main entry
    vest_mb.add_box(0.22, 0.72, 4.75, 0.62, 0.80, 5.95, "walnut_wood")
    vest_mb.add_box(0.26, 0.69, 4.82, 0.56, 0.72, 5.88, "warm_led_glow")
    vest_mb.add_cylinder(0.42, 0.80, 5.35, 0.08, 0.05, 0.28, 10, "ceramic_turquoise")
    scene.add_mesh_node("GF_Vestibule", vest_mb, parent=gf_node)

    rec_mb = MeshBuilder("GF_Reception_Hall_Mesh")
    # Woven cream & sage reception area rug (X: 0.70..4.15, Z: 6.15..9.15)
    rec_mb.add_box(0.75, 0.002, 6.20, 4.10, 0.014, 9.10, "linen_cream")
    rec_mb.add_box(0.90, 0.014, 6.35, 3.95, 0.018, 8.95, "sage_fabric")
    # Floating low-profile reception sofa along West wall (X: 0.45..1.40, Z: 6.30..8.90)
    for lz in (6.50, 7.60, 8.70):
        for lx in (0.60, 1.25):
            rec_mb.add_cylinder(lx, 0.0, lz, 0.022, 0.022, 0.16, 6, "walnut_wood")
    rec_mb.add_box(0.45, 0.16, 6.30, 1.40, 0.24, 8.90, "walnut_wood")
    rec_mb.add_box(0.54, 0.24, 6.32, 1.38, 0.44, 8.88, "linen_cream")
    rec_mb.add_box(0.44, 0.24, 6.30, 0.62, 0.78, 8.90, "linen_cream")
    for pz in (6.85, 7.60, 8.35):
        rec_mb.add_box(0.64, 0.44, pz - 0.18, 0.80, 0.72, pz + 0.18, "terracotta_accent")
    # Sculptural travertine coffee table
    rec_mb.add_box(2.00, 0.02, 6.95, 3.05, 0.34, 8.25, "travertine_stone")
    rec_mb.add_box(2.12, 0.34, 7.08, 2.93, 0.37, 8.12, "marble_white")
    # Two minimalist floating accent armchairs facing West sofa
    for az in (6.90, 8.30):
        rec_mb.add_box(3.40, 0.18, az - 0.34, 4.05, 0.42, az + 0.34, "sage_fabric")
        rec_mb.add_box(3.88, 0.42, az - 0.34, 4.06, 0.78, az + 0.34, "sage_fabric")
        for lx in (3.46, 4.00):
            for lz in (az - 0.28, az + 0.28):
                rec_mb.add_cylinder(lx, 0.0, lz, 0.018, 0.018, 0.18, 6, "walnut_wood")
    scene.add_mesh_node("GF_Reception_Hall", rec_mb, parent=gf_node)

    # --- G. Formal Diwan (الديوان, X=4.80..9.80, Z=4.40..9.40) ---
    # Has BOTH door_gf_diwan_external (from front garden) AND door_gf_diwan_internal (to Reception Hall)
    diw_mb = MeshBuilder("GF_Diwan_Mesh")
    # Traditional-modern woven Diwan rug
    diw_mb.add_box(5.45, 0.002, 5.15, 9.10, 0.014, 8.75, "linen_cream")
    diw_mb.add_box(5.65, 0.014, 5.35, 8.90, 0.018, 8.55, "navy_accent")
    # Low-profile floating L-shaped formal Diwan majlis seating (South & East edges)
    # East sofa run (X: 8.65..9.55, Z: 5.05..8.85)
    for lz in (5.25, 6.95, 8.65):
        for lx in (8.80, 9.40):
            diw_mb.add_cylinder(lx, 0.0, lz, 0.022, 0.022, 0.16, 6, "walnut_wood")
    diw_mb.add_box(8.65, 0.16, 5.05, 9.55, 0.24, 8.85, "walnut_wood")
    diw_mb.add_box(8.65, 0.24, 5.08, 9.46, 0.44, 8.82, "linen_cream")
    diw_mb.add_box(9.38, 0.24, 5.05, 9.56, 0.78, 8.85, "linen_cream")
    # South sofa return (X: 6.35..8.65, Z: 4.85..5.75)
    for lx in (6.55, 7.55, 8.50):
        for lz in (5.00, 5.60):
            diw_mb.add_cylinder(lx, 0.0, lz, 0.022, 0.022, 0.16, 6, "walnut_wood")
    diw_mb.add_box(6.35, 0.16, 4.85, 8.65, 0.24, 5.75, "walnut_wood")
    diw_mb.add_box(6.38, 0.24, 4.92, 8.65, 0.44, 5.75, "linen_cream")
    diw_mb.add_box(6.35, 0.24, 4.84, 8.65, 0.78, 5.02, "linen_cream")
    # Accent cushions
    for px, pz in ((6.85, 5.14), (7.95, 5.14), (9.24, 6.00), (9.24, 7.00), (9.24, 8.00)):
        diw_mb.add_box(px - 0.18, 0.44, pz - 0.12, px + 0.18, 0.72, pz + 0.12, "terracotta_accent")
    # Central Diwan travertine & brass coffee table with Arabic coffee (dallah) tray
    diw_mb.add_box(6.65, 0.02, 6.50, 8.05, 0.34, 7.75, "travertine_stone")
    diw_mb.add_box(6.80, 0.34, 6.65, 7.90, 0.37, 7.60, "marble_white")
    diw_mb.add_cylinder(7.35, 0.37, 7.12, 0.18, 0.18, 0.02, 12, "brushed_brass")
    diw_mb.add_cylinder(7.35, 0.39, 7.12, 0.045, 0.025, 0.22, 8, "brushed_brass")
    # Guest side armchair on West side of Diwan (clear of internal door Z=7.70..8.60)
    diw_mb.add_box(5.15, 0.18, 6.35, 5.85, 0.42, 7.05, "sage_fabric")
    diw_mb.add_box(5.12, 0.42, 6.35, 5.30, 0.78, 7.05, "sage_fabric")
    for lx in (5.20, 5.80):
        for lz in (6.40, 7.00):
            diw_mb.add_cylinder(lx, 0.0, lz, 0.018, 0.018, 0.18, 6, "walnut_wood")
    scene.add_mesh_node("GF_Diwan", diw_mb, parent=gf_node)

    # --- H. Cantilevered Floating Open-Riser Staircase (West wall, Z = 9.40..14.08) ---
    st_mb = MeshBuilder("GF_Floating_Staircase_Mesh")
    build_floating_staircase(st_mb, WALL_T, 9.40, GF_Y0, FF_Y0)
    scene.add_mesh_node("GF_Floating_Staircase", st_mb, parent=gf_node)

    # --- I. Traditional Internal Arab Courtyard (الفناء الداخلي, X=3.20..8.40, Z=9.60..14.60) ---
    court_node = scene.add_node("GF_Courtyard_Lightwell", parent=gf_node)
    court_mb = MeshBuilder("GF_Courtyard_Iwan_Garden_Mesh")

    # Pointed-Arch Iwan Arcades framing South (Reception Hall -> Courtyard) and North (Courtyard -> Dining)
    # South open Iwan bay (X = 3.20..4.60, Z = 9.40..9.60)
    court_mb.add_pointed_arch_bay("x", 9.40, 9.60, 3.34, 4.46, GF_Y0, 2.25, GF_Y1, "white_wall")
    # North open Iwan arcade (2 pointed-arch bays spanning X = 3.20..6.10, Z = 14.60..14.80)
    court_mb.add_pointed_arch_bay("x", 14.60, 14.80, 3.34, 4.58, GF_Y0, 2.25, GF_Y1, "white_wall")
    court_mb.add_pointed_arch_bay("x", 14.60, 14.80, 4.72, 5.96, GF_Y0, 2.25, GF_Y1, "white_wall")

    # Courtyard central turquoise reflecting splash pool fed by the Badgir waterfall salsabil rill
    pool_cx, pool_cz = 5.80, 12.10
    court_mb.add_octagonal_ring(pool_cx, GF_Y0, pool_cz, 0.72, 0.88, 0.22, "travertine_stone")
    court_mb.add_cylinder(pool_cx, GF_Y0, pool_cz, 0.73, 0.73, 0.06, 8, "ceramic_turquoise")
    court_mb.add_cylinder(pool_cx, GF_Y0 + 0.16, pool_cz, 0.72, 0.72, 0.03, 8, "flowing_water")

    # Salsabil water rill linking Badgir waterfall catch basin (X=8.68) to courtyard splash pool (X=6.62)
    build_salsabil_rill(court_mb, 6.62, 8.68, 12.10, GF_Y0)

    # Courtyard Garden Planting Beds (حديقة الفناء الداخلي)
    planters = [
        (3.30, 9.80, 4.35, 11.55),
        (3.30, 12.65, 4.35, 14.40),
        (7.10, 9.80, 8.25, 10.75),
        (7.10, 13.45, 8.25, 14.40),
    ]
    for px0, pz0, px1, pz1 in planters:
        court_mb.add_box(px0, GF_Y0, pz0, px1, GF_Y0 + 0.36, pz1, "travertine_stone")
        court_mb.add_box(px0 + 0.08, GF_Y0 + 0.30, pz0 + 0.08, px1 - 0.08, GF_Y0 + 0.38, pz1 - 0.08, "garden_soil")

    scene.add_mesh_node("GF_Courtyard_Iwan_Garden", court_mb, parent=court_node)

    # Courtyard Trees & Flowering Shrubs
    scene.add_node("courtyard_olive_tree_sw", parent=court_node, mesh_index=tree_olive_idx, translation=(3.82, 0.36, 10.65))
    scene.add_node("courtyard_olive_tree_nw", parent=court_node, mesh_index=tree_olive_idx, translation=(3.82, 0.36, 13.55), rot_y=1.4)
    scene.add_node("courtyard_shrub_se", parent=court_node, mesh_index=shrub_flower_idx, translation=(7.65, 0.36, 10.28))
    scene.add_node("courtyard_shrub_ne", parent=court_node, mesh_index=shrub_flower_idx, translation=(7.65, 0.36, 13.92), rot_y=0.9)
    scene.add_node("courtyard_shrub_w1", parent=court_node, mesh_index=shrub_green_idx, translation=(3.82, 0.36, 10.12))
    scene.add_node("courtyard_shrub_w2", parent=court_node, mesh_index=shrub_green_idx, translation=(3.82, 0.36, 14.08))

    # --- J. Badgir Base Shaft & 9-Step Wall Waterfall (شلال في حائط بادجير) ---
    wf_mb = MeshBuilder("GF_Badgir_Waterfall_Shaft_Mesh")
    wf_mb.add_pointed_arch_bay(
        "z", BADGIR_X0, BADGIR_X0 + WALL_T, BADGIR_Z0 + 0.14, BADGIR_Z1 - 0.14, GF_Y0, 2.25, GF_Y1, "sandstone_masonry"
    )
    build_badgir_wall_waterfall(wf_mb, BADGIR_X1 - WALL_T, BADGIR_Z0, BADGIR_Z1, GF_Y0)
    scene.add_mesh_node("GF_Badgir_Waterfall_Shaft", wf_mb, parent=gf_node)

    # --- K. Internal Washbasin (مغسلة داخلية), Internal WC (مرافق داخلي), and GF Bathroom (حمام) ---
    int_wb_mb = MeshBuilder("GF_Internal_Washbasin_Mesh")
    build_washbasin_station(int_wb_mb, WALL_T, 14.80, 15.75, GF_Y0, outdoor_stone=False)
    scene.add_mesh_node("GF_Internal_Washbasin", int_wb_mb, parent=gf_node)

    int_wc_mb = MeshBuilder("GF_Internal_WC_Mesh")
    build_wc_fixture(int_wc_mb, WALL_T, 16.00, 1.65, 17.30, GF_Y0)
    scene.add_mesh_node("GF_Internal_WC", int_wc_mb, parent=gf_node)

    gf_bath_mb = MeshBuilder("GF_Bathroom_Mesh")
    build_bathroom_fixtures(gf_bath_mb, WALL_T, 17.50, 2.50, FOOTPRINT_Z - WALL_T, GF_Y0, with_tub=False)
    scene.add_mesh_node("GF_Bathroom", gf_bath_mb, parent=gf_node)

    # --- L. Open Dining Area (X: 2.90..6.00, Z: 15.00..17.80) ---
    din_node = scene.add_node("GF_Dining", parent=gf_node)
    din_mb = MeshBuilder("GF_Dining_Table_Mesh")
    din_mb.add_box(3.30, 0.72, 15.70, 5.70, 0.77, 16.70, "walnut_wood")
    for lx in (3.50, 5.50):
        for lz in (15.85, 16.55):
            din_mb.add_cylinder(lx, 0.0, lz, 0.028, 0.032, 0.72, 8, "charcoal_metal")
    din_mb.add_box(3.60, 2.32, 16.16, 5.40, 2.38, 16.24, "brushed_brass")
    din_mb.add_box(3.65, 2.30, 16.17, 5.35, 2.32, 16.23, "warm_led_glow")
    din_mb.add_cylinder(3.85, 2.38, 16.20, 0.006, 0.006, 0.87, 6, "brushed_brass")
    din_mb.add_cylinder(5.15, 2.38, 16.20, 0.006, 0.006, 0.87, 6, "brushed_brass")
    scene.add_mesh_node("GF_Dining_Table", din_mb, parent=din_node)
    for ci, cx in enumerate((3.80, 4.50, 5.20)):
        scene.add_node(f"dining_chair_south_{ci}", parent=din_node, mesh_index=dining_chair_idx, translation=(cx, 0.0, 15.48), rot_y=0.0)
        scene.add_node(f"dining_chair_north_{ci}", parent=din_node, mesh_index=dining_chair_idx, translation=(cx, 0.0, 16.92), rot_y=math.pi)

    # --- M. Prayer / Quiet Alcove (Musalla, X: 3.10..5.80, Z: 18.10..19.78) ---
    pray_mb = MeshBuilder("GF_Prayer_Alcove_Mesh")
    pray_mb.add_box(3.80, 0.0, 19.70, 5.10, 2.45, 19.79, "travertine_stone")
    pray_mb.add_box(3.90, 2.40, 19.68, 5.00, 2.44, 19.74, "warm_led_glow")
    pray_mb.add_box(3.90, 0.002, 18.30, 5.00, 0.012, 19.50, "sage_fabric")
    scene.add_mesh_node("GF_Prayer_Alcove", pray_mb, parent=gf_node)

    # --- N. Modern Integrated Kitchen (X: 6.10..9.80, Z: 14.80..19.80) ---
    kit_mb = MeshBuilder("GF_Kitchen_Mesh")
    # Flush full-height opaque cabinetry along North party wall (Z: 19.16..19.79, X: 6.20..9.79)
    kit_mb.add_box(6.20, 0.0, 19.16, 9.79, 3.15, 19.79, "white_cabinet")
    kit_mb.add_box(6.24, 0.04, 19.12, 7.10, 2.40, 19.18, "light_oak")
    kit_mb.add_box(7.16, 0.85, 19.12, 7.82, 1.48, 19.18, "charcoal_metal")
    kit_mb.add_box(7.22, 0.94, 19.10, 7.76, 1.38, 19.13, "clear_glass")
    # East party wall counter + recessed upper cabinets + backlit stone backsplash
    kit_mb.add_box(9.16, 0.0, 15.10, 9.79, 0.88, 19.16, "light_oak")
    kit_mb.add_box(9.14, 0.88, 15.10, 9.79, 0.92, 19.16, "marble_white")
    kit_mb.add_box(9.73, 0.92, 15.10, 9.79, 1.62, 19.16, "travertine_stone")
    kit_mb.add_box(9.40, 1.62, 15.10, 9.79, 3.10, 19.16, "white_cabinet")
    kit_mb.add_box(9.44, 1.60, 15.20, 9.48, 1.62, 19.05, "warm_led_glow")
    # Central architectural kitchen island (X: 6.80..7.78, Z: 15.60..17.90)
    kit_mb.add_box(6.82, 0.0, 15.62, 7.76, 0.88, 17.88, "walnut_wood")
    kit_mb.add_box(6.76, 0.88, 15.58, 7.82, 0.93, 17.92, "marble_white")
    # Undermount stainless sink + brass gooseneck faucet + induction cooktop
    kit_mb.add_box(7.02, 0.91, 15.85, 7.56, 0.935, 16.55, "brushed_aluminum")
    kit_mb.add_cylinder(7.62, 0.93, 16.20, 0.016, 0.014, 0.34, 8, "brushed_brass")
    kit_mb.add_tube((7.62, 1.26, 16.20), (7.40, 1.22, 16.20), 0.013, 6, "brushed_brass")
    kit_mb.add_box(6.98, 0.93, 16.95, 7.60, 0.945, 17.70, "matte_graphite")
    for sz in (16.00, 16.75, 17.50):
        kit_mb.add_cylinder(6.48, 0.0, sz, 0.02, 0.02, 0.64, 8, "charcoal_metal")
        kit_mb.add_cylinder(6.48, 0.64, sz, 0.17, 0.17, 0.05, 12, "linen_cream")
    scene.add_mesh_node("GF_Kitchen", kit_mb, parent=gf_node)

    # ==================================================================
    # 2. FIRST FLOOR (Y = 3.50 .. 6.75 m, intermediate slab Y = 3.25 .. 3.50 m)
    # ==================================================================
    ff_node = scene.add_node("FirstFloor", parent=root)

    ff_struct = MeshBuilder("FF_Structure_Slabs_Walls_Mesh")
    # Intermediate structural slab (0.25 m thick, Y = 3.25..3.50, Z = 4.20..20.00)
    _add_slab_with_cutouts(ff_struct, GF_Y1, FF_Y0, "white_floor", "white_ceiling", FRONT_GARDEN_Z, True, True)

    # First Floor Exterior 0.20m Structural Walls (Y = 3.50 .. 6.75)
    # 1. SOLID ATTACHED PARTY WALLS (ZERO openings/windows/clerestory!)
    ff_struct.add_box(0.00, FF_Y0, FRONT_GARDEN_Z, WALL_T, FF_Y1, FOOTPRINT_Z, "white_wall")
    ff_struct.add_box(FOOTPRINT_X - WALL_T, FF_Y0, FRONT_GARDEN_Z, FOOTPRINT_X, FF_Y1, FOOTPRINT_Z, "white_wall")
    ff_struct.add_box(WALL_T, FF_Y0, FOOTPRINT_Z - WALL_T, FOOTPRINT_X - WALL_T, FF_Y1, FOOTPRINT_Z, "white_wall")

    # 2. ONLY OPEN FACADE: South Front Facade (Z = 4.20..4.40, X = 0.20..9.80)
    ff_struct.add_wall_with_openings(
        "x",
        FRONT_GARDEN_Z,
        FRONT_GARDEN_Z + WALL_T,
        WALL_T,
        FOOTPRINT_X - WALL_T,
        FF_Y0,
        FF_Y1,
        openings=[
            (1.10, 2.30, FF_Y0 + 2.40, FF_Y0 + 3.00),  # Master Bath high privacy Mashrabiya
            (4.10, 6.30, FF_Y0 + 0.55, FF_Y0 + 2.65),  # Large Master Bedroom front window 1 (2.20 x 2.10)
            (4.10, 6.30, FF_Y1 - 0.34, FF_Y1 - 0.10),  # Clerestory ribbon
            (7.00, 9.20, FF_Y0 + 0.55, FF_Y0 + 2.65),  # Large Master Bedroom front window 2 (2.20 x 2.10)
            (7.00, 9.20, FF_Y1 - 0.34, FF_Y1 - 0.10),  # Clerestory ribbon
        ],
        mat="white_wall",
    )

    # First Floor Interior 0.20m Structural Walls
    # South Gallery wall separating Master Bedroom (Z=4.40..8.80) from Courtyard Gallery (Z=9.00..9.60)
    ff_struct.add_wall_with_openings(
        "x",
        8.80,
        9.00,
        2.80,
        FOOTPRINT_X - WALL_T,
        FF_Y0,
        FF_Y1,
        openings=[
            (3.80, 4.70, FF_Y0, FF_Y0 + 2.15),  # Master bedroom door (0.90 x 2.15)
            (5.60, 7.80, FF_Y0 + 0.65, FF_Y0 + 2.65),  # Large Master Bedroom courtyard window (2.20 x 2.00)
            (5.60, 7.80, FF_Y1 - 0.34, FF_Y1 - 0.10),  # Clerestory slit
        ],
        mat="white_wall",
    )
    # Master En-Suite Bathroom (X=0.20..3.60, Z=4.40..7.20)
    ff_struct.add_wall_with_openings(
        "z",
        3.40,
        3.60,
        FRONT_GARDEN_Z + WALL_T,
        7.20,
        FF_Y0,
        FF_Y1,
        openings=[(5.775, 6.625, FF_Y0, FF_Y0 + 2.15)],  # Master bath door (0.85 x 2.15)
        mat="white_wall",
    )
    ff_struct.add_box(WALL_T, FF_Y0, 7.00, 3.60, FF_Y1, 7.20, "white_wall")
    # Upper Common Bathroom (X=0.20..2.80, Z=7.20..9.00)
    ff_struct.add_wall_with_openings(
        "z",
        2.60,
        2.80,
        7.20,
        9.00,
        FF_Y0,
        FF_Y1,
        openings=[(7.675, 8.525, FF_Y0, FF_Y0 + 2.15)],  # Upper bath door (0.85 x 2.15)
        mat="white_wall",
    )
    ff_struct.add_box(WALL_T, FF_Y0, 8.80, 2.80, FF_Y1, 9.00, "white_wall")

    # North Gallery wall separating Second Bedroom (X=0.20..4.70) & Work Studio (X=4.90..9.80) from Courtyard Gallery
    ff_struct.add_wall_with_openings(
        "x",
        15.00,
        15.20,
        WALL_T,
        FOOTPRINT_X - WALL_T,
        FF_Y0,
        FF_Y1,
        openings=[
            (1.00, 2.80, FF_Y0 + 0.65, FF_Y0 + 2.65),  # Large Second Bedroom courtyard window (1.80 x 2.00)
            (3.20, 4.10, FF_Y0, FF_Y0 + 2.15),  # Second bedroom door (0.90 x 2.15)
            (5.20, 6.10, FF_Y0, FF_Y0 + 2.15),  # Work studio door (0.90 x 2.15)
            (6.90, 9.10, FF_Y0 + 0.65, FF_Y0 + 2.65),  # Large Work Studio courtyard window (2.20 x 2.00)
            (6.90, 9.10, FF_Y1 - 0.34, FF_Y1 - 0.10),  # Clerestory slit
        ],
        mat="white_wall",
    )
    # Divider wall between Second Bedroom and Work Studio (X=4.70..4.90, Z=15.20..19.80)
    ff_struct.add_box(4.70, FF_Y0, 15.20, 4.90, FF_Y1, FOOTPRINT_Z - WALL_T, "white_wall")

    scene.add_mesh_node("FF_Structure_Slabs_Walls", ff_struct, parent=ff_node)

    # First Floor Optical Illusions
    ff_opt = MeshBuilder("FF_OpticalIllusions_Mesh")
    _add_optical_illusion_layer(ff_opt, FF_Y0, FF_Y1, is_ground=False)
    scene.add_mesh_node("FF_OpticalIllusions", ff_opt, parent=ff_node)

    # First Floor Large Architectural Windows (ONLY on South front facade & internal courtyard walls!)
    ff_win_mb = MeshBuilder("FF_Large_Windows_Mesh")
    ff_win_mb.add_large_architectural_window("x", FRONT_GARDEN_Z, FRONT_GARDEN_Z + WALL_T, 4.10, 6.30, FF_Y0 + 0.55, FF_Y0 + 2.65)
    ff_win_mb.add_large_architectural_window("x", FRONT_GARDEN_Z, FRONT_GARDEN_Z + WALL_T, 7.00, 9.20, FF_Y0 + 0.55, FF_Y0 + 2.65)
    ff_win_mb.add_large_architectural_window("x", 8.80, 9.00, 5.60, 7.80, FF_Y0 + 0.65, FF_Y0 + 2.65)
    ff_win_mb.add_large_architectural_window("x", 15.00, 15.20, 1.00, 2.80, FF_Y0 + 0.65, FF_Y0 + 2.65)
    ff_win_mb.add_large_architectural_window("x", 15.00, 15.20, 6.90, 9.10, FF_Y0 + 0.65, FF_Y0 + 2.65)
    scene.add_mesh_node("FF_Large_Windows", ff_win_mb, parent=ff_node)

    # First Floor Standard Human-Scale Doors
    ff_doors = scene.add_node("FF_Doors", parent=ff_node)
    scene.add_node("door_ff_master_bedroom", parent=ff_doors, mesh_index=door_room_x_idx, translation=(4.25, FF_Y0, 8.90))
    scene.add_node("door_ff_master_bathroom", parent=ff_doors, mesh_index=door_bath_z_idx, translation=(3.50, FF_Y0, 6.20))
    scene.add_node("door_ff_upper_bathroom", parent=ff_doors, mesh_index=door_bath_z_idx, translation=(2.70, FF_Y0, 8.10))
    scene.add_node("door_ff_second_bedroom", parent=ff_doors, mesh_index=door_room_x_idx, translation=(3.65, FF_Y0, 15.10))
    scene.add_node("door_ff_work_studio", parent=ff_doors, mesh_index=door_room_x_idx, translation=(5.65, FF_Y0, 15.10))

    # First Floor Courtyard Overlook Gallery + 3D Mashrabiya Lightwell Facades (بالمنور)
    ff_mash_court = scene.add_node("FF_Courtyard_Gallery_Mashrabiya", parent=ff_node)
    gal_mb = MeshBuilder("FF_Gallery_Balustrade_Mesh")
    gal_mb.add_box(COURT_X0 - 0.12, FF_Y0, COURT_Z0, COURT_X0, FF_Y0 + 1.05, COURT_Z1, "walnut_wood")
    gal_mb.add_box(COURT_X0, FF_Y0, COURT_Z0 - 0.12, COURT_X1, FF_Y0 + 1.05, COURT_Z0, "walnut_wood")
    gal_mb.add_box(COURT_X0, FF_Y0, COURT_Z1, COURT_X1, FF_Y0 + 1.05, COURT_Z1 + 0.12, "walnut_wood")
    # Floating upper staircase flight from First Floor up to Rooftop Resort (West party wall)
    build_floating_staircase(gal_mb, WALL_T, 9.40, FF_Y0, ROOF_Y0)
    scene.add_mesh_node("FF_Gallery_Balustrade_And_Stair", gal_mb, parent=ff_mash_court)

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
        for mz in (10.10, 10.80, 11.50, 12.20, 12.90, 13.60, 14.20):
            scene.add_node(
                f"ff_lightwell_mashrabiya_w_{tile_idx}",
                parent=ff_mash_court,
                mesh_index=mash_tile_06_idx,
                translation=(COURT_X0 - 0.05, row_y, mz),
                rot_y=math.pi * 0.5,
            )
            tile_idx += 1

    # First Floor Upper Wall 3D Mashrabiya Screens (ONLY on South open front facade!)
    ff_mash_upper = scene.add_node("FF_Mashrabiya_UpperWalls", parent=ff_node)
    for idx, (mx, mz) in enumerate(
        [
            (1.40, FRONT_GARDEN_Z + 0.10),
            (2.00, FRONT_GARDEN_Z + 0.10),
        ]
    ):
        scene.add_node(
            f"ff_upper_mashrabiya_{idx}",
            parent=ff_mash_upper,
            mesh_index=mash_tile_06_idx,
            translation=(mx, FF_Y0 + 2.70, mz),
        )

    # Master Bedroom (X: 3.60..9.80, Z: 4.40..8.80)
    mb_bed = MeshBuilder("FF_Master_Bedroom_Mesh")
    mb_bed.add_box(5.70, FF_Y0, 5.20, 7.30, FF_Y0 + 0.16, 7.00, "walnut_wood")
    mb_bed.add_box(5.50, FF_Y0 + 0.16, 5.00, 7.50, FF_Y0 + 0.30, 7.20, "walnut_wood")
    mb_bed.add_box(5.56, FF_Y0 + 0.30, 5.08, 7.44, FF_Y0 + 0.54, 7.14, "linen_cream")
    mb_bed.add_box(5.40, FF_Y0 + 0.28, 4.86, 7.60, FF_Y0 + 1.28, 5.00, "sage_fabric")
    mb_bed.add_box(5.45, FF_Y0 + 1.26, 4.88, 7.55, FF_Y0 + 1.30, 4.94, "warm_led_glow")
    mb_bed.add_box(5.68, FF_Y0 + 0.54, 5.12, 6.42, FF_Y0 + 0.72, 5.54, "white_cabinet")
    mb_bed.add_box(6.58, FF_Y0 + 0.54, 5.12, 7.32, FF_Y0 + 0.72, 5.54, "white_cabinet")
    mb_bed.add_box(5.54, FF_Y0 + 0.54, 6.45, 7.46, FF_Y0 + 0.58, 7.12, "terracotta_accent")
    for nx0 in (4.85, 7.62):
        mb_bed.add_box(nx0, FF_Y0 + 0.36, 4.90, nx0 + 0.52, FF_Y0 + 0.54, 5.34, "walnut_wood")
        mb_bed.add_cylinder(nx0 + 0.26, FF_Y0 + 0.54, 5.12, 0.08, 0.06, 0.26, 8, "warm_led_glow")
    scene.add_mesh_node("FF_Master_Bedroom", mb_bed, parent=ff_node)

    # Master En-Suite Bathroom (NO MIRROR!)
    m_bath = MeshBuilder("FF_Master_Bathroom_Mesh")
    build_bathroom_fixtures(m_bath, WALL_T, FRONT_GARDEN_Z + WALL_T, 3.40, 7.00, FF_Y0, with_tub=False)
    scene.add_mesh_node("FF_Master_Bathroom", m_bath, parent=ff_node)

    # Upper Common Bathroom (NO MIRROR!)
    u_bath = MeshBuilder("FF_Upper_Bathroom_Mesh")
    build_bathroom_fixtures(u_bath, WALL_T, 7.20, 2.60, 8.80, FF_Y0, with_tub=False)
    scene.add_mesh_node("FF_Upper_Bathroom", u_bath, parent=ff_node)

    # Second Bedroom (X: 0.20..4.70, Z: 15.20..19.80)
    b2_mb = MeshBuilder("FF_Second_Bedroom_Mesh")
    b2_mb.add_box(2.15, FF_Y0, 17.55, 3.55, FF_Y0 + 0.16, 19.35, "walnut_wood")
    b2_mb.add_box(2.00, FF_Y0 + 0.16, 17.40, 3.70, FF_Y0 + 0.28, 19.55, "walnut_wood")
    b2_mb.add_box(2.06, FF_Y0 + 0.28, 17.45, 3.64, FF_Y0 + 0.50, 19.50, "linen_cream")
    b2_mb.add_box(1.95, FF_Y0 + 0.28, 19.55, 3.75, FF_Y0 + 1.18, 19.72, "navy_accent")
    b2_mb.add_box(2.20, FF_Y0 + 0.50, 19.10, 3.50, FF_Y0 + 0.66, 19.48, "white_cabinet")
    b2_mb.add_box(0.75, FF_Y0 + 0.72, 15.30, 2.15, FF_Y0 + 0.76, 15.92, "light_oak")
    scene.add_mesh_node("FF_Second_Bedroom", b2_mb, parent=ff_node)

    # Dedicated First-Floor Work / Studio / Study Room (غرفة عمل)
    build_work_studio(scene, ff_node, FF_Y0)

    # ==================================================================
    # 3. ROOFTOP RESORT (Y = 7.00 m+, Roof slab Y = 6.75 .. 7.00 m, Z = 4.20 .. 20.00 m)
    # ==================================================================
    roof_node = scene.add_node("RooftopResort", parent=root)

    roof_struct = MeshBuilder("Roof_Structure_Slab_Parapet_Mesh")
    _add_slab_with_cutouts(roof_struct, FF_Y1, ROOF_Y0, "white_floor", "white_ceiling", FRONT_GARDEN_Z, True, True)

    # Perimeter 0.20m parapet wall (Y = 7.00..8.10) with travertine coping
    par_h = ROOF_Y0 + 1.10
    roof_struct.add_box(0.00, ROOF_Y0, FRONT_GARDEN_Z, FOOTPRINT_X, par_h, FRONT_GARDEN_Z + WALL_T, "white_wall")
    roof_struct.add_box(0.00, ROOF_Y0, FOOTPRINT_Z - WALL_T, FOOTPRINT_X, par_h, FOOTPRINT_Z, "white_wall")
    roof_struct.add_box(0.00, ROOF_Y0, FRONT_GARDEN_Z + WALL_T, WALL_T, par_h, FOOTPRINT_Z - WALL_T, "white_wall")
    roof_struct.add_box(
        FOOTPRINT_X - WALL_T, ROOF_Y0, FRONT_GARDEN_Z + WALL_T, FOOTPRINT_X, par_h, FOOTPRINT_Z - WALL_T, "white_wall"
    )
    roof_struct.add_box(0.00, par_h, FRONT_GARDEN_Z, FOOTPRINT_X, par_h + 0.06, FRONT_GARDEN_Z + WALL_T, "travertine_stone")
    roof_struct.add_box(0.00, par_h, FOOTPRINT_Z - WALL_T, FOOTPRINT_X, par_h + 0.06, FOOTPRINT_Z, "travertine_stone")
    roof_struct.add_box(
        0.00, par_h, FRONT_GARDEN_Z + WALL_T, WALL_T, par_h + 0.06, FOOTPRINT_Z - WALL_T, "travertine_stone"
    )
    roof_struct.add_box(
        FOOTPRINT_X - WALL_T, par_h, FRONT_GARDEN_Z + WALL_T, FOOTPRINT_X, par_h + 0.06, FOOTPRINT_Z - WALL_T, "travertine_stone"
    )
    # Courtyard skylight safety balustrade on roof
    roof_struct.add_box(COURT_X0 - 0.14, ROOF_Y0, COURT_Z0 - 0.14, COURT_X1 + 0.04, ROOF_Y0 + 0.30, COURT_Z0, "travertine_stone")
    roof_struct.add_box(COURT_X0 - 0.14, ROOF_Y0, COURT_Z1, COURT_X1 + 0.04, ROOF_Y0 + 0.30, COURT_Z1 + 0.14, "travertine_stone")
    roof_struct.add_box(COURT_X0 - 0.14, ROOF_Y0, COURT_Z0, COURT_X0, ROOF_Y0 + 0.30, COURT_Z1, "travertine_stone")
    roof_struct.add_box(COURT_X0 - 0.08, ROOF_Y0 + 0.30, COURT_Z0 - 0.08, COURT_X1, ROOF_Y0 + 1.08, COURT_Z0 - 0.05, "clear_glass")
    roof_struct.add_box(COURT_X0 - 0.08, ROOF_Y0 + 0.30, COURT_Z1 + 0.05, COURT_X1, ROOF_Y0 + 1.08, COURT_Z1 + 0.08, "clear_glass")
    roof_struct.add_box(COURT_X0 - 0.08, ROOF_Y0 + 0.30, COURT_Z0, COURT_X0 - 0.05, ROOF_Y0 + 1.08, COURT_Z1, "clear_glass")
    scene.add_mesh_node("Roof_Structure_Slab_Parapet", roof_struct, parent=roof_node)

    # Rooftop Stair Access Pavilion with Lockable Safety Door (باب للقفل للأمان في السطح)
    pav_node = scene.add_node("Roof_Access_Pavilion", parent=roof_node)
    pav_mb = MeshBuilder("Roof_Access_Pavilion_Mesh")
    pav_top = ROOF_Y0 + 2.55
    pav_mb.add_box(WALL_T, ROOF_Y0, 9.20, 2.30, pav_top, 9.40, "white_wall")
    pav_mb.add_box(WALL_T, ROOF_Y0, 14.20, 2.30, pav_top, 14.40, "white_wall")
    pav_mb.add_box(0.00, ROOF_Y0, 9.20, WALL_T, pav_top, 14.40, "white_wall")
    pav_mb.add_wall_with_openings(
        "z",
        2.10,
        2.30,
        9.40,
        14.20,
        ROOF_Y0,
        pav_top,
        openings=[(13.00, 13.90, ROOF_Y0, ROOF_Y0 + 2.15)],  # Lockable safety door (0.90 x 2.15)
        mat="white_wall",
    )
    pav_mb.add_box(0.00, pav_top, 9.20, 2.35, pav_top + 0.18, 14.40, "travertine_stone")
    scene.add_mesh_node("Roof_Access_Pavilion_Shell", pav_mb, parent=pav_node)
    safety_door_grp = scene.add_node("Roof_Safety_Lock_Door", parent=pav_node)
    scene.add_node(
        "door_roof_safety_lock",
        parent=safety_door_grp,
        mesh_index=door_roof_safety_idx,
        translation=(2.20, ROOF_Y0, 13.45),
    )

    # Shaded Islamic Geometric Pergola / Mashrabiya Canopy (South Roof Terrace X=2.30..8.50, Z=5.30..8.90)
    perg_node = scene.add_node("Roof_Pergola_Mashrabiya", parent=roof_node)
    perg_mb = MeshBuilder("Roof_Pergola_Frame_Mesh")
    perg_h = ROOF_Y0 + 2.65
    for px in (2.30, 8.50):
        for pz in (5.40, 7.15, 8.85):
            perg_mb.add_box(px - 0.08, ROOF_Y0, pz - 0.08, px + 0.08, perg_h, pz + 0.08, "walnut_wood")
    for px in (2.30, 8.50):
        perg_mb.add_box(px - 0.09, perg_h - 0.14, 5.32, px + 0.09, perg_h + 0.04, 8.93, "walnut_wood")
    for pz in (5.40, 6.28, 7.15, 8.00, 8.85):
        perg_mb.add_box(2.22, perg_h - 0.12, pz - 0.07, 8.58, perg_h + 0.04, pz + 0.07, "walnut_wood")
    scene.add_mesh_node("Roof_Pergola_Structure", perg_mb, parent=perg_node)

    q_horiz = [math.sin(math.pi * 0.25), 0.0, 0.0, math.cos(math.pi * 0.25)]
    p_idx = 0
    for px in (3.00, 4.20, 5.40, 6.60, 7.80):
        for pz in (5.95, 7.15, 8.30):
            scene.add_node(
                f"roof_pergola_mashrabiya_{p_idx}",
                parent=perg_node,
                mesh_index=mash_tile_pergola_idx,
                translation=(px, perg_h + 0.02, pz),
                rotation=q_horiz,
            )
            p_idx += 1

    # Lush Planted Perimeter & Raised Garden Beds on Rooftop Resort
    gard_node = scene.add_node("Roof_Garden_Planters", parent=roof_node)
    gard_mb = MeshBuilder("Roof_Raised_Planters_Mesh")
    roof_planters = [
        (0.25, 4.45, 9.75, 5.20),  # South panoramic planter
        (0.25, 18.65, 9.75, 19.75),  # North panoramic planter
        (8.75, 5.30, 9.75, 9.30),  # East lounge planter
        (8.75, 14.80, 9.75, 18.55),  # East north terrace planter
        (0.25, 5.30, 1.35, 9.00),  # West south planter
        (0.25, 14.60, 1.35, 18.55),  # West north planter
    ]
    for px0, pz0, px1, pz1 in roof_planters:
        gard_mb.add_box(px0, ROOF_Y0, pz0, px1, ROOF_Y0 + 0.48, pz1, "travertine_stone")
        gard_mb.add_box(px0 + 0.08, ROOF_Y0 + 0.42, pz0 + 0.08, px1 - 0.08, ROOF_Y0 + 0.50, pz1 - 0.08, "garden_soil")
    scene.add_mesh_node("Roof_Raised_Planters", gard_mb, parent=gard_node)

    palm_spots = [(1.30, 5.35), (8.70, 5.35), (1.30, 18.75), (8.70, 18.75)]
    for i, (tx, tz) in enumerate(palm_spots):
        scene.add_node(f"roof_palm_{i}", parent=gard_node, mesh_index=tree_palm_idx, translation=(tx, ROOF_Y0 + 0.48, tz), rot_y=i * 0.8)

    olive_spots = [(5.00, 4.95), (5.00, 18.95), (9.05, 7.20), (9.05, 16.50), (0.95, 16.50)]
    for i, (tx, tz) in enumerate(olive_spots):
        scene.add_node(f"roof_olive_{i}", parent=gard_node, mesh_index=tree_olive_idx, translation=(tx, ROOF_Y0 + 0.48, tz), rot_y=i * 1.1)

    shrub_spots = [
        (2.80, 4.85, True), (7.20, 4.85, True),
        (2.80, 19.20, True), (7.20, 19.20, True),
        (9.25, 6.20, False), (9.25, 8.30, True),
        (9.25, 15.50, True), (9.25, 17.60, False),
        (0.80, 6.50, True), (0.80, 8.10, False),
        (0.80, 15.50, True), (0.80, 17.60, True),
    ]
    for i, (sx, sz, flowering) in enumerate(shrub_spots):
        m_idx = shrub_flower_idx if flowering else shrub_green_idx
        scene.add_node(f"roof_shrub_{i}", parent=gard_node, mesh_index=m_idx, translation=(sx, ROOF_Y0 + 0.48, sz), rot_y=i * 0.6)

    # Rooftop Resort Lounge Seating, Coffee Table & Sun Loungers
    lounge_mb = MeshBuilder("Roof_Resort_Lounge_Mesh")
    lounge_mb.add_box(3.30, ROOF_Y0, 5.75, 7.50, ROOF_Y0 + 0.24, 6.65, "light_oak")
    lounge_mb.add_box(3.34, ROOF_Y0 + 0.24, 5.82, 7.46, ROOF_Y0 + 0.44, 6.62, "linen_cream")
    lounge_mb.add_box(3.30, ROOF_Y0 + 0.24, 5.72, 7.50, ROOF_Y0 + 0.78, 5.88, "linen_cream")
    lounge_mb.add_box(6.60, ROOF_Y0, 6.65, 7.50, ROOF_Y0 + 0.24, 8.55, "light_oak")
    lounge_mb.add_box(6.62, ROOF_Y0 + 0.24, 6.65, 7.42, ROOF_Y0 + 0.44, 8.52, "linen_cream")
    lounge_mb.add_box(7.36, ROOF_Y0 + 0.24, 6.65, 7.52, ROOF_Y0 + 0.78, 8.55, "linen_cream")
    lounge_mb.add_box(4.45, ROOF_Y0, 7.10, 5.95, ROOF_Y0 + 0.34, 8.15, "travertine_stone")
    for lx in (2.50, 4.10, 5.70):
        lounge_mb.add_box(lx, ROOF_Y0, 15.60, lx + 0.85, ROOF_Y0 + 0.28, 17.65, "light_oak")
        lounge_mb.add_box(lx + 0.04, ROOF_Y0 + 0.28, 15.66, lx + 0.81, ROOF_Y0 + 0.40, 17.60, "linen_cream")
        lounge_mb.add_box(lx + 0.04, ROOF_Y0 + 0.40, 17.15, lx + 0.81, ROOF_Y0 + 0.68, 17.60, "sage_fabric")
    scene.add_mesh_node("Roof_Resort_Lounge", lounge_mb, parent=roof_node)

    # Rooftop Water Feature (North-East reflecting basin with stepped spillway)
    rwf_mb = MeshBuilder("Roof_Water_Feature_Mesh")
    rwf_mb.add_box(7.00, ROOF_Y0, 15.50, 8.45, ROOF_Y0 + 0.40, 18.10, "travertine_stone")
    rwf_mb.add_box(7.14, ROOF_Y0 + 0.26, 15.64, 8.31, ROOF_Y0 + 0.34, 17.96, "ceramic_turquoise")
    rwf_mb.add_box(7.14, ROOF_Y0 + 0.34, 15.64, 8.31, ROOF_Y0 + 0.39, 17.96, "flowing_water")
    rwf_mb.add_box(8.18, ROOF_Y0 + 0.38, 16.25, 8.42, ROOF_Y0 + 0.85, 17.35, "travertine_stone")
    rwf_mb.add_box(8.14, ROOF_Y0 + 0.38, 16.37, 8.18, ROOF_Y0 + 0.78, 17.23, "flowing_water")
    scene.add_mesh_node("Roof_Water_Feature", rwf_mb, parent=roof_node)

    # Warm Architectural Lanterns & Pathway Bollards across Rooftop Resort
    lant_node = scene.add_node("Roof_Lanterns_Bollards", parent=roof_node)
    lantern_spots = [
        (2.10, 5.45), (8.40, 5.45),
        (2.10, 9.00), (8.40, 9.00),
        (2.10, 15.10), (8.40, 15.10),
        (2.10, 18.20), (8.40, 18.20),
    ]
    for i, (lx, lz) in enumerate(lantern_spots):
        scene.add_node(f"roof_lantern_{i}", parent=lant_node, mesh_index=lantern_idx, translation=(lx, ROOF_Y0, lz))

    # ==================================================================
    # 4. BADGIR WINDCATCHER TOWER (بادجير — full vertical multi-flue tower)
    # ==================================================================
    badgir_mb = MeshBuilder("Badgir_Windcatcher_Tower_Mesh")
    bx0, bx1 = BADGIR_X0, BADGIR_X1  # 8.40 .. 9.80
    bz0, bz1 = BADGIR_Z0, BADGIR_Z1  # 10.80 .. 13.40
    bt = 0.20
    tower_top = 11.20
    intake_y0 = 9.00
    intake_y1 = 10.65

    # Vertical shaft enclosure from Y=0.00 to Y=9.00 (West face open at GF for courtyard cooling arch)
    badgir_mb.add_box(bx0, GF_Y0, bz0, bx1, intake_y0, bz0 + bt, "sandstone_masonry")
    badgir_mb.add_box(bx0, GF_Y0, bz1 - bt, bx1, intake_y0, bz1, "sandstone_masonry")
    badgir_mb.add_box(bx1 - bt, GF_Y0, bz0 + bt, bx1, intake_y0, bz1 - bt, "sandstone_masonry")
    badgir_mb.add_box(bx0, GF_Y1, bz0 + bt, bx0 + bt, intake_y0, bz1 - bt, "sandstone_masonry")

    # Internal multi-flue X-baffles (4 aerodynamic wind flues)
    bmx = (bx0 + bx1) * 0.5
    bmz = (bz0 + bz1) * 0.5
    badgir_mb.add_box(bmx - 0.05, GF_Y1, bz0 + bt, bmx + 0.05, intake_y1, bz1 - bt, "travertine_stone")
    badgir_mb.add_box(bx0 + bt, GF_Y1, bmz - 0.05, bx1 - bt, intake_y1, bmz + 0.05, "travertine_stone")

    # Rooftop Windcatcher Intake Zone (Y = 9.00 .. 10.65)
    for cx0 in (bx0, bx1 - bt):
        for cz0 in (bz0, bz1 - bt):
            badgir_mb.add_box(cx0, intake_y0, cz0, cx0 + bt, intake_y1, cz0 + bt, "sandstone_masonry")
    badgir_mb.add_box(bx0, intake_y0, bmz - 0.07, bx0 + bt, intake_y1, bmz + 0.07, "sandstone_masonry")
    badgir_mb.add_box(bx1 - bt, intake_y0, bmz - 0.07, bx1, intake_y1, bmz + 0.07, "sandstone_masonry")

    num_louvers = 7
    for i in range(num_louvers):
        ly = intake_y0 + 0.16 + i * ((intake_y1 - intake_y0 - 0.32) / (num_louvers - 1))
        badgir_mb.add_box(bx0 + 0.03, ly, bz0 + bt, bx0 + bt - 0.03, ly + 0.045, bz1 - bt, "walnut_wood")
        badgir_mb.add_box(bx1 - bt + 0.03, ly, bz0 + bt, bx1 - 0.03, ly + 0.045, bz1 - bt, "walnut_wood")
        badgir_mb.add_box(bx0 + bt, ly, bz0 + 0.03, bx1 - bt, ly + 0.045, bz0 + bt - 0.03, "walnut_wood")
        badgir_mb.add_box(bx0 + bt, ly, bz1 - bt + 0.03, bx1 - bt, ly + 0.045, bz1 - 0.03, "walnut_wood")

    # Stepped Islamic Cornice & Crown Cap (strictly <= X=10.0)
    badgir_mb.add_box(bx0 - 0.08, intake_y1, bz0 - 0.08, min(bx1 + 0.08, FOOTPRINT_X), intake_y1 + 0.22, bz1 + 0.08, "sandstone_masonry")
    badgir_mb.add_box(bx0 - 0.14, intake_y1 + 0.22, bz0 - 0.14, min(bx1 + 0.14, FOOTPRINT_X), intake_y1 + 0.38, bz1 + 0.14, "travertine_stone")
    badgir_mb.add_box(bx0 - 0.04, intake_y1 + 0.38, bz0 - 0.04, min(bx1 + 0.04, FOOTPRINT_X), tower_top, bz1 + 0.04, "walnut_wood")

    scene.add_mesh_node("Badgir_Windcatcher_Tower", badgir_mb, parent=root)

    # ==================================================================
    # 5. ISLAMIC GEOMETRIC & ARABESQUE ORNAMENTS (نقوش إسلامية)
    # ==================================================================
    orn_node = scene.add_node("Islamic_Ornaments_Engravings", parent=root)
    orn_mb = MeshBuilder("Islamic_Ornaments_Engravings_Mesh")

    # 1. Geometric interlocking frieze bands along South front facade (between GF/FF & roof cornice)
    orn_mb.add_islamic_frieze_band("x", FRONT_GARDEN_Z, -1.0, 0.25, 9.75, 3.22, 0.32, depth=0.05)
    orn_mb.add_islamic_frieze_band("x", FRONT_GARDEN_Z, -1.0, 0.25, 9.75, 6.72, 0.32, depth=0.05)
    orn_mb.add_islamic_frieze_band("x", FRONT_GARDEN_Z, -1.0, 0.25, 9.75, 7.72, 0.34, depth=0.055)
    # Front garden boundary wall inner frieze band (Z = 0.20 protruding +Z into garden so Z >= 0.00!)
    orn_mb.add_islamic_frieze_band("x", WALL_T, 1.0, 3.20, 9.70, 1.82, 0.30, depth=0.04)

    # 2. Stepped muqarnas-inspired entrance portal crowns framing Main Entry & Diwan External Entry
    orn_mb.add_muqarnas_portal_crown("x", FRONT_GARDEN_Z, -1.0, 0.90, 1.85, 2.15)
    orn_mb.add_muqarnas_portal_crown("x", FRONT_GARDEN_Z, -1.0, 5.05, 6.00, 2.15)

    # 3. Carved interior decorative wall panels in Diwan (West wall) & Reception Hall (West party wall)
    # Reception Hall framed geometric stone/brass relief panel (X = 0.21..0.26, Z = 6.60..8.60, Y = 1.15..2.45)
    orn_mb.add_box(0.21, 1.15, 6.60, 0.24, 2.45, 8.60, "travertine_stone")
    orn_mb.add_islamic_frieze_band("z", 0.24, 1.0, 6.70, 8.50, 2.20, 0.22, depth=0.03)
    orn_mb.add_islamic_frieze_band("z", 0.24, 1.0, 6.70, 8.50, 1.18, 0.22, depth=0.03)
    # Diwan framed geometric relief panel on West interior wall (X = 4.80..4.85, Z = 5.40..7.30, Y = 1.15..2.45)
    orn_mb.add_box(4.80, 1.15, 5.40, 4.83, 2.45, 7.30, "travertine_stone")
    orn_mb.add_islamic_frieze_band("z", 4.83, 1.0, 5.50, 7.20, 2.20, 0.22, depth=0.03)
    orn_mb.add_islamic_frieze_band("z", 4.83, 1.0, 5.50, 7.20, 1.18, 0.22, depth=0.03)

    scene.add_mesh_node("Islamic_Ornaments_Friezes_Portals", orn_mb, parent=orn_node)

    # 4. Instanced 3D 8-pointed Khatam Star Medallions (front facade, courtyard arch spandrels, Diwan & Reception panels)
    # Facing South (-Z): rot_y = pi
    south_medallions = [
        (3.25, 3.00, FRONT_GARDEN_Z - 0.01, star_medallion_sm_idx),
        (7.90, 3.00, FRONT_GARDEN_Z - 0.01, star_medallion_sm_idx),
        (3.25, 5.30, FRONT_GARDEN_Z - 0.01, star_medallion_lg_idx),
        (6.65, 5.30, FRONT_GARDEN_Z - 0.01, star_medallion_sm_idx),
    ]
    for i, (mx, my, mz, m_idx) in enumerate(south_medallions):
        scene.add_node(
            f"ornament_facade_star_{i}",
            parent=orn_node,
            mesh_index=m_idx,
            translation=(mx, my, mz),
            rot_y=math.pi,
        )

    # Courtyard pointed-arch spandrel reliefs (South & North courtyard Iwan faces)
    spandrel_medallions = [
        (3.45, 2.88, 9.61, 0.0),
        (4.35, 2.88, 9.61, 0.0),
        (3.45, 2.88, 14.59, math.pi),
        (4.65, 2.88, 14.59, math.pi),
        (5.85, 2.88, 14.59, math.pi),
    ]
    for i, (mx, my, mz, ry) in enumerate(spandrel_medallions):
        scene.add_node(
            f"ornament_spandrel_star_{i}",
            parent=orn_node,
            mesh_index=star_medallion_sm_idx,
            translation=(mx, my, mz),
            rot_y=ry,
        )

    # Interior carved star medallions centered inside Reception Hall & Diwan relief panels
    scene.add_node(
        "ornament_reception_panel_star",
        parent=orn_node,
        mesh_index=star_medallion_lg_idx,
        translation=(0.24, 1.80, 7.60),
        rot_y=math.pi * 0.5,
    )
    scene.add_node(
        "ornament_diwan_panel_star",
        parent=orn_node,
        mesh_index=star_medallion_lg_idx,
        translation=(4.83, 1.80, 6.35),
        rot_y=math.pi * 0.5,
    )
    # Badgir courtyard arch spandrel medallions facing West (-X: rot_y = -pi/2)
    scene.add_node(
        "ornament_badgir_spandrel_s",
        parent=orn_node,
        mesh_index=star_medallion_sm_idx,
        translation=(BADGIR_X0 - 0.01, 2.88, BADGIR_Z0 + 0.35),
        rot_y=-math.pi * 0.5,
    )
    scene.add_node(
        "ornament_badgir_spandrel_n",
        parent=orn_node,
        mesh_index=star_medallion_sm_idx,
        translation=(BADGIR_X0 - 0.01, 2.88, BADGIR_Z1 - 0.35),
        rot_y=-math.pi * 0.5,
    )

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
