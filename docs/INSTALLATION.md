# Android Installation & Troubleshooting Guide

## Requirements

- **Minecraft: Bedrock Edition** version **`1.21.120` or newer** on Android (unmodified official client from Google Play).
- **For full cinematic visuals**: A device that supports Minecraft's official **Vibrant Visuals** graphics mode.
- **For older Android devices**: Standard RenderDragon fallback works automatically with biome fogs and custom sky/environment textures.

## Installing on Android

1. Download either:
   - The **combined pack**: `aurelia-ultra-cinematic-bedrock-shader-v<ver>-vibrant-visuals-pbr-<sha>-all-profiles.mcpack` (recommended — lets you switch quality profiles in-game), or
   - A **standalone profile** `.mcpack` (e.g., `...-balanced.mcpack` or `...-thermal_safe.mcpack`).
2. Verify the SHA-256 checksum against `SHA256SUMS.txt` if downloaded from GitHub Releases.
3. Tap the `.mcpack` file in your Android file manager and choose **Open with Minecraft**.
4. In Minecraft, open **Settings → Global Resources → My Packs**, select **Aurelia Ultra Cinematic Bedrock Shader**, and tap **Activate**.
5. *(Combined pack only)* Tap the **gear icon** on the active pack to choose your quality subpack (`Balanced` is the default; choose `Thermal & Battery Saver` or `Potato` for lower-end devices).
6. Open **Settings → Video → Graphics Mode** and select **Vibrant Visuals**.
7. Pair **Settings → Video → Vibrant Visuals Options** with your selected subpack using the table in [docs/PERFORMANCE.md](PERFORMANCE.md).
8. Restart Minecraft if lighting or biome fog changes do not appear immediately.

## Troubleshooting

| Issue | Likely Cause | Fix |
| --- | --- | --- |
| **Vibrant Visuals toggle is greyed out** | Android GPU/driver does not meet Mojang's Vibrant Visuals requirements, or a world is currently loaded. | Return to the Main Menu first (Graphics Mode cannot be toggled in-world). If still greyed out, your device will run the pack's Standard RenderDragon fallback (fogs + sky/cloud/End textures). |
| **Import failed: Duplicate pack detected** | An older build with the same UUID is already installed. | Delete the old pack under **Settings → Storage → Resource Packs**, then re-import the new `.mcpack`. |
| **Frame drops or hot phone after 15 minutes** | GPU thermal throttling on High/Ultra/Cinematic or native resolution. | Switch subpack to `Thermal & Battery Saver` or `Balanced`, lower Video Settings **Reflections** to Low/Medium, and set TAAU upscaling to 75%–85%. |
| **Water looks flat or lacks caustics** | Using `Potato`, `Thermal & Battery Saver`, `Low`, or Standard RenderDragon fallback. | Water waves require `Low` or higher (in Vibrant Visuals); caustics require `Balanced` or higher. In the Nether, waves/caustics are intentionally disabled. |
| **Nether looks too dark or too foggy** | Low display brightness or high Video Settings fog. | Check device brightness and switch subpack to `Balanced` or `Low` (which reduces Nether volumetric fog density by 10%). |
| **Depth of Field / Motion Blur missing** | Unsupported on unmodified Bedrock clients. | These effects require third-party RenderDragon loaders and are intentionally omitted from vanilla `.mcpack` files. See [docs/COMPATIBILITY.md](COMPATIBILITY.md). |
