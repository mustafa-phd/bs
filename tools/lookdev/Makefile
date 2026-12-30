# Local look-dev & 100/100 visual QA Makefile (scoped to tools/lookdev/ so root Makefile
# remains conflict-free across parallel Wave 2 branches).
SHELL := /usr/bin/env bash
.SHELLFLAGS := -eu -o pipefail -c

export PATH := $(HOME)/.blood/bin:$(HOME)/.local/bin:$(PATH)
BLOOD ?= blood
REPO_ROOT ?= ../..
BLOOD_DB ?= .blood-db
FROZEN_FLAG := $(if $(wildcard $(REPO_ROOT)/package.lock),--frozen,)
EPISODE ?= videos/iraq-digital-govt
OUT_DIR ?= /tmp/bs-lookdev-preview
AT ?= f0,f30,f60
SET ?= exposure_ev=0.25
PICK ?= 640,360

.PHONY: help setup preflight lookdev preview-hd gate

help:
	@echo "Look-dev & 100/100 visual QA targets (tools/lookdev):"
	@echo "  make setup       Verify/install blood 0.0.28 (SHA-256), fetch package.lock deps, and probe bloodshot/ffmpeg/ffprobe/glslc"
	@echo "  make preflight   Run deterministic CPU preflight (--lint --json CLEAN)"
	@echo "  make lookdev     Tune FilmParams via --set, write stills, and return --pick pixel readout"
	@echo "  make preview-hd  Render targeted 1280x720 HD calibration stills + contact strip"
	@echo "  make gate        Execute full 100/100 visual QA gate (preflight + measure + qa + contrast)"

setup:
	@bash ./bootstrap.sh

preflight:
	@cd $(REPO_ROOT) && $(BLOOD) --db $(BLOOD_DB) $(FROZEN_FLAG) run bs.lookdev.main -- preflight --at $(AT)

lookdev:
	@mkdir -p $(OUT_DIR)
	@cd $(REPO_ROOT) && $(BLOOD) --db $(BLOOD_DB) $(FROZEN_FLAG) run bs.lookdev.main -- lookdev --out $(OUT_DIR) --at $(AT) --set $(SET) --pick $(PICK)

preview-hd:
	@mkdir -p $(OUT_DIR)
	@cd $(REPO_ROOT) && $(BLOOD) --db $(BLOOD_DB) $(FROZEN_FLAG) run bs.lookdev.main -- preview-hd --out $(OUT_DIR) --at $(AT)

gate:
	@cd $(REPO_ROOT) && $(BLOOD) --db $(BLOOD_DB) $(FROZEN_FLAG) run bs.lookdev.main -- gate --at $(AT) --episode $(EPISODE)
