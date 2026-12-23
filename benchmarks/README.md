# Android GPU Benchmark Logs & Calibration Pipeline

This directory holds the structured telemetry schema, device capture templates, and calibration baselines used by `tools/calibrate_benchmarks.py` to tune `memory_tier` thresholds and per-dimension fog density (`fog_density_scale`, `nether_fog_scale`, `volumetric_fog_enabled`) from **real physical Android measurements**.

## Honesty Policy

- Rows tagged `measurement_status=template_awaiting_device_capture` are **empty capture templates** and are never counted as measured evidence.
- Only rows explicitly recorded on physical Android devices (`measurement_status=verified_physical_run`) contribute to calibration decisions.
- Until physical device captures with **balanced or reversed run order** exist for a GPU family (`Adreno`, `Mali`, `Immortalis`, `Xclipse`), default `memory_tier` and fog density choices remain explicitly **provisional**.

## How to Record a Physical Run

1. Copy `device_logs/template_capture.csv` to `device_logs/<device_slug>_<YYYYMMDD>.csv`.
2. Control and record:
   - Exact device model, GPU model, SoC, Android build, Minecraft Bedrock version, and pack commit SHA.
   - Display brightness (`brightness_pct`), power mode (`normal` vs `battery_saver`), ambient room temperature (`ambient_temp_c`), and battery/skin start & end temperatures (`temp_start_c`, `temp_end_c`).
3. Run each tested profile in **both** `forward` (e.g., `low -> balanced -> high`) and `reversed` (`high -> balanced -> low`) order across at least 3 repetitions per workload after cooling back to baseline temperature.
4. Record every run including `failed` or `excluded` runs (`run_status`: `completed`, `failed`, `excluded`); never discard slow iterations.
5. Set `measurement_status` to `verified_physical_run` and run:
   ```bash
   python3 tools/calibrate_benchmarks.py --logs-dir benchmarks/device_logs --output-dir dist/reports
   ```
