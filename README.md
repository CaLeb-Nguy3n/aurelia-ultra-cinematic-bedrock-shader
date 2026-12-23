# Aurelia Ultra Cinematic Bedrock Shader

An Android-first, data-driven visual resource pack for **unmodified Minecraft: Bedrock Edition (`1.21.120+`)**, built on Mojang's official **Vibrant Visuals (PBR / Deferred)** pipeline with clean **Standard RenderDragon** fallback support across the **Overworld**, **Nether**, and **The End**.

## Reality Check First

- **Works on unmodified Android Minecraft Bedrock (`1.21.120+`)**: **Yes.** No patched APK, no third-party RenderDragon loader, and no proprietary `.material.bin` binaries are required.
- **Primary renderer**: Official **Vibrant Visuals** (`capabilities: ["pbr"]`) using data-driven `atmospherics/`, `lighting/`, `color_grading/`, `water/`, `fogs/`, `shadows/`, `local_lighting/`, `pbr/`, `biomes/*.client_biome.json`, and MERS `.texture_set.json` assets.
- **Fallback renderer**: On Android devices where Vibrant Visuals is disabled or unsupported, Standard RenderDragon loads classic biome distance fogs, sky/water tinting, and custom environment textures (`sun.png`, `moon_phases.png`, `clouds.png`, `end_sky.png`) without crashing.
- **Unsupported on unmodified clients**: Depth of Field, Motion Blur, custom post-process Vignette/Sharpening, and procedural Aurora Borealis shaders require third-party RenderDragon material loaders and are **not** packaged into `.mcpack` files. Reference mobile-safe GLSL modules live strictly in `source/compatibility/loader_reference/`.

See [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) for the complete compatibility matrix.

## Dimension Profiles

### Overworld
- Keyframed directional sunlight across dawn, golden hour, noon, sunset, and cool moonlight (`source/overworld/lighting.json`).
- Rayleigh and Mie atmospheric scattering with horizon haze (`source/overworld/atmosphere.json`).
- 7 biome atmosphere & fog profiles: Plains, Desert, Snowy Plains, Jungle, Swamp, Ocean, and Jagged Peaks (`source/overworld/biomes.json`).
- Multi-octave procedural water waves, biome color absorption, and animated underwater caustics (`source/water/profiles.json`).
- MERS emissive materials (torches, lanterns, glowstone, sea lanterns, magma), foliage subsurface scattering, and architectural PBR texture sets (normal/heightmap + MERS) for metal ores, ice, oxidized copper stages, and stained glass (`source/common/pbr_defaults.json`).
- ACES / Hable / Reinhard filmic tone mapping and shadow/midtone/highlight color grading (`source/postprocess/color_grading.json`).

### The Nether
- Deep crimson and warm amber atmosphere calibrated to keep dark terrain readable without turning the screen solid red or clipping lava highlights (`source/nether/lighting.json`, `source/postprocess/color_grading.json`).
- Distinct biome atmospheres for **Nether Wastes**, **Crimson Forest**, **Warped Forest**, **Basalt Deltas**, and **Soul Sand Valley** (`source/nether/biomes.json`).
- Warm orange-red lava/fire local lights separated visually from cool blue-cyan soul fire and soul lanterns (`source/nether/local_lights.json`).
- Water waves and caustics force-disabled in Nether biomes (`source/water/profiles.json`) to save mobile GPU bandwidth.

### The End
- Deep black-purple cosmic sky (`source/end/atmosphere.json`, `textures/environment/end_sky.png`) with strong violet horizon separation and controlled void fog.
- Pale violet ambient lighting and End flash lighting tuned for End stone readability (`source/end/lighting.json`).
- Local glow definitions for End rods, End portals, End gateways, chorus flowers, ender chests, and beacons (`source/end/local_lights.json`).

## Quality Profiles (Default: `Balanced`)

Select your profile via Minecraft's native **Resource Pack Settings (gear icon)** in the combined `.mcpack`, or install a standalone profile `.mcpack`:

| Profile | Intended Use | Shadows | Water Waves / Caustics | Tone Mapping | Thermal Safe |
| --- | --- | --- | --- | --- | --- |
| `potato` | Entry-level Android GPUs | Blocky (8px) | Off / Off | `reinhard_luma` | Yes |
| `thermal_safe` | Long mobile survival & battery saving | Blocky (12px) | 2 octaves / Off | `hable` | Yes |
| `low` | Budget Android devices | Blocky (16px) | 2 octaves / Off | `hable` | No |
| `balanced` *(Default)* | Recommended everyday mobile gameplay | Soft (16px) | 3 octaves / On | `aces` | No |
| `high` | Upper-mid Android GPUs | Soft (24px) | 4 octaves / On | `aces` | No |
| `ultra` | Flagship Android GPUs | Soft (32px) | 5 octaves / On | `aces` | No |
| `cinematic` | Screenshots & short showcase clips (not for long survival) | Soft (64px) | 6 octaves / On | `aces` | No |

Read [docs/PERFORMANCE.md](docs/PERFORMANCE.md) for provisional Android GPU tier guidance, Video Settings pairing, and the physical device benchmark runbook.

## Repository Layout

```text
├── source/          # Single data-driven source of truth (dimensions, water, shadows, settings, compatibility)
├── benchmarks/      # Android GPU telemetry templates & baselines (Adreno, Mali, Immortalis, Xclipse)
├── pack/            # Deterministically built canonical Bedrock resource pack (with subpacks/)
├── tools/           # Zero-dependency Python 3 build, manifest, validation, packaging, calibration, and report scripts
├── tests/           # Automated unittest suite (manifest, layout, settings, packaging/security)
├── docs/            # Compatibility, performance, installation, and extension guides
└── .github/         # Hardened SHA-pinned validate, build, and tag-only release workflows
```

## Build & Validation Commands

Requires only **Python 3.10+** (standard library only — no third-party `pip` packages).

```bash
# 1. Build canonical pack/ + all standalone profiles + preview palettes
python3 tools/build_pack.py --all-profiles --generate-previews

# 2. Package deterministic .mcpack, .zip, source archive, SHA256SUMS.txt, and build_manifest.json
python3 tools/package_mcpack.py --all-profiles

# 3. Generate compatibility, performance, and benchmark calibration reports
python3 tools/performance_report.py
python3 tools/calibrate_benchmarks.py

# 4. Run full automated test suite
python3 -m unittest discover -s tests -v

# 5. Run strict static pack, manifest, UUID, reference, and archive validation
python3 tools/validate_pack.py --strict --check-archives
```

## GitHub Actions & Releases

- **`validate.yml`**: Runs on pull requests and pushes to `main`; builds all profiles, runs unit tests, and executes strict static validation.
- **`build.yml`**: Supports `workflow_dispatch` inputs (`profile`, `strict_validation`, `release_mode`, `generate_preview_assets`), verifies SHA-256 checksums, generates reports, and uploads `dist/` artifacts.
- **`release.yml`**: Triggers only on explicit version tags (`v*.*.*`), verifies tag matches `source/common/pack_meta.json`, builds and strictly validates all profiles, and publishes a GitHub Release with `.mcpack`, `.zip`, checksums, reports, and previews.

## Documentation

- [Installation & Troubleshooting (Android)](docs/INSTALLATION.md)
- [Compatibility Matrix & Limitations](docs/COMPATIBILITY.md)
- [Android GPU Tiers, Thermal Guidance & Benchmark Runbook](docs/PERFORMANCE.md)
- [Extending Dimensions & Quality Profiles](docs/EXTENDING.md)
- [Changelog](CHANGELOG.md)
- [Contributing](CONTRIBUTING.md)

## License

MIT License — see [LICENSE](LICENSE).
