# Islamic House (`200 m²`) — Architectural glTF 2.0 (`.glb`) Model (v2)

Isolated, deterministic procedural 3D architectural model of a **200 m² two-story attached-wall Arab/Iraqi Islamic residence with an external front garden + fountain, internal Arab courtyard, semi-transparent structural walls, Islamic geometric ornaments, large panoramic windows, planted rooftop resort, and Badgir windcatcher tower**, exported as a validated binary **glTF 2.0 (`.glb`)** asset (`islamic_house_200m.glb`).

> **Strict Isolation**: All files live exclusively under `side-projects/islamic-house-200m/` so the entire directory can be removed cleanly without affecting any other part of the repository.

---

## Architectural Schedule & Dimensions (v2)

| Specification | Value |
|---|---|
| **Coordinate System** | glTF 2.0 right-handed, Y-up, meters (`1 unit = 1 m`) |
| **Footprint** | **200.0 m²** (`10.00 m × 20.00 m`, `X ∈ [0.0, 10.0]`, `Z ∈ [0.0, 20.0]`) |
| **Plot Layout (Attached-Wall)** | **1 open facade only (South/Front `Z = 0.0`)**; **West (`X=0.0..0.20`), East (`X=9.80..10.0`), and North/Rear (`Z=19.80..20.0`)** are solid attached party walls with **zero rear setback** and **zero exterior openings/windows** |
| **External Front Garden Setback** | `Z ∈ [0.00, 4.20 m]` open-to-sky front garden with octagonal Islamic fountain, stone walkways, planters, olive trees, External WC & External Washbasin |
| **Ground Floor** | Floor top `Y = 0.00 m`, clear interior wall height **`3.25 m`** (`Y = 0.00..3.25 m`) |
| **Intermediate Slab** | `0.25 m` structural slab (`Y = 3.25..3.50 m`) with courtyard & stair voids |
| **First Floor** | Floor top `Y = 3.50 m`, clear interior wall height **`3.25 m`** (`Y = 3.50..6.75 m`) |
| **Roof Slab & Resort** | `0.25 m` slab (`Y = 6.75..7.00 m`), parapet (`Y = 7.00..8.10 m`), pergola (`Y = 7.00..9.65 m`), Badgir tower rising to `Y = 11.20 m` |
| **Wall Thickness & Transparency** | **`0.20 m` (`20 cm`)** structural walls using semi-transparent `white_wall` (`alphaMode: "BLEND"`, `baseColorFactor = [0.95, 0.95, 0.94, 0.32]`, `doubleSided: true`) so all interiors remain clearly visible from outside; floors, furniture, ornaments, Mashrabiya, and fixtures remain opaque |
| **White Floor (`الأرض بيضاء`)** | Unified opaque satin/matte white PBR floor (`baseColorFactor = [0.95, 0.95, 0.94, 1.0]`) |
| **Mirrors** | **Strictly 0** (zero mirror geometry, zero mirror nodes, zero mirror materials) |
| **Doors** | **13 standard human-scale doors** (`0.85–0.95 m` wide × `2.15 m` high; zero oversized doors), including Diwan dual doors and the reinforced rooftop safety lock door |

---

## Floor-by-Floor Room Program (Inspectable Semantic Node Hierarchy)

Every floor and room is organized as an independent glTF node group so Blender or any glTF 2.0 viewer can toggle floors, roofs, and rooms individually:

1. **`GroundFloor` (`Y = 0.00..3.25 m`)**:
   - `GF_External_Front_Garden_Fountain`: Open-to-sky external front garden (`Z = 0.0..4.20 m`) bounded by a privacy street wall & standard entry gate (`door_gf_front_garden_gate`), featuring a prominent **small octagonal Islamic tiered fountain**, natural travertine walkways, raised planters, olive trees, flowering shrubs, and warm architectural lanterns.
   - `GF_External_WC` & `GF_External_Washbasin`: Compact enclosed external WC (`مرافق خارجي`, `door_gf_external_wc`) and carved outdoor travertine washbasin/sink (`مغسلة خارجية`) with backlit stone niche (zero mirrors!) serving Diwan and front garden guests.
   - `GF_Diwan`: Formal front guest reception majlis (`الديوان`) overlooking the external front garden and internal courtyard, featuring **BOTH** an external door (`door_gf_diwan_external`) directly from the front garden **AND** an internal door (`door_gf_diwan_internal`) into the Reception Hall.
   - `GF_Vestibule` & `GF_Reception_Hall`: Main house entry (`door_gf_main_entry`), floating walnut welcome console, and spacious central Reception Hall (`استقبال / هول`) with open axial sightlines straight through the pointed-arch Iwan into the Internal Courtyard and Dining area.
   - `GF_Courtyard_Lightwell`: Authentic **traditional internal Arab courtyard (`الفناء الداخلي`)** enclosed inside the attached-wall footprint (`X = 3.20..8.40, Z = 9.60..14.60`), open to the sky across both floors, framed by pointed-arch Iwans, lush planter beds with olive trees & shrubs, and a central turquoise splash pool fed by the Badgir salsabil rill.
   - `GF_Badgir_Waterfall_Shaft`: Cooling shaft opening onto the internal courtyard with a **9-step sculpted stone & turquoise ceramic wall waterfall** (`شلال في حائط بادجير`), translucent flowing water curtains, catch basin, and warm uplighting.
   - `GF_Internal_Washbasin` & `GF_Internal_WC`: Dedicated internal handwash station (`مغسلة داخلية`) with backlit turquoise stone niche (zero mirrors!) and separate enclosed internal WC (`مرافق داخلي`, `door_gf_internal_wc`).
   - `GF_Bathroom`: Full mirror-free ground-floor bathroom (`حمام`, `door_gf_bathroom`) with floating vanity, backlit stone niche, toilet, and walk-in glass shower.
   - `GF_Dining`, `GF_Prayer_Alcove`, & `GF_Kitchen`: Open dining table for 6 with linear brass pendant, quiet Musalla prayer alcove with backlit Mihrab niche, and modern integrated kitchen with flush full-height cabinetry, marble island, sink, faucet, induction cooktop, built-in oven, and bar stools.
   - `GF_Floating_Staircase`: Cantilevered open-riser oak treads anchored to the West party wall with clear glass & brass balustrade.
   - `GF_Large_Windows` & `GF_Mashrabiya_UpperWalls`: Wide panoramic architectural windows (`1.80–2.40 m × 1.85–2.10 m`) with slim dark bronze mullions & geometric brass transoms, plus 3D Mashrabiya upper screens strictly on the South open facade and internal courtyard walls.

2. **`FirstFloor` (`Y = 3.50..6.75 m`, `Z = 4.20..20.00 m`)**:
   - `FF_Courtyard_Gallery_Mashrabiya`: Overlook gallery wrapping the open-to-sky internal courtyard with **true 3D geometric Mashrabiya lattice screens (`مشربية هندسية بالمنور`)** and upper floating stair flight to the roof.
   - `FF_Large_Windows` & `FF_Mashrabiya_UpperWalls`: Wide panoramic windows (`1.80–2.20 m × 2.00–2.10 m`) on the South open facade and internal courtyard walls (zero openings on the 3 attached party walls).
   - `FF_Master_Bedroom` & `FF_Master_Bathroom`: Floating king platform bed, flush recessed East wardrobe, and mirror-free en-suite bathroom.
   - `FF_Second_Bedroom` & `FF_Upper_Bathroom`: Second bedroom with flush West wardrobe and study nook, plus mirror-free upper common bathroom.
   - `FF_Work_Studio` (**Dedicated Work / Studio Room — `غرفة عمل`**):
     - `Studio_Recessed_Library`: Full-height flush recessed walnut bookshelf with 4 bays, 6 backlit shelf tiers, individually modeled books/binders, and miniature architectural scale models.
     - `Studio_Computer_Workstation`: Wide ergonomic walnut desk, 34" ultrawide + vertical 27" monitors on articulated mount, detailed glass-side PC tower (motherboard, GPU, CPU cooler, RAM, PSU shroud, glowing intake fans), mechanical keyboard, mouse, pen display tablet, studio monitors, lamp, and ergonomic mesh chair.
     - `Studio_3D_Printer_Bench`: Fabrication workbench with enclosed CoreXY 3D printer, heated bed with in-progress miniature print, spool holder + PTFE tube, 4-spool filament rack, and precision tools.

3. **`RooftopResort` (`Y = 7.00 m+`, `Z = 4.20..20.00 m`)**:
   - `Roof_Access_Pavilion` & `Roof_Safety_Lock_Door` (`door_roof_safety_lock`): Enclosed stair access pavilion upgraded with a reinforced **lockable safety door** (`0.90 m × 2.15 m`) featuring steel-clad frame, heavy lock escutcheon plate, deadbolt/key cylinder, horizontal safety slide-bolt/latch bar, and lever handle.
   - `Roof_Pergola_Mashrabiya`, `Roof_Garden_Planters`, `Roof_Resort_Lounge`, `Roof_Water_Feature`, `Roof_Lanterns_Bollards`: Shaded Islamic geometric pergola, perimeter planters with palms/olive trees/shrubs, resort seating, sun loungers, shallow reflecting spillway basin, and warm bollards.

4. **`Badgir_Windcatcher_Tower` (`Y = 0.00..11.20 m`)**:
   - Full-height multi-flue windcatcher tower with internal X-baffle partitions (4 aerodynamic flues), louvered rooftop wind intakes on all four sides, and a stepped Islamic cornice crown.

5. **`Islamic_Ornaments_Engravings`**:
   - True 3D carved **8-pointed Khatam star medallions**, **geometric interlocking frieze bands** along the South front facade and roof cornice, **stepped muqarnas-inspired entrance portals**, **courtyard arch spandrel reliefs**, and **carved interior wall panels** in the Diwan & Reception Hall.

---

## Validation Results (v2)

Latest automated validation output (`validate_gltf.py` + `pytest` + `ruff check .`):

- **Binary GLB Size**: `2.16 MB` (`2,259,892 bytes`, well under 8 MB limit)
- **Scene Stats**: `216` nodes | `52` meshes | `32` materials | `80,658` unique vertices | `26,886` unique tris | `66,018` instanced tris
- **Footprint**: `10.00 m × 20.00 m = 200.00 m²` (Height `11.45 m`, World BBox `min=[0.0, -0.25, 0.0]`, `max=[10.0, 11.2, 20.0]`)
- **Walls**: `white_wall` verified `alphaMode="BLEND"`, `alpha=0.32`, `doubleSided=True`; `white_floor` verified opaque bright white
- **Attached Party Walls**: Zero doors, windows, clerestory glazing, or Mashrabiya openings on West, East, or North boundary walls
- **Doors**: All `13` doors verified strictly human-scale (`0.85–0.95 m × 2.15 m`), including `door_gf_diwan_external`, `door_gf_diwan_internal`, and `door_roof_safety_lock`
- **Mirrors**: `0`
- **Status**: `PASS (0 errors)`

---

## Regenerating & Validating

Zero external Python dependencies (Python 3.12 standard library only):

```bash
# Regenerate islamic_house_200m.glb deterministically
python3 side-projects/islamic-house-200m/generate_islamic_house_gltf.py

# Run binary glTF 2.0 + v2 architectural validator
python3 side-projects/islamic-house-200m/validate_gltf.py side-projects/islamic-house-200m/islamic_house_200m.glb

# Run automated pytest suite & ruff lint check
pytest side-projects/islamic-house-200m/
ruff check .
```
