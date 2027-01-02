---
name: bitey
description: Build and test 2D/3D interactive apps, UI, glTF scenes, and headless frame renders with the Bitey ECS engine in Blood. Use when working with bitey.World, Column, wgpu-native rendering, or Blood ECS patterns.
metadata:
  goals:
    - dP4b2RoAnnc
    - 35Wigwhe0fQ
    - 54lg5AFPgAs
---


# Bitey Engine

Pure Blood ECS-based 2D/3D engine (`wgpu-native` + SDL3) with UI layout/text, glTF, shaders, physics, audio, saves, inspector, and headless screenshot rendering.

## Core Architecture
- **World (`@derive(bitey.World)`):** struct of `Column<T>` components, resources, events, and plugin sub-worlds.
- **Systems (`@derive(bitey.Each)` / `@derive(bitey.System)`):** `@derive(bitey.Each)` turns single-row functions into parallel/serial loops; `@derive(bitey.Systems)` service orders ticks ending with `@bitey.reaps`.
- **Safe column mutation:** `column.get(i)` returns `Option`; `column.edit(i) { mut it => ... }` mutates in place; `column.on(i)` returns a 0-or-1-element slice when returning/failing/calling a service.
- **Simulation vs. presentation:** keep deterministic tick state inside `World`, and keep assets, renderer, mixer, and UI outside it.
- **Units:** meters, seconds, radians; Y is up, cameras look along `-Z`.

## Headless Rendering & Inspection
- Headless simulation: `blood run mygame.main -- headless 600`
- Headless frame capture: `blood run mygame.main -- picture 90 build/picture.png` (always inspect the output PNG and check logs for asset-load warnings).
- API discovery: `blood map --sig 'bitey.Column.*'` and `blood show bitey.render.Camera`.
- Quality gate: `blood check`, `blood lint *.blood`, `blood test`.
- Never run two `blood` commands concurrently in the same project (shared `.blood/`).
