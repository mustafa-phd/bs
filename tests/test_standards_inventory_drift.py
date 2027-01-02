"""Deterministic drift gate for STANDARDS_AND_ARCHITECTURE.md vs contract & code."""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INVENTORY_PATH = REPO_ROOT / "STANDARDS_AND_ARCHITECTURE.md"
CONTRACT_PATH = REPO_ROOT / "standards" / "contract.v1.json"
WAIVER_PIN_PATH = REPO_ROOT / "pipeline" / "ch01_waiver_pin.blood"

# Top-level repository directories whose backtick-quoted paths must exist on disk.
REPO_DIR_PREFIXES = (
    "standards/",
    "components/",
    "pipeline/",
    "tools/",
    "scripts/",
    "tests/",
    "mk/",
    "assets/",
    "videos/",
    ".github/",
    ".githooks/",
)

# Standalone root files whose backtick-quoted paths must exist on disk.
REPO_ROOT_FILES = {
    "Makefile",
    "README.md",
    "STANDARDS_AND_ARCHITECTURE.md",
    "workspace.blood",
    "package.lock",
    "ruff.toml",
}

# External reference-kit paths documented in STANDARDS_AND_ARCHITECTURE.md.
EXTERNAL_REF_PATHS = {
    "scripts/motion.awk",
    "scripts/draw.sh",
    "scripts/build.sh",
}

# Stale prose/contract patterns that must never reappear as active claims.
STALE_TYPOGRAPHY_PATTERNS = (
    r"48[–-]54pt",
    r">=\s*24pt",
    r"32[–-]36pt",
    r">=\s*16pt",
)

STALE_CAPTION_PATTERNS = (r"episode\.json#lip_sync_cues",)

STALE_CH01_WAIVER_PATTERNS = (
    r"except\s+(?:legacy\s+)?frozen\s+`?ch01_render\.blood`?",
    r"pinned\s+Ch01/temporary\s+waivers",
)


def _expand_brace_path(raw: str) -> list[str]:
    """Expands single-level `{a,b}` path shorthands like `dir/{a,b}.blood`."""
    m = re.search(r"\{([^{}]+)\}", raw)
    if not m:
        return [raw]
    prefix = raw[: m.start()]
    suffix = raw[m.end() :]
    return [f"{prefix}{part.strip()}{suffix}" for part in m.group(1).split(",")]


def extract_repo_paths(markdown_text: str) -> list[str]:
    """Extracts deterministic repository paths referenced in backticks."""
    found: list[str] = []
    seen: set[str] = set()
    for token in re.findall(r"`([^`\n]+)`", markdown_text):
        cleaned = token.strip()
        if not cleaned or " " in cleaned:
            continue
        # Strip optional JSON fragment (#...) or leading slash.
        cleaned = cleaned.split("#", 1)[0].lstrip("/")
        if not cleaned or "<" in cleaned or ">" in cleaned or "*" in cleaned:
            continue
        if cleaned in EXTERNAL_REF_PATHS:
            continue
        if cleaned not in REPO_ROOT_FILES and not cleaned.startswith(REPO_DIR_PREFIXES):
            continue
        for expanded in _expand_brace_path(cleaned):
            if expanded not in seen:
                seen.add(expanded)
                found.append(expanded)
    return found


def find_missing_repo_paths(
    markdown_text: str,
    repo_root: Path = REPO_ROOT,
) -> list[str]:
    """Returns referenced repository paths that do not exist under `repo_root`."""
    missing: list[str] = []
    for rel in extract_repo_paths(markdown_text):
        if not (repo_root / rel).exists():
            missing.append(rel)
    return missing


def find_contract_and_waiver_drift(
    markdown_text: str,
    contract: dict,
    ch01_waivers_retired: bool,
) -> list[str]:
    """Returns drift findings between inventory markdown, contract, and waiver pin."""
    findings: list[str] = []
    i3 = contract["image"]["i3_mobile_preview"]
    min_title = str(i3["min_title_pt"])
    max_title = str(i3["max_title_pt"])
    min_text = str(i3["min_text_pt"])
    caption_ssot = str(contract["captions"]["single_source_of_truth"])

    if min_title not in markdown_text or max_title not in markdown_text:
        findings.append(
            f"Missing documentary title bounds {min_title}-{max_title}pt "
            "in STANDARDS_AND_ARCHITECTURE.md"
        )
    if min_text not in markdown_text:
        findings.append(
            f"Missing documentary min_text_pt {min_text}pt "
            "in STANDARDS_AND_ARCHITECTURE.md"
        )
    if caption_ssot not in markdown_text:
        findings.append(
            f"Missing caption single_source_of_truth '{caption_ssot}' "
            "in STANDARDS_AND_ARCHITECTURE.md"
        )

    for pat in STALE_TYPOGRAPHY_PATTERNS:
        if re.search(pat, markdown_text):
            findings.append(f"Stale legacy typography bound matched pattern: {pat}")

    for pat in STALE_CAPTION_PATTERNS:
        if re.search(pat, markdown_text):
            findings.append(f"Stale caption SSOT matched pattern: {pat}")

    if ch01_waivers_retired:
        for pat in STALE_CH01_WAIVER_PATTERNS:
            if re.search(pat, markdown_text):
                findings.append(f"Retired Ch01 waiver claim matched pattern: {pat}")

    return findings


def _ch01_waivers_are_retired() -> bool:
    src = WAIVER_PIN_PATH.read_text(encoding="utf-8")
    return "LEGACY_CH01_WAIVERS_RETIRED: bool = true" in src


def test_standards_inventory_referenced_paths_exist() -> None:
    md = INVENTORY_PATH.read_text(encoding="utf-8")
    missing = find_missing_repo_paths(md, REPO_ROOT)
    assert missing == [], f"Missing repo paths in inventory: {missing}"


def test_standards_inventory_matches_contract_and_waiver_pin() -> None:
    md = INVENTORY_PATH.read_text(encoding="utf-8")
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    retired = _ch01_waivers_are_retired()
    assert retired is True
    findings = find_contract_and_waiver_drift(md, contract, retired)
    assert findings == [], f"Standards inventory drift detected: {findings}"


def test_standards_inventory_drift_gate_catches_stale_mutations() -> None:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    clean_md = INVENTORY_PATH.read_text(encoding="utf-8")

    # 1. Missing repository path is caught
    bad_path_md = clean_md + "\n- `tools/preflight/does_not_exist.blood`\n"
    missing = find_missing_repo_paths(bad_path_md)
    assert "tools/preflight/does_not_exist.blood" in missing

    # 2. Stale legacy typography bound is caught
    stale_typo = clean_md + "\n- Legacy 48-54pt titles and >= 24pt body.\n"
    typo_findings = find_contract_and_waiver_drift(stale_typo, contract, True)
    assert any("typography" in f.lower() for f in typo_findings)

    # 3. Retired Ch01 waiver claim is caught
    stale_waiver = (
        clean_md + "\n- Strictly `.Process`-free (except frozen `ch01_render.blood`).\n"
    )
    waiver_findings = find_contract_and_waiver_drift(stale_waiver, contract, True)
    assert any("waiver" in f.lower() for f in waiver_findings)

    # 4. Stale caption SSOT is caught
    stale_cap = clean_md + "\n- Generated from `episode.json#lip_sync_cues`.\n"
    cap_findings = find_contract_and_waiver_drift(stale_cap, contract, True)
    assert any("caption" in f.lower() for f in cap_findings)
