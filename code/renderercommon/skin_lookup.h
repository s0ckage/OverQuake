/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef R_SKIN_LOOKUP_H
#define R_SKIN_LOOKUP_H

/* The stock QL shotgun stores its laser as a separate mesh. Match both
 * identifiers before skin and outline overrides, including local HQ tiers. */
static qboolean R_SkipMeshSurface( const char *model, const char *surface ) {
	return surface[0] == 'w' && !strcmp( surface, "w_shotgun02" ) &&
		Q_stristr( model, "/shotgun/shotgun" ) != NULL;
}

/* Skin lists are immutable after registration. Ordinals may differ between
 * models and LODs. Only remember the first exact match, and check its name
 * before reuse. No model or shader pointer survives a registration change. */
static shader_t *R_MeshSkinShader( skin_t *skin, int ordinal, const char *name, shader_t *fallback ) {
	unsigned short *slot = &skin->surfaceHint[(unsigned)ordinal % (sizeof(skin->surfaceHint) / sizeof(skin->surfaceHint[0]))];
	int j = *slot;
	if ( j < skin->numSurfaces && !strcmp( skin->surfaces[j].name, name ) ) {
		return skin->surfaces[j].shader;
	}
	for ( j = j == 0 ? 1 : 0; j < skin->numSurfaces; ++j ) {
		if ( !strcmp( skin->surfaces[j].name, name ) ) {
			if ( j <= 65535 ) {
				*slot = (unsigned short)j;
			}
			return skin->surfaces[j].shader;
		}
	}
	return fallback;
}
#endif
