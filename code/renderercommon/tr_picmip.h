// SPDX-License-Identifier: GPL-2.0-or-later
#ifndef TR_PICMIP_H
#define TR_PICMIP_H

/* Overlay textures also occur under arbitrary map-specific names.
 * Only suppress the map resolution bias. Keep normal mip filtering. */
static qboolean R_AllowShaderPicmip( const shader_t *sh ) {
    return !sh->noPicMip && !sh->polygonOffset && sh->sort != SS_DECAL;
}
#endif
