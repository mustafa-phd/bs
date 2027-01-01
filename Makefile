SHELL := /usr/bin/env bash
.SHELLFLAGS := --norc --noprofile -eu -o pipefail -c

export PATH := $(HOME)/.blood/bin:$(HOME)/.local/bin:$(PATH)
BLOOD ?= blood
BLOODSHOT ?= bloodshot
BLOOD_VER ?= 0.0.28
BLOOD_DB ?= $(CURDIR)/.blood-db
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
export BLOOD_JOBS
export BLOOD_THREADS
export BLOODSHOT_TRACE
export BLOODSHOT_CACHE_DIR
MAX_GB ?= 4
PREVIEW_SIZE ?= 1280x720
PREVIEW_VIDEO_SIZE ?= 640x360
PREVIEW_VIDEO_FPS ?= 15
PREVIEW_SCALE ?= 1
PREVIEW_STILLS ?= f0,f30,f60
PREVIEW_FROM ?= f0
PREVIEW_TO ?= f60
PREVIEW_CROP ?=
PREVIEW_PICK ?=
PREVIEW_SET ?=
PREVIEW_PARAMS_JSON ?=
FROZEN_FLAG := $(if $(wildcard package.lock),--frozen,)
DB_FLAGS := --db $(BLOOD_DB) $(FROZEN_FLAG)
TARGETED_EXTRA_FLAGS := $(if $(PREVIEW_CROP),--crop $(PREVIEW_CROP),) $(if $(PREVIEW_PICK),--pick $(PREVIEW_PICK),) $(if $(PREVIEW_PARAMS_JSON),--params-json $(PREVIEW_PARAMS_JSON),) $(if $(PREVIEW_SET),--set $(PREVIEW_SET),)

.PHONY: help setup pkg-fetch shot-gate-report build-release preflight-bins qc-bins standards py-check py-test check test gate install-hooks preflight glb-export geom-qa sheet flash-limit smoke preview project-preview tune qc cache-prune bench profile

help:
	@echo "Local quality gate targets for mustafa-phd/bs:"
	@echo "  make setup             Verify Clang 16+, Blood $(BLOOD_VER) (SHA-256), fetch locked packages from package.lock, check Bloodshot/glslc/ffmpeg"
	@echo "  make pkg-fetch         Fetch locked Blood dependencies from package.lock (without --db)"
	@echo "  make shot-gate-report  Regenerate videos/*/shot_gate_report.json from on-disk clips"
	@echo "  make build-release     Build native renderer binary with $(BLOOD_BUILD_FLAGS) (BLOOD_CPU=$(BLOOD_CPU), BLOOD_JOBS=$(BLOOD_JOBS))"
	@echo "  make standards      Validate standards/contract.v1.json schema, standards-check, and standards_qc contract"
	@echo "  make check          Run blood check and blood lint across the unified workspace using BLOOD_DB"
	@echo "  make test           Run make check and blood test across the unified workspace using BLOOD_DB"
	@echo "  make gate           Run full local verification gate (standards + check + py-test + blood --db .blood-db --frozen test)"
	@echo "  make install-hooks  Configure git core.hooksPath=.githooks for opt-in pre-push make gate checks"
	@echo "  make glb-export     Export studio/episode Scene3D to .glb (OUT_GLB=target/scene.glb, SCENE_ID optional)"
	@echo "  make geom-qa        Run pre-render .glb geometry QA (bounds, overlap, clipping, ground contact) across episodes"
	@echo "  make sheet          Build contact sheet via bloodshot sheet (STILLS_DIR, OUT_SHEET; fails closed when STRICT_MEDIA=1 or missing bloodshot)"
	@echo "  make flash-limit    Run WCAG 2.2 SC 2.3.1 flash-limit check/filter via bloodshot (MEDIA or IN_DIR+OUT_DIR)"
	@echo "  make preflight      Run standards, test, geom-qa, workspace guardrails, lookdev CPU preflight, and optional FILM preflight ($(PREVIEW_FROM)..$(PREVIEW_TO))"
	@echo "  make smoke          Fast smoke check (standards + test + check-env + optional $(PREVIEW_SIZE) stills via FILM_BIN)"
	@echo "  make preview        Targeted $(PREVIEW_SIZE) HD clip preview (--from $(PREVIEW_FROM) --to $(PREVIEW_TO) via FILM_BIN)"
	@echo "  make project-preview Native bloodshot project preview (--size $(PREVIEW_SIZE) --stills/--at/--crop/--set, no headless Chrome)"
	@echo "  make tune           Targeted $(PREVIEW_SIZE) HD stills tuning (--at $(PREVIEW_STILLS), optional PREVIEW_CROP/PREVIEW_PICK/PREVIEW_SET)"
	@echo "  make qc           Full local gate (preflight + lookdev gate + shot_qc + media preflight + brand_qc + retention_qa + seo_qc + optional MEDIA qa)"
	@echo "  make cache-prune  Prune Blood store cache (MAX_GB=$(MAX_GB), DRY_RUN=1 optional)"
	@echo "  make bench        Run blood bench with --self-profile"
	@echo "  make profile      Run blood profile and BLOODSHOT_GPU_INFO=1 diagnostics"
	@echo ""
	@echo "Render policy: test/preflight/smoke/preview/tune/qc minimize render time by defaulting to crisp"
	@echo "$(PREVIEW_SIZE) HD targeted shots/frames (--stills/--at $(PREVIEW_STILLS), --from $(PREVIEW_FROM) --to $(PREVIEW_TO),"
	@echo "optional --crop/--pick) and NEVER render full-length videos or final YouTube (8K60) / Facebook (1080p60) deliverables."

setup:
	@echo "=== Checking Clang >= 16 ==="
	@command -v clang >/dev/null || { echo "ERROR: clang not found"; exit 1; }
	@clang_major=$$(clang --version | head -n1 | sed -E 's/.*version ([0-9]+).*/\1/'); \
	  echo "clang major: $$clang_major"; \
	  [ "$$clang_major" -ge 16 ] || { echo "ERROR: Clang 16+ required"; exit 1; }
	@echo "=== Checking Blood $(BLOOD_VER) ==="
	@if ! command -v $(BLOOD) >/dev/null 2>&1; then \
	  echo "Installing Blood $(BLOOD_VER) with SHA-256 verification into $(HOME)/.blood/bin..."; \
	  mkdir -p "$(HOME)/.blood/bin"; \
	  tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	  archive="blood-$(BLOOD_VER)-linux-x86_64.tar.gz"; \
	  base="https://github.com/anomalyco/blood/releases/download/v$(BLOOD_VER)"; \
	  curl -fsSL "$$base/$$archive" -o "$$tmp/$$archive"; \
	  curl -fsSL "$$base/SHA256SUMS.txt" -o "$$tmp/SHA256SUMS.txt"; \
	  (cd "$$tmp" && grep "  $$archive\$$" SHA256SUMS.txt > archive.sha256 && sha256sum -c archive.sha256); \
	  tar -xzf "$$tmp/$$archive" -C "$(HOME)/.blood/bin"; \
	fi
	@$(BLOOD) --version
	@if [ -f package.lock ]; then \
	  echo "=== Fetching locked Blood packages from package.lock ==="; \
	  $(BLOOD) pkg fetch; \
	fi
	@echo "=== Checking local ONNX SigLIP VLM scorer dependencies & pinned weights ==="
	@if ! $(PYTHON) -c "import onnxruntime, numpy, tokenizers" >/dev/null 2>&1; then \
	  echo "Installing Python ONNX VLM dependencies (onnxruntime, numpy, tokenizers)..."; \
	  $(PYTHON) -m pip install --quiet onnxruntime numpy tokenizers; \
	fi
	@$(PYTHON) scripts/vlm_onnx_backend.py --setup
	@echo "=== Checking optional media/shader tools ==="
	@for tool in $(BLOODSHOT) glslc ffmpeg ffprobe check-jsonschema; do \
	  if command -v $$tool >/dev/null 2>&1; then \
	    echo "  [OK] $$tool -> $$(command -v $$tool)"; \
	  else \
	    echo "  [MISSING] $$tool"; \
	  fi; \
	done

pkg-fetch:
	@if [ -f package.lock ]; then \
	  echo "=== Fetching locked Blood packages from package.lock ==="; \
	  $(BLOOD) pkg fetch; \
	fi

shot-gate-report: preflight-bins
	@for ep in videos/*/episode.json; do \
	  [ -f "$$ep" ] || continue; \
	  ep_dir=$$(dirname "$$ep"); \
	  BS_VLM_SCORER_BIN="$(BS_VLM_SCORER_BIN)" "$(QC_BIN_DIR)/bs_shot_qc" generate-report "$$ep_dir" --write --require-vlm; \
	done

build-release:
	@mkdir -p "$(BLOOD_DB)" "$(BLOODSHOT_CACHE_DIR)" target
	@entry="$${ENTRY:-bs.preflight.main}"; out="$${OUT:-target/bs_preflight}"; \
	  echo "=== Building $$entry -> $$out ($(BLOOD_BUILD_FLAGS), BLOOD_CPU=$(BLOOD_CPU), BLOOD_JOBS=$(BLOOD_JOBS)) ==="; \
	  if ! $(BLOOD) $(DB_FLAGS) build $(BLOOD_BUILD_FLAGS) "$$entry" -o "$$out"; then \
	    echo "WARN: --lto=$(BLOOD_BUILD_LTO) unsupported on host; falling back to --release --opt=$(BLOOD_BUILD_OPT)"; \
	    $(BLOOD) $(DB_FLAGS) build --release --opt=$(BLOOD_BUILD_OPT) "$$entry" -o "$$out"; \
	  fi

BLOOD_MANIFEST_SRCS := workspace.blood $(wildcard package.lock)
pkg_blood_srcs = $(filter-out %_tests.blood,$(wildcard $(addsuffix /*.blood,$(1)) $(addsuffix /*/*.blood,$(1)) $(addsuffix /*/*/*.blood,$(1))))

BS_PREFLIGHT_PKGS := \
	components/audio_qc_core components/cli_guard components/cli_runtime \
	components/editorial_core components/engine_bridge components/layout \
	components/motion components/params components/png components/rtl_qc \
	components/scene components/security components/timing components/tokens \
	components/typography components/visuals pipeline standards tools/preflight

BS_STANDARDS_QC_PKGS := \
	components/audio_qc_core components/cli_guard components/cli_runtime \
	components/editorial components/editorial_core components/layout \
	components/motion components/params components/png components/rtl_qc \
	components/scene components/security components/seo components/timing \
	components/tokens components/typography components/visuals standards \
	tools/standards_qc

BS_LOOKDEV_PKGS := \
	components/cli_guard components/cli_runtime components/editorial_core \
	components/engine_bridge components/layout components/motion \
	components/params components/png components/scene components/security \
	components/timing components/tokens components/typography \
	components/visuals tools/lookdev

BS_SHOT_QC_PKGS := \
	components/audio_qc_core components/cli_guard components/cli_runtime \
	components/editorial_core components/layout components/motion \
	components/params components/png components/rtl_qc components/scene \
	components/security components/timing components/tokens \
	components/typography components/visuals standards tools/shot_qc

BS_EXPORT_PKGS := \
	components/audio_qc_core components/cli_guard components/cli_runtime \
	components/export components/params components/png components/scene \
	components/security components/timing components/tokens standards

BS_AUDIO_MASTER_PKGS := \
	components/audio_master components/audio_qc_core \
	components/cli_runtime components/params components/png \
	components/scene components/security components/timing \
	components/tokens standards

BS_MEDIA_PKGS := \
	components/cli_runtime components/editorial_core components/media \
	components/png components/security components/tokens

BS_SEO_QC_PKGS := \
	components/cli_runtime components/editorial components/editorial_core \
	components/params components/png components/rtl_qc components/security \
	components/seo components/timing components/tokens tools/seo_qc

BS_BRAND_QC_PKGS := \
	components/cli_runtime components/editorial_core components/png \
	components/security components/tokens tools/brand_qc

BS_RETENTION_QA_PKGS := \
	components/cli_runtime components/editorial_core components/params \
	components/retention components/rtl_qc components/security components/timing \
	components/tokens tools/retention_qa

EP_BS_IRAQ_DIGITAL_GOVT_MAIN_PKGS := \
	components/cli_guard components/cli_runtime components/editorial \
	components/editorial_core components/engine_bridge components/layout \
	components/motion components/params components/png components/retention \
	components/rtl_qc components/scene components/security components/seo \
	components/timing components/tokens components/typography \
	components/visuals videos/iraq-digital-govt

MAKE_IS_PARALLEL := $(filter -j% --jobserver%,$(MAKEFLAGS))
ifeq ($(origin BLOOD_JOBS),command line)
BLOOD_BIN_JOBS := $(BLOOD_JOBS)
else ifeq ($(strip $(MAKE_IS_PARALLEL)),)
BLOOD_BIN_JOBS := $(BLOOD_JOBS)
else
BLOOD_BIN_JOBS := $(shell j=$(BLOOD_JOBS); if [ "$$j" -gt 2 ]; then echo $$(( (j + 1) / 2 )); else echo 1; fi)
endif

define _BUILD_QC_BIN_CMD
set -euo pipefail; \
tmp="$(2).tmp.$$$$"; \
err_log=$$(mktemp); \
trap 'rm -f "$$tmp" "$$err_log"' EXIT; \
run_blood_build() { \
  if ! BLOOD_JOBS="$(BLOOD_BIN_JOBS)" BLOOD_THREADS="$(BLOOD_BIN_JOBS)" $(BLOOD) $(DB_FLAGS) build $(BLOOD_BUILD_FLAGS) "$(1)" -o "$$tmp" 2>"$$err_log"; then \
    if grep -qiE 'lock|busy|sqlite|corrupt|contention' "$$err_log"; then \
      return 1; \
    fi; \
    echo "WARN: --lto=$(BLOOD_BUILD_LTO) unsupported on host; falling back to --release --opt=$(BLOOD_BUILD_OPT)" >&2; \
    BLOOD_JOBS="$(BLOOD_BIN_JOBS)" BLOOD_THREADS="$(BLOOD_BIN_JOBS)" $(BLOOD) $(DB_FLAGS) build --release --opt=$(BLOOD_BUILD_OPT) "$(1)" -o "$$tmp" 2>"$$err_log"; \
  fi; \
}; \
if ! run_blood_build; then \
  if command -v flock >/dev/null 2>&1 && grep -qiE 'lock|busy|sqlite|corrupt|contention' "$$err_log"; then \
    flock "$(BLOOD_DB)/.build.lock" bash -euo pipefail -c 'if ! BLOOD_JOBS="$$1" BLOOD_THREADS="$$1" "$$2" $$3 build $$4 "$$5" -o "$$6"; then BLOOD_JOBS="$$1" BLOOD_THREADS="$$1" "$$2" $$3 build --release --opt="$$7" "$$5" -o "$$6"; fi' _ "$(BLOOD_BIN_JOBS)" "$(BLOOD)" "$(DB_FLAGS)" "$(BLOOD_BUILD_FLAGS)" "$(1)" "$$tmp" "$(BLOOD_BUILD_OPT)"; \
  else \
    cat "$$err_log" >&2; \
    exit 1; \
  fi; \
elif [ -s "$$err_log" ]; then \
  cat "$$err_log" >&2; \
fi; \
mv -f "$$tmp" "$(2)"; \
touch "$(2)"
endef

define BUILD_QC_BIN
$(QC_BIN_DIR)/$(1): $(BLOOD_MANIFEST_SRCS) $(call pkg_blood_srcs,$($(3))) | $(BLOOD_DB) $(QC_BIN_DIR)
	@$$(call _BUILD_QC_BIN_CMD,$(2),$$@)
endef

CH01_PINNED_WAIVER_FLAGS := \
	--allow-waived videos/iraq-digital-govt/chapters/ch01_ishtar_reliefs_tex.blood:file_size_25kb \
	--allow-waived videos/iraq-digital-govt/chapters/ch01_ishtar_reliefs_tex.blood:line_count_450 \
	--allow-waived videos/iraq-digital-govt/chapters/ch01_overlays.blood:file_size_25kb \
	--allow-waived videos/iraq-digital-govt/chapters/ch01_props3d.blood:file_size_25kb \
	--allow-waived videos/iraq-digital-govt/chapters/ch01_render.blood:line_count_450 \
	--allow-waived videos/iraq-digital-govt/chapters/ch01_scene3d.blood:line_count_450 \
	--allow-waived videos/iraq-digital-govt/chapters/ch01_tests.blood:file_size_25kb \
	--allow-waived videos/iraq-digital-govt/chapters/ch01_tests.blood:line_count_450 \
	--allow-waived pipeline/pipeline_tests.blood:file_size_25kb \
	--allow-waived tools/seo_qc/thumbnail_checks.blood:line_count_450 \
	--allow-waived tools/standards_qc/svg_validator.blood:line_count_450 \
	--allow-waived scripts/vlm_scorer.py:line_count_450 \
	--allow-waived tests/test_vlm_scorer_core.py:line_count_450 \
	--allow-waived tests/test_vlm_scorer_security.py:line_count_450

PREFLIGHT_BIN_FILES := \
	$(QC_BIN_DIR)/bs_preflight \
	$(QC_BIN_DIR)/bs_standards_qc \
	$(QC_BIN_DIR)/bs_lookdev \
	$(QC_BIN_DIR)/bs_shot_qc \
	$(QC_BIN_DIR)/bs_export \
	$(QC_BIN_DIR)/bs_audio_master \
	$(QC_BIN_DIR)/bs_retention_qa
QC_BIN_FILES := \
	$(QC_BIN_DIR)/bs_media \
	$(QC_BIN_DIR)/bs_seo_qc \
	$(QC_BIN_DIR)/bs_brand_qc

EPISODE_BIN_FILES := \
	$(QC_BIN_DIR)/ep_bs_iraq_digital_govt_main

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
	@rm -f "$@"
	@if command -v check-jsonschema >/dev/null 2>&1; then \
	  check-jsonschema --schemafile standards/contract.schema.json standards/contract.v1.json; \
	elif [ -x /opt/pipx/bin/check-jsonschema ]; then \
	  /opt/pipx/bin/check-jsonschema --schemafile standards/contract.schema.json standards/contract.v1.json; \
	else \
	  echo "ERROR: check-jsonschema not found"; exit 1; \
	fi
	@touch "$@"

standards: preflight-bins $(CONTRACT_SCHEMA_STAMP)
	@mkdir -p "$(BLOOD_DB)"
	@"$(QC_BIN_DIR)/bs_preflight" standards-check .
	@for ep in videos/*/episode.json; do \
	  [ -f "$$ep" ] || continue; \
	  ep_dir=$$(dirname "$$ep"); \
	  "$(QC_BIN_DIR)/bs_preflight" standards-check . "$$ep_dir"; \
	done
	@"$(QC_BIN_DIR)/bs_standards_qc" check-contract .
	@"$(QC_BIN_DIR)/bs_export" validate-profile youtube_8k60
	@"$(QC_BIN_DIR)/bs_export" validate-profile facebook_1080p60
	@"$(QC_BIN_DIR)/bs_export" validate-profile mobile_preview_720p
	@"$(QC_BIN_DIR)/bs_export" validate-profile preview_360p15
	@"$(QC_BIN_DIR)/bs_audio_master" validate-spec
	@if [ "$${STRICT_ENV:-0}" = "1" ]; then \
	  "$(QC_BIN_DIR)/bs_preflight" check-env --strict; \
	else \
	  "$(QC_BIN_DIR)/bs_preflight" check-env --strict $(CH01_PINNED_WAIVER_FLAGS) --allow-legacy-waiver; \
	fi

py-check:
	@if command -v $(RUFF) >/dev/null 2>&1; then \
	  $(RUFF) check .; \
	elif [ -x /opt/pipx/bin/ruff ]; then \
	  /opt/pipx/bin/ruff check .; \
	else \
	  echo "ERROR: ruff not found"; exit 1; \
	fi

py-test:
	@if $(PYTHON) -m pytest --version >/dev/null 2>&1; then \
	  $(PYTHON) -m pytest -q; \
	elif command -v $(PYTEST) >/dev/null 2>&1; then \
	  py_site=$$($(PYTHON) -c 'import site; print(":".join(site.getsitepackages()))'); \
	  PYTHONPATH="$$py_site$${PYTHONPATH:+:$$PYTHONPATH}" $(PYTEST) -q; \
	elif [ -x /opt/pipx/bin/pytest ]; then \
	  py_site=$$($(PYTHON) -c 'import site; print(":".join(site.getsitepackages()))'); \
	  PYTHONPATH="$$py_site$${PYTHONPATH:+:$$PYTHONPATH}" /opt/pipx/bin/pytest -q; \
	else \
	  echo "ERROR: pytest not found"; exit 1; \
	fi

check: py-check
	@mkdir -p "$(BLOOD_DB)"
	@$(BLOOD) $(DB_FLAGS) check
	@set +e; \
	  lint_out=$$($(BLOOD) $(DB_FLAGS) lint 2>&1); \
	  lint_rc=$$?; \
	  set -e; \
	  if [ -n "$$lint_out" ]; then printf '%s\n' "$$lint_out"; fi; \
	  if [ "$$lint_rc" -ne 0 ]; then exit "$$lint_rc"; fi; \
	  if [ "$${STRICT_LINT:-0}" = "1" ]; then \
	    if printf '%s\n' "$$lint_out" | grep -q 'advice lint\['; then \
	      echo "ERROR: blood lint reported advisories (STRICT_LINT=1)" >&2; \
	      exit 1; \
	    fi; \
	  else \
	    unexpected_lint=$$(printf '%s\n' "$$lint_out" | grep 'advice lint\[' | grep -Ev '^videos/iraq-digital-govt/chapters/ch01_papers_html\.blood:151:1: advice lint\[swappable_str_params\] \(bs\.iraq_digital_govt\.build_paper_tex_doc\):' || true); \
	    if [ -n "$$unexpected_lint" ]; then \
	      echo "ERROR: blood lint reported advisories:" >&2; \
	      printf '%s\n' "$$unexpected_lint" >&2; \
	      exit 1; \
	    fi; \
	  fi

test: check py-test
	@$(BLOOD) $(DB_FLAGS) test

gate: standards check py-test
	@mkdir -p "$(BLOOD_DB)"
	@$(BLOOD) $(DB_FLAGS) test

install-hooks:
	@chmod +x .githooks/pre-push
	@git config core.hooksPath .githooks
	@echo "Configured git core.hooksPath=.githooks (pre-push runs make gate)"

glb-export: preflight-bins
	@mkdir -p target
	@"$(QC_BIN_DIR)/bs_preflight" glb-export "$${OUT_GLB:-target/studio_preflight.glb}" "$${SCENE_ID:-studio_preflight}"

geom-qa: preflight-bins
	@if [ -n "$${SCENE_ID:-}" ]; then \
	  "$(QC_BIN_DIR)/bs_preflight" geom-qa "$$SCENE_ID"; \
	fi
	@ep_found=0; \
	for ep in videos/*/episode.json; do \
	  [ -f "$$ep" ] || continue; \
	  ep_found=1; \
	  ep_dir=$$(dirname "$$ep"); \
	  ep_slug=$$(basename "$$ep_dir"); \
	  "$(QC_BIN_DIR)/bs_preflight" geom-qa "$$ep_slug" --chapter all; \
	done; \
	if [ "$$ep_found" = "0" ]; then \
	  echo "ERROR: no videos/*/episode.json found for geom-qa" >&2; \
	  exit 1; \
	fi

sheet: preflight-bins
	@if [ -z "$${STILLS_DIR:-}" ]; then \
	  echo "ERROR: STILLS_DIR is required (e.g. make sheet STILLS_DIR=target/smoke-stills OUT_SHEET=target/sheet.png)" >&2; \
	  exit 2; \
	fi
	@if [ "$${STRICT_MEDIA:-0}" = "1" ] && ! command -v "$(BLOODSHOT)" >/dev/null 2>&1; then \
	  echo "ERROR: bloodshot binary not found in PATH (STRICT_MEDIA=1)" >&2; \
	  exit 1; \
	fi
	@"$(QC_BIN_DIR)/bs_preflight" sheet "$$STILLS_DIR" "$${OUT_SHEET:-$$STILLS_DIR/sheet.png}"

flash-limit: preflight-bins
	@if [ "$${STRICT_MEDIA:-0}" = "1" ] && ! command -v "$(BLOODSHOT)" >/dev/null 2>&1; then \
	  echo "ERROR: bloodshot binary not found in PATH (STRICT_MEDIA=1)" >&2; \
	  exit 1; \
	fi
	@if [ -n "$${IN_DIR:-}" ] || [ -n "$${OUT_DIR:-}" ]; then \
	  if [ -z "$${IN_DIR:-}" ] || [ -z "$${OUT_DIR:-}" ]; then \
	    echo "ERROR: both IN_DIR and OUT_DIR are required for frame-filtering flash-limit" >&2; \
	    exit 2; \
	  fi; \
	  "$(QC_BIN_DIR)/bs_preflight" flash-limit "$$IN_DIR" "$$OUT_DIR"; \
	elif [ -n "$${MEDIA:-}" ]; then \
	  "$(QC_BIN_DIR)/bs_preflight" flash-limit --check "$$MEDIA"; \
	else \
	  echo "ERROR: set MEDIA=<path> for flash-limit QA check or IN_DIR=<dir> OUT_DIR=<dir> for flash-limit filter" >&2; \
	  exit 2; \
	fi

preflight: standards test geom-qa
	@"$(QC_BIN_DIR)/bs_lookdev" preflight --at "$(PREVIEW_STILLS)"
	@for ep in videos/*/episode.json; do \
	  [ -f "$$ep" ] || continue; \
	  ep_dir=$$(dirname "$$ep"); \
	  if [ -f "$$ep_dir/package.blood" ]; then \
	    ep_entry=$$(sed -n 's/^[[:space:]]*entry:[[:space:]]*"\([^"]*\)".*/\1/p' "$$ep_dir/package.blood" | head -n1); \
	    if [ -n "$$ep_entry" ]; then \
	      ep_bin="$(QC_BIN_DIR)/ep_$$(printf '%s' "$$ep_entry" | tr '.-' '__')"; \
	      ( \
	        set -euo pipefail; \
	        live_lint=$$(mktemp); \
	        live_layout=$$(mktemp); \
	        live_timeline=$$(mktemp); \
	        live_qa_glb=$$(mktemp); \
	        live_beat_grid=$$(mktemp); \
	        trap 'rm -f "$$live_lint" "$$live_layout" "$$live_timeline" "$$live_qa_glb" "$$live_beat_grid"' EXIT; \
	        "$$ep_bin" --lint --json >"$$live_lint"; \
	        "$$ep_bin" --dump-all-layouts f0 >"$$live_layout"; \
	        "$$ep_bin" --dump-retention-timeline >"$$live_timeline"; \
	        "$$ep_bin" --params --json >/dev/null; \
	        if ! "$$ep_bin" qa-glb >"$$live_qa_glb"; then \
	          cat "$$live_qa_glb" >&2; \
	          exit 1; \
	        fi; \
	        echo "CLEAN: $$ep_entry qa-glb passed"; \
	        ep_usage=$$("$$ep_bin" 2>&1 || true); \
	        case "$$ep_usage" in \
	          *--dump-beat-grid-manifest*) \
	            "$$ep_bin" --dump-beat-grid-manifest >"$$live_beat_grid"; \
	            if [ ! -s "$$live_beat_grid" ]; then \
	              echo "ERROR: empty live beat-grid manifest capture file: $$live_beat_grid" >&2; \
	              exit 1; \
	            fi; \
	            "$(QC_BIN_DIR)/bs_audio_master" beat-grid --manifest "$$live_beat_grid" >/dev/null; \
	            echo "CLEAN: $$ep_entry beat-grid passed"; \
	            ;; \
	        esac; \
	        for live_f in "$$live_lint" "$$live_layout" "$$live_timeline"; do \
	          if [ ! -s "$$live_f" ]; then \
	            echo "ERROR: empty live retention QA capture file: $$live_f" >&2; \
	            exit 1; \
	          fi; \
	        done; \
	        "$(QC_BIN_DIR)/bs_retention_qa" audit --episode "$$ep_dir" --live-lint "$$live_lint" --live-layout "$$live_layout" --live-timeline "$$live_timeline"; \
	      ); \
	    fi; \
	  fi; \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-episode-pngs "$$ep_dir"; \
	  "$(QC_BIN_DIR)/bs_shot_qc" episode-live "$$ep_dir" --strict-cicp; \
	done
	@ocr_flags=(); \
	  if [ "$${ALLOW_INCOMPLETE_SANDBOX:-0}" = "1" ]; then \
	    echo "NON-RELEASE SANDBOX BYPASS [ALLOW_INCOMPLETE_SANDBOX=1]: allowing incomplete OCR/Bloodshot checks in preflight (NOT valid for release)" >&2; \
	    ocr_flags+=(--allow-incomplete-sandbox); \
	  else \
	    ocr_flags+=(--require-ocr); \
	  fi; \
	  "$(QC_BIN_DIR)/bs_shot_qc" audit-workspace . --qc-bin-dir "$(QC_BIN_DIR)" "$${ocr_flags[@]}"
	@sandbox_flags=(); \
	  if [ "$${ALLOW_INCOMPLETE_SANDBOX:-0}" = "1" ]; then \
	    sandbox_flags+=(--allow-incomplete-sandbox); \
	  fi; \
	  if [ -n "$${FILM:-}" ]; then \
	    "$(QC_BIN_DIR)/bs_preflight" preflight "$$FILM" "$${AT_FRAME:-f0}" "$(PREVIEW_FROM)" "$(PREVIEW_TO)" $${sandbox_flags[@]+"$${sandbox_flags[@]}"}; \
	  else \
	    for ep in videos/*/episode.json; do \
	      [ -f "$$ep" ] || continue; \
	      ep_dir=$$(dirname "$$ep"); \
	      if [ -f "$$ep_dir/package.blood" ]; then \
	        ep_entry=$$(sed -n 's/^[[:space:]]*entry:[[:space:]]*"\([^"]*\)".*/\1/p' "$$ep_dir/package.blood" | head -n1); \
	        if [ -n "$$ep_entry" ]; then \
	          ep_bin="$(QC_BIN_DIR)/ep_$$(printf '%s' "$$ep_entry" | tr '.-' '__')"; \
	          "$(QC_BIN_DIR)/bs_preflight" preflight "$$ep_bin" "$${AT_FRAME:-f0}" "$(PREVIEW_FROM)" "$(PREVIEW_TO)" $${sandbox_flags[@]+"$${sandbox_flags[@]}"}; \
	        fi; \
	      fi; \
	    done; \
	  fi

# Fast smoke check: crisp 1280x720 HD targeted stills only (never renders full-length video or final deliverables).
smoke: standards test
	@mkdir -p "$(BLOODSHOT_CACHE_DIR)"
	@if [ -n "$${FILM_BIN:-}" ]; then \
	  BLOODSHOT_TRACE="$(BLOODSHOT_TRACE)" BLOODSHOT_SPP="$(BLOODSHOT_SPP)" \
	  "$(QC_BIN_DIR)/bs_preflight" smoke "$$FILM_BIN" "$${OUT_DIR:-target/smoke-stills}" \
	    --size "$(PREVIEW_SIZE)" --scale "$(PREVIEW_SCALE)" --at "$(PREVIEW_STILLS)" $(TARGETED_EXTRA_FLAGS); \
	fi

# Targeted shot/range preview clip: 640x360@15fps over --from/--to (default f0..f60), optional --crop/--pick.
preview: standards test
	@mkdir -p "$(BLOODSHOT_CACHE_DIR)"
	@if [ -n "$${FILM_BIN:-}" ]; then \
	  BLOODSHOT_TRACE="$(BLOODSHOT_TRACE)" BLOODSHOT_SPP="$(BLOODSHOT_SPP)" \
	  "$(QC_BIN_DIR)/bs_preflight" preview "$$FILM_BIN" "$${OUT_MP4:-target/preview.mp4}" \
	    --size "$(PREVIEW_VIDEO_SIZE)" --fps "$(PREVIEW_VIDEO_FPS)" --scale "$(PREVIEW_SCALE)" --from "$(PREVIEW_FROM)" --to "$(PREVIEW_TO)" $(TARGETED_EXTRA_FLAGS); \
	fi

# Native bloodshot project preview (1280x720 HD stills with --at/--crop/--set, no headless Chrome).
project-preview: standards test
	@mkdir -p "$(BLOODSHOT_CACHE_DIR)"
	@if [ -n "$${PROJECT:-}" ]; then \
	  BLOODSHOT_TRACE="$(BLOODSHOT_TRACE)" BLOODSHOT_SPP="$(BLOODSHOT_SPP)" \
	  "$(QC_BIN_DIR)/bs_preflight" project-preview "$$PROJECT" "$${OUT_DIR:-target/project-preview}" \
	    --at "$(PREVIEW_STILLS)" $(TARGETED_EXTRA_FLAGS); \
	fi

# Targeted stills tuning: crisp 1280x720 HD over --at frames with optional --crop, --pick, --params-json, and --set.
tune: standards test
	@mkdir -p "$(BLOODSHOT_CACHE_DIR)"
	@if [ -n "$${FILM_BIN:-}" ]; then \
	  BLOODSHOT_TRACE="$(BLOODSHOT_TRACE)" BLOODSHOT_SPP="$(BLOODSHOT_SPP)" \
	  "$(QC_BIN_DIR)/bs_preflight" tune "$$FILM_BIN" "$${OUT_DIR:-target/tune-stills}" \
	    --size "$(PREVIEW_SIZE)" --scale "$(PREVIEW_SCALE)" --at "$(PREVIEW_STILLS)" $(TARGETED_EXTRA_FLAGS); \
	fi

qc: qc-bins preflight
	@for ep in videos/*/episode.json; do \
	  [ -f "$$ep" ] || continue; \
	  ep_dir=$$(dirname "$$ep"); \
	  ( \
	    set -euo pipefail; \
	    digests_file=$$(mktemp); \
	    trap 'rm -f "$$digests_file"' EXIT; \
	    has_ep_mp4=0; \
	    if find "$$ep_dir/clips" "$$ep_dir/exports" -maxdepth 1 -type f -iname '*.mp4' 2>/dev/null | grep -q .; then \
	      has_ep_mp4=1; \
	    fi; \
	    lookdev_flags=(); \
	    mp4_qc_flags=(); \
	    sandbox_flags=(); \
	    if [ "$${ALLOW_INCOMPLETE_SANDBOX:-0}" = "1" ]; then \
	      echo "NON-RELEASE SANDBOX BYPASS [ALLOW_INCOMPLETE_SANDBOX=1]: allowing incomplete Bloodshot/OCR checks in qc for $$ep_dir (NOT valid for release)" >&2; \
	      lookdev_flags+=(--allow-incomplete-sandbox); \
	      sandbox_flags+=(--allow-incomplete-sandbox); \
	    else \
	      lookdev_flags+=(--require-bloodshot-cli); \
	    fi; \
	    if [ "$${STRICT_MEDIA:-0}" != "1" ] && [ "$$has_ep_mp4" = "0" ]; then \
	      lookdev_flags+=(--allow-stills-only); \
	      mp4_qc_flags+=(--allow-empty); \
	    fi; \
	    "$(QC_BIN_DIR)/bs_lookdev" gate --at "$(PREVIEW_STILLS)" --episode "$$ep_dir" $${lookdev_flags[@]+"$${lookdev_flags[@]}"}; \
	    BS_VLM_SCORER_BIN="$(BS_VLM_SCORER_BIN)" "$(QC_BIN_DIR)/bs_shot_qc" episode-gate --episode "$$ep_dir" --repo-root . --qc-bin-dir "$(QC_BIN_DIR)" $${sandbox_flags[@]+"$${sandbox_flags[@]}"}; \
	    "$(QC_BIN_DIR)/bs_standards_qc" gate --episode "$$ep_dir" --repo . $${sandbox_flags[@]+"$${sandbox_flags[@]}"}; \
	    "$(QC_BIN_DIR)/bs_shot_qc" editorial "$$ep_dir/metadata_seo.md"; \
	    for req_manifest in asset_manifest.json media_manifest.json media_themes.json; do \
	      if [ ! -f "$$ep_dir/$$req_manifest" ]; then \
	        echo "ERROR: missing required episode manifest: $$ep_dir/$$req_manifest" >&2; \
	        exit 1; \
	      fi; \
	    done; \
	    "$(QC_BIN_DIR)/bs_media" verify-episode-bundle "$$ep_dir" --repo-root . --plates-dir assets/plates --strict-allowlist --write-plate-digests "$$digests_file" --json; \
	    "$(QC_BIN_DIR)/bs_media" verify-provenance . "$$ep_dir/asset_manifest.json"; \
	    manifest_sha=$$(sha256sum "$$ep_dir/asset_manifest.json" | awk '{print $$1}'); \
	    "$(QC_BIN_DIR)/bs_media" verify-render-guard "$$ep_dir/shot_gate_report.json" "$$manifest_sha"; \
	    BS_VLM_SCORER_BIN="$(BS_VLM_SCORER_BIN)" "$(QC_BIN_DIR)/bs_shot_qc" verify-manifest "$$ep_dir" --repo-root . --require-vlm --plate-digests "$$digests_file"; \
	    "$(QC_BIN_DIR)/bs_media" validate-themes "$$ep_dir/media_themes.json"; \
	    "$(QC_BIN_DIR)/bs_standards_qc" check-episode-mp4s "$$ep_dir" $${mp4_qc_flags[@]+"$${mp4_qc_flags[@]}"}; \
	    "$(QC_BIN_DIR)/bs_standards_qc" check-captions "$$ep_dir/captions"; \
	    "$(QC_BIN_DIR)/bs_standards_qc" check-audio-qa "$$ep_dir/audio_qa.json"; \
	  ); \
	done
	@"$(QC_BIN_DIR)/bs_standards_qc" check-svg assets/brand
	@"$(QC_BIN_DIR)/bs_standards_qc" check-svg assets/icons
	@if [ -d assets/products ]; then \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-svg assets/products; \
	fi
	@for jpg in assets/products/*.jpg assets/products/*.jpeg assets/emblems/*.jpg assets/emblems/*.jpeg videos/*/exports/*.jpg videos/*/exports/*.jpeg; do \
	  [ -f "$$jpg" ] || continue; \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-jpeg "$$jpg"; \
	done
	@if [ -n "$${QC_BUNDLE_JSON:-}" ]; then \
	  "$(QC_BIN_DIR)/bs_standards_qc" gate "$$QC_BUNDLE_JSON" --repo .; \
	fi
	@if [ -n "$${VIDEO_PROBE_JSON:-}" ]; then \
	  if [ -z "$${VIDEO_PROBE_MP4:-}" ]; then \
	    echo "ERROR [VIDEO_PROBE_MP4]: video QC hook requires VIDEO_PROBE_MP4 when VIDEO_PROBE_JSON is set" >&2; \
	    exit 2; \
	  fi; \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-video-probe "$${VIDEO_PROBE_PLATFORM:-youtube}" "$$VIDEO_PROBE_JSON" --mp4 "$$VIDEO_PROBE_MP4"; \
	fi
	@if [ -n "$${AUDIO_PROBE_JSON:-}" ] || [ -n "$${AUDIO_LOUDNESS_JSON:-}" ] || [ -n "$${AUDIO_TELEMETRY_JSON:-}" ] || [ -n "$${AUDIO_DIALOGUE_EBUR128:-}" ] || [ -n "$${AUDIO_BG_EBUR128:-}" ]; then \
	  audio_platform="$${AUDIO_PROBE_PLATFORM:-youtube}"; \
	  audio_std="$${AUDIO_STANDARD:-}"; \
	  audio_ebu="$${AUDIO_EBU_R128:-}"; \
	  audio_resamp="$${AUDIO_RESAMPLER:-}"; \
	  audio_prec="$${AUDIO_RESAMPLER_PRECISION:-}"; \
	  audio_pre_tp="$${AUDIO_PRE_AAC_TP:-}"; \
	  audio_sep="$${AUDIO_SPEECH_SEP:-}"; \
	  audio_target_br="$${AUDIO_TARGET_BITRATE_KBPS:-}"; \
	  if [ -n "$${AUDIO_TELEMETRY_JSON:-}" ]; then \
	    if [ ! -f "$$AUDIO_TELEMETRY_JSON" ]; then \
	      echo "ERROR [AUDIO_TELEMETRY_MISSING]: AUDIO_TELEMETRY_JSON not found: $$AUDIO_TELEMETRY_JSON" >&2; \
	      exit 2; \
	    fi; \
	    telem_line=$$($(PYTHON) scripts/parse_audio_telemetry.py "$$AUDIO_TELEMETRY_JSON" "$$audio_platform"); \
	    IFS=$$'\t' read -r t_std t_ebu t_resamp t_prec t_pre_tp t_sep t_target_br <<< "$$telem_line"; \
	    audio_std="$${audio_std:-$$t_std}"; \
	    audio_ebu="$${audio_ebu:-$$t_ebu}"; \
	    audio_resamp="$${audio_resamp:-$$t_resamp}"; \
	    audio_prec="$${audio_prec:-$$t_prec}"; \
	    audio_pre_tp="$${audio_pre_tp:-$$t_pre_tp}"; \
	    if [ -z "$$audio_target_br" ] && [ -n "$$t_target_br" ] && [ "$$t_target_br" != "-" ]; then \
	      audio_target_br="$$t_target_br"; \
	    fi; \
	    if [ -z "$${AUDIO_DIALOGUE_EBUR128:-}" ] && [ -z "$${AUDIO_BG_EBUR128:-}" ]; then \
	      audio_sep="$${audio_sep:-$$t_sep}"; \
	    fi; \
	  fi; \
	  if [ -z "$${AUDIO_PROBE_JSON:-}" ] || [ -z "$${AUDIO_LOUDNESS_JSON:-}" ] || [ -z "$$audio_pre_tp" ] || [ -z "$$audio_std" ] || [ -z "$$audio_ebu" ] || [ -z "$$audio_resamp" ] || [ -z "$$audio_prec" ]; then \
	    echo "ERROR [AUDIO_PROVENANCE]: audio QC hook requires AUDIO_PROBE_JSON, AUDIO_LOUDNESS_JSON, and measured provenance via AUDIO_TELEMETRY_JSON or explicit AUDIO_PRE_AAC_TP, AUDIO_STANDARD, AUDIO_EBU_R128, AUDIO_RESAMPLER, AUDIO_RESAMPLER_PRECISION (no hardcoded defaults)" >&2; \
	    exit 2; \
	  fi; \
	  if [ -z "$${AUDIO_STEM_WAV:-}" ]; then \
	    echo "ERROR [AUDIO_STEM_WAV]: audio QC hook requires AUDIO_STEM_WAV" >&2; \
	    exit 2; \
	  fi; \
	  sep_flags=(); \
	  if [ -n "$${AUDIO_DIALOGUE_EBUR128:-}" ] || [ -n "$${AUDIO_BG_EBUR128:-}" ]; then \
	    if [ -n "$$audio_sep" ]; then \
	      echo "ERROR [ARGS_CONFLICT_SEP]: AUDIO_SPEECH_SEP cannot be combined with AUDIO_DIALOGUE_EBUR128 or AUDIO_BG_EBUR128" >&2; \
	      exit 2; \
	    fi; \
	    if [ -z "$${AUDIO_DIALOGUE_EBUR128:-}" ] || [ -z "$${AUDIO_BG_EBUR128:-}" ]; then \
	      echo "ERROR [ARGS_PARTIAL_EBUR128]: AUDIO_DIALOGUE_EBUR128 and AUDIO_BG_EBUR128 must both be set" >&2; \
	      exit 2; \
	    fi; \
	    sep_flags+=(--dialogue-ebur128 "$$AUDIO_DIALOGUE_EBUR128" --bg-ebur128 "$$AUDIO_BG_EBUR128"); \
	  elif [ -n "$$audio_sep" ]; then \
	    sep_flags+=(--speech-sep "$$audio_sep"); \
	  else \
	    echo "ERROR [AUDIO_SEP]: audio QC hook requires either AUDIO_DIALOGUE_EBUR128 + AUDIO_BG_EBUR128 or AUDIO_SPEECH_SEP / AUDIO_TELEMETRY_JSON" >&2; \
	    exit 2; \
	  fi; \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-audio-probe "$$audio_platform" --ffprobe "$$AUDIO_PROBE_JSON" --loudness "$$AUDIO_LOUDNESS_JSON" "$${sep_flags[@]}" --pre-aac-tp "$$audio_pre_tp" --standard "$$audio_std" --ebu-r128 "$$audio_ebu" --resampler "$$audio_resamp" --resampler-precision "$$audio_prec" $${audio_target_br:+--target-bitrate-kbps "$$audio_target_br"} $${AUDIO_LOUDNESS_MODE:+--loudness-mode "$$AUDIO_LOUDNESS_MODE"} --stem-wav "$$AUDIO_STEM_WAV"; \
	fi
	@if [ -n "$${PERCEPTUAL_JSON:-}" ] || [ -n "$${VMAF_JSON:-}" ] || [ -n "$${XPSNR_LOG:-}" ] || [ -n "$${SSIMULACRA2_OUT:-}" ] || [ -n "$${OCR_LEGIBILITY:-}" ]; then \
	  if [ -n "$${PERCEPTUAL_JSON:-}" ]; then \
	    if [ -n "$${VMAF_JSON:-}" ] || [ -n "$${XPSNR_LOG:-}" ] || [ -n "$${SSIMULACRA2_OUT:-}" ] || [ -n "$${OCR_LEGIBILITY:-}" ]; then \
	      echo "ERROR [PERCEPTUAL_CONFLICT]: PERCEPTUAL_JSON cannot be combined with VMAF_JSON/XPSNR_LOG/SSIMULACRA2_OUT/OCR_LEGIBILITY" >&2; \
	      exit 2; \
	    fi; \
	    "$(QC_BIN_DIR)/bs_standards_qc" check-perceptual "$$PERCEPTUAL_JSON"; \
	  elif [ -n "$${VMAF_JSON:-}" ] && [ -n "$${XPSNR_LOG:-}" ] && [ -n "$${SSIMULACRA2_OUT:-}" ] && [ -n "$${OCR_LEGIBILITY:-}" ]; then \
	    "$(QC_BIN_DIR)/bs_standards_qc" check-perceptual --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG" --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY"; \
	  elif { [ -n "$${VMAF_JSON:-}" ] || [ -n "$${XPSNR_LOG:-}" ]; } && [ -z "$${SSIMULACRA2_OUT:-}" ] && [ -z "$${OCR_LEGIBILITY:-}" ]; then \
	    if [ -z "$${VMAF_JSON:-}" ] || [ -z "$${XPSNR_LOG:-}" ]; then \
	      echo "ERROR [PERCEPTUAL_VIDEO_ARGS]: VMAF_JSON and XPSNR_LOG must both be set for video-only perceptual QC" >&2; \
	      exit 2; \
	    fi; \
	    "$(QC_BIN_DIR)/bs_standards_qc" check-perceptual --video-only --vmaf-json "$$VMAF_JSON" --xpsnr-log "$$XPSNR_LOG"; \
	  elif { [ -n "$${SSIMULACRA2_OUT:-}" ] || [ -n "$${OCR_LEGIBILITY:-}" ]; } && [ -z "$${VMAF_JSON:-}" ] && [ -z "$${XPSNR_LOG:-}" ]; then \
	    if [ -z "$${SSIMULACRA2_OUT:-}" ] || [ -z "$${OCR_LEGIBILITY:-}" ]; then \
	      echo "ERROR [PERCEPTUAL_STILLS_ARGS]: SSIMULACRA2_OUT and OCR_LEGIBILITY must both be set for stills-only perceptual QC" >&2; \
	      exit 2; \
	    fi; \
	    "$(QC_BIN_DIR)/bs_standards_qc" check-perceptual --stills-only --ssimulacra2-out "$$SSIMULACRA2_OUT" --ocr-legibility "$$OCR_LEGIBILITY"; \
	  else \
	    echo "ERROR [PERCEPTUAL_ARGS]: provide all four perceptual vars (VMAF_JSON, XPSNR_LOG, SSIMULACRA2_OUT, OCR_LEGIBILITY), or video-only (VMAF_JSON + XPSNR_LOG), or stills-only (SSIMULACRA2_OUT + OCR_LEGIBILITY)" >&2; \
	    exit 2; \
	  fi; \
	fi
	@"$(QC_BIN_DIR)/bs_brand_qc" audit assets/brand
	@"$(QC_BIN_DIR)/bs_retention_qa" selftest
	@"$(QC_BIN_DIR)/bs_retention_qa" audit-all --repo-root . --cadence-only
	@"$(QC_BIN_DIR)/bs_seo_qc" validate --all --repo-root .
	@if [ -n "$${MEDIA:-}" ]; then \
	  "$(QC_BIN_DIR)/bs_preflight" qa "$$MEDIA" --audio --strict-peak; \
	else \
	  for ep in videos/*/episode.json; do \
	    [ -f "$$ep" ] || continue; \
	    ep_dir=$$(dirname "$$ep"); \
	    ep_media=$$(find "$$ep_dir/exports" "$$ep_dir/clips" -maxdepth 1 -type f -iname '*.mp4' 2>/dev/null | sort | head -n1 || true); \
	    if [ -n "$$ep_media" ]; then \
	      if command -v "$(BLOODSHOT)" >/dev/null 2>&1; then \
	        "$(QC_BIN_DIR)/bs_preflight" qa "$$ep_media" --audio --strict-peak; \
	      elif [ "$${ALLOW_INCOMPLETE_SANDBOX:-0}" = "1" ]; then \
	        echo "NON-RELEASE SANDBOX BYPASS [ALLOW_INCOMPLETE_SANDBOX=1]: skipping bs_preflight qa on $$ep_media because $(BLOODSHOT) is unavailable (NOT valid for release)" >&2; \
	      else \
	        echo "ERROR: $(BLOODSHOT) binary not found in PATH for bs_preflight qa on $$ep_media (install bloodshot or set ALLOW_INCOMPLETE_SANDBOX=1 for non-release sandbox runs)" >&2; \
	        exit 1; \
	      fi; \
	    fi; \
	  done; \
	fi

cache-prune:
	@mkdir -p "$(BLOOD_DB)"
	@if [ "$${DRY_RUN:-0}" = "1" ]; then \
	  $(BLOOD) --db "$(BLOOD_DB)" cache prune --max-gb $(MAX_GB) --dry-run; \
	else \
	  $(BLOOD) --db "$(BLOOD_DB)" cache prune --max-gb $(MAX_GB); \
	fi

bench:
	@mkdir -p "$(BLOOD_DB)"
	@$(BLOOD) $(DB_FLAGS) --self-profile check
	@$(BLOOD) $(DB_FLAGS) bench

profile:
	@mkdir -p "$(BLOOD_DB)"
	@BLOODSHOT_GPU_INFO=1 $(BLOOD) $(DB_FLAGS) --self-profile test
	@if [ -n "$${ENTRY:-}" ]; then \
	  BLOODSHOT_GPU_INFO=1 $(BLOOD) $(DB_FLAGS) profile "$$ENTRY"; \
	fi
