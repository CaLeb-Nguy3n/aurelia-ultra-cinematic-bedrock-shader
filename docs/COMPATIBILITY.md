# Compatibility Matrix & Renderer Reality Check

**Aurelia Ultra Cinematic Bedrock Shader** is built for **unmodified Minecraft: Bedrock Edition (`1.21.120+`) on Android**. It does **not** require a patched APK, third-party RenderDragon loader, or custom `.material.bin` binaries.

## Supported vs. Unsupported Renderers

| Renderer / Client | Status | Unmodified Client | What Works |
| --- | --- | --- | --- |
| **RenderDragon — Vibrant Visuals (Official PBR / Deferred)** | Primary Supported | Yes | Full pack: atmospherics, keyframed orbital/End-flash lighting, colored local lights, volumetric fog, water waves & caustics, soft/blocky shadow style, ACES/Hable/Reinhard color grading, and MERS PBR texture sets. |
| **RenderDragon — Standard (Fancy / Simple)** | Fallback Supported | Yes | Distance fog for Overworld biomes, all 5 Nether biomes, and The End; client biome sky/water tinting; custom sun, moon phases, clouds, and End sky textures. No crashes; UI/crosshair/outlines stay intact. |
| **Third-Party RenderDragon Loaders (Patched APK / MaterialBinLoader)** | Reference Only (Not Packaged) | No | This repository does **not** ship compiled `.material.bin` files. Experimental reference math lives in `source/compatibility/loader_reference/` and is excluded from all `.mcpack` builds. |
| **Legacy Pre-RenderDragon GLSL (< 1.18.30)** | Unsupported | No | Obsolete HAL shader pipeline removed from modern Android Bedrock. |
| **Minecraft: Java Edition (Iris / OptiFine / Sodium)** | Unsupported | No | Different game engine and shader pipeline. |

## Feature Support Breakdown

### 1. Official Vibrant Visuals Features (Active on Compatible Unmodified Android Devices)

- **Overworld**: directional sunrise/golden-hour/noon/sunset sunlight, cool moonlight, cave-readable ambient lighting, Rayleigh/Mie atmospheric scattering, horizon haze, 7 biome fog/water profiles (Plains, Desert, Snowy Plains, Jungle, Swamp, Ocean, Jagged Peaks), animated water waves, underwater absorption & caustics, MERS emissive lighting (torches, lanterns, glowstone, sea lanterns, magma), and leaf subsurface scattering.
- **The Nether**: crimson/amber atmospheric lighting calibrated to prevent solid-red screen wash or blown-out lava highlights, readable dark terrain, distinct blue-cyan soul fire/soul lantern local lights, disabled water wave/caustics calculations, and 5 biome profiles (Nether Wastes, Crimson Forest, Warped Forest, Basalt Deltas, Soul Sand Valley).
- **The End**: deep black-purple sky and End sky starfield texture, violet horizon haze, End flash directional lighting, pale violet ambient for End stone contrast, End rod/portal/gateway/chorus local lights, and controlled void fog.
- **Post-Processing**: ACES, Hable, and Reinhard Luma tone mapping (`minecraft:color_grading_settings`), plus shadow/midtone/highlight grading and color temperature per dimension.
- **Shadows**: `soft_shadows` vs `blocky_shadows` and quality-scaled `texel_size` (`shadows/global.json`).

### 2. Fallback Features (Standard RenderDragon Without Vibrant Visuals)

When Vibrant Visuals is disabled in Video Settings or unsupported by the Android GPU:

- Classic distance fog (`fogs/*.json`) still applies across all Overworld, Nether, and End biomes.
- `minecraft:sky_color` and `minecraft:water_appearance` still tint the sky and water surface.
- Custom `sun.png`, `moon_phases.png`, `clouds.png`, and `end_sky.png` remain active.
- Dynamic shadows, volumetric fog, water waves/caustics, colored point lights, MERS reflections, and ACES color grading are inactive.

### 3. Engine-Controlled Video Settings (Paired With Subpacks)

Bedrock resource packs cannot override certain native RenderDragon engine controls via JSON. Instead, pair each subpack with the recommended **Settings → Video → Vibrant Visuals Options**:

- **Bloom intensity** (paired with our MERS emissive channel scaling)
- **Shadow resolution** (paired with our `shadow_style` and `texel_size`)
- **Reflections / SSR strength**
- **Volumetric cloud / fog quality**
- **Upscaling / Dynamic resolution (TAAU / Bilinear)**
- **Ambient occlusion (SSAO)**

### 4. Features Unsupported on Unmodified Bedrock Clients

The following cinematic effects **cannot** be implemented in an unmodified Bedrock Android resource pack without a third-party RenderDragon shader loader and BGFX compiler:

- True bokeh / disc **Depth of Field (DoF)**
- Per-pixel **Motion Blur** (kept disabled by default even in reference code)
- Custom post-process **Vignette** and **Contrast-Adaptive Sharpening**
- Procedural animated **Aurora Borealis** sky shader pass
- Custom full-screen volumetric cloud ray marching

Reference mobile-safe GLSL approximations for these are stored solely in `source/compatibility/loader_reference/` for external loader developers and are verified by tests never to enter `.mcpack` archives.

## Maintenance Risks on Future Minecraft Updates

Mojang continues to evolve Vibrant Visuals schemas across Bedrock releases (`1.21.120+` and `1.26.x`). Future game updates may rename or deprecate JSON keys in:

- `lighting/*.json` (`minecraft:lighting_settings`)
- `local_lighting/local_lighting.json` (`minecraft:local_light_settings`, which replaced legacy `point_lights/global.json`)
- `water/*.json`, `atmospherics/*.json`, `color_grading/*.json`, and `shadows/global.json`
- `biomes/*.client_biome.json` component keys

Always check `CHANGELOG.md` and run `python3 tools/validate_pack.py --strict` when updating `min_engine_version`.
