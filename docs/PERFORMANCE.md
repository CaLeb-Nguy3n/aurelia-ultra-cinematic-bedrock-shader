# Android Mobile Performance, GPU Tiers & Benchmark Runbook

> **Honest Evidence Status:** All profile rankings and Android GPU recommendations below are **provisional analytical budgets** derived from active pack features (shadow style, volumetric fog, water wave octaves, caustics, and texture size). No physical Android device FPS or GPU trace runs were executed in this build environment.

## Quality Profiles Overview

The default profile is **`balanced`**. Every subpack modifies real Bedrock JSON and texture outputs.

| Profile | Memory Tier | Cost Index | Shadows | Volumetric Fog | Wave Octaves | Caustics | Tone Map | MERS Tex Size | Thermal / Battery Mode |
| --- | ---: | ---: | --- | --- | ---: | --- | --- | ---: | --- |
| `potato` | 0 | 22 | `blocky_shadows` (8px) | Off | 1 (waves off) | Off | `reinhard_luma` | 16px | Yes |
| `thermal_safe` | 1 | 36 | `blocky_shadows` (12px) | On (reduced) | 2 | Off | `hable` | 16px | Yes |
| `low` | 2 | 44 | `blocky_shadows` (16px) | On (reduced) | 2 | Off | `hable` | 16px | No |
| `balanced` *(Default)* | 3 | 62 | `soft_shadows` (16px) | On | 3 | On | `aces` | 32px | No |
| `high` | 4 | 78 | `soft_shadows` (24px) | On | 4 | On | `aces` | 32px | No |
| `ultra` | 5 | 91 | `soft_shadows` (32px) | On | 5 | On | `aces` | 64px | No |
| `cinematic` | 6 | 100 | `soft_shadows` (64px) | On | 6 | On | `aces` | 64px | No (screenshots only) |

## Mobile GPU Optimization Decisions

1. **Nether Water Culling**: `water/nether_minimal.json` disables water waves and caustics across all quality profiles in the Nether so GPU cycles go to fog, emissive lava, and soul-fire lighting.
2. **Tier-Scaled Wave Octaves & Caustics**: Potato disables waves and caustics completely; Thermal-Safe and Low cap waves at 2 octaves and disable caustics.
3. **Lightweight Procedural Maps**: MERS maps scale from 16x16 (`potato`, `thermal_safe`, `low`) to 32x32 (`balanced`, `high`) to 64x64 (`ultra`, `cinematic`), minimizing texture bandwidth and RAM footprint.
4. **No Full-Resolution Ray Marching or Unbounded Loops**: Vanilla Vibrant Visuals config relies on Bedrock's native deferred passes, and even external loader reference shaders in `source/compatibility/loader_reference/` restrict loops to small fixed counts (3–5 taps) with `mediump` precision.
5. **Gameplay & UI Readability**: Shadow/highlight grading keeps caves, dark Nether terrain, and End stone legible; HUD, crosshair, block selection outlines, and particles are never obscured.

## Provisional Android GPU Tier Recommendations

| Android Tier | Example GPUs | Provisional Profile | Paired Video Settings | Main Bottlenecks | Thermal & Battery Guidance |
| --- | --- | --- | --- | --- | --- |
| **Low-end Android** | Adreno 610/618/619, Mali-G57 MC2, Mali-G68 MC4, PowerVR IMG BXM | `potato` (or Standard fallback) | Shadows Low, Clouds Low, Fog Low, Reflections Low, Bloom 0%, TAAU 66% | Volumetric fog, caustics, reflections | Keep render distance at 6–8 chunks; disable Vibrant Visuals if frame pacing drops below playable levels. |
| **Mid-range Android** | Adreno 642L/710/720, Mali-G610/G615 MC6, Xclipse 530 | `balanced` (`thermal_safe` for 60+ min play) | Shadows Med, Clouds Med, Fog Med, Reflections Med, Bloom 45%, TAAU 85% | Reflections > Medium, native 100% scale | Switch to `thermal_safe` while charging or in warm rooms to avoid sustained thermal throttling. |
| **Upper-mid-range Android** | Adreno 730/735/740, Immortalis-G715, Mali-G715 MC11, Xclipse 920 | `high` (`balanced` for long survival) | Shadows High, Clouds High, Fog High, Reflections High, Bloom 55%, TAAU 90% | Ultra shadows, Ultra volumetric fog | Expect SoC thermal soak after 20–35 minutes on High; step down to Balanced if frame times spike. |
| **Flagship Android** | Adreno 750/830, Immortalis-G720/G925, Xclipse 940/950 | `ultra` (`cinematic` for screenshots) | Shadows Ultra, Clouds Ultra, Fog Ultra, Reflections Ultra, Bloom 65%, TAAU 100% | 6-octave waves + Ultra SSR at native resolution | `cinematic` is tuned for screenshots and short clips, not multi-hour survival sessions. |

## Cost of Expensive Settings

| Setting | Mechanism | GPU Cost | Notes |
| --- | --- | --- | --- |
| `water_reflection_strength` | Minecraft Video Settings | **High** | Biggest single frame-time hit on mobile near oceans and rivers. |
| `water_wave_octaves` (5–6) | Pack JSON (`water/*.json`) | **Medium–High** | Scales per-pixel normal work on visible water surfaces. |
| `water_caustics_enabled` | Pack JSON (`water/*.json`) | **Medium** | Adds underwater caustic projection pass; disabled on Potato/Thermal-Safe/Low. |
| `shadow_style: soft_shadows` + high `texel_size` | Pack JSON + Video Settings | **Medium–High** | Soft shadow filtering increases fragment bandwidth. |
| `volumetric_fog_enabled` | Pack JSON + Video Settings | **Medium** | Disabled on Potato; reduced density on Thermal-Safe and Low. |
| `bloom_intensity` | Minecraft Video Settings | **Low–Medium** | Keep at 0%–25% on low-end GPUs. |

## Physical Android Benchmark Runbook

To validate or revise the provisional `balanced` default on real Android hardware, treat the test as a controlled experiment:

1. **Preserve Exact Identity**: Record exact APK version, Android OS build, device model, SoC/GPU, pack commit SHA, profile name, and Minecraft Video Settings.
2. **Control Device Conditions**: Fix screen brightness (e.g., 50%), enable airplane mode or close background apps, start from a known battery temperature (e.g., <= 32 °C), and log battery/power mode (`normal` vs `battery_saver`).
3. **Standardized Workloads**: Test identical seeded camera paths in:
   - Overworld ocean coast at sunset (water waves + caustics + atmospheric scattering)
   - Nether Crimson Forest overlooking lava lake (volumetric fog + emissive lights)
   - The End main island looking across void toward End City / portal
4. **Balanced / Reversed Run Order**: Run configurations in balanced or reversed order (e.g., `low -> balanced -> high`, then cool-down and `high -> balanced -> low`) across at least 3 repetitions per workload. Never discard slow iterations after seeing results.
5. **Trace & Aggregation Rules**:
   - Compute summary statistics (median, P95, P99 frame times) from unrounded raw observations and name the aggregation explicitly (mean of per-run percentiles != pooled percentile).
   - Separate **CPU frame-duration** metrics from **GPU shader/fragment time** (use Perfetto / Android GPU Inspector traces where available).
   - Inspect traces overlapping the measured window for thermal throttling or CPU frequency drops; if rankings reverse across runs, keep the default provisional until resolved.
   - If any temporary CPU affinity or fixed-performance settings are changed during lab testing, verify original settings are restored before subsequent runs.
6. **Automated Calibration**: Save captured logs into `benchmarks/device_logs/` with `measurement_status=verified_physical_run` and execute:
   ```bash
   python3 tools/calibrate_benchmarks.py --logs-dir benchmarks/device_logs --output-dir dist/reports
   ```
   This emits `dist/reports/calibration_report.json` and `dist/reports/calibration_report.md` with balanced/reversed run-order checks, reversal detection, and concrete `memory_tier` and fog density tuning proposals.
