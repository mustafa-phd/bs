#!/usr/bin/env python3
"""Stdlib-only Python AST security boundary checker for scripts/*.py."""

from __future__ import annotations

import argparse
import ast
import os
import sys
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from vlm_io import open_regular_nofollow_bytes  # noqa: E402

MAX_SCRIPT_BYTES = 1 * 1024 * 1024
_PREDICTABLE_TMP_TOKEN = ".tmp" + "."
_BANNED_PATH_IO_METHODS = frozenset(
    {"read_text", "write_text", "read_bytes", "write_bytes"}
)
_ALLOWED_URLLIB_FILES = frozenset({"vlm_onnx_artifacts.py"})
_ALLOWED_SUBPROCESS_FILES: frozenset[str] = frozenset()
_ALLOWED_ATTR_OPEN_RECEIVERS: dict[str, frozenset[str]] = {
    "vlm_onnx_artifacts.py": frozenset({"opener"}),
}
_SAFE_ATTR_OPEN_NAMES = frozenset({"Image"})


def _attr_open_allowed(filename: str, value: ast.AST) -> bool:
    if isinstance(value, ast.Name):
        if value.id in _SAFE_ATTR_OPEN_NAMES:
            return True
        if value.id in _ALLOWED_ATTR_OPEN_RECEIVERS.get(filename, frozenset()):
            return True
    return False


def audit_python_source(source: str, filename: str) -> list[str]:
    """Audit Python source text for security boundary violations."""
    base = os.path.basename(filename)
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        line = exc.lineno or 1
        return [f"{filename}:{line}: [SYNTAX_ERROR] {exc.msg}"]

    violations: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root == "subprocess" and base not in _ALLOWED_SUBPROCESS_FILES:
                    violations.append(
                        f"{filename}:{node.lineno}: [UNAPPROVED_SUBPROCESS] "
                        f"disallowed import '{alias.name}'"
                    )
                if root == "urllib" and base not in _ALLOWED_URLLIB_FILES:
                    violations.append(
                        f"{filename}:{node.lineno}: [UNAPPROVED_URLLIB] "
                        f"disallowed import '{alias.name}'"
                    )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root = mod.split(".", 1)[0]
            if root == "subprocess" and base not in _ALLOWED_SUBPROCESS_FILES:
                violations.append(
                    f"{filename}:{node.lineno}: [UNAPPROVED_SUBPROCESS] "
                    f"disallowed from-import '{mod}'"
                )
            if root == "urllib" and base not in _ALLOWED_URLLIB_FILES:
                violations.append(
                    f"{filename}:{node.lineno}: [UNAPPROVED_URLLIB] "
                    f"disallowed from-import '{mod}'"
                )
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "open":
                violations.append(
                    f"{filename}:{node.lineno}: [RAW_OPEN] "
                    "raw open() is banned in scripts/; use vlm_io helpers"
                )
            elif isinstance(func, ast.Attribute):
                if func.attr == "open" and not _attr_open_allowed(base, func.value):
                    if not (
                        isinstance(func.value, ast.Name)
                        and func.value.id == "os"
                    ):
                        violations.append(
                            f"{filename}:{node.lineno}: [RAW_OPEN] "
                            "unapproved .open() call in scripts/; use vlm_io helpers"
                        )
                elif func.attr in _BANNED_PATH_IO_METHODS:
                    violations.append(
                        f"{filename}:{node.lineno}: [UNBOUNDED_PATH_IO] "
                        f"Path.{func.attr}() is banned in scripts/; use vlm_io helpers"
                    )
                elif (
                    isinstance(func.value, ast.Name)
                    and func.value.id == "os"
                    and func.attr in {"system", "popen"}
                    and base not in _ALLOWED_SUBPROCESS_FILES
                ):
                    violations.append(
                        f"{filename}:{node.lineno}: [UNAPPROVED_SUBPROCESS] "
                        f"os.{func.attr}() is banned in scripts/"
                    )
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _PREDICTABLE_TMP_TOKEN in node.value:
                violations.append(
                    f"{filename}:{node.lineno}: [PREDICTABLE_TMP] "
                    "predictable temporary filename pattern is banned; "
                    "use vlm_io atomic temp helpers"
                )

    return sorted(violations)


def audit_python_file(path: Path) -> list[str]:
    """Read a Python script safely via vlm_io and audit its AST."""
    raw = open_regular_nofollow_bytes(path, MAX_SCRIPT_BYTES, label=str(path))
    source = raw.decode("utf-8")
    return audit_python_source(source, str(path))


def audit_scripts_dir(scripts_dir: Path) -> list[str]:
    """Audit all *.py files directly under scripts_dir."""
    if not scripts_dir.is_dir():
        return [f"{scripts_dir}:0: [MISSING_DIR] scripts directory not found"]
    violations: list[str] = []
    for py_path in sorted(scripts_dir.glob("*.py")):
        violations.extend(audit_python_file(py_path))
    return violations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="AST security boundary checker for scripts/*.py"
    )
    parser.add_argument(
        "paths",
        nargs="*",
        help="Optional script files or directories to audit (default: scripts/)",
    )
    args = parser.parse_args(argv)
    default_scripts = Path(__file__).resolve().parent
    targets = [Path(p) for p in args.paths] if args.paths else [default_scripts]

    violations: list[str] = []
    for target in targets:
        if target.is_dir():
            violations.extend(audit_scripts_dir(target))
        else:
            violations.extend(audit_python_file(target))

    for v in violations:
        sys.stderr.write(f"{v}\n")
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
