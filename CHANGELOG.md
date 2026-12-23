# Changelog

All notable changes to **Aurelia Ultra Cinematic Bedrock Shader** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- Physical Android device benchmark captures across Adreno, Mali, Immortalis, and Xclipse GPUs (automated ingestion & calibration pipeline is live in `tools/calibrate_benchmarks.py`, awaiting real device CSV captures in `benchmarks/device_logs/`).

## [1.1.0] - 2026-12-23

### Changed

- **Project Renamed**: Renamed project, package slug, namespace, and deterministic UUIDs to **Aurelia Ultra Cinematic Bedrock Shader** (`aurelia_cinematic`) to remain completely separate from unrelated projects.

### Added

- **Architectural PBR Texture Sets (Normal / Heightmap + MERS)** in `source/common/pbr_defaults.json` and `tools/build_pack.py` (49 total materials, strictly enforcing Bedrock's mutual exclusivity between `normal` and `heightmap`):
  - **Metal Ores & Blocks**: `iron_ore`, `gold_ore`, `copper_ore`, `diamond_ore`, `emerald_ore`, `redstone_ore`, `deepslate/deepslate_iron_ore`, `deepslate/deepslate_gold_ore`, `deepslate/deepslate_copper_ore`, `deepslate/deepslate_diamond_ore` (`heightmap` + metallic MERS), plus `iron_block`, `gold_block` (`normal` bevel + high-metalness MERS).
  - **Ice Blocks**: `ice`, `ice_packed`, `blue_ice` (crystalline `normal` + glossy low-roughness & subsurface MERS).
  - **Oxidized Copper Stages**: `copper_block`, `exposed_copper`, `weathered_copper`, `oxidized_copper` (`heightmap` patina progression) and `cut_copper`, `exposed_cut_copper`, `weathered_cut_copper`, `oxidized_cut_copper` (`normal` tile seams) with progressive metalness/roughness transition.
  - **Stained Glass**: `glass`, `tinted_glass`, and 11 stained glass color variants (`glass_white`, `glass_light_blue`, `glass_cyan`, `glass_blue`, `glass_purple`, `glass_magenta`, `glass_orange`, `glass_yellow`, `glass_red`, `glass_green`, `glass_black`) with beveled `normal` and low-roughness specular MERS.
- **Tier-Scaled Relief (`pbr_relief_scale`)**: Relief normal/height maps scale with quality tier and are disabled on `potato` to protect mobile VRAM and fragment bandwidth.
- **Android GPU Telemetry & Calibration Pipeline**: Added `benchmarks/README.md`, `benchmarks/gpu_baselines.json`, `benchmarks/device_logs/template_capture.csv`, and `tools/calibrate_benchmarks.py` to ingest physical Adreno/Mali/Immortalis/Xclipse FPS & thermal logs, enforce balanced/reversed run-order checks, detect ranking reversals, and compute `memory_tier` and fog density calibration proposals.

## [1.0.0] - 2026-12-23

### Added

- **Official Vibrant Visuals (PBR / Deferred) Resource Pack** targeting unmodified Minecraft: Bedrock Edition `1.21.120+` on Android (`capabilities: ["pbr"]`).
- **Overworld Visual Profile**: keyframed directional sun and cool moonlight (`lighting/overworld_lighting.json`), Rayleigh/Mie atmospheric scattering (`atmospherics/overworld_atmosphere.json`), ACES/Hable/Reinhard tone mapping and shadow/midtone/highlight color grading (`color_grading/overworld_color_grading.json`), biome-tuned water waves/caustics/absorption (`water/overworld_*.json`), and 7 biome profiles (Plains, Desert, Snowy Plains, Jungle, Swamp, Ocean, Jagged Peaks).
- **Nether Visual Profile**: deep crimson/amber atmosphere with readable dark terrain, restrained lava highlight gain, distinct blue-cyan soul fire local lighting (`local_lighting/local_lighting.json`), disabled water wave/caustics overhead (`water/nether_minimal.json`), and all 5 Nether biome profiles (Nether Wastes, Crimson Forest, Warped Forest, Basalt Deltas, Soul Sand Valley).
- **The End Visual Profile**: deep black-purple cosmic sky (`atmospherics/end_atmosphere.json`, `textures/environment/end_sky.png`), violet End flash directional lighting, pale violet ambient for End stone readability, End portal/gateway/rod/chorus local lights, and controlled void fog.
- **MERS PBR Texture Sets & Environment Assets**: procedural MERS maps for emissive blocks (torches, soul torches, lanterns, soul lanterns, glowstone, sea lantern, magma, shroomlight, end rod, chorus flower) and foliage subsurface scattering (oak, spruce, jungle leaves), plus sun, 8-phase moon, clouds, End sky, water caustics strip, and pack icon PNGs.
- **Quality & Thermal Subpacks**: `potato`, `thermal_safe`, `low`, `balanced` (default), `high`, `ultra`, and `cinematic` generated from a single data-driven source (`source/`).
- **Standard RenderDragon Fallback**: distance fogs, biome sky/water appearance, and custom environment textures work without crashing when Vibrant Visuals is unavailable or disabled.
- **Zero-Dependency Python Tooling & Tests**: `tools/build_pack.py`, `tools/generate_manifest.py`, `tools/validate_pack.py`, `tools/package_mcpack.py`, `tools/performance_report.py`, and `unittest` test suite under `tests/`.
- **Hardened GitHub Actions CI/CD**: SHA-pinned `validate.yml`, `build.yml` (with `workflow_dispatch` inputs), and tag-only `release.yml`.
- **Honest Compatibility Documentation**: clear separation of official Vibrant Visuals features, vanilla fallback, Minecraft Video Settings controls, and loader-only reference shaders (`source/compatibility/loader_reference/`).
