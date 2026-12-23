#!/usr/bin/env python3
"""Shared utilities for Aurelia Ultra Cinematic Bedrock Shader build tooling."""

from __future__ import annotations

import hashlib
import json
import re
import struct
import subprocess
import uuid
import zlib
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = REPO_ROOT / "source"
PACK_DIR = REPO_ROOT / "pack"
BUILD_DIR = REPO_ROOT / "build"
DIST_DIR = REPO_ROOT / "dist"

ALLOWED_PROFILE_IDS = (
    "potato",
    "thermal_safe",
    "low",
    "balanced",
    "high",
    "ultra",
    "cinematic",
)

UUID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)


def safe_resolve_under(base_dir: Path, target: Path) -> Path:
    """Resolve target and assert it resides strictly within base_dir without symlink escape."""
    base_resolved = base_dir.resolve()
    target_resolved = target.resolve()
    try:
        target_resolved.relative_to(base_resolved)
    except ValueError as exc:
        raise ValueError(
            f"Path traversal rejected: {target} resolves outside {base_dir}"
        ) from exc
    return target_resolved


def read_json(path: Path) -> Any:
    """Read UTF-8 JSON file."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json_deterministic(path: Path, data: Any) -> None:
    """Write deterministic UTF-8 JSON with stable formatting and trailing newline."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(data, indent=2, ensure_ascii=True) + "\n"
    path.write_text(content, encoding="utf-8")


def load_pack_meta() -> dict[str, Any]:
    """Load source/common/pack_meta.json."""
    return read_json(SOURCE_DIR / "common" / "pack_meta.json")


def load_quality_profiles() -> tuple[str, list[dict[str, Any]]]:
    """Return (default_profile_id, profiles_list)."""
    data = read_json(SOURCE_DIR / "settings" / "quality_profiles.json")
    return data["default_profile"], data["profiles"]


def get_profile_map() -> dict[str, dict[str, Any]]:
    """Return profile dict keyed by profile id."""
    _, profiles = load_quality_profiles()
    return {p["id"]: p for p in profiles}


def is_valid_uuid(value: str) -> bool:
    """Validate lowercase canonical RFC-4122 UUID string."""
    return bool(isinstance(value, str) and UUID_RE.match(value))


def derive_uuids(meta: dict[str, Any], standalone_profile: str | None = None) -> tuple[str, str]:
    """Return deterministic, unique (header_uuid, module_uuid) pair."""
    if standalone_profile is None:
        return meta["header_uuid"], meta["module_uuid"]
    ns = uuid.UUID(meta["uuid_namespace"])
    header_uuid = str(uuid.uuid5(ns, f"{meta['slug']}:{standalone_profile}:header"))
    module_uuid = str(uuid.uuid5(ns, f"{meta['slug']}:{standalone_profile}:module"))
    return header_uuid, module_uuid


def get_git_short_sha(repo_root: Path = REPO_ROOT) -> str:
    """Return short Git commit SHA if inside a repository, otherwise 'local'."""
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "--short=8", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        if result.returncode == 0:
            sha = result.stdout.strip()
            if re.match(r"^[0-9a-f]{7,12}$", sha):
                return sha
    except (OSError, subprocess.SubprocessError):
        pass
    return "local"


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def write_rgba_png(path: Path, width: int, height: int, rgba_rows: list[bytes]) -> None:
    """Write a deterministic RGBA PNG file using Python standard library only."""
    if len(rgba_rows) != height:
        raise ValueError(f"Expected {height} rows, got {len(rgba_rows)}")
    expected_row_len = width * 4
    raw = bytearray()
    for row in rgba_rows:
        if len(row) != expected_row_len:
            raise ValueError(f"Row length {len(row)} != {expected_row_len}")
        raw.append(0)  # Filter type 0 (None)
        raw.extend(row)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    compressed = zlib.compress(bytes(raw), level=6)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png_bytes)


def clamp_byte(value: float) -> int:
    """Clamp numeric value into 0..255 integer range."""
    return max(0, min(255, int(round(value))))


def clamp_float(value: float, low: float, high: float) -> float:
    """Clamp floating point number and round to 4 decimal places for deterministic JSON."""
    return round(max(low, min(high, value)), 4)
