---
name: liquid-blood
description: Draw translucent, refracting liquid glass icons, badges, cards, and animations with the liquid-blood CLI and Blood glass package. Use when designing glassmorphism UI, frosted/refracting shapes, or glass overlays.
metadata:
  goals:
    - 35Wigwhe0fQ
    - uFAQ9fvwcTc
    - dP4b2RoAnnc
---


# Liquid Blood

Liquid Blood draws translucent, refracting glass from plain-text `.glass` scenes (one shape per line), running headlessly without a window.

## Workflow Loop
1. **Write the scene:** 2–6 large, simple overlapping shapes. Glass shows itself where sheets lie on each other; thin lines do not read as glass.
2. **Check it:** `liquid-blood check scene.glass --json`
3. **Draw it:** `liquid-blood draw scene.glass --size 512 -o scene.png --json`
4. **Inspect:** Verify each overlap forms a clear new tone, sheet centers stay calm, and readability holds at target size.
5. **Animate:** Render key moments with `--time`, then export with `liquid-blood film scene.glass -o scene-film.png`.

## Integration & Craft Rules
- Leave out `back` for transparent PNGs/overlays.
- Draw every target size directly from `.glass` (never upscale PNGs).
- Use `--tone clear` or `--tone "#rrggbb"` for light/dark/tinted variants from one scene.
- In Blood programs, the `glass` package draws live.
- **What makes it look like glass:** one hue per drawing (let overlaps create tones), `body` above `hide` so overlaps brighten, a dark or colorful background to bend, and `bend 3` on top sheets to curl underlying edges at the rim.
