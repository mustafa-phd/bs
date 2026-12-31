"""Shared YAML parser and gh CLI stub helpers for instant-merge workflow tests."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "instant-merge.yml"


def _parse_scalar(raw: str) -> Any:
    value = raw.strip()
    if not value:
        return ""
    if (value.startswith("'") and value.endswith("'")) or (
        value.startswith('"') and value.endswith('"')
    ):
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item) for item in inner.split(",")]
    if value == "true":
        return True
    if value == "false":
        return False
    if re.fullmatch(r"-?[0-9]+", value):
        return int(value)
    return value


def _parse_workflow_yaml(text: str) -> dict[str, Any]:
    """Parse workflow YAML using PyYAML when installed, else a strict subset parser."""
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError:
        yaml = None

    if yaml is not None:
        loaded = yaml.safe_load(text)
        assert isinstance(loaded, dict)
        return loaded

    lines = text.splitlines()
    idx = 0
    total = len(lines)

    def skip_blank_and_comments(pos: int) -> int:
        while pos < total:
            stripped = lines[pos].strip()
            if not stripped or stripped.startswith("#"):
                pos += 1
                continue
            break
        return pos

    def parse_block_scalar(pos: int, parent_indent: int, style: str) -> tuple[str, int]:
        block_lines: list[str] = []
        block_indent: int | None = None
        while pos < total:
            line = lines[pos]
            if not line.strip():
                block_lines.append("")
                pos += 1
                continue
            indent = len(line) - len(line.lstrip(" "))
            if indent <= parent_indent:
                break
            if block_indent is None:
                block_indent = indent
            block_lines.append(line[block_indent:] if len(line) >= block_indent else "")
            pos += 1

        if style.startswith(">"):
            folded = " ".join(part.strip() for part in block_lines if part.strip())
            return folded, pos
        content = "\n".join(block_lines)
        if style == "|":
            content += "\n"
        return content, pos

    def parse_node(pos: int, expected_indent: int) -> tuple[Any, int]:
        pos = skip_blank_and_comments(pos)
        if pos >= total:
            return None, pos
        line = lines[pos]
        indent = len(line) - len(line.lstrip(" "))
        if indent < expected_indent:
            return None, pos
        if line[indent:].startswith("- "):
            return parse_seq(pos, indent)
        return parse_map(pos, indent)

    def parse_seq(pos: int, seq_indent: int) -> tuple[list[Any], int]:
        items: list[Any] = []
        while True:
            pos = skip_blank_and_comments(pos)
            if pos >= total:
                break
            line = lines[pos]
            indent = len(line) - len(line.lstrip(" "))
            if indent != seq_indent or not line[indent:].startswith("- "):
                break
            rest = line[indent + 2 :]
            if ":" in rest and not rest.startswith(("'", '"')):
                key, _, val = rest.partition(":")
                item: dict[str, Any] = {}
                val_stripped = val.strip()
                pos += 1
                if val_stripped in {"|", "|-", ">", ">-"}:
                    item[key.strip()], pos = parse_block_scalar(
                        pos, seq_indent + 2, val_stripped
                    )
                elif val_stripped:
                    item[key.strip()] = _parse_scalar(val_stripped)
                else:
                    child, pos = parse_node(pos, seq_indent + 4)
                    item[key.strip()] = child
                next_pos = skip_blank_and_comments(pos)
                if next_pos < total:
                    next_line = lines[next_pos]
                    next_indent = len(next_line) - len(next_line.lstrip(" "))
                    if next_indent > seq_indent and not next_line[
                        next_indent:
                    ].startswith("- "):
                        extra, pos = parse_map(next_pos, next_indent)
                        item.update(extra)
                items.append(item)
            else:
                items.append(_parse_scalar(rest))
                pos += 1
        return items, pos

    def parse_map(pos: int, map_indent: int) -> tuple[dict[str, Any], int]:
        mapping: dict[str, Any] = {}
        while True:
            pos = skip_blank_and_comments(pos)
            if pos >= total:
                break
            line = lines[pos]
            indent = len(line) - len(line.lstrip(" "))
            if indent != map_indent or line[indent:].startswith("- "):
                break
            key, sep, val = line[indent:].partition(":")
            assert sep == ":", f"Invalid YAML mapping line: {line!r}"
            key_name = key.strip()
            val_stripped = val.strip()
            pos += 1
            if val_stripped in {"|", "|-", ">", ">-"}:
                mapping[key_name], pos = parse_block_scalar(
                    pos, map_indent, val_stripped
                )
            elif val_stripped:
                mapping[key_name] = _parse_scalar(val_stripped)
            else:
                child, pos = parse_node(pos, map_indent + 1)
                mapping[key_name] = child
        return mapping, pos

    parsed, _ = parse_map(idx, 0)
    return parsed


def _load_workflow() -> tuple[str, dict[str, Any]]:
    raw = WORKFLOW_PATH.read_text(encoding="utf-8")
    parsed = _parse_workflow_yaml(raw)
    return raw, parsed


def _extract_embedded_scripts(workflow: dict[str, Any]) -> list[tuple[str, str, str]]:
    scripts: list[tuple[str, str, str]] = []
    jobs = workflow.get("jobs") or {}
    for job_name, job_cfg in jobs.items():
        for step in job_cfg.get("steps") or []:
            run_script = step.get("run")
            if isinstance(run_script, str):
                step_name = str(step.get("name", "<unnamed>"))
                scripts.append((job_name, step_name, run_script))
    return scripts


def _get_instant_merge_script() -> str:
    _, workflow = _load_workflow()
    scripts = _extract_embedded_scripts(workflow)
    assert len(scripts) == 1
    return scripts[0][2]


def _write_scenario_file(scenario_path: Path, stub_config: dict[str, Any]) -> None:
    allow_auto = "true" if stub_config.get("allow_auto_merge", False) else "false"
    strategies = str(stub_config.get("merge_strategies", "--squash"))
    open_prs = "\n".join(str(p) for p in stub_config.get("open_prs", []))
    lines = [
        f"ALLOW_AUTO={shlex.quote(allow_auto)}",
        f"MERGE_STRATEGIES={shlex.quote(strategies)}",
        f"OPEN_PRS={shlex.quote(open_prs)}",
    ]
    for cfg_key, pfx in (
        ("status_get_error", "STATUS_GET_ERR"),
        ("status_post_error", "STATUS_POST_ERR"),
        ("dispatch_error", "DISPATCH_ERR"),
    ):
        err = stub_config.get(cfg_key)
        if isinstance(err, dict):
            lines.extend([
                f"{pfx}_SET=1",
                f"{pfx}_OUT={shlex.quote(str(err.get('stdout', '')))}",
                f"{pfx}_ERR={shlex.quote(str(err.get('stderr', '')))}",
                f"{pfx}_RC={shlex.quote(str(err.get('rc', 1)))}",
            ])
            if cfg_key == "status_post_error":
                only_st = str(err.get("only_state", ""))
                lines.append(f"{pfx}_ONLY={shlex.quote(only_st)}")
    for pr_num, pr_cfg in (stub_config.get("prs") or {}).items():
        if not isinstance(pr_cfg, dict):
            continue
        p = f"PR_{pr_num}"
        lines.append(f"{p}_EXISTS=1")
        ve = pr_cfg.get("view_error")
        if isinstance(ve, dict):
            lines.extend([
                f"{p}_VIEW_ERR_SET=1",
                f"{p}_VIEW_ERR_OUT={shlex.quote(str(ve.get('stdout', '')))}",
                f"{p}_VIEW_ERR_ERR={shlex.quote(str(ve.get('stderr', 'view failed')))}",
                f"{p}_VIEW_ERR_RC={shlex.quote(str(ve.get('rc', 1)))}",
            ])
        rest = "\t".join([
            "true" if pr_cfg.get("isDraft", False) else "false",
            str(pr_cfg.get("mergeable", "MERGEABLE")),
            str(pr_cfg.get("mergeStateStatus", "CLEAN")),
            str(pr_cfg.get("headRefOid", f"sha{pr_num}0000000000")),
            str(pr_cfg.get("headRefName", f"feat/pr-{pr_num}")),
            str(pr_cfg.get("baseRefName", "main")),
            "true" if pr_cfg.get("isCrossRepository", False) else "false",
        ])
        m_err = str(
            pr_cfg.get("merge_error", "Pull request is not mergeable right now")
        )
        a_err = str(pr_cfg.get("auto_merge_error", "auto-merge failed"))
        lines.extend([
            f"{p}_STATE={shlex.quote(str(pr_cfg.get('state', 'OPEN')))}",
            f"{p}_REST={shlex.quote(rest)}",
            f"{p}_MERGE={shlex.quote(str(pr_cfg.get('merge', 'ok')))}",
            f"{p}_MERGE_ERR={shlex.quote(m_err)}",
            f"{p}_AUTO_MERGE={shlex.quote(str(pr_cfg.get('auto_merge', 'queued')))}",
            f"{p}_AUTO_MERGE_ERR={shlex.quote(a_err)}",
        ])
    scenario_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


GH_STUB_SOURCE = r"""#!/bin/sh
set -eu
SCENARIO_FILE="${{GH_STUB_SCENARIO_FILE:-${{GH_STUB_CONFIG}}.sh}}"
compile_scenario() {{
  jq -r '
    def err($k; $p): if .[$k] then .[$k] as $e |
      "\($p)_SET=1", "\($p)_OUT="+(($e.stdout//"")|tostring|@sh),
      "\($p)_ERR="+(($e.stderr//"")|tostring|@sh),
      "\($p)_RC="+(($e.rc//1)|tostring|@sh),
      (if $k=="status_post_error" then
        "\($p)_ONLY="+(($e.only_state//"")|tostring|@sh) else empty end)
    else empty end;
    "ALLOW_AUTO="+((if .allow_auto_merge then "true" else "false" end)|@sh),
    "MERGE_STRATEGIES="+((.merge_strategies//"--squash")|tostring|@sh),
    "OPEN_PRS="+(((.open_prs//[])|map(tostring)|join("\n"))|@sh),
    err("status_get_error";"STATUS_GET_ERR"),
    err("status_post_error";"STATUS_POST_ERR"),
    err("dispatch_error";"DISPATCH_ERR"),
    ((.prs//{{}})|to_entries[]|.key as $k|.value as $v|
      "PR_\($k)_EXISTS=1",
      (if $v.view_error then $v.view_error as $ve |
        "PR_\($k)_VIEW_ERR_SET=1",
        "PR_\($k)_VIEW_ERR_OUT="+(($ve.stdout//"")|tostring|@sh),
        "PR_\($k)_VIEW_ERR_ERR="+(($ve.stderr//"view failed")|tostring|@sh),
        "PR_\($k)_VIEW_ERR_RC="+(($ve.rc//1)|tostring|@sh) else empty end),
      "PR_\($k)_STATE="+(($v.state//"OPEN")|tostring|@sh),
      "PR_\($k)_REST="+(([
        (if $v.isDraft then "true" else "false" end),
        ($v.mergeable//"MERGEABLE"), ($v.mergeStateStatus//"CLEAN"),
        ($v.headRefOid//("sha"+$k+"0000000000")),
        ($v.headRefName//("feat/pr-"+$k)), ($v.baseRefName//"main"),
        (if $v.isCrossRepository then "true" else "false" end)
      ]|map(tostring)|join("\t"))|@sh),
      "PR_\($k)_MERGE="+(($v.merge//"ok")|tostring|@sh),
      "PR_\($k)_MERGE_ERR="+(($v.merge_error
        //"Pull request is not mergeable right now")|tostring|@sh),
      "PR_\($k)_AUTO_MERGE="+(($v.auto_merge//"queued")|tostring|@sh),
      "PR_\($k)_AUTO_MERGE_ERR="+(($v.auto_merge_error
        //"auto-merge failed")|tostring|@sh)
    )' "$GH_STUB_CONFIG" > "$SCENARIO_FILE"
}}
if [ -z "${{GH_STUB_SCENARIO_FILE:-}}" ]; then
  if [ ! -f "$GH_STUB_LOG" ] || [ ! -f "$SCENARIO_FILE" ]; then compile_scenario; fi
fi
_NL='
'
_TAB='	'
_esc_rep() {{
  _in="$1"; _pat="$2"; _rep="$3"; _out=""
  while :; do
    case "$_in" in
      *"$_pat"*) _out="${{_out}}${{_in%%"$_pat"*}}${{_rep}}"; _in="${{_in#*"$_pat"}}" ;;
      *) _out="${{_out}}${{_in}}"; break ;;
    esac
  done
}}
json_escape() {{
  _esc_rep "$1" '\' '\\'; _esc_rep "$_out" '"' '\"'
  _esc_rep "$_out" "$_NL" '\n'; _esc_rep "$_out" "$_TAB" '\t'
  _esc="$_out"
}}
_log_buf='['; _first=1
for _arg in "$@"; do
  [ "$_first" -eq 0 ] && _log_buf="${{_log_buf}},"
  _first=0
  case "$_arg" in
    *\"*|*\\*|*"$_TAB"*|*"$_NL"*)
      json_escape "$_arg"; _log_buf="${{_log_buf}}\"${{_esc}}\"" ;;
    *) _log_buf="${{_log_buf}}\"${{_arg}}\"" ;;
  esac
done
printf '%s]\n' "$_log_buf" >> "$GH_STUB_LOG"
. "$SCENARIO_FILE"
emit() {{
  [ -n "$1" ] && printf '%s\n' "$1"
  [ -n "$2" ] && printf '%s\n' "$2" >&2
  exit "$3"
}}
is_pr_merged() {{
  [ -f "$GH_STUB_STATE" ] || return 1
  while IFS= read -r _m; do [ "$_m" = "$1" ] && return 0; done < "$GH_STUB_STATE"
  return 1
}}
mark_pr_merged() {{ printf '%s\n' "$1" >> "$GH_STUB_STATE"; }}
arg1="${{1:-}}"; arg2="${{2:-}}"; arg3="${{3:-}}"
if [ "$arg1" = "pr" ] && [ "$arg2" = "view" ]; then
  case "$arg3" in */pull/*) pr_num="${{arg3##*/pull/}}" ;; *) pr_num="$arg3" ;; esac
  eval "_exists=\${{PR_${{pr_num}}_EXISTS:-0}}"
  if [ "$_exists" != "1" ]; then
    emit "" "GraphQL: Could not resolve to a PullRequest with the number of $pr_num" 1
  fi
  eval "_verr=\${{PR_${{pr_num}}_VIEW_ERR_SET:-0}}"
  if [ "$_verr" = "1" ]; then
    eval "_vo=\${{PR_${{pr_num}}_VIEW_ERR_OUT:-}}"
    eval "_vm=\${{PR_${{pr_num}}_VIEW_ERR_ERR:-view failed}}"
    eval "_vr=\${{PR_${{pr_num}}_VIEW_ERR_RC:-1}}"
    emit "$_vo" "$_vm" "$_vr"
  fi
  if is_pr_merged "$pr_num"; then _state="MERGED"
  else eval "_state=\${{PR_${{pr_num}}_STATE:-OPEN}}"; fi
  eval "_rest=\${{PR_${{pr_num}}_REST:-}}"
  printf '%s\t%s\n' "$_state" "$_rest"; exit 0
fi
[ "$arg1" = "pr" ] && [ "$arg2" = "list" ] && emit "${{OPEN_PRS:-}}" "" 0
if [ "$arg1" = "pr" ] && [ "$arg2" = "merge" ]; then
  case "$arg3" in */pull/*) pr_num="${{arg3##*/pull/}}" ;; *) pr_num="$arg3" ;; esac
  is_auto=0
  for _tok in "$@"; do [ "$_tok" = "--auto" ] && is_auto=1 && break; done
  if [ "$is_auto" -eq 1 ]; then
    eval "_am=\${{PR_${{pr_num}}_AUTO_MERGE:-queued}}"
    [ "$_am" = "queued" ] && emit "Auto-merge enabled" "" 0
    if [ "$_am" = "merged" ]; then
      mark_pr_merged "$pr_num"; emit "Merged via auto-merge" "" 0
    fi
    eval "_ae=\${{PR_${{pr_num}}_AUTO_MERGE_ERR:-auto-merge failed}}"
    emit "" "$_ae" 1
  fi
  eval "_mm=\${{PR_${{pr_num}}_MERGE:-ok}}"
  if [ "$_mm" = "ok" ]; then
    mark_pr_merged "$pr_num"; emit "Merged pull request" "" 0
  fi
  eval "_me=\${{PR_${{pr_num}}_MERGE_ERR:-Pull request is not mergeable right now}}"
  emit "" "$_me" 1
fi
if [ "$arg1" = "api" ]; then
  shift; method="GET"; endpoint=""; field_state=""
  while [ "$#" -gt 0 ]; do
    _tok="$1"; shift
    case "$_tok" in
      -X) if [ "$#" -gt 0 ]; then
            case "$1" in
              get|GET) method="GET" ;; post|POST) method="POST" ;;
              patch|PATCH) method="PATCH" ;; delete|DELETE) method="DELETE" ;;
              put|PUT) method="PUT" ;; *) method="$1" ;;
            esac; shift
          fi ;;
      -f) if [ "$#" -gt 0 ]; then
            case "$1" in state=*) field_state="${{1#state=}}" ;; esac; shift
          fi ;;
      --jq) [ "$#" -gt 0 ] && shift ;;
      --paginate|-*) ;;
      *) [ -z "$endpoint" ] && endpoint="$_tok" ;;
    esac
  done
  repo="${{GITHUB_REPOSITORY:-mustafa-phd/bs}}"
  if [ "$method" = "GET" ] && [ "$endpoint" = "repos/$repo" ]; then
    printf '%s\t%s\n' "${{ALLOW_AUTO:-false}}" "${{MERGE_STRATEGIES:---squash}}"; exit 0
  fi
  case "${{method}}:${{endpoint}}" in
    GET:*/commits/*/status)
      if [ "${{STATUS_GET_ERR_SET:-0}}" = "1" ]; then
        emit "${{STATUS_GET_ERR_OUT:-}}" "${{STATUS_GET_ERR_ERR:-}}" \
          "${{STATUS_GET_ERR_RC:-1}}"
      fi; exit 0 ;;
    POST:*/statuses/*)
      if [ "${{STATUS_POST_ERR_SET:-0}}" = "1" ]; then
        _only="${{STATUS_POST_ERR_ONLY:-}}"
        if [ -z "$_only" ] || [ "$field_state" = "$_only" ]; then
          emit "${{STATUS_POST_ERR_OUT:-}}" "${{STATUS_POST_ERR_ERR:-}}" \
            "${{STATUS_POST_ERR_RC:-1}}"
        fi
      fi
      emit '{{"state": "ok"}}' "" 0 ;;
    GET:*/issues/*/comments*|DELETE:*/git/refs/heads/*) exit 0 ;;
    POST:*/issues/*comments*|PATCH:*/issues/*comments*|DELETE:*/issues/*comments*)
      emit '{{"id": 1}}' "" 0 ;;
    POST:*/actions/workflows/*/dispatches)
      if [ "${{DISPATCH_ERR_SET:-0}}" = "1" ]; then
        emit "${{DISPATCH_ERR_OUT:-}}" "${{DISPATCH_ERR_ERR:-}}" \
          "${{DISPATCH_ERR_RC:-1}}"
      fi; exit 0 ;;
  esac
fi
emit "" "Unhandled gh stub invocation: $*" 1
"""


def _run_workflow_script(
    tmp_path: Path,
    stub_config: dict[str, Any],
    env_overrides: dict[str, str],
) -> tuple[subprocess.CompletedProcess[str], list[list[str]]]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)

    gh_path = bin_dir / "gh"
    gh_path.write_text(
        GH_STUB_SOURCE.format(python_exe=sys.executable),
        encoding="utf-8",
    )
    gh_path.chmod(gh_path.stat().st_mode | stat.S_IXUSR)

    sleep_path = bin_dir / "sleep"
    sleep_path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    sleep_path.chmod(sleep_path.stat().st_mode | stat.S_IXUSR)

    config_path = tmp_path / "gh_config.json"
    scenario_path = tmp_path / "gh_scenario.sh"
    state_path = tmp_path / "gh_state.txt"
    log_path = tmp_path / "gh_calls.jsonl"
    script_path = tmp_path / "instant_merge.sh"
    config_path.write_text(json.dumps(stub_config), encoding="utf-8")
    _write_scenario_file(scenario_path, stub_config)
    for p in (state_path, log_path):
        if p.exists():
            p.unlink()
    script_path.write_text(_get_instant_merge_script(), encoding="utf-8")

    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
        "GH_STUB_CONFIG": str(config_path),
        "GH_STUB_SCENARIO_FILE": str(scenario_path),
        "GH_STUB_STATE": str(state_path),
        "GH_STUB_LOG": str(log_path),
        "GH_TOKEN": "test-token",  # noqa: S105
        "GITHUB_REPOSITORY": "mustafa-phd/bs",
        "GITHUB_RUN_ID": "999001",
        "GITHUB_SERVER_URL": "https://github.com",
        "EVENT_NAME": "pull_request",
        "TARGET_PR_NUMBER": "",
        "TARGET_PR_URL": "",
        "TARGET_HEAD_SHA": "",
        **env_overrides,
    }
    bash_exe = shutil.which("bash") or "/bin/bash"
    proc = subprocess.run(  # noqa: S603
        [bash_exe, str(script_path)],
        env=env, capture_output=True, text=True, check=False,
    )
    raw_log = log_path.read_text("utf-8").splitlines() if log_path.exists() else []
    return proc, [json.loads(ln) for ln in raw_log if ln.strip()]
