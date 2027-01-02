"""Unit tests for scripts/gen_mk_deps.py."""

from __future__ import annotations

import pathlib
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "gen_mk_deps.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _write_pkg(
    root: pathlib.Path,
    rel_dir: str,
    name: str,
    deps: list[str] | None = None,
    entry: str | None = None,
) -> None:
    pkg_dir = root / rel_dir
    pkg_dir.mkdir(parents=True, exist_ok=True)
    dep_entries = ", ".join(f'Dep {{ name: "{d}" }}' for d in (deps or []))
    entry_line = f'    entry: "{entry}"\n' if entry else ""
    (pkg_dir / "package.blood").write_text(
        "Package {\n"
        f'    name: "{name}"\n'
        f"{entry_line}"
        f"    deps: [{dep_entries}]\n"
        "}\n",
        encoding="utf-8",
    )


def _make_synthetic_workspace(root: pathlib.Path) -> None:
    members = [
        "components/tokens",
        "components/export",
        "components/audio_master",
        "components/media",
        "tools/preflight",
        "tools/standards_qc",
        "tools/lookdev",
        "tools/shot_qc",
        "tools/seo_qc",
        "tools/brand_qc",
        "tools/retention_qa",
        "videos/demo-ep",
    ]
    members_str = ",\n".join(f'        "{m}"' for m in members)
    (root / "workspace.blood").write_text(
        "// Synthetic workspace\n"
        "Workspace {\n"
        "    members: [\n"
        f"{members_str}\n"
        "    ]\n"
        "}\n",
        encoding="utf-8",
    )
    _write_pkg(root, "components/tokens", "bs.tokens")
    _write_pkg(root, "components/export", "bs.export", ["bs.tokens"])
    _write_pkg(root, "components/audio_master", "bs.audio_master", ["bs.tokens"])
    _write_pkg(root, "components/media", "bs.media", ["bs.tokens"])
    _write_pkg(root, "tools/preflight", "bs.preflight", ["bs.media"])
    _write_pkg(root, "tools/standards_qc", "bs.standards_qc", ["bs.tokens"])
    _write_pkg(root, "tools/lookdev", "bs.lookdev", ["bs.tokens"])
    _write_pkg(root, "tools/shot_qc", "bs.shot_qc", ["bs.tokens"])
    _write_pkg(root, "tools/seo_qc", "bs.seo_qc", ["bs.tokens"])
    _write_pkg(root, "tools/brand_qc", "bs.brand_qc", ["bs.tokens"])
    _write_pkg(root, "tools/retention_qa", "bs.retention_qa", ["bs.tokens"])
    _write_pkg(
        root,
        "videos/demo-ep",
        "bs.demo_ep",
        ["bs.media"],
        entry="bs.demo_ep.main",
    )


def test_live_repo_mk_deps_check_passes() -> None:
    res = _run("--check")
    assert res.returncode == 0, f"gen_mk_deps --check failed:\n{res.stderr}"


def test_generate_and_check_detects_missing_and_drift(tmp_path: pathlib.Path) -> None:
    _make_synthetic_workspace(tmp_path)
    deps_mk = tmp_path / "mk" / "deps.mk"

    # Missing file fails --check
    r_missing = _run("--repo-root", str(tmp_path), "--check")
    assert r_missing.returncode == 1
    assert "MK_DEPS_MISSING" in r_missing.stderr

    # Generate writes mk/deps.mk with transitive closures
    r_gen = _run("--repo-root", str(tmp_path))
    assert r_gen.returncode == 0, r_gen.stderr
    assert deps_mk.is_file()
    content = deps_mk.read_text(encoding="utf-8")
    assert (
        "BS_PREFLIGHT_PKGS := components/media components/tokens tools/preflight"
        in content
    )
    assert (
        "EP_BS_DEMO_EP_MAIN_PKGS := components/media components/tokens videos/demo-ep"
        in content
    )

    # --check succeeds when up to date
    r_ok = _run("--repo-root", str(tmp_path), "--check")
    assert r_ok.returncode == 0, r_ok.stderr

    # Drifted file fails --check
    deps_mk.write_text(content + "# drifted\n", encoding="utf-8")
    r_drift = _run("--repo-root", str(tmp_path), "--check")
    assert r_drift.returncode == 1
    assert "MK_DEPS_DRIFT" in r_drift.stderr
