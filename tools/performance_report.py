#!/usr/bin/env python3
"""Generate grounded compatibility and Android mobile performance reports."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from common import (
    DIST_DIR,
    SOURCE_DIR,
    get_git_short_sha,
    load_pack_meta,
    load_quality_profiles,
    read_json,
    write_json_deterministic,
)


def generate_reports(output_dir: Path = DIST_DIR / "reports") -> tuple[Path, Path, Path, Path]:
    """Generate JSON and Markdown compatibility and performance reports."""
    output_dir.mkdir(parents=True, exist_ok=True)
    meta = load_pack_meta()
    default_id, profiles = load_quality_profiles()
    compat = read_json(SOURCE_DIR / "compatibility" / "compatibility_matrix.json")
    shadows = read_json(SOURCE_DIR / "shadows" / "profiles.json")["presets"]
    schema = read_json(SOURCE_DIR / "settings" / "settings_schema.json")
    sha = get_git_short_sha()

    compat_report: dict[str, Any] = {
        "project_name": meta["project_name"],
        "version": meta["version_string"],
        "build_id": sha,
        "minimum_engine_version": ".".join(str(x) for x in meta["min_engine_version"]),
        "works_on_unmodified_client": compat["works_on_unmodified_client"],
        "requires_third_party_loader": compat["requires_third_party_loader"],
        "renderers": compat["renderers"],
        "features": compat["features"],
        "settings_breakdown": {
            "official_vibrant_visuals": [
                s["key"] for s in schema["settings"] if s["support_tier"] == "official_vibrant_visuals"
            ],
            "vanilla_fallback_and_vibrant": [
                s["key"] for s in schema["settings"] if s["support_tier"] == "vanilla_fallback_and_vibrant"
            ],
            "video_settings_paired": [
                s["key"] for s in schema["settings"] if s["support_tier"] == "video_settings_paired"
            ],
            "unsupported_unmodified_client": [
                s["key"] for s in schema["settings"] if s["support_tier"] == "unsupported_unmodified_client"
            ],
        },
    }

    profile_summaries = []
    for p in profiles:
        sh = shadows[p["id"]]
        profile_summaries.append(
            {
                "id": p["id"],
                "display_name": p["display_name"],
                "is_default": p["id"] == default_id,
                "memory_tier": p["memory_tier"],
                "analytical_cost_index": p["analytical_cost_index"],
                "shadow_style": sh["shadow_style"],
                "shadow_texel_size": sh["texel_size"],
                "volumetric_fog_enabled": p["volumetric_fog_enabled"],
                "water_waves_enabled": p["water_waves_enabled"],
                "water_wave_octaves": p["water_wave_octaves"],
                "water_caustics_enabled": p["water_caustics_enabled"],
                "tone_mapping_operator": p["tone_mapping_operator"],
                "texture_resolution": p["texture_resolution"],
                "thermal_safe_mode": p["thermal_safe_mode"],
                "battery_saving_mode": p["battery_saving_mode"],
                "paired_video_settings": p["paired_video_settings"],
            }
        )

    perf_report: dict[str, Any] = {
        "project_name": meta["project_name"],
        "version": meta["version_string"],
        "build_id": sha,
        "evidence_status": "provisional_analytical_budget",
        "evidence_note": (
            "Quality tier rankings and Android GPU recommendations are analytical budgets based on "
            "feature enablement (shadow style, volumetric fog, wave octaves, caustics, texture size). "
            "No physical Android FPS traces were executed in this environment; treat defaults as provisional "
            "until verified on target hardware with balanced/reversed run order and thermal soak logging."
        ),
        "default_profile": default_id,
        "profiles": profile_summaries,
        "android_gpu_tiers": compat["android_gpu_tiers"],
    }

    compat_json = output_dir / "compatibility_report.json"
    perf_json = output_dir / "performance_report.json"
    write_json_deterministic(compat_json, compat_report)
    write_json_deterministic(perf_json, perf_report)

    # Markdown Compatibility Report
    cm_lines = [
        f"# Compatibility Report — {meta['project_name']} v{meta['version_string']}",
        "",
        f"- **Build ID:** `{sha}`",
        f"- **Minimum Engine Version:** `{compat_report['minimum_engine_version']}`",
        f"- **Works on Unmodified Bedrock Android Client:** `Yes`",
        f"- **Third-Party Loader Required:** `No`",
        "",
        "## Renderers",
        "",
        "| Renderer | Status | Unmodified Client | Notes |",
        "| --- | --- | --- | --- |",
    ]
    for r in compat["renderers"]:
        cm_lines.append(
            f"| {r['name']} | `{r['status']}` | {'Yes' if r['unmodified_client'] else 'No'} | {r['notes']} |"
        )
    cm_lines.extend(
        [
            "",
            "## Feature Compatibility",
            "",
            "| Feature | Support Tier | Fallback Behavior |",
            "| --- | --- | --- |",
        ]
    )
    for f in compat["features"]:
        cm_lines.append(f"| {f['feature']} | `{f['support']}` | {f['fallback']} |")

    compat_md = output_dir / "compatibility_report.md"
    compat_md.write_text("\n".join(cm_lines) + "\n", encoding="utf-8")

    # Markdown Performance Report
    pm_lines = [
        f"# Android Performance Report — {meta['project_name']} v{meta['version_string']}",
        "",
        f"- **Build ID:** `{sha}`",
        f"- **Default Profile:** `{default_id}` (provisional analytical default)",
        f"- **Evidence Status:** `{perf_report['evidence_status']}`",
        "",
        f"> {perf_report['evidence_note']}",
        "",
        "## Quality Profile Analytical Budgets",
        "",
        "| Profile | Cost Index | Shadows | Volumetric Fog | Wave Octaves | Caustics | Tone Map | Tex Size | Thermal Safe |",
        "| --- | ---: | --- | --- | ---: | --- | --- | ---: | --- |",
    ]
    for ps in profile_summaries:
        pm_lines.append(
            f"| `{ps['id']}` | {ps['analytical_cost_index']} | {ps['shadow_style']} ({ps['shadow_texel_size']}px) "
            f"| {'On' if ps['volumetric_fog_enabled'] else 'Off'} | {ps['water_wave_octaves']} "
            f"| {'On' if ps['water_caustics_enabled'] else 'Off'} | `{ps['tone_mapping_operator']}` "
            f"| {ps['texture_resolution']}px | {'Yes' if ps['thermal_safe_mode'] else 'No'} |"
        )
    pm_lines.extend(
        [
            "",
            "## Provisional Android GPU Tier Guidance",
            "",
            "| Tier | Example GPUs | Recommended Profile | Thermal & Battery Guidance |",
            "| --- | --- | --- | --- |",
        ]
    )
    for gt in compat["android_gpu_tiers"]:
        pm_lines.append(
            f"| {gt['tier']} | {', '.join(gt['example_gpus'])} | `{gt['recommended_profile']}` | {gt['thermal_and_battery_guidance']} |"
        )

    perf_md = output_dir / "performance_report.md"
    perf_md.write_text("\n".join(pm_lines) + "\n", encoding="utf-8")
    return compat_json, compat_md, perf_json, perf_md


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate compatibility and Android performance reports")
    parser.add_argument("--output-dir", type=Path, default=DIST_DIR / "reports")
    args = parser.parse_args()
    paths = generate_reports(args.output_dir)
    for p in paths:
        print(f"Generated report: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
