# `mustafa-phd/bs`

Pure-Blood (`v0.0.28`) production workspace for Bloodshot (`v0.1.1`) episodes targeting YouTube 8K60 H.265 SDR `ITU-R BT.709` and Facebook 1080p60 H.264 companion delivery.

## Compiler-Enforced Acyclic Package DAG

```
components/tokens  components/params  components/security
        \                 |                 /
         v                v                v
components/scene  components/layout  components/typography  components/timing
         \                |                |               /
          +---------------+-------+--------+--------------+
                                  v
                              standards
                                  v
                              pipeline
                                  v
                           tools/preflight
                                  v
                        videos/<video-name>/
```

- Enforces a strict acyclic DAG across **34 unified packages** (Tiers 0–6 in `workspace.blood`).
- All shared code lives outside `videos/`.
- Every tracked `.blood` file must stay at or below **40 KB** (warning above **25 KB**).
- Root `dist/` and root `IMAGE-SOURCES.md` are forbidden.
- GitHub Actions remains limited solely to `.github/workflows/instant-merge.yml`.

## Local Quality Gate

All verification runs locally via `Makefile` (backed by `$BLOOD_DB` and `--frozen` when `package.lock` exists):

```sh
make setup             # Verify Clang 16+, Blood 0.0.28 (SHA-256), fetch locked dependencies from package.lock, check Bloodshot/glslc/ffmpeg
make pkg-fetch         # Fetch locked Blood dependencies from package.lock (without --db)
make shot-gate-report  # Regenerate videos/*/shot_gate_report.json from on-disk clips
make standards         # Validate standards/contract.v1.json against contract.schema.json + standards-check
make test              # Run blood check, blood lint, blood test
make preflight         # Run standards, test, static security/hygiene guardrails, workspace shot audit, and optional FILM preflight (f0..f60)
make smoke             # Fast smoke check (standards + test + check-env + optional 1280x720 HD PNG stills via FILM_BIN)
make preview           # Targeted 640x360 @ 15fps preview video (--from/--to, optional PREVIEW_CROP/PREVIEW_PICK via FILM_BIN)
make tune              # Targeted 1280x720 HD PNG stills tuning (--at, optional PREVIEW_CROP/PREVIEW_PICK/PREVIEW_SET via FILM_BIN)
make qc                # Full local gate (+ optional MEDIA=path.mp4 bloodshot qa)
make cache-prune       # Run blood cache prune --max-gb 4 (DRY_RUN=1 supported)
make bench             # Run blood --self-profile check and blood bench
make profile           # Run BLOODSHOT_GPU_INFO=1 diagnostics and blood profile
```

### Verification & Smoke Render Policy
- **Minimize render time:** render only the specific shots, frames, or regions needed by each task/loop rather than full-length videos.
- Final YouTube (8K60) and Facebook (1080p60) deliverables and unbounded full-video renders are **never** run during `make test`, `make preflight`, `make smoke`, `make preview`, `make tune`, or `make qc`; final delivery renders only run when explicitly invoked by the user.
- Verification, tuning, and smoke renders in `tools/preflight/` and `Makefile` default to crisp `1280x720` HD PNGs for stills (`make smoke` / `make tune`, `--size 1280x720 --scale 1 --at f0,f30,f60`) and `640x360 @ 15fps` for preview videos (`make preview`, `--size 640x360 --fps 15 --from f0 --to f60`), with optional `--crop` / `--pick` inspection.

## Canonical Episode Layout (`videos/<video-name>/`)

Every episode directory must contain:
- `clips/`
- `golden/` (verified `golden_manifest.json` + reference PNG baselines)
- `captions/`
- `thumbnails/` (4K & 1080p PNG masters only; JPEGs are forbidden inside `thumbnails/`)
- `metadata_seo.md`
- `engagement_kit.md`
- `analytics_cadence.json`
- `localization_manifest.json`
