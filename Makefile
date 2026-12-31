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

.PHONY: help setup pkg-fetch shot-gate-report build-release preflight-bins qc-bins standards py-check py-test check test preflight smoke preview project-preview tune qc cache-prune bench profile

help:
	@echo "Local quality gate targets for mustafa-phd/bs:"
	@echo "  make setup             Verify Clang 16+, Blood $(BLOOD_VER) (SHA-256), fetch locked packages from package.lock, check Bloodshot/glslc/ffmpeg"
	@echo "  make pkg-fetch         Fetch locked Blood dependencies from package.lock (without --db)"
	@echo "  make shot-gate-report  Regenerate videos/*/shot_gate_report.json from on-disk clips"
	@echo "  make build-release     Build native renderer binary with $(BLOOD_BUILD_FLAGS) (BLOOD_CPU=$(BLOOD_CPU), BLOOD_JOBS=$(BLOOD_JOBS))"
	@echo "  make standards      Validate standards/contract.v1.json schema, standards-check, and standards_qc contract"
	@echo "  make check          Run blood check and blood lint across the unified workspace using BLOOD_DB"
	@echo "  make test           Run make check and blood test across the unified workspace using BLOOD_DB"
	@echo "  make preflight      Run standards, test, workspace guardrails, lookdev CPU preflight, and optional FILM preflight ($(PREVIEW_FROM)..$(PREVIEW_TO))"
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

BLOOD_CORE_SRCS := $(shell find components standards tools -name '*.blood' 2>/dev/null) workspace.blood $(wildcard package.lock)
PREFLIGHT_BIN_FILES := \
	$(QC_BIN_DIR)/bs_preflight \
	$(QC_BIN_DIR)/bs_standards_qc \
	$(QC_BIN_DIR)/bs_lookdev \
	$(QC_BIN_DIR)/bs_shot_qc \
	$(QC_BIN_DIR)/bs_export \
	$(QC_BIN_DIR)/bs_audio_master
QC_BIN_FILES := \
	$(QC_BIN_DIR)/bs_media \
	$(QC_BIN_DIR)/bs_seo_qc \
	$(QC_BIN_DIR)/bs_brand_qc \
	$(QC_BIN_DIR)/bs_retention_qa

$(QC_BIN_DIR)/bs_preflight: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.preflight.main -o "$@"

$(QC_BIN_DIR)/bs_standards_qc: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.standards_qc.main -o "$@"

$(QC_BIN_DIR)/bs_lookdev: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.lookdev.main -o "$@"

$(QC_BIN_DIR)/bs_shot_qc: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.shot_qc.main -o "$@"

$(QC_BIN_DIR)/bs_export: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.export.main -o "$@"

$(QC_BIN_DIR)/bs_audio_master: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.audio_master.main -o "$@"

$(QC_BIN_DIR)/bs_media: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.media.main -o "$@"

$(QC_BIN_DIR)/bs_seo_qc: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.seo_qc.main -o "$@"

$(QC_BIN_DIR)/bs_brand_qc: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.brand_qc.main -o "$@"

$(QC_BIN_DIR)/bs_retention_qa: $(BLOOD_CORE_SRCS)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@$(BLOOD) $(DB_FLAGS) build --release bs.retention_qa.main -o "$@"

preflight-bins: $(PREFLIGHT_BIN_FILES)
	@mkdir -p "$(BLOOD_DB)" "$(QC_BIN_DIR)"
	@for pkg in videos/*/package.blood; do \
	  [ -f "$$pkg" ] || continue; \
	  ep_dir=$$(dirname "$$pkg"); \
	  ep_entry=$$(sed -n 's/^[[:space:]]*entry:[[:space:]]*"\([^"]*\)".*/\1/p' "$$pkg" | head -n1); \
	  if [ -n "$$ep_entry" ]; then \
	    ep_bin="$(QC_BIN_DIR)/ep_$$(printf '%s' "$$ep_entry" | tr '.-' '__')"; \
	    if [ ! -f "$$ep_bin" ] || [ -n "$$(find "$$ep_dir" -name '*.blood' -newer "$$ep_bin" 2>/dev/null)" ]; then \
	      $(BLOOD) $(DB_FLAGS) build --release "$$ep_entry" -o "$$ep_bin"; \
	    fi; \
	  fi; \
	done

qc-bins: preflight-bins $(QC_BIN_FILES)

standards: preflight-bins
	@mkdir -p "$(BLOOD_DB)"
	@if command -v check-jsonschema >/dev/null 2>&1; then \
	  check-jsonschema --schemafile standards/contract.schema.json standards/contract.v1.json; \
	elif [ -x /opt/pipx/bin/check-jsonschema ]; then \
	  /opt/pipx/bin/check-jsonschema --schemafile standards/contract.schema.json standards/contract.v1.json; \
	else \
	  echo "ERROR: check-jsonschema not found"; exit 1; \
	fi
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
	  "$(QC_BIN_DIR)/bs_preflight" check-env --strict --allow-waived-dir videos/iraq-digital-govt/ --allow-legacy-waiver; \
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
	    unexpected_lint=$$(printf '%s\n' "$$lint_out" | grep 'advice lint\[' | grep -Ev '^videos/iraq-digital-govt/' || true); \
	    if [ -n "$$unexpected_lint" ]; then \
	      echo "ERROR: blood lint reported advisories:" >&2; \
	      printf '%s\n' "$$unexpected_lint" >&2; \
	      exit 1; \
	    fi; \
	  fi

test: check py-test
	@$(BLOOD) $(DB_FLAGS) test

preflight: standards test
	@"$(QC_BIN_DIR)/bs_lookdev" preflight --at "$(PREVIEW_STILLS)"
	@for ep in videos/*/episode.json; do \
	  [ -f "$$ep" ] || continue; \
	  ep_dir=$$(dirname "$$ep"); \
	  if [ -f "$$ep_dir/package.blood" ]; then \
	    ep_entry=$$(sed -n 's/^[[:space:]]*entry:[[:space:]]*"\([^"]*\)".*/\1/p' "$$ep_dir/package.blood" | head -n1); \
	    if [ -n "$$ep_entry" ]; then \
	      ep_bin="$(QC_BIN_DIR)/ep_$$(printf '%s' "$$ep_entry" | tr '.-' '__')"; \
	      "$$ep_bin" --lint --json; \
	      "$$ep_bin" --dump-layout f0 --json >/dev/null; \
	      "$$ep_bin" --params --json >/dev/null; \
	    fi; \
	  fi; \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-episode-pngs "$$ep_dir"; \
	  "$(QC_BIN_DIR)/bs_shot_qc" episode-live "$$ep_dir" --strict-cicp; \
	done
	@ocr_flags=(); \
	  if [ "$${STRICT_MEDIA:-0}" = "1" ] || command -v tesseract >/dev/null 2>&1; then \
	    ocr_flags+=(--require-ocr); \
	  fi; \
	  "$(QC_BIN_DIR)/bs_shot_qc" audit-workspace . "$${ocr_flags[@]}"
	@if [ -n "$${FILM:-}" ]; then \
	  "$(QC_BIN_DIR)/bs_preflight" preflight "$$FILM" "$${AT_FRAME:-f0}" "$(PREVIEW_FROM)" "$(PREVIEW_TO)"; \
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
	    digests_file=$$(mktemp); \
	    trap 'rm -f "$$digests_file"' EXIT; \
	    lookdev_flags=(); \
	    if [ "$${STRICT_MEDIA:-0}" = "1" ]; then \
	      lookdev_flags+=(--require-bloodshot-cli); \
	    fi; \
	    "$(QC_BIN_DIR)/bs_lookdev" gate --at "$(PREVIEW_STILLS)" --episode "$$ep_dir" "$${lookdev_flags[@]}"; \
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
	    "$(QC_BIN_DIR)/bs_standards_qc" check-episode-mp4s "$$ep_dir"; \
	    "$(QC_BIN_DIR)/bs_standards_qc" check-captions "$$ep_dir/captions"; \
	  ); \
	done
	@"$(QC_BIN_DIR)/bs_standards_qc" check-svg assets/brand
	@"$(QC_BIN_DIR)/bs_standards_qc" check-svg assets/icons
	@if [ -d assets/products ]; then \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-svg assets/products; \
	  for jpg in assets/products/*.jpg assets/products/*.jpeg; do \
	    [ -f "$$jpg" ] || continue; \
	    "$(QC_BIN_DIR)/bs_standards_qc" check-jpeg "$$jpg"; \
	  done; \
	fi
	@if [ -n "$${QC_BUNDLE_JSON:-}" ]; then \
	  "$(QC_BIN_DIR)/bs_standards_qc" gate "$$QC_BUNDLE_JSON" --repo .; \
	fi
	@if [ -n "$${VIDEO_PROBE_JSON:-}" ]; then \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-video-probe "$${VIDEO_PROBE_PLATFORM:-youtube}" "$$VIDEO_PROBE_JSON" $${VIDEO_PROBE_MP4:+--mp4 "$$VIDEO_PROBE_MP4"}; \
	fi
	@if [ -n "$${AUDIO_PROBE_JSON:-}" ] || [ -n "$${AUDIO_LOUDNESS_JSON:-}" ]; then \
	  if [ -z "$${AUDIO_PROBE_JSON:-}" ] || [ -z "$${AUDIO_LOUDNESS_JSON:-}" ] || [ -z "$${AUDIO_PRE_AAC_TP:-}" ] || [ -z "$${AUDIO_SPEECH_SEP:-}" ]; then \
	    echo "ERROR: audio QC hook requires AUDIO_PROBE_JSON, AUDIO_LOUDNESS_JSON, AUDIO_PRE_AAC_TP, and AUDIO_SPEECH_SEP (no fabricated defaults)" >&2; \
	    exit 1; \
	  fi; \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-audio-probe "$${AUDIO_PROBE_PLATFORM:-youtube}" --ffprobe "$$AUDIO_PROBE_JSON" --loudness "$$AUDIO_LOUDNESS_JSON" --speech-sep "$$AUDIO_SPEECH_SEP" --pre-aac-tp "$$AUDIO_PRE_AAC_TP" --standard "ITU-R BS.1770-6" --ebu-r128 true --resampler soxr --resampler-precision 28 $${AUDIO_LOUDNESS_MODE:+--loudness-mode "$$AUDIO_LOUDNESS_MODE"} $${AUDIO_STEM_WAV:+--stem-wav "$$AUDIO_STEM_WAV"}; \
	fi
	@if [ -n "$${PERCEPTUAL_JSON:-}" ]; then \
	  "$(QC_BIN_DIR)/bs_standards_qc" check-perceptual "$$PERCEPTUAL_JSON"; \
	fi
	@"$(QC_BIN_DIR)/bs_brand_qc" audit assets/brand
	@"$(QC_BIN_DIR)/bs_retention_qa" selftest
	@"$(QC_BIN_DIR)/bs_retention_qa" audit-all --repo-root .
	@"$(QC_BIN_DIR)/bs_seo_qc" validate --all --repo-root .
	@if [ -n "$${MEDIA:-}" ]; then \
	  "$(QC_BIN_DIR)/bs_preflight" qa "$$MEDIA" --audio --strict-peak; \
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
