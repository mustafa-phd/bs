# Delivery QC orchestration target included by root Makefile.

qc: qc-bins preflight
	@for ep in videos/*/episode.json; do [ -f "$$ep" ] || continue; ep_dir=$$(dirname "$$ep"); \
	  ( set -euo pipefail; dig=$$(mktemp); ll=$$(mktemp); ld_rep=$$(mktemp); qa_rep=$$(mktemp); perc_tmp=$$(mktemp); trap 'rm -f "$$dig" "$$ll" "$$ld_rep" "$$qa_rep" "$$perc_tmp"' EXIT; \
	    IFS=$$'\t' read -r has_mp4 has_stems _ <<< "$$($(PYTHON) scripts/qc_make_helper.py detect-media "$$ep_dir")"; \
	    lookdev_flags=(); mp4_f=(); std_f=(); audio_f=(); sb=(); \
	    if [ "$${STRICT_MEDIA:-0}" != "1" ] && [ "$${ALLOW_INCOMPLETE_SANDBOX:-0}" = "1" ]; then echo "NON-RELEASE SANDBOX BYPASS [ALLOW_INCOMPLETE_SANDBOX=1]: qc $$ep_dir" >&2; lookdev_flags+=(--allow-incomplete-sandbox); sb+=(--allow-incomplete-sandbox); else lookdev_flags+=(--require-bloodshot-cli); fi; \
	    if [ "$${STRICT_MEDIA:-0}" != "1" ] && [ "$$has_mp4" = "0" ]; then lookdev_flags+=(--allow-stills-only); mp4_f+=(--allow-empty); std_f+=(--allow-stills-only); fi; \
	    if [ "$${STRICT_MEDIA:-0}" != "1" ] && [ "$$has_mp4" = "0" ] && [ "$$has_stems" = "0" ]; then audio_f+=(--allow-stills-only); fi; \
	    ep_e=$$(sed -n 's/^[[:space:]]*entry:[[:space:]]*"\([^"]*\)".*/\1/p' "$$ep_dir/package.blood" 2>/dev/null | head -n1); [ -n "$$ep_e" ] && { "$(QC_BIN_DIR)/ep_$$(printf '%s' "$$ep_e" | tr '.-' '__')" --lint --json >"$$ll" || true; }; \
	    "$(QC_BIN_DIR)/bs_lookdev" gate --at "$(PREVIEW_STILLS)" --episode "$$ep_dir" --lint-file "$$ll" $${GOLDEN_DIR:+--golden-dir "$$GOLDEN_DIR"} --report-out "$$ld_rep" $${lookdev_flags[@]+"$${lookdev_flags[@]}"}; \
	    if [ "$$has_mp4" = "1" ]; then \
	      while IFS= read -r ep_media; do [ -n "$$ep_media" ] || continue; \
	        "$(QC_BIN_DIR)/bs_preflight" qa "$$ep_media" --audio --strict-peak --report-out "$$qa_rep" $${sb[@]+"$${sb[@]}"}; \
	      done < <($(PYTHON) scripts/qc_make_helper.py detect-media "$$ep_dir" --list mp4); \
	    elif [ "$${STRICT_MEDIA:-0}" != "1" ]; then \
	      "$(BPF)" qa --allow-stills-only --episode "$$ep_dir" --report-out "$$qa_rep"; \
	    else \
	      printf '{"qa_ran":false,"qa_clean":false,"stills_verified":false,"qa_mode":"media","sandbox_bypass":false}\n' >"$$qa_rep"; \
	    fi; \
	    $(PYTHON) scripts/qc_make_helper.py merge-telemetry "$$ep_dir/preflight_report.json" "$$ld_rep" "$$qa_rep" "$$ep_dir/preflight_report.json"; \
	    "$(QC_BIN_DIR)/bs_shot_qc" episode-gate --episode "$$ep_dir" --repo-root . --qc-bin-dir "$(QC_BIN_DIR)" $${GOLDEN_DIR:+--golden-dir "$$GOLDEN_DIR"} $${sb[@]+"$${sb[@]}"} $${audio_f[@]+"$${audio_f[@]}"}; \
	    eff_perc_json=""; perc_mode_f=(); \
	    perc_mode=$$($(PYTHON) scripts/qc_make_helper.py resolve-perceptual); \
	    case "$$perc_mode" in \
	      json) eff_perc_json="$$PERCEPTUAL_JSON" ;; \
	      full) "$(BSQ)" generate-perceptual-report --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG" --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY" --out "$$perc_tmp" >/dev/null; eff_perc_json="$$perc_tmp" ;; \
	      video-only) "$(BSQ)" generate-perceptual-report --video-only --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG" --out "$$perc_tmp" >/dev/null; eff_perc_json="$$perc_tmp"; perc_mode_f+=(--video-only) ;; \
	      stills-only) "$(BSQ)" generate-perceptual-report --stills-only --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY" --out "$$perc_tmp" >/dev/null; eff_perc_json="$$perc_tmp"; perc_mode_f+=(--stills-only) ;; \
	    esac; \
	    "$(QC_BIN_DIR)/bs_standards_qc" gate --episode "$$ep_dir" --repo . $${eff_perc_json:+--perceptual-json "$$eff_perc_json"} $${perc_mode_f[@]+"$${perc_mode_f[@]}"} $${sb[@]+"$${sb[@]}"} $${std_f[@]+"$${std_f[@]}"}; \
	    "$(BSQ)" editorial "$$ep_dir/metadata_seo.md"; \
	    for r in asset_manifest.json media_manifest.json media_themes.json; do [ -f "$$ep_dir/$$r" ] || { echo "ERROR: missing $$ep_dir/$$r" >&2; exit 1; }; done; \
	    "$(BMD)" verify-episode-bundle "$$ep_dir" --repo-root . --plates-dir assets/plates --strict-allowlist --write-plate-digests "$$dig" --json; \
	    "$(BMD)" verify-provenance . "$$ep_dir/asset_manifest.json"; \
	    msha=$$(sha256sum "$$ep_dir/asset_manifest.json" | awk '{print $$1}'); "$(BMD)" verify-render-guard "$$ep_dir/shot_gate_report.json" "$$msha"; \
	    "$(BSQ)" verify-manifest "$$ep_dir" --repo-root . --require-vlm --plate-digests "$$dig"; \
	    "$(BMD)" validate-themes "$$ep_dir/media_themes.json"; "$(SQC)" check-episode-mp4s "$$ep_dir" $${mp4_f[@]+"$${mp4_f[@]}"}; "$(SQC)" check-captions "$$ep_dir/captions"; "$(SQC)" check-audio-qa "$$ep_dir/audio_qa.json" $${audio_f[@]+"$${audio_f[@]}"}; ); done
	@for d in assets/brand assets/icons assets/products; do if [ -d "$$d" ]; then "$(SQC)" check-svg "$$d" || exit 1; fi; done
	@for j in assets/products/*.jpg assets/products/*.jpeg assets/emblems/*.jpg assets/emblems/*.jpeg videos/*/exports/*.jpg videos/*/exports/*.jpeg; do if [ -f "$$j" ]; then "$(SQC)" check-jpeg "$$j" || exit 1; fi; done
	@[ -z "$${QC_BUNDLE_JSON:-}" ] || "$(SQC)" gate "$$QC_BUNDLE_JSON" --repo .
	@if [ -n "$${VIDEO_PROBE_JSON:-}" ]; then [ -n "$${VIDEO_PROBE_MP4:-}" ] || { echo "ERROR [VIDEO_PROBE_MP4]" >&2; exit 2; }; "$(SQC)" check-video-probe "$${VIDEO_PROBE_PLATFORM:-youtube}" "$$VIDEO_PROBE_JSON" --mp4 "$$VIDEO_PROBE_MP4"; fi
	@if [ -n "$${AUDIO_PROBE_JSON:-}$${AUDIO_LOUDNESS_JSON:-}$${AUDIO_TELEMETRY_JSON:-}$${AUDIO_DIALOGUE_EBUR128:-}$${AUDIO_BG_EBUR128:-}" ]; then \
	  ap="$${AUDIO_PROBE_PLATFORM:-youtube}"; astd="$${AUDIO_STANDARD:-}"; aebu="$${AUDIO_EBU_R128:-}"; ares="$${AUDIO_RESAMPLER:-}"; aprec="$${AUDIO_RESAMPLER_PRECISION:-}"; atp="$${AUDIO_PRE_AAC_TP:-}"; asep="$${AUDIO_SPEECH_SEP:-}"; abr="$${AUDIO_TARGET_BITRATE_KBPS:-}"; \
	  if [ -n "$${AUDIO_TELEMETRY_JSON:-}" ]; then [ -f "$$AUDIO_TELEMETRY_JSON" ] || { echo "ERROR [AUDIO_TELEMETRY_MISSING]" >&2; exit 2; }; \
	    telem_line=$$($(PYTHON) scripts/parse_audio_telemetry.py "$$AUDIO_TELEMETRY_JSON" "$$ap"); IFS=$$'\t' read -r t1 t2 t3 t4 t5 t6 t7 <<< "$$telem_line"; \
	    astd="$${astd:-$$t1}"; aebu="$${aebu:-$$t2}"; ares="$${ares:-$$t3}"; aprec="$${aprec:-$$t4}"; atp="$${atp:-$$t5}"; \
	    [ -n "$$abr" ] || [ -z "$$t7" ] || [ "$$t7" = "-" ] || abr="$$t7"; [ -n "$${AUDIO_DIALOGUE_EBUR128:-}$${AUDIO_BG_EBUR128:-}" ] || asep="$${asep:-$$t6}"; fi; \
	  [ -n "$${AUDIO_PROBE_JSON:-}" ] && [ -n "$${AUDIO_LOUDNESS_JSON:-}" ] && [ -n "$$atp" ] && [ -n "$$astd" ] && [ -n "$$aebu" ] && [ -n "$$ares" ] && [ -n "$$aprec" ] || { echo "ERROR [AUDIO_PROVENANCE]" >&2; exit 2; }; \
	  [ -n "$${AUDIO_STEM_WAV:-}" ] || { echo "ERROR [AUDIO_STEM_WAV]" >&2; exit 2; }; \
	  sf=(); if [ -n "$${AUDIO_DIALOGUE_EBUR128:-}$${AUDIO_BG_EBUR128:-}" ]; then [ -z "$$asep" ] || { echo "ERROR [ARGS_CONFLICT_SEP]" >&2; exit 2; }; [ -n "$${AUDIO_DIALOGUE_EBUR128:-}" ] && [ -n "$${AUDIO_BG_EBUR128:-}" ] || { echo "ERROR [ARGS_PARTIAL_EBUR128]" >&2; exit 2; }; sf+=(--dialogue-ebur128 "$$AUDIO_DIALOGUE_EBUR128" --bg-ebur128 "$$AUDIO_BG_EBUR128"); \
	  elif [ -n "$$asep" ]; then sf+=(--speech-sep "$$asep"); else echo "ERROR [AUDIO_SEP]" >&2; exit 2; fi; \
	  "$(SQC)" check-audio-probe "$$ap" --ffprobe "$$AUDIO_PROBE_JSON" --loudness "$$AUDIO_LOUDNESS_JSON" "$${sf[@]}" --pre-aac-tp "$$atp" --standard "$$astd" --ebu-r128 "$$aebu" --resampler "$$ares" --resampler-precision "$$aprec" $${abr:+--target-bitrate-kbps "$$abr"} $${AUDIO_LOUDNESS_MODE:+--loudness-mode "$$AUDIO_LOUDNESS_MODE"} --stem-wav "$$AUDIO_STEM_WAV"; fi
	@perc_mode=$$($(PYTHON) scripts/qc_make_helper.py resolve-perceptual); \
	  case "$$perc_mode" in \
	    json) "$(SQC)" check-perceptual "$$PERCEPTUAL_JSON" ;; \
	    full) "$(SQC)" check-perceptual --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG" --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY" ;; \
	    video-only) "$(SQC)" check-perceptual --video-only --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG" ;; \
	    stills-only) "$(SQC)" check-perceptual --stills-only --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY" ;; \
	  esac
	@"$(QC_BIN_DIR)/bs_brand_qc" audit assets/brand
	@"$(QC_BIN_DIR)/bs_retention_qa" selftest
	@"$(QC_BIN_DIR)/bs_retention_qa" audit-all --repo-root . --cadence-only
	@"$(QC_BIN_DIR)/bs_seo_qc" validate --all --repo-root .
	@if [ -n "$${MEDIA:-}" ]; then "$(BPF)" qa "$$MEDIA" --audio --strict-peak; fi
