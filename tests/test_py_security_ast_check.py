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


def test_flags_expanded_exec_deser_network_and_os_proc_apis() -> None:
    bad_src = (
        "import os\n"
        "import importlib\n"
        "import pickle\n"
        "import marshal\n"
        "import http.client\n"
        "import socket\n"
        "import ftplib\n"
        "import requests\n"
        "import httpx\n"
        "eval('1')\n"
        "exec('x=1')\n"
        "compile('1', '<x>', 'eval')\n"
        "__import__('os')\n"
        "os.execvp('sh', ['sh'])\n"
        "os.spawnl(os.P_NOWAIT, '/bin/true', 'true')\n"
    )
    findings = checker.audit_python_source(bad_src, "scripts/bad_apis.py")
    joined = "\n".join(findings)
    for needle in (
        "eval()",
        "exec()",
        "compile()",
        "__import__()",
        "importlib",
        "pickle",
        "marshal",
        "http.client",
        "socket",
        "ftplib",
        "requests",
        "httpx",
        "os.execvp()",
        "os.spawnl()",
    ):
        assert needle in joined, f"Expected {needle!r} in findings:\n{joined}"


def test_flags_aliases_and_from_imports_without_method_compile_false_positive() -> None:
    alias_src = (
        "import os as o\n"
        "import builtins as b\n"
        "from os import system\n"
        "from os import spawnv as sp\n"
        "from builtins import open as f\n"
        "from http import client as hc\n"
        "o.system('id')\n"
        "o.execv('/bin/sh', ['sh'])\n"
        "system('id')\n"
        "sp(0, '/bin/true', ['true'])\n"
        "f('secret.txt')\n"
        "b.eval('1+1')\n"
        "hc.HTTPConnection('example.com')\n"
    )
    findings = checker.audit_python_source(alias_src, "scripts/alias_bypass.py")
    joined = "\n".join(findings)
    assert "[UNAPPROVED_SUBPROCESS]" in joined
    assert "[RAW_OPEN]" in joined
    assert "[DYNAMIC_EXEC]" in joined
    assert "[UNAPPROVED_NETWORK]" in joined
    assert "os.execv()" in joined
    assert "os.spawnv()" in joined

    # Non-builtin .compile() method (e.g. tokenizer/regex) must remain allowed
    safe_src = "import re\npat = re.compile(r'abc')\n"
    assert checker.audit_python_source(safe_src, "scripts/safe_re.py") == []


def test_enforces_os_open_nofollow_outside_vlm_io() -> None:
    unguarded = "import os\nfd = os.open('x', os.O_RDONLY)\n"
    findings = checker.audit_python_source(unguarded, "scripts/other.py")
    assert any("[UNSAFE_OS_OPEN]" in m for m in findings)

    aliased_unguarded = (
        "from os import open as os_open\n"
        "import os\n"
        "fd = os_open('x', os.O_RDONLY)\n"
    )
    assert any(
        "[UNSAFE_OS_OPEN]" in m
        for m in checker.audit_python_source(aliased_unguarded, "scripts/other.py")
    )

    guarded = "import os\nfd = os.open('x', os.O_RDONLY | os.O_NOFOLLOW)\n"
    assert checker.audit_python_source(guarded, "scripts/other.py") == []
    assert checker.audit_python_source(unguarded, "scripts/vlm_io.py") == []


def test_audit_scripts_dir_scans_nested_subdirs_and_skips_pycache(
    tmp_path: Path,
) -> None:
    scripts = tmp_path / "scripts"
    sub = scripts / "sub"
    pycache = scripts / "__pycache__"
    sub.mkdir(parents=True)
    pycache.mkdir(parents=True)

    (scripts / "clean.py").write_text("x = 1\n", encoding="utf-8")
    (sub / "bad.py").write_text("eval('1')\n", encoding="utf-8")
    (pycache / "ignored.py").write_text("eval('2')\n", encoding="utf-8")

    findings = checker.audit_scripts_dir(scripts)
    joined = "\n".join(findings)
    assert "sub/bad.py" in joined
    assert "[DYNAMIC_EXEC]" in joined
    assert "__pycache__" not in joined


def test_passes_on_all_hardened_production_scripts() -> None:
    findings = checker.audit_scripts_dir(SCRIPTS_DIR)
    assert findings == [], f"Unexpected security AST violations: {findings}"
    assert checker.main([str(SCRIPTS_DIR)]) == 0
