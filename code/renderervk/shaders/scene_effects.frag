#version 450
#extension GL_EXT_control_flow_attributes : require
#extension GL_GOOGLE_include_directive : require
#include "material_brdf.glsl"

layout(set = 0, binding = 0) uniform sampler2D sceneColor;
layout(set = 1, binding = 0) uniform sampler2D sceneDepth;
#ifdef OVA_WET_REFLECTIONS
layout(set = 2, binding = 0) uniform usampler2D sceneStencil;
#endif
#ifdef OVA_SSR_MATERIAL
#ifdef OVA_SSR_MATERIAL_MSAA
layout(set = 3, binding = 0) uniform usampler2DMS sceneMaterial;
#else
layout(set = 3, binding = 0) uniform usampler2D sceneMaterial;
#endif
#endif
#ifdef OVA_HALF_DOF_COMPOSITE
layout(set = 2, binding = 0) uniform sampler2D halfFocusColor;
#endif
#ifdef OVA_PLAYER_VELOCITY
#ifdef OVA_PLAYER_VELOCITY_MSAA
#define PLAYER_VELOCITY_SAMPLER sampler2DMS
#else
#define PLAYER_VELOCITY_SAMPLER sampler2D
#endif
#if defined(OVA_SSR_MATERIAL)
layout(set = 4, binding = 0) uniform PLAYER_VELOCITY_SAMPLER playerVelocity;
#elif defined(OVA_WET_REFLECTIONS)
layout(set = 3, binding = 0) uniform PLAYER_VELOCITY_SAMPLER playerVelocity;
#else
layout(set = 2, binding = 0) uniform PLAYER_VELOCITY_SAMPLER playerVelocity;
#endif
#endif
#include "scene_effects_params.glsl"

layout(location = 0) in vec2 frag_tex_coord;
#ifndef OVA_HALF_DOF_GATHER
layout(location = 1) flat in uvec4 screenLights[SCENE_LAMPS];
layout(location = 15) flat in vec3 sunCoverage;
#endif
layout(location = 0) out vec4 out_color;

const vec2 focusDisk[8] = vec2[8](
	vec2( 0.35,  0.12), vec2(-0.12,  0.35),
	vec2(-0.35, -0.12), vec2( 0.12, -0.35),
	vec2( 0.36,  0.88), vec2(-0.88,  0.36),
	vec2(-0.36, -0.88), vec2( 0.88, -0.36)
);
const vec2 flipY = vec2(1.0, -1.0);

float eyeDepth(float depth) {
	return abs(camera.projectionZ.y) / max(abs(depth + camera.projectionZ.x), 0.000001);
}

float viewDistance(vec2 uv) {
	return eyeDepth(textureLod(sceneDepth, uv, 0.0).r);
}

bool isSkyDepth(float depth) {
	// Vulkan clears both the far plane and the sky to zero with reversed depth.
	float farDepth = camera.projectionZ.x > 0.0 ? 0.0 : 1.0;
	return depth == farDepth;
}

// Interpolate visibility, never depth. A foreground tap must not be
// mistaken for sky, including at a reversed-Z silhouette.
float skyFootprint(vec2 uv, vec2 texel) {
    vec2 size = vec2(textureSize(sceneDepth,0));
    vec2 p = uv * size - .5;
    vec2 f = fract(clamp(p,vec2(0.),size-1.));
    vec4 depth = textureGather(sceneDepth, clamp(uv, .5*texel, 1.-.5*texel));
    vec4 sky = vec4(equal(depth, vec4(camera.projectionZ.x > 0. ? 0. : 1.)));
    vec2 border = clamp(min(p+1.,size-p),0.,1.);
    return border.x*border.y*mix(mix(sky.w,sky.z,f.x),mix(sky.x,sky.y,f.x),f.y);
}

// Sample along the projected ray, with a time-invariant substep offset.
float spatialPhase() {
    return fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(.06711056,.00583715))));
}
// The screen-space edge of a roof should roll off over a few pixels.
float skyRim(vec2 uv, vec2 texel) {
    // Four adjacent 2x2 footprints instead of four isolated point
    // samples. Never filter the scene colour or average raw depth.
    vec2 d = texel * 1.5;
    return .25 * (skyFootprint(uv+d,texel) + skyFootprint(uv-d,texel) +
                  skyFootprint(uv+vec2(d.x,-d.y),texel) + skyFootprint(uv+vec2(-d.x,d.y),texel));
}
float sunShaftVisibility(vec2 uv, vec2 ray, vec2 texel) {
    float sum = 0.0, jitter = spatialPhase();
    for(int i=0; i<32; ++i) {
        float t = (float(i)+jitter) / 32.;
        // Paired, stationary samples across a finite solar aperture.
        // The footprint collapses at the receiver, preserving silhouettes.
        float side = float((i*13)&31) * (2./31.) - 1.;
        vec2 across = vec2(-ray.y*texel.x/texel.y,ray.x*texel.y/texel.x);
        sum += (1.-t) * skyFootprint(uv+t*(ray+across*(.045*side)),texel);
    }
    return clamp(sum * .0625, 0., 1.);
}

float surfaceWeight(vec2 uv, float distance) {
	float sampleDistance = viewDistance(uv);
	float depthDelta = abs(sampleDistance - distance) / max(sampleDistance, distance);
	return 1.0 - smoothstep(0.05, 0.24, depthDelta);
}

float focusSurfaceWeight(vec2 uv, float distance, float focusDistance) {
	float sampleDepth = textureLod(sceneDepth, uv, 0.0).r;
	if (isSkyDepth(sampleDepth))
		return 0.0;
	float sampleDistance = eyeDepth(sampleDepth);
	if (sampleDistance <= focusDistance)
		return 0.0;
	float separation = (sampleDistance - distance) / max(sampleDistance, distance);
	float focusEnd = focusDistance + max(8.0, focusDistance * 0.05);
	return smoothstep(focusDistance, focusEnd, sampleDistance) *
		(1.0 - smoothstep(0.015, 0.11, -separation)) *
		(1.0 - smoothstep(0.065, 0.26, separation));
}

vec3 focusSurfaceColor(vec2 uv, vec2 texel, float distance, float focusDistance, bool resolvedDepth,
	out float coverage) {
	vec4 depths = textureGather(sceneDepth, uv);
	float farDepth = camera.projectionZ.x > 0.0 ? 0.0 : 1.0;
	vec4 denominators = max(abs(depths + camera.projectionZ.x), vec4(0.000001));
	float nearestDenominator = max(max(denominators.x, denominators.y), max(denominators.z, denominators.w));
	float farthestDenominator = min(min(denominators.x, denominators.y), min(denominators.z, denominators.w));
	float depthScale = abs(camera.projectionZ.y);
	float focusEnd = focusDistance + max(8.0, focusDistance * 0.05);
	// In the flat part of both depth weights the four taps are exactly
	// bilinear. Check the bounds before reconstructing each eye distance.
	if (all(notEqual(depths, vec4(farDepth))) &&
		depthScale >= focusEnd * nearestDenominator &&
		depthScale >= (distance * 0.985) * nearestDenominator &&
		depthScale * 0.935 <= distance * farthestDenominator) {
		coverage = 1.0;
		return textureLod(sceneColor, uv, 0.0).rgb;
	}
	vec4 distances = depthScale / denominators;
	vec4 separation = (distances - distance) / max(distances, vec4(distance));
	vec4 compatibility =
		(1.0 - smoothstep(0.015, 0.11, -separation)) * (1.0 - smoothstep(0.065, 0.26, separation));
	compatibility *= vec4(notEqual(depths, vec4(farDepth)));
	compatibility *= smoothstep(vec4(focusDistance), vec4(focusEnd), distances);

	// The gather components correspond to offsets (0,1), (1,1), (1,0), (0,0).
	vec2 fraction = fract(uv / texel - 0.5);
	vec4 footprint = vec4((1.0 - fraction.x) * fraction.y, fraction.x * fraction.y,
		fraction.x * (1.0 - fraction.y), (1.0 - fraction.x) * (1.0 - fraction.y));
	vec4 weights = footprint * compatibility;
	coverage = dot(weights, vec4(1.0));
	if (coverage <= 1e-6)
		return vec3(0.0);
	float minWeight = min(min(compatibility.x, compatibility.y), min(compatibility.z, compatibility.w));
	float maxWeight = max(max(compatibility.x, compatibility.y), max(compatibility.z, compatibility.w));
	float weightSpread = maxWeight - minWeight;
	if (weightSpread < 0.01)
		return textureLod(sceneColor, uv, 0.0).rgb;

	// Match each color texel to its depth across silhouettes and sky edges.
	vec3 color = vec3(dot(textureGather(sceneColor, uv, 0), weights),
		dot(textureGather(sceneColor, uv, 1), weights),
		dot(textureGather(sceneColor, uv, 2), weights)) / coverage;
	// Resolved color can contain samples from both layers, while resolved
	// depth only describes sample zero. Fade the attenuation in as the
	// footprint crosses the silhouette instead of squaring it at a cutoff.
	if (resolvedDepth)
		coverage *= mix(1.0, coverage, smoothstep(0.01, 0.65, weightSpread));
	return color;
}

void accumulate(vec2 uv, float distance, inout vec3 color, inout float weight) {
	float sameSurface = surfaceWeight(uv, distance);
	color += texture(sceneColor, uv).rgb * sameSurface;
	weight += sameSurface;
}

vec3 eyePosition(vec2 uv, float depth) {
	vec2 ndc = (uv * 2.0 - 1.0) * flipY;
	return vec3(ndc / camera.lens.xy * depth, depth);
}

vec2 projectedUV(vec3 point) {
	return point.xy * camera.lens.xy / point.z * flipY * 0.5 + 0.5;
}

vec3 sceneNormal(vec2 uv, float depth, vec2 texel, vec3 position, out float reflectionContinuity, out vec4 adjacent) {
	vec2 dx = vec2(texel.x, 0.0), dy = vec2(0.0, texel.y);
	float left = viewDistance(uv - dx), right = viewDistance(uv + dx);
	float top = viewDistance(uv - dy), bottom = viewDistance(uv + dy);
	adjacent = vec4(left, top, right, bottom);
	// Reciprocal eye depth changes linearly across a projected plane. Measuring
	// its second difference preserves grazing floors while fading thin edges,
	// hard normal changes and unstable silhouettes on curved geometry.
	vec2 before = depth / vec2(left, top) - 1.0;
	vec2 after = 1.0 - depth / vec2(right, bottom);
	vec2 curvature = abs(before - after);
	vec2 tolerance = 0.0015 + 0.30 * min(abs(before), abs(after));
	vec2 continuous = 1.0 - smoothstep(tolerance, tolerance * 3.0, curvature);
	reflectionContinuity = continuous.x * continuous.y;
	// Symmetric derivatives remove the left/right selection seam on planar surfaces.
    vec3 l = position - eyePosition(uv-dx,left), r = eyePosition(uv+dx,right)-position;
    vec3 t = position - eyePosition(uv-dy,top), b = eyePosition(uv+dy,bottom)-position;
    vec3 horizontal = mix(abs(l.z)<abs(r.z)?l:r, .5*(l+r), continuous.x);
    vec3 vertical = mix(abs(t.z)<abs(b.z)?t:b, .5*(t+b), continuous.y);
    if (max(abs(horizontal.z), abs(vertical.z)) > max(4.0, depth * 0.09))
		return vec3(0.0);
	vec3 normal = cross(horizontal, vertical);
	float area = dot(normal, normal);
	if (area < 0.000001)
		return vec3(0.0);
	normal *= inversesqrt(area);
	return dot(normal, position) > 0.0 ? -normal : normal;
}

#ifdef OVA_SSR_MATERIAL
ivec2 SceneMaterialPixel(vec2 uv) {
#ifdef OVA_SSR_MATERIAL_MSAA
	return ivec2(uv * vec2(textureSize(sceneMaterial)));
#else
	return ivec2(uv * vec2(textureSize(sceneMaterial, 0)));
#endif
}

vec3 DecodeProbeContribution(uvec4 material) {
	vec3 encoded = unpackUnorm4x8(material.g).rgb;
	return encoded * encoded;
}

bool ReadProbeContribution(ivec2 pixel, uvec4 first, out vec3 probe) {
	probe = vec3(0.0);
	uint sampleZero = first.b;
	if (sampleZero == 0u)
		return false;
	uint receiver = floatBitsToUint(texelFetch(sceneDepth, pixel, 0).r) >> 8u;
	if (max(sampleZero, receiver) - min(sampleZero, receiver) > 1u)
		return false;

	probe = DecodeProbeContribution(first);
#ifdef OVA_SSR_MATERIAL_MSAA
	// Scene color is resolved across all samples. Subtract a resolved probe
	// only where every sample belongs to this opaque depth neighbourhood.
	float receiverDistance = eyeDepth(uintBitsToFloat(receiver << 8u));
	int samples = textureSamples(sceneMaterial);
	for (int index = 1; index < samples; ++index) {
		uvec4 data = texelFetch(sceneMaterial, pixel, index);
		uint sampleDepth = data.b;
		if (sampleDepth == 0u || data.r != first.r)
			return false;
		float distance = eyeDepth(uintBitsToFloat(sampleDepth << 8u));
		if (abs(distance - receiverDistance) > max(0.40, receiverDistance * 0.005))
			return false;
		probe += DecodeProbeContribution(data);
	}
	probe /= float(samples);
#endif
	return true;
}
#endif

// SSR sees the lit color of the hit, including weapon flashes and additive
// effects. Roll off hot or vividly colored hits before compositing them.
float reflectionSourceWeight(float peak, float chroma) {
	float hot = smoothstep(0.76, 1.16, peak);
	float vivid = smoothstep(0.24, 0.62, chroma) * smoothstep(0.46, 0.86, peak);
	return 1.0 - max(0.65 * hot, 0.68 * vivid);
}

vec3 sceneReflection(vec3 base, vec3 start, vec3 normal, vec2 inner, float continuity) {
	float depth = start.z;
	float receiverRange = length(start);
	vec3 incident = normalize(start);
	vec3 geometricNormal = normal;
	float floorResponse = smoothstep(0.88, 0.975, dot(normal, camera.reflectionView.xyz));
	if (continuity < 0.001 || receiverRange >= 1400.)
		return base;
	float amount = abs(camera.projectionZ.w);
#ifdef OVA_WET_REFLECTIONS
	ivec2 stencilPixel = ivec2(frag_tex_coord * vec2(textureSize(sceneStencil, 0)));
	uint stencil = camera.projectionZ.w > 0.0 ? texelFetch(sceneStencil, stencilPixel, 0).r : 0u;
	uint bloodRoughness = (stencil & 0x40u) != 0u ? stencil & 0x3Fu : 0u;
#endif
#ifdef OVA_SSR_MATERIAL
	bool normalReceivers = amount > 7.0;
	if (normalReceivers)
		amount -= 8.0;
	bool materialReceivers = amount > 3.0;
	if (materialReceivers)
		amount -= 4.0;
	uvec4 receiver = uvec4(0u);
	ivec2 materialPixel = ivec2(0);
#ifdef OVA_WET_REFLECTIONS
	if (bloodRoughness > 0u) {
		materialReceivers = false;
		normalReceivers = false;
	}
#endif
	if (materialReceivers) {
		materialPixel = SceneMaterialPixel(frag_tex_coord);
		receiver = texelFetch(sceneMaterial, materialPixel, 0);
	}
	if (normalReceivers) {
		uint encodedNormal = (receiver.a & 0x80000000u) != 0u ? receiver.a : receiver.g;
		if ((encodedNormal & 0x80000000u) != 0u) {
			vec3 candidate = MaterialOctahedralNormal(unpackUnorm4x8(encodedNormal).rg);
			if (dot(candidate, geometricNormal) > 0.65 && dot(candidate, incident) < 0.0)
				normal = normalize(mix(geometricNormal, candidate, 0.38));
		}
	}
#endif
#ifdef OVA_WET_REFLECTIONS
	bool authoredReceivers = amount > 1.0;
	if (authoredReceivers)
		amount -= 2.0;
#endif
	// Preserve a conservative response on unauthored receivers.
	float grazing = 1.0 - clamp(-dot(normal, incident), 0.0, 1.0);
	float grazing2 = grazing * grazing;
	float glossyWall = 0.0;
#ifdef OVA_SSR_MATERIAL
	uint roughnessCode = receiver.r & 0x3Fu;
	if (roughnessCode > 0u)
		glossyWall = 1.0 - smoothstep(0.38, 0.59, float(roughnessCode - 1u) / 62.0);
#endif
	// The lower range stays subdued. At high settings preserve readable
	// reflections without relaxing occlusion or adding ray samples.
	float high = smoothstep(0.50, 0.96, amount);
	float response = mix(0.33 + 0.25 * grazing2 * grazing, 0.53 + 0.32 * grazing2, high);
	float receiverWeight = max(0.86 * floorResponse, 0.72 * glossyWall) * response;
	if (receiverWeight <= 0.0)
		return base;

	vec3 ray = reflect(incident, normal);
	float reach = min(896.0, receiverRange + 192.0);
	float previous = 4.0;
	bool inFront = false;
	int occludedProbes = 0;
	vec2 target = vec2(0.0);
	vec2 gradient = vec2(0.0);
	float scene = 0.0;
	float hitDistance = 0.0;
	float depthEdge = 0.0;
	float mask = 0.0;
	float strength = 0.0;
	vec2 texelSize = inner / 1.5;
	start += geometricNormal * 1.5;
	// Dense close samples preserve reflections of nearby moving geometry.
	// Increase spacing along the ray while keeping a fixed sample budget.
	for (int stepIndex = 1; stepIndex <= 16; ++stepIndex) {
		float step = (float(stepIndex) - 0.65 * spatialPhase()) / 16.0;
		float fraction = step * (0.22 + 0.78 * step);
		float probeDistance = 4.0 + reach * fraction;
		vec3 point = start + ray * probeDistance;
		if (point.z <= camera.projectionZ.z)
			break;
		target = projectedUV(point);
		if (any(lessThan(target, inner)) || any(greaterThan(target, 1.0 - inner)))
			break;
		scene = viewDistance(target);
		// The first-person gun's remapped depth cannot be an SSR hit or
		// establish an interval for a hit behind its silhouette.
		if (scene < 32.0)
			break;
		// A pickup between the eye and a receding floor ray is not a
		// receiver. Step past a short silhouette, then require a fresh
		// visible interval before accepting any background intersection.
		if (floorResponse > 0.5 && ray.z > 0.0 && scene + 2.0 < depth) {
			inFront = false;
			if (++occludedProbes > 4)
				break;
			continue;
		}
		if (point.z < scene) {
			inFront = true;
			occludedProbes = 0;
			previous = probeDistance;
			continue;
		}
		if (!inFront) {
			// Allow a nearby silhouette to uncover the ray. A longer run
			// behind opaque geometry has no visible crossing to refine.
			if (++occludedProbes >= 2)
				break;
			continue;
		}
		inFront = false;
		occludedProbes = 1;
		float stepSpan = probeDistance - previous;
		// Refine even steep hits. Coarse depth residuals vary by a full step
        // across a continuous sloping wall and produced regularly spaced bands.
        hitDistance = probeDistance;

		// Refine the first crossing and reject false hits at depth discontinuities.
		for (int i = 0; i < 7; ++i) {
			float middle = (previous + hitDistance) * 0.5;
			point = start + ray * middle;
			float middleDepth = viewDistance(projectedUV(point));
			if (point.z < middleDepth) {
				previous = middle;
			} else {
				hitDistance = middle;
				scene = middleDepth;
			}
		}
		point = start + ray * hitDistance;
		target = projectedUV(point);
		if (scene < 32.0 || isSkyDepth(textureLod(sceneDepth, target, 0.0).r))
			return base;
		float thickness = min(12.0, 2.0 + scene * 0.012 + min(stepSpan * 0.035, 1.25));
		float crossing = 1.0 - smoothstep(thickness * 0.30, thickness, point.z - scene);
		if (crossing < 0.01) {
			// A discontinuity can also fall inside the bisection interval.
			// Skip its near side without treating it as a solid mirror hit.
			if (floorResponse > 0.5 && ray.z > 0.0 && scene + 2.0 < depth)
				continue;
			return base;
		}
        // Perspective-correct depth is affine on a single plane. Curvature
        // across opposite samples rejects silhouettes without rejecting steep walls.
        vec2 hx = vec2(texelSize.x, 0.0);
        vec2 hy = vec2(0.0, texelSize.y);
        vec2 negative = vec2(viewDistance(target - hx), viewDistance(target - hy));
        vec2 positive = vec2(viewDistance(target + hx), viewDistance(target + hy));
        vec2 before = scene / max(negative, vec2(1.0));
        vec2 after = scene / max(positive, vec2(1.0));
        vec2 bend = abs(before + after - 2.0);
        depthEdge = smoothstep(0.006, 0.039, max(bend.x, bend.y));
        float confidence = (1.0 - depthEdge) * (1.0 - depthEdge);
		float contactFade = smoothstep(9.0, 52.0, hitDistance);
		vec2 edge = min(target, 1.0 - target);
		vec2 sourceScreen = frag_tex_coord;
		vec2 sourceEdge = min(sourceScreen, 1.0 - sourceScreen);
		float edgeFade = smoothstep(0.006, 0.094, min(edge.x, edge.y)) *
			smoothstep(0.0, 0.048, min(sourceEdge.x, sourceEdge.y));
		float receiverFade = smoothstep(40.0, 75.0, depth) *
			(1.0 - smoothstep(640.0, 1400.0, receiverRange));
		float rangeFade = 1.0 - smoothstep(0.55, 1.0, hitDistance / reach);
		mask = continuity * edgeFade * rangeFade * crossing * confidence * contactFade *
			amount * receiverFade;
		strength = receiverWeight * mask;
		if (strength >= 0.001) {
			gradient = (after - before) * 0.5;
			break;
		}
	}
	if (strength < 0.001)
		return base;
	vec3 reflected = texture(sceneColor, target).rgb;
	float sourcePeak = max(reflected.r, max(reflected.g, reflected.b));
	float sourceChroma = sourcePeak - min(reflected.r, min(reflected.g, reflected.b));
	float sourceWeight = reflectionSourceWeight(sourcePeak, sourceChroma);
	// Unclassified surfaces have a rough dielectric lobe. Its
    // footprint grows with travel and its visible energy follows Fresnel.
    // Authored roughness and wet surfaces override both terms below.
    float roughnessResponse = mix(.33,.94,grazing2*grazing2*grazing);
    float roughnessSpread = mix(2.6,1.12,grazing2);
	float receiverFresnel = 1.0;
#ifdef OVA_WET_REFLECTIONS
	if (bloodRoughness > 0u) {
		float bloodRoughnessValue = float(bloodRoughness - 1u) / 62.0;
		roughnessResponse = mix(0.80, 0.12, bloodRoughnessValue);
		roughnessSpread = mix(1.1, 2.5, bloodRoughnessValue);
	}
	// Reuse the same sample-zero stencil for puddles and authored receivers.
	bool wetCandidate = camera.projectionZ.w > 0.0 && floorResponse > 0.5;
	if (authoredReceivers || wetCandidate) {
		if (wetCandidate && (stencil & 0x40u) != 0u && bloodRoughness == 0u) {
			float angledResponse = 0.52 * smoothstep(0.49, 0.86, grazing);
			float wetStrength = max(floorResponse, angledResponse) * mask * (0.14 + 0.17 * grazing2);
			if (wetStrength < 0.001)
				return base;
			float gloss = min(0.53, wetStrength * 3.0) * sourceWeight;
			return mix(base, reflected * vec3(0.85, 0.68, 0.64), gloss);
		}
		uint encodedRoughness = stencil & 0x3Fu;
		if (authoredReceivers && encodedRoughness > 0u && bloodRoughness == 0u) {
			const float defaultRoughness = 0.65;
			float roughness = float(encodedRoughness - 1u) / 62.0;
			float roughness2 = roughness * roughness;
			// Normalize to perceptual roughness 0.65 on unmarked receivers.
			roughnessResponse = mix(1.0, 0.32, roughness2) /
				mix(1.0, 0.32, defaultRoughness * defaultRoughness);
			roughnessSpread = mix(0.66, 2.75, roughness2) /
				mix(0.66, 2.75, defaultRoughness * defaultRoughness);
		}
	}
#endif
#ifdef OVA_SSR_MATERIAL
	vec3 localProbe = vec3(0.0);
	vec3 materialFresnel = vec3(mix(0.10, 1.0, grazing2 * grazing2 * grazing));
	bool physicalMaterial = false;
	bool hasLocalProbe = false;
	if (materialReceivers) {
		// Multisampled material and hardware-resolved depth both use sample zero.
		uint packedMaterial = receiver.r;
		hasLocalProbe = ReadProbeContribution(materialPixel, receiver, localProbe);
		// A local probe already lit this surface. Keep it where its
		// contribution cannot be separated reliably from opaque color.
		if ((packedMaterial & 0x80000000u) != 0u && !hasLocalProbe)
			return base;
		uint encodedRoughness = packedMaterial & 0x3Fu;
		if (encodedRoughness > 0u) {
			const float defaultRoughness2 = 0.65 * 0.65;
			float roughness = float(encodedRoughness - 1u) / 62.0;
			float roughness2 = roughness * roughness;
			roughnessSpread = mix(0.66, 2.75, roughness2) / mix(0.66, 2.75, defaultRoughness2);
			physicalMaterial = (packedMaterial & 0x40000000u) != 0u;
			if (physicalMaterial) {
				vec3 encodedF0 = unpackUnorm4x8(packedMaterial >> 6).rgb;
				materialFresnel = MaterialFresnel(encodedF0 * encodedF0, 1.0 - grazing);
				roughnessResponse = mix(1.0, 0.32, roughness2);
			} else {
				roughnessResponse = 1.0;
				float encodedF0 = float((packedMaterial >> 6) & 0x1Fu) / 31.0;
				float fresnel = mix(encodedF0 * encodedF0, 1.0, grazing2 * grazing2 * grazing);
				receiverFresnel = clamp(fresnel / materialFresnel.r, 0.0, 2.2);
				receiverFresnel = max(receiverFresnel, high * floorResponse * 0.62 * smoothstep(0.0, 0.10, encodedF0));
				materialFresnel = vec3(fresnel);
			}
		}
	}
#endif
	// Filter dry surfaces without spreading reflections across depth edges.
	// Anchor detail in the center tap. Use a small depth-aware footprint
	// that gets softer over longer ray paths and near the hit silhouette.
	float coreWeight=2.0/max(1.,roughnessSpread);
    reflected *= coreWeight;
    float samples = coreWeight;
	float spread = mix(0.85, 2.8, max(depthEdge, smoothstep(40.0, 380.0, hitDistance)));
	spread *= roughnessSpread;
	for (int tap = 0; tap < 4; ++tap) {
		vec2 axis = tap < 2 ? vec2(0.894, 0.447) : vec2(-0.447, 0.894);
		vec2 steps = axis * (spread * (tap == 0 || tap == 2 ? -1.0 : 1.0));
		vec2 uv = target + steps * texelSize;
		if (any(lessThan(uv, inner)) || any(greaterThan(uv, 1.0 - inner)))
			continue;
		float predicted = 1.0 + dot(gradient, steps);
		float residual = abs(scene / viewDistance(uv) - predicted);
		float sameSurface = 1.0 - smoothstep(0.012, 0.045, residual);
		if (sameSurface <= 0.0)
			continue;
		reflected += texture(sceneColor, uv).rgb * sameSurface;
		samples += sameSurface;
	}
	vec3 reflectedLight = reflected / samples;
	float peak = max(reflectedLight.r, max(reflectedLight.g, reflectedLight.b));
	float chroma = peak - min(reflectedLight.r, min(reflectedLight.g, reflectedLight.b));
	// Keep a narrow flash from regaining full strength as the surrounding
	// taps dilute its brightness or saturation.
	strength *= min(sourceWeight, reflectionSourceWeight(peak, chroma));
	float brightChroma = smoothstep(0.22, 0.62, chroma) * smoothstep(0.32, 0.73, peak);
	float reflectedLuma = dot(reflectedLight, vec3(0.2126, 0.7152, 0.0722));
	reflectedLight = mix(reflectedLight, vec3(reflectedLuma), 0.68 * brightChroma);
	reflectedLight /= 1.0 + 0.72 * max(0.0, peak - 0.55) + 0.67 * brightChroma;
#ifdef OVA_SSR_MATERIAL
	if (physicalMaterial || hasLocalProbe) {
		// Remove the verified probe contribution from opaque color before
		// decoding it. Combine the remaining light and SSR in linear space.
		float replacementConfidence = smoothstep(14.0, 72.0, hitDistance) * (1.0 - 0.75 * depthEdge);
		vec3 replacedProbe = hasLocalProbe ? localProbe * replacementConfidence : vec3(0.0);
		vec3 unreflected = max(base - replacedProbe, vec3(0.0));
		vec3 linearSpecular = reflectedLight * reflectedLight * materialFresnel * mix(0.45 * 0.45, 0.68 * 0.68, high);
		vec3 withSsr = sqrt(unreflected * unreflected + linearSpecular);
		// Strength already includes angle and hit confidence. On rough
		// dielectric floors the linear highlight alone loses all local
		// contrast after grading. Blend a bounded fraction of the same
		// valid hit, keeping the authored specular colour and probe mask.
		float finish = floorResponse * high * replacementConfidence * smoothstep(0.36, 0.89, roughnessResponse);
		float spec = max(materialFresnel.r, max(materialFresnel.g, materialFresnel.b));
		float reflectedFraction = finish * smoothstep(0.004, 0.045, spec) * (0.44 + 0.32 * grazing);
		withSsr = mix(withSsr, clamp(reflectedLight, 0.58 * unreflected, unreflected + 0.38), reflectedFraction);
		return mix(base, withSsr, min(strength * roughnessResponse, 1.0));
	}
#endif
	vec3 delta = reflectedLight - base;
	// Compress exceptional highlights uniformly across channels. Ordinary
	// reflected objects keep their color, including darker silhouettes.
	float baseLight = dot(base, vec3(0.2126, 0.7152, 0.0722));
	float contrast = mix(0.20, 0.25, floorResponse) + baseLight * 0.20;
	float highlight = max(max(delta.r, delta.g), delta.b);
	delta *= contrast / (contrast + max(0.0, highlight));
	// A nearby crossing or a depth silhouette is weak evidence for
	// removing light from the receiver. Preserve positive reflected
	// radiance while limiting the dark contact contour.
	float darkHitConfidence = smoothstep(36.0, 158.0, hitDistance) * (1.0 - depthEdge);
	float darkLimit = 0.46 * darkHitConfidence;
	vec3 removable = darkLimit * base;
	float weight = min(strength * roughnessResponse * receiverFresnel, 0.72);
	return base + max(delta, -removable) * weight;
}

vec3 contactNormal(vec3 position, vec3 normal, vec2 texel, float continuity, vec4 adjacent) {
	if (continuity >= 0.78 && dot(normal, normal) >= 0.5)
		return normal;

	// At a crease, the nearest depth can belong to the other face. Use the
	// one-sided derivative whose inverse-depth slope reaches the center.
	vec3 axis[2];
	for (int i = 0; i < 2; ++i) {
		vec2 stepUV = i == 0 ? vec2(texel.x, 0.0) : vec2(0.0, texel.y);
		vec2 uv = frag_tex_coord;
		float negative = adjacent[i];
		float positive = adjacent[i + 2];
		float before = abs(1.0 - 2.0 * position.z / negative + position.z / viewDistance(uv - 2.0 * stepUV));
		float after = abs(1.0 - 2.0 * position.z / positive + position.z / viewDistance(uv + 2.0 * stepUV));
		axis[i] = before < after ? position - eyePosition(uv - stepUV, negative) :
			eyePosition(uv + stepUV, positive) - position;
	}
	vec3 plane = cross(axis[0], axis[1]);
	float area = dot(plane, plane);
	if (area < 0.000001 || max(abs(axis[0].z), abs(axis[1].z)) > max(4.0, position.z * 0.09))
		return normal;
	return plane * inversesqrt(area) * (dot(plane, position) > 0.0 ? -1.0 : 1.0);
}

// Only invoke from uniform control flow. In a continuous quad this
// reconstructs the central estimate plus its two axial neighbours.
// Lost support at depth discontinuities stays with the centre sample.
float filterScattering(float value, float depth) {
    vec2 stepZ=abs(vec2(dFdxFine(depth),dFdyFine(depth)))/max(1.,depth);
    vec2 compatible=1.-smoothstep(vec2(.008),vec2(.036),stepZ);
    vec2 delta=vec2(dFdxFine(value),dFdyFine(value));
    vec2 direction=1.-2.*mod(floor(gl_FragCoord.xy),2.);
    return value+.25*dot(direction*compatible,delta);
}

// Evaluate the angle above the receiver plane at actual pixel centers.
float contactOcclusion(vec3 position, vec3 normal, vec2 texel, vec2 inner) {
    vec2 pixels = clamp(0.5 * camera.lens.xy / (position.z * texel) * 23.,vec2(2.),vec2(54.));
    float angle = spatialPhase() * 6.2831853;
    vec2 dir = vec2(cos(angle),sin(angle));
    float total = 0.;
    // Stratify interleaved radii across the quad. Reconstruct each
    // offset in eye space without subtracting large world positions.
    vec2 pixelToEye = texel * (2. * flipY / camera.lens.xy);
    vec2 rayXY = position.xy / position.z;
    float bias = max(.12,.00045*position.z);
    float offset = .17 + .11 * mod(floor(gl_FragCoord.x)+floor(gl_FragCoord.y),2.);
    [[unroll]] for(int i=0;i<4;++i) {
        vec2 stepPixels=round(dir*pixels*(offset+.22*float(i)));
        dir=mat2(-.7373689,.6754903,-.6754903,-.7373689)*dir;
        vec2 uv=frag_tex_coord+stepPixels*texel;
        float z=viewDistance(clamp(uv,inner,1.-inner));
        float dz=z-position.z;
        vec3 delta=vec3(rayXY*dz+stepPixels*pixelToEye*z,dz);
        float rr=max(.001,dot(delta,delta));
        float h=(dot(delta,normal)-bias)*inversesqrt(rr);
        if(z>=32. && all(greaterThanEqual(uv,inner)) && all(lessThanEqual(uv,1.-inner)))
            total+=max(0.,h-.055)*max(0.,1.-rr/900.);
    }
    return total*.168;
}

float directionalContactShadow(vec3 position, vec3 normal, vec3 sunDirection, vec2 inner) {
	float facing = dot(normal, sunDirection);
	if (facing <= 0.12)
		return 0.0;
	float shadow = 0.0;
	for (int i = 1; i <= 4; ++i) {
		float reach = float(i) * 6.0;
		vec3 ray = position + normal * 2.0 + sunDirection * reach;
		if (ray.z <= camera.projectionZ.z)
			break;
		vec2 uv = projectedUV(ray);
		if (any(lessThan(uv, inner)) || any(greaterThan(uv, 1.0 - inner)))
			break;
		float scene = viewDistance(uv);
		if (scene < 32.0)
			break;
		float delta = ray.z - scene;
		shadow = max(shadow, smoothstep(1.0, 4.0, delta) *
			(1.0 - smoothstep(5.0, 12.0, delta)) * (1.0 - smoothstep(8.0, 30.0, reach)));
	}
	return shadow * smoothstep(0.12, 0.40, facing);
}

#ifdef OVA_HALF_DOF_COMPOSITE
float UpsampleFarFocus(float distance, float focusPlane, out vec3 focusedColor) {
	// On a continuous surface the bilateral weights all reduce to bilinear
	// weights. Fetch four depths together and use the hardware color filter.
	vec4 sampleDepths = textureGather(halfFocusColor, frag_tex_coord, 3);
	const float depthAgreement = 1.0 - 0.015;
	float nearest = min(min(sampleDepths.x, sampleDepths.y), min(sampleDepths.z, sampleDepths.w));
	float farthest = max(max(sampleDepths.x, sampleDepths.y), max(sampleDepths.z, sampleDepths.w));
	if (nearest > focusPlane && nearest >= distance * depthAgreement && farthest * depthAgreement <= distance) {
		focusedColor = textureLod(halfFocusColor, frag_tex_coord, 0.0).rgb;
		return 1.0;
	}

	ivec2 size = textureSize(halfFocusColor, 0);
	vec2 grid = frag_tex_coord * vec2(size) - 0.5;
	ivec2 first = ivec2(floor(grid));
	vec2 fraction = fract(grid);
	vec3 total = vec3(0.0);
	float weight = 0.0;
	for (int i = 0; i < 4; ++i) {
		ivec2 offset = ivec2(i & 1, i >> 1);
		ivec2 pixel = clamp(first + offset, ivec2(0), size - 1);
		vec4 sampleFocus = texelFetch(halfFocusColor, pixel, 0);
		float sampleDistance = sampleFocus.a;
		if (sampleDistance <= focusPlane)
			continue;
		float relativeSeparation = abs(sampleDistance - distance) / max(sampleDistance, distance);
		vec2 spatial = mix(1.0 - fraction, fraction, vec2(offset));
		float contribution = spatial.x * spatial.y * (1.0 - smoothstep(0.015, 0.05, relativeSeparation));
		if (contribution > 0.0) {
			total += sampleFocus.rgb * contribution;
			weight += contribution;
		}
	}
	focusedColor = total / max(weight, 0.001);
	// Fade into the full-resolution gather as valid depth support falls away.
	return smoothstep(0.12, 0.42, weight);
}
#endif

const vec3 sRGB = vec3(.2126,.7152,.0722);
vec3 filmChroma(vec3 color, float luminance, float amount) {
    float peak = max(color.r,max(color.g,color.b));
    float low = min(color.r,min(color.g,color.b));
    float vivid = smoothstep(0.12,0.52,peak-low);
    float light = smoothstep(0.06,0.32,peak);
    return mix(color,vec3(luminance),amount*vivid*light);
}
vec3 cinemaGrade(vec3 color, float strength) {
	float y = dot(color, sRGB);
	float tone = clamp(y, 0.0, 1.0);
	float shadows = (1.0 - smoothstep(0.12, 0.50, tone)) * smoothstep(0.015, 0.14, tone);
	float warmth = smoothstep(0.22, 0.68, tone) * (1.0 - smoothstep(0.76, 1.05, tone));
	// Keep stone and metal neutral. Restore low-chroma midtones and
    // compress the shoulder by luminance to avoid clipping individual hues.
    vec3 graded = filmChroma(color,y,0.24);
    graded = mix(vec3(y),graded,1.0 + 0.14 * warmth);
    graded *= vec3(1.0 - 0.065 * shadows + 0.065 * warmth, 1.0 + 0.016 * warmth,
                   1.0 + 0.085 * shadows - 0.060 * warmth);
    graded += vec3(0.23 * tone * (tone - 0.43) * (1.0 - tone));
    float excess = max(0.0,y - 0.72);
    graded *= (0.72 + excess / (1.0 + 1.5 * excess)) / max(0.72,y);
    return mix(color, max(graded, 0.0), strength);
}

// Grade the scene before display encoding. Keep a single white point:
// hue comes from the surface and the light, including in the shadows.
vec3 technicolorGrade(vec3 color, float strength) {
    float y = dot(color, sRGB);
    float pivot = smoothstep(.035, .37, y);
    float curve = .83 + .24 * pivot;
    // Fade back to unity towards emissive peaks, never invert the HDR slope.
    curve = mix(curve, 1., smoothstep(.38, .96, y));
    // Mild adaptation to warm baked light, weighted away from emitters.
    float adapt = smoothstep(.01,.08,y) * (1. - smoothstep(.24,.68,y));
    vec3 balance = vec3(1.) + vec3(-.051,.004,.105) * adapt;
    return mix(color, filmChroma(color, y, .14) * balance * curve, strength);
}

// Contrast-adaptive directional edge filter on the HDR scene before UI.
float oqLuma(vec3 c){return sqrt(max(0.,dot(c,vec3(.2126,.7152,.0722))));}
vec3 oqEdgeAA(vec2 uv,vec2 t,vec3 center,bool aa,bool sharpen){
    float nw=oqLuma(textureLod(sceneColor,uv-t,0.).rgb);
    float ne=oqLuma(textureLod(sceneColor,uv+t*vec2(1,-1),0.).rgb);
    float sw=oqLuma(textureLod(sceneColor,uv+t*vec2(-1,1),0.).rgb);
    float se=oqLuma(textureLod(sceneColor,uv+t,0.).rgb);
    float m=oqLuma(center);
    float lo=min(m,min(min(nw,ne),min(sw,se)));
    float hi=max(m,max(max(nw,ne),max(sw,se)));
    // Reuse the edge taps and preserve hue. Suppress halos at high contrast.
    if (sharpen && m > .0001) {
        float detail=m-.25*(nw+ne+sw+se);
        float gain=.32*(1.-smoothstep(.06,.20,hi-lo));
        float goal=clamp(m+gain*detail,lo,hi);
        center*=clamp(goal*goal/(m*m),.88,1.12);
    }
    if(!aa || hi-lo<max(.026,hi*.12)) return center;
    vec2 dir=vec2(sw+se-nw-ne,nw+sw-ne-se);
    float bias=max(.008,(nw+ne+sw+se)*.03125);
    dir=clamp(dir/(min(abs(dir.x),abs(dir.y))+bias),-6.,6.)*t;
    vec3 a=.5*(textureLod(sceneColor,uv-dir/6.,0.).rgb+textureLod(sceneColor,uv+dir/6.,0.).rgb);
    vec3 b=.5*a+.25*(textureLod(sceneColor,uv-dir*.5,0.).rgb+textureLod(sceneColor,uv+dir*.5,0.).rgb);
    return mix(center,(oqLuma(b)<lo || oqLuma(b)>hi)?a:b,.85);
}

void sceneEffects() {
	out_color = texture(sceneColor, frag_tex_coord);
	float centerDepth = textureLod(sceneDepth, frag_tex_coord, 0.0).r;
	float distance = eyeDepth(centerDepth);
	vec2 texel = 1.0 / vec2(textureSize(sceneColor, 0));
	bool aa=(uint(camera.atmosphere) & (1u << 31)) != 0u;
    bool sharpen=(camera.focusSettings & (1u << 14)) != 0u;
    if(aa || sharpen) out_color.rgb=oqEdgeAA(frag_tex_coord,texel,out_color.rgb,aa,sharpen);
    vec3 color = out_color.rgb * 2.0;
	float weight = 2.0;
	uint focusSettings = camera.focusSettings;
	float defocus = 0.;
	float focus = float(focusSettings & 127u) * 0.01;
	if (focus > 0.0 && !isSkyDepth(centerDepth)) {
		bool raceView = (focusSettings & (1u << 23)) != 0;
		bool linearColor = (focusSettings & (1u << 7)) != 0;
		bool resolvedDepth = (focusSettings & (1u << 15)) != 0;
		float focusDistance = float((camera.focusMotion >> 7) & 4095u);
		if (focusDistance == 0.0)
			focusDistance = raceView ? 560.0 : 384.0;
		float transitionDistance = max(float((camera.focusMotion >> 19) & 4095u), 1.0);
		float coc = max(0.0, 1.0 - focusDistance / distance);
		float blurStart = max(focusDistance, 256.0);
		float farFade = smoothstep(0.0, transitionDistance, distance - blurStart);
		float radius = 22.0 * focus * (raceView ? 0.72 : 1.0) * coc * farFade;
		radius *= clamp(1.0 / (texel.y * 1080.0), 0.65, 1.7);
		// Keep the line of aim clearer than the distant peripheral scene.
		vec2 fromAim = (frag_tex_coord - 0.5) * vec2(texel.y / texel.x, 1.0);
		radius *= mix(0.40, 1.0, smoothstep(0.065, 0.26, length(fromAim)));
		uint optics = focusSettings >> 24;
		if (optics != 0u)
			radius *= float(optics + 31u) * (1.0 / 128.0);
		if (radius >= 0.5) {
#ifdef OVA_HALF_DOF_COMPOSITE
			vec3 halfFocus;
			halfFocus=vec3(0.);
            float halfBlend = smoothstep(2.0, 3.6, radius);
			if (halfBlend > 0.0)
				halfBlend *= UpsampleFarFocus(distance, blurStart, halfFocus);
			if (halfBlend < 1.0) {
#endif
			vec2 radial = frag_tex_coord - 0.5;
			float fringe = float((focusSettings >> 8) & 63u) * 0.01 * smoothstep(1.0, 5.0, radius);
			float centerWeight;
			float aperture = smoothstep(0.5, 1.35, radius);
			defocus = aperture;
			// Vogel disk with Gaussian apodization. Rotation is stable across frames.
            // Grow the same spiral continuously. Whole-ring changes
            // make defocus jump on receding floors and moving cameras.
            float count=clamp(2.+2.*radius,6.,32.);
            int taps=int(ceil(count));
            float phase = spatialPhase() * 6.2831853;
            vec2 dir = vec2(cos(phase),sin(phase));
            float invTaps = 1.0/count;
            centerWeight = mix(1.4,0.36,smoothstep(.6,3.2,radius));
			vec3 focusWeights = vec3(centerWeight);
			vec3 focusColor = out_color.rgb * centerWeight;
			vec2 limits = 0.5 * texel;
			weight = centerWeight;
			for (int i = 0; i < taps; ++i) {
                float segment=min(1.,count-float(i));
                float r2 = (float(i)+.5*segment)*invTaps;
                vec2 tap = dir * sqrt(r2);
                dir = mat2(-.7373689,.6754903,-.6754903,-.7373689) * dir;
                vec2 uv = clamp(frag_tex_coord + texel * radius * tap, limits, 1.0 - limits);
				float coverage;
				vec3 sampleColor;
				if (linearColor) {
					sampleColor = focusSurfaceColor(uv, texel, distance, blurStart, resolvedDepth, coverage);
				} else {
					coverage = focusSurfaceWeight(uv, distance, blurStart);
					if (coverage == 0.0)
						continue;
					sampleColor = texture(sceneColor, uv).rgb;
				}
				float surface = segment * coverage * aperture * exp2(-3.1*r2);
				float dispersion = fringe * dot(tap, radial) * 1.35;
				vec3 wavelength = surface * (1.0 + dispersion * vec3(0.78, -0.82, 1.0));
				focusColor += sampleColor * wavelength;
				focusWeights += wavelength;
				weight += surface;
			}
			color = focusColor / focusWeights * weight;
#ifdef OVA_HALF_DOF_COMPOSITE
			}
			if (halfBlend > 0.0)
				color = mix(color, halfFocus * weight, halfBlend);
#endif
		}
	}
#ifdef OVA_HALF_DOF_GATHER
	// The float scratch stores eye depth in alpha, keeping it paired with
	// each gathered color without a second full-resolution depth lookup.
	out_color = vec4(color / weight, isSkyDepth(centerDepth) ? 0.0 : min(distance, 65504.0));
	return;
#endif
	vec2 modelDisplacement = vec2(0.0);
#ifdef OVA_PLAYER_VELOCITY
	if (camera.lens.z < 0.0)
		#ifdef OVA_PLAYER_VELOCITY_MSAA
        // Depth and motion come from the same raster sample. The pipeline
        // masks out every other sample before testing the opaque scene depth.
        modelDisplacement = texelFetch(playerVelocity, ivec2(gl_FragCoord.xy), 0).rg;
#else
        modelDisplacement = texture(playerVelocity, frag_tex_coord).rg;
#endif
#endif
	bool movesModel = any(notEqual(modelDisplacement, vec2(0.0)));
	if (camera.lens.z != 0.0 && (distance > 96.0 || movesModel)) {
		vec2 ndc = (frag_tex_coord * 2.0 - 1.0) * flipY;
		vec3 current = eyePosition(frag_tex_coord, distance);
		vec3 previous = (camera.previousView * vec4(current, 1.0)).xyz;
		if (previous.z > camera.projectionZ.z) {
			vec2 past = previous.xy / previous.z * camera.lens.xy;
			vec2 uvDisplacement = (past - ndc) * flipY * 0.5 + modelDisplacement;
			vec2 pixels = uvDisplacement / texel * abs(camera.lens.z);
			float radius = 18.0 * clamp(1.0 / (texel.y * 1080.0), 0.65, 1.7);
			pixels *= min(1.0, radius / max(0.01, length(pixels)));
			pixels *= (float(camera.focusMotion & 127u) * 0.01) * (movesModel ? smoothstep(48.0, 144.0, distance) : smoothstep(96.0, 480.0, distance));
			pixels *= 1. - defocus;
            if (dot(pixels, pixels) >= 0.25) {
				for (int i = 1; i <= 4; ++i)
					accumulate(frag_tex_coord + pixels * texel * (0.25 * float(i)), distance, color, weight);
			}
		}
	}
	out_color.rgb = color / weight;
	float haze = float((camera.atmosphere >> 8) & 255) * 0.01;
	if (haze > 0.0 && !isSkyDepth(centerDepth)) {
		float range = length(eyePosition(frag_tex_coord, distance));
		vec3 profile = vec3(camera.previousView[0].w, camera.previousView[1].w, camera.previousView[2].w);
		if (range > profile.x) {
			// A fixed world-space transition is independent of PVS and view angle.
			float span = profile.y > 0.0 ? max(512.0, profile.y - profile.x) : 1800.0;
			float travel = (range - profile.x) / span;
			float amount = haze * (1.0 - exp(-profile.z * travel * smoothstep(0.0, 1.0, travel)));
            float scatter = .65 * amount * (1. - defocus);
            if (scatter > 0.) {
                float radius = mix(0.7, 2.4, amount) * clamp(1.0 / (texel.y * 1080.0), 0.65, 1.7);
                vec3 soft = out_color.rgb;
                float softWeight = 1.;
                float tolerance = max(8., distance * .015);
                for (int i = 0; i < 4; ++i) {
                    vec2 uv = clamp(frag_tex_coord + 2.7 * texel * radius * focusDisk[i], texel * .5, 1. - texel * .5);
                    float raw = textureLod(sceneDepth, uv, 0.).r;
                    float tapWeight = isSkyDepth(raw) ? 0. :
                        .5 * (1. - smoothstep(tolerance, 2. * tolerance, abs(eyeDepth(raw) - distance)));
                    if (tapWeight > 0.)
                        soft += textureLod(sceneColor, uv, 0.).rgb * tapWeight;
                    softWeight += tapWeight;
                }
                out_color.rgb = mix(out_color.rgb, soft / softWeight, scatter);
            }
            out_color.rgb *= 1. - .58 * amount;
		}
	}
	float rays = float((camera.atmosphere >> 16) & 255) * 0.01;
	float flare = float((focusSettings >> 16) & 127u) * 0.01;
	float contactStrength = float((camera.atmosphere >> 24) & 127) * 0.01;
	vec3 sunDirection = vec3(camera.sunDirectionXY,
		sqrt(max(0.0, 1.0 - dot(camera.sunDirectionXY, camera.sunDirectionXY))));
#ifndef OVA_HALF_DOF_GATHER
	bool screenSource = (camera.focusMotion & (1u << 31)) != 0u;
	if (screenSource && (rays > 0.0 || flare > 0.0)) {
		vec2 aspect = vec2(texel.y / texel.x, 1.0);
		vec3 lampGlow = vec3(0.0);
		for (int source = 0; source < SCENE_LAMPS; ++source) {
			uvec4 packedLight = screenLights[source];
			if (packedLight.w == 0u)
				break;
			vec4 radiance = unpackUnorm4x8(packedLight.w);
			vec4 screenLight = vec4(uintBitsToFloat(packedLight.xyz), radiance.a);
			vec2 ray = screenLight.xy - frag_tex_coord;
            // Project a local volume instead of painting a fixed screen-space disc.
            float radius = length(ray * aspect);
            float extent = clamp(34.0 * abs(camera.lens.y) / screenLight.z, .023, .132);
            if (radius >= extent) continue;
            float edge = min(min(screenLight.x,1.-screenLight.x),min(screenLight.y,1.-screenLight.y));
            float softness = clamp(.025 * screenLight.z, 6., 18.);
            float visibility = screenLight.w * smoothstep(0., .025, edge)
                * smoothstep(-softness, 0., distance - screenLight.z);
            if (visibility < .0001) continue;
            float t = radius / extent;
            float scatter = 0.;
            if (rays > 0.) {
                vec3 lamp = eyePosition(screenLight.xy, screenLight.z);
                vec3 sight = normalize(eyePosition(frag_tex_coord, 1.));
                // Closest point on the visible ray, clipped to opaque geometry.
                vec3 air = sight * min(dot(sight,lamp), distance / max(.01,sight.z));
                vec3 offset = lamp-air;
                float clear = 1.;
                for (int i = 1; i <= 3; ++i) {
                    vec3 path = air + offset * (.25 * float(i));
                    float gap = viewDistance(projectedUV(path)) - path.z;
                    clear = min(clear,smoothstep(-softness, -.2 * softness, gap));
                }
                scatter = .16 * rays * clear / (1. + dot(offset,offset) / 470.);
            }
            float core = .28 * exp(-240. * t*t);
            float bloom = .12 * exp(-10. * t*t);
            float veil = (1. - smoothstep(.35,1.,t)) * visibility;
            lampGlow += radiance.rgb * 1.3 * veil * (scatter + flare * (core + bloom));
		}
		out_color.rgb += lampGlow / (1.0 + 2.0 * max(lampGlow.r, max(lampGlow.g, lampGlow.b)));
	}
	// Sky shafts extend below a visible skylight, without moving the lens flare.
    // Trace up to the frame boundary. The depth mask breaks the shafts at roof beams.
    if (rays > 0. && sunCoverage.z > 0.) {
        float scattering=0.;
        vec2 uv = frag_tex_coord;
        // Wide skylines should not light the whole arena like a shaft.
        // Preserve narrow apertures, fading scattered light below the lintel.
        float openSkyFade = 1.-.55*smoothstep(.105,.56,sunCoverage.z);
        float opening = smoothstep(0.,.038,sunCoverage.z)*openSkyFade;
        float fade = smoothstep(80.,440.,distance) * exp(-2.7*uv.y*uv.y);
        float weight = fade*opening*(1.-sunCoverage.x);
        // Below half a display level, even a fully open beam is invisible.
        float peak = .067*rays*weight;
        if (peak > .0019 && !isSkyDepth(centerDepth)) {
            vec2 axis=vec2(0.,-1.);
            if (abs(camera.reflectionView.y)>.25)
                axis.x=camera.reflectionView.x*texel.x/(texel.y*abs(camera.reflectionView.y));
            // Integrate the visible aperture in two dimensions. Endpoints
            // cannot bracket a roof with several openings. Stratify along
            // the shaft and use a low-discrepancy transverse sequence.
            float span=min(.60,uv.y);
            float stepY=span/24.;
            float extinction=8.*stepY/max(.1,uv.y);
            float spread=mix(.08,.16,smoothstep(80.,440.,distance));
            float tailScale=max(.012,peak);
            float saturated=log(tailScale/.0015)/extinction;
            vec2 slope=axis/axis.y;
            vec2 parity=mod(floor(gl_FragCoord.xy),2.);
            // Offset all four lanes, decorrelating adjacent quads. Two
            // repeated row heights made roof edges snap into horizontal bands.
            float lane=2.*abs(parity.x-parity.y)+parity.y;
            float phase=(lane+.25+.50*fract(dot(floor(gl_FragCoord.xy*.5),
                         vec2(.75487767,.56984029))))*.25;
            float sky=0.;
            for(int j=0;j<24;j++){
                float y=(float(j)+phase)*stepY;
                float travel=uv.y-y;
                float radius=(texel.x/texel.y)*(.024+spread*travel);
                // Triangular aperture, sampled by inverse CDF. Use fixed
                // screen-space phase so a stationary view never scintillates.
                float u=2.*fract(float(j)*.61803399+.5+.36*(phase-.5))-1.;
                float side=u/(1.+sqrt(max(0.,1.-abs(u))));
                vec2 q=uv-slope*travel+vec2(side*radius,0.);
                vec4 depths=textureGather(sceneDepth,clamp(q,.5*texel,1.-.5*texel));
                vec4 visible=vec4(equal(depths,vec4(camera.projectionZ.x>0.?0.:1.)));
                float coverage=dot(visible,vec4(.25))*smoothstep(0.,.012,min(q.x,1.-q.x));
                float rowWeight=smoothstep(0.,.075,y)*smoothstep(0.,.036,travel)
                           *exp(-3.2*travel)*(1.-smoothstep(.46,.60,y));
                sky+=coverage*rowWeight;
                if(sky>=saturated) break;
            }
            float tail=exp(-sky*extinction);
            float beam=1.-tail*smoothstep(.0015,.0045,tailScale*tail);
            scattering=peak*beam;
        }
        out_color.rgb+=vec3(1.,.88,.71)*filterScattering(scattering,distance);
    }
    if (any(greaterThan(sunCoverage.xy, vec2(0.0)))) {
		vec2 sunUV = projectedUV(sunDirection);
		vec2 ray = sunUV - frag_tex_coord;
		vec2 aspect = vec2(texel.y / texel.x, 1.0);
		float radiusFromSun = length(ray * aspect);
		float cone = 1.0 - smoothstep(0.12, 0.65, radiusFromSun);
		if (cone > 0.0 || flare > 0.0) {
            float shaftAperture = sunCoverage.x
                * (1.-.72*smoothstep(.22,.72,sunCoverage.z));
            float flareAperture = sunCoverage.y;
			uint packedSun = uint(camera.previousView[3].w);
			vec3 sunRadiance = vec3(packedSun & 255u, (packedSun >> 8) & 255u,
				(packedSun >> 16) & 255u) / 255.0;
			float farMask = smoothstep(192.0, 384.0, distance);
            // Avoid four depth reads per pixel when both apertures are closed.
            bool drawShaft = rays > 0.0 && shaftAperture > 0.0 && cone > 0.0;
            bool drawFlare = flare > 0.0 && flareAperture > 0.0;
            if (drawShaft || drawFlare) {
                float skyEdge = drawFlare || distance > 80. ? skyRim(frag_tex_coord, texel) : 0.;
                float shafts = mix(smoothstep(256.0, 960.0, distance), skyEdge * smoothstep(80.,256.,distance), .34);
                if (drawShaft && shafts > 0.0) {
                    float openSky = sunShaftVisibility(frag_tex_coord, ray, texel);
                    // Normalize the Henyey-Greenstein lobe to unit forward response.
                    float angle = clamp(dot(normalize(eyePosition(frag_tex_coord, distance)), sunDirection), -1.0, 1.0);
                    float lobe = inversesqrt(1.3025 - 1.10 * angle);
                    float forwardScatter = 0.091125 * lobe * lobe * lobe;
                    out_color.rgb += sunRadiance * (0.67 * rays * shaftAperture * cone * openSky)
                        * (0.50 + 0.50 * forwardScatter) * shafts;
                }
                if (drawFlare) {
                    vec2 lensAxis = (sunUV - 0.5) * aspect;
                    vec2 pixel = (frag_tex_coord - 0.5) * aspect;
                    float halo = 1.0 - smoothstep(0.0, 0.12, radiusFromSun);
                    float ghost = 1.0 - smoothstep(0.008, 0.068, length(pixel + lensAxis * 0.52));
                    float edge = 1.0 - smoothstep(0.37, 0.65, length(lensAxis));
                    float aimFade = mix(0.22, 1.0, smoothstep(0.075, 0.20, length(pixel)));
                    out_color.rgb += sunRadiance * (.28 * halo + vec3(.08,.135,.18)*ghost +
                        vec3(.14,.08,.035)*exp(-120.*abs(length(pixel+lensAxis*1.24)-.037)) +
                        vec3(.14,.16,.21)*exp(-abs(ray.y)*141.-abs(ray.x)*10.))
                        * flare * flareAperture * edge * aimFade * mix(farMask, skyEdge, .25);
                }
            }
		}
	}
#endif
	bool reflectScene = camera.projectionZ.w != 0.0 && distance >= 40.0 && distance < 1400.0;
	float aoStrength = float(camera.atmosphere & 255) * 0.01;
	bool shadeContact = aoStrength > 0.0 && distance >= 32.0 && distance < 1400.0;
	bool shadowContact = contactStrength > 0.0 && distance >= 48.0 && distance < 780.0;
	float localShade=0., ambientScale=0., occlusion=0.;
	vec2 inner = texel * 1.5;
	if ((reflectScene || shadeContact || shadowContact) && all(greaterThanEqual(frag_tex_coord, inner)) &&
		all(lessThanEqual(frag_tex_coord, 1.0-inner))) {
		vec3 position = eyePosition(frag_tex_coord, distance);
		float reflectionContinuity;
		vec4 adjacent;
		vec3 normal = sceneNormal(frag_tex_coord, distance, texel, position, reflectionContinuity, adjacent);
		if (reflectScene && dot(normal, normal) >= 0.5)
			out_color.rgb = sceneReflection(out_color.rgb, position, normal, inner, reflectionContinuity);
		if (shadeContact || shadowContact) {
			vec3 receiver = contactNormal(position, normal, texel, reflectionContinuity, adjacent);
			if (dot(receiver, receiver) >= 0.5) {
				float range = length(position);
				float ambient = shadeContact ? aoStrength * smoothstep(32.0, 96.0, range) *
					(1.0 - smoothstep(560.0, 1400.0, range)) : 0.0;
				float local = shadowContact ? contactStrength * smoothstep(48.0, 100.0, range) *
					(1.0 - smoothstep(320.0, 780.0, range)) : 0.0;
				ambientScale = max(ambient, local * 1.50);
				if (ambientScale > 0.) occlusion = contactOcclusion(position, receiver, texel, inner);
#ifndef OVA_HALF_DOF_GATHER
				float continuity = smoothstep(0.16, 0.78, reflectionContinuity);
				if (local > 0.0 && continuity > 0.06 && camera.previousView[3].w > 0.0)
					localShade = 0.46 * local * continuity *
						directionalContactShadow(position, receiver, sunDirection, inner);
#endif
			}
		}
	}
	if (aoStrength > 0. || contactStrength > 0.) {
		float ambientShade=min(.21,filterScattering(occlusion,distance))*ambientScale;
		out_color.rgb *= 1.0-min(.22,max(localShade,ambientShade));
	}
}

void main(){
    sceneEffects();
    float amount=camera.reflectionView.w;
    if(amount<0.) {
        // HDR output already has a luminance shoulder. Preserve the
        // emissive range until bloom and the final display conversion.
        out_color.rgb=technicolorGrade(out_color.rgb,-amount);
        return;
    }
    if(amount>0.) out_color.rgb=cinemaGrade(out_color.rgb,amount);
    // Start a soft, hue-preserving shoulder before the SDR transfer.
    float peak=max(out_color.r,max(out_color.g,out_color.b));
    if(peak>.36){
        float shoulder=peak-.36;
        out_color.rgb*=(.36+shoulder/(1.+shoulder/.34))/peak;
    }
}
