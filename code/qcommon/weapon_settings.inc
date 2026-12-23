/* SPDX-License-Identifier: GPL-2.0-or-later
 * Client-local numeric overrides from weapon scripts. Commands are still
 * parsed by the normal console, including exec and vstr. Buffer assignments
 * until the common and specific scripts have both run. */
#ifndef DEDICATED
typedef struct {
    const char *name;
    char base[64], next[64], applied[64];
    int revision;
    qboolean active, pending;
} weaponSetting_t;
#define WS(n) {n,{0},{0},{0},0,qfalse,qfalse}
static weaponSetting_t weaponSettings[] = {
    WS("sensitivity"), WS("cl_mouseAccel"), WS("cl_mouseAccelOffset"),
    WS("cl_mouseAccelPower"), WS("cl_mouseSensCap"), WS("m_cpi"),
    WS("m_yaw"), WS("m_pitch"), WS("m_filter"),
    WS("m_forward"), WS("m_side"), WS("cg_fov"),
    WS("cg_zoomfov"), WS("cg_zoomSensitivity"), WS("cg_zoomToggle"),
    WS("cg_zoomScaling"), WS("cg_zoomAnimationTime"), WS("cg_drawGun"),
    WS("cg_gunX"), WS("cg_gunY"), WS("cg_gunZ"),
    WS("cg_trueLightning"), WS("cg_autoswitch"), WS("cg_bob"),
    WS("cg_viewsize"), WS("cg_gunSkin"), WS("cg_drawCrosshair"),
    WS("cg_lightningStyle"), WS("cg_drawAmmoWarning"), WS("cg_drawRewards"),
    WS("cg_drawAttacker"), WS("cg_speedometer"), WS("cg_drawItemPickups"),
    WS("cg_hitBeep"), WS("cg_killBeep"), WS("cg_railTrailTime"),
    WS("cg_brassTime"), WS("cg_simpleItems"), WS("cg_draw3dIcons"),
    WS("cg_drawFPS"), WS("cg_lagometer"), WS("cg_drawTeamOverlay"),
    WS("cg_kickScale")
};
#undef WS
static int weaponDepth,weaponActive;
#define WEAPON_SETTINGS_COUNT (int)(sizeof(weaponSettings)/sizeof(weaponSettings[0]))

static qboolean WeaponOwns(const weaponSetting_t *s,const cvar_t *v) {
    return s->active && v && s->revision==v->modificationCount && !strcmp(s->applied,v->string);
}

static const char *WeaponStored(const cvar_t *v,const char *normal) {
    int i;
    if(weaponActive && normal==v->string) {
        for(i=0;i<WEAPON_SETTINGS_COUNT;i++) {
            weaponSetting_t *s=&weaponSettings[i];
            if(s->active && !Q_stricmp(v->name,s->name) && WeaponOwns(s,v))return s->base;
        }
    }
    return normal;
}

static void WeaponBegin(void) {
    weaponDepth++;
}

static cvar_t *WeaponQueue(const char *name,const char *value) {
    int i;
    for(i=0;i<WEAPON_SETTINGS_COUNT;i++) {
        weaponSetting_t *s=&weaponSettings[i];
        if(!Q_stricmp(name,s->name)) {
            cvar_t *v=Cvar_FindVar(name);
            if(!v || (v->flags & (CVAR_ROM|CVAR_LATCH|CVAR_INIT|CVAR_CHEAT)))return NULL;
            if(!value)value=v->resetString;
            if(strlen(value)>=sizeof(s->next) || strlen(v->string)>=sizeof(s->base))return NULL;
            Q_strncpyz(s->next,value,sizeof(s->next));
            s->pending=qtrue;
            return v;
        }
    }
    return NULL;
}

static void WeaponEnd(void) {
    int i;
    if(!weaponDepth || --weaponDepth)return;
    weaponActive=0;
    for(i=0;i<WEAPON_SETTINGS_COUNT;i++) {
        weaponSetting_t *s=&weaponSettings[i];
        cvar_t *v;
        if(!s->active && !s->pending)continue;
        v=Cvar_FindVar(s->name);
        if(!WeaponOwns(s,v))s->active=qfalse;
        if(v && s->pending) {
            if(!s->active)Q_strncpyz(s->base,v->string,sizeof(s->base));
            if(strcmp(v->string,s->next))Cvar_SetInternal(s->name,s->next,qfalse);
            Q_strncpyz(s->applied,v->string,sizeof(s->applied));
            s->revision=v->modificationCount;
            s->active=strcmp(s->base,s->applied)!=0;
            if(s->active)weaponActive++;
        } else if(s->active) {
            Cvar_SetInternal(s->name,s->base,qfalse);
            s->active=qfalse;
        }
        s->pending=qfalse;
    }
}
void Cvar_ClearWeaponSettings(void) {
    int i;
    if(!weaponActive && !weaponDepth)return;
    for(i=0;i<WEAPON_SETTINGS_COUNT;i++)weaponSettings[i].pending=qfalse;
    weaponDepth=1;
    WeaponEnd();
}
#else
#define WeaponStored(var,value) (value)
#endif
