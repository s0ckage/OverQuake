// PBR color textures use the same square transfer as the material color pass.
vec3 MaterialAlbedoLinear(vec3 encodedAlbedo) {
	return encodedAlbedo * encodedAlbedo;
}

vec3 MaterialF0(vec3 linearAlbedo, float dielectricF0, float metallic) {
	return mix(vec3(dielectricF0), linearAlbedo, metallic);
}

float MaterialDielectricF0(vec3 specular) {
	return max(specular.r, max(specular.g, specular.b));
}

vec3 MaterialAmbientDiffuse(vec3 f0) {
	return (1.0 - f0) * (20.0 / 21.0);
}

vec3 MaterialFresnel(vec3 f0, float cosine) {
	float grazing = 1.0 - clamp(cosine, 0.0, 1.0);
	float grazing2 = grazing * grazing;
	return mix(f0, vec3(1.0), grazing2 * grazing2 * grazing);
}

vec3 MaterialIndirectSpecular(vec3 encodedRadiance, vec3 fresnel) {
	return encodedRadiance * sqrt(fresnel) * 0.45;
}

const float materialPi = 3.14159265;

float MaterialGGX(float cosineHalf, float alphaSquared) {
	float denominator = cosineHalf * cosineHalf * (alphaSquared - 1.0) + 1.0;
	return alphaSquared / (materialPi * denominator * denominator);
}

float MaterialSmithVisibility(float cosineLight, float cosineView, float alphaSquared) {
	return 0.5 / max(cosineLight * sqrt(cosineView * cosineView * (1.0 - alphaSquared) + alphaSquared)
		+ cosineView * sqrt(cosineLight * cosineLight * (1.0 - alphaSquared) + alphaSquared), 1e-5);
}

vec3 MaterialDirectBRDF(vec3 diffuse, vec3 fresnel, float specularVisibility) {
	return (1.0 - fresnel) * diffuse / materialPi + fresnel * specularVisibility;
}

vec2 MaterialOctahedralUV(vec3 direction) {
	direction /= max(dot(abs(direction), vec3(1.0)), 1e-6);
	vec2 encoded = direction.xy;
	if (direction.z < 0.0)
		encoded = (1.0 - abs(encoded.yx)) * (2.0 * step(vec2(0.0), encoded) - 1.0);
	return encoded * 0.5 + 0.5;
}

vec3 MaterialOctahedralNormal(vec2 uv) {
	vec2 encoded = uv * 2.0 - 1.0;
	vec3 normal = vec3(encoded, 1.0 - abs(encoded.x) - abs(encoded.y));
	normal.xy += (1.0 - 2.0 * step(vec2(0.0), encoded)) * max(-normal.z, 0.0);
	return normalize(normal);
}
