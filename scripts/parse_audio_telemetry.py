#!/usr/bin/env python3
"""Fail-closed audio telemetry JSON parser for Makefile QC hooks."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from vlm_io import read_bounded_json_file  # noqa: E402

MAX_TELEMETRY_JSON_BYTES = 1 * 1024 * 1024

REQUIRED_FIELDS: tuple[str, ...] = (
    "standard",
    "ebu_r128_compliant",
    "resampler",
    "resampler_precision",
    "pre_aac_true_peak_dbtp",
    "speech_separation_db",
)

PLATFORM_BLOCK_MAP: dict[str, str] = {
    "youtube": "youtube_post_aac",
    "facebook": "facebook_post_aac",
    "mla": "mla_post_aac",
    "mobile": "mobile_post_aac",
    "mobile_preview": "mobile_post_aac",
    "mobile_preview_720p": "mobile_post_aac",
    "preview": "preview_post_aac",
    "preview_360p15": "preview_post_aac",
}


def parse_audio_telemetry(data: Any, platform: str) -> str:
    """Validate audio telemetry JSON payload and format tab-separated QC fields."""
    if not isinstance(data, dict):
        raise ValueError("ERROR [AUDIO_TELEMETRY_JSON]: payload must be a JSON object")

    missing = [
        k for k in REQUIRED_FIELDS if k not in data or data[k] is None or data[k] == ""
    ]
    if missing:
        raise ValueError("ERROR [AUDIO_TELEMETRY_FIELDS]: missing " + ",".join(missing))

    ebu_raw = data["ebu_r128_compliant"]
    if ebu_raw is True:
        ebu = "true"
    elif ebu_raw is False:
        ebu = "false"
    else:
        raise ValueError(
            "ERROR [AUDIO_TELEMETRY_FIELDS]: ebu_r128_compliant must be boolean"
        )

    pkey = PLATFORM_BLOCK_MAP.get(platform, f"{platform}_post_aac")
    has_platform_blocks = any(k.endswith("_post_aac") for k in data)
    pblk = data.get(pkey)
    if has_platform_blocks and not isinstance(pblk, dict):
        raise ValueError(
            f"ERROR [AUDIO_TELEMETRY_PLATFORM]: platform block {pkey} "
            f"is null or missing for platform {platform}"
        )

    tbr = (
        pblk.get("target_bitrate_kbps")
        if has_platform_blocks and isinstance(pblk, dict)
        else data.get("target_bitrate_kbps")
    )
    tbr_s = "-" if (tbr is None or tbr == "") else str(tbr)

    return "\t".join(
        [
            str(data["standard"]),
            ebu,
            str(data["resampler"]),
            str(data["resampler_precision"]),
            str(data["pre_aac_true_peak_dbtp"]),
            str(data["speech_separation_db"]),
            tbr_s,
        ]
    )


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(
            "ERROR [AUDIO_TELEMETRY_ARGS]: usage: parse_audio_telemetry.py "
            "<telemetry.json> <platform>",
            file=sys.stderr,
        )
        return 2

    json_path, platform = Path(args[0]), args[1]
    try:
        data = read_bounded_json_file(
            json_path, MAX_TELEMETRY_JSON_BYTES, label="audio telemetry"
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR [AUDIO_TELEMETRY_JSON]: {exc}", file=sys.stderr)
        return 2

    try:
        line = parse_audio_telemetry(data, platform)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
