#!/usr/bin/env python3
"""Generate valid Minecraft: Bedrock Edition manifest.json files."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import (
    ALLOWED_PROFILE_IDS,
    PACK_DIR,
    derive_uuids,
    load_pack_meta,
    load_quality_profiles,
    write_json_deterministic,
)


def build_manifest_dict(
    meta: dict[str, Any],
    profiles: list[dict[str, Any]],
    standalone_profile: str | None = None,
) -> dict[str, Any]:
    """Construct a Bedrock format_version 2 resource pack manifest."""
    if standalone_profile is not None and standalone_profile not in ALLOWED_PROFILE_IDS:
        raise ValueError(f"Unsupported profile id: {standalone_profile}")

    header_uuid, module_uuid = derive_uuids(meta, standalone_profile)
    profile_lookup = {p["id"]: p for p in profiles}

    if standalone_profile is None:
        pack_name = meta["project_name"]
        pack_desc = (
            f"{meta['description']} Default profile: Balanced. "
            "Use Resource Pack Settings (gear icon) to choose quality tier."
        )
    else:
        prof = profile_lookup[standalone_profile]
        pack_name = f"{meta['project_name']} [{prof['display_name']}]"
        pack_desc = f"{prof['intended_use']} ({meta['target_pipeline']}; vanilla fallback included)."

    manifest: dict[str, Any] = {
        "format_version": 2,
        "header": {
            "name": pack_name,
            "description": pack_desc,
            "uuid": header_uuid,
            "version": list(meta["version"]),
            "min_engine_version": list(meta["min_engine_version"]),
        },
        "modules": [
            {
                "description": "Vibrant Visuals PBR and RenderDragon fallback visual resources",
                "type": "resources",
                "uuid": module_uuid,
                "version": list(meta["version"]),
            }
        ],
        "capabilities": list(meta["capabilities"]),
        "metadata": {
            "authors": [meta["author"]],
            "license": meta["license"],
        },
    }

    if standalone_profile is None:
        ordered = sorted(profiles, key=lambda p: p["memory_tier"])
        manifest["subpacks"] = [
            {
                "folder_name": prof["id"],
                "name": prof["display_name"],
                "memory_tier": int(prof["memory_tier"]),
            }
            for prof in ordered
        ]

    return manifest


def write_manifest(output_path: Path, standalone_profile: str | None = None) -> dict[str, Any]:
    """Generate and write manifest.json to output_path."""
    meta = load_pack_meta()
    _, profiles = load_quality_profiles()
    manifest = build_manifest_dict(meta, profiles, standalone_profile=standalone_profile)
    write_json_deterministic(output_path, manifest)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Bedrock manifest.json")
    parser.add_argument(
        "--output",
        type=Path,
        default=PACK_DIR / "manifest.json",
        help="Destination path for manifest.json",
    )
    parser.add_argument(
        "--profile",
        choices=ALLOWED_PROFILE_IDS,
        default=None,
        help="Generate standalone manifest for a single quality profile",
    )
    args = parser.parse_args()
    write_manifest(args.output, standalone_profile=args.profile)
    print(f"Generated manifest: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
