"""Deterministic drift gate for STANDARDS_AND_ARCHITECTURE.md vs contract & code."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INVENTORY_PATH = REPO_ROOT / "STANDARDS_AND_ARCHITECTURE.md"
CONTRACT_PATH = REPO_ROOT / "standards" / "contract.v1.json"
RETIRED_WAIVER_PIN_PATH = REPO_ROOT / "pipeline" / "ch01_waiver_pin.blood"
AUDIO_PLATFORM_CONTRACT_PATH = (
    REPO_ROOT / "components" / "audio_qc_core" / "platform_contract.blood"
)
MAKEFILE_PATH = REPO_ROOT / "Makefile"

AUDIO_TIER_CONTRACT_KEYS = (
    ("youtube", "youtube_bitrate", "youtube_min_bitrate_kbps"),
    ("facebook", "facebook_bitrate", "facebook_min_bitrate_kbps"),
    ("mla", "mla_bitrate", "mla_min_bitrate_kbps"),
    ("mobile", "mobile_preview_720p_bitrate", "mobile_preview_720p_min_bitrate_kbps"),
    ("preview", "preview_360p15_bitrate", "preview_360p15_min_bitrate_kbps"),
)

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


def _parse_blood_u64_match_fn(source: str, fn_name: str) -> dict[str, int]:
    """Parses `.Some("tier") => .Some(Nu64)` arms inside a Blood match function."""
    pat = rf"pub\s+fn\s+{re.escape(fn_name)}\b[^{{]*\{{(.*?)\n\}}"
    m = re.search(pat, source, re.S)
    if not m:
        return {}
    result: dict[str, int] = {}
    for line in m.group(1).splitlines():
        arm = re.search(r"^(.*?)=>\s*\.Some\((\d+)u64\)", line)
        if not arm:
            continue
        value = int(arm.group(2))
        for tier in re.findall(r'\.Some\("([^"]+)"\)', arm.group(1)):
            result[tier] = value
    return result


def parse_audio_platform_contract(source: str) -> tuple[dict[str, int], dict[str, int]]:
    """Extracts canonical nominal and minimum AAC-LC bitrates (kbps) by tier."""
    nominal = _parse_blood_u64_match_fn(source, "audio_nominal_bitrate_kbps")
    minimum = _parse_blood_u64_match_fn(source, "audio_min_bitrate_kbps")
    return nominal, minimum


def parse_makefile_temp_waivers(makefile_text: str) -> list[str]:
    """Extracts pinned temporary waiver entries from `TEMP_PINNED_WAIVER_FLAGS`."""
    m = re.search(r"^TEMP_PINNED_WAIVER_FLAGS\s*:=[ \t]*(.*)$", makefile_text, re.M)
    if not m:
        return []
    rhs = m.group(1).strip()
    if not rhs:
        return []
    addprefix = re.search(r"\$\(addprefix\s+--allow-waived\s*,([^)]+)\)", rhs)
    if addprefix:
        return [tok for tok in addprefix.group(1).split() if tok]
    return re.findall(r"--allow-waived\s+(\S+)", rhs)


def find_contract_and_waiver_drift(
    markdown_text: str,
    contract: dict,
    ch01_waivers_retired: bool,
    audio_contract_src: str | None = None,
    makefile_text: str | None = None,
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

    # Verify a1_aac_delivery parity with platform_contract.blood and inventory doc.
    if audio_contract_src is None:
        audio_contract_src = AUDIO_PLATFORM_CONTRACT_PATH.read_text(encoding="utf-8")
    nominal_map, min_map = parse_audio_platform_contract(audio_contract_src)
    a1 = contract.get("audio", {}).get("a1_aac_delivery", {})
    for tier, nom_key, min_key in AUDIO_TIER_CONTRACT_KEYS:
        expected_nom = nominal_map.get(tier)
        expected_min = min_map.get(tier)
        if expected_nom is None or expected_min is None:
            findings.append(
                f"Missing audio tier '{tier}' in "
                "components/audio_qc_core/platform_contract.blood"
            )
            continue
        expected_label = f"{expected_nom}k"
        actual_nom = a1.get(nom_key)
        actual_min = a1.get(min_key)
        if actual_nom != expected_label:
            findings.append(
                f"Audio tier '{tier}' nominal bitrate drift: "
                f"{nom_key}={actual_nom!r} != {expected_label!r}"
            )
        if actual_min != expected_min:
            findings.append(
                f"Audio tier '{tier}' min bitrate drift: "
                f"{min_key}={actual_min!r} != {expected_min!r}"
            )
        if tier != "mla":
            table_cell = f"`{expected_label}` (min `{expected_min}k`)"
            if table_cell not in markdown_text:
                findings.append(
                    f"Audio tier '{tier}' bitrate cell {table_cell} missing in "
                    "STANDARDS_AND_ARCHITECTURE.md"
                )

    delivery_line_match = re.search(
        r"^\s*-\s+\*\*Delivery\*\*:.*$", markdown_text, re.M
    )
    if not delivery_line_match:
        findings.append(
            "Missing Audio Delivery bullet in STANDARDS_AND_ARCHITECTURE.md"
        )
    else:
        delivery_line = delivery_line_match.group(0)
        yt_label = f"{nominal_map.get('youtube', '')}k"
        fb_label = f"{nominal_map.get('facebook', '')}k"
        mla_label = f"{nominal_map.get('mla', '')}k"
        mob_label = f"{nominal_map.get('mobile', '')}k"
        prev_label = f"{nominal_map.get('preview', '')}k"
        expected_delivery_fragments = [
            f"`{yt_label}` YouTube",
            f"`{mob_label}` mobile preview",
            f"`{prev_label}` 360p preview",
        ]
        if fb_label == mla_label:
            expected_delivery_fragments.append(f"`{mla_label}` Facebook & MLA")
        else:
            expected_delivery_fragments.append(f"`{fb_label}` Facebook")
            expected_delivery_fragments.append(f"`{mla_label}` MLA")
        for frag in expected_delivery_fragments:
            if frag not in delivery_line:
                findings.append(
                    f"Audio Delivery bullet missing '{frag}' in "
                    "STANDARDS_AND_ARCHITECTURE.md"
                )

    # Verify Makefile TEMP_PINNED_WAIVER_FLAGS count matches inventory markdown.
    if makefile_text is None:
        makefile_text = MAKEFILE_PATH.read_text(encoding="utf-8")
    pinned_waivers = parse_makefile_temp_waivers(makefile_text)
    waiver_count_match = re.search(
        r"with\s+(\d+)\s+temporary\s+non-Ch01\s+line-count\s+waivers?",
        markdown_text,
    )
    if not waiver_count_match:
        findings.append(
            "Missing temporary non-Ch01 line-count waiver count in "
            "STANDARDS_AND_ARCHITECTURE.md"
        )
    else:
        doc_waiver_count = int(waiver_count_match.group(1))
        if doc_waiver_count != len(pinned_waivers):
            findings.append(
                f"Temporary non-Ch01 waiver count drift: inventory reports "
                f"{doc_waiver_count}, but Makefile TEMP_PINNED_WAIVER_FLAGS pins "
                f"{len(pinned_waivers)}"
            )

    return findings


def test_standards_inventory_referenced_paths_exist() -> None:
    md = INVENTORY_PATH.read_text(encoding="utf-8")
    missing = find_missing_repo_paths(md, REPO_ROOT)
    assert missing == [], f"Missing repo paths in inventory: {missing}"


def test_standards_inventory_matches_contract_and_waiver_pin() -> None:
    md = INVENTORY_PATH.read_text(encoding="utf-8")
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert not RETIRED_WAIVER_PIN_PATH.exists(), (
        "Retired pipeline/ch01_waiver_pin.blood must remain deleted"
    )
    assert parse_makefile_temp_waivers(MAKEFILE_PATH.read_text(encoding="utf-8")) == []
    findings = find_contract_and_waiver_drift(md, contract, True)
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

    # 5. Stale Makefile temporary waiver count is caught
    stale_waiver_count_md = clean_md.replace(
        "with 0 temporary non-Ch01 line-count waivers",
        "with 1 temporary non-Ch01 line-count waiver",
        1,
    )
    assert stale_waiver_count_md != clean_md
    waiver_count_findings = find_contract_and_waiver_drift(
        stale_waiver_count_md, contract, True
    )
    assert any("waiver count" in f.lower() for f in waiver_count_findings)

    # 6. Audio tier contract drift (MLA bitrate/min) is caught
    bad_audio_contract = copy.deepcopy(contract)
    bad_audio_contract["audio"]["a1_aac_delivery"]["mla_bitrate"] = "192k"
    bad_audio_contract["audio"]["a1_aac_delivery"]["mla_min_bitrate_kbps"] = 128
    audio_contract_findings = find_contract_and_waiver_drift(
        clean_md, bad_audio_contract, True
    )
    assert any(
        "mla" in f.lower() and "nominal" in f.lower() for f in audio_contract_findings
    )
    assert any(
        "mla" in f.lower() and "min" in f.lower() for f in audio_contract_findings
    )

    # 7. Audio tier inventory markdown drift (MLA tier) is caught
    stale_audio_md = clean_md.replace(
        "`256k` Facebook & MLA", "`192k` Facebook & MLA", 1
    )
    assert stale_audio_md != clean_md
    audio_md_findings = find_contract_and_waiver_drift(stale_audio_md, contract, True)
    assert any("mla" in f.lower() for f in audio_md_findings)
