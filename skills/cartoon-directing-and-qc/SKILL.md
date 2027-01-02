---
name: cartoon-directing-and-qc
description: Apply stateless f(t) directing, decoupled shot timing, layered micro-acting beats, off-axis camera grammar, and 8-point contact-sheet continuity QC. Use when directing, animating, pacing, or reviewing 3D documentary and explanatory scenes in mustafa-phd/bs.
metadata:
  goals:
    - 35Wigwhe0fQ
    - CSV-7U6aWU0
    - uFAQ9fvwcTc
    - dP4b2RoAnnc
    - WSlMpP3XPpU
---

# Cartoon Directing & Continuity QC Principles

Original directing, camera grammar, and visual continuity principles adapted for `mustafa-phd/bs` (native Blood + Bloodshot 16:9 YouTube `8K60` and Facebook `1080p60`). Zero source files, C++20/OpenGL code, characters, sets, or `1080x1920` assets from `cartoon-shorts.zip` are included or redistributed.

## 1. Stateless Pure-Time Evaluation & Decoupled Timing
- **Pure `f(t)` Evaluation:** Express every camera, prop, overlay, and lighting state as a deterministic pure function of elapsed time `t` (no hidden mutable state that drifts on backward seeks or parallel frame renders).
- **Decoupled Shot Timing (`name seconds speed`):** Keep shot names, durations, and pacing multipliers in a clean timing table separate from geometry/lookdev so pacing adjustments never require rewriting scene geometry.

## 2. Layered Micro-Acting & Secondary Motion Beats
- **Staggered Beat Layering:** Avoid simultaneous mechanical starts/stops. Stagger attention shifts and mechanical/UI transitions in layered sub-beats (e.g., focus/eyes lead -> primary rig/head overshoot with `back` easing -> crisp 2-frame state/blink swap -> damped body/panel settle).
- **Anticipation & Follow-Through:** Pair every major state transition or reveal with subtle anticipation and overshoot-settle so scenes feel alive without violating institutional editorial seriousness.

## 3. Off-Axis Camera Grammar
- **Off-Axis Staging (`0.4–0.8 m` offset):** Avoid dead-center flat frontal framing; stage hero equipment, buildings, and visual focal points slightly off-axis (`0.4–0.8 m`) to create natural depth parallax and clean RTL Arabic overlay space.
- **Cut Contrast (`> 30°`):** Adjacent camera cuts must change angle by more than `30°` (or clearly shift shot scale) to prevent jarring jump cuts.
- **Controlled Camera Motion:** Use `0.8–1.2 s` eased moves for deliberate reframing, slow `0.1–0.2 m/s` continuous drift/creep during narration holds so frames never freeze dead, and brief damped sinusoidal impact shake on physical contacts or data-event emphasis.

## 4. 8-Point Contact-Sheet Continuity QC
Before approving any sequence, inspect a multi-frame contact sheet across all 8 continuity dimensions:
1. **Framing & Safe Margins:** Subject stays cleanly within the 10% safe area with zero accidental clipping.
2. **Screen Direction & Axis:** Consistent RTL/visual flow and 180° rule across cuts.
3. **Cut Angle Contrast:** Every cut exceeds `30°` angle change or distinct focal-length shift.
4. **Scale & Ground Contact:** Props and buildings sit firmly on surfaces with proper contact shadows (no floating or interpenetration).
5. **Lighting & Color Continuity:** Consistent key light direction, exposure, and color temperature across sequential shots.
6. **Motion Continuity:** Smooth velocity handoffs with no static dead holds or abrupt teleport pops.
7. **Overlay & Legibility Separation:** Arabic titles/cards never collide with primary 3D focal points.
8. **Audio-Visual Beat Alignment:** Visual peaks, state swaps, and camera impacts land sample-accurately on narration/Foley beats.
