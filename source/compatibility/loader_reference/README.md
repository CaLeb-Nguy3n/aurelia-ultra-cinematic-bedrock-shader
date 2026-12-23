# Loader-Dependent Reference Shaders (Non-Vanilla)

> **Important Reality Check:** Files in this directory are **NOT** included in the vanilla `.mcpack` or `.zip` resource pack builds.

Unmodified Minecraft: Bedrock Edition on Android uses **RenderDragon** with precompiled BGFX `.material.bin` binaries. It does **not** load raw `.glsl` or `.hlsl` files from a resource pack.

## Purpose of These Files

These reference modules document mobile-safe math for effects that are currently outside official Vibrant Visuals JSON configuration:

- `common_math.glsl`: Shared filmic ACES fit, analytical Fresnel approximation, mobile-safe half-precision helpers, and lightweight aurora band math.
- `cinematic_postprocess_ref.glsl`: Reference bokeh-free 4-tap Depth of Field, opt-in velocity-clamped Motion Blur (disabled by default), subtle vignette, and 5-tap contrast-adaptive sharpening.

## Requirements to Use

To compile and run custom RenderDragon material shaders on Android, a developer must use an external third-party BGFX shader compiler and a RenderDragon material loader/patched client. That toolchain is out of scope for unmodified Bedrock distribution and is not bundled here.
