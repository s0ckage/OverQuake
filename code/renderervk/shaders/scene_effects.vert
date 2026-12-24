#version 450
#extension GL_EXT_control_flow_attributes : require
#extension GL_GOOGLE_include_directive : require
#include "scene_effects_params.glsl"

layout(set = 0, binding = 0) uniform sampler2D sceneColor;
layout(set = 1, binding = 0) uniform sampler2D sceneDepth;
layout(location = 0) in vec4 projectedLights[SCENE_LAMPS];
layout(location = 0) out vec2 frag_tex_coord;
layout(location = 1) flat out uvec4 screenLights[SCENE_LAMPS];
layout(location = 15) flat out vec3 sunCoverage;
out gl_PerVertex { vec4 gl_Position; };

float eyeDepth(float raw) {
	return abs(camera.projectionZ.y) / max(abs(raw + camera.projectionZ.x), 0.000001);
}

// Visibility is constant over the view. Sample at the fullscreen vertices.
// A narrow bar can hide the lens source while sky on both sides still scatters.
vec2 skyTap(vec2 anchor, vec2 radius, float farDepth, int samples, int k) {
    float a = 2.39996323 * float(k);
    float r2 = (float(k) + 0.5) / float(samples);
    vec2 p = anchor + radius * vec2(cos(a), sin(a)) * sqrt(r2);
    bool inside = all(greaterThan(p, vec2(0.0))) && all(lessThan(p, vec2(1.0)));
    float w = inside ? 1.0 - smoothstep(.15, 1.0, r2) : 0.0;
    return vec2(w * float(textureLod(sceneDepth, p, 0.0).r == farDepth), w);
}

float skyCoverage(vec2 anchor, vec2 radius, float farDepth, int samples) {
    // Issue independent depth reads before consuming their results. Keep the
    // original spiral, border weights and accumulation order for thin beams.
    vec2 sum = vec2(0.0);
    const int batch = 16;
    for (int k = 0; k < samples; k += batch) {
        vec2 taps[batch];
        [[unroll]] for (int i = 0; i < batch; ++i)
            taps[i] = skyTap(anchor, radius, farDepth, samples, k + i);
        [[unroll]] for (int i = 0; i < batch; ++i)
            sum += taps[i];
    }
    return sum.x / max(sum.y, 0.001);
}

vec2 solarCoverage() {
    bool rays = ((camera.atmosphere >> 16) & 255u) != 0u;
    bool flare = ((camera.focusSettings >> 16) & 127u) != 0u;
    if (camera.previousView[3].w <= 0.0 || (!rays && !flare))
        return vec2(0.0);
    vec2 xy = camera.sunDirectionXY;
    float z = sqrt(max(0.0, 1.0 - dot(xy, xy)));
    if (z <= 0.12)
        return vec2(0.0);
    vec2 uv = xy * camera.lens.xy / z * vec2(1.0, -1.0) * 0.5 + 0.5;
    vec2 texel = 1.0 / vec2(textureSize(sceneColor, 0));
    vec2 margin = min(uv, 1.0 - uv) * vec2(texel.y / texel.x, 1.0);
    if (min(margin.x, margin.y) <= -0.18)
        return vec2(0.0);
    vec2 aspect = vec2(texel.x / texel.y, 1.0);
    vec2 disc = aspect * 0.019;
    vec2 anchor = clamp(uv, disc, 1.0 - disc);
    float farDepth = camera.projectionZ.x > 0.0 ? 0.0 : 1.0;
    vec2 coverage = vec2(0.0);
    if (rays)
        coverage.x = skyCoverage(anchor, aspect * 0.105, farDepth, 384);
    if (flare)
        coverage.y = skyCoverage(anchor, disc, farDepth, 96);
    // Both direct light and its share of the skylight must reach zero
    // before the off-screen and behind-camera sampling cutoffs.
    float edge = min(margin.x, margin.y);
    float viewFade = smoothstep(-.18,.045,edge) * smoothstep(.12,.36,z);
    return smoothstep(vec2(0.), vec2(1.), coverage) * viewFade
         * vec2(1., smoothstep(-.025,.065,edge));
}

void main() {
    sunCoverage.xy = solarCoverage();
    // Detect openings even when the solar disc lies above the viewport.
    sunCoverage.z = 0.;
    if (camera.previousView[3].w != 0. && ((camera.atmosphere >> 16) & 255u) != 0u) {
        float farDepth = camera.projectionZ.x > 0.0 ? 0.0 : 1.0;
        sunCoverage.z = skyCoverage(vec2(.5,.17),vec2(.60,.29),farDepth,1152);
    }
	vec2 corner = vec2(gl_VertexIndex >> 1, 1 - (gl_VertexIndex & 1));
	gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
	frag_tex_coord = corner;
	// Pack the radiance and coverage together, retaining full position and
	// depth precision. Compact visible lights so empty slots cost no pixel work.
	for (int i = 0; i < SCENE_LAMPS; ++i)
		screenLights[i] = uvec4(0);
	if ((camera.focusMotion & (1u << 31)) == 0u)
		return;
    // Keep stable physical candidates through a camera turn. Occluded lamps
    // cannot evict a whole second row. Fade partial silhouettes only once.
    int count = 0;
    for (int i = 0; i < 2 * SCENE_LAMPS; ++i) {
        vec2 pair = (i & 1) == 0 ? projectedLights[i/2].xy : projectedLights[i/2].zw;
        if (pair.y <= 0.0) break;
        vec3 src = vec3(mod(pair.x,4096.0),floor(pair.x/4096.0),pair.y);
        src.xy /= 4095.0;
        vec2 stepUV = clamp(1.85 / src.z, .0016, .014) * vec2(abs(camera.lens.x / camera.lens.y), 1.0);
        vec3 light = vec3(0.0);
        float seen = 0.0;
        const int samples = 36;
        [[unroll]] for (int j = 0; j < samples; ++j) {
            float angle = 2.39996323 * float(j);
            vec2 offset = vec2(cos(angle),sin(angle))*sqrt((float(j)+.5)/float(samples));
            vec2 p = src.xy + stepUV*offset;
            float z = eyeDepth(textureLod(sceneDepth,p,0.0).r);
            float visible = 1.0-smoothstep(4.0,max(12.0,.035*src.z),abs(z-src.z));
            vec3 c = clamp(textureLod(sceneColor,p,0.0).rgb,0.0,1.3);
            float weight = visible*smoothstep(.15,.53,dot(c,vec3(.21,.72,.07)));
            light += weight*c;
            seen += weight;
        }
        float fade = smoothstep(20.,50.,src.z)*(1.-smoothstep(1400.,1800.,src.z));
        float coverage = smoothstep(.008,.65,seen/float(samples))*fade;
        if (coverage > .003) {
            uint radiance = packUnorm4x8(vec4(light/(1.3*seen),coverage));
            screenLights[count++] = uvec4(floatBitsToUint(src), radiance);
            if (count == SCENE_LAMPS) break;
        }
    }
}
