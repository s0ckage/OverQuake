// SPDX-License-Identifier: GPL-2.0-or-later
#ifndef OQ_IMAGE_POLICY_H
#define OQ_IMAGE_POLICY_H
extern cvar_t *r_neatWeapons;

/* A one-dimensional ramp gives every curved surface two distinct shades.
 * Linear filtering smooths just the boundary. Built once on the first use. */
#define OQ_RAMP_HEIGHT 128
static void R_OQFleshRamp(byte rgba[OQ_RAMP_HEIGHT][4]) {
    int y;
    for (y = 0; y < OQ_RAMP_HEIGHT; ++y) {
        byte value = y < OQ_RAMP_HEIGHT/2 ? 255 : 86;
        rgba[y][0] = rgba[y][1] = rgba[y][2] = value;
        rgba[y][3] = 255;
    }
}

/* A mask may be registered as an ordinary image before its decal shader.
 * Keep the original top level in either order. Distance mipmapping stays on. */
static qboolean R_IsMarkImage( const char *name ) {
#define MARK_PREFIX(path) if (!Q_stricmpn(name, path, sizeof(path)-1)) return qtrue
    MARK_PREFIX("gfx/damage/");
    MARK_PREFIX("gfx/ova_gore/");
    MARK_PREFIX("models/ova_gore/");
    MARK_PREFIX("gfx/marks/");
    MARK_PREFIX("gfx/decals/");
    MARK_PREFIX("gfx/fx/decals/");
    MARK_PREFIX("decals/");
    MARK_PREFIX("marks/");
    MARK_PREFIX("models/weaphits/");
    MARK_PREFIX("models/powerups/shield/juiced-");
    MARK_PREFIX("models/powerups/shield/impact");
    MARK_PREFIX("sprites/multwake");
#undef MARK_PREFIX
    return qfalse;
}

/* Resolve flags before lookup and before loading DDS mip chains. The same
 * shader can first be encountered on the map, in the menu or in first person. */
static qboolean R_OQKeepDetail(const char *name) {
    /* These sprites use the texture itself as an additive mask. At
     * picmip 16 a single averaged texel would light the whole quad. */
    if (Q_stristr(name, "flare") || Q_stristr(name,"/halo") ||
        Q_stristr(name,"/corona") || Q_stristr(name,"/glare") ||
        !Q_stricmpn(name,"sprites/",8) || !Q_stricmpn(name,"gfx/fx/",7) ||
        !Q_stricmpn(name,"gfx/misc/",9) || !Q_stricmpn(name,"gfx/effects/",12) ||
        !Q_stricmpn(name,"gfx/particles/",14) || !Q_stricmpn(name,"models/weaphits/",16))
        return qtrue;
    if (R_IsMarkImage(name) ||
        !Q_stricmpn(name,"models/players/",sizeof("models/players/")-1) ||
        !Q_stricmpn(name,"gfx/2d/",sizeof("gfx/2d/")-1) ||
        !Q_stricmpn(name,"fonts/",sizeof("fonts/")-1) ||
        !Q_stricmpn(name,"ui/",sizeof("ui/")-1)) return qtrue;
    if(!r_neatWeapons || !r_neatWeapons->integer)return qfalse;
    return !Q_stricmpn(name,"models/weapons2/",sizeof("models/weapons2/")-1) ||
           !Q_stricmpn(name,"models/weapons/",sizeof("models/weapons/")-1) ||
           !Q_stricmpn(name,"oqhq/",sizeof("oqhq/")-1);
}
#endif
