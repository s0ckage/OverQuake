const int SCENE_LAMPS = 14; // VK_SCENE_LAMPS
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
