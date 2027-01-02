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
_BANNED_DYNAMIC_BUILTINS = frozenset({"eval", "exec", "compile", "__import__"})
_BANNED_DESERIALIZATION_MODS = frozenset({"pickle", "marshal"})
_BANNED_NETWORK_MODS = frozenset({"socket", "ftplib", "requests", "httpx"})
_BANNED_DYNAMIC_MODS = frozenset({"importlib"})
_ALLOWED_URLLIB_FILES = frozenset({"vlm_onnx_artifacts.py"})
_ALLOWED_SUBPROCESS_FILES: frozenset[str] = frozenset()
_ALLOWED_OS_OPEN_FILES = frozenset({"vlm_io.py"})
_ALLOWED_ATTR_OPEN_RECEIVERS: dict[str, frozenset[str]] = {
    "vlm_onnx_artifacts.py": frozenset({"opener"}),
}
_SAFE_ATTR_OPEN_NAMES = frozenset({"Image"})


def _is_banned_os_proc_attr(attr: str) -> bool:
    return (
        attr in {"system", "popen"}
        or attr.startswith("exec")
        or attr.startswith("spawn")
    )


def _attr_open_allowed(filename: str, resolved_recv: str, raw_recv: str) -> bool:
    if resolved_recv in _SAFE_ATTR_OPEN_NAMES or raw_recv in _SAFE_ATTR_OPEN_NAMES:
        return True
    allowed = _ALLOWED_ATTR_OPEN_RECEIVERS.get(filename, frozenset())
    return raw_recv in allowed or resolved_recv in allowed


def _call_has_nofollow(call: ast.Call) -> bool:
    exprs: list[ast.AST] = [*call.args, *(kw.value for kw in call.keywords)]
    for expr in exprs:
        for sub in ast.walk(expr):
            if isinstance(sub, ast.Name) and sub.id == "O_NOFOLLOW":
                return True
            if isinstance(sub, ast.Attribute) and sub.attr == "O_NOFOLLOW":
                return True
            if isinstance(sub, ast.Constant) and sub.value == "O_NOFOLLOW":
                return True
    return False


def _dotted_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _dotted_name(node.value)
        if parent is not None:
            return f"{parent}.{node.attr}"
    return None


def _resolve_module_chain(dotted: str, mod_aliases: dict[str, str]) -> str:
    head, sep, rest = dotted.partition(".")
    mapped = mod_aliases.get(head)
    if mapped is None:
        return dotted
    return f"{mapped}.{rest}" if sep else mapped


def _check_banned_module(
    mod_name: str,
    base: str,
    filename: str,
    lineno: int,
    kind: str,
    violations: list[str],
) -> None:
    root = mod_name.split(".", 1)[0]
    if root == "subprocess" and base not in _ALLOWED_SUBPROCESS_FILES:
        violations.append(
            f"{filename}:{lineno}: [UNAPPROVED_SUBPROCESS] "
            f"disallowed {kind} '{mod_name}'"
        )
    elif root == "urllib" and base not in _ALLOWED_URLLIB_FILES:
        violations.append(
            f"{filename}:{lineno}: [UNAPPROVED_URLLIB] "
            f"disallowed {kind} '{mod_name}'"
        )
    elif root in _BANNED_DYNAMIC_MODS:
        violations.append(
            f"{filename}:{lineno}: [DYNAMIC_EXEC] "
            f"disallowed {kind} '{mod_name}'"
        )
    elif root in _BANNED_DESERIALIZATION_MODS:
        violations.append(
            f"{filename}:{lineno}: [UNSAFE_DESERIALIZATION] "
            f"disallowed {kind} '{mod_name}'"
        )
    elif (
        root in _BANNED_NETWORK_MODS
        or mod_name == "http.client"
        or mod_name.startswith("http.client.")
    ):
        violations.append(
            f"{filename}:{lineno}: [UNAPPROVED_NETWORK] "
            f"disallowed {kind} '{mod_name}'"
        )


def _check_resolved_target(
    mod: str,
    attr: str,
    base: str,
    filename: str,
    node: ast.Call,
    violations: list[str],
) -> bool:
    """Check a resolved (module, attr) call; return True if handled."""
    root = mod.split(".", 1)[0]
    if mod in {"builtins", "io"} and attr == "open":
        violations.append(
            f"{filename}:{node.lineno}: [RAW_OPEN] "
            f"{mod}.{attr}() is banned in scripts/; use vlm_io helpers"
        )
        return True
    if mod == "builtins" and attr in _BANNED_DYNAMIC_BUILTINS:
        violations.append(
            f"{filename}:{node.lineno}: [DYNAMIC_EXEC] "
            f"builtins.{attr}() is banned in scripts/"
        )
        return True
    if mod == "os" and _is_banned_os_proc_attr(attr):
        if base not in _ALLOWED_SUBPROCESS_FILES:
            violations.append(
                f"{filename}:{node.lineno}: [UNAPPROVED_SUBPROCESS] "
                f"os.{attr}() is banned in scripts/"
            )
        return True
    if mod == "os" and attr == "open":
        if base not in _ALLOWED_OS_OPEN_FILES and not _call_has_nofollow(node):
            violations.append(
                f"{filename}:{node.lineno}: [UNSAFE_OS_OPEN] "
                "os.open() without O_NOFOLLOW is banned outside vlm_io.py"
            )
        return True
    if root == "subprocess" and base not in _ALLOWED_SUBPROCESS_FILES:
        violations.append(
            f"{filename}:{node.lineno}: [UNAPPROVED_SUBPROCESS] "
            f"{mod}.{attr}() is banned in scripts/"
        )
        return True
    if root == "urllib" and base not in _ALLOWED_URLLIB_FILES:
        violations.append(
            f"{filename}:{node.lineno}: [UNAPPROVED_URLLIB] "
            f"{mod}.{attr}() is banned in scripts/"
        )
        return True
    if root in _BANNED_DYNAMIC_MODS:
        violations.append(
            f"{filename}:{node.lineno}: [DYNAMIC_EXEC] "
            f"{mod}.{attr}() is banned in scripts/"
        )
        return True
    if root in _BANNED_DESERIALIZATION_MODS:
        violations.append(
            f"{filename}:{node.lineno}: [UNSAFE_DESERIALIZATION] "
            f"{mod}.{attr}() is banned in scripts/"
        )
        return True
    if (
        root in _BANNED_NETWORK_MODS
        or mod == "http.client"
        or mod.startswith("http.client.")
    ):
        violations.append(
            f"{filename}:{node.lineno}: [UNAPPROVED_NETWORK] "
            f"{mod}.{attr}() is banned in scripts/"
        )
        return True
    return False


def _collect_aliases(
    tree: ast.AST,
    base: str,
    filename: str,
    violations: list[str],
) -> tuple[dict[str, str], dict[str, tuple[str, str]]]:
    mod_aliases: dict[str, str] = {}
    sym_aliases: dict[str, tuple[str, str]] = {}

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                _check_banned_module(
                    alias.name, base, filename, node.lineno, "import", violations
                )
                bound = alias.asname or alias.name.split(".", 1)[0]
                target = alias.name if alias.asname else alias.name.split(".", 1)[0]
                mod_aliases[bound] = target
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            _check_banned_module(
                mod, base, filename, node.lineno, "from-import", violations
            )
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                full = f"{mod}.{alias.name}" if mod else alias.name
                if mod == "http" and alias.name == "client":
                    _check_banned_module(
                        "http.client",
                        base,
                        filename,
                        node.lineno,
                        "from-import",
                        violations,
                    )
                    mod_aliases[bound] = "http.client"
                elif mod == "os" and _is_banned_os_proc_attr(alias.name):
                    if base not in _ALLOWED_SUBPROCESS_FILES:
                        violations.append(
                            f"{filename}:{node.lineno}: [UNAPPROVED_SUBPROCESS] "
                            f"disallowed from-import 'os.{alias.name}'"
                        )
                    sym_aliases[bound] = ("os", alias.name)
                elif mod == "builtins" and alias.name in _BANNED_DYNAMIC_BUILTINS:
                    violations.append(
                        f"{filename}:{node.lineno}: [DYNAMIC_EXEC] "
                        f"disallowed from-import 'builtins.{alias.name}'"
                    )
                    sym_aliases[bound] = ("builtins", alias.name)
                elif mod in {"builtins", "io"} and alias.name == "open":
                    violations.append(
                        f"{filename}:{node.lineno}: [RAW_OPEN] "
                        f"disallowed from-import '{mod}.open'"
                    )
                    sym_aliases[bound] = (mod, "open")
                else:
                    sym_aliases[bound] = (mod, alias.name)
                    if full == "http.client" or full.startswith("http.client."):
                        mod_aliases[bound] = full
        elif isinstance(node, ast.Assign):
            rhs_dotted = _dotted_name(node.value)
            if rhs_dotted is None:
                continue
            for target in node.targets:
                if not isinstance(target, ast.Name):
                    continue
                if "." not in rhs_dotted:
                    if rhs_dotted in _BANNED_DYNAMIC_BUILTINS or rhs_dotted == "open":
                        sym_aliases[target.id] = ("builtins", rhs_dotted)
                    elif rhs_dotted in sym_aliases:
                        sym_aliases[target.id] = sym_aliases[rhs_dotted]
                    elif rhs_dotted in mod_aliases:
                        mod_aliases[target.id] = mod_aliases[rhs_dotted]
                else:
                    resolved = _resolve_module_chain(rhs_dotted, mod_aliases)
                    mod_part, _, attr_part = resolved.rpartition(".")
                    sym_aliases[target.id] = (mod_part, attr_part)

    return mod_aliases, sym_aliases


def audit_python_source(source: str, filename: str) -> list[str]:
    """Audit Python source text for security boundary violations."""
    base = os.path.basename(filename)
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as exc:
        line = exc.lineno or 1
        return [f"{filename}:{line}: [SYNTAX_ERROR] {exc.msg}"]

    violations: list[str] = []
    mod_aliases, sym_aliases = _collect_aliases(tree, base, filename, violations)

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name):
                if func.id == "open":
                    violations.append(
                        f"{filename}:{node.lineno}: [RAW_OPEN] "
                        "raw open() is banned in scripts/; use vlm_io helpers"
                    )
                elif func.id in _BANNED_DYNAMIC_BUILTINS:
                    violations.append(
                        f"{filename}:{node.lineno}: [DYNAMIC_EXEC] "
                        f"{func.id}() is banned in scripts/"
                    )
                elif func.id in sym_aliases:
                    mod, attr = sym_aliases[func.id]
                    _check_resolved_target(mod, attr, base, filename, node, violations)
            elif isinstance(func, ast.Attribute):
                raw_recv = _dotted_name(func.value) or ""
                resolved_recv = (
                    _resolve_module_chain(raw_recv, mod_aliases) if raw_recv else ""
                )
                if resolved_recv and _check_resolved_target(
                    resolved_recv, func.attr, base, filename, node, violations
                ):
                    continue
                if func.attr == "open" and not _attr_open_allowed(
                    base, resolved_recv, raw_recv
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
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if _PREDICTABLE_TMP_TOKEN in node.value:
                violations.append(
                    f"{filename}:{node.lineno}: [PREDICTABLE_TMP] "
                    "predictable temporary filename pattern is banned; "
                    "use vlm_io atomic temp helpers"
                )

    return sorted(set(violations))


def audit_python_file(path: Path) -> list[str]:
    """Read a Python script safely via vlm_io and audit its AST."""
    raw = open_regular_nofollow_bytes(path, MAX_SCRIPT_BYTES, label=str(path))
    source = raw.decode("utf-8")
    return audit_python_source(source, str(path))


def audit_scripts_dir(scripts_dir: Path) -> list[str]:
    """Audit all *.py files recursively under scripts_dir, skipping __pycache__."""
    if not scripts_dir.is_dir():
        return [f"{scripts_dir}:0: [MISSING_DIR] scripts directory not found"]
    violations: list[str] = []
    py_paths = sorted(
        p for p in scripts_dir.rglob("*.py") if "__pycache__" not in p.parts
    )
    for py_path in py_paths:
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
