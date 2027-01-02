# Standards & Architecture Reference (`mustafa-phd/bs`)

> **Canonical, repository-verified inventory** of every technology, architecture layer, broadcast/media/typography/accessibility standard, certification, compliance rule, security/QA gate, and tool used across `mustafa-phd/bs` (including workspace standards and patterns inherited from `mustafa-phd/manim` references).
>
> Every entry marked **Active** below is verified against live code, schemas, and configuration in this repository. Techniques adopted from the **`3d-what-if-shorts.zip`** reference kit are explicitly labeled **Adopted Reference Kit (`3d-what-if-shorts.zip`)**, and directing/continuity principles adopted from **`cartoon-directing-and-qc`** are explicitly labeled **Adopted Reference Standard (`cartoon-directing-and-qc`)**, to distinguish them from currently wired `mustafa-phd/bs` implementations. Evaluated or discovered items intentionally **NOT** adopted are recorded in [Section 6](#6-evaluated--discovered-items-not-used--why).

---

## Table of Contents

1. [Core Technologies, Languages & Rendering Engines](#1-core-technologies-languages--rendering-engines)
2. [Repository & Code Architecture](#2-repository--code-architecture)
3. [Broadcast, Video, Image, Audio & Typography Standards](#3-broadcast-video-image-audio--typography-standards)
4. [Security, Provenance, Editorial & CI Compliance](#4-security-provenance-editorial--ci-compliance)
5. [Loop Governance & Sync Policy](#5-loop-governance--sync-policy)
6. [Evaluated / Discovered Items NOT Used & Why](#6-evaluated--discovered-items-not-used--why)

---

## 1. Core Technologies, Languages & Rendering Engines

| Technology / Component | Version / Spec | Role in `mustafa-phd/bs` | Verified Enforcement / Usage Paths |
| :--- | :--- | :--- | :--- |
| **Blood Language & Compiler** | `v0.0.28` (`workspace.blood`, `Makefile`), Clang `16+` backend | Primary implementation language for all scene/component libraries, standards validators, export/audio/SEO/QC CLIs, and episode chapters. Capability-based effects (`std.sys.Fs`, `std.sys.Process`, `std.sys.Env`, `std.sys.Stdio`). Locked deps (`color`, `materials`, `math`, `motion`, `noise`, `timeline`) pinned with `blake3` hashes. Release perf flags: `--release --opt=3 --lto=thin` (with `--opt=3` fallback), `BLOOD_CPU=x86-64-v3` default on `x86_64` (AVX2/FMA; locally overridable via `BLOOD_CPU=native`), `BLOOD_JOBS` / `BLOOD_THREADS`. | `workspace.blood`, `package.lock`, `Makefile`, `components/engine_bridge/accel_config.blood` |
| **Bloodshot Rendering Engine** | `v0.1.1` (`README.md`, `tools/lookdev/toolchain.blood`) | Native 3D/2D film rendering with `BLOODSHOT_TRACE=auto` (wgpu GPU + native CPU tracer fallback). CLI inspection & QA suite: CPU preflight (`verify`, `--lint --json`, `--dump-layout`), `catalog` (`bs_preflight discover`), `geom-qa` / `qa-glb`, `measure` (SSIM/Delta-E), `qa`, `flash-limit`, `sheet`, and targeted preview rendering (`--stills`, `--at`, `--from`/`--to`, `--crop`, `--pick`, `--set`). | `Makefile`, `components/engine_bridge/`, `tools/preflight/`, `tools/lookdev/`, `tools/shot_qc/` |
| **OpenPBR Materials & 5-Layer Weathering** | OpenPBR material model + deterministic 5-layer FBM weathering | Physically based architectural surfaces (IDs `101..127`): broad ~0.5 m tonal patches (`cloud_fbm_4`), crevice darkening + worn protruding edges, `+Y` upward dust + `y=0` ground grime, finite-difference micro-relief normal perturbation, and wear-coupled roughness modulation. | `components/scene/materials.blood`, `components/visuals/arch_pbr.blood`, `components/visuals/arch_pbr_weathering.blood`, `components/visuals/noise_2d.blood`, `components/engine_bridge/material_bridge.blood` |
| **Signed Distance Fields (SDF) & Raymarching** | Pure-Blood volumetric/architectural SDFs + `4x SSAA` | Procedural 3D architectural geometry, monuments, and volumetric/facility scenes traced via custom raymarching & SDF grid evaluators, with stratified `4x SSAA` for `>= 1280x720` stills (`still_renderer.blood`) and `Texture2D` SSAA sampling (`diegetic_mounts.blood`). | `components/scene/sdf_grid.blood`, `components/visuals/sdf_core.blood`, `components/visuals/arch_sdf_builders.blood`, `components/visuals/raymarch_camera.blood`, `components/visuals/diegetic_mounts.blood`, `components/engine_bridge/custom_sdf_tracer.blood`, `components/engine_bridge/scene_tracer.blood`, `components/engine_bridge/still_renderer.blood` |
| **glTF 2.0 / GLB Geometry Pipeline** | Khronos `glTF 2.0` binary (`.glb`) | Procedural and curated 3D props/assemblies with overflow-safe parsing, BVH acceleration, PBR material binding, and geometry QA caps (`<= 256` primitives, `<= 500k` vertices, `<= 1.5M` indices, `<= 32 MiB` file, `<= 8 MiB` embedded PNG) verified via `geom-qa` / `qa-glb`. | `components/visuals/glb_mesh.blood`, `components/visuals/glb_validate.blood`, `components/visuals/glb_bvh.blood`, `components/visuals/glb_pbr.blood`, `components/visuals/glb_qa.blood`, `components/visuals/glb_export.blood`, `components/visuals/eng_glb_library.blood`, `tools/preflight/geom_qa.blood`, `assets/models/*.glb` |
| **HDRI Image-Based Lighting (IBL)** | Radiance `.hdr` (RGBE) | Physically based environment lighting with pure-Blood RGBE decoding and fail-closed admission checks (magic/header validation, no `.Process` required). | `components/visuals/hdri_rgbe.blood`, `components/security/hdri_guard.blood`, `components/media/hdri_admission.blood`, `components/media/fetcher_hdri.blood`, `assets/hdri/*.hdr` |
| **OpenColorIO (`OCIO`) `AgX` & `CinemaGrade` Print** | `OCIO AgX` tone mapping + filmic print finishing | 16-bit deep linear rendering (`CanvasSpec { deep: true }`, `LinearFrame16`) plus direct `f64` linear grading (`apply_cinema_grade_print_f64_u16` / `apply_cinema_grade_print_f64_rgb8`, avoiding `LinearFrame16` quantization), routed through `AgX` tone mapping, dynamic `timing_ev` exposure adaptation (`[-0.35, +0.35]` EV), 2-pass separable `pyramid_bloom` + warm `halation` (`threshold: 1.35`, `intensity: 0.06`), `log_contrast` (`1.36` studio / `1.46` dramatic), `subtractive_sat` (`0.30`), radial `vignette` (`0.20`), and deterministic `grain` (`0.012`). | `components/scene/grading.blood`, `components/visuals/cinema_grade_print.blood`, `components/export/profiles.blood` |
| **Direct Bloodshot-to-FFmpeg POSIX FIFO Pipe** | `POSIX FIFO` (`mkfifo`, `yuv4mpegpipe`) + `libx265`/`libx264`/`soxr`/`aac` | Single-pass streaming from Bloodshot into FFmpeg over a private temporary `mkfifo` (`yuv4mpegpipe`) with zero intermediate encoded MP4/MKV files on disk, positional `"$@"` args (zero shell interpolation), per-input `-protocol_whitelist`, and `sws_dither=ed`. Dual encoder modes: **`PreviewSpeed`** (`ultrafast`, `fast_bilinear`, `draft`, `-compression_level 1 -pred none`) vs. **`ProductionMaxEfficiency`** (`slow`, `lanczos`, `print`). | `components/export/direct_pipe.blood`, `components/export/profiles.blood`, `components/export/encoder_tuning.blood`, `components/audio_master/mastering.blood` |
| **ONNX Runtime SigLIP VLM Semantic Gate** | `bs-vlm-siglip-base-patch16-224-int8-v7` (`onnxruntime`, `numpy`, `tokenizers`, `Pillow`) | Offline pinned INT8 SigLIP vision-language semantic verifier (`224x224`, 64 tokens, 768-dim embeddings) enforcing strict `B=1` ONNX inference (`DynamicQuantizeLinear` determinism invariant so quantization bounds never leak across batch neighbors), SHA-256 verified weights, cached text embeddings, adversarial distractors, hard-exclusion prompts, ONNX visual feature scoring (`scripts/vlm_scorer_features.py`), and fail-closed `BS_VLM_SCORER_BIN` sourcing/legacy-plate admission (`VLM_UNAVAILABLE` when unset in `components/media/vlm_guard.blood`). | `scripts/vlm_scorer.py`, `scripts/vlm_scorer_features.py`, `scripts/vlm_onnx_backend.py`, `scripts/vlm_onnx_artifacts.py`, `scripts/vlm_io.py`, `components/media/vlm_guard.blood`, `components/media/vlm_rerank.blood`, `tools/shot_qc/manifest_vlm_gate.blood` |
| **Pure-Blood `sfnt`/TrueType & SVG Rasterization** | OpenType/TrueType `.ttf` (`glyf` outlines) + SVG rasterizer | Native pure-Blood font parsing, Arabic RTL shaping (including Lam-Alef ligatures & BiDi digits), scanline glyph rasterization (`Kufam[wght].ttf`), and SVG logo rasterization into RGB24/RGB48 buffers — **without** headless Chromium (`no_headless_chrome: true`). | `components/engine_bridge/ttf_parser.blood`, `components/engine_bridge/ttf_glyf.blood`, `components/engine_bridge/arabic_rtl_shaper.blood`, `components/engine_bridge/glyph_rasterizer.blood`, `components/engine_bridge/still_renderer.blood`, `components/engine_bridge/svg_logo_raster.blood`, `components/engine_bridge/accel_config.blood` |
| **Motion Physics, Camera Splines & Beat Sync** | Spring / ballistic physics + `Catmull-Rom`, `C2` `B-spline`, `hold-glide` + `120 BPM BeatGrid` | Physically grounded camera/UI easing (`eval_spring`, `eval_ballistic_decel`), `Catmull-Rom` camera tracks (`eval_catmull_rom_track`), `C2` cubic `B-spline` (`eval_bspline_camera`) and 5-phase `hold-glide` (`eval_hold_glide_camera`) camera rigs, and unified `120 BPM` beat-grid synchronization (`BeatGrid.snap_ns()`). | `components/motion/timing_springs.blood`, `components/motion/camera.blood`, `components/motion/choreography.blood`, `components/engine_bridge/frame_resolver.blood`, `components/timing/timing.blood`, `components/audio_beat_grid/beat_grid_builder.blood`, `components/audio_master/beat_sync.blood` |
| **Python 3, `pytest`, `ruff`, `check-jsonschema`** | Python 3 + `ruff` (`E, F, B, S, UP`) + `pytest` + `check-jsonschema` | Supports offline ONNX VLM scoring, audio telemetry parsing, Make QC/dependency helpers (`scripts/qc_make_helper.py`, `scripts/gen_mk_deps.py`), JSON Schema validation of `standards/contract.v1.json` via `check-jsonschema`, and Python test suites (instant-merge workflow, Makefile DAG parity, VLM hardening/calibration). | `ruff.toml`, `Makefile`, `mk/deps.mk`, `scripts/*.py`, `tests/*.py`, `standards/contract.v1.json`, `standards/contract.schema.json` |
| **Curated Open-License Media Providers** | Keyless: `Poly Haven CC0`, `Wikimedia Commons`, `NASA API`, `Library of Congress`; optional keyed: `Pexels`, `Pixabay`, `Unsplash` | Programmatic media/HDRI/3D-model sourcing restricted to HTTPS allowlisted providers (`assets/image-source-domains.json`) with provenance manifests, SHA-256 pinning, and metadata/VLM admission gates (keyed providers enabled when `PEXELS_API_KEY`, `PIXABAY_API_KEY`, or `UNSPLASH_ACCESS_KEY` are set). | `assets/image-source-domains.json`, `components/media/fetcher_hdri.blood`, `components/media/fetcher_wiki_categories.blood`, `components/media/fetcher_nasa.blood`, `components/media/fetcher_loc.blood`, `components/media/fetcher_keyed_providers.blood` |
| **External Media & Shader CLI Tools** | `ffmpeg`, `ffprobe`, `glslc`, `tesseract` (optional OCR) | Media encoding/probing, shader compilation check, and optional live OCR legibility measurement (honest `INCOMPLETE` verdict when `tesseract` is absent). | `Makefile`, `tools/lookdev/toolchain.blood`, `tools/shot_qc/iso9241_verdict.blood`, `tools/shot_qc/external_adapters.blood` |
| **`cartoon-directing-and-qc` Motion & Camera Grammar** | **Adopted Reference Standard** (`cartoon-directing-and-qc`) | Adopted deterministic scene-directing and camera patterns: stateless `f(t)` pure-time evaluation, decoupled shot timing (`name seconds speed`), and off-axis camera grammar (`0.4–0.8 m` offset, `> 30°` cut contrast, `0.8–1.2 s` eased moves, `0.1–0.2 m/s` creep, damped sinusoidal impact shake). | Adopted Reference Standard (alongside live `components/motion/camera.blood`, `components/motion/choreography.blood`, `components/engine_bridge/frame_resolver.blood`) |

### 1.1 Adopted Reference Kit Techniques (`3d-what-if-shorts.zip` — Bloodshot 3D Rendering & Materials)

> **Status Distinction**: The techniques below are **Adopted Reference Kit (`3d-what-if-shorts.zip`)** patterns approved as canonical Bloodshot 3D authoring references alongside the **Active** `mustafa-phd/bs` systems in Section 1. They are documented here for progressive adoption in Bloodshot scenes without implying they are already wired into `videos/iraq-digital-govt/`.

| Technique (`3d-what-if-shorts.zip`) | Status | Specification & Authoring Pattern | Reference Kit Source |
| :--- | :--- | :--- | :--- |
| **`Material3D` PBR Presets** | **Adopted Reference Kit** | Starting `bloodshot.Material3D` recipes for dielectric/transmissive and coated surfaces: Solid glass (`ior: 1.52`, `roughness: 0.0`, `transparent_shadows: true`), Water (`ior: 1.333`, `dielectric_priority: 1u8`, `sigma_a`), Clear coat (`clearcoat: 0.8`, `coat_roughness: 0.12`), Skin/wax (`subsurface_radius`), Thin glass (`ior: 1.5`, `thin_thickness: 0.01`), and Shaded glow (`emission` + `emissive_map`). | `guide/KIT.md`, `kit/materials.blood` |
| **`GlowMap` Emissive Trap Fix** | **Adopted Reference Kit** | Positive `emission` on an opaque `Material3D` without an `emissive_map` bypasses normal shading and washes out surface detail. Keep emissive textures/colors on explicit emissive channels by binding a 1×1 white `GlowMap` (`glow_map(mut g)`) via `lit_surface(r.lamp, move base, light)` to preserve PBR shading (reserving `hot` solely for pure light emitters). | `guide/KIT.md`, `kit/materials.blood` |
| **`begin_shutter` & `dynamic_shutter_instance` Motion Blur** | **Adopted Reference Kit** | Physically accurate shutter-interval motion blur by evaluating camera and instance transforms at both shutter open and close times via `scene3d.begin_shutter(cam_open, cam_close, Trace3D { ... })`, `moving_instance`, and `dynamic_shutter_instance(id, source, DynamicShutterSpec { open_ns, close_ns, open_transform, close_transform }, mat)`. | `kit/player.blood`, `kit/motion.blood`, `kit/fracture.blood`, `kit/human.blood` |
| **`SdfOp3D` + `painted_mesh` Procedural Sculpting** | **Adopted Reference Kit** | Compositional procedural mesh sculpting via `bloodshot.SdfOp3D` (`Sphere`, `Plane`, `SmoothUnion`, `SmoothIntersect`, `SmoothSubtract`) meshed over `SdfGrid3D` with `bloodshot.sdf_mesh(...)`, displaced with 3D Perlin noise + `mesh_recompute_normals`, and vertex-tinted with `Paint3D` via `g.painted_mesh(move m, tones.view_of())`. | `guide/SHAPES.md`, `kit/shapes.blood`, `kit/lawn.blood` |
| **`Panel` / `Bending` `PatchSource` Fracture & Deformation** | **Adopted Reference Kit** | Dynamic mesh fracture and bending: `split` → `fracture` for matching halves, `Panel` + `Bending` implementing `bloodshot.PatchSource` (`sample_vertex`) backed by `g.add_dynamic_mesh(mesh_subdiv_loop(m, 0u32), true)` and driven through `rip` → `dynamic_shutter_instance`, plus `debris` fragments. | `guide/KIT.md`, `kit/fracture.blood`, `kit/room.blood` |
| **`swarm` Particle & Instancing Recipes** | **Adopted Reference Kit** | `swarm(mut g, seed)` batches 144 tiny drops into a single instanced mesh for distant spray, complemented by local-age/shutter-aware `puff` (7 drifting mist/smoke/dust volumes), `scatter_arc` (ballistic drops/sparks), and `rise_bubble` (air cavities inside priority-1 water). | `guide/KIT.md`, `kit/core.blood`, `kit/particles.blood`, `kit/planet.blood` |
| **`follow` Focal-Plane Camera Tracking** | **Adopted Reference Kit** | `follow(aim, width, azimuth, elevation, focus, blur)` frames a target width at `aim` with explicit focal-plane depth-of-field tracking, composed with `zoom` (scale), `whip` (timing), and `pull` (rack focus) while checking wide/oblique frames for set gaps. | `guide/KIT.md`, `kit/camera.blood` |

---

## 2. Repository & Code Architecture

### 2.1 Compiler-Enforced Acyclic Package DAG (`workspace.blood`)

The workspace enforces a strict acyclic dependency DAG across **34 Blood packages** spanning **Tier 0 through Tier 6** (`workspace.blood`, verified by `pipeline/guardrails.blood` and `tools/preflight/check_env.blood`). Lower tiers may never depend on higher tiers; all shared code lives outside `videos/`.

| Tier | Packages | Architectural Responsibility & Boundary |
| :--- | :--- | :--- |
| **Tier 0** | `components/tokens`, `components/params`, `components/security`, `components/png`, `components/cli_guard`, `components/cli_runtime`, `components/editorial_core`, `components/audio_qc_core` | Zero/minimal-dependency primitives: design tokens, WCAG/APCA math, security guards (XML/CSS/URL/FS/FFmpeg/C2PA/SHA-256), PNG/JPEG codecs, CLI runners (`components/cli_runtime/cli_runtime.blood` including `is_strict_media()` and `is_media_deferral_allowed()`), canonical Arabic editorial core, audio QC math. |
| **Tier 1** | `components/scene`, `components/layout`, `components/timing`, `components/editorial`, `components/media`, `components/rtl_qc`, `components/branding` | Domain models & audits: 3D scene/lighting/materials/grading, safe-zone & IoU layout audits, nanosecond timing, MLA/factcheck/date validators, media fetcher/cache/provenance, RTL shaping & editorial lint, brand SVG/PNG compiler. |
| **Tier 2** | `components/typography`, `components/motion`, `components/seo`, `components/retention` | Compositional layers: font registry (`Noto Kufi Arabic`, `Kufam`), spring/ballistic motion & camera choreography, SEO/caption/thumbnail pipelines, viewer retention pacing compiler. |
| **Tier 3** | `components/visuals`, `standards`, `components/audio_beat_grid` | High-level visual & contract layers: OpenPBR weathering, SDF/GLB/HDRI/CinemaGrade kits, typed `standards/contract.v1.json` loader & MP4/perceptual validators, beat-grid builder. |
| **Tier 4** | `pipeline`, `components/engine_bridge`, `components/export`, `components/audio_master` | Execution & guardrail bridges: AST/structural workspace guardrails (`pipeline/`), pure-Blood rasterizer & Bloodshot acceleration bridge (`engine_bridge/`), direct-pipe FFmpeg exporter (`export/`), two-pass `soxr`/EBU R128 audio mastering (`audio_master/`). |
| **Tier 5** | `tools/preflight`, `tools/standards_qc`, `tools/lookdev`, `tools/seo_qc`, `tools/brand_qc`, `tools/shot_qc`, `tools/retention_qa` | Local CLI quality-gate binaries compiled into `target/qc-bin/`. |
| **Tier 6** | `videos/<video-name>/` (currently `videos/iraq-digital-govt`) | Episode-specific Blood packages (`chapters/`, manifests, clips, captions, thumbnails, golden references). Strictly `.Process`-free (zero Chapter 1 waivers; legacy waiver scaffolding permanently retired). |

### 2.2 Local CLI Tools (`tools/` & Component CLIs)

All verification runs locally via compiled binaries in `target/qc-bin/` (`make preflight-bins` / `make qc-bins`):

- **`bs_preflight`** (`tools/preflight/`): `standards-check`, `check-env --strict`, `geom-qa`, `glb-export`, `preflight`, `smoke`, `preview`, `project-preview`, `tune`, `sheet`, `flash-limit`, `qa`, `contrast`, `discover`, and Tier-5 `.Process`-isolated HTML paper baking (`tools/preflight/html_baker.blood`).
- **`bs_standards_qc`** (`tools/standards_qc/`): 10-gate `100/100` standards aggregator (`Q1`–`Q10`), `check-contract`, `check-mp4`, `check-video-probe`, `check-audio-probe`, `check-png`, `check-episode-pngs`, `check-episode-mp4s`, `check-captions`, `check-svg`, `check-jpeg`, `check-perceptual`, `check-audio-qa`, `check-git-blobs`.
- **`bs_lookdev`** (`tools/lookdev/`): `check-tools`, `params`, `preflight`, `lookdev`, `preview-hd`, `measure` (SSIM/Delta-E), `gate` (100/100 visual QA gate with golden comparison & flash-contrast checks).
- **`bs_shot_qc`** (`tools/shot_qc/`): `editorial`, `episode-live --strict-cicp`, `episode-gate`, `audit-workspace`, `generate-report --write --require-vlm`, `verify-manifest --require-vlm`, `generate-perceptual-report`, active-chapter plate scoping (`tools/shot_qc/chapter_scope.blood`: `active_chapters`, `--all-chapters`), bundled font audit (`episode_font_audit.blood`), ISO 9241/OCR verdict (`iso9241_verdict.blood`).
- **`bs_seo_qc`** (`tools/seo_qc/`): `validate --episode|--all`, `sync`, `scaffold`, `lint-editorial`, `factcheck`, `thumb-check` (4K/1080p PNG masters, challenger A/B thumbnails, YouTube Studio paste-block hygiene, Facebook Reels/first-comment rules).
- **`bs_brand_qc`** (`tools/brand_qc/`): 7-dimension `100/100` channel brand audit on `assets/brand/`.
- **`bs_retention_qa`** (`tools/retention_qa/`): `audit`, `audit-all`, `check-lint`, `check-flash`, `selftest` (pacing cadence, beat-lock provenance, live layout/timeline cross-checks).
- **Component CLIs**: `bs_export` (`components/export/main.blood`), `bs_audio_master` (`components/audio_master/main.blood`), `bs_media` (`components/media/main.blood`).

### 2.3 Canonical Episode Layout (`videos/<video-name>/`)

Enforced by `standards/contract.v1.json#episode_layout` and verified against `videos/iraq-digital-govt/`:

```text
videos/<video-name>/
├── package.blood                 # Tier-6 Blood package manifest
├── chapters/                     # All episode chapter .blood source files (no loose chapters in episode root)
├── clips/                        # Fast 1280x720 HD sRGB PNG still previews (no default .mp4 clips)
├── captions/                     # Bilingual timed text: ar.{srt,vtt,ttml} and en.{srt,vtt,ttml}
├── thumbnails/                   # 4K (youtube_4k.png, youtube_4k_challenger.png) & 1080p (facebook_1080p.png) PNG masters ONLY (JPEGs forbidden here)
├── golden/                       # Golden reference PNGs + golden_manifest.json (SHA-256)
├── exports/                      # Optional upload JPEGs (<= 2 MB, outside thumbnails/) & final renders when requested
├── episode.json                  # Episode SSOT (metadata, chapters, lip_sync_cues, font_family, tags)
├── script_segments.json          # Complete narration script segments
├── sources_config.json           # Source verification rules & regexes
├── sources_manifest.json         # Verified primary source citations
├── media_themes.json             # Visual theme definitions & negative tags
├── media_manifest.json           # Shot-to-media bindings
├── asset_manifest.json           # Provenance & SHA-256 digests for episode assets
├── metadata_seo.md               # YouTube (AR/EN), YouTube Studio Paste Block, Facebook 1080p60 copy
├── engagement_kit.md             # Pinned comment, poll, end-screen (final 20s), info cards, 9:16 Shorts/Reels hooks, FB first comment
├── analytics_cadence.json        # Retention/publishing analytics cadence
├── localization_manifest.json    # Localized chapter timestamps & titles
├── layout.json                   # Audited frame layout geometry
├── retention_cadence.json        # Retention pacing telemetry
├── audio_qa.json                 # Audio loudness/separation QA manifest
├── flash_samples.json            # WCAG 2.3.1 flash-safety sample manifest
├── shot_plan.json                # Shot plan & pacing structure
├── shot_theme_map.json           # Shot-to-theme mapping
└── shot_gate_report.json         # Generated VLM/visual shot gate report
```

### 2.4 Asset Hierarchy (`assets/`) & `mustafa-phd/manim` Heritage

`mustafa-phd/bs` preserves the canonical episode directory structure (`videos/<video-name>/`) and curated static brand/media asset hierarchy migrated from **`mustafa-phd/manim`** (while replacing Python/Manim scene rendering with native Blood + Bloodshot; see [Section 6](#6-evaluated--discovered-items-not-used--why)):

- `assets/brand/` — Official channel SVGs & PNGs migrated from `mustafa-phd/manim` (`logo_final.svg` interlocking orbital ring, `logo_nobg.svg`, `logo_avatar_1080.png`, `logo_nobg.png`, `banner_youtube.{svg,png}`, `banner_facebook.{svg,png}`), governed by `assets/brand_manifest.json` (SHA-256 pinned, **read-only / never delete**).
- `assets/icons/` — Curated vector icon sets inherited from `mustafa-phd/manim` (`bootstrap/`, `brands/`, `fa_pro/`, `material/`, `iraqpass_health_2021.svg`), **read-only / never delete unused icons**.
- `assets/fonts/` — Bundled OFL variable Arabic TrueType fonts inherited from `mustafa-phd/manim`: `NotoKufiArabic[wght].ttf` (+ `NotoKufiArabic-OFL.txt`) and `Kufam[wght].ttf` (+ `Kufam-OFL.txt`).
- `assets/emblems/` — Institutional emblems inherited from `mustafa-phd/manim` (`modeg-bg.png`, `modeg-icon.jpg`).
- `assets/products/` — Official product/platform logos inherited from `mustafa-phd/manim` (`qi.svg`, `superqi.png`, `ur_portal.png`, `woocommerce.svg`, `iraqpass_2021.svg`, `iraqi_dinar_banknote.jpg`).
- `assets/people/` — Formal `2:3` portraits inherited from `mustafa-phd/manim` (`*.png`) + `portraits_metadata.json`.
- `assets/plates/` — Local materialization cache for verified 4K/8K photographic background plates (`assets/plates/*.png` excluded by `.gitignore`; hydrated deterministically from `videos/*/media_manifest.json` SHA-256 lockfiles via `bs_media materialize-plates` in `components/media/materialize_plates.blood` / `make sync-plates` in `mk/dev.mk`, supporting optional local cache mirrors and allowlisted HTTPS normalization). All read-only/static asset directories above (`assets/brand/`, `assets/icons/`, `assets/fonts/`, `assets/emblems/`, `assets/products/`, `assets/people/`) remain tracked in Git.
- `assets/hdri/` — Verified Radiance `.hdr` IBL environments (`poly_haven_*.hdr`).
- `assets/models/` — Procedural & Poly Haven `.glb` 3D models (`eng_*.glb`, `poly_haven_*.glb`).
- `assets/image-source-domains.json` — HTTPS-only SSRF/host allowlist and denied host/CIDR lists.

### 2.5 Caching & Local Build/Test/Preflight/QC Pipelines (`Makefile`)

- **Caches**:
  - `.blood-db/` — Blood incremental compiler database (locked via `flock .blood-db/.blood.lock`, pruned via `make cache-prune MAX_GB=4`).
  - `.blood-cache/bloodshot/` — Bloodshot render/asset cache (`BLOODSHOT_CACHE_DIR`).
  - `.blood-cache/png-qc/` — Content-keyed PNG verification cache (`components/security/png_qc_cache.blood`, keyed by SHA-256 + byte length + schema version; bypassed on `STRICT_MEDIA=1` or `--no-cache`).
  - `assets/plates/*.png` — External local cache of 4K/8K photographic background plates excluded from Git (`.gitignore`) and hydrated from `videos/*/media_manifest.json` SHA-256 lockfiles via `make sync-plates` (`components/media/materialize_plates.blood`).
  - `.blood-cache/media_plates_v1.json` — Local verified media plate digest cache (`components/media/plate_disk_cache.blood`).
  - `.blood-cache/fetch_url_cache.json` — Fetched media URL-to-candidate reuse cache (`components/media/fetcher.blood`).
  - `.blood-cache/vlm-embeddings/` — Cached SigLIP VLM image/text embeddings (`components/media/vlm_rerank.blood`, `tools/shot_qc/manifest_vlm_gate.blood`, `scripts/vlm_onnx_backend.py`).
  - `.blood-cache/vlm-models/` — Local pinned INT8 SigLIP ONNX model weights (`scripts/vlm_onnx_artifacts.py`, `scripts/vlm_onnx_backend.py`).
- **Core `Makefile` Targets**:
  - `make setup` — Verifies Clang 16+, SHA-256-verified Blood `v0.0.28`, `blood pkg fetch`, Python ONNX/NumPy/Tokenizers deps, pinned SigLIP ONNX weights (`scripts/vlm_onnx_backend.py --setup`), external tools (`bloodshot`, `glslc`, `ffmpeg`, `ffprobe`, `check-jsonschema`), and invokes `make sync-plates` (`mk/dev.mk`) to hydrate `assets/plates/*.png` from `videos/*/media_manifest.json`.
  - `make sync-plates` — Invokes `bs_media materialize-plates` (`components/media/materialize_plates.blood`) to verify existing plates, hydrate missing plates from an optional local cache mirror (`PLATE_CACHE_DIR` / `BS_PLATE_CACHE_DIR`) or allowlisted HTTPS + deterministic `cache_store.blood` normalization, and enforce exact SHA-256 + W3C PNG Third Edition headers (`components/media/manifest_verify.blood`).
  - `make standards` — Validates `standards/contract.v1.json` against `standards/contract.schema.json`, runs `bs_preflight standards-check`, `bs_media verify-provenance`, `bs_standards_qc check-contract`, `bs_standards_qc check-git-blobs` (5 MiB tracked-blob guard in `tools/standards_qc/git_blob_guard.blood`, also enforced in `.githooks/pre-push`), `bs_export validate-profile` (all 4 profiles), `bs_audio_master validate-spec`, and `bs_preflight check-env --strict` (with 0 temporary non-Ch01 line-count waivers unless `STRICT_ENV=1`; Chapter 1 waivers permanently retired). Per-binary transitive package closures are generated into `mk/deps.mk` by `scripts/gen_mk_deps.py` (`--check` verified in `tests/test_makefile_deps.py`), JSON/golden/perceptual/media Make helpers live in `scripts/qc_make_helper.py`, standards/lint/test targets are modularized in `mk/test.mk`, delivery QC orchestration is modularized in `mk/qc.mk`, and developer/setup/preview/profiling targets are modularized in `mk/dev.mk`.
  - `make check` / `make test` — Runs `ruff check .`, `blood check`, `blood lint` (zero unwaived warnings/advisories), `pytest -q`, and `blood test` (`mk/test.mk`).
  - `make geom-qa` / `make glb-export` — Validates `.glb` 3D geometry across episodes and exports preflight `.glb`.
  - `make preflight` — Runs `standards`, `test`, `geom-qa`, `bs_lookdev preflight`, episode `--lint --json`, `--dump-all-layouts f0`, `--dump-retention-timeline`, `--params --json`, `--dump-beat-grid-manifest`, `bs_audio_master beat-grid`, `bs_retention_qa audit`, `bs_preflight preflight`, `bs_standards_qc check-episode-pngs`, `bs_shot_qc episode-live --strict-cicp`, and `bs_shot_qc audit-workspace`, wiring `--require-ocr` unless `ALLOW_INCOMPLETE_SANDBOX=1` is set and `STRICT_MEDIA=1` is not set (`STRICT_MEDIA=1` overrides `ALLOW_INCOMPLETE_SANDBOX=1` and all stills-only/empty deferral flags via `components/cli_runtime/cli_runtime.blood` `is_strict_media()` and `Makefile`).
  - `make qc` — Runs full local delivery gate (`mk/qc.mk`): `bs_lookdev gate`, `bs_preflight qa --audio --strict-peak`, `bs_shot_qc episode-gate`, `bs_standards_qc gate` (`Q1`–`Q10`), `bs_shot_qc editorial`, `bs_media verify-episode-bundle` / `verify-provenance` / `verify-render-guard`, `bs_shot_qc verify-manifest --require-vlm`, `check-episode-mp4s`, `check-captions`, `check-audio-qa`, `check-svg`, `check-jpeg`, `bs_brand_qc audit assets/brand`, `bs_retention_qa`, and `bs_seo_qc validate --all`.
  - `make smoke` / `make preview` / `make tune` — Fast visual-inspection renders: **HD `1280x720` PNG stills** (`--size 1280x720 --scale 1 --at f0,f30,f60`) in `clips/` by default, and **`640x360` (`360p`) @ `15fps`** (`PREVIEW_VIDEO_SIZE=640x360`, `PREVIEW_VIDEO_FPS=15`) when preview video is explicitly requested, with targeted `--crop`, `--pick`, `--set`, and `--params-json`. Final 8K60/1080p60 delivery renders are never run during `test`/`preflight`/`qc`.
  - **Contact-Sheet Continuity QC (`Adopted Reference Standard` — `cartoon-directing-and-qc`)**: Complements `make preflight` / `make smoke` / `make qc` (live `tools/preflight/`, `tools/shot_qc/`) by auditing first/last-frame contact sheets against the 8-point continuity QC rubric (see [Section 3.8](#38-scene-directing--visual-continuity-adopted-reference-standard--cartoon-directing-and-qc)).

### 2.6 Motion, Pacing & Retention Telemetry (Active `bs_retention_qa` vs. Adopted Reference Kit `3d-what-if-shorts.zip`)

- **Active in `mustafa-phd/bs`**: `bs_retention_qa` (`tools/retention_qa/`, `tools/retention_qa/flash_hydration.blood`, `components/retention/`) audits `retention_cadence.json`, beat-lock provenance (`BeatGrid`), WCAG 2.3.1 flash hydration, and live layout/timeline cross-checks during `make preflight` and `make qc`.
- **Adopted Reference Kit (`3d-what-if-shorts.zip`) — Motion Telemetry & Shot Inspection Workflow** (documented as approved reference standards for 3D pacing and lookdev review; not yet wired into `bs_retention_qa` CLI):
  - **CPU 30fps `--motion` / `survey` Telemetry** (`kit/player.blood`, `kit/motion.blood`, `scripts/motion.awk`): Headless CPU pass (`<exe> --motion` → `survey(rig)`) measuring camera sideways travel (picture widths/s), push-in/pull-back, apparent size log-rate, and projected object centers at 30 fps while skipping shot joins.
  - **Rest-Detection Gate** (`guide/LOOK.md`, `scripts/motion.awk`): Camera/subject drift below **`< 0.17` picture widths/s** AND apparent scale change **`< 8%`/s** counts as rest; **`> 2.5s` of camera rest** with unchanged movement blocks on pacing.
  - **Depth-Band Framing** (`guide/LOOK.md`): Projected object centers closer than **`< 85%`** (foreground) or beyond **`> 115%`** (background) of subject depth are tracked to verify layered 3D composition (with manual occlusion inspection).
  - **One-View Rule** (`guide/LOOK.md`): Unified visual-information pacing target at any length — **`round_half_up(duration_s / 1.6)`** new evidence views (minimum 1, including Frame 0; e.g., 3 views in 5 s or 25 in 40 s), where a new view is the first frame revealing a new fact, action, or consequence (marked under `views` in `film.json`).
  - **Frame-0 Visual Payoff** (`guide/MAKE_A_SHORT.md`, `guide/LOOK.md`): Frame 0 immediately displays the event or its result, skipping static approaches to a resting subject.
  - **`near` → `build` → `look` → `REVIEW.md` Shot Inspection Workflow** (`guide/MAKE_A_SHORT.md`, `scripts/draw.sh`, `scripts/build.sh`): Fast targeted contact spot-checks (`near`), headless CPU telemetry/framing/caption/mix verification (`build`), 4-frames/sec contact sheets + fine timing samples (`look`), and a mandatory second-by-second evidence audit in `REVIEW.md` (answering *"What is new here?"* per second and repairing any empty second) prior to final rendering.

---

## 3. Broadcast, Video, Image, Audio & Typography Standards

### 3.1 Video Delivery Profiles (`standards/contract.v1.json` V1–V7 & `components/export/profiles.blood`)

| Parameter | YouTube 16:9 Production (`youtube_8k60`) | Facebook 16:9 Production (`facebook_1080p60`) | Mobile Preview (`mobile_preview_720p`) | Ultra-Fast Preview (`preview_360p15`) |
| :--- | :--- | :--- | :--- | :--- |
| **Resolution & FPS** | `7680x4320` (8K) @ `60fps` | `1920x1080` (1080p) @ `60fps` | `1280x720` (720p) @ `60fps` | `640x360` (360p) @ `15fps` |
| **Codec / Tag / Profile** | `libx265` (HEVC), `hvc1`, `Main 10@L6.2` (`ffprobe_level=186`) | `libx264` (H.264), `avc1`, `High@L4.2` (`ffprobe_level=42`) | `libx264`, `avc1`, `High@L3.2` | `libx264`, `avc1`, `High` |
| **Pixel Format & Color** | `yuv420p10le`, SDR `ITU-R BT.709`, `tv` range, `colr nclx 1/1/1/0` | `yuv420p`, SDR `ITU-R BT.709`, `tv` range, `colr nclx 1/1/1/0` | `yuv420p`, SDR `ITU-R BT.709`, `tv` range | `yuv420p`, SDR `ITU-R BT.709`, `tv` range |
| **Dithering & Scaling** | `-sws_dither ed`, `lanczos` | `-sws_dither ed`, `lanczos` | `-sws_dither ed`, `fast_bilinear` | `-sws_dither ed`, `fast_bilinear` |
| **Rate Control (Constrained VBR)** | Low: `60M`/`90M`/`180M`; Med: `80M`/`120M`/`240M`; High: `100M`/`120M`/`240M` | Low: `10M`/`11M`/`20M`; Med: `10M`/`12M`/`20M`; High: `11M`/`12M`/`20M` | `3M–5M` target / `5M–6M` maxrate | Fast preview VBR |
| **Entropy & GOP** | `CABAC`, Closed 2s GOP (`120` frames, `sc_threshold=0`) | `CABAC` (`-coder 1`, verified via `ISO/IEC 14496-15` `avcC` PPS `entropy_coding_mode_flag` in `standards/mp4_c2pa_avcc.blood`), Closed 2s GOP (`120` frames, `+cgop`) | `CABAC`, Closed 2s GOP (`120` frames) | `CABAC`, Closed 2s GOP (`30` frames) |
| **Container Hygiene (ISO BMFF)** | MP4 (`+faststart+negative_cts_offsets`), `-use_editlist 0` (`forbid_elst`), `+bitexact`, `mdhd` `ara`, strip `udta`/`meta`/`meco`/`ilst` with 32-bit `stco` & 64-bit `co64` offset rewriting (`standards/mp4_strip.blood`), strip C2PA | MP4 (`+faststart+negative_cts_offsets`), `-use_editlist 0`, `+bitexact`, `mdhd` `ara`, strip `udta`/`meta`/`meco`/`ilst` (`stco`/`co64` rewrite), strip C2PA | MP4 (`+faststart+negative_cts_offsets`) | MP4 (`+faststart+negative_cts_offsets`) |
| **Audio Bitrate (`AAC-LC 48 kHz`)** | `384k` (min `192k`) | `256k` (min `160k`) | `192k` (min `128k`) | `128k` (min `96k`) |

### 3.2 Image & Vector Standards (`standards/contract.v1.json` I1–I8 & `tools/standards_qc/`)

- **W3C PNG Third Edition (`i1_png_srgb`, Gate `Q5`)**:
  - Mandatory explicit `sRGB` color signaling via **valid 548-byte ICC v2 `iCCP` ("sRGB") + W3C `cICP` (`1/13/0/1`)** placed before `IDAT`.
  - **Mutual exclusion**: `sRGB` chunk MUST NOT appear alongside `iCCP` (`!(has_iccp && has_srgb)` in `tools/standards_qc/image_validator.blood` & `tools/brand_qc/rubric.blood`).
  - **Caps**: `<= 50 MiB` local on-disk PNG cap (`MAX_PNG_BYTES`, `100 MiB` for 8K studio plates), `<= 120 MP` decompression-bomb cap (`<= 64 MP` for untrusted external media), zero C2PA JUMBF payloads, and a **`<= 5 MiB` (`5,242,880` bytes) Git tracked-blob cap** (`MAX_GIT_TRACKED_BLOB_BYTES`, enforced fail-closed by `.githooks/pre-push` and `tools/standards_qc/git_blob_guard.blood`) so 4K/8K plates stay outside Git history and materialize locally from `videos/*/media_manifest.json`.
  - **Preview vs. Production PNGs**: Fast visual-inspection preview PNGs use `-c:v png -compression_level 1 -pred none` (`components/export/direct_pipe.blood`); production thumbnail masters are lossless PNGs in `thumbnails/` (`3840x2160` 4K YouTube & `1920x1080` 1080p Facebook).
- **Optional Upload JPEG (Gate `Q6`)**:
  - Allowed **only** outside `thumbnails/` (e.g., `exports/youtube_upload.jpg`), 16:9 (`1280x720..3840x2160`), `<= 2,000,000` bytes, valid embedded sRGB `APP2 ICC_PROFILE`, zero `COM` (`0xFFFE`) segments, zero C2PA.
- **Vector Standards (`i8_svg_conformance`)**:
  - `SVG 1.1` & `SVG 2`, validated via `tools/standards_qc/svg_validator.blood` and `components/security/xml_guard.blood`.

### 3.3 Audio Standards (`standards/contract.v1.json` A1–A6 & `components/audio_master/`)

- **Loudness & Mastering (`a2_loudness_norm`, `a3_true_peak_headroom`, Gate `Q7`)**:
  - **Standards**: `ITU-R BS.1770-6` & `EBU R128`, strict **two-pass** linear normalization.
  - **Targets**: Integrated `-14.0 LUFS` (`±0.5 LU` tolerance), master true-peak ceiling `<= -1.0 dBTP`, pre-AAC headroom `<= -1.5 dBTP`.
  - **Resampling**: `soxr` at precision `28`, `48,000 Hz` stereo.
- **Delivery & Archival Stems (`a1_aac_delivery`, `a5_stems_pcm`)**:
  - **Delivery**: `AAC-LC` (`aac` / `aac_low`), `48 kHz` stereo (`384k` YouTube, `256k` Facebook & MLA, `192k` mobile preview, `128k` 360p preview), ISO 639-2 language tag (`ara` or `eng`), stream-copied (`-c:a copy`) when pre-mastered.
  - **Per-Platform Track QA (`platform_tracks`)**: Validates per-platform audio QA entries, duplicate platform rejection, and SHA-256 provenance (`components/audio_qc_core/platform_track.blood`), and flags any unrecorded `stems/audio_*.m4a` deliverables (`tools/standards_qc/audio_platform_tracks.blood`).
  - **Archival M&E Stems**: Uncompressed 24-bit `48 kHz` stereo `pcm_s24le` WAV (`dialogue_ar_iq.wav`, `music_bed_48khz.wav`, `sfx_bus_48khz.wav`, `me_stem_48khz.wav`) inspected by pure-Blood RIFF/WAVE & `WAVE_FORMAT_EXTENSIBLE` (`0xFFFE`) validator (`components/audio_qc_core/wav.blood`, enforcing `wValidBitsPerSample == 24`, strict 24-bit container, and 6-byte stereo frame alignment) and locked to the episode's `120 BPM` unified `BeatGrid` (`BeatGrid.snap_ns()` in `components/timing/timing.blood`, `components/audio_beat_grid/`).
- **Dialogue Intelligibility (`a4_speech_separation`, Gate `Q8`)**:
  - **`WCAG 2.2 SC 1.4.7`** (**Active**): Minimum `>= 20.0 dB` speech-to-background separation enforced via sidechain auto-ducking (`components/audio_master/ducking_verify.blood`, `components/audio_qc_core/ducking_measure.blood`).
- **Pure-Blood Procedural Audio & Sample-Accurate Auto-Ducking (`Adopted Reference Kit — 3d-what-if-shorts.zip`)**:
  - **`48 kHz` Pure-Blood Procedural Foley Synthesis** (`kit/sound.blood`, `kit/effects.csv`): Pure-Blood stereo `audio.Buffer.silent(48000u32, ...)` synthesis with 6 procedural presets (`impact`, `crack`, `burst`, `sizzle`, `whoosh`, `rumble`), custom `hit`/`swell` frequency-sweep + noise generators, and `clip` WAV overlays written directly to 24-bit WAV via `bloodshot.write_wav_i24`.
  - **Sample-Accurate Envelope Auto-Ducking** (`kit/sound.blood`): Per-sample voice peak normalization and exponential-release envelope tracker (`gain = max(|speech|, gain * 0.99984)`) ducking the SFX bus continuously via `1.0 / (1.0 + 1.64 * gain)` at `48 kHz` (complementary reference pattern alongside `mustafa-phd/bs`'s active FFmpeg/two-pass `EBU R128` mastering pipeline).

### 3.4 Accessibility, Ergonomics & Broadcast Safety

| Standard / Rule | Enforced Threshold / Spec | Verification Paths |
| :--- | :--- | :--- |
| **WCAG 2.2 AA / AAA** | AA normal `>= 4.5:1`, AA large `>= 3.0:1`, non-text `SC 1.4.11` `>= 3.0:1`, AAA normal `>= 7.0:1` (canonical episode text floor). | `standards/contract.v1.json#i6_contrast_targets`, `components/tokens/tokens.blood`, `tools/standards_qc/image_validator.blood` (Q9), `tools/shot_qc/` |
| **WCAG 3.0 (APCA) & Otsu Contrast Clustering** | APCA `W3 0.0.98G-4g`: body `|Lc| >= 75.0`, large `|Lc| >= 60.0`. Dual WCAG + APCA contrast required (with conditional directional scrim calculation in `overlay_tokens.blood` and 2% tail-trimmed exact **Otsu** foreground/background clustering in `components/visuals/png_decode.blood`). | `components/tokens/tokens.blood`, `components/visuals/overlay_tokens.blood`, `components/visuals/png_decode.blood`, `tools/brand_qc/contrast_audit.blood` |
| **WCAG 2.2 SC 2.3.1 (Flash Safety)** | `<= 2` general flashes/sec and `<= 2` saturated-red flashes/sec, pixel-level verified (`bloodshot qa <media> --json`, `make flash-limit`). | `standards/contract.v1.json#v7_exclusions`, `tools/standards_qc/gate.blood` (Q10), `tools/lookdev/flash_contrast.blood`, `tools/retention_qa/flash_hydration.blood` |
| **SMPTE ST 2046-1 & EBU R95** | `93%` action safe, `90%` title safe, plus channel **`10%` safe margins** (`80%` content area) on all 4 edges. | `standards/contract.v1.json#i4_safe_margins_rtl`, `components/layout/safe_zone_audit.blood`, `components/rtl_qc/safe_areas.blood` |
| **YouTube Timestamp Exclusion** | Bottom-right exclusion zone `x >= 78%`, `y >= 1760/2160` kept clear of text/UI. | `standards/contract.v1.json#i5_timestamp_exclusion`, `components/tokens/tokens.blood` |
| **ISO 9241-11 & ISO 9241-210** | Ergonomic legibility, single-line title checks, font-size floors, and visual comfort verdict (never faking OCR when `tesseract` is missing). | `components/rtl_qc/iso9241_ocr.blood`, `tools/shot_qc/iso9241_verdict.blood` |

### 3.5 Typography & Localization

- **Global Broadcast / Institutional Documentary Scale** (BBC GEL TV / EBU R95 / Netflix Arabic / Branch Education), proportional to frame height `H`:
  - **Main Titles**: `4.2%–4.8%` of `H` (bold `700`/`800`, single-line).
  - **Subtitles**: `3.0%–3.5%` of `H` (bold `700`/`800`).
  - **Body & Bullets**: `2.5%–2.9%` of `H` (`<= 2/3` of title size, single-line bullets).
  - **Micro-labels / Ticks Floor**: `>= 2.1%` of `H`.
  - **Repository Point-Grid Mappings**: `standards/contract.v1.json#i3_mobile_preview`, `components/tokens/tokens.blood`, `components/rtl_qc/typography_profile.blood`, and `tools/standards_qc/image_validator.blood` enforce the unified documentary typography scale (`22.5–26.25pt` titles and `>= 11.25pt` minimum text on the `1080p` / `960x540` logical point grid; `1px = 0.75pt` at `720p`, with explicit `Documentary` and `Legacy` profiles in `components/rtl_qc/typography_profile.blood`).
  - **Anti-Squish Rule**: No horizontal squishing (`scaleX` strictly audited with `>= 0.90` floor in `components/layout/overlay_audit.blood`).
- **Bundled Variable Arabic Fonts (`assets/fonts/`, `components/typography/fonts.blood`)**:
  - **Default across workspace**: `Noto Kufi Arabic` (`assets/fonts/NotoKufiArabic[wght].ttf`, weights `100..900`).
  - **Explicit episode override for `videos/iraq-digital-govt/`**: `Kufam` (`assets/fonts/Kufam[wght].ttf`, weights `400..900`, title weight `800`), verified by `tools/shot_qc/episode_font_audit.blood` and `components/layout/overlay_audit.blood`.
- **Captions & Localization (`standards/contract.v1.json#captions`, `components/seo/caption_*.blood`, `tools/standards_qc/caption_validator.blood`)**:
  - **Formats**: `SRT`, `WebVTT`, and `TTML 1.0` generated from single source of truth `script_segments.json`.
  - **Language Tags**: `BCP 47` (`ar`, `en`) and `ISO 639-2` (`ara`, `eng`).
  - **`UAX #9` RTL BiDi Isolates**: Required inside Arabic timed captions (`LRI`/`PDI` `U+2066..U+2069`, `require_rtl_bidi_isolates: true` in `components/seo/caption_helpers.blood`, `components/engine_bridge/arabic_rtl_shaper.blood`, `components/layout/overlay_audit.blood`) and balanced `<bdi dir="ltr">` wrapping for mixed-direction HTML/diegetic text (`videos/iraq-digital-govt/chapters/ch01_overlays.blood`), while explicitly **forbidden** in copy-pasteable Markdown SEO/engagement files (`ENG_BIDI_ISOLATE` in `tools/seo_qc/engagement_checks.blood`).
  - **Word-Level JSON Caption Timing (`Adopted Reference Kit — 3d-what-if-shorts.zip`)** (`kit/captions.blood`, `guide/MAKE_A_SHORT.md`): `@derive(std.Json)` word-level timing schema (`Word { word, from, to }`, `Narration { seconds, words }`) grouped into 1–3 word non-overlapping `Line { start, end, label }` display cues rendered on-canvas via `caption(...)` (`StyledTextSpec` + `DropShadow`); documented as a reference pattern alongside `mustafa-phd/bs`'s active `script_segments.json` → `SRT`/`VTT`/`TTML` pipeline.

### 3.6 Perceptual Quality & Verification (`standards/contract.v1.json#perceptual_qc`)

| Metric | Minimum / Bound | Enforcement Paths |
| :--- | :--- | :--- |
| **VMAF** | `>= 93.0` | `standards/perceptual_parse.blood`, `tools/standards_qc/perceptual_validator.blood`, `mk/qc.mk` (`qc`) |
| **XPSNR** | `>= 42.0 dB` | `standards/perceptual_parse.blood`, `tools/standards_qc/perceptual_validator.blood` |
| **SSIMULACRA2** | `>= 80.0` | `standards/perceptual_parse.blood`, `tools/standards_qc/perceptual_validator.blood` |
| **OCR Legibility** | `>= 95.0%` (honest `INCOMPLETE` if `tesseract` absent) | `tools/shot_qc/iso9241_verdict.blood`, `tools/standards_qc/perceptual_validator.blood` |
| **Frame SSIM / Delta-E / Clipping** | `SSIM >= 0.98` (golden `>= 0.99`), `Delta-E <= 2.0` (golden `<= 1.0`), `0` clipped pixels (`255u8`) | `components/tokens/tokens.blood`, `tools/lookdev/episode_measure.blood` |

### 3.7 Layout, Visual Craft & Channel Branding Spec

- **RTL Editorial Layout**: RTL default (`rtl_default: true`), standalone titles aligned **top-right (`أعلى اليمين`)**, never centered (`ISO9241_TITLE_TOP_RIGHT` in `tools/shot_qc/iso9241_verdict.blood`), **max 2 cards per shot** with merged title (`components/engine_bridge/glyph_rasterizer.blood`).
- **Branch Education Architectural Realism & `ISO 216 A4` Physical Props**: Enclosed physical 3D environments (Ishtar/Babylon monuments, civic rotundas, server halls, vaults, oil wellheads) with 5-layer OpenPBR weathering, HDRI IBL, `CinemaGrade` filmic print finishing, and authentic **`ISO 216 A4`** (`210mm x 297mm`, `1 : sqrt(2)`, `840x1188` baked textures) physical 3D decree/legislation paper sheets in courtroom and legislative scenes (`videos/iraq-digital-govt/chapters/ch01_papers_html.blood`).
- **Channel Identity (`assets/brand/`, `components/branding/`, `tools/brand_qc/rubric.blood`)**:
  - **Title**: `الفرقدي العراقي`
  - **Banner Pillars**: `الخدمات الرقمية • الدفع الإلكتروني • المنصات`
  - **Emblem Geometry**: Flat-2D `#0000FF` 5-point star with `#FFD166` gold border (`stroke-width >= 40px`) + `#C6B4FC` counter-clockwise (`-35°`) interlocking orbital ring (`orbitBack` / `orbitFront`) and companion satellite circle (`r >= 58px`) on `#12002B` dark-indigo backdrop.
  - **7-Dimension 100/100 Brand QC (`bs_brand_qc`)**: File presence & sRGB `iCCP`+`cICP` (15), SVG hygiene & interlocking ring parity (15), Arabic editorial compliance (15), platform safe zones (`423px` YT / `624px` FB) & `<= 85%` circular avatar occupancy (15), 10/10 dual WCAG/APCA contrast (15), mobile downscale legibility at `24/32/40/48/88/98 px` (15), and visual pixel parity (10).

### 3.8 Scene Directing & Visual Continuity (`Adopted Reference Standard` — `cartoon-directing-and-qc`)

User-approved reference directing and continuity principles adopted alongside live repository pipelines (`components/motion/`, `components/engine_bridge/frame_resolver.blood`, `tools/preflight/`, `tools/shot_qc/`):

- **Stateless `f(t)` Pure-Time Evaluation**: Model every shot as a deterministic pure function of time `t` with zero mutable frame-to-frame state so frames render safely in any order and per-shot caches remain valid.
- **Decoupled Shot Timing (`name seconds speed`)**: Keep shot name, duration (`seconds`), and playback `speed` multipliers decoupled from 3D scene geometry so pacing edits never require rewriting scene code.
- **Layered Micro-Acting Beats**: Stagger reaction choreography rather than firing all motion simultaneously—lead with eyes/focus shift -> head `back` overshoot -> 2-frame blink swap to mask state transitions -> secondary body settle (maintaining continuous subtle micro-life with zero dead frames).
- **Off-Axis Camera Grammar**: Avoid flat frontal staging via `0.4–0.8 m` off-axis offset, `> 30°` cut contrast across adjacent cuts, `0.8–1.2 s` eased camera moves, `0.1–0.2 m/s` subtle creep during holds, and damped sinusoidal impact shake.
- **8-Point Contact-Sheet Continuity QC**: Audit first/last-frame contact sheets across shots to verify: (1) immediate 1-second readability of subject and action, (2) clear line of sight without foreground obstructions, (3) balanced subject scale with directional lead room, (4) solid grounding and anchored contact shadows, (5) clean subject lighting, (6) true background perspective depth, (7) clear visual delta between adjacent frames/beats, and (8) reserved text/caption safe bands kept free of key visual subjects.

---

## 4. Security, Provenance, Editorial & CI Compliance

### 4.1 Security, Provenance & Static Boundary Gates

| Control / Standard | Implementation & Rules | Verification Paths |
| :--- | :--- | :--- |
| **C2PA JUMBF (`ISO/IEC 19566-5`)** | Pure-Blood `jumb`/`jumd` JUMBF superbox detection & mandatory stripping across PNG (`caBX`/`jumb`/`jumd`), JPEG XT multi-segment `APP11` (`0xEB`, 4 MiB reassembly budget per `ISO/IEC 18477-3` & `19566-5`), and MP4 `uuid`/`jumb` boxes (Gate `Q4`). | `components/security/c2pa_jumbf.blood`, `components/png/png_c2pa.blood`, `components/png/jpeg_inspect.blood`, `standards/mp4_c2pa_avcc.blood`, `tools/standards_qc/image_validator.blood` |
| **FIPS 180-4 `SHA-256`** | Pure-Blood `SHA-256` (zero external crypto imports) for asset provenance (`asset_manifest.json`, `brand_manifest.json`, `golden_manifest.json`), render guards, and PNG QC cache keys. | `components/security/sha256.blood`, `components/media/bundle_verify.blood`, `components/security/png_qc_cache.blood` |
| **ISO 8601 / RFC 3339 & MLA Citations** | Strict timestamp validation and MLA primary-source citation formatting & verification. | `components/editorial/date_validators.blood`, `components/editorial/mla_citation.blood`, `components/editorial/factcheck.blood` |
| **SSRF / IDN / CIDR / HTTPS Allowlist** | HTTPS-only fetching, `std.SecureMap` HashDoS-safe host lookup, max 3 redirects (no unlisted hosts), IPv4/IPv6 CIDR denylist (`127.0.0.0/8`, `10/8`, `172.16/12`, `192.168/16`, `169.254/16`, `100.64/10`, `::1`, `fc00::/7`, `fe80::/10`), trailing FQDN dot rejection. | `assets/image-source-domains.json`, `components/security/url_guard.blood`, `components/security/ip_cidr.blood` |
| **AST / Structural Boundary Checks** | Token-level Blood source auditor banning unaudited `std.crypto` / `http.tls` / `tls.io`, raw `std.sys.Fs.read` / `read_text` (requiring FD-based `bs.security.read_*_guarded*`), `.Process`/`command` inside `videos/` (zero Chapter 1 waivers; HTML baking isolated to Tier 5 `tools/preflight/html_baker.blood`), enforcing `<450` lines / `<25 KB` warning (`500` lines / `40 KB` hard cap) on `.blood`/`.py`/`Makefile`/`*.mk`/`*.sh` files (`pipeline/guardrails_py.blood`), and auditing root `STANDARDS_AND_ARCHITECTURE.md` structure, referenced repository paths, and `Makefile` waiver-count parity (`pipeline/standards_inventory_audit.blood`). Complemented by Python AST security auditing (`scripts/py_security_ast_check.py`) banning raw `open`, unbounded `Path` I/O, predictable temp paths, and unapproved `subprocess`/`urllib` calls. | `pipeline/structural_audit.blood`, `pipeline/structural_audit_rules.blood`, `pipeline/guardrails.blood`, `pipeline/guardrails_py.blood`, `pipeline/standards_inventory_audit.blood`, `tools/preflight/check_env.blood`, `tools/preflight/html_baker.blood`, `scripts/py_security_ast_check.py` |
| **XML / SVG / CSS / Media / TOCTOU / FFmpeg / Output Validators** | `W3C CSS Syntax Module Level 3 §4.3.4` (`O(n)` string-and-escape-aware CSS lexer in `xml_css.blood` + single-pass tokenizer in `xml_css_tokenizer.blood`), XML/SVG/TTML guard (blocks DTD/XXE, entities, `<script>`, event handlers, external CSS), 64 MP / 120 MP decompression-bomb caps, Radiance `.hdr` admission guard, FD-based TOCTOU guards (`std.sys.OpenHow.ReadNonBlockNoFollow` + `std.sys.Fs.stat_fd` + bounded `read_some_max`), guarded atomic output writes (`components/security/output_guard.blood` via `OpenHow.CreateNew`, symlink & protected-path rejection), path/symlink containment, FFmpeg option-injection & `-protocol_whitelist` hardening, private `0700` temp dirs. | `components/security/{xml_guard,xml_css,xml_css_tokenizer,media_guard,hdri_guard,fs_guard,output_guard,path_guard,ffmpeg_guard,temp_dir}.blood`, `tools/standards_qc/svg_validator.blood` |
| **Local Lint, Test & Git Hook Gates** | `ruff check .` (`E, F, B, S, UP`), `pytest -q`, `blood check`, `blood lint` (zero unwaived warnings/advisories), `blood test`, and `.githooks/pre-push` (`make gate`). | `ruff.toml`, `Makefile`, `.githooks/pre-push`, `tests/*.py` |

### 4.2 Arabic Editorial & Channel Compliance Rules

Enforced by `components/editorial_core/editorial_core.blood`, `components/rtl_qc/editorial_lint.blood`, `components/editorial/arabic_lint.blood`, `tools/shot_qc/`, `tools/seo_qc/`, and `tools/brand_qc/`:

- **Standard Arabic Letters Only**: Strictly forbids non-standard letters `پ` (`U+067E`), `چ` (`U+0686`), `گ` (`U+06AF`), `ژ` (`U+0698`), `ڤ` (`U+06A4`), and Persian `ک` (`U+06A9`) / `ی` (`U+06CC`) after diacritic/tatweel/presentation-form folding and JSON `\uXXXX` / VTT / TTML decoding.
- **Mandatory Brand Orthography**: Always write **`كوكل`** for Google (forbids `غوغل`, `قوغل`, `جوجل`, `قوقل`); preserve English **`WooCommerce`** (forbids Arabic transliterations like `ووكومرس`).
- **Serious, Constructive, Realistic Tone**: Enforces 15 canonical forbidden sensationalist phrases (including **«على المحك»**, **«على هلاك»**, «نهاية العالم», «كارثة كبرى», «انهيار وشيك», «صدمة مدوية», «لن تصدق», «فضيحة مدوية», «دمار شامل», «خطر مميت», «كابوس حقيقي»), scanning both single lines and cross-line breaks.
- **Script Completeness & Text-Removal Approval Policy**: Narration scripts (`script_segments.json`) and verified primary sources (`sources_manifest.json`) are protected; no script text or verified source may be silently dropped (verified by `SEO_STUDIO_SOURCES_DROPPED` in `tools/seo_qc/metadata_hygiene_checks.blood` and user-approval policy for any text removal).
- **IraqPass (`عراق باس`) Icon Policy**: Always render a clean question mark **`?`** circular badge (`components/engine_bridge/native_overlays.blood`), never a security shield icon.
- **Asset Preservation Policy**: Never delete unused files in `assets/icons/` or modify/delete `assets/brand/` (`read_only_brand_and_icons: true` in `standards/contract.v1.json#i8_svg_conformance`).

### 4.3 CI / GitHub Actions Policy

- **`.github/workflows/instant-merge.yml` ONLY**: GitHub Actions is reserved exclusively for automated PR triage and serialized fast-forward/merge into `main` (`pull_request`, `push`, `schedule`, `workflow_dispatch`).
- **Zero Remote CI Test/Lint Workflows**: All builds, `ruff`, `pytest`, `blood check/lint/test`, `make standards`, `make preflight`, and `make qc` run **locally** prior to push (enforced by `.githooks/pre-push` and verified by `tests/test_instant_merge_workflow.py`).

---

## 5. Loop Governance & Sync Policy

All Stitch Loops and coding agents operating on `mustafa-phd/bs` MUST follow these three governance rules:

1. **Mandatory Update on Adoption**: Whenever any loop discovers, introduces, or adopts a new technology, architecture pattern, package tier, broadcast/media standard, certification, compliance rule, security/QA gate, or CLI tool, it **MUST** update `/STANDARDS_AND_ARCHITECTURE.md` in the same PR (or an immediate follow-up sync) with exact verified repository paths.
2. **Periodic Active Verification & Pruning**: Loops must periodically audit `/STANDARDS_AND_ARCHITECTURE.md` against live code (`standards/contract.v1.json`, `workspace.blood`, `Makefile`, `components/`, `tools/`, `scripts/`). Any item no longer implemented or enforced must be removed from Sections 1–4 and, if intentionally retired, moved to Section 6 with rationale.
3. **Record Non-Adopted Decisions to Prevent Re-Litigation**: Whenever a loop evaluates a candidate technology, standard, workflow, or visual/editorial pattern and intentionally decides **NOT** to adopt it, it **MUST** record that decision and its exact technical or editorial rationale in [Section 6](#6-evaluated--discovered-items-not-used--why) so future loops do not re-propose or re-litigate settled choices.

---

## 6. Evaluated / Discovered Items NOT Used & Why

| Evaluated Item | Status | Technical / Editorial Rationale | Enforcement / Evidence Path |
| :--- | :--- | :--- | :--- |
| **Python / Manim Scene Rendering (`mustafa-phd/manim`)** | **Superseded** | Superseded by native **Blood + Bloodshot** with `OpenPBR`, `SDF`, `glTF 2.0`, `OCIO AgX`, and direct `POSIX FIFO` FFmpeg piping for deterministic compiled speed, true 3D path-traced architectural geometry (replacing flat-shaded Manim `Prism` / `dossier_3d` primitives), and 8K60 SDR BT.709 output. Static `videos/<video-name>/` layout and brand/icon/font/emblem assets were migrated forward. | `components/visuals/geometry3d.blood`, `components/editorial/arabic_lint.blood` (forbids `manim-ref/` leaks) |
| **HDR / Dolby Vision / HLG / PQ** | **Rejected** | Strictly SDR `ITU-R BT.709` baseline (`hdr_enabled: false`) to prevent inconsistent HDR-to-SDR tone-mapping mismatches across YouTube/Facebook players and mobile displays. | `standards/contract.v1.json#v2_color_sdr_bt709`, `#v7_exclusions`, `components/export/profiles.blood` |
| **IMF (`SMPTE ST 2067`)** | **Rejected** | Overkill studio-exchange packaging unnecessary for direct YouTube/Facebook delivery; excluded by contract (`exclude_imf: true`). | `standards/contract.v1.json#v7_exclusions`, `components/export/profiles.blood` |
| **ITU-R BS.2076-3 ADM (`axml`/`chna`) & Dolby Atmos** | **Rejected** | Delivery targets stereo 48 kHz `AAC-LC` and stereo 24-bit PCM stems; object-based ADM/Atmos payloads are actively detected and rejected (`exclude_adm: true`, `exclude_atmos: true`). | `standards/contract.v1.json#a6_exclusions`, `components/audio_master/mastering.blood` |
| **24-in-32-bit `WAVE_FORMAT_EXTENSIBLE` Archival Stems** | **Rejected** | Archival `pcm_s24le` WAV stems must use a strict 24-bit container (`container_bits_per_sample == 24 && bits_per_sample == 24`, 6-byte stereo frame alignment); 24-in-32-bit padded containers are rejected as archival stems. | `components/audio_qc_core/wav.blood` |
| **MP4 `elst` Edit Lists & `udta`/`meta`/`meco`/`ilst` Boxes** | **Forbidden** | `elst` edit lists break frame-accurate A/V sync (`forbid_elst: true`, `-use_editlist 0`), and `udta`/`meta`/`meco`/`ilst` boxes leak encoder/tool metadata; stripped atomically with `stco`/`co64` offset rewriting. | `standards/contract.v1.json#v4_gop_and_container`, `standards/mp4_scan.blood`, `standards/mp4_strip.blood` |
| **Intermediate MP4/MKV Rendering + FFmpeg Re-Encoding** | **Rejected** | Eliminated in favor of single-pass direct Bloodshot-to-FFmpeg `yuv4mpegpipe` FIFO streaming to avoid generation loss, multi-GB disk bloat, and double-encode overhead. | `components/export/direct_pipe.blood` |
| **Headless Chrome / Chromium HTML Rasterization** | **Rejected** | Disabled (`no_headless_chrome: true`) in favor of deterministic pure-Blood `sfnt`/TrueType Arabic RTL shaping + glyph rasterization and native Bloodshot rendering. | `components/engine_bridge/accel_config.blood`, `components/engine_bridge/still_renderer.blood` |
| **Heuristic / Fallback VLM Scorers** | **Rejected** | VLM shot gates reject empty, `heuristic`, `local-semantic`, or `fallback` `model_version` responses; only the pinned offline INT8 ONNX SigLIP v7 model is accepted. | `tools/shot_qc/vlm_batch_guard.blood`, `scripts/vlm_scorer.py` |
| **Multi-Item Tensor Batching on Dynamically Quantized INT8 ONNX Models** | **Rejected** | Dynamically quantized INT8 SigLIP ONNX graphs (`vision_model_int8.onnx` with 54 `DynamicQuantizeLinear` ops and `text_model_int8.onnx` with 49 `DynamicQuantizeLinear` ops) compute min/max activation quantization bounds across the entire batch tensor, causing unrelated batch neighbors to alter embeddings and flip semantic gate verdicts while poisoning hash-keyed disk caches. All vision and text ONNX session calls MUST execute with `B=1` (`bs-vlm-siglip-base-patch16-224-int8-v7`). | `scripts/vlm_onnx_backend.py`, `scripts/vlm_scorer.py`, `tests/test_vlm_scorer_core.py`, `tools/shot_qc/disk_gate_report_verify.blood` |
| **`--allow-stills-only` When Media Files Exist** | **Rejected** | `bs_shot_qc episode-gate` rejects `--allow-stills-only` whenever `.mp4`/`.wav`/`.m4a` files already exist under the episode directory to prevent bypassing full media gates. | `tools/shot_qc/episode_gate_runner.blood` |
| **FFmpeg `--` Separator, Option Injection & Unlisted Formats** | **Forbidden** | FFmpeg's `cmdutils.c` rejects `--`; `ffmpeg_guard.blood` forbids `--`, leading `-` paths, `:` protocol prefixes, and any `input_format` outside the explicit allowlist. | `components/security/ffmpeg_guard.blood` |
| **JPEG `COM` (`0xFFFE`) Segments & C2PA Payloads** | **Forbidden** | Optional upload JPEGs (outside `thumbnails/`) must contain zero `COM` (`0xFFFE`) comment segments and zero `ISO/IEC 19566-5` `APP11` C2PA JUMBF payloads. | `tools/standards_qc/image_validator.blood` (Gate Q6), `components/png/jpeg_inspect.blood` |
| **Non-Flat / Live-Font SVG Elements in Brand Assets** | **Forbidden** | Channel brand SVGs must remain pure flat-2D vector paths; `<linearGradient>`, `<radialGradient>`, `<filter>`, `<feGaussianBlur>`, `<feDropShadow>`, `<text>`, `paint-order=`, and outer perimeter color `#F0B429` are banned. | `tools/brand_qc/svg_audit.blood` |
| **Foreign-Flagged Institutional Plates & Mismatched Scenes** | **Rejected** | Media admission rejects foreign-flagged courtroom/parliament photography (e.g., US courtrooms) and visually mismatched scenes (e.g., monochrome water/reservoir dams paired with courthouses). | `components/media/metadata_policy.blood`, `tools/shot_qc/semantic_visual.blood` |
| **`Noto Kufi Arabic` inside `videos/iraq-digital-govt/`** | **Overridden (Episode-Scoped)** | `Noto Kufi Arabic` remains the workspace default for other episodes, but `videos/iraq-digital-govt/` explicitly overrides to **`Kufam`** (`assets/fonts/Kufam[wght].ttf`) per user direction. | `components/typography/fonts.blood`, `tools/shot_qc/episode_font_audit.blood`, `components/layout/overlay_audit.blood` |
| **PNG `sRGB` Chunk Alongside `iCCP` + `cICP`** | **Rejected** | W3C PNG Third Edition forbids combining `iCCP` and `sRGB` chunks; repo requires explicit 548-byte ICC v2 `iCCP` + `cICP (1/13/0/1)` with `has_srgb == false`. | `tools/standards_qc/image_validator.blood` (Gate Q5), `tools/brand_qc/rubric.blood` |
| **JPEG Files Inside `videos/<ep>/thumbnails/`** | **Rejected** | `thumbnails/` stores lossless 4K and 1080p PNG masters exclusively (`forbid_jpeg_in_thumbnails_dir: true`); optional `<= 2 MB` upload JPEGs must live outside `thumbnails/` (e.g., `exports/`). | `standards/contract.v1.json#i2_thumbnail_masters`, `tools/standards_qc/image_validator.blood` (Gate Q6) |
| **Iraqi Flag in Video Shots & Map of Iraq (`s18-iraq-map-nordnordwest.svg` or any Iraq map)** | **Forbidden** | The Iraqi flag is restricted to channel banners/covers (`assets/brand/`) only; Iraq maps are prohibited in all video shots and on-disk media (`FORBIDDEN_DISK_ASSET`, `POLICY_FORBIDDEN_BACKGROUND`). | `components/media/cache_store.blood`, `components/media/provenance_scan.blood`, `components/media/vlm_rerank.blood` |
| **Security Shield Icon for IraqPass (`عراق باس`)** | **Rejected** | Replaced by a clean question mark **`?`** circular badge across all shots to maintain objective, non-promotional editorial framing. | `components/engine_bridge/native_overlays.blood` |
| **External Links in Facebook Reels Main Captions & Leaked Internal Filenames** | **Rejected** | Facebook Reels (`### Facebook Reels (9:16)`) main captions must not include external URLs or YouTube links (route YouTube URL to `## Facebook First Comment` instead); public copy must never leak internal repo filenames (`episode.json`, `.blood`, etc.). | `tools/seo_qc/engagement_checks.blood` (`ENG_REELS_NO_EXTERNAL_LINK`), `tools/seo_qc/metadata_hygiene_checks.blood` |
| **Hidden Unicode BiDi Isolates in Markdown SEO/Engagement Files** | **Rejected** | BiDi isolates (`U+2066..U+2069`) are required in timed captions (`SRT`/`VTT`/`TTML`), but forbidden in `metadata_seo.md` and `engagement_kit.md` so YouTube/Facebook copy remains clean and copy-pasteable. | `tools/seo_qc/engagement_checks.blood` (`ENG_BIDI_ISOLATE`) |
| **Remote GitHub Actions Test / Lint CI Workflows** | **Rejected** | GitHub Actions is reserved strictly for `.github/workflows/instant-merge.yml` to avoid remote CI wait times; all tests, linters, preflight, and QC gates run locally. | `.github/workflows/instant-merge.yml`, `README.md`, `.githooks/pre-push` |
| **Root `dist/`, Root `IMAGE-SOURCES.md`, Loose Chapter Files** | **Forbidden** | All episode artifacts must live inside `videos/<video-name>/`, and all chapter `.blood` source files must live under `videos/<video-name>/chapters/`. | `standards/contract.v1.json#episode_layout`, `README.md` |
| **Default MP4 Clips in `videos/<ep>/clips/`** | **Rejected (Default)** | `clips/` stores fast `1280x720` HD PNG stills for visual inspection by default; preview videos (`640x360` @ `15fps`) are generated only when explicitly requested. | `Makefile`, `README.md`, `tools/standards_qc/image_validator.blood` |
| **Unaudited `std.crypto`, `http.tls`, `tls.io` & Raw `Fs.read`** | **Forbidden** | Structurally banned across the workspace by `pipeline/structural_audit_rules.blood`; use pure-Blood `bs.security.sha256` and FD-based `bs.security.read_*_guarded*` instead. | `pipeline/structural_audit_rules.blood`, `components/security/` |
| **`Smoothstep` Camera/Motion Easing** | **Rejected** | Replaced by physically grounded spring and ballistic deceleration curves (`eval_spring`, `eval_ballistic_decel`) for realistic documentary motion. | `components/motion/timing_springs.blood` |
| **Invented Host Names (`د. مصطفى`) & `avatarPerimeterRing` in Brand Assets** | **Forbidden** | Channel branding strictly uses `الفرقدي العراقي` and the flat-2D interlocking orbital ring without invented host titles or outer perimeter rings. | `tools/brand_qc/rubric.blood` |
| **`1080x1920` (9:16) Vertical Shorts Aspect / Render Profile (`3d-what-if-shorts.zip`)** | **Not Used (Main Episodes)** | The `1080x1920` (`540x960` quick draft, 30 fps) vertical Shorts canvas and render profile from `3d-what-if-shorts.zip` (`kit/player.blood`, `scripts/draw.sh`) is **NOT** used for `mustafa-phd/bs` main 16:9 YouTube (`7680x4320` 8K60 H.265) and Facebook (`1920x1080` 1080p60 H.264) episodes; it is retained only as a reference for optional vertical Shorts/Reels spin-offs. | `standards/contract.v1.json#v1_profiles`, `components/export/profiles.blood` |
| **`cartoon-shorts` C++20/OpenGL 4.1 Engine, Characters, Sets & `1080x1920` Assets** | **Rejected / Prohibited** | Not used; `mustafa-phd/bs` uses native Blood + Bloodshot instead, and `cartoon-shorts/LICENSE.txt` prohibits redistributing its source files or assets (only its original directing & continuity principles were adopted). | `workspace.blood`, `STANDARDS_AND_ARCHITECTURE.md` (Section 3.8) |
| **`--allow-legacy-waiver` & Chapter 1 Legacy `.Process` Waivers** | **Retired** | Chapter 1 legacy `.Process` exemptions and the `--allow-legacy-waiver` CLI flag were permanently retired and removed from the guardrail filter and preflight CLI; `bs_preflight check-env` rejects `--allow-legacy-waiver` fail-closed with exit code `2`, and all Tier-6 `videos/` packages remain strictly `.Process`-free. | `pipeline/guardrail_filter.blood`, `tools/preflight/check_env.blood`, `pipeline/wave11_waiver_pin_tests.blood`, `tools/preflight/check_env_tests.blood` |
| **Raw-Git Storage of 4K/8K Photographic Plates (`assets/plates/*.png`)** | **Rejected** | Uncompressed 4K/8K PNG plates achieve ~0.07% zlib pack compression, grew the `mustafa-phd/bs` packfile to 3.11 GiB (2,533.9 MiB in `assets/plates/`), and caused GitHub HTTP 500 push timeouts. Replaced by `.gitignore` exclusion of `assets/plates/*.png`, deterministic external materialization from `videos/*/media_manifest.json` SHA-256 lockfiles (`bs_media materialize-plates` / `make sync-plates`), a fail-closed 5 MiB tracked-blob Git guard, and a user-approved `git-filter-repo` history cleanup runbook (`docs/runbooks/plate-history-cleanup.md`). | `components/media/materialize_plates.blood`, `tools/standards_qc/git_blob_guard.blood`, `.githooks/pre-push`, `mk/dev.mk` |
