SHELL := /usr/bin/env bash
.SHELLFLAGS := --norc --noprofile -eu -o pipefail -c

export PATH := $(HOME)/.blood/bin:$(HOME)/.local/bin:$(PATH)
BLOOD ?= blood
BLOODSHOT ?= bloodshot
BLOOD_DB ?= $(CURDIR)/.blood-db
BLOOD_DB_LOCK ?= $(BLOOD_DB)/.blood.lock
QC_BIN_DIR ?= $(CURDIR)/target/qc-bin
HOST_ARCH := $(shell uname -m 2>/dev/null)
BLOOD_CPU ?= $(if $(filter x86_64,$(HOST_ARCH)),x86-64-v3,)
RUFF ?= ruff
PYTEST ?= pytest
PYTHON ?= python3
BLOOD_JOBS ?= $(shell nproc 2>/dev/null || echo 4)
BLOOD_THREADS ?= $(BLOOD_JOBS)
BLOOD_BUILD_OPT ?= 3
BLOOD_BUILD_LTO ?= thin
BLOOD_BUILD_FLAGS ?= --release --opt=$(BLOOD_BUILD_OPT) --lto=$(BLOOD_BUILD_LTO)
BLOODSHOT_TRACE ?= auto
BLOODSHOT_SPP ?= 32
BLOODSHOT_CACHE_DIR ?= $(CURDIR)/.blood-cache/bloodshot
BS_VLM_SCORER_BIN ?= $(CURDIR)/scripts/vlm_scorer.py
ifneq ($(strip $(BLOOD_CPU)),)
export BLOOD_CPU
endif
export BLOODSHOT
export BLOOD_JOBS BLOOD_THREADS BLOODSHOT_TRACE BLOODSHOT_CACHE_DIR BS_VLM_SCORER_BIN
PREVIEW_STILLS ?= f0,f30,f60
PREVIEW_FROM ?= f0
PREVIEW_TO ?= f60
FROZEN_FLAG := $(if $(wildcard package.lock),--frozen,)
DB_FLAGS := --db $(BLOOD_DB) $(FROZEN_FLAG)
SQC := $(QC_BIN_DIR)/bs_standards_qc
BSQ := $(QC_BIN_DIR)/bs_shot_qc
BMD := $(QC_BIN_DIR)/bs_media
BPF := $(QC_BIN_DIR)/bs_preflight

define RUN_WITH_DB_LOCK
mkdir -p "$(BLOOD_DB)"; if command -v flock >/dev/null 2>&1; then flock "$(BLOOD_DB_LOCK)" bash -euo pipefail -c '$(1)'; else echo "WARN: flock missing" >&2; bash -euo pipefail -c '$(1)'; fi
endef

define _LOCKED_BLOOD_BUILD
cmd='if ! BLOOD_JOBS="$$1" BLOOD_THREADS="$$1" "$$2" $$3 build $$4 "$$5" -o "$$6"; then echo "WARN: --lto=$$7 fallback to --opt=$$8" >&2; BLOOD_JOBS="$$1" BLOOD_THREADS="$$1" "$$2" $$3 build --release --opt="$$8" "$$5" -o "$$6"; fi'; \
lk=(); command -v flock >/dev/null 2>&1 && lk=(flock "$(BLOOD_DB_LOCK)"); \
"$${lk[@]}" bash -euo pipefail -c "$$cmd" _ "$(1)" "$(BLOOD)" "$(DB_FLAGS)" "$(BLOOD_BUILD_FLAGS)" "$(2)" "$(3)" "$(BLOOD_BUILD_LTO)" "$(BLOOD_BUILD_OPT)"
endef

.PHONY: help setup pkg-fetch shot-gate-report update-golden build-release preflight-bins qc-bins standards py-check py-test check test gate install-hooks preflight glb-export geom-qa sheet flash-limit smoke preview project-preview tune qc cache-prune bench profile

BLOOD_MANIFEST_SRCS := workspace.blood $(wildcard package.lock)
pkg_blood_srcs = $(filter-out %_tests.blood,$(wildcard $(addsuffix /*.blood,$(1)) $(addsuffix /*/*.blood,$(1)) $(addsuffix /*/*/*.blood,$(1))))

BS_PREFLIGHT_PKGS := components/audio_qc_core components/cli_guard components/cli_runtime components/editorial_core components/engine_bridge components/layout components/motion components/params components/png components/retention components/rtl_qc components/scene components/security components/timing components/tokens components/typography components/visuals pipeline standards tools/preflight
BS_STANDARDS_QC_PKGS := components/audio_qc_core components/cli_guard components/cli_runtime components/editorial components/editorial_core components/layout components/motion components/params components/png components/rtl_qc components/scene components/security components/seo components/timing components/tokens components/typography components/visuals standards tools/standards_qc
BS_LOOKDEV_PKGS := components/cli_guard components/cli_runtime components/editorial_core components/engine_bridge components/layout components/motion components/params components/png components/retention components/scene components/security components/timing components/tokens components/typography components/visuals tools/lookdev
BS_SHOT_QC_PKGS := components/audio_qc_core components/cli_guard components/cli_runtime components/editorial_core components/layout components/motion components/params components/png components/rtl_qc components/scene components/security components/timing components/tokens components/typography components/visuals standards tools/shot_qc
BS_EXPORT_PKGS := components/audio_qc_core components/cli_guard components/cli_runtime components/export components/params components/png components/scene components/security components/timing components/tokens standards
BS_AUDIO_MASTER_PKGS := components/audio_beat_grid components/audio_master components/audio_qc_core components/cli_runtime components/editorial_core components/params components/png components/retention components/scene components/security components/timing components/tokens standards
BS_MEDIA_PKGS := components/cli_runtime components/editorial_core components/media components/png components/security components/tokens
BS_SEO_QC_PKGS := components/cli_runtime components/editorial components/editorial_core components/params components/png components/rtl_qc components/security components/seo components/timing components/tokens tools/seo_qc
BS_BRAND_QC_PKGS := components/cli_runtime components/editorial_core components/png components/security components/tokens tools/brand_qc
BS_RETENTION_QA_PKGS := components/audio_qc_core components/cli_runtime components/editorial_core components/params components/retention components/rtl_qc components/security components/timing components/tokens tools/retention_qa
EP_BS_IRAQ_DIGITAL_GOVT_MAIN_PKGS := components/audio_beat_grid components/cli_guard components/cli_runtime components/editorial components/editorial_core components/engine_bridge components/layout components/motion components/params components/png components/retention components/rtl_qc components/scene components/security components/seo components/timing components/tokens components/typography components/visuals videos/iraq-digital-govt

MAKE_IS_PARALLEL := $(filter -j% --jobserver%,$(MAKEFLAGS))
ifeq ($(origin BLOOD_JOBS),command line)
BLOOD_BIN_JOBS := $(BLOOD_JOBS)
else ifeq ($(strip $(MAKE_IS_PARALLEL)),)
BLOOD_BIN_JOBS := $(BLOOD_JOBS)
else
BLOOD_BIN_JOBS := $(shell j=$(BLOOD_JOBS); [ "$$j" -gt 2 ] && echo $$(( (j + 1) / 2 )) || echo 1)
endif

define BUILD_QC_BIN
$(QC_BIN_DIR)/$(1): $(BLOOD_MANIFEST_SRCS) $(call pkg_blood_srcs,$($(3))) | $(BLOOD_DB) $(QC_BIN_DIR)
	@set -euo pipefail; tmp="$$@.tmp.$$$$"; trap 'rm -f "$$tmp"' EXIT; $$(call _LOCKED_BLOOD_BUILD,$(BLOOD_BIN_JOBS),$(2),$$tmp); mv -f "$$tmp" "$$@"; touch "$$@"
endef

# Temporary non-Ch01 waivers
TEMP_PINNED_WAIVER_FLAGS := $(addprefix --allow-waived ,tools/seo_qc/thumbnail_checks.blood:line_count_450 tools/standards_qc/svg_validator.blood:line_count_450 tests/test_vlm_scorer_core.py:line_count_450)

PREFLIGHT_BIN_FILES := $(addprefix $(QC_BIN_DIR)/,bs_preflight bs_standards_qc bs_lookdev bs_shot_qc bs_export bs_audio_master bs_retention_qa bs_media)
QC_BIN_FILES := $(addprefix $(QC_BIN_DIR)/,bs_seo_qc bs_brand_qc)
EPISODE_BIN_FILES := $(QC_BIN_DIR)/ep_bs_iraq_digital_govt_main

$(sort $(BLOOD_DB) $(QC_BIN_DIR) target):
	@mkdir -p "$@"

$(eval $(call BUILD_QC_BIN,bs_preflight,bs.preflight.main,BS_PREFLIGHT_PKGS))
$(eval $(call BUILD_QC_BIN,bs_standards_qc,bs.standards_qc.main,BS_STANDARDS_QC_PKGS))
$(eval $(call BUILD_QC_BIN,bs_lookdev,bs.lookdev.main,BS_LOOKDEV_PKGS))
$(eval $(call BUILD_QC_BIN,bs_shot_qc,bs.shot_qc.main,BS_SHOT_QC_PKGS))
$(eval $(call BUILD_QC_BIN,bs_export,bs.export.main,BS_EXPORT_PKGS))
$(eval $(call BUILD_QC_BIN,bs_audio_master,bs.audio_master.main,BS_AUDIO_MASTER_PKGS))
$(eval $(call BUILD_QC_BIN,bs_media,bs.media.main,BS_MEDIA_PKGS))
$(eval $(call BUILD_QC_BIN,bs_seo_qc,bs.seo_qc.main,BS_SEO_QC_PKGS))
$(eval $(call BUILD_QC_BIN,bs_brand_qc,bs.brand_qc.main,BS_BRAND_QC_PKGS))
$(eval $(call BUILD_QC_BIN,bs_retention_qa,bs.retention_qa.main,BS_RETENTION_QA_PKGS))
$(eval $(call BUILD_QC_BIN,ep_bs_iraq_digital_govt_main,bs.iraq_digital_govt.main,EP_BS_IRAQ_DIGITAL_GOVT_MAIN_PKGS))

preflight-bins: $(PREFLIGHT_BIN_FILES) $(EPISODE_BIN_FILES)
qc-bins: preflight-bins $(QC_BIN_FILES)

CONTRACT_SCHEMA_STAMP := target/contract.schema.stamp

$(CONTRACT_SCHEMA_STAMP): standards/contract.schema.json standards/contract.v1.json | target
	@rm -f "$@"; cj=$$(command -v check-jsonschema || echo /opt/pipx/bin/check-jsonschema); [ -x "$$cj" ] || { echo "ERROR: check-jsonschema not found"; exit 1; }; "$$cj" --schemafile standards/contract.schema.json standards/contract.v1.json && touch "$@"

standards: preflight-bins $(CONTRACT_SCHEMA_STAMP)
	@mkdir -p "$(BLOOD_DB)"
	@"$(BPF)" standards-check .
	@for ep in videos/*/episode.json; do if [ -f "$$ep" ]; then ep_dir="$$(dirname "$$ep")"; "$(BPF)" standards-check . "$$ep_dir" || exit 1; "$(BMD)" verify-provenance . "$$ep_dir/asset_manifest.json" || exit 1; fi; done
	@"$(SQC)" check-contract .
	@for p in youtube_8k60 facebook_1080p60 mobile_preview_720p preview_360p15; do "$(QC_BIN_DIR)/bs_export" validate-profile "$$p"; done
	@"$(QC_BIN_DIR)/bs_audio_master" validate-spec
	@if [ "$${STRICT_ENV:-0}" = "1" ]; then "$(BPF)" check-env --strict; \
	else "$(BPF)" check-env --strict $(TEMP_PINNED_WAIVER_FLAGS); fi

py-check:
	@rf=$$(command -v $(RUFF) || echo /opt/pipx/bin/ruff); [ -x "$$rf" ] || { echo "ERROR: ruff not found"; exit 1; }; "$$rf" check .

py-test:
	@if $(PYTHON) -m pytest --version >/dev/null 2>&1; then $(PYTHON) -m pytest -q; else \
	  pt=$$(command -v $(PYTEST) || echo /opt/pipx/bin/pytest); [ -x "$$pt" ] || { echo "ERROR: pytest not found"; exit 1; }; \
	  PYTHONPATH="$$($(PYTHON) -c 'import site; print(":".join(site.getsitepackages()))')$${PYTHONPATH:+:$$PYTHONPATH}" "$$pt" -q; fi

check: py-check
	@$(call RUN_WITH_DB_LOCK,$(BLOOD) $(DB_FLAGS) check)
	@mkdir -p "$(BLOOD_DB)"; set +e; \
	  lk=(); command -v flock >/dev/null 2>&1 && lk=(flock "$(BLOOD_DB_LOCK)"); \
	  out=$$("$${lk[@]}" $(BLOOD) $(DB_FLAGS) lint 2>&1); rc=$$?; set -e; \
	  [ -z "$$out" ] || printf '%s\n' "$$out"; [ "$$rc" -eq 0 ] || exit "$$rc"; \
	  printf '%s\n' "$$out" | grep -q 'advice lint\[' && { echo "ERROR: blood lint advisories" >&2; exit 1; } || true

test: check py-test
	@$(call RUN_WITH_DB_LOCK,$(BLOOD) $(DB_FLAGS) test)

gate: standards test

geom-qa: preflight-bins
	@[ -z "$${SCENE_ID:-}" ] || "$(BPF)" geom-qa "$$SCENE_ID"
	@found=0; for ep in videos/*/episode.json; do [ -f "$$ep" ] || continue; found=1; "$(BPF)" geom-qa "$$(basename "$$(dirname "$$ep")")" --chapter all; done; [ "$$found" != "0" ] || { echo "ERROR: no videos/*/episode.json for geom-qa" >&2; exit 1; }

preflight: standards test geom-qa
	@"$(QC_BIN_DIR)/bs_lookdev" preflight --at "$(PREVIEW_STILLS)"
	@sb=(); ocr_flags=(); \
	  if [ "$${ALLOW_INCOMPLETE_SANDBOX:-0}" = "1" ]; then echo "NON-RELEASE SANDBOX BYPASS [ALLOW_INCOMPLETE_SANDBOX=1]: preflight bypass" >&2; sb+=(--allow-incomplete-sandbox); ocr_flags+=(--allow-incomplete-sandbox); else ocr_flags+=(--require-ocr); fi; \
	  for ep in videos/*/episode.json; do [ -f "$$ep" ] || continue; ep_dir=$$(dirname "$$ep"); \
	    if [ -f "$$ep_dir/package.blood" ]; then \
	      ep_entry=$$(sed -n 's/^[[:space:]]*entry:[[:space:]]*"\([^"]*\)".*/\1/p' "$$ep_dir/package.blood" | head -n1); \
	      if [ -n "$$ep_entry" ]; then ep_bin="$(QC_BIN_DIR)/ep_$$(printf '%s' "$$ep_entry" | tr '.-' '__')"; \
	        ( set -euo pipefail; ll=$$(mktemp); ly=$$(mktemp); lt=$$(mktemp); pf_tmp=$$(mktemp); pf_stage=$$(mktemp); live_beat_grid=$$(mktemp); \
	          trap 'rm -f "$$ll" "$$ly" "$$lt" "$$pf_tmp" "$$pf_stage" "$$live_beat_grid"' EXIT; \
	          "$$ep_bin" --lint --json >"$$ll"; "$$ep_bin" --dump-all-layouts f0 >"$$ly"; "$$ep_bin" --dump-retention-timeline >"$$lt"; "$$ep_bin" --params --json >/dev/null; "$$ep_bin" --dump-beat-grid-manifest >"$$live_beat_grid"; \
	          [ -s "$$live_beat_grid" ] || { echo "ERROR: empty beat-grid" >&2; exit 1; }; \
	          bg_wavs=(); \
	          for ad in "$$ep_dir/stems" "$$ep_dir/clips" "$$ep_dir/exports"; do \
	            if [ -d "$$ad" ]; then \
	              while IFS= read -r wf; do [ -n "$$wf" ] && bg_wavs+=("$$wf"); done < <(find "$$ad" -maxdepth 1 -type f -iname '*.wav' | sort); \
	            fi; \
	          done; \
	          if [ "$${#bg_wavs[@]}" -gt 0 ]; then \
	            for wf in "$${bg_wavs[@]}"; do "$(QC_BIN_DIR)/bs_audio_master" beat-grid --manifest "$$live_beat_grid" --wav "$$wf" --stem-role auto >/dev/null; done; \
	          elif [ "$${STRICT_MEDIA:-0}" != "1" ]; then \
	            "$(QC_BIN_DIR)/bs_audio_master" beat-grid --manifest "$$live_beat_grid" --allow-stills-only >/dev/null; \
	          else \
	            "$(QC_BIN_DIR)/bs_audio_master" beat-grid --manifest "$$live_beat_grid" >/dev/null; \
	          fi; \
	          for f in "$$ll" "$$ly" "$$lt"; do [ -s "$$f" ] || { echo "ERROR: empty $$f" >&2; exit 1; }; done; \
	          ret_flags=(); \
	          if [ "$${STRICT_MEDIA:-0}" != "1" ]; then \
	            has_media=0; \
	            for md in "$$ep_dir/clips" "$$ep_dir/exports"; do [ -d "$$md" ] && find "$$md" -maxdepth 1 -type f -iname '*.mp4' -print -quit | grep -q . && has_media=1; done; \
	            for ad in "$$ep_dir/stems" "$$ep_dir/clips" "$$ep_dir/exports"; do [ -d "$$ad" ] && find "$$ad" -maxdepth 1 -type f \( -iname '*.wav' -o -iname '*.m4a' \) -print -quit | grep -q . && has_media=1; done; \
	            [ "$$has_media" -eq 0 ] && ret_flags+=(--allow-stills-only); \
	          fi; \
	          "$(QC_BIN_DIR)/bs_retention_qa" audit --episode "$$ep_dir" --live-lint "$$ll" --live-layout "$$ly" --live-timeline "$$lt" $${ret_flags[@]+"$${ret_flags[@]}"}; \
	          if [ -z "$${FILM:-}" ]; then \
	            "$(QC_BIN_DIR)/bs_preflight" preflight "$$ep_bin" "$${AT_FRAME:-f0}" "$(PREVIEW_FROM)" "$(PREVIEW_TO)" --lint-file "$$ll" --skip-dump-layout --report-out "$$pf_stage" $${sb[@]+"$${sb[@]}"}; \
	          else \
	            ld=$$($(PYTHON) -c 'import json,sys; d=json.load(open(sys.argv[1])); ds=d.get("defects",[]); print(len(ds) if d.get("status")=="CLEAN" else max(1,len(ds)))' "$$ll"); \
	            printf '{"verify_ran":false,"verify_clean":false,"sandbox_bypass":false,"lint_defects":%s}\n' "$$ld" >"$$pf_stage"; \
	          fi; \
	          "$(QC_BIN_DIR)/bs_lookdev" preflight --at "$(PREVIEW_STILLS)" --episode "$$ep_dir"; \
	          $(PYTHON) -c 'import json,sys; p=json.load(open(sys.argv[1])); B=lambda k:bool(p.get(k,False)); out={"verify_ran":B("verify_ran"),"verify_clean":B("verify_clean"),"sandbox_bypass":B("sandbox_bypass"),"lint_defects":int(p.get("lint_defects",1)),"measure_ran":False,"measure_ok":False,"qa_ran":False,"qa_clean":False,"qa_mode":""}; open(sys.argv[2],"w").write(json.dumps(out)+"\n")' "$$pf_stage" "$$pf_tmp"; \
	          mv -f "$$pf_tmp" "$$ep_dir/preflight_report.json"; ); fi; fi; \
	    "$(SQC)" check-episode-pngs "$$ep_dir"; "$(BSQ)" episode-live "$$ep_dir" --strict-cicp; done; \
	  "$(BSQ)" audit-workspace . --qc-bin-dir "$(QC_BIN_DIR)" "$${ocr_flags[@]}"; \
	  [ -z "$${FILM:-}" ] || "$(BPF)" preflight "$$FILM" "$${AT_FRAME:-f0}" "$(PREVIEW_FROM)" "$(PREVIEW_TO)" $${sb[@]+"$${sb[@]}"}

qc: qc-bins preflight
	@for ep in videos/*/episode.json; do [ -f "$$ep" ] || continue; ep_dir=$$(dirname "$$ep"); \
	  ( set -euo pipefail; dig=$$(mktemp); ld_rep=$$(mktemp); qa_rep=$$(mktemp); pf_tmp=$$(mktemp); perc_tmp=$$(mktemp); trap 'rm -f "$$dig" "$$ld_rep" "$$qa_rep" "$$pf_tmp" "$$perc_tmp"' EXIT; \
	    has_mp4=0; mp4_dirs=(); [ -d "$$ep_dir/clips" ] && mp4_dirs+=("$$ep_dir/clips"); [ -d "$$ep_dir/exports" ] && mp4_dirs+=("$$ep_dir/exports"); \
	    if [ "$${#mp4_dirs[@]}" -gt 0 ] && [ -n "$$(find "$${mp4_dirs[@]}" -maxdepth 1 -type f -iname '*.mp4' -print -quit)" ]; then has_mp4=1; fi; \
	    has_stems=0; stem_dirs=(); [ -d "$$ep_dir/stems" ] && stem_dirs+=("$$ep_dir/stems"); [ -d "$$ep_dir/clips" ] && stem_dirs+=("$$ep_dir/clips"); [ -d "$$ep_dir/exports" ] && stem_dirs+=("$$ep_dir/exports"); \
	    if [ "$${#stem_dirs[@]}" -gt 0 ] && [ -n "$$(find "$${stem_dirs[@]}" -maxdepth 1 -type f \( -iname '*.wav' -o -iname '*.m4a' \) -print -quit)" ]; then has_stems=1; fi; \
	    lookdev_flags=(); mp4_f=(); std_f=(); audio_f=(); sb=(); \
	    if [ "$${ALLOW_INCOMPLETE_SANDBOX:-0}" = "1" ]; then echo "NON-RELEASE SANDBOX BYPASS [ALLOW_INCOMPLETE_SANDBOX=1]: qc $$ep_dir" >&2; lookdev_flags+=(--allow-incomplete-sandbox); sb+=(--allow-incomplete-sandbox); else lookdev_flags+=(--require-bloodshot-cli); fi; \
	    if [ "$${STRICT_MEDIA:-0}" != "1" ] && [ "$$has_mp4" = "0" ]; then lookdev_flags+=(--allow-stills-only); mp4_f+=(--allow-empty); std_f+=(--allow-stills-only); fi; \
	    if [ "$${STRICT_MEDIA:-0}" != "1" ] && [ "$$has_mp4" = "0" ] && [ "$$has_stems" = "0" ]; then audio_f+=(--allow-stills-only); fi; \
	    "$(QC_BIN_DIR)/bs_lookdev" gate --at "$(PREVIEW_STILLS)" --episode "$$ep_dir" $${GOLDEN_DIR:+--golden-dir "$$GOLDEN_DIR"} --report-out "$$ld_rep" $${lookdev_flags[@]+"$${lookdev_flags[@]}"}; \
	    if [ "$$has_mp4" = "1" ]; then \
	      while IFS= read -r ep_media; do [ -n "$$ep_media" ] || continue; \
	        "$(QC_BIN_DIR)/bs_preflight" qa "$$ep_media" --audio --strict-peak --report-out "$$qa_rep" $${sb[@]+"$${sb[@]}"}; \
	      done < <(find "$${mp4_dirs[@]}" -maxdepth 1 -type f -iname '*.mp4' | sort); \
	    elif [ "$${STRICT_MEDIA:-0}" != "1" ]; then \
	      "$(BPF)" qa --allow-stills-only --episode "$$ep_dir" --report-out "$$qa_rep"; \
	    else \
	      printf '{"qa_ran":false,"qa_clean":false,"qa_mode":"media","sandbox_bypass":false}\n' >"$$qa_rep"; \
	    fi; \
	    $(PYTHON) -c 'import json,pathlib as P,sys; L=lambda s:json.loads(P.Path(s).read_text()) if P.Path(s).is_file() and P.Path(s).stat().st_size else {}; B=lambda d,k:bool(d.get(k,False)); pf,ld,qa=[L(a) for a in sys.argv[1:4]]; m={"verify_ran":B(pf,"verify_ran"),"verify_clean":B(pf,"verify_clean"),"sandbox_bypass":B(pf,"sandbox_bypass") or B(qa,"sandbox_bypass"),"lint_defects":int(pf.get("lint_defects",1)),"measure_ran":B(ld,"measure_ran"),"measure_ok":B(ld,"measure_ok"),"qa_ran":B(qa,"qa_ran"),"qa_clean":B(qa,"qa_clean"),"qa_mode":str(qa.get("qa_mode",""))}; P.Path(sys.argv[4]).write_text(json.dumps(m)+"\n")' "$$ep_dir/preflight_report.json" "$$ld_rep" "$$qa_rep" "$$pf_tmp"; \
	    mv -f "$$pf_tmp" "$$ep_dir/preflight_report.json"; \
	    "$(QC_BIN_DIR)/bs_shot_qc" episode-gate --episode "$$ep_dir" --repo-root . --qc-bin-dir "$(QC_BIN_DIR)" $${GOLDEN_DIR:+--golden-dir "$$GOLDEN_DIR"} $${sb[@]+"$${sb[@]}"} $${audio_f[@]+"$${audio_f[@]}"}; \
	    eff_perc_json="$${PERCEPTUAL_JSON:-}"; perc_mode_f=(); \
	    if [ -n "$${PERCEPTUAL_JSON:-}" ] && [ -n "$${VMAF_JSON:-}$${XPSNR_LOG:-}$${SSIMULACRA2_OUT:-}$${OCR_LEGIBILITY:-}" ]; then \
	      echo "ERROR [PERCEPTUAL_CONFLICT]" >&2; exit 2; \
	    elif [ -z "$$eff_perc_json" ] && [ -n "$${VMAF_JSON:-}$${XPSNR_LOG:-}$${SSIMULACRA2_OUT:-}$${OCR_LEGIBILITY:-}" ]; then \
	      if [ -n "$${VMAF_JSON:-}" ] && [ -n "$${XPSNR_LOG:-}" ] && [ -n "$${SSIMULACRA2_OUT:-}" ] && [ -n "$${OCR_LEGIBILITY:-}" ]; then \
	        "$(BSQ)" generate-perceptual-report --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG" --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY" --out "$$perc_tmp" >/dev/null; \
	        eff_perc_json="$$perc_tmp"; \
	      elif [ -n "$${VMAF_JSON:-}$${XPSNR_LOG:-}" ] && [ -z "$${SSIMULACRA2_OUT:-}$${OCR_LEGIBILITY:-}" ]; then \
	        [ -n "$${VMAF_JSON:-}" ] && [ -n "$${XPSNR_LOG:-}" ] || { echo "ERROR [PERCEPTUAL_VIDEO_ARGS]" >&2; exit 2; }; \
	        "$(BSQ)" generate-perceptual-report --video-only --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG" --out "$$perc_tmp" >/dev/null; \
	        eff_perc_json="$$perc_tmp"; perc_mode_f+=(--video-only); \
	      elif [ -n "$${SSIMULACRA2_OUT:-}$${OCR_LEGIBILITY:-}" ] && [ -z "$${VMAF_JSON:-}$${XPSNR_LOG:-}" ]; then \
	        [ -n "$${SSIMULACRA2_OUT:-}" ] && [ -n "$${OCR_LEGIBILITY:-}" ] || { echo "ERROR [PERCEPTUAL_STILLS_ARGS]" >&2; exit 2; }; \
	        "$(BSQ)" generate-perceptual-report --stills-only --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY" --out "$$perc_tmp" >/dev/null; \
	        eff_perc_json="$$perc_tmp"; perc_mode_f+=(--stills-only); \
	      else echo "ERROR [PERCEPTUAL_ARGS]" >&2; exit 2; fi; \
	    fi; \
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
	@if [ -n "$${PERCEPTUAL_JSON:-}$${VMAF_JSON:-}$${XPSNR_LOG:-}$${SSIMULACRA2_OUT:-}$${OCR_LEGIBILITY:-}" ]; then \
	  if [ -n "$${PERCEPTUAL_JSON:-}" ]; then [ -z "$${VMAF_JSON:-}$${XPSNR_LOG:-}$${SSIMULACRA2_OUT:-}$${OCR_LEGIBILITY:-}" ] || { echo "ERROR [PERCEPTUAL_CONFLICT]" >&2; exit 2; }; "$(SQC)" check-perceptual "$$PERCEPTUAL_JSON"; \
	  elif [ -n "$${VMAF_JSON:-}" ] && [ -n "$${XPSNR_LOG:-}" ] && [ -n "$${SSIMULACRA2_OUT:-}" ] && [ -n "$${OCR_LEGIBILITY:-}" ]; then "$(SQC)" check-perceptual --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG" --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY"; \
	  elif [ -n "$${VMAF_JSON:-}$${XPSNR_LOG:-}" ] && [ -z "$${SSIMULACRA2_OUT:-}$${OCR_LEGIBILITY:-}" ]; then [ -n "$${VMAF_JSON:-}" ] && [ -n "$${XPSNR_LOG:-}" ] || { echo "ERROR [PERCEPTUAL_VIDEO_ARGS]" >&2; exit 2; }; "$(SQC)" check-perceptual --video-only --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG"; \
	  elif [ -n "$${SSIMULACRA2_OUT:-}$${OCR_LEGIBILITY:-}" ] && [ -z "$${VMAF_JSON:-}$${XPSNR_LOG:-}" ]; then [ -n "$${SSIMULACRA2_OUT:-}" ] && [ -n "$${OCR_LEGIBILITY:-}" ] || { echo "ERROR [PERCEPTUAL_STILLS_ARGS]" >&2; exit 2; }; "$(SQC)" check-perceptual --stills-only --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY"; \
	  else echo "ERROR [PERCEPTUAL_ARGS]" >&2; exit 2; fi; fi
	@"$(QC_BIN_DIR)/bs_brand_qc" audit assets/brand
	@"$(QC_BIN_DIR)/bs_retention_qa" selftest
	@"$(QC_BIN_DIR)/bs_retention_qa" audit-all --repo-root . --cadence-only
	@"$(QC_BIN_DIR)/bs_seo_qc" validate --all --repo-root .
	@if [ -n "$${MEDIA:-}" ]; then "$(BPF)" qa "$$MEDIA" --audio --strict-peak; fi

include mk/dev.mk
