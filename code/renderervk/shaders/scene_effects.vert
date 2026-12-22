#version 450
#extension GL_GOOGLE_include_directive : require
#include "scene_effects_params.glsl"

layout(set = 0, binding = 0) uniform sampler2D sceneColor;
layout(set = 1, binding = 0) uniform sampler2D sceneDepth;
layout(location = 0) out vec2 frag_tex_coord;
layout(location = 1) flat out vec4 screenLights[6];
layout(location = 7) flat out vec3 screenLightColors[6];
layout(location = 13) flat out float sunCoverage;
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
	for (int i = 0; i < 6; ++i) {
		screenLights[i] = vec4(0.0);
		screenLightColors[i] = vec3(0.0);
	}
	if ((camera.focusMotion & (1u << 31)) == 0u ||
	    ((camera.atmosphere >> 16) & 255u) + ((camera.focusSettings >> 16) & 127u) == 0u)
		return;

	// Matrix xyz is free when shutter is closed. Slots are projected BSP lights,
    // never selected from player pixels or a screen-space search grid.
    for(int i=0;i<4;++i) {
        vec3 src = camera.previousView[i].xyz;
        if(camera.lens.z!=0.) {
            if(i==3) break;
            uint bits=floatBitsToUint(camera.previousView[i].w);
            src=vec3(float(bits&2047u)/2047.,float((bits>>11)&2047u)/2047.,float(bits>>22)*2.);
        }
        if(src.z<=0.) continue;
        vec2 stepUV = vec2(clamp(.95/src.z,.0025,.009)) / vec2(camera.lens.y/camera.lens.x,1.);
        vec3 light=vec3(0.);
        float seen=0.;
        // A fixed disc avoids rows of visibility samples switching together
        // when a pillar or roof moves across the emitter.
        const int samples = 48;
        for(int j=0;j<samples;++j) {
            float angle = 2.39996323 * float(j);
            vec2 offset = vec2(cos(angle),sin(angle)) * sqrt((float(j)+.5)/float(samples));
            vec2 p=src.xy+stepUV*2.4*offset;
            float z=eyeDepth(textureLod(sceneDepth,p,0.).r);
            float visible=1.-smoothstep(5.,max(14.,.045*src.z),abs(z-src.z));
            vec3 c=clamp(textureLod(sceneColor,p,0.).rgb,0.,1.3);
            light+=visible*c;
            seen+=visible*smoothstep(.12,.54,dot(c,vec3(.21,.72,.07)));
        }
        float margin=.5-max(abs(src.x-.5),abs(src.y-.5));
        float dist=src.z*length(vec3((src.xy*2.-1.)/camera.lens.xy,1.));
        float score=min(1.,margin*9.)/(dist+96.);
        float cut=camera.previousView[0].w;
        float fade=smoothstep(cut,cut+max(.00001,.16*cut),score);
        fade*=smoothstep(40.,82.,src.z)*(1.-smoothstep(1320.,1600.,src.z));
        screenLights[i]=vec4(src,fade*seen/float(samples));
        screenLightColors[i]=light/float(samples);
    }
}
