#version 450
#extension GL_GOOGLE_include_directive : require
#include "scene_effects_params.glsl"

layout(set = 0, binding = 0) uniform sampler2D sceneColor;
layout(set = 1, binding = 0) uniform sampler2D sceneDepth;
layout(location = 0) in vec4 projectedLights[SCENE_LAMPS];
layout(location = 0) out vec2 frag_tex_coord;
layout(location = 1) flat out uvec4 screenLights[SCENE_LAMPS];
layout(location = 15) flat out float sunCoverage;
out gl_PerVertex { vec4 gl_Position; };

float eyeDepth(float raw) {
	return abs(camera.projectionZ.y) / max(abs(raw + camera.projectionZ.x), 0.000001);
}

// The projected solar disc and its depth samples are identical for
// every pixel of this view. Evaluate at the fullscreen vertices instead.
float solarCoverage() {
    if (camera.previousView[3].w <= 0.0 ||
        (((camera.atmosphere >> 16) & 255u) == 0u && ((camera.focusSettings >> 16) & 127u) == 0u))
        return 0.0;
    vec2 xy = camera.sunDirectionXY;
    float z = sqrt(max(0.0, 1.0 - dot(xy, xy)));
    if (z <= 0.12)
        return 0.0;
    vec2 uv = xy * camera.lens.xy / z * vec2(1.0, -1.0) * 0.5 + 0.5;
    vec2 texel = 1.0 / vec2(textureSize(sceneColor, 0));
    vec2 margin = min(uv, 1.0 - uv) * vec2(texel.y / texel.x, 1.0);
    if (min(margin.x, margin.y) <= -0.18)
        return 0.0;
    vec2 disc = vec2(texel.x / texel.y, 1.0) * 0.019;
    vec2 anchor = clamp(uv, disc, 1.0 - disc);
    float farDepth = camera.projectionZ.x > 0.0 ? 0.0 : 1.0;
    float coverage = 0.0;
    for (int k = 0; k < 64; ++k) {
        float a = 2.39996323 * float(k);
        vec2 tap = vec2(cos(a), sin(a)) * sqrt((float(k) + 0.5) / 64.0);
        coverage += float(textureLod(sceneDepth, anchor + disc * tap, 0.0).r == farDepth);
    }
    return coverage / 64.0;
}

void main() {
    sunCoverage = solarCoverage();
	vec2 corner = vec2(gl_VertexIndex >> 1, 1 - (gl_VertexIndex & 1));
	gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
	frag_tex_coord = corner;
	// Pack the radiance and coverage together, retaining full position and
	// depth precision. Compact visible lights so empty slots cost no pixel work.
	for (int i = 0; i < SCENE_LAMPS; ++i)
		screenLights[i] = uvec4(0);
	if ((camera.focusMotion & (1u << 31)) == 0u)
		return;
	int count = 0;
	for (int i = 0; i < SCENE_LAMPS; ++i) {
		vec3 src = projectedLights[i].xyz;
		if (projectedLights[i].w <= 0.0)
			continue;
		vec2 stepUV = clamp(2.4 / src.z, .003, .016) * vec2(abs(camera.lens.x / camera.lens.y), 1.0);
		vec3 light = vec3(0.0);
		float seen = 0.0;
		const int samples = 48;
		for (int j = 0; j < samples; ++j) {
			float angle = 2.39996323 * float(j);
			vec2 offset = vec2(cos(angle), sin(angle)) * sqrt((float(j)+.5) / float(samples));
			vec2 p = src.xy + stepUV * offset;
			float z = eyeDepth(textureLod(sceneDepth, p, 0.0).r);
			float visible = 1.0 - smoothstep(3.0, max(10.0, .04 * src.z), abs(z - src.z));
			vec3 c = clamp(textureLod(sceneColor, p, 0.0).rgb, 0.0, 1.3);
			float weight = visible * smoothstep(.12, .54, dot(c, vec3(.21, .72, .07)));
			light += weight * c;
			seen += weight;
		}
		// Normalize colour by the visible area. Apply occlusion only once.
		float coverage = seen * projectedLights[i].w / float(samples);
		if (coverage > .002) {
			uint radiance = packUnorm4x8(vec4(light / (1.3 * seen), coverage));
			screenLights[count++] = uvec4(floatBitsToUint(src), radiance);
		}
	}
}
