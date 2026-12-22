// The fullscreen pass uses one vertex attribute per candidate. Its 16
// varying locations cover UV, fourteen compact emitters and solar coverage.
#define VK_SCENE_LAMPS 14

static qboolean VK_ProjectLamps( const viewParms_t *view, vec4_t *lamps ) {
	float scores[VK_SCENE_LAMPS + 1] = {0};
	int i, j;
	if ( !tr.world ) return qfalse;
	for ( i = 0; i < tr.world->lampCount; ++i ) {
		vec3_t delta;
		float x, y, z, margin, fade, score;
		VectorSubtract( tr.world->lamps[i], view->or.origin, delta );
		z = DotProduct( delta, view->or.axis[0] );
		if ( z <= 20.f || z >= 1800.f ) continue;
		x = .5f - .5f * view->projectionMatrix[0] * DotProduct( delta, view->or.axis[1] ) / z;
		y = .5f - .5f * view->projectionMatrix[5] * DotProduct( delta, view->or.axis[2] ) / z;
		margin = .5f - MAX( fabsf(x-.5f), fabsf(y-.5f) );
		if ( margin <= 0.f ) continue;
		fade = MIN(1.f,margin*16.f) * MIN(1.f,(z-20.f)/30.f) * MIN(1.f,(1800.f-z)/400.f);
		score = fade / (VectorLength(delta) + 96.f);
		if ( score <= scores[VK_SCENE_LAMPS] ) continue;
		for ( j = VK_SCENE_LAMPS; j > 0 && score > scores[j-1]; --j ) {
			scores[j] = scores[j-1];
			if ( j < VK_SCENE_LAMPS ) Com_Memcpy( lamps[j], lamps[j-1], sizeof(vec4_t) );
		}
		scores[j] = score;
		if ( j < VK_SCENE_LAMPS ) {
			VectorSet( lamps[j], x, y, z );
			lamps[j][3] = fade;
		}
	}
	// Cross-fade only at overflow. Rows with equal distances must not
	// cancel each other as soon as a seventh light enters the frame.
	if ( scores[VK_SCENE_LAMPS] > 0.f ) {
		for ( j = 0; j < VK_SCENE_LAMPS; ++j ) {
			float t = MIN(1.f,(scores[j] - scores[VK_SCENE_LAMPS]) / (.12f * scores[VK_SCENE_LAMPS]));
			lamps[j][3] *= t * t * (3.f - 2.f * t);
		}
	}
	return scores[0] > 0.f;
}
