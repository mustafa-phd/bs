---
name: free-range-bloodshot-techniques
description: Bloodshot filmmaking, cinematography, CinemaGrade print, procedural 3D/SDF/volumetrics, and procedural audio patterns from jackdnl/free-range. Use when designing 3D scenes, camera motion, filmic grading, FFmpeg 16-bit dithering, or procedural audio in mustafa-phd/bs.
metadata:
  goals:
    - 35Wigwhe0fQ
    - CSV-7U6aWU0
    - dP4b2RoAnnc
    - CYWFDAslH1Q
    - uFAQ9fvwcTc
---

# Free Range Bloodshot Filmmaking & Engineering Patterns

Distilled from `jackdnl/free-range` (Bloodshot short film, 45 files) for `mustafa-phd/bs`.

## 1. 3-Mode Negative + Print Pipeline
- Separate interactive preview (`shot=0`), linear 16-bit half-float ZIP EXR negative rendering (`--negative`, `BLOODSHOT_DENOISE=oidn`, `BLOODSHOT_AOV=normal`), and print compositing (`ExrPlateSource.open_pattern` -> `CinemaGrade` -> 16-bit PNGs).
- Render heavy volume/3D shots in resumable chunks (`chunk: 16` for volume shots, `64` for plain shots) with per-shot `spp`, `bounces`, and `vn`.
- When converting 16-bit PNGs to 8-bit `yuv420p` BT.709 in FFmpeg, pass `sws_dither=ed` (error-diffusion dithering) to prevent gradient banding.

## 2. Cinematography & Filmic Print (`CinemaGrade`)
- Use `Camera3D.photograph` with a 35mm sensor (`0.024`), 21–85mm focal lengths, and a projected `sharp` focus target for smooth rack-focus pulls (`near.lerp(target, pull)`).
- Drive handheld motion (`breathe`) with dual-frequency `Noise.simplex3` scaled by subject distance, and add exponential impact shake (`exp(-|t - t0| / tau)`) on collisions/impacts.
- Use Catmull-Rom splines (`track`/`path`) for camera motion; avoid `soft`/smoothstep easing on cameras.
- Apply `CinemaGrade` print finishing: `log_contrast` (`1.30–1.50`), `subtractive_sat` (`0.3`), subtle `vignette` (`0.20`), per-frame `grain` (`0.012` with `grain_seed`), `pyramid_bloom`, `halation_threshold` (`1.35`), `halation_intensity` (`0.06`), and dynamic exposure `timing` for flash adaptation.

## 3. Procedural 3D, SDF, Materials & Volumetrics
- Sync rhythmic motion to musical subdivisions with overshoot-settle (`snap`: `1 + 2.4q^3 + 1.4q^2`).
- Use `SdfField` (`sdf_smin_quad`/`sdf_smax_quad`) + `sdf_mesh_field` (`72^3`) for organic/blended shapes, and `Groom3D` (`breakup`, `strand_dye`, `follicle` area-weighted sampling, `wisps`) for fibers/fuzz.
- Build micro-debris/particles as multi-lump `SphereCloud3D` `Droplet` clusters (5–6 lumps, never bare single spheres) with `SHUTTER = 1/48s` velocity streaks, and preserve hard edges during load-time subdivision (`dot(n) < 0.90`).
- Use `Rgba16Float` procedural 3D volumes for flames/gas (`phase_g: 0.62`, `phase_back_weight: 0.2`, `light_sampling: true`).

## 4. Typography & Procedural Audio
- Use `exact_char_offsets` for typewriter reveals and `18x12` `fill_quad_gradient` corner scrims behind light text.
- Structure audio with a 3-bus `Desk` (`near`, `room`, `hall`) combining 48 kHz WAV foley with `CytomicSvf` dual-filter band-limited noise and modal additive synthesis (`strike`/`tick`).
