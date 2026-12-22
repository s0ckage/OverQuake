/* A corpse has no new obituary. Only the held weapon in the current
 * player view can catch this nearby spray. This never awards a hit. */
void CG_CorpseSpray(const vec3_t origin) {
    const playerState_t *ps;
    trace_t trace;
    vec3_t eye;
    int weapon;
    if(!cg_weaponBlood.integer || !cg_blood.integer || !cg.snap)return;
    ps=&cg.snap->ps;
    weapon=ps->weapon;
    if(ps->pm_type!=PM_NORMAL || ps->stats[STAT_HEALTH]<=0 ||
       ps->clientNum<0 || ps->clientNum>=MAX_CLIENTS ||
       weapon<=WP_NONE || weapon>=WP_NUM_WEAPONS ||
       cg.muzzleBlood[ps->clientNum][weapon]>=3 ||
       DistanceSquared(ps->origin,origin)>160.0f*160.0f)return;
    VectorCopy(ps->origin,eye);
    eye[2]+=ps->viewheight;
    CG_Trace(&trace,eye,NULL,NULL,origin,ps->clientNum,CONTENTS_SOLID);
    if(!trace.startsolid && !trace.allsolid && trace.fraction==1.0f)
        ++cg.muzzleBlood[ps->clientNum][weapon];
}

/* Server events only. Credit a delayed missile to the weapon that
 * caused the gib, even when its owner has already switched weapons. */
void CG_CloseGib(int attacker,int target,int mod,const vec3_t origin) {
    int weapon;
    const float *eye;
    if(!cg_weaponBlood.integer || !cg_blood.integer || !cg.snap ||
       attacker<0 || attacker>=MAX_CLIENTS || target<0 || target>=MAX_CLIENTS ||
       attacker==target)return;
    if(attacker==cg.snap->ps.clientNum)eye=cg.snap->ps.origin;
    else if(cg_entities[attacker].currentValid)eye=cg_entities[attacker].lerpOrigin;
    else return;
    if(DistanceSquared(eye,origin)>160.0f*160.0f)return;
    switch(mod) {
    case MOD_MACHINEGUN: weapon=WP_MACHINEGUN;break;
    case MOD_SHOTGUN: weapon=WP_SHOTGUN;break;
    case MOD_GRENADE: case MOD_GRENADE_SPLASH: weapon=WP_GRENADE_LAUNCHER;break;
    case MOD_ROCKET: case MOD_ROCKET_SPLASH: weapon=WP_ROCKET_LAUNCHER;break;
    case MOD_PLASMA: case MOD_PLASMA_SPLASH: weapon=WP_PLASMAGUN;break;
    case MOD_LIGHTNING: weapon=WP_LIGHTNING;break;
    case MOD_RAILGUN: weapon=WP_RAILGUN;break;
    case MOD_BFG: case MOD_BFG_SPLASH: weapon=WP_BFG;break;
    case MOD_NAIL: weapon=WP_NAILGUN;break;
    case MOD_CHAINGUN: weapon=WP_CHAINGUN;break;
    case MOD_PROXIMITY_MINE: weapon=WP_PROX_LAUNCHER;break;
    case MOD_GRAPPLE: weapon=WP_GRAPPLING_HOOK;break;
    case MOD_HMG: weapon=WP_HMG;break;
    case MOD_RAILGUN_HEADSHOT: weapon=WP_RAILGUN;break;
    default:return;
    }
    if(cg.muzzleBlood[attacker][weapon]<3)++cg.muzzleBlood[attacker][weapon];
}

void CG_RegisterWeaponBlood(void) {
    int n,b;
    for(n=0;n<3;n++) {
        for(b=0;b<12;b++)cg.muzzleShaders[n][b]=trap_R_RegisterShader(va("gore/muzzle%d_%d",n,b));
        for(b=0;b<3;b++)cg.bladeShaders[n][b]=trap_R_RegisterShader(va("gore/blade%d_%d",n,b));
    }
}

/* Model-space projections have no dependency on an individual UV atlas.
 * The barrel rotates with its parent tag. Clean weapons cost no extra draw. */
static void CG_Deposit(const refEntity_t *gun,int owner,int weapon,qboolean barrel) {
    refEntity_t coat;
    vec3_t lo,hi;
    int tier,b;
    if(owner<0 || owner>=MAX_CLIENTS || weapon<=WP_NONE || weapon>=WP_NUM_WEAPONS ||
       !cg_weaponBlood.integer || !cg_blood.integer || !gun->hModel)return;
    tier=cg.muzzleBlood[owner][weapon];
    if(!tier || tier>3)return;
    coat=*gun;
    if(barrel && weapon==WP_GAUNTLET) {
        float half;
        trap_R_ModelBounds(gun->hModel,lo,hi);
        half=(hi[1]-lo[1])*.5f;
        b=half<4.7f?0:half<6.4f?1:2;
        coat.customShader=cg.bladeShaders[tier-1][b];
    } else {
        int part=barrel?1:0;
        if(cg.sprayAnchor[weapon][part].model!=gun->hModel) {
            orientation_t flash;
            float tip,center;
            trap_R_ModelBounds(gun->hModel,lo,hi);
            tip=hi[0];
            center=.5f*(hi[2]+lo[2]);
            /* Some models have isolated helper triangles far beyond the
             * physical barrel. Anchor those at their actual muzzle tag. */
            if(!barrel && trap_R_LerpTag(&flash,gun->hModel,0,0,0,"tag_flash")) {
                if(tip-flash.origin[0]>8 && flash.origin[0]>lo[0])
                    tip=flash.origin[0];
                center=Com_Clamp(lo[2],hi[2],flash.origin[2]);
            }
            cg.sprayAnchor[weapon][part].model=gun->hModel;
            cg.sprayAnchor[weapon][part].tip=tip;
            cg.sprayAnchor[weapon][part].centerZ=center;
        }
        coat.shaderTexCoord[0]=cg.sprayAnchor[weapon][part].tip;
        coat.shaderTexCoord[1]=cg.sprayAnchor[weapon][part].centerZ;
        b=(int)Com_Clamp(0,11,(coat.shaderTexCoord[0]+1.5f)/4);
        coat.customShader=cg.muzzleShaders[tier-1][b];
    }
    coat.skinNum=0;
    coat.shaderRGBA[0]=72;coat.shaderRGBA[1]=6;coat.shaderRGBA[2]=10;coat.shaderRGBA[3]=(barrel && weapon==WP_GAUNTLET)?230:255;
    /* The legacy renderer attenuates tier 3 only for its original RGB
     * triplet. Keep that alpha here when using the darker, less saturated coat. */
    if(weapon==WP_ROCKET_LAUNCHER){
        coat.shaderRGBA[0]=54;coat.shaderRGBA[1]=11;coat.shaderRGBA[2]=13;
        coat.shaderRGBA[3]=tier==3?191:255;
    }
    /* First splashes leave the launcher finish visible. Preserve the
     * existing colour and coverage of subsequent hits. */
    if(weapon==WP_ROCKET_LAUNCHER && tier==1)coat.shaderRGBA[3]=112;
    if(coat.customShader)trap_R_AddRefEntityToScene(&coat);
}
