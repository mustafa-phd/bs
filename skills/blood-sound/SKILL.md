---
name: blood-sound
description: Compose, render, and QA music, foley, 3D room sound, and voice in pure Blood with blood-sound. Use when building audio synthesis, procedural SFX, loudness/true-peak QA, zero-alloc DSP kernels, or CueSheet audio pipelines.
metadata:
  goals:
    - CYWFDAslH1Q
    - uFAQ9fvweIU
    - dP4b2RoAnnc
    - CSV-7U6aWU0
---


# blood-sound

Write sound as pure Blood (`0.0.30`) code (`zero unsafe`, `zero C FFI` in `pkg/sounds*`), render offline to WAV, and verify via measurements and spectrogram/sheet PNGs.

**Never play audio on the host.** Set `BLOOD_SOUND_SILENT=1` when running built binaries directly.

## Workflow Order
1. **Discover:** `./scripts/sounds instruments --json` (269 instruments, 30 drum kits), `./scripts/sounds sfx --list --json` (362 procedural SFX presets across 50 engines), `./scripts/sounds fx --list` (48 FX racks, `--effects` for 230 `Chain` FX). Inspect APIs via `blood show sounds.Piece --docs` or `blood map 'sounds.Piece.*' --docs`.
2. **Lint:** Call `Piece.lint()` or `Score.lint()` and fix all errors before rendering.
3. **Render:** `./scripts/sounds render <name> target/<name>.wav`
4. **Measure:** `./scripts/sounds qa target/<name>.wav --lufs -16.5 --json`
5. **Inspect:** `./scripts/sounds spec target/<name>.wav target/<name>.png --lufs -16.5` and view the PNG.
6. **Gate:** `./scripts/sounds check` (and `./scripts/sounds dag` for prefix-compile DAG `core < dsp < phys < synth < voice < score < tests`).

## API Selection
- `Piece` (beats, 0-indexed): music with instrument parts, chords, tempo changes.
- `Score` (steps & nanoseconds, 1-indexed): step grooves, trailer cues, seamless loops, picture-locked cues.
- `Timeline` + `catalog_render` (seconds; `over_ms` for `ramp_param`, `ramp_key`, `recall`): exact single-instrument gestures.
- `SfxTimeline` + `FoleyModel`: keyboard, interface, movement sounds.
- `CueSheet` (`render-cues`) / `render-midi`: JSON cue lists (`speak`, `sing`, `choir`, notes, drums, SFX) or Standard MIDI.

## Architecture & DSP Standards
- **Zero-alloc 64-frame kernel (`QUANTUM = 64`):** `@budget(max_heap_allocs: 0)` on `Studio.render_block` and `Stream.process`; allocate only in `prepare` / `set_events`.
- **SIMD & denormals:** `std.simd.f32x4` with `+1.0e-18` denormal bias, `ft_mul_add4` (no raw `fma` for `wasm32` bit-parity), and `fast_exp` for per-sample decays.
- **Sample-rate-aware:** pass `SampleRate` to `Module.prepare`; use `Resampled<P>` (32-tap, 256-phase windowed sinc) for 48 kHz-fitted tables.
- **`Room3d` & `Chain`:** strip baked rooms via `CatalogRenderSpec.dry` and place sources together in `Room3d` (image-source early reflections, 32-line FDN, measured IR convolution, `MicPreamp`).
- **QA checks (`QaReport`):** `integrated_lufs`, `true_peak_dbtp` (`<= -1.8` default), `click_count == 0`, `non_finite_samples == 0`, `clipped_samples == 0`, low `sub_side_db` (mono bass safety), `seam_ok == true` for loops.
- **Capability isolation:** `sounds` & `sounds.verify` have `caps: []`; file I/O lives in `sounds.io` (`caps: [.Fs]`). `AudioBuffer.samples` is interleaved stereo—use `frames()`, not `samples.len()`.
