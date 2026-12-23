#!/usr/bin/env python3
"""Deterministic, path-traversal-safe packager for .mcpack, .zip, source archive, and checksums."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path
from typing import Any

from build_pack import build_combined_pack, build_standalone_profile
from common import (
    ALLOWED_PROFILE_IDS,
    BUILD_DIR,
    DIST_DIR,
    PACK_DIR,
    REPO_ROOT,
    get_git_short_sha,
    load_pack_meta,
    read_json,
    safe_resolve_under,
    sha256_file,
    write_json_deterministic,
)

FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)
SOURCE_ARCHIVE_ITEMS = (
    "README.md",
    "LICENSE",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "source",
    "benchmarks",
    "tools",
    "tests",
    "docs",
    ".github",
)


def _add_file_deterministic(zf: zipfile.ZipFile, base_dir: Path, file_path: Path, arc_prefix: str = "") -> None:
    if file_path.is_symlink():
        raise ValueError(f"Refusing to archive symlink: {file_path}")
    resolved = safe_resolve_under(base_dir, file_path)
    rel = resolved.relative_to(base_dir.resolve()).as_posix()
    if rel.startswith("/") or ".." in Path(rel).parts:
        raise ValueError(f"Unsafe archive path: {rel}")
    arcname = f"{arc_prefix}/{rel}" if arc_prefix else rel
    info = zipfile.ZipInfo(filename=arcname, date_time=FIXED_ZIP_TIME)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    zf.writestr(info, resolved.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)


def create_pack_archive(source_dir: Path, dest_path: Path) -> Path:
    """Create a deterministic ZIP/.mcpack archive with manifest.json at archive root."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(p for p in source_dir.rglob("*") if p.is_file() or p.is_symlink()):
            _add_file_deterministic(zf, source_dir, file_path)
    return dest_path


def create_source_archive(dest_path: Path, root_folder_name: str) -> Path:
    """Create a deterministic source archive excluding build/, dist/, pack/, and caches."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item_name in SOURCE_ARCHIVE_ITEMS:
            item_path = REPO_ROOT / item_name
            if not item_path.exists():
                continue
            if item_path.is_file():
                _add_file_deterministic(zf, REPO_ROOT, item_path, arc_prefix=root_folder_name)
            elif item_path.is_dir():
                for fp in sorted(p for p in item_path.rglob("*") if p.is_file() or p.is_symlink()):
                    if "__pycache__" in fp.parts or fp.suffix == ".pyc":
                        continue
                    _add_file_deterministic(zf, REPO_ROOT, fp, arc_prefix=root_folder_name)
    return dest_path


def package_artifacts(
    profiles_to_package: list[str],
    dist_dir: Path = DIST_DIR,
    build_id: str | None = None,
) -> dict[str, Any]:
    """Package combined pack, selected standalone profiles, source archive, checksums, and build_manifest."""
    meta = load_pack_meta()
    sha = build_id or get_git_short_sha(REPO_ROOT)
    version = meta["version_string"]
    pipeline = meta["target_pipeline"]
    base_prefix = f"{meta['slug']}-v{version}-{pipeline}-{sha}"

    dist_dir.mkdir(parents=True, exist_ok=True)
    # Clean previous packaged archives safely inside dist_dir
    for old in dist_dir.glob(f"{meta['slug']}-*"):
        if old.is_file():
            safe_resolve_under(dist_dir, old).unlink()

    build_combined_pack(PACK_DIR)

    artifacts: list[dict[str, Any]] = []

    def _record(path: Path, kind: str, profile_name: str, manifest_path: Path | None = None) -> None:
        entry: dict[str, Any] = {
            "filename": path.name,
            "kind": kind,
            "profile": profile_name,
            "size_bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        if manifest_path and manifest_path.is_file():
            m = read_json(manifest_path)
            entry["header_uuid"] = m["header"]["uuid"]
            entry["module_uuid"] = m["modules"][0]["uuid"]
        artifacts.append(entry)

    # 1. Combined all-subpacks .mcpack and .zip
    comb_mcpack = create_pack_archive(PACK_DIR, dist_dir / f"{base_prefix}-all-profiles.mcpack")
    comb_zip = create_pack_archive(PACK_DIR, dist_dir / f"{base_prefix}-all-profiles.zip")
    _record(comb_mcpack, "mcpack", "all-profiles", PACK_DIR / "manifest.json")
    _record(comb_zip, "zip", "all-profiles", PACK_DIR / "manifest.json")

    # 2. Standalone per-profile .mcpack and .zip
    for pid in profiles_to_package:
        staged_dir = build_standalone_profile(pid, BUILD_DIR / "profiles")
        mcpack_path = create_pack_archive(staged_dir, dist_dir / f"{base_prefix}-{pid}.mcpack")
        zip_path = create_pack_archive(staged_dir, dist_dir / f"{base_prefix}-{pid}.zip")
        _record(mcpack_path, "mcpack", pid, staged_dir / "manifest.json")
        _record(zip_path, "zip", pid, staged_dir / "manifest.json")

    # 3. Source archive
    src_zip = create_source_archive(dist_dir / f"{base_prefix}-source.zip", root_folder_name=base_prefix)
    _record(src_zip, "source_archive", "source")

    # 4. SHA256SUMS.txt
    sums_lines = [f"{a['sha256']}  {a['filename']}" for a in sorted(artifacts, key=lambda x: x["filename"])]
    (dist_dir / "SHA256SUMS.txt").write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    # 5. build_manifest.json
    build_manifest = {
        "project_name": meta["project_name"],
        "slug": meta["slug"],
        "version": version,
        "min_engine_version": ".".join(str(x) for x in meta["min_engine_version"]),
        "target_pipeline": pipeline,
        "fallback_pipeline": meta["fallback_pipeline"],
        "build_id": sha,
        "default_profile": meta["default_profile"],
        "packaged_profiles": profiles_to_package,
        "artifacts": artifacts,
    }
    write_json_deterministic(dist_dir / "build_manifest.json", build_manifest)
    return build_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Package Aurelia Bedrock Shader .mcpack and .zip artifacts")
    parser.add_argument(
        "--profile",
        choices=ALLOWED_PROFILE_IDS,
        default=None,
        help="Package combined pack plus one standalone quality profile",
    )
    parser.add_argument(
        "--all-profiles",
        action="store_true",
        help="Package combined pack plus all standalone quality profiles",
    )
    parser.add_argument("--dist-dir", type=Path, default=DIST_DIR, help="Output directory")
    parser.add_argument("--build-id", type=str, default=None, help="Optional build/commit identifier")
    args = parser.parse_args()

    if args.all_profiles:
        selected = list(ALLOWED_PROFILE_IDS)
    elif args.profile:
        selected = [args.profile]
    else:
        selected = ["balanced"]

    manifest = package_artifacts(selected, dist_dir=args.dist_dir, build_id=args.build_id)
    print(f"Packaged {len(manifest['artifacts'])} artifacts into {args.dist_dir} (build_id={manifest['build_id']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
