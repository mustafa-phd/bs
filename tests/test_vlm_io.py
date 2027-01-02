"""Unit and security tests for scripts/vlm_io.py and vlm_scorer O_NOFOLLOW IO."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import vlm_io  # noqa: E402
from vlm_test_helpers import load_vlm_scorer  # noqa: E402

vlm_scorer = load_vlm_scorer()


def test_vlm_io_open_regular_nofollow_rejects_symlinks_dirs_and_oversized(
    tmp_path: Path,
) -> None:
    real_file = tmp_path / "real.json"
    real_file.write_text('{"ok":true}', encoding="utf-8")

    # Regular file succeeds
    assert vlm_io.read_bounded_json_file(real_file, 1024, label="test") == {"ok": True}

    # Symlink rejected via O_NOFOLLOW
    link_file = tmp_path / "link.json"
    os.symlink(real_file, link_file)
    with pytest.raises(ValueError, match="symlink not allowed"):
        vlm_io.open_regular_nofollow_bytes(link_file, 1024, label="manifest")
    with pytest.raises(ValueError, match="symlink not allowed"):
        vlm_io.read_bounded_json_file(link_file, 1024, label="cache record")

    # Directory (non-regular file) rejected via fstat S_ISREG
    sub = tmp_path / "subdir"
    sub.mkdir()
    with pytest.raises(ValueError, match="not a regular file"):
        vlm_io.open_regular_nofollow_bytes(sub, 1024, label="dir")

    # Oversized file rejected via byte cap
    big = tmp_path / "big.json"
    big.write_bytes(b"{" + b" " * 256 + b"}")
    with pytest.raises(ValueError, match="exceeds byte cap"):
        vlm_io.read_bounded_json_file(big, 64, label="big")


def test_vlm_io_sha256_and_l2_normalize(tmp_path: Path) -> None:
    payload = b"bloodshot-vlm-io-chunk-test" * 100
    f = tmp_path / "blob.bin"
    f.write_bytes(payload)
    assert vlm_io.sha256_file_chunked(f, chunk_size=32) == hashlib.sha256(
        payload
    ).hexdigest()

    assert vlm_io.l2_normalize([3.0, 4.0]) == [0.6, 0.8]
    assert vlm_io.l2_normalize([0.0, 0.0, 0.0]) == [0.0, 0.0, 0.0]
    assert vlm_io.l2_normalize([1e-15, -1e-15]) == [0.0, 0.0]


def test_vlm_io_resolve_contained_path_rejects_escape_and_symlink(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="escapes repo-root"):
        vlm_io.resolve_contained_path("../outside.json", str(repo), label="manifest")

    inside_link = repo / "link.json"
    os.symlink(outside, inside_link)
    with pytest.raises(ValueError, match="escapes repo-root|symlink"):
        vlm_io.resolve_contained_path("link.json", str(repo), label="manifest")


def test_vlm_scorer_rejects_symlinked_manifest_and_cache_json_via_nofollow(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # 1. Direct _read_bounded_json_file rejects symlinked cache and manifest JSON
    target_json = tmp_path / "target.json"
    target_json.write_text(json.dumps({"items": []}), encoding="utf-8")
    sym_manifest = tmp_path / "sym_manifest.json"
    os.symlink(target_json, sym_manifest)

    with pytest.raises(ValueError, match="symlink not allowed"):
        vlm_scorer._read_bounded_json_file(
            str(sym_manifest), vlm_scorer.MAX_MANIFEST_JSON_BYTES, label="manifest"
        )

    # 2. run_batch rejects symlinked manifest JSON fail-closed (exit code 1)
    args = argparse.Namespace(
        manifest_batch=str(sym_manifest),
        cache_dir="",
        repo_root=str(tmp_path),
        seed=20261230,
        json=True,
    )
    rc = vlm_scorer.run_batch(args)
    assert rc == 1
    assert "symlink" in capsys.readouterr().err.lower()

    # 3. _load_cached_record rejects symlinked cache JSON file
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    mv = vlm_scorer.OFFLINE_MODEL_VERSION
    sha = "a" * 64
    real_rec = tmp_path / "real_cache.json"
    real_rec.write_text(
        json.dumps({
            "model_version": mv,
            "image_sha256": sha,
            "embedding": [0.1, 0.2],
            "stats": {},
        }),
        encoding="utf-8",
    )
    cache_file = Path(vlm_scorer._cache_path(str(cache_dir), mv, sha))
    os.symlink(real_rec, cache_file)
    with pytest.raises(ValueError, match="symlink not allowed"):
        vlm_scorer._load_cached_record(str(cache_dir), mv, sha, repo_root=str(tmp_path))
    with pytest.raises(ValueError, match="symlink not allowed"):
        vlm_scorer._load_cached_record(str(cache_dir), mv, sha, repo_root=None)


def test_vlm_io_fifo_nonblock_and_sha256_hardening(tmp_path: Path) -> None:
    fifo_path = tmp_path / "pipe.fifo"
    os.mkfifo(fifo_path)

    # Both open_regular_nofollow_bytes and sha256_file_chunked reject FIFOs fast
    with pytest.raises(ValueError, match="not a regular file"):
        vlm_io.open_regular_nofollow_bytes(fifo_path, 1024, label="fifo")
    with pytest.raises(ValueError, match="not a regular file"):
        vlm_io.sha256_file_chunked(fifo_path, label="fifo")

    # sha256_file_chunked rejects symlinks and enforces max_bytes
    real_file = tmp_path / "data.bin"
    real_file.write_bytes(b"0123456789abcdef")
    sym_file = tmp_path / "sym.bin"
    os.symlink(real_file, sym_file)
    with pytest.raises(ValueError, match="symlink not allowed"):
        vlm_io.sha256_file_chunked(sym_file, label="image")
    with pytest.raises(ValueError, match="exceeds byte cap"):
        vlm_io.sha256_file_chunked(real_file, max_bytes=8, label="image")


def test_vlm_io_atomic_write_uses_unpredictable_temp_and_cleans_up_on_error(
    tmp_path: Path,
) -> None:
    dst = tmp_path / "cache.json"
    vlm_io.atomic_write_text(dst, '{"ok":1}', prefix=".cache_")
    assert dst.read_text(encoding="utf-8") == '{"ok":1}'
    assert list(tmp_path.glob("*.tmp.*")) == []
    assert [p.name for p in tmp_path.iterdir()] == ["cache.json"]

    # Error inside open_atomic_temp_writer cleans up the unpredictable temp file
    seen_tmp = ""
    with pytest.raises(RuntimeError, match="boom"):
        with vlm_io.open_atomic_temp_writer(dst, prefix=".abort_") as (f, tmp_p):
            seen_tmp = tmp_p
            assert f".tmp.{os.getpid()}" not in tmp_p
            f.write(b"partial")
            raise RuntimeError("boom")
    assert seen_tmp and not Path(seen_tmp).exists()
    assert dst.read_text(encoding="utf-8") == '{"ok":1}'


def test_open_regular_nofollow_reader_enforces_nofollow_fstat_and_cap(
    tmp_path: Path,
) -> None:
    real_file = tmp_path / "data.bin"
    real_file.write_bytes(b"bloodshot-fd-test")

    with vlm_io.open_regular_nofollow_reader(real_file, 1024, label="image") as fp:
        assert fp.fileno() >= 0
        assert fp.read() == b"bloodshot-fd-test"
    assert fp.closed

    link_file = tmp_path / "link.bin"
    os.symlink(real_file, link_file)
    with pytest.raises(ValueError, match="symlink not allowed"):
        with vlm_io.open_regular_nofollow_reader(link_file, 1024, label="image"):
            pass

    fifo = tmp_path / "pipe.fifo"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="not a regular file"):
        with vlm_io.open_regular_nofollow_reader(fifo, 1024, label="image"):
            pass

    with pytest.raises(ValueError, match="exceeds byte cap"):
        with vlm_io.open_regular_nofollow_reader(real_file, 4, label="image"):
            pass

    with pytest.raises(FileNotFoundError):
        with vlm_io.open_regular_nofollow_reader(
            tmp_path / "missing.png", 1024, label="image"
        ):
            pass


def test_encode_image_visual_features_uses_nofollow_fd_not_raw_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image
    import vlm_scorer_features as features

    img_path = tmp_path / "plate.png"
    Image.new("RGB", (64, 64), (80, 120, 160)).save(img_path, format="PNG")

    seen_targets: list[object] = []
    real_open = Image.open

    def _spy_open(fp: object, *args: object, **kwargs: object) -> Image.Image:
        seen_targets.append(fp)
        return real_open(fp, *args, **kwargs)  # type: ignore[arg-type]

    class _FakeRuntime:
        def encode_image_pil(self, _rgb: Image.Image) -> list[float]:
            return [1.0, 0.0]

    monkeypatch.setattr(Image, "open", _spy_open)
    monkeypatch.setattr(features, "get_runtime", lambda _root=None: _FakeRuntime())

    rec = features.encode_image_visual_features(
        str(img_path), "a" * 64, "siglip-test", repo_root=str(tmp_path)
    )
    assert rec["embedding"] == [1.0, 0.0]
    assert len(seen_targets) == 1
    target = seen_targets[0]
    assert not isinstance(target, (str, bytes, os.PathLike))
    assert hasattr(target, "fileno")

    # Symlink and directory are rejected atomically without reaching Image.open
    sym_img = tmp_path / "sym_plate.png"
    os.symlink(img_path, sym_img)
    with pytest.raises(ValueError, match="symlink not allowed"):
        features.encode_image_visual_features(str(sym_img), "a" * 64, "siglip-test")

    dir_img = tmp_path / "dir_plate.png"
    dir_img.mkdir()
    with pytest.raises(ValueError, match="not a regular file"):
        features.encode_image_visual_features(str(dir_img), "a" * 64, "siglip-test")

    assert len(seen_targets) == 1

