// Two projected candidates per attribute. The vertex shader tests coverage
// before committing one of the fourteen fragment slots. XY use 12 bits each,
// represented as an exact integer in a finite float. Depth stays full precision.
#define VK_SCENE_LAMPS 14
#define VK_LAMP_CANDIDATES (2 * VK_SCENE_LAMPS)

static qboolean VK_ProjectLamps( const viewParms_t *view, vec4_t *lamps ) {
    float scores[VK_LAMP_CANDIDATES] = {0};
    int i, j;
    if ( !tr.world ) return qfalse;
    for ( i = 0; i < tr.world->lampCount; ++i ) {
        vec3_t delta;
        float x, y, z, margin, score;
        VectorSubtract( tr.world->lamps[i], view->or.origin, delta );
        z = DotProduct( delta, view->or.axis[0] );
        if ( z <= 20.f || z >= 1800.f ) continue;
        x = .5f - .5f * view->projectionMatrix[0] * DotProduct( delta, view->or.axis[1] ) / z;
        y = .5f - .5f * view->projectionMatrix[5] * DotProduct( delta, view->or.axis[2] ) / z;
        margin = .5f - MAX( fabsf(x-.5f), fabsf(y-.5f) );
        if ( margin <= 0.f ) continue;
        score = MIN(1.f,margin*40.f) / (VectorLength(delta) + 96.f);
        if ( score <= scores[VK_LAMP_CANDIDATES-1] ) continue;
        for ( j = VK_LAMP_CANDIDATES-1; j > 0 && score > scores[j-1]; --j ) {
            scores[j] = scores[j-1];
            lamps[j/2][2*(j%2)] = lamps[(j-1)/2][2*((j-1)%2)];
            lamps[j/2][2*(j%2)+1] = lamps[(j-1)/2][2*((j-1)%2)+1];
        }
        scores[j] = score;
        lamps[j/2][2*(j%2)] = (float)((int)(x*4095.f+.5f) + 4096*(int)(y*4095.f+.5f));
        lamps[j/2][2*(j%2)+1] = z;
    }
    return scores[0] > 0.f;
}
