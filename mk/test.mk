# Standards, lint, Python test, and Blood test targets included by root Makefile.

BLOOD_TEST_MODE ?= --release
PYTEST_JOBS ?= $(BLOOD_JOBS)

define RUN_WITH_DB_LOCK
mkdir -p "$(BLOOD_DB)"; if command -v flock >/dev/null 2>&1; then flock "$(BLOOD_DB_LOCK)" bash -euo pipefail -c '$(1)'; else echo "WARN: flock missing" >&2; bash -euo pipefail -c '$(1)'; fi
endef

define _LOCKED_BLOOD_BUILD
cmd='if ! BLOOD_JOBS="$$1" BLOOD_THREADS="$$1" "$$2" $$3 build $$4 "$$5" -o "$$6"; then echo "WARN: --lto=$$7 fallback to --opt=$$8" >&2; BLOOD_JOBS="$$1" BLOOD_THREADS="$$1" "$$2" $$3 build --release --opt="$$8" "$$5" -o "$$6"; fi'; \
lk=(); command -v flock >/dev/null 2>&1 && lk=(flock "$(BLOOD_DB_LOCK)"); \
"$${lk[@]}" bash -euo pipefail -c "$$cmd" _ "$(1)" "$(BLOOD)" "$(DB_FLAGS)" "$(BLOOD_BUILD_FLAGS)" "$(2)" "$(3)" "$(BLOOD_BUILD_LTO)" "$(BLOOD_BUILD_OPT)"
endef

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
	@set -euo pipefail; \
	  if $(PYTHON) -m pytest --version >/dev/null 2>&1; then pt_cmd=($(PYTHON) -m pytest); \
	  else pt=$$(command -v $(PYTEST) || echo /opt/pipx/bin/pytest); [ -x "$$pt" ] || { echo "ERROR: pytest not found"; exit 1; }; \
	    export PYTHONPATH="$$($(PYTHON) -c 'import site; print(":".join(site.getsitepackages()))')$${PYTHONPATH:+:$$PYTHONPATH}"; pt_cmd=("$$pt"); fi; \
	  tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; max_j="$(PYTEST_JOBS)"; [ "$$max_j" -ge 1 ] 2>/dev/null || max_j=4; \
	  vlm_mods=(); other_mods=(); \
	  for f in tests/test_*.py; do [ -f "$$f" ] || continue; \
	    case "$$f" in tests/test_vlm_*.py) vlm_mods+=("$$f") ;; *) other_mods+=("$$f") ;; esac; done; \
	  pids=(); labels=(); logs=(); rc=0; \
	  if [ "$${#vlm_mods[@]}" -gt 0 ]; then \
	    vlog="$$tmp/vlm_group.log"; "$${pt_cmd[@]}" -q "$${vlm_mods[@]}" >"$$vlog" 2>&1 & \
	    pids+=($$!); labels+=("tests/test_vlm_*.py ($${#vlm_mods[@]} modules)"); logs+=("$$vlog"); fi; \
	  if [ "$${#other_mods[@]}" -gt 0 ]; then \
	    if "$${pt_cmd[@]}" --help 2>/dev/null | grep -q -- ' -n '; then \
	      rem_j=$$((max_j > 1 ? max_j - ($${#vlm_mods[@]} > 0 ? 1 : 0) : 1)); \
	      olog="$$tmp/other_xdist.log"; "$${pt_cmd[@]}" -n "$$rem_j" -q "$${other_mods[@]}" >"$$olog" 2>&1 & \
	      pids+=($$!); labels+=("non-VLM modules"); logs+=("$$olog"); \
	    else \
	      for f in "$${other_mods[@]}"; do \
	        while [ "$$(jobs -pr | wc -l)" -ge "$$max_j" ]; do sleep 0.05; done; \
	        log="$$tmp/$$(basename "$$f").log"; "$${pt_cmd[@]}" -q "$$f" >"$$log" 2>&1 & \
	        pids+=($$!); labels+=("$$f"); logs+=("$$log"); done; fi; fi; \
	  for i in "$${!pids[@]}"; do \
	    if ! wait "$${pids[$$i]}"; then rc=1; echo "=== FAIL: $${labels[$$i]} ===" >&2; cat "$${logs[$$i]}" >&2; fi; done; \
	  total_mods=$$(( $${#vlm_mods[@]} + $${#other_mods[@]} )); \
	  [ "$$rc" -eq 0 ] || exit "$$rc"; echo "py-test PASS ($${total_mods} modules, $${max_j} workers, $${#vlm_mods[@]} vlm grouped)"

check: py-check
	@$(call RUN_WITH_DB_LOCK,$(BLOOD) $(DB_FLAGS) check)
	@mkdir -p "$(BLOOD_DB)"; set +e; \
	  lk=(); command -v flock >/dev/null 2>&1 && lk=(flock "$(BLOOD_DB_LOCK)"); \
	  out=$$("$${lk[@]}" $(BLOOD) $(DB_FLAGS) lint 2>&1); rc=$$?; set -e; \
	  [ -z "$$out" ] || printf '%s\n' "$$out"; [ "$$rc" -eq 0 ] || exit "$$rc"; \
	  printf '%s\n' "$$out" | grep -q 'advice lint\[' && { echo "ERROR: blood lint advisories" >&2; exit 1; } || true

test:
	@set -euo pipefail; tmp=$$(mktemp -d); p_pc=""; p_pt=""; p_bl=""; \
	  trap 'kill $$p_pc $$p_pt $$p_bl 2>/dev/null || true; rm -rf "$$tmp"' EXIT; \
	  $(MAKE) --no-print-directory py-check >"$$tmp/py_check.log" 2>&1 & p_pc=$$!; \
	  $(MAKE) --no-print-directory py-test >"$$tmp/py_test.log" 2>&1 & p_pt=$$!; \
	  ( set -euo pipefail; mkdir -p "$(BLOOD_DB)"; lk=(); command -v flock >/dev/null 2>&1 && lk=(flock "$(BLOOD_DB_LOCK)"); \
	    "$${lk[@]}" $(BLOOD) $(DB_FLAGS) check; \
	    set +e; out=$$("$${lk[@]}" $(BLOOD) $(DB_FLAGS) lint 2>&1); lrc=$$?; set -e; \
	    [ -z "$$out" ] || printf '%s\n' "$$out"; [ "$$lrc" -eq 0 ] || exit "$$lrc"; \
	    printf '%s\n' "$$out" | grep -q 'advice lint\[' && { echo "ERROR: blood lint advisories" >&2; exit 1; } || true; \
	    "$${lk[@]}" $(BLOOD) $(DB_FLAGS) test $(BLOOD_TEST_MODE); ) >"$$tmp/blood.log" 2>&1 & p_bl=$$!; \
	  rc=0; \
	  if ! wait "$$p_pc"; then rc=1; echo "=== FAIL: py-check ===" >&2; cat "$$tmp/py_check.log" >&2; fi; \
	  if ! wait "$$p_pt"; then rc=1; echo "=== FAIL: py-test ===" >&2; cat "$$tmp/py_test.log" >&2; fi; \
	  if ! wait "$$p_bl"; then rc=1; echo "=== FAIL: blood check/lint/test ===" >&2; cat "$$tmp/blood.log" >&2; else cat "$$tmp/blood.log"; fi; \
	  [ "$$rc" -eq 0 ] && cat "$$tmp/py_test.log" || exit "$$rc"
