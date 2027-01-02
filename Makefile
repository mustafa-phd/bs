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
	@set -euo pipefail; tmp="$$@.tmp.$$$$$$$$"; trap 'rm -f "$$$$tmp"' EXIT; $$(call _LOCKED_BLOOD_BUILD,$(BLOOD_BIN_JOBS),$(2),$$$$tmp); mv -f "$$$$tmp" "$$@"; touch "$$@"
endef

# Temporary non-Ch01 waivers (0 active)
TEMP_PINNED_WAIVER_FLAGS :=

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

gate: standards test

geom-qa: preflight-bins
	@[ -z "$${SCENE_ID:-}" ] || "$(BPF)" geom-qa "$$SCENE_ID"
	@found=0; for ep in videos/*/episode.json; do [ -f "$$ep" ] || continue; found=1; "$(BPF)" geom-qa "$$(basename "$$(dirname "$$ep")")" --chapter all; done; [ "$$found" != "0" ] || { echo "ERROR: no videos/*/episode.json for geom-qa" >&2; exit 1; }

preflight: standards
	@set -euo pipefail; pf_log_dir=$$(mktemp -d); p_test=""; p_geom=""; pf_rc=0; \
	  trap 'kill $$p_test $$p_geom 2>/dev/null || true; rm -rf "$$pf_log_dir"' EXIT; \
	  trap 'exit 130' INT; trap 'exit 143' TERM; \
	  $(MAKE) --no-print-directory test BLOOD_TEST_MODE="$(BLOOD_TEST_MODE)" >"$$pf_log_dir/test.log" 2>&1 & p_test=$$!; \
	  $(MAKE) --no-print-directory geom-qa >"$$pf_log_dir/geom.log" 2>&1 & p_geom=$$!; \
	  sb=(); ocr_flags=(); \
	  if [ "$${ALLOW_INCOMPLETE_SANDBOX:-0}" = "1" ]; then echo "NON-RELEASE SANDBOX BYPASS [ALLOW_INCOMPLETE_SANDBOX=1]: preflight bypass" >&2; sb+=(--allow-incomplete-sandbox); ocr_flags+=(--allow-incomplete-sandbox); else ocr_flags+=(--require-ocr); fi; \
	  ep_count=0; for ep in videos/*/episode.json; do [ -f "$$ep" ] && ep_count=$$((ep_count + 1)); done; \
	  ep_lookdev_ran=0; audit_ws_ran=0; \
	  for ep in videos/*/episode.json; do [ -f "$$ep" ] || continue; ep_dir=$$(dirname "$$ep"); \
	    if [ -f "$$ep_dir/package.blood" ]; then \
	      ep_entry=$$(sed -n 's/^[[:space:]]*entry:[[:space:]]*"\([^"]*\)".*/\1/p' "$$ep_dir/package.blood" | head -n1); \
	      if [ -n "$$ep_entry" ]; then ep_bin="$(QC_BIN_DIR)/ep_$$(printf '%s' "$$ep_entry" | tr '.-' '__')"; ep_lookdev_ran=1; \
	        set +e; \
	        ( set -euo pipefail; ll=$$(mktemp); ly=$$(mktemp); ly30=$$(mktemp); lt=$$(mktemp); pf_tmp=$$(mktemp); pf_stage=$$(mktemp); live_beat_grid=$$(mktemp); \
	          trap 'rm -f "$$ll" "$$ly" "$$ly30" "$$lt" "$$pf_tmp" "$$pf_stage" "$$live_beat_grid"' EXIT; \
	          "$$ep_bin" --lint --json >"$$ll" & d1=$$!; \
	          "$$ep_bin" --dump-all-layouts f0 >"$$ly" & d2=$$!; \
	          "$$ep_bin" --dump-all-layouts f30 --json >"$$ly30" & d3=$$!; \
	          "$$ep_bin" --dump-retention-timeline >"$$lt" & d4=$$!; \
	          "$$ep_bin" --params --json >/dev/null & d5=$$!; \
	          "$$ep_bin" --dump-beat-grid-manifest >"$$live_beat_grid" & d6=$$!; \
	          for dp in "$$d1" "$$d2" "$$d3" "$$d4" "$$d5" "$$d6"; do wait "$$dp"; done; \
	          [ -s "$$live_beat_grid" ] || { echo "ERROR: empty beat-grid" >&2; exit 1; }; \
	          for f in "$$ll" "$$ly" "$$ly30" "$$lt"; do [ -s "$$f" ] || { echo "ERROR: empty $$f" >&2; exit 1; }; done; \
	          bg_wavs=(); \
	          for ad in "$$ep_dir/stems" "$$ep_dir/clips" "$$ep_dir/exports"; do \
	            if [ -d "$$ad" ]; then \
	              while IFS= read -r wf; do [ -n "$$wf" ] && bg_wavs+=("$$wf"); done < <(find "$$ad" -maxdepth 1 -type f -iname '*.wav' | sort); \
	            fi; \
	          done; \
	          ret_flags=(); \
	          if [ "$${STRICT_MEDIA:-0}" != "1" ]; then \
	            has_media=0; \
	            for md in "$$ep_dir/clips" "$$ep_dir/exports"; do [ -d "$$md" ] && find "$$md" -maxdepth 1 -type f -iname '*.mp4' -print -quit | grep -q . && has_media=1; done; \
	            for ad in "$$ep_dir/stems" "$$ep_dir/clips" "$$ep_dir/exports"; do [ -d "$$ad" ] && find "$$ad" -maxdepth 1 -type f \( -iname '*.wav' -o -iname '*.m4a' \) -print -quit | grep -q . && has_media=1; done; \
	            [ "$$has_media" -eq 0 ] && ret_flags+=(--allow-stills-only); \
	          fi; \
	          ep_pids=(); \
	          ( if [ "$${#bg_wavs[@]}" -gt 0 ]; then \
	              for wf in "$${bg_wavs[@]}"; do "$(QC_BIN_DIR)/bs_audio_master" beat-grid --manifest "$$live_beat_grid" --wav "$$wf" --stem-role auto >/dev/null; done; \
	            elif [ "$${STRICT_MEDIA:-0}" != "1" ]; then \
	              "$(QC_BIN_DIR)/bs_audio_master" beat-grid --manifest "$$live_beat_grid" --allow-stills-only >/dev/null; \
	            else \
	              "$(QC_BIN_DIR)/bs_audio_master" beat-grid --manifest "$$live_beat_grid" >/dev/null; \
	            fi; ) & ep_pids+=($$!); \
	          "$(QC_BIN_DIR)/bs_retention_qa" audit --episode "$$ep_dir" --live-lint "$$ll" --live-layout "$$ly" --live-timeline "$$lt" $${ret_flags[@]+"$${ret_flags[@]}"} & ep_pids+=($$!); \
	          ( if [ -z "$${FILM:-}" ]; then \
	              "$(QC_BIN_DIR)/bs_preflight" preflight "$$ep_bin" "$${AT_FRAME:-f0}" "$(PREVIEW_FROM)" "$(PREVIEW_TO)" --lint-file "$$ll" --skip-dump-layout --report-out "$$pf_stage" $${sb[@]+"$${sb[@]}"}; \
	            else \
	              ld=$$($(PYTHON) -c 'import json,sys; d=json.load(open(sys.argv[1])); ds=d.get("defects",[]); print(len(ds) if d.get("status")=="CLEAN" else max(1,len(ds)))' "$$ll"); \
	              printf '{"verify_ran":false,"verify_clean":false,"sandbox_bypass":false,"lint_defects":%s}\n' "$$ld" >"$$pf_stage"; \
	            fi; \
	            $(PYTHON) -c 'import json,sys; p=json.load(open(sys.argv[1])); B=lambda k:bool(p.get(k,False)); out={"verify_ran":B("verify_ran"),"verify_clean":B("verify_clean"),"sandbox_bypass":B("sandbox_bypass"),"lint_defects":int(p.get("lint_defects",1)),"measure_ran":False,"measure_ok":False,"qa_ran":False,"qa_clean":False,"stills_verified":False,"qa_mode":""}; open(sys.argv[2],"w").write(json.dumps(out)+"\n")' "$$pf_stage" "$$pf_tmp"; \
	            mv -f "$$pf_tmp" "$$ep_dir/preflight_report.json"; ) & ep_pids+=($$!); \
	          "$(QC_BIN_DIR)/bs_lookdev" preflight --at "$(PREVIEW_STILLS)" --episode "$$ep_dir" & ep_pids+=($$!); \
	          "$(SQC)" check-episode-pngs "$$ep_dir" & ep_pids+=($$!); \
	          "$(BSQ)" episode-live "$$ep_dir" --strict-cicp & ep_pids+=($$!); \
	          if [ "$$ep_count" -eq 1 ]; then \
	            OMP_THREAD_LIMIT=1 "$(BSQ)" audit-workspace . --qc-bin-dir "$(QC_BIN_DIR)" --lint "$$ll" --dump-all-layouts "$$ly30" "$${ocr_flags[@]}" & ep_pids+=($$!); \
	          fi; \
	          ep_rc=0; for cp in "$${ep_pids[@]}"; do wait "$$cp" || ep_rc=1; done; exit "$$ep_rc"; ); \
	        ep_sub_rc=$$?; set -e; [ "$$ep_sub_rc" -eq 0 ] || pf_rc=1; \
	        if [ "$$ep_count" -eq 1 ]; then audit_ws_ran=1; fi; \
	      else \
	        "$(SQC)" check-episode-pngs "$$ep_dir" || pf_rc=1; "$(BSQ)" episode-live "$$ep_dir" --strict-cicp || pf_rc=1; \
	      fi; \
	    else \
	      "$(SQC)" check-episode-pngs "$$ep_dir" || pf_rc=1; "$(BSQ)" episode-live "$$ep_dir" --strict-cicp || pf_rc=1; \
	    fi; done; \
	  [ "$$ep_lookdev_ran" -eq 1 ] || "$(QC_BIN_DIR)/bs_lookdev" preflight --at "$(PREVIEW_STILLS)" || pf_rc=1; \
	  [ "$$audit_ws_ran" -eq 1 ] || OMP_THREAD_LIMIT=1 "$(BSQ)" audit-workspace . --qc-bin-dir "$(QC_BIN_DIR)" "$${ocr_flags[@]}" || pf_rc=1; \
	  [ -z "$${FILM:-}" ] || "$(BPF)" preflight "$$FILM" "$${AT_FRAME:-f0}" "$(PREVIEW_FROM)" "$(PREVIEW_TO)" $${sb[@]+"$${sb[@]}"} || pf_rc=1; \
	  if ! wait "$$p_geom"; then pf_rc=1; echo "=== FAIL: geom-qa ===" >&2; cat "$$pf_log_dir/geom.log" >&2; else cat "$$pf_log_dir/geom.log"; fi; \
	  if ! wait "$$p_test"; then pf_rc=1; echo "=== FAIL: test ===" >&2; cat "$$pf_log_dir/test.log" >&2; else cat "$$pf_log_dir/test.log"; fi; \
	  exit "$$pf_rc"

include mk/test.mk
include mk/qc.mk
include mk/dev.mk
