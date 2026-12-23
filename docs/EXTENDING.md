# Extending the Pack

All generated files inside `pack/` come from the single data-driven source tree in `source/`.

## Adding a New Dimension Profile

1. **Create dimension source files** under `source/<dimension>/`:
   - `lighting.json` (`format_version`, `identifier`, `directional_lights`, `emissive`, `ambient`, `sky`)
   - `atmosphere.json` (`format_version`, `identifier`, `horizon_blend_stops`, scattering strengths, sky colors)
   - `biomes.json` (array of biome definitions with `biome_id`, `file_stem`, `sky_color`, `water_surface_color`, `water_surface_transparency`, `fog_id`, `water_profile`, `distance_fog`, `volumetric_fog`)
   - `local_lights.json` (block local light colors)
2. **Add color grading** entry under `source/postprocess/color_grading.json` inside `"dimensions"`.
3. **Add a water profile** if needed in `source/water/profiles.json`.
4. **Wire the dimension** in `tools/build_pack.py` (`_write_profile_assets` and `_build_client_biome_doc` `dim_id_map`).
5. **Update tests and docs**: add assertions in `tests/test_pack_layout.py`, update `source/compatibility/compatibility_matrix.json`, and run the full validation suite:
   ```bash
   python3 tools/build_pack.py --all-profiles
   python3 -m unittest discover -s tests -v
   python3 tools/validate_pack.py --strict
   ```

## Adding a New Quality Profile

1. Add the new profile ID to `ALLOWED_PROFILE_IDS` in `tools/common.py`.
2. Add its configuration object (with unique `memory_tier` and monotonically ordered `analytical_cost_index`) to `source/settings/quality_profiles.json`.
3. Add matching shadow settings (`shadow_style`, `texel_size`) to `source/shadows/profiles.json`.
4. Update `allowed_values` for `quality_profile` in `source/settings/settings_schema.json` and the `workflow_dispatch` choice list in `.github/workflows/build.yml`.
5. Rebuild, regenerate reports, and run strict validation:
   ```bash
   python3 tools/build_pack.py --all-profiles
   python3 tools/package_mcpack.py --all-profiles
   python3 tools/performance_report.py
   python3 -m unittest discover -s tests -v
   python3 tools/validate_pack.py --strict --check-archives
   ```
