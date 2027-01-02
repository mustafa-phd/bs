---
name: bloodshot-3d-production-kit
description: Apply Bloodshot 3D PBR material recipes (GlowMap fix), shutter motion blur, SDF/fracture geometry, focal-plane camera tracking, CPU motion telemetry, and pure-Blood Foley audio synthesis. Use when building, optimizing, pacing, verifying, or mastering 3D scenes and audio in mustafa-phd/bs.
metadata:
  goals:
    - 35Wigwhe0fQ
    - dP4b2RoAnnc
    - CSV-7U6aWU0
    - uFAQ9fvwcTc
    - CYWFDAslH1Q
---

# Bloodshot 3D Production & Verification Kit

Use these verified Bloodshot patterns when building scenes, motion, audio, and QA gates in `mustafa-phd/bs` (keeping the repository's 16:9 YouTube `8K` and Facebook `1080p60` output profiles rather than the `1080x1920` vertical profile):

## 1. Materials, Lighting & Motion Blur
- **PBR Material Recipes (`Material3D`):** Use calibrated dielectric presets—solid glass (`ior: 1.52`, `transparent_shadows: true`), water (`ior: 1.333`, `dielectric_priority: 1u8`, `sigma_a`), clearcoat (`clearcoat: 0.8`, `coat_roughness: 0.12`), and subsurface scattering (`subsurface_radius`).
- **Avoid the Glow Trap:** Positive `emission` on opaque surfaces without an `emissive_map` bypasses normal shading. Bind a `1x1` white `GlowMap` (`lit_surface`) whenever an emissive accent still needs full PBR lighting.
- **True Sub-Frame Motion Blur:** Use shutter pairs (`begin_shutter(cam_start, cam_end, trace)`) and `dynamic_shutter_instance` (`PatchSource`) for moving cameras and deforming meshes, paired with `CinemaGrade` (`log_contrast`, `bloom_threshold`, `bloom_intensity`, `vignette`).

## 2. Procedural 3D Geometry & Camera
- **SDF + Vertex Baking:** Build organic/cut geometry via `SdfOp3D` (`SmoothUnion`, `SmoothIntersect`, `SmoothSubtract`) -> `sdf_mesh` -> `painted_mesh`.
- **Deformation & Fracture:** Use `Panel`/`Bending` `PatchSource` and complementary fracture halves (`fibre(z)`), plus batched `swarm` instancing for dense particle/debris sets.
- **Focal-Plane Camera:** Use `follow(aim, width, az, el, focus, blur)` to parameterize focal-plane width directly and cap distant defocus (`lens_radius`), combined with `whip`, `zoom`, and `pull` transitions.

## 3. Pacing & CPU Motion Telemetry
- **One-View Rule & Frame-0 Payoff:** Target `duration_s / 1.6` distinct visual evidence views per segment, and show the primary event or visual payoff from Frame 0.
- **Zero-GPU Telemetry (`--motion` / `survey`):** Run 30fps CPU motion and framing checks before rendering—measure sideways travel (`widths/s`), depth bands (`< 85%` / `> 115%`), and flag static holds (`< 0.17` widths/s and `< 8%` scale/s for `> 2.5s`).
- **Fast Inspection Order:** Spot-check contact frames (`near`) -> run CPU telemetry/mix checks (`build`) -> review contact sheets and per-second evidence (`look` / `REVIEW.md`) before full renders.

## 4. Pure-Blood Procedural Foley & Sync
- **Sample-Accurate Audio:** Synthesize 48 kHz stereo `audio.Buffer` Foley (`impact`, `crack`, `burst`, `sizzle`, `whoosh`, `rumble`) on the exact same `t` timebase as 3D motion and word-level captions, with automatic voiceover envelope ducking (`1.0 / (1.0 + 1.64 * gain)`).
