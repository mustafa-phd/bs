---
name: b2d
description: Build and headlessly test 2D/3D apps in Blood with b2d, including Arabic shaping/BiDi text, camera blends, and B2D_SHOT screenshot/entity inspection. Use when referencing b2d APIs, Arabic shaping/BiDi patterns, or headless Blood rendering tests.
metadata:
  goals:
    - dP4b2RoAnnc
    - CYWFDAslHmw
    - 35Wigwhe0fQ
---


# b2d v1.0

Immediate-mode 2D, 3D, and VR game engine written in Blood across Linux, Windows, Android, and WebAssembly.

## Core Patterns
- **Capabilities:** Place `provide { b2d.Host }` only in `main`; mark drawing/loading helpers with `needs { b2d.Host }`. Always pair `open`/`World`/`World3`/`AssetStore` with `defer .close()`.
- **Rendering:** Per-frame state (color, font, line width, blend, transform) resets every frame. Use `g.many` for instanced sprites and `g.begin_layer` / `g.layer` for static geometry.
- **2D vs 3D coordinates:** 2D has `(0, 0)` top-left, `+Y` down, clockwise radians; 3D has `+Y` up, `+Z` front.
- **Localization & Arabic RTL:** Built-in `Translations`, CLDR plurals, **Arabic shaping, bidirectional visual reordering, grapheme-cluster wrapping**, IME composition, and `Accessibility`.
- **3D & Cameras:** `CameraBlend2D`, `CameraBlend3D`, `CameraShake`, `Effects` (SSR, volumetric light/fog, TAA), `bake_lightmap`, `LightProbeGrid`, `ReflectionProbe`, `LodChain`, Draco decoding.
- **Headless Screenshot & Entity Inspection:**
  - `B2D_SHOT=60:frame.png SDL_VIDEO_DRIVER=offscreen SDL_AUDIO_DRIVER=dummy ./mygame`
  - `B2D_KEYS="30:Return 60:+D 130:click"` for deterministic scripted input.
  - `g.here("Label", x, y, w, h)` + `B2D_THINGS=1` to export labeled entity bounding boxes for external inspection.
