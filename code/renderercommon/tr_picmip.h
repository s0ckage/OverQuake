// SPDX-License-Identifier: GPL-2.0-or-later
#ifndef TR_PICMIP_H
#define TR_PICMIP_H

/* Map authors use several names for the same launch surface. Check
 * the shader, not a shared base texture, so all pad layers keep their
 * detail without lifting the bias on surrounding floors. */
static qboolean R_IsLaunchSurface( const char *name ) {
    return !Q_stricmpn(name, "textures/", 9) &&
        (Q_stristr(name, "jump") || Q_stristr(name, "bounce") ||
         Q_stristr(name, "launchpad") || Q_stristr(name, "launch_pad") ||
         Q_stristr(name, "pushpad") || Q_stristr(name, "accelpad") ||
         Q_stristr(name, "jpad") || Q_stristr(name, "pad_lums") ||
         Q_stristr(name, "padwall") || Q_stristr(name, "springpad"));
}

/* Overlay textures also occur under arbitrary map-specific names.
 * Only suppress the map resolution bias. Keep normal mip filtering. */
static qboolean R_AllowShaderPicmip( const shader_t *sh ) {
    return !sh->noPicMip && !sh->polygonOffset && sh->sort != SS_DECAL &&
        !R_IsLaunchSurface(sh->name);
}
#endif
