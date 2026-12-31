# Islamic House (`200 m²`) — Architectural glTF 2.0 (`.glb`) Model

Isolated, deterministic procedural 3D architectural model of a **200 m² two-story Islamic residence with a planted resort-style rooftop and Badgir windcatcher tower**, exported as a validated binary **glTF 2.0 (`.glb`)** asset (`islamic_house_200m.glb`).

> **Strict Isolation**: All files live exclusively under `side-projects/islamic-house-200m/` so the entire directory can be removed cleanly without affecting any other part of the repository.

---

## Architectural Schedule & Dimensions

| Specification | Value |
|---|---|
| **Coordinate System** | glTF 2.0 right-handed, Y-up, meters (`1 unit = 1 m`) |
| **Footprint** | **200.0 m²** (`10.00 m × 20.00 m`, `X ∈ [0.0, 10.0]`, `Z ∈ [0.0, 20.0]`) |
| **Ground Floor** | Floor top `Y = 0.00 m`, clear interior wall height **`3.25 m`** (`Y = 0.00..3.25 m`) |
| **Intermediate Slab** | `0.25 m` structural slab (`Y = 3.25..3.50 m`) with courtyard & stair voids |
| **First Floor** | Floor top `Y = 3.50 m`, clear interior wall height **`3.25 m`** (`Y = 3.50..6.75 m`) |
| **Roof Slab & Resort** | `0.25 m` slab (`Y = 6.75..7.00 m`), parapet (`Y = 7.00..8.10 m`), pergola (`Y = 7.00..9.65 m`), Badgir tower rising to `Y = 11.20 m` |
| **Wall Thickness** | **`0.20 m` (`20 cm`)** consistently on structural exterior & interior walls |
| **White Floor (`الأرض بيضاء`)** | Unified satin/matte white PBR floor (`baseColorFactor = [0.95, 0.95, 0.94, 1.0]`) |
| **Mirrors** | **Strictly 0** (zero mirror geometry, zero mirror nodes, zero mirror materials) |
| **Doors** | **8 standard human-scale doors** (`0.85–0.95 m` wide × `2.15 m` high; zero oversized doors) |

---

## Floor-by-Floor Room Program (Inspectable Semantic Node Hierarchy)

Every floor and room is organized as an independent glTF node group so Blender or any glTF 2.0 viewer can toggle floors, roofs, and rooms individually:

1. **`GroundFloor` (`Y = 0.00..3.25 m`)**:
   - `GF_Vestibule`: Privacy-preserving Islamic bent entrance (Majaz) with recessed welcome niche and floating console.
   - `GF_Majlis_Living`: Open-plan living/majlis lounge with floating L-shaped modular sofa, low travertine coffee table, accent chairs, and flush recessed display niches.
   - `GF_Courtyard_Lightwell`: Open-to-sky central courtyard (`5.2 m × 5.0 m`) framed by North & South **pointed-arch Iwan arcades**, garden planting beds with olive trees & flowering shrubs, **small octagonal Islamic tiered fountain** with water jet, and a **salsabil water rill** linking the Badgir basin to the fountain.
   - `GF_Badgir_Waterfall_Shaft`: Cooling shaft opening onto the courtyard with a **9-step sculpted stone & turquoise ceramic wall waterfall** (`شلال في حائط بادجير`), translucent flowing water curtains, catch basin, and warm uplighting.
   - `GF_Dining` & `GF_Kitchen`: Open dining table for 6 with linear brass pendant, modern integrated kitchen with flush full-height cabinetry, marble island, undermount sink, gooseneck faucet, induction cooktop, built-in oven, and bar stools.
   - `GF_Prayer_Alcove`: Quiet Musalla alcove with recessed backlit Mihrab niche, prayer mat, and concealed flush utility cabinetry.
   - `GF_Guest_Bathroom`: Mirror-free bathroom with floating oak vanity, backlit ceramic niche, wall-hung toilet, and walk-in glass shower.
   - `GF_Floating_Staircase`: Cantilevered open-riser oak treads anchored to the West wall with clear glass & brass balustrade.
   - `GF_Mashrabiya_UpperWalls`: True 3D geometric star/octagonal fretwork screens along upper exterior wall zones.

2. **`FirstFloor` (`Y = 3.50..6.75 m`)**:
   - `FF_Courtyard_Gallery_Mashrabiya`: Overlook gallery wrapping the open-to-sky lightwell with **true 3D geometric Mashrabiya lattice screens (`مشربية هندسية بالمنور`)** and upper floating stair flight to the roof.
   - `FF_Master_Bedroom` & `FF_Master_Bathroom`: Floating king platform bed, flush recessed East wardrobe, and mirror-free en-suite with double floating vanity, backlit stone niche, soaking tub, and glass shower.
   - `FF_Second_Bedroom` & `FF_Upper_Bathroom`: Second bedroom with flush wardrobe and study nook, plus mirror-free upper common bathroom.
   - `FF_Work_Studio` (**Dedicated Work / Studio Room — `غرفة عمل`**):
     - `Studio_Recessed_Library`: Full-height flush recessed walnut bookshelf with 4 bays, 6 backlit shelf tiers, individually modeled multi-color/multi-height books & binders, and miniature architectural scale models (Islamic dome pavilion & Badgir windcatcher).
     - `Studio_Computer_Workstation`: Wide ergonomic walnut desk, 34" ultrawide + vertical 27" thin-bezel monitors on articulated dual mount, detailed PC tower with tempered glass side panel revealing internal ATX motherboard, dual-fan GPU, CPU cooler, RAM sticks, PSU shroud, and 3 glowing intake fans; mechanical keyboard with sculpted keycap clusters, mouse, desk pad, pen display tablet with stylus, angled studio monitor speakers, articulated brass desk lamp, and ergonomic mesh chair.
     - `Studio_3D_Printer_Bench`: Dedicated fabrication workbench with enclosed CoreXY aluminum-extrusion 3D printer, Z-leadscrews, XY linear rail gantry, extruder head with brass nozzle, heated build plate with an **in-progress miniature architectural print**, side filament spool + PTFE tube, LCD touch screen, 4-spool filament rack, and precision tool caddy.

3. **`RooftopResort` (`Y = 7.00 m+`)**:
   - `Roof_Pergola_Mashrabiya`: Shaded Islamic geometric timber pergola with overhead 3D Mashrabiya shade panels.
   - `Roof_Garden_Planters`: Perimeter raised stone garden beds planted with palms, olive/citrus trees, and flowering shrubs.
   - `Roof_Resort_Lounge`, `Roof_Water_Feature`, `Roof_Lanterns_Bollards`, `Roof_Access_Pavilion`: Outdoor resort seating, sun loungers, shallow reflecting spillway basin, warm architectural bollards, and enclosed stair pavilion with standard-sized roof access door.

4. **`Badgir_Windcatcher_Tower` (`Y = 0.00..11.20 m`)**:
   - Full-height multi-flue windcatcher tower with internal X-baffle partitions (4 aerodynamic flues), louvered rooftop wind intakes on all four sides, and a stepped Islamic cornice crown.

---

## Optical-Illusion Spatial Expansion Inventory (No Mirrors, No Oversized Doors)

1. **Open longitudinal & diagonal sightlines (`فتح خط النظر بدون قواطع`)** from Majlis through the Pointed-Arch Iwan, Central Courtyard, Fountain, and Dining/Kitchen.
2. **Unified white floor & warm-white wall continuity** blurring floor-wall transitions.
3. **Recessed wall niches, flush bookshelves & flush built-in wardrobes/cabinets** carved into wall alcoves without protruding into circulation space.
4. **Shadow-gap recessed baseboards & indirect perimeter ceiling coves** creating a floating-wall and floating-ceiling visual effect.
5. **Continuous linear brass floor & ceiling sightline inlays** guiding the eye along the 20 m longitudinal axis.
6. **Frameless upper clerestory / transom glass slits** for borrowed daylight.
7. **Cantilevered open-riser floating staircase & low-profile floating furniture** revealing continuous white floor underneath.

---

## Regenerating & Validating

Zero external Python dependencies (Python 3.12 standard library only):

```bash
# Regenerate islamic_house_200m.glb deterministically
python3 side-projects/islamic-house-200m/generate_islamic_house_gltf.py

# Run binary glTF 2.0 + architectural validator
python3 side-projects/islamic-house-200m/validate_gltf.py side-projects/islamic-house-200m/islamic_house_200m.glb

# Run automated pytest suite & ruff lint check
pytest side-projects/islamic-house-200m/
ruff check .
```
