"""Strict YAML subset parser for GitHub Actions workflow tests."""

from __future__ import annotations

import re
from typing import Any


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
