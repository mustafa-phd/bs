"""Unit tests for scripts/py_security_ast_check.py."""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import py_security_ast_check as checker  # noqa: E402


def test_flags_raw_open_path_io_predictable_tmp_and_subprocess() -> None:
    bad_src = (
        "import os\n"
        "import subprocess\n"
        "from pathlib import Path\n"
        "def bad(p: Path):\n"
        "    with open(p, 'r') as f:\n"
        "        _ = f.read()\n"
        "    _ = p.read_text()\n"
        "    p.write_text('x')\n"
        "    tmp = f'{p}.tmp.{os.getpid()}'\n"
        "    subprocess.run(['echo', tmp], check=False)\n"
    )
    findings = checker.audit_python_source(bad_src, "scripts/bad_helper.py")
    joined = "\n".join(findings)
    assert "[RAW_OPEN]" in joined
    assert "[UNBOUNDED_PATH_IO]" in joined
    assert "[PREDICTABLE_TMP]" in joined
    assert "[UNAPPROVED_SUBPROCESS]" in joined


def test_flags_unapproved_urllib_but_allows_vlm_onnx_artifacts() -> None:
    urllib_src = (
        "from urllib import request as _urlreq\n"
        "def fetch(url: str):\n"
        "    opener = _urlreq.build_opener()\n"
        "    return opener.open(url)\n"
    )
    disallowed = checker.audit_python_source(urllib_src, "scripts/other_script.py")
    assert any("[UNAPPROVED_URLLIB]" in m for m in disallowed)

    allowed = checker.audit_python_source(urllib_src, "scripts/vlm_onnx_artifacts.py")
    assert allowed == []


def test_passes_on_all_hardened_production_scripts() -> None:
    findings = checker.audit_scripts_dir(SCRIPTS_DIR)
    assert findings == [], f"Unexpected security AST violations: {findings}"
    assert checker.main([str(SCRIPTS_DIR)]) == 0
