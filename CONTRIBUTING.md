# Contributing to Aurelia Ultra Cinematic Bedrock Shader

Thank you for contributing. Keep all source files, JSON configs, comments, documentation, and commit messages strictly in **English**.

## Ground Rules

1. **No Invented Bedrock APIs**: Only emit JSON schemas officially supported by Minecraft: Bedrock Edition Vibrant Visuals or Standard RenderDragon (`fogs/`, `biomes/`, `atmospherics/`, `lighting/`, `color_grading/`, `water/`, `shadows/`, `local_lighting/`, `pbr/`, `textures/`).
2. **No Fake Settings**: Every setting added to `source/settings/quality_profiles.json` and `source/settings/settings_schema.json` must change real generated output or be explicitly documented under `video_settings_paired` / `unsupported_unmodified_client`.
3. **Single Source of Truth**: Edit files in `source/`, never hand-edit generated files inside `pack/` or `build/`. Regenerate with `python3 tools/build_pack.py`.
4. **Mobile GPU Discipline**: Keep low/mid-tier Android thermal headroom intact. Never enable expensive water wave octaves or caustics on `potato`, `thermal_safe`, `low`, or Nether profiles.
5. **No Raw Shaders in Vanilla `.mcpack`**: Reference `.glsl` experiments belong strictly in `source/compatibility/loader_reference/` and must never be copied into `pack/`.

## Local Verification Checklist

Before opening a pull request, run:

```bash
python3 tools/build_pack.py --all-profiles --generate-previews
python3 tools/package_mcpack.py --all-profiles
python3 tools/performance_report.py
python3 -m unittest discover -s tests -v
python3 tools/validate_pack.py --strict --check-archives
```

See [docs/EXTENDING.md](docs/EXTENDING.md) for step-by-step instructions on adding a new dimension or quality profile.
