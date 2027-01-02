# Project Skills (`mustafa-phd/bs`)

This directory contains all **32 skills** used across the `mustafa-phd/bs` studio, Stitch Loop automation workflows, DevBox memory management, and optional local utilities. Each subdirectory contains a `SKILL.md` file with YAML frontmatter (`name`, `description`, and optional `read_only` or `metadata.goals` fields) and detailed domain instructions.

## 1. Custom Studio & Project Skills (12)

Domain-specific skills encoding repository craft, Blood language idioms, Bloodshot filmmaking, 3D lookdev, directing, procedural assets, 2D motion graphics, glassmorphism overlays, Arabic BiDi/headless inspection, ECS/determinism patterns, audio synthesis, and QA for `mustafa-phd/bs`.

| Skill | Summary / When to Use | Linked Stitch Loop Goal IDs |
|---|---|---|
| [`b2d`](./b2d/SKILL.md) | Build and headlessly test 2D/3D apps in Blood with `b2d`, including Arabic shaping/BiDi text, camera blends, capability-scoped hosts, and `B2D_SHOT` screenshot/entity inspection. | `dP4b2RoAnnc`, `CYWFDAslHmw`, `35Wigwhe0fQ` |
| [`bitey`](./bitey/SKILL.md) | Build and test 2D/3D interactive apps, UI, glTF scenes, and headless frame renders with the Bitey ECS engine in Blood (`bitey.World`, `Column`, `wgpu-native`, simulation-vs-presentation separation). | `dP4b2RoAnnc`, `35Wigwhe0fQ`, `54lg5AFPgAs` |
| [`blood`](./blood/SKILL.md) | Write, test, and ship Blood code, or work on the Blood compiler. Use when a task touches `.blood` files, a `package.blood` or `workspace.blood`, a Blood store directory, `@derive`, `compiler/`, or a Blood diagnostic. | `uFAQ9fvwcTc`, `CYWFDAslH1Q`, `54lg5AFPgAs`, `dP4b2RoAnnc`, `CYWFDAslHmw`, `35Wigwhe0fQ` |
| [`blood-sound`](./blood-sound/SKILL.md) | Compose, render, and QA music, foley, 3D room sound, and voice in pure Blood with `blood-sound` (zero-alloc 64-frame DSP kernels, procedural SFX, `Room3d`, `CueSheet`, loudness/true-peak QA). | `CYWFDAslH1Q`, `uFAQ9fvweIU`, `dP4b2RoAnnc`, `CSV-7U6aWU0` |
| [`bloodshot`](./bloodshot/SKILL.md) | Direct, write, render, and check Bloodshot films in Blood. Use for motion graphics, kinetic type, 3D modeling, materials, lights, simulation, cameras, acting, tracking, editing, sound, grading, slow renders, QA, and engine tools. | `uFAQ9fvwcTc`, `CYWFDAslH1Q`, `54lg5AFPgAs`, `dP4b2RoAnnc`, `CYWFDAslHmw`, `35Wigwhe0fQ`, `CSV-7U6aWU0`, `XQiMSaFW-nk`, `uFAQ9fvweIU` |
| [`bloodshot-3d-production-kit`](./bloodshot-3d-production-kit/SKILL.md) | Apply Bloodshot 3D PBR material recipes (GlowMap fix), shutter motion blur, SDF/fracture geometry, focal-plane camera tracking, CPU motion telemetry, and pure-Blood Foley audio synthesis when building, optimizing, pacing, verifying, or mastering 3D scenes and audio. | `35Wigwhe0fQ`, `dP4b2RoAnnc`, `CSV-7U6aWU0`, `uFAQ9fvwcTc`, `CYWFDAslH1Q` |
| [`bloodshot-official-craft`](./bloodshot-official-craft/SKILL.md) | Official Bloodshot studio craft, 3D/2D APIs, flux-calibrated lighting, kinetic typography (`DisplayLine`), easing, `MixGraph` audio mastering, and `FilmParams` parametric CLI patterns from `anomalyco/bloodshot`. | `35Wigwhe0fQ`, `dP4b2RoAnnc`, `uFAQ9fvwcTc`, `CSV-7U6aWU0`, `CYWFDAslH1Q`, `CYWFDAslHmw`, `54lg5AFPgAs` |
| [`bloodymary`](./bloodymary/SKILL.md) | Create and critique 2D animated videos, kinetic typography, charts, and overlays with BloodyMary (`bm`) in Blood (deterministic frame evaluation, Fritsch-Butland overshoot-free curves, contact-sheet critique). | `35Wigwhe0fQ`, `uFAQ9fvwcTc`, `CSV-7U6aWU0`, `dP4b2RoAnnc` |
| [`cartoon-directing-and-qc`](./cartoon-directing-and-qc/SKILL.md) | Apply stateless `f(t)` directing, decoupled shot timing, layered micro-acting beats, off-axis camera grammar, and 8-point contact-sheet continuity QC when directing, animating, pacing, or reviewing 3D documentary and explanatory scenes. | `35Wigwhe0fQ`, `CSV-7U6aWU0`, `uFAQ9fvwcTc`, `dP4b2RoAnnc`, `WSlMpP3XPpU` |
| [`free-range-bloodshot-techniques`](./free-range-bloodshot-techniques/SKILL.md) | Bloodshot filmmaking, cinematography, `CinemaGrade` print, procedural 3D/SDF/volumetrics, FFmpeg 16-bit dithering, and procedural audio patterns distilled from `jackdnl/free-range`. | `35Wigwhe0fQ`, `CSV-7U6aWU0`, `dP4b2RoAnnc`, `CYWFDAslH1Q`, `uFAQ9fvwcTc` |
| [`liquid-blood`](./liquid-blood/SKILL.md) | Draw translucent, refracting liquid glass icons, badges, cards, and animations with the `liquid-blood` CLI and Blood `glass` package (single-hue overlap tones, `bend 3` refraction, direct target-size rendering). | `35Wigwhe0fQ`, `uFAQ9fvwcTc`, `dP4b2RoAnnc` |
| [`orc-blood-techniques`](./orc-blood-techniques/SKILL.md) | 3D lookdev, 5-layer PBR weathering, camera framing/safety, automated QA, and Blood `0.0.29` idioms distilled from `TheOrcDev/orc-blood`. | `35Wigwhe0fQ`, `dP4b2RoAnnc`, `uFAQ9fvwcTc`, `CSV-7U6aWU0`, `54lg5AFPgAs` |

## 2. Loop Workspace Skills (16)

Platform and orchestration skills used by Stitch Loop research runs, insight discovery, solution design, UI capture, mockup generation, and session trace investigations.

| Skill | Summary / When to Use |
|---|---|
| [`insight-guidelines`](./insight-guidelines/SKILL.md) | Use when authoring, updating, or reviewing an insight to follow field rules, priority and altitude definitions, and evidence guidelines. |
| [`insight-protocol`](./insight-protocol/SKILL.md) | Use when creating, updating, validating, or harvesting insight and evidence JSON files and investigation reports in the sandbox. |
| [`insight-workflow`](./insight-workflow/SKILL.md) | Use when running an investigation to update existing insights and discover new ones. |
| [`investigate-coding-task`](./investigate-coding-task/SKILL.md) | Use when answering user questions about a coding task, GitHub Pull Request URL, or feature branch, debugging task failures, inspecting a task's session trace, or sending follow-up instructions to a task. |
| [`investigate-insight`](./investigate-insight/SKILL.md) | Use when answering user questions about an insight, checking how an insight changed across updates, or verifying its investigation report and session trace. |
| [`investigate-session-trace`](./investigate-session-trace/SKILL.md) | Use when fetching and inspecting the session trace of an insight or coding task run to answer user questions about why an agent took an action, verify tool execution evidence, or debug errors. |
| [`investigation-report-guidelines`](./investigation-report-guidelines/SKILL.md) | Use when authoring or reviewing an investigation report in `/tmp/investigation-reports/`. |
| [`manage-skills`](./manage-skills/SKILL.md) | Use when a user asks to inspect, create, or update workspace skills, or when proposing skill updates from user feedback. |
| [`priority-metrics`](./priority-metrics/SKILL.md) | Use when defining, reevaluating, or recording measurements for the product priority's metrics. |
| [`run-web-app`](./run-web-app/SKILL.md) | Use when starting or reusing a web app dev server in the sandbox (installing dependencies if needed), or when capturing and verifying a PNG screenshot of a route at a requested viewport size. |
| [`solution-guidelines`](./solution-guidelines/SKILL.md) | Use when authoring or reviewing solution sets and markdown specs to follow template, field, and citation rules. |
| [`solution-protocol`](./solution-protocol/SKILL.md) | Use when creating, validating, or harvesting solution JSON files and markdown specs in `/tmp/solutions/`. |
| [`solution-workflow`](./solution-workflow/SKILL.md) | Use when orchestrating or authoring proposed technical solutions for qualifying active insights. |
| [`stitch-design`](./stitch-design/SKILL.md) | Use when designing UI-facing solution options and the stitch tool provider is available to create, inspect, or update Stitch Design mockups. |
| [`system-overview`](./system-overview/SKILL.md) | Use when running as part of the insight discovery and solution generation team to understand the mission, domain concepts, and sandbox layout. |
| [`system-workflow`](./system-workflow/SKILL.md) | Use when coordinating an end-to-end Loop research run: seeding sandbox context and repos, measuring priority metrics, discovering insights, designing solutions, and saving results via the Loop APIs. |

## 3. Memory Skills (3)

Persistent DevBox memory filesystem (`~/memory/default`) and `mfs-lite` (`mfs`) CLI skills for storing, debugging, and synthesizing cross-session technical memories.

| Skill | Summary / When to Use |
|---|---|
| [`memory`](./memory/SKILL.md) | Read, write, organize, and semantically search persistent markdown memories in the DevBox memory filesystem (`~/memory/default`) using standard file tools and the `mfs-lite` (`mfs`) CLI. |
| [`memory-debug`](./memory-debug/SKILL.md) | Run diagnostics for the `mfs-lite` FUSE mount (`~/memory`, backed by `~/.gemini/jetski/memory/mount`) and Dumbo reverse tunnel (`$MFS_ADDR` / `dumbo.tunnel:80`) inside DevBox. |
| [`memory-study`](./memory-study/SKILL.md) | Performs autonomous deep study on diverse input sources (codebases, docs, or websites) to synthesize rich narrative memories into `~/memory/default`. |

## 4. Local Utility Skills (1)

Optional on-demand local desktop/CLI utility skills (not used in headless CI or studio rendering pipelines).

| Skill | Summary / When to Use |
|---|---|
| [`hex`](./hex/SKILL.md) | Read local Hex dictation history, meeting transcripts, vocabulary, and Hex Annotate screen captures via CLI or read-only MCP when explicitly requested. |
