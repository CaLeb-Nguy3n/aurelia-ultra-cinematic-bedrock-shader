#!/usr/bin/env python3
"""Static validator for Aurelia Ultra Cinematic Bedrock Shader source, pack, and archives."""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

from common import (
    ALLOWED_PROFILE_IDS,
    DIST_DIR,
    PACK_DIR,
    REPO_ROOT,
    SOURCE_DIR,
    is_valid_uuid,
    load_pack_meta,
    read_json,
    sha256_file,
)

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
ALLOWED_MANIFEST_TOP_KEYS = {
    "format_version",
    "header",
    "modules",
    "capabilities",
    "subpacks",
    "metadata",
    "dependencies",
}
ALLOWED_HEADER_KEYS = {
    "name",
    "description",
    "uuid",
    "version",
    "min_engine_version",
}
ALLOWED_MODULE_KEYS = {"description", "type", "uuid", "version"}
ALLOWED_SUBPACK_KEYS = {"folder_name", "name", "memory_tier"}
SAFE_REL_PATH_RE = re.compile(r"^[A-Za-z0-9._/\-]+$")


class ValidationCollector:
    """Collect errors and warnings during static validation."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def _check_version_triplet(val: Any, label: str, collector: ValidationCollector) -> None:
    if not (isinstance(val, list) and len(val) == 3 and all(isinstance(x, int) and x >= 0 for x in val)):
        collector.error(f"{label} must be a 3-integer version list, got: {val!r}")


def validate_manifest_file(
    manifest_path: Path,
    collector: ValidationCollector,
    seen_uuids: set[str] | None = None,
    expect_subpacks: bool | None = None,
) -> dict[str, Any] | None:
    """Validate a Bedrock manifest.json file and record UUIDs."""
    if not manifest_path.is_file():
        collector.error(f"Missing manifest: {manifest_path}")
        return None
    try:
        data = read_json(manifest_path)
    except (OSError, json.JSONDecodeError) as exc:
        collector.error(f"Invalid JSON in {manifest_path}: {exc}")
        return None

    if not isinstance(data, dict):
        collector.error(f"Manifest root must be object: {manifest_path}")
        return None

    extra_top = set(data.keys()) - ALLOWED_MANIFEST_TOP_KEYS
    if extra_top:
        collector.error(f"Unsupported top-level manifest fields in {manifest_path}: {sorted(extra_top)}")

    if data.get("format_version") != 2:
        collector.error(f"Expected format_version == 2 in {manifest_path}, got {data.get('format_version')!r}")

    header = data.get("header")
    if not isinstance(header, dict):
        collector.error(f"Missing or invalid header in {manifest_path}")
        return data

    extra_hdr = set(header.keys()) - ALLOWED_HEADER_KEYS
    if extra_hdr:
        collector.error(f"Unsupported header fields in {manifest_path}: {sorted(extra_hdr)}")

    for req in ("name", "description", "uuid", "version", "min_engine_version"):
        if req not in header:
            collector.error(f"Missing header.{req} in {manifest_path}")

    h_uuid = header.get("uuid", "")
    if not is_valid_uuid(h_uuid):
        collector.error(f"Invalid header.uuid in {manifest_path}: {h_uuid!r}")
    _check_version_triplet(header.get("version"), f"{manifest_path}:header.version", collector)
    _check_version_triplet(
        header.get("min_engine_version"), f"{manifest_path}:header.min_engine_version", collector
    )

    local_uuids = {h_uuid}
    if seen_uuids is not None:
        if h_uuid in seen_uuids:
            collector.error(f"Duplicate header.uuid across manifests: {h_uuid}")
        seen_uuids.add(h_uuid)

    modules = data.get("modules")
    if not isinstance(modules, list) or len(modules) == 0:
        collector.error(f"Manifest must define at least one module: {manifest_path}")
    else:
        for idx, mod in enumerate(modules):
            if not isinstance(mod, dict):
                collector.error(f"Module {idx} is not an object in {manifest_path}")
                continue
            extra_mod = set(mod.keys()) - ALLOWED_MODULE_KEYS
            if extra_mod:
                collector.error(f"Unsupported module fields in {manifest_path}: {sorted(extra_mod)}")
            if mod.get("type") != "resources":
                collector.error(f"Expected module[{idx}].type == 'resources' in {manifest_path}")
            m_uuid = mod.get("uuid", "")
            if not is_valid_uuid(m_uuid):
                collector.error(f"Invalid module[{idx}].uuid in {manifest_path}: {m_uuid!r}")
            if m_uuid in local_uuids:
                collector.error(f"Duplicate UUID inside {manifest_path}: {m_uuid}")
            local_uuids.add(m_uuid)
            if seen_uuids is not None:
                if m_uuid in seen_uuids:
                    collector.error(f"Duplicate module.uuid across manifests: {m_uuid}")
                seen_uuids.add(m_uuid)
            _check_version_triplet(mod.get("version"), f"{manifest_path}:modules[{idx}].version", collector)

    caps = data.get("capabilities", [])
    if "pbr" not in caps:
        collector.error(f"Manifest missing required 'pbr' capability for Vibrant Visuals: {manifest_path}")

    subpacks = data.get("subpacks")
    if expect_subpacks is True and not isinstance(subpacks, list):
        collector.error(f"Combined pack manifest must define subpacks: {manifest_path}")
    if isinstance(subpacks, list):
        seen_folders: set[str] = set()
        seen_tiers: set[int] = set()
        for sp in subpacks:
            extra_sp = set(sp.keys()) - ALLOWED_SUBPACK_KEYS
            if extra_sp:
                collector.error(f"Unsupported subpack fields in {manifest_path}: {sorted(extra_sp)}")
            folder = sp.get("folder_name", "")
            tier = sp.get("memory_tier")
            if folder in seen_folders:
                collector.error(f"Duplicate subpack folder_name '{folder}' in {manifest_path}")
            seen_folders.add(folder)
            if not isinstance(tier, int) or tier < 0:
                collector.error(f"Invalid subpack memory_tier for '{folder}': {tier!r}")
            elif tier in seen_tiers:
                collector.error(f"Duplicate subpack memory_tier {tier} in {manifest_path}")
            else:
                seen_tiers.add(tier)
    return data


def _collect_identifiers(pack_dir: Path, subdir: str, root_key: str, collector: ValidationCollector) -> set[str]:
    ids: set[str] = set()
    folder = pack_dir / subdir
    if not folder.is_dir():
        collector.error(f"Missing required directory: {folder}")
        return ids
    for path in sorted(folder.glob("*.json")):
        try:
            doc = read_json(path)
        except (OSError, json.JSONDecodeError) as exc:
            collector.error(f"Invalid JSON in {path}: {exc}")
            continue
        obj = doc.get(root_key)
        if not isinstance(obj, dict):
            collector.error(f"Missing '{root_key}' in {path}")
            continue
        ident = obj.get("description", {}).get("identifier")
        if not isinstance(ident, str) or ":" not in ident:
            collector.error(f"Missing or non-namespaced identifier in {path}")
            continue
        if ident in ids:
            collector.error(f"Duplicate identifier '{ident}' in {folder}")
        ids.add(ident)
    return ids


def validate_pack_directory(
    pack_dir: Path,
    collector: ValidationCollector,
    seen_uuids: set[str] | None = None,
    expect_subpacks: bool = True,
) -> None:
    """Validate full Bedrock pack structure, JSON syntax, PNGs, and cross-references."""
    if not pack_dir.is_dir():
        collector.error(f"Pack directory does not exist: {pack_dir}")
        return

    manifest = validate_manifest_file(
        pack_dir / "manifest.json",
        collector,
        seen_uuids=seen_uuids,
        expect_subpacks=expect_subpacks,
    )

    # Required top-level files
    required_files = [
        "manifest.json",
        "pack_icon.png",
        "texts/languages.json",
        "texts/en_US.lang",
        "shadows/global.json",
        "pbr/global.json",
        "local_lighting/local_lighting.json",
        "lighting/global.json",
        "textures/environment/sun.png",
        "textures/environment/moon_phases.png",
        "textures/environment/clouds.png",
        "textures/environment/end_sky.png",
        "textures/environment/water_caustics.png",
    ]
    for rel in required_files:
        if not (pack_dir / rel).is_file():
            collector.error(f"Missing required pack file: {pack_dir / rel}")

    # Validate every file path, JSON syntax, PNG magic, and ensure no raw GLSL leaked into pack
    seen_rel_lower: set[str] = set()
    for file_path in sorted(pack_dir.rglob("*")):
        if file_path.is_symlink():
            collector.error(f"Symlink forbidden inside pack: {file_path}")
            continue
        if file_path.is_dir():
            continue
        rel_str = file_path.relative_to(pack_dir).as_posix()
        if not SAFE_REL_PATH_RE.match(rel_str) or ".." in rel_str.split("/"):
            collector.error(f"Unsafe pack path: {rel_str}")
        low = rel_str.lower()
        if low in seen_rel_lower:
            collector.error(f"Case-insensitive duplicate path in pack: {rel_str}")
        seen_rel_lower.add(low)

        if file_path.suffix.lower() in {".glsl", ".hlsl", ".material", ".bin"}:
            collector.error(f"Loader-only shader/binary must not exist in vanilla pack: {rel_str}")
        elif file_path.suffix.lower() == ".json":
            try:
                read_json(file_path)
            except (OSError, json.JSONDecodeError) as exc:
                collector.error(f"Invalid JSON in {file_path}: {exc}")
        elif file_path.suffix.lower() == ".png":
            header = file_path.read_bytes()[:8]
            if header != PNG_MAGIC:
                collector.error(f"Invalid PNG header in {file_path}")

    # Collect identifiers and validate cross-references
    atmo_ids = _collect_identifiers(pack_dir, "atmospherics", "minecraft:atmosphere_settings", collector)
    cg_ids = _collect_identifiers(pack_dir, "color_grading", "minecraft:color_grading_settings", collector)
    water_ids = _collect_identifiers(pack_dir, "water", "minecraft:water_settings", collector)
    fog_ids = _collect_identifiers(pack_dir, "fogs", "minecraft:fog_settings", collector)

    # Lighting allows global.json + overworld_lighting.json sharing overworld identifier
    light_ids: set[str] = set()
    for lp in sorted((pack_dir / "lighting").glob("*.json")):
        doc = read_json(lp)
        ident = doc.get("minecraft:lighting_settings", {}).get("description", {}).get("identifier")
        if ident:
            light_ids.add(ident)
        else:
            collector.error(f"Missing lighting identifier in {lp}")

    # Verify water caustic texture references exist
    for wp in sorted((pack_dir / "water").glob("*.json")):
        doc = read_json(wp)
        tex = doc.get("minecraft:water_settings", {}).get("caustics", {}).get("texture")
        if tex:
            if not (pack_dir / f"{tex}.png").is_file():
                collector.error(f"Broken caustics texture reference '{tex}' in {wp}")

    # Verify texture_set MERS + Normal/Heightmap PNGs (and enforce normal XOR heightmap)
    for ts in sorted((pack_dir / "textures" / "blocks").rglob("*.texture_set.json")):
        doc = read_json(ts)
        tset = doc.get("minecraft:texture_set", {})
        if "normal" in tset and "heightmap" in tset:
            collector.error(
                f"Bedrock forbids both 'normal' and 'heightmap' in the same texture_set: {ts}"
            )
        for field in ("metalness_emissive_roughness_subsurface", "normal", "heightmap"):
            val = tset.get(field)
            if isinstance(val, str):
                png_path = ts.parent / f"{val}.png"
                if not png_path.is_file():
                    collector.error(f"Missing PBR PNG '{val}.png' referenced by {ts} ({field})")
                elif png_path.read_bytes()[:8] != PNG_MAGIC:
                    collector.error(f"Invalid PNG header in PBR asset {png_path}")

    # Verify client_biome cross-references
    biome_files = sorted((pack_dir / "biomes").glob("*.client_biome.json"))
    if not biome_files:
        collector.error(f"No client_biome JSON files found in {pack_dir / 'biomes'}")
    for bf in biome_files:
        doc = read_json(bf)
        comps = doc.get("minecraft:client_biome", {}).get("components", {})
        a_ref = comps.get("minecraft:atmosphere_identifier", {}).get("atmosphere_identifier")
        l_ref = comps.get("minecraft:lighting_identifier", {}).get("lighting_identifier")
        c_ref = comps.get("minecraft:color_grading_identifier", {}).get("color_grading_identifier")
        w_ref = comps.get("minecraft:water_identifier", {}).get("water_identifier")
        f_ref = comps.get("minecraft:fog_appearance", {}).get("fog_identifier")

        if a_ref not in atmo_ids:
            collector.error(f"Broken atmosphere_identifier '{a_ref}' in {bf}")
        if l_ref not in light_ids:
            collector.error(f"Broken lighting_identifier '{l_ref}' in {bf}")
        if c_ref not in cg_ids:
            collector.error(f"Broken color_grading_identifier '{c_ref}' in {bf}")
        if w_ref not in water_ids:
            collector.error(f"Broken water_identifier '{w_ref}' in {bf}")
        if f_ref not in fog_ids:
            collector.error(f"Broken fog_identifier '{f_ref}' in {bf}")

    # Verify subpack consistency
    if manifest and isinstance(manifest.get("subpacks"), list):
        manifest_folders = {sp["folder_name"] for sp in manifest["subpacks"]}
        subpacks_root = pack_dir / "subpacks"
        if not subpacks_root.is_dir():
            collector.error(f"Missing subpacks/ directory in {pack_dir}")
        else:
            disk_folders = {p.name for p in subpacks_root.iterdir() if p.is_dir()}
            missing = manifest_folders - disk_folders
            extra = disk_folders - manifest_folders
            if missing:
                collector.error(f"Manifest subpacks missing on disk: {sorted(missing)}")
            if extra:
                collector.error(f"Subpack folders on disk not listed in manifest: {sorted(extra)}")
            for folder_name in sorted(manifest_folders & disk_folders):
                sp_dir = subpacks_root / folder_name
                if not (sp_dir / "shadows" / "global.json").is_file():
                    collector.error(f"Subpack '{folder_name}' missing shadows/global.json override")
                if not any(sp_dir.rglob("*.json")):
                    collector.error(f"Subpack '{folder_name}' has no JSON override files")
                for sp_ts in sorted(sp_dir.rglob("*.texture_set.json")):
                    sp_doc = read_json(sp_ts)
                    sp_tset = sp_doc.get("minecraft:texture_set", {})
                    if "normal" in sp_tset and "heightmap" in sp_tset:
                        collector.error(f"Subpack texture_set defines both normal and heightmap: {sp_ts}")
                    for field in ("metalness_emissive_roughness_subsurface", "normal", "heightmap"):
                        val = sp_tset.get(field)
                        if isinstance(val, str) and not (sp_ts.parent / f"{val}.png").is_file():
                            collector.error(f"Subpack missing PBR PNG '{val}.png' referenced by {sp_ts}")


def validate_source_and_settings(collector: ValidationCollector) -> None:
    """Validate source/ JSON files, settings schema, version consistency, and reference GLSL."""
    for jp in sorted(SOURCE_DIR.rglob("*.json")):
        try:
            read_json(jp)
        except (OSError, json.JSONDecodeError) as exc:
            collector.error(f"Invalid JSON in source file {jp}: {exc}")

    meta = load_pack_meta()
    version_str = ".".join(str(x) for x in meta["version"])
    if meta.get("version_string") != version_str:
        collector.error(
            f"Version mismatch in pack_meta.json: version={meta['version']} vs version_string={meta.get('version_string')}"
        )

    changelog = REPO_ROOT / "CHANGELOG.md"
    if changelog.is_file():
        text = changelog.read_text(encoding="utf-8")
        if f"[{version_str}]" not in text:
            collector.warn(f"CHANGELOG.md does not mention release version [{version_str}]")

    qp = read_json(SOURCE_DIR / "settings" / "quality_profiles.json")
    schema = read_json(SOURCE_DIR / "settings" / "settings_schema.json")
    profile_ids = [p["id"] for p in qp["profiles"]]
    if tuple(profile_ids) != ALLOWED_PROFILE_IDS:
        collector.error(f"quality_profiles.json ids {profile_ids} != {list(ALLOWED_PROFILE_IDS)}")
    if qp["default_profile"] != "balanced":
        collector.error(f"Default profile must be 'balanced', got {qp['default_profile']!r}")

    # Verify every pack_json_override setting maps to a real profile/shadow key
    sample_profile = qp["profiles"][0]
    for entry in schema["settings"]:
        if entry["mechanism"] == "pack_json_override":
            key = entry["key"]
            if key not in sample_profile and key not in {"shadow_style", "shadow_texel_size"}:
                collector.error(f"Exposed setting '{key}' is not backed by quality_profiles/shadows data")

    # Validate benchmark capture CSV schemas
    from calibrate_benchmarks import BENCHMARKS_DIR, load_benchmark_rows

    _, bench_errors = load_benchmark_rows(BENCHMARKS_DIR / "device_logs")
    for berr in bench_errors:
        collector.error(f"Benchmark CSV schema error: {berr}")

    # Static GLSL syntax/safety check on loader_reference/*.glsl
    ref_dir = SOURCE_DIR / "compatibility" / "loader_reference"
    for glsl_path in sorted(ref_dir.glob("*.glsl")):
        src = glsl_path.read_text(encoding="utf-8")
        if src.count("{") != src.count("}"):
            collector.error(f"Unbalanced braces in reference GLSL: {glsl_path}")
        if src.count("(") != src.count(")"):
            collector.error(f"Unbalanced parentheses in reference GLSL: {glsl_path}")
        if "#ifndef" not in src or "#endif" not in src:
            collector.error(f"Missing include guard in reference GLSL: {glsl_path}")
        if re.search(r"\bwhile\s*\(", src):
            collector.error(f"Unbounded while-loop disallowed in mobile reference GLSL: {glsl_path}")


def validate_archives(dist_dir: Path, collector: ValidationCollector) -> None:
    """Validate generated .mcpack, .zip, and SHA256SUMS.txt files."""
    if not dist_dir.is_dir():
        return
    archives = sorted(list(dist_dir.glob("*.mcpack")) + list(dist_dir.glob("*.zip")))
    for arc in archives:
        try:
            with zipfile.ZipFile(arc, "r") as zf:
                bad = zf.testzip()
                if bad is not None:
                    collector.error(f"Corrupt archive member '{bad}' in {arc}")
                names = zf.namelist()
                if not names:
                    collector.error(f"Empty archive: {arc}")
                for name in names:
                    if name.startswith("/") or ".." in Path(name).parts or "\\" in name:
                        collector.error(f"Unsafe archive member path '{name}' in {arc}")
                if arc.suffix == ".mcpack":
                    if "manifest.json" not in names:
                        collector.error(f"Missing root manifest.json in {arc}")
                    if any(n.endswith((".glsl", ".hlsl", ".material.bin")) for n in names):
                        collector.error(f"Loader-only shader leaked into {arc}")
        except zipfile.BadZipFile as exc:
            collector.error(f"Bad zip file {arc}: {exc}")

    sums_file = dist_dir / "SHA256SUMS.txt"
    if sums_file.is_file():
        for line in sums_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split()
            if len(parts) != 2:
                collector.error(f"Malformed checksum line in {sums_file}: {line}")
                continue
            expected_hash, rel_name = parts
            target = dist_dir / rel_name
            if not target.is_file():
                collector.error(f"Checksum references missing artifact: {rel_name}")
            else:
                actual_hash = sha256_file(target)
                if actual_hash != expected_hash:
                    collector.error(f"Checksum mismatch for {rel_name}: expected {expected_hash}, got {actual_hash}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Aurelia Bedrock resource pack")
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR, help="Pack directory to validate")
    parser.add_argument("--dist-dir", type=Path, default=DIST_DIR, help="Dist directory with archives")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as errors")
    parser.add_argument("--check-archives", action="store_true", help="Also validate archives & checksums in dist/")
    args = parser.parse_args()

    collector = ValidationCollector()
    seen_uuids: set[str] = set()

    validate_source_and_settings(collector)
    validate_pack_directory(args.pack_dir, collector, seen_uuids=seen_uuids, expect_subpacks=True)

    # Also validate standalone staged profiles if present
    profiles_dir = REPO_ROOT / "build" / "profiles"
    if profiles_dir.is_dir():
        for pdir in sorted(p for p in profiles_dir.iterdir() if p.is_dir()):
            validate_pack_directory(pdir, collector, seen_uuids=seen_uuids, expect_subpacks=False)

    if args.check_archives:
        validate_archives(args.dist_dir, collector)

    print("Validation Scope Note: Static validation checks JSON schemas, manifest/UUID integrity,")
    print("cross-references, PNG headers, subpack consistency, GLSL syntax hygiene, and ZIP safety.")
    print("It cannot verify proprietary RenderDragon runtime rendering or physical Android GPU FPS.")

    for w in collector.warnings:
        print(f"WARNING: {w}")
    for e in collector.errors:
        print(f"ERROR: {e}", file=sys.stderr)

    failed = bool(collector.errors) or (args.strict and bool(collector.warnings))
    if failed:
        print(f"Validation FAILED ({len(collector.errors)} errors, {len(collector.warnings)} warnings).", file=sys.stderr)
        return 1
    print(f"Validation PASSED (0 errors, {len(collector.warnings)} warnings, {len(seen_uuids)} unique UUIDs verified).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
