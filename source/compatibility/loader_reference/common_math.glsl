// Reference-only GLSL ES 3.00 helper math for external RenderDragon material toolchains.
// NOT packaged into unmodified Bedrock .mcpack artifacts.

#ifndef AURELIA_COMMON_MATH_GLSL
#define AURELIA_COMMON_MATH_GLSL

precision mediump float;

// Safe luminance helper (Rec. 709)
float aur_luminance(vec3 rgb) {
    return dot(rgb, vec3(0.2126, 0.7152, 0.0722));
}

// Analytical Schlick Fresnel approximation for mobile water surfaces
float aur_fresnel_schlick(float cosTheta, float f0) {
    float x = clamp(1.0 - cosTheta, 0.0, 1.0);
    float x2 = x * x;
    return f0 + (1.0 - f0) * (x2 * x2 * x);
}

// Fast ACES filmic tone-mapping approximation (Narkowicz 2015)
vec3 aur_tonemap_aces(vec3 x) {
    const float a = 2.51;
    const float b = 0.03;
    const float c = 2.43;
    const float d = 0.59;
    const float e = 0.14;
    return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
}

// Lightweight analytical night aurora curtain (no ray marching, bounded 3-step sum)
vec3 aur_aurora_band(vec3 viewDir, float timeSec, float nightFactor) {
    if (viewDir.y <= 0.05 || nightFactor <= 0.01) {
        return vec3(0.0);
    }
    vec2 skyUv = viewDir.xz / (viewDir.y + 0.35);
    float accum = 0.0;
    for (int i = 0; i < 3; ++i) {
        float fi = float(i) + 1.0;
        float wave = sin(skyUv.x * (1.8 * fi) + timeSec * 0.12 * fi + cos(skyUv.y * 1.4 * fi));
        accum += max(0.0, 1.0 - abs(wave) * 3.5) / fi;
    }
    float horizonFade = smoothstep(0.05, 0.38, viewDir.y) * (1.0 - smoothstep(0.65, 0.95, viewDir.y));
    vec3 tint = mix(vec3(0.10, 0.72, 0.54), vec3(0.32, 0.24, 0.78), clamp(skyUv.y * 0.25 + 0.5, 0.0, 1.0));
    return tint * (accum * 0.18 * horizonFade * nightFactor);
}

#endif
