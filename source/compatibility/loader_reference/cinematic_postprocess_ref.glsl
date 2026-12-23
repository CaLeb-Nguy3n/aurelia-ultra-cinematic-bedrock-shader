// Reference-only GLSL ES 3.00 post-process module for external RenderDragon material toolchains.
// NOT packaged into unmodified Bedrock .mcpack artifacts.
// Cinematic-only Depth of Field; Motion Blur disabled by default (0.0).

#ifndef AURELIA_CINEMATIC_POSTPROCESS_REF_GLSL
#define AURELIA_CINEMATIC_POSTPROCESS_REF_GLSL

#include "common_math.glsl"

// Bounded 4-tap rotated disc Depth of Field (Cinematic profile only)
vec3 aur_cinematic_dof(sampler2D colorTex, vec2 uv, vec2 texelSize, float cocRadius) {
    vec3 center = texture(colorTex, uv).rgb;
    if (cocRadius <= 0.001) {
        return center;
    }
    vec2 r = texelSize * clamp(cocRadius, 0.0, 3.0);
    vec3 sum = center;
    sum += texture(colorTex, uv + vec2( r.x,  0.5 * r.y)).rgb;
    sum += texture(colorTex, uv + vec2(-0.5 * r.x,  r.y)).rgb;
    sum += texture(colorTex, uv + vec2(-r.x, -0.5 * r.y)).rgb;
    sum += texture(colorTex, uv + vec2( 0.5 * r.x, -r.y)).rgb;
    return sum * 0.2;
}

// Subtle vignette that keeps HUD and crosshair readability intact
vec3 aur_apply_vignette(vec3 color, vec2 uv, float strength) {
    vec2 centered = uv * 2.0 - 1.0;
    float distSq = dot(centered, centered);
    float mask = clamp(1.0 - distSq * clamp(strength, 0.0, 0.35), 0.65, 1.0);
    return color * mask;
}

// Lightweight 5-tap sharpening (no chromatic aberration)
vec3 aur_apply_sharpen(sampler2D colorTex, vec2 uv, vec2 texelSize, float amount) {
    vec3 c = texture(colorTex, uv).rgb;
    if (amount <= 0.001) {
        return c;
    }
    vec3 n = texture(colorTex, uv + vec2(0.0, texelSize.y)).rgb;
    vec3 s = texture(colorTex, uv - vec2(0.0, texelSize.y)).rgb;
    vec3 e = texture(colorTex, uv + vec2(texelSize.x, 0.0)).rgb;
    vec3 w = texture(colorTex, uv - vec2(texelSize.x, 0.0)).rgb;
    vec3 blur = (n + s + e + w) * 0.25;
    return clamp(c + (c - blur) * clamp(amount, 0.0, 0.6), 0.0, 1.0);
}

#endif
