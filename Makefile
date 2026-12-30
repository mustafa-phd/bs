SHELL := /usr/bin/env bash
.SHELLFLAGS := -eu -o pipefail -c

export PATH := $(HOME)/.blood/bin:$(HOME)/.local/bin:$(PATH)
BLOOD ?= blood
BLOODSHOT ?= bloodshot
BLOOD_VER ?= 0.0.28
BLOOD_DB ?= $(CURDIR)/.blood-db
MAX_GB ?= 4
FROZEN_FLAG := $(if $(wildcard package.lock),--frozen,)
DB_FLAGS := --db $(BLOOD_DB) $(FROZEN_FLAG)

.PHONY: help setup standards test preflight qc cache-prune bench profile

help:
	@echo "Local quality gate targets for mustafa-phd/bs:"
	@echo "  make setup        Verify Clang 16+, Blood $(BLOOD_VER) (SHA-256), Bloodshot, glslc, ffmpeg/ffprobe"
	@echo "  make standards    Validate standards/contract.v1.json schema & run standards-check"
	@echo "  make test         Run blood check, blood lint, and blood test using BLOOD_DB"
	@echo "  make preflight    Run standards, test, workspace guardrails, and optional FILM preflight"
	@echo "  make qc           Full local gate (standards + test + preflight + optional MEDIA qa)"
	@echo "  make cache-prune  Prune Blood store cache (MAX_GB=$(MAX_GB), DRY_RUN=1 optional)"
	@echo "  make bench        Run blood bench with --self-profile"
	@echo "  make profile      Run blood profile and BLOODSHOT_GPU_INFO=1 diagnostics"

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
	@echo "=== Checking optional media/shader tools ==="
	@for tool in $(BLOODSHOT) glslc ffmpeg ffprobe check-jsonschema; do \
	  if command -v $$tool >/dev/null 2>&1; then \
	    echo "  [OK] $$tool -> $$(command -v $$tool)"; \
	  else \
	    echo "  [MISSING] $$tool"; \
	  fi; \
	done

standards:
	@if command -v check-jsonschema >/dev/null 2>&1; then \
	  check-jsonschema --schemafile standards/contract.schema.json standards/contract.v1.json; \
	elif [ -x /opt/pipx/bin/check-jsonschema ]; then \
	  /opt/pipx/bin/check-jsonschema --schemafile standards/contract.schema.json standards/contract.v1.json; \
	else \
	  echo "ERROR: check-jsonschema not found"; exit 1; \
	fi
	@$(BLOOD) $(DB_FLAGS) run bs.preflight.main -- standards-check .

test:
	@mkdir -p "$(BLOOD_DB)"
	@$(BLOOD) $(DB_FLAGS) check
	@$(BLOOD) $(DB_FLAGS) lint
	@$(BLOOD) $(DB_FLAGS) test

preflight: standards test
	@$(BLOOD) $(DB_FLAGS) run bs.preflight.main -- check-env
	@if [ -n "$${FILM:-}" ]; then \
	  $(BLOOD) $(DB_FLAGS) run bs.preflight.main -- preflight "$$FILM" "$${AT_FRAME:-f0}"; \
	fi

qc: preflight
	@if [ -n "$${MEDIA:-}" ]; then \
	  $(BLOOD) $(DB_FLAGS) run bs.preflight.main -- qa "$$MEDIA" --audio --strict-peak; \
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
	@$(BLOOD) $(DB_FLAGS) bench || true

profile:
	@mkdir -p "$(BLOOD_DB)"
	@BLOODSHOT_GPU_INFO=1 $(BLOOD) $(DB_FLAGS) --self-profile test
	@if [ -n "$${ENTRY:-}" ]; then \
	  BLOODSHOT_GPU_INFO=1 $(BLOOD) $(DB_FLAGS) profile "$$ENTRY"; \
	fi
