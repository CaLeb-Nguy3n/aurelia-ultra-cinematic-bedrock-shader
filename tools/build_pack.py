#!/usr/bin/env python3
"""Data-driven builder for Aurelia Ultra Cinematic Bedrock Shader."""

from __future__ import annotations

import argparse
import math
import shutil
from pathlib import Path
from typing import Any

from common import (
    ALLOWED_PROFILE_IDS,
    BUILD_DIR,
    DIST_DIR,
    PACK_DIR,
    SOURCE_DIR,
    clamp_byte,
    clamp_float,
    load_pack_meta,
    load_quality_profiles,
    read_json,
    write_json_deterministic,
    write_rgba_png,
)
from generate_manifest import write_manifest


def _scale_vec3_around_one(vec: list[float], strength: float) -> list[float]:
    return [clamp_float(1.0 + (v - 1.0) * strength, 0.5, 1.5) for v in vec]


def _scale_vec3_linear(vec: list[float], factor: float, low: float = 0.0, high: float = 2.0) -> list[float]:
    return [clamp_float(v * factor, low, high) for v in vec]


def _build_lighting_doc(raw: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
    emissive_desat = clamp_float(
        raw["emissive"]["desaturation"] + profile["emissive_desaturation_delta"],
        0.0,
        1.0,
    )
    sky_intensity = clamp_float(
        raw["sky"]["intensity"] * (0.9 + 0.1 * profile["atmosphere_intensity"]),
        0.1,
        1.5,
    )
    return {
        "format_version": raw["format_version"],
        "minecraft:lighting_settings": {
            "description": {"identifier": raw["identifier"]},
            "directional_lights": raw["directional_lights"],
            "emissive": {"desaturation": emissive_desat},
            "ambient": raw["ambient"],
            "sky": {"intensity": sky_intensity},
        },
    }


def _build_atmosphere_doc(
    raw: dict[str, Any],
    profile: dict[str, Any],
    dimension: str,
) -> dict[str, Any]:
    scale = profile["atmosphere_intensity"]
    if dimension == "end":
        scale *= profile["end_atmosphere_scale"]
    return {
        "format_version": raw["format_version"],
        "minecraft:atmosphere_settings": {
            "description": {"identifier": raw["identifier"]},
            "horizon_blend_stops": raw["horizon_blend_stops"],
            "rayleigh_strength": clamp_float(raw["rayleigh_strength"] * scale, 0.05, 2.5),
            "sun_mie_strength": clamp_float(raw["sun_mie_strength"] * scale, 0.05, 2.5),
            "moon_mie_strength": clamp_float(raw["moon_mie_strength"] * scale, 0.05, 2.5),
            "sun_glare_shape": raw["sun_glare_shape"],
            "sky_zenith_color": raw["sky_zenith_color"],
            "sky_horizon_color": raw["sky_horizon_color"],
        },
    }


def _build_color_grading_doc(
    format_version: str,
    dim_cfg: dict[str, Any],
    profile: dict[str, Any],
) -> dict[str, Any]:
    strength = profile["color_grading_strength"]
    exposure = profile["exposure_gain"]
    mid = dim_cfg["midtones"]
    hi = dim_cfg["highlights"]
    sh = dim_cfg["shadows"]
    enable_hi_sh = bool(profile["enable_highlights_shadows_grading"])

    return {
        "format_version": format_version,
        "minecraft:color_grading_settings": {
            "description": {"identifier": dim_cfg["identifier"]},
            "color_grading": {
                "midtones": {
                    "enabled": True,
                    "contrast": _scale_vec3_around_one(mid["contrast"], strength),
                    "gain": _scale_vec3_linear(
                        _scale_vec3_around_one(mid["gain"], strength),
                        exposure,
                        0.7,
                        1.4,
                    ),
                    "gamma": _scale_vec3_around_one(mid["gamma"], strength),
                    "offset": [clamp_float(v * strength, -0.05, 0.05) for v in mid["offset"]],
                    "saturation": _scale_vec3_around_one(mid["saturation"], strength),
                },
                "highlights": {
                    "enabled": enable_hi_sh,
                    "highlightsMin": hi["highlightsMin"],
                    "contrast": _scale_vec3_around_one(hi["contrast"], strength),
                    "gain": _scale_vec3_around_one(hi["gain"], strength),
                    "gamma": _scale_vec3_around_one(hi["gamma"], strength),
                    "offset": hi["offset"],
                    "saturation": _scale_vec3_around_one(hi["saturation"], strength),
                },
                "shadows": {
                    "enabled": enable_hi_sh,
                    "shadowsMax": sh["shadowsMax"],
                    "contrast": _scale_vec3_around_one(sh["contrast"], strength),
                    "gain": _scale_vec3_around_one(sh["gain"], strength),
                    "gamma": _scale_vec3_around_one(sh["gamma"], strength),
                    "offset": [clamp_float(v * strength, -0.05, 0.05) for v in sh["offset"]],
                    "saturation": _scale_vec3_around_one(sh["saturation"], strength),
                },
                "temperature": dim_cfg["temperature"],
            },
            "tone_mapping": {
                "operator": profile["tone_mapping_operator"],
            },
        },
    }


def _build_water_doc(
    format_version: str,
    water_cfg: dict[str, Any],
    profile: dict[str, Any],
) -> dict[str, Any]:
    waves_enabled = bool(profile["water_waves_enabled"]) and not water_cfg.get(
        "force_disable_waves", False
    )
    caustics_enabled = bool(profile["water_caustics_enabled"]) and not water_cfg.get(
        "force_disable_caustics", False
    )
    octaves = int(profile["water_wave_octaves"]) if waves_enabled else 1

    return {
        "format_version": format_version,
        "minecraft:water_settings": {
            "description": {"identifier": water_cfg["identifier"]},
            "particle_concentrations": water_cfg["particle_concentrations"],
            "waves": {
                "enabled": waves_enabled,
                "octaves": octaves,
                "speed": water_cfg["base_wave_speed"],
                "frequency_scaling": water_cfg["base_wave_frequency_scaling"],
                "speed_scaling": water_cfg["base_wave_speed_scaling"],
                "sampleWidth": water_cfg["base_sample_width"],
                "shape": water_cfg["base_shape"],
                "pull": water_cfg["base_pull"],
                "mix": water_cfg["base_mix"],
            },
            "caustics": {
                "enabled": caustics_enabled,
                "frame_length": water_cfg["caustics_frame_length"],
                "power": water_cfg["caustics_power"] if caustics_enabled else 0.0,
                "scale": water_cfg["caustics_scale"],
                "texture": "textures/environment/water_caustics",
            },
            "biome_water_color_contribution": water_cfg["biome_water_color_contribution"],
        },
    }


def _build_fog_doc(
    biome: dict[str, Any],
    dimension: str,
    profile: dict[str, Any],
) -> dict[str, Any]:
    density_scale = profile["fog_density_scale"]
    if dimension == "nether":
        density_scale *= profile["nether_fog_scale"]
    elif dimension == "end":
        density_scale *= profile["end_atmosphere_scale"]

    fog_settings: dict[str, Any] = {
        "description": {"identifier": biome["fog_id"]},
        "distance": biome["distance_fog"],
    }

    if profile["volumetric_fog_enabled"] and "volumetric_fog" in biome:
        vf = biome["volumetric_fog"]
        density: dict[str, Any] = {
            "air": {
                "max_density": clamp_float(vf["air_max_density"] * density_scale, 0.0005, 0.1),
                "zero_density_height": vf["air_zero_height"],
                "max_density_height": vf["air_max_height"],
            }
        }
        media: dict[str, Any] = {
            "air": {
                "scattering": _scale_vec3_linear(vf["air_scattering"], density_scale, 0.0, 0.2),
                "absorption": _scale_vec3_linear(vf["air_absorption"], density_scale, 0.0, 0.2),
            }
        }
        if "water_max_density" in vf:
            density["water"] = {
                "max_density": clamp_float(vf["water_max_density"], 0.02, 0.5),
                "uniform": True,
            }
            media["water"] = {
                "scattering": vf["water_scattering"],
                "absorption": vf["water_absorption"],
            }
        fog_settings["volumetric"] = {
            "density": density,
            "media_coefficients": media,
        }

    return {
        "format_version": "1.16.100",
        "minecraft:fog_settings": fog_settings,
    }


def _build_client_biome_doc(
    biome: dict[str, Any],
    dimension: str,
    water_profiles: dict[str, Any],
    profile: dict[str, Any],
) -> dict[str, Any]:
    dim_id_map = {
        "overworld": (
            "aurelia_cinematic:overworld_atmosphere",
            "aurelia_cinematic:overworld_lighting",
            "aurelia_cinematic:overworld_color_grading",
        ),
        "nether": (
            "aurelia_cinematic:nether_atmosphere",
            "aurelia_cinematic:nether_lighting",
            "aurelia_cinematic:nether_color_grading",
        ),
        "end": (
            "aurelia_cinematic:end_atmosphere",
            "aurelia_cinematic:end_lighting",
            "aurelia_cinematic:end_color_grading",
        ),
    }
    atmo_id, light_id, cg_id = dim_id_map[dimension]
    water_id = water_profiles[biome["water_profile"]]["identifier"]
    opacity = clamp_float(
        1.0 - (biome["water_surface_transparency"] * profile["water_transparency_scale"] * 0.55),
        0.25,
        0.95,
    )

    return {
        "format_version": "1.21.120",
        "minecraft:client_biome": {
            "description": {"identifier": biome["biome_id"]},
            "components": {
                "minecraft:sky_color": {"sky_color": biome["sky_color"]},
                "minecraft:fog_appearance": {"fog_identifier": biome["fog_id"]},
                "minecraft:water_appearance": {
                    "surface_color": biome["water_surface_color"],
                    "surface_opacity": opacity,
                },
                "minecraft:atmosphere_identifier": {"atmosphere_identifier": atmo_id},
                "minecraft:lighting_identifier": {"lighting_identifier": light_id},
                "minecraft:color_grading_identifier": {"color_grading_identifier": cg_id},
                "minecraft:water_identifier": {"water_identifier": water_id},
            },
        },
    }


def _generate_pack_icon(path: Path, size: int = 256) -> None:
    """Generate a deterministic 256x256 cinematic Aurelia pack icon."""
    rows: list[bytes] = []
    cx, cy = size * 0.5, size * 0.52
    for y in range(size):
        ny = y / (size - 1)
        row = bytearray()
        for x in range(size):
            nx = x / (size - 1)
            # Tri-dimension inspired gradient: deep End indigo -> Overworld dawn -> Nether ember horizon
            if ny < 0.55:
                t = ny / 0.55
                r = 14 + t * 52
                g = 20 + t * 62
                b = 58 + t * 110
            else:
                t = (ny - 0.55) / 0.45
                r = 66 + t * 165
                g = 82 + t * 54 - t * t * 35
                b = 168 - t * 115

            # Glowing golden solar disc
            dx = x - cx
            dy = y - cy
            dist = math.hypot(dx, dy) / (size * 0.22)
            if dist < 1.0:
                glow = (1.0 - dist * dist) ** 1.3
                r += 255 * glow
                g += 215 * glow
                b += 140 * glow
            elif dist < 2.2:
                halo = math.exp(-((dist - 1.0) * 2.1)) * 0.45
                r += 255 * halo
                g += 165 * halo
                b += 95 * halo

            # Crisp horizon silhouette mountains
            ridge = 0.68 + 0.055 * math.sin(nx * math.tau * 1.5 + 0.4) + 0.03 * math.cos(nx * math.tau * 3.5)
            if ny > ridge:
                water_t = (ny - ridge) / max(0.01, 1.0 - ridge)
                shimmer = math.exp(-abs(nx - 0.5) * 9.0) * (0.5 + 0.5 * math.sin(ny * 85.0))
                r = 16 + shimmer * 210 * (1.0 - water_t * 0.4)
                g = 22 + shimmer * 145 * (1.0 - water_t * 0.4)
                b = 42 + water_t * 36 + shimmer * 80

            # Subtle dark border frame
            border = min(x, y, size - 1 - x, size - 1 - y)
            if border < 6:
                r *= 0.45
                g *= 0.45
                b *= 0.55

            row.extend((clamp_byte(r), clamp_byte(g), clamp_byte(b), 255))
        rows.append(bytes(row))
    write_rgba_png(path, size, size, rows)


def _generate_sun_texture(path: Path, size: int = 64) -> None:
    rows: list[bytes] = []
    half = (size - 1) * 0.5
    for y in range(size):
        row = bytearray()
        for x in range(size):
            d = math.hypot(x - half, y - half) / half
            core = max(0.0, 1.0 - (d / 0.42) ** 4)
            corona = math.exp(-d * 3.1) * 0.85
            intensity = min(1.0, core + corona)
            r = clamp_byte(255 * intensity)
            g = clamp_byte((245 * core + 205 * corona) * 1.0)
            b = clamp_byte((225 * core + 135 * corona) * 1.0)
            a = clamp_byte(intensity * 255)
            row.extend((r, g, b, a))
        rows.append(bytes(row))
    write_rgba_png(path, size, size, rows)


def _generate_moon_phases_texture(path: Path, cell: int = 32) -> None:
    width = cell * 4
    height = cell * 2
    rows: list[bytes] = []
    phase_offsets = [-1.0, -0.5, 0.0, 0.5, 1.0, 0.5, 0.0, -0.5]
    for y in range(height):
        py = y // cell
        ly = ((y % cell) - (cell - 1) * 0.5) / (cell * 0.36)
        row = bytearray()
        for x in range(width):
            px = x // cell
            lx = ((x % cell) - (cell - 1) * 0.5) / (cell * 0.36)
            idx = py * 4 + px
            r_dist = math.hypot(lx, ly)
            if r_dist <= 1.0:
                offset = phase_offsets[idx]
                lit = 1.0 if idx == 0 else (0.12 if idx == 4 else (1.0 if (lx + offset) > 0.0 else 0.14))
                crater = 0.92 + 0.08 * math.sin(lx * 7.0 + ly * 5.0)
                val = lit * crater
                row.extend((
                    clamp_byte(210 * val),
                    clamp_byte(226 * val),
                    clamp_byte(255 * val),
                    255,
                ))
            else:
                halo = math.exp(-(r_dist - 1.0) * 4.5) * (0.28 if idx != 4 else 0.05)
                row.extend((clamp_byte(150 * halo), clamp_byte(182 * halo), clamp_byte(245 * halo), clamp_byte(halo * 255)))
        rows.append(bytes(row))
    write_rgba_png(path, width, height, rows)


def _generate_clouds_texture(path: Path, opacity_scale: float, size: int = 128) -> None:
    rows: list[bytes] = []
    for y in range(size):
        v = (y / size) * math.tau
        row = bytearray()
        for x in range(size):
            u = (x / size) * math.tau
            n = (
                0.5
                + 0.25 * math.sin(u * 2.0 + math.cos(v * 2.0))
                + 0.15 * math.cos(v * 3.0 - math.sin(u * 3.0))
                + 0.10 * math.sin((u + v) * 5.0)
            )
            alpha = max(0.0, (n - 0.44) / 0.56) * opacity_scale
            shade = 232 + 23 * min(1.0, alpha * 1.4)
            row.extend((clamp_byte(shade), clamp_byte(shade), clamp_byte(min(255, shade + 4)), clamp_byte(alpha * 220)))
        rows.append(bytes(row))
    write_rgba_png(path, size, size, rows)


def _generate_end_sky_texture(path: Path, size: int = 128) -> None:
    rows: list[bytes] = []
    for y in range(size):
        v = (y / size) * math.tau
        row = bytearray()
        for x in range(size):
            u = (x / size) * math.tau
            nebula = 0.5 + 0.5 * math.sin(u * 2.0 + math.cos(v * 3.0)) * math.cos(v * 2.0)
            r = 8 + nebula * 24
            g = 5 + nebula * 12
            b = 18 + nebula * 44
            # Deterministic subtle star hash
            h = ((x * 73856093) ^ (y * 19349663)) & 0x3FF
            if h == 17 or h == 421:
                r += 175
                g += 165
                b += 225
            elif h == 811:
                r += 110
                g += 85
                b += 165
            row.extend((clamp_byte(r), clamp_byte(g), clamp_byte(b), 255))
        rows.append(bytes(row))
    write_rgba_png(path, size, size, rows)


def _generate_caustics_texture(path: Path, tile: int = 32, frames: int = 4) -> None:
    rows: list[bytes] = []
    for frame in range(frames):
        phase = (frame / frames) * math.tau
        for y in range(tile):
            v = (y / tile) * math.tau
            row = bytearray()
            for x in range(tile):
                u = (x / tile) * math.tau
                w1 = math.sin(u * 2.0 + phase) * math.cos(v * 2.0 - phase)
                w2 = math.sin((u - v) * 3.0 + phase * 1.5)
                ridge = max(0.0, 1.0 - abs(w1 + 0.5 * w2) * 1.8)
                val = ridge ** 2.2
                row.extend((
                    clamp_byte(155 * val),
                    clamp_byte(230 * val),
                    clamp_byte(255 * val),
                    clamp_byte(val * 255),
                ))
            rows.append(bytes(row))
    write_rgba_png(path, tile, tile * frames, rows)


def _generate_mers_texture(
    path: Path,
    metalness: int,
    emissive: int,
    roughness: int,
    subsurface: int,
    size: int = 16,
) -> None:
    """Generate subtle micro-varied MERS texture map (R=metal, G=emissive, B=roughness, A=subsurface)."""
    rows: list[bytes] = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            jitter = ((x * 31 + y * 17) % 7) - 3
            r = clamp_byte(metalness + (jitter if metalness > 0 else 0))
            g = clamp_byte(emissive + (jitter * 2 if emissive > 0 else 0))
            b = clamp_byte(roughness + jitter * 2)
            a = clamp_byte(subsurface + (jitter if subsurface > 0 else 0))
            row.extend((r, g, b, a))
        rows.append(bytes(row))
    write_rgba_png(path, size, size, rows)


def _sample_relief_height(pattern: str, x: int, y: int, size: int) -> float:
    """Evaluate deterministic normalized surface height in [0.0, 1.0] for architectural PBR blocks."""
    u = x / size
    v = y / size
    edge_dist = min(x, y, size - 1 - x, size - 1 - y)
    border_px = max(1, size // 8)

    if pattern == "bevel_frame":
        if edge_dist < border_px:
            return 0.25 + 0.55 * (edge_dist / border_px)
        return 0.82 + 0.06 * math.sin(u * math.tau * 2.0) * math.cos(v * math.tau * 2.0)

    if pattern == "cut_tile":
        half = size // 2
        seam = min(edge_dist, abs(x - half), abs(y - half))
        if seam == 0:
            return 0.15
        if seam == 1:
            return 0.55
        return 0.84 + 0.05 * math.sin((u + v) * math.tau * 2.0)

    if pattern == "glass_bevel":
        if edge_dist < border_px:
            return 0.45 + 0.35 * (edge_dist / border_px)
        diag = abs(((x + y) % size) - size * 0.5) / (size * 0.5)
        return 0.80 + (0.04 if diag < 0.08 else 0.0)

    if pattern == "ice_crystal":
        f1 = math.sin((u * 3.0 + v * 2.0) * math.tau)
        f2 = math.cos((u * 2.0 - v * 4.0) * math.tau)
        return 0.52 + 0.26 * f1 + 0.14 * f2

    if pattern == "patina":
        n1 = math.sin(u * math.tau * 2.0 + math.cos(v * math.tau * 3.0))
        n2 = math.cos(v * math.tau * 4.0 - u * math.tau * 2.0)
        return 0.5 + 0.28 * n1 + 0.16 * n2

    # Default: ore_vein
    cell = ((x * 73856093) ^ (y * 19349663)) & 31
    vein = math.sin(u * math.tau * 3.0 + v * math.tau * 2.0) * math.cos(v * math.tau * 3.0)
    bump = 0.88 if (cell < 5 and vein > 0.15) else 0.42 + 0.22 * vein
    return max(0.0, min(1.0, bump))


def _generate_heightmap_texture(path: Path, pattern: str, strength: float, size: int = 16) -> None:
    """Generate a Bedrock heightmap PNG (grayscale encoded in RGB, alpha=255)."""
    rows: list[bytes] = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            h = _sample_relief_height(pattern, x, y, size)
            scaled = 0.5 + (h - 0.5) * strength
            val = clamp_byte(scaled * 255.0)
            row.extend((val, val, val, 255))
        rows.append(bytes(row))
    write_rgba_png(path, size, size, rows)


def _generate_normal_texture(path: Path, pattern: str, strength: float, size: int = 16) -> None:
    """Generate a tangent-space normal map PNG from procedural height field derivatives."""
    grid = [
        [_sample_relief_height(pattern, x, y, size) for x in range(size)]
        for y in range(size)
    ]
    slope = 2.6 * strength
    rows: list[bytes] = []
    for y in range(size):
        ym = (y - 1) % size
        yp = (y + 1) % size
        row = bytearray()
        for x in range(size):
            xm = (x - 1) % size
            xp = (x + 1) % size
            dx = (grid[y][xp] - grid[y][xm]) * slope
            dy = (grid[yp][x] - grid[ym][x]) * slope
            nx = -dx
            ny = -dy
            nz = 1.0
            inv_len = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            r = clamp_byte((nx * inv_len * 0.5 + 0.5) * 255.0)
            g = clamp_byte((ny * inv_len * 0.5 + 0.5) * 255.0)
            b = clamp_byte((nz * inv_len * 0.5 + 0.5) * 255.0)
            row.extend((r, g, b, 255))
        rows.append(bytes(row))
    write_rgba_png(path, size, size, rows)


def _write_profile_assets(
    target_dir: Path,
    profile: dict[str, Any],
    include_base_files: bool,
) -> None:
    """Materialize all Bedrock JSON and texture assets for one quality profile into target_dir."""
    meta = load_pack_meta()
    pbr_src = read_json(SOURCE_DIR / "common" / "pbr_defaults.json")
    shadows_src = read_json(SOURCE_DIR / "shadows" / "profiles.json")
    water_src = read_json(SOURCE_DIR / "water" / "profiles.json")
    cg_src = read_json(SOURCE_DIR / "postprocess" / "color_grading.json")

    ow_light = read_json(SOURCE_DIR / "overworld" / "lighting.json")
    ne_light = read_json(SOURCE_DIR / "nether" / "lighting.json")
    en_light = read_json(SOURCE_DIR / "end" / "lighting.json")

    ow_atmo = read_json(SOURCE_DIR / "overworld" / "atmosphere.json")
    ne_atmo = read_json(SOURCE_DIR / "nether" / "atmosphere.json")
    en_atmo = read_json(SOURCE_DIR / "end" / "atmosphere.json")

    ow_biomes = read_json(SOURCE_DIR / "overworld" / "biomes.json")
    ne_biomes = read_json(SOURCE_DIR / "nether" / "biomes.json")
    en_biomes = read_json(SOURCE_DIR / "end" / "biomes.json")

    ow_lights = read_json(SOURCE_DIR / "overworld" / "local_lights.json")["lights"]
    ne_lights = read_json(SOURCE_DIR / "nether" / "local_lights.json")["lights"]
    en_lights = read_json(SOURCE_DIR / "end" / "local_lights.json")["lights"]

    # 1. Shadows
    shadow_preset = shadows_src["presets"][profile["id"]]
    write_json_deterministic(
        target_dir / "shadows" / "global.json",
        {
            "format_version": shadows_src["format_version"],
            "minecraft:shadow_settings": shadow_preset,
        },
    )

    # 2. Lighting (global = overworld + per-dimension files)
    ow_light_doc = _build_lighting_doc(ow_light, profile)
    write_json_deterministic(target_dir / "lighting" / "global.json", ow_light_doc)
    write_json_deterministic(target_dir / "lighting" / "overworld_lighting.json", ow_light_doc)
    write_json_deterministic(
        target_dir / "lighting" / "nether_lighting.json",
        _build_lighting_doc(ne_light, profile),
    )
    write_json_deterministic(
        target_dir / "lighting" / "end_lighting.json",
        _build_lighting_doc(en_light, profile),
    )

    # 3. Atmospherics
    write_json_deterministic(
        target_dir / "atmospherics" / "overworld_atmosphere.json",
        _build_atmosphere_doc(ow_atmo, profile, "overworld"),
    )
    write_json_deterministic(
        target_dir / "atmospherics" / "nether_atmosphere.json",
        _build_atmosphere_doc(ne_atmo, profile, "nether"),
    )
    write_json_deterministic(
        target_dir / "atmospherics" / "end_atmosphere.json",
        _build_atmosphere_doc(en_atmo, profile, "end"),
    )

    # 4. Color Grading
    for dim_name, dim_cfg in cg_src["dimensions"].items():
        write_json_deterministic(
            target_dir / "color_grading" / f"{dim_name}_color_grading.json",
            _build_color_grading_doc(cg_src["format_version"], dim_cfg, profile),
        )

    # 5. Water profiles
    for water_name, water_cfg in water_src["profiles"].items():
        write_json_deterministic(
            target_dir / "water" / f"{water_name}.json",
            _build_water_doc(water_src["format_version"], water_cfg, profile),
        )

    # 6. Fogs + Client Biomes across Overworld, Nether, The End
    for dim_bundle in (ow_biomes, ne_biomes, en_biomes):
        dimension = dim_bundle["dimension"]
        for biome in dim_bundle["biomes"]:
            stem = biome["file_stem"]
            write_json_deterministic(
                target_dir / "fogs" / f"{stem}_fog.json",
                _build_fog_doc(biome, dimension, profile),
            )
            write_json_deterministic(
                target_dir / "biomes" / f"{stem}.client_biome.json",
                _build_client_biome_doc(biome, dimension, water_src["profiles"], profile),
            )

    # 7. PBR MERS + Normal/Heightmap textures scaled per quality tier (cap block maps at 32px for mobile VRAM)
    tex_size = min(32, int(profile["texture_resolution"]))
    relief_enabled = bool(profile.get("pbr_relief_enabled", True))
    relief_scale = float(profile.get("pbr_relief_scale", 1.0))

    for mat in pbr_src["material_texture_sets"]:
        rel_name = Path(mat["name"])
        stem = rel_name.name
        parent_rel = rel_name.parent
        block_dir = target_dir / "textures" / "blocks" / parent_rel

        mers_name = f"{stem}_mers"
        emissive_val = clamp_byte(mat["emissive"] * profile["emissive_scale"])
        subsurface_scale = (
            profile["foliage_subsurface_scale"]
            if mat["category"] == "foliage"
            else 1.0
        )
        subsurface_val = clamp_byte(mat["subsurface"] * subsurface_scale)
        _generate_mers_texture(
            block_dir / f"{mers_name}.png",
            metalness=int(mat["metalness"]),
            emissive=emissive_val,
            roughness=int(mat["roughness"]),
            subsurface=subsurface_val,
            size=tex_size,
        )

        texture_set_body: dict[str, Any] = {
            "color": mat["color_texture"],
            "metalness_emissive_roughness_subsurface": mers_name,
        }

        relief_mode = mat.get("relief_mode")
        if relief_enabled and relief_mode in {"normal", "heightmap"}:
            strength = clamp_float(float(mat.get("relief_strength", 0.5)) * relief_scale, 0.05, 1.2)
            pattern = str(mat.get("relief_pattern", "bevel_frame"))
            if relief_mode == "normal":
                normal_name = f"{stem}_normal"
                _generate_normal_texture(
                    block_dir / f"{normal_name}.png",
                    pattern=pattern,
                    strength=strength,
                    size=tex_size,
                )
                texture_set_body["normal"] = normal_name
            else:
                height_name = f"{stem}_heightmap"
                _generate_heightmap_texture(
                    block_dir / f"{height_name}.png",
                    pattern=pattern,
                    strength=strength,
                    size=tex_size,
                )
                texture_set_body["heightmap"] = height_name

        # Emit texture_set.json for root AND per-subpack so Potato cleanly disables relief maps
        write_json_deterministic(
            block_dir / f"{stem}.texture_set.json",
            {
                "format_version": "1.21.30",
                "minecraft:texture_set": texture_set_body,
            },
        )

    # 8. Cloud texture scales by quality tier
    _generate_clouds_texture(
        target_dir / "textures" / "environment" / "clouds.png",
        opacity_scale=float(profile["cloud_opacity_scale"]),
    )

    if include_base_files:
        # Global PBR fallback
        write_json_deterministic(
            target_dir / "pbr" / "global.json",
            {
                "format_version": pbr_src["format_version"],
                "minecraft:pbr_fallback_settings": pbr_src["pbr_fallback"],
            },
        )
        # Merged local lighting (Overworld + Nether + End)
        merged_lights: dict[str, Any] = {}
        merged_lights.update(ow_lights)
        merged_lights.update(ne_lights)
        merged_lights.update(en_lights)
        write_json_deterministic(
            target_dir / "local_lighting" / "local_lighting.json",
            {
                "format_version": "1.21.120",
                "minecraft:local_light_settings": merged_lights,
            },
        )
        # Localization texts
        write_json_deterministic(target_dir / "texts" / "languages.json", ["en_US"])
        lang_lines = [
            f"pack.name={meta['project_name']}",
            f"pack.description={meta['description']}",
        ]
        (target_dir / "texts" / "en_US.lang").write_text(
            "\n".join(lang_lines) + "\n", encoding="utf-8"
        )
        # Shared environment textures & pack icon
        _generate_pack_icon(target_dir / "pack_icon.png", size=256)
        _generate_sun_texture(target_dir / "textures" / "environment" / "sun.png", size=64)
        _generate_moon_phases_texture(
            target_dir / "textures" / "environment" / "moon_phases.png", cell=32
        )
        _generate_end_sky_texture(
            target_dir / "textures" / "environment" / "end_sky.png", size=128
        )
        _generate_caustics_texture(
            target_dir / "textures" / "environment" / "water_caustics.png", tile=32, frames=4
        )


def _hex_to_rgb(hex_str: str) -> tuple[int, int, int]:
    h = hex_str.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def generate_preview_assets(output_dir: Path) -> list[Path]:
    """Generate deterministic visual palette strip previews for Overworld, Nether, and The End."""
    output_dir.mkdir(parents=True, exist_ok=True)
    palettes = {
        "overworld_palette_preview.png": [
            ("#1F5CC9", "#A7D3F7"),  # Noon sky
            ("#2C63B8", "#F2B679"),  # Golden hour
            ("#223468", "#E87A45"),  # Sunset
            ("#070B19", "#111A30"),  # Midnight
            ("#2A7DB8", "#144F7A"),  # Water depth
        ],
        "nether_palette_preview.png": [
            ("#1E0B0A", "#451B14"),  # Nether Wastes
            ("#381014", "#52181D"),  # Crimson Forest
            ("#10282C", "#193E42"),  # Warped Forest
            ("#2A282D", "#45424A"),  # Basalt Deltas
            ("#1A2832", "#40D4F5"),  # Soul Sand Valley & Soul Fire
        ],
        "end_palette_preview.png": [
            ("#07040F", "#2A1845"),  # Cosmic sky
            ("#0B0617", "#1E1133"),  # Void horizon
            ("#433661", "#C6B0EE"),  # End stone ambient/directional
            ("#7EE2D6", "#B278FF"),  # Portal & Gateway glow
            ("#ECE0FF", "#B686E8"),  # End Rod & Chorus
        ],
    }
    created: list[Path] = []
    width, height = 320, 160
    for filename, stops in palettes.items():
        band_w = width // len(stops)
        rows: list[bytes] = []
        for y in range(height):
            t = y / (height - 1)
            row = bytearray()
            for x in range(width):
                idx = min(len(stops) - 1, x // band_w)
                c1 = _hex_to_rgb(stops[idx][0])
                c2 = _hex_to_rgb(stops[idx][1])
                r = clamp_byte(c1[0] * (1.0 - t) + c2[0] * t)
                g = clamp_byte(c1[1] * (1.0 - t) + c2[1] * t)
                b = clamp_byte(c1[2] * (1.0 - t) + c2[2] * t)
                row.extend((r, g, b, 255))
            rows.append(bytes(row))
        out_path = output_dir / filename
        write_rgba_png(out_path, width, height, rows)
        created.append(out_path)
    return created


def build_combined_pack(output_dir: Path = PACK_DIR) -> None:
    """Build canonical combined resource pack with Balanced root and all quality subpacks."""
    default_id, profiles = load_quality_profiles()
    profile_map = {p["id"]: p for p in profiles}

    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Root defaults to Balanced profile
    _write_profile_assets(output_dir, profile_map[default_id], include_base_files=True)
    write_manifest(output_dir / "manifest.json", standalone_profile=None)

    # Generate every subpack override directory
    for prof in profiles:
        subpack_dir = output_dir / "subpacks" / prof["id"]
        _write_profile_assets(subpack_dir, prof, include_base_files=False)


def build_standalone_profile(profile_id: str, staging_root: Path = BUILD_DIR / "profiles") -> Path:
    """Build a standalone single-profile pack directory ready for packaging."""
    if profile_id not in ALLOWED_PROFILE_IDS:
        raise ValueError(f"Unsupported profile: {profile_id}")
    _, profiles = load_quality_profiles()
    profile_map = {p["id"]: p for p in profiles}

    out_dir = staging_root / profile_id
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    _write_profile_assets(out_dir, profile_map[profile_id], include_base_files=True)
    write_manifest(out_dir / "manifest.json", standalone_profile=profile_id)
    return out_dir


def main() -> int:
    parser = argparse.ArgumentParser(description="Build Aurelia Ultra Cinematic Bedrock Shader pack")
    parser.add_argument(
        "--profile",
        choices=ALLOWED_PROFILE_IDS,
        default=None,
        help="Build a single standalone quality profile in addition to canonical pack/",
    )
    parser.add_argument(
        "--all-profiles",
        action="store_true",
        help="Build all standalone quality profiles into build/profiles/",
    )
    parser.add_argument(
        "--generate-previews",
        action="store_true",
        help="Generate deterministic dimension palette preview PNGs into dist/previews/",
    )
    args = parser.parse_args()

    build_combined_pack(PACK_DIR)
    print(f"Built canonical combined pack: {PACK_DIR}")

    if args.all_profiles:
        for pid in ALLOWED_PROFILE_IDS:
            out = build_standalone_profile(pid)
            print(f"Built standalone profile '{pid}': {out}")
    elif args.profile:
        out = build_standalone_profile(args.profile)
        print(f"Built standalone profile '{args.profile}': {out}")

    if args.generate_previews:
        previews = generate_preview_assets(DIST_DIR / "previews")
        for p in previews:
            print(f"Generated preview asset: {p}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
