---
name: bloodshot-official-craft
description: Official Bloodshot studio craft, 3D/2D APIs, lighting, typography, easing, audio, and parametric CLI patterns from /anomalyco/bloodshot. Use when designing, building, or reviewing Bloodshot scenes and shared components in mustafa-phd/bs.
metadata:
  goals:
    - 35Wigwhe0fQ
    - dP4b2RoAnnc
    - uFAQ9fvwcTc
    - CSV-7U6aWU0
    - CYWFDAslH1Q
    - CYWFDAslHmw
    - 54lg5AFPgAs
---


# Official Bloodshot Studio Craft (`/anomalyco/bloodshot`)

Distilled patterns from the official Bloodshot repository (`https://github.com/anomalyco/bloodshot`: `ARCHITECTURE.md`, `AGENTS.md`, `docs/README.md`, `skills/bloodshot/references/`, and `src/examples/flagship/{celadon,copper_relay}.blood`).

## 1. 3D Scene, Geometry & Materials (`Scene3D`, `Geometry3D`, `Material3D`)
- **Build `Geometry3D` once** (`Y` up; `Mesh3D.panel()` spans 1 unit in XY):
  - Primitives: `Mesh3D.ring`, `slab_segs` (arc-length UVs, 0..8 segments), `cylinder`, `disc`, `panel`, `cyclorama` (seamless studio infinity backdrop), `hex_nut`, `arc_shell`, `perforated_plate`, `sphere`.
  - CSG & Organic: `SdfOp3D` (`.Box`, `.Cylinder`, `.Subtract`, `.SmoothUnion`, etc.) -> `sdf_mesh(..., SdfGrid3D)` (up to `1024^3` sparse grid) -> `painted_mesh(mesh, paint)` with linear `Paint3D { tint, source }` (use `Paint3D.srgb` before interpolation).
  - External 3D: `Geometry3D.glb(bytes)` / `glb_scene(bytes)` / `gltf_scene(json, uri, bin)` (dense TRIANGLES, PBR factors, `TEXCOORD_0` PNG/JPEG, linear `COLOR_0`, per-primitive materials). Note: no skinned animations/morph targets in importer; drive motion via `Transform3D` / `PatchSource` / `dynamic_shutter_instance`.
  - Analytic & Liquid: `SphereCloud3D` (GPU BVH analytic spheres), `surface_liquid` + `LiquidPreset` + `apply_meniscus` for fluids.
- **PBR & Texture Slots (`bloodshot probe`):**
  - Only `albedo_map` and `emissive_map` use sRGB (`RGBA8Unorm_sRGB`); all data slots (`normal_map`, `coat_normal_map`, `roughness_map`, `metallic_map`, `metallic_roughness_map`, `ao_map`, `height_map`, `wetness_map`, `alpha_map`) are linear.
  - `slope_image16` (`RG16Unorm`) / `normal_image16` (`RGBA16Unorm`, preserves Z for Toksvig specular AA) / `hdr_image16` (`RGBA16Float`, values > 1.0).
  - `metallic_roughness_map` follows glTF ORM packing (`G=roughness`, `B=metallic`, `R` ignored — bind `ao_map` separately).
  - Glass must be a closed outward-normal solid with air between distinct shells.

## 2. Studio Lighting, Atmosphere & Camera (`Trace3D`, `Camera3D`)
- **Lighting (`Scene3D`):**
  - `area_light` / `area_light_onesided`: aimed wrapper around `studio_light` taking total flux (`radiance = flux / (pi * w * h)`), hidden on primary camera rays.
  - `aimed_silk`: flux-calibrated soft-edged `silk` (cosine-squared feather, `4x` feather factor, hidden from camera).
  - `softbox` / `diffuser`: camera-visible hard/soft rectangles.
  - `haze_light`: `silk` + air participation; pair with `Trace3D.air` (`Air3D` Henyey-Greenstein phase `g`) for volumetric light shafts.
  - `spot` (with linear R gobo or `project`), `point_light` (`intensity / (softening2 + d^2)`), `directional` + `Geometry3D.daylight(hdr)` + `s.sunlight(panel, day)` (keep `Trace3D.exposure` fixed across a shot).
  - **Occlusiveness gotcha:** Camera-hidden lights (`area_light`, `studio_light`, `silk`, `aimed_silk`, `haze_light`) still cast opaque shadows for direct lights (even across feathered borders); only `bounce_card` and `scrim` skip direct-light shadow rays.
- **Camera & Shutter:**
  - `Camera3D.photograph(eye, target, ...)` or `Camera3D.f_stop(sensor_height, stop)` for physical DoF (`lens_radius`, `blades`, `blade_angle_deg`, `roll_deg`).
  - `Scene3D.begin_shutter(open_cam, close_cam, trace)` interpolates `eye`, `target`, `tan(fov_y/2)`, `focus_distance`, `lens_radius`, and `roll_deg` across the shutter for true path-traced motion blur.
  - Deterministic denoising: set `Trace3D { spp, bounces, sample_key: .Some(...), denoise_passes }`.

## 3. 2D Compositing, Kinetic Typography & Easing (`Stage`, `DisplayLine`, `CameraRig`)
- **2D Camera & Bleed:** Zoom/pan with `CameraRig` (`pan`, `push_in`, `reset`) before `compile_timeline()`. Declare intentional edge exits with `Stage.place_bleed` or `bleed_begin` / `bleed_end`.
- **Layers & Shaders:** Bracket moving/fading groups with `Stage.layer_begin` / `layer_end` + `LayerTransform` (max 64 flat layers, 8 linear stack slots). Use `Stage.surface` (`.glass`, `.sculpted`, `.brushed`), `Stage.shader` (`OpticalBeam`, `HatchSpan`, `InkWater` — 256 shader rects/pass), and `Stage.adjust` on `CanvasSpec { deep: true }`.
- **Kinetic Typography:** Shape once with `DisplayLine.shape(text, DisplayFace)` and animate per-glyph with `draw_with` + composable `GlyphPose.then(...)`: `MaskedRise`, `WordLanding`, `PushThrough`, `GlyphScatter`, `Typewriter`, `Scramble`, `MirrorReflect`, `HalationPass` (`draw_halated`), and `TabularDigits` / `Odometer` (sync ticks to `Odometer.lock_time(col)`).
- **Easing & Choreography:** Drive picture + sound on one `BeatGrid` (`Seq`); declare hard cuts in `Scene.cuts`. Never use `Smoothstep`/`smoother` on position, scale, or camera glides — use `Ease.snap()`, `Ease.whip()`, `ExpoOut`, `CircOut`, `Bezier`, or springs (`spring_snappy`, `spring_smooth`, `spring_camera`, `spring_tactile`, `spring_settle`).

## 4. Audio Mixing & Parametric CLI (`MixGraph`, `FilmParams`, `FilmHost`)
- **Parametric CLI:** Use `Look` struct + `FilmParams.float(FloatParam { domain: .Look, ... })` + `run_parametric_cli` inside `provide { bloodshot.FilmHost }` so `--set key=val` tunes lighting/materials without recompiling.
- **Audio (`MixGraph` & `SfxTrack`):** Keep silence silent (`room_tone_dbfs` defaults to `-120.0`; never inject `add_studio_bed` unless requested). `MixGraph.add_voice` levels to `-18 dBFS` active RMS and ducks music/foley via lookahead sidechain; master once via `master_clean` (BS.1770-4 / EBU R128) leaving AAC headroom (`<= -1.5 dBTP`).
