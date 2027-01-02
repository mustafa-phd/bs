# Developer, preview, setup, and profiling targets included by root Makefile.

BLOOD_VER ?= 0.0.28
MAX_GB ?= 4
PREVIEW_SIZE ?= 1280x720
PREVIEW_VIDEO_SIZE ?= 640x360
PREVIEW_VIDEO_FPS ?= 15
PREVIEW_SCALE ?= 1
PREVIEW_CROP ?=
PREVIEW_PICK ?=
PREVIEW_SET ?=
PREVIEW_PARAMS_JSON ?=
TARGETED_EXTRA_FLAGS := $(if $(PREVIEW_CROP),--crop $(PREVIEW_CROP),) $(if $(PREVIEW_PICK),--pick $(PREVIEW_PICK),) $(if $(PREVIEW_PARAMS_JSON),--params-json $(PREVIEW_PARAMS_JSON),) $(if $(PREVIEW_SET),--set $(PREVIEW_SET),)

help:
	@printf '%s\n' "Targets: setup pkg-fetch build-release standards check test gate install-hooks" "  geom-qa glb-export preflight qc shot-gate-report update-golden sheet flash-limit smoke preview project-preview tune cache-prune bench profile"

setup:
	@command -v clang >/dev/null || { echo "ERROR: clang not found"; exit 1; }
	@cm=$$(clang --version | head -n1 | sed -E 's/.*version ([0-9]+).*/\1/'); [ "$$cm" -ge 16 ] || { echo "ERROR: Clang 16+ required"; exit 1; }
	@if ! command -v $(BLOOD) >/dev/null 2>&1; then \
	  mkdir -p "$(HOME)/.blood/bin"; tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
	  arc="blood-$(BLOOD_VER)-linux-x86_64.tar.gz"; base="https://github.com/anomalyco/blood/releases/download/v$(BLOOD_VER)"; \
	  curl -fsSL "$$base/$$arc" -o "$$tmp/$$arc"; curl -fsSL "$$base/SHA256SUMS.txt" -o "$$tmp/SHA256SUMS.txt"; \
	  (cd "$$tmp" && grep "  $$arc\$$" SHA256SUMS.txt > a.sha256 && sha256sum -c a.sha256); \
	  tar -xzf "$$tmp/$$arc" -C "$(HOME)/.blood/bin"; fi
	@$(BLOOD) --version
	@[ ! -f package.lock ] || $(BLOOD) pkg fetch
	@$(PYTHON) -c "import onnxruntime, numpy, tokenizers, PIL" >/dev/null 2>&1 || $(PYTHON) -m pip install --quiet onnxruntime numpy tokenizers Pillow
	@$(PYTHON) scripts/vlm_onnx_backend.py --setup
	@for t in $(BLOODSHOT) glslc ffmpeg ffprobe check-jsonschema; do command -v $$t >/dev/null 2>&1 && echo "  [OK] $$t" || echo "  [MISSING] $$t"; done

pkg-fetch:
	@[ ! -f package.lock ] || $(BLOOD) pkg fetch

shot-gate-report: preflight-bins
	@for ep in videos/*/episode.json; do if [ -f "$$ep" ]; then "$(QC_BIN_DIR)/bs_shot_qc" generate-report "$$(dirname "$$ep")" --write --require-vlm || exit 1; fi; done

update-golden: preflight-bins
	@found=0; for ep in videos/*/episode.json; do [ -f "$$ep" ] || continue; ep_dir=$$(dirname "$$ep"); \
	  if [ -n "$${EPISODE:-}" ] && [ "$$ep_dir" != "$$EPISODE" ] && [ "$$(basename "$$ep_dir")" != "$$EPISODE" ]; then continue; fi; \
	  found=1; "$(SQC)" check-episode-pngs "$$ep_dir"; \
	  mkdir -p "$$ep_dir/golden"; \
	  $(PYTHON) -c 'import hashlib,json,pathlib,shutil,sys; ep=pathlib.Path(sys.argv[1]); clips=sorted((ep/"clips").glob("*.png")); assert clips, f"no clips/*.png in {ep}"; gdir=ep/"golden"; gdir.mkdir(parents=True,exist_ok=True); entries=[]; [ (shutil.copy2(c, gdir/c.name), entries.append({"file": c.name, "sha256": hashlib.sha256((gdir/c.name).read_bytes()).hexdigest()})) for c in clips ]; (gdir/"golden_manifest.json").write_text(json.dumps({"episode": ep.name, "files": entries}, indent=2)+"\n", encoding="utf-8")' "$$ep_dir"; \
	  echo "UPDATED: $$ep_dir/golden/golden_manifest.json"; done; \
	  [ "$$found" != "0" ] || { echo "ERROR: no matching videos/*/episode.json for update-golden" >&2; exit 1; }

build-release:
	@mkdir -p "$(BLOOD_DB)" "$(BLOODSHOT_CACHE_DIR)" target
	@entry="$${ENTRY:-bs.preflight.main}"; out="$${OUT:-target/bs_preflight}"; $(call _LOCKED_BLOOD_BUILD,$(BLOOD_JOBS),$$entry,$$out)

install-hooks:
	@chmod +x .githooks/pre-push && git config core.hooksPath .githooks

glb-export: preflight-bins
	@mkdir -p target; "$(BPF)" glb-export "$${OUT_GLB:-target/studio_preflight.glb}" "$${SCENE_ID:-studio_preflight}"

REQ_BS = [ "$${STRICT_MEDIA:-0}" != "1" ] || command -v "$(BLOODSHOT)" >/dev/null 2>&1 || { echo "ERROR: bloodshot not in PATH (STRICT_MEDIA=1)" >&2; exit 1; }

sheet: preflight-bins
	@[ -n "$${STILLS_DIR:-}" ] || { echo "ERROR: STILLS_DIR required" >&2; exit 2; }
	@$(REQ_BS); "$(BPF)" sheet "$$STILLS_DIR" "$${OUT_SHEET:-$$STILLS_DIR/sheet.png}"

flash-limit: preflight-bins
	@$(REQ_BS)
	@if [ -n "$${IN_DIR:-}$${OUT_DIR:-}" ]; then [ -n "$${IN_DIR:-}" ] && [ -n "$${OUT_DIR:-}" ] || { echo "ERROR: IN_DIR and OUT_DIR required" >&2; exit 2; }; "$(BPF)" flash-limit "$$IN_DIR" "$$OUT_DIR"; \
	elif [ -n "$${MEDIA:-}" ]; then "$(BPF)" flash-limit --check "$$MEDIA"; else echo "ERROR: set MEDIA or IN_DIR+OUT_DIR" >&2; exit 2; fi

define RUN_PREVIEW
@mkdir -p "$(BLOODSHOT_CACHE_DIR)"; [ -z "$${$(1):-}" ] || BLOODSHOT_TRACE="$(BLOODSHOT_TRACE)" BLOODSHOT_SPP="$(BLOODSHOT_SPP)" "$(BPF)" $(2) $(TARGETED_EXTRA_FLAGS)
endef

smoke: standards test
	$(call RUN_PREVIEW,FILM_BIN,smoke "$$FILM_BIN" "$${OUT_DIR:-target/smoke-stills}" --size "$(PREVIEW_SIZE)" --scale "$(PREVIEW_SCALE)" --at "$(PREVIEW_STILLS)")

preview: standards test
	$(call RUN_PREVIEW,FILM_BIN,preview "$$FILM_BIN" "$${OUT_MP4:-target/preview.mp4}" --size "$(PREVIEW_VIDEO_SIZE)" --fps "$(PREVIEW_VIDEO_FPS)" --scale "$(PREVIEW_SCALE)" --from "$(PREVIEW_FROM)" --to "$(PREVIEW_TO)")

project-preview: standards test
	$(call RUN_PREVIEW,PROJECT,project-preview "$$PROJECT" "$${OUT_DIR:-target/project-preview}" --at "$(PREVIEW_STILLS)")

tune: standards test
	$(call RUN_PREVIEW,FILM_BIN,tune "$$FILM_BIN" "$${OUT_DIR:-target/tune-stills}" --size "$(PREVIEW_SIZE)" --scale "$(PREVIEW_SCALE)" --at "$(PREVIEW_STILLS)")

cache-prune:
	@$(call RUN_WITH_DB_LOCK,$(BLOOD) --db "$(BLOOD_DB)" cache prune --max-gb $(MAX_GB) $(if $(filter 1,$(DRY_RUN)),--dry-run,))

bench:
	@$(call RUN_WITH_DB_LOCK,$(BLOOD) $(DB_FLAGS) --self-profile check && $(BLOOD) $(DB_FLAGS) bench)

profile:
	@$(call RUN_WITH_DB_LOCK,BLOODSHOT_GPU_INFO=1 $(BLOOD) $(DB_FLAGS) --self-profile test)
	@[ -z "$${ENTRY:-}" ] || $(call RUN_WITH_DB_LOCK,BLOODSHOT_GPU_INFO=1 $(BLOOD) $(DB_FLAGS) profile "$$ENTRY")
