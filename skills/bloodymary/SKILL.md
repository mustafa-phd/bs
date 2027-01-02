---
name: bloodymary
description: Create and critique 2D animated videos, kinetic typography, charts, and overlays with BloodyMary (bm) in Blood. Use when designing 2D motion graphics, deterministic frame evaluation, contact-sheet critique, or overshoot-free animation curves.
metadata:
  goals:
    - 35Wigwhe0fQ
    - uFAQ9fvwcTc
    - CSV-7U6aWU0
    - dP4b2RoAnnc
---


# BloodyMary (`bm`)

Deterministic 2D animation, character, kinetic typography, and motion-graphics engine written in Blood.

## Workflow Loop
1. **Scaffold & preview fast:** `bm new <template> -o scene.json && bm render scene.json -o sheet.png --sheet 4x3` (templates: `presenter`, `dialogue`, `story`, `promo`, `product`, `logo`, `chart`, `chart_bars`, `lower_third`, `loop`, `liquid`, `creature`).
2. **Validate:** `bm check scene.json` (fail-closed `check.compile` resolves all names, bounds numbers, collects all errors).
3. **Critique & inspect:** `bm critique scene.json --full --strips look` and inspect `6x4` contact sheets plus full-size stills for every text and contact frame.
4. **Render:** `bm render scene.json -o video.mp4`

## Engine Design & Motion Craft
- **Pure frame evaluation:** `eval.prepare` precomputes stateful memories (springs, contacts, follows); `eval.frame` evaluates any tick independently with zero cross-frame state.
- **Overshoot-free easing:** `auto` uses Fritsch-Butland monotonic cubic interpolation; `in`/`out`/`inout` match CSS curves.
- **Critically damped spring camera:** solved tick-by-tick; apply transforms in order: `keys -> follows -> parallax -> shakes` so shakes never separate parallax layers.
- **Premultiplied sRGB group fading:** fade an actor/group as a single composited buffer so overlapping parts never darken.
- **Deterministic particle seeding:** SplitMix64 seeded hierarchically by `(effect, emitter, particle, purpose)` so adding one effect never disturbs another.
- **Blind-test video rules:**
  - Keep key moments completely unobstructed (no smoke, flash, cut, or text over them).
  - Put text on a `screen` layer; never push-in on a list; clear old words before new ones enter.
  - Tie times to named markers (`hello.end`, `cut.contact-6`), not raw frame numbers.
  - Vary shot scale: wide, medium, and close shots; hold final frame 1–1.5s.
