layout(push_constant) uniform ViewEffects {
	mat4 previousView;
	vec3 lens;
	uint focusSettings;
	vec4 projectionZ;
	vec4 reflectionView;
	int atmosphere;
	uint focusMotion;
	vec2 sunDirectionXY;
} camera;
