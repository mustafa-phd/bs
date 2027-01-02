---
name: orc-blood-techniques
description: 3D lookdev, 5-layer PBR weathering, camera framing/safety, automated QA, and Blood 0.0.29 idioms from TheOrcDev/orc-blood. Use when building or reviewing 3D scenes, materials, cameras, or Blood 0.0.29 code in mustafa-phd/bs.
metadata:
  goals:
    - 35Wigwhe0fQ
    - dP4b2RoAnnc
    - uFAQ9fvwcTc
    - CSV-7U6aWU0
    - 54lg5AFPgAs
---

# `TheOrcDev/orc-blood` Techniques for `mustafa-phd/bs`

Distilled from `https://github.com/TheOrcDev/orc-blood` (Blood `0.0.29`, `kit` & `kit/plain/*.wgsl`).

## 1. 5-Layer PBR Surface & Weathering Recipe
Apply to `OpenPBR` materials, `FacilityKit` architectural assets, and procedural `.glb` models (`models/*.blood` / `sculpt.mjs`) so surfaces never look flat or plastic:
1. **Broad tonal patches (~0.5 m):** Low-frequency Perlin/billow light and dark color variation.
2. **Crevices & worn edges:** Darkened recessed cavities (`at.open` / sky occlusion) paired with rubbed, paler, lower-roughness highlights on protruding edges (`at.edge`).
3. **Directional weathering:** Vertical grime/rain streaks under ledges, dust/moss accumulation on upward-facing (`+Y`) normals, and ground-contact dirt near `y = 0`.
4. **Micro-relief (`dist`):** Millimetre-scale grain, pits, and chisel/tool marks baked into normal maps without inflating triangle count.
5. **Coupled roughness:** Vary roughness inversely with wear (e.g., `0.82 - 0.2 * rubbed`) so specular highlights break up naturally across surfaces.

## 2. Eliminating the "Six Beginner Tells"
1. **Smooth/even plastic surfaces** -> Break up with multi-scale albedo and roughness variation.
2. **Bare geometric primitives** -> Add bevels, chamfers, trims, and secondary breakup.
3. **Clean floor/wall seams** -> Dress seams with dark ambient-occlusion rims, rubble, dirt, or base plinths so props never look floating.
4. **Identical repeated props** -> Apply deterministic variation (`kit.dice(seed, "name")`): `0.85..1.15` scale, yaw rotation, and subtle tint shifts.
5. **Cluttered overlays** -> Keep text/HUD away from the primary 3D subject.
6. **Monotone haze/fog** -> Preserve foreground contrast and depth separation.

## 3. Camera Framing, Safety & Transitions (`kit/camera.blood`, `kit/shots.blood`)
- **Asymmetric Framing (`aside`):** Shift the camera target (`aside = 0.5` for right-half subject) so the 3D focal point sits cleanly on the right while RTL Arabic cards/text occupy the left, without perspective distortion.
- **Sphere-Swept Camera Safety (`Follow`, `EYE = 0.25 m`):** Sweep a `0.25 m` radius sphere (`first_ball`) along camera paths to prevent wall/prop clipping automatically.
- **Jump-Free Shot Handoffs:** Use `shot_cut`, `shot_glide`, `shot_path`, and `shot_home(..., land)` for smooth, velocity-continuous transitions.

## 4. Time-of-Day & Atmospheric Coupling (`kit/daylight.blood`, `clouds.blood`)
- Drive sun/moon direction, `sun_color`, `sky`, `horizon`, `shade`, `stars`, and `lamps` from a single `hour` curve, optionally layered with drifting `CloudShade` for natural light variation.

## 5. Automated Lookdev, Spatial & Determinism QA
- **Reference Mood Diffing (`orc see --match target.jpg`):** Compare rendered palette/mood against reference imagery and iterate with multi-angle inspection (`--size 1440x810`).
- **Headless Spatial Inspector (`orc sense`):** Verify object names, states, and screen visibility programmatically without needing a browser.
- **Double-Run Determinism (`orc play`):** Run with fixed seed and step (`1/60 s`) twice to guarantee bit-identical output.
- **Animation & Rig QA (`orc model`):** Check for foot slip, ground penetration/floating, skin folding, and loop-seam jolts.

## 6. Blood `0.0.29` Language Idioms & Traps
- **No `use` / `import` / `::`:** Use dotted module paths (`kit.vec3`, `std.f32.atan2`).
- **Mutability:** `let` is mutable by default (`let mut` is rejected). Non-receiver `mut` parameters must repeat `mut` at call sites (`step(mut hero, ...)`).
- **Methods & Constants:** No inherent `impl` blocks—define free methods (`pub fn Camera.placed(c: Camera, ...)`). `const` requires explicit type (`priv const X: f32 = 1.0`).
- **Enums & Patterns:** Dot-prefixed variants (`.Some(x)`, `.None`); use `is` and `let ... else`; `@derive(Copy, Eq)` (`.clone()` is built in).
- **Closures & Loops:** `{ x => body }` closures cannot capture outer variables if stored in `let` (use `priv fn`). Stateful loops use `loop (...) { continue(...) }`. Keep call chains under ~200 calls per statement.
