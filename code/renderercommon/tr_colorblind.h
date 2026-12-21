#ifndef TR_COLORBLIND_H
#define TR_COLORBLIND_H

#define R_COLORBLIND_MODES 3

static const float r_colorBlindMatrices[R_COLORBLIND_MODES][3][3] = {
	{ { 1.00000f, 0.00000f, 0.00000f }, { 0.47890f, 0.47691f, 0.04419f }, { 0.59728f, -0.68869f, 1.09141f } },
	{ { 1.00000f, 0.00000f, 0.00000f }, { 0.16279f, 0.72505f, 0.11216f }, { 0.45469f, -0.64539f, 1.19070f } },
	{ { 0.74116f, -0.40721f, 0.66605f }, { 0.07510f, 0.58523f, 0.33967f }, { 0.00000f, 0.00000f, 1.00000f } },
};

static int R_ColorBlindRows( int mode, float strength, float rows[3][3] ) {
	int i, j;

	if ( mode < 1 || mode > R_COLORBLIND_MODES || !( strength > 0.0f ) ) {
		mode = 0;
		strength = 0.0f;
	} else if ( strength > 100.0f ) {
		strength = 1.0f;
	} else {
		strength /= 100.0f;
	}

	for ( i = 0; i < 3; i++ ) {
		for ( j = 0; j < 3; j++ ) {
			float identity = ( i == j ) ? 1.0f : 0.0f;

			rows[i][j] = mode ? identity + strength * ( r_colorBlindMatrices[mode - 1][i][j] - identity ) : identity;
		}
	}
	return mode;
}

#endif
