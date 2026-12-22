/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <stdio.h>
#include <string.h>
#include <time.h>
typedef int shader_t;
typedef struct { const char *name; shader_t *shader; } skinSurface_t;
typedef struct { int numSurfaces; skinSurface_t *surfaces; unsigned short surfaceHint[16]; } skin_t;
#include "../code/renderercommon/skin_lookup.h"

static shader_t *linear( skin_t *s, const char *name, shader_t *fallback ) {
	int j;
	for ( j = 0; j < s->numSurfaces; ++j )
		if ( !strcmp( s->surfaces[j].name, name ) ) return s->surfaces[j].shader;
	return fallback;
}

int main(void) {
	const char *names[] = { "armor", "chest", "back", "visor", "mouth", "belt", "vest", "gloves", "visor", "absent", "CHEST" };
	int ids[10], i, j, pass;
	skinSurface_t entries[9];
	skin_t skin = { 0, entries, {0} };
	for ( i = 0; i < 9; ++i ) {
		ids[i] = i;
		entries[i].shader = &ids[i];
		entries[i].name = names[i];
	}
	for ( i = 0; i <= 9; ++i ) {
		skin_t variant = { i, entries, {0} };
		for ( j = 0; j < 3000; ++j ) {
			const char *name = names[(j * 7) % 11];
			if ( R_MeshSkinShader(&variant, j % 64, name, ids+9) != linear(&variant, name, ids+9) ) return 1;
		}
	}
	skin.numSurfaces = 9;
	for ( pass = 0; pass < 2; ++pass ) {
		volatile int sum = 0;
		clock_t start = clock();
		for ( j = 0; j < 4000000; ++j ) {
			const char *name = names[j & 7];
			sum += *(pass ? R_MeshSkinShader(&skin, j & 7, name, ids+9) : linear(&skin, name, ids+9));
		}
		if ( sum != 14000000 ) return 2;
		printf("%s %.1f ms\n", pass ? "indexed" : "linear", (clock()-start)*1000.0/CLOCKS_PER_SEC);
	}
	return 0;
}
